# Result scripts

Run from the project folder (project-tdt4560). They all read the analysis results in `results/`.

| Script | What it does | Output |
|---|---|---|
| `common.py` | Shared settings (paths, return periods, targets, municipality names) and helpers (road names, per-road summary, merging links into stretches, LaTeX formatting). Not run on its own. | – |
| `figures_study_area.py` | Maps of the inputs: road network, hazard zones, network detail with nodes | `figures/road_network`, `hazard_zones`, `network_detail` |
| `tables.py` | Every table in the report, as LaTeX rows (+ CSV for stretches) | `results/tables/*.tex`, `*.csv` |
| `figures_results.py` | Every result figure | `figures/cutoff_homes`, `baseline_map`, `critical_links`, `exposed_links_*`, `cutoff_municipalities`, `single_link_classes_*` |
| `explore.py` | Checks and numbers quoted in the text, printed only. `python src/explore.py baseline` runs one section. | – |

To change a return period, target or threshold, edit `common.py` only.
