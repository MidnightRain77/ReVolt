"""Latency check for the ml-service appraisal endpoint (CLAUDE.md §13 performance target).

Runs N sequential ``POST /v1/appraise`` calls with the four demo cars and prints p50/p95/p99.
Sequential, because the target ("p95 < 300 ms locally") is about one user's round trip, not
throughput under concurrency.

    uv run python scripts/perf_ml.py                     # 300 calls against localhost:8001
    uv run python scripts/perf_ml.py --calls 50 --url http://127.0.0.1:8001

Exits 1 when p95 misses the target (or any call fails), so it can gate CI.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEMO = REPO_ROOT / "data" / "demo" / "demo_cars.json"
DEFAULT_TARGET_MS = 300.0


def _payload(record: dict[str, Any], as_of: str) -> dict[str, Any]:
    """Turn one demo-car record into the ``AppraisalRequest`` body (CLAUDE.md §10)."""
    evidence = record.get("evidence") or {}
    obd = evidence.get("obd")
    return {
        "as_of": as_of,
        "vehicle": {
            "vin": record["vin"],
            "model_year": record["model_year"],
            "odometer_miles": record["odometer_miles"],
            "climate_zone": record["climate_zone"],
            "in_service_date": record["in_service_date"],
            "pack_replaced_on": record.get("pack_replaced_on"),
            "is_synthetic": record.get("is_synthetic", False),
        },
        "spec": {
            "ev_model_id": record["ev_model_id"],
            "chemistry": record["chemistry"],
            "usable_kwh": record["usable_kwh"],
            "msrp_usd": record["msrp_usd"],
            "pack_replacement_cost_usd": record["pack_replacement_cost_usd"],
            "annual_miles": record["annual_miles"],
            "dcfc_share": record["dcfc_share"],
            "avg_parked_soc": record["avg_parked_soc"],
            "lease_end_months": record.get("lease_end_months"),
            "recall_open": False,
            "warranty": {
                "years": record["warranty"]["years"],
                "miles": record["warranty"]["miles"],
                "soh_floor_pct": record["warranty"]["soh_floor_pct"],
                "ends_on": record["warranty"]["ends_on"],
            },
        },
        "evidence": {
            "obd": (
                {
                    "soce_pct": obd["soce_pct"],
                    "cell_voltages_v": obd["cell_voltages_v"],
                    "pack_temp_c": obd.get("pack_temp_c"),
                }
                if obd
                else None
            ),
            "charge_sessions": [
                {
                    "delta_soc_pct": session["soc_end"] - session["soc_start"],
                    "kwh_grid": session["kwh_grid"],
                    "charger_type": session["charger_type"],
                    "ambient_c": session.get("ambient_c"),
                    "started_at": session["started_at"],
                }
                for session in evidence.get("charge_sessions") or []
            ],
            "service_visits": [
                {
                    "visited_at": visit["visited_at"],
                    "soce_pct": visit["soce_pct"],
                    "odometer_miles": visit["odometer_miles"],
                }
                for visit in evidence.get("service_visits") or []
            ],
        },
    }


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile of ``values`` (``q`` in [0, 1]); 0.0 when empty."""
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="p50/p95/p99 latency for POST /v1/appraise.")
    parser.add_argument("--url", default="http://127.0.0.1:8001", help="ml-service base URL")
    parser.add_argument("--calls", type=int, default=300, help="sequential timed calls")
    parser.add_argument("--warmup", type=int, default=5, help="untimed warm-up calls")
    parser.add_argument("--target-p95-ms", type=float, default=DEFAULT_TARGET_MS)
    parser.add_argument("--demo", type=Path, default=DEFAULT_DEMO, help="demo_cars.json")
    args = parser.parse_args(argv)

    fleet = json.loads(args.demo.read_text(encoding="utf-8"))
    as_of = fleet["as_of"]
    payloads = [_payload(car, as_of) for car in fleet["cars"]]
    if not payloads:
        print("perf: demo_cars.json has no cars", file=sys.stderr)
        return 1

    with httpx.Client(base_url=args.url, timeout=30.0) as client:
        try:
            ready = client.get("/ready")
        except httpx.HTTPError as exc:
            print(f"perf: cannot reach {args.url}: {exc}", file=sys.stderr)
            return 1
        if ready.status_code != 200:
            print(f"perf: /ready returned {ready.status_code}: {ready.text}", file=sys.stderr)
            return 1
        version = client.get("/version").json()

        for index in range(args.warmup):
            response = client.post("/v1/appraise", json=payloads[index % len(payloads)])
            if response.status_code != 200:
                print(
                    f"perf: warm-up call failed ({response.status_code}): {response.text}",
                    file=sys.stderr,
                )
                return 1

        latencies: list[float] = []
        for index in range(args.calls):
            started = time.perf_counter()
            response = client.post("/v1/appraise", json=payloads[index % len(payloads)])
            latencies.append((time.perf_counter() - started) * 1000.0)
            if response.status_code != 200:
                print(
                    f"perf: call {index + 1} failed ({response.status_code}): {response.text}",
                    file=sys.stderr,
                )
                return 1

    p50 = percentile(latencies, 0.50)
    p95 = percentile(latencies, 0.95)
    p99 = percentile(latencies, 0.99)
    print(f"ml-service {args.url}  model_version={version.get('model_version')}")
    print(f"{args.calls} sequential POST /v1/appraise calls with the demo cars")
    print(f"  min    {min(latencies):8.1f} ms")
    print(f"  mean   {statistics.fmean(latencies):8.1f} ms")
    print(f"  p50    {p50:8.1f} ms")
    print(f"  p95    {p95:8.1f} ms   (target < {args.target_p95_ms:.0f} ms)")
    print(f"  p99    {p99:8.1f} ms")
    print(f"  max    {max(latencies):8.1f} ms")

    if p95 < args.target_p95_ms:
        print(f"PASS: p95 {p95:.1f} ms < {args.target_p95_ms:.0f} ms")
        return 0
    print(f"FAIL: p95 {p95:.1f} ms >= {args.target_p95_ms:.0f} ms")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
