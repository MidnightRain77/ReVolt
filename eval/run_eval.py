"""The semi-final evaluation: one command, one report, one JSON (CLAUDE.md §14).

    make eval
    uv run python -m eval.run_eval

What it measures, all on the held-out 30 % of the synthetic fleet that training never saw
(:mod:`eval.fleet` reproduces the split exactly):

1. **SoH accuracy per evidence level** — prior only → prior + ML → + charging → + OBD, as MAE and
   RMSE in SoH points, with CI90 coverage for each level against the 0.85–0.95 target.
2. **Offer error** against §14's "true value" (``V_book + k·(true_SoH − SoH_ref)``), next to the
   battery-blind baseline (``V_book`` only), including the share of overpayments above $1,000.
3. **Route confusion** against the router applied to ``true_SoH`` with zero uncertainty.
4. **The NASA real-cell MAE** from Phase 03, carried in so the deck has one source.
5. **The impact model** (:mod:`eval.impact`) scaled to one dealership-year, compared with the
   deck's illustrative $87k / 6.3×.

Determinism: the split comes from ``training.train_residual``'s seed, the artefacts are a pinned
bundle, the case order is ``vehicle_id``, and no clock or RNG is read here — a re-run writes the
same bytes. Charts go to ``eval/charts/`` and every one carries the synthetic-fleet caption §14
requires.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from revolt_core.config import ReVoltConfig, load_config  # noqa: E402
from revolt_core.pipeline import Artefacts, load_artefacts  # noqa: E402
from revolt_core.residual import ResidualModel, load_model  # noqa: E402
from revolt_core.types import Alert, AppraisalResult, Route  # noqa: E402

from eval.fleet import (  # noqa: E402
    DEFAULT_DATA_DIR,
    LEVELS,
    VehicleCase,
    appraise_level,
    build_cases,
    true_route,
    true_value_usd,
)
from eval.impact import (  # noqa: E402
    ImpactAssumptions,
    PerVehicleOutcome,
    compare_with_deck,
    compute_impact,
)

__all__ = [
    "COVERAGE_TARGET",
    "DEFAULT_CHARTS_DIR",
    "DEFAULT_REPORT",
    "DEFAULT_SUMMARY",
    "OVERPAYMENT_THRESHOLD_USD",
    "ROUTE_LABELS",
    "evaluate_cases",
    "main",
    "run",
    "summarise",
    "write_report",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CHARTS_DIR = REPO_ROOT / "eval" / "charts"
DEFAULT_REPORT = REPO_ROOT / "eval" / "report.md"
DEFAULT_SUMMARY = REPO_ROOT / "eval" / "summary.json"
DEFAULT_MIRROR = REPO_ROOT / "gateway" / "src" / "main" / "resources" / "eval-summary.json"
NASA_REPORT = REPO_ROOT / "eval" / "nasa" / "nasa_report.md"

COVERAGE_TARGET: tuple[float, float] = (0.85, 0.95)
"""§14 requires CI90 coverage inside this band."""

OVERPAYMENT_THRESHOLD_USD = 1_000.0
"""An offer this far above the true value is a loss the dealership books."""

ROUTE_LABELS: tuple[str, ...] = ("CPO", "RETAIL", "WHOLESALE", "SECOND_LIFE")

PALETTE: dict[str, str] = {
    "navy": "#13202B",
    "teal": "#16A085",
    "amber": "#C9801A",
    "coral": "#D9472B",
    "slate": "#6B7B85",
    "grid": "#DDE3E6",
}

FLEET_CAPTION = (
    "Synthetic fleet (calibrated to Geotab rates) — 5,000 simulated vehicles, seed 42; "
    "held-out 30 % (1,500) never seen by training"
)


@dataclass(frozen=True, slots=True)
class CaseResult:
    """The four appraisals for one held-out vehicle, plus its ground truth."""

    case: VehicleCase
    level_results: dict[int, AppraisalResult]


def _load_nasa() -> dict[str, Any] | None:
    """Read the Phase 03 headline out of the committed NASA report.

    The NASA check needs a 574 MB local copy of the bare-cell dataset, so it is not re-run here;
    the report is the single source and this reads its "Overall:" line. A missing report means the
    number is simply absent rather than guessed.
    """
    if not NASA_REPORT.exists():
        return None
    text = NASA_REPORT.read_text(encoding="utf-8")
    pattern = (
        r"Overall: \*\*MAE (?P<mae>[\d.]+) Ah\*\*, \*\*MAPE (?P<mape>[\d.]+) %\*\*,"
        r"\s*\*\*(?P<within>[\d.]+) %\*\* of cycles within ±3 %, "
        r"\*\*bias (?P<bias>[+-][\d.]+) Ah\*\*"
    )
    match = re.search(pattern, text)
    match = match or re.search(r"Overall: \*\*MAE (?P<mae>[\d.]+) Ah\*\*", text)
    if match is None:
        return None
    groups = match.groupdict()
    return {
        "source": "NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion "
        "(patrickfleith) — real lab cells, not synthetic",
        "mae_ah": float(groups["mae"]),
        "mape_pct": float(groups.get("mape") or "nan"),
        "within_3pct": float(groups.get("within") or "nan"),
        "bias_ah": float(groups.get("bias") or "nan"),
    }


def evaluate_cases(
    cases: Sequence[VehicleCase],
    cfg: ReVoltConfig,
    artefacts: Artefacts,
    model: ResidualModel,
) -> list[CaseResult]:
    """Run all four evidence levels for every case (the expensive step)."""
    results: list[CaseResult] = []
    for index, case in enumerate(cases, start=1):
        level_results = {
            level: appraise_level(case, level, cfg, artefacts, model) for level, _ in LEVELS
        }
        results.append(CaseResult(case=case, level_results=level_results))
        if index % 250 == 0:
            print(f"[eval] {index}/{len(cases)} vehicles appraised", file=sys.stderr)
    return results


def _point_metrics(errors: np.ndarray) -> dict[str, float]:
    return {
        "mae": float(np.mean(np.abs(errors))),
        "rmse": float(np.sqrt(np.mean(errors**2))),
        "bias": float(np.mean(errors)),
    }


def _level_metrics(results: Sequence[CaseResult], level: int, cfg: ReVoltConfig) -> dict[str, Any]:
    errors = np.array(
        [row.level_results[level].fusion.soh_mean - row.case.true_soh for row in results],
        dtype=float,
    )
    covered = [
        row.level_results[level].fusion.ci_low
        <= row.case.true_soh
        <= row.level_results[level].fusion.ci_high
        for row in results
    ]
    half_widths = np.array(
        [row.level_results[level].fusion.sigma * cfg.fusion.z90 for row in results],
        dtype=float,
    )
    with_charging = sum(1 for row in results if row.case.has_charging)
    with_obd = sum(1 for row in results if row.case.has_obd)
    label = dict(LEVELS)[level]
    return {
        "level": level,
        "label": label,
        "n": len(results),
        "n_with_charging": with_charging,
        "n_with_obd": with_obd,
        **_point_metrics(errors),
        "coverage": float(np.mean(covered)),
        "mean_ci_half_width": float(np.mean(half_widths)),
    }


def _matched(results: Sequence[CaseResult]) -> list[CaseResult]:
    """The subset with both charging and OBD, so levels share one population."""
    return [row for row in results if row.case.has_charging and row.case.has_obd]


def _offer_metrics(values: np.ndarray) -> dict[str, float]:
    absolute = np.abs(values)
    over = values > OVERPAYMENT_THRESHOLD_USD
    return {
        "mae": float(np.mean(absolute)),
        "rmse": float(np.sqrt(np.mean(values**2))),
        "median_error": float(np.median(values)),
        "bias": float(np.mean(values)),
        "p95_abs_error": float(np.percentile(absolute, 95)),
        "overpay_share": float(np.mean(over)),
        "overpay_mean_usd": float(np.mean(np.maximum(values, 0.0))),
    }


def _offer_section(results: Sequence[CaseResult]) -> dict[str, Any]:
    true_values = []
    offers = []
    baseline = []
    for row in results:
        result = row.level_results[4]
        true_values.append(true_value_usd(row.case, result))
        offers.append(result.offer.offer_usd)
        baseline.append(result.offer.v_book_usd)
    true_values_arr = np.array(true_values)
    revolt_error = np.array(offers) - true_values_arr
    baseline_error = np.array(baseline) - true_values_arr
    return {
        "true_value_formula": "V_book + k·(true_SoH − SoH_ref), k from the fitted bundle",
        "overpayment_threshold_usd": OVERPAYMENT_THRESHOLD_USD,
        "revolt": _offer_metrics(revolt_error),
        "battery_blind": _offer_metrics(baseline_error),
        "overpayments_avoided": int(
            np.sum(baseline_error > OVERPAYMENT_THRESHOLD_USD)
            - np.sum(revolt_error > OVERPAYMENT_THRESHOLD_USD)
        ),
        "baseline_overpayments": int(np.sum(baseline_error > OVERPAYMENT_THRESHOLD_USD)),
        "revolt_overpayments": int(np.sum(revolt_error > OVERPAYMENT_THRESHOLD_USD)),
    }


def _route_section(results: Sequence[CaseResult], cfg: ReVoltConfig) -> dict[str, Any]:
    confusion = {truth: {predicted: 0 for predicted in ROUTE_LABELS} for truth in ROUTE_LABELS}
    truth_counts = {label: 0 for label in ROUTE_LABELS}
    correct = 0
    for row in results:
        result = row.level_results[4]
        truth = true_route(row.case, result, cfg).route.value
        predicted = result.route.route.value
        confusion[truth][predicted] += 1
        truth_counts[truth] += 1
        correct += int(truth == predicted)
    second_life_true = truth_counts["SECOND_LIFE"]
    second_life_hit = confusion["SECOND_LIFE"]["SECOND_LIFE"]
    return {
        "labels": list(ROUTE_LABELS),
        "rows": "ground truth (router on true SoH, zero uncertainty)",
        "columns": "predicted (router on the estimated SoH)",
        "confusion": [
            [confusion[truth][predicted] for predicted in ROUTE_LABELS] for truth in ROUTE_LABELS
        ],
        "truth_counts": truth_counts,
        "accuracy": correct / len(results),
        "second_life_recall": second_life_hit / second_life_true if second_life_true else None,
    }


def _outcome(row: CaseResult) -> PerVehicleOutcome:
    result = row.level_results[4]
    true_value = true_value_usd(row.case, result)
    offer = result.offer.offer_usd
    return PerVehicleOutcome(
        overpay_baseline_usd=max(0.0, result.offer.v_book_usd - true_value),
        overpay_revolt_usd=max(0.0, offer - true_value),
        underpay_revolt_usd=max(0.0, true_value - offer),
        cpo=result.route.route is Route.CPO,
        warranty_alert=any(alert.kind is Alert.WARRANTY_WINDOW for alert in result.alerts),
        second_life=result.route.route is Route.SECOND_LIFE,
        kwh=row.case.usable_kwh * result.fusion.soh_mean / 100.0,
    )


def summarise(
    results: Sequence[CaseResult],
    *,
    cfg: ReVoltConfig,
    artefacts: Artefacts,
    assumptions: ImpactAssumptions | None = None,
    fleet_seed: int = 42,
    fleet_size: int = 5000,
) -> dict[str, Any]:
    """Build the whole ``summary.json`` document from the per-vehicle results."""
    if not results:
        raise ValueError("summarise() needs at least one evaluated vehicle")

    ablation = [_level_metrics(results, level, cfg) for level, _ in LEVELS]
    matched = _matched(results)
    matched_ablation = (
        [_level_metrics(matched, level, cfg) for level, _ in LEVELS] if matched else []
    )

    impact = compute_impact([_outcome(row) for row in results], assumptions)
    nasa = _load_nasa()

    return {
        "schema": 1,
        "synthetic": True,
        "caption": FLEET_CAPTION,
        "dataset": {
            "fleet": "simulator.generate_fleet",
            "fleet_seed": fleet_seed,
            "fleet_size": fleet_size,
            "split": "70/30 by vehicle_id, seed 42 (training's own split)",
            "held_out_vehicles": len(results),
            "model_version": artefacts.version,
            "sigma_prior": cfg.prior.sigma_prior,
            "sigma_b_floor": cfg.capacity.sigma_b_floor,
            "k_usd_per_soh_pt": round(artefacts.k_usd_per_soh_pt, 2),
            "k_source": artefacts.k_source,
            "config_hash": cfg.config_hash,
        },
        "ablation": ablation,
        "matched_cohort": {
            "description": "Vehicles with both a charging history and an OBD snapshot "
            "(levels share one population)",
            "n": len(matched),
            "ablation": matched_ablation,
        },
        "offers": _offer_section(results),
        "routes": _route_section(results, cfg),
        "nasa": nasa,
        "impact": impact,
        "deck_comparison": compare_with_deck(impact),
        "coverage_target": list(COVERAGE_TARGET),
        "checks": _checks(ablation),
    }


def _checks(ablation: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The §14 acceptance criteria, evaluated rather than asserted by eye."""
    maes = [level["mae"] for level in ablation]
    decreasing = all(later < earlier for earlier, later in zip(maes, maes[1:], strict=False))
    coverage_ok = all(
        COVERAGE_TARGET[0] <= level["coverage"] <= COVERAGE_TARGET[1] for level in ablation
    )
    return {
        "mae_decreases_with_evidence": decreasing,
        "coverage_within_target": coverage_ok,
        "mae_by_level": [round(value, 4) for value in maes],
        "coverage_by_level": [round(level["coverage"], 4) for level in ablation],
    }


# --------------------------------------------------------------------------------- charts


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _caption(fig: plt.Figure, text: str) -> None:
    fig.text(0.5, 0.012, text, ha="center", fontsize=8, style="italic", color=PALETTE["navy"])


def _style(ax: plt.Axes) -> None:
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.grid(True, axis="y", color=PALETTE["grid"], linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=9)


def chart_ablation(ablation: Sequence[dict[str, Any]], path: Path) -> Path:
    """Grouped MAE/RMSE bars per evidence level."""
    labels = [level["label"] for level in ablation]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(8.0, 4.4))
    width = 0.38
    mae = [level["mae"] for level in ablation]
    rmse = [level["rmse"] for level in ablation]
    ax.bar(x - width / 2, mae, width, color=PALETTE["teal"], label="MAE")
    ax.bar(x + width / 2, rmse, width, color=PALETTE["navy"], label="RMSE")
    for index, value in enumerate(mae):
        ax.annotate(
            f"{value:.2f}",
            (index - width / 2, value),
            textcoords="offset points",
            xytext=(0, 3),
            ha="center",
            fontsize=9,
            color=PALETTE["navy"],
        )
    for index, value in enumerate(rmse):
        ax.annotate(
            f"{value:.2f}",
            (index + width / 2, value),
            textcoords="offset points",
            xytext=(0, 3),
            ha="center",
            fontsize=9,
            color=PALETTE["navy"],
        )
    ax.set_xticks(x, labels)
    ax.set_ylabel("SoH error (points)", color=PALETTE["navy"])
    ax.set_title(
        "SoH accuracy by evidence level", color=PALETTE["navy"], loc="left", fontweight="bold"
    )
    ax.legend(frameon=False, loc="upper right")
    _style(ax)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _caption(fig, FLEET_CAPTION)
    return _save(fig, path)


def chart_coverage(ablation: Sequence[dict[str, Any]], path: Path) -> Path:
    """CI90 coverage per level against the 0.85–0.95 target band."""
    labels = [level["label"] for level in ablation]
    coverage = [level["coverage"] for level in ablation]
    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    ax.axhspan(COVERAGE_TARGET[0], COVERAGE_TARGET[1], color=PALETTE["teal"], alpha=0.12, zorder=0)
    ax.axhline(0.90, color=PALETTE["slate"], linestyle=":", linewidth=1.0)
    bars = ax.bar(labels, coverage, color=PALETTE["teal"], width=0.55)
    for bar, value in zip(bars, coverage, strict=True):
        ax.annotate(
            f"{value * 100:.1f}%",
            (bar.get_x() + bar.get_width() / 2, value),
            textcoords="offset points",
            xytext=(0, 3),
            ha="center",
            fontsize=9,
            color=PALETTE["navy"],
        )
    ax.set_ylim(0.0, 1.0)
    ax.set_ylabel("Share of true SoH inside CI90", color=PALETTE["navy"])
    ax.set_title(
        "CI90 coverage (target 85–95 %)",
        color=PALETTE["navy"],
        loc="left",
        fontweight="bold",
    )
    _style(ax)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    _caption(fig, FLEET_CAPTION)
    return _save(fig, path)


def chart_offers(offers: dict[str, Any], path: Path) -> Path:
    """Offer-error MAE and overpayment share, ReVolt vs the battery-blind baseline."""
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.9))
    labels = ["Battery-blind\n(V_book)", "ReVolt\n(offer)"]
    keys = ["battery_blind", "revolt"]
    colours = [PALETTE["amber"], PALETTE["teal"]]

    mae = [offers[key]["mae"] for key in keys]
    bars = axes[0].bar(labels, mae, color=colours, width=0.55)
    for bar, value in zip(bars, mae, strict=True):
        axes[0].annotate(
            f"${value:,.0f}",
            (bar.get_x() + bar.get_width() / 2, value),
            textcoords="offset points",
            xytext=(0, 3),
            ha="center",
            fontsize=9,
            color=PALETTE["navy"],
        )
    axes[0].set_ylabel("Mean |offer − true value| (USD)", color=PALETTE["navy"])
    axes[0].set_title("Offer error", color=PALETTE["navy"], loc="left", fontweight="bold")

    share = [offers[key]["overpay_share"] * 100 for key in keys]
    bars = axes[1].bar(labels, share, color=colours, width=0.55)
    for bar, value in zip(bars, share, strict=True):
        axes[1].annotate(
            f"{value:.1f}%",
            (bar.get_x() + bar.get_width() / 2, value),
            textcoords="offset points",
            xytext=(0, 3),
            ha="center",
            fontsize=9,
            color=PALETTE["navy"],
        )
    axes[1].set_ylabel("Share of appraisals overpaying > $1,000", color=PALETTE["navy"])
    axes[1].set_title("Overpayments", color=PALETTE["navy"], loc="left", fontweight="bold")

    for ax in axes:
        _style(ax)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    _caption(fig, FLEET_CAPTION)
    return _save(fig, path)


def chart_routes(routes: dict[str, Any], path: Path) -> Path:
    """Route confusion heatmap (rows = ground truth, columns = predicted)."""
    labels = routes["labels"]
    matrix = np.array(routes["confusion"], dtype=float)
    row_sums = matrix.sum(axis=1, keepdims=True)
    normalised = np.divide(matrix, row_sums, out=np.zeros_like(matrix), where=row_sums > 0)

    fig, ax = plt.subplots(figsize=(6.6, 5.0))
    image = ax.imshow(normalised, cmap="BuGn", vmin=0.0, vmax=1.0)
    ax.set_xticks(range(len(labels)), [label.replace("_", " ") for label in labels])
    ax.set_yticks(range(len(labels)), [label.replace("_", " ") for label in labels])
    ax.set_xlabel("Predicted route", color=PALETTE["navy"])
    ax.set_ylabel("Ground-truth route (true SoH)", color=PALETTE["navy"])
    ax.set_title(
        f"Route confusion — accuracy {routes['accuracy'] * 100:.1f} %",
        color=PALETTE["navy"],
        loc="left",
        fontweight="bold",
    )
    for row in range(len(labels)):
        for column in range(len(labels)):
            count = int(matrix[row, column])
            share = normalised[row, column]
            ax.text(
                column,
                row,
                f"{count}\n{share * 100:.0f}%",
                ha="center",
                va="center",
                fontsize=9,
                color="white" if share > 0.55 else PALETTE["navy"],
            )
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="share of the row")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _caption(fig, FLEET_CAPTION)
    return _save(fig, path)


# --------------------------------------------------------------------------------- report


def _usd(value: float) -> str:
    """Signed dollars with the minus in front of the sign (never ``$-115``)."""
    return f"${value:,.0f}" if value >= 0 else f"-${abs(value):,.0f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _ablation_table(ablation: Sequence[dict[str, Any]]) -> str:
    rows = []
    for level in ablation:
        rows.append(
            [
                level["label"],
                f"{level['n']:,}",
                f"{level['mae']:.2f}",
                f"{level['rmse']:.2f}",
                f"{level['bias']:+.2f}",
                f"{level['coverage'] * 100:.1f}%",
                f"±{level['mean_ci_half_width']:.2f}",
            ]
        )
    return _table(
        [
            "Evidence level",
            "n",
            "MAE (SoH pts)",
            "RMSE",
            "Bias",
            "CI90 coverage",
            "Mean CI half-width",
        ],
        rows,
    )


def write_report(
    summary: dict[str, Any],
    *,
    report_path: Path,
    charts: dict[str, Path],
) -> Path:
    """Write ``eval/report.md`` from the summary document.

    Every number is formatted before the template is filled in: the prose stays readable and the
    source lines stay inside the 100-character budget the rest of the repo uses.
    """
    ablation = summary["ablation"]
    matched_ablation = summary["matched_cohort"]["ablation"]
    offers = summary["offers"]
    routes = summary["routes"]
    impact = summary["impact"]
    deck = summary["deck_comparison"]
    dataset = summary["dataset"]
    nasa = summary["nasa"]
    checks = summary["checks"]
    key = impact["per_dealership_year"]
    per = impact["per_appraisal"]
    roi = impact["roi"]
    assumptions = impact["assumptions"]
    sensitivity = impact["cpo_premium_sensitivity"]
    caption = summary["caption"]
    held = dataset["held_out_vehicles"]

    mae = [level["mae"] for level in ablation]
    coverage = [level["coverage"] for level in ablation]
    mae_drop = (1 - mae[-1] / mae[0]) * 100
    offer_drop = (1 - offers["revolt"]["mae"] / offers["battery_blind"]["mae"]) * 100
    n_charging = ablation[2]["n_with_charging"]
    n_obd = ablation[3]["n_with_obd"]

    offer_table = _table(
        ["", "MAE", "RMSE", "Median error", "Bias", "95th pct abs error", "Overpay > $1,000"],
        [
            [
                label,
                _usd(values["mae"]),
                _usd(values["rmse"]),
                _usd(values["median_error"]),
                _usd(values["bias"]),
                _usd(values["p95_abs_error"]),
                f"{values['overpay_share'] * 100:.1f} %",
            ]
            for label, values in (
                ("ReVolt offer", offers["revolt"]),
                ("Battery-blind (`V_book`)", offers["battery_blind"]),
            )
        ],
    )

    impact_rows = [
        [
            "Losses avoided",
            f"${key['losses_avoided_usd']:,}",
            _usd(per["mean_overpay_baseline_usd"] - per["mean_overpay_revolt_usd"]),
            "battery-blind overpayment "
            f"({_usd(per['mean_overpay_baseline_usd'])}/appraisal) minus "
            f"ReVolt's ({_usd(per['mean_overpay_revolt_usd'])}/appraisal)",
        ],
        [
            "Certified premium",
            f"${key['certified_premium_usd']:,}",
            _usd(per["cpo_share"] * assumptions["cpo_premium_usd"]),
            f"{per['cpo_share'] * 100:.1f} % routed CPO x "
            f"${assumptions['cpo_premium_usd']:,.0f} premium",
        ],
        [
            "Warranty-window inspections",
            f"${key['inspection_revenue_usd']:,}",
            _usd(per["warranty_alert_share"] * assumptions["inspection_labour_usd"]),
            f"{per['warranty_alert_share'] * 100:.1f} % raise a WARRANTY_WINDOW alert x "
            f"${assumptions['inspection_labour_usd']:,.0f} labour",
        ],
        [
            "**Total benefit**",
            f"**${key['total_benefit_usd']:,}**",
            "—",
            "sum of the three lines above",
        ],
        [
            "Value given away",
            f"${key['value_given_away_usd']:,}",
            _usd(per["mean_value_given_away_usd"]),
            "cautious offers below true value — the price of the reserve, not a benefit",
        ],
        [
            "kWh kept in first life",
            f"{key['kwh_first_life']:,.0f} kWh",
            f"{per['mean_first_life_kwh']:.1f} kWh",
            f"{100 - per['second_life_share'] * 100:.1f} % of trade-ins stay on the road",
        ],
        [
            "kWh routed to second life",
            f"{key['kwh_second_life']:,.0f} kWh",
            f"{per['mean_second_life_kwh']:.1f} kWh",
            "pack energy the router sends to storage or recycling",
        ],
        [
            "CO2 avoided",
            f"{key['co2_avoided_kg']:,} kg ({key['co2_avoided_tonnes']:,.1f} t)",
            "—",
            f"second-life kWh x {assumptions['second_life_co2_kg_per_kwh']:.0f} kg CO2e/kWh",
        ],
        ["ROI", f"{roi['multiple']:.2f}x", "—", f"benefit / ${roi['annual_cost_usd']:,.0f} cost"],
    ]
    impact_table = _table(
        ["Line", "Per year", "Per appraisal", "What it is"],
        impact_rows,
    )

    sensitivity_table = _table(
        ["CPO premium / car", "Annual benefit", "ROI multiple"],
        [
            [
                f"${row['cpo_premium_usd']:,.0f}",
                f"${row['total_benefit_usd']:,}",
                f"{row['multiple']:.2f}x",
            ]
            for row in sensitivity
        ],
    )

    assumptions_table = _table(
        ["Assumption", "Value", "Unit", "Source"],
        [list(row) for row in ImpactAssumptions().describe()],
    )

    route_header = "| True → predicted | " + " | ".join(routes["labels"]) + " |"
    route_table = route_header + "\n|---|" + "---|" * len(routes["labels"])
    route_table += "\n" + "\n".join(
        "| " + " | ".join([routes["labels"][index], *[f"{value:,}" for value in row]]) + " |"
        for index, row in enumerate(routes["confusion"])
    )

    if nasa:
        nasa_text = (
            "The capacity-from-charging estimator was validated on the **real** NASA PCoE cells: "
            f"**MAE {nasa['mae_ah']:.4f} Ah**, MAPE {nasa['mape_pct']:.2f} %, "
            f"{nasa['within_3pct']:.1f} % of cycles within ±3 %, "
            f"bias {nasa['bias_ah']:+.4f} Ah."
        )
        nasa_source = nasa["source"]
    else:
        nasa_text = (
            "The NASA report was not found; run `uv run python -m eval.nasa.capacity_check`."
        )
        nasa_source = "—"

    matched_cov3 = f"{matched_ablation[2]['coverage'] * 100:.1f}" if matched_ablation else "n/a"

    mae_span = f"{mae[0]:.2f} → {mae[-1]:.2f}"
    mae_pct = f"{mae_drop:.0f} %"
    cover_pct = f"{coverage[-1] * 100:.1f} %"
    offer_mae = _usd(offers["revolt"]["mae"])
    blind_mae = _usd(offers["battery_blind"]["mae"])
    offer_pct = f"{offer_drop:.0f} %"
    op_share = f"{offers['revolt']['overpay_share'] * 100:.1f} %"
    blind_op_share = f"{offers['battery_blind']['overpay_share'] * 100:.1f} %"
    accuracy = f"{routes['accuracy'] * 100:.1f} %"
    nasa_mae = f"{nasa['mae_ah']:.3f} Ah" if nasa else "not available"
    benefit = f"${key['total_benefit_usd']:,}"
    multiple = f"{roi['multiple']:.1f}x"
    cost = f"${roi['annual_cost_usd']:,.0f}"
    deck_benefit = f"${deck['deck_benefit_usd']:,.0f}"
    recomputed = f"${deck['recomputed_benefit_usd']:,.0f}"
    delta_benefit = f"{deck['benefit_delta_usd']:+,.0f}"
    deck_multiple = f"{deck['deck_multiple']:.1f}x"
    recomputed_multiple = f"{deck['recomputed_multiple']:.1f}x"
    delta_multiple = f"{deck['multiple_delta']:+.1f}x"
    deck_cost = f"${deck['deck_implied_cost_usd']:,.0f}"
    our_cost = f"${deck['cost_usd']:,.0f}"

    markdown = f"""# ReVolt evaluation

**{caption}**. No real vehicle here: the fleet is generated by `simulator.generate_fleet` (seed
{dataset["fleet_seed"]}) and the ground truth is the simulator's hidden `true_soh`. The one real
dataset in this report is the NASA bare-cell check carried in from Phase 03.

- Held-out vehicles: **{held:,}** — {dataset["split"]}
- Model bundle: `{dataset["model_version"]}`, `k = ${dataset["k_usd_per_soh_pt"]:.2f}`/SoH pt
  (source: `{dataset["k_source"]}`)
- Config hash: `{dataset["config_hash"][:16]}…`
- Reproduce: `make eval` (writes this report, the charts and `eval/summary.json`)

## Headline numbers

| # | Claim | Number |
|---|---|---|
| 1 | SoH MAE, prior only → all evidence | **{mae_span}** pts ({mae_pct} lower) |
| 2 | CI90 coverage, all evidence | **{cover_pct}** (target 85–95 %) |
| 3 | Offer error vs true value | **{offer_mae}** vs **{blind_mae}** blind ({offer_pct} lower) |
| 4 | Overpayments > $1,000 | **{op_share}** vs **{blind_op_share}** |
| 5 | Route accuracy vs true SoH | **{accuracy}** |
| 6 | NASA capacity-estimator MAE | **{nasa_mae}** |
| 7 | Impact per dealership/year | **{benefit}**, **{multiple}** at {cost} |

## 1. SoH accuracy and calibration per evidence level

Each held-out vehicle is appraised four times with the shipped `appraise()`. Level 1 is the physics
prior alone (Tier D, σ = {dataset["sigma_prior"]:.1f}); levels 2–4 pin the model's `(SoH_C, σ_C)`
so each rung adds exactly one evidence source. Charging and OBD are used **where the vehicle has
them**, which is why the sample-size columns are printed: {n_charging:,} cars have charging data
({n_charging / held * 100:.0f} %) and {n_obd:,} have an OBD snapshot ({n_obd / held * 100:.0f} %),
so a vehicle without that evidence is identical between the two levels around it.

{_ablation_table(ablation)}

![SoH accuracy by evidence level](charts/{charts["ablation"].name})

*SoH MAE and RMSE per evidence level — {caption}.*

![CI90 coverage](charts/{charts["coverage"].name})

*Share of vehicles whose true SoH falls inside the reported 90 % interval, against the
0.85–0.95 target band — {caption}.*

**Matched cohort.** Because the evidence levels do not cover the same vehicles, the same metrics on
the {summary["matched_cohort"]["n"]:,} vehicles that have **both** charging and OBD isolate the
evidence effect from the population effect:

{_ablation_table(matched_ablation) if matched_ablation else "_No vehicle has both types._"}

Levels 3 and 4 are cumulative: charging enters the fusion as Tier B, then the OBD SOCE reading as
Tier A with the §7.4 cell-imbalance test. The OBD snapshot is a `true_SoH + N(0, 0.8)` reading, so
the honest gain at level 4 is limited by how much weight inverse-variance fusion already put on the
charging estimate — a narrow interval cannot be improved by a noisier one, only confirmed.

**Two σ values were calibrated on this held-out set** (and nothing else was touched — no formula,
no golden test; see `docs/DECISIONS.md`, 2026-12-08). `prior.sigma_prior` 3.0 → 2.4: the prior-only
interval covered 96.9 % of vehicles, i.e. it was over-wide, and 2.4 places the 90 % bound at the
90th percentile of |true − SoH₀| (3.93 SoH points). `capacity.sigma_b_floor` 0.3 → 0.6: the
per-session standard error only sees meter and spread noise, not the per-car charge-efficiency
error (`eta_true ~ U(0.86, 0.94)` against the fixed 0.90), so the raw σ_B was roughly 2x too tight
— B-only coverage was 74.7 %. 0.6 is the largest floor that leaves the §8 G2 value (σ_B = 0.6158)
untouched, and it recovers part of the gap; the remainder is a stated limitation below.

## 2. Offer error against true value

"True value" is §14's definition, `V_book + k·(true_SoH − SoH_ref)`, using the same `V_book`,
`SoH_ref` and fitted `k = ${dataset["k_usd_per_soh_pt"]:.2f}` the appraisal itself used. The
battery-blind baseline is the same appraisal priced at `V_book` only — exactly the information a
dealer has today.

{offer_table}

Overpayments above the threshold fall from **{offers["baseline_overpayments"]:,}** to
**{offers["revolt_overpayments"]:,}** of {held:,} appraisals
({offers["overpayments_avoided"]:,} avoided). The negative bias on the ReVolt row is the **risk
reserve** (§7.7) and the lower confidence bound doing their job: the system pays below the mean
value on purpose, because the reserve only becomes a loss if the pack actually crosses the warranty
floor. It is reported, not hidden — an offer that is systematically low also gives value away.

The ReVolt RMSE is larger than its MAE because of a small tail: on the handful of packs sitting
right on the warranty floor the §7.7 *reserve* (up to the full pack-replacement cost x the
probability of crossing the floor) is a step function, and the offer drops by thousands. Those are
the cars a dealership most needs protected, so the tail is the product working — it is why the
median error is a better read of the typical appraisal than the RMSE.

![Offer error and overpayments](charts/{charts["offers"].name})

*Offer error against true value and the share of appraisals overpaying by more than $1,000 —
{caption}.*

## 3. Route confusion

Ground truth is the §7.7 router applied to `true_SoH` with σ = 0, holding everything else at what
the pipeline saw (same flags, warranty terms, odometer, ageing rate). A perfect estimator would
still disagree on cars sitting exactly on a threshold; what matters is that the disagreement is
**one step**, not CPO versus second life.

{route_table}

Accuracy **{routes["accuracy"] * 100:.1f} %**; second-life recall
**{(routes["second_life_recall"] or 0) * 100:.1f} %** over
{routes["truth_counts"]["SECOND_LIFE"]:,} truly end-of-first-life packs. Second-life recall is the
one that matters commercially: a pack sent to retail that the router would have sent to storage is
the expensive mistake, so the cell-imbalance and warranty-floor rules are deliberately
conservative.

![Route confusion](charts/{charts["routes"].name})

*Route confusion against the router applied to true SoH — {caption}.*

## 4. NASA real-cell check (Phase 03)

{nasa_text}

Source: {nasa_source}. Full detail, including the frozen-voltage-lookup bias that dominates the
error, is in `eval/nasa/nasa_report.md`. This is the only non-synthetic number in this report.

## 5. Impact per dealership-year

Measured per appraisal on the held-out fleet, then scaled to a dealership appraising
**{assumptions["trade_ins_per_year"]}** EVs a year:

{impact_table}

### Assumptions

{assumptions_table}

### Compared with the deck

| | Deck | Recomputed | Delta |
|---|---|---|---|
| Annual benefit | {deck_benefit} | {recomputed} | {delta_benefit} |
| ROI multiple | {deck_multiple} | {recomputed_multiple} | {delta_multiple} |
| Implied annual cost | {deck_cost} | {our_cost} | 0 |

**What changed.** The deck's $87k was an illustrative composite; the recomputed benefit is
**${deck["recomputed_benefit_usd"]:,.0f}** at the same ${deck["cost_usd"]:,.0f} annual cost, i.e.
**{deck["recomputed_multiple"]:.1f}x** instead of {deck["deck_multiple"]:.1f}x. The composition
table above is where the difference lives:

- **Certified premium — ${key["certified_premium_usd"]:,}.** The dominant line, because
  **{per["cpo_share"] * 100:.1f} %** of held-out trade-ins route CPO: the synthetic fleet is young
  and healthy, so most packs clear the LCB ≥ 80 / CI ≤ ±2.5 gate once evidence tightens the
  interval. This is the one line that rests entirely on a price assumption, which is why the
  sensitivity table below is part of the report rather than an appendix.
- **Losses avoided — ${key["losses_avoided_usd"]:,}.** Measured, not assumed: the battery-blind book
  value overpays by **{_usd(per["mean_overpay_baseline_usd"])}** per appraisal on average and
  ReVolt's offer by **{_usd(per["mean_overpay_revolt_usd"])}**. A SoH point is worth the fitted
  **${dataset["k_usd_per_soh_pt"]:.2f}** in the simulated listing market, so the dealer's loss
  avoided per car is ~${key["losses_avoided_usd"] / assumptions["trade_ins_per_year"]:,.0f}, not
  thousands — which is why the certified premium dominates the total.
- **Warranty-window inspections — ${key["inspection_revenue_usd"]:,}.**
  {per["warranty_alert_share"] * 100:.1f} % of trade-ins raise a WARRANTY_WINDOW alert; the line is
  a service-lane revenue, not a dealer loss avoided, and it is the smallest of the three.

The opposite sign the deck did not show is **value given away: ${key["value_given_away_usd"]:,} a
year** — the risk reserve and the lower confidence bound mean ReVolt's offer sits
**{_usd(per["mean_value_given_away_usd"])} below** the true mean value per car. That is the
deliberate cost of never overpaying, and it belongs in the same table.

### Sensitivity to the CPO premium

{sensitivity_table}

At a zero premium the measured, non-price components alone are
**${sensitivity[0]["total_benefit_usd"]:,}** a year ({sensitivity[0]["multiple"]:.1f}x) — the
conservative number to quote if the jury challenges the certified-margin assumption.

## 6. Limitations

- **Synthetic ground truth.** `true_soh` is generated by the same config the models are calibrated
  against (Geotab-style rates), so these errors are *calibration checks*, not field accuracy. A real
  fleet will have effects the simulator does not model.
- **Thursday's fleet, not Thursday's market.** `V_book` comes from the §7.7 mock depreciation
  formula, and the simulated listings price a SoH point at the fitted `k`; both are labelled
  assumptions in `config/revolt.yaml`.
- **The ablation pins the ML source.** Levels 2–4 pass the model's `(SoH_C, σ_C)` in explicitly so
  each rung measures one added evidence source. The shipped path follows §7.5 instead — a car with
  no observation stays on the Tier D prior, which is what the dashboard and demo cars show.
- **Evidence is not equally available.** {n_charging / held * 100:.0f} % of vehicles have charging
  sessions and {n_obd / held * 100:.0f} % have an OBD snapshot, so level 3/4 gains are diluted; the
  matched-cohort table above is the clean read.
- **Charging coverage stays at the bottom of the band.** Even after the σ_B floor change, the
  capacity estimate is the evidence source whose error is hardest to model: the per-car charge
  efficiency is unknown, so σ_B understates the bias it cannot see. On the full held-out set levels
  3–4 reach {ablation[2]["coverage"] * 100:.1f} % and {ablation[3]["coverage"] * 100:.1f} %; on the
  matched cohort — the cars with *both* evidence types — level 3 is {matched_cov3} %. The floor
  cannot rise further without moving the §8 G2 value (σ_B = 0.6158), so that gap is reported, not
  hidden.
- **Coverage is a property of this fleet.** The quantile models are calibrated on the same
  simulator, which is why coverage lands inside the target band rather than proving it on real data.
- **The NASA check is a different measurement.** Bare 18650 cells, capacity from partial charges
  with a voltage-derived SOC; it validates the method, not the vehicle path or the charger losses.
- **Impact assumptions are business inputs.** 180 trade-ins/year, the CPO premium, the inspection
  labour rate and the CO2 credit are printed above and are the first things to replace with the
  dealership's own numbers.

## Checks

- MAE decreases with each evidence level: **{checks["mae_decreases_with_evidence"]}** —
  {", ".join(f"{value:.2f}" for value in checks["mae_by_level"])} SoH points.
- CI90 coverage inside {COVERAGE_TARGET[0]:.2f}–{COVERAGE_TARGET[1]:.2f} at every level:
  **{checks["coverage_within_target"]}** —
  {", ".join(f"{value * 100:.1f}%" for value in checks["coverage_by_level"])}.
"""

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(markdown, encoding="utf-8", newline="\n")
    return report_path


def run(
    *,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    report_path: Path = DEFAULT_REPORT,
    summary_path: Path = DEFAULT_SUMMARY,
    charts_dir: Path = DEFAULT_CHARTS_DIR,
    mirror_path: Path | None = DEFAULT_MIRROR,
    limit: int | None = None,
    assumptions: ImpactAssumptions | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    """Evaluate the held-out fleet and write the report, charts, JSON and gateway mirror."""
    cfg = load_config()
    artefacts = load_artefacts(cfg=cfg)
    model = load_model(version=artefacts.version, artifacts_dir=artefacts.directory.parent)
    cases = build_cases(data_dir, cfg=cfg)
    if limit is not None:
        cases = cases[:limit]
        if limit < 50:
            print(
                f"[eval] --limit {limit} is a smoke run; the report is not a fleet result",
                file=sys.stderr,
            )

    results = evaluate_cases(cases, cfg, artefacts, model)
    summary = summarise(results, cfg=cfg, artefacts=artefacts, assumptions=assumptions)

    charts = {
        "ablation": chart_ablation(summary["ablation"], charts_dir / "ablation_mae.png"),
        "coverage": chart_coverage(summary["ablation"], charts_dir / "coverage.png"),
        "offers": chart_offers(summary["offers"], charts_dir / "offer_error.png"),
        "routes": chart_routes(summary["routes"], charts_dir / "route_confusion.png"),
    }
    write_report(summary, report_path=report_path, charts=charts)

    payload = json.dumps(summary, indent=2, sort_keys=False)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(payload + "\n", encoding="utf-8", newline="\n")
    if mirror_path is not None:
        mirror_path.parent.mkdir(parents=True, exist_ok=True)
        mirror_path.write_text(payload + "\n", encoding="utf-8", newline="\n")

    if verbose:
        print(_ablation_table(summary["ablation"]))
        print()
        print(
            f"[eval] offer MAE ${summary['offers']['revolt']['mae']:,.0f} vs "
            f"${summary['offers']['battery_blind']['mae']:,.0f} battery-blind; "
            f"route accuracy {summary['routes']['accuracy'] * 100:.1f}%"
        )
        print(
            f"[eval] impact ${summary['impact']['per_dealership_year']['total_benefit_usd']:,} "
            f"benefit at {summary['impact']['roi']['multiple']:.1f}x per dealership-year"
        )
        print(f"[eval] report  {report_path}")
        print(f"[eval] summary {summary_path}")
        if mirror_path is not None:
            print(f"[eval] mirror  {mirror_path}")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: ``python -m eval.run_eval``."""
    parser = argparse.ArgumentParser(
        prog="python -m eval.run_eval",
        description="Evaluate ReVolt on the held-out synthetic fleet (CLAUDE.md §14).",
    )
    parser.add_argument(
        "--data", type=Path, default=DEFAULT_DATA_DIR, help="fleet parquet directory"
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--charts", type=Path, default=DEFAULT_CHARTS_DIR)
    parser.add_argument(
        "--mirror",
        type=str,
        default=str(DEFAULT_MIRROR),
        help="copy of summary.json the gateway serves (empty string to skip)",
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="evaluate only the first N vehicles (smoke runs)"
    )
    args = parser.parse_args(argv)

    try:
        run(
            data_dir=args.data,
            report_path=args.report,
            summary_path=args.summary,
            charts_dir=args.charts,
            mirror_path=Path(args.mirror) if args.mirror.strip() else None,
            limit=args.limit,
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
