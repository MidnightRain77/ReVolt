"""Synthetic fleet generation (CLAUDE.md §9).

The generator produces the five tables the rest of ReVolt learns and demos on:

* ``vehicles`` — facts plus the **hidden** ``true_soh`` ground truth;
* ``charge_sessions`` — Tier B evidence (grid kWh, ΔSOC, charger type, ambient);
* ``obd_snapshots`` — Tier A evidence (SOCE and 96 cell-group voltages);
* ``service_visits`` — the six-monthly OBD history the Kalman timeline consumes;
* ``listings`` — asking prices, used to fit ``k`` in training.

``true_soh`` deliberately contains effects the physics prior does not model — the year-one
drop, the high-parked-SOC penalty, LFP ageing 25% slower, a per-model random effect and vehicle
noise — so the ML residual in §7.3 has real signal to learn instead of re-deriving the prior.

Everything is driven by ``numpy.random.default_rng(seed)`` in a fixed order, so the same
``(n, seed)`` and configs reproduce byte-identical output.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from revolt_core.config import ReVoltConfig, load_config
from revolt_core.mock_vauto import book_value
from revolt_core.reference import EvModel, load_ev_models

from simulator.sim_config import SimConfig, load_sim_config
from simulator.vin import build_vin, vin_prefix

__all__ = ["CLIMATES", "Fleet", "generate_fleet"]

CLIMATES: tuple[str, ...] = ("MILD", "HOT", "COLD")


@dataclass(frozen=True)
class Fleet:
    """The generated tables. Everything in here is synthetic (CLAUDE.md agent rule 4)."""

    vehicles: pd.DataFrame
    charge_sessions: pd.DataFrame
    obd_snapshots: pd.DataFrame
    service_visits: pd.DataFrame
    listings: pd.DataFrame

    def row_counts(self) -> dict[str, int]:
        """Row count per table, for the manifest and the report."""
        return {
            "vehicles": len(self.vehicles),
            "charge_sessions": len(self.charge_sessions),
            "obd_snapshots": len(self.obd_snapshots),
            "service_visits": len(self.service_visits),
            "listings": len(self.listings),
        }


def _soh_before_clip(
    ages: np.ndarray | float,
    *,
    rate: float,
    chem_factor: float,
    parked_rate: float,
    effect: float,
    noise: float,
    sim: SimConfig,
) -> np.ndarray:
    """Ground-truth SoH at one or more ages, i.e. §9's effects applied to a single vehicle."""
    early = sim.soh.early_life_drop_pts * np.clip(
        np.asarray(ages) / sim.soh.early_life_drop_years, 0.0, 1.0
    )
    loss = rate * np.asarray(ages) * chem_factor + early + parked_rate * np.asarray(ages)
    return 100.0 - loss + effect + noise


def _climate_ambient(climate: np.ndarray, sim: SimConfig) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard deviation of ambient temperature for each vehicle's climate zone."""
    sessions = sim.sessions
    means = np.select(
        [climate == "MILD", climate == "HOT"],
        [sessions.ambient_mild_mean, sessions.ambient_hot_mean],
        default=sessions.ambient_cold_mean,
    )
    sds = np.select(
        [climate == "MILD", climate == "HOT"],
        [sessions.ambient_mild_sd, sessions.ambient_hot_sd],
        default=sessions.ambient_cold_sd,
    )
    return means, sds


def generate_fleet(
    n: int,
    seed: int,
    *,
    cfg: ReVoltConfig | None = None,
    sim: SimConfig | None = None,
    models: list[EvModel] | None = None,
) -> Fleet:
    """Generate ``n`` synthetic vehicles and their evidence, deterministically from ``seed``."""
    if n <= 0:
        raise ValueError(f"n must be positive, got {n}")

    cfg = cfg if cfg is not None else load_config()
    sim = sim if sim is not None else load_sim_config()
    catalogue = models if models is not None else load_ev_models()
    rng = np.random.default_rng(seed)
    as_of = pd.Timestamp(sim.meta.as_of)
    count = len(catalogue)

    # ---------------------------------------------------------------- vehicles: identity & facts
    model_idx = rng.integers(0, count, size=n)
    year_lo = np.array([max(m.year_from, int(sim.fleet.model_year_from)) for m in catalogue])
    year_hi = np.array([min(m.year_to, int(sim.fleet.model_year_to)) for m in catalogue])
    if np.any(year_lo > year_hi):
        raise ValueError("sim_config's model-year window does not overlap a catalogue row")
    model_year = rng.integers(year_lo[model_idx], year_hi[model_idx] + 1)
    month = rng.integers(1, 13, size=n)
    in_service = pd.DatetimeIndex(
        [date(int(year), int(month_i), 1) for year, month_i in zip(model_year, month, strict=True)]
    )
    ages = np.asarray((as_of - in_service).days, dtype=float) / 365.25

    annual_miles = rng.lognormal(
        mean=np.log(sim.fleet.annual_miles_median),
        sigma=sim.fleet.annual_miles_sigma,
        size=n,
    )
    odometer = np.maximum(
        100.0,
        annual_miles * ages * (1.0 + rng.normal(0.0, sim.fleet.odometer_noise_frac, size=n)),
    )

    climate = np.asarray(CLIMATES)[
        rng.choice(
            len(CLIMATES),
            size=n,
            p=[
                sim.fleet.climate_mild_share,
                sim.fleet.climate_hot_share,
                sim.fleet.climate_cold_share,
            ],
        )
    ]
    dcfc_share = np.clip(
        rng.beta(sim.fleet.dcfc_share_beta_a, sim.fleet.dcfc_share_beta_b, size=n), 0.0, 1.0
    )
    parked_soc = rng.uniform(sim.fleet.parked_soc_min, sim.fleet.parked_soc_max, size=n)

    leased = rng.random(n) < sim.fleet.lease_share
    lease_values = rng.integers(0, int(sim.fleet.lease_end_max_months) + 1, size=n)
    lease_end_months = pd.array(
        [
            int(value) if is_leased else pd.NA
            for value, is_leased in zip(lease_values, leased, strict=True)
        ],
        dtype="Int64",
    )

    replaced = rng.random(n) < sim.fleet.pack_replaced_share
    replaced_frac = rng.uniform(sim.fleet.pack_replaced_min_age_frac, 1.0, size=n)
    pack_replaced_on = [
        in_service[i] + (as_of - in_service[i]) * float(replaced_frac[i]) if replaced[i] else pd.NaT
        for i in range(n)
    ]
    age_effective = np.array(
        [(as_of - pack_replaced_on[i]).days / 365.25 if replaced[i] else ages[i] for i in range(n)]
    )

    cell_fault = rng.random(n) < sim.fleet.cell_fault_share
    open_recall = rng.random(n) < sim.fleet.open_recall_share

    wmi_prefix = [vin_prefix(catalogue[int(index)].id) for index in model_idx]
    vins = [
        build_vin(wmi, vds, int(model_year[i]), plant, serial=i + 1)
        for i, (wmi, vds, plant) in enumerate(wmi_prefix)
    ]

    warranty_years = np.array([m.warranty_years for m in catalogue])[model_idx]
    warranty_miles = np.array([m.warranty_miles for m in catalogue], dtype=float)[model_idx]
    warranty_floor = np.array([m.warranty_soh_floor_pct for m in catalogue])[model_idx]
    msrp = np.array([m.msrp_usd for m in catalogue], dtype=float)[model_idx]
    pack_cost = np.array([m.pack_replacement_cost_usd for m in catalogue], dtype=float)[model_idx]
    usable_kwh = np.array([m.usable_kwh for m in catalogue], dtype=float)[model_idx]
    chemistry = np.array([m.chemistry for m in catalogue])[model_idx]
    makes = np.array([m.make for m in catalogue])[model_idx]
    model_names = np.array([m.model for m in catalogue])[model_idx]
    model_ids = np.array([m.id for m in catalogue])[model_idx]

    warranty_end = pd.DatetimeIndex(
        [in_service[i] + pd.DateOffset(years=int(warranty_years[i])) for i in range(n)]
    )

    # ------------------------------------------------------------- vehicles: hidden ground truth
    rate = (
        cfg.prior.r_base
        + cfg.prior.r_dcfc * (dcfc_share >= cfg.prior.dcfc_heavy_share)
        + cfg.prior.r_hot * (climate == "HOT")
    )
    chem_factor = np.where(chemistry == "LFP", sim.soh.lfp_ageing_factor, 1.0)
    parked_rate = np.where(
        parked_soc > sim.soh.high_parked_soc_pct, sim.soh.high_parked_soc_extra_rate, 0.0
    )
    model_effect = rng.normal(0.0, sim.soh.model_effect_sigma, size=count)[model_idx]
    vehicle_noise = rng.normal(0.0, sim.soh.vehicle_noise_sigma, size=n)

    early_drop = sim.soh.early_life_drop_pts * np.clip(
        age_effective / sim.soh.early_life_drop_years, 0.0, 1.0
    )
    true_soh = np.clip(
        100.0
        - rate * age_effective * chem_factor
        - early_drop
        - parked_rate * age_effective
        + model_effect
        + vehicle_noise,
        sim.soh.soh_min,
        sim.soh.soh_max,
    )

    vehicles = pd.DataFrame(
        {
            "vehicle_id": [f"veh-{i + 1:06d}" for i in range(n)],
            "vin": vins,
            "is_synthetic": True,
            "ev_model_id": model_ids,
            "make": makes,
            "model": model_names,
            "model_year": model_year,
            "chemistry": chemistry,
            "usable_kwh": usable_kwh,
            "in_service_date": in_service,
            "age_years": np.round(ages, 4),
            "odometer_miles": np.round(odometer, 1),
            "annual_miles": np.round(annual_miles, 1),
            "climate_zone": climate,
            "dcfc_share": np.round(dcfc_share, 4),
            "avg_parked_soc": np.round(parked_soc, 2),
            "lease_end_months": lease_end_months,
            "pack_replaced_on": pd.DatetimeIndex(pack_replaced_on),
            "cell_fault": cell_fault,
            "open_recall": open_recall,
            "warranty_end_date": warranty_end,
            "warranty_miles": warranty_miles,
            "warranty_soh_floor_pct": warranty_floor,
            "msrp_usd": msrp,
            "pack_replacement_cost_usd": pack_cost,
            "true_soh": np.round(true_soh, 2),
        }
    )

    # ------------------------------------------------------------------------ Tier B: charging
    ambient_mean, ambient_sd = _climate_ambient(climate, sim)
    sessions_cfg = sim.sessions
    window_days = sessions_cfg.window_months * sim.fleet.monthly_days
    has_sessions = rng.random(n) < sessions_cfg.share_vehicles_with_sessions
    session_rows: list[dict[str, Any]] = []
    session_counter = 0

    for i in np.flatnonzero(has_sessions):
        capacity = usable_kwh[i] * true_soh[i] / 100.0
        for _ in range(int(rng.integers(1, int(sessions_cfg.max_per_vehicle) + 1))):
            soc_start = rng.uniform(sessions_cfg.soc_start_min, sessions_cfg.soc_start_max)
            delta = min(
                rng.uniform(sessions_cfg.delta_soc_min, sessions_cfg.delta_soc_max),
                100.0 - soc_start,
            )
            is_dc = bool(rng.random() < dcfc_share[i])
            if is_dc:
                eta = rng.uniform(sessions_cfg.eta_dc_min, sessions_cfg.eta_dc_max)
            else:
                eta = rng.uniform(sessions_cfg.eta_ac_min, sessions_cfg.eta_ac_max)
            kwh_grid = (
                capacity
                * delta
                / 100.0
                / eta
                * (1.0 + rng.normal(0.0, sessions_cfg.meter_noise_frac))
            )
            if rng.random() < sessions_cfg.corrupted_share:
                kwh_grid *= rng.uniform(
                    sessions_cfg.corrupted_factor_min, sessions_cfg.corrupted_factor_max
                )
            when = as_of - pd.Timedelta(days=float(rng.integers(0, int(window_days) + 1)))
            if when < in_service[i]:
                when = in_service[i] + pd.Timedelta(days=int(rng.integers(1, 30)))

            session_counter += 1
            session_rows.append(
                {
                    "session_id": f"sess-{session_counter:07d}",
                    "vehicle_id": vehicles.at[i, "vehicle_id"],
                    "started_at": when,
                    "soc_start": round(float(soc_start), 2),
                    "soc_end": round(float(soc_start + delta), 2),
                    "delta_soc_pct": round(float(delta), 2),
                    "charger_type": "DC" if is_dc else "AC",
                    "ambient_c": round(float(rng.normal(ambient_mean[i], ambient_sd[i])), 1),
                    "eta_true": round(float(eta), 4),
                    "kwh_grid": round(float(kwh_grid), 4),
                }
            )

    charge_sessions = pd.DataFrame(
        session_rows,
        columns=[
            "session_id",
            "vehicle_id",
            "started_at",
            "soc_start",
            "soc_end",
            "delta_soc_pct",
            "charger_type",
            "ambient_c",
            "eta_true",
            "kwh_grid",
        ],
    )

    # ----------------------------------------------------------------------- Tier A: OBD snapshots
    obd_cfg = sim.obd
    groups = int(obd_cfg.cell_groups)
    has_obd = rng.random(n) < obd_cfg.share_vehicles
    obd_rows: list[dict[str, Any]] = []
    for i in np.flatnonzero(has_obd):
        voltages = rng.normal(obd_cfg.cell_nominal_v, obd_cfg.cell_sigma_v, size=groups)
        if cell_fault[i]:
            voltages[int(rng.integers(0, groups))] -= obd_cfg.faulty_group_drop_v
        obd_rows.append(
            {
                "snapshot_id": f"obd-{len(obd_rows) + 1:06d}",
                "vehicle_id": vehicles.at[i, "vehicle_id"],
                "captured_at": as_of
                - pd.Timedelta(days=int(rng.integers(0, int(obd_cfg.capture_window_days) + 1))),
                "soce_pct": round(
                    float(true_soh[i] + rng.normal(0.0, obd_cfg.soce_noise_sigma)), 3
                ),
                "cell_voltages_v": [round(float(value), 4) for value in voltages],
                "cell_min_v": round(float(voltages.min()), 4),
                "cell_max_v": round(float(voltages.max()), 4),
                "pack_temp_c": round(
                    float(rng.normal(ambient_mean[i], ambient_sd[i]) + obd_cfg.pack_temp_offset_c),
                    1,
                ),
            }
        )

    obd_snapshots = pd.DataFrame(
        obd_rows,
        columns=[
            "snapshot_id",
            "vehicle_id",
            "captured_at",
            "soce_pct",
            "cell_voltages_v",
            "cell_min_v",
            "cell_max_v",
            "pack_temp_c",
        ],
    )

    # ---------------------------------------------------------------------- service-lane history
    visits_cfg = sim.visits
    interval_years = visits_cfg.interval_months / 12.0
    has_visits = rng.random(n) < visits_cfg.share_vehicles
    visit_rows: list[dict[str, Any]] = []
    for i in np.flatnonzero(has_visits):
        offsets = np.arange(1, int(ages[i] / interval_years) + 1) * interval_years
        offsets = offsets[offsets <= ages[i]]
        if offsets.size == 0:
            continue
        history = _soh_before_clip(
            offsets,
            rate=float(rate[i]),
            chem_factor=float(chem_factor[i]),
            parked_rate=float(parked_rate[i]),
            effect=float(model_effect[i]),
            noise=float(vehicle_noise[i]),
            sim=sim,
        )
        history = np.clip(
            history + rng.normal(0.0, visits_cfg.soce_noise_sigma, size=offsets.size),
            sim.soh.soh_min,
            sim.soh.soh_max,
        )
        for offset, soce in zip(offsets, history, strict=True):
            visited_at = in_service[i] + pd.Timedelta(days=float(offset) * 365.25)
            visit_rows.append(
                {
                    "visit_id": f"visit-{len(visit_rows) + 1:06d}",
                    "vehicle_id": vehicles.at[i, "vehicle_id"],
                    "visited_at": visited_at,
                    "odometer_miles": round(float(annual_miles[i] * offset), 1),
                    "soce_pct": round(float(soce), 3),
                    "source": "SERVICE_OBD",
                }
            )

    service_visits = pd.DataFrame(
        visit_rows,
        columns=["visit_id", "vehicle_id", "visited_at", "odometer_miles", "soce_pct", "source"],
    )

    # ------------------------------------------------------------------------------ listings
    v_book = np.array(
        [book_value(float(msrp[i]), float(ages[i]), float(odometer[i]), cfg=cfg) for i in range(n)]
    )
    if float(v_book.mean()) <= 0:
        raise ValueError("mean V_book is zero — the depreciation config cannot price this fleet")

    cohort = pd.DataFrame(
        {
            "ev_model_id": model_ids,
            "age_bucket": np.floor(ages).astype(int),
            "true_soh": true_soh,
        }
    )
    soh_ref = (
        cohort.groupby(["ev_model_id", "age_bucket"])["true_soh"].transform("median").to_numpy()
    )

    beta = cfg.offer.k_usd_per_soh_pt / float(v_book.mean())
    price = v_book * (1.0 + beta * (true_soh - soh_ref)) + rng.normal(
        0.0, sim.listings.noise_frac * v_book
    )
    price = np.round(price / sim.listings.price_round_usd) * sim.listings.price_round_usd
    gap = true_soh - soh_ref
    with np.errstate(divide="ignore", invalid="ignore"):
        implied_k = np.where(np.abs(gap) >= 0.2, (price - v_book) / gap, np.nan)
    listed_days = rng.integers(0, int(sim.listings.window_days) + 1, size=n)

    listings = pd.DataFrame(
        {
            "listing_id": [f"lst-{i + 1:06d}" for i in range(n)],
            "vehicle_id": vehicles["vehicle_id"],
            "listed_at": as_of - pd.to_timedelta(listed_days, unit="D"),
            "true_soh": np.round(true_soh, 2),
            "soh_ref": np.round(soh_ref, 2),
            "v_book_usd": np.round(v_book, 2),
            "asking_price_usd": price,
            "implied_k_usd_per_soh_pt": np.round(implied_k, 2),
            "beta_per_soh_pt": round(float(beta), 8),
        }
    )
    # A car whose book value has depreciated to zero is not listed for sale; keeping such rows
    # would create $0 asking prices that no fitting or evaluation should ever see.
    listings = listings[listings["v_book_usd"] > 0.0].reset_index(drop=True)

    return Fleet(
        vehicles=vehicles,
        charge_sessions=charge_sessions,
        obd_snapshots=obd_snapshots,
        service_visits=service_visits,
        listings=listings,
    )
