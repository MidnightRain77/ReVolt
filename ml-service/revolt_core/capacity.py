"""§7.1 — capacity from charging sessions (Tier B), ``capacity.estimate_capacity()``.

The formula, exactly as specified:

    C_i = E_grid,i · η / (ΔSOC_i / 100)
    Ĉ   = median(C_i)                 after the ΔSOC, cold and MAD filters
    SoH_B = Ĉ / usable_kwh_new · 100
    σ_B   = (s / √n) / usable_kwh_new · 100   with s the sample std of the kept C_i

Every constant comes from ``config/revolt.yaml`` via :class:`revolt_core.config.CapacityConfig`;
nothing here is a magic number.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from revolt_core.config import CapacityConfig, ReVoltConfig
from revolt_core.types import CapacityEstimate, ChargerType, ChargeSession, Flag

__all__ = [
    "MAD_TO_SIGMA",
    "OUTLIER_K",
    "estimate_capacity",
    "mad_keep_mask",
    "robust_median",
    "session_capacity_kwh",
]

#: Consistency constant that makes the MAD comparable with a standard deviation (§7.1).
MAD_TO_SIGMA = 1.4826

#: How many scaled MADs away from the median a point may sit before it counts as an outlier.
OUTLIER_K = 3.0


def session_capacity_kwh(session: ChargeSession, cfg: CapacityConfig) -> float:
    """Return one session's pack-capacity estimate ``C_i`` in kWh (CLAUDE.md §7.1).

    Args:
        session: The charging session; ``kwh_grid`` is wall energy and ``delta_soc_pct`` > 0.
        cfg: The ``capacity`` config section (efficiency per charger type).

    Returns:
        ``E_grid · η / (ΔSOC / 100)`` — the implied usable capacity of the pack.
    """
    eta = cfg.eta_ac if session.charger_type == ChargerType.AC else cfg.eta_dc
    return session.kwh_grid * eta / (session.delta_soc_pct / 100)


def _is_cold(session: ChargeSession, cold_threshold_c: float) -> bool:
    """A session is cold only when an ambient temperature is known and below the threshold."""
    return session.ambient_c is not None and session.ambient_c < cold_threshold_c


def _sample_std(values: Sequence[float]) -> float:
    """Sample standard deviation (n − 1); 0.0 for a single value."""
    if len(values) < 2:
        return 0.0
    return statistics.stdev(values)


def mad_keep_mask(values: Sequence[float]) -> list[bool]:
    """Mark which values survive the §7.1 outlier rule ``|x − median| ≤ 3 · 1.4826 · MAD``.

    The median and the MAD are both taken over the values passed in, so the mask describes the
    same set the median is drawn from. A zero MAD keeps everything, since every deviation from
    the median is then zero.

    Args:
        values: The per-session estimates to screen; must not be empty.

    Returns:
        One boolean per value, in input order.
    """
    median = statistics.median(values)
    mad = statistics.median([abs(value - median) for value in values])
    limit = OUTLIER_K * MAD_TO_SIGMA * mad
    return [abs(value - median) <= limit for value in values]


def robust_median(values: Sequence[float], min_sessions: float = 3.0) -> float | None:
    """The §7.1 robust aggregate: median after dropping the MAD outliers.

    This is the one implementation of the rule, so the shipped estimator and the NASA evaluation
    cannot drift apart. Exposed separately because a caller that only has the per-session
    estimates (not :class:`ChargeSession` records) still needs the same aggregation.

    Args:
        values: Per-session estimates in any order; non-finite entries are ignored.
        min_sessions: Minimum number of values left after screening, else ``None``.

    Returns:
        The median of the kept values, or ``None`` when fewer than ``min_sessions`` survive.
    """
    finite = [float(value) for value in values if math.isfinite(value)]
    if len(finite) < min_sessions:
        return None
    kept = [value for value, keep in zip(finite, mad_keep_mask(finite), strict=True) if keep]
    if len(kept) < min_sessions:
        return None
    return float(statistics.median(kept))


def estimate_capacity(
    sessions: Sequence[ChargeSession],
    usable_kwh_new: float,
    cfg: ReVoltConfig,
) -> CapacityEstimate | None:
    """Estimate Tier B SoH from charging sessions (CLAUDE.md §7.1).

    The steps are applied in the order the spec lists them:

    1. Keep a session only if ``ΔSOC ≥ min_delta_soc_pct``.
    2. Cold handling: mark sessions with ``ambient_c < cold_threshold_c``; drop them when at
       least ``min_sessions`` non-cold sessions remain, otherwise keep them and raise
       :attr:`Flag.COLD_READINGS`.
    3. Robust aggregate: median, then drop sessions with ``|C_i − median| > 3·1.4826·MAD``
       and take the median of what is left.
    4. ``SoH_B`` and ``σ_B`` as above, σ floored at ``sigma_b_floor``.

    Args:
        sessions: Charging sessions for one vehicle; order does not matter.
        usable_kwh_new: Usable capacity of a new pack, in kWh (> 0).
        cfg: The loaded config.

    Returns:
        A :class:`CapacityEstimate`, or ``None`` when fewer than ``min_sessions`` usable
        sessions remain — i.e. there is no Tier B evidence.

    Raises:
        ValueError: If ``usable_kwh_new`` is not positive.
    """
    if usable_kwh_new <= 0:
        raise ValueError(f"usable_kwh_new must be positive, got {usable_kwh_new}")

    capacity_cfg = cfg.capacity
    min_sessions = capacity_cfg.min_sessions

    eligible = [s for s in sessions if s.delta_soc_pct >= capacity_cfg.min_delta_soc_pct]
    if len(eligible) < min_sessions:
        return None

    cold = [s for s in eligible if _is_cold(s, capacity_cfg.cold_threshold_c)]
    warm = [s for s in eligible if not _is_cold(s, capacity_cfg.cold_threshold_c)]
    flags: list[Flag] = []
    if cold and len(warm) >= min_sessions:
        used = warm
    else:
        used = eligible
        if cold:
            flags.append(Flag.COLD_READINGS)

    capacities = [session_capacity_kwh(s, capacity_cfg) for s in used]
    keep = mad_keep_mask(capacities)
    kept = [capacity for capacity, ok in zip(capacities, keep, strict=True) if ok]
    if len(kept) < min_sessions:
        return None

    kept_sessions = tuple(session for session, ok in zip(used, keep, strict=True) if ok)

    centre = statistics.median(kept)
    soh_b = centre / usable_kwh_new * 100
    standard_error = _sample_std(kept) / math.sqrt(len(kept))
    sigma_b = max(standard_error / usable_kwh_new * 100, capacity_cfg.sigma_b_floor)

    return CapacityEstimate(soh_b, sigma_b, kept_sessions, tuple(flags))
