# Road Closures from Landslides on Senja

A network analysis of how access to fire and ambulance stations changes when roads
in NVE's landslide hazard zones are closed. The project builds a drivable road network
from NVDB, links homes from FKB to it, closes the road links exposed to landslides,
and measures how much longer the trip becomes and who loses their road connection
entirely.

The results are presented on an interactive website (Mapbox) and in figures for the report.

**Course:** TDT4560 · **Study area:** Senja municipality, Troms, Norway

---

## Key findings

| Hazard zone | Road in hazard zone | Homes with longer travel time | Homes cut off |
|---|---|---|---|
| 1/100 years  | 18.0 km | 334 | 534 |
| 1/1000 years | 59.1 km | 300 | 1,525 |
| 1/5000 years | 90.6 km | 263 | 1,690 |

*Figures apply when all exposed road links are closed at the same time (scenario A),
out of 6,160 year-round homes in total. With no roads closed, the median travel time
to the nearest station is 6.9 min (90th percentile 21.9 min).*

- Almost every critical road link leads to **isolation rather than a detour**: the
  road network on Senja is tree-shaped with little redundancy.
- The most critical roads include **Mefjordveien (Fv 7868)**, **Senjaveien (Fv 86)**,
  **Skrolsvikveien (Fv 8600)** and **Husøyveien (Fv 7886)**.

---

## Method in brief

1. **Road network:** Road links from NVDB are filtered to drivable roads and turned
   into a graph (NetworkX), with junctions and dead ends as nodes. Travel time per
   link is calculated from length and speed limit.
2. **Homes and destinations:** Year-round homes (building types 111–159) and fire and
   ambulance stations (building type 822) from FKB-Bygning are linked to the nearest node.
3. **Baseline:** Shortest travel time from each home to the nearest station (Dijkstra).
4. **Closures:** Road links within 10 m of an NVE landslide hazard zone are treated as exposed.
   - **Scenario A:** all exposed links are closed at once (worst case).
   - **Scenario B:** one exposed link is closed at a time, to rank the most critical links.
5. **Comparison:** Increase in travel time and number of homes cut off, per hazard zone.

---

## Folder structure

```
project-tdt4560/
├── data/                  Raw data (not in Git, see "Data" below)
├── src/                   Python analysis
│   ├── building.py        1. Build road network, link homes, baseline travel time
│   ├── close_scenario.py  2. Closure scenarios A and B
│   ├── plot_2.py          3a. Figures (PNG) for the report
│   └── eksporter_web.py   3b. Export results to the website
├── results/               Analysis output (gpkg, png, csv)
├── web/                   Website (Vite + Mapbox GL JS)
│   ├── public/data/       GeoJSON exported from Python
│   ├── src/main.js        Map, scenario buttons, popups
│   ├── src/style.css
│   └── index.html
├── docs/                  Built website (GitHub Pages)
├── examine.ipynb          Exploration of the datasets
└── requirements.txt       Python packages
```

---

## Data

Raw data is not included in the repository. Download the files and place them in `data/`:

| File | Contents | Source |
|---|---|---|
| `senja.gml` | NVDB road network for Senja (road links, speed limits, etc.) | [Geonorge](https://www.geonorge.no) / Norwegian Public Roads Administration |
| `senja_fkb_bygg.gml` | FKB-Bygning (buildings) for Senja | [Geonorge](https://www.geonorge.no) / Norwegian Mapping Authority |
| `Skred_Faresone100Aar.geojson` | Landslide hazard zone, annual probability 1/100 | [NVE](https://kartkatalog.nve.no) |
| `Skred_Faresone1000Aar.geojson` | Landslide hazard zone, annual probability 1/1000 | NVE |
| `Skred_Faresone5000Aar.geojson` | Landslide hazard zone, annual probability 1/5000 | NVE |

All data is used in EUREF89 UTM zone 33N (EPSG:25833).

---

## Getting started

### Python analysis

Requires Python 3.9 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run the steps in order from the project folder:

```bash
python3 src/building.py          # → results/senja_analyse.gpkg
python3 src/close_scenario.py    # → results/senja_skred_*.gpkg, scenario_oppsummering.csv
python3 src/plot_2.py            # → results/*.png
python3 src/eksporter_web.py     # → web/public/data/
```

You only need to rerun from the step where something has changed.

### Website

Requires Node.js 20 or newer and a free [Mapbox account](https://account.mapbox.com/access-tokens).

1. Create the file `web/.env.local` containing your Mapbox token (the file is ignored by Git):
   ```
   VITE_MAPBOX_TOKEN=pk.your_token
   ```
2. Install and start:
   ```bash
   cd web
   npm install
   npm run dev
   ```
3. Open <http://localhost:5173>.

The website has buttons for the three hazard zones, key figures, a list of the most
critical roads, click popups and a choice of background map.

### Publishing (GitHub Pages)

```bash
cd web
npm run build      # builds to ../docs
```

Commit `docs/`, then on GitHub choose *Settings → Pages → Branch: main, folder: /docs*.
Restrict the Mapbox token to the website's address in your Mapbox account before
sharing the link.

---

## Choices and assumptions

| Parameter | Value | Where |
|---|---|---|
| Drivable roads | `typeVeg` = bilveg, kanalveg, rkj; `detaljnivå` = VTKB, KB | `building.py` |
| Speed | From NVDB speed limits (fallback by road category) | `building.py` |
| Homes | Building types 111–159 (year-round dwellings) | `building.py` |
| Destinations | Building type 822 (fire and ambulance stations) | `building.py` |
| Distance to hazard zone | 10 m buffer around the road link | `close_scenario.py` |
| "Affected" home | Increase > 0.5 min, or no connection | `close_scenario.py` |

## Limitations

- **Cut off means no road connection.** Ferries, boats and helicopters are not included.
- **Scenario A is a worst case.** In reality, all landslides rarely occur at the same time.
- **Hazard zones are only mapped in parts of the municipality.** Roads outside mapped
  areas have not been assessed, which does not mean they are free of landslide hazard.
- **Buildings, not people.** An apartment block counts as one home.
- **Speed limit is not actual speed.** Travel times are theoretical and do not account
  for winter conditions or traffic.

---

## Technology

- **Analysis:** Python, GeoPandas, NetworkX, momepy, Shapely
- **Figures:** Matplotlib, contextily
- **Website:** JavaScript, Vite, Mapbox GL JS

## License

See [LICENSE](LICENSE). Data belongs to the respective data owners (Norwegian Public
Roads Administration, Norwegian Mapping Authority and NVE) and is subject to their
license terms.