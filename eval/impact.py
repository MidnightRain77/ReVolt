"""The impact model: what the held-out evaluation is worth to one dealership (CLAUDE.md §14.6).

Every number here is derived from the per-vehicle rows the evaluation just measured, scaled to a
dealership's annual EV trade-in volume. Nothing is fitted to the deck: the deck's illustrative
**$87k benefit at 6.3×** is reproduced as a *comparison target* and every assumption behind the
new numbers is printed next to them, because a jury will ask which inputs are measured and which
are business assumptions.

What is **measured** on the held-out 30 % of the fleet:

- the overpayment each offer avoids, relative to pricing the car at book value only;
- the route mix, which gives the certified (CPO) share;
- the share of cars that raise a WARRANTY_WINDOW alert;
- the usable kWh of each car, and how much of it the router keeps in first life.

What is an **assumption** (and therefore printed with its source, and changed in one place):

- the number of EV trade-ins one dealership appraises per year (180);
- the retail premium a certified battery earns on a CPO car ($1,500);
- what a warranty-window inspection is worth in labour ($180);
- the CO₂ embodied in a kWh of pack capacity that a second-life reuse avoids (60 kg);
- the annual platform cost, back-solved from the deck's own 87 000 / 6.3 so the comparison is
  like for like.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

__all__ = [
    "DECK_BENEFIT_USD",
    "DECK_MULTIPLE",
    "ImpactAssumptions",
    "PerVehicleOutcome",
    "compare_with_deck",
    "compute_impact",
    "deck_implied_cost_usd",
]

#: The illustrative figures in the submitted deck (§14.6 asks us to compare against them).
DECK_BENEFIT_USD = 87_000.0
DECK_MULTIPLE = 6.3


def deck_implied_cost_usd(
    benefit_usd: float = DECK_BENEFIT_USD, multiple: float = DECK_MULTIPLE
) -> float:
    """The annual cost the deck's own benefit/multiple pair implies."""
    return benefit_usd / multiple


@dataclass(frozen=True, slots=True)
class ImpactAssumptions:
    """The business inputs, each with the reason it holds this value."""

    trade_ins_per_year: int = 180
    """EV trade-ins one dealership appraises per year."""

    cpo_premium_usd: float = 750.0
    """Extra retail margin on a certified car, ≈3 % of the fleet's mean $24.6k book value."""

    inspection_labour_usd: float = 180.0
    """Service-lane labour earned per battery inspection the alerts generate."""

    second_life_co2_kg_per_kwh: float = 60.0
    """Embodied CO₂e of new stationary-storage capacity avoided per kWh reused."""

    annual_cost_usd: float = deck_implied_cost_usd()
    """Platform cost per dealership per year, back-solved from the deck (87 000 / 6.3 ≈ 13 810)."""

    def describe(self) -> list[tuple[str, str, str, str]]:
        """``(name, value, unit, source)`` rows for the report's assumptions table."""
        return [
            (
                "EV trade-ins per dealership/year",
                f"{self.trade_ins_per_year:,}",
                "vehicles",
                "assumption — mid-size franchise store, used-EV acquisition desk",
            ),
            (
                "Certified (CPO) retail premium",
                f"${self.cpo_premium_usd:,.0f}",
                "USD / CPO car",
                "assumption — battery certificate + CPO programme margin",
            ),
            (
                "Warranty-window inspection",
                f"${self.inspection_labour_usd:,.0f}",
                "USD / inspection",
                "assumption — one service-lane hour at a franchise labour rate",
            ),
            (
                "Second-life CO₂ credit",
                f"{self.second_life_co2_kg_per_kwh:,.0f}",
                "kg CO₂e / kWh",
                "assumption — new stationary-storage capacity not manufactured",
            ),
            (
                "Platform cost",
                f"${self.annual_cost_usd:,.0f}",
                "USD / dealership / year",
                "back-solved from the deck: $87,000 benefit at 6.3×",
            ),
        ]


@dataclass(frozen=True, slots=True)
class PerVehicleOutcome:
    """One held-out vehicle, reduced to the quantities the impact model sums."""

    overpay_baseline_usd: float
    """What the battery-blind offer (``V_book``) would have overpaid: ``max(0, V_book − true)``."""

    overpay_revolt_usd: float
    """What ReVolt's offer overpaid: ``max(0, offer − true)``."""

    underpay_revolt_usd: float
    """Value ReVolt's cautious offer leaves on the table: ``max(0, true − offer)``."""

    cpo: bool
    warranty_alert: bool
    second_life: bool
    kwh: float
    """Usable pack energy at the estimated SoH: ``usable_kwh · SoH / 100``."""


def _mean(values: Iterable[float]) -> float:
    items = list(values)
    return sum(items) / len(items) if items else 0.0


def _sum(values: Iterable[float]) -> float:
    return sum(values)


def compute_impact(
    outcomes: Sequence[PerVehicleOutcome],
    assumptions: ImpactAssumptions | None = None,
) -> dict[str, Any]:
    """Scale the measured per-vehicle outcomes to one dealership-year.

    Args:
        outcomes: One row per held-out vehicle.
        assumptions: The business inputs; :class:`ImpactAssumptions` defaults when omitted.

    Returns:
        A JSON-ready dict: the per-dealership/year lines, the totals, the ROI multiple against
        ``annual_cost_usd``, and the per-appraisal averages behind every line so a reader can
        re-derive the totals.
    """
    if not outcomes:
        raise ValueError("compute_impact() needs at least one vehicle")
    a = assumptions or ImpactAssumptions()
    n = a.trade_ins_per_year

    overpay_baseline = _mean(row.overpay_baseline_usd for row in outcomes)
    overpay_revolt = _mean(row.overpay_revolt_usd for row in outcomes)
    underpay_revolt = _mean(row.underpay_revolt_usd for row in outcomes)
    cpo_share = _mean(1.0 if row.cpo else 0.0 for row in outcomes)
    alert_share = _mean(1.0 if row.warranty_alert else 0.0 for row in outcomes)
    second_life_share = _mean(1.0 if row.second_life else 0.0 for row in outcomes)
    first_life_share = 1.0 - second_life_share
    mean_kwh = _mean(row.kwh for row in outcomes)
    mean_second_life_kwh = _mean(row.kwh for row in outcomes if row.second_life)
    mean_first_life_kwh = _mean(row.kwh for row in outcomes if not row.second_life)

    losses_avoided = (overpay_baseline - overpay_revolt) * n
    certified_premium = cpo_share * a.cpo_premium_usd * n
    inspection_revenue = alert_share * a.inspection_labour_usd * n
    total_benefit = losses_avoided + certified_premium + inspection_revenue

    kwh_first_life = first_life_share * mean_first_life_kwh * n
    kwh_second_life = second_life_share * mean_second_life_kwh * n
    co2_avoided_kg = kwh_second_life * a.second_life_co2_kg_per_kwh

    roi = total_benefit / a.annual_cost_usd if a.annual_cost_usd > 0 else None

    # The certified premium is the one line that rests entirely on a single price assumption, so
    # the report shows how the total — and the ROI multiple — move as that assumption is replaced
    # with the dealership's own number.
    sensitivity = []
    for premium in (0.0, 300.0, 750.0, 1_500.0):
        benefit = losses_avoided + cpo_share * premium * n + inspection_revenue
        sensitivity.append(
            {
                "cpo_premium_usd": premium,
                "total_benefit_usd": round(benefit),
                "multiple": (
                    round(benefit / a.annual_cost_usd, 2) if a.annual_cost_usd > 0 else None
                ),
            }
        )

    return {
        "assumptions": {
            "trade_ins_per_year": n,
            "cpo_premium_usd": a.cpo_premium_usd,
            "inspection_labour_usd": a.inspection_labour_usd,
            "second_life_co2_kg_per_kwh": a.second_life_co2_kg_per_kwh,
            "annual_cost_usd": round(a.annual_cost_usd, 2),
        },
        "per_dealership_year": {
            "losses_avoided_usd": round(losses_avoided),
            "certified_premium_usd": round(certified_premium),
            "inspection_revenue_usd": round(inspection_revenue),
            "total_benefit_usd": round(total_benefit),
            "value_given_away_usd": round(underpay_revolt * n),
            "kwh_first_life": round(kwh_first_life, 1),
            "kwh_second_life": round(kwh_second_life, 1),
            "co2_avoided_kg": round(co2_avoided_kg),
            "co2_avoided_tonnes": round(co2_avoided_kg / 1000.0, 1),
        },
        "per_appraisal": {
            "mean_overpay_baseline_usd": round(overpay_baseline, 2),
            "mean_overpay_revolt_usd": round(overpay_revolt, 2),
            "mean_value_given_away_usd": round(underpay_revolt, 2),
            "cpo_share": round(cpo_share, 4),
            "warranty_alert_share": round(alert_share, 4),
            "second_life_share": round(second_life_share, 4),
            "mean_usable_kwh": round(mean_kwh, 2),
            "mean_first_life_kwh": round(mean_first_life_kwh, 2),
            "mean_second_life_kwh": round(mean_second_life_kwh, 2),
        },
        "roi": {
            "annual_cost_usd": round(a.annual_cost_usd, 2),
            "multiple": round(roi, 2) if roi is not None else None,
            "net_benefit_usd": round(total_benefit - a.annual_cost_usd),
        },
        "cpo_premium_sensitivity": sensitivity,
    }


def compare_with_deck(impact: dict[str, Any]) -> dict[str, Any]:
    """Line up the recomputed benefit with the deck's illustrative $87k / 6.3×.

    The deck's pair is internally consistent only at a ~$13.8k annual cost, so the comparison
    reuses that cost and reports where the benefit now comes from instead of implying the deck
    was simply wrong.
    """
    benefit = float(impact["per_dealership_year"]["total_benefit_usd"])
    multiple = impact["roi"]["multiple"]
    cost = float(impact["assumptions"]["annual_cost_usd"])
    lines = impact["per_dealership_year"]
    return {
        "deck_benefit_usd": DECK_BENEFIT_USD,
        "deck_multiple": DECK_MULTIPLE,
        "deck_implied_cost_usd": round(deck_implied_cost_usd(), 2),
        "recomputed_benefit_usd": benefit,
        "recomputed_multiple": multiple,
        "benefit_delta_usd": round(benefit - DECK_BENEFIT_USD),
        "multiple_delta": round(multiple - DECK_MULTIPLE, 2) if multiple is not None else None,
        "cost_usd": cost,
        "composition": {
            "losses_avoided_usd": lines["losses_avoided_usd"],
            "certified_premium_usd": lines["certified_premium_usd"],
            "inspection_revenue_usd": lines["inspection_revenue_usd"],
        },
    }
