# gateway/

Spring Boot 3 / Java 21 public API (CLAUDE.md §4, §10, §13). Phase 3 — empty on purpose in Phase 0.

Owns all state, security and audit: JWT auth with RBAC, vehicles and evidence, appraisals,
certificates (HMAC-SHA256), customer links, alerts, SSE streaming, Flyway migrations and the
clearly-labelled mock Tekion adapters (vAuto book value, DMS repair orders, Vehicle Acquisition AI
webhook, `/api/agent/tools`).

Not created yet: no `pom.xml`, so the CI Java job skips itself automatically.
