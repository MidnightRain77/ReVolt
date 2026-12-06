"""Unit tests for every exception path in the first half of ``revolt_core`` (§7.1–§7.5).

One or more tests per special case: conflict, cold sessions, too few sessions, pack
replacement, cell imbalance, plus the validation the public functions promise.
"""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError
from revolt_core.capacity import estimate_capacity, mad_keep_mask, robust_median
from revolt_core.config import load_config
from revolt_core.fusion import fuse
from revolt_core.prior import in_service_years, prior_soh
from revolt_core.tier_a import cell_imbalance, obd_source, partner_source
from revolt_core.types import (
    ChargerType,
    ChargeSession,
    ClimateZone,
    EvidenceSource,
    Flag,
    ObdSnapshot,
    Tier,
    VehicleFacts,
)

CFG = load_config()


def _session(
    capacity_kwh: float = 66.8,
    *,
    delta_soc_pct: float = 50.0,
    charger_type: ChargerType = ChargerType.AC,
    ambient_c: float | None = 20.0,
) -> ChargeSession:
    """A session whose §7.1 capacity works out to ``capacity_kwh``."""
    eta = CFG.capacity.eta_ac if charger_type == ChargerType.AC else CFG.capacity.eta_dc
    return ChargeSession(
        delta_soc_pct=delta_soc_pct,
        kwh_grid=capacity_kwh * delta_soc_pct / 100 / eta,
        charger_type=charger_type,
        ambient_c=ambient_c,
    )


# --------------------------------------------------------------------------- conflict


def test_conflict_prefers_the_observed_tier_over_the_prior() -> None:
    charging = EvidenceSource(name="charging", tier=Tier.B, soh=90.0, sigma=0.5)
    prior = EvidenceSource(name="prior_ml", tier=Tier.C, soh=80.0, sigma=1.0)

    result = fuse([prior, charging], CFG)

    assert Flag.CONFLICT in result.flags
    assert result.soh_mean == pytest.approx(90.0)
    assert result.sigma == pytest.approx(10.0 / 2)


def test_conflict_widens_sigma_to_half_the_gap_when_that_is_larger() -> None:
    obd = EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=1.0)
    charging = EvidenceSource(name="charging", tier=Tier.B, soh=70.0, sigma=1.0)

    result = fuse([obd, charging], CFG)

    assert Flag.CONFLICT in result.flags
    assert result.soh_mean == pytest.approx(90.0)
    assert result.sigma == pytest.approx(10.0)


def test_disagreement_inside_the_conflict_band_is_average_not_a_conflict() -> None:
    obd = EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=1.0)
    charging = EvidenceSource(name="charging", tier=Tier.B, soh=88.0, sigma=1.0)

    result = fuse([obd, charging], CFG)

    assert Flag.CONFLICT not in result.flags
    assert result.soh_mean == pytest.approx(89.0)
    assert result.sigma == pytest.approx(1 / 2**0.5)


def test_low_evidence_only_when_no_measured_or_observed_tier_is_present() -> None:
    prior = EvidenceSource(name="prior_ml", tier=Tier.D, soh=88.0, sigma=3.0)
    obd = EvidenceSource(name="obd", tier=Tier.A, soh=88.0, sigma=1.0)

    assert fuse([prior], CFG).flags == (Flag.LOW_EVIDENCE,)
    assert Flag.LOW_EVIDENCE not in fuse([prior, obd], CFG).flags


def test_penalties_multiply_sigma() -> None:
    source = EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=2.0)

    result = fuse([source], CFG, penalties=[CFG.tierA.imbalance_sigma_mult])

    assert result.sigma == pytest.approx(2.0 * CFG.tierA.imbalance_sigma_mult)
    assert result.ci_high - result.soh_mean == pytest.approx(
        CFG.fusion.z90 * 2.0 * CFG.tierA.imbalance_sigma_mult
    )


def test_fusion_rejects_empty_evidence() -> None:
    with pytest.raises(ValueError, match="at least one evidence source"):
        fuse([], CFG)


def test_fusion_rejects_duplicate_names() -> None:
    first = EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=1.0)
    second = EvidenceSource(name="obd", tier=Tier.B, soh=90.0, sigma=1.0)

    with pytest.raises(ValueError, match="unique"):
        fuse([first, second], CFG)


@pytest.mark.parametrize("penalty", [0.0, -1.0, float("nan"), float("inf")])
def test_fusion_rejects_invalid_penalties(penalty: float) -> None:
    source = EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=1.0)

    with pytest.raises(ValueError, match="penalty multipliers"):
        fuse([source], CFG, penalties=[penalty])


# --------------------------------------------------------------------------- cold sessions


def test_cold_sessions_are_dropped_when_enough_warm_sessions_remain() -> None:
    sessions = [_session(66.0), _session(66.0), _session(66.0), _session(50.0, ambient_c=0.0)]

    estimate = estimate_capacity(sessions, 75.0, CFG)

    assert estimate is not None
    assert len(estimate.kept_sessions) == 3
    assert estimate.soh_b == pytest.approx(66.0 / 75.0 * 100)
    assert estimate.flags == ()


def test_cold_sessions_are_kept_and_flagged_when_too_few_warm_ones_remain() -> None:
    sessions = [_session(66.0), _session(66.0), _session(66.0, ambient_c=0.0)]

    estimate = estimate_capacity(sessions, 75.0, CFG)

    assert estimate is not None
    assert len(estimate.kept_sessions) == 3
    assert estimate.flags == (Flag.COLD_READINGS,)


def test_unknown_ambient_never_counts_as_cold() -> None:
    sessions = [_session(66.0, ambient_c=None) for _ in range(3)]

    estimate = estimate_capacity(sessions, 75.0, CFG)

    assert estimate is not None
    assert estimate.flags == ()


# --------------------------------------------------------------------------- too few sessions


def test_too_few_sessions_returns_no_tier_b_evidence() -> None:
    assert estimate_capacity([_session(), _session()], 75.0, CFG) is None


def test_sessions_below_min_delta_soc_are_filtered_before_counting() -> None:
    sessions = [_session(delta_soc_pct=20.0) for _ in range(5)]

    assert estimate_capacity(sessions, 75.0, CFG) is None


def test_mad_rule_drops_a_single_wild_session() -> None:
    sessions = [_session(66.8) for _ in range(6)] + [_session(120.0)]

    estimate = estimate_capacity(sessions, 75.0, CFG)

    assert estimate is not None
    assert len(estimate.kept_sessions) == 6
    assert estimate.soh_b == pytest.approx(66.8 / 75.0 * 100)


def test_outlier_removal_that_leaves_too_few_sessions_returns_none() -> None:
    sessions = [_session(66.8), _session(66.8), _session(120.0)]

    assert estimate_capacity(sessions, 75.0, CFG) is None


def test_robust_median_drops_the_outlier() -> None:
    assert robust_median([66.8, 66.9, 66.7, 120.0]) == pytest.approx(66.8)


def test_robust_median_needs_enough_values_after_screening() -> None:
    assert robust_median([66.8, 66.9]) is None
    assert robust_median([66.8, 66.8, 120.0]) is None


def test_robust_median_ignores_non_finite_values_and_keeps_a_zero_mad() -> None:
    assert robust_median([66.8, float("nan"), 66.8, 66.8]) == pytest.approx(66.8)


def test_mad_keep_mask_marks_every_value_of_a_flat_set_as_kept() -> None:
    assert mad_keep_mask([1.0, 1.0, 1.0]) == [True, True, True]


def test_capacity_rejects_a_non_positive_usable_kwh_new() -> None:
    with pytest.raises(ValueError, match="usable_kwh_new"):
        estimate_capacity([_session()], 0.0, CFG)


# --------------------------------------------------------------------------- pack replacement


def test_pack_replacement_resets_the_clock() -> None:
    in_service = date(2019, 1, 1)
    replaced = date(2024, 1, 1)
    as_of = date(2025, 1, 1)

    assert in_service_years(in_service, as_of) == pytest.approx(6.0, abs=0.01)
    assert in_service_years(in_service, as_of, replaced) == pytest.approx(1.0, abs=0.01)
    assert in_service_years(in_service, as_of, date(2018, 1, 1)) == pytest.approx(6.0, abs=0.01)


def test_future_dated_start_reads_as_zero_age() -> None:
    assert in_service_years(date(2026, 1, 1), date(2025, 1, 1)) == 0.0


def test_prior_uses_the_replacement_age() -> None:
    age = in_service_years(date(2019, 1, 1), date(2025, 1, 1), date(2024, 1, 1))

    estimate = prior_soh(age, dcfc_share=0.0, climate=ClimateZone.MILD, cfg=CFG)

    assert estimate.soh0 == pytest.approx(100 - CFG.prior.r_base * age)
    assert estimate.rate == pytest.approx(CFG.prior.r_base)
    assert estimate.sigma == pytest.approx(CFG.prior.sigma_prior)


# --------------------------------------------------------------------------- imbalance


def _pack(weak_cell_offset_v: float | None = None, *, cells: int = 96) -> list[float]:
    voltages = [3.70 + (index % 3) * 0.001 for index in range(cells)]
    if weak_cell_offset_v is not None:
        voltages[0] = 3.70 + weak_cell_offset_v
    return voltages


def test_balanced_pack_is_not_flagged() -> None:
    report = cell_imbalance(_pack(), CFG)

    assert report.flag is False
    assert report.worst_z < CFG.tierA.imbalance_z


def test_weak_cell_group_is_flagged_with_its_z_and_deviation() -> None:
    report = cell_imbalance(_pack(-0.060), CFG)

    assert report.flag is True
    assert report.worst_z > CFG.tierA.imbalance_z
    assert report.worst_dev_mv == pytest.approx(60.0, abs=1.0)


def test_small_absolute_deviation_is_not_flagged_however_large_the_z_score() -> None:
    voltages = [3.700] * 10 + [3.710]

    report = cell_imbalance(voltages, CFG)

    assert report.worst_z > CFG.tierA.imbalance_z
    assert report.worst_dev_mv < CFG.tierA.imbalance_min_mv
    assert report.flag is False


def test_identical_cells_have_no_spread_to_test() -> None:
    report = cell_imbalance([3.7] * 96, CFG)

    assert report.flag is False
    assert report.worst_dev_mv == pytest.approx(0.0, abs=1e-9)


def test_imbalance_needs_at_least_two_cells() -> None:
    assert cell_imbalance([3.7], CFG) == (False, 0.0, 0.0)


def test_imbalance_rejects_non_positive_voltages() -> None:
    with pytest.raises(ValueError, match="positive volts"):
        cell_imbalance([3.7, 0.0], CFG)


# --------------------------------------------------------------------------- tier A sources


def test_obd_source_uses_the_configured_sigma() -> None:
    source = obd_source(89.5, CFG)

    assert (source.name, source.tier, source.soh) == ("obd", Tier.A, 89.5)
    assert source.sigma == CFG.tierA.sigma_obd


def test_partner_source_applies_the_bias_correction() -> None:
    source = partner_source(93.0, CFG)

    assert source.soh == pytest.approx(93.0 + CFG.tierA.bias_partner)
    assert source.sigma == CFG.tierA.sigma_partner
    assert source.tier == Tier.A


# --------------------------------------------------------------------------- prior


def test_prior_adds_dcfc_and_hot_penalties() -> None:
    estimate = prior_soh(5.0, dcfc_share=0.5, climate=ClimateZone.HOT, cfg=CFG)

    expected_rate = CFG.prior.r_base + CFG.prior.r_dcfc + CFG.prior.r_hot
    assert estimate.rate == pytest.approx(expected_rate)
    assert estimate.soh0 == pytest.approx(100 - expected_rate * 5.0)


def test_light_dcfc_in_a_mild_climate_adds_nothing() -> None:
    estimate = prior_soh(5.0, dcfc_share=0.1, climate=ClimateZone.MILD, cfg=CFG)

    assert estimate.rate == pytest.approx(CFG.prior.r_base)


@pytest.mark.parametrize(
    ("age_years", "dcfc_share"),
    [(-1.0, 0.1), (1.0, -0.1), (1.0, 1.1)],
)
def test_prior_rejects_out_of_range_inputs(age_years: float, dcfc_share: float) -> None:
    with pytest.raises(ValueError):
        prior_soh(age_years, dcfc_share, ClimateZone.MILD, CFG)


# --------------------------------------------------------------------------- input validation


def test_evidence_source_rejects_a_blank_name() -> None:
    with pytest.raises(ValidationError, match="name is blank"):
        EvidenceSource(name="   ", tier=Tier.A, soh=90.0, sigma=1.0)


def test_evidence_source_rejects_a_non_positive_sigma() -> None:
    with pytest.raises(ValidationError):
        EvidenceSource(name="obd", tier=Tier.A, soh=90.0, sigma=0.0)


def test_obd_snapshot_rejects_non_positive_cell_voltages() -> None:
    with pytest.raises(ValidationError, match="positive volts"):
        ObdSnapshot(soce_pct=90.0, cell_voltages_v=(3.7, 0.0))


def test_valid_obd_snapshot_and_vehicle_facts_are_accepted() -> None:
    snapshot = ObdSnapshot(soce_pct=90.0, cell_voltages_v=(3.7, 3.71))
    facts = VehicleFacts(
        vin="1HGCM82633A004352",
        model_year=2021,
        odometer_miles=30_000,
        climate_zone=ClimateZone.HOT,
        in_service_date=date(2021, 6, 1),
        pack_replaced_on=date(2023, 6, 1),
    )

    assert snapshot.cell_voltages_v == (3.7, 3.71)
    assert facts.pack_replaced_on == date(2023, 6, 1)


def test_vehicle_facts_reject_a_replacement_before_first_service() -> None:
    with pytest.raises(ValidationError, match="pack_replaced_on"):
        VehicleFacts(
            vin="1HGCM82633A004352",
            model_year=2021,
            odometer_miles=30_000,
            climate_zone=ClimateZone.MILD,
            in_service_date=date(2021, 6, 1),
            pack_replaced_on=date(2020, 1, 1),
        )
