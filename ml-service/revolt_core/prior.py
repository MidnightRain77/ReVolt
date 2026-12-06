"""§7.2 — the physics prior (Tiers C + D), ``prior.prior_soh()``.

    r      = r_base + r_dcfc · 1[dcfc_share ≥ dcfc_heavy_share] + r_hot · 1[climate == HOT]
    SoH₀(t) = 100 − r · t          (t in years since in-service, or since pack replacement)
    σ_prior = sigma_prior

A pack replacement resets the clock, so callers pass :func:`in_service_years` and let it choose
the later of the in-service and replacement dates.
"""

from __future__ import annotations

from datetime import date

from revolt_core.config import PriorConfig, ReVoltConfig
from revolt_core.types import ClimateZone, PriorEstimate

__all__ = ["DAYS_PER_YEAR", "in_service_years", "prior_soh"]

#: Julian year, so a date difference in days becomes years without a calendar library.
DAYS_PER_YEAR = 365.25


def in_service_years(
    in_service_date: date,
    as_of: date,
    pack_replaced_on: date | None = None,
) -> float:
    """Return the age in years, counted from the pack replacement when there is one (§7.5).

    Args:
        in_service_date: When the vehicle entered service.
        as_of: The date the estimate is made for.
        pack_replaced_on: Replacement date, if the pack was swapped; ``None`` otherwise.

    Returns:
        Years between the later of the two start dates and ``as_of``, floored at 0.0 so a
        future-dated start reads as a brand-new pack rather than a negative age.
    """
    start = in_service_date
    if pack_replaced_on is not None and pack_replaced_on > start:
        start = pack_replaced_on
    return max((as_of - start).days / DAYS_PER_YEAR, 0.0)


def prior_soh(
    age_years: float,
    dcfc_share: float,
    climate: ClimateZone,
    cfg: ReVoltConfig,
) -> PriorEstimate:
    """Return the physics prior ``(SoH₀, r, σ_prior)`` for one vehicle (CLAUDE.md §7.2).

    Args:
        age_years: Years since in-service (or since the pack replacement); ≥ 0.
        dcfc_share: Fraction of charging sessions that were DC fast charges, in [0, 1].
        climate: The vehicle's climate zone; only ``HOT`` adds ageing.
        cfg: The loaded config (``prior`` section).

    Returns:
        :class:`PriorEstimate` with ``soh0`` in SoH points, ``rate`` in %/year and the
        unmodified ``sigma_prior``.

    Raises:
        ValueError: If ``age_years`` is negative or ``dcfc_share`` is outside [0, 1].
    """
    if age_years < 0:
        raise ValueError(f"age_years must be >= 0, got {age_years}")
    if not 0 <= dcfc_share <= 1:
        raise ValueError(f"dcfc_share must be in [0, 1], got {dcfc_share}")

    prior_cfg: PriorConfig = cfg.prior
    rate = prior_cfg.r_base
    if dcfc_share >= prior_cfg.dcfc_heavy_share:
        rate += prior_cfg.r_dcfc
    if climate == ClimateZone.HOT:
        rate += prior_cfg.r_hot

    soh0 = 100 - rate * age_years
    return PriorEstimate(soh0, rate, prior_cfg.sigma_prior)
