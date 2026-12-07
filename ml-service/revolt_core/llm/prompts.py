"""Versioned prompt files (CLAUDE.md §15).

Prompts live in ``ml-service/prompts/*.md`` so they can be diffed and versioned like code. The
loader falls back to a short embedded prompt if the files are absent (for example in a wheel built
without them), and never fails a request.
"""

from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from pathlib import Path

__all__ = ["load_prompt", "prompt_version"]

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

_FALLBACKS: dict[str, str] = {
    "explain_appraiser": (
        "You explain a computed battery appraisal to a dealer appraiser. Use ONLY the JSON "
        "provided. Never invent numbers. Never change prices, routes or alerts. No personal "
        "attributes. If the data is missing, say \"I don't have that information\"."
    ),
    "explain_customer": (
        "You explain a computed trade-in offer to a car owner in plain language. Use ONLY the "
        "JSON provided. Never invent numbers. Never change prices, routes or alerts. No personal "
        "attributes. If the data is missing, say \"I don't have that information\"."
    ),
    "copilot_system": (
        "You are ReVolt's read-only copilot. Use ONLY the provided JSON and tool results. Never "
        "invent numbers. You must never change a price, route or alert; you may only explain "
        "them. No personal attributes. If the data is missing, say \"I don't have that "
        "information\"."
    ),
}


@lru_cache(maxsize=8)
def load_prompt(name: str) -> str:
    """Return the prompt text for ``name`` (no ``.md`` suffix), or the embedded fallback."""
    path = PROMPTS_DIR / f"{name}.md"
    try:
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        logger.debug("prompt %s not found at %s; using the embedded fallback", name, path)
    return _FALLBACKS.get(name, _FALLBACKS["explain_appraiser"])


@lru_cache(maxsize=1)
def prompt_version() -> str:
    """A short hash of every prompt file, so cached text is invalidated by a prompt edit."""
    digest = hashlib.sha256()
    for name in ("explain_appraiser", "explain_customer", "copilot_system"):
        digest.update(load_prompt(name).encode("utf-8"))
    return digest.hexdigest()[:12]
