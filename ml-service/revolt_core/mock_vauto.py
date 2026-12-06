"""Mock vAuto book value — ``V_book`` for the trade-in offer (CLAUDE.md §7.7, §10).

``V_book`` is the one number the battery-aware offer and the battery-blind baseline share, so
the simulator's listings, the evaluation baseline and (later) the gateway's vAuto adapter all
call this function instead of re-deriving the depreciation formula.

    from revolt_core.mock_vauto import book_value

    book_value(48_000, age_years=3.5, odometer_miles=41_200)   # -> USD

The adapter is a **mock**: it reads ``offer.dep_year1``, ``offer.dep_annual`` and
``offer.miles_adj_per_mile`` from ``config/revolt.yaml`` and applies the §7.7 formula verbatim.
A real deployment swaps the body for a vAuto API call and keeps the signature.
"""

from __future__ import annotations

from revolt_core.config import ReVoltConfig, load_config

__all__ = ["ANNUAL_MILES_ALLOWANCE", "book_value"]

ANNUAL_MILES_ALLOWANCE = 12_000.0
"""Miles of odometer per year of age that the §7.7 formula treats as free (``age × 12,000``).

§7.8 has no config key for it, so it lives here as one named constant rather than as a literal
duplicated across the simulator, the evaluation and the gateway adapter.
"""


def book_value(
    msrp_usd: float,
    age_years: float,
    odometer_miles: float,
    *,
    cfg: ReVoltConfig | None = None,
) -> float:
    """Return the mock vAuto book value in USD.

    ``V_book = msrp · (1 − dep_year1) · (1 − dep_annual)^(age − 1)
    − miles_adj_per_mile · max(0, miles − age · 12,000)``

    Age is clamped to at least one year (the first-year depreciation step), and the result is
    floored at zero so a very old, very high-mileage car never prices below nothing.
    """
    if msrp_usd <= 0:
        raise ValueError(f"msrp_usd must be positive, got {msrp_usd}")
    if age_years < 0:
        raise ValueError(f"age_years must not be negative, got {age_years}")
    if odometer_miles < 0:
        raise ValueError(f"odometer_miles must not be negative, got {odometer_miles}")

    offer = (cfg if cfg is not None else load_config()).offer
    effective_age = max(float(age_years), 1.0)
    depreciated = (
        msrp_usd * (1.0 - offer.dep_year1) * (1.0 - offer.dep_annual) ** (effective_age - 1.0)
    )
    excess_miles = max(0.0, odometer_miles - effective_age * ANNUAL_MILES_ALLOWANCE)
    return max(0.0, depreciated - offer.miles_adj_per_mile * excess_miles)
