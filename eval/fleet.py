"""The held-out fleet, turned into the typed inputs ``appraise()`` takes (CLAUDE.md §14).

This module is the bridge between ``data/synthetic/*.parquet`` and ``revolt_core``: it rebuilds
the **exact** 70/30 split ``training/train_residual.py`` trained on (same seed, same permutation
of the same sorted ``vehicle_id`` list), so every number in the report is measured on vehicles the
models and the searched hyper-parameters never saw.

For each held-out vehicle it builds one :class:`VehicleCase` — facts, spec, evidence and the
hidden ``true_soh`` — plus the four evidence levels §14 asks for:

===========  ==============================================================  ====================
level        evidence passed to ``appraise()``                               source of ``SoH*``
===========  ==============================================================  ====================
1 prior      none                                                            Tier D ``SoH_0``
2 + ML       none, with ``prior_ml_override`` = Tier C ``(SoH_C, σ_C)``      Tier C model
3 + charging charging sessions (+ Tier C base)                               fusion A/B/C
4 + OBD      charging + OBD snapshot + service history (+ Tier C base)       fusion A/B/C
===========  ==============================================================  ====================

Level 2 pins the model's ``(SoH_C, σ_C)`` as an override for levels 3 and 4 as well, so each rung
adds exactly one evidence source instead of re-deriving the model's own state. Without it a car
with no charging data would fall back to the Tier D prior at level 3, and the ablation would
measure "did this car have sessions" rather than "what do sessions add".

Evidence the vehicle does not have is simply absent: a car with no OBD snapshot is unchanged
between levels 3 and 4, which the report states next to the sample sizes.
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
from revolt_core.mock_vauto import book_value
from revolt_core.pipeline import Artefacts, appraise
from revolt_core.prior import in_service_years, prior_soh
from revolt_core.reference import EvModel, load_ev_models
from revolt_core.residual import ResidualModel, predict
from revolt_core.router import route
from revolt_core.tier_a import cell_imbalance
from revolt_core.types import (
    AppraisalEvidence,
    AppraisalResult,
    ChargerType,
    ChargeSession,
    ClimateZone,
    EvidenceSource,
    Flag,
    FusionResult,
    ObdSnapshot,
    ResidualFacts,
    RouteDecision,
    ServiceVisit,
    Tier,
    VehicleFacts,
    VehicleSpec,
    WarrantyInfo,
)
from training.train_residual import SEED as TRAIN_SEED
from training.train_residual import TRAIN_FRACTION

from simulator.sim_config import SimConfig, load_sim_config

__all__ = [
    "DEFAULT_DATA_DIR",
    "LEVELS",
    "VehicleCase",
    "appraise_level",
    "build_cases",
    "evidence_at",
    "held_out_ids",
    "held_out_vehicles",
    "load_fleet_tables",
    "true_route",
    "true_value_usd",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "synthetic"

#: ``(level, label)`` for the four §14 evidence rungs, in report order.
LEVELS: tuple[tuple[int, str], ...] = (
    (1, "Prior only"),
    (2, "Prior + ML"),
    (3, "+ charging"),
    (4, "+ OBD"),
)


@dataclass(frozen=True, slots=True)
class VehicleCase:
    """One held-out vehicle with everything the four evidence levels need."""

    vehicle_id: str
    vin: str
    true_soh: float
    facts: VehicleFacts
    spec: VehicleSpec
    v_book_usd: float
    sessions: tuple[ChargeSession, ...]
    obd: ObdSnapshot | None
    visits: tuple[ServiceVisit, ...]
    cell_fault: bool
    open_recall: bool
    usable_kwh: float

    @property
    def has_charging(self) -> bool:
        """At least one charging session was recorded for this vehicle."""
        return bool(self.sessions)

    @property
    def has_obd(self) -> bool:
        """An OBD snapshot (SOCE + cell voltages) exists for this vehicle."""
        return self.obd is not None


def load_fleet_tables(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, pd.DataFrame]:
    """Read the five synthetic tables, failing loudly when the fleet was never generated."""
    directory = Path(data_dir)
    names = ("vehicles", "charge_sessions", "obd_snapshots", "service_visits")
    tables: dict[str, pd.DataFrame] = {}
    for name in names:
        path = directory / f"{name}.parquet"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} is missing — run\n"
                "  uv run python -m simulator.generate_fleet --n 5000 --seed 42"
            )
        tables[name] = pd.read_parquet(path)
    return tables


def held_out_ids(
    vehicles: pd.DataFrame,
    *,
    seed: int = TRAIN_SEED,
    train_fraction: float = TRAIN_FRACTION,
) -> list[str]:
    """The vehicle ids training held out — the same permutation, not a fresh split.

    ``training.train_residual.train`` does exactly this (sorted ids, ``default_rng(seed)``
    permutation, first ``train_fraction`` kept), so importing its constants is what keeps the
    evaluation honest when the split changes.
    """
    rng = np.random.default_rng(seed)
    ids = np.array(sorted(vehicles["vehicle_id"].astype(str).unique()))
    shuffled = rng.permutation(ids)
    cut = int(round(len(shuffled) * train_fraction))
    return [str(vehicle_id) for vehicle_id in shuffled[cut:]]


def held_out_vehicles(
    vehicles: pd.DataFrame,
    *,
    seed: int = TRAIN_SEED,
    train_fraction: float = TRAIN_FRACTION,
) -> pd.DataFrame:
    """The held-out rows, in ``vehicle_id`` order so the run is deterministic."""
    test_ids = set(held_out_ids(vehicles, seed=seed, train_fraction=train_fraction))
    frame = vehicles[vehicles["vehicle_id"].astype(str).isin(test_ids)]
    return frame.sort_values("vehicle_id").reset_index(drop=True)


def _optional_date(value: Any) -> date | None:
    if value is None or value is pd.NaT or (isinstance(value, float) and np.isnan(value)):
        return None
    if pd.isna(value):
        return None
    return pd.Timestamp(value).date()


def _optional_int(value: Any) -> int | None:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    return int(value)


def _residual_facts(facts: VehicleFacts, spec: VehicleSpec, age: float) -> ResidualFacts:
    """The §7.3 model inputs for one case (the same mapping ``pipeline`` builds)."""
    return ResidualFacts(
        age_years=age,
        odometer_miles=facts.odometer_miles,
        annual_miles=spec.annual_miles,
        dcfc_share=spec.dcfc_share,
        climate_zone=facts.climate_zone,
        avg_parked_soc=spec.avg_parked_soc,
        chemistry=spec.chemistry,
        model=spec.ev_model_id,
    )


def build_cases(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    *,
    cfg: ReVoltConfig | None = None,
    sim: SimConfig | None = None,
    models: list[EvModel] | None = None,
    seed: int = TRAIN_SEED,
) -> list[VehicleCase]:
    """Build every held-out :class:`VehicleCase`, deterministic in ``vehicle_id`` order."""
    config = cfg if cfg is not None else load_config()
    sim_config = sim if sim is not None else load_sim_config()
    catalogue = {model.id: model for model in (models or load_ev_models())}
    tables = load_fleet_tables(data_dir)
    as_of = sim_config.meta.as_of

    vehicles = held_out_vehicles(tables["vehicles"], seed=seed)
    sessions_by_vehicle = {
        str(vehicle_id): frame
        for vehicle_id, frame in tables["charge_sessions"].groupby("vehicle_id", sort=False)
    }
    obd_by_vehicle = {
        str(row.vehicle_id): row for row in tables["obd_snapshots"].itertuples(index=False)
    }
    visits_by_vehicle: dict[str, list[ServiceVisit]] = {}
    for row in (
        tables["service_visits"].sort_values(["vehicle_id", "visited_at"]).itertuples(index=False)
    ):
        visits_by_vehicle.setdefault(str(row.vehicle_id), []).append(
            ServiceVisit(
                visited_at=pd.Timestamp(row.visited_at).date(),
                soce_pct=float(row.soce_pct),
                odometer_miles=float(row.odometer_miles),
            )
        )

    cases: list[VehicleCase] = []
    for row in vehicles.itertuples(index=False):
        catalogue_model = catalogue[str(row.ev_model_id)]
        in_service = pd.Timestamp(row.in_service_date).date()
        replaced = _optional_date(row.pack_replaced_on)
        warranty_end = pd.Timestamp(row.warranty_end_date).date()

        facts = VehicleFacts(
            vin=str(row.vin),
            model_year=int(row.model_year),
            odometer_miles=float(row.odometer_miles),
            climate_zone=ClimateZone(str(row.climate_zone)),
            in_service_date=in_service,
            pack_replaced_on=replaced,
            is_synthetic=bool(row.is_synthetic),
        )
        spec = VehicleSpec(
            ev_model_id=str(row.ev_model_id),
            chemistry=str(row.chemistry),
            usable_kwh=float(row.usable_kwh),
            msrp_usd=float(row.msrp_usd),
            pack_replacement_cost_usd=float(row.pack_replacement_cost_usd),
            warranty=WarrantyInfo(
                years=int(catalogue_model.warranty_years),
                miles=float(row.warranty_miles),
                soh_floor_pct=float(row.warranty_soh_floor_pct),
                ends_on=warranty_end,
                as_of=as_of,
            ),
            annual_miles=float(row.annual_miles),
            dcfc_share=float(row.dcfc_share),
            avg_parked_soc=float(row.avg_parked_soc),
            lease_end_months=_optional_int(row.lease_end_months),
            recall_open=bool(row.open_recall),
        )

        sessions = tuple(
            ChargeSession(
                delta_soc_pct=float(session.delta_soc_pct),
                kwh_grid=float(session.kwh_grid),
                charger_type=ChargerType(str(session.charger_type)),
                ambient_c=None if pd.isna(session.ambient_c) else float(session.ambient_c),
                started_at=pd.Timestamp(session.started_at).date(),
            )
            for session in (
                sessions_by_vehicle[str(row.vehicle_id)].itertuples(index=False)
                if str(row.vehicle_id) in sessions_by_vehicle
                else ()
            )
        )

        snapshot = obd_by_vehicle.get(str(row.vehicle_id))
        obd = (
            ObdSnapshot(
                soce_pct=float(snapshot.soce_pct),
                cell_voltages_v=tuple(float(v) for v in snapshot.cell_voltages_v),
                pack_temp_c=float(snapshot.pack_temp_c),
            )
            if snapshot is not None
            else None
        )

        age = in_service_years(in_service, as_of, replaced)
        cases.append(
            VehicleCase(
                vehicle_id=str(row.vehicle_id),
                vin=str(row.vin),
                true_soh=float(row.true_soh),
                facts=facts,
                spec=spec,
                v_book_usd=book_value(spec.msrp_usd, age, facts.odometer_miles, cfg=config),
                sessions=sessions,
                obd=obd,
                visits=tuple(visits_by_vehicle.get(str(row.vehicle_id), ())),
                cell_fault=bool(row.cell_fault),
                open_recall=bool(row.open_recall),
                usable_kwh=float(row.usable_kwh),
            )
        )
    return cases


def evidence_at(case: VehicleCase, level: int) -> AppraisalEvidence:
    """The evidence set for one §14 level (levels are cumulative)."""
    if level <= 2:
        return AppraisalEvidence()
    return AppraisalEvidence(
        obd=case.obd if level >= 4 else None,
        charge_sessions=case.sessions,
        service_visits=case.visits if level >= 4 else (),
    )


def _prior_ml_override(
    case: VehicleCase,
    cfg: ReVoltConfig,
    artefacts: Artefacts,
    model: ResidualModel,
) -> EvidenceSource:
    """The Tier C ``(SoH_C, σ_C)`` the ML rung contributes, pinned for levels 2–4."""
    age = in_service_years(
        case.facts.in_service_date, case.spec.warranty.as_of, case.facts.pack_replaced_on
    )
    prediction = predict(_residual_facts(case.facts, case.spec, age), model=model, cfg=cfg)
    return EvidenceSource(
        name="prior_ml", tier=Tier.C, soh=prediction.soh_c, sigma=prediction.sigma_c
    )


def appraise_level(
    case: VehicleCase,
    level: int,
    cfg: ReVoltConfig,
    artefacts: Artefacts,
    model: ResidualModel,
) -> AppraisalResult:
    """Run the shipped ``appraise()`` for one vehicle at one evidence level."""
    if level not in {1, 2, 3, 4}:
        raise ValueError(f"level must be 1, 2, 3 or 4, got {level}")
    override = None if level == 1 else _prior_ml_override(case, cfg, artefacts, model)
    return appraise(
        case.facts,
        evidence_at(case, level),
        cfg,
        artefacts,
        spec=case.spec,
        model=model,
        prior_ml_override=override,
        v_book_override=case.v_book_usd,
    )


def true_value_usd(case: VehicleCase, result: AppraisalResult) -> float:
    """§14's "true value": ``V_book + k·(true_SoH − SoH_ref)``.

    ``V_book``, ``SoH_ref`` and ``k`` are the ones the appraisal itself used, so the only thing
    that differs from the served offer is the battery term's input and the reserve.
    """
    offer = result.offer
    return offer.v_book_usd + offer.k_usd_per_soh_pt * (case.true_soh - offer.soh_ref)


def true_route(case: VehicleCase, result: AppraisalResult, cfg: ReVoltConfig) -> RouteDecision:
    """The router applied to ``true_SoH`` with zero uncertainty (§14's ground-truth route).

    Everything except the SoH input is held at what the shipped pipeline saw: the same flags
    (``CELL_IMBALANCE`` is a real cell-voltage verdict, not an estimate), the same warranty
    terms, odometer and ageing rate. σ = 0 makes the CI half-width 0, so the router's uncertainty
    gate passes and the decision turns on the true battery state alone.
    """
    age = in_service_years(
        case.facts.in_service_date, case.spec.warranty.as_of, case.facts.pack_replaced_on
    )
    rate = prior_soh(age, case.spec.dcfc_share, case.facts.climate_zone, cfg).rate

    def forecast_at(t_years: float) -> tuple[float, float]:
        return case.true_soh - rate * max(t_years, 0.0), 0.0

    truth = FusionResult(
        soh_mean=case.true_soh,
        sigma=0.0,
        ci_low=case.true_soh,
        ci_high=case.true_soh,
        lcb=case.true_soh,
        contributions=(),
        flags=(),
        tiers_present=(),
    )
    flags = [flag for flag in result.flags if flag is Flag.CELL_IMBALANCE]
    return route(
        truth,
        forecast_at,
        case.spec.warranty,
        cfg,
        odometer_miles=case.facts.odometer_miles,
        flags=flags,
    )


def capacity_estimate_at(case: VehicleCase, level: int, cfg: ReVoltConfig) -> Any:
    """The §7.1 Tier B estimate a level used, for the "evidence present" counts in the report."""
    if level < 3 or not case.sessions:
        return None
    return estimate_capacity(case.sessions, case.usable_kwh, cfg)


def imbalance_flag(case: VehicleCase, cfg: ReVoltConfig) -> bool:
    """Whether the OBD snapshot's cell voltages trip the §7.4 test (for the report counts)."""
    if case.obd is None or not case.obd.cell_voltages_v:
        return case.cell_fault
    return cell_imbalance(case.obd.cell_voltages_v, cfg).flag
