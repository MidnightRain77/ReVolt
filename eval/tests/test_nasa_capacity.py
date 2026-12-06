"""Tests for the NASA-cell capacity validation.

The real dataset is 574 MB of CSVs and is not committed, so these tests build a tiny
``cleaned_dataset/`` in a temp directory with the *same* layout the Kaggle conversion uses:
a ``metadata.csv`` index and one ``data/NNNNN.csv`` per cycle, charge files carrying
Voltage/Current/Temperature/Time. That exercises the loader, the estimator and the manifest
writer without touching the network or pretending the fixture is real data.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eval.nasa import capacity_check, check_data
from eval.nasa.load_kaggle import Cell, DatasetMissingError, load_cell, load_cells

CHARGE_COLUMNS = [
    "Voltage_measured",
    "Current_measured",
    "Temperature_measured",
    "Current_charge",
    "Voltage_charge",
    "Time",
]
DISCHARGE_COLUMNS = [
    "Voltage_measured",
    "Current_measured",
    "Temperature_measured",
    "Current_load",
    "Voltage_load",
    "Time",
]
METADATA_COLUMNS = [
    "type",
    "start_time",
    "ambient_temperature",
    "battery_id",
    "test_id",
    "uid",
    "filename",
    "Capacity",
    "Re",
    "Rct",
]


def _charge_trace(capacity_ah: float, *, samples: int = 240) -> pd.DataFrame:
    """A CC charge that moves 0→100 % SOC in ``capacity_ah`` at a constant 1.5 A."""
    soc = np.linspace(0.0, 100.0, samples)
    voltage = 3.9 + 0.3 * (soc / 100.0) + 0.05 * (soc / 100.0) ** 3
    time_s = capacity_ah * (soc / 100.0) / 1.5 * 3600.0
    return pd.DataFrame(
        {
            "Voltage_measured": voltage,
            "Current_measured": np.full_like(soc, 1.5),
            "Temperature_measured": np.full_like(soc, 24.0),
            "Current_charge": np.full_like(soc, 1.5),
            "Voltage_charge": voltage,
            "Time": time_s,
        }
    )


def _discharge_trace(capacity_ah: float, *, samples: int = 50) -> pd.DataFrame:
    time_s = np.linspace(0.0, 3000.0, samples)
    return pd.DataFrame(
        {
            "Voltage_measured": np.linspace(4.2, 3.0, samples),
            "Current_measured": np.full(samples, -2.0),
            "Temperature_measured": np.full(samples, 24.0),
            "Current_load": np.full(samples, -2.0),
            "Voltage_load": np.linspace(4.2, 3.0, samples),
            "Time": time_s,
        }
    )


def _with_discharge_spike(trace: pd.DataFrame) -> pd.DataFrame:
    """Prepend the brief −4 A discharge some NASA charge files start with."""
    spike = pd.DataFrame(
        {
            "Voltage_measured": [3.873, 3.479],
            "Current_measured": [-0.0012, -4.0303],
            "Temperature_measured": [24.65, 24.66],
            "Current_charge": [0.0, -4.036],
            "Voltage_charge": [0.003, 1.57],
            "Time": [0.0, 2.532],
        }
    )
    return pd.concat([spike, trace], ignore_index=True)


def _write_dataset(
    directory: Path,
    cell_ids: tuple[str, ...] = ("B0005",),
    capacities: list[float] | None = None,
) -> Path:
    """Write a minimal ``cleaned_dataset/`` (metadata.csv + data/*.csv) and return it."""
    capacities = capacities if capacities is not None else [1.85, 1.80, 1.75]
    data_dir = directory / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    uid = 0  # uid counts every cycle of the whole dataset, not per cell
    for cell_id in cell_ids:
        for index, capacity in enumerate(capacities):
            for kind in ("charge", "discharge"):
                test_id = 2 * index + (0 if kind == "charge" else 1)
                uid += 1
                filename = f"{uid:05d}.csv"
                if kind == "charge":
                    trace = _charge_trace(capacity_ah=capacity)
                    if index == 0:
                        trace = _with_discharge_spike(trace)
                else:
                    trace = _discharge_trace(capacity_ah=capacity)
                trace.to_csv(data_dir / filename, index=False)
                rows.append(
                    {
                        "type": kind,
                        "start_time": "[2008. 1. 2. 0. 0. 0.]",
                        "ambient_temperature": 24,
                        "battery_id": cell_id,
                        "test_id": test_id,
                        "uid": uid,
                        "filename": filename,
                        "Capacity": float(capacity) if kind == "discharge" else None,
                        "Re": None,
                        "Rct": None,
                    }
                )

    pd.DataFrame(rows, columns=METADATA_COLUMNS).to_csv(directory / "metadata.csv", index=False)
    return directory


@pytest.fixture()
def fixture_cell(tmp_path: Path) -> Cell:
    return load_cell(_write_dataset(tmp_path), "B0005")


def test_loader_reads_charge_and_discharge_cycles(fixture_cell: Cell) -> None:
    assert fixture_cell.cell_id == "B0005"
    assert len(fixture_cell.charge_cycles) == 3
    assert len(fixture_cell.discharge_capacity) == 3
    assert fixture_cell.discharge_capacity["capacity_ah"].tolist() == [1.85, 1.80, 1.75]

    # test_id counts every cycle type, so 0..5 becomes the .mat-style 1-based cycle number.
    assert [cycle.cycle_index for cycle in fixture_cell.charge_cycles] == [1, 3, 5]
    assert fixture_cell.discharge_capacity["cycle_index"].tolist() == [2, 4, 6]

    first = fixture_cell.charge_cycles[0]
    assert first.voltage_v.size == first.current_a.size == first.time_s.size
    assert first.ambient_c == 24.0
    assert first.started_at is not None
    assert (first.current_a > 0).any()


def test_loader_parses_scientific_notation_timestamps(tmp_path: Path) -> None:
    dataset = _write_dataset(tmp_path)
    metadata = pd.read_csv(dataset / "metadata.csv", dtype=str)
    metadata.loc[0, "start_time"] = "[2.0080e+03 1.0000e+00 2.0000e+00 0.0000e+00 0.0000e+00 0.0]"
    metadata.to_csv(dataset / "metadata.csv", index=False)

    cell = load_cell(dataset, "B0005")
    assert cell.charge_cycles[0].started_at is not None
    assert cell.charge_cycles[0].started_at.year == 2008


def test_loader_skips_an_unreadable_cycle_file(tmp_path: Path) -> None:
    dataset = _write_dataset(tmp_path)
    (dataset / "data" / "00003.csv").write_text("not,a,charge,file\n1,2,3,4\n", encoding="utf-8")

    with pytest.warns(UserWarning, match="skipping charge cycle"):
        cell = load_cell(dataset, "B0005")

    assert len(cell.charge_cycles) == 2


def test_loader_drops_a_partial_charge(tmp_path: Path) -> None:
    """The CSV conversion opens each cell with a top-off; it must not become the lookup."""
    dataset = _write_dataset(tmp_path)
    # Replace the first charge with a short partial one (0.4 Ah against a full 1.85 Ah).
    _charge_trace(capacity_ah=0.4, samples=60).to_csv(dataset / "data" / "00001.csv", index=False)

    with pytest.warns(UserWarning, match="skipping partial charge"):
        cell = load_cell(dataset, "B0005")

    assert [cycle.cycle_index for cycle in cell.charge_cycles] == [3, 5]


def test_charging_only_drops_the_discharge_spike(fixture_cell: Cell) -> None:
    cycle = fixture_cell.charge_cycles[0]
    assert (cycle.current_a < 0).any()  # the fixture does start with the −4 A spike

    voltage, current, time_s = capacity_check.charging_only(cycle)
    assert np.all(current > 0.0)
    assert voltage.size == cycle.voltage_v.size - 2 == time_s.size


def test_soc_lookup_is_monotone_and_spans_full_soc(fixture_cell: Cell) -> None:
    grid_v, grid_soc = capacity_check.soc_lookup(fixture_cell.charge_cycles[0])
    assert np.all(np.diff(grid_v) > 0)
    assert np.all(np.diff(grid_soc) >= 0)
    assert grid_soc[0] == pytest.approx(0.0, abs=1.0)
    assert grid_soc[-1] == pytest.approx(100.0, abs=0.5)
    # The spike sits at 3.48 V; had it entered the lookup the grid would start there.
    assert grid_v[0] == pytest.approx(3.9)


def test_estimator_recovers_the_charge_capacity(fixture_cell: Cell) -> None:
    rng = np.random.default_rng(0)
    results = capacity_check.evaluate_cell(fixture_cell, rng, min_delta_soc=30.0)
    assert len(results) == 2  # the first cycle calibrates the lookup
    # Cycles 2 and 3 move 1.80 Ah and 1.75 Ah; the estimator must recover both.
    assert results["estimated_ah"].to_numpy() == pytest.approx([1.80, 1.75], rel=0.05)
    assert results["error_pct"].abs().max() < 5.0


def test_robust_median_drops_the_outlier() -> None:
    values = [1.85, 1.84, 1.86, 1.85, 9.0]
    assert capacity_check.robust_median(values) == pytest.approx(1.85, abs=0.02)


def test_robust_median_needs_three_windows() -> None:
    assert capacity_check.robust_median([1.85, 9.0]) is None


def test_missing_dataset_exits_with_instructions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = capacity_check.main(
        [
            "--data",
            str(tmp_path / "absent"),
            "--report",
            str(tmp_path / "report.md"),
            "--chart",
            str(tmp_path / "chart.png"),
        ]
    )
    assert code == 2
    captured = capsys.readouterr()
    assert "metadata.csv" in captured.err
    assert str(tmp_path / "absent") in captured.err
    assert "kaggle.com" in captured.err.lower()


def test_missing_dataset_raises_from_loader(tmp_path: Path) -> None:
    with pytest.raises(DatasetMissingError):
        load_cells(tmp_path)


def test_report_is_written_with_metrics(tmp_path: Path) -> None:
    dataset = _write_dataset(tmp_path / "dataset", ("B0006",), [1.85, 1.82, 1.79])
    cell = load_cell(dataset, "B0006")
    rng = np.random.default_rng(7)
    results = capacity_check.evaluate_cell(cell, rng, min_delta_soc=30.0)
    summary = capacity_check.summarise(results)
    report = capacity_check.write_report(
        [cell],
        results,
        summary,
        tmp_path / "nasa_report.md",
        tmp_path / "chart.png",
        seed=7,
    )

    text = report.read_text(encoding="utf-8")
    assert "Real data" in text
    assert "MAE" in text
    assert "Limitations" in text
    assert "via Kaggle CSV conversion (patrickfleith)" in text
    assert "**not** an official NASA download" in text
    assert "Point estimates only" in text
    assert (tmp_path / "chart.png").exists()
    assert "ALL" in summary["cell_id"].tolist()


def test_check_data_writes_both_manifests(tmp_path: Path) -> None:
    dataset = _write_dataset(tmp_path / "cleaned_dataset", ("B0005", "B0006", "B0007", "B0018"))
    manifest_path = tmp_path / "MANIFEST.json"
    copy_path = tmp_path / "manifest.json"

    code = check_data.main(
        [
            "--data",
            str(dataset),
            "--manifest",
            str(manifest_path),
            "--copy",
            str(copy_path),
        ]
    )
    assert code == 0

    payload = json.loads(copy_path.read_text(encoding="utf-8"))
    assert payload["metadata"]["rows"] == 24
    assert payload["cycle_files"] == 24
    assert payload["cells"]["B0005"] == {"charge": 3, "discharge": 3}
    assert len(payload["metadata"]["sha256"]) == 64
    assert manifest_path.read_text(encoding="utf-8") == copy_path.read_text(encoding="utf-8")


def test_check_data_missing_folder_exits_with_instructions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = check_data.main(
        [
            "--data",
            str(tmp_path / "absent"),
            "--manifest",
            str(tmp_path / "MANIFEST.json"),
            "--copy",
            str(tmp_path / "manifest.json"),
        ]
    )
    assert code == 2
    captured = capsys.readouterr()
    assert "metadata.csv" in captured.err
    assert "kaggle.com" in captured.err.lower()
    assert not (tmp_path / "MANIFEST.json").exists()
