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
    "CapacityEstimate",
    "ChargeSession",
    "ChargerType",
    "ClimateZone",
    "Contribution",
    "EvidenceSource",
    "Flag",
    "FusionResult",
    "ImbalanceReport",
    "ObdSnapshot",
    "PartnerScore",
    "PriorEstimate",
    "ResidualFacts",
    "ResidualPrediction",
    "ShapContribution",
    "Tier",
    "VehicleFacts",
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
