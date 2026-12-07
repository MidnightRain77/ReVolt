"""The provider-agnostic LLM interface (CLAUDE.md §15: one interface, three providers)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

__all__ = ["LLMClient", "LLMError", "NoneClient"]


class LLMError(RuntimeError):
    """A provider call failed after its retries; callers fall back to a template."""


@runtime_checkable
class LLMClient(Protocol):
    """A minimal chat client: one system prompt, one user message, text out.

    ``complete`` is used for explanations and the copilot's tool-planning turns; ``stream`` yields
    the text in chunks for Server-Sent Events. Providers that cannot stream may inherit
    :class:`BaseLLMClient`, whose default stream is the complete answer in one chunk.
    """

    name: str
    model: str

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str: ...

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]: ...

    def describe(self) -> dict[str, str]: ...


class BaseLLMClient:
    """Shared fallback streaming and description."""

    name: str = "base"
    model: str = ""

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        raise NotImplementedError

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        text = self.complete(system, user, smart=smart, max_tokens=max_tokens)
        if text:
            yield text

    def describe(self) -> dict[str, str]:
        return {"provider": self.name, "model": self.model}


class NoneClient(BaseLLMClient):
    """The deterministic provider (``LLM_PROVIDER=none``).

    It returns no text on purpose: the explainer then uses its templates, and the copilot uses its
    deterministic planner. That keeps the demo honest — nothing is fabricated when no model is
    configured.
    """

    name = "none"
    model = "template"

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        return ""

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        return iter(())
