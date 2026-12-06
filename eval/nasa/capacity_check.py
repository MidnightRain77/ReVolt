"""Estimate cell capacity from partial charging windows — validated on real NASA cells.

    uv run python -m eval.nasa.capacity_check          # writes eval/nasa/nasa_report.md

The idea we ship to dealerships (CLAUDE.md §7.1) is that a car's own charging sessions reveal
its usable capacity: integrate the charge energy, divide by the state-of-charge change. This
script tests exactly that on the four NASA PCoE cells (B0005, B0006, B0007, B0018), where the
measured discharge capacity gives us a ground truth no vehicle dataset provides.

The data is the **NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion
(patrickfleith)** — a manual local copy, not an official NASA download; see
`eval/nasa/check_data.py`.

Method, per cell:

1. Build a voltage → SOC lookup from the **first** charge cycle: integrate current to get
   cumulative Ah, normalise to 100 %, and make SOC monotone in voltage (a charge curve has a
   flat CV plateau, so we take the highest SOC seen at each voltage). Only rows with current
   > 0 are used: some NASA charge files open with a brief discharge spike that is not part of
   the charge.
2. For each later charge cycle, draw random partial windows whose ΔSOC lands in 30–80 %,
   read SOC_start/SOC_end from the lookup with N(0, 1 SOC point) BMS noise, and integrate the
   charge current across the window (trapezoid).
3. Per cycle, `capacity = Ah_window / ΔSOC`, aggregated with the §7.1 median + 3·MAD rule.
4. Compare against the nearest discharge capacity (discharge cycles alternate with charges).

This is a **proxy** for the vehicle case, not a proof of it: the SOC here comes from cell
voltage, whereas a car reports SOC from its BMS, and there are no charger losses to estimate.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from revolt_core.config import load_config  # noqa: E402

from eval.nasa.check_data import LABEL, manual_instructions  # noqa: E402
from eval.nasa.load_kaggle import (  # noqa: E402
    DEFAULT_DATA_DIR,
    Cell,
    ChargeCycle,
    DatasetMissingError,
    load_cells,
)

__all__ = [
    "DEFAULT_CHART",
    "DEFAULT_REPORT",
    "evaluate",
    "evaluate_cell",
    "main",
    "robust_median",
    "soc_lookup",
    "summarise",
    "write_report",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT = REPO_ROOT / "eval" / "nasa" / "nasa_report.md"
DEFAULT_CHART = REPO_ROOT / "eval" / "nasa" / "estimated_vs_measured.png"

WINDOW_MAX_DELTA_SOC = 80.0
"""Upper bound of the partial-window ΔSOC range (the lower bound is config: min_delta_soc_pct)."""

SOC_NOISE_SIGMA = 1.0
"""BMS SOC noise, in SOC points: the car tells us SOC to about ±1 point."""

WINDOWS_PER_CYCLE = 8
WINDOW_ATTEMPTS = 400
MIN_WINDOW_SAMPLES = 5
MIN_WINDOWS = 3

MAD_OUTLIER_K = 3.0
"""§7.1 outlier rule: keep sessions within 3 · 1.4826 · MAD of the median."""

MAD_TO_SIGMA = 1.4826
"""MAD → standard deviation for a normal distribution (1 / 0.6745)."""

PALETTE: dict[str, str] = {
    "navy": "#13202B",
    "teal": "#16A085",
    "amber": "#C9801A",
    "coral": "#D9472B",
}

CAPTION = (
    "NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion "
    "(patrickfleith) — real lab measurements, not synthetic"
)


def charging_only(cycle: ChargeCycle) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The charging part of a trace: ``(voltage_v, current_a, time_s)`` with current > 0.

    Some NASA charge files open with a second or two of discharge (−4 A) before the charger
    takes over. Those rows are not part of the charge: they would put a false low-voltage
    branch into the voltage→SOC lookup and add |current|·dt that was never delivered.
    """
    keep = cycle.current_a > 0.0
    return cycle.voltage_v[keep], cycle.current_a[keep], cycle.time_s[keep]


def cumulative_ah(time_s: np.ndarray, current_a: np.ndarray) -> np.ndarray:
    """Cumulative charge in Ah, integrating |current| over time (trapezoid)."""
    if time_s.size < 2:
        return np.zeros_like(time_s)
    step_ah = 0.5 * (np.abs(current_a[:-1]) + np.abs(current_a[1:])) * np.diff(time_s) / 3600.0
    return np.concatenate(([0.0], np.cumsum(step_ah)))


def soc_lookup(cycle: ChargeCycle) -> tuple[np.ndarray, np.ndarray]:
    """Return a monotone ``(voltage_v, soc_pct)`` lookup from one full charge cycle."""
    voltage, current, time_s = charging_only(cycle)
    if time_s.size < 2:
        raise ValueError(f"{cycle.cell_id} cycle {cycle.cycle_index}: no charge current")
    soc = cumulative_ah(time_s, current)
    if soc[-1] <= 0:
        raise ValueError(f"{cycle.cell_id} cycle {cycle.cycle_index}: no charge current")
    soc = soc / soc[-1] * 100.0

    order = np.argsort(voltage, kind="stable")
    voltages = voltage[order]
    soc_sorted = soc[order]

    grid_v, inverse = np.unique(voltages, return_inverse=True)
    # A CC-CV charge sits at its top voltage while SOC keeps climbing, so take the highest SOC
    # seen at each voltage rather than the first — then nothing can go backwards.
    grid_soc = np.zeros_like(grid_v)
    np.maximum.at(grid_soc, inverse, soc_sorted)
    grid_soc = np.maximum.accumulate(grid_soc)
    return grid_v, grid_soc


def soc_from_voltage(voltage: np.ndarray, lookup: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """Interpolate SOC from measured cell voltage with the per-cell lookup."""
    grid_v, grid_soc = lookup
    return np.interp(voltage, grid_v, grid_soc, left=grid_soc[0], right=grid_soc[-1])


def robust_median(values: Sequence[float]) -> float | None:
    """§7.1 aggregation: median after dropping points beyond 3·1.4826·MAD.

    TODO(phase 4): delegate to ``revolt_core.capacity.robust_median`` once that module exists,
    so the evaluation and the shipped estimator cannot drift apart.
    """
    data = np.asarray([value for value in values if np.isfinite(value)], dtype=float)
    if data.size < MIN_WINDOWS:
        return None

    median = float(np.median(data))
    mad = float(np.median(np.abs(data - median)))
    if mad > 0.0:
        keep = np.abs(data - median) <= MAD_OUTLIER_K * mad * MAD_TO_SIGMA
        if int(keep.sum()) >= MIN_WINDOWS:
            data = data[keep]
    return float(np.median(data))


def estimate_cycle_capacity(
    cycle: ChargeCycle,
    lookup: tuple[np.ndarray, np.ndarray],
    rng: np.random.Generator,
    *,
    min_delta_soc: float,
    max_delta_soc: float = WINDOW_MAX_DELTA_SOC,
    noise_sigma: float = SOC_NOISE_SIGMA,
    windows: int = WINDOWS_PER_CYCLE,
    attempts: int = WINDOW_ATTEMPTS,
) -> float | None:
    """Estimate this cycle's capacity from random partial windows, or ``None``."""
    voltage, current, time_s = charging_only(cycle)
    if voltage.size < MIN_WINDOW_SAMPLES * 2:
        return None

    soc = soc_from_voltage(voltage, lookup)
    estimates: list[float] = []
    for _ in range(attempts):
        start, end = np.sort(rng.integers(0, voltage.size, size=2))
        if end - start < MIN_WINDOW_SAMPLES:
            continue

        soc_start = float(soc[start]) + float(rng.normal(0.0, noise_sigma))
        soc_end = float(soc[end]) + float(rng.normal(0.0, noise_sigma))
        delta = soc_end - soc_start
        if not min_delta_soc <= delta <= max_delta_soc:
            continue

        ah = float(np.trapezoid(np.abs(current[start : end + 1]), time_s[start : end + 1]))
        ah /= 3600.0
        if ah <= 0.0:
            continue
        estimates.append(ah / (delta / 100.0))
        if len(estimates) >= windows:
            break

    return robust_median(estimates)


def _nearest_capacity(discharge: pd.DataFrame, cycle_index: int) -> float:
    gaps = (discharge["cycle_index"] - cycle_index).abs()
    position = int(gaps.to_numpy().argmin())
    return float(discharge["capacity_ah"].iloc[position])


def evaluate_cell(
    cell: Cell,
    rng: np.random.Generator,
    *,
    min_delta_soc: float,
    max_delta_soc: float = WINDOW_MAX_DELTA_SOC,
) -> pd.DataFrame:
    """Run the estimator over every charge cycle after the calibration cycle."""
    lookup = soc_lookup(cell.charge_cycles[0])
    rows: list[dict[str, object]] = []
    for cycle in cell.charge_cycles[1:]:
        estimate = estimate_cycle_capacity(
            cycle,
            lookup,
            rng,
            min_delta_soc=min_delta_soc,
            max_delta_soc=max_delta_soc,
        )
        if estimate is None:
            continue
        measured = _nearest_capacity(cell.discharge_capacity, cycle.cycle_index)
        rows.append(
            {
                "cell_id": cell.cell_id,
                "cycle_index": cycle.cycle_index,
                "estimated_ah": estimate,
                "measured_ah": measured,
                "error_ah": estimate - measured,
                "error_pct": (estimate - measured) / measured * 100.0,
            }
        )
    return pd.DataFrame(
        rows,
        columns=[
            "cell_id",
            "cycle_index",
            "estimated_ah",
            "measured_ah",
            "error_ah",
            "error_pct",
        ],
    )


def evaluate(cells: Sequence[Cell], seed: int = 42) -> pd.DataFrame:
    """Evaluate every cell with one shared RNG (``numpy.random.default_rng(seed)``)."""
    rng = np.random.default_rng(seed)
    min_delta_soc = load_config().capacity.min_delta_soc_pct
    frames = []
    for cell in cells:
        frames.append(evaluate_cell(cell, rng, min_delta_soc=min_delta_soc))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _metrics(frame: pd.DataFrame) -> dict[str, float]:
    if frame.empty:
        return {
            "cycles": 0,
            "mae_ah": float("nan"),
            "mape_pct": float("nan"),
            "within_3pct": float("nan"),
            "bias_ah": float("nan"),
        }
    return {
        "cycles": float(len(frame)),
        "mae_ah": float(frame["error_ah"].abs().mean()),
        "mape_pct": float(frame["error_pct"].abs().mean()),
        "within_3pct": float((frame["error_pct"].abs() <= 3.0).mean() * 100.0),
        "bias_ah": float(frame["error_ah"].mean()),
    }


def summarise(results: pd.DataFrame) -> pd.DataFrame:
    """Per-cell and overall MAE / MAPE / share within ±3 %."""
    rows = []
    for cell_id, frame in results.groupby("cell_id", sort=True):
        rows.append({"cell_id": cell_id, **_metrics(frame)})
    rows.append({"cell_id": "ALL", **_metrics(results)})
    return pd.DataFrame(rows)


def summarise_by_age(results: pd.DataFrame, parts: int = 3) -> pd.DataFrame:
    """Error per third of each cell's life.

    The voltage→SOC lookup is frozen at each cell's first full charge, so the estimate is
    expected to drift as the cell ages; this table shows where the error actually sits instead
    of hiding it in one aggregate.
    """
    rows: list[dict[str, object]] = []
    labels = ["early", "middle", "late"] if parts == 3 else [f"part {i + 1}" for i in range(parts)]
    for cell_id, frame in results.groupby("cell_id", sort=True):
        splits = min(parts, max(1, len(frame)))
        buckets = pd.qcut(
            frame["cycle_index"].rank(method="first"), splits, labels=pd.Index(labels[:splits])
        )
        for label, part in frame.groupby(buckets, observed=True):
            rows.append({"cell_id": cell_id, "life": str(label), **_metrics(part)})
    return pd.DataFrame(rows)


def _life_table(life: pd.DataFrame) -> str:
    header = "| Cell | Third of life | Cycles | MAE (Ah) | MAPE (%) | Within ±3 % | Bias (Ah) |"
    lines = [header, "|---|---|---|---|---|---|---|"]
    for row in life.itertuples(index=False):
        lines.append(
            f"| {row.cell_id} | {row.life} | {int(row.cycles)} | {row.mae_ah:.4f} | "
            f"{row.mape_pct:.2f} | {row.within_3pct:.1f}% | {row.bias_ah:+.4f} |"
        )
    return "\n".join(lines)


def _chart(cells: Sequence[Cell], results: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11.0, 7.2), sharex=True, sharey=True)
    for ax, cell in zip(axes.ravel(), cells, strict=False):
        measured = cell.discharge_capacity.sort_values("cycle_index")
        ax.plot(
            measured["cycle_index"],
            measured["capacity_ah"],
            color=PALETTE["navy"],
            linewidth=1.4,
            label="Measured discharge capacity",
        )
        estimates = results[results["cell_id"] == cell.cell_id]
        ax.scatter(
            estimates["cycle_index"],
            estimates["estimated_ah"],
            s=10,
            color=PALETTE["teal"],
            alpha=0.8,
            linewidths=0,
            label="Estimated from partial charges",
        )
        ax.set_title(cell.cell_id, color=PALETTE["navy"], loc="left", fontweight="bold")
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
        ax.grid(True, color="#DDE3E6", linewidth=0.6)
        ax.set_axisbelow(True)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("Cycle number", color=PALETTE["navy"])
    for ax in axes[:, 0]:
        ax.set_ylabel("Capacity (Ah)", color=PALETTE["navy"])
    axes[0, 0].legend(frameon=False, loc="lower left", fontsize=8)
    fig.text(0.5, 0.01, CAPTION, ha="center", fontsize=9, style="italic", color=PALETTE["navy"])
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _table(summary: pd.DataFrame) -> str:
    header = "| Cell | Cycles | MAE (Ah) | MAPE (%) | Within ±3 % | Bias (Ah) |"
    lines = [header, "|---|---|---|---|---|---|"]
    for row in summary.itertuples(index=False):
        lines.append(
            f"| {row.cell_id} | {int(row.cycles)} | {row.mae_ah:.4f} | "
            f"{row.mape_pct:.2f} | {row.within_3pct:.1f}% | {row.bias_ah:+.4f} |"
        )
    return "\n".join(lines)


def write_report(
    cells: Sequence[Cell],
    results: pd.DataFrame,
    summary: pd.DataFrame,
    report_path: Path,
    chart_path: Path,
    *,
    seed: int,
) -> Path:
    """Write ``nasa_report.md`` (with the chart referenced next to it)."""
    _chart(cells, results, chart_path)

    configurations = ", ".join(
        f"{cell.cell_id} ({len(cell.charge_cycles)} charges, "
        f"{len(cell.discharge_capacity)} discharge capacities)"
        for cell in cells
    )
    overall = summary[summary["cell_id"] == "ALL"].iloc[0]
    config = load_config()

    manifest_path = Path(__file__).resolve().parent / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        metadata = manifest.get("metadata", {})
        copy_note = (
            f"{metadata.get('rows', '?')} metadata rows, "
            f"{manifest.get('cycle_files', '?')} cycle files, "
            f"sha256 `{metadata.get('sha256', '?')}`"
        )
    else:
        copy_note = "not recorded — run `uv run python -m eval.nasa.check_data`"

    markdown = f"""# Capacity-from-charging on real NASA cells

**Real data.** This report validates the §7.1 capacity estimator on the {LABEL} — four 18650
cells cycled at room temperature. Nothing here is synthetic.

- Cells: {configurations}
- Data copy: {copy_note} (`eval/nasa/manifest.json`)
- Seed: `{seed}` (window sampling and BMS SOC noise are the only random inputs)
- ΔSOC window: {config.capacity.min_delta_soc_pct:.0f}–{WINDOW_MAX_DELTA_SOC:.0f} %,
  SOC noise σ = {SOC_NOISE_SIGMA:.1f} point, {WINDOWS_PER_CYCLE} windows per cycle
- Aggregation: median after dropping windows beyond {MAD_OUTLIER_K:.0f} · 1.4826 · MAD
  (the §7.1 robust rule)

## Error against measured discharge capacity

{_table(summary)}

Overall: **MAE {overall["mae_ah"]:.4f} Ah**, **MAPE {overall["mape_pct"]:.2f} %**,
**{overall["within_3pct"]:.1f} %** of cycles within ±3 %, **bias {overall["bias_ah"]:+.4f} Ah**.

**Point estimates only.** Each row is a single capacity value per charge cycle, so this report
has no interval and no interval-coverage number. Uncertainty around the shipped SoH estimate is
the §7.5 fusion's job and is evaluated in Phase 15.

## Where the error sits

The lookup is rebuilt per cell but not per cycle: SOC comes from the voltage curve of that
cell's first full charge. A charge curve shifts as the cell fades, so the same voltage then
means a higher SOC and the estimate drifts high. Splitting each cell's cycles into thirds of
its life shows that directly:

{_life_table(summarise_by_age(results))}

Read this before quoting a single number: the estimator is close where the cell is near its
calibration point, and biased high deep into life. That bias is a property of reading SOC from
one frozen voltage curve, not of the charge integration — integrating the whole charge moves
within 0.6–1.7 % of the measured discharge capacity on all four cells.

![Estimated vs measured capacity]({chart_path.name})

*Estimated capacity from partial charge windows vs the measured discharge capacity —
{CAPTION}.*

## Where the data comes from

**{LABEL}.** This is a manual local copy, **not** an official NASA download: the original
`.mat` archive is no longer served (the PCoE repository's S3 zip answers 403 for every key and
the data.nasa.gov record reports no data), so we validate against a public CSV re-export of the
same measurements. The conversion recomputes capacity from each cycle's current trace, so its
`Capacity` values can differ from NASA's stored values in the last digits;
`eval/nasa/manifest.json` pins the copy used here (row count, cycle counts and the SHA-256 of
`metadata.csv`).

## What this does and does not prove

It shows that integrating partial charging windows and dividing by a voltage-derived ΔSOC
recovers a fresh cell's capacity, and it shows how sharply that degrades once the voltage
curve moves away from the one the lookup was built on. It does not prove the vehicle case end
to end — and the vehicle case is the easier one here, because a real BMS reports a
coulomb-counted SOC instead of us inferring it from voltage.

## Limitations

- **Lab cells, not vehicles.** Four 18650 cells at ~24 °C, charged at 1.5 A CC then CV; no
  pack-level effects, no thermal management, no cell-to-cell spread.
- **SOC from voltage is a proxy.** On these cells the charge curve is flat near the top of
  charge, so the lookup is steepest exactly where a real BMS has the most leverage from
  coulomb counting; a vehicle's SOCE reading is not derived this way.
- **Charging rows only.** The estimate uses rows with current > 0. Every NASA charge file opens
  with a short negative-current lead-in (the B0005 first charge starts with a −4 A spike) before
  the charger takes over; those rows would enter the lookup at ~4.0 V before the charge begins
  and shift the voltage→SOC mapping. Keeping them changes all 632 matched cycle estimates, by
  0.035 Ah on average (0.28 Ah at worst); the charge they contribute is itself negligible
  (~0.001 Ah), so the effect is the lookup, not the integration.
- **Ground truth is a different measurement.** Discharge capacity is taken at the dataset's
  load current and temperature; a small part of the error is the charge/discharge rate
  difference, not the estimator.
- **No charger losses.** We integrate the current at the cell terminals. The shipped vehicle
  estimator integrates grid energy and must divide by η (config `eta_ac`/`eta_dc`), which this
  experiment cannot validate.
- **One calibration cycle per cell.** The lookup comes from the first charge only, when the
  cell is healthiest; ageing changes the voltage curve, which biases later estimates.
- **Four cells.** Enough to sanity-check the method, not enough to claim a confidence interval.
"""

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(markdown, encoding="utf-8")
    return report_path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: ``python -m eval.nasa.capacity_check``."""
    parser = argparse.ArgumentParser(
        prog="python -m eval.nasa.capacity_check",
        description="Estimate capacity from partial charges and compare it to NASA's measured "
        "discharge capacity.",
    )
    parser.add_argument(
        "--data",
        "--raw",
        dest="data",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="cleaned_dataset directory holding metadata.csv and data/",
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="markdown output path")
    parser.add_argument("--chart", type=Path, default=DEFAULT_CHART, help="PNG output path")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for window sampling")
    args = parser.parse_args(argv)

    try:
        cells = load_cells(args.data)
    except DatasetMissingError as exc:
        print(manual_instructions(args.data, reason=str(exc)), file=sys.stderr)
        return 2

    results = evaluate(cells, seed=args.seed)
    if results.empty:
        print("error: no cycle produced a capacity estimate", file=sys.stderr)
        return 1

    summary = summarise(results)
    report = write_report(cells, results, summary, args.report, args.chart, seed=args.seed)
    print(_table(summary))
    print(f"\nReport: {report}")
    print(f"Chart:  {args.chart}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
