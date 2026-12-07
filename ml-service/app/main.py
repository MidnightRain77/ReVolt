"""FastAPI application factory for the ReVolt ml-service (CLAUDE.md §4, §10, §13).

The service is **stateless compute**: config and model artefacts are loaded once per worker in
the lifespan, and every request is a pure function of its payload. Around that sit the
production concerns §13 asks for: structured JSON logs with a request id and latency, a body-size
cap, a per-request timeout and RFC 7807 errors.

    uvicorn app.main:app --host 127.0.0.1 --port 8001 --workers 2

``GET /docs`` is generated from the Pydantic schemas (see :mod:`app.schemas`).
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from revolt_core.config import load_config
from revolt_core.pipeline import load_artefacts
from revolt_core.residual import DEFAULT_ARTIFACTS_DIR, load_model

from app import __version__
from app.errors import problem_response, register_exception_handlers
from app.logging import LOGGER_NAME, request_id_var, setup_logging
from app.llm import build_llm_service
from app.routers import appraisal, copilot, health, mock, reference, sim, timeline
from app.service import ServiceContext
from app.settings import Settings

__all__ = ["create_app"]

TAGS_METADATA: list[dict[str, Any]] = [
    {
        "name": "appraisal",
        "description": "Estimate, offer, route, explain and the full appraisal pipeline (§7, §10).",
    },
    {
        "name": "copilot",
        "description": "Read-only copilot with deterministic tools, streamed as SSE (§15).",
    },
    {
        "name": "timeline",
        "description": "The §7.6 two-state Kalman filter used by the service lane.",
    },
    {
        "name": "reference",
        "description": "Cohort SoH reference tables the gateway caches (§7.7).",
    },
    {
        "name": "health",
        "description": "Liveness, readiness and build provenance.",
    },
    {
        "name": "MOCK — vAuto (synthetic, not a real valuation)",
        "description": "Mock Tekion adapters. Every response is labelled synthetic (§10).",
    },
]

DESCRIPTION = """\
Stateless battery-intelligence compute for ReVolt (CLAUDE.md §7, §10).

Given vehicle facts and evidence it returns:
- State of Health with σ and a 90% confidence interval,
- the ageing trajectory and the warranty-window probability,
- a risk-aware trade-in offer and the Evidence Bonus ladder,
- the disposition route (CPO / Retail / Wholesale / Second-Life),
- service-lane alerts.

Every number comes with its uncertainty, and the service keeps no state between requests.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application; tests pass their own :class:`Settings` for isolation."""
    service_settings = settings or Settings.from_env()
    logger = logging.getLogger(LOGGER_NAME)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        setup_logging(service_settings.log_level)
        application.state.logger = logger
        application.state.context = None
        application.state.startup_error = None
        # Built even when the model bundle fails to load: /v1/explain and /v1/copilot keep their
        # deterministic templates available, and health stays independent of the provider.
        application.state.llm = build_llm_service()

        artifacts_dir = (
            Path(service_settings.artifacts_dir)
            if service_settings.artifacts_dir
            else DEFAULT_ARTIFACTS_DIR
        )
        try:
            cfg = load_config(service_settings.config_path)
            artefacts = load_artefacts(
                version=service_settings.model_version,
                artifacts_dir=artifacts_dir,
                cfg=cfg,
            )
            model = load_model(version=artefacts.version, artifacts_dir=artefacts.directory.parent)
        except Exception as exc:  # noqa: BLE001 — a broken bundle must not kill liveness
            application.state.startup_error = str(exc)
            logger.exception("startup failed: config or model artefacts not loaded")
        else:
            application.state.context = ServiceContext(
                settings=service_settings, cfg=cfg, artefacts=artefacts, model=model
            )
            logger.info(
                "ml-service ready",
                extra={
                    "fields": {
                        "model_version": artefacts.version,
                        "config_hash": cfg.config_hash,
                        "git_sha": service_settings.git_sha,
                        "artifacts_dir": str(artefacts.directory),
                    }
                },
            )
        yield

    application = FastAPI(
        title="ReVolt ml-service",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        openapi_tags=TAGS_METADATA,
    )
    application.state.settings = service_settings
    application.state.logger = logger
    application.state.context = None
    application.state.startup_error = None
    application.state.llm = None
    register_exception_handlers(application)

    @application.middleware("http")
    async def request_context(request: Request, call_next):
        """Attach a request id, enforce the body cap and the timeout, and log one JSON line."""
        request_id = request.headers.get("x-request-id") or uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            content_length = request.headers.get("content-length")
            if (
                content_length is not None
                and content_length.isdigit()
                and int(content_length) > service_settings.max_body_bytes
            ):
                response: JSONResponse = problem_response(
                    request,
                    413,
                    "Payload too large",
                    f"request bodies are limited to {service_settings.max_body_bytes} bytes",
                    problem_type="about:blank#payload-too-large",
                )
            else:
                try:
                    response = await asyncio.wait_for(
                        call_next(request), timeout=service_settings.request_timeout_s
                    )
                except TimeoutError:
                    response = problem_response(
                        request,
                        504,
                        "Request timeout",
                        f"the request exceeded {service_settings.request_timeout_s:g} s",
                        problem_type="about:blank#timeout",
                    )
            status_code = response.status_code
            response.headers["x-request-id"] = request_id
            return response
        finally:
            logger.info(
                "http_request",
                extra={
                    "fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "status": status_code,
                        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                    }
                },
            )
            request_id_var.reset(token)

    application.include_router(health.router)
    application.include_router(appraisal.router)
    application.include_router(copilot.router)
    application.include_router(timeline.router)
    application.include_router(reference.router)
    application.include_router(sim.router)
    application.include_router(mock.router)
    return application


app = create_app()
