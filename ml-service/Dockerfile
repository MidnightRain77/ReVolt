# ReVolt ml-service image (CLAUDE.md §4, §13, §15).
#
# Multi-stage, python:3.11-slim, non-root, arm64-compatible (no platform pinning, no x86-only
# wheels). Both stages run on the same base, so the image builds natively on Apple Silicon.
#
# The build context is the REPOSITORY ROOT (see infra/docker-compose.yml), because the image
# ships config/revolt.yaml and ml-service/artifacts alongside the uv workspace lockfile.
#
#   docker build -f ml-service/Dockerfile -t revolt/ml-service:local .
#
# Serving: uvicorn with 2 workers; each worker loads the config and model once at startup.

# syntax=docker/dockerfile:1.7

FROM python:3.11-slim AS builder

ARG UV_VERSION=0.11.7
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

RUN pip install --no-cache-dir "uv==${UV_VERSION}"

WORKDIR /app

# Workspace manifests and the lockfile first, so dependency layers cache independently of code.
COPY pyproject.toml uv.lock ./
COPY ml-service/pyproject.toml ml-service/pyproject.toml
COPY simulator/pyproject.toml simulator/pyproject.toml
COPY eval/pyproject.toml eval/pyproject.toml

# The member is installed editable, so its sources must exist before `uv sync`.
COPY ml-service/revolt_core ml-service/revolt_core
COPY ml-service/app ml-service/app

RUN uv sync --frozen --no-dev --package revolt-ml-service

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    REVOLT_CONFIG=/app/config/revolt.yaml \
    ML_ARTIFACTS_DIR=/app/artifacts

WORKDIR /app

# libgomp1 is LightGBM's OpenMP runtime; python:3.11-slim does not ship it, and without it the
# model import fails with "libgomp.so.1: cannot open shared object file".
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1001 revolt \
    && useradd --system --uid 1001 --gid revolt --no-create-home revolt

COPY --from=builder --chown=root:root /app/.venv /app/.venv
# Editable install points at /app/ml-service, so the package sources ship with the image.
COPY --chown=root:root ml-service/revolt_core /app/ml-service/revolt_core
COPY --chown=root:root ml-service/app /app/ml-service/app
COPY --chown=root:root ml-service/artifacts /app/artifacts
COPY --chown=root:root config/revolt.yaml /app/config/revolt.yaml

ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}

USER revolt
EXPOSE 8001

# Liveness only: /ready is the gate that also proves the artefacts loaded.
HEALTHCHECK --interval=15s --timeout=4s --start-period=25s --retries=3 \
    CMD ["python", "-c", "import json,sys,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=3)); sys.exit(0 if d.get('status')=='ok' else 1)"]

# Our middleware already emits one structured JSON line per request, so uvicorn's access log
# would duplicate it.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "2", "--no-access-log"]
