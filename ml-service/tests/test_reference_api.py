"""Reference table and caller-supplied pricing inputs (CLAUDE.md §7.7, §10)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def _minimal_request(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "as_of": "2026-12-01",
        "vehicle": {
            "vin": "5YJ3EA1S8PF900001",
            "model_year": 2023,
            "odometer_miles": 28450.0,
            "climate_zone": "MILD",
            "in_service_date": "2023-03-01",
            "is_synthetic": True,
        },
        "spec": {
            "ev_model_id": "tesla-model-3",
            "chemistry": "LFP",
            "usable_kwh": 60.0,
            "msrp_usd": 40000.0,
            "pack_replacement_cost_usd": 12800.0,
            "annual_miles": 8500.0,
            "dcfc_share": 0.05,
            "avg_parked_soc": 62.0,
            "warranty": {
                "years": 8,
                "miles": 120000,
                "soh_floor_pct": 70.0,
                "ends_on": "2031-03-01",
            },
        },
    }
    payload.update(overrides)
    return payload


def test_cohort_table_is_served(client: TestClient) -> None:
    response = client.get("/v1/reference/cohort")
    assert response.status_code == 200
    body = response.json()
    assert body["cells"], "the cohort bundle must publish at least one cell"
    assert body["model_version"]
    assert body["k_usd_per_soh_pt"] > 0
    assert {"model", "age_year", "soh_ref", "n_vehicles", "source"} <= set(body["cells"][0])


def test_caller_book_value_and_soh_ref_override_the_bundle(client: TestClient) -> None:
    body = _minimal_request(v_book_usd=12345.0, soh_ref=91.0)
    response = client.post("/v1/appraise", json=body)
    assert response.status_code == 200, response.text
    offer = response.json()["offer"]
    assert offer["v_book_usd"] == pytest.approx(12345.0, abs=0.01)
    assert offer["soh_ref"] == pytest.approx(91.0, abs=0.01)
