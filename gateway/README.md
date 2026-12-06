# gateway/

Spring Boot 3.5 / Java 21 public API (CLAUDE.md §4, §5, §10, §13). It owns all state, security and
audit; the ml-service stays stateless.

## What exists in this phase (Phase 3 foundation)

| Area | Status |
|---|---|
| Flyway `V1__init.sql` — every §6 table, constraints, indexes | done |
| JWT auth (`/api/auth/login`, `/api/auth/refresh`), BCrypt, seeded users | done |
| RBAC with method security (`APPRAISER` / `MANAGER` / `ADMIN`) | done |
| Vehicles: list, create (VIN syntax + ISO 3779 check digit), read by VIN | done |
| Evidence: JSON (OBD / partner / service history / recall) and CSV charging sessions | done |
| Audit log for login, vehicle create and evidence create | done |
| Rate limiting (Bucket4j), CORS allow-list, security headers, `problem+json` errors | done |
| Appraisal / certificate / alert / timeline entities + repositories | entity only |
| Appraisal pipeline, certificates issuance, dashboard, SSE, mock Tekion adapters | later phases |

`user` from §6 is created as `app_user`: `user` is a reserved word in PostgreSQL.

## Run it

```bash
# Full stack (postgres, redis, redpanda, ml-service, gateway) — from the repo root:
make up
open http://localhost:8080/swagger-ui.html
```

The gateway reads `.env` (see `.env.example`). `JWT_SECRET` must be at least 32 bytes or the
application refuses to start; the seed users come from `SEED_*_EMAIL` / `SEED_*_PASSWORD`.

```bash
# Locally, against the compose database (postgres on localhost:5432):
export JWT_SECRET=$(openssl rand -hex 32)
./mvnw spring-boot:run
```

## Endpoints

| Method | Path | Roles |
|---|---|---|
| POST | `/api/auth/login` | public (rate limited) |
| POST | `/api/auth/refresh` | public (rate limited) |
| GET | `/api/vehicles` | APPRAISER, MANAGER, ADMIN |
| POST | `/api/vehicles` | APPRAISER, MANAGER, ADMIN |
| GET | `/api/vehicles/{vin}` | APPRAISER, MANAGER, ADMIN |
| POST | `/api/vehicles/{vin}/evidence` (JSON) | APPRAISER, MANAGER, ADMIN |
| POST | `/api/vehicles/{vin}/evidence` (multipart CSV) | APPRAISER, MANAGER, ADMIN |
| GET | `/api/admin/users`, `/api/admin/demo/status` | ADMIN |
| GET | `/actuator/health` | public |

Charging-session CSV columns (exactly `data/demo/car2_charging.csv`):

```
session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c
```

Max 2 MB. Rows are validated (SOC 0–100, `soc_end > soc_start`, `kwh_grid > 0`,
`charger_type ∈ {AC, DC}`); failures come back as one 400 whose `errors[]` lists the file line, the
column and the reason.

## Tests

```bash
./mvnw verify        # spotless check + JUnit 5 + Testcontainers (postgres:16-alpine)
./mvnw spotless:apply
```

The tests need a running Docker engine (`postgres:16-alpine` is pulled once). They cover login
success/failure, expired and misused tokens, RBAC 403s, VIN validation, CSV row errors and the
audit trail.
