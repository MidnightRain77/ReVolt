"""The explain and copilot endpoints with no provider configured (CLAUDE.md §15)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

APPRAISAL = {
    "vin": "5YJ3EA1S8PF900001",
    "fusion": {
        "soh_mean": 89.19,
        "sigma": 0.5886,
        "lcb": 88.22,
        "ci90": {"low": 88.22, "high": 90.16},
    },
    "offer": {
        "v_book_usd": 20000.0,
        "battery_adj_usd": -800.0,
        "reserve_usd": 200.0,
        "offer_usd": 19000.0,
    },
    "route": {"route": "WHOLESALE", "reasons": ["CI half-width 3.2 exceeds 3.0"]},
}


def _client() -> TestClient:
    return TestClient(create_app(Settings()))


def test_explain_customer_uses_the_template_without_a_provider() -> None:
    with _client() as client:
        response = client.post(
            "/v1/explain", json={"appraisal_json": APPRAISAL, "audience": "customer"}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "template"
    assert body["guardrail_triggered"] is False
    assert "89.2%" in body["text"]
    assert "19,000" in body["text"]


def test_explain_accepts_the_legacy_appraisal_field() -> None:
    with _client() as client:
        response = client.post("/v1/explain", json={"appraisal": APPRAISAL})
    assert response.status_code == 200
    assert response.json()["audience"] == "appraiser"


def test_explain_requires_a_payload() -> None:
    with _client() as client:
        response = client.post("/v1/explain", json={"audience": "customer"})
    assert response.status_code == 422


def test_copilot_streams_events_without_a_provider() -> None:
    with _client() as client:
        with client.stream(
            "POST",
            "/v1/copilot/chat",
            json={
                "messages": [{"role": "user", "content": "Why is the offer below book?"}],
                "vin_context": {"vin": "5YJ3EA1S8PF900001", "appraisal": APPRAISAL},
            },
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            body = "".join(response.iter_text())

    assert "event: meta" in body
    assert "event: tool" in body
    assert "event: delta" in body
    assert "event: done" in body
    assert "cannot change" in body
