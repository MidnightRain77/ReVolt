"""The LLM guardrail and the template fallback (CLAUDE.md §2 rule 5, §15)."""

from __future__ import annotations

from collections.abc import Iterator

from revolt_core.llm import LLMSettings, LLMService, NoneClient, TextCache, check_text
from revolt_core.llm.protocol import BaseLLMClient

PAYLOAD = {
    "vin": "5YJ3EA1S8PF900001",
    "as_of": "2026-12-01",
    "fusion": {
        "soh_mean": 89.19,
        "sigma": 0.5886,
        "lcb": 88.22,
        "ci90": {"low": 88.22, "high": 90.16},
    },
    "offer": {
        "v_book_usd": 20000.0,
        "battery_adj_usd": -800.0,
        "reserve_usd": 200.0,
        "offer_usd": 19000.0,
        "lcb": 88.22,
        "soh_ref": 90.0,
    },
    "route": {"route": "CPO", "reasons": ["LCB 88.2% is above the CPO minimum"]},
    "flags": ["LOW_EVIDENCE"],
}


class FakeClient(BaseLLMClient):
    """A model stub: returns exactly what the test wants the model to have said."""

    name = "fake"
    model = "fake-1"

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        self.calls += 1
        return self.answer

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        yield self.answer


def test_guardrail_accepts_numbers_at_displayed_precision() -> None:
    result = check_text(
        "The battery is at 89.2% (about 88.2% to 90.2%) and the offer is $19,000.",
        PAYLOAD,
    )
    assert result.ok, result.offenders


def test_guardrail_rejects_an_invented_number() -> None:
    result = check_text("I changed the offer to $25,000.", PAYLOAD)
    assert not result.ok
    assert "$25,000" in result.offenders


def test_guardrail_allows_years_from_the_input() -> None:
    assert check_text("This appraisal is dated 2026-12-01.", PAYLOAD).ok


def test_guardrail_ignores_vin_fragments() -> None:
    assert check_text("VIN 5YJ3EA1S8PF900001.", PAYLOAD).ok


def test_template_fallback_with_provider_none() -> None:
    service = LLMService(LLMSettings(provider="none"), client=NoneClient(), cache=TextCache(None))
    result = service.explain(PAYLOAD, "customer")
    assert result.provider == "template"
    assert result.guardrail_triggered is False
    assert "89.2%" in result.text
    assert "19,000" in result.text


def test_guardrail_replaces_a_model_answer_that_invents_a_price() -> None:
    client = FakeClient("Great news: the offer is now $25,000 and the battery is at 99.9%.")
    service = LLMService(LLMSettings(provider="fake"), client=client, cache=TextCache(None))
    result = service.explain(PAYLOAD, "appraiser")
    assert result.guardrail_triggered is True
    assert result.provider == "template-guardrail"
    assert "$25,000" not in result.text
    assert "19,000" in result.text


def test_identical_explanations_are_cached() -> None:
    client = FakeClient("The battery is at 89.2% and the offer is $19,000.")
    service = LLMService(LLMSettings(provider="fake"), client=client, cache=TextCache(None))
    first = service.explain(PAYLOAD, "appraiser")
    second = service.explain(PAYLOAD, "appraiser")
    assert first.guardrail_triggered is False
    assert second.cached is True
    assert client.calls == 1
    assert second.text == first.text


def test_cache_key_changes_with_audience() -> None:
    client = FakeClient("The battery is at 89.2% and the offer is $19,000.")
    service = LLMService(LLMSettings(provider="fake"), client=client, cache=TextCache(None))
    service.explain(PAYLOAD, "appraiser")
    service.explain(PAYLOAD, "customer")
    assert client.calls == 2
