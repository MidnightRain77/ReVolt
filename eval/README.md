# eval/

Evaluation for the semi-final deck (CLAUDE.md §14). Phase 6.

- `run_eval.py` — ablation (prior → +ML → +charging → +OBD), CI90 coverage, offer error vs a
  battery-blind baseline, route confusion, portfolio ROI. Writes `eval/report.md` and charts.

## nasa/ — real-cell validation

Validates the §7.1 capacity estimator on the **real** NASA PCoE lab cells.

Data: **NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion
(patrickfleith)** — a manual local copy at
`data/raw/nasa_pcoe/kaggle/cleaned_dataset/` (`metadata.csv` + `data/*.csv`). It is *not* an
official NASA download: NASA's own archive is no longer served. Nothing in this folder
downloads anything; if the copy is missing, both commands print where it goes and exit **2**.

```bash
uv run python -m eval.nasa.check_data       # verify the copy + write the manifest
uv run python -m eval.nasa.capacity_check   # writes eval/nasa/nasa_report.md + chart
```

| File | Role |
|---|---|
| `nasa/check_data.py` | verifies `metadata.csv` and every `data/*.csv` it references, then writes `data/raw/nasa_pcoe/MANIFEST.json` and the committed `nasa/manifest.json` (row count, cycle counts, SHA-256 of `metadata.csv`); exits 2 with manual instructions when the folder is missing |
| `nasa/load_kaggle.py` | reads the CSVs into charge traces and per-cycle discharge capacity (the ground truth); skips partial charges, unreadable files and non-finite rows |
| `nasa/capacity_check.py` | builds a voltage→SOC lookup per cell from its first full charge, integrates random partial charge windows, aggregates with the §7.1 median + MAD rule, and reports MAE / MAPE / share within ±3 % / bias per cell and by third of life |
| `nasa/manifest.json` | committed provenance: label, citation, cycle counts, SHA-256 |
| `nasa/nasa_report.md` | the generated report (real data, with limitations) |

Every fleet chart caption states that the synthetic fleet is calibrated to Geotab ageing rates;
the NASA report says the opposite — those cells are real measurements.
