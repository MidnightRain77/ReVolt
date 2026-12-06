"""Golden tests G1–G4 and G9 from CLAUDE.md §8, computed from the real config.

Tolerances are the §8 ones: SoH ±0.01, σ ±0.001.
"""

from __future__ import annotations

import pytest
from revolt_core.capacity import estimate_capacity
from revolt_core.config import load_config
from revolt_core.fusion import fuse
from revolt_core.types import ChargerType, ChargeSession, EvidenceSource, Flag, Tier

CFG = load_config()
SOH_TOL = 0.01
SIGMA_TOL = 0.001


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
