# data/demo/

`demo_cars.json` — the four hand-crafted demo vehicles with fixed VINs (CLAUDE.md §11), generated
by `uv run python -m simulator.demo`:

1. **Healthy** — OBD + 15 good charging sessions → tight CI → CPO → certificate.
2. **Mystery** — VIN + miles only → wide CI, cautious offer → uploading `car2_charging.csv` live
   raises the offer (the Evidence Bonus moment).
3. **Abused** — heavy DCFC, hot climate, one cell group 60 mV low → CELL_IMBALANCE → reserve →
   SECOND_LIFE.
4. **Fast ager** — a service visit every six months (ageing ~3.4 %/yr vs a typical 2.3) and 2–3
   years of warranty left → the warranty-window alert.

`car2_charging.csv` is the file the customer uploads during the demo (12 sessions, columns:
`session_id, started_at, soc_start, soc_end, kwh_grid, charger_type, ambient_c`). It is not
attached to Car 2 in `demo_cars.json` — the whole point is that the appraiser adds it live.

Seeded into the database in `DEMO_MODE=true`. All four are synthetic vehicles; each VIN carries a
valid ISO 3779 check digit.
