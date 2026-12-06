"""§7.3 — artefacts, the serving path, and the cohort/k fitting helpers.

The artefact tests read the versioned bundle in ``ml-service/artifacts/<model_version>/``, which is
**committed**: CI has no synthetic fleet and never trains, so the shipped artefacts are the only
thing proving a fresh checkout can serve ``residual.predict()``. They therefore fail rather than
skip when ``LATEST`` or the bundle is missing — a skip would hide exactly the breakage a clone
would hit.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from revolt_core.config import load_config
from revolt_core.residual import (
    DEFAULT_ARTIFACTS_DIR,
    ResidualModel,
    clear_cache,
    latest_version,
    load_model,
    predict,
)
from revolt_core.types import ClimateZone, ResidualFacts
from training.artifacts import ARTEFACT_FILES
from training.cohort_ref import FALLBACK_SOURCE, MIN_COHORT_SIZE, build_cohort
from training.fit_k import fit_slope

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_CARS = REPO_ROOT / "data" / "demo" / "demo_cars.json"
AS_OF = date(2026, 12, 1)


@pytest.fixture
def _committed_artefacts() -> None:
    """Fail (never skip) when the versioned bundle is missing.

    The bundle is tracked in git, so its absence is a broken checkout, not a machine that has
    simply not trained yet.
    """
    if not (DEFAULT_ARTIFACTS_DIR / "LATEST").exists():
        pytest.fail(
            f"{DEFAULT_ARTIFACTS_DIR / 'LATEST'} is missing — the committed artefacts are the "
            "only serving source; restore them from git, or run `make train` to produce a new "
            "model_version"
        )


needs_artefacts = pytest.mark.usefixtures("_committed_artefacts")


def _facts(car: dict[str, Any]) -> ResidualFacts:
    in_service = date.fromisoformat(str(car["in_service_date"]))
    return ResidualFacts(
        age_years=(AS_OF - in_service).days / 365.25,
        odometer_miles=float(car["odometer_miles"]),
        annual_miles=float(car["annual_miles"]),
        dcfc_share=float(car["dcfc_share"]),
        climate_zone=ClimateZone(str(car["climate_zone"])),
        avg_parked_soc=float(car["avg_parked_soc"]),
        chemistry=str(car["chemistry"]),
        model=str(car["ev_model_id"]),
    )


def _demo_cars() -> list[dict[str, Any]]:
    if not DEMO_CARS.exists():
        pytest.fail(f"{DEMO_CARS} is missing — it is tracked; restore it from git")
    return json.loads(DEMO_CARS.read_text(encoding="utf-8"))["cars"]


@needs_artefacts
def test_latest_artefact_directory_is_complete() -> None:
    version = latest_version()
    directory = DEFAULT_ARTIFACTS_DIR / version

    assert version.startswith("rv-")
    parts = version.split("-")
    assert len(parts) == 3, f"expected rv-<YYYYMMDD>-<sha>, got {version}"
    assert len(parts[1]) == 8 and parts[1].isdigit()
    for name in ARTEFACT_FILES:
        assert (directory / name).is_file(), f"{name} missing from {version}"

    metadata = json.loads((directory / "features.json").read_text(encoding="utf-8"))
    assert metadata["model_version"] == version
    assert len(metadata["feature_names"]) == len(set(metadata["feature_names"]))


@needs_artefacts
def test_all_three_models_load_and_predict_one_row() -> None:
    clear_cache()
    model: ResidualModel = load_model()

    row = predict(_facts(_demo_cars()[0]), model=model)
    assert np.isfinite(row.soh_c)
    assert 50.0 <= row.soh_c <= 100.0, "a demo car cannot be outside the fleet's SoH range"


@needs_artefacts
def test_predict_returns_sane_values_for_the_demo_cars() -> None:
    model = load_model()
    cfg = load_config()
    predictions = {}
    for car in _demo_cars():
        prediction = predict(_facts(car), model=model, cfg=cfg)
        predictions[car["car_id"]] = prediction

        assert 55.0 <= prediction.soh_c <= 100.0
        assert prediction.sigma_c >= cfg.residual.sigma_c_floor
        assert prediction.soh_c - 3 * prediction.sigma_c < 100.0
        assert len(prediction.shap_top) == 5
        ranked = [abs(item.contribution) for item in prediction.shap_top]
        assert ranked == sorted(ranked, reverse=True), "shap_top must be largest |effect| first"
        assert all(isinstance(item.feature, str) and item.feature for item in prediction.shap_top)

    errors = [
        abs(predictions[car["car_id"]].soh_c - float(car["true_soh"])) for car in _demo_cars()
    ]
    assert max(errors) < 5.0, f"demo-car error too large: {errors}"
    assert float(np.mean(errors)) < 4.0


@needs_artefacts
def test_unknown_category_codes_as_minus_one() -> None:
    model = load_model()
    known = predict(_facts(_demo_cars()[0]), model=model)
    stranger = predict(
        _facts(_demo_cars()[0]).model_copy(update={"model": "not-a-real-ev"}), model=model
    )

    assert np.isfinite(stranger.soh_c)
    assert stranger.soh_c != known.soh_c, "an unseen model must not be silently treated as a member"


@needs_artefacts
def test_residual_model_beats_the_prior_on_the_held_out_split() -> None:
    directory = DEFAULT_ARTIFACTS_DIR / latest_version()
    metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))["test"]

    assert metrics["residual_mae"] < metrics["prior_mae"], metrics
    assert metrics["residual_rmse"] < metrics["prior_rmse"], metrics


@needs_artefacts
def test_quantile_coverage_is_in_the_documented_band() -> None:
    directory = DEFAULT_ARTIFACTS_DIR / latest_version()
    metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))

    low, high = metrics["coverage_target"]
    coverage = metrics["test"]["coverage"]
    assert low <= coverage <= high, f"empirical coverage {coverage:.3f} outside [{low}, {high}]"


@needs_artefacts
def test_k_fit_lands_near_the_configured_value() -> None:
    directory = DEFAULT_ARTIFACTS_DIR / latest_version()
    payload = json.loads((directory / "k_fit.json").read_text(encoding="utf-8"))
    configured = load_config().offer.k_usd_per_soh_pt

    assert payload["listings_used"] > 1000
    assert 0.5 * configured <= payload["k_usd_per_soh_pt"] <= 1.5 * configured, payload
    assert payload["by_model"], "the per-model report must not be empty"


def test_fit_slope_recovers_the_generating_line() -> None:
    x = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    y = 0.25 + 0.005 * x

    slope, intercept = fit_slope(x, y)

    assert slope == pytest.approx(0.005, abs=1e-12)
    assert intercept == pytest.approx(0.25, abs=1e-12)


def test_fit_slope_rejects_a_flat_regressor() -> None:
    with pytest.raises(ValueError, match="no spread"):
        fit_slope(np.array([1.0, 1.0, 1.0]), np.array([0.0, 1.0, 2.0]))


def test_cohort_falls_back_to_the_model_median_for_a_thin_cell() -> None:
    vehicles = pd.DataFrame(
        {
            "vehicle_id": [f"v{i}" for i in range(30)],
            "ev_model_id": ["m"] * 30,
            "age_years": [3.2] * (MIN_COHORT_SIZE + 5) + [7.9] * (30 - MIN_COHORT_SIZE - 5),
        }
    )
    soh_c = np.array([90.0] * (MIN_COHORT_SIZE + 5) + [70.0] * (30 - MIN_COHORT_SIZE - 5))

    cohort = build_cohort(vehicles, soh_c)

    thick = cohort[cohort["age_year"] == 3]
    thin = cohort[cohort["age_year"] == 7]
    assert thick["source"].iloc[0] != FALLBACK_SOURCE
    assert thick["soh_ref"].iloc[0] == pytest.approx(90.0)
    assert thin["source"].iloc[0] == FALLBACK_SOURCE
    assert thin["soh_ref"].iloc[0] == pytest.approx(float(np.median(soh_c)))
    assert thin["n_vehicles"].iloc[0] == 30 - MIN_COHORT_SIZE - 5
