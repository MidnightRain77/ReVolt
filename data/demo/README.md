# data/demo/

`demo_cars.json` — the three hand-crafted demo vehicles with fixed VINs (CLAUDE.md §11):

1. **Healthy** — OBD + charging evidence → tight CI → CPO → certificate.
2. **Mystery** — VIN + miles only → wide CI, cautious offer → uploading charging data live raises
   the offer (the Evidence Bonus moment).
3. **Abused** — heavy DCFC, hot climate, weak cell group → CELL_IMBALANCE → SECOND_LIFE.

Seeded into the database in `DEMO_MODE=true`. All three are synthetic vehicles.
