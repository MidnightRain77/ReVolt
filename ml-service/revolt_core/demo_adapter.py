"""Turn a ``demo_cars.json`` record into the typed inputs ``appraise()`` takes.

The demo fleet is the one fixed input the whole product is demonstrated and tested against
(CLAUDE.md §11), so the mapping lives in ``revolt_core`` rather than in a test helper: the app,
the evaluation and the tests then read the same file the same way.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from revolt_core.types import (
    AppraisalEvidence,
    ChargerType,
    ChargeSession,
    ClimateZone,
    ObdSnapshot,
    ServiceVisit,
    VehicleFacts,
    VehicleSpec,
    WarrantyInfo,
)

__all__ = ["record_to_appraisal_inputs"]


def _as_of(record: Mapping[str, Any], as_of: date | None) -> date:
    if as_of is not None:
        return as_of
    raw = record.get("as_of")
    if not raw:
        raise ValueError("record has no 'as_of' — pass one explicitly")
    return date.fromisoformat(str(raw))


def record_to_appraisal_inputs(
    record: Mapping[str, Any],
    as_of: date | None = None,
) -> tuple[VehicleFacts, AppraisalEvidence, VehicleSpec]:
    """Map one demo-car record to ``(facts, evidence, spec)``."""
    warranty_raw = record["warranty"]
    warranty = WarrantyInfo(
        years=int(warranty_raw["years"]),
        miles=float(warranty_raw["miles"]),
        soh_floor_pct=float(warranty_raw["soh_floor_pct"]),
        ends_on=date.fromisoformat(str(warranty_raw["ends_on"])),
        as_of=_as_of(record, as_of),
    )

    facts = VehicleFacts(
        vin=str(record["vin"]),
        model_year=int(record["model_year"]),
        odometer_miles=float(record["odometer_miles"]),
        climate_zone=ClimateZone(str(record["climate_zone"])),
        in_service_date=date.fromisoformat(str(record["in_service_date"])),
        pack_replaced_on=(
            date.fromisoformat(str(record["pack_replaced_on"]))
            if record.get("pack_replaced_on")
            else None
        ),
        is_synthetic=bool(record.get("is_synthetic", False)),
    )

    evidence_raw = record.get("evidence") or {}
    obd_raw = evidence_raw.get("obd")
    obd = (
        ObdSnapshot(
            soce_pct=float(obd_raw["soce_pct"]),
            cell_voltages_v=tuple(obd_raw.get("cell_voltages_v") or ()) or None,
            pack_temp_c=obd_raw.get("pack_temp_c"),
        )
        if obd_raw
        else None
    )

    sessions = tuple(
        ChargeSession(
            delta_soc_pct=float(session["soc_end"]) - float(session["soc_start"]),
            kwh_grid=float(session["kwh_grid"]),
            charger_type=ChargerType(str(session["charger_type"])),
            ambient_c=session.get("ambient_c"),
            started_at=date.fromisoformat(str(session["started_at"])),
        )
        for session in evidence_raw.get("charge_sessions") or ()
    )
    visits = tuple(
        ServiceVisit(
            visited_at=date.fromisoformat(str(visit["visited_at"])),
            soce_pct=float(visit["soce_pct"]),
            odometer_miles=float(visit["odometer_miles"]),
        )
        for visit in evidence_raw.get("service_visits") or ()
    )

    spec = VehicleSpec(
        ev_model_id=str(record["ev_model_id"]),
        chemistry=str(record["chemistry"]),
        usable_kwh=float(record["usable_kwh"]),
        msrp_usd=float(record["msrp_usd"]),
        pack_replacement_cost_usd=float(record["pack_replacement_cost_usd"]),
        warranty=warranty,
        annual_miles=float(record["annual_miles"]),
        dcfc_share=float(record["dcfc_share"]),
        avg_parked_soc=float(record["avg_parked_soc"]),
        lease_end_months=record.get("lease_end_months"),
    )

    evidence = AppraisalEvidence(obd=obd, charge_sessions=sessions, service_visits=visits)
    return facts, evidence, spec
