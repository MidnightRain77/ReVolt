"""§7.6 — battery timeline: a two-state Kalman filter over ``[SoH, rate]``.

State ``x = [SoH, rate]`` (rate in %/yr, negative while the pack ages), time in years:

    F = [[1, Δt], [0, 1]]                 Q = diag(q_soh·Δt, q_rate·Δt)
    H = [1, 0]                            R = σ_meas²
    P ← F·P·Fᵀ + Q                        x ← x + K·(z − H·x)
    K = P·Hᵀ / (H·P·Hᵀ + R)               P ← (I − K·H)·P

``init_from_estimate`` seeds the filter from the first fused estimate: the rate starts at ``−r``
(the physics-prior ageing rate) with a variance of :data:`RATE_VAR_INIT` (1.0), so the first
measurements can move it.

``forecast`` propagates the covariance to any future time and adds the process noise that accrues
over the horizon, which is why the forecast band widens with distance.

Every alert here is a product rule from ``config/revolt.yaml`` (or a named module constant when
§7.8 has no key for it) — nothing is invented inline.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from revolt_core.config import ReVoltConfig
from revolt_core.stats import normal_cdf
from revolt_core.types import (
    Alert,
    FusionResult,
    TimelineAlert,
    WarrantyInfo,
)

__all__ = [
    "LEASE_NEAR_END_MONTHS",
    "RATE_VAR_INIT",
    "KalmanState",
    "WarrantyWindow",
    "acquisition_signal",
    "ageing_outlier",
    "forecast",
    "init_from_estimate",
    "update",
    "warranty_window",
]

#: Prior variance of the ageing rate at initialisation (§7.6: "a rate variance of 1.0").
RATE_VAR_INIT = 1.0

#: A lease ending within this many months counts as "near lease end" for the acquisition signal.
LEASE_NEAR_END_MONTHS = 18

DAYS_PER_YEAR = 365.25


@dataclass(frozen=True, slots=True)
class KalmanState:
    """The filter's state: the two means and the symmetric 2×2 covariance (``p_cross`` = P01)."""

    t: float
    soh: float
    rate: float
    p_soh: float
    p_cross: float
    p_rate: float


@dataclass(frozen=True, slots=True)
class WarrantyWindow:
    """The Path A numbers: probability of crossing the floor by the end of cover, and when."""

    probability: float
    t_end_years: float
    mean_at_end: float
    sigma_at_end: float
    years_remaining: float
    miles_remaining: float


def init_from_estimate(
    soh: float,
    sigma_soh: float,
    rate: float,
    t: float = 0.0,
) -> KalmanState:
    """Seed the filter from the first fused estimate (§7.6).

    Args:
        soh: The fused SoH at ``t``, in SoH points.
        sigma_soh: Its standard deviation; must be positive.
        rate: The ageing rate in %/yr, negative (normally ``−prior.rate``).
        t: Time of the estimate, in years since in-service.

    Returns:
        A :class:`KalmanState` with ``P = diag(σ², RATE_VAR_INIT)``.

    Raises:
        ValueError: If ``sigma_soh`` is not positive or a value is not finite.
    """
    if not math.isfinite(sigma_soh) or sigma_soh <= 0:
        raise ValueError(f"sigma_soh must be positive and finite, got {sigma_soh}")
    if not all(math.isfinite(value) for value in (soh, rate, t)):
        raise ValueError("soh, rate and t must be finite")
    return KalmanState(
        t=float(t),
        soh=float(soh),
        rate=float(rate),
        p_soh=float(sigma_soh**2),
        p_cross=0.0,
        p_rate=RATE_VAR_INIT,
    )


def _advance(
    state: KalmanState,
    t: float,
    cfg: ReVoltConfig,
) -> KalmanState:
    """Prediction step to ``t``: ``x ← F·x``, ``P ← F·P·Fᵀ + Q``."""
    dt = float(t) - state.t
    if dt < 0:
        raise ValueError(f"cannot move the filter backwards (t {t} < state.t {state.t})")

    p_soh = state.p_soh + 2.0 * dt * state.p_cross + dt * dt * state.p_rate
    p_cross = state.p_cross + dt * state.p_rate
    p_rate = state.p_rate
    p_soh += cfg.timeline.q_soh * dt
    p_rate += cfg.timeline.q_rate * dt
    return KalmanState(
        t=float(t),
        soh=state.soh + state.rate * dt,
        rate=state.rate,
        p_soh=p_soh,
        p_cross=p_cross,
        p_rate=p_rate,
    )


def update(
    state: KalmanState,
    z: float,
    sigma_meas: float,
    t: float,
    cfg: ReVoltConfig,
) -> KalmanState:
    """Predict to ``t``, then fuse the measurement ``z`` with ``R = σ_meas²`` (§7.6).

    Args:
        state: The current state.
        z: Measured SoH at ``t`` (an OBD SOCE or a fused SoH), in SoH points.
        sigma_meas: Measurement standard deviation; must be positive.
        t: Time of the measurement, in years since in-service; must not precede ``state.t``.
        cfg: The loaded config (``timeline.q_soh``, ``timeline.q_rate``).

    Returns:
        The updated :class:`KalmanState` (time ``t``).

    Raises:
        ValueError: If ``sigma_meas`` is not positive or the measurement is non-finite.
    """
    if not math.isfinite(sigma_meas) or sigma_meas <= 0:
        raise ValueError(f"sigma_meas must be positive and finite, got {sigma_meas}")
    if not math.isfinite(z):
        raise ValueError(f"z must be finite, got {z}")

    predicted = _advance(state, t, cfg)
    innovation = z - predicted.soh
    s = predicted.p_soh + sigma_meas**2
    k_soh = predicted.p_soh / s
    k_rate = predicted.p_cross / s

    return KalmanState(
        t=predicted.t,
        soh=predicted.soh + k_soh * innovation,
        rate=predicted.rate + k_rate * innovation,
        p_soh=(1.0 - k_soh) * predicted.p_soh,
        p_cross=(1.0 - k_soh) * predicted.p_cross,
        p_rate=predicted.p_rate - k_rate * predicted.p_cross,
    )


def forecast(state: KalmanState, t_future: float, cfg: ReVoltConfig) -> tuple[float, float]:
    """Return ``(mean, σ)`` of SoH at ``t_future`` years since in-service (§7.6).

    The mean follows the filtered rate; the variance is the propagated covariance
    ``P00 + 2·Δt·P01 + Δt²·P11`` plus the process noise accrued over the horizon
    (``q_soh·Δt + q_rate·Δt³/3``), so the band widens with the horizon.

    The process-noise term is what the documented ``Q = diag(q_soh·Δt, q_rate·Δt)`` accumulates
    over a horizon of Δt, not an extra assumption: ``q_soh`` is white noise on SoH, and the rate's
    white noise enters SoH through ``∫₀^Δt (Δt − s)·dw_rate(s)``, whose variance is
    ``q_rate·Δt³/3``. Summing ``_advance``'s per-step ``Q`` over many small steps converges to the
    same expression, so a one-shot forecast and a step-by-step prediction agree in the limit.
    ``q_soh·Δt`` alone (Euler-adding ``Q`` once) would understate the band for long horizons,
    because it drops that rate-noise contribution.

    Raises:
        ValueError: If ``t_future`` precedes ``state.t``.
    """
    dt = float(t_future) - state.t
    if dt < 0:
        raise ValueError(f"cannot forecast backwards (t_future {t_future} < state.t {state.t})")
    mean = state.soh + state.rate * dt
    variance = (
        state.p_soh
        + 2.0 * dt * state.p_cross
        + dt * dt * state.p_rate
        + cfg.timeline.q_soh * dt
        + cfg.timeline.q_rate * dt**3 / 3.0
    )
    return mean, math.sqrt(max(variance, 0.0))


def warranty_window(
    state: KalmanState,
    warranty: WarrantyInfo,
    odometer_miles: float,
    annual_miles: float,
    cfg: ReVoltConfig,
) -> WarrantyWindow:
    """Path A (§7.6): ``p = Φ((floor − μ(t_end)) / σ(t_end))`` at the end of cover.

    ``t_end`` is the earlier of the warranty years remaining and the projected date of reaching
    the warranty mileage limit (``miles_remaining / annual_miles``; infinite when the vehicle no
    longer accrues miles).

    Returns:
        :class:`WarrantyWindow` with the probability, the horizon and the forecast it used.
    """
    years_remaining = warranty.years_remaining()
    miles_remaining = warranty.miles_remaining(odometer_miles)
    years_to_miles = miles_remaining / annual_miles if annual_miles > 0 else math.inf
    t_end = min(years_remaining, years_to_miles)
    if not math.isfinite(t_end):
        t_end = years_remaining

    mean, sigma = forecast(state, state.t + max(t_end, 0.0), cfg)
    probability = normal_cdf((warranty.soh_floor_pct - mean) / sigma) if sigma > 0 else 0.0
    return WarrantyWindow(
        probability=probability,
        t_end_years=t_end,
        mean_at_end=mean,
        sigma_at_end=sigma,
        years_remaining=years_remaining,
        miles_remaining=miles_remaining,
    )


def warranty_alert(
    window: WarrantyWindow, warranty: WarrantyInfo, cfg: ReVoltConfig
) -> TimelineAlert | None:
    """The WARRANTY_WINDOW alert when cover remains and ``p > tau_warranty`` (§7.6)."""
    if window.years_remaining <= 0 or window.miles_remaining <= 0:
        return None
    if window.probability <= cfg.timeline.tau_warranty:
        return None
    return TimelineAlert(
        kind=Alert.WARRANTY_WINDOW,
        message=(
            f"{window.probability:.0%} chance of dropping below the "
            f"{warranty.soh_floor_pct:.0f}% warranty floor within {window.t_end_years:.1f} years"
        ),
        value=window.probability,
    )


def acquisition_signal(
    fusion: FusionResult,
    lease_end_months: int | None,
    cfg: ReVoltConfig,
) -> TimelineAlert | None:
    """Path B (§7.6): a near-lease-end vehicle with a high LCB and no flags is a buy signal."""
    if lease_end_months is None or lease_end_months > LEASE_NEAR_END_MONTHS:
        return None
    if fusion.flags:
        return None
    if fusion.lcb < cfg.timeline.acq_min_lcb:
        return None
    return TimelineAlert(
        kind=Alert.ACQUISITION_SIGNAL,
        message=(
            f"LCB {fusion.lcb:.1f} >= {cfg.timeline.acq_min_lcb:.0f} with lease ending in "
            f"{lease_end_months} months — acquisition candidate"
        ),
        value=fusion.lcb,
    )


def ageing_outlier(
    state: KalmanState,
    cohort_rate: float,
    cfg: ReVoltConfig,
) -> TimelineAlert | None:
    """AGEING_OUTLIER when the filtered rate is worse than the cohort by ``outlier_rate_gap``.

    ``cohort_rate`` is the positive ageing rate of the cohort in %/yr. The filtered rate is
    negative, so "worse" means ``−rate > cohort_rate + gap``.
    """
    ageing_rate = -state.rate
    if ageing_rate <= cohort_rate + cfg.timeline.outlier_rate_gap:
        return None
    return TimelineAlert(
        kind=Alert.AGEING_OUTLIER,
        message=(
            f"ageing at {ageing_rate:.1f} %/yr vs a cohort {cohort_rate:.1f} %/yr — "
            "keep the pack below 80% and avoid daily DC fast charging"
        ),
        value=ageing_rate,
    )
