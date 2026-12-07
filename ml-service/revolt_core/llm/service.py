"""The service the API calls: caching, guardrail, templates and the copilot (CLAUDE.md §15)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from revolt_core.llm.cache import TextCache, cache_key
from revolt_core.llm.config import LLMSettings
from revolt_core.llm.copilot import Copilot, CopilotEvent
from revolt_core.llm.factory import build_client
from revolt_core.llm.guardrail import check_text
from revolt_core.llm.prompts import load_prompt, prompt_version
from revolt_core.llm.protocol import LLMClient, LLMError
from revolt_core.llm.templates import appraiser_template, customer_template
from revolt_core.llm.tools import CopilotTools

__all__ = ["ExplanationResult", "LLMService"]

logger = logging.getLogger(__name__)

AUDIENCES = ("appraiser", "customer")


@dataclass(frozen=True, slots=True)
class ExplanationResult:
    """An explanation plus everything the audit trail records about it."""

    text: str
    provider: str
    model: str
    audience: str
    guardrail_triggered: bool
    cached: bool
    prompt_version: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "provider": self.provider,
            "model": self.model,
            "audience": self.audience,
            "guardrail_triggered": self.guardrail_triggered,
            "cached": self.cached,
            "prompt_version": self.prompt_version,
        }


class LLMService:
    """Explain a computed appraisal, and run the read-only copilot."""

    def __init__(
        self,
        settings: LLMSettings | None = None,
        *,
        client: LLMClient | None = None,
        cache: TextCache | None = None,
    ) -> None:
        self.settings = settings or LLMSettings.from_env()
        self.client = client or build_client(self.settings)
        self.cache = cache or TextCache(self.settings.redis_url, self.settings.cache_ttl_s)
        self._prompt_version = prompt_version()

    @property
    def prompt_version(self) -> str:
        return self._prompt_version

    def describe(self) -> dict[str, str]:
        return {
            "provider": self.client.name,
            "model": self.client.model,
            "prompt_version": self._prompt_version,
            "guardrail": "numeric",
        }

    def explain(
        self, appraisal: Mapping[str, Any], audience: str = "appraiser"
    ) -> ExplanationResult:
        """Explain one computed appraisal; never raises for provider/cache problems."""
        audience = audience if audience in AUDIENCES else "appraiser"
        template = (
            appraiser_template(appraisal)
            if audience == "appraiser"
            else customer_template(appraisal)
        )
        if self.client.name == "none":
            return ExplanationResult(
                text=template,
                provider="template",
                model="template",
                audience=audience,
                guardrail_triggered=False,
                cached=False,
                prompt_version=self._prompt_version,
            )

        key = cache_key(
            "explain",
            audience,
            self._prompt_version,
            self.client.name,
            self.client.model,
            appraisal,
        )
        cached = self.cache.get(key)
        if cached:
            try:
                stored = json.loads(cached)
                return ExplanationResult(
                    text=str(stored["text"]),
                    provider=str(stored.get("provider") or self.client.name),
                    model=self.client.model,
                    audience=audience,
                    guardrail_triggered=bool(stored.get("guardrail_triggered")),
                    cached=True,
                    prompt_version=self._prompt_version,
                )
            except (ValueError, KeyError):
                pass

        system = load_prompt(f"explain_{audience}")
        user = json.dumps({"appraisal": appraisal}, sort_keys=True, default=str)
        try:
            text = self.client.complete(system, user).strip()
        except LLMError as exc:
            logger.warning("explanation provider failed (%s); using the template", exc)
            return ExplanationResult(
                text=template,
                provider="template-fallback",
                model=self.client.model,
                audience=audience,
                guardrail_triggered=False,
                cached=False,
                prompt_version=self._prompt_version,
            )

        if not text:
            return ExplanationResult(
                text=template,
                provider="template-fallback",
                model=self.client.model,
                audience=audience,
                guardrail_triggered=False,
                cached=False,
                prompt_version=self._prompt_version,
            )

        verdict = check_text(text, appraisal)
        if not verdict.ok:
            logger.warning(
                "explain guardrail_triggered=true audience=%s offenders=%s",
                audience,
                ",".join(verdict.offenders[:5]),
            )
            return ExplanationResult(
                text=template,
                provider="template-guardrail",
                model=self.client.model,
                audience=audience,
                guardrail_triggered=True,
                cached=False,
                prompt_version=self._prompt_version,
            )

        self.cache.set(
            key,
            json.dumps(
                {
                    "text": text,
                    "provider": self.client.name,
                    "guardrail_triggered": False,
                }
            ),
        )
        return ExplanationResult(
            text=text,
            provider=self.client.name,
            model=self.client.model,
            audience=audience,
            guardrail_triggered=False,
            cached=False,
            prompt_version=self._prompt_version,
        )

    def copilot(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        vin: str,
        appraisal: Mapping[str, Any] | None,
        timeline: Mapping[str, Any] | None,
        what_if: Any = None,
    ) -> Iterator[CopilotEvent]:
        """Stream the copilot's events for one conversation."""
        tools = CopilotTools(
            vin=vin, appraisal=appraisal, timeline=timeline, what_if=what_if
        )
        return Copilot(self.client).run(messages, tools)
