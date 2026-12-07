# Agent tools (MCP + REST) — CLAUDE.md §4, §10, §15

ReVolt is callable by an orchestrator agent — Tekion T1 Pro style — instead of only by a human
clicking the appraiser console. The same five tools are exposed twice:

- **REST + OpenAPI 3.1** from the gateway at `GET /api/agent/tools`, with the operations under
  `/api/agent/*`. This is the surface an agent builder (or T1 Pro's tool registry) imports.
- **MCP** from `mcp-server/` (official `mcp` Python SDK, FastMCP), so Claude Desktop, Claude Code
  or any MCP host can call the tools directly.

Both are thin projections over the appraisal pipeline. The model never computes a number: it calls
a tool, the gateway returns what the ml-service already computed, and every answer carries its
uncertainty (§2.2). Nothing an agent says can change a price, a route or an alert (§2.5).

```
Claude Code / Desktop / T1 Pro
        │  MCP (stdio or streamable HTTP, port 8090)
        ▼
mcp-server/  ──►  gateway /api/agent/*  ──►  appraisal service  ──►  ml-service
                        │                         │
                        └── audit: agent:<name> ◄─┘
```

## The tools

| Tool | REST endpoint | Answers |
|---|---|---|
| `estimate_battery` | `GET /api/agent/estimate_battery?vin=` | SoH mean, σ, 90% CI, LCB, flags, evidence tiers |
| `price_trade_in` | `GET /api/agent/price_trade_in?vin=` | Book value, battery adjustment, reserve, offer, next Evidence Bonus |
| `get_battery_timeline` | `GET /api/agent/battery_timeline?vin=` | Filtered ageing rate, SoH at warranty end, P(below floor) |
| `route_vehicle` | `GET /api/agent/route_vehicle?vin=` | CPO / RETAIL / WHOLESALE / SECOND_LIFE + reasons |
| `list_alerts` | `GET /api/agent/alerts?limit=` | Open service-lane alerts across the inventory |
| *(catalogue)* | `GET /api/agent/tools` | The OpenAPI 3.1 document, written for LLM tool selection |

`estimate_battery` answers from the latest stored appraisal and runs one only when the vehicle has
never been appraised, so a fresh VIN costs one ml-service round trip and every later call is a
read. All five are read-only with respect to prices, routes and alerts.

## Authentication: the service account

Agent calls use a **service-account JWT**: role `AGENT`, `scope: agent`, minted by the normal
`POST /api/auth/login` with `SEED_AGENT_EMAIL` / `SEED_AGENT_PASSWORD`. The role is re-read from the
database on every request, so demoting the account takes effect immediately.

- A human token (APPRAISER / MANAGER / ADMIN) on `/api/agent/**` → **403**.
- An agent token on `/api/vehicles`, `/api/appraisals/...`, `/api/audit/...` → **403**.
- Calls are rate limited per client (120/min by default, `RATE_LIMIT_AGENT_CAPACITY`).
- Every call is audited as **`agent:<name>`** (the local part of the service-account email) with
  action `AGENT_TOOL_INVOCATION`, and the Orchestration page lists them under **Agent calls**.

Set the account once in `.env` and restart the gateway:

```dotenv
SEED_AGENT_EMAIL=agent@revolt.local
SEED_AGENT_PASSWORD=replace-me-agent-password
```

Verify the REST surface:

```bash
TOKEN=$(curl -s localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"agent@revolt.local","password":"replace-me-agent-password"}' \
  | python -c 'import json,sys; print(json.load(sys.stdin)["accessToken"])')

curl -s localhost:8080/api/agent/tools -H "Authorization: Bearer $TOKEN" | head -c 400
curl -s "localhost:8080/api/agent/estimate_battery?vin=<VIN>" -H "Authorization: Bearer $TOKEN"
```

## Connect Claude Desktop (stdio)

Claude Desktop launches the server as a subprocess. Add this to
`claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`,
Windows: `%APPDATA%\Claude\`) and restart Claude Desktop:

```json
{
  "mcpServers": {
    "revolt": {
      "command": "/absolute/path/to/ReVolt/.venv/bin/python",
      "args": ["-m", "revolt_mcp"],
      "env": {
        "REVOLT_GATEWAY_URL": "http://localhost:8080",
        "REVOLT_AGENT_EMAIL": "agent@revolt.local",
        "REVOLT_AGENT_PASSWORD": "replace-me-agent-password"
      }
    }
  }
}
```

On Windows use `"command": "D:\\@ReVolt\\ReVolt\\.venv\\Scripts\\python.exe"` (double the
backslashes). The workspace venv already has the package installed (`uv sync --all-packages`); if
you prefer not to rely on it, set `"command": "uv"` with
`"args": ["run", "--directory", "/absolute/path/to/ReVolt/mcp-server", "python", "-m", "revolt_mcp"]`.

The password form is recommended: the MCP server logs in lazily, caches the 15-minute access token
and re-logs in once when it expires. `REVOLT_AGENT_TOKEN` works too, for a pre-issued token.

## Connect Claude Code

```bash
claude mcp add revol --scope project \
  -e REVOLT_GATEWAY_URL=http://localhost:8080 \
  -e REVOLT_AGENT_EMAIL=agent@revolt.local \
  -e REVOLT_AGENT_PASSWORD=replace-me-agent-password \
  -- /absolute/path/to/ReVolt/.venv/bin/python -m revolt_mcp

claude mcp list          # revol: connected, 5 tools
```

## Or run it over streamable HTTP

```bash
docker compose -f infra/docker-compose.yml --env-file .env --profile agents up -d mcp-server
# endpoint: http://localhost:8090/mcp
claude mcp add --transport http revol http://localhost:8090/mcp
```

The same command outside Docker:

```bash
REVOLT_MCP_TRANSPORT=streamable-http REVOLT_MCP_PORT=8090 \
  .venv/bin/python -m revolt_mcp
```

## Example prompts, and what the agent has to call

| Prompt | Tool chain |
|---|---|
| "Which EV trade-ins today are at risk of overpaying?" | `list_alerts` → `price_trade_in` for each VIN with an alert |
| "Explain why VIN … went to second life" | `route_vehicle` (reasons) → `estimate_battery` (flags, LCB) |
| "Is this car's battery healthy enough for CPO?" | `estimate_battery` → `route_vehicle` |
| "Will this pack fall under warranty before 2030?" | `get_battery_timeline` → `p_below_floor`, forecast |

A good answer always quotes the interval — for example *"94.8% SoH, 90% CI 92.8–96.8%, so the
offer price uses the 92.8% lower bound"* — and says when the car is synthetic demo data.

## How this maps to Tekion's agent orchestration

- **T1 Pro / an orchestrator agent** gets the tool catalogue from `GET /api/agent/tools` (or the MCP
  `tools/list`) and calls the same endpoints the dealer dashboard uses.
- **Vehicle Acquisition AI** already receives the acquisition webhook; it can now ask `price_trade_in`
  for a live, risk-aware ceiling instead of a battery-blind book value.
- **Service lane** becomes proactive: `list_alerts` surfaces `WARRANTY_WINDOW` and `AGEING_OUTLIER`,
  and `get_battery_timeline` explains why.
- The **audit trail** stays the dealer's system of record: every agent call is a row, with the
  service-account actor and the tool's own summary, so a manager can see exactly what the agent
  looked at before it recommended a price.

## Tests

```bash
uv run pytest mcp-server/tests -q          # MCP tools against a mocked gateway
cd gateway && mvn -Dtest=AgentToolsTest test   # auth (403 for human tokens) + audit + summaries
```
