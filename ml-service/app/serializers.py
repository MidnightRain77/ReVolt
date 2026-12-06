"""Map ``revolt_core`` dataclasses onto the response schemas.

Keeping the mapping in one place means the estimate, appraise and timeline views cannot drift:
they all render a ``FusionResult`` or an ``OfferBreakdown`` through the same function.
"""

from __future__ import annotations

import math

from revolt_core.types import (
    AppraisalResult,
    EvidenceLadder,
    ForecastPoint,
    FusionResult,
    OfferBreakdown,
    VehicleFacts,
    WarrantyInfo,
)

from app.schemas import (
    AppraisalResponse,
    Ci90Out,
    ContributionOut,
    EstimateResponse,
    ForecastOut,
    ForecastPointOut,
    FusionOut,
    LadderOut,
    LadderStepOut,
    OfferOut,
    RouteResponse,
    ShapOut,
    TimelineAlertOut,
    WarrantyOut,
)

__all__ = [
    "appraisal_response",
    "estimate_response",
    "forecast_out",
    "fusion_out",
    "ladder_out",
    "offer_out",
    "warranty_out",
]


def _ci90(fusion: FusionResult) -> Ci90Out:
    return Ci90Out(low=fusion.ci_low, high=fusion.ci_high)


def _contributions(fusion: FusionResult) -> list[ContributionOut]:
    return [
        ContributionOut(
            name=item.name,
            tier=item.tier,
            soh=item.soh,
            sigma=item.sigma,
            weight=item.weight,
            precision=item.precision,
        )
        for item in fusion.contributions
    ]


def fusion_out(fusion: FusionResult) -> FusionOut:
    """Render the fused estimate, always with its σ and 90% CI (§2.2)."""
    return FusionOut(
        soh_mean=fusion.soh_mean,
        sigma=fusion.sigma,
        lcb=fusion.lcb,
        ci90=_ci90(fusion),
        contributions=_contributions(fusion),
        flags=list(fusion.flags),
        tiers_present=list(fusion.tiers_present),
    )


def _points(points: tuple[ForecastPoint, ...]) -> list[ForecastPointOut]:
    return [
        ForecastPointOut(t_years=point.t_years, mean=point.mean, sigma=point.sigma)
        for point in points
    ]


def forecast_out(
    points: tuple[ForecastPoint, ...],
    warranty: WarrantyInfo,
    odometer_miles: float,
    annual_miles: float,
    p_below_floor: float,
) -> ForecastOut:
    """Render the forecast plus the §7.6 ``t_end`` (whichever warranty limit comes first)."""
    years_remaining = warranty.years_remaining()
    miles_remaining = warranty.miles_remaining(odometer_miles)
    years_to_miles = miles_remaining / annual_miles if annual_miles > 0 else math.inf
    t_end = min(years_remaining, years_to_miles)
    if not math.isfinite(t_end):
        t_end = years_remaining
    return ForecastOut(points=_points(points), t_end_years=t_end, p_below_floor=p_below_floor)


def offer_out(offer: OfferBreakdown) -> OfferOut:
    """Render one offer waterfall."""
    return OfferOut(
        v_book_usd=offer.v_book_usd,
        battery_adj_usd=offer.battery_adj_usd,
        reserve_usd=offer.reserve_usd,
        offer_usd=offer.offer_usd,
        k_usd_per_soh_pt=offer.k_usd_per_soh_pt,
        k_source=offer.k_source,
        soh_ref=offer.soh_ref,
        lcb=offer.lcb,
        p_below_floor=offer.p_below_floor,
        coverage=offer.coverage,
    )


def ladder_out(ladder: EvidenceLadder) -> LadderOut:
    """Render the Evidence Bonus ladder."""
    return LadderOut(
        steps=[
            LadderStepOut(
                name=step.name,
                label=step.label,
                available=step.available,
                offer=offer_out(step.offer) if step.offer is not None else None,
                bonus_usd=step.bonus_usd,
            )
            for step in ladder.steps
        ],
        evidence_bonus_usd=ladder.evidence_bonus_usd,
        next_evidence=ladder.next_evidence,
        next_achievable_bonus_usd=ladder.next_achievable_bonus_usd,
    )


def warranty_out(warranty: WarrantyInfo, odometer_miles: float) -> WarrantyOut:
    """Render warranty terms with their remaining years and miles on the appraisal date."""
    return WarrantyOut(
        years=warranty.years,
        miles=warranty.miles,
        soh_floor_pct=warranty.soh_floor_pct,
        ends_on=warranty.ends_on,
        as_of=warranty.as_of,
        years_remaining=warranty.years_remaining(),
        miles_remaining=warranty.miles_remaining(odometer_miles),
    )


def _shap(result: AppraisalResult) -> list[ShapOut]:
    return [
        ShapOut(feature=item.feature, value=item.value, contribution=item.contribution)
        for item in result.shap_top
    ]


def estimate_response(
    result: AppraisalResult, facts: VehicleFacts, annual_miles: float
) -> EstimateResponse:
    """§10 ``/v1/estimate`` view of an appraisal."""
    fusion = result.fusion
    return EstimateResponse(
        soh_mean=fusion.soh_mean,
        sigma=fusion.sigma,
        lcb=fusion.lcb,
        ci90=_ci90(fusion),
        contributions=_contributions(fusion),
        flags=list(result.flags),
        tiers_present=list(fusion.tiers_present),
        shap_top=_shap(result),
        forecast=forecast_out(
            result.forecast,
            result.warranty,
            facts.odometer_miles,
            annual_miles,
            result.p_below_floor,
        ),
        model_version=result.model_version,
        config_hash=result.config_hash,
    )


def appraisal_response(
    result: AppraisalResult, facts: VehicleFacts, annual_miles: float
) -> AppraisalResponse:
    """§10 ``/v1/appraise`` view: the whole appraisal record."""
    return AppraisalResponse(
        vin=facts.vin,
        as_of=result.warranty.as_of,
        fusion=fusion_out(result.fusion),
        flags=list(result.flags),
        shap_top=_shap(result),
        soh_c=result.soh_c,
        sigma_c=result.sigma_c,
        forecast=forecast_out(
            result.forecast,
            result.warranty,
            facts.odometer_miles,
            annual_miles,
            result.p_below_floor,
        ),
        warranty=warranty_out(result.warranty, facts.odometer_miles),
        p_below_floor=result.p_below_floor,
        offer=offer_out(result.offer),
        ladder=ladder_out(result.ladder),
        route=RouteResponse(route=result.route.route, reasons=list(result.route.reasons)),
        alerts=[
            TimelineAlertOut(kind=str(alert.kind), message=alert.message, value=alert.value)
            for alert in result.alerts
        ],
        model_version=result.model_version,
        config_hash=result.config_hash,
    )
