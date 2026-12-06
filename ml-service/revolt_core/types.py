"""Typed inputs and outputs for the ``revolt_core`` algorithms (CLAUDE.md §6, §7).

Inputs are frozen Pydantic models so malformed evidence fails loudly at the boundary (a
negative σ or a 120% ΔSOC can never reach the maths). Outputs are frozen dataclasses and
``NamedTuple``s: pure values that are cheap to build, compare and unpack in a test.

Nothing here holds I/O, config values or policy — only shapes and small invariants.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = [
    "CLIMATE_HOT",
    "Alert",
    "AppraisalEvidence",
    "AppraisalResult",
    "CapacityEstimate",
    "ChargeSession",
    "ChargerType",
    "ClimateZone",
    "Contribution",
    "EvidenceSource",
    "EvidenceLadder",
    "Flag",
    "ForecastPoint",
    "FusionResult",
    "LadderStep",
    "OfferBreakdown",
    "ImbalanceReport",
    "ObdSnapshot",
    "PartnerScore",
    "PriorEstimate",
    "ResidualFacts",
    "ResidualPrediction",
    "Route",
    "RouteDecision",
    "ServiceVisit",
    "ShapContribution",
    "Tier",
    "TimelineAlert",
    "VehicleFacts",
    "VehicleSpec",
    "WarrantyInfo",
]

CLIMATE_HOT = "HOT"


class Tier(StrEnum):
    """Evidence tier (CLAUDE.md §3): A measured, B observed, C history, D prior."""

    A = "A"
    B = "B"
    C = "C"
    D = "D"

    @property
    def trust(self) -> int:
        """Trust rank used to break ties: A > B > C/D (CLAUDE.md §7.5 step 1)."""
        return {Tier.A: 3, Tier.B: 2, Tier.C: 1, Tier.D: 1}[self]


class ClimateZone(StrEnum):
    """Climate bucket from the vehicle's operating region (CLAUDE.md §7.2)."""

    MILD = "MILD"
    HOT = "HOT"
    COLD = "COLD"


class ChargerType(StrEnum):
    """Charger type, which selects the efficiency used for grid → pack kWh."""

    AC = "AC"
    DC = "DC"


class Alert(StrEnum):
    """Service-lane alerts (§7.6) plus the conflict review §7.5 asks for."""

    CONFLICT_REVIEW = "CONFLICT_REVIEW"
    WARRANTY_WINDOW = "WARRANTY_WINDOW"
    ACQUISITION_SIGNAL = "ACQUISITION_SIGNAL"
    AGEING_OUTLIER = "AGEING_OUTLIER"


class Route(StrEnum):
    """Disposition route (§7.7, first match wins)."""

    CPO = "CPO"
    SECOND_LIFE = "SECOND_LIFE"
    WHOLESALE = "WHOLESALE"
    RETAIL = "RETAIL"


class Flag(StrEnum):
    """Every appraisal flag defined in CLAUDE.md §7 (declaration order is display order)."""

    CONFLICT = "CONFLICT"
    LOW_EVIDENCE = "LOW_EVIDENCE"
    CELL_IMBALANCE = "CELL_IMBALANCE"
    PACK_REPLACED = "PACK_REPLACED"
    RECALL_OPEN = "RECALL_OPEN"
    COLD_READINGS = "COLD_READINGS"


FLAG_ORDER: dict[Flag, int] = {flag: index for index, flag in enumerate(Flag)}


class _Evidence(BaseModel):
    """Shared model settings for the input records."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class EvidenceSource(_Evidence):
    """One piece of evidence ready for fusion: ``(name, tier, soh, sigma)`` (§7.5)."""

    name: str = Field(min_length=1)
    tier: Tier
    soh: float
    sigma: float = Field(gt=0)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name is blank")
        return stripped


class ChargeSession(_Evidence):
    """A charging session reduced to the four fields §7.1 needs.

    ``kwh_grid`` is the energy the charger delivered at the wall; §7.1 converts it to pack
    energy with the efficiency of ``charger_type``. ``ambient_c`` is optional because not every
    data source reports it — an unknown ambient is never treated as cold.
    """

    delta_soc_pct: float = Field(gt=0, le=100)
    kwh_grid: float = Field(gt=0)
    charger_type: ChargerType
    ambient_c: float | None = None
    started_at: date | None = None
    """When the session happened, so sessions before a pack replacement can be dropped."""


class ObdSnapshot(_Evidence):
    """A Tier A read: BMS-reported SoH plus the cell voltages needed for the imbalance test."""

    soce_pct: float
    cell_voltages_v: tuple[float, ...] | None = None
    pack_temp_c: float | None = None

    @field_validator("cell_voltages_v")
    @classmethod
    def _positive_voltages(cls, value: tuple[float, ...] | None) -> tuple[float, ...] | None:
        if value is not None and any(v <= 0 for v in value):
            raise ValueError("cell voltages must be positive volts")
        return value


class PartnerScore(_Evidence):
    """A third-party (modelled) battery score, corrected by ``bias_partner`` in §7.4."""

    score_pct: float
    vendor: str = "partner"


class VehicleFacts(_Evidence):
    """The vehicle identity and history the prior needs (CLAUDE.md §6 ``vehicle``)."""

    vin: str = Field(min_length=1)
    model_year: int
    odometer_miles: float = Field(ge=0)
    climate_zone: ClimateZone
    in_service_date: date
    pack_replaced_on: date | None = None
    is_synthetic: bool = False

    @model_validator(mode="after")
    def _replacement_after_service(self) -> VehicleFacts:
        if self.pack_replaced_on is not None and self.pack_replaced_on < self.in_service_date:
            raise ValueError("pack_replaced_on cannot precede in_service_date")
        return self


class ResidualFacts(_Evidence):
    """The §7.3 model inputs for one vehicle: no evidence, no ground truth, just facts.

    ``model`` is the catalogue id (``ev_model_id``, e.g. ``tesla-model-3``), which is also the
    key the cohort table and the per-model ``k`` are grouped by. Fields the training set always
    has are required, so the model can never see a silently-defaulted value.
    """

    age_years: float = Field(ge=0)
    odometer_miles: float = Field(ge=0)
    annual_miles: float = Field(ge=0)
    dcfc_share: float = Field(ge=0, le=1)
    climate_zone: ClimateZone
    avg_parked_soc: float = Field(ge=0, le=100)
    chemistry: str = Field(min_length=1)
    model: str = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class WarrantyInfo:
    """One vehicle's warranty terms plus the date the appraisal is made for (§7.6, §7.7).

    ``as_of`` lives here so every warranty decision (remaining term, coverage at resale) is
    read from one object and the pipeline never has to thread a second date around.
    """

    years: int
    miles: float
    soh_floor_pct: float
    ends_on: date
    as_of: date

    def years_remaining(self) -> float:
        """Warranty years left from ``as_of``, floored at 0.0."""
        return max((self.ends_on - self.as_of).days / 365.25, 0.0)

    def miles_remaining(self, odometer_miles: float) -> float:
        """Warranty miles left, floored at 0.0."""
        return max(self.miles - odometer_miles, 0.0)

    def covers(self, when: date) -> bool:
        """``True`` when the warranty still covers ``when`` (§7.7 coverage = 1)."""
        return when <= self.ends_on


@dataclass(frozen=True, slots=True)
class ServiceVisit:
    """One service-lane read (§7.6): a BMS SoH measurement with its date and odometer."""

    visited_at: date
    soce_pct: float
    odometer_miles: float


@dataclass(frozen=True, slots=True)
class AppraisalEvidence:
    """All evidence a caller has for one vehicle; any field may be empty."""

    obd: ObdSnapshot | None = None
    charge_sessions: tuple[ChargeSession, ...] = ()
    service_visits: tuple[ServiceVisit, ...] = ()
    partner: PartnerScore | None = None


@dataclass(frozen=True, slots=True)
class VehicleSpec:
    """Catalogue facts the appraisal needs beyond :class:`VehicleFacts` (CLAUDE.md §6)."""

    ev_model_id: str
    chemistry: str
    usable_kwh: float
    msrp_usd: float
    pack_replacement_cost_usd: float
    warranty: WarrantyInfo
    annual_miles: float
    dcfc_share: float
    avg_parked_soc: float
    lease_end_months: int | None = None
    recall_open: bool = False


@dataclass(frozen=True, slots=True)
class ForecastPoint:
    """One point of the §7.6 forecast curve: years from ``as_of``, mean and σ of SoH."""

    t_years: float
    mean: float
    sigma: float


@dataclass(frozen=True, slots=True)
class OfferBreakdown:
    """The §7.7 offer waterfall, every line in USD.

    ``k_source`` says whether the fitted ``k_fit.json`` value ("fit") or the documented config
    default ("config") priced this offer, so the API can report it.
    """

    v_book_usd: float
    battery_adj_usd: float
    reserve_usd: float
    offer_usd: float
    k_usd_per_soh_pt: float
    k_source: str
    soh_ref: float
    lcb: float
    p_below_floor: float
    coverage: float


@dataclass(frozen=True, slots=True)
class LadderStep:
    """One rung of the Evidence Bonus ladder (§7.7)."""

    name: str
    label: str
    available: bool
    offer: OfferBreakdown | None = None
    bonus_usd: float | None = None


@dataclass(frozen=True, slots=True)
class EvidenceLadder:
    """The ladder plus the current Evidence Bonus and what would unlock the next rung."""

    steps: tuple[LadderStep, ...] = ()
    evidence_bonus_usd: float = 0.0
    next_evidence: str | None = None
    next_achievable_bonus_usd: float | None = None


@dataclass(frozen=True, slots=True)
class RouteDecision:
    """Disposition plus the human-readable reasons for the first matching rule."""

    route: Route
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TimelineAlert:
    """A service-lane alert (§7.6) with the number that triggered it."""

    kind: Alert
    message: str
    value: float | None = None


@dataclass(frozen=True, slots=True)
class AppraisalResult:
    """Everything the API and the evaluation need for one vehicle (§7.6, §7.7, §11)."""

    fusion: FusionResult
    flags: tuple[Flag, ...]
    shap_top: tuple[ShapContribution, ...]
    soh_c: float
    sigma_c: float
    forecast: tuple[ForecastPoint, ...]
    warranty: WarrantyInfo
    p_below_floor: float
    offer: OfferBreakdown
    ladder: EvidenceLadder
    route: RouteDecision
    alerts: tuple[TimelineAlert, ...]
    model_version: str
    config_hash: str


@dataclass(frozen=True, slots=True)
class ShapContribution:
    """One feature's signed effect on ``SoH_C``, in SoH points (§7.3 "Why this score")."""

    feature: str
    value: float
    contribution: float


class ResidualPrediction(NamedTuple):
    """§7.3 output: ``SoH_C``, its σ, and the strongest signed contributions."""

    soh_c: float
    sigma_c: float
    shap_top: tuple[ShapContribution, ...]


class CapacityEstimate(NamedTuple):
    """§7.1 output: Tier B SoH, its σ, the sessions actually used, and any flags."""

    soh_b: float
    sigma_b: float
    kept_sessions: tuple[ChargeSession, ...]
    flags: tuple[Flag, ...]


class PriorEstimate(NamedTuple):
    """§7.2 output: ``SoH₀(t) = 100 − r·t``, the ageing rate and the prior σ."""

    soh0: float
    rate: float
    sigma: float


class ImbalanceReport(NamedTuple):
    """§7.4 cell-imbalance test: the verdict plus the worst z-score and deviation."""

    flag: bool
    worst_z: float
    worst_dev_mv: float


@dataclass(frozen=True, slots=True)
class Contribution:
    """One source's share of the fused estimate.

    ``precision`` is the raw inverse-variance weight ``w_k = 1/σ_k²`` (the number §8 G3 quotes);
    ``weight`` is the normalised ``w_k / Σw`` that the UI shows and that sums to 1.
    """

    name: str
    tier: Tier
    soh: float
    sigma: float
    weight: float
    precision: float


@dataclass(frozen=True, slots=True)
class FusionResult:
    """§7.5 output: the fused SoH with its uncertainty, CI90 and lower confidence bound."""

    soh_mean: float
    sigma: float
    ci_low: float
    ci_high: float
    lcb: float
    contributions: tuple[Contribution, ...] = field(default_factory=tuple)
    flags: tuple[Flag, ...] = field(default_factory=tuple)
    tiers_present: tuple[Tier, ...] = field(default_factory=tuple)
