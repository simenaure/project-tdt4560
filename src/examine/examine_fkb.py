"""
Finn alle helsebygg (bygningstype 700–799) i FKB-filene, så du kan se hvilken
kode et sykehus faktisk har (f.eks. i Alta).

Kjør:  python3 src/sjekk_helsebygg.py            # alle FKB-filer
       python3 src/sjekk_helsebygg.py alta       # bare filer med "alta" i navnet
       python3 src/sjekk_helsebygg.py 5601       # bare filer med "5601" i navnet

Lager: results/helsebygg.gpkg  (lag: helsebygg) – åpne i QGIS og merk med 'bt'
"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parent.parent
FKB_MAPPE = ROOT / "data" / "fkb"
UT = ROOT / "results" / "helsebygg.gpkg"
CRS = 25833

# SSB-standard for bygningstype, helsebygg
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

deler = []
for f in filer:
    for lag in [r[0] for r in pyogrio.list_layers(f)]:
        felt = list(pyogrio.read_info(f, layer=lag)["fields"])
        typekol = next((x for x in felt if x.lower() == "bygningstype"), None)
        if not typekol:
            continue
        ekstra = [x for x in felt if x.lower() in ("bygningsnummer", "bygningsstatus")]
        g = gpd.read_file(f, layer=lag, columns=[typekol, *ekstra])
        g["bt"] = pd.to_numeric(g[typekol], errors="coerce")
        g = g[g["bt"].between(700, 799)].copy()
        if g.empty:
            break
        g = g.set_crs(CRS, allow_override=True) if g.crs is None else g.to_crs(CRS)
        g["geometry"] = g.geometry.representative_point()
        g["kildefil"] = f.name
        deler.append(g[["bt", *ekstra, "kildefil", "geometry"]])
        break

if not deler:
    sys.exit("Fant ingen helsebygg (700–799) i disse filene")

h = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
h["type"] = h["bt"].map(TYPER).fillna("?")
ll = h.to_crs(4326)
h["lengde"], h["bredde"] = ll.geometry.x.round(5), ll.geometry.y.round(5)

print("=== Antall helsebygg per fil og type ===")
print(h.groupby(["kildefil", "bt", "type"]).size().rename("antall").to_string())

print("\n=== Alle sykehus og klinikker (71x og 73x) ===")
vis = h[h["bt"].between(710, 719) | h["bt"].between(730, 739)]
kol = [c for c in ["kildefil", "bt", "type", "bygningsnummer", "bygningsstatus", "lengde", "bredde"] if c in vis]
print(vis[kol].sort_values(["kildefil", "bt"]).to_string(index=False) if len(vis) else "  ingen")

UT.parent.mkdir(exist_ok=True)
h.to_file(UT, layer="helsebygg", driver="GPKG")
print(f"\nLagret {UT.relative_to(ROOT)}  ({len(h)} helsebygg) – åpne i QGIS for å se dem på kart")



fkb = "data/senja_fkb_bygg.gml"   # your file name
for navn, geomtype in pyogrio.list_layers(fkb):
    info = pyogrio.read_info(fkb, layer=navn)
    print(f"{navn:30s} {geomtype:20s} {info['features']:6d} objekter")




"""
Hjelpeskript: list helsebygg (SSB bygningstype 700-799) i FKB-Bygning i valgte kommuner,
så du kan finne bygningsnummeret til en legevakt og skrive det i en ny kolonne som heter
'bygningsnummer' i legevaktlisten (Excel-fila). bygg_nettverk.py bruker da posisjonen til den
bygningen i stedet for adresseoppslaget.

Kjør:  python3 src/finn_legevakt_bygg.py 5540 5536 5532
       (kommunenumre; uten argument listes alle kommuner i dataene)

For hver bygning skrives bygningsnummer, type, status, posisjon og en lenke til
OpenStreetMap, så du kan se på kartet hvilket bygg som er legevakten.
Ingenting skrives til disk.
"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely

ROOT = Path(__file__).resolve().parent.parent
FKB_MAPPE = ROOT / "data" / "fkb"
KOMMUNE_MAPPE = ROOT / "data" / "kommuner"
CRS = 25833
HELSE_TYPER = (700, 799)          # SSB bygningstype 7xx: helsebygg


def finn_filer(mappe):
    return sorted(p for p in mappe.glob("*") if p.suffix.lower() in {".gml", ".gpkg", ".geojson"})


def les(fil, lag):
    g = gpd.read_file(fil, layer=lag)
    g = g[g.geometry.notna()].explode(index_parts=False)
    g["geometry"] = shapely.force_2d(g.geometry.values)
    g = g.set_crs(CRS, allow_override=True) if g.crs is None else g.to_crs(CRS)
    g["kildefil"] = fil.name
    return g


def kommunegrenser():
    deler = []
    if not KOMMUNE_MAPPE.exists():
        return None
    for f in finn_filer(KOMMUNE_MAPPE):
        for lag, gtype in pyogrio.list_layers(f):
            if "polygon" not in str(gtype).lower() and "surface" not in str(gtype).lower():
                continue
            felt = list(pyogrio.read_info(f, layer=lag)["fields"])
            nr = next((c for c in felt if c.lower() in ("kommunenummer", "kommunenr")), None)
            if nr:
                g = gpd.read_file(f, layer=lag)[[nr, "geometry"]].rename(columns={nr: "kommunenummer"})
                deler.append(g.set_crs(CRS, allow_override=True) if g.crs is None else g.to_crs(CRS))
    if not deler:
        return None
    k = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    k["kommunenummer"] = k["kommunenummer"].astype("string").str.zfill(4)
    return k


if __name__ == "__main__":
    onsket = set(a.zfill(4) for a in sys.argv[1:])
    deler = []
    for f in finn_filer(FKB_MAPPE):
        for lag in [r[0] for r in pyogrio.list_layers(f)]:
            felt = list(pyogrio.read_info(f, layer=lag)["fields"])
            tk = next((x for x in felt if x.lower() == "bygningstype"), None)
            if tk:
                g = les(f, lag)
                g["bt"] = pd.to_numeric(g[tk], errors="coerce")
                g = g[g["bt"].between(*HELSE_TYPER)]
                deler.append(g)
                break
    if not deler:
        sys.exit("Fant ingen FKB-bygninger med bygningstype")
    b = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    b["geometry"] = b.geometry.representative_point()
    k = kommunegrenser()
    if k is not None:
        j = gpd.sjoin(b[["geometry"]], k, predicate="within", how="left")
        b["kommune"] = j[~j.index.duplicated()]["kommunenummer"]
    else:
        b["kommune"] = b["kildefil"].str.extract(r"(\d{4})")[0]
    if onsket:
        b = b[b["kommune"].isin(onsket)]
    ll = b.to_crs(4326).geometry
    b["osm"] = [f"https://www.openstreetmap.org/?mlat={p.y:.5f}&mlon={p.x:.5f}#map=19/{p.y:.5f}/{p.x:.5f}" for p in ll]
    kol = [c for c in ["bygningsnummer", "bt", "bygningsstatus", "kommune", "osm"] if c in b]
    pd.set_option("display.width", 250, "display.max_colwidth", 120)
    for kommune, grp in b.groupby("kommune"):
        print(f"\n=== Kommune {kommune}: {len(grp)} helsebygg ===")
        print(grp.sort_values("bt")[kol].to_string(index=False))
    print("\nTyper: 711-719 sykehus, 721 sykehjem, 723 rehabilitering, 731 klinikk/legekontor/legesenter.")
    print("Skriv bygningsnummeret i kolonnen 'bygningsnummer' på riktig rad i legevaktlisten (Excel).")