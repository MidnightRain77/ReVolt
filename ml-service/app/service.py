"""Glue between the HTTP layer and ``revolt_core``: context, request mapping, readiness.

The ml-service is stateless (CLAUDE.md §4): the config and the model bundle are loaded once at
startup and then only read, so every request is a pure function of the payload.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from fastapi import HTTPException, Request
from revolt_core.config import ReVoltConfig
from revolt_core.pipeline import Artefacts
from revolt_core.residual import ResidualModel
from revolt_core.types import (
    AppraisalEvidence,
    ChargerType,
    ChargeSession,
    ObdSnapshot,
    PartnerScore,
    ServiceVisit,
    VehicleFacts,
    VehicleSpec,
    WarrantyInfo,
)

from app.schemas import AppraisalRequest
from app.settings import Settings

if TYPE_CHECKING:
    from app.schemas import EvidenceIn

__all__ = ["ServiceContext", "get_context", "to_inputs"]


@dataclass(frozen=True, slots=True)
class ServiceContext:
    """Everything loaded once per worker at startup."""

    settings: Settings
    cfg: ReVoltConfig
    artefacts: Artefacts
    model: ResidualModel


def get_context(request: Request) -> ServiceContext:
    """FastAPI dependency: the loaded context, or a 503 problem when startup failed."""
    context: ServiceContext | None = getattr(request.app.state, "context", None)
    if context is None:
        reason = getattr(request.app.state, "startup_error", None) or "startup is not complete"
        raise HTTPException(status_code=503, detail=f"service not ready: {reason}")
    return context


def _evidence(payload: EvidenceIn) -> AppraisalEvidence:
    obd = (
        ObdSnapshot(
            soce_pct=payload.obd.soce_pct,
            cell_voltages_v=tuple(payload.obd.cell_voltages_v or ()) or None,
            pack_temp_c=payload.obd.pack_temp_c,
        )
        if payload.obd is not None
        else None
    )
    sessions = tuple(
        ChargeSession(
            delta_soc_pct=session.delta_soc_pct,
            kwh_grid=session.kwh_grid,
            charger_type=ChargerType(session.charger_type),
            ambient_c=session.ambient_c,
            started_at=session.started_at,
        )
        for session in payload.charge_sessions
    )
    visits = tuple(
        ServiceVisit(
            visited_at=visit.visited_at,
            soce_pct=visit.soce_pct,
            odometer_miles=visit.odometer_miles,
        )
        for visit in payload.service_visits
    )
    partner = (
        PartnerScore(score_pct=payload.partner.score_pct, vendor=payload.partner.vendor)
        if payload.partner is not None
        else None
    )
    return AppraisalEvidence(
        obd=obd, charge_sessions=sessions, service_visits=visits, partner=partner
    )


def to_inputs(payload: AppraisalRequest) -> tuple[VehicleFacts, AppraisalEvidence, VehicleSpec]:
    """Map the request schema onto the typed ``revolt_core`` inputs.

    ``as_of`` is the single appraisal date: it seeds the warranty object and therefore the age,
    the forecast and every coverage decision (§7.6).
    """
    as_of: date = payload.as_of or date.today()
    vehicle = payload.vehicle
    spec = payload.spec

    warranty = WarrantyInfo(
        years=spec.warranty.years,
        miles=spec.warranty.miles,
        soh_floor_pct=spec.warranty.soh_floor_pct,
        ends_on=spec.warranty.ends_on,
        as_of=as_of,
    )
    facts = VehicleFacts(
        vin=vehicle.vin,
        model_year=vehicle.model_year,
        odometer_miles=vehicle.odometer_miles,
        climate_zone=vehicle.climate_zone,
        in_service_date=vehicle.in_service_date,
        pack_replaced_on=vehicle.pack_replaced_on,
        is_synthetic=vehicle.is_synthetic,
    )
    vehicle_spec = VehicleSpec(
        ev_model_id=spec.ev_model_id,
        chemistry=spec.chemistry,
        usable_kwh=spec.usable_kwh,
        msrp_usd=spec.msrp_usd,
        pack_replacement_cost_usd=spec.pack_replacement_cost_usd,
        warranty=warranty,
        annual_miles=spec.annual_miles,
        dcfc_share=spec.dcfc_share,
        avg_parked_soc=spec.avg_parked_soc,
        lease_end_months=spec.lease_end_months,
        recall_open=spec.recall_open,
    )
    return facts, _evidence(payload.evidence), vehicle_spec
