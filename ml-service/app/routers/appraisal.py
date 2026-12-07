"""The §10 appraisal endpoints: estimate, offer, route, explain and the full appraise.

Every endpoint reads the config and the model bundle from the startup context and returns a
pure function of its payload — no per-request state, so the service scales by adding replicas.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from revolt_core.config import ReVoltConfig
from revolt_core.llm import LLMService
from revolt_core.offer import evidence_ladder, price
from revolt_core.pipeline import appraise
from revolt_core.router import route as route_vehicle
from revolt_core.types import (
    EvidenceSource,
    FusionResult,
    RouteDecision,
    WarrantyInfo,
)

from app.schemas import (
    AppraisalRequest,
    AppraisalResponse,
    EstimateIn,
    EstimateResponse,
    ExplainRequest,
    ExplainResponse,
    OfferRequest,
    OfferResponse,
    RouteRequest,
    RouteResponse,
    WarrantyIn,
)
from app.llm import get_llm
from app.serializers import appraisal_response, estimate_response, ladder_out, offer_out
from app.service import ServiceContext, get_context, to_inputs

__all__ = ["router"]

router = APIRouter(prefix="/v1", tags=["appraisal"])


def _appraise(payload: AppraisalRequest, context: ServiceContext):
    """Run ``pipeline.appraise`` with the loaded bundle and any pinned prior+ML source."""
    facts, evidence, spec = to_inputs(payload)
    override = None
    if payload.prior_ml_override is not None:
        source = payload.prior_ml_override
        override = EvidenceSource(
            name=source.name, tier=source.tier, soh=source.soh, sigma=source.sigma
        )
    result = appraise(
        facts,
        evidence,
        context.cfg,
        context.artefacts,
        spec=spec,
        model=context.model,
        prior_ml_override=override,
        v_book_override=payload.v_book_usd,
        soh_ref_override=payload.soh_ref,
    )
    return facts, spec, result


def _warranty(as_of: date, warranty: WarrantyIn) -> WarrantyInfo:
    return WarrantyInfo(
        years=warranty.years,
        miles=warranty.miles,
        soh_floor_pct=warranty.soh_floor_pct,
        ends_on=warranty.ends_on,
        as_of=as_of,
    )


def _fusion(estimate: EstimateIn, cfg: ReVoltConfig) -> FusionResult:
    """Rebuild the fused-estimate view a caller supplies to /offer and /route."""
    z90 = cfg.fusion.z90
    lcb = estimate.lcb if estimate.lcb is not None else estimate.soh_mean - z90 * estimate.sigma
    return FusionResult(
        soh_mean=estimate.soh_mean,
        sigma=estimate.sigma,
        ci_low=lcb,
        ci_high=estimate.soh_mean + z90 * estimate.sigma,
        lcb=lcb,
    )


def _forecast_at(mean: float, sigma: float):
    """A forecast fixed at the reserve horizon, matching the caller's estimate view."""

    def forecast(_t_years: float) -> tuple[float, float]:
        return mean, sigma

    return forecast


@router.post(
    "/estimate",
    response_model=EstimateResponse,
    summary="Estimate State of Health with its uncertainty",
    description=(
        "Fuses every available evidence tier into one SoH with σ, a 90% CI, the LCB, the "
        "per-source weights, the SHAP contributions and the 0–10 year forecast."
    ),
)
def estimate(
    payload: AppraisalRequest, context: ServiceContext = Depends(get_context)
) -> EstimateResponse:
    facts, spec, result = _appraise(payload, context)
    return estimate_response(result, facts, spec.annual_miles)


@router.post(
    "/offer",
    response_model=OfferResponse,
    summary="Price the risk-aware trade-in offer",
    description=(
        "Offer = V_book + k·(LCB − SoH_ref) − Reserve, with the Evidence Bonus ladder for the "
        "stages the caller supplies."
    ),
)
def offer(payload: OfferRequest, context: ServiceContext = Depends(get_context)) -> OfferResponse:
    cfg = context.cfg
    warranty = _warranty(payload.as_of, payload.warranty)
    forecast_at = _forecast_at(payload.forecast.mean, payload.forecast.sigma)
    k = (
        payload.k_usd_per_soh_pt
        if payload.k_usd_per_soh_pt is not None
        else context.artefacts.k_usd_per_soh_pt
    )
    k_source = "request" if payload.k_usd_per_soh_pt is not None else context.artefacts.k_source
    breakdown = price(
        _fusion(payload.estimate, cfg),
        forecast_at,
        payload.v_book_usd,
        payload.soh_ref,
        payload.pack_replacement_cost_usd,
        warranty,
        cfg,
        k,
        k_source=k_source,
    )
    stages = [
        (
            stage.name,
            stage.label,
            _fusion(stage.estimate, cfg) if stage.estimate is not None else None,
        )
        for stage in payload.stages
    ]
    ladder = evidence_ladder(
        stages,
        forecast_at=forecast_at,
        v_book=payload.v_book_usd,
        soh_ref=payload.soh_ref,
        pack_cost=payload.pack_replacement_cost_usd,
        warranty_info=warranty,
        cfg=cfg,
        k=k,
        k_source=k_source,
    )
    return OfferResponse(**offer_out(breakdown).model_dump(), evidence_bonus=ladder_out(ladder))


@router.post(
    "/route",
    response_model=RouteResponse,
    summary="Choose the disposition",
    description="Runs the §7.7 router (first match wins) and returns every check it evaluated.",
)
def route(payload: RouteRequest, context: ServiceContext = Depends(get_context)) -> RouteResponse:
    decision: RouteDecision = route_vehicle(
        _fusion(payload.estimate, context.cfg),
        _forecast_at(payload.forecast.mean, payload.forecast.sigma),
        _warranty(payload.as_of, payload.warranty),
        context.cfg,
        odometer_miles=payload.odometer_miles,
        flags=payload.flags,
    )
    return RouteResponse(route=decision.route, reasons=list(decision.reasons))


@router.post(
    "/appraise",
    response_model=AppraisalResponse,
    summary="Run the whole appraisal pipeline",
    description=(
        "Evidence in, appraisal out: fusion, flags, SHAP, forecast, warranty window, offer, "
        "Evidence Bonus ladder, disposition route and service-lane alerts."
    ),
)
def appraise_vehicle(
    payload: AppraisalRequest, context: ServiceContext = Depends(get_context)
) -> AppraisalResponse:
    facts, spec, result = _appraise(payload, context)
    return appraisal_response(result, facts, spec.annual_miles)


@router.post(
    "/explain",
    response_model=ExplainResponse,
    summary="Explain a computed appraisal in plain language",
    description=(
        "Rephrases only numbers already present in the payload. Every model answer passes the "
        "numeric guardrail; on a mismatch the deterministic template is returned and "
        "guardrail_triggered is true. It never changes a decision (§2.5, §15)."
    ),
)
def explain(
    payload: ExplainRequest, request: Request, llm: LLMService = Depends(get_llm)
) -> ExplainResponse:
    result = llm.explain(payload.payload, payload.audience)
    return ExplainResponse(**result.as_dict())
