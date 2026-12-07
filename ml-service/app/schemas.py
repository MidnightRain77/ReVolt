"""Request and response schemas for the ml-service API (CLAUDE.md §10).

Every model forbids unknown fields, so a gateway typo fails loudly with a 422 instead of being
silently ignored, and every field carries a description that lands in ``/docs``. The
``AppraisalRequest`` example is demo Car 1 (CLAUDE.md §11) with its charging history trimmed to
three sessions so the OpenAPI example stays readable.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from revolt_core.types import ChargerType, ClimateZone, Flag, Route, Tier

__all__ = [
    "AppraisalRequest",
    "AppraisalResponse",
    "BookValueRequest",
    "BookValueResponse",
    "Ci90Out",
    "CohortCellOut",
    "CohortResponse",
    "ContributionOut",
    "EstimateIn",
    "EstimateResponse",
    "EvidenceIn",
    "ExplainRequest",
    "ExplainResponse",
    "ForecastOut",
    "ForecastPointOut",
    "FusionOut",
    "HealthResponse",
    "KalmanStateIn",
    "KalmanStateOut",
    "LadderOut",
    "LadderStepOut",
    "ObdIn",
    "OfferOut",
    "OfferRequest",
    "OfferResponse",
    "PartnerIn",
    "PricingForecastIn",
    "ReadyResponse",
    "RouteRequest",
    "RouteResponse",
    "ShapOut",
    "SourceIn",
    "SpecIn",
    "StageIn",
    "TimelineAlertOut",
    "TimelineForecastRequest",
    "SimNextObdRequest",
    "SimNextObdResponse",
    "TimelineForecastResponse",
    "TimelineUpdateRequest",
    "VehicleIn",
    "VersionResponse",
    "WarrantyIn",
    "WarrantyOut",
]

_STARTED_AT_EXAMPLE = "2025-03-11"
DEMO_CAR_1_EXAMPLE: dict[str, Any] = {
    "as_of": "2026-12-01",
    "vehicle": {
        "vin": "5YJ3EA1S8PF900001",
        "model_year": 2023,
        "odometer_miles": 28450.0,
        "climate_zone": "MILD",
        "in_service_date": "2023-03-01",
        "pack_replaced_on": None,
        "is_synthetic": True,
    },
    "spec": {
        "ev_model_id": "tesla-model-3",
        "chemistry": "LFP",
        "usable_kwh": 60.0,
        "msrp_usd": 40000.0,
        "pack_replacement_cost_usd": 12800.0,
        "annual_miles": 8500.0,
        "dcfc_share": 0.05,
        "avg_parked_soc": 62.0,
        "lease_end_months": 14,
        "recall_open": False,
        "warranty": {
            "years": 8,
            "miles": 120000,
            "soh_floor_pct": 70.0,
            "ends_on": "2031-03-01",
        },
    },
    "evidence": {
        "obd": {
            "soce_pct": 95.7,
            "cell_voltages_v": [3.6982, 3.7016, 3.7005, 3.6893],
            "pack_temp_c": 24.1,
        },
        "charge_sessions": [
            {
                "delta_soc_pct": 42.6,
                "kwh_grid": 27.667,
                "charger_type": "AC",
                "ambient_c": 9.1,
                "started_at": _STARTED_AT_EXAMPLE,
            },
            {
                "delta_soc_pct": 41.3,
                "kwh_grid": 26.226,
                "charger_type": "AC",
                "ambient_c": 18.2,
                "started_at": "2025-04-15",
            },
            {
                "delta_soc_pct": 40.0,
                "kwh_grid": 25.344,
                "charger_type": "AC",
                "ambient_c": 12.3,
                "started_at": "2025-05-23",
            },
        ],
        "service_visits": [],
        "partner": None,
    },
    "prior_ml_override": None,
}


class _Strict(BaseModel):
    """Shared settings: reject unknown fields, keep the OpenAPI schema explicit."""

    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- inputs


class WarrantyIn(_Strict):
    """Warranty terms (CLAUDE.md §6 ``ev_model``). The appraisal date comes from the request."""

    years: int = Field(ge=0, le=30, description="Warranty term in years.", examples=[8])
    miles: float = Field(ge=0, description="Warranty mileage limit.", examples=[120000.0])
    soh_floor_pct: float = Field(
        ge=0,
        le=100,
        description="SoH floor the warranty guarantees (§7.6 uses it for the alert).",
        examples=[70.0],
    )
    ends_on: date = Field(description="Date the warranty term ends.", examples=["2031-03-01"])


class VehicleIn(_Strict):
    """Vehicle identity and history (CLAUDE.md §6 ``vehicle``)."""

    vin: str = Field(min_length=1, description="VIN — the only vehicle identifier used.")
    model_year: int = Field(ge=1990, le=2100, description="Model year.", examples=[2023])
    odometer_miles: float = Field(
        ge=0, description="Current odometer, in miles.", examples=[28450.0]
    )
    climate_zone: ClimateZone = Field(
        description="Climate zone the vehicle operates in (HOT adds ageing in §7.2)."
    )
    in_service_date: date = Field(
        description="Date the vehicle entered service.", examples=["2023-03-01"]
    )
    pack_replaced_on: date | None = Field(
        default=None,
        description="Pack replacement date; resets the ageing clock when set.",
    )
    is_synthetic: bool = Field(
        default=False, description="True when the record comes from the synthetic fleet."
    )


class SpecIn(_Strict):
    """Catalogue facts the appraisal needs beyond the vehicle record (CLAUDE.md §6)."""

    ev_model_id: str = Field(
        min_length=1,
        description="Catalogue model id, e.g. tesla-model-3.",
        examples=["tesla-model-3"],
    )
    chemistry: str = Field(
        min_length=1, description="Pack chemistry (NMC or LFP).", examples=["LFP"]
    )
    usable_kwh: float = Field(gt=0, description="Usable capacity of a new pack.", examples=[60.0])
    msrp_usd: float = Field(gt=0, description="Original MSRP, for the mock vAuto book value.")
    pack_replacement_cost_usd: float = Field(
        ge=0, description="Pack replacement cost; the risk reserve's exposure.", examples=[12800.0]
    )
    annual_miles: float = Field(
        ge=0,
        description="Expected annual mileage, for the warranty mileage horizon.",
        examples=[8500.0],
    )
    dcfc_share: float = Field(
        ge=0, le=1, description="Fraction of charging that is DC fast charging.", examples=[0.05]
    )
    avg_parked_soc: float = Field(
        ge=0, le=100, description="Average parked state of charge (%).", examples=[62.0]
    )
    lease_end_months: int | None = Field(
        default=None, ge=0, description="Months until lease end, if leased (§7.6 Path B)."
    )
    recall_open: bool = Field(
        default=False, description="An open battery recall blocks CPO (§7.7 rule 2)."
    )
    warranty: WarrantyIn = Field(description="Warranty terms for this model.")


class ObdIn(_Strict):
    """A Tier A OBD read (§7.4)."""

    soce_pct: float = Field(
        ge=0,
        le=100,
        description="BMS-reported State of Certified Energy (SoH), in %.",
        examples=[95.7],
    )
    cell_voltages_v: list[float] | None = Field(
        default=None, description="Resting cell-group voltages in volts, for the imbalance test."
    )
    pack_temp_c: float | None = Field(default=None, description="Pack temperature at capture, °C.")


class ChargeSessionIn(_Strict):
    """One charging session, reduced to the fields §7.1 needs."""

    delta_soc_pct: float = Field(
        gt=0, le=100, description="SOC gained during the session (%).", examples=[42.6]
    )
    kwh_grid: float = Field(
        gt=0, description="Energy delivered at the wall, in kWh.", examples=[27.667]
    )
    charger_type: ChargerType = Field(description="AC or DC — selects the efficiency used.")
    ambient_c: float | None = Field(default=None, description="Ambient temperature, °C.")
    started_at: date | None = Field(
        default=None, description="Session date (for pack-replacement filtering)."
    )


class ServiceVisitIn(_Strict):
    """One service-lane read replayed through the Kalman filter (§7.6)."""

    visited_at: date = Field(description="Visit date.", examples=["2025-09-14"])
    soce_pct: float = Field(ge=0, le=100, description="BMS-reported SoH at the visit.")
    odometer_miles: float = Field(ge=0, description="Odometer at the visit.")


class PartnerIn(_Strict):
    """A third-party modelled battery score (§7.4), bias-corrected before fusion."""

    score_pct: float = Field(ge=0, le=100, description="Vendor-reported battery score (%).")
    vendor: str = Field(default="partner", description="Vendor label, for provenance.")


class EvidenceIn(_Strict):
    """Every piece of evidence a caller has for one vehicle; all fields are optional."""

    obd: ObdIn | None = Field(default=None, description="Latest OBD / BMS reading.")
    charge_sessions: list[ChargeSessionIn] = Field(
        default_factory=list, description="Charging sessions for the Tier B capacity estimate."
    )
    service_visits: list[ServiceVisitIn] = Field(
        default_factory=list, description="Service-lane SoH reads, in any order."
    )
    partner: PartnerIn | None = Field(default=None, description="Optional third-party score.")


class SourceIn(_Strict):
    """One evidence source ready for fusion: ``(name, tier, soh, sigma)`` (§7.5)."""

    name: str = Field(
        min_length=1, description="Source name, e.g. prior_ml.", examples=["prior_ml"]
    )
    tier: Tier = Field(description="Evidence tier: A measured, B observed, C history, D prior.")
    soh: float = Field(description="SoH estimate, in points.", examples=[90.5])
    sigma: float = Field(gt=0, description="Standard deviation of the estimate, in SoH points.")


class AppraisalRequest(_Strict):
    """Everything needed to appraise one vehicle (CLAUDE.md §7)."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": DEMO_CAR_1_EXAMPLE})

    as_of: date | None = Field(
        default=None,
        description=(
            "Appraisal date. Defaults to today; pass it explicitly for reproducible results."
        ),
        examples=["2026-12-01"],
    )
    vehicle: VehicleIn = Field(description="Vehicle identity and history.")
    spec: SpecIn = Field(description="Catalogue facts and warranty terms.")
    evidence: EvidenceIn = Field(
        default_factory=EvidenceIn, description="Available evidence; empty means VIN + miles only."
    )
    prior_ml_override: SourceIn | None = Field(
        default=None,
        description=(
            "Optional explicit prior+ML source, for callers that already hold a pinned model "
            "output. Charging, OBD and partner sources are still derived from the evidence."
        ),
    )
    v_book_usd: float | None = Field(
        default=None,
        ge=0,
        description=(
            "Book value supplied by the caller (the gateway's MOCK vAuto adapter). Omit to price "
            "it from MSRP and mileage in this service."
        ),
    )
    soh_ref: float | None = Field(
        default=None,
        description=(
            "Cohort SoH_ref supplied by the caller. Omit to look it up in the model bundle."
        ),
    )


class EstimateIn(_Strict):
    """A fused SoH estimate, as returned by ``/v1/estimate`` (the §10 ``estimate`` input)."""

    soh_mean: float = Field(description="Fused SoH, in points.", examples=[89.19])
    sigma: float = Field(
        gt=0, description="Fused standard deviation, in SoH points.", examples=[0.59]
    )
    lcb: float | None = Field(
        default=None,
        description="Lower confidence bound; defaults to soh_mean − 1.645·sigma.",
        examples=[88.22],
    )


class PricingForecastIn(_Strict):
    """The forecast point the reserve is priced at (resale + horizon, §7.7)."""

    mean: float = Field(description="Forecast mean SoH at the reserve horizon.", examples=[74.0])
    sigma: float = Field(gt=0, description="Forecast σ at that horizon.", examples=[3.0])


class StageIn(_Strict):
    """One rung of the Evidence Bonus ladder; ``estimate`` null means "not available yet"."""

    name: str = Field(min_length=1, description="Stage id, e.g. charging.")
    label: str = Field(min_length=1, description="Human label, e.g. + charging history.")
    estimate: EstimateIn | None = Field(default=None, description="Estimate for this evidence set.")


class OfferRequest(_Strict):
    """Price one trade-in from an estimate, a book value and a cohort reference (§7.7)."""

    as_of: date = Field(description="Appraisal date, used for warranty coverage at resale.")
    estimate: EstimateIn = Field(description="The fused estimate being priced.")
    v_book_usd: float = Field(
        ge=0, description="Mock vAuto book value, in USD.", examples=[20000.0]
    )
    soh_ref: float = Field(description="Cohort median SoH for this model and age.", examples=[90.0])
    pack_replacement_cost_usd: float = Field(
        ge=0, description="Pack replacement cost, the reserve's exposure.", examples=[15000.0]
    )
    warranty: WarrantyIn = Field(description="Warranty terms, for coverage at resale.")
    forecast: PricingForecastIn = Field(description="Forecast at resale + reserve horizon.")
    k_usd_per_soh_pt: float | None = Field(
        default=None,
        gt=0,
        description=(
            "Price with this USD per SoH point instead of the fitted k from the model bundle. "
            "Omit to use the trained value (recommended)."
        ),
    )
    stages: list[StageIn] = Field(
        default_factory=list,
        description="Ordered Evidence Bonus rungs; the first available rung is the baseline.",
    )


class RouteRequest(_Strict):
    """Run the §7.7 disposition router for one estimate."""

    as_of: date = Field(description="Appraisal date, for the remaining warranty term.")
    estimate: EstimateIn = Field(description="The fused estimate to route.")
    flags: list[Flag] = Field(default_factory=list, description="Appraisal flags.")
    warranty: WarrantyIn = Field(description="Warranty terms.")
    forecast: PricingForecastIn = Field(description="Forecast at the wholesale resale horizon.")
    odometer_miles: float = Field(
        ge=0, description="Current odometer, for the warranty miles check."
    )


class KalmanStateIn(_Strict):
    """The §7.6 two-state Kalman filter state (``x = [SoH, rate]`` and its covariance)."""

    t: float = Field(description="Time of the state, in years since in-service.")
    soh: float = Field(description="Filtered SoH, in points.")
    rate: float = Field(description="Filtered ageing rate, %/yr (negative while ageing).")
    p_soh: float = Field(ge=0, description="P00, the SoH variance.")
    p_cross: float = Field(description="P01, the SoH/rate covariance.")
    p_rate: float = Field(ge=0, description="P11, the rate variance.")


class TimelineUpdateRequest(_Strict):
    """Fuse one measurement into the timeline filter (§7.6 ``timeline.update``)."""

    state: KalmanStateIn = Field(description="Current filter state.")
    z: float = Field(description="Measured SoH (an OBD SOCE or a fused SoH).")
    sigma_meas: float = Field(gt=0, description="Measurement standard deviation.")
    t: float = Field(description="Measurement time, in years since in-service.")

    @model_validator(mode="after")
    def _time_not_backwards(self) -> TimelineUpdateRequest:
        if self.t < self.state.t:
            raise ValueError("t cannot precede state.t: the filter never runs backwards")
        return self


class TimelineForecastRequest(_Strict):
    """Forecast SoH and σ at a future time (§7.6 ``timeline.forecast``)."""

    state: KalmanStateIn = Field(description="Current filter state.")
    t_future: float = Field(description="Horizon, in years since in-service.")

    @model_validator(mode="after")
    def _forecast_not_backwards(self) -> TimelineForecastRequest:
        if self.t_future < self.state.t:
            raise ValueError("t_future cannot precede state.t")
        return self


class ExplainRequest(_Strict):
    """Request a plain-language explanation of an already-computed appraisal.

    ``appraisal_json`` is the documented field; ``appraisal`` is accepted for backwards
    compatibility with the template-only endpoint that shipped first.
    """

    appraisal_json: dict[str, Any] | None = Field(
        default=None, description="The computed appraisal JSON the text may only rephrase."
    )
    appraisal: dict[str, Any] | None = Field(
        default=None, description="Deprecated alias of appraisal_json."
    )
    audience: Literal["appraiser", "customer"] = Field(
        default="appraiser", description="Who the explanation is written for."
    )

    @model_validator(mode="after")
    def _one_payload(self) -> "ExplainRequest":
        if self.appraisal_json is None and self.appraisal is None:
            raise ValueError("appraisal_json is required")
        return self

    @property
    def payload(self) -> dict[str, Any]:
        return self.appraisal_json if self.appraisal_json is not None else (self.appraisal or {})


class CopilotMessage(_Strict):
    """One chat turn for the copilot."""

    role: Literal["user", "assistant"] = Field(description="Who said it.")
    content: str = Field(min_length=1, max_length=4000, description="The message text.")


class CopilotRequest(_Strict):
    """A copilot conversation plus the read-only vehicle context the tools may read."""

    messages: list[CopilotMessage] = Field(min_length=1, description="Conversation, oldest first.")
    vin_context: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "The stored appraisal, timeline and appraisal_input for one VIN. The service is "
            "stateless, so the caller supplies what the read-only tools may inspect."
        ),
    )


class BookValueRequest(_Strict):
    """Inputs of the MOCK vAuto book-value formula (§7.7)."""

    msrp_usd: float = Field(gt=0, description="Original MSRP, in USD.", examples=[40000.0])
    age_years: float = Field(ge=0, description="Vehicle age in years.", examples=[3.75])
    odometer_miles: float = Field(
        ge=0, description="Current odometer, in miles.", examples=[28450.0]
    )


# --------------------------------------------------------------------------- outputs


class Ci90Out(_Strict):
    """The 90% confidence interval of the fused SoH."""

    low: float = Field(description="Lower bound of the 90% CI.")
    high: float = Field(description="Upper bound of the 90% CI.")


class ContributionOut(_Strict):
    """One source's share of the fused estimate (§7.5)."""

    name: str = Field(description="Source name.")
    tier: Tier = Field(description="Evidence tier.")
    soh: float = Field(description="The source's SoH estimate.")
    sigma: float = Field(description="The source's σ.")
    weight: float = Field(description="Normalised weight, sums to 1 across sources.")
    precision: float = Field(description="Raw inverse-variance weight, 1/σ².")


class ShapOut(_Strict):
    """One signed feature effect on ``SoH_C``, in SoH points (§7.3)."""

    feature: str = Field(description="Feature name.")
    value: float = Field(description="Feature value for this vehicle.")
    contribution: float = Field(description="Signed effect on SoH, in points.")


class ForecastPointOut(_Strict):
    """One point of the §7.6 forecast curve."""

    t_years: float = Field(description="Years after the appraisal date.")
    mean: float = Field(description="Forecast mean SoH.")
    sigma: float = Field(description="Forecast σ.")


class ForecastOut(_Strict):
    """The forecast series plus the warranty-window summary (§7.6 Path A)."""

    points: list[ForecastPointOut] = Field(description="Forecast from now to ten years out.")
    t_end_years: float = Field(description="Years until warranty cover ends (years or miles).")
    p_below_floor: float = Field(description="P(SoH at t_end < warranty floor).")


class FusionOut(_Strict):
    """The fused SoH with its uncertainty — always reported together (§2.2)."""

    soh_mean: float = Field(description="Fused SoH, in points.")
    sigma: float = Field(description="Fused standard deviation, in SoH points.")
    lcb: float = Field(description="Lower confidence bound used for pricing.")
    ci90: Ci90Out = Field(description="90% confidence interval.")
    contributions: list[ContributionOut] = Field(description="Per-source weights.")
    flags: list[Flag] = Field(description="Every flag raised for this appraisal.")
    tiers_present: list[Tier] = Field(description="Evidence tiers present, highest trust first.")


class EstimateResponse(_Strict):
    """§10 ``POST /estimate`` response."""

    soh_mean: float = Field(description="Fused SoH, in points.")
    sigma: float = Field(description="Fused σ, in SoH points.")
    lcb: float = Field(description="Lower confidence bound.")
    ci90: Ci90Out = Field(description="90% confidence interval.")
    contributions: list[ContributionOut] = Field(description="Per-source fusion weights.")
    flags: list[Flag] = Field(description="Appraisal flags.")
    tiers_present: list[Tier] = Field(description="Evidence tiers present, highest trust first.")
    shap_top: list[ShapOut] = Field(description="Strongest model contributions (Why this score).")
    forecast: ForecastOut = Field(description="Forecast curve and warranty-window probability.")
    model_version: str = Field(description="Model artefact version that produced the estimate.")
    config_hash: str = Field(description="SHA-256 of config/revolt.yaml (audit, §13).")


class WarrantyOut(_Strict):
    """Warranty terms plus what is left of them on the appraisal date."""

    years: int = Field(description="Warranty term in years.")
    miles: float = Field(description="Warranty mileage limit.")
    soh_floor_pct: float = Field(description="Guaranteed SoH floor.")
    ends_on: date = Field(description="Date cover ends.")
    as_of: date = Field(description="Appraisal date the remaining figures are measured from.")
    years_remaining: float = Field(description="Years of cover left, floored at 0.")
    miles_remaining: float = Field(description="Warranty miles left, floored at 0.")


class OfferOut(_Strict):
    """The §7.7 offer waterfall, every line in USD."""

    v_book_usd: float = Field(description="Mock vAuto book value.")
    battery_adj_usd: float = Field(description="k · (LCB − SoH_ref).")
    reserve_usd: float = Field(description="Risk reserve for the pack replacement.")
    offer_usd: float = Field(description="Final trade-in offer.")
    k_usd_per_soh_pt: float = Field(description="USD per SoH point used to price the battery.")
    k_source: str = Field(
        description="'fit' (trained bundle), 'config' (config default) or 'request' (explicit k)."
    )
    soh_ref: float = Field(description="Cohort median SoH the LCB is measured against.")
    lcb: float = Field(description="Lower confidence bound used for the adjustment.")
    p_below_floor: float = Field(description="P(SoH at the reserve horizon < warranty floor).")
    coverage: float = Field(description="1 when the warranty covers the reserve horizon, else 0.")


class LadderStepOut(_Strict):
    """One rung of the Evidence Bonus ladder (§7.7)."""

    name: str = Field(description="Stage id.")
    label: str = Field(description="Human label.")
    available: bool = Field(description="False when the evidence for this rung is missing.")
    offer: OfferOut | None = Field(default=None, description="Priced offer for this rung.")
    bonus_usd: float | None = Field(default=None, description="USD above the first available rung.")


class LadderOut(_Strict):
    """The Evidence Bonus ladder plus the next achievable evidence."""

    steps: list[LadderStepOut] = Field(description="Rungs, from prior only to the richest set.")
    evidence_bonus_usd: float = Field(description="Offer increase over the prior-only rung.")
    next_evidence: str | None = Field(default=None, description="Evidence that would unlock more.")
    next_achievable_bonus_usd: float | None = Field(
        default=None, description="Bonus the next evidence would unlock; null until it exists."
    )


class TimelineAlertOut(_Strict):
    """A service-lane alert (§7.6)."""

    kind: str = Field(description="Alert kind, e.g. WARRANTY_WINDOW.")
    message: str = Field(description="Human-readable reason.")
    value: float | None = Field(default=None, description="The number that triggered the alert.")


class RouteResponse(_Strict):
    """§10 ``POST /route`` response."""

    route: Route = Field(description="CPO, RETAIL, WHOLESALE or SECOND_LIFE.")
    reasons: list[str] = Field(description="Every router check evaluated, in order.")


class OfferResponse(_Strict):
    """§10 ``POST /offer`` response."""

    v_book_usd: float = Field(description="Mock vAuto book value.")
    battery_adj_usd: float = Field(description="k · (LCB − SoH_ref).")
    reserve_usd: float = Field(description="Risk reserve for the pack replacement.")
    offer_usd: float = Field(description="Final trade-in offer.")
    k_usd_per_soh_pt: float = Field(description="USD per SoH point used.")
    k_source: str = Field(description="'fit' or 'config'.")
    soh_ref: float = Field(description="Cohort median SoH.")
    lcb: float = Field(description="Lower confidence bound used.")
    p_below_floor: float = Field(description="P(SoH at the reserve horizon < floor).")
    coverage: float = Field(description="1 when the warranty covers the reserve horizon.")
    evidence_bonus: LadderOut = Field(description="Evidence Bonus ladder for this offer.")


class AppraisalResponse(_Strict):
    """§10 ``POST /appraise``: the complete appraisal the gateway stores."""

    vin: str = Field(description="Vehicle VIN.")
    as_of: date = Field(description="Appraisal date.")
    fusion: FusionOut = Field(description="Fused SoH, its uncertainty and per-source weights.")
    flags: list[Flag] = Field(description="Appraisal flags.")
    shap_top: list[ShapOut] = Field(description="Strongest model contributions.")
    soh_c: float = Field(description="Tier C model estimate before fusion.")
    sigma_c: float = Field(description="Tier C model σ before fusion.")
    forecast: ForecastOut = Field(description="Forecast curve and warranty-window probability.")
    warranty: WarrantyOut = Field(description="Warranty terms and what remains.")
    p_below_floor: float = Field(description="P(SoH at warranty end < floor).")
    offer: OfferOut = Field(description="The offer waterfall.")
    ladder: LadderOut = Field(description="The Evidence Bonus ladder.")
    route: RouteResponse = Field(description="Disposition decision and reasons.")
    alerts: list[TimelineAlertOut] = Field(description="Service-lane alerts.")
    model_version: str = Field(description="Model artefact version.")
    config_hash: str = Field(description="SHA-256 of config/revolt.yaml.")


class CohortCellOut(_Strict):
    """One ``(model, age_year)`` cohort reference cell (§7.7 ``SoH_ref``)."""

    model: str = Field(description="Catalogue model id.")
    age_year: int = Field(description="Completed years since in-service.")
    soh_ref: float = Field(description="Median predicted SoH for the cell or the model.")
    n_vehicles: int = Field(description="Fleet vehicles behind the cell.")
    source: str = Field(description="'cohort' or 'model_fallback'.")


class CohortResponse(_Strict):
    """The cohort table the gateway caches to price the offer without a second model call."""

    model_version: str = Field(description="Model artefact version the table belongs to.")
    k_usd_per_soh_pt: float = Field(description="Fitted USD per SoH point.")
    cells: list[CohortCellOut] = Field(description="One row per model and completed year of age.")


class KalmanStateOut(_Strict):
    """The filter state after an update, or the input state for a forecast."""

    t: float = Field(description="Time of the state, years since in-service.")
    soh: float = Field(description="Filtered SoH, in points.")
    rate: float = Field(description="Filtered ageing rate, %/yr.")
    p_soh: float = Field(description="P00, the SoH variance.")
    p_cross: float = Field(description="P01, the SoH/rate covariance.")
    p_rate: float = Field(description="P11, the rate variance.")


class SimNextObdRequest(_Strict):
    """DEMO_MODE service visit: ask for the next plausible OBD reading (§7.6 forecast)."""

    t_years: float = Field(ge=0, description="Timeline time of the stored state.")
    soh: float = Field(ge=0, le=100, description="Filtered SoH of the stored state.")
    rate: float = Field(le=0, description="Filtered ageing rate, %/yr.")
    sigma: float = Field(gt=0, description="Filtered SoH σ.")
    horizon_years: float = Field(gt=0, le=5, description="How far ahead to simulate.")


class SimNextObdResponse(_Strict):
    """The simulated reading, labelled synthetic by the caller."""

    soce_pct: float = Field(description="Simulated SoH the OBD would report.")
    sigma: float = Field(description="Forecast σ at the reading.")
    t_years: float = Field(description="Timeline time of the simulated reading.")


class TimelineForecastResponse(_Strict):
    """§10 ``POST /timeline/forecast`` response."""

    t_years: float = Field(description="Forecast horizon, years since in-service.")
    mean: float = Field(description="Forecast mean SoH.")
    sigma: float = Field(description="Forecast σ.")


class ExplainResponse(_Strict):
    """§10 ``POST /explain`` response."""

    text: str = Field(description="Plain-language explanation.")
    provider: str = Field(description="Who wrote the text: the provider, or a template label.")
    model: str = Field(default="template", description="Model, or 'template'.")
    audience: str = Field(default="appraiser", description="appraiser or customer.")
    guardrail_triggered: bool = Field(
        default=False, description="True when the model answer was rejected for a number."
    )
    cached: bool = Field(default=False, description="True when served from the explain cache.")
    prompt_version: str = Field(default="", description="Hash of the prompt set used.")


class BookValueResponse(_Strict):
    """Response of the MOCK vAuto adapter."""

    v_book_usd: float = Field(description="Book value from the §7.7 depreciation formula.")
    mock: bool = Field(description="Always true: this is not a real vAuto valuation.")
    note: str = Field(description="Provenance note shown to clients.")


class HealthResponse(_Strict):
    """Liveness response."""

    status: str = Field(description="'ok' when the process is alive.")
    service: str = Field(description="Service name.")
    version: str = Field(description="Service version.")


class ReadyResponse(_Strict):
    """Readiness response: config and artefacts loaded."""

    status: str = Field(description="'ready'.")
    model_version: str = Field(description="Loaded model artefact version.")
    config_hash: str = Field(description="Loaded config hash.")


class VersionResponse(_Strict):
    """Build, model and config provenance."""

    service: str = Field(description="Service name.")
    version: str = Field(description="Service version.")
    model_version: str = Field(description="Model artefact version.")
    config_hash: str = Field(description="SHA-256 of config/revolt.yaml.")
    git_sha: str = Field(description="Git commit the image was built from, or 'unknown'.")
