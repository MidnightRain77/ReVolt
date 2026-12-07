"""The streaming copilot loop (CLAUDE.md §4, §15).

Tool use is a small, provider-independent JSON protocol documented in
``ml-service/prompts/copilot_system.md``: the model may request one read-only tool per turn, and
the final answer is checked by the numeric guardrail before it is streamed. With no provider the
deterministic planner picks the same tools by intent and answers from their results, so every
suggested question works offline.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from revolt_core.llm.guardrail import check_text
from revolt_core.llm.prompts import load_prompt
from revolt_core.llm.protocol import LLMClient, LLMError
from revolt_core.llm.templates import copilot_answer, not_available
from revolt_core.llm.tools import TOOL_NAMES, CopilotTools, ToolOutcome

__all__ = ["Copilot", "CopilotEvent"]

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 4
_CHUNK = 48


@dataclass(frozen=True, slots=True)
class CopilotEvent:
    """One Server-Sent Event: ``meta``, ``tool``, ``delta`` or ``done``."""

    event: str
    data: dict[str, Any]


def _parse_plan(text: str) -> dict[str, Any] | None:
    """Extract the one JSON object the prompt asks for, tolerating code fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _chunks(text: str) -> Iterator[str]:
    words = text.split(" ")
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if len(candidate) > _CHUNK and current:
            yield current + " "
            current = word
        else:
            current = candidate
    if current:
        yield current


class Copilot:
    """Turn the operator's chat into events, reading only deterministic tool results."""

    def __init__(self, client: LLMClient, *, prompt: str | None = None) -> None:
        self._client = client
        self._prompt = prompt or load_prompt("copilot_system")

    def run(
        self, messages: Sequence[Mapping[str, Any]], tools: CopilotTools
    ) -> Iterator[CopilotEvent]:
        question = self._last_user_message(messages)
        yield CopilotEvent(
            "meta",
            {
                "provider": self._client.name,
                "model": self._client.model,
                "vin": tools.vin,
                "read_only": True,
            },
        )

        if self._client.name == "none":
            yield from self._deterministic(question, tools)
            return

        outcomes: list[ToolOutcome] = []
        transcript: list[str] = []
        for _ in range(MAX_TOOL_ROUNDS):
            user = self._planning_message(question, messages, outcomes)
            try:
                # The copilot's reasoning uses the smarter (and more expensive) model.
                reply = self._client.complete(self._prompt, user, smart=True)
            except LLMError as exc:
                logger.warning("copilot planning failed: %s", exc)
                yield from self._fallback(question, tools, outcomes, guardrail=False)
                return

            plan = _parse_plan(reply)
            if plan is None:
                # The model answered in prose; treat it as the answer and guard it.
                yield from self._finalise(reply, question, tools, outcomes)
                return

            if "tool" in plan and str(plan["tool"]) in TOOL_NAMES:
                outcome = tools.run(str(plan["tool"]), plan.get("args") or {})
                outcomes.append(outcome)
                yield CopilotEvent("tool", outcome.as_event())
                transcript.append(f"{outcome.name}: {outcome.summary}")
                continue

            answer = plan.get("answer")
            if isinstance(answer, str) and answer.strip():
                yield from self._finalise(answer, question, tools, outcomes)
                return

            break

        yield from self._fallback(question, tools, outcomes, guardrail=False)

    # ------------------------------------------------------------------ helpers

    def _last_user_message(self, messages: Sequence[Mapping[str, Any]]) -> str:
        for message in reversed(messages):
            if str(message.get("role")) == "user":
                return str(message.get("content") or "").strip()
        return ""

    def _planning_message(
        self, question: str, messages: Sequence[Mapping[str, Any]], outcomes: Sequence[ToolOutcome]
    ) -> str:
        history = [
            {"role": str(message.get("role")), "content": str(message.get("content"))}
            for message in messages[-8:]
        ]
        return json.dumps(
            {
                "conversation": history,
                "question": question,
                "context": {
                    "vin": None,
                    "note": "Use the tools for every number; do not answer from memory.",
                },
                "tool_results": [
                    {"name": outcome.name, "summary": outcome.summary, "data": outcome.data}
                    for outcome in outcomes
                ],
            },
            sort_keys=True,
            default=str,
        )

    def _deterministic(self, question: str, tools: CopilotTools) -> Iterator[CopilotEvent]:
        """Intent routing that works with no model, using the same read-only tools."""
        text = question.lower()
        plan: list[tuple[str, dict[str, Any]]] = []
        if "what if" in text or "shares" in text or "hypothetical" in text:
            add = "obd" if "obd" in text else "charging"
            plan.append(("what_if_evidence", {"add": add}))
        elif "timeline" in text or "forecast" in text or "ageing" in text or "aging" in text:
            plan.append(("get_timeline", {}))
        elif "rout" in text or "wholesale" in text or "cpo" in text or "second life" in text:
            plan.append(("get_appraisal", {}))
            plan.append(("explain_formula", {"name": "router"}))
        elif "offer" in text or "book" in text or "price" in text:
            plan.append(("get_appraisal", {}))
            plan.append(("explain_formula", {"name": "offer"}))
        else:
            plan.append(("get_appraisal", {}))

        outcomes: list[ToolOutcome] = []
        for name, args in plan:
            outcome = tools.run(name, args)
            outcomes.append(outcome)
            yield CopilotEvent("tool", outcome.as_event())

        text_answer = copilot_answer(question, [outcome.as_event() for outcome in outcomes], tools.appraisal)
        yield from self._emit_answer(text_answer, guardrail_triggered=False)

    def _finalise(
        self,
        answer: str,
        question: str,
        tools: CopilotTools,
        outcomes: Sequence[ToolOutcome],
    ) -> Iterator[CopilotEvent]:
        payload = {
            "appraisal": tools.appraisal,
            "timeline": tools.timeline,
            "tool_results": [dict(outcome.data) for outcome in outcomes],
        }
        verdict = check_text(answer, payload)
        if not verdict.ok:
            logger.warning(
                "copilot guardrail_triggered=true offenders=%s", ",".join(verdict.offenders[:5])
            )
            yield from self._fallback(question, tools, outcomes, guardrail=True)
            return
        yield from self._emit_answer(answer.strip(), guardrail_triggered=False)

    def _fallback(
        self,
        question: str,
        tools: CopilotTools,
        outcomes: Sequence[ToolOutcome],
        *,
        guardrail: bool,
    ) -> Iterator[CopilotEvent]:
        if not outcomes:
            outcome = tools.run("get_appraisal", {})
            outcomes = [outcome]
            yield CopilotEvent("tool", outcome.as_event())
        text = copilot_answer(question, [outcome.as_event() for outcome in outcomes], tools.appraisal)
        if text == not_available():
            text = not_available()
        yield from self._emit_answer(text, guardrail_triggered=guardrail)

    def _emit_answer(self, text: str, *, guardrail_triggered: bool) -> Iterator[CopilotEvent]:
        for chunk in _chunks(text):
            yield CopilotEvent("delta", {"text": chunk})
        yield CopilotEvent(
            "done",
            {
                "text": text,
                "guardrail_triggered": guardrail_triggered,
                "read_only": True,
            },
        )
