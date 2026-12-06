"""Golden tests G1–G9 from CLAUDE.md §8, computed from the real config.

Tolerances are the §8 ones: SoH ±0.01, σ ±0.001, dollars ±1.
"""

from __future__ import annotations

from datetime import date

import pytest
from revolt_core.capacity import estimate_capacity
from revolt_core.config import load_config
from revolt_core.fusion import fuse
from revolt_core.offer import price
from revolt_core.router import route
from revolt_core.types import (
    ChargerType,
    ChargeSession,
    EvidenceSource,
    Flag,
    FusionResult,
    Route,
    Tier,
    WarrantyInfo,
)

CFG = load_config()
SOH_TOL = 0.01
SIGMA_TOL = 0.001
USD_TOL = 1.0


def _prior_ml_source() -> EvidenceSource:
    """G1's single Tier C source: the prior + ML estimate."""
    return EvidenceSource(name="prior_ml", tier=Tier.C, soh=90.5, sigma=2.0)


def _g2_sessions() -> list[ChargeSession]:
    """Twelve sessions whose capacities are 66.8 ± 1.53188 kWh: median 66.8, sample std 1.6."""
    capacities = [66.8 + 1.53188] * 6 + [66.8 - 1.53188] * 6
    delta_soc_pct = 80.0
    return [
        ChargeSession(
            delta_soc_pct=delta_soc_pct,
            kwh_grid=capacity * delta_soc_pct / 100 / CFG.capacity.eta_dc,
            charger_type=ChargerType.DC,
            ambient_c=20.0,
        )
        for capacity in capacities
    ]


def _charging_source() -> EvidenceSource:
    """G2 expressed as the Tier B source that G3 and G4 fuse."""
    estimate = estimate_capacity(_g2_sessions(), 75.0, CFG)
    assert estimate is not None, "G2 must produce Tier B evidence"
    return EvidenceSource(name="charging", tier=Tier.B, soh=estimate.soh_b, sigma=estimate.sigma_b)


def _obd_source() -> EvidenceSource:
    """G4's Tier A OBD reading."""
    return EvidenceSource(name="obd", tier=Tier.A, soh=89.5, sigma=1.0)


def test_g1_prior_and_ml_only() -> None:
    result = fuse([_prior_ml_source()], CFG)

    assert result.soh_mean == pytest.approx(90.50, abs=SOH_TOL)
    assert result.sigma == pytest.approx(2.000, abs=SIGMA_TOL)
    assert result.ci_low == pytest.approx(87.21, abs=SOH_TOL)
    assert result.ci_high == pytest.approx(93.79, abs=SOH_TOL)
    assert result.lcb == pytest.approx(87.21, abs=SOH_TOL)
    # Only the prior/ML tier is present, so §7.5 raises LOW_EVIDENCE.
    assert result.flags == (Flag.LOW_EVIDENCE,)
    assert result.tiers_present == (Tier.C,)


def test_g2_twelve_charging_sessions() -> None:
    estimate = estimate_capacity(_g2_sessions(), 75.0, CFG)

    assert estimate is not None
    assert len(estimate.kept_sessions) == 12
    assert estimate.soh_b == pytest.approx(89.067, abs=SOH_TOL)
    assert estimate.sigma_b == pytest.approx(0.6158, abs=SIGMA_TOL)
    assert estimate.flags == ()


def test_g3_fuse_prior_ml_with_charging() -> None:
    result = fuse([_prior_ml_source(), _charging_source()], CFG)

    assert Flag.CONFLICT not in result.flags
    assert result.soh_mean == pytest.approx(89.191, abs=SOH_TOL)
    assert result.sigma == pytest.approx(0.5886, abs=SIGMA_TOL)
    assert result.ci_low == pytest.approx(88.22, abs=SOH_TOL)
    assert result.ci_high == pytest.approx(90.16, abs=SOH_TOL)
    precisions = [contribution.precision for contribution in result.contributions]
    assert precisions == pytest.approx([0.25, 2.637], abs=0.001)
    assert result.tiers_present == (Tier.B, Tier.C)


def test_g4_fuse_prior_ml_charging_and_obd() -> None:
    result = fuse([_prior_ml_source(), _charging_source(), _obd_source()], CFG)

    assert Flag.CONFLICT not in result.flags
    assert result.soh_mean == pytest.approx(89.270, abs=SOH_TOL)
    assert result.sigma == pytest.approx(0.5072, abs=SIGMA_TOL)
    assert result.ci_low == pytest.approx(88.44, abs=SOH_TOL)
    assert result.ci_high == pytest.approx(90.10, abs=SOH_TOL)
    assert result.tiers_present == (Tier.A, Tier.B, Tier.C)


def _flat_forecast(_t_years: float) -> tuple[float, float]:
    """A fixed resale forecast, so the offer tests isolate the battery adjustment."""
    return 74.0, 3.0


def _no_coverage_warranty() -> WarrantyInfo:
    """Warranty that ends on the appraisal date, so §7.7 coverage = 0."""
    as_of = date(2026, 12, 1)
    return WarrantyInfo(8, 120_000, 70.0, as_of, as_of)


def test_g5_battery_adjustments_and_evidence_bonus() -> None:
    k = 120.0
    soh_ref = 90.0
    warranty = _no_coverage_warranty()
    g1 = fuse([_prior_ml_source()], CFG)
    g3 = fuse([_prior_ml_source(), _charging_source()], CFG)
    g4 = fuse([_prior_ml_source(), _charging_source(), _obd_source()], CFG)

    def battery_adj(result: FusionResult) -> float:
        return price(
            result, _flat_forecast, 20_000.0, soh_ref, 15_000.0, warranty, CFG, k
        ).battery_adj_usd

    adj_g1, adj_g3, adj_g4 = battery_adj(g1), battery_adj(g3), battery_adj(g4)

    assert adj_g1 == pytest.approx(-334.8, abs=USD_TOL)
    assert adj_g3 == pytest.approx(-213.3, abs=USD_TOL)
    assert adj_g4 == pytest.approx(-187.7, abs=USD_TOL)
    # The Evidence Bonus is the improvement over the prior-only adjustment.
    assert adj_g3 - adj_g1 == pytest.approx(121.5, abs=USD_TOL)
    assert adj_g4 - adj_g1 == pytest.approx(147.1, abs=USD_TOL)


def test_g6_reserve_from_the_forecast_probability() -> None:
    breakdown = price(
        fuse([_prior_ml_source()], CFG),
        _flat_forecast,
        20_000.0,
        90.0,
        15_000.0,
        _no_coverage_warranty(),
        CFG,
        120.0,
    )

    # P = Φ((70 − 74) / 3) = 0.0912; Reserve = 0.0912 · 15,000 = 1,368.2.
    assert breakdown.reserve_usd == pytest.approx(1_368.2, abs=USD_TOL)
    assert breakdown.p_below_floor == pytest.approx(0.0912, abs=1e-3)
    assert breakdown.coverage == 0.0


def _fusion(lcb: float, ci_half: float, flags: tuple[Flag, ...] = ()) -> FusionResult:
    """A FusionResult with the requested LCB and CI half-width, centred on the CI."""
    sigma = ci_half / CFG.fusion.z90
    mean = lcb + ci_half
    return FusionResult(
        soh_mean=mean,
        sigma=sigma,
        ci_low=lcb,
        ci_high=mean + ci_half,
        lcb=lcb,
        flags=flags,
    )


def _warranty_left() -> WarrantyInfo:
    return WarrantyInfo(8, 120_000, 70.0, date(2031, 3, 1), date(2026, 12, 1))


def test_g7_router_certifies_a_tight_confident_pack() -> None:
    decision = route(
        _fusion(88.2, 0.97),
        _flat_forecast,
        _warranty_left(),
        CFG,
        odometer_miles=60_000.0,
    )

    assert decision.route is Route.CPO
    assert "CPO" in decision.reasons[-1]


def test_g8_router_sends_an_imbalanced_pack_to_second_life() -> None:
    decision = route(
        _fusion(86.0, 0.5, flags=(Flag.CELL_IMBALANCE,)),
        _flat_forecast,
        _warranty_left(),
        CFG,
        odometer_miles=60_000.0,
    )

    assert decision.route is Route.SECOND_LIFE
    assert any("CELL_IMBALANCE" in reason for reason in decision.reasons)


def test_g9_conflict_keeps_the_trusted_mean() -> None:
    obd = EvidenceSource(name="obd", tier=Tier.A, soh=95.0, sigma=1.0)
    charging = EvidenceSource(name="charging", tier=Tier.B, soh=85.0, sigma=0.6)

    result = fuse([obd, charging], CFG)

    assert Flag.CONFLICT in result.flags
    assert result.soh_mean == pytest.approx(95.0, abs=SOH_TOL)
    assert result.sigma == pytest.approx(5.0, abs=SIGMA_TOL)
    assert result.ci_low == pytest.approx(95.0 - CFG.fusion.z90 * 5.0, abs=SOH_TOL)
    kept = {contribution.name: contribution.weight for contribution in result.contributions}
    assert kept == {"obd": 1.0, "charging": 0.0}
