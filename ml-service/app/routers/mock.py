"""MOCK Tekion adapter hosted by the ml-service so the compute demo is self-contained.

CLAUDE.md §10 requires every Tekion integration to be labelled MOCK. The router's tag and the
endpoint summary both say so, and the response carries ``mock: true`` and a provenance note.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from revolt_core.mock_vauto import book_value

from app.schemas import BookValueRequest, BookValueResponse
from app.service import ServiceContext, get_context

__all__ = ["router"]

router = APIRouter(prefix="/v1/mock", tags=["MOCK — vAuto (synthetic, not a real valuation)"])

_NOTE = (
    "MOCK vAuto adapter: the CLAUDE.md §7.7 depreciation formula over MSRP and mileage. "
    "Not a real vAuto valuation."
)


@router.post(
    "/vauto/book-value",
    response_model=BookValueResponse,
    summary="MOCK vAuto book value",
    description=_NOTE,
)
def vauto_book_value(
    payload: BookValueRequest, context: ServiceContext = Depends(get_context)
) -> BookValueResponse:
    return BookValueResponse(
        v_book_usd=book_value(
            payload.msrp_usd,
            payload.age_years,
            payload.odometer_miles,
            cfg=context.cfg,
        ),
        mock=True,
        note=_NOTE,
    )
