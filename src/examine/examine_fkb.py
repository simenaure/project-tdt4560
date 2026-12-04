"""
1) Teller alle bygninger i FKB-filene (per fil og totalt), pluss boliger (111-199) og helsebygg (700-799).
2) Lister helsebygg per fil og type, og alle sykehus og klinikker (71x og 73x) med posisjon.
Lagrer results/bygg_antall.csv og results/helsebygg.gpkg.

Kjør:  python3 src/tell_bygg.py            (alle filer i data/fkb)
       python3 src/tell_bygg.py 5540       (bare filer med 5540 i navnet)
"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = Path("/Users/simenaure/Desktop/project-tdt4560")
FKB_MAPPE = ROOT / "data" / "fkb"
UT_TALL = ROOT / "results" / "bygg_antall.csv"
UT_HELSE = ROOT / "results" / "helsebygg.gpkg"
CRS = 25833

BOLIG = (111, 199)
HELSE = (700, 799)
TYPER = {
    711: "Lokalsykehus", 712: "Sentralsykehus", 713: "Region-/universitetssykehus",
    714: "Spesialsykehus", 719: "Annet sykehus",
    721: "Sykehjem", 722: "Bo- og behandlingssenter", 723: "Rehabiliteringsinstitusjon",
    729: "Annet sykehjem",
    731: "Klinikk, legekontor, poliklinikk", 732: "Helse- og sosialsenter, helsestasjon",
    739: "Annen primærhelse",
}

filter_tekst = sys.argv[1].lower() if len(sys.argv) > 1 else ""
filer = sorted(p for p in FKB_MAPPE.glob("*")
               if p.suffix.lower() in {".gml", ".gpkg", ".geojson"} and filter_tekst in p.name.lower())
if not filer:
    sys.exit(f"Fant ingen FKB-filer i {FKB_MAPPE} med '{filter_tekst}' i navnet")
print(f"Leser {len(filer)} fil(er): {', '.join(f.name for f in filer)}\n")

alle, helse = [], []
for f in filer:
    for lag in [r[0] for r in pyogrio.list_layers(f)]:
        felt = list(pyogrio.read_info(f, layer=lag)["fields"])
        tk = next((x for x in felt if x.lower() == "bygningstype"), None)
        if not tk:
            continue
        ekstra = [x for x in felt if x.lower() in ("bygningsnummer", "bygningsstatus")]
        g = gpd.read_file(f, layer=lag, columns=[tk, *ekstra])
        g["bt"] = pd.to_numeric(g[tk], errors="coerce")
        g["kildefil"] = f.name
        alle.append(g[["kildefil", "bt"]])

        h = g[g["bt"].between(*HELSE)].copy()
        if not h.empty:
            h = h.set_crs(CRS, allow_override=True) if h.crs is None else h.to_crs(CRS)
            h["geometry"] = h.geometry.representative_point()
            helse.append(h[["bt", *ekstra, "kildefil", "geometry"]])
        break
    else:
        print(f"  (hoppet over {f.name}: fant ikke kolonnen bygningstype)")

if not alle:
    sys.exit("Fant ingen bygninger med kolonnen bygningstype")

# ---------- 1. Alle bygninger ----------
b = pd.concat(alle, ignore_index=True)
b["gruppe"] = "annet"
b.loc[b["bt"].between(*BOLIG), "gruppe"] = "bolig"
b.loc[b["bt"].between(*HELSE), "gruppe"] = "helse"
b.loc[b["bt"].isna(), "gruppe"] = "uten type"

per_fil = b.pivot_table(index="kildefil", columns="gruppe", values="bt", aggfunc="size", fill_value=0)
per_fil["alle"] = per_fil.sum(axis=1)
print("=== Antall bygninger per fil ===")
print(per_fil.to_string())
print("\n=== Totalt ===")
print(b["gruppe"].value_counts().to_string())
print(f"ALLE BYGNINGER: {len(b)}")

print("\n=== Antall per hovedgruppe (første siffer i bygningstype) ===")
print((b["bt"] // 100).dropna().astype(int).value_counts().sort_index().rename("antall").to_string())

UT_TALL.parent.mkdir(exist_ok=True)
per_fil.to_csv(UT_TALL)

# ---------- 2. Helsebygg ----------
if not helse:
    print("\nFant ingen helsebygg (700-799) i disse filene")
    sys.exit()

hb = gpd.GeoDataFrame(pd.concat(helse, ignore_index=True), crs=CRS)
hb["type"] = hb["bt"].map(TYPER).fillna("?")
ll = hb.to_crs(4326)
hb["lengde"], hb["bredde"] = ll.geometry.x.round(5), ll.geometry.y.round(5)
hb["osm"] = [f"https://www.openstreetmap.org/?mlat={p.y:.5f}&mlon={p.x:.5f}#map=19/{p.y:.5f}/{p.x:.5f}"
             for p in ll.geometry]

print("\n=== Antall helsebygg per fil og type ===")
print(hb.groupby(["kildefil", "bt", "type"]).size().rename("antall").to_string())

print("\n=== Alle sykehus og klinikker (71x og 73x) ===")
vis = hb[hb["bt"].between(710, 719) | hb["bt"].between(730, 739)]
kol = [c for c in ["kildefil", "bt", "type", "bygningsnummer", "bygningsstatus", "lengde", "bredde", "osm"]
       if c in vis]
pd.set_option("display.width", 250, "display.max_colwidth", 120)
print(vis[kol].sort_values(["kildefil", "bt"]).to_string(index=False) if len(vis) else "  ingen")

hb.to_file(UT_HELSE, layer="helsebygg", driver="GPKG")
print(f"\nLagret {UT_TALL.relative_to(ROOT)} og {UT_HELSE.relative_to(ROOT)} ({len(hb)} helsebygg)")
