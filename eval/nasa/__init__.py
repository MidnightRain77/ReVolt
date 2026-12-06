"""Validation of the capacity-from-charging estimator on the NASA PCoE cells (CLAUDE.md §9).

The module is deliberately split into three steps so the demo can show each one:

* :mod:`eval.nasa.check_data` — verify the local Kaggle CSV copy and write its provenance
  manifest (it never downloads anything);
* :mod:`eval.nasa.load_kaggle` — turn the CSVs into tidy charge traces and discharge capacity;
* :mod:`eval.nasa.capacity_check` — estimate capacity from partial charge windows and report
  the error against the measured discharge capacity.

The dataset is the **NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion
(patrickfleith)** — real lab measurements, not an official NASA download, unlike everything
under ``data/synthetic/``. The report says so explicitly.
"""

__all__: list[str] = []
