"""Load the NASA PCoE cells from the local Kaggle CSV conversion.

    from eval.nasa.load_kaggle import load_cells

    cells = load_cells()                        # data/raw/nasa_pcoe/kaggle/cleaned_dataset/
    cells[0].charge_cycles[0]                   # one charge trace: V, A, °C, time
    cells[0].discharge_capacity                 # measured capacity per discharge cycle

Source: **NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion
(patrickfleith)** — not an official NASA download. Nothing here touches the network: the CSVs
have to be in place, and `uv run python -m eval.nasa.check_data` verifies them and writes the
provenance manifest.

Expected layout under the dataset directory::

    metadata.csv        type,start_time,ambient_temperature,battery_id,test_id,uid,filename,...
    data/00001.csv      one file per cycle (Voltage_measured, Current_measured, ..., Time)

The conversion differs from the original ``.mat`` files in ways this loader has to absorb:

* capacity lives in ``metadata.csv`` as a (string, empty for charge/impedance rows) column, not
  inside a discharge struct — and it is recomputed from each cycle's current trace, so it can
  differ from NASA's stored ``Capacity`` in the last digits;
* ``test_id`` counts 0..n-1 per cell across *all* cycle types, so ``cycle_index = test_id + 1``
  reproduces the 1-based numbering the estimator pairs charges and discharges on;
* ``start_time`` is a MATLAB date vector flattened to text, with some rows in scientific
  notation (``[2.0100e+03 7.0000e+00 ...]``) and fractional seconds.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = [
    "CELL_IDS",
    "DEFAULT_DATA_DIR",
    "METADATA_NAME",
    "Cell",
    "ChargeCycle",
    "DatasetError",
    "DatasetMissingError",
    "load_cell",
    "load_cells",
    "read_metadata",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "raw" / "nasa_pcoe" / "kaggle" / "cleaned_dataset"
METADATA_NAME = "metadata.csv"
CELL_IDS: tuple[str, ...] = ("B0005", "B0006", "B0007", "B0018")

MIN_CHARGE_ROWS = 10
"""Fewer positive-current samples than this cannot be a charge cycle."""

FULL_CHARGE_FRACTION = 0.5
"""A charge counts as full if it moves at least this share of the cell's largest charge.

The CSV conversion starts each cell with a partial top-off (B0005: 0.78 Ah against a full
1.88 Ah) that the original ``.mat`` files do not have. It carries no usable voltage→SOC
curve, so the loader drops partial charges instead of letting one become the calibration cycle.
"""

REQUIRED_COLUMNS: tuple[str, ...] = (
    "type",
    "start_time",
    "ambient_temperature",
    "battery_id",
    "test_id",
    "filename",
    "Capacity",
)
CHARGE_COLUMNS: tuple[str, ...] = (
    "Voltage_measured",
    "Current_measured",
    "Temperature_measured",
    "Time",
)


class DatasetError(RuntimeError):
    """The local copy is present but does not have the expected structure."""


class DatasetMissingError(DatasetError):
    """The local Kaggle copy is not where we expect it, or is incomplete."""


@dataclass(frozen=True)
class ChargeCycle:
    """One charge cycle: the raw trace plus the metadata needed to align it."""

    cell_id: str
    cycle_index: int
    ambient_c: float
    started_at: datetime | None
    time_s: np.ndarray
    voltage_v: np.ndarray
    current_a: np.ndarray
    temperature_c: np.ndarray


@dataclass(frozen=True)
class Cell:
    """One cell: its charge cycles and the measured discharge capacity per cycle."""

    cell_id: str
    path: Path
    charge_cycles: tuple[ChargeCycle, ...]
    discharge_capacity: pd.DataFrame


def _parse_start_time(value: object) -> datetime | None:
    """Parse a flattened MATLAB date vector, including the scientific-notation renderings."""
    parts = [part for part in re.split(r"[\s,\[\]]+", str(value).strip()) if part]
    if len(parts) < 6:
        return None
    try:
        numbers = [float(part) for part in parts[:6]]
    except ValueError:
        return None
    year, month, day, hour, minute, second = numbers
    if not 1900 <= year <= 2200:
        return None
    return datetime(
        int(year),
        min(max(int(month), 1), 12),
        min(max(int(day), 1), 31),
        min(max(int(hour), 0), 23),
        min(max(int(minute), 0), 59),
        min(max(int(round(second)), 0), 59),
    )


def read_metadata(dataset_dir: Path | None = None) -> pd.DataFrame:
    """Read ``metadata.csv``, adding ``capacity_ah``, ``cycle_index`` and ``started_at``."""
    directory = Path(dataset_dir) if dataset_dir is not None else DEFAULT_DATA_DIR
    path = directory / METADATA_NAME
    if not path.exists():
        raise DatasetMissingError(f"{path} does not exist")

    frame = pd.read_csv(path)
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise DatasetError(f"{path} is missing the columns {', '.join(missing)}")

    # Capacity is a string column with NaN on charge/impedance rows; make it numeric once.
    frame["capacity_ah"] = pd.to_numeric(frame["Capacity"], errors="coerce")
    frame["cycle_index"] = frame["test_id"].astype(int) + 1
    frame["started_at"] = frame["start_time"].map(_parse_start_time)
    return frame


def _charge_cycle(dataset_dir: Path, row: pd.Series) -> ChargeCycle:
    path = dataset_dir / "data" / str(row["filename"])
    if not path.exists():
        raise DatasetMissingError(f"{path} does not exist")

    frame = pd.read_csv(path)
    missing = [column for column in CHARGE_COLUMNS if column not in frame.columns]
    if missing:
        raise DatasetError(f"{path} is missing the columns {', '.join(missing)}")

    voltage = frame["Voltage_measured"].to_numpy(dtype=float)
    current = frame["Current_measured"].to_numpy(dtype=float)
    temperature = frame["Temperature_measured"].to_numpy(dtype=float)
    time_s = frame["Time"].to_numpy(dtype=float)
    if not voltage.size == current.size == time_s.size:
        raise DatasetError(
            f"{path} has mismatched arrays ({voltage.size}, {current.size}, {time_s.size})"
        )

    # A handful of files carry NaN timestamps; 50 µA of leakage is not a measurement either.
    valid = np.isfinite(voltage) & np.isfinite(current) & np.isfinite(time_s)
    if not valid.all():
        voltage, current = voltage[valid], current[valid]
        temperature, time_s = temperature[valid], time_s[valid]
    if voltage.size < 2:
        raise DatasetError(f"{path} has no usable rows")

    started = row["started_at"]
    return ChargeCycle(
        cell_id=str(row["battery_id"]),
        cycle_index=int(row["cycle_index"]),
        ambient_c=float(row["ambient_temperature"]),
        started_at=started if isinstance(started, datetime) else None,
        time_s=time_s,
        voltage_v=voltage,
        current_a=current,
        temperature_c=temperature,
    )


def _charge_ah(cycle: ChargeCycle) -> float:
    """Charge moved into the cell, in Ah (positive-current rows only)."""
    keep = cycle.current_a > 0.0
    if keep.sum() < 2:
        return 0.0
    return float(np.trapezoid(cycle.current_a[keep], cycle.time_s[keep]) / 3600.0)


def _drop_partial_charges(cell_id: str, charges: list[ChargeCycle]) -> list[ChargeCycle]:
    """Keep the full charges only — see :data:`FULL_CHARGE_FRACTION`."""
    if not charges:
        return charges
    moved = np.array([_charge_ah(cycle) for cycle in charges])
    reference = float(np.max(moved))
    kept: list[ChargeCycle] = []
    for cycle, ah in zip(charges, moved, strict=True):
        positive = int((cycle.current_a > 0.0).sum())
        if positive < MIN_CHARGE_ROWS or ah < FULL_CHARGE_FRACTION * reference:
            warnings.warn(
                f"{cell_id}: skipping partial charge at cycle_index {cycle.cycle_index} "
                f"({ah:.3f} Ah against a full {reference:.3f} Ah)",
                stacklevel=2,
            )
            continue
        kept.append(cycle)
    return kept


def load_cell(
    dataset_dir: Path | None = None,
    cell_id: str = "B0005",
    *,
    metadata: pd.DataFrame | None = None,
) -> Cell:
    """Load one cell (``B0005``, ``B0006``, ``B0007`` or ``B0018``) into a :class:`Cell`."""
    directory = Path(dataset_dir) if dataset_dir is not None else DEFAULT_DATA_DIR
    frame = metadata if metadata is not None else read_metadata(directory)
    rows = frame[frame["battery_id"] == cell_id].sort_values("test_id")
    if rows.empty:
        raise DatasetMissingError(f"{cell_id} does not appear in {directory / METADATA_NAME}")

    charges: list[ChargeCycle] = []
    for _, row in rows[rows["type"] == "charge"].iterrows():
        try:
            charges.append(_charge_cycle(directory, row))
        except (OSError, ValueError, DatasetError) as exc:
            warnings.warn(
                f"{cell_id}: skipping charge cycle at test_id {row['test_id']} "
                f"({row['filename']}): {exc}",
                stacklevel=2,
            )

    charges = _drop_partial_charges(cell_id, charges)

    discharges = rows[(rows["type"] == "discharge") & rows["capacity_ah"].notna()]
    if not charges:
        raise DatasetError(f"{cell_id}: no usable charge cycle in {directory / 'data'}")
    if discharges.empty:
        raise DatasetError(f"{cell_id}: no discharge capacity in {directory / METADATA_NAME}")

    capacity = pd.DataFrame(
        {
            "cell_id": cell_id,
            "cycle_index": discharges["cycle_index"].astype(int).to_numpy(),
            "capacity_ah": discharges["capacity_ah"].astype(float).to_numpy(),
            "ambient_c": discharges["ambient_temperature"].astype(float).to_numpy(),
            "started_at": pd.to_datetime(discharges["started_at"].to_numpy()),
        }
    )
    return Cell(
        cell_id=cell_id,
        path=directory,
        charge_cycles=tuple(charges),
        discharge_capacity=capacity,
    )


def load_cells(dataset_dir: Path | None = None) -> list[Cell]:
    """Load every cell in :data:`CELL_IDS` from the local Kaggle CSV copy."""
    directory = Path(dataset_dir) if dataset_dir is not None else DEFAULT_DATA_DIR
    metadata = read_metadata(directory)
    present = set(metadata["battery_id"].astype(str))
    missing = [cell_id for cell_id in CELL_IDS if cell_id not in present]
    if missing:
        raise DatasetMissingError(
            f"{directory / METADATA_NAME} has no rows for {', '.join(missing)}"
        )
    return [load_cell(directory, cell_id, metadata=metadata) for cell_id in CELL_IDS]
