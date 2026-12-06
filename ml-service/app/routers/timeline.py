"""The §10 timeline endpoints: fuse a service-lane measurement, forecast a future SoH."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from revolt_core.timeline import KalmanState
from revolt_core.timeline import forecast as forecast_state
from revolt_core.timeline import update as update_state

from app.schemas import (
    KalmanStateIn,
    KalmanStateOut,
    TimelineForecastRequest,
    TimelineForecastResponse,
    TimelineUpdateRequest,
)
from app.service import ServiceContext, get_context

__all__ = ["router"]

router = APIRouter(prefix="/v1/timeline", tags=["timeline"])


def _state(payload: KalmanStateIn) -> KalmanState:
    return KalmanState(
        t=payload.t,
        soh=payload.soh,
        rate=payload.rate,
        p_soh=payload.p_soh,
        p_cross=payload.p_cross,
        p_rate=payload.p_rate,
    )


@router.post(
    "/update",
    response_model=KalmanStateOut,
    summary="Fuse one measurement into the battery timeline",
    description="The §7.6 Kalman predict/update step; the state is returned for the next call.",
)
def update(
    payload: TimelineUpdateRequest, context: ServiceContext = Depends(get_context)
) -> KalmanStateOut:
    state = update_state(
        _state(payload.state), payload.z, payload.sigma_meas, payload.t, context.cfg
    )
    return KalmanStateOut(
        t=state.t,
        soh=state.soh,
        rate=state.rate,
        p_soh=state.p_soh,
        p_cross=state.p_cross,
        p_rate=state.p_rate,
    )


@router.post(
    "/forecast",
    response_model=TimelineForecastResponse,
    summary="Forecast SoH and σ at a future time",
    description="Propagates the covariance and the process noise to the horizon (§7.6).",
)
def forecast(
    payload: TimelineForecastRequest, context: ServiceContext = Depends(get_context)
) -> TimelineForecastResponse:
    mean, sigma = forecast_state(_state(payload.state), payload.t_future, context.cfg)
    return TimelineForecastResponse(t_years=payload.t_future, mean=mean, sigma=sigma)
