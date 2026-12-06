# ReVolt

Battery intelligence for EV trade-ins at dealerships. For every used EV a dealer is about to
buy, ReVolt answers **health** (SoH with a 90% CI), **trajectory** (how fast the pack ages) and
**uncertainty** (how sure we are given the evidence), then turns that into a risk-aware offer, a
disposition route, a tamper-proof Battery Health Certificate and service-lane alerts.

> Odometer ≠ Battery Health. True Trade-In Value = Book + Health + Trajectory − Uncertainty.

Read [CLAUDE.md](CLAUDE.md) before contributing — it is the project's spec.

## Status: Phase 0 (bootstrap)

This repository currently contains the working skeleton only: monorepo layout, uv workspace,
pinned config, local infrastructure and CI. Algorithms, services and UI arrive in later phases.

## Quickstart

Prerequisites: Docker Desktop (arm64 images only), [uv](https://docs.astral.sh/uv/), Python 3.11
(uv installs it for you: `uv python install 3.11`).

```bash
make up      # postgres, redis, redpanda -> healthy (creates .env on first run)
make test    # every Python test in the workspace
make lint    # ruff + black --check + mypy
make down    # stop the stack, keep volumes
```

Redpanda Console (optional): `docker compose -f infra/docker-compose.yml --env-file .env --profile tools up -d`
then open http://localhost:8080.

| Endpoint | Address |
|---|---|
| PostgreSQL | `localhost:5432` (`POSTGRES_*` in `.env`) |
| Redis | `localhost:6379` |
| Kafka API (host) | `localhost:19092`; in-cluster `redpanda:9092` |

## Layout

```
config/      revolt.yaml — every tunable constant with value, unit and source
data/        reference catalogue, raw downloads, generated synthetic fleet, demo cars
simulator/   synthetic fleet + service-visit event generator (Phase 1)
ml-service/  revolt_core (pure algorithms) + FastAPI app (Phase 2)
gateway/     Spring Boot 3 / Java 21 API, state, security, audit (Phase 3)
web/         React + Vite + TypeScript appraiser/customer UI (Phase 4)
eval/        accuracy, calibration and ROI report for the deck (Phase 6)
infra/       docker-compose and (later) Kubernetes manifests
scripts/     one-off developer scripts
docs/        decision log and supporting docs
```

## Conventions

- All tunable numbers live in `config/revolt.yaml` with `value`, `unit` and `source`.
- Every output number carries its uncertainty (σ and a 90% CI).
- Synthetic data is always labelled as synthetic.
- The LLM explains; it never decides. `LLM_PROVIDER=none` gives deterministic templates.
- No secrets in git: `.env` is gitignored, `.env.example` is the template.
