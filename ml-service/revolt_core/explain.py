"""Deterministic plain-language explanations for an already-computed appraisal (§10, §15).

The product rule is "the LLM explains; it never decides" (CLAUDE.md §2.5): an explanation may
only rephrase numbers that are already in the appraisal JSON, and it must work with a
deterministic template when no API key is configured — ``LLM_PROVIDER=none`` is the default in
this phase. This module is that template.

It is pure and defensive: it reads whatever keys are present and never computes or invents a
price, score or route. A number that is not in the payload is simply left out of the sentence.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["explain_appraisal"]


def _get(payload: Mapping[str, Any], *names: str) -> Any:
    """First present, non-``None`` value among ``names`` (the payloads vary by caller)."""
    for name in names:
        if payload.get(name) is not None:
            return payload[name]
    return None


def _num(value: Any) -> float | None:
    """``value`` as a float when it is a real number, else ``None`` (bools are not numbers)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def explain_appraisal(payload: Mapping[str, Any]) -> str:
    """Render a deterministic explanation of one computed appraisal.

    Args:
        payload: Any JSON-shaped appraisal (the ``/v1/appraise`` response, a stored appraisal or
            a hand-built dict). Only keys that are present are described.

    Returns:
        A short paragraph of plain-language sentences. The final sentence states that the text
        is a template over the computed numbers and cannot change a decision.
    """
    parts: list[str] = []

    vin = _get(payload, "vin")
    if isinstance(vin, str) and vin:
        parts.append(f"Appraisal for VIN {vin}.")

    mean = _num(_get(payload, "soh_mean", "soh"))
    sigma = _num(_get(payload, "sigma"))
    ci_low = _num(_get(payload, "ci_low"))
    ci_high = _num(_get(payload, "ci_high"))
    if mean is not None and sigma is not None:
        sentence = (
            f"The battery is at {mean:.1f}% state of health with a standard deviation "
            f"of {sigma:.2f} points"
        )
        if ci_low is not None and ci_high is not None:
            sentence += f" (90% CI {ci_low:.1f}–{ci_high:.1f}%)"
        parts.append(sentence + ".")
    elif mean is not None:
        parts.append(f"The battery is at {mean:.1f}% state of health.")

    route = _get(payload, "route")
    if isinstance(route, str) and route:
        parts.append(f"Recommended disposition: {route}.")

    offer = _num(_get(payload, "offer_usd"))
    battery_adj = _num(_get(payload, "battery_adj_usd"))
    reserve = _num(_get(payload, "reserve_usd"))
    if offer is not None:
        sentence = f"The trade-in offer is ${offer:,.0f}"
        if battery_adj is not None:
            sentence += f", after a battery adjustment of ${battery_adj:+,.0f}"
        if reserve is not None:
            sentence += f" and a risk reserve of ${reserve:,.0f}"
        parts.append(sentence + ".")

    probability = _num(_get(payload, "p_below_floor"))
    if probability is not None:
        parts.append(
            f"Estimated probability of dropping below the warranty SoH floor: {probability:.0%}."
        )

    flags = _get(payload, "flags")
    if isinstance(flags, (list, tuple)) and flags:
        parts.append("Flags raised: " + ", ".join(str(flag) for flag in flags) + ".")

    if not parts:
        parts.append("No appraisal numbers were supplied, so there is nothing to explain.")

    parts.append(
        "This explanation is a deterministic template over the computed appraisal and cannot "
        "change any price, score or route."
    )
    return " ".join(parts)
