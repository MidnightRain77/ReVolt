"""Train the §7.3 Tier C residual models and write the residual artefacts.

    uv run --group train python -m training.train_residual       # standalone
    make train                                                   # the whole pipeline

What it does, in order:

1. Load ``data/synthetic/vehicles.parquet`` and build the §7.3 design matrix
   (:func:`training.features.build_matrix`).
2. Target = ``true_SoH − SoH_0`` with ``SoH_0`` from :func:`revolt_core.prior.prior_soh`, so the
   model learns only what the physics prior does not already know.
3. Split 70/30 **by vehicle** with a fixed seed (no vehicle contributes to both sides).
4. Random search (≤ ``N_TRIALS`` trials, fixed seed) on the point model, scored by validation MAE
   in SoH points, then refit the point model and both quantile models on the full training split.
5. Report prior-only vs prior+residual MAE/RMSE and the empirical [q05, q95] coverage on test.
6. Global mean |SHAP| of the point model, saved as ``shap_global.png``.

Why the search is scored on a held-out slice of the *training* vehicles: the 30 % test split is
the number we report, and tuning against it would make that number meaningless.

Artefacts written into the version directory: ``model_point.txt``, ``model_q05.txt``,
``model_q95.txt``, ``features.json``, ``metrics.json``, ``shap_global.png``.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from revolt_core.config import load_config

from training.artifacts import (
    prepare_version_dir,
    sha256_file,
    utc_now,
    write_json,
)
from training.features import (
    CATEGORICAL_FEATURES,
    DEFAULT_DATA_DIR,
    FEATURE_NAMES,
    build_matrix,
    categories_for,
    load_vehicles,
    residual_target,
)

__all__ = [
    "N_TRIALS",
    "SEED",
    "TRAIN_FRACTION",
    "TrainingResult",
    "average_coverage",
    "evaluate",
    "point_metrics",
    "random_search",
    "seasoned_train",
    "train",
]

SEED = 42
TRAIN_FRACTION = 0.70
N_TRIALS = 20
SEARCH_VALID_FRACTION = 0.20
NUM_BOOST_ROUND = 400
EARLY_STOPPING_ROUNDS = 50
SHAP_TOP_FEATURES = 8

BASE_PARAMS: dict[str, object] = {
    "objective": "regression",  # L2 — the point model §7.3 asks for
    "metric": "l1",
    "verbosity": -1,
    "seed": SEED,
    "deterministic": True,
    "force_row_wise": True,
    # The search varies min_data_in_leaf, which LightGBM refuses to reduce once features were
    # pre-filtered for the reuse of one Dataset across trials.
    "feature_pre_filter": False,
}

SEARCH_SPACE: dict[str, Sequence[float]] = {
    "num_leaves": (7, 15, 31, 63),
    "learning_rate": (0.01, 0.02, 0.05, 0.08, 0.12),
    "min_data_in_leaf": (20, 40, 80, 160),
    "feature_fraction": (0.6, 0.75, 0.9, 1.0),
    "bagging_fraction": (0.6, 0.8, 1.0),
    "lambda_l2": (0.0, 0.5, 2.0, 5.0),
}


@dataclass(frozen=True)
class TrainingResult:
    """What later steps need to know about the fitted models.

    ``test`` repeats the held-out numbers as plain floats so callers (and the pipeline's summary)
    never have to index into the untyped ``metrics`` document.
    """

    metrics: dict[str, object]
    test: dict[str, float]
    categories: dict[str, list[str]]
    version: str


def _dataset(matrix: pd.DataFrame, target: np.ndarray) -> lgb.Dataset:
    """Wrap the frame; LightGBM reads the categorical columns from their pandas dtype.

    Passing ``categorical_feature=["chemistry", ...]`` by name instead fails once a Dataset has
    been constructed (the raw frame is replaced by its numpy array), so the dtype is the single
    declaration point — and :func:`training.features.build_matrix` guarantees it.
    """
    missing = [name for name in CATEGORICAL_FEATURES if str(matrix[name].dtype) != "category"]
    if missing:
        raise TypeError(f"categorical features must use the pandas category dtype: {missing}")
    return lgb.Dataset(matrix, label=target, free_raw_data=False)


def seasoned_train(vehicles: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, dict[str, list[str]]]:
    """Build the design matrix, the residual target and the fixed category lists."""
    categories = {name: categories_for(vehicles, name) for name in CATEGORICAL_FEATURES}
    matrix = build_matrix(vehicles, categories)
    target = residual_target(vehicles).to_numpy(dtype=float)
    return matrix, target, categories


def point_metrics(predicted: np.ndarray, actual: np.ndarray) -> dict[str, float]:
    """MAE and RMSE in SoH points."""
    error = predicted - actual
    return {
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
    }


def average_coverage(low: np.ndarray, high: np.ndarray, actual: np.ndarray) -> float:
    """Share of outcomes inside the predicted interval (the §7.3 empirical check)."""
    inside = (actual >= low) & (actual <= high)
    return float(np.mean(inside))


def evaluate(
    model_point: lgb.Booster,
    model_q05: lgb.Booster,
    model_q95: lgb.Booster,
    matrix: pd.DataFrame,
    target: np.ndarray,
) -> dict[str, float]:
    """Prior-only vs prior+residual error, and the empirical quantile coverage."""
    point = np.asarray(model_point.predict(matrix), dtype=float)
    q05 = np.asarray(model_q05.predict(matrix), dtype=float)
    q95 = np.asarray(model_q95.predict(matrix), dtype=float)

    prior_only = point_metrics(np.zeros_like(target), target)  # SoH_0 alone: residual 0
    with_residual = point_metrics(point, target)
    sigma_c = (q95 - q05) / (2.0 * load_config().fusion.z90)
    return {
        "prior_mae": prior_only["mae"],
        "prior_rmse": prior_only["rmse"],
        "residual_mae": with_residual["mae"],
        "residual_rmse": with_residual["rmse"],
        "coverage": average_coverage(q05, q95, target),
        "mean_interval_width": float(np.mean(q95 - q05)),
        "mean_sigma_c": float(np.mean(sigma_c)),
    }


def random_search(
    matrix: pd.DataFrame,
    target: np.ndarray,
    train_index: np.ndarray,
    valid_index: np.ndarray,
    trials: int = N_TRIALS,
    seed: int = SEED,
) -> tuple[dict[str, object], int, list[dict[str, object]]]:
    """Random search over :data:`SEARCH_SPACE`, scored by validation MAE.

    Returns:
        ``(best_params, best_rounds, trial_log)`` — the log goes into ``metrics.json`` so a
        reviewer can see the search actually happened and what it tried.
    """
    rng = np.random.default_rng(seed)
    train_matrix, train_target = matrix.iloc[train_index], target[train_index]
    valid_matrix, valid_target = matrix.iloc[valid_index], target[valid_index]
    train_data = _dataset(train_matrix, train_target)
    valid_data = lgb.Dataset(valid_matrix, label=valid_target, reference=train_data)

    best_params: dict[str, object] = {}
    best_score = float("inf")
    best_rounds = NUM_BOOST_ROUND
    log: list[dict[str, object]] = []

    for trial in range(trials):
        sampled = {
            name: values[int(rng.integers(len(values)))] for name, values in SEARCH_SPACE.items()
        }
        params = {**BASE_PARAMS, **sampled, "bagging_freq": 1}
        booster = lgb.train(
            params,
            train_data,
            num_boost_round=NUM_BOOST_ROUND,
            valid_sets=[valid_data],
            callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)],
        )
        rounds = int(booster.best_iteration or NUM_BOOST_ROUND)
        score = float(
            np.mean(np.abs(booster.predict(valid_matrix, num_iteration=rounds) - valid_target))
        )
        log.append({"trial": trial, "params": sampled, "rounds": rounds, "valid_mae": score})
        if score < best_score:
            best_score, best_params, best_rounds = score, params, rounds

    return best_params, best_rounds, log


def _quantile_params(params: dict[str, object], alpha: float) -> dict[str, object]:
    return {**params, "objective": "quantile", "alpha": alpha, "metric": "quantile"}


def _shap_plot(model: lgb.Booster, matrix: pd.DataFrame, path: Path) -> list[dict[str, object]]:
    """Save the global mean |SHAP| bar chart and return the ranking it draws."""
    explainer = shap.TreeExplainer(model)
    values = np.asarray(explainer.shap_values(matrix))
    if values.ndim == 3:  # (rows, features, outputs) for a multi-output model
        values = values[:, :, 0]
    mean_abs = np.abs(values).mean(axis=0)
    order = np.argsort(mean_abs)[::-1]

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    shown = order[:SHAP_TOP_FEATURES][::-1]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.barh(
        [FEATURE_NAMES[index] for index in shown],
        [mean_abs[index] for index in shown],
        color="#16A085",
    )
    ax.set_xlabel("mean |SHAP| (SoH points)", color="#13202B")
    ax.set_title("Residual model — global feature importance", color="#13202B", loc="left")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.grid(True, axis="x", color="#DDE3E6", linewidth=0.6)
    ax.set_axisbelow(True)
    fig.text(
        0.5,
        0.01,
        "Synthetic fleet (simulator, seed 42) — synthetic data, not real vehicles",
        ha="center",
        fontsize=8,
        style="italic",
        color="#13202B",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)

    return [
        {"feature": FEATURE_NAMES[index], "mean_abs_shap": float(mean_abs[index])}
        for index in order
    ]


def train(
    version: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    version_dir: Path | str | None = None,
    seed: int = SEED,
    trials: int = N_TRIALS,
    train_fraction: float = TRAIN_FRACTION,
    log: bool = True,
) -> TrainingResult:
    """Fit the three models for ``version`` and write every residual artefact."""
    directory = prepare_version_dir(version) if version_dir is None else Path(version_dir)
    directory.mkdir(parents=True, exist_ok=True)
    vehicles_path = Path(data_dir) / "vehicles.parquet"
    vehicles = load_vehicles(data_dir)
    matrix, target, categories = seasoned_train(vehicles)

    rng = np.random.default_rng(seed)
    vehicle_ids = np.array(sorted(vehicles["vehicle_id"].astype(str).unique()))
    shuffled = rng.permutation(vehicle_ids)
    cut = int(round(len(shuffled) * train_fraction))
    train_ids = set(shuffled[:cut])
    is_train = vehicles["vehicle_id"].astype(str).isin(train_ids).to_numpy()
    train_index = np.flatnonzero(is_train)
    test_index = np.flatnonzero(~is_train)

    inner = np.random.default_rng(seed + 1)
    inner_order = inner.permutation(len(train_index))
    valid_size = int(round(len(train_index) * SEARCH_VALID_FRACTION))
    valid_index = train_index[inner_order[:valid_size]]
    search_index = train_index[inner_order[valid_size:]]

    params, rounds, trial_log = random_search(
        matrix, target, search_index, valid_index, trials=trials, seed=seed
    )

    train_data = _dataset(matrix.iloc[train_index], target[train_index])
    model_point = lgb.train(
        {**params, "objective": "regression"}, train_data, num_boost_round=rounds
    )
    model_q05 = lgb.train(_quantile_params(params, 0.05), train_data, num_boost_round=rounds)
    model_q95 = lgb.train(_quantile_params(params, 0.95), train_data, num_boost_round=rounds)

    test_matrix = matrix.iloc[test_index]
    test_target = target[test_index]
    test_metrics = evaluate(model_point, model_q05, model_q95, test_matrix, test_target)
    train_metrics = evaluate(
        model_point, model_q05, model_q95, matrix.iloc[train_index], target[train_index]
    )

    model_point.save_model(str(directory / "model_point.txt"))
    model_q05.save_model(str(directory / "model_q05.txt"))
    model_q95.save_model(str(directory / "model_q95.txt"))

    ranking = _shap_plot(model_point, test_matrix, directory / "shap_global.png")

    write_json(
        directory / "features.json",
        {
            "model_version": version,
            "created_at": utc_now(),
            "feature_names": list(FEATURE_NAMES),
            "categorical_features": list(CATEGORICAL_FEATURES),
            "categories": categories,
            "target": "true_soh - soh0 (SoH points), soh0 from revolt_core.prior",
            "seed": seed,
            "lightgbm_version": lgb.__version__,
        },
    )

    config = load_config()
    metrics: dict[str, object] = {
        "model_version": version,
        "created_at": utc_now(),
        "dataset": {
            "path": str(vehicles_path.name),
            "sha256": sha256_file(vehicles_path),
            "rows": int(len(vehicles)),
        },
        "config_hash": config.config_hash,
        "seed": seed,
        "split": {
            "strategy": "by vehicle_id",
            "train_fraction": train_fraction,
            "train_vehicles": int(len(train_ids)),
            "test_vehicles": int(len(vehicle_ids) - len(train_ids)),
            "search_validation_vehicles": int(len(valid_index)),
        },
        "search": {
            "trials": trials,
            "best_params": {key: value for key, value in params.items() if key not in BASE_PARAMS},
            "best_rounds": rounds,
            "log": trial_log,
        },
        "test": test_metrics,
        "train": train_metrics,
        "coverage_target": [0.85, 0.95],
        "shap_global": ranking,
    }
    write_json(directory / "metrics.json", metrics)

    if log:
        print(
            f"[residual] {version}: prior MAE {test_metrics['prior_mae']:.3f} -> "
            f"residual MAE {test_metrics['residual_mae']:.3f} SoH pts, "
            f"coverage {test_metrics['coverage']:.3f} on {len(test_index)} test vehicles"
        )

    return TrainingResult(
        metrics=metrics, test=dict(test_metrics), categories=categories, version=version
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m training.train_residual``."""
    from training.artifacts import model_version

    parser = argparse.ArgumentParser(description="Train the §7.3 residual models.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--version", default=None, help="model_version (default: derived)")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--trials", type=int, default=N_TRIALS)
    args = parser.parse_args(argv)

    version = args.version or model_version()
    result = train(version, data_dir=args.data, seed=args.seed, trials=args.trials)
    print(json.dumps(result.metrics["test"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
