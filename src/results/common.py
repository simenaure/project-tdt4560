"""
Shared settings and helpers for the scripts that turn the analysis results
into tables, figures and numbers for the report.

Run every script from the project folder (project-tdt4560), for example

    python src/tables.py
"""

from pathlib import Path

import geopandas as gpd
import pandas as pd

# ---------------------------------------------------------------- CONFIG ----

RESULTS = Path("results")
TABLES = RESULTS / "tables"
FIGURES = Path("figures")

YEARS = (100, 1000, 5000)
THRESHOLD_MIN = 0.5   # TERSKEL_MIN in the analysis: smaller increases do not count as "longer"

# One entry per target. The key is used in output file names; {a} is the return period.
TARGETS = {
    "hospital": dict(label="Hospital",
                     gpkg="troms_skred_{a}.gpkg",
                     kom="troms_kommuner_skred_{a}.csv",
                     summary="troms_scenario_oppsummering.csv",
                     suffix=""),
    "emergency": dict(label="Emergency care",
                      gpkg="troms_legevakt_skred_{a}.gpkg",
                      kom="troms_legevakt_kommuner_skred_{a}.csv",
                      summary="troms_legevakt_scenario_oppsummering.csv",
                      suffix="_legevakt"),
}

MUNICIPALITIES = {
    5501: "Tromsø", 5503: "Harstad", 5510: "Kvæfjord", 5512: "Tjeldsund",
    5514: "Ibestad", 5516: "Gratangen", 5518: "Lavangen", 5520: "Bardu",
    5522: "Salangen", 5524: "Målselv", 5526: "Sørreisa", 5528: "Dyrøy",
    5530: "Senja", 5532: "Balsfjord", 5534: "Karlsøy", 5536: "Lyngen",
    5538: "Storfjord", 5540: "Kåfjord", 5542: "Skjervøy", 5544: "Nordreisa",
    5546: "Kvænangen",
}
ROAD_PREFIX = {"E": "E", "R": "Rv", "F": "Fv", "K": "Kv", "P": "Pv"}


# --------------------------------------------------------------- READING ----

def gpkg(target, year):
    """Path to the result file for a target ("hospital"/"emergency") and return period."""
    return RESULTS / TARGETS[target]["gpkg"].format(a=year)


def read(target, year, layer):
    """One layer (vegnett, boliger, mal, fare) from a result file."""
    return gpd.read_file(gpkg(target, year), layer=layer)


# ----------------------------------------------------------------- NAMES ----

def municipality_names(numbers):
    """Municipality names from numbers stored as int, float or text ("5501", "5501.0")."""
    num = pd.to_numeric(pd.Series(numbers), errors="coerce").astype("Int64")
    return num.map(MUNICIPALITIES)


def road_names(df):
    """E6, Rv87, Fv866 ... or the street name if the link has no road number."""
    num = pd.to_numeric(df["vegnummer"], errors="coerce")
    cat = df["vegkategori"].astype(str)
    name = cat.map(ROAD_PREFIX).fillna(cat) + num.fillna(0).astype(int).astype(str)
    street = (df["adressenavn"].fillna("Unknown road") if "adressenavn" in df
              else "Unknown road")
    return name.where(num.notna(), street)


# -------------------------------------------------------------- ANALYSIS ----

def per_road(roads):
    """Scenario B per road: exposed links (no ferries) grouped by road name.

    The numbers for cut-off and affected homes come from the worst single link.
    """
    e = roads[(roads["utsatt"] == True) & (roads["er_ferje"] != True)].copy()
    e["veg"] = road_names(e)
    e["kommune"] = municipality_names(e["kommunenummer"])
    agg = dict(deler=("avskaaret", "size"),
               km=("lengde_m", lambda s: s.sum() / 1000),
               avskaaret=("avskaaret", "max"),
               rammet=("rammet", "max"),
               kommune=("kommune", lambda s: ", ".join(sorted(set(s.dropna())))))
    if "sum_okning_min" in e:
        agg["maks_okning_min"] = ("sum_okning_min", "max")
    return e.groupby("veg").agg(**agg).sort_values("avskaaret", ascending=False)


def stretches(roads, buffer_m=1):
    """Merge exposed links that touch (within 2 x buffer_m m) into stretches.

    Returns (links, stretches). links are the exposed links with a
    'strekning' column. stretches has one row per stretch, taken from its
    worst link (most homes cut off, then most affected), plus the number of
    links, the exposed length, the midpoint and an OpenStreetMap link.
    The worst stretch comes first.
    """
    u = roads[roads["utsatt"] == True].copy()
    buf = u.geometry.buffer(buffer_m)
    merged = buf.union_all() if hasattr(buf, "union_all") else buf.unary_union
    parts = gpd.GeoDataFrame(
        geometry=list(merged.geoms) if hasattr(merged, "geoms") else [merged], crs=u.crs)
    parts["strekning"] = range(len(parts))
    u = gpd.sjoin(u, parts, predicate="intersects", how="left").drop(columns="index_right")
    u = u[~u.index.duplicated()]

    worst = (u.sort_values(["avskaaret", "rammet"], ascending=False)
               .drop_duplicates("strekning"))
    totals = u.groupby("strekning").agg(lenker=("eid", "size"),
                                        km=("lengde_m", lambda x: x.sum() / 1000))
    s = worst.set_index("strekning").join(totals)
    s = s.sort_values(["avskaaret", "rammet"], ascending=False)

    mid = s.geometry.interpolate(0.5, normalized=True).to_crs(4326)
    s["lat"], s["lon"] = mid.y.round(5), mid.x.round(5)
    s["osm"] = [f"https://www.openstreetmap.org/?mlat={a}&mlon={b}#map=15/{a}/{b}"
                for a, b in zip(s["lat"], s["lon"])]
    s["kommune"] = municipality_names(s["kommunenummer"]).values
    s["veg"] = road_names(s)
    return u, s


# ----------------------------------------------------------------- LATEX ----

def thousands(n):
    """56305 -> 56\\,305"""
    return f"{int(n):,}".replace(",", "\\,")


def esc(x):
    """Escape characters that LaTeX treats as special."""
    return (str(x).replace("&", r"\&").replace("_", r"\_")
                  .replace("%", r"\%").replace("#", r"\#"))


def write_rows(name, rows, show=True):
    """Write LaTeX table rows to results/tables/<name>."""
    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / name).write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\n--- {name} ({len(rows)} rows) ---")
    if show:
        print("\n".join(rows))
