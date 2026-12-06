# eval/

Evaluation for the semi-final deck (CLAUDE.md §14). Phase 6.

- `run_eval.py` — ablation (prior → +ML → +charging → +OBD), CI90 coverage, offer error vs a
  battery-blind baseline, route confusion, portfolio ROI. Writes `eval/report.md` and charts.
- `nasa_capacity_check.py` — validates the capacity estimator on the real NASA PCoE cells.

Every chart caption states that the fleet is synthetic and calibrated to Geotab ageing rates.
