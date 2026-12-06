"""§7.7 — risk-aware offer, the Evidence Bonus ladder and the fitted ``k``.

    Offer = V_book + k·(LCB − SoH_ref) − Reserve
    Reserve = Φ((floor − μ_f) / σ_f) · pack_replacement_cost · (1 − coverage)

``μ_f``/``σ_f`` are the §7.6 forecast at resale + ``reserve_horizon_months``; ``coverage`` is 1
when the warranty still covers that date, else 0.

``k`` comes from the trained bundle (``k_fit.json``, §7.7 "refit from synthetic listings") when
that file is present and sane, and from ``config/revolt.yaml`` otherwise. The offer records which
one priced it in ``k_source`` so the API can report it.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from revolt_core.config import ReVoltConfig, load_config
from revolt_core.residual import DEFAULT_ARTIFACTS_DIR, LATEST_NAME
from revolt_core.stats import normal_cdf
from revolt_core.types import (
    EvidenceLadder,
    FusionResult,
    LadderStep,
    OfferBreakdown,
    WarrantyInfo,
)

__all__ = [
    "K_SOURCE_CONFIG",
    "K_SOURCE_FIT",
    "ForecastAt",
    "evidence_ladder",
    "k_for",
    "load_k_fit",
    "price",
    "resolve_k",
]

K_SOURCE_FIT = "fit"
K_SOURCE_CONFIG = "config"

#: ``(t_years) -> (mean, sigma)`` of SoH at that horizon, i.e. ``timeline.forecast`` bound
#: to one state.
ForecastAt = Callable[[float], tuple[float, float]]

DAYS_PER_YEAR = 365.25


def load_k_fit(
    version: str | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> dict[str, Any] | None:
    """Read ``k_fit.json`` from a trained bundle, or ``None`` when it is not there.

    ``version`` defaults to what ``LATEST`` points at. A missing directory, a missing file or
    unreadable JSON all return ``None`` — the offer then falls back to the config default, which
    is the documented behaviour, not an error.
    """
    directory = Path(artifacts_dir)
    try:
        resolved = version or (directory / LATEST_NAME).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not resolved:
        return None
    try:
        payload = json.loads((directory / resolved / "k_fit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def resolve_k(
    k_fit: Mapping[str, Any] | None,
    cfg: ReVoltConfig,
) -> tuple[float, str]:
    """Pick the fitted ``k`` when it is usable, else the configured default.

    A fitted value is used only when it is a finite, positive number; anything else (a missing
    file, a null, a zero from a degenerate fit) falls back to ``offer.k_usd_per_soh_pt``.

    Returns:
        ``(k_usd_per_soh_pt, k_source)`` where ``k_source`` is ``"fit"`` or ``"config"``.
    """
    default = cfg.offer.k_usd_per_soh_pt
    if k_fit is not None:
        value = k_fit.get("k_usd_per_soh_pt")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            fitted = float(value)
            if math.isfinite(fitted) and fitted > 0:
                return fitted, K_SOURCE_FIT
    return default, K_SOURCE_CONFIG


def k_for(
    version: str | None = None,
    cfg: ReVoltConfig | None = None,
    artifacts_dir: Path | str = DEFAULT_ARTIFACTS_DIR,
) -> tuple[float, str]:
    """Convenience: load ``k_fit.json`` from the bundle and resolve it against the config."""
    config = cfg or load_config()
    return resolve_k(load_k_fit(version=version, artifacts_dir=artifacts_dir), config)


def price(
    fusion_result: FusionResult,
    forecast_at: ForecastAt,
    v_book: float,
    soh_ref: float,
    pack_cost: float,
    warranty_info: WarrantyInfo,
    cfg: ReVoltConfig,
    k: float,
    *,
    k_source: str = K_SOURCE_CONFIG,
) -> OfferBreakdown:
    """Price one trade-in (§7.7).

    Args:
        fusion_result: The fused SoH; its ``lcb`` drives the battery adjustment.
        forecast_at: ``t_years -> (mean, sigma)`` of SoH, from the §7.6 filter.
        v_book: Mock vAuto book value in USD (``mock_vauto.book_value``).
        soh_ref: Cohort median SoH for this model and age (§7.7).
        pack_cost: Pack replacement cost in USD, the reserve's exposure.
        warranty_info: Warranty terms and the appraisal date (for coverage).
        cfg: The loaded config (``offer.reserve_horizon_months``, ``fusion.z90``).
        k: USD per SoH point, from :func:`resolve_k`.
        k_source: ``"fit"`` or ``"config"`` — recorded for the API response.

    Returns:
        :class:`~revolt_core.types.OfferBreakdown` with every line of the waterfall.
    """
    if v_book < 0:
        raise ValueError(f"v_book must not be negative, got {v_book}")
    if pack_cost < 0:
        raise ValueError(f"pack_cost must not be negative, got {pack_cost}")

    horizon_years = cfg.offer.reserve_horizon_months / 12.0
    mean_f, sigma_f = forecast_at(horizon_years)
    if sigma_f <= 0:
        raise ValueError(f"forecast sigma must be positive, got {sigma_f}")

    resale_date = date.fromordinal(
        warranty_info.as_of.toordinal() + round(horizon_years * DAYS_PER_YEAR)
    )
    coverage = 1.0 if warranty_info.covers(resale_date) else 0.0
    p_below = normal_cdf((warranty_info.soh_floor_pct - mean_f) / sigma_f)
    reserve = p_below * pack_cost * (1.0 - coverage)

    battery_adj = k * (fusion_result.lcb - soh_ref)
    offer = v_book + battery_adj - reserve

    return OfferBreakdown(
        v_book_usd=v_book,
        battery_adj_usd=battery_adj,
        reserve_usd=reserve,
        offer_usd=offer,
        k_usd_per_soh_pt=k,
        k_source=k_source,
        soh_ref=soh_ref,
        lcb=fusion_result.lcb,
        p_below_floor=p_below,
        coverage=coverage,
    )


def evidence_ladder(
    stages: Sequence[tuple[str, str, FusionResult | None]],
    *,
    forecast_at: ForecastAt,
    v_book: float,
    soh_ref: float,
    pack_cost: float,
    warranty_info: WarrantyInfo,
    cfg: ReVoltConfig,
    k: float,
    k_source: str = K_SOURCE_CONFIG,
    served: str | None = None,
) -> EvidenceLadder:
    """Price each evidence set and report the deltas (§7.7 Evidence Bonus).

    Args:
        stages: Ordered ``(name, label, fusion_or_none)`` triples — normally prior only,
            ``+ charging``, then ``+ OBD/partner``. ``None`` means that evidence is missing and
            the rung cannot be priced yet.
        served: Name of the stage the appraisal actually used; the caller passes the richest
            available one. Defaults to the last available stage.

    Returns:
        :class:`~revolt_core.types.EvidenceLadder`. ``evidence_bonus_usd`` is the richest
        available offer minus the prior-only offer; ``next_evidence`` names the first missing
        rung and ``next_achievable_bonus_usd`` stays ``None`` until that evidence exists, because
        pricing it without the data would be a made-up number.
    """
    steps: list[LadderStep] = []
    first_offer: float | None = None
    available_names: list[str] = []
    missing_label: str | None = None

    for name, label, fusion in stages:
        if fusion is None:
            steps.append(LadderStep(name=name, label=label, available=False))
            if missing_label is None:
                missing_label = label
            continue
        breakdown = price(
            fusion,
            forecast_at,
            v_book,
            soh_ref,
            pack_cost,
            warranty_info,
            cfg,
            k,
            k_source=k_source,
        )
        if first_offer is None:
            first_offer = breakdown.offer_usd
        steps.append(
            LadderStep(
                name=name,
                label=label,
                available=True,
                offer=breakdown,
                bonus_usd=breakdown.offer_usd - first_offer,
            )
        )
        available_names.append(name)

    richest = next(
        (step for step in reversed(steps) if step.available and step.offer is not None), None
    )
    served_name = served or (available_names[-1] if available_names else None)
    served_step = next((step for step in steps if step.name == served_name and step.offer), None)
    bonus = 0.0
    if served_step is not None and first_offer is not None and served_step.offer is not None:
        bonus = served_step.offer.offer_usd - first_offer

    next_evidence = None
    if richest is not None and available_names:
        later_missing = [step for step in steps[steps.index(richest) + 1 :] if not step.available]
        next_evidence = later_missing[0].label if later_missing else None
    elif missing_label is not None:
        next_evidence = missing_label

    return EvidenceLadder(
        steps=tuple(steps),
        evidence_bonus_usd=bonus,
        next_evidence=next_evidence,
        next_achievable_bonus_usd=None,
    )
