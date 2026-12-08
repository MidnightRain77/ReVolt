"""The impact model's arithmetic, on numbers a reader can check by hand."""

from __future__ import annotations

from typing import Any

import pytest

from eval.impact import (
    DECK_BENEFIT_USD,
    DECK_MULTIPLE,
    ImpactAssumptions,
    PerVehicleOutcome,
    compare_with_deck,
    compute_impact,
    deck_implied_cost_usd,
)

ASSUMPTIONS = ImpactAssumptions(
    trade_ins_per_year=10,
    cpo_premium_usd=100.0,
    inspection_labour_usd=50.0,
    second_life_co2_kg_per_kwh=10.0,
    annual_cost_usd=1_000.0,
)


def _outcome(**overrides: Any) -> PerVehicleOutcome:
    """A neutral observation: no overpayment, no CPO, no alert, 50 kWh in first life."""
    defaults: dict[str, Any] = {
        "overpay_baseline_usd": 0.0,
        "overpay_revolt_usd": 0.0,
        "underpay_revolt_usd": 0.0,
        "cpo": False,
        "warranty_alert": False,
        "second_life": False,
        "kwh": 50.0,
    }
    return PerVehicleOutcome(**{**defaults, **overrides})


def test_deck_implied_cost_is_the_submitted_pair() -> None:
    assert deck_implied_cost_usd() == pytest.approx(DECK_BENEFIT_USD / DECK_MULTIPLE)


def test_exactly_one_of_two_cars_overpays_before_and_none_after() -> None:
    outcomes = [
        _outcome(overpay_baseline_usd=400.0, overpay_revolt_usd=0.0),
        _outcome(overpay_baseline_usd=0.0, overpay_revolt_usd=0.0),
    ]
    impact = compute_impact(outcomes, ASSUMPTIONS)

    # Mean overpay avoided = $400 / 2 cars = $200, scaled to 10 trade-ins.
    assert impact["per_dealership_year"]["losses_avoided_usd"] == 2_000
    assert impact["per_dealership_year"]["certified_premium_usd"] == 0
    assert impact["per_dealership_year"]["total_benefit_usd"] == 2_000
    assert impact["roi"]["multiple"] == pytest.approx(2.0)
    assert impact["roi"]["net_benefit_usd"] == 1_000


def test_every_line_scales_with_its_measured_share() -> None:
    outcomes = [
        _outcome(cpo=True, warranty_alert=True, kwh=60.0),
        _outcome(second_life=True, kwh=40.0),
    ]
    impact = compute_impact(outcomes, ASSUMPTIONS)
    lines = impact["per_dealership_year"]

    # 50 % CPO × $100 × 10 trade-ins; 50 % alerts × $50 × 10.
    assert lines["certified_premium_usd"] == 500
    assert lines["inspection_revenue_usd"] == 250
    assert lines["total_benefit_usd"] == 750
    # First life carries the CPO car's 60 kWh; second life the other car's 40 kWh.
    assert lines["kwh_first_life"] == pytest.approx(300.0)
    assert lines["kwh_second_life"] == pytest.approx(200.0)
    assert lines["co2_avoided_kg"] == pytest.approx(2_000.0)
    assert lines["co2_avoided_tonnes"] == pytest.approx(2.0)


def test_value_given_away_is_reported_but_never_benefit() -> None:
    impact = compute_impact([_outcome(underpay_revolt_usd=250.0)], ASSUMPTIONS)
    assert impact["per_dealership_year"]["value_given_away_usd"] == 2_500
    assert impact["per_dealership_year"]["total_benefit_usd"] == 0
    assert impact["roi"]["net_benefit_usd"] == -1_000


def test_premium_sensitivity_spans_the_assumption() -> None:
    impact = compute_impact([_outcome(cpo=True)], ASSUMPTIONS)
    sensitivity = {row["cpo_premium_usd"]: row for row in impact["cpo_premium_sensitivity"]}
    assert set(sensitivity) == {0.0, 300.0, 750.0, 1_500.0}
    # Every CPO car contributes premium × trade-ins; nothing else moves.
    assert sensitivity[0.0]["total_benefit_usd"] == 0
    assert sensitivity[300.0]["total_benefit_usd"] == 3_000


def test_deck_comparison_reports_the_delta_not_a_reinterpretation() -> None:
    impact = compute_impact([_outcome(overpay_baseline_usd=1_000.0)], ASSUMPTIONS)
    comparison = compare_with_deck(impact)
    assert comparison["deck_benefit_usd"] == DECK_BENEFIT_USD
    assert comparison["recomputed_benefit_usd"] == 10_000
    assert comparison["benefit_delta_usd"] == 10_000 - DECK_BENEFIT_USD
    assert comparison["multiple_delta"] == pytest.approx(10.0 - DECK_MULTIPLE)
