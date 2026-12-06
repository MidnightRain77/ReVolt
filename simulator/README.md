# simulator/

Synthetic fleet and dealership event generator (CLAUDE.md §9). Phase 1.

```bash
# the whole fleet (5,000 vehicles, seed 42) → Parquet + CSV samples + MANIFEST.json
uv run python -m simulator.generate_fleet --n 5000 --seed 42 --out data/synthetic

# the four fixed demo cars + the Car 2 upload file
uv run python -m simulator.demo
```

| File | Role |
|---|---|
| `generate_fleet.py` | CLI: writes the five tables, the CSV samples, `MANIFEST.json` and the report |
| `fleet.py` | the generation logic (vehicles, sessions, OBD, service visits, listings) |
| `demo.py` | the four hand-crafted demo cars and `data/demo/car2_charging.csv` |
| `vin.py` | ISO 3779 VIN assembly with a real WMI per make and a correct check digit |
| `sim_config.yaml` | simulator-only constants (same `{value, unit, source}` shape as `config/revolt.yaml`) |
| `sim_config.py` | typed loader for that file |
| `report.py` | `reports/fleet_summary.md` + PNG charts |
| `service_visit_producer.py` | (Phase 3) publishes a new OBD reading to `battery.evidence` |

Output is reproducible: one `numpy.random.default_rng(seed)`, a fixed snapshot date
(`sim_config.meta.as_of`), and a manifest with no timestamp, so two runs with the same seed write
byte-identical Parquet files. `data/synthetic/` is gitignored — the seed is the artifact.

Everything here is **synthetic** and labelled as such in the report, the charts and the demo JSON.
