# Capacity-from-charging on real NASA cells

**Real data.** This report validates the §7.1 capacity estimator on the NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion (patrickfleith) — four 18650
cells cycled at room temperature. Nothing here is synthetic.

- Cells: B0005 (167 charges, 168 discharge capacities), B0006 (167 charges, 168 discharge capacities), B0007 (167 charges, 168 discharge capacities), B0018 (131 charges, 132 discharge capacities)
- Data copy: 7565 metadata rows, 7565 cycle files, sha256 `182fcf36be0899db30ec0f7b04ed32e11fdf1cbd308241b22ea2a2722f5bc4f8` (`eval/nasa/manifest.json`)
- Seed: `42` (window sampling and BMS SOC noise are the only random inputs)
- ΔSOC window: 30–80 %,
  SOC noise σ = 1.0 point, 8 windows per cycle
- Aggregation: median after dropping windows beyond 3 · 1.4826 · MAD
  (the §7.1 robust rule, `revolt_core.capacity.robust_median`)

## Error against measured discharge capacity

| Cell | Cycles | MAE (Ah) | MAPE (%) | Within ±3 % | Bias (Ah) |
|---|---|---|---|---|---|
| B0005 | 166 | 0.1974 | 13.44 | 19.3% | +0.1094 |
| B0006 | 166 | 0.4514 | 32.64 | 13.3% | +0.4142 |
| B0007 | 166 | 0.1580 | 9.98 | 19.3% | +0.0590 |
| B0018 | 130 | 0.1466 | 9.38 | 20.0% | -0.0103 |
| ALL | 628 | 0.2436 | 16.76 | 17.8% | +0.1519 |

Overall: **MAE 0.2436 Ah**, **MAPE 16.76 %**,
**17.8 %** of cycles within ±3 %, **bias +0.1519 Ah**.

**Point estimates only.** Each row is a single capacity value per charge cycle, so this report
has no interval and no interval-coverage number. Uncertainty around the shipped SoH estimate is
the §7.5 fusion's job and is evaluated in Phase 15.

## Where the error sits

The lookup is rebuilt per cell but not per cycle: SOC comes from the voltage curve of that
cell's first full charge. A charge curve shifts as the cell fades, so the same voltage then
means a higher SOC and the estimate drifts high. Splitting each cell's cycles into thirds of
its life shows that directly:

| Cell | Third of life | Cycles | MAE (Ah) | MAPE (%) | Within ±3 % | Bias (Ah) |
|---|---|---|---|---|---|---|
| B0005 | early | 56 | 0.1075 | 5.95 | 39.3% | -0.0921 |
| B0005 | middle | 55 | 0.1591 | 10.31 | 12.7% | +0.1097 |
| B0005 | late | 55 | 0.3273 | 24.20 | 5.5% | +0.3143 |
| B0006 | early | 56 | 0.1251 | 6.84 | 37.5% | +0.0147 |
| B0006 | middle | 55 | 0.4848 | 32.80 | 1.8% | +0.4848 |
| B0006 | late | 55 | 0.7502 | 58.75 | 0.0% | +0.7502 |
| B0007 | early | 56 | 0.1356 | 7.36 | 21.4% | -0.1200 |
| B0007 | middle | 55 | 0.0989 | 6.15 | 30.9% | +0.0625 |
| B0007 | late | 55 | 0.2399 | 16.47 | 5.5% | +0.2378 |
| B0018 | early | 44 | 0.1732 | 9.97 | 22.7% | -0.1618 |
| B0018 | middle | 43 | 0.1244 | 8.04 | 20.9% | +0.0092 |
| B0018 | late | 43 | 0.1416 | 10.12 | 16.3% | +0.1253 |

Read this before quoting a single number: the estimator is close where the cell is near its
calibration point, and biased high deep into life. That bias is a property of reading SOC from
one frozen voltage curve, not of the charge integration — integrating the whole charge moves
within 0.6–1.7 % of the measured discharge capacity on all four cells.

![Estimated vs measured capacity](estimated_vs_measured.png)

*Estimated capacity from partial charge windows vs the measured discharge capacity —
NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion (patrickfleith) — real lab measurements, not synthetic.*

## Where the data comes from

**NASA PCoE Battery Data Set (Saha & Goebel 2007), via Kaggle CSV conversion (patrickfleith).** This is a manual local copy, **not** an official NASA download: the original
`.mat` archive is no longer served (the PCoE repository's S3 zip answers 403 for every key and
the data.nasa.gov record reports no data), so we validate against a public CSV re-export of the
same measurements. The conversion recomputes capacity from each cycle's current trace, so its
`Capacity` values can differ from NASA's stored values in the last digits;
`eval/nasa/manifest.json` pins the copy used here (row count, cycle counts and the SHA-256 of
`metadata.csv`).

## What this does and does not prove

It shows that integrating partial charging windows and dividing by a voltage-derived ΔSOC
recovers a fresh cell's capacity, and it shows how sharply that degrades once the voltage
curve moves away from the one the lookup was built on. It does not prove the vehicle case end
to end — and the vehicle case is the easier one here, because a real BMS reports a
coulomb-counted SOC instead of us inferring it from voltage.

## Limitations

- **Lab cells, not vehicles.** Four 18650 cells at ~24 °C, charged at 1.5 A CC then CV; no
  pack-level effects, no thermal management, no cell-to-cell spread.
- **SOC from voltage is a proxy.** On these cells the charge curve is flat near the top of
  charge, so the lookup is steepest exactly where a real BMS has the most leverage from
  coulomb counting; a vehicle's SOCE reading is not derived this way.
- **Charging rows only.** The estimate uses rows with current > 0. Every NASA charge file opens
  with a short negative-current lead-in (the B0005 first charge starts with a −4 A spike) before
  the charger takes over; those rows would enter the lookup at ~4.0 V before the charge begins
  and shift the voltage→SOC mapping. Keeping them changes all 632 matched cycle estimates, by
  0.035 Ah on average (0.28 Ah at worst); the charge they contribute is itself negligible
  (~0.001 Ah), so the effect is the lookup, not the integration.
- **Ground truth is a different measurement.** Discharge capacity is taken at the dataset's
  load current and temperature; a small part of the error is the charge/discharge rate
  difference, not the estimator.
- **No charger losses.** We integrate the current at the cell terminals. The shipped vehicle
  estimator integrates grid energy and must divide by η (config `eta_ac`/`eta_dc`), which this
  experiment cannot validate.
- **One calibration cycle per cell.** The lookup comes from the first charge only, when the
  cell is healthiest; ageing changes the voltage curve, which biases later estimates.
- **Four cells.** Enough to sanity-check the method, not enough to claim a confidence interval.
