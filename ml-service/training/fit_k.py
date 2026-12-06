"""§7.7 — refit ``k`` (USD per SoH point) from the synthetic listings.

The offer prices a car as ``V_book + k · (LCB − SoH_ref)``, so ``k`` is what the market pays for
one SoH point. The simulator writes listings as

    asking = V_book · (1 + beta · (SoH − SoH_ref)) + noise

so regressing the price ratio ``asking / V_book − 1`` on the SoH gap recovers ``beta`` (per SoH
point, dimensionless), and ``k = beta · mean(V_book)`` turns it back into dollars — the same
derivation ``simulator/generate_fleet.py`` used to set its own ``beta``, which is why this fit
should land back near the configured 120.

The ``SoH`` used here is the **predicted** ``SoH_C``, not the hidden ``true_SoH``: the artefact
has to be reproducible from what the service can actually compute at sale time. That attenuates
the slope slightly (prediction error in the regressor), which the report makes explicit.

The config value stays the documented default (§7.8); ``k_fit.json`` is the fitted override that
the offer uses when it is present.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from revolt_core.config import load_config

from training.artifacts import write_json
from training.cohort_ref import cohort_predictions, lookup_soh_ref
from training.features import DEFAULT_DATA_DIR, build_matrix, prior_soh0

__all__ = [
    "MIN_LISTING_GAP",
    "fit_k",
    "fit_slope",
    "listing_frame",
    "price_ratio_slope",
    "write_k_fit",
]

MIN_LISTING_GAP = 0.2
"""Below this |SoH − SoH_ref| the ratio is mostly rounding noise (the simulator's own threshold)."""


def fit_slope(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Ordinary least squares ``y = intercept + slope · x``; returns ``(slope, intercept)``."""
    if len(x) < 2:
        raise ValueError("need at least two points to fit a slope")
    x_mean = float(np.mean(x))
    y_mean = float(np.mean(y))
    variance = float(np.mean((x - x_mean) ** 2))
    if variance == 0.0:
        raise ValueError("x has no spread — the slope is not identified")
    slope = float(np.mean((x - x_mean) * (y - y_mean)) / variance)
    return slope, y_mean - slope * x_mean


def listing_frame(
    vehicles: pd.DataFrame,
    listings: pd.DataFrame,
    cohort: pd.DataFrame,
    soh_c: np.ndarray,
) -> pd.DataFrame:
    """Join listings to their vehicle's predicted ``SoH_C`` and cohort ``SoH_ref``.

    Returns a frame with ``soh_gap`` (SoH − SoH_ref) and ``price_ratio`` (asking/V_book − 1),
    keeping only listings with a book value and a meaningful gap.
    """
    joined = listings.merge(
        vehicles[["vehicle_id", "ev_model_id", "age_years"]].assign(
            soh_c=pd.Series(np.asarray(soh_c, dtype=float), index=vehicles.index)
        ),
        on="vehicle_id",
        how="inner",
    )
    joined["soh_ref"] = [
        lookup_soh_ref(cohort, str(model), float(age))
        for model, age in zip(joined["ev_model_id"], joined["age_years"], strict=True)
    ]
    joined["soh_gap"] = joined["soh_c"] - joined["soh_ref"]
    joined["price_ratio"] = joined["asking_price_usd"] / joined["v_book_usd"] - 1.0
    keep = (joined["v_book_usd"] > 0.0) & (joined["soh_gap"].abs() >= MIN_LISTING_GAP)
    return joined[keep].reset_index(drop=True)


def price_ratio_slope(frame: pd.DataFrame) -> tuple[float, float]:
    """``(slope, intercept)`` of the price ratio against the SoH gap, in SoH points."""
    return fit_slope(
        frame["soh_gap"].to_numpy(dtype=float),
        frame["price_ratio"].to_numpy(dtype=float),
    )


def fit_k(
    vehicles: pd.DataFrame,
    listings: pd.DataFrame,
    categories: dict[str, list[str]],
    model_point: lgb.Booster,
    cohort: pd.DataFrame,
) -> dict[str, object]:
    """Fit ``beta`` overall and per model, and convert each to ``k`` in USD per SoH point."""
    matrix = build_matrix(vehicles, categories)
    soh0 = prior_soh0(vehicles).to_numpy(dtype=float)
    soh_c = cohort_predictions(matrix, soh0, model_point)
    frame = listing_frame(vehicles, listings, cohort, soh_c)

    beta, intercept = price_ratio_slope(frame)
    mean_v_book = float(frame["v_book_usd"].mean())
    configured = load_config().offer.k_usd_per_soh_pt

    by_model: dict[str, dict[str, float]] = {}
    for model_id, group in frame.groupby("ev_model_id", sort=True):
        if len(group) < 30:
            continue
        model_beta, _ = price_ratio_slope(group)
        model_v_book = float(group["v_book_usd"].mean())
        by_model[str(model_id)] = {
            "beta_per_soh_pt": round(model_beta, 8),
            "k_usd_per_soh_pt": round(model_beta * model_v_book, 2),
            "mean_v_book_usd": round(model_v_book, 2),
            "listings": int(len(group)),
        }

    return {
        "fitted_on": "predicted SoH_C vs cohort SoH_ref (no ground truth)",
        "k_usd_per_soh_pt": round(beta * mean_v_book, 2),
        "beta_per_soh_pt": round(beta, 8),
        "intercept_ratio": round(intercept, 8),
        "mean_v_book_usd": round(mean_v_book, 2),
        "listings_used": int(len(frame)),
        "min_gap_soh_pts": MIN_LISTING_GAP,
        "config_default_k_usd_per_soh_pt": configured,
        "by_model": by_model,
    }


def write_k_fit(payload: dict[str, object], directory: Path | str) -> Path:
    """Write ``k_fit.json`` into the artefact directory."""
    return write_json(Path(directory) / "k_fit.json", payload)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m training.fit_k`` (needs a trained version directory)."""
    import argparse

    from training.artifacts import latest_version
    from training.cohort_ref import load_cohort
    from training.features import DEFAULT_ARTIFACTS_DIR, load_vehicles

    parser = argparse.ArgumentParser(description="Refit k from the synthetic listings.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--version", default=None)
    args = parser.parse_args(argv)

    version = args.version or latest_version()
    directory = Path(DEFAULT_ARTIFACTS_DIR) / version
    import json

    metadata = json.loads((directory / "features.json").read_text(encoding="utf-8"))
    vehicles = load_vehicles(args.data)
    listings = pd.read_parquet(Path(args.data) / "listings.parquet")
    model_point = lgb.Booster(model_file=str(directory / "model_point.txt"))
    payload = fit_k(vehicles, listings, metadata["categories"], model_point, load_cohort(directory))
    write_k_fit(payload, directory)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
