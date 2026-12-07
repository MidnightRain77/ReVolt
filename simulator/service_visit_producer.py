#!/usr/bin/env python3
"""Publish one synthetic service-visit OBD reading straight to ``battery.evidence``.

For CLI demos that bypass the HTTP endpoint:

    python simulator/service_visit_producer.py --vin WVGF1E1A6MD900004

The gateway's ``revolt-rescorer`` group stores the reading (Tier A evidence), re-scores the
vehicle and emits ``battery.scored`` / ``battery.alerts``. Every reading is synthetic: the demo
cars' true SoH is used when available, otherwise 88 %.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_FILE = REPO_ROOT / "data" / "demo" / "demo_cars.json"
TOPIC = "battery.evidence"


def demo_soh(vin: str) -> float | None:
    """The hand-crafted demo car's true SoH, when this VIN is one of them."""
    try:
        document = json.loads(DEMO_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    for car in document.get("cars", []):
        if car.get("vin") == vin:
            value = car.get("true_soh")
            return float(value) if value is not None else None
    return None


def envelope(args: argparse.Namespace) -> dict:
    event_id = str(uuid.uuid4())
    base = demo_soh(args.vin)
    soce = args.soce if args.soce is not None else round((base if base is not None else 88.0) - 0.4, 2)
    return {
        "event_id": event_id,
        "type": "EVIDENCE_ADDED",
        "vin": args.vin,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "source": args.source,
        "schema_version": 1,
        "payload": {
            "correlation_id": event_id,
            "evidence_type": "OBD_SNAPSHOT",
            "tier": "A",
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "soce_pct": soce,
                "pack_temp_c": args.pack_temp_c,
                "synthetic": True,
            },
            "actor": "simulator CLI",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vin", required=True, help="Vehicle VIN (must exist in the gateway)")
    parser.add_argument(
        "--bootstrap",
        default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:19092"),
        help="Kafka bootstrap servers (default: $KAFKA_BOOTSTRAP_SERVERS or localhost:19092)",
    )
    parser.add_argument("--topic", default=TOPIC, help=f"Topic (default: {TOPIC})")
    parser.add_argument("--source", default="simulator-cli", help="Event source label")
    parser.add_argument("--soce", type=float, default=None, help="Reading to publish (default: demo SoH − 0.4)")
    parser.add_argument("--pack-temp-c", type=float, default=26.0, help="Pack temperature in °C")
    parser.add_argument("--dry-run", action="store_true", help="Print the envelope and exit")
    args = parser.parse_args(argv)

    body = envelope(args)
    if args.dry_run:
        print(json.dumps(body, indent=2))
        return 0

    try:
        from kafka import KafkaProducer
    except ImportError:  # pragma: no cover - only when the workspace venv is not synced
        print("kafka-python is not installed; run `uv sync` first.", file=sys.stderr)
        return 2

    producer = KafkaProducer(
        bootstrap_servers=args.bootstrap.split(","),
        key_serializer=lambda key: key.encode("utf-8"),
        value_serializer=lambda value: json.dumps(value).encode("utf-8"),
        acks="all",
        retries=3,
    )
    try:
        metadata = producer.send(args.topic, key=args.vin, value=body).get(timeout=15)
        print(
            json.dumps(
                {
                    "published": args.topic,
                    "partition": metadata.partition,
                    "offset": metadata.offset,
                    "vin": args.vin,
                    "soce_pct": body["payload"]["payload"]["soce_pct"],
                    "event_id": body["event_id"],
                }
            )
        )
    finally:
        producer.close(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
