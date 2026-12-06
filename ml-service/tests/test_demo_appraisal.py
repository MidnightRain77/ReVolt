"""The four demo cars through ``appraise()`` end to end (CLAUDE.md §11).

Each car has to trigger one product moment: tight CI → CPO, no evidence → a wide cautious
offer, cell imbalance → second life, a fast-ageing pack → a warranty window alert.
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from revolt_core.config import load_config
from revolt_core.demo_adapter import record_to_appraisal_inputs
from revolt_core.pipeline import Artefacts, appraise, load_artefacts
from revolt_core.types import (
    Alert,
    AppraisalEvidence,
    AppraisalResult,
    ChargerType,
    ChargeSession,
    Flag,
    Route,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "data" / "demo"
CFG = load_config()


@pytest.fixture(scope="module")
def fleet() -> dict[str, Any]:
    return json.loads((DEMO_DIR / "demo_cars.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def as_of(fleet: dict[str, Any]) -> date:
    return date.fromisoformat(fleet["as_of"])


@pytest.fixture(scope="module")
def bundle() -> Artefacts:
    return load_artefacts(cfg=CFG)


@pytest.fixture(scope="module")
def cars(fleet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {car["scenario"]: car for car in fleet["cars"]}


def _appraise(
    record: dict[str, Any],
    bundle: Artefacts,
    as_of: date,
    evidence: AppraisalEvidence | None = None,
) -> AppraisalResult:
    facts, base_evidence, spec = record_to_appraisal_inputs(record, as_of)
    return appraise(facts, evidence or base_evidence, CFG, bundle, spec=spec)


def _ci_half(result: AppraisalResult) -> float:
    return (result.fusion.ci_high - result.fusion.ci_low) / 2.0


def _car2_sessions() -> tuple[ChargeSession, ...]:
    with (DEMO_DIR / "car2_charging.csv").open(newline="", encoding="utf-8") as handle:
        return tuple(
            ChargeSession(
                delta_soc_pct=float(row["soc_end"]) - float(row["soc_start"]),
                kwh_grid=float(row["kwh_grid"]),
                charger_type=ChargerType(row["charger_type"]),
                ambient_c=float(row["ambient_c"]),
                started_at=date.fromisoformat(row["started_at"]),
            )
            for row in csv.DictReader(handle)
        )


def test_car1_healthy_is_certified(cars, bundle, as_of) -> None:
    result = _appraise(cars["healthy"], bundle, as_of)

    assert result.route.route is Route.CPO
    assert Flag.CONFLICT not in result.flags
    assert _ci_half(result) <= CFG.router.cpo_max_ci_half
    assert result.fusion.lcb >= CFG.router.cpo_min_lcb
    assert result.offer.k_source in {"fit", "config"}
    assert len(result.shap_top) == 5


def test_car2_vin_only_is_wholesale(cars, bundle, as_of) -> None:
    result = _appraise(cars["mystery"], bundle, as_of)

    assert result.route.route is Route.WHOLESALE
    assert Flag.LOW_EVIDENCE in result.flags
    assert _ci_half(result) > CFG.router.wholesale_ci_half
    assert result.ladder.next_evidence == "+ charging history"


def test_car2_with_the_uploaded_charging_history_earns_a_bonus(cars, bundle, as_of) -> None:
    facts, base_evidence, spec = record_to_appraisal_inputs(cars["mystery"], as_of)
    evidence = AppraisalEvidence(obd=base_evidence.obd, charge_sessions=_car2_sessions())

    result = appraise(facts, evidence, CFG, bundle, spec=spec)

    assert result.route.route in {Route.CPO, Route.RETAIL}
    assert _ci_half(result) <= 1.5
    assert result.ladder.evidence_bonus_usd > 0
    assert result.offer.k_source == bundle.k_source


def test_car3_abused_pack_goes_to_second_life(cars, bundle, as_of) -> None:
    result = _appraise(cars["abused"], bundle, as_of)

    assert Flag.CELL_IMBALANCE in result.flags
    assert result.route.route is Route.SECOND_LIFE


def test_car4_service_history_raises_a_warranty_window_alert(cars, bundle, as_of) -> None:
    result = _appraise(cars["fast_ager"], bundle, as_of)

    kinds = {alert.kind for alert in result.alerts}
    assert Alert.WARRANTY_WINDOW in kinds
    assert result.p_below_floor > CFG.timeline.tau_warranty
    assert len(result.forecast) == 11
