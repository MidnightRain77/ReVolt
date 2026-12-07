"""LLM provider settings, read from the environment once (CLAUDE.md §15)."""

from __future__ import annotations

import os
from dataclasses import dataclass

__all__ = ["LLMSettings"]

PROVIDERS = ("none", "anthropic", "openai")

DEFAULT_ANTHROPIC_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-5")
DEFAULT_OPENAI_MODELS = ("gpt-4o-mini", "gpt-4o")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True, slots=True)
class LLMSettings:
    """Provider, models and guardrail-relevant limits.

    ``provider`` is normalised to one of ``none``/``anthropic``/``openai``; anything else is
    treated as ``none`` so a typo can never send data to an unintended service.
    """

    provider: str = "none"
    model_fast: str = ""
    model_smart: str = ""
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    timeout_s: float = 15.0
    max_tokens: int = 400
    max_tokens_smart: int = 800
    retries: int = 2
    backoff_s: float = 0.6
    redis_url: str | None = None
    cache_ttl_s: int = 86_400

    @classmethod
    def from_env(cls) -> "LLMSettings":
        """Read the documented environment variables, applying safe defaults."""
        provider = _env("LLM_PROVIDER", "none").lower()
        if provider not in PROVIDERS:
            provider = "none"

        if provider == "openai":
            fast = _env("OPENAI_MODEL_FAST") or DEFAULT_OPENAI_MODELS[0]
            smart = _env("OPENAI_MODEL_SMART") or DEFAULT_OPENAI_MODELS[1]
        else:
            fast = _env("LLM_MODEL_FAST") or DEFAULT_ANTHROPIC_MODELS[0]
            smart = _env("LLM_MODEL_SMART") or DEFAULT_ANTHROPIC_MODELS[1]

        return cls(
            provider=provider,
            model_fast=fast,
            model_smart=smart,
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
            openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
            timeout_s=_float("LLM_TIMEOUT_SECONDS", 15.0),
            max_tokens=_int("LLM_MAX_TOKENS", 400),
            max_tokens_smart=_int("LLM_MAX_TOKENS_SMART", 800),
            retries=max(0, _int("LLM_RETRIES", 2)),
            backoff_s=max(0.0, _float("LLM_BACKOFF_SECONDS", 0.6)),
            redis_url=os.environ.get("REDIS_URL") or None,
            cache_ttl_s=_int("LLM_CACHE_TTL_SECONDS", 86_400),
        )

    def api_key(self) -> str | None:
        return self.anthropic_api_key if self.provider == "anthropic" else self.openai_api_key

    def model(self, *, smart: bool = False) -> str:
        return self.model_smart if smart else self.model_fast
