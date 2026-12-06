"""Fleet summary report: ``simulator/reports/fleet_summary.md`` plus its PNG charts.

The report is the simulator's evidence for the semi-final deck: it shows the fleet's SoH
distribution by climate, that heavy DC fast charging really costs health in the data, and how
much evidence is actually available per vehicle. Every chart carries the caption
"Synthetic fleet (calibrated to Geotab rates)" because none of it is a real vehicle.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from simulator.fleet import Fleet  # noqa: E402
from simulator.sim_config import SimConfig, load_sim_config  # noqa: E402

__all__ = ["CAPTION", "PALETTE", "write_report"]

PALETTE: dict[str, str] = {
    "navy": "#13202B",
    "teal": "#16A085",
    "amber": "#C9801A",
    "coral": "#D9472B",
}

CLIMATE_COLORS: dict[str, str] = {
    "MILD": PALETTE["teal"],
    "HOT": PALETTE["coral"],
    "COLD": PALETTE["navy"],
}

CAPTION = "Synthetic fleet (calibrated to Geotab rates)"


def _style_axes(ax: plt.Axes, *, xlabel: str, ylabel: str, title: str) -> None:
    ax.set_xlabel(xlabel, color=PALETTE["navy"])
    ax.set_ylabel(ylabel, color=PALETTE["navy"])
    ax.set_title(title, color=PALETTE["navy"], loc="left", fontsize=12, fontweight="bold")
    ax.grid(True, color="#DDE3E6", linewidth=0.6)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#9AA7AD")


def _caption(fig: plt.Figure) -> None:
    fig.text(
        0.5,
        0.005,
        CAPTION,
        ha="center",
        fontsize=9,
        style="italic",
        color=PALETTE["navy"],
        alpha=0.8,
    )


def _chart_soh_vs_age(fleet: Fleet, path: Path, sim: SimConfig) -> None:
    vehicles = fleet.vehicles
    age_bin = sim.report.age_bin_years
    fig, ax = plt.subplots(figsize=(9.0, 5.4))
    sample = vehicles.sample(n=min(len(vehicles), int(sim.report.scatter_points)), random_state=0)

    for climate, color in CLIMATE_COLORS.items():
        subset = sample[sample["climate_zone"] == climate]
        ax.scatter(
            subset["age_years"],
            subset["true_soh"],
            s=6,
            alpha=0.20,
            color=color,
            linewidths=0,
        )
        binned = vehicles[vehicles["climate_zone"] == climate].copy()
        binned["age_bin"] = np.floor(binned["age_years"] / age_bin) * age_bin
        means = binned.groupby("age_bin", observed=True)["true_soh"].mean()
        ax.plot(
            means.index + age_bin / 2.0,
            means.to_numpy(),
            color=color,
            linewidth=2.2,
            marker="o",
            markersize=3.5,
            label=f"{climate} (n={len(binned):,})",
        )

    _style_axes(
        ax,
        xlabel="Vehicle age (years since in-service)",
        ylabel="True SoH (%)",
        title="State of Health vs age, by climate zone",
    )
    ax.set_ylim(55, 101)
    ax.legend(frameon=False, loc="lower left")
    _caption(fig)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=int(sim.report.figure_dpi))
    plt.close(fig)


def _chart_dcfc_effect(fleet: Fleet, path: Path, sim: SimConfig) -> None:
    vehicles = fleet.vehicles
    ages = np.maximum(vehicles["age_years"].to_numpy(), 0.5)
    implied_rate = (100.0 - vehicles["true_soh"].to_numpy()) / ages
    share = vehicles["dcfc_share"].to_numpy()

    edges = np.unique(
        np.round(np.quantile(share, np.linspace(0.0, 1.0, int(sim.report.dcfc_bins) + 1)), 3)
    )
    bucket = np.clip(np.digitize(share, edges[1:-1]), 0, len(edges) - 2)

    means = [float(implied_rate[bucket == index].mean()) for index in range(len(edges) - 1)]
    labels = [f"{edges[i]:.2f}–{edges[i + 1]:.2f}" for i in range(len(edges) - 1)]

    fig, ax = plt.subplots(figsize=(8.4, 5.0))
    ax.bar(range(len(means)), means, color=PALETTE["amber"], width=0.72)
    ax.set_xticks(range(len(means)), labels)
    for index, value in enumerate(means):
        ax.annotate(
            f"{value:.2f}",
            (index, value),
            ha="center",
            va="bottom",
            fontsize=9,
            color=PALETTE["navy"],
        )

    _style_axes(
        ax,
        xlabel="DC fast-charge share of sessions (fleet quintiles)",
        ylabel="Implied ageing rate (% SoH / year)",
        title="Heavy fast charging costs battery health",
    )
    _caption(fig)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=int(sim.report.figure_dpi))
    plt.close(fig)


def _evidence_frame(fleet: Fleet) -> pd.DataFrame:
    vehicles = fleet.vehicles[["vehicle_id"]].copy()
    vehicles["has_charging"] = vehicles["vehicle_id"].isin(fleet.charge_sessions["vehicle_id"])
    vehicles["has_obd"] = vehicles["vehicle_id"].isin(fleet.obd_snapshots["vehicle_id"])
    vehicles["has_history"] = vehicles["vehicle_id"].isin(fleet.service_visits["vehicle_id"])
    return vehicles


def _chart_evidence(fleet: Fleet, path: Path, sim: SimConfig) -> None:
    evidence = _evidence_frame(fleet)
    labels = ["No evidence", "Charging only", "OBD only", "Charging + OBD"]
    masks = [
        ~evidence["has_charging"] & ~evidence["has_obd"],
        evidence["has_charging"] & ~evidence["has_obd"],
        ~evidence["has_charging"] & evidence["has_obd"],
        evidence["has_charging"] & evidence["has_obd"],
    ]
    shares = [float(mask.mean()) * 100.0 for mask in masks]
    colors = [PALETTE["coral"], PALETTE["amber"], PALETTE["navy"], PALETTE["teal"]]

    fig, ax = plt.subplots(figsize=(8.4, 5.0))
    ax.bar(range(len(shares)), shares, color=colors, width=0.7)
    ax.set_xticks(range(len(shares)), labels)
    for index, value in enumerate(shares):
        ax.annotate(
            f"{value:.1f}%",
            (index, value),
            ha="center",
            va="bottom",
            fontsize=10,
            color=PALETTE["navy"],
        )

    _style_axes(
        ax,
        xlabel="Evidence available at appraisal",
        ylabel="Share of the fleet (%)",
        title="Evidence availability drives the confidence interval",
    )
    _caption(fig)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=int(sim.report.figure_dpi))
    plt.close(fig)


def _markdown_table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def write_report(
    fleet: Fleet,
    out_dir: Path,
    *,
    sim: SimConfig | None = None,
    seed: int | None = None,
    config_hash: str | None = None,
) -> Path:
    """Write the charts and ``fleet_summary.md`` into ``out_dir``; return the markdown path."""
    sim = sim if sim is not None else load_sim_config()
    out_dir.mkdir(parents=True, exist_ok=True)

    _chart_soh_vs_age(fleet, out_dir / "soh_vs_age_by_climate.png", sim)
    _chart_dcfc_effect(fleet, out_dir / "dcfc_effect.png", sim)
    _chart_evidence(fleet, out_dir / "evidence_availability.png", sim)

    vehicles = fleet.vehicles
    evidence = _evidence_frame(fleet)
    counts = fleet.row_counts()

    soh_by_climate = [
        [
            climate,
            f"{len(group):,}",
            f"{group['true_soh'].mean():.2f}",
            f"{group['true_soh'].quantile(0.10):.2f}",
            f"{group['true_soh'].quantile(0.90):.2f}",
            f"{(100.0 - group['true_soh'].mean()) / max(group['age_years'].mean(), 0.01):.2f}",
        ]
        for climate, group in vehicles.groupby("climate_zone", observed=True)
    ]

    evidence_rows = [
        ["Charging sessions", f"{evidence['has_charging'].mean() * 100:.1f}%"],
        ["OBD snapshot", f"{evidence['has_obd'].mean() * 100:.1f}%"],
        ["Service history", f"{evidence['has_history'].mean() * 100:.1f}%"],
        [
            "No evidence (VIN + miles only)",
            f"{(~evidence['has_charging'] & ~evidence['has_obd']).mean() * 100:.1f}%",
        ],
        ["Cell fault", f"{vehicles['cell_fault'].mean() * 100:.2f}%"],
        ["Open battery recall", f"{vehicles['open_recall'].mean() * 100:.2f}%"],
        ["Pack replaced", f"{vehicles['pack_replaced_on'].notna().mean() * 100:.2f}%"],
    ]

    listings = fleet.listings
    # Listings whose SoH sits on the cohort median carry almost no signal, and dividing by a
    # near-zero gap turns the price noise into ±thousands of $/pt. Calibrate on the rest.
    gap = (listings["true_soh"] - listings["soh_ref"]).abs()
    implied = listings.loc[gap >= 1.0, "implied_k_usd_per_soh_pt"].dropna()

    seed_label = "?" if seed is None else str(seed)
    provenance = [
        f"- **Fleet**: {counts['vehicles']:,} vehicles, seed `{seed_label}`, "
        f"snapshot date `{sim.meta.as_of.isoformat()}`.",
        f"- **Config hash**: `{config_hash or 'not recorded'}`.",
        "- **This dataset is synthetic.** It is calibrated to Geotab's published ageing rates "
        "and is not a measurement of any real vehicle.",
    ]

    markdown = f"""# Synthetic fleet summary

> **Synthetic data.** Every number in this report comes from `simulator.generate_fleet`. It is
> calibrated to Geotab's published ageing rates, not measured on real vehicles.

## Provenance

{chr(10).join(provenance)}

## Row counts

{_markdown_table(["Table", "Rows"], [[name, f"{value:,}"] for name, value in counts.items()])}

## SoH by climate zone

{_markdown_table(
    ["Climate", "Vehicles", "Mean SoH", "p10", "p90", "Implied rate (%/yr)"],
    soh_by_climate,
)}

![SoH vs age by climate](soh_vs_age_by_climate.png)

*SoH vs age, by climate zone — {CAPTION}.*

## Fast charging and ageing

![DC fast-charge share vs ageing](dcfc_effect.png)

*DC fast-charge share vs implied ageing rate — {CAPTION}.*

## Evidence availability

{_markdown_table(["Evidence", "Share of fleet"], evidence_rows)}

![Evidence availability](evidence_availability.png)

*Evidence availability across the fleet — {CAPTION}.*

## Listing calibration

Listings price as `V_book · (1 + β · (true_SoH − SoH_ref))` with β set so the implied value of a
SoH point averages the configured `offer.k_usd_per_soh_pt`. A single listing's implied k is noisy
— a car one SoH point off the cohort median divides the price noise by roughly one — so read the
mean over listings, not any one row.

{_markdown_table(
    ["Metric", "Value"],
    [
        ["Listings", f"{len(listings):,}"],
        ["Listings off the cohort median (|gap| ≥ 1 pt)", f"{len(implied):,}"],
        ["Mean implied k", f"${implied.mean():,.2f} per SoH point"],
        ["Median implied k", f"${implied.median():,.2f} per SoH point"],
        ["Mean V_book", f"${listings['v_book_usd'].mean():,.0f}"],
        ["β", f"{listings['beta_per_soh_pt'].iloc[0]:.8f} per SoH point"],
    ],
)}
"""

    path = out_dir / "fleet_summary.md"
    path.write_text(markdown, encoding="utf-8")
    return path
