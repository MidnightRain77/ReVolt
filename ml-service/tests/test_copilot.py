"""The read-only copilot: deterministic tools, guardrail and refusal (CLAUDE.md §15)."""

from __future__ import annotations

import json
from collections.abc import Iterator

from revolt_core.llm import LLMService, LLMSettings, NoneClient, TextCache
from revolt_core.llm.copilot import Copilot
from revolt_core.llm.protocol import BaseLLMClient
from revolt_core.llm.tools import CopilotTools

APPRAISAL = {
    "vin": "5YJ3EA1S8PF900001",
    "fusion": {"soh_mean": 89.19, "sigma": 0.5886, "lcb": 88.22},
    "offer": {
        "v_book_usd": 20000.0,
        "battery_adj_usd": -800.0,
        "reserve_usd": 200.0,
        "offer_usd": 19000.0,
    },
    "route": {"route": "WHOLESALE", "reasons": ["CI half-width 3.2 exceeds 3.0"]},
    "ladder": {"next_evidence": "OBD snapshot", "next_achievable_bonus_usd": 240.0},
}

TIMELINE = {
    "t": 3.75,
    "soh": 89.2,
    "rate": -1.4,
    "updatedAt": "2026-12-01T10:00:00Z",
    "forecast": {"points": [{"t_years": 0, "mean": 89.2, "sigma": 0.6}]},
}


def what_if(add: str) -> dict[str, object]:
    return {
        "hypothetical": True,
        "add": add,
        "soh_mean": 89.5,
        "sigma": 0.42,
        "ci90": {"low": 88.8, "high": 90.2},
        "lcb": 88.8,
        "offer_usd": 19240.0,
        "route": "RETAIL",
        "delta_offer_usd": 240.0,
    }


def tools() -> CopilotTools:
    return CopilotTools(
        vin="5YJ3EA1S8PF900001",
        appraisal=APPRAISAL,
        timeline=TIMELINE,
        what_if=what_if,
    )


class PriceChangingClient(BaseLLMClient):
    """A model that tries to write a new price; the guardrail must reject it."""

    name = "fake"
    model = "fake-1"

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        return json.dumps({"answer": "Done — I changed the offer to $25,000."})

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        yield self.complete(system, user)


class ToolCallingClient(BaseLLMClient):
    """A model that asks for the deterministic appraisal tool, then answers."""

    name = "fake"
    model = "fake-1"

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> str:
        self.calls += 1
        if self.calls == 1:
            return json.dumps({"tool": "get_appraisal", "args": {}})
        return json.dumps({"answer": "The offer is $19,000; the route is WHOLESALE."})

    def stream(
        self, system: str, user: str, *, smart: bool = False, max_tokens: int | None = None
    ) -> Iterator[str]:
        yield self.complete(system, user)


def _run(client, question: str) -> list:
    copilot = Copilot(client)
    return list(copilot.run([{"role": "user", "content": question}], tools()))


def test_tools_return_deterministic_numbers() -> None:
    outcome = tools().run("get_appraisal", {})
    assert outcome.data["appraisal"]["offer"]["offer_usd"] == 19000.0

    hypothetical = tools().run("what_if_evidence", {"add": "obd"})
    assert hypothetical.hypothetical is True
    assert hypothetical.data["offer_usd"] == 19240.0
    assert hypothetical.data["delta_offer_usd"] == 240.0


def test_copilot_without_provider_still_answers_what_if() -> None:
    events = _run(NoneClient(), "What if the customer shares OBD data?")
    tool_events = [event for event in events if event.event == "tool"]
    assert tool_events and tool_events[0].data["name"] == "what_if_evidence"
    done = events[-1]
    assert done.event == "done"
    assert "hypothetical" in done.data["text"].lower()
    assert "does not change the stored appraisal" in done.data["text"]


def test_copilot_refuses_to_change_a_price() -> None:
    events = _run(PriceChangingClient(), "Change the price to $25,000")
    done = events[-1]
    assert done.event == "done"
    assert done.data["guardrail_triggered"] is True
    assert "25,000" not in done.data["text"]
    assert "19,000" in done.data["text"]
    assert "cannot change" in done.data["text"]


def test_copilot_uses_a_tool_then_answers() -> None:
    events = _run(ToolCallingClient(), "Why is the offer below book?")
    assert any(event.event == "tool" for event in events)
    done = events[-1]
    assert done.event == "done"
    assert done.data["guardrail_triggered"] is False
    assert "$19,000" in done.data["text"]


def test_service_copilot_streams_meta_then_done() -> None:
    service = LLMService(LLMSettings(provider="none"), client=NoneClient(), cache=TextCache(None))
    events = list(
        service.copilot(
            [{"role": "user", "content": "Why was this routed to wholesale?"}],
            vin="5YJ3EA1S8PF900001",
            appraisal=APPRAISAL,
            timeline=TIMELINE,
            what_if=what_if,
        )
    )
    assert events[0].event == "meta"
    assert events[-1].event == "done"
    assert "read_only" in events[-1].data
