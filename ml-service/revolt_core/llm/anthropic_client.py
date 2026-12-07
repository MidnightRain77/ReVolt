"""Anthropic provider (official ``anthropic`` SDK), imported lazily (CLAUDE.md §15)."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator

from revolt_core.llm.config import LLMSettings
from revolt_core.llm.protocol import BaseLLMClient, LLMError

__all__ = ["AnthropicClient"]

logger = logging.getLogger(__name__)


class AnthropicClient(BaseLLMClient):
    """Anthropic messages API with bounded retries and a 15 s timeout."""

    name = "anthropic"

    def __init__(self, settings: LLMSettings) -> None:
        import anthropic  # imported here so LLM_PROVIDER=none needs no SDK

        self._settings = settings
        self.model = settings.model_fast
        self._smart_model = settings.model_smart
        self._client = anthropic.Anthropic(
            api_key=settings.api_key(),
            timeout=settings.timeout_s,
            max_retries=0,
        )

    def _model(self, smart: bool) -> str:
        return self._smart_model if smart else self.model

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        def call() -> str:
            response = self._client.messages.create(
                model=self._model(smart),
                system=system,
                messages=[{"role": "user", "content": user}],
                max_tokens=max_tokens or self._settings.max_tokens,
            )
            return "".join(
                block.text for block in response.content if getattr(block, "type", "") == "text"
            ).strip()

        return self._retry(call)

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        """Stream text deltas; a mid-stream failure surfaces as :class:`LLMError`."""

        def open_stream():
            return self._client.messages.stream(
                model=self._model(smart),
                system=system,
                messages=[{"role": "user", "content": user}],
                max_tokens=max_tokens or self._settings.max_tokens,
            )

        try:
            with open_stream() as stream:
                for text in stream.text_stream:
                    if text:
                        yield text
        except Exception as exc:  # noqa: BLE001 — provider errors are normalised
            raise LLMError(f"anthropic stream failed: {exc}") from exc

    def _retry(self, call):
        attempt = 0
        while True:
            try:
                return call()
            except Exception as exc:  # noqa: BLE001 — normalise SDK errors
                attempt += 1
                if attempt > self._settings.retries:
                    raise LLMError(f"anthropic call failed: {exc}") from exc
                time.sleep(self._settings.backoff_s * (2 ** (attempt - 1)))
                logger.warning("anthropic retry %s/%s: %s", attempt, self._settings.retries, exc)
