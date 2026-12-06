"""§7.7 ``SoH_ref``: the cohort median the offer is measured against.

For every ``(model, age_year)`` cell we take the **median predicted** ``SoH_C`` over the cohort —
never the hidden ``true_SoH``, because the shipped offer must be reconstructible from what the
service actually knows. A cell with fewer than :data:`MIN_COHORT_SIZE` vehicles is too thin to
speak for itself, so it falls back to that model's overall median (still predictions, wider
population). ``cohort_ref.parquet`` records which rows are which in the ``source`` column.

Written by :mod:`training.pipeline` into the version directory.
"""

from __future__ import annotations

from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from training.features import FEATURE_NAMES, build_matrix

__all__ = [
    "MIN_COHORT_SIZE",
    "FALLBACK_SOURCE",
    "COHORT_SOURCE",
    "build_cohort",
    "cohort_predictions",
    "lookup_soh_ref",
]

MIN_COHORT_SIZE = 20
COHORT_SOURCE = "cohort"
FALLBACK_SOURCE = "model_fallback"


def cohort_predictions(
    matrix: pd.DataFrame,
    soh0: np.ndarray,
    model: lgb.Booster,
) -> np.ndarray:
    """``SoH_C = SoH_0 + residual_pred`` for every vehicle in ``matrix``."""
    return np.asarray(soh0, dtype=float) + model.predict(matrix)


def build_cohort(vehicles: pd.DataFrame, soh_c: np.ndarray) -> pd.DataFrame:
    """Median ``SoH_C`` per ``(model, age_year)``, with the model-level fallback applied.

    Args:
        vehicles: Fleet facts; ``ev_model_id`` and ``age_years`` are the grouping keys.
        soh_c: Predicted ``SoH_C`` per row of ``vehicles``, in the same order.

    Returns:
        One row per ``(ev_model_id, age_year)`` with ``soh_ref``, ``n_vehicles`` and ``source``.
    """
    frame = pd.DataFrame(
        {
            "model": vehicles["ev_model_id"].astype(str).to_numpy(),
            "age_year": np.floor(vehicles["age_years"].astype(float)).astype(int).to_numpy(),
            "soh_c": np.asarray(soh_c, dtype=float),
        }
    )
    model_median = frame.groupby("model")["soh_c"].median().rename("model_median")
    grouped = (
        frame.groupby(["model", "age_year"])["soh_c"]
        .agg(soh_ref="median", n_vehicles="size")
        .reset_index()
    )
    grouped = grouped.join(model_median, on="model")
    thin = grouped["n_vehicles"] < MIN_COHORT_SIZE
    grouped["source"] = np.where(thin, FALLBACK_SOURCE, COHORT_SOURCE)
    grouped["soh_ref"] = np.where(thin, grouped["model_median"], grouped["soh_ref"])
    grouped["soh_ref"] = grouped["soh_ref"].astype(float).round(4)
    return grouped[["model", "age_year", "soh_ref", "n_vehicles", "source"]].sort_values(
        ["model", "age_year"]
    )


def lookup_soh_ref(cohort: pd.DataFrame, model: str, age_years: float) -> float:
    """``SoH_ref`` for one vehicle: its cell if present, else that model's median row."""
    age_year = int(np.floor(age_years))
    cell = cohort[(cohort["model"] == model) & (cohort["age_year"] == age_year)]
    if not cell.empty:
        return float(cell["soh_ref"].iloc[0])
    rows = cohort[cohort["model"] == model]
    if rows.empty:
        raise KeyError(f"no cohort row for model {model!r}")
    return float(rows["soh_ref"].iloc[0])


def write_cohort(cohort: pd.DataFrame, directory: Path | str) -> Path:
    """Write ``cohort_ref.parquet`` into the artefact directory."""
    path = Path(directory) / "cohort_ref.parquet"
    cohort.to_parquet(path, index=False)
    return path


def load_cohort(directory: Path | str) -> pd.DataFrame:
    """Read ``cohort_ref.parquet`` back (used by the k fit and by later offer work)."""
    path = Path(directory) / "cohort_ref.parquet"
    frame = pd.read_parquet(path)
    missing = {"model", "age_year", "soh_ref"} - set(frame.columns)
    if missing:
        raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
    return frame


def matrix_for(vehicles: pd.DataFrame, categories: dict[str, list[str]]) -> pd.DataFrame:
    """Convenience: the §7.3 matrix for a fleet, in feature order."""
    return build_matrix(vehicles, categories)[list(FEATURE_NAMES)]
