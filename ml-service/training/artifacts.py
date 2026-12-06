"""Artefact naming and layout: ``ml-service/artifacts/<model_version>/``.

``model_version`` is ``rv-<YYYYMMDD>-<git short sha>`` (CLAUDE.md §7.3): the date makes a run
identifiable in a log, the sha says exactly which code produced it. ``artifacts/LATEST`` holds
just the version string, so the serving path loads "whatever was trained last" without guessing.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from training.features import DEFAULT_ARTIFACTS_DIR, REPO_ROOT

__all__ = [
    "ARTEFACT_FILES",
    "current_git_sha",
    "latest_version",
    "model_version",
    "prepare_version_dir",
    "sha256_file",
    "utc_now",
    "write_latest",
]

LATEST_NAME = "LATEST"

#: Every file a complete artefact directory must contain.
ARTEFACT_FILES: tuple[str, ...] = (
    "model_point.txt",
    "model_q05.txt",
    "model_q95.txt",
    "features.json",
    "cohort_ref.parquet",
    "k_fit.json",
    "metrics.json",
    "shap_global.png",
)


def current_git_sha(cwd: Path = REPO_ROOT) -> str:
    """The short HEAD sha, or ``"nogit"`` outside a checkout (a CI tarball, say)."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "nogit"
    return result.stdout.strip() or "nogit"


def model_version(now: datetime | None = None, sha: str | None = None) -> str:
    """``rv-<YYYYMMDD>-<short sha>`` for this training run."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d")
    return f"rv-{stamp}-{sha or current_git_sha()}"


def utc_now() -> str:
    """An ISO-8601 UTC timestamp for the artefact metadata."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def prepare_version_dir(
    version: str,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> Path:
    """Create (or reuse) the version directory and point ``LATEST`` at it."""
    directory = Path(artifacts_dir) / version
    directory.mkdir(parents=True, exist_ok=True)
    write_latest(version, artifacts_dir)
    return directory


def write_latest(version: str, artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR) -> Path:
    """Record ``version`` in ``artifacts/LATEST`` (the only mutable pointer in the tree)."""
    root = Path(artifacts_dir)
    root.mkdir(parents=True, exist_ok=True)
    latest = root / LATEST_NAME
    latest.write_text(version + "\n", encoding="utf-8")
    return latest


def latest_version(artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR) -> str:
    """Read ``LATEST``; raises :class:`FileNotFoundError` when nothing has been trained."""
    latest = Path(artifacts_dir) / LATEST_NAME
    if not latest.exists():
        raise FileNotFoundError(
            f"{latest} is missing — run `make train` to produce a model_version"
        )
    version = latest.read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError(f"{latest} is empty")
    return version


def sha256_file(path: Path) -> str:
    """SHA-256 of a file, for pinning the dataset an artefact was trained on."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: object) -> Path:
    """Write pretty JSON with a trailing newline (diff-friendly in review)."""
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
