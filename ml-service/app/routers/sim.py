"""Demo service-visit simulation: the next plausible OBD reading from a stored timeline.

This is the same §7.6 Kalman forecast the app uses, exposed so the gateway's DEMO_MODE
"Simulate service visit" control can produce a reading consistent with the timeline instead of
inventing a number in the browser.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from revolt_core.timeline import KalmanState
from revolt_core.timeline import forecast as forecast_state

from app.schemas import SimNextObdRequest, SimNextObdResponse
from app.service import ServiceContext, get_context

__all__ = ["router"]

router = APIRouter(prefix="/v1/sim", tags=["timeline"])


@router.post(
    "/next-obd",
    response_model=SimNextObdResponse,
    summary="Generate the next plausible OBD reading for a demo service visit",
    description=(
        "Forecasts the stored filter state one horizon ahead and returns it as a reading, "
        "clamped to a physically plausible SoH range. Synthetic only."
    ),
)
def next_obd(
    payload: SimNextObdRequest, context: ServiceContext = Depends(get_context)
) -> SimNextObdResponse:
    state = KalmanState(
        t=payload.t_years,
        soh=payload.soh,
        rate=payload.rate,
        p_soh=payload.sigma * payload.sigma,
        p_cross=0.0,
        p_rate=1.0,
    )
    horizon = payload.t_years + payload.horizon_years
    mean, sigma = forecast_state(state, horizon, context.cfg)
    return SimNextObdResponse(
        soce_pct=round(min(100.0, max(55.0, mean)), 2),
        sigma=round(max(0.05, sigma), 3),
        t_years=round(horizon, 4),
    )
