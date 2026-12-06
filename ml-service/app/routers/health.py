"""Liveness, readiness and build provenance (CLAUDE.md §10, §13).

``/health`` answers even when startup failed, so an orchestrator can tell "process alive" from
"artefacts loaded"; ``/ready`` is the one that gates traffic, because a worker without the model
bundle cannot appraise anything.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app import __version__
from app.schemas import HealthResponse, ReadyResponse, VersionResponse

__all__ = ["router"]

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness probe",
    description="Returns 200 as soon as the process serves HTTP; it does not check artefacts.",
)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="ml-service", version=__version__)


@router.get(
    "/ready",
    response_model=ReadyResponse,
    summary="Readiness probe",
    description="200 only when the config and the model artefacts loaded at startup.",
    responses={503: {"description": "Config or artefacts are not loaded."}},
)
def ready(request: Request) -> ReadyResponse:
    context = getattr(request.app.state, "context", None)
    if context is None:
        reason = getattr(request.app.state, "startup_error", None) or "startup is not complete"
        raise HTTPException(status_code=503, detail=f"service not ready: {reason}")
    return ReadyResponse(
        status="ready",
        model_version=context.artefacts.version,
        config_hash=context.cfg.config_hash,
    )


@router.get(
    "/version",
    response_model=VersionResponse,
    summary="Build, model and config provenance",
    description="The model version and config hash every appraisal records for audit (§13).",
)
def version(request: Request) -> VersionResponse:
    context = getattr(request.app.state, "context", None)
    if context is None:
        raise HTTPException(status_code=503, detail="service not ready")
    return VersionResponse(
        service="ml-service",
        version=__version__,
        model_version=context.artefacts.version,
        config_hash=context.cfg.config_hash,
        git_sha=context.settings.git_sha,
    )
