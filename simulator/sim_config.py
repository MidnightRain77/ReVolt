"""Typed access to ``simulator/sim_config.yaml`` — constants that exist to generate data.

The rules are the same as ``config/revolt.yaml`` (CLAUDE.md §7.8): every key is
``{value, unit, source}`` and is validated, so the simulator has no magic numbers either. The
difference is scope: nothing here is used by an algorithm, so the two files never disagree
about a value the product actually computes with.

    from simulator.sim_config import load_sim_config

    sim = load_sim_config()
    sim.meta.as_of                          # date(2026, 12, 1) — the snapshot date
    sim.fleet.cell_fault_share              # 0.025
    sim.fleet.source("cell_fault_share")    # 'CLAUDE.md §9'
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError
from revolt_core.config import ConfigError, Section, build_section

__all__ = [
    "DEFAULT_SIM_CONFIG_PATH",
    "SIM_CONFIG_PATH_ENV",
    "FleetSim",
    "ListingsSim",
    "ObdSim",
    "ReportSim",
    "SessionsSim",
    "SimConfig",
    "SimConfigError",
    "SimMeta",
    "SohSim",
    "VisitsSim",
    "clear_sim_config_cache",
    "load_sim_config",
    "resolve_sim_config_path",
]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SIM_CONFIG_PATH = REPO_ROOT / "simulator" / "sim_config.yaml"
SIM_CONFIG_PATH_ENV = "REVOLT_SIM_CONFIG"


class SimConfigError(ConfigError):
    """The simulator config is missing, malformed, or incomplete."""


class SimMeta(BaseModel):
    """Non-constant metadata: the date the generated fleet is observed at."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    as_of: date


class FleetSim(Section):
    """Fleet composition: size, model years, mileage, climate, faults."""

    n: float
    seed: float
    model_year_from: float
    model_year_to: float
    annual_miles_median: float
    annual_miles_sigma: float
    odometer_noise_frac: float
    climate_mild_share: float
    climate_hot_share: float
    climate_cold_share: float
    dcfc_share_beta_a: float
    dcfc_share_beta_b: float
    parked_soc_min: float
    parked_soc_max: float
    lease_share: float
    lease_end_max_months: float
    pack_replaced_share: float
    pack_replaced_min_age_frac: float
    cell_fault_share: float
    open_recall_share: float
    monthly_days: float


class SohSim(Section):
    """The hidden ground-truth SoH model: the effects the physics prior does not know."""

    early_life_drop_pts: float
    early_life_drop_years: float
    high_parked_soc_pct: float
    high_parked_soc_extra_rate: float
    lfp_ageing_factor: float
    model_effect_sigma: float
    vehicle_noise_sigma: float
    soh_min: float
    soh_max: float


class SessionsSim(Section):
    """Tier B evidence: how many charging sessions, and how noisy they are."""

    share_vehicles_with_sessions: float
    max_per_vehicle: float
    window_months: float
    soc_start_min: float
    soc_start_max: float
    delta_soc_min: float
    delta_soc_max: float
    meter_noise_frac: float
    corrupted_share: float
    corrupted_factor_min: float
    corrupted_factor_max: float
    eta_ac_min: float
    eta_ac_max: float
    eta_dc_min: float
    eta_dc_max: float
    ambient_mild_mean: float
    ambient_mild_sd: float
    ambient_hot_mean: float
    ambient_hot_sd: float
    ambient_cold_mean: float
    ambient_cold_sd: float


class ObdSim(Section):
    """Tier A evidence: one SOCE snapshot and 96 cell-group voltages."""

    share_vehicles: float
    soce_noise_sigma: float
    cell_groups: float
    cell_nominal_v: float
    cell_sigma_v: float
    faulty_group_drop_v: float
    pack_temp_offset_c: float
    capture_window_days: float


class VisitsSim(Section):
    """Service-lane history used by the timeline demo."""

    share_vehicles: float
    interval_months: float
    soce_noise_sigma: float


class ListingsSim(Section):
    """Synthetic asking prices, used to fit ``k`` in training."""

    noise_frac: float
    window_days: float
    price_round_usd: float


class ReportSim(Section):
    """Chart and sample-size settings for the fleet summary report."""

    figure_dpi: float
    scatter_points: float
    age_bin_years: float
    dcfc_bins: float
    sample_rows: float


class SimConfig(BaseModel):
    """The whole simulator config plus a hash for the manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: SimMeta
    fleet: FleetSim
    soh: SohSim
    sessions: SessionsSim
    obd: ObdSim
    visits: VisitsSim
    listings: ListingsSim
    report: ReportSim
    config_hash: str


SECTION_MODELS: dict[str, type[Section]] = {
    "fleet": FleetSim,
    "soh": SohSim,
    "sessions": SessionsSim,
    "obd": ObdSim,
    "visits": VisitsSim,
    "listings": ListingsSim,
    "report": ReportSim,
}


def _config_hash(document: Mapping[str, Any]) -> str:
    canonical = yaml.safe_dump(
        document,
        sort_keys=True,
        default_flow_style=False,
        allow_unicode=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse(document: Any, path: Path) -> SimConfig:
    if not isinstance(document, Mapping):
        raise SimConfigError(f"{path} must contain a mapping of sections at the top level")

    expected = [*SECTION_MODELS, "meta"]
    missing = [name for name in expected if name not in document]
    unknown = [name for name in document if name not in expected]
    if missing:
        raise SimConfigError(f"{path} is missing sections: {', '.join(missing)}")
    if unknown:
        raise SimConfigError(
            f"{path} has unknown sections: {', '.join(sorted(str(name) for name in unknown))}"
        )

    try:
        meta = SimMeta.model_validate(document["meta"])
    except ValidationError as exc:
        error = exc.errors()[0]
        raise SimConfigError(f"{path} meta.as_of is invalid — {error['msg']}") from exc

    return SimConfig(
        meta=meta,
        config_hash=_config_hash(document),
        fleet=build_section("fleet", FleetSim, document["fleet"]),
        soh=build_section("soh", SohSim, document["soh"]),
        sessions=build_section("sessions", SessionsSim, document["sessions"]),
        obd=build_section("obd", ObdSim, document["obd"]),
        visits=build_section("visits", VisitsSim, document["visits"]),
        listings=build_section("listings", ListingsSim, document["listings"]),
        report=build_section("report", ReportSim, document["report"]),
    )


def resolve_sim_config_path(path: str | Path | None = None) -> Path:
    """Return the file to read: explicit path, then ``$REVOLT_SIM_CONFIG``, then the repo."""
    if path is not None:
        return Path(path).expanduser().resolve()
    from_env = os.environ.get(SIM_CONFIG_PATH_ENV)
    if from_env:
        return Path(from_env).expanduser().resolve()
    return DEFAULT_SIM_CONFIG_PATH


@lru_cache(maxsize=4)
def _load_cached(path: Path) -> SimConfig:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SimConfigError(f"cannot read simulator config {path}: {exc}") from exc

    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SimConfigError(f"{path} is not valid YAML: {exc}") from exc

    return _parse(document, path)


def load_sim_config(path: str | Path | None = None) -> SimConfig:
    """Load and validate the simulator config once per file (cached)."""
    return _load_cached(resolve_sim_config_path(path))


def clear_sim_config_cache() -> None:
    """Drop the cached simulator config (tests)."""
    _load_cached.cache_clear()
