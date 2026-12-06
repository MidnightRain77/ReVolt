"""§7.3 — Tier C ML residual, ``residual.predict()``.

    SoH_C  = SoH_0 + residual_pred
    σ_C    = (q95 − q05) / (2 · 1.645), floored at ``residual.sigma_c_floor``
    shap_top = the 5 strongest signed feature effects, in SoH points

The three LightGBM boosters are trained by ``training/train_residual.py`` and loaded from
``ml-service/artifacts/<model_version>/`` (``LATEST`` names the version). Loading is cached, so a
warm process pays the cost once; the models are plain text files, which is why they can live in
the repo's artefact directory without a pickle-compatibility problem.

The design matrix is rebuilt from ``features.json`` — column order, category codes and all — so a
stale caller cannot silently feed the booster the wrong column order. Categoricals are passed as
integer codes into the positions LightGBM recorded as categorical, which is exactly what the
pandas ``category`` dtype becomes at fit time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import shap

from revolt_core.config import ReVoltConfig, load_config
from revolt_core.prior import prior_soh
from revolt_core.types import ResidualFacts, ResidualPrediction, ShapContribution

__all__ = [
    "DEFAULT_ARTIFACTS_DIR",
    "TOP_FEATURES",
    "ResidualModel",
    "clear_cache",
    "latest_version",
    "load_model",
    "predict",
]

#: ``ml-service/artifacts`` — the directory holding one subdirectory per ``model_version``.
DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"

#: How many "Why this score" contributions §7.3 asks for.
TOP_FEATURES = 5

LATEST_NAME = "LATEST"
CLIMATE_ONE_HOT = {"MILD": "climate_MILD", "HOT": "climate_HOT", "COLD": "climate_COLD"}


@dataclass(frozen=True)
class ResidualModel:
    """Everything ``predict`` needs, loaded once per version."""

    version: str
    directory: Path
    point: lgb.Booster
    q05: lgb.Booster
    q95: lgb.Booster
    feature_names: tuple[str, ...]
    categorical_features: tuple[str, ...]
    categories: dict[str, tuple[str, ...]]
    explainer: shap.TreeExplainer


def latest_version(artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR) -> str:
    """The version ``LATEST`` points at.

    Raises:
        FileNotFoundError: When nothing has been trained in this checkout.
    """
    latest = Path(artifacts_dir) / LATEST_NAME
    if not latest.exists():
        raise FileNotFoundError(
            f"{latest} is missing — run `make train` to produce a model_version"
        )
    version = latest.read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError(f"{latest} is empty")
    return version


@lru_cache(maxsize=4)
def _load(artifacts_dir: str, version: str) -> ResidualModel:
    directory = Path(artifacts_dir) / version
    metadata_path = directory / "features.json"
    if not metadata_path.exists():
        raise FileNotFoundError(
            f"{metadata_path} is missing — run `make train` or pick an existing model_version"
        )
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    point = lgb.Booster(model_file=str(directory / "model_point.txt"))
    return ResidualModel(
        version=version,
        directory=directory,
        point=point,
        q05=lgb.Booster(model_file=str(directory / "model_q05.txt")),
        q95=lgb.Booster(model_file=str(directory / "model_q95.txt")),
        feature_names=tuple(metadata["feature_names"]),
        categorical_features=tuple(metadata["categorical_features"]),
        categories={name: tuple(values) for name, values in metadata["categories"].items()},
        explainer=shap.TreeExplainer(point),
    )


def load_model(
    version: str | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> ResidualModel:
    """Load (and cache) the artefact bundle for ``version``, defaulting to ``LATEST``."""
    return _load(str(Path(artifacts_dir)), version or latest_version(artifacts_dir))


def clear_cache() -> None:
    """Drop the cached bundles (tests, and after retraining in a long-lived process)."""
    _load.cache_clear()


def _code(categories: tuple[str, ...], value: str) -> float:
    """Category code for ``value``; ``-1`` for a value the model never saw (LightGBM's unknown)."""
    try:
        return float(categories.index(value))
    except ValueError:
        return -1.0


def feature_row(facts: ResidualFacts, model: ResidualModel) -> np.ndarray:
    """One feature vector in ``features.json`` order."""
    climate = str(facts.climate_zone)
    values: dict[str, float] = {
        "age_years": facts.age_years,
        "odometer_miles": facts.odometer_miles,
        "annual_miles": facts.annual_miles,
        "dcfc_share": facts.dcfc_share,
        "avg_parked_soc": facts.avg_parked_soc,
        "chemistry": _code(model.categories["chemistry"], facts.chemistry),
        "model": _code(model.categories["model"], facts.model),
    }
    for zone, column in CLIMATE_ONE_HOT.items():
        values[column] = 1.0 if climate == zone else 0.0

    missing = [name for name in model.feature_names if name not in values]
    if missing:
        raise ValueError(
            f"artefact {model.version} expects features this build cannot supply: "
            f"{', '.join(missing)}"
        )
    return np.asarray([[values[name] for name in model.feature_names]], dtype=float)


def _contributions(
    explainer: shap.TreeExplainer,
    row: np.ndarray,
    feature_names: tuple[str, ...],
) -> list[ShapContribution]:
    raw = explainer.shap_values(row)
    values = np.asarray(raw[0] if isinstance(raw, list) else raw)
    if values.ndim == 2:
        values = values[0]
    return [
        ShapContribution(
            feature=name, value=float(row[0, index]), contribution=float(values[index])
        )
        for index, name in enumerate(feature_names)
    ]


def predict(
    facts: ResidualFacts,
    model: ResidualModel | None = None,
    cfg: ReVoltConfig | None = None,
    *,
    version: str | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> ResidualPrediction:
    """Return ``(SoH_C, σ_C, shap_top)`` for one vehicle (CLAUDE.md §7.3).

    Args:
        facts: The §7.3 inputs.
        model: A loaded bundle; loaded from ``version``/``LATEST`` when omitted.
        cfg: The config (prior rate, ``z90``, ``sigma_c_floor``); loaded when omitted.
        version: Model version to load when ``model`` is not given.
        artifacts_dir: Artefact root, useful in tests and for a pinned deployment.

    Returns:
        :class:`~revolt_core.types.ResidualPrediction` — ``soh_c`` in SoH points, ``sigma_c``
        floored at ``sigma_c_floor``, and the top-:data:`TOP_FEATURES` signed SHAP effects,
        largest magnitude first.

    Raises:
        FileNotFoundError: If the artefacts have not been trained.
    """
    config = cfg or load_config()
    bundle = model or load_model(version=version, artifacts_dir=artifacts_dir)

    row = feature_row(facts, bundle)
    residual = float(bundle.point.predict(row)[0])
    q05 = float(bundle.q05.predict(row)[0])
    q95 = float(bundle.q95.predict(row)[0])

    prior = prior_soh(
        age_years=facts.age_years,
        dcfc_share=facts.dcfc_share,
        climate=facts.climate_zone,
        cfg=config,
    )
    soh_c = prior.soh0 + residual
    sigma_c = max((q95 - q05) / (2.0 * config.fusion.z90), config.residual.sigma_c_floor)

    ranked = sorted(
        _contributions(bundle.explainer, row, bundle.feature_names),
        key=lambda item: abs(item.contribution),
        reverse=True,
    )
    return ResidualPrediction(soh_c=soh_c, sigma_c=sigma_c, shap_top=tuple(ranked[:TOP_FEATURES]))
