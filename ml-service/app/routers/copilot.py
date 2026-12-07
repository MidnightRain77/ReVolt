"""Streaming read-only copilot (CLAUDE.md §4, §15).

The response is Server-Sent Events: ``meta``, then zero or more ``tool`` events, then ``delta``
chunks and a final ``done`` carrying the full text and whether the numeric guardrail rejected a
model answer. The gateway proxies this endpoint with authentication and rate limits.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from revolt_core.llm import LLMService

from app.copilot_context import build_what_if
from app.llm import get_llm
from app.schemas import CopilotRequest
from app.service import ServiceContext, get_context

__all__ = ["router"]

router = APIRouter(prefix="/v1/copilot", tags=["copilot"])


@router.post(
    "/chat",
    summary="Ask the read-only copilot",
    description=(
        "Streams Server-Sent Events. Tools read the stored appraisal, timeline, formula choices "
        "and a hypothetical evidence re-run; nothing can change a price, route or alert."
    ),
    response_class=StreamingResponse,
)
def chat(
    payload: CopilotRequest,
    request: Request,
    context: ServiceContext = Depends(get_context),
    llm: LLMService = Depends(get_llm),
) -> StreamingResponse:
    vin_context = payload.vin_context or {}
    vin = str(vin_context.get("vin") or "")
    appraisal = vin_context.get("appraisal")
    timeline = vin_context.get("timeline")

    events = llm.copilot(
        [message.model_dump() for message in payload.messages],
        vin=vin,
        appraisal=appraisal if isinstance(appraisal, dict) else None,
        timeline=timeline if isinstance(timeline, dict) else None,
        what_if=build_what_if(context, vin_context),
    )

    def frames() -> Iterator[str]:
        for event in events:
            yield f"event: {event.event}\ndata: {json.dumps(event.data, default=str)}\n\n"

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
