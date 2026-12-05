"""
Checks and numbers that are quoted in the text but are not tables or figures.
Nothing is saved; everything is printed.

    python src/explore.py                 # every section
    python src/explore.py baseline roads  # only some sections

Sections: layers, baseline, scenarios, roads, stretches
"""

import sys

import geopandas as gpd
import pandas as pd
import pyogrio

from common import (TARGETS, THRESHOLD_MIN, YEARS, gpkg, municipality_names,
                    per_road, read, stretches)


def layers(year=1000):
    """What is in a result file: layers, rows, columns."""
    f = gpkg("hospital", year)
    for layer, geom in pyogrio.list_layers(f):
        gdf = gpd.read_file(f, layer=layer)
        print(f"\nLayer: {layer} ({geom}), {len(gdf)} rows")
        print("Columns:", gdf.columns.tolist())


def baseline():
    """Baseline travel time: slowest homes, Kvænangen, homes far from the road,
    homes with no baseline at all."""
    b = read("hospital", 100, "boliger")
    b["navn"] = municipality_names(b["kommune"]).values

    print("10 slowest homes:")
    print(b.sort_values("tid_base", ascending=False).head(10)[["navn", "tid_base"]])

    k = b[pd.to_numeric(b["kommune"], errors="coerce") == 5546]   # Kvænangen
    print("\nKvænangen:")
    print(k["tid_base"].describe().round(1))
    print((k["tid_base"] > 400).sum(), "homes over 400 min of", len(k))
    p = k.sort_values("tid_base", ascending=False).head(1).to_crs(4326).geometry.iloc[0]
    print(f"slowest home at lat {p.y:.5f}, lon {p.x:.5f}")

    far = b[b["avstand_veg_m"] > 500]
    print(f"\n{len(far)} homes more than 500 m from the road")
    print(far.groupby("navn").size().sort_values(ascending=False).head(8))
    print(far["avskaaret"].value_counts())

    none = b[b["tid_base"].isna()]
    print(f"\n{len(none)} homes without baseline")
    print(none.groupby("navn").size().sort_values(ascending=False).head(5))


def scenarios():
    """Per return period: exposure, homes inside zones, size of the increase,
    and the scenario A / B headline numbers."""
    for key, t in TARGETS.items():
        for year in YEARS:
            print(f"\n===== {t['label']}, {year} years =====")
            v = read(key, year, "vegnett")
            b = read(key, year, "boliger")
            fare = read(key, year, "fare")

            road = v[v["er_ferje"] != True]
            total = road["lengde_m"].sum() / 1000
            exp = road[road["utsatt"] == True]
            km = exp["lengde_m"].sum() / 1000
            print(f"network {total:.0f} km, exposed {km:.1f} km ({100 * km / total:.1f} %)")
            print((exp.groupby("vegkategori")["lengde_m"].sum() / 1000).round(1).to_dict())

            inside = gpd.sjoin(b, fare[["geometry"]], predicate="within").index.unique()
            print(f"homes in zones {len(inside)} of {len(b)}; cut off and in zone "
                  f"{b.loc[inside, 'avskaaret'].sum()} of {b['avskaaret'].sum()}")

            # Scenario A
            n = b["tid_base"].notna().sum()
            longer = b[(b["okning_min"] > THRESHOLD_MIN) & (b["avskaaret"] != True)]
            print(f"A: homes {n}, cut off {b['avskaaret'].sum()}, longer {len(longer)}")
            classes = pd.cut(longer["okning_min"], [THRESHOLD_MIN, 15, 60, float("inf")],
                             labels=["0.5-15", "15-60", ">60"])
            print("   increase (min):", classes.value_counts().sort_index().to_dict())

            # Scenario B
            e = v[v["utsatt"] == True]
            print(f"B: exposed links {len(e)}, with any effect {(e['rammet'] > 0).sum()}, "
                  f"cut off >100 homes {(e['avskaaret'] > 100).sum()}, "
                  f"worst single link {e['avskaaret'].max()}")


def roads(year=1000):
    """Scenario B per road, with number of exposed pieces and largest increase."""
    print(per_road(read("hospital", year, "vegnett")).head(15).round(1).to_string())


def stretch_counts():
    """How many stretches there are and how many matter."""
    for key, t in TARGETS.items():
        for year in YEARS:
            u, s = stretches(read(key, year, "vegnett"))
            print(f"{t['label']:15} {year:5}: {len(u)} links -> {len(s)} stretches, "
                  f"cut off >0: {(s['avskaaret'] > 0).sum()}, "
                  f"affected >0: {(s['rammet'] > 0).sum()}, "
                  f"cut off >100: {(s['avskaaret'] > 100).sum()}")


SECTIONS = {"layers": layers, "baseline": baseline, "scenarios": scenarios,
            "roads": roads, "stretches": stretch_counts}

if __name__ == "__main__":
    for name in sys.argv[1:] or SECTIONS:
        print(f"\n########## {name} ##########")
        SECTIONS[name]()
