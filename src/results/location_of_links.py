"""
Where the exposed links and stretches are: in Troms or in the neighbouring
municipalities (Narvik, Evenes, Lødingen, Sortland, Andøy)

Ferries are left out of the link counts and km, but not of the stretches,
so the stretches are the same as in tables.py.
"""

import pandas as pd

from common import MUNICIPALITIES, TARGETS, YEARS, read, stretches

CLASSES = ["Cut off", "Longer trip only", "No effect"]


def area(numbers):
    """Troms if the municipality number is one of the Troms municipalities."""
    num = pd.to_numeric(numbers, errors="coerce")
    return num.isin(list(MUNICIPALITIES)).map({True: "Troms", False: "Neighbouring"})


def links_and_km(df):
    g = df.groupby("omrade").agg(links=("lengde_m", "size"),
                                 km=("lengde_m", lambda s: s.sum() / 1000))
    return g.round({"km": 1})


for key, t in TARGETS.items():
    for year in YEARS:
        print(f"\n===== {t['label']}, {year} years =====")
        v_all = read(key, year, "vegnett")
        v = v_all[v_all["er_ferje"] != True].copy()
        v["omrade"] = area(v["kommunenummer"]).values

        print("All links and km:")
        print(links_and_km(v).round(0).astype(int))
        print("Exposed links and km:")
        print(links_and_km(v[v["utsatt"] == True]))

        _, s = stretches(v_all)       # same stretches as in tables.py
        s["omrade"] = area(s["kommunenummer"]).values
        s["klasse"] = "No effect"
        s.loc[s["rammet"] > 0, "klasse"] = "Longer trip only"
        s.loc[s["avskaaret"] > 0, "klasse"] = "Cut off"
        tab = pd.crosstab(pd.Categorical(s["klasse"], CLASSES), s["omrade"],
                          margins=True, margins_name="All",
                          rownames=["klasse"], dropna=False)
        print("Stretches by effect (area of the worst link):")
        print(tab)