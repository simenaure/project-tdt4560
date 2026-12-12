"""
Buffer sensitivity test. Does NOT overwrite any result file.

For each buffer: exposed links, km and share of the network (scenario A numbers too:
homes cut off and homes with a longer trip when all exposed links are closed together).
Scenario B (one link at a time) is not run, so each buffer takes about a minute.

Run:  python3 src/buffer_test.py [sykehus|legevakt] [skred_100|skred_1000|skred_5000|alle]
Default: sykehus, skred_1000.
Save: results/<PREFIKS>_buffer_test.csv
"""

import sys
import time
from pathlib import Path

import geopandas as gpd
import momepy
import networkx as nx
import pandas as pd
import pyogrio
import shapely

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
NVE = ROOT / "data" / "nve"
OMRADE = "troms"
CRS = 25833

MAAL = sys.argv[1].lower() if len(sys.argv) > 1 else "sykehus"
VALG = sys.argv[2].lower() if len(sys.argv) > 2 else "skred_1000"
if MAAL not in ("sykehus", "legevakt"):
    sys.exit("Bruk:  python3 src/buffer_test.py [sykehus|legevakt] [skred_100|skred_1000|skred_5000|alle]")
PREFIKS = OMRADE if MAAL == "sykehus" else f"{OMRADE}_legevakt"

BUFFERE = [0, 1, 5, 10, 25]
TERSKEL_MIN = 0.5            # use the same value as in steng.py
TUNNEL_KODER = ["U"]

ALLE = {
    "skred_100":  ["Skred_Faresone100Aar.geojson",
                   "Skred_Faresone100Aar(nordland_og_finnmark).geojson"],
    "skred_1000": ["Skred_Faresone1000Aar.geojson",
                   "Skred_Faresone1000Aar(nordland_og_finnmark).geojson"],
    "skred_5000": ["Skred_Faresone5000Aar.geojson",
                   "Skred_Faresone5000Aar(nordland_og_finnmark).geojson"],
}
SCENARIER = ALLE if VALG == "alle" else {VALG: ALLE[VALG]}

# --- network, homes and destinations (as in steng.py) ---------------------
gpkg = RES / f"{PREFIKS}_analyse.gpkg"
vegnett0 = gpd.read_file(gpkg, layer="vegnett")
boliger0 = gpd.read_file(gpkg, layer="boliger")
mal = gpd.read_file(gpkg, layer="mal")

vegnett0["eid"] = range(len(vegnett0))
vegnett0["er_ferje"] = vegnett0["er_ferje"].fillna(False).astype(bool)
G = momepy.gdf_to_nx(vegnett0, approach="primal", length="lengde_m")
eid_til_kant = {d["eid"]: (u, v, k) for u, v, k, d in G.edges(keys=True, data=True)}

boliger0["node"] = list(zip(boliger0["node_x"], boliger0["node_y"]))
mal["node"] = list(zip(mal["node_x"], mal["node_y"]))
malnoder = set(mal["node"])


def avstander(graf):
    return nx.multi_source_dijkstra_path_length(graf, malnoder, weight="tid_min")


def reisetid(dist, boliger):
    return boliger["node"].map(dist).to_numpy(dtype=float)


basis = avstander(G)
boliger0["tid_base"] = reisetid(basis, boliger0)
har_forbindelse = boliger0["tid_base"].notna()
n_boliger = int(har_forbindelse.sum())
nett_km = vegnett0.loc[~vegnett0["er_ferje"], "lengde_m"].sum() / 1000
print(f"Mål: {MAAL}   boliger med forbindelse: {n_boliger}   vegnett uten ferje: {nett_km:.0f} km")


# --- hazard zones (as in steng.py) ----------------------------------------
def forste_flatelag(fil):
    lagliste = list(pyogrio.list_layers(fil))
    for lag, gtype in lagliste:
        t = str(gtype).lower()
        if "polygon" in t or "surface" in t:
            return lag
    for lag, gtype in lagliste:
        t = str(gtype).lower()
        if t in ("unknown", "none", "") or "geometrycollection" in t:
            return lag
    return lagliste[0][0]


def les_faresoner(filer):
    deler = []
    for navn in filer:
        f = NVE / navn
        g = gpd.read_file(f, layer=forste_flatelag(f)).explode(index_parts=False)
        g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])][["geometry"]]
        g = g.set_crs(CRS) if g.crs is None else g.to_crs(CRS)
        g["faretype"] = f.stem
        deler.append(g)
    fare = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    fare["geometry"] = shapely.force_2d(fare.geometry.values)
    xmin, ymin, xmax, ymax = vegnett0.total_bounds
    return fare.cx[xmin:xmax, ymin:ymax]


def finn_utsatte(vegnett, fare, buffer_m):
    maske = ~vegnett["er_ferje"] & ~vegnett["medium"].isin(TUNNEL_KODER)
    veg = vegnett[maske][["eid", "geometry"]].copy()
    if buffer_m > 0:
        veg["geometry"] = veg.buffer(buffer_m)
    treff = gpd.sjoin(veg, fare, predicate="intersects")
    return sorted(treff["eid"].unique())


# --- the test --------------------------------------------------------------
rader = []
for scenario, filer in SCENARIER.items():
    fare = les_faresoner(filer)
    for b in BUFFERE:
        t0 = time.time()
        utsatte = finn_utsatte(vegnett0, fare, b)
        km = vegnett0.loc[vegnett0["eid"].isin(utsatte), "lengde_m"].sum() / 1000

        H = G.copy()
        H.remove_edges_from([eid_til_kant[e] for e in utsatte])
        t = reisetid(avstander(H), boliger0)
        okning = t - boliger0["tid_base"].to_numpy(dtype=float)
        avsk = pd.isna(t) & har_forbindelse.to_numpy()
        lengre = (okning > TERSKEL_MIN) & ~avsk

        rader.append({"scenario": scenario, "buffer_m": b, "utsatte_lenker": len(utsatte),
                      "utsatt_km": round(km, 1), "andel_nett_pst": round(100 * km / nett_km, 1),
                      "avskaaret": int(avsk.sum()), "lengre_tid": int(lengre.sum())})
        print(f"  {scenario}  buffer {b:>2} m: {len(utsatte):>5} lenker, {km:6.1f} km "
              f"({100 * km / nett_km:.1f} %), avskåret {int(avsk.sum()):>6}, "
              f"lengre {int(lengre.sum()):>6}   ({time.time() - t0:.0f} s)")

tab = pd.DataFrame(rader)
print("\n" + tab.to_string(index=False))
ut = RES / f"{PREFIKS}_buffer_test.csv"
tab.to_csv(ut, index=False)
print(f"\nLagret {ut.relative_to(ROOT)}")