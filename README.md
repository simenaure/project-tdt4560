# Road Closures from Landslides and Avalanches in Troms

A network analysis of how access to hospitals and legevakt (municipal emergency primary
care) changes when roads in NVE's landslide and avalanche hazard zones are closed. The
project builds a drivable road network from NVDB, links homes from FKB-Bygning to it,
closes the road links exposed to hazard zones, and measures how much longer the trip
becomes and which homes lose their road connection entirely.

The results are presented on an interactive website (Mapbox) and in figures and tables
for the report.

**Course:** TDT4560 · **Study area:** Troms county, Norway (21 municipalities). Road links
in eight neighboring municipalities (Narvik, Evenes, Lødingen, Sortland and Andøy in
Nordland; Loppa, Alta and Kautokeino in Finnmark) are included so that routes can cross
the county border. Results are reported for homes in Troms.

---

## Key findings

Closing all exposed road links at the same time (scenario A), as a share of the 56,305
homes with a road connection:

| Hazard zone (return period) | Exposed road | Hospital: longer time | Hospital: cut off | Legevakt: longer time | Legevakt: cut off |
|---|---|---|---|---|---|
| 100 years  | 139.9 km | 9.6 %  | 21.8 % | 5.0 %  | 8.6 %  |
| 1000 years | 361.9 km | 10.9 % | 24.2 % | 5.0 %  | 15.6 % |
| 5000 years | 556.4 km | 22.4 % | 25.4 % | 13.1 % | 17.2 % |

With no roads closed, the median travel time to the nearest hospital is 47.4 min (90th
percentile 141.3 min), and to the nearest legevakt 11.0 min (90th percentile 43.2 min).

- **Cut off means no road connection, not a detour.** Most of the loss is homes that lose
  every route, and the share of cut-off homes changes little between the return periods.
- **Seven municipalities lose every connection to a hospital in scenario A** (Nordreisa,
  Karlsøy, Lyngen, Storfjord, Kåfjord, Skjervøy and Kvænangen), and eight keep it in every
  scenario. Scenario A is a stress test and an upper bound, not a prediction.
- **A few stretches carry most of the consequence** (scenario B, one link closed at a
  time, 1000 years). Of 2,400 exposed link pieces, 127 each cut off more than 100 homes.
  The most critical are the E6 (up to 4,060 homes cut off by one piece), Fv863 in
  Karlsøy and Tromsø (1,412) and Fv866 in Skjervøy (1,026 of the municipality's 1,040
  homes).

---

## Method in brief

1. **Road network:** Road links from NVDB Vegnett Pluss are filtered to drivable roads and
   turned into a graph (NetworkX), with junctions and dead ends as nodes. Travel time per
   link is calculated from length and speed limit. Ferries are included with a 15 min wait
   and a speed of 20 km/h, and are never closed.
2. **Homes and targets:** Year-round homes (building types 111–159) from FKB-Bygning are
   linked to the nearest node. Hospitals are FKB buildings of types 711–719 that are less
   than 300 m apart merged into one area, after military buildings and buildings without an
   emergency department are removed. Legevakt come from the NORCE register and are located
   from their visiting addresses.
3. **Baseline:** Shortest travel time from each home to the nearest target (Dijkstra).
4. **Closures:** Road links within 10 m of an NVE hazard zone (100, 1000 or 5000 years)
   are treated as exposed.
   - **Scenario A:** all exposed links are closed at once (stress test, upper bound).
   - **Scenario B:** one exposed link is closed at a time, to rank the most critical links.
5. **Comparison:** A home is *cut off* if it has a route to a target before the closures
   and none after. It has a *longer travel time* if it still has a route and the increase
   is more than 0.5 min. The new route can lead to a different target.

---

## Folder structure

```
project-tdt4560/
├── data/                  Raw data (not in Git, see "Data" below)
├── src/                   Python analysis
│   ├── build_network.py   1. Build road network, link homes and targets, baseline
│   ├── steng.py
│   ├── results/           3a. Tables (LaTeX) and figures for the report
│   │   └── final.py       Writes the tables to results/tables/
│   └── exporter.py
├── results/               Analysis output (gpkg, csv, tables, png)
├── figures/               Figures for the report
├── web/                   Website (Vite + Mapbox GL JS)
│   ├── public/data/       GeoJSON exported from Python
│   ├── src/main.js        Map, popups
│   ├── src/style.css
│   └── index.html
└── requirements.txt       Python packages
```

---

## Data

Raw data is not included in the repository. Download the files and place them in `data/`.
All data was downloaded in October 2026 and is used in EUREF89 UTM zone 33N (EPSG:25833).

| Data | Contents | Source |
|---|---|---|
| NVDB Vegnett Pluss (GML, 29 files) | Road links, speed limits, road category | [Geonorge](https://www.geonorge.no) / Norwegian Public Roads Administration |
| FKB-Bygning (GML, 29 files) | Buildings with building type and number | [Geonorge](https://www.geonorge.no) / Norwegian Mapping Authority |
| Administrative units, municipalities (GML) | Municipality boundaries, reference date 1 January 2026 | [Geonorge](https://www.geonorge.no) / Norwegian Mapping Authority |
| `Skred_Faresone100Aar.geojson`, `...1000Aar...`, `...5000Aar...` | Hazard zones with return periods of 100, 1000 and 5000 years, for Troms, and a second set for Nordland and Finnmark | [NVE](https://kartkatalog.nve.no) |
| Legevakt register (Excel) | Name, covered municipalities and visiting address of each legevakt in Norway | NORCE |

The 29 files of NVDB and FKB are one per municipality: the 21 in Troms and the eight
neighbors.

---

## Getting started

### Python analysis

Requires Python 3.9 or newer (developed with 3.12).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run the steps in order from the project folder:

```bash
python3 src/build_network.py      # → results/troms_analyse.gpkg
python3 src/steng.py              # → results/troms_skred_*.gpkg, troms_scenario_oppsummering.csv  
python3 src/results/final.py      # → results/tables/*.tex
python3 src/exporter.py           # web export → web/public/data/  
```

You only need to rerun from the step where something has changed. The same steps are run
for the legevakt as the target, with output files named `troms_legevakt_*`.

### Website

Requires Node.js 20 or newer and a free [Mapbox account](https://account.mapbox.com/access-tokens).

1. Create the file `web/.env.local` containing your Mapbox token (the file is ignored by Git):
   ```
   VITE_MAPBOX_TOKEN=pk.your_token
   ```
   Use only a public `pk.` token, and never commit it.
2. Install and start:
   ```bash
   cd web
   npm install
   npm run dev
   ```
3. Open <http://localhost:5173>.

The website shows the homes and the exposed links for each return period, with key
figures, a list of the most critical roads, click popups and a choice of background map.

### Publishing (Netlify)

```bash
cd web
npm run build      # builds to web/dist
```

Deploy the `dist` folder manually on Netlify (drag and drop on the Projects page), or with
`netlify deploy --dir=dist --prod`. The data in `web/public/data/` is part of the build.
Restrict the Mapbox token to the Netlify address and `localhost` in your Mapbox account
before sharing the link.

---

## Choices and assumptions

| Parameter | Value |
|---|---|
| Drivable roads | `typeVeg` = bilveg, kanalveg, rkj; `detaljnivå` = VTKB, KB |
| Speed | From NVDB speed limits (fallback by road category for the few links without one) |
| Ferries | Included, 15 min wait and 20 km/h, never closed |
| Homes | Building types 111–159 (year-round dwellings); 93 homes without any road connection are excluded |
| Hospitals | Building types 711–719, merged within 300 m: Lødingen, Narvik, Harstad and Tromsø |
| Legevakt | NORCE register, located from visiting addresses |
| Distance to hazard zone | 10 m around the road link |
| "Affected" home | Increase > 0.5 min, or no connection |

## Limitations

- **Cut off means no road connection.** Boats and helicopters are not included, and
  ferries are never closed.
- **Scenario A is a stress test.** All exposed links are closed at once, which rarely
  happens in reality. Scenario B ranks single links, and the two are not additive.
- **No closure probabilities.** A hazard zone shows where a slide can reach, not how
  often the road is closed or for how long.
- **Hazard zones exist only in mapped areas.** Roads outside them have not been
  assessed, which does not mean they are free of hazard. Most zone polygons have no
  specified slide type, so the analysis does not separate slide types.
- **Targets.** There is no hospital in Finnmark among the targets, which affects the
  travel times in the north-east.
- **Buildings, not people.** An apartment block counts as one home.
- **Speed limit is not actual speed.** Travel times are theoretical and do not account
  for winter conditions or traffic.

---

## Technology

- **Analysis:** Python, GeoPandas, NetworkX, Shapely
- **Figures:** Matplotlib
- **Website:** JavaScript, Vite, Mapbox GL JS

## License

See [LICENSE](LICENSE). Data belongs to the respective data owners (Norwegian Public
Roads Administration, Norwegian Mapping Authority, NVE and NORCE) and is subject to their
license terms. FKB-Bygning is distributed under the Norge digitalt license.
