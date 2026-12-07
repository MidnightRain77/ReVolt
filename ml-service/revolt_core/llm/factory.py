"""Provider construction with safe degradation (CLAUDE.md §15)."""

from __future__ import annotations

import logging

from revolt_core.llm.config import LLMSettings
from revolt_core.llm.protocol import LLMClient, NoneClient

__all__ = ["build_client"]

logger = logging.getLogger(__name__)


def build_client(settings: LLMSettings) -> LLMClient:
    """Return the configured provider, or :class:`NoneClient` when it cannot be used.

    A missing SDK or API key is a configuration state, not a crash: the demo must keep working
    with templates (task: "the demo never breaks").
    """
    if settings.provider == "none":
        return NoneClient()

    if not settings.api_key():
        logger.warning(
            "LLM_PROVIDER=%s but no API key is set; falling back to deterministic templates",
            settings.provider,
        )
        return NoneClient()

    try:
        if settings.provider == "anthropic":
            from revolt_core.llm.anthropic_client import AnthropicClient

            return AnthropicClient(settings)
        if settings.provider == "openai":
            from revolt_core.llm.openai_client import OpenAIClient

            return OpenAIClient(settings)
    except Exception as exc:  # noqa: BLE001 — SDK missing or client construction failed
        logger.warning(
            "Could not initialise the %s LLM client (%s); using templates",
            settings.provider,
            exc,
        )

    return NoneClient()
