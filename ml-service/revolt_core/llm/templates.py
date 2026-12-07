"""Deterministic explanations (CLAUDE.md §2 rule 5, §15).

These are the fallback whenever no model is configured, the SDK is missing, the provider errors,
or the numeric guardrail rejects an answer. They produce a useful explanation on their own, using
only numbers already present in the appraisal JSON.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from revolt_core.explain import explain_appraisal

__all__ = [
    "appraiser_template",
    "copilot_answer",
    "customer_template",
    "formula_text",
    "not_available",
]

NOT_AVAILABLE = "I don't have that information in this appraisal."

FORMULA_TEXTS: dict[str, str] = {
    "offer": (
        "The offer starts from the book value, adds k times the lower confidence bound minus the "
        "cohort reference, and subtracts a risk reserve. k is the fitted dollars-per-SoH-point "
        "coefficient from the model bundle."
    ),
    "reserve": (
        "The reserve is the probability that the pack falls below the warranty floor by the "
        "reserve horizon, multiplied by the replacement cost and discounted by warranty coverage."
    ),
    "fusion": (
        "Sources are combined by inverse-variance weighting, so a tighter measurement carries "
        "more weight; a conflict between tiers keeps the highest-trust source instead of averaging."
    ),
    "router": (
        "The router checks rules in order: a cell imbalance or a lower bound under the warranty "
        "floor sends the car to second life; a high lower bound with no recall and a tight "
        "interval qualifies for CPO; a wide interval or a weak future lower bound goes wholesale; "
        "otherwise the car is retailed."
    ),
    "timeline": (
        "A two-state Kalman filter tracks State of Health and its ageing rate; service-lane "
        "readings update it, and the forecast propagates the covariance forward."
    ),
    "capacity": (
        "Charging capacity is measured per session from grid energy and the state-of-charge gain, "
        "then aggregated with a median after a robust outlier cut."
    ),
    "prior": (
        "The physics prior reduces State of Health linearly with age, faster for heavy DC fast "
        "charging and hot climates. The ML residual corrects it from the vehicle's features."
    ),
}


def not_available() -> str:
    return NOT_AVAILABLE


def _block(payload: Mapping[str, Any], *names: str) -> Mapping[str, Any]:
    for name in names:
        value = payload.get(name)
        if isinstance(value, Mapping):
            return value
    return {}


def _first(mapping: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if mapping.get(name) is not None:
            return mapping[name]
    return None


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _soh(payload: Mapping[str, Any]) -> tuple[float | None, float | None, float | None, float | None]:
    fusion = _block(payload, "fusion")
    mean = _num(_first(fusion, "soh_mean") or _first(payload, "soh_mean", "soh"))
    sigma = _num(_first(fusion, "sigma") or _first(payload, "sigma"))
    ci = _block(fusion, "ci90") or _block(payload, "ci90")
    low = _num(_first(ci, "low") or _first(payload, "ci_low"))
    high = _num(_first(ci, "high") or _first(payload, "ci_high"))
    return mean, sigma, low, high


def _offer(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    return _block(payload, "offer")


def _flatten(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Add the flat keys the established explainer reads to a nested ml response."""
    flat: dict[str, Any] = dict(payload)
    fusion = _block(payload, "fusion")
    ci = _block(fusion, "ci90")
    offer = _block(payload, "offer")
    route = payload.get("route")
    for source, key in (
        (fusion, "soh_mean"),
        (fusion, "sigma"),
        (ci, "low"),
        (ci, "high"),
        (offer, "offer_usd"),
        (offer, "battery_adj_usd"),
        (offer, "reserve_usd"),
        (offer, "p_below_floor"),
    ):
        if source.get(key) is not None:
            flat.setdefault(key, source[key])
    if isinstance(route, Mapping) and route.get("route") is not None:
        flat.setdefault("route", route["route"])
    if flat.get("soh_mean") is not None:
        flat.setdefault("soh", flat["soh_mean"])
    return flat


def appraiser_template(payload: Mapping[str, Any]) -> str:
    """The appraiser explanation: the established deterministic template."""
    return explain_appraisal(_flatten(payload))


def customer_template(payload: Mapping[str, Any]) -> str:
    """A warm, jargon-free explanation for the car owner."""
    parts: list[str] = []
    mean, sigma, low, high = _soh(payload)
    if mean is not None:
        sentence = f"Your battery is at {mean:.1f}% of its original usable capacity"
        if low is not None and high is not None:
            sentence += f", and it is very likely between {low:.1f}% and {high:.1f}%"
        parts.append(sentence + ".")

    offer = _offer(payload)
    offer_usd = _num(_first(offer, "offer_usd") or _first(payload, "offer_usd"))
    book = _num(_first(offer, "v_book_usd") or _first(payload, "v_book_usd"))
    adjustment = _num(_first(offer, "battery_adj_usd") or _first(payload, "battery_adj_usd"))
    reserve = _num(_first(offer, "reserve_usd") or _first(payload, "reserve_usd"))
    if offer_usd is not None:
        sentence = f"Your offer is ${offer_usd:,.0f}"
        if book is not None and adjustment is not None:
            direction = "adds" if adjustment >= 0 else "subtracts"
            sentence += (
                f": the dealer's book value is ${book:,.0f}, the battery condition {direction} "
                f"${abs(adjustment):,.0f}"
            )
            if reserve:
                sentence += f", and ${reserve:,.0f} is set aside for warranty risk"
        parts.append(sentence + ".")

    route = payload.get("route")
    if isinstance(route, Mapping):
        route = route.get("route")
    route_story = {
        "CPO": "It qualifies for the dealer's certified pre-owned programme.",
        "RETAIL": "It is a good fit for the retail lot.",
        "WHOLESALE": "It is a better fit for a wholesale buyer than for the retail lot.",
        "SECOND_LIFE": "Its pack is a better fit for a second life than for resale.",
    }.get(str(route), "")
    if route_story:
        parts.append(route_story)

    ladder = _block(payload, "ladder")
    bonus = _num(_first(ladder, "next_achievable_bonus_usd"))
    if bonus is not None and bonus > 0:
        parts.append(
            f"Sharing the next piece of evidence could unlock up to ${bonus:,.0f} more."
        )

    parts.append("These figures come from the dealership's battery model and are not a promise.")
    return " ".join(parts)


def formula_text(name: str) -> str:
    return FORMULA_TEXTS.get(name, "")


def copilot_answer(
    question: str,
    outcomes: Sequence[Mapping[str, Any]],
    appraisal: Mapping[str, Any] | None,
) -> str:
    """A deterministic answer built from read-only tool results.

    Used with ``LLM_PROVIDER=none`` and whenever the guardrail rejects a model answer, so the
    copilot still answers the suggested questions without a provider.
    """
    payload = appraisal or {}
    data: dict[str, Any] = {}
    for outcome in outcomes:
        result = outcome.get("data")
        if isinstance(result, Mapping):
            data.update(result)

    hypothetical = any(bool(outcome.get("hypothetical")) for outcome in outcomes)
    text = question.lower()
    asks_about_money = any(
        word in text for word in ("offer", "price", "book", "worth", "dollar", "pay")
    )
    parts: list[str] = []

    if hypothetical and data.get("soh_mean") is not None:
        parts.append(
            f"Hypothetically, with {data.get('add', 'more')} evidence the estimate would be "
            f"{float(data['soh_mean']):.1f}% ± {float(data.get('sigma') or 0):.2f} points "
            f"and the offer ${float(data.get('offer_usd') or 0):,.0f}, a change of "
            f"${float(data.get('delta_offer_usd') or 0):+,.0f}."
        )
        parts.append("This is hypothetical and does not change the stored appraisal.")

    offer = _offer(payload)
    if not parts and asks_about_money and offer:
        parts.append(
            f"The offer is ${float(offer.get('offer_usd') or 0):,.0f}: book "
            f"${float(offer.get('v_book_usd') or 0):,.0f}, battery adjustment "
            f"${float(offer.get('battery_adj_usd') or 0):+,.0f}, reserve "
            f"${float(offer.get('reserve_usd') or 0):,.0f}."
        )

    route_data = _block(payload, "route")
    route = route_data.get("route") if route_data else payload.get("route")
    if not parts and route is not None:
        reasons = route_data.get("reasons") if isinstance(route_data, Mapping) else None
        sentence = f"The disposition is {route}"
        if isinstance(reasons, list) and reasons:
            sentence += ", because " + "; ".join(str(reason).rstrip(".") for reason in reasons[:3])
        parts.append(sentence + ".")

    if not parts and offer:
        parts.append(
            f"The offer is ${float(offer.get('offer_usd') or 0):,.0f}: book "
            f"${float(offer.get('v_book_usd') or 0):,.0f}, battery adjustment "
            f"${float(offer.get('battery_adj_usd') or 0):+,.0f}, reserve "
            f"${float(offer.get('reserve_usd') or 0):,.0f}."
        )

    mean, sigma, _, _ = _soh(payload)
    if mean is not None and not parts:
        parts.append(f"The battery estimate is {mean:.1f}% ± {sigma or 0:.2f} SoH points.")

    timeline = data.get("state")
    if isinstance(timeline, Mapping) and timeline.get("soh") is not None:
        parts.append(
            f"The stored timeline is at {float(timeline['soh']):.1f}% SoH with an ageing rate of "
            f"{float(timeline.get('rate') or 0):+.2f} points per year."
        )

    if not parts:
        return NOT_AVAILABLE

    parts.append(
        "I can only explain the stored appraisal; I cannot change a price, route or alert."
    )
    return " ".join(parts)
