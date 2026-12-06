"""Typed, validated access to ``config/revolt.yaml``.

CLAUDE.md §7.8 makes ``config/revolt.yaml`` the single source of truth for every tunable
constant, and §13 requires the config hash in each appraisal for auditability. This module turns
that YAML into Pydantic v2 models: algorithms read plain numbers (``cfg.prior.r_base``) while the
unit and the citation stay reachable (``cfg.prior.unit("r_base")``,
``cfg.prior.source("r_base")``).

    from revolt_core.config import load_config

    cfg = load_config()                    # $REVOLT_CONFIG, else <repo>/config/revolt.yaml
    cfg.prior.r_base                       # 1.5
    cfg.prior.unit("r_base")               # '% SoH / year'
    cfg.prior.source("r_base")             # 'Geotab EV battery study, Jan 2026'
    cfg.config_hash                        # sha256 of the canonical YAML

Failures are loud and early: a missing file, a missing section or key, an unknown key, a
non-numeric value, or a constant without a ``source`` raises :class:`ConfigError` at load time.

All values are exposed as ``float`` (YAML integers are coerced) so the algorithms never need a
cast; the hash covers the canonical document, not the file's whitespace or comments.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

__all__ = [
    "CONFIG_PATH_ENV",
    "DEFAULT_CONFIG_PATH",
    "REPO_ROOT",
    "CapacityConfig",
    "ConfigError",
    "Constant",
    "FusionConfig",
    "OfferConfig",
    "PriorConfig",
    "ReVoltConfig",
    "ResidualConfig",
    "RouterConfig",
    "Section",
    "TierAConfig",
    "TimelineConfig",
    "build_section",
    "clear_config_cache",
    "load_config",
    "resolve_config_path",
]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "revolt.yaml"
CONFIG_PATH_ENV = "REVOLT_CONFIG"


class ConfigError(RuntimeError):
    """The config file is missing, unreadable, malformed, or incomplete."""


class Constant(BaseModel):
    """One tunable: the number the code uses, its unit, and where it came from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float
    unit: str
    source: str

    @field_validator("unit")
    @classmethod
    def _unit_present(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('unit is blank — use "-" for a dimensionless value')
        return value.strip()

    @field_validator("source")
    @classmethod
    def _source_present(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(
                "source is blank — every constant needs a citation, 'assumption' "
                "or 'design choice'"
            )
        return value.strip()


class Section(BaseModel):
    """Base class for a config section: plain floats plus per-key metadata.

    Subclasses declare one field per YAML key; ``meta`` keeps the matching
    :class:`Constant` so the unit and source of any value can be looked up.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: dict[str, Constant] = Field(default_factory=dict, exclude=True, repr=False)

    def constant(self, key: str) -> Constant:
        """Return the full ``{value, unit, source}`` record for ``key``."""
        try:
            return self.meta[key]
        except KeyError as exc:
            raise ConfigError(f"'{key}' is not a constant of {type(self).__name__}") from exc

    def unit(self, key: str) -> str:
        """Return the unit of ``key`` (``"-"`` when dimensionless)."""
        return self.constant(key).unit

    def source(self, key: str) -> str:
        """Return the citation / ``assumption`` / ``design choice`` of ``key``."""
        return self.constant(key).source


_SectionT = TypeVar("_SectionT", bound=Section)


class CapacityConfig(Section):
    """§7.1 — capacity estimate from charging sessions (Tier B)."""

    min_delta_soc_pct: float
    eta_ac: float
    eta_dc: float
    cold_threshold_c: float
    min_sessions: float
    sigma_b_floor: float


class PriorConfig(Section):
    """§7.2 — physics prior (Tiers C + D)."""

    r_base: float
    r_dcfc: float
    r_hot: float
    dcfc_heavy_share: float
    sigma_prior: float


class ResidualConfig(Section):
    """§7.3 — ML residual model (Tier C)."""

    sigma_c_floor: float


class TierAConfig(Section):
    """§7.4 — measured / partner evidence and the cell-imbalance test."""

    sigma_obd: float
    sigma_partner: float
    bias_partner: float
    imbalance_z: float
    imbalance_min_mv: float
    imbalance_sigma_mult: float


class FusionConfig(Section):
    """§7.5 — inverse-variance fusion and the conflict check."""

    conflict_k: float
    z90: float


class TimelineConfig(Section):
    """§7.6 — Kalman timeline and service-lane alerts."""

    q_soh: float
    q_rate: float
    tau_warranty: float
    acq_min_lcb: float
    outlier_rate_gap: float


class OfferConfig(Section):
    """§7.7 — risk-aware trade-in offer."""

    k_usd_per_soh_pt: float
    reserve_horizon_months: float
    dep_year1: float
    dep_annual: float
    miles_adj_per_mile: float


class RouterConfig(Section):
    """§7.7 — disposition router (first match wins)."""

    cpo_min_lcb: float
    cpo_max_ci_half: float
    wholesale_ci_half: float
    wholesale_min_future_lcb: float


class ReVoltConfig(BaseModel):
    """The whole config: one attribute per §7.8 section plus the audit hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    capacity: CapacityConfig
    prior: PriorConfig
    residual: ResidualConfig
    tierA: TierAConfig
    fusion: FusionConfig
    timeline: TimelineConfig
    offer: OfferConfig
    router: RouterConfig
    config_hash: str


SECTIONS: dict[str, type[Section]] = {
    "capacity": CapacityConfig,
    "prior": PriorConfig,
    "residual": ResidualConfig,
    "tierA": TierAConfig,
    "fusion": FusionConfig,
    "timeline": TimelineConfig,
    "offer": OfferConfig,
    "router": RouterConfig,
}


def _canonical_yaml(document: Mapping[str, Any]) -> str:
    """Serialise the document deterministically, so only content affects the hash."""
    return yaml.safe_dump(
        document,
        sort_keys=True,
        default_flow_style=False,
        allow_unicode=True,
    )


def _config_hash(document: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_yaml(document).encode("utf-8")).hexdigest()


def _first_error(exc: ValidationError) -> str:
    error = exc.errors()[0]
    location = ".".join(str(part) for part in error["loc"])
    return f"{location}: {error['msg']}" if location else str(error["msg"])


def build_section(name: str, model: type[_SectionT], raw: Any) -> _SectionT:
    """Validate one ``{key: {value, unit, source}}`` mapping into its section model.

    Public so other config files in the repo (``simulator/sim_config.yaml``) can reuse the
    exact same validation rules instead of growing a second, weaker parser.
    """
    if not isinstance(raw, Mapping):
        raise ConfigError(
            f"config section '{name}' must be a mapping of keys to {{value, unit, source}}"
        )

    expected = [key for key in model.model_fields if key != "meta"]
    missing = [key for key in expected if key not in raw]
    unknown = [key for key in raw if key not in expected]
    if missing:
        raise ConfigError(f"config section '{name}' is missing keys: {', '.join(missing)}")
    if unknown:
        raise ConfigError(
            f"config section '{name}' has unknown keys: "
            f"{', '.join(sorted(str(key) for key in unknown))}"
        )

    constants: dict[str, Constant] = {}
    for key in expected:
        entry = raw[key]
        where = f"'{name}.{key}'"
        if not isinstance(entry, Mapping):
            raise ConfigError(f"{where} must be a mapping with value, unit and source")
        if "value" not in entry:
            raise ConfigError(f"{where} has no value")
        if not str(entry.get("unit") or "").strip():
            raise ConfigError(f'{where} has no unit — use "-" for a dimensionless value')
        if not str(entry.get("source") or "").strip():
            raise ConfigError(
                f"{where} has no source — every constant needs a citation, 'assumption' "
                "or 'design choice'"
            )
        try:
            constants[key] = Constant.model_validate(dict(entry))
        except ValidationError as exc:
            raise ConfigError(f"{where} is invalid — {_first_error(exc)}") from exc

    return model(meta=constants, **{key: constants[key].value for key in expected})


def _parse(document: Any, path: Path) -> ReVoltConfig:
    if not isinstance(document, Mapping):
        raise ConfigError(
            f"{path} must contain a mapping of sections ({', '.join(SECTIONS)}) at the top level"
        )

    missing = [name for name in SECTIONS if name not in document]
    unknown = [name for name in document if name not in SECTIONS]
    if missing:
        raise ConfigError(f"{path} is missing sections: {', '.join(missing)}")
    if unknown:
        raise ConfigError(
            f"{path} has unknown sections: {', '.join(sorted(str(name) for name in unknown))}"
        )

    return ReVoltConfig(
        config_hash=_config_hash(document),
        capacity=build_section("capacity", CapacityConfig, document["capacity"]),
        prior=build_section("prior", PriorConfig, document["prior"]),
        residual=build_section("residual", ResidualConfig, document["residual"]),
        tierA=build_section("tierA", TierAConfig, document["tierA"]),
        fusion=build_section("fusion", FusionConfig, document["fusion"]),
        timeline=build_section("timeline", TimelineConfig, document["timeline"]),
        offer=build_section("offer", OfferConfig, document["offer"]),
        router=build_section("router", RouterConfig, document["router"]),
    )


def resolve_config_path(path: str | Path | None = None) -> Path:
    """Return the config file to read: explicit path, then ``$REVOLT_CONFIG``, then the repo."""
    if path is not None:
        return Path(path).expanduser().resolve()
    from_env = os.environ.get(CONFIG_PATH_ENV)
    if from_env:
        return Path(from_env).expanduser().resolve()
    return DEFAULT_CONFIG_PATH


@lru_cache(maxsize=8)
def _load_cached(path: Path) -> ReVoltConfig:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(
            f"cannot read config file {path}: {exc} — set {CONFIG_PATH_ENV} or create "
            f"{DEFAULT_CONFIG_PATH}"
        ) from exc

    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc

    return _parse(document, path)


def load_config(path: str | Path | None = None) -> ReVoltConfig:
    """Load and validate the config once per file (cached), raising :class:`ConfigError`."""
    return _load_cached(resolve_config_path(path))


def clear_config_cache() -> None:
    """Drop the cached config (tests, and future hot-reload support)."""
    _load_cached.cache_clear()
