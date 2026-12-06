"""§7.7 rule 2 — warranty must remain in **both** years and miles for CPO.

§7.6 defines the end of cover as the earlier of the warranty years and the date the warranty
mileage is reached, so a car past either limit is out of cover. These tests hold the fusion and
the forecast fixed and move only the odometer (or the warranty end date), so the route difference
can only come from the coverage check.
"""

from __future__ import annotations

from datetime import date

from revolt_core.config import load_config
from revolt_core.router import route
from revolt_core.types import (
    Flag,
    FusionResult,
    Route,
    WarrantyInfo,
)

CFG = load_config()

#: 8 years / 120,000 miles, ending 2031-03-01, appraised 2026-12-01: 4.25 years left.
WARRANTY = WarrantyInfo(8, 120_000, 70.0, date(2031, 3, 1), date(2026, 12, 1))


def _fusion(lcb: float = 88.2, ci_half: float = 0.97) -> FusionResult:
    """A confident pack: LCB well above ``cpo_min_lcb``, tight CI, no flags."""
    sigma = ci_half / CFG.fusion.z90
    mean = lcb + ci_half
    return FusionResult(
        soh_mean=mean,
        sigma=sigma,
        ci_low=lcb,
        ci_high=mean + ci_half,
        lcb=lcb,
        flags=(),
    )


def _forecast_at(_t_years: float) -> tuple[float, float]:
    """Future LCB 78.4 ≥ ``wholesale_min_future_lcb``, so rule 3 never fires here."""
    return 80.0, 1.0


def test_cpo_when_warranty_valid_by_both_years_and_mileage() -> None:
    decision = route(
        _fusion(), _forecast_at, WARRANTY, CFG, odometer_miles=60_000.0, flags=frozenset()
    )

    assert decision.route is Route.CPO
    assert "warranty remaining" in decision.reasons[-2]
    assert any("warranty mileage exhausted" in reason for reason in decision.reasons) is False


def test_not_cpo_when_warranty_expired_by_mileage_but_years_remain() -> None:
    decision = route(
        _fusion(), _forecast_at, WARRANTY, CFG, odometer_miles=130_000.0, flags=frozenset()
    )

    assert decision.route is Route.RETAIL
    assert any("warranty mileage exhausted (130000 >= 120000 mi)" in r for r in decision.reasons)
    assert any("rule 2: no warranty years remaining" in r for r in decision.reasons) is False
    assert not any("CPO (rule 2" in reason for reason in decision.reasons)


def test_not_cpo_when_warranty_expired_by_years_but_mileage_remains() -> None:
    expired = WarrantyInfo(8, 120_000, 70.0, date(2026, 1, 1), date(2026, 12, 1))

    decision = route(_fusion(), _forecast_at, expired, CFG, odometer_miles=20_000.0, flags=())

    assert decision.route is Route.RETAIL
    assert any("rule 2: no warranty years remaining" in reason for reason in decision.reasons)
    assert any("warranty mileage exhausted" in reason for reason in decision.reasons) is False


def test_mileage_exhaustion_does_not_override_rule_one() -> None:
    """Rule 1 is checked first: an imbalanced pack goes to SECOND_LIFE even out of warranty."""
    decision = route(
        _fusion(),
        _forecast_at,
        WARRANTY,
        CFG,
        odometer_miles=200_000.0,
        flags=(Flag.CELL_IMBALANCE,),
    )

    assert decision.route is Route.SECOND_LIFE
