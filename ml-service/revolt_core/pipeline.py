"""The one end-to-end appraisal: VIN facts + evidence in, everything the API needs out.

``appraise()`` is the *only* function the API layer and the evaluation call (CLAUDE.md §7, §16).
It wires the pure pieces together in the order the spec defines them:

1. §7.2 prior, and §7.3 ``(SoH_C, σ_C, shap_top)`` from the committed artefact bundle.
2. §7.1 charging capacity, §7.4 OBD and the cell-imbalance test → §7.5 fusion.
3. §7.6 Kalman timeline replayed over the service visits, the 0–10 year forecast, the warranty
   window probability and the service-lane alerts.
4. §7.7 book value, cohort ``SoH_ref``, the offer (with the resolved ``k``), the Evidence Bonus
   ladder and the disposition route.

**Which source represents "prior + ML":** when the vehicle has at least one observation
(charging, OBD or a service visit) the source is Tier C with the model's ``SoH_C`` and ``σ_C``;
a VIN + miles only car stays on the §7.5 rule — "prior only plus the LOW_EVIDENCE flag" — i.e.
Tier D with ``SoH_0`` and ``σ_prior``. That is also what keeps a no-evidence car priced with an
honest ±5 SoH point band instead of the model's tighter, unsupported interval.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from revolt_core.capacity import estimate_capacity
from revolt_core.config import ReVoltConfig, load_config
from revolt_core.fusion import fuse
from revolt_core.mock_vauto import book_value
from revolt_core.offer import evidence_ladder, k_for, price
from revolt_core.prior import in_service_years, prior_soh
from revolt_core.residual import (
    DEFAULT_ARTIFACTS_DIR,
    ResidualModel,
    load_model,
    predict,
)
from revolt_core.router import route
from revolt_core.tier_a import cell_imbalance, obd_source, partner_source
from revolt_core.timeline import (
    KalmanState,
    acquisition_signal,
    ageing_outlier,
    forecast,
    init_from_estimate,
    update,
    warranty_alert,
    warranty_window,
)
from revolt_core.types import (
    FLAG_ORDER,
    Alert,
    AppraisalEvidence,
    AppraisalResult,
    EvidenceSource,
    Flag,
    ForecastPoint,
    FusionResult,
    Tier,
    TimelineAlert,
    VehicleFacts,
    VehicleSpec,
)

__all__ = [
    "FORECAST_YEARS",
    "Artefacts",
    "appraise",
    "appraise_from_record",
    "cohort_rate",
    "load_artefacts",
]

#: The forecast chart in §11 spans ten years past the appraisal date.
FORECAST_YEARS = 10


@dataclass(frozen=True, slots=True)
class Artefacts:
    """Everything a versioned bundle contributes at serving time."""

    version: str
    cohort: pd.DataFrame
    k_usd_per_soh_pt: float
    k_source: str
    directory: Path


def load_artefacts(
    version: str | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
    cfg: ReVoltConfig | None = None,
) -> Artefacts:
    """Load the residual bundle, the cohort table and the fitted ``k``.

    ``version`` defaults to ``LATEST``. The cohort table is required (the offer is measured
    against it), while ``k`` falls back to the config default when ``k_fit.json`` is missing.
    """
    config = cfg or load_config()
    model = load_model(version=version, artifacts_dir=artifacts_dir)
    cohort = pd.read_parquet(model.directory / "cohort_ref.parquet")
    k, k_source = k_for(version=model.version, cfg=config, artifacts_dir=artifacts_dir)
    return Artefacts(
        version=model.version,
        cohort=cohort,
        k_usd_per_soh_pt=k,
        k_source=k_source,
        directory=model.directory,
    )


def cohort_rate(
    cohort: pd.DataFrame,
    model: str,
    fallback: float,
) -> float:
    """Cohort ageing rate (%/yr, positive) for ``model`` from its ``SoH_ref`` age curve.

    A linear fit over the model's ``(age_year, soh_ref)`` cells; the physics-prior ``r_base`` is
    the fallback when the cohort has fewer than two ages for that model.
    """
    rows = cohort[cohort["model"] == model].sort_values("age_year")
    if len(rows) < 2:
        return fallback
    ages = rows["age_year"].to_numpy(dtype=float)
    soh = rows["soh_ref"].to_numpy(dtype=float)
    slope = float(np.polyfit(ages, soh, 1)[0])
    return max(-slope, 0.0)


def _soh_ref(cohort: pd.DataFrame, model: str, age_years: float, fallback: float) -> float:
    """Cohort ``SoH_ref`` for this model/age, or the prior when the model is unknown."""
    rows = cohort[cohort["model"] == model].sort_values("age_year")
    if rows.empty:
        return fallback
    age_year = int(np.floor(age_years))
    cell = rows[rows["age_year"] == age_year]
    chosen = cell if not cell.empty else rows.iloc[[0]]
    return float(chosen["soh_ref"].iloc[0])


def _sorted_flags(flags: set[Flag]) -> tuple[Flag, ...]:
    return tuple(sorted(flags, key=lambda flag: FLAG_ORDER[flag]))


def _measurements(
    facts: VehicleFacts,
    visits: tuple[Any, ...],
) -> list[tuple[float, float]]:
    """``(t_years, soce)`` per service visit, in time order."""
    points = []
    for visit in visits:
        t = in_service_years(facts.in_service_date, visit.visited_at, facts.pack_replaced_on)
        points.append((t, float(visit.soce_pct)))
    return sorted(points)


def appraise(
    vehicle_facts: VehicleFacts,
    evidence: AppraisalEvidence,
    cfg: ReVoltConfig,
    artefacts: Artefacts,
    *,
    spec: VehicleSpec,
    model: ResidualModel | None = None,
    prior_ml_override: EvidenceSource | None = None,
    v_book_override: float | None = None,
    soh_ref_override: float | None = None,
) -> AppraisalResult:
    """Run the whole §7 pipeline for one vehicle and return the appraisal record.

    Args:
        vehicle_facts: Identity, age, mileage, climate and pack history (§6).
        evidence: OBD read, charging sessions and service visits; any may be empty.
        cfg: The loaded config.
        artefacts: The loaded model bundle, cohort table and fitted ``k``.
        spec: Catalogue facts (usable kWh, MSRP, pack cost, warranty, annual miles).
        model: A pre-loaded residual bundle; loaded from ``artefacts`` otherwise.
        prior_ml_override: Replace the prior+ML source with this explicit one (the API's
            ``vocabulary``/pinned-model escape hatch); everything else is still derived from
            the evidence. Used by the ml-service estimate endpoint and its golden tests.
        v_book_override: Use this book value instead of pricing it from MSRP and mileage (the
            gateway's MOCK vAuto adapter calls the book-value endpoint itself).
        soh_ref_override: Use this cohort ``SoH_ref`` instead of looking it up in the bundle.

    Returns:
        :class:`~revolt_core.types.AppraisalResult` with the fusion, flags, SHAP contributions,
        forecast, warranty probability, offer, Evidence Bonus ladder, route and alerts.
    """
    as_of = spec.warranty.as_of
    age = in_service_years(vehicle_facts.in_service_date, as_of, vehicle_facts.pack_replaced_on)
    prior = prior_soh(age, spec.dcfc_share, vehicle_facts.climate_zone, cfg)
    flags: set[Flag] = set()

    if vehicle_facts.pack_replaced_on is not None:
        flags.add(Flag.PACK_REPLACED)

    sessions = tuple(
        session
        for session in evidence.charge_sessions
        if vehicle_facts.pack_replaced_on is None
        or session.started_at is None
        or session.started_at >= vehicle_facts.pack_replaced_on
    )

    residual = predict(
        _residual_facts(vehicle_facts, spec, age),
        model=model
        or load_model(version=artefacts.version, artifacts_dir=artefacts.directory.parent),
        cfg=cfg,
    )

    obd_snapshot = evidence.obd
    has_history = bool(sessions or obd_snapshot is not None or evidence.service_visits)
    if prior_ml_override is not None:
        prior_ml = prior_ml_override
    elif has_history:
        prior_ml = EvidenceSource(
            name="prior_ml", tier=Tier.C, soh=residual.soh_c, sigma=residual.sigma_c
        )
    else:
        prior_ml = EvidenceSource(name="prior_ml", tier=Tier.D, soh=prior.soh0, sigma=prior.sigma)

    charging: EvidenceSource | None = None
    if sessions:
        estimate = estimate_capacity(sessions, spec.usable_kwh, cfg)
        if estimate is not None:
            charging = EvidenceSource(
                name="charging", tier=Tier.B, soh=estimate.soh_b, sigma=estimate.sigma_b
            )
            flags.update(estimate.flags)

    obd: EvidenceSource | None = None
    if obd_snapshot is not None:
        obd = obd_source(obd_snapshot.soce_pct, cfg)
        if obd_snapshot.cell_voltages_v:
            report = cell_imbalance(obd_snapshot.cell_voltages_v, cfg)
            if report.flag:
                flags.add(Flag.CELL_IMBALANCE)
    partner_source_value = (
        partner_source(evidence.partner.score_pct, cfg) if evidence.partner is not None else None
    )

    sources = [prior_ml]
    if charging is not None:
        sources.append(charging)
    if obd is not None:
        sources.append(obd)
    if partner_source_value is not None:
        sources.append(partner_source_value)

    penalties = [cfg.tierA.imbalance_sigma_mult] if Flag.CELL_IMBALANCE in flags else []
    fusion = fuse(sources, cfg, penalties=penalties)
    flags.update(fusion.flags)

    timeline = _replay_timeline(fusion, prior.rate, age, evidence, vehicle_facts, cfg)
    forecast_points = tuple(
        _forecast_point(timeline, age, float(year), cfg) for year in range(FORECAST_YEARS + 1)
    )

    window = warranty_window(
        timeline,
        spec.warranty,
        vehicle_facts.odometer_miles,
        spec.annual_miles,
        cfg,
    )
    alerts: list[TimelineAlert] = []
    if Flag.CONFLICT in flags:
        alerts.append(
            TimelineAlert(
                kind=Alert.CONFLICT_REVIEW,
                message="evidence sources disagree by more than the conflict band",
                value=fusion.sigma,
            )
        )
    warranty_alert_value = warranty_alert(window, spec.warranty, cfg)
    if warranty_alert_value is not None:
        alerts.append(warranty_alert_value)
    acquisition = acquisition_signal(fusion, spec.lease_end_months, cfg)
    if acquisition is not None:
        alerts.append(acquisition)
    outlier = ageing_outlier(
        timeline,
        cohort_rate(artefacts.cohort, spec.ev_model_id, cfg.prior.r_base),
        cfg,
    )
    if outlier is not None:
        alerts.append(outlier)

    def forecast_at(t_years: float) -> tuple[float, float]:
        return forecast(timeline, age + max(t_years, 0.0), cfg)

    v_book = (
        v_book_override
        if v_book_override is not None
        else book_value(spec.msrp_usd, age, vehicle_facts.odometer_miles, cfg=cfg)
    )
    soh_ref = (
        soh_ref_override
        if soh_ref_override is not None
        else _soh_ref(artefacts.cohort, spec.ev_model_id, age, prior.soh0)
    )
    offer = price(
        fusion,
        forecast_at,
        v_book,
        soh_ref,
        spec.pack_replacement_cost_usd,
        spec.warranty,
        cfg,
        artefacts.k_usd_per_soh_pt,
        k_source=artefacts.k_source,
    )

    # The ladder's first rung is the no-evidence appraisal — prior SoH_0 at σ_prior — so the
    # Evidence Bonus compares like with like: what the car is worth on VIN + miles alone.
    prior_only = EvidenceSource(name="prior_ml", tier=Tier.D, soh=prior.soh0, sigma=prior.sigma)
    stages: list[tuple[str, str, FusionResult | None]] = [
        ("prior_only", "Prior only", fuse([prior_only], cfg, penalties=penalties)),
        (
            "charging",
            "+ charging history",
            fuse([prior_ml, charging], cfg, penalties=penalties) if charging is not None else None,
        ),
    ]
    richer = [prior_ml] + [source for source in (charging, obd, partner_source_value) if source]
    stages.append(
        (
            "obd_partner",
            "+ OBD / partner",
            fuse(richer, cfg, penalties=penalties) if len(richer) > 1 else None,
        )
    )
    served = (
        "obd_partner"
        if obd is not None or partner_source_value is not None
        else "charging" if charging is not None else "prior_only"
    )
    ladder = evidence_ladder(
        stages,
        forecast_at=forecast_at,
        v_book=v_book,
        soh_ref=soh_ref,
        pack_cost=spec.pack_replacement_cost_usd,
        warranty_info=spec.warranty,
        cfg=cfg,
        k=artefacts.k_usd_per_soh_pt,
        k_source=artefacts.k_source,
        served=served,
    )

    decision = route(
        fusion,
        forecast_at,
        spec.warranty,
        cfg,
        odometer_miles=vehicle_facts.odometer_miles,
        flags=flags,
    )

    return AppraisalResult(
        fusion=fusion,
        flags=_sorted_flags(flags),
        shap_top=residual.shap_top,
        soh_c=residual.soh_c,
        sigma_c=residual.sigma_c,
        forecast=forecast_points,
        warranty=spec.warranty,
        p_below_floor=window.probability,
        offer=offer,
        ladder=ladder,
        route=decision,
        alerts=tuple(alerts),
        model_version=artefacts.version,
        config_hash=cfg.config_hash,
    )


def _forecast_point(
    state: KalmanState, age: float, t_years: float, cfg: ReVoltConfig
) -> ForecastPoint:
    mean, sigma = forecast(state, age + t_years, cfg)
    return ForecastPoint(t_years=t_years, mean=mean, sigma=sigma)


def _residual_facts(vehicle_facts: VehicleFacts, spec: VehicleSpec, age: float):
    from revolt_core.types import ResidualFacts

    return ResidualFacts(
        age_years=age,
        odometer_miles=vehicle_facts.odometer_miles,
        annual_miles=spec.annual_miles,
        dcfc_share=spec.dcfc_share,
        climate_zone=vehicle_facts.climate_zone,
        avg_parked_soc=spec.avg_parked_soc,
        chemistry=spec.chemistry,
        model=spec.ev_model_id,
    )


def _replay_timeline(
    fusion: FusionResult,
    prior_rate: float,
    age: float,
    evidence: AppraisalEvidence,
    vehicle_facts: VehicleFacts,
    cfg: ReVoltConfig,
) -> KalmanState:
    """Initialise from the fused estimate and replay every service visit."""
    state = init_from_estimate(fusion.soh_mean, fusion.sigma, -prior_rate, t=age)
    points = _measurements(vehicle_facts, evidence.service_visits)
    sigma_meas = cfg.tierA.sigma_obd
    for t, soce in points:
        if t < state.t:
            continue
        state = update(state, soce, sigma_meas, t, cfg)
    return state


def appraise_from_record(
    record: Any,
    cfg: ReVoltConfig | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
    *,
    as_of: date | None = None,
    artefacts: Artefacts | None = None,
) -> AppraisalResult:
    """Appraise one ``demo_cars.json``-shaped record (used by tests and the simulator demo)."""
    from revolt_core.demo_adapter import record_to_appraisal_inputs

    config = cfg or load_config()
    bundle = artefacts or load_artefacts(artifacts_dir=artifacts_dir, cfg=config)
    facts, evidence, spec = record_to_appraisal_inputs(record, as_of)
    return appraise(facts, evidence, config, bundle, spec=spec)
