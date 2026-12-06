# data/

| Folder | Contents | Tracked? |
|---|---|---|
| `reference/` | `ev_models.csv` — EV catalogue (battery size, chemistry, warranty terms, MSRP). Values marked `assumption — verify`. | yes |
| `raw/` | Downloaded source data, e.g. NASA PCoE `.mat` files. | no (gitignored, `.gitkeep` only) |
| `synthetic/` | Generated fleet and evidence, reproducible from `--seed 42`. | no (gitignored, `.gitkeep` only) |
| `demo/` | The four hand-crafted demo cars with fixed VINs (`demo_cars.json`, `car2_charging.csv`). | yes |

Everything under `synthetic/` is **synthetic** and must be labelled as such wherever it is shown.
