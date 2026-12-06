"""Tests for revolt_core.config: the YAML contract, the hash and the fail-fast rules."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from revolt_core.config import (
    CONFIG_PATH_ENV,
    DEFAULT_CONFIG_PATH,
    ConfigError,
    clear_config_cache,
    load_config,
)

REQUIRED: dict[str, tuple[str, ...]] = {
    "capacity": (
        "min_delta_soc_pct",
        "eta_ac",
        "eta_dc",
        "cold_threshold_c",
        "min_sessions",
        "sigma_b_floor",
    ),
    "prior": ("r_base", "r_dcfc", "r_hot", "dcfc_heavy_share", "sigma_prior"),
    "residual": ("sigma_c_floor",),
    "tierA": (
        "sigma_obd",
        "sigma_partner",
        "bias_partner",
        "imbalance_z",
        "imbalance_min_mv",
        "imbalance_sigma_mult",
    ),
    "fusion": ("conflict_k", "z90"),
    "timeline": ("q_soh", "q_rate", "tau_warranty", "acq_min_lcb", "outlier_rate_gap"),
    "offer": (
        "k_usd_per_soh_pt",
        "reserve_horizon_months",
        "dep_year1",
        "dep_annual",
        "miles_adj_per_mile",
    ),
    "router": (
        "cpo_min_lcb",
        "cpo_max_ci_half",
        "wholesale_ci_half",
        "wholesale_min_future_lcb",
    ),
}


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv(CONFIG_PATH_ENV, raising=False)
    clear_config_cache()
    yield
    clear_config_cache()


def _document() -> dict[str, Any]:
    return yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))


def _write(document: dict[str, Any], tmp_path: Path) -> Path:
    path = tmp_path / "revolt.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


def test_real_config_loads_every_section_and_key() -> None:
    cfg = load_config()

    assert set(cfg.model_dump()) - {"config_hash"} == set(REQUIRED)
    for section, keys in REQUIRED.items():
        loaded = getattr(cfg, section)
        assert set(type(loaded).model_fields) - {"meta"} == set(keys), section
        for key in keys:
            assert isinstance(getattr(loaded, key), float), f"{section}.{key}"
            assert loaded.unit(key), f"{section}.{key} has no unit"
            assert loaded.source(key), f"{section}.{key} has no source"


def test_values_match_the_seed_config_and_are_plain_numbers() -> None:
    cfg = load_config()

    assert cfg.prior.r_base == 1.5
    assert cfg.prior.r_dcfc == 1.5
    assert cfg.capacity.min_delta_soc_pct == 30
    assert cfg.capacity.eta_dc == 0.93
    assert cfg.tierA.bias_partner == -2.0
    assert cfg.fusion.z90 == pytest.approx(1.645)
    assert cfg.timeline.acq_min_lcb == 85
    assert cfg.offer.k_usd_per_soh_pt == 120
    assert cfg.router.cpo_min_lcb == 80
    assert cfg.residual.sigma_c_floor == 1.0


def test_unit_and_source_stay_accessible() -> None:
    cfg = load_config()

    assert cfg.prior.unit("r_base") == "% SoH / year"
    assert cfg.prior.source("r_base") == "Geotab EV battery study, Jan 2026"
    assert cfg.tierA.source("bias_partner").startswith("Lyteflo study")
    assert cfg.tierA.constant("imbalance_min_mv").value == 25
    assert cfg.capacity.unit("min_delta_soc_pct") == "% SOC"


def test_config_hash_is_sha256_of_the_canonical_yaml() -> None:
    cfg = load_config()
    canonical = yaml.safe_dump(
        _document(), sort_keys=True, default_flow_style=False, allow_unicode=True
    )

    assert cfg.config_hash == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert len(cfg.config_hash) == 64
    assert int(cfg.config_hash, 16) >= 0  # hexadecimal


def test_config_hash_ignores_comments_key_order_and_whitespace(tmp_path: Path) -> None:
    cfg = load_config()
    document = _document()
    reordered = {name: document[name] for name in reversed(list(document))}
    path = tmp_path / "revolt.yaml"
    path.write_text(
        "# reformatted copy — comments and order must not change the hash\n"
        + yaml.safe_dump(reordered, sort_keys=False),
        encoding="utf-8",
    )

    assert load_config(path).config_hash == cfg.config_hash


def test_missing_source_raises_a_clear_error(tmp_path: Path) -> None:
    document = _document()
    del document["prior"]["r_base"]["source"]

    with pytest.raises(ConfigError, match=r"prior\.r_base.*source"):
        load_config(_write(document, tmp_path))


def test_blank_source_raises_a_clear_error(tmp_path: Path) -> None:
    document = _document()
    document["fusion"]["z90"]["source"] = "   "

    with pytest.raises(ConfigError, match=r"fusion\.z90.*source"):
        load_config(_write(document, tmp_path))


def test_missing_key_raises(tmp_path: Path) -> None:
    document = _document()
    del document["offer"]["dep_year1"]

    with pytest.raises(ConfigError, match=r"offer.*missing keys.*dep_year1"):
        load_config(_write(document, tmp_path))


def test_unknown_key_raises(tmp_path: Path) -> None:
    document = _document()
    document["router"]["cpo_min_lcb_typo"] = {
        "value": 1,
        "unit": "-",
        "source": "assumption",
    }

    with pytest.raises(ConfigError, match=r"router.*unknown keys.*cpo_min_lcb_typo"):
        load_config(_write(document, tmp_path))


def test_missing_section_raises(tmp_path: Path) -> None:
    document = _document()
    del document["timeline"]

    with pytest.raises(ConfigError, match=r"missing sections.*timeline"):
        load_config(_write(document, tmp_path))


def test_non_numeric_value_raises(tmp_path: Path) -> None:
    document = _document()
    document["capacity"]["eta_ac"]["value"] = "ninety percent"

    with pytest.raises(ConfigError, match=r"capacity\.eta_ac"):
        load_config(_write(document, tmp_path))


def test_missing_file_raises_with_the_path(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"cannot read config file.*nope\.yaml"):
        load_config(tmp_path / "nope.yaml")


def test_env_var_selects_the_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = _document()
    document["prior"]["r_base"]["value"] = 2.0
    path = _write(document, tmp_path)
    monkeypatch.setenv(CONFIG_PATH_ENV, str(path))

    assert load_config().prior.r_base == 2.0


def test_loaded_config_is_cached_per_file() -> None:
    first = load_config()
    second = load_config()

    assert first is second

    clear_config_cache()
    assert load_config() is not first
