"""LLM features that explain, never decide (CLAUDE.md §2 rule 5, §15).

The package is deliberately small and dependency-light: the provider SDKs are imported lazily, so
``LLM_PROVIDER=none`` (the default) runs with nothing installed, and a missing SDK or API key
degrades to deterministic templates instead of breaking the demo.

Nothing in here can change a price, a score, a route or an alert: the explainer only receives
already-computed JSON, and every model answer passes :mod:`revolt_core.llm.guardrail` before it is
shown.
"""

from __future__ import annotations

from revolt_core.llm.cache import TextCache
from revolt_core.llm.config import LLMSettings
from revolt_core.llm.factory import build_client
from revolt_core.llm.guardrail import GuardrailResult, check_text
from revolt_core.llm.protocol import LLMClient, LLMError, NoneClient
from revolt_core.llm.service import LLMService

__all__ = [
    "GuardrailResult",
    "LLMClient",
    "LLMError",
    "LLMService",
    "LLMSettings",
    "NoneClient",
    "TextCache",
    "build_client",
    "check_text",
]
