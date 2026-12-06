# simulator/

Synthetic fleet and dealership event generator (CLAUDE.md §9). Phase 1.

- `generate_fleet.py --n 5000 --seed 42` → vehicles, charging sessions, OBD snapshots, service
  visits and listings in `data/synthetic/`.
- `service_visit_producer.py --vin <VIN>` → publishes a new OBD reading to `battery.evidence` so
  the live demo can show an automatic re-score and a warranty alert.

Output is always synthetic; the script prints and stamps the seed and parameters used.
