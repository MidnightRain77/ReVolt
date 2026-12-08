"""The four hand-crafted demo cars (CLAUDE.md §11), with fixed VINs.

    uv run python -m simulator.demo

Writes ``data/demo/demo_cars.json`` and the ``data/demo/car2_charging.csv`` file that the
appraiser uploads live on the customer page. Values here are chosen, not sampled: each car has
to trigger one specific product moment (tight CI → CPO, no evidence → Evidence Bonus, cell
imbalance → Second-Life, a fast-ageing pack → warranty window).

All four vehicles are synthetic (``is_synthetic: true``) and their VINs are generated with a
correct ISO 3779 check digit.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator
from revolt_core.config import load_config
from revolt_core.reference import EvModel, load_ev_models

from simulator.vin import build_vin, is_valid_vin, vin_prefix

__all__ = [
    "AS_OF",
    "CAR2_COLUMNS",
    "DEMO_DIR",
    "ChargingSession",
    "DemoCar",
    "DemoEvidence",
    "DemoFleet",
    "ObdSnapshot",
    "ServiceVisit",
    "Warranty",
    "build_demo_fleet",
    "load_demo_fleet",
    "main",
    "write_demo",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = REPO_ROOT / "data" / "demo"
AS_OF = date(2026, 12, 1)
DEMO_SEED = 20261201
CAR2_COLUMNS: tuple[str, ...] = (
    "session_id",
    "started_at",
    "soc_start",
    "soc_end",
    "kwh_grid",
    "charger_type",
    "ambient_c",
)

CLIMATE = Literal["MILD", "HOT", "COLD"]
CHEMISTRY = Literal["NMC", "LFP"]


class ChargingSession(BaseModel):
    """One charging session as the customer or the dealership uploads it."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    started_at: str
    soc_start: float = Field(ge=0, le=100)
    soc_end: float = Field(ge=0, le=100)
    kwh_grid: float = Field(gt=0)
    charger_type: Literal["AC", "DC"]
    ambient_c: float

    @model_validator(mode="after")
    def _soc_rises(self) -> ChargingSession:
        if self.soc_end <= self.soc_start:
            raise ValueError("soc_end must be greater than soc_start")
        return self


class ObdSnapshot(BaseModel):
    """One BMS reading: SOCE plus the 96 cell-group voltages."""

    model_config = ConfigDict(extra="forbid")

    captured_at: str
    soce_pct: float = Field(gt=0, le=100)
    cell_voltages_v: list[float] = Field(min_length=1)
    cell_min_v: float
    cell_max_v: float
    pack_temp_c: float


class ServiceVisit(BaseModel):
    """A historical service-lane OBD reading, for the timeline chart."""

    model_config = ConfigDict(extra="forbid")

    visited_at: str
    odometer_miles: float = Field(ge=0)
    soce_pct: float = Field(gt=0, le=100)


class Warranty(BaseModel):
    """The model's battery warranty, copied from the reference catalogue."""

    model_config = ConfigDict(extra="forbid")

    years: int
    miles: int
    soh_floor_pct: float
    ends_on: str


class DemoEvidence(BaseModel):
    """Whatever evidence exists for this car; empty lists mean "not provided"."""

    model_config = ConfigDict(extra="forbid")

    obd: ObdSnapshot | None = None
    charge_sessions: list[ChargingSession] = Field(default_factory=list)
    service_visits: list[ServiceVisit] = Field(default_factory=list)


class DemoCar(BaseModel):
    """One demo vehicle plus the evidence the demo will feed the estimator."""

    model_config = ConfigDict(extra="forbid")

    car_id: str
    label: str
    scenario: Literal["healthy", "mystery", "abused", "fast_ager"]
    vin: str
    is_synthetic: bool
    ev_model_id: str
    make: str
    model: str
    model_year: int
    chemistry: CHEMISTRY
    usable_kwh: float = Field(gt=0)
    in_service_date: str
    odometer_miles: float = Field(ge=0)
    climate_zone: CLIMATE
    annual_miles: float = Field(ge=0)
    dcfc_share: float = Field(ge=0, le=1)
    avg_parked_soc: float = Field(ge=0, le=100)
    lease_end_months: int | None = None
    pack_replaced_on: str | None = None
    true_soh: float = Field(ge=55, le=100)
    msrp_usd: float = Field(gt=0)
    pack_replacement_cost_usd: float = Field(gt=0)
    warranty: Warranty
    evidence: DemoEvidence

    @model_validator(mode="after")
    def _vin_is_valid(self) -> DemoCar:
        if not is_valid_vin(self.vin):
            raise ValueError(f"{self.vin!r} is not a valid ISO 3779 VIN")
        return self


class DemoFleet(BaseModel):
    """``demo_cars.json``: the fixed demo vehicles for the seeding step and the jury demo."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    synthetic: bool = True
    generated_by: str
    as_of: str
    cars: list[DemoCar]

    @model_validator(mode="after")
    def _unique(self) -> DemoFleet:
        car_ids = [car.car_id for car in self.cars]
        vins = [car.vin for car in self.cars]
        scenarios = [car.scenario for car in self.cars]
        for label, values in (("car_id", car_ids), ("vin", vins), ("scenario", scenarios)):
            if len(set(values)) != len(values):
                raise ValueError(f"demo cars repeat a {label}")
        return self


def _warranty_for(model: EvModel, in_service: date) -> Warranty:
    ends_on = date(in_service.year + model.warranty_years, in_service.month, in_service.day)
    return Warranty(
        years=model.warranty_years,
        miles=model.warranty_miles,
        soh_floor_pct=model.warranty_soh_floor_pct,
        ends_on=ends_on.isoformat(),
    )


def _vin_for(model: EvModel, model_year: int, serial: int) -> str:
    wmi, vds, plant = vin_prefix(model.id)
    return build_vin(wmi, vds, model_year, plant, serial)


def _charging_sessions(
    rng: np.random.Generator,
    *,
    prefix: str,
    capacity_kwh: float,
    count: int,
    dcfc_prob: float,
    ambient_mean: float,
    first_start: date,
    spacing_days: int = 36,
) -> list[ChargingSession]:
    """Build ``count`` sessions whose grid energy is consistent with ``capacity_kwh``."""
    sessions: list[ChargingSession] = []
    for index in range(count):
        soc_start = float(np.round(rng.uniform(18.0, 55.0), 1))
        delta = float(np.round(rng.uniform(38.0, 62.0), 1))
        if soc_start + delta > 100.0:
            delta = 100.0 - soc_start
        is_dc = bool(rng.random() < dcfc_prob)
        # Grid energy is generated with the same efficiency the §7.1 estimator assumes, so a
        # demo session file is consistent with the capacity it will be read back as.
        capacity_cfg = load_config().capacity
        eta = capacity_cfg.eta_dc if is_dc else capacity_cfg.eta_ac
        kwh = capacity_kwh * delta / 100.0 / eta * (1.0 + rng.normal(0.0, 0.015))
        started = first_start + timedelta(days=spacing_days * index + int(rng.integers(0, 4)))
        sessions.append(
            ChargingSession(
                session_id=f"{prefix}-s{index + 1:02d}",
                started_at=started.isoformat(),
                soc_start=soc_start,
                soc_end=round(soc_start + delta, 1),
                kwh_grid=round(float(kwh), 3),
                charger_type="DC" if is_dc else "AC",
                ambient_c=round(float(rng.normal(ambient_mean, 7.0)), 1),
            )
        )
    return sessions


def _cell_voltages(rng: np.random.Generator, *, weak_group: int | None = None) -> list[float]:
    voltages = rng.normal(3.70, 0.005, size=96)
    if weak_group is not None:
        voltages[weak_group] -= 0.060
    return [round(float(value), 4) for value in voltages]


def _base_car(model: EvModel, **overrides: Any) -> dict[str, Any]:
    """Fields every demo car shares, so each car's description lists only what differs."""
    defaults: dict[str, Any] = {
        "is_synthetic": True,
        "ev_model_id": model.id,
        "make": model.make,
        "model": model.model,
        "chemistry": model.chemistry,
        "usable_kwh": model.usable_kwh,
        "lease_end_months": None,
        "pack_replaced_on": None,
        "msrp_usd": model.msrp_usd,
        "pack_replacement_cost_usd": model.pack_replacement_cost_usd,
    }
    defaults.update(overrides)
    return defaults


def build_demo_fleet() -> DemoFleet:
    """Build the four fixed demo cars deterministically."""
    models = {model.id: model for model in load_ev_models()}
    rng = np.random.default_rng(DEMO_SEED)

    healthy_model = models["tesla-model-3"]
    healthy_service = date(2023, 3, 1)
    healthy_soh = 95.5
    healthy_capacity = healthy_model.usable_kwh * healthy_soh / 100.0
    healthy_voltages = _cell_voltages(rng)
    healthy = DemoCar(
        **_base_car(
            healthy_model,
            car_id="car-1",
            label="Healthy",
            scenario="healthy",
            vin=_vin_for(healthy_model, 2023, 900_001),
            model_year=2023,
            in_service_date=healthy_service.isoformat(),
            odometer_miles=28_450.0,
            climate_zone="MILD",
            annual_miles=8_500.0,
            dcfc_share=0.05,
            avg_parked_soc=62.0,
            true_soh=healthy_soh,
            lease_end_months=14,
        ),
        warranty=_warranty_for(healthy_model, healthy_service),
        evidence=DemoEvidence(
            obd=ObdSnapshot(
                captured_at="2026-11-18",
                soce_pct=95.7,
                cell_voltages_v=healthy_voltages,
                cell_min_v=min(healthy_voltages),
                cell_max_v=max(healthy_voltages),
                pack_temp_c=24.1,
            ),
            charge_sessions=_charging_sessions(
                rng,
                prefix="car1",
                capacity_kwh=healthy_capacity,
                count=15,
                dcfc_prob=0.07,
                ambient_mean=18.0,
                first_start=date(2025, 3, 9),
            ),
        ),
    )

    mystery_model = models["hyundai-ioniq-5"]
    mystery_service = date(2022, 6, 1)
    mystery = DemoCar(
        **_base_car(
            mystery_model,
            car_id="car-2",
            label="Mystery",
            scenario="mystery",
            vin=_vin_for(mystery_model, 2022, 900_002),
            model_year=2022,
            in_service_date=mystery_service.isoformat(),
            odometer_miles=41_200.0,
            climate_zone="MILD",
            annual_miles=9_500.0,
            dcfc_share=0.18,
            avg_parked_soc=74.0,
            # The pack is healthy and the prior (which knows only age, climate and DCFC share) is
            # slightly pessimistic about it: that is what makes "share your charging history and
            # the offer rises" true once `sigma_prior` is calibrated (docs/DECISIONS.md,
            # 2026-12-08). At 88.9 the car was 4.4 points *worse* than its own prior, so its bonus
            # only ever came from the prior's inflated sigma and turned negative when calibrated.
            true_soh=92.5,
            lease_end_months=None,
        ),
        warranty=_warranty_for(mystery_model, mystery_service),
        evidence=DemoEvidence(),
    )

    abused_model = models["ford-mustang-mach-e"]
    abused_service = date(2022, 2, 1)
    abused_soh = 77.4
    abused_voltages = _cell_voltages(rng, weak_group=41)
    abused = DemoCar(
        **_base_car(
            abused_model,
            car_id="car-3",
            label="Abused",
            scenario="abused",
            vin=_vin_for(abused_model, 2022, 900_003),
            model_year=2022,
            in_service_date=abused_service.isoformat(),
            odometer_miles=63_900.0,
            climate_zone="HOT",
            annual_miles=13_300.0,
            dcfc_share=0.72,
            avg_parked_soc=90.0,
            true_soh=abused_soh,
            lease_end_months=None,
        ),
        warranty=_warranty_for(abused_model, abused_service),
        evidence=DemoEvidence(
            obd=ObdSnapshot(
                captured_at="2026-11-21",
                soce_pct=77.1,
                cell_voltages_v=abused_voltages,
                cell_min_v=min(abused_voltages),
                cell_max_v=max(abused_voltages),
                pack_temp_c=38.6,
            ),
        ),
    )

    ager_model = models["volkswagen-id-4"]
    ager_service = date(2021, 3, 15)
    ager_soh = 79.1
    age_years = (AS_OF - ager_service).days / 365.25
    visits = [
        ServiceVisit(
            visited_at=(ager_service + timedelta(days=30.44 * months)).isoformat(),
            odometer_miles=round(13_000.0 * months / 12.0, 1),
            soce_pct=round(98.5 - 3.4 * months / 12.0 + float(rng.normal(0.0, 0.25)), 2),
        )
        for months in range(6, 67, 6)
    ]
    fast_ager = DemoCar(
        **_base_car(
            ager_model,
            car_id="car-4",
            label="Fast ager",
            scenario="fast_ager",
            vin=_vin_for(ager_model, 2021, 900_004),
            model_year=2021,
            in_service_date=ager_service.isoformat(),
            odometer_miles=71_300.0,
            climate_zone="HOT",
            annual_miles=13_000.0,
            dcfc_share=0.45,
            avg_parked_soc=92.0,
            true_soh=ager_soh,
            lease_end_months=None,
        ),
        warranty=_warranty_for(ager_model, ager_service),
        evidence=DemoEvidence(service_visits=visits),
    )

    assert age_years > 5.0  # the fast-ager story needs a long service history
    return DemoFleet(
        generated_by="simulator.demo",
        as_of=AS_OF.isoformat(),
        cars=[healthy, mystery, abused, fast_ager],
    )


def _car2_upload_sessions() -> list[ChargingSession]:
    """The 12 sessions in ``car2_charging.csv`` — what the customer uploads live."""
    model = {row.id: row for row in load_ev_models()}["hyundai-ioniq-5"]
    capacity = model.usable_kwh * 0.925
    return _charging_sessions(
        np.random.default_rng(DEMO_SEED + 1),
        prefix="car2",
        capacity_kwh=capacity,
        count=12,
        dcfc_prob=0.25,
        ambient_mean=17.0,
        first_start=date(2025, 5, 4),
        spacing_days=42,
    )


def write_demo(out_dir: Path = DEMO_DIR) -> tuple[Path, Path]:
    """Write ``demo_cars.json`` and ``car2_charging.csv``; return both paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fleet = build_demo_fleet()

    json_path = out_dir / "demo_cars.json"
    json_path.write_text(
        json.dumps(fleet.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
    )

    sessions = _car2_upload_sessions()
    frame = pd.DataFrame([session.model_dump() for session in sessions], columns=list(CAR2_COLUMNS))
    csv_path = out_dir / "car2_charging.csv"
    frame.to_csv(csv_path, index=False, lineterminator="\n")
    return json_path, csv_path


def load_demo_fleet(path: Path | None = None) -> DemoFleet:
    """Read and validate ``demo_cars.json`` (the schema the gateway seeding step relies on)."""
    resolved = path if path is not None else DEMO_DIR / "demo_cars.json"
    return DemoFleet.model_validate_json(resolved.read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: ``python -m simulator.demo``."""
    parser = argparse.ArgumentParser(
        prog="python -m simulator.demo",
        description="Write the fixed demo cars and the Car 2 charging CSV (all synthetic).",
    )
    parser.add_argument("--out", type=Path, default=DEMO_DIR, help="output directory")
    args = parser.parse_args(argv)

    json_path, csv_path = write_demo(args.out)
    print(f"Demo cars: {json_path}")
    print(f"Car 2 upload file: {csv_path}")
    print("All demo vehicles are synthetic; VINs carry valid ISO 3779 check digits.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
