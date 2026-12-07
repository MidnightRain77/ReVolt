"""The app's LLM service accessor (CLAUDE.md §15).

The service is built once per worker in the lifespan and stored on ``app.state``. Keeping it off
:class:`app.service.ServiceContext` means the compute path's context stays exactly what the
pipeline needs, and tests that construct that context are unaffected.
"""

from __future__ import annotations

import logging

from fastapi import HTTPException, Request
from revolt_core.llm import LLMService, LLMSettings

__all__ = ["build_llm_service", "get_llm"]

logger = logging.getLogger(__name__)


def build_llm_service() -> LLMService:
    """Construct the service; never raises, because the demo must start without a provider."""
    settings = LLMSettings.from_env()
    service = LLMService(settings)
    logger.info(
        "llm ready",
        extra={
            "fields": {
                "provider": service.client.name,
                "model": service.client.model,
                "prompt_version": service.prompt_version,
            }
        },
    )
    return service


def get_llm(request: Request) -> LLMService:
    """FastAPI dependency: the LLM service, or a 503 when startup has not built it."""
    service = getattr(request.app.state, "llm", None)
    if service is None:
        raise HTTPException(status_code=503, detail="LLM features are not ready")
    return service
