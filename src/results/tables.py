"""
Every table in the report, written as LaTeX rows to results/tables/.
The tabular environment, header and caption stay in Overleaf; there you
\\input{} the row files.

    python src/tables.py

Output (results/tables/)                         Table in the report
-----------------------------------------------  -------------------------------------------
baseline_rader.tex                               Baseline travel time, hospital and emergency care
oppsummering_rader.tex                           Scenario A: share of homes with longer time / cut off
kommuner_{hospital,emergency}_rader.tex          Cut-off share per municipality, 100/1000/5000 years
kritiske_{hospital,emergency}_{aar}_rader.tex    Scenario B: the 10 most critical roads
utsatt_km_rader.tex                              Exposed km by road category
<result file>_topp10.tex / .csv                  The 10 worst stretches (in the text)
<result file>_alle.tex / .csv                    Every stretch that affects homes (appendix)
"""

import pandas as pd

from common import (RESULTS, TABLES, TARGETS, YEARS, esc, gpkg, municipality_names,
                    per_road, read, stretches, thousands, write_rows)

TOP_STRETCHES = 10   # stretches in the table in the text
TOP_ROADS = 10       # roads in the critical road tables


def baseline():
    """Travel time with no closures: homes, median, 90th percentile, max."""
    rows = []
    for key, t in TARGETS.items():
        b = read(key, 100, "boliger")        # the baseline is the same in every scenario
        tid = b["tid_base"].dropna()
        rows.append(f"{t['label']} & {thousands(len(tid))} & {tid.median():.1f} & "
                    f"{tid.quantile(0.9):.1f} & {tid.max():.1f} \\\\")
    write_rows("baseline_rader.tex", rows)


def summary():
    """Scenario A: % of connected homes with a longer travel time and % cut off."""
    rows = []
    for key, t in TARGETS.items():
        d = pd.read_csv(RESULTS / t["summary"])
        for _, r in d.iterrows():
            year = int(r["scenario"].split("_")[1])
            n = r["boliger_med_forbindelse"]
            rows.append(f"{t['label']} & {year} & "
                        f"{100 * r['boliger_lengre_tid'] / n:.1f} & "
                        f"{100 * r['boliger_avskaaret'] / n:.1f} \\\\")
        rows.append("\\addlinespace")
    write_rows("oppsummering_rader.tex", rows[:-1])


def municipalities():
    """% of homes cut off per municipality for each return period, largest first."""
    for key, t in TARGETS.items():
        out = None
        for year in YEARS:
            d = pd.read_csv(RESULTS / t["kom"].format(a=year))
            d["kommune"] = pd.to_numeric(d["kommune"]).astype(int)
            d[f"a{year}"] = 100 * d["avskaaret"] / d["boliger"]
            keep = d[["kommune", "boliger", f"a{year}"]]
            out = keep if out is None else out.merge(keep.drop(columns="boliger"),
                                                     on="kommune")
        out["navn"] = municipality_names(out["kommune"]).values
        out = out.sort_values("boliger", ascending=False)
        rows = [f"{r['navn']} & {thousands(r['boliger'])} & {r['a100']:.1f} & "
                f"{r['a1000']:.1f} & {r['a5000']:.1f} \\\\" for _, r in out.iterrows()]
        write_rows(f"kommuner_{key}_rader.tex", rows)


def critical_roads():
    """Scenario B: the roads whose worst single link cuts off the most homes."""
    for key in TARGETS:
        for year in YEARS:
            g = per_road(read(key, year, "vegnett")).head(TOP_ROADS)
            rows = [f"{esc(veg)} & {r['kommune']} & {r['km']:.1f} & "
                    f"{thousands(r['avskaaret'])} & {thousands(r['rammet'])} \\\\"
                    for veg, r in g.iterrows()]
            write_rows(f"kritiske_{key}_{year}_rader.tex", rows)


def exposed_km():
    """Exposed km, share of the network and km per road category (no ferries)."""
    rows = []
    for year in YEARS:
        # Exposure comes from the hazard zones only, so the hospital files are enough.
        v = read("hospital", year, "vegnett")
        road = v[v["er_ferje"] != True]
        total = road["lengde_m"].sum() / 1000
        exp = road[road["utsatt"] == True]
        km = exp["lengde_m"].sum() / 1000
        cat = exp.groupby("vegkategori")["lengde_m"].sum() / 1000
        g = lambda *c: sum(cat.get(x, 0) for x in c)
        rows.append(f"{year} & {km:.1f} & {100 * km / total:.1f} & {g('E', 'R'):.1f} & "
                    f"{g('F'):.1f} & {g('K'):.1f} & {g('P', 'S'):.1f} \\\\")
    write_rows("utsatt_km_rader.tex", rows)


def map_link(lat, lon):
    url = f"https://www.openstreetmap.org/?mlat={lat}\\&mlon={lon}\\#map=15/{lat}/{lon}"
    return f"\\href{{{url}}}{{map}}"


def stretch_tables():
    """Worst stretches (text) and every stretch that affects homes (appendix).

    Text:     Road & Municipality & Exposed (km) & Cut off & Affected
    Appendix: the same + Lat. & Lon. & Map
    """
    for key in TARGETS:
        for year in YEARS:
            stem = gpkg(key, year).stem
            _, s = stretches(read(key, year, "vegnett"))
            s["kommune"] = s["kommune"].fillna("")
            top = s.head(TOP_STRETCHES)
            hit = s[s["rammet"] > 0]

            top[["veg", "adressenavn", "kommune", "avskaaret", "rammet"]].to_csv(
                TABLES / f"{stem}_topp{TOP_STRETCHES}.csv", index=False)
            hit[["veg", "adressenavn", "kommune", "avskaaret", "rammet", "lenker",
                 "km", "lat", "lon", "osm"]].to_csv(TABLES / f"{stem}_alle.csv", index=False)

            write_rows(f"{stem}_topp{TOP_STRETCHES}.tex",
                       [f"{esc(r['veg'])} & {esc(r['kommune'])} & {r['km']:.1f} & "
                        f"{int(r['avskaaret'])} & {int(r['rammet'])} \\\\"
                        for _, r in top.iterrows()])
            write_rows(f"{stem}_alle.tex",
                       [f"{esc(r['veg'])} & {esc(r['kommune'])} & {r['km']:.1f} & "
                        f"{int(r['avskaaret'])} & {int(r['rammet'])} & "
                        f"{r['lat']:.4f} & {r['lon']:.4f} & {map_link(r['lat'], r['lon'])} \\\\"
                        for _, r in hit.iterrows()],
                       show=False)


if __name__ == "__main__":
    TABLES.mkdir(parents=True, exist_ok=True)
    baseline()
    summary()
    municipalities()
    critical_roads()
    exposed_km()
    stretch_tables()
