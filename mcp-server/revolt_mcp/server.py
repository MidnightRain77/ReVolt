"""ReVolt MCP tools (CLAUDE.md §4, §10, §15).

The server is deliberately thin: each tool validates its argument, forwards the call to the
gateway's ``/api/agent/*`` endpoint as the ``AGENT`` service account, and returns the gateway's
concise JSON summary. Every summary carries its uncertainty — ``soh_mean`` always arrives with
``sigma`` and the 90% CI — because the gateway builds them from the same appraisal the web UI shows.
Nothing here can change a price, a route or an alert (§2.5).

Run it over stdio (Claude Desktop / Claude Code launch it as a subprocess) or streamable HTTP::

    python -m revolt_mcp                          # stdio
    REVOLT_MCP_TRANSPORT=streamable-http python -m revolt_mcp   # http://127.0.0.1:8090/mcp
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from revolt_mcp.gateway import GatewayClient

DEFAULT_MCP_PORT = 8090

mcp = FastMCP(
    "revolt",
    instructions=(
        "ReVolt is the dealership's battery-intelligence service for used EVs. Use "
        "estimate_battery before answering any question about a car's battery, price_trade_in "
        "before quoting money, get_battery_timeline for ageing and warranty questions, "
        "route_vehicle for disposition (CPO / RETAIL / WHOLESALE / SECOND_LIFE) and list_alerts "
        "for inventory-wide risk. Always quote the confidence interval alongside the SoH and "
        "say when an answer is based on synthetic demo data. The tools are read-only: they never "
        "change a price, a route or an alert."
    ),
)

_client: GatewayClient | None = None


def configure(client: GatewayClient | None) -> None:
    """Point the tools at a client (used by the tests to inject a mocked gateway)."""
    global _client
    _client = client


def gateway() -> GatewayClient:
    """The process-wide client, built from the environment on first use."""
    global _client
    if _client is None:
        _client = GatewayClient.from_env()
    return _client


def _vin(value: str) -> str:
    vin = value.strip().upper()
    if len(vin) != 17:
        raise ValueError(f"a VIN has 17 characters, got {len(vin)}: {value!r}")
    return vin


@mcp.tool()
def estimate_battery(vin: str) -> dict[str, Any]:
    """State of health for one VIN, with its uncertainty.

    Returns the fused SoH mean, its sigma and the 90% confidence interval, the lower confidence
    bound (LCB) pricing uses, the flags (LOW_EVIDENCE, CELL_IMBALANCE, CONFLICT, RECALL_OPEN, ...)
    and the evidence tiers present (A measured, B observed, C history, D prior). Call this before
    answering any battery-health question; quote the interval, not the mean alone.
    """
    return gateway().get("/api/agent/estimate_battery", {"vin": _vin(vin)})


@mcp.tool()
def price_trade_in(vin: str) -> dict[str, Any]:
    """The risk-aware trade-in offer for one VIN, with the reserve behind it.

    Returns the MOCK book value, the battery adjustment, the risk reserve and the final offer in
    USD, plus the Evidence Bonus the customer could still unlock and the disposition route. Use it
    for any money question ("what should we pay", "why is the offer below book").
    """
    return gateway().get("/api/agent/price_trade_in", {"vin": _vin(vin)})


@mcp.tool()
def get_battery_timeline(vin: str) -> dict[str, Any]:
    """How fast this pack is ageing and where it will be at warranty end.

    Returns the filtered ageing rate in SoH points per year, the projected SoH at warranty end with
    its sigma, the probability of breaching the warranty floor, and the warranty terms. Use it for
    trajectory, warranty and "should we flag this car for service" questions.
    """
    return gateway().get("/api/agent/battery_timeline", {"vin": _vin(vin)})


@mcp.tool()
def route_vehicle(vin: str) -> dict[str, Any]:
    """Disposition decision for one VIN: CPO, RETAIL, WHOLESALE or SECOND_LIFE.

    Returns the route and the ordered reasons that produced it. Do not re-derive the route from
    SoH yourself: the router encodes the business rules (cell imbalance or a low LCB forces
    SECOND_LIFE; a wide interval pushes to WHOLESALE).
    """
    return gateway().get("/api/agent/route_vehicle", {"vin": _vin(vin)})


@mcp.tool()
def list_alerts(limit: int = 20) -> dict[str, Any]:
    """Open service-lane alerts across the inventory, newest first.

    Each alert carries its VIN, type (WARRANTY_WINDOW, ACQUISITION_SIGNAL, AGEING_OUTLIER,
    CONFLICT_REVIEW), the message and the value behind it. Use it for portfolio questions such as
    "which trade-ins today are at risk of overpaying".
    """
    return gateway().get("/api/agent/alerts", {"limit": max(1, min(int(limit), 50))})


def main() -> None:
    """Serve over stdio by default, or streamable HTTP when asked."""
    transport = os.environ.get("REVOLT_MCP_TRANSPORT", "stdio").strip().lower() or "stdio"
    if transport == "stdio":
        mcp.run()
        return
    if transport not in {"streamable-http", "http"}:
        raise SystemExit(
            f"REVOLT_MCP_TRANSPORT must be 'stdio' or 'streamable-http', got {transport!r}"
        )
    mcp.run(
        transport="streamable-http",
        host=os.environ.get("REVOLT_MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("REVOLT_MCP_PORT", DEFAULT_MCP_PORT)),
    )


if __name__ == "__main__":
    main()
