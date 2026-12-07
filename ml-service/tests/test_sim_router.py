"""The DEMO_MODE service-visit simulator endpoint (CLAUDE.md §7.6, §11)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def test_next_obd_returns_a_plausible_reading(client: TestClient) -> None:
    response = client.post(
        "/v1/sim/next-obd",
        json={"t_years": 3.5, "soh": 84.0, "rate": -1.9, "sigma": 0.7, "horizon_years": 0.5},
    )

    assert response.status_code == 200
    body = response.json()
    assert 55.0 <= body["soce_pct"] <= 100.0
    # Half a year of ageing at -1.9 %/yr, within the forecast's tolerance.
    assert body["soce_pct"] == pytest.approx(83.05, abs=0.6)
    assert body["sigma"] > 0
    assert body["t_years"] == pytest.approx(4.0)


def test_next_obd_rejects_a_negative_sigma(client: TestClient) -> None:
    response = client.post(
        "/v1/sim/next-obd",
        json={"t_years": 1.0, "soh": 90.0, "rate": -1.0, "sigma": -1.0, "horizon_years": 0.5},
    )

    assert response.status_code == 422
