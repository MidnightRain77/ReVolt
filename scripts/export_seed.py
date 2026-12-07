"""Export the seed bundle the gateway imports at startup (CLAUDE.md §9, §11).

    uv run python scripts/export_seed.py --n 300

Reads the generated synthetic fleet (`data/synthetic/*.parquet`) and the four demo cars
(`data/demo/demo_cars.json`) and writes one JSON document at `data/synthetic/seed.json`:

    ev_models   the reference catalogue rows
    vehicles    300 sampled fleet vehicles + the four demo cars, each with its evidence
    synthetic   always true — nothing here is a real-world measurement

The gateway cannot read Parquet, so this is the boundary where the analytics files become an
importable export. Re-running it is deterministic for a given seed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
DEMO_FILE = REPO_ROOT / "data" / "demo" / "demo_cars.json"
REFERENCE_FILE = REPO_ROOT / "data" / "reference" / "ev_models.csv"
OUTPUT_FILE = SYNTHETIC_DIR / "seed.json"

MAX_CHARGE_SESSIONS = 12


def _clean(value: Any) -> Any:
    """Turn numpy/pandas scalars, NaN and pd.NA into plain JSON values."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    try:
        missing = pd.isna(value)
    except (TypeError, ValueError):
        missing = False
    if isinstance(missing, bool) and missing:
        return None
    return value


def _date(value: Any) -> str | None:
    if _clean(value) is None:
        return None
    return str(value)[:10]


def load_reference() -> list[dict[str, Any]]:
    with REFERENCE_FILE.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [
        {
            "make": row["make"],
            "model": row["model"],
            "year_from": int(row["year_from"]),
            "year_to": int(row["year_to"]),
            "usable_kwh": float(row["usable_kwh"]),
            "chemistry": row["chemistry"],
            "warranty_years": int(row["warranty_years"]),
            "warranty_miles": int(row["warranty_miles"]),
            "warranty_soh_floor_pct": float(row["warranty_soh_floor_pct"]),
            "msrp_usd": float(row["msrp_usd"]),
            "pack_replacement_cost_usd": float(row["pack_replacement_cost_usd"]),
            "source": row["source"],
        }
        for row in rows
    ]


def _obd_payload(row: pd.Series) -> dict[str, Any] | None:
    soce = _clean(row.get("soce_pct"))
    if soce is None:
        return None
    voltages = row.get("cell_voltages_v")
    if isinstance(voltages, str):
        try:
            voltages = json.loads(voltages)
        except json.JSONDecodeError:
            voltages = None
    payload: dict[str, Any] = {
        "captured_at": _date(row.get("captured_at")),
        "soce_pct": soce,
    }
    if isinstance(voltages, list) and voltages:
        payload["cell_voltages_v"] = [float(value) for value in voltages]
    temp = _clean(row.get("pack_temp_c"))
    if temp is not None:
        payload["pack_temp_c"] = temp
    return payload


def _charge_sessions(frame: pd.DataFrame) -> list[dict[str, Any]]:
    sessions = []
    for row in frame.tail(MAX_CHARGE_SESSIONS).itertuples(index=False):
        sessions.append(
            {
                "session_id": row.session_id,
                "started_at": _date(row.started_at),
                "soc_start": _clean(row.soc_start),
                "soc_end": _clean(row.soc_end),
                "delta_soc_pct": _clean(row.delta_soc_pct),
                "kwh_grid": _clean(row.kwh_grid),
                "charger_type": row.charger_type,
                "ambient_c": _clean(row.ambient_c),
            }
        )
    return sessions


def _service_visits(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {
            "visited_at": _date(row.visited_at),
            "soce_pct": _clean(row.soce_pct),
            "odometer_miles": _clean(row.odometer_miles),
        }
        for row in frame.itertuples(index=False)
    ]


def build_vehicle_rows(n: int, seed: int) -> list[dict[str, Any]]:
    vehicles = pd.read_parquet(SYNTHETIC_DIR / "vehicles.parquet")
    charge = pd.read_parquet(SYNTHETIC_DIR / "charge_sessions.parquet")
    obd = pd.read_parquet(SYNTHETIC_DIR / "obd_snapshots.parquet")
    visits = pd.read_parquet(SYNTHETIC_DIR / "service_visits.parquet")

    sample = vehicles.sample(n=min(n, len(vehicles)), random_state=seed).sort_values("vin")
    sessions_by_vehicle = {key: frame for key, frame in charge.groupby("vehicle_id")}
    obd_latest = obd.sort_values("captured_at").groupby("vehicle_id").tail(1)
    visits_by_vehicle = {key: frame for key, frame in visits.groupby("vehicle_id")}

    obd_frame = obd_latest.set_index("vehicle_id")
    rows: list[dict[str, Any]] = []
    for vehicle in sample.itertuples(index=False):
        evidence: dict[str, Any] = {
            "obd": None,
            "charge_sessions": [],
            "service_visits": [],
        }
        if vehicle.vehicle_id in obd_frame.index:
            evidence["obd"] = _obd_payload(obd_frame.loc[vehicle.vehicle_id])
        if vehicle.vehicle_id in sessions_by_vehicle:
            evidence["charge_sessions"] = _charge_sessions(sessions_by_vehicle[vehicle.vehicle_id])
        if vehicle.vehicle_id in visits_by_vehicle:
            evidence["service_visits"] = _service_visits(visits_by_vehicle[vehicle.vehicle_id])
        rows.append(
            {
                "vin": vehicle.vin,
                "ev_model_id": vehicle.ev_model_id,
                "make": vehicle.make,
                "model": vehicle.model,
                "model_year": _clean(vehicle.model_year),
                "odometer_miles": _clean(vehicle.odometer_miles),
                "climate_zone": vehicle.climate_zone,
                "in_service_date": _date(vehicle.in_service_date),
                "pack_replaced_on": _date(vehicle.pack_replaced_on),
                "lease_end_months": _clean(vehicle.lease_end_months),
                "is_synthetic": True,
                "evidence": evidence,
            }
        )
    return rows


def demo_rows() -> list[dict[str, Any]]:
    fleet = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    rows = []
    for car in fleet["cars"]:
        evidence = car.get("evidence") or {}
        obd = evidence.get("obd")
        rows.append(
            {
                "vin": car["vin"],
                "ev_model_id": car["ev_model_id"],
                "make": car["make"],
                "model": car["model"],
                "model_year": car["model_year"],
                "odometer_miles": car["odometer_miles"],
                "climate_zone": car["climate_zone"],
                "in_service_date": car["in_service_date"],
                "pack_replaced_on": car.get("pack_replaced_on"),
                "lease_end_months": car.get("lease_end_months"),
                "is_synthetic": True,
                "demo_label": car["label"],
                "evidence": {
                    "obd": obd,
                    "charge_sessions": evidence.get("charge_sessions") or [],
                    "service_visits": evidence.get("service_visits") or [],
                },
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(prog="scripts/export_seed.py")
    parser.add_argument("--n", type=int, default=300, help="fleet vehicles to export")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=OUTPUT_FILE)
    args = parser.parse_args()

    rows = build_vehicle_rows(args.n, args.seed) + demo_rows()
    seen: set[str] = set()
    unique_rows = []
    for row in rows:
        if row["vin"] in seen:
            continue
        seen.add(row["vin"])
        unique_rows.append(row)

    document = {
        "synthetic": True,
        "note": (
            "Synthetic fleet export (calibrated to Geotab ageing rates). Not real-world "
            "measurements. Generated by scripts/export_seed.py."
        ),
        "demo_cars": [row for row in unique_rows if row.get("demo_label")],
        "ev_models": load_reference(),
        "vehicles": unique_rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.out} — {len(unique_rows)} vehicles "
        f"({len(document['demo_cars'])} demo), {len(document['ev_models'])} EV models"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
