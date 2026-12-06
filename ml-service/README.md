# ml-service/

Stateless Python compute service. It takes evidence and returns results, so it scales
horizontally by adding replicas.

| Path | Purpose |
|---|---|
| `revolt_core/` | Pure algorithms: capacity, prior, residual, fusion, exceptions, timeline, offer, router, explain (CLAUDE.md §7) |
| `app/` | FastAPI routes and Pydantic schemas (`/v1`, Phase 2) |
| `training/` | Train the residual model, fit `k`, export artefacts |
| `tests/` | pytest, including the golden tests (§8) |
| `artifacts/` | Trained models and exported artefacts (gitignored except `.gitkeep`) |

Rules: no I/O inside `revolt_core`; constants come from `config/revolt.yaml`; every output
number carries σ and a 90% CI.
