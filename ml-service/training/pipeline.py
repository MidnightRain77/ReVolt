"""One command that produces a complete artefact directory: ``make train``.

    uv run --group train python -m training.pipeline

Steps, in dependency order (the k fit needs the cohort table, which needs the fitted models):

1. **residual** — train the point and quantile models, write ``model_*.txt``, ``features.json``,
   ``metrics.json`` and ``shap_global.png``.
2. **cohort_ref** — predict ``SoH_C`` for the whole fleet and write the per-(model, age) medians.
3. **k fit** — regress the listing price ratio on the predicted SoH gap and write ``k_fit.json``.

The run then asserts every file listed in
:data:`training.artifacts.ARTEFACT_FILES` exists, so a half-written directory can never be the one
``LATEST`` points at.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import lightgbm as lgb
import pandas as pd

from training.artifacts import (
    ARTEFACT_FILES,
    model_version,
    prepare_version_dir,
    write_json,
)
from training.cohort_ref import build_cohort, cohort_predictions, write_cohort
from training.features import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_DATA_DIR,
    build_matrix,
    load_vehicles,
    prior_soh0,
)
from training.fit_k import fit_k, write_k_fit
from training.train_residual import N_TRIALS, SEED, train

__all__ = ["main", "run"]


def run(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    version: str | None = None,
    seed: int = SEED,
    trials: int = N_TRIALS,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> Path:
    """Run all three steps and return the version directory."""
    version = version or model_version()
    directory = prepare_version_dir(version, artifacts_dir)
    print(f"[train] model_version {version} -> {directory}")

    residual = train(version, data_dir=data_dir, version_dir=directory, seed=seed, trials=trials)

    vehicles = load_vehicles(data_dir)
    matrix = build_matrix(vehicles, residual.categories)
    model_point = lgb.Booster(model_file=str(directory / "model_point.txt"))
    soh_c = cohort_predictions(matrix, prior_soh0(vehicles).to_numpy(dtype=float), model_point)

    cohort = build_cohort(vehicles, soh_c)
    write_cohort(cohort, directory)
    fallback = int((cohort["source"] == "model_fallback").sum())
    print(
        f"[cohort] {len(cohort)} (model, age) cells, {fallback} on the model-level fallback, "
        f"SoH_ref {cohort['soh_ref'].min():.2f}-{cohort['soh_ref'].max():.2f}"
    )

    listings = pd.read_parquet(Path(data_dir) / "listings.parquet")
    k_payload = fit_k(vehicles, listings, residual.categories, model_point, cohort)
    write_k_fit(k_payload, directory)
    print(
        f"[k] beta {k_payload['beta_per_soh_pt']:.6f} / SoH pt -> k "
        f"${k_payload['k_usd_per_soh_pt']:.2f}/pt over {k_payload['listings_used']} listings "
        f"(config default ${k_payload['config_default_k_usd_per_soh_pt']:.0f})"
    )

    missing = [name for name in ARTEFACT_FILES if not (directory / name).exists()]
    if missing:
        raise RuntimeError(f"{directory} is incomplete — missing: {', '.join(missing)}")

    write_json(
        directory / "manifest.json",
        {
            "model_version": version,
            "files": sorted(ARTEFACT_FILES),
            "k_usd_per_soh_pt": k_payload["k_usd_per_soh_pt"],
            "residual_mae": residual.test["residual_mae"],
            "prior_mae": residual.test["prior_mae"],
            "coverage": residual.test["coverage"],
        },
    )
    return directory


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m training.pipeline``."""
    parser = argparse.ArgumentParser(description="Train every artefact for one model_version.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS_DIR)
    parser.add_argument("--version", default=None)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--trials", type=int, default=N_TRIALS)
    parser.add_argument("--json", action="store_true", help="print the metrics as JSON too")
    args = parser.parse_args(argv)

    try:
        directory = run(
            data_dir=args.data,
            version=args.version,
            seed=args.seed,
            trials=args.trials,
            artifacts_dir=args.artifacts,
        )
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                json.loads((directory / "metrics.json").read_text("utf-8"))["test"], indent=2
            )
        )
    print(f"[train] artefacts: {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
