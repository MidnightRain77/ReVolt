"""The §7.3 feature set, shared by training and the cohort/k fitting steps.

CLAUDE.md §7.3 fixes the feature list, so it is defined once here and exported with the
artefacts in ``features.json``: the serving path (``revolt_core.residual``) rebuilds the exact
same column order from that file rather than re-declaring the list, which is what keeps a
trained booster and its caller from silently drifting apart.

Feature vector, in order:

    age_years, odometer_miles, annual_miles, dcfc_share,
    climate_MILD, climate_HOT, climate_COLD,          (climate_zone, one-hot)
    avg_parked_soc, chemistry, model                   (LightGBM categoricals)

``model`` is the catalogue id (``ev_model_id``), not the display name, because that is the key
the cohort table and the per-model ``k`` are grouped by.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from revolt_core.config import load_config
from revolt_core.prior import prior_soh
from revolt_core.types import ClimateZone

__all__ = [
    "CLIMATE_COLUMNS",
    "FEATURE_NAMES",
    "CATEGORICAL_FEATURES",
    "ML_SERVICE_ROOT",
    "REPO_ROOT",
    "build_matrix",
    "categories_for",
    "load_vehicles",
    "prior_soh0",
    "residual_target",
]

ML_SERVICE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ML_SERVICE_ROOT.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "synthetic"
DEFAULT_ARTIFACTS_DIR = ML_SERVICE_ROOT / "artifacts"

CLIMATE_COLUMNS: dict[ClimateZone, str] = {
    ClimateZone.MILD: "climate_MILD",
    ClimateZone.HOT: "climate_HOT",
    ClimateZone.COLD: "climate_COLD",
}

FEATURE_NAMES: tuple[str, ...] = (
    "age_years",
    "odometer_miles",
    "annual_miles",
    "dcfc_share",
    *CLIMATE_COLUMNS.values(),
    "avg_parked_soc",
    "chemistry",
    "model",
)

#: Columns LightGBM treats as categorical (pandas ``category`` dtype in, integer codes out).
CATEGORICAL_FEATURES: tuple[str, ...] = ("chemistry", "model")

NUMERIC_COLUMNS: tuple[str, ...] = (
    "age_years",
    "odometer_miles",
    "annual_miles",
    "dcfc_share",
    "avg_parked_soc",
)


def load_vehicles(data_dir: Path | str = DEFAULT_DATA_DIR) -> pd.DataFrame:
    """Read ``vehicles.parquet`` — facts plus the hidden ``true_soh`` target.

    Raises:
        FileNotFoundError: If the fleet has not been generated yet.
    """
    path = Path(data_dir) / "vehicles.parquet"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing — run\n"
            "  uv run python -m simulator.generate_fleet --n 5000 --seed 42"
        )
    return pd.read_parquet(path)


def prior_soh0(vehicles: pd.DataFrame) -> pd.Series:
    """Return ``SoH_0`` per row: the §7.2 prior evaluated at each vehicle's own age and habits."""
    cfg = load_config()
    values = [
        prior_soh(
            age_years=float(row.age_years),
            dcfc_share=float(row.dcfc_share),
            climate=ClimateZone(row.climate_zone),
            cfg=cfg,
        ).soh0
        for row in vehicles.itertuples(index=False)
    ]
    return pd.Series(values, index=vehicles.index, name="soh0")


def residual_target(vehicles: pd.DataFrame) -> pd.Series:
    """The §7.3 learning target: ``true_SoH − SoH_0`` in SoH points."""
    return vehicles["true_soh"].astype(float) - prior_soh0(vehicles).astype(float)


def categories_for(vehicles: pd.DataFrame, column: str) -> list[str]:
    """The sorted category list for one categorical feature (fixed, so codes are stable)."""
    source = "ev_model_id" if column == "model" else column
    return sorted(str(value) for value in vehicles[source].unique())


def build_matrix(vehicles: pd.DataFrame, categories: dict[str, list[str]]) -> pd.DataFrame:
    """Build the §7.3 design matrix in :data:`FEATURE_NAMES` order.

    Args:
        vehicles: Rows with the columns §7.3 names (``ev_model_id`` supplies ``model``).
        categories: Category lists per categorical feature, as stored in ``features.json``.

    Returns:
        A frame whose categorical columns are pandas ``category`` dtype with exactly those
        categories; LightGBM turns them into the codes the serving path reproduces.
    """
    frame = pd.DataFrame(index=vehicles.index)
    for column in NUMERIC_COLUMNS:
        frame[column] = vehicles[column].astype(float).to_numpy()

    climate = vehicles["climate_zone"].astype(str)
    for zone, column in CLIMATE_COLUMNS.items():
        frame[column] = (climate == str(zone)).astype(float).to_numpy()

    for column in CATEGORICAL_FEATURES:
        source = "ev_model_id" if column == "model" else column
        frame[column] = pd.Categorical(
            vehicles[source].astype(str).to_numpy(), categories=categories[column]
        )

    return frame[list(FEATURE_NAMES)]
