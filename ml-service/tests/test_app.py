"""The ml-service HTTP surface, through ``fastapi.testclient.TestClient`` (CLAUDE.md §10, §13).

The golden numbers G3–G6 are recomputed *through the API* — not by calling ``revolt_core``
directly — so a schema or wiring change that alters a priced number fails here.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from app.main import create_app
from fastapi.testclient import TestClient
from revolt_core.config import load_config

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "data" / "demo"
CFG = load_config()

SOH_TOL = 0.01
SIGMA_TOL = 0.001
USD_TOL = 1.0


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def fleet() -> dict[str, Any]:
    return json.loads((DEMO_DIR / "demo_cars.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def car1(fleet: dict[str, Any]) -> dict[str, Any]:
    return next(car for car in fleet["cars"] if car["scenario"] == "healthy")


def _appraisal_payload(
    record: dict[str, Any], as_of: str, *, evidence: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Turn a demo-car record into the ``AppraisalRequest`` body."""
    if evidence is None:
        evidence = {
            "obd": (
                {
                    "soce_pct": record["evidence"]["obd"]["soce_pct"],
                    "cell_voltages_v": record["evidence"]["obd"]["cell_voltages_v"],
                    "pack_temp_c": record["evidence"]["obd"].get("pack_temp_c"),
                }
                if record["evidence"].get("obd")
                else None
            ),
            "charge_sessions": [
                {
                    "delta_soc_pct": session["soc_end"] - session["soc_start"],
                    "kwh_grid": session["kwh_grid"],
                    "charger_type": session["charger_type"],
                    "ambient_c": session.get("ambient_c"),
                    "started_at": session["started_at"],
                }
                for session in record["evidence"].get("charge_sessions") or []
            ],
            "service_visits": [
                {
                    "visited_at": visit["visited_at"],
                    "soce_pct": visit["soce_pct"],
                    "odometer_miles": visit["odometer_miles"],
                }
                for visit in record["evidence"].get("service_visits") or []
            ],
        }
    return {
        "as_of": as_of,
        "vehicle": {
            "vin": record["vin"],
            "model_year": record["model_year"],
            "odometer_miles": record["odometer_miles"],
            "climate_zone": record["climate_zone"],
            "in_service_date": record["in_service_date"],
            "pack_replaced_on": record.get("pack_replaced_on"),
            "is_synthetic": record.get("is_synthetic", False),
        },
        "spec": {
            "ev_model_id": record["ev_model_id"],
            "chemistry": record["chemistry"],
            "usable_kwh": record["usable_kwh"],
            "msrp_usd": record["msrp_usd"],
            "pack_replacement_cost_usd": record["pack_replacement_cost_usd"],
            "annual_miles": record["annual_miles"],
            "dcfc_share": record["dcfc_share"],
            "avg_parked_soc": record["avg_parked_soc"],
            "lease_end_months": record.get("lease_end_months"),
            "recall_open": False,
            "warranty": {
                "years": record["warranty"]["years"],
                "miles": record["warranty"]["miles"],
                "soh_floor_pct": record["warranty"]["soh_floor_pct"],
                "ends_on": record["warranty"]["ends_on"],
            },
        },
        "evidence": evidence,
    }


# --------------------------------------------------------------------------- health


def test_health_liveness(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_reports_loaded_artefacts(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["model_version"]
    assert len(body["config_hash"]) == 64


def test_version_reports_model_and_config(client: TestClient) -> None:
    response = client.get("/version")
    assert response.status_code == 200
    body = response.json()
    assert body["model_version"]
    assert body["config_hash"]
    assert body["git_sha"]


def test_openapi_docs_are_served(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    schema = client.get("/openapi.json").json()
    for path in (
        "/v1/estimate",
        "/v1/offer",
        "/v1/route",
        "/v1/timeline/update",
        "/v1/timeline/forecast",
        "/v1/explain",
        "/v1/appraise",
        "/v1/mock/vauto/book-value",
        "/health",
        "/ready",
        "/version",
    ):
        assert path in schema["paths"], path
    assert schema["paths"]["/v1/mock/vauto/book-value"]["post"]["tags"] == [
        "MOCK — vAuto (synthetic, not a real valuation)"
    ]


def test_every_response_carries_a_request_id(client: TestClient) -> None:
    response = client.get("/health", headers={"x-request-id": "test-request-1"})
    assert response.headers["x-request-id"] == "test-request-1"


# --------------------------------------------------------------------------- golden G3/G4


def _golden_sessions() -> list[dict[str, Any]]:
    """The twelve G2 sessions: 66.8 ± 1.53188 kWh, 80% ΔSOC, DC, so Ĉ = 66.8 kWh of 75."""
    capacities = [66.8 + 1.53188] * 6 + [66.8 - 1.53188] * 6
    return [
        {
            "delta_soc_pct": 80.0,
            "kwh_grid": capacity * 80.0 / 100 / CFG.capacity.eta_dc,
            "charger_type": "DC",
            "ambient_c": 20.0,
        }
        for capacity in capacities
    ]


def _golden_payload(west: bool) -> dict[str, Any]:
    """G1's prior+ML source (90.5, σ 2.0) plus G2's sessions; G4 adds OBD 89.5 (σ 1.0)."""
    payload = _appraisal_payload(
        {
            "vin": "GOLDEN00000000001",
            "model_year": 2022,
            "odometer_miles": 40_000.0,
            "climate_zone": "MILD",
            "in_service_date": "2022-01-01",
            "ev_model_id": "tesla-model-3",
            "chemistry": "NMC",
            "usable_kwh": 75.0,
            "msrp_usd": 45_000.0,
            "pack_replacement_cost_usd": 15_000.0,
            "annual_miles": 12_000.0,
            "dcfc_share": 0.1,
            "avg_parked_soc": 70.0,
            "warranty": {
                "years": 8,
                "miles": 120_000,
                "soh_floor_pct": 70.0,
                "ends_on": "2030-01-01",
            },
            "evidence": {"obd": None, "charge_sessions": []},
        },
        "2026-12-01",
        evidence={"obd": None, "charge_sessions": _golden_sessions()},
    )
    payload["prior_ml_override"] = {"name": "prior_ml", "tier": "C", "soh": 90.5, "sigma": 2.0}
    if west:
        payload["evidence"]["obd"] = {"soce_pct": 89.5}
    return payload


def test_g3_fusion_golden_numbers_through_the_api(client: TestClient) -> None:
    response = client.post("/v1/estimate", json=_golden_payload(west=False))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["soh_mean"] == pytest.approx(89.191, abs=SOH_TOL)
    assert body["sigma"] == pytest.approx(0.5886, abs=SIGMA_TOL)
    assert body["ci90"]["low"] == pytest.approx(88.22, abs=SOH_TOL)
    assert body["ci90"]["high"] == pytest.approx(90.16, abs=SOH_TOL)
    precisions = [item["precision"] for item in body["contributions"]]
    assert precisions == pytest.approx([0.25, 2.637], abs=0.001)
    assert body["tiers_present"] == ["B", "C"]


def test_g4_fusion_golden_numbers_through_the_api(client: TestClient) -> None:
    response = client.post("/v1/estimate", json=_golden_payload(west=True))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["soh_mean"] == pytest.approx(89.270, abs=SOH_TOL)
    assert body["sigma"] == pytest.approx(0.5072, abs=SIGMA_TOL)
    assert body["ci90"]["low"] == pytest.approx(88.44, abs=SOH_TOL)
    assert body["ci90"]["high"] == pytest.approx(90.10, abs=SOH_TOL)
    assert body["tiers_present"] == ["A", "B", "C"]


def _offer_payload(lcb: float, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "as_of": "2026-12-01",
        "estimate": {"soh_mean": lcb + CFG.fusion.z90 * 0.5, "sigma": 0.5, "lcb": lcb},
        "v_book_usd": 20_000.0,
        "soh_ref": 90.0,
        "pack_replacement_cost_usd": 15_000.0,
        # G5 pins the config default k = 120; the shipped bundle serves its fitted k otherwise.
        "k_usd_per_soh_pt": 120.0,
        "warranty": {
            "years": 8,
            "miles": 120_000,
            "soh_floor_pct": 70.0,
            "ends_on": "2026-12-01",
        },
        "forecast": {"mean": 74.0, "sigma": 3.0},
    }
    payload.update(overrides)
    return payload


def test_g5_battery_adjustments_through_the_api(client: TestClient) -> None:
    g1 = client.post("/v1/offer", json=_offer_payload(87.21)).json()
    g3 = client.post("/v1/offer", json=_offer_payload(88.2232)).json()

    assert g1["battery_adj_usd"] == pytest.approx(-334.8, abs=USD_TOL)
    assert g3["battery_adj_usd"] == pytest.approx(-213.3, abs=USD_TOL)


def test_g6_reserve_through_the_api(client: TestClient) -> None:
    response = client.post("/v1/offer", json=_offer_payload(87.21))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["p_below_floor"] == pytest.approx(0.0912, abs=1e-3)
    assert body["reserve_usd"] == pytest.approx(1_368.2, abs=USD_TOL)
    assert body["coverage"] == 0.0


def test_offer_evidence_bonus_ladder(client: TestClient) -> None:
    response = client.post(
        "/v1/offer",
        json=_offer_payload(
            87.21,
            stages=[
                {
                    "name": "prior_only",
                    "label": "Prior only",
                    "estimate": {"soh_mean": 90.5, "sigma": 2.0},
                },
                {"name": "charging", "label": "+ charging history", "estimate": None},
            ],
        ),
    )

    assert response.status_code == 200, response.text
    ladder = response.json()["evidence_bonus"]
    assert [step["name"] for step in ladder["steps"]] == ["prior_only", "charging"]
    assert ladder["steps"][1]["available"] is False
    assert ladder["next_evidence"] == "+ charging history"


# --------------------------------------------------------------------------- route


def test_route_certifies_a_confident_pack(client: TestClient) -> None:
    response = client.post(
        "/v1/route",
        json={
            "as_of": "2026-12-01",
            "estimate": {"soh_mean": 89.17, "sigma": 0.59, "lcb": 88.2},
            "flags": [],
            "warranty": {
                "years": 8,
                "miles": 120_000,
                "soh_floor_pct": 70.0,
                "ends_on": "2031-03-01",
            },
            "forecast": {"mean": 80.0, "sigma": 2.0},
            "odometer_miles": 60_000.0,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["route"] == "CPO"


def test_route_sends_an_imbalanced_pack_to_second_life(client: TestClient) -> None:
    response = client.post(
        "/v1/route",
        json={
            "as_of": "2026-12-01",
            "estimate": {"soh_mean": 86.5, "sigma": 0.3},
            "flags": ["CELL_IMBALANCE"],
            "warranty": {
                "years": 8,
                "miles": 120_000,
                "soh_floor_pct": 70.0,
                "ends_on": "2031-03-01",
            },
            "forecast": {"mean": 80.0, "sigma": 2.0},
            "odometer_miles": 60_000.0,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["route"] == "SECOND_LIFE"


# --------------------------------------------------------------------------- timeline


def _state() -> dict[str, float]:
    return {"t": 3.0, "soh": 92.0, "rate": -1.5, "p_soh": 0.25, "p_cross": 0.0, "p_rate": 1.0}


def test_timeline_update_fuses_a_measurement(client: TestClient) -> None:
    response = client.post(
        "/v1/timeline/update",
        json={"state": _state(), "z": 90.0, "sigma_meas": 1.0, "t": 3.5},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["t"] == pytest.approx(3.5)
    assert body["soh"] < 92.0
    # The prediction spreads the variance (P00 + Δt²·P11 + q_soh·Δt), the update shrinks it.
    assert 0.0 < body["p_soh"] < 0.525


def test_timeline_forecast_widens_with_the_horizon(client: TestClient) -> None:
    near = client.post("/v1/timeline/forecast", json={"state": _state(), "t_future": 4.0}).json()
    far = client.post("/v1/timeline/forecast", json={"state": _state(), "t_future": 10.0}).json()

    assert near["sigma"] < far["sigma"]
    assert far["mean"] < near["mean"]


# --------------------------------------------------------------------------- explain


def test_explain_returns_a_template_over_the_numbers(client: TestClient) -> None:
    response = client.post(
        "/v1/explain",
        json={
            "appraisal": {
                "vin": "5YJ3EA1S8PF900001",
                "soh_mean": 94.2,
                "sigma": 0.8,
                "ci_low": 92.9,
                "ci_high": 95.5,
                "route": "CPO",
                "offer_usd": 24_100.0,
                "flags": [],
            }
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "template"
    assert "94.2" in body["text"]
    assert "CPO" in body["text"]


# --------------------------------------------------------------------------- appraise


def test_appraise_car1_returns_the_full_record(client: TestClient, fleet, car1) -> None:
    response = client.post("/v1/appraise", json=_appraisal_payload(car1, fleet["as_of"]))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["route"]["route"] == "CPO"
    assert body["vin"] == car1["vin"]
    assert len(body["forecast"]["points"]) == 11
    assert body["ladder"]["steps"]
    assert body["model_version"]
    assert len(body["shap_top"]) == 5
    assert body["offer"]["offer_usd"] == pytest.approx(
        body["offer"]["v_book_usd"]
        + body["offer"]["battery_adj_usd"]
        - body["offer"]["reserve_usd"],
        abs=0.01,
    )


def test_estimate_agrees_with_appraise(client: TestClient, fleet, car1) -> None:
    payload = _appraisal_payload(car1, fleet["as_of"])
    estimate = client.post("/v1/estimate", json=payload).json()
    appraisal = client.post("/v1/appraise", json=payload).json()

    assert estimate["soh_mean"] == pytest.approx(appraisal["fusion"]["soh_mean"], abs=1e-9)
    assert estimate["sigma"] == pytest.approx(appraisal["fusion"]["sigma"], abs=1e-9)
    assert estimate["flags"] == appraisal["flags"]


# --------------------------------------------------------------------------- MOCK vAuto


def test_mock_vauto_book_value_is_labelled_mock(client: TestClient) -> None:
    response = client.post(
        "/v1/mock/vauto/book-value",
        json={"msrp_usd": 40_000.0, "age_years": 3.0, "odometer_miles": 28_450.0},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mock"] is True
    assert "MOCK" in body["note"]
    assert body["v_book_usd"] > 0


# --------------------------------------------------------------------------- errors


@pytest.mark.parametrize(
    "path, payload",
    [
        ("/v1/estimate", {"vehicle": {}, "spec": {}}),
        (
            "/v1/timeline/update",
            {"state": _state(), "z": 90.0, "sigma_meas": -1.0, "t": 3.5},
        ),
        ("/v1/offer", {**_offer_payload(87.21), "as_of": "not-a-date"}),
    ],
)
def test_validation_errors_are_problem_json_422(
    client: TestClient, path: str, payload: dict[str, Any]
) -> None:
    response = client.post(path, json=payload)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 422
    assert body["errors"]


def test_backwards_timeline_update_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/timeline/update",
        json={"state": _state(), "z": 90.0, "sigma_meas": 1.0, "t": 2.0},
    )

    assert response.status_code == 422
    assert "precede" in response.json()["detail"]


def test_unknown_field_is_rejected(client: TestClient, fleet, car1) -> None:
    payload = _appraisal_payload(car1, fleet["as_of"])
    payload["unexpected"] = True

    response = client.post("/v1/estimate", json=payload)

    assert response.status_code == 422


def test_bodies_over_one_megabyte_are_rejected(client: TestClient) -> None:
    response = client.post(
        "/v1/explain",
        json={"appraisal": {"padding": "x" * 1_100_000}},
    )

    assert response.status_code == 413
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Payload too large"


def test_unknown_route_is_problem_json_404(client: TestClient) -> None:
    response = client.get("/v1/nope")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_demo_as_of_is_the_documented_date(car1: dict[str, Any], fleet: dict[str, Any]) -> None:
    assert car1["vin"].startswith("5YJ3")
    assert date.fromisoformat(fleet["as_of"]) == date(2026, 12, 1)
