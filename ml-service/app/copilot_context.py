"""Hypothetical evidence for the copilot's ``what_if_evidence`` tool (CLAUDE.md §15).

The ml-service is stateless, so the gateway sends the appraisal inputs it stored with the
appraisal (``vin_context.appraisal_input``). This module rebuilds typed inputs, adds synthetic
evidence and re-runs the real pipeline — the same code that priced the stored appraisal, not a
second implementation. Every result is labelled hypothetical.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from revolt_core.pipeline import appraise
from revolt_core.types import ChargerType, ChargeSession, ObdSnapshot

from app.schemas import AppraisalRequest
from app.service import ServiceContext, to_inputs

__all__ = ["build_what_if"]

_MIN_SESSIONS = 3
_SIMULATED_DELTA_SOC = 45.0


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _baseline_soh(context: Mapping[str, Any]) -> float:
    appraisal = context.get("appraisal") or {}
    fusion = appraisal.get("fusion") if isinstance(appraisal, Mapping) else None
    if isinstance(fusion, Mapping):
        mean = _num(fusion.get("soh_mean"))
        if mean is not None:
            return mean
    mean = _num(appraisal.get("soh_mean")) if isinstance(appraisal, Mapping) else None
    return mean if mean is not None else 90.0


def _baseline_offer(context: Mapping[str, Any]) -> float | None:
    appraisal = context.get("appraisal") or {}
    offer = appraisal.get("offer") if isinstance(appraisal, Mapping) else None
    if isinstance(offer, Mapping):
        return _num(offer.get("offer_usd"))
    return _num(appraisal.get("offer_usd")) if isinstance(appraisal, Mapping) else None


def build_what_if(
    service: ServiceContext, vin_context: Mapping[str, Any]
) -> Callable[[str], Mapping[str, Any]] | None:
    """Return ``add -> numbers``, or ``None`` when the caller did not supply the inputs."""
    raw = vin_context.get("appraisal_input")
    if not isinstance(raw, Mapping) or not raw:
        return None

    try:
        payload = AppraisalRequest.model_validate(raw)
        facts, evidence, spec = to_inputs(payload)
    except Exception:  # noqa: BLE001 — a malformed context disables the tool, not the chat
        return None

    baseline_offer = _baseline_offer(vin_context)
    soh = _baseline_soh(vin_context)

    def run(add: str) -> Mapping[str, Any]:
        if add == "obd":
            hypothetical = replace(
                evidence,
                obd=ObdSnapshot(soce_pct=round(min(100.0, max(55.0, soh)), 2), pack_temp_c=25.0),
            )
        elif add == "charging":
            capacity = spec.usable_kwh * soh / 100.0
            kwh = capacity * (_SIMULATED_DELTA_SOC / 100.0) / service.cfg.capacity.eta_ac
            hypothetical = replace(
                evidence,
                charge_sessions=tuple(
                    ChargeSession(
                        delta_soc_pct=_SIMULATED_DELTA_SOC,
                        kwh_grid=kwh,
                        charger_type=ChargerType.AC,
                        ambient_c=20.0,
                        started_at=None,
                    )
                    for _ in range(_MIN_SESSIONS)
                ),
            )
        else:
            return {"add": add, "error": "unsupported", "hypothetical": True}

        result = appraise(
            facts,
            hypothetical,
            service.cfg,
            service.artefacts,
            spec=spec,
            model=service.model,
        )
        offer_usd = result.offer.offer_usd
        return {
            "hypothetical": True,
            "add": add,
            "soh_mean": round(result.fusion.soh_mean, 3),
            "sigma": round(result.fusion.sigma, 4),
            "ci90": {
                "low": round(result.fusion.ci_low, 3),
                "high": round(result.fusion.ci_high, 3),
            },
            "lcb": round(result.fusion.lcb, 3),
            "offer_usd": round(offer_usd, 2),
            "route": result.route.route.value,
            "delta_offer_usd": (
                round(offer_usd - baseline_offer, 2) if baseline_offer is not None else None
            ),
        }

    return run
