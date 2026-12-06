# Decision log

Short record of the fixed decisions in CLAUDE.md §15, with the reasoning we will repeat to the
jury. New decisions are appended with a date; superseded entries stay for history.

## 2026-12-06 — Architecture and monorepo

- **Stateless ml-service (Python/FastAPI), stateful gateway (Java 21/Spring Boot 3).**
  Compute is a pure function of evidence, so replicas can be added without coordination; state,
  security and audit live in one transactional place. Java matches Tekion's core stack.
- **PostgreSQL 16 + JSONB for evidence, Redis 7 for cache.** Relational integrity for vehicles,
  appraisals and audit; flexible payloads for heterogeneous evidence; Redis for cohort statistics,
  book values and idempotency keys.
- **Kafka API via Redpanda (single binary).** Same protocol Tekion lists, far lighter locally than
  a full Kafka cluster. Partition key = VIN, so all events for one vehicle stay ordered.
  `EVENTS_ENABLED=false` falls back to a synchronous call so the demo works without Kafka.
- **Monorepo, one `uv` workspace** covering `ml-service`, `simulator` and `eval`; Java and web keep
  their own build tools. One repo keeps the demo reproducible with a single `make up`.

## 2026-12-06 — Deployment

- **Two targets, same images:** local `make up` on Docker Desktop, and one arm64 Linux VM
  (4 vCPU / 8 GB preferred, 4 GB minimum) running the same compose file with a
  `docker-compose.prod.yml` override plus Caddy for automatic HTTPS. Only `.env` differs.
- **arm64 everywhere.** The developer machine is an M2 Mac; every image must run natively on
  linux/arm64, and `amd64` is never hard-coded. Total compose memory stays under ~6 GB.
- **Multi-arch image builds in GitHub Actions**, optional SSH deploy, demo data seeded on first
  boot.

## 2026-12-06 — AI

- **The LLM explains, never decides.** One provider-agnostic `LLMClient`; default
  `LLM_PROVIDER=anthropic` (`claude-haiku-5-5` for explanations, `claude-sonnet-5-5` for the
  Copilot), `openai` as an alternative, `none` for deterministic templates.
- **Numeric guardrail:** every number in an LLM response must appear in the input JSON (after
  rounding); otherwise the text is discarded, the template is used and the event is logged.
  This is what makes "explains, never decides" enforceable rather than aspirational.

## 2026-12-06 — Config loading and the EV catalogue

- **`config/revolt.yaml` → Pydantic v2 models, one per §7.8 section.** Algorithms read plain
  floats (`cfg.prior.r_base = 1.5`); the unit and the citation stay reachable
  (`cfg.prior.source("r_base")`). Loading is `lru_cache`d per resolved path, and a missing file,
  section or key, an unknown key, a non-numeric value or a constant with no `source` raises
  `ConfigError` at startup — the config cannot half-load.
- **`config_hash` = sha256 of the canonical YAML** (`yaml.safe_dump(sort_keys=True)`): comments,
  key order and whitespace do not change it, any value or source does. That hash is what goes into
  every appraisal for audit (§13).
- **`data/reference/ev_models.csv` is a draft.** Every row is `verified=false` with
  `source: assumption — verify on OEM spec/warranty page`, and `pack_replacement_cost_usd` uses the
  documented estimate `usable_kwh × 180 + 2000` rather than a quote.
  `python -m revolt_core.reference check` prints the table and the unverified count.

## 2026-12-06 — Integration surface

- **Agent tools exposed twice:** REST (`/api/agent/tools`, OpenAPI) and an MCP server (Python
  `mcp` SDK, stdio + streamable HTTP) offering `estimate_battery`, `price_trade_in`,
  `get_battery_timeline` and `route_vehicle`, so an orchestrator like Tekion's T1 Pro can call
  them. Tekion adapters (vAuto, DMS, Vehicle Acquisition AI) are mocked and labelled MOCK.
- **Real OBD dongle is out of scope** (it needs hardware); everything else is in scope in the
  Must → Should → Stretch order.
