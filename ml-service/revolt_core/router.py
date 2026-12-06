"""§7.7 — disposition router, ``router.route()``.

First match wins:

1. ``CELL_IMBALANCE`` flag **or** ``LCB < warranty_soh_floor``  ``SECOND_LIFE``
2. ``LCB ≥ cpo_min_lcb`` **and** no ``RECALL_OPEN`` **and** CI half-width
   ``≤ cpo_max_ci_half`` **and** warranty remaining  ``CPO``. "Warranty remaining" follows
   §7.6: both warranty years and warranty miles must be left, because a car past either limit is
   out of cover however much of the other remains.
3. CI half-width ``> wholesale_ci_half`` **or** LCB at resale + ``reserve_horizon_months``
   ``< wholesale_min_future_lcb``  ``WHOLESALE``
4. otherwise  ``RETAIL``

Every threshold comes from ``config/revolt.yaml`` (``router`` section). The reasons list records
each check the router evaluated, so the UI can explain the badge.
"""

from __future__ import annotations

from collections.abc import Iterable

from revolt_core.config import ReVoltConfig
from revolt_core.offer import ForecastAt
from revolt_core.types import Flag, FusionResult, Route, RouteDecision, WarrantyInfo

__all__ = ["ci_half_width", "route"]


def ci_half_width(fusion_result: FusionResult, cfg: ReVoltConfig) -> float:
    """Half the width of the 90% CI (§7.7's "CI half-width"), in SoH points."""
    return cfg.fusion.z90 * fusion_result.sigma


def route(
    fusion_result: FusionResult,
    forecast_at: ForecastAt,
    warranty_info: WarrantyInfo,
    cfg: ReVoltConfig,
    *,
    odometer_miles: float,
    flags: Iterable[Flag] | None = None,
) -> RouteDecision:
    """Return the first matching disposition and the reasons behind it (CLAUDE.md §7.7).

    Args:
        fusion_result: The fused SoH (its ``lcb`` and ``sigma`` drive the rules).
        forecast_at: ``t_years -> (mean, sigma)`` from the §7.6 filter.
        warranty_info: Warranty terms and the appraisal date.
        cfg: The loaded config (``router`` and ``fusion.z90``).
        odometer_miles: Current odometer, for the warranty mileage check (§7.6).
        flags: The appraisal's flags; defaults to the fusion's own.

    Returns:
        :class:`~revolt_core.types.RouteDecision` with the route and human-readable reasons.
    """
    flags = frozenset(fusion_result.flags if flags is None else flags)
    router_cfg = cfg.router
    lcb = fusion_result.lcb
    ci_half = ci_half_width(fusion_result, cfg)
    floor = warranty_info.soh_floor_pct
    years_remaining = warranty_info.years_remaining()
    miles_remaining = warranty_info.miles_remaining(odometer_miles)
    # §7.6: cover ends at whichever limit is reached first, so both must remain.
    warranty_remaining = years_remaining > 0 and miles_remaining > 0

    horizon_years = cfg.offer.reserve_horizon_months / 12.0
    future_mean, future_sigma = forecast_at(horizon_years)
    future_lcb = future_mean - cfg.fusion.z90 * future_sigma

    reasons: list[str] = []

    if Flag.CELL_IMBALANCE in flags or lcb < floor:
        trigger = (
            "CELL_IMBALANCE flag"
            if Flag.CELL_IMBALANCE in flags
            else f"LCB {lcb:.1f} < warranty floor {floor:.0f}"
        )
        reasons.append(f"rule 1: {trigger}")
        return RouteDecision(
            route=Route.SECOND_LIFE,
            reasons=tuple(reasons + ["SECOND_LIFE (rule 1: pack needs a second life)"]),
        )
    reasons.append(f"rule 1: no CELL_IMBALANCE, LCB {lcb:.1f} >= floor {floor:.0f}")

    if years_remaining <= 0:
        reasons.append("rule 2: no warranty years remaining")
    if miles_remaining <= 0:
        reasons.append(
            "rule 2: warranty mileage exhausted "
            f"({odometer_miles:.0f} >= {warranty_info.miles:.0f} mi)"
        )
    if Flag.RECALL_OPEN in flags:
        reasons.append("rule 2: RECALL_OPEN")
    if lcb < router_cfg.cpo_min_lcb:
        reasons.append(f"rule 2: LCB {lcb:.1f} < {router_cfg.cpo_min_lcb:.0f}")
    if ci_half > router_cfg.cpo_max_ci_half:
        reasons.append(f"rule 2: CI half-width {ci_half:.2f} > {router_cfg.cpo_max_ci_half:.1f}")
    if (
        warranty_remaining
        and Flag.RECALL_OPEN not in flags
        and lcb >= router_cfg.cpo_min_lcb
        and ci_half <= router_cfg.cpo_max_ci_half
    ):
        reasons.append(
            f"rule 2: LCB {lcb:.1f} >= {router_cfg.cpo_min_lcb:.0f}, "
            f"CI half-width {ci_half:.2f} <= {router_cfg.cpo_max_ci_half:.1f}, "
            f"no recall, warranty remaining ({years_remaining:.1f} y / "
            f"{miles_remaining:.0f} mi)"
        )
        return RouteDecision(
            route=Route.CPO,
            reasons=tuple(reasons + ["CPO (rule 2: certified pre-owned)"]),
        )

    if ci_half > router_cfg.wholesale_ci_half:
        reasons.append(f"rule 3: CI half-width {ci_half:.2f} > {router_cfg.wholesale_ci_half:.1f}")
        return RouteDecision(
            route=Route.WHOLESALE,
            reasons=tuple(reasons + ["WHOLESALE (rule 3: too uncertain to retail)"]),
        )
    if future_lcb < router_cfg.wholesale_min_future_lcb:
        reasons.append(
            f"rule 3: LCB in {cfg.offer.reserve_horizon_months:.0f} months "
            f"{future_lcb:.1f} < {router_cfg.wholesale_min_future_lcb:.0f}"
        )
        return RouteDecision(
            route=Route.WHOLESALE,
            reasons=tuple(reasons + ["WHOLESALE (rule 3: resale risk)"]),
        )
    reasons.append(
        f"rule 3: CI half-width {ci_half:.2f} <= {router_cfg.wholesale_ci_half:.1f} and "
        f"future LCB {future_lcb:.1f} >= {router_cfg.wholesale_min_future_lcb:.0f}"
    )

    return RouteDecision(
        route=Route.RETAIL,
        reasons=tuple(reasons + ["RETAIL (rule 4: sell with a certificate)"]),
    )
