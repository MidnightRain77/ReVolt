"""Read-only copilot tools (CLAUDE.md §4, §15).

Every tool returns numbers the deterministic pipeline already produced. None of them writes
anything: the copilot can inspect an appraisal, its timeline, a formula or a hypothetical re-run,
and nothing else.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from revolt_core.llm.templates import FORMULA_TEXTS, not_available

__all__ = ["CopilotTools", "TOOL_NAMES", "ToolOutcome"]

TOOL_NAMES = (
    "get_appraisal",
    "get_timeline",
    "explain_formula",
    "what_if_evidence",
)


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    name: str
    summary: str
    data: Mapping[str, Any] = field(default_factory=dict)
    hypothetical: bool = False

    def as_event(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "summary": self.summary,
            "hypothetical": self.hypothetical,
            "data": dict(self.data),
        }


class CopilotTools:
    """The four read-only tools, bound to one vehicle's stored state."""

    def __init__(
        self,
        *,
        vin: str,
        appraisal: Mapping[str, Any] | None,
        timeline: Mapping[str, Any] | None,
        what_if: Callable[[str], Mapping[str, Any]] | None = None,
    ) -> None:
        self.vin = vin
        self.appraisal = appraisal
        self.timeline = timeline
        self._what_if = what_if

    def run(self, name: str, arguments: Mapping[str, Any] | None = None) -> ToolOutcome:
        args = arguments or {}
        requested_vin = args.get("vin")
        if requested_vin is not None and str(requested_vin) != self.vin:
            # The copilot is scoped to one vehicle; it cannot read another VIN's appraisal.
            return ToolOutcome(
                name=name,
                summary=not_available(),
                data={"error": "other_vin", "vin": str(requested_vin)},
            )
        if name == "get_appraisal":
            return self.get_appraisal()
        if name == "get_timeline":
            return self.get_timeline()
        if name == "explain_formula":
            return self.explain_formula(str(args.get("name") or "offer"))
        if name == "what_if_evidence":
            return self.what_if_evidence(str(args.get("add") or "obd"))
        return ToolOutcome(
            name=name, summary=f"Unknown tool {name}; nothing was read.", data={"error": "unknown"}
        )

    def get_appraisal(self) -> ToolOutcome:
        if not self.appraisal:
            return ToolOutcome(name="get_appraisal", summary=not_available())
        return ToolOutcome(
            name="get_appraisal",
            summary="Read the stored appraisal.",
            data={"appraisal": dict(self.appraisal)},
        )

    def get_timeline(self) -> ToolOutcome:
        if not self.timeline:
            return ToolOutcome(name="get_timeline", summary=not_available())
        state = {
            "t": self.timeline.get("t"),
            "soh": self.timeline.get("soh"),
            "rate": self.timeline.get("rate"),
            "updated_at": self.timeline.get("updatedAt") or self.timeline.get("updated_at"),
        }
        forecast = self.timeline.get("forecast") or {}
        points = forecast.get("points") if isinstance(forecast, Mapping) else None
        return ToolOutcome(
            name="get_timeline",
            summary="Read the stored Kalman state and forecast.",
            data={
                "state": state,
                "forecast_points": list(points)[:4] if isinstance(points, list) else [],
            },
        )

    def explain_formula(self, name: str) -> ToolOutcome:
        text = FORMULA_TEXTS.get(name) or not_available()
        return ToolOutcome(
            name="explain_formula",
            summary=f"Formula: {name}.",
            data={"formula": name, "text": text},
        )

    def what_if_evidence(self, add: str) -> ToolOutcome:
        if add not in {"obd", "charging"}:
            return ToolOutcome(
                name="what_if_evidence",
                summary="Only obd or charging can be simulated.",
                data={"error": "unsupported", "add": add},
            )
        if self._what_if is None:
            return ToolOutcome(name="what_if_evidence", summary=not_available())
        result = self._what_if(add)
        return ToolOutcome(
            name="what_if_evidence",
            summary=f"Hypothetical re-run adding {add} evidence.",
            data=dict(result),
            hypothetical=True,
        )
