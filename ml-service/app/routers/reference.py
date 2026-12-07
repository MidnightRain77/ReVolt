"""Reference data the gateway needs to price an offer (§7.7).

``GET /v1/reference/cohort`` publishes the ``(model, age_year) -> SoH_ref`` table that ships inside
the model bundle. The gateway caches it in Redis and passes the looked-up value back to
``/v1/appraise``, so the offer the dealer sees is priced against the cohort the gateway can show.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas import CohortCellOut, CohortResponse
from app.service import ServiceContext, get_context

__all__ = ["router"]

router = APIRouter(prefix="/v1/reference", tags=["reference"])


@router.get(
    "/cohort",
    response_model=CohortResponse,
    summary="Cohort SoH reference table",
    description=(
        "Median predicted SoH per model and completed year of age, with the fitted USD per SoH "
        "point. Values are model outputs over the synthetic fleet, never hidden ground truth."
    ),
)
def cohort(context: ServiceContext = Depends(get_context)) -> CohortResponse:
    frame = context.artefacts.cohort
    cells = [
        CohortCellOut(
            model=str(row.model),
            age_year=int(row.age_year),
            soh_ref=float(row.soh_ref),
            n_vehicles=int(row.n_vehicles),
            source=str(row.source),
        )
        for row in frame.itertuples(index=False)
    ]
    return CohortResponse(
        model_version=context.artefacts.version,
        k_usd_per_soh_pt=context.artefacts.k_usd_per_soh_pt,
        cells=cells,
    )
