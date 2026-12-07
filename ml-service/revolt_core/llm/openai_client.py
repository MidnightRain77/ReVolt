"""OpenAI provider (official ``openai`` SDK), imported lazily (CLAUDE.md §15)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator

from revolt_core.llm.config import LLMSettings
from revolt_core.llm.protocol import BaseLLMClient, LLMError

__all__ = ["OpenAIClient"]

logger = logging.getLogger(__name__)


class OpenAIClient(BaseLLMClient):
    """OpenAI chat completions with bounded retries and a 15 s timeout."""

    name = "openai"

    def __init__(self, settings: LLMSettings) -> None:
        import openai  # imported here so LLM_PROVIDER=none needs no SDK

        self._settings = settings
        self.model = settings.model_fast
        self._smart_model = settings.model_smart
        self._client = openai.OpenAI(
            api_key=settings.api_key(),
            timeout=settings.timeout_s,
            max_retries=0,
        )

    def _model(self, smart: bool) -> str:
        return self._smart_model if smart else self.model

    def _messages(self, system: str, user: str) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        def call() -> str:
            response = self._client.chat.completions.create(
                model=self._model(smart),
                messages=self._messages(system, user),
                max_tokens=max_tokens or self._settings.max_tokens,
            )
            return (response.choices[0].message.content or "").strip()

        return self._retry(call)

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        try:
            stream = self._client.chat.completions.create(
                model=self._model(smart),
                messages=self._messages(system, user),
                max_tokens=max_tokens or self._settings.max_tokens,
                stream=True,
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                text = getattr(delta, "content", None)
                if text:
                    yield text
        except Exception as exc:  # noqa: BLE001 — provider errors are normalised
            raise LLMError(f"openai stream failed: {exc}") from exc

    def _retry(self, call):
        attempt = 0
        while True:
            try:
                return call()
            except Exception as exc:  # noqa: BLE001 — normalise SDK errors
                attempt += 1
                if attempt > self._settings.retries:
                    raise LLMError(f"openai call failed: {exc}") from exc
                time.sleep(self._settings.backoff_s * (2 ** (attempt - 1)))
                logger.warning("openai retry %s/%s: %s", attempt, self._settings.retries, exc)
