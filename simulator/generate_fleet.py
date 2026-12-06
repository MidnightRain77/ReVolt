"""Generate the synthetic fleet (CLAUDE.md §9).

    uv run python -m simulator.generate_fleet --n 5000 --seed 42 --out data/synthetic

Writes five Parquet tables plus a 25-row CSV sample of each, a ``MANIFEST.json`` (seed, size,
row counts, file hashes, generator version, config hashes) and the fleet summary report. The
manifest carries no timestamp: the same seed and configs must reproduce identical hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from revolt_core.config import ReVoltConfig, load_config

from simulator import __version__
from simulator.fleet import Fleet, generate_fleet
from simulator.report import write_report
from simulator.sim_config import SimConfig, load_sim_config

__all__ = [
    "DATASETS",
    "DEFAULT_OUT_DIR",
    "DEFAULT_REPORTS_DIR",
    "build_manifest",
    "main",
    "write_outputs",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "synthetic"
DEFAULT_REPORTS_DIR = REPO_ROOT / "simulator" / "reports"

DATASETS: tuple[str, ...] = (
    "vehicles",
    "charge_sessions",
    "obd_snapshots",
    "service_visits",
    "listings",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _frames(fleet: Fleet) -> dict[str, pd.DataFrame]:
    return {
        "vehicles": fleet.vehicles,
        "charge_sessions": fleet.charge_sessions,
        "obd_snapshots": fleet.obd_snapshots,
        "service_visits": fleet.service_visits,
        "listings": fleet.listings,
    }


def build_manifest(
    fleet: Fleet,
    files: dict[str, dict[str, Any]],
    *,
    seed: int,
    n: int,
    cfg: ReVoltConfig,
    sim: SimConfig,
) -> dict[str, Any]:
    """Assemble the reproducibility manifest for the files just written."""
    beta = float(fleet.listings["beta_per_soh_pt"].iloc[0]) if len(fleet.listings) else 0.0
    return {
        "dataset": "revolt-synthetic-fleet",
        "synthetic": True,
        "generator": "simulator.generate_fleet",
        "generator_version": __version__,
        "seed": seed,
        "n": n,
        "as_of": sim.meta.as_of.isoformat(),
        "config_hash": cfg.config_hash,
        "sim_config_hash": sim.config_hash,
        "row_counts": fleet.row_counts(),
        "files": files,
        "parameters": {
            "listing_beta": round(beta, 8),
            "target_k_usd_per_soh_pt": cfg.offer.k_usd_per_soh_pt,
            "sessions_share": sim.sessions.share_vehicles_with_sessions,
            "obd_share": sim.obd.share_vehicles,
            "visits_share": sim.visits.share_vehicles,
        },
    }


def write_outputs(
    fleet: Fleet,
    out_dir: Path,
    *,
    seed: int,
    n: int,
    cfg: ReVoltConfig,
    sim: SimConfig,
    reports_dir: Path | None = None,
    sample_rows: int | None = None,
) -> dict[str, Any]:
    """Write the Parquet tables, CSV samples, MANIFEST.json and (optionally) the report."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = sample_rows if sample_rows is not None else int(sim.report.sample_rows)

    files: dict[str, dict[str, Any]] = {}
    for name, frame in _frames(fleet).items():
        parquet = out_dir / f"{name}.parquet"
        frame.to_parquet(parquet, index=False)
        sample = out_dir / f"{name}.sample.csv"
        frame.head(rows).to_csv(sample, index=False, lineterminator="\n")
        for path in (parquet, sample):
            files[path.name] = {"sha256": _sha256(path), "bytes": path.stat().st_size}

    manifest = build_manifest(fleet, files, seed=seed, n=n, cfg=cfg, sim=sim)
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    if reports_dir is not None:
        write_report(fleet, reports_dir, sim=sim, seed=seed, config_hash=cfg.config_hash)

    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: ``python -m simulator.generate_fleet``."""
    sim = load_sim_config()
    parser = argparse.ArgumentParser(
        prog="python -m simulator.generate_fleet",
        description="Generate the ReVolt synthetic fleet (SYNTHETIC — calibrated, not measured).",
    )
    parser.add_argument("--n", type=int, default=int(sim.fleet.n), help="vehicles to generate")
    parser.add_argument("--seed", type=int, default=int(sim.fleet.seed), help="RNG seed")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"output directory (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"report directory (default: {DEFAULT_REPORTS_DIR})",
    )
    parser.add_argument("--no-report", action="store_true", help="skip the charts and summary")
    parser.add_argument(
        "--sample-rows",
        type=int,
        default=None,
        help="rows per CSV sample (default from sim_config.report.sample_rows)",
    )
    args = parser.parse_args(argv)

    try:
        cfg = load_config()
        fleet = generate_fleet(args.n, args.seed, cfg=cfg, sim=sim)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    manifest = write_outputs(
        fleet,
        args.out,
        seed=args.seed,
        n=args.n,
        cfg=cfg,
        sim=sim,
        reports_dir=None if args.no_report else args.reports_dir,
        sample_rows=args.sample_rows,
    )

    counts = manifest["row_counts"]
    print("Synthetic fleet written to", args.out)
    print("  (SYNTHETIC — calibrated to Geotab rates, not measured on real vehicles)")
    for name in DATASETS:
        print(f"  {name:<17} {counts[name]:>8,}")
    print(f"  seed {args.seed} · as_of {manifest['as_of']} · config {cfg.config_hash[:12]}…")
    if not args.no_report:
        print(f"Report: {args.reports_dir / 'fleet_summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
