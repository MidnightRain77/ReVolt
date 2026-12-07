"""The MCP tools against a mocked gateway (CLAUDE.md §15)."""

from __future__ import annotations

import json

import httpx
import pytest
from revolt_mcp import server
from revolt_mcp.gateway import GatewayClient, GatewayError

VIN = "5YJ3EA1S0PF900001"


def _client(handler: httpx.MockTransport) -> GatewayClient:
    return GatewayClient("http://gateway.test", token="agent-token", transport=handler)


@pytest.fixture(autouse=True)
def reset_client() -> None:
    server.configure(None)


def test_estimate_battery_forwards_the_vin_and_keeps_the_uncertainty() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "vin": VIN,
                "synthetic": True,
                "appraisal_id": "6f1d1a4e-0000-0000-0000-000000000001",
                "soh_mean": 94.8,
                "sigma": 1.2,
                "ci90": {"low": 92.826, "high": 96.774},
                "lcb": 92.826,
                "flags": [],
                "evidence_tiers": ["A", "B"],
                "route": "CPO",
            },
        )

    server.configure(_client(httpx.MockTransport(handler)))
    result = server.estimate_battery(VIN.lower())

    assert result["soh_mean"] == 94.8
    assert result["sigma"] == 1.2
    assert result["ci90"] == {"low": 92.826, "high": 96.774}
    assert result["route"] == "CPO"

    request = seen[0]
    assert request.url.path == "/api/agent/estimate_battery"
    assert request.url.params["vin"] == VIN
    assert request.headers["Authorization"] == "Bearer agent-token"


def test_price_trade_in_returns_the_waterfall() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/agent/price_trade_in"
        return httpx.Response(
            200,
            json={
                "vin": VIN,
                "soh_mean": 78.5,
                "sigma": 3.4,
                "ci90": {"low": 72.907, "high": 84.093},
                "lcb": 72.907,
                "v_book_usd": 20000.0,
                "battery_adj_usd": 336.0,
                "reserve_usd": 1368.2,
                "offer_usd": 14900.0,
                "evidence_bonus": {"next_evidence": "charging", "next_achievable_bonus_usd": 150.0},
                "route": "SECOND_LIFE",
            },
        )

    server.configure(_client(httpx.MockTransport(handler)))
    result = server.price_trade_in(VIN)

    assert result["offer_usd"] == 14900.0
    assert result["reserve_usd"] == 1368.2
    assert result["evidence_bonus"]["next_evidence"] == "charging"
    assert result["ci90"]["low"] == 72.907


def test_timeline_and_route_tools_hit_their_own_endpoints() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/api/agent/battery_timeline":
            return httpx.Response(
                200,
                json={
                    "vin": VIN,
                    "soh_mean": 88.0,
                    "sigma": 2.0,
                    "rate_pct_per_year": -1.8,
                    "forecast_at_warranty_end": {"t_years": 5, "mean": 79.0, "sigma": 3.2},
                    "p_below_floor": 0.02,
                    "warranty": {"ends_on": "2031-01-01", "soh_floor_pct": 70.0},
                },
            )
        return httpx.Response(
            200,
            json={
                "vin": VIN,
                "route": "WHOLESALE",
                "reasons": ["CI half-width 3.4 exceeds 3.0"],
                "soh_mean": 88.0,
                "sigma": 2.0,
                "lcb": 84.71,
                "ci_half_width": 3.4,
            },
        )

    server.configure(_client(httpx.MockTransport(handler)))

    timeline = server.get_battery_timeline(VIN)
    assert timeline["rate_pct_per_year"] == -1.8
    assert timeline["forecast_at_warranty_end"]["sigma"] == 3.2

    route = server.route_vehicle(VIN)
    assert route["route"] == "WHOLESALE"
    assert route["reasons"] == ["CI half-width 3.4 exceeds 3.0"]
    assert route["ci_half_width"] == 3.4

    assert paths == ["/api/agent/battery_timeline", "/api/agent/route_vehicle"]


def test_list_alerts_clamps_the_limit_and_summarises() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/agent/alerts"
        assert request.url.params["limit"] == "50"
        return httpx.Response(
            200,
            json={
                "count": 1,
                "alerts": [
                    {
                        "id": "a1",
                        "vin": VIN,
                        "type": "AGEING_OUTLIER",
                        "message": "Ageing 1.2 pts/yr faster than the cohort",
                        "value": 2.7,
                        "created_at": "2026-12-08T09:00:00Z",
                    }
                ],
            },
        )

    server.configure(_client(httpx.MockTransport(handler)))
    result = server.list_alerts(500)

    assert result["count"] == 1
    assert result["alerts"][0]["type"] == "AGEING_OUTLIER"


def test_a_missing_vin_is_reported_as_a_gateway_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"title": "Not Found", "detail": "No vehicle with VIN 5YJ3EA1S0PF900009"},
        )

    server.configure(_client(httpx.MockTransport(handler)))
    with pytest.raises(GatewayError) as failure:
        server.estimate_battery("5YJ3EA1S0PF900009")
    assert failure.value.status == 404
    assert "No vehicle with VIN" in failure.value.detail


def test_credentials_are_exchanged_once_and_reused() -> None:
    logins: list[httpx.Request] = []
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/auth/login":
            logins.append(request)
            assert json.loads(request.content) == {
                "email": "agent@revolt.local",
                "password": "agent-password",
            }
            return httpx.Response(
                200,
                json={
                    "accessToken": "token-1",
                    "refreshToken": "refresh",
                    "tokenType": "Bearer",
                    "expiresInSeconds": 900,
                    "user": {"id": "u1", "email": "agent@revolt.local", "role": "AGENT"},
                },
            )
        calls.append(request.headers["Authorization"])
        return httpx.Response(200, json={"vin": VIN, "soh_mean": 90.0, "sigma": 1.0})

    gateway = GatewayClient(
        "http://gateway.test",
        email="agent@revolt.local",
        password="agent-password",
        transport=httpx.MockTransport(handler),
    )
    server.configure(gateway)

    server.estimate_battery(VIN)
    server.estimate_battery(VIN)

    assert len(logins) == 1
    assert calls == ["Bearer token-1", "Bearer token-1"]


def test_an_expired_token_triggers_one_relogin() -> None:
    state = {"calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/auth/login":
            return httpx.Response(200, json={"accessToken": "token-2"})
        state["calls"] += 1
        if state["calls"] == 1:
            return httpx.Response(401, json={"title": "Unauthorized"})
        return httpx.Response(200, json={"vin": VIN, "soh_mean": 90.0, "sigma": 1.0})

    gateway = GatewayClient(
        "http://gateway.test",
        token="expired",
        email="agent@revolt.local",
        password="agent-password",
        transport=httpx.MockTransport(handler),
    )
    server.configure(gateway)

    assert server.estimate_battery(VIN)["soh_mean"] == 90.0
    assert state["calls"] == 2


def test_a_malformed_vin_never_reaches_the_gateway() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError("the gateway must not be called for an invalid VIN")

    server.configure(_client(httpx.MockTransport(handler)))
    with pytest.raises(ValueError, match="17 characters"):
        server.estimate_battery("5YJ3EA1")
