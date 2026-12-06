"""The fitted-``k`` resolver: artefact value first, config default second."""

from __future__ import annotations

import json
from datetime import date

import pytest
from revolt_core.config import load_config
from revolt_core.offer import (
    K_SOURCE_CONFIG,
    K_SOURCE_FIT,
    k_for,
    load_k_fit,
    price,
    resolve_k,
)
from revolt_core.types import EvidenceSource, FusionResult, Tier, WarrantyInfo

CFG = load_config()


def _fusion() -> FusionResult:
    return FusionResult(
        soh_mean=89.2,
        sigma=0.59,
        ci_low=88.22,
        ci_high=90.16,
        lcb=88.22,
        flags=(),
    )


def _warranty() -> WarrantyInfo:
    return WarrantyInfo(8, 120_000, 70.0, date(2031, 3, 1), date(2026, 12, 1))


def test_the_fitted_value_wins_when_it_is_present() -> None:
    k, source = resolve_k({"k_usd_per_soh_pt": 108.87}, CFG)

    assert k == pytest.approx(108.87)
    assert source == K_SOURCE_FIT


def test_the_config_default_is_used_when_the_fit_is_missing() -> None:
    k, source = resolve_k(None, CFG)

    assert k == pytest.approx(CFG.offer.k_usd_per_soh_pt)
    assert source == K_SOURCE_CONFIG
    assert source == "config"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"k_usd_per_soh_pt": None},
        {"k_usd_per_soh_pt": 0},
        {"k_usd_per_soh_pt": -12.0},
        {"k_usd_per_soh_pt": float("nan")},
        {"k_usd_per_soh_pt": float("inf")},
        {"k_usd_per_soh_pt": "120"},
    ],
)
def test_an_unusable_fit_falls_back_to_the_config(payload: dict[str, object]) -> None:
    k, source = resolve_k(payload, CFG)

    assert k == pytest.approx(CFG.offer.k_usd_per_soh_pt)
    assert source == K_SOURCE_CONFIG


def test_load_k_fit_reads_the_latest_bundle(tmp_path) -> None:
    version = "rv-20260101-abcdef0"
    (tmp_path / version).mkdir()
    (tmp_path / "LATEST").write_text(version + "\n", encoding="utf-8")
    (tmp_path / version / "k_fit.json").write_text(
        json.dumps({"k_usd_per_soh_pt": 108.87}), encoding="utf-8"
    )

    assert load_k_fit(artifacts_dir=tmp_path) == {"k_usd_per_soh_pt": 108.87}
    k, source = k_for(artifacts_dir=tmp_path, cfg=CFG)
    assert (k, source) == (pytest.approx(108.87), K_SOURCE_FIT)


def test_load_k_fit_returns_none_without_a_bundle(tmp_path) -> None:
    assert load_k_fit(artifacts_dir=tmp_path) is None
    assert k_for(artifacts_dir=tmp_path, cfg=CFG)[1] == K_SOURCE_CONFIG


def test_the_offer_records_which_k_priced_it() -> None:
    breakdown = price(
        _fusion(),
        lambda _t: (74.0, 3.0),
        25_000.0,
        90.0,
        15_000.0,
        _warranty(),
        CFG,
        108.87,
        k_source=K_SOURCE_FIT,
    )

    assert breakdown.k_usd_per_soh_pt == pytest.approx(108.87)
    assert breakdown.k_source == "fit"
    # 25,000 + 108.87 · (88.22 − 90) − reserve
    assert breakdown.battery_adj_usd == pytest.approx(108.87 * -1.78, abs=1e-9)
    assert breakdown.offer_usd == pytest.approx(
        25_000.0 + breakdown.battery_adj_usd - breakdown.reserve_usd
    )


def test_the_offer_prices_the_configured_default_identically_when_asked() -> None:
    breakdown = price(
        _fusion(),
        lambda _t: (74.0, 3.0),
        25_000.0,
        90.0,
        15_000.0,
        _warranty(),
        CFG,
        CFG.offer.k_usd_per_soh_pt,
    )

    assert breakdown.k_source == K_SOURCE_CONFIG
    assert breakdown.k_usd_per_soh_pt == pytest.approx(CFG.offer.k_usd_per_soh_pt)


def test_the_reserve_is_zero_when_the_warranty_covers_the_resale_date() -> None:
    covered = WarrantyInfo(8, 120_000, 70.0, date(2031, 3, 1), date(2026, 12, 1))
    breakdown = price(
        _fusion(),
        lambda _t: (74.0, 3.0),
        25_000.0,
        90.0,
        15_000.0,
        covered,
        CFG,
        120.0,
    )

    assert breakdown.coverage == 1.0
    assert breakdown.reserve_usd == 0.0


def test_a_prior_source_stays_available_for_the_ladder_baseline() -> None:
    source = EvidenceSource(name="prior_ml", tier=Tier.D, soh=90.0, sigma=3.0)

    assert source.tier.trust == 1
