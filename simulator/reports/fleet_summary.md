# Synthetic fleet summary

> **Synthetic data.** Every number in this report comes from `simulator.generate_fleet`. It is
> calibrated to Geotab's published ageing rates, not measured on real vehicles.

## Provenance

- **Fleet**: 5,000 vehicles, seed `42`, snapshot date `2026-12-01`.
- **Config hash**: `ab0c7744959949ed1769e989397b47abf77481b65518ffe57fb28e2216f80db8`.
- **This dataset is synthetic.** It is calibrated to Geotab's published ageing rates and is not a measurement of any real vehicle.

## Row counts

| Table | Rows |
|---|---|
| vehicles | 5,000 |
| charge_sessions | 78,477 |
| obd_snapshots | 2,027 |
| service_visits | 10,871 |
| listings | 4,998 |

## SoH by climate zone

| Climate | Vehicles | Mean SoH | p10 | p90 | Implied rate (%/yr) |
|---|---|---|---|---|---|
| COLD | 1,040 | 91.00 | 84.07 | 95.99 | 2.26 |
| HOT | 1,260 | 89.46 | 82.26 | 95.35 | 2.65 |
| MILD | 2,700 | 91.13 | 84.48 | 96.27 | 2.27 |

![SoH vs age by climate](soh_vs_age_by_climate.png)

*SoH vs age, by climate zone — Synthetic fleet (calibrated to Geotab rates).*

## Fast charging and ageing

![DC fast-charge share vs ageing](dcfc_effect.png)

*DC fast-charge share vs implied ageing rate — Synthetic fleet (calibrated to Geotab rates).*

## Evidence availability

| Evidence | Share of fleet |
|---|---|
| Charging sessions | 75.9% |
| OBD snapshot | 40.5% |
| Service history | 29.7% |
| No evidence (VIN + miles only) | 13.9% |
| Cell fault | 2.42% |
| Open battery recall | 2.80% |
| Pack replaced | 0.96% |

![Evidence availability](evidence_availability.png)

*Evidence availability across the fleet — Synthetic fleet (calibrated to Geotab rates).*

## Listing calibration

Listings price as `V_book · (1 + β · (true_SoH − SoH_ref))` with β set so the implied value of a
SoH point averages the configured `offer.k_usd_per_soh_pt`. A single listing's implied k is noisy
— a car one SoH point off the cohort median divides the price noise by roughly one — so read the
mean over listings, not any one row.

| Metric | Value |
|---|---|
| Listings | 4,998 |
| Listings off the cohort median (|gap| ≥ 1 pt) | 3,082 |
| Mean implied k | $113.64 per SoH point |
| Median implied k | $87.19 per SoH point |
| Mean V_book | $25,009 |
| β | 0.00480012 per SoH point |
