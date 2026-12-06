"""Tests for the fixed demo cars and the Car 2 upload file (CLAUDE.md §11)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from simulator.demo import CAR2_COLUMNS, DEMO_DIR, DemoCar, load_demo_fleet
from simulator.vin import is_valid_vin


@pytest.fixture(scope="module")
def demo_cars() -> dict[str, DemoCar]:
    fleet = load_demo_fleet()
    return {car.scenario: car for car in fleet.cars}


def test_demo_cars_load_and_match_the_schema() -> None:
    fleet = load_demo_fleet()
    assert fleet.synthetic is True
    assert fleet.as_of == "2026-12-01"
    assert len(fleet.cars) == 4
    assert {car.scenario for car in fleet.cars} == {
        "healthy",
        "mystery",
        "abused",
        "fast_ager",
    }
    assert [car.label for car in fleet.cars] == ["Healthy", "Mystery", "Abused", "Fast ager"]


def test_demo_vins_are_valid_synthetic_and_unique(demo_cars: dict[str, DemoCar]) -> None:
    vins = [car.vin for car in demo_cars.values()]
    assert len(set(vins)) == 4
    assert all(is_valid_vin(vin) for vin in vins)
    assert all(car.is_synthetic for car in demo_cars.values())


def test_healthy_car_has_obd_and_fifteen_sessions(demo_cars: dict[str, DemoCar]) -> None:
    car = demo_cars["healthy"]
    assert car.evidence.obd is not None
    assert len(car.evidence.charge_sessions) == 15
    assert car.climate_zone == "MILD"
    assert car.dcfc_share < 0.10
    assert car.true_soh >= 90


def test_mystery_car_has_no_evidence_at_all(demo_cars: dict[str, DemoCar]) -> None:
    car = demo_cars["mystery"]
    assert car.evidence.obd is None
    assert car.evidence.charge_sessions == []
    assert car.evidence.service_visits == []


def test_abused_car_has_one_weak_cell_group(demo_cars: dict[str, DemoCar]) -> None:
    car = demo_cars["abused"]
    assert car.climate_zone == "HOT"
    assert car.dcfc_share > 0.5
    obd = car.evidence.obd
    assert obd is not None
    assert obd.cell_min_v <= 3.70 - 0.05
    assert obd.cell_max_v >= 3.69
    assert car.true_soh < 80


def test_fast_ager_has_six_monthly_history_and_two_to_three_years_of_warranty(
    demo_cars: dict[str, DemoCar],
) -> None:
    car = demo_cars["fast_ager"]
    visits = car.evidence.service_visits
    assert len(visits) >= 10

    first = date.fromisoformat(visits[0].visited_at)
    last = date.fromisoformat(visits[-1].visited_at)
    span_years = (last - first).days / 365.25
    slope = (visits[0].soce_pct - visits[-1].soce_pct) / span_years
    assert 3.0 <= slope <= 3.8, f"fast ager should age ~3.4 %/yr, got {slope:.2f}"

    ends_on = date.fromisoformat(car.warranty.ends_on)
    years_left = (ends_on - date.fromisoformat("2026-12-01")).days / 365.25
    assert 2.0 <= years_left <= 3.0


def test_car2_upload_file_has_the_expected_columns_and_rows() -> None:
    frame = pd.read_csv(DEMO_DIR / "car2_charging.csv")
    assert tuple(frame.columns) == CAR2_COLUMNS
    assert len(frame) == 12
    assert (frame["soc_end"] > frame["soc_start"]).all()
    assert (frame["kwh_grid"] > 0).all()
    assert frame["charger_type"].isin(["AC", "DC"]).all()
    assert frame["session_id"].is_unique


def test_car2_upload_sessions_are_consistent_with_the_car(demo_cars: dict[str, DemoCar]) -> None:
    car = demo_cars["mystery"]
    frame = pd.read_csv(DEMO_DIR / "car2_charging.csv")
    capacity = car.usable_kwh * car.true_soh / 100.0
    implied = frame["kwh_grid"] * 100.0 / (frame["soc_end"] - frame["soc_start"])
    # The estimate is pack capacity / η, so it sits slightly above capacity for η ∈ [0.86, 0.95].
    assert implied.between(capacity * 1.03, capacity * 1.20).all()
