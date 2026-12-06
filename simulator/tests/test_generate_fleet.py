"""Tests for the synthetic fleet generator (CLAUDE.md §9)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from revolt_core.config import load_config

from simulator.fleet import Fleet, generate_fleet
from simulator.generate_fleet import write_outputs
from simulator.sim_config import load_sim_config
from simulator.vin import check_digit, is_valid_vin


@pytest.fixture(scope="module")
def fleet() -> Fleet:
    """A mid-sized fleet: big enough for rate assertions, small enough for a fast test run."""
    return generate_fleet(2_000, 42)


def test_same_seed_reproduces_identical_files(tmp_path: Path) -> None:
    cfg = load_config()
    sim = load_sim_config()
    manifests = []
    for name in ("first", "second"):
        generated = generate_fleet(200, 7, cfg=cfg, sim=sim)
        manifests.append(
            write_outputs(
                generated,
                tmp_path / name,
                seed=7,
                n=200,
                cfg=cfg,
                sim=sim,
                reports_dir=None,
            )
        )

    assert manifests[0]["files"] == manifests[1]["files"]
    assert manifests[0]["row_counts"] == manifests[1]["row_counts"]
    assert manifests[0]["seed"] == manifests[1]["seed"] == 7


def test_different_seed_changes_the_data(tmp_path: Path) -> None:
    cfg = load_config()
    sim = load_sim_config()
    hashes = [
        write_outputs(
            generate_fleet(200, seed, cfg=cfg, sim=sim),
            tmp_path / str(seed),
            seed=seed,
            n=200,
            cfg=cfg,
            sim=sim,
            reports_dir=None,
        )["files"]["vehicles.parquet"]["sha256"]
        for seed in (7, 8)
    ]
    assert hashes[0] != hashes[1]


def test_soh_stays_inside_the_clip_range(fleet: Fleet) -> None:
    soh = fleet.vehicles["true_soh"]
    assert soh.between(55.0, 100.0).all()
    assert soh.notna().all()


def test_about_three_quarters_of_vehicles_have_charging_data(fleet: Fleet) -> None:
    with_sessions = fleet.vehicles["vehicle_id"].isin(fleet.charge_sessions["vehicle_id"])
    assert abs(with_sessions.mean() - 0.75) <= 0.03


def test_cell_fault_rate_is_about_two_point_five_percent(fleet: Fleet) -> None:
    assert abs(fleet.vehicles["cell_fault"].mean() - 0.025) <= 0.01


def test_every_vin_is_valid_unique_and_17_characters(fleet: Fleet) -> None:
    vins = fleet.vehicles["vin"]
    assert vins.is_unique
    assert (vins.str.len() == 17).all()
    assert all(is_valid_vin(vin) for vin in vins)
    assert all(check_digit(vin) == vin[8] for vin in vins)


def test_vins_use_the_real_wmi_for_each_make(fleet: Fleet) -> None:
    prefix_by_make = {
        "Tesla": "5YJ",
        "Chevrolet": "1G1",
        "Hyundai": "KM8",
        "Kia": "KND",
        "Nissan": "1N4",
        "BMW": "WBA",
        "Polestar": "LPS",
        "Volkswagen": "WVG",
    }
    for make, prefix in prefix_by_make.items():
        assert (
            fleet.vehicles.loc[fleet.vehicles["make"] == make, "vin"].str.startswith(prefix).all()
        )
    ford = fleet.vehicles.loc[fleet.vehicles["make"] == "Ford", "vin"]
    assert ford.str.startswith(("3FM", "1FT")).all()


def test_evidence_payloads_are_physically_plausible(fleet: Fleet) -> None:
    sessions = fleet.charge_sessions
    assert (sessions["kwh_grid"] > 0).all()
    assert (sessions["delta_soc_pct"] > 0).all()
    assert sessions["charger_type"].isin(["AC", "DC"]).all()

    obd = fleet.obd_snapshots
    assert (obd["soce_pct"] > 0).all()
    assert obd["cell_voltages_v"].map(len).eq(96).all()
    assert (obd["cell_min_v"] <= obd["cell_max_v"]).all()

    visits = fleet.service_visits
    assert (visits["soce_pct"] > 0).all()
    assert (visits["odometer_miles"] >= 0).all()


def test_cell_faults_show_up_in_the_obd_voltages(fleet: Fleet) -> None:
    faulty = fleet.vehicles.loc[fleet.vehicles["cell_fault"], "vehicle_id"]
    faulty_obd = fleet.obd_snapshots[fleet.obd_snapshots["vehicle_id"].isin(faulty)]
    assert not faulty_obd.empty
    healthy = fleet.vehicles.loc[~fleet.vehicles["cell_fault"], "vehicle_id"]
    healthy_obd = fleet.obd_snapshots[fleet.obd_snapshots["vehicle_id"].isin(healthy)]
    assert faulty_obd["cell_min_v"].mean() < healthy_obd["cell_min_v"].mean() - 0.02


def test_listing_beta_implies_the_configured_value_per_soh_point(fleet: Fleet) -> None:
    beta = float(fleet.listings["beta_per_soh_pt"].iloc[0])
    target = load_config().offer.k_usd_per_soh_pt
    assert beta * float(fleet.listings["v_book_usd"].mean()) == pytest.approx(target, rel=0.01)


def test_listing_prices_are_positive_and_close_to_book(fleet: Fleet) -> None:
    listings = fleet.listings
    assert (listings["asking_price_usd"] > 0).all()
    assert (listings["v_book_usd"] > 0).all()
    ratio = listings["asking_price_usd"] / listings["v_book_usd"]
    assert ratio.between(0.5, 1.6).all()


def test_manifest_records_provenance(fleet: Fleet, tmp_path: Path) -> None:
    manifest = write_outputs(
        fleet,
        tmp_path,
        seed=42,
        n=len(fleet.vehicles),
        cfg=load_config(),
        sim=load_sim_config(),
        reports_dir=None,
    )
    assert manifest["synthetic"] is True
    assert manifest["seed"] == 42
    assert manifest["generator_version"]
    assert manifest["config_hash"]
    assert set(manifest["files"]) >= {"vehicles.parquet", "vehicles.sample.csv"}
    assert len(manifest["files"]["vehicles.parquet"]["sha256"]) == 64


def test_fleet_rejects_a_non_positive_size() -> None:
    with pytest.raises(ValueError):
        generate_fleet(0, 42)


def test_evidence_tables_share_the_vehicle_ids(fleet: Fleet) -> None:
    known = set(fleet.vehicles["vehicle_id"])
    for frame in (
        fleet.charge_sessions,
        fleet.obd_snapshots,
        fleet.service_visits,
        fleet.listings,
    ):
        assert set(frame["vehicle_id"]).issubset(known)


def test_charging_sessions_look_like_real_charging(fleet: Fleet) -> None:
    sessions = fleet.charge_sessions
    assert (sessions["soc_end"] <= 100.0).all()
    assert sessions["soc_start"].between(0.0, 100.0).all()
    assert np.isfinite(sessions["kwh_grid"]).all()
    assert isinstance(sessions, pd.DataFrame)
