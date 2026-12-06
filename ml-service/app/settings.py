"""Runtime settings for the ml-service, read once from the environment.

Every value has a safe local default, so ``uvicorn app.main:app`` runs in a checkout without
any environment at all; the Docker image and compose file set the two paths explicitly.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

__all__ = ["Settings"]

REPO_ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def _git_sha() -> str:
    """Short commit hash of the checkout, or ``'unknown'`` outside a git tree (e.g. an image)."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    sha = result.stdout.strip()
    return sha if result.returncode == 0 and sha else "unknown"


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable service settings (env → :meth:`from_env`)."""

    config_path: str | None = None
    model_version: str | None = None
    artifacts_dir: str | None = None
    max_body_bytes: int = 1_000_000
    request_timeout_s: float = 5.0
    log_level: str = "INFO"
    git_sha: str = "unknown"

    @classmethod
    def from_env(cls) -> Settings:
        """Read the service's environment variables, applying the documented defaults."""
        return cls(
            config_path=os.environ.get("REVOLT_CONFIG") or None,
            model_version=os.environ.get("ML_MODEL_VERSION") or None,
            artifacts_dir=os.environ.get("ML_ARTIFACTS_DIR") or None,
            max_body_bytes=int(os.environ.get("ML_MAX_BODY_BYTES", "1000000")),
            request_timeout_s=float(os.environ.get("ML_REQUEST_TIMEOUT_SECONDS", "5.0")),
            log_level=os.environ.get("ML_LOG_LEVEL", "INFO").upper(),
            git_sha=os.environ.get("GIT_SHA") or _git_sha(),
        )
