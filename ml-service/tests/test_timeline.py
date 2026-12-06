"""§7.6 Kalman-filter properties: growth, shrinkage and rate convergence."""

from __future__ import annotations

from datetime import date
from itertools import pairwise

import pytest
from revolt_core.config import load_config
from revolt_core.timeline import (
    ageing_outlier,
    forecast,
    init_from_estimate,
    update,
    warranty_window,
)
from revolt_core.types import WarrantyInfo

CFG = load_config()


def test_forecast_sigma_grows_with_the_horizon() -> None:
    state = init_from_estimate(92.0, 1.0, -1.5)

    sigmas = [forecast(state, float(year), CFG)[1] for year in range(0, 11)]

    assert all(later > earlier for earlier, later in pairwise(sigmas))
    assert sigmas[0] == pytest.approx(1.0)


def test_forecast_variance_is_the_continuous_limit_of_the_process_noise() -> None:
    """One-shot ``forecast`` agrees with many small predict steps of the documented ``Q``.

    Each :func:`update` with a huge ``R`` is a pure prediction step (``P ← F·P·Fᵀ + Q``), so
    iterating it over the horizon must converge on ``forecast``'s variance — including the
    ``q_rate·Δt³/3`` term. If that term were dropped (or doubled), the two would disagree.
    """
    state = init_from_estimate(90.0, 2.0, -1.5)
    horizon = 4.0
    _, sigma_one_shot = forecast(state, horizon, CFG)

    stepped = state
    steps = 400
    for step in range(1, steps + 1):
        stepped = update(stepped, state.soh, 1e6, step * horizon / steps, CFG)

    assert stepped.p_soh == pytest.approx(sigma_one_shot**2, rel=1e-3)


def test_the_mean_forecast_follows_the_filtered_rate() -> None:
    state = init_from_estimate(90.0, 1.0, -2.0)

    mean, _sigma = forecast(state, 5.0, CFG)

    assert mean == pytest.approx(90.0 - 2.0 * 5.0)


def test_repeated_consistent_measurements_shrink_the_variance() -> None:
    state = init_from_estimate(90.0, 3.0, -1.5)
    variances = [state.p_soh]

    for step in range(1, 6):
        state = update(state, 90.0, 1.0, step * 0.25, CFG)
        variances.append(state.p_soh)

    assert all(later < earlier for earlier, later in pairwise(variances))
    assert state.p_soh < 1.0


def test_the_rate_estimate_converges_on_a_synthetic_sequence() -> None:
    # A pack losing exactly 2.5 SoH points a year, measured every six months.
    state = init_from_estimate(96.0, 0.5, -1.5)
    for step in range(1, 13):
        t = step * 0.5
        state = update(state, 96.0 - 2.5 * t, 0.5, t, CFG)

    assert state.rate == pytest.approx(-2.5, abs=0.25)
    assert state.soh == pytest.approx(96.0 - 2.5 * 6.0, abs=0.5)


def test_a_backwards_measurement_is_rejected() -> None:
    state = init_from_estimate(90.0, 1.0, -1.5, t=3.0)

    with pytest.raises(ValueError, match="backwards"):
        update(state, 90.0, 1.0, 2.0, CFG)


def test_warranty_window_uses_the_earlier_of_years_and_miles() -> None:
    state = init_from_estimate(72.0, 1.0, -3.0)
    warranty = WarrantyInfo(8, 100_000, 70.0, ends_on=date(2033, 1, 1), as_of=date(2026, 12, 1))

    window = warranty_window(
        state, warranty, odometer_miles=90_000.0, annual_miles=10_000.0, cfg=CFG
    )

    assert window.miles_remaining == pytest.approx(10_000.0)
    assert window.t_end_years == pytest.approx(1.0, abs=1e-6)
    assert window.probability > 0.5


def test_ageing_outlier_flags_a_rate_worse_than_the_cohort() -> None:
    state = init_from_estimate(80.0, 1.0, -3.5)

    alert = ageing_outlier(state, cohort_rate=1.5, cfg=CFG)

    assert alert is not None
    assert alert.value == pytest.approx(3.5)
    assert ageing_outlier(init_from_estimate(90.0, 1.0, -1.7), 1.5, CFG) is None
