"""
Senja: steng veglenker som ligger i skredfaresoner og sammenlign
reisetid med basis. Kjører flere scenarier etter hverandre.

Forutsetter at building.py er kjørt (results/senja_analyse.gpkg finnes),
og at NVE-filene (GeoJSON/GPKG/SHP med polygoner) ligger i data/nve/.

For hvert scenario:
  A) alle utsatte lenker stengt samtidig
  B) én utsatt lenke stengt om gangen -> rangering av svake punkter

Kjør:  python3 src/stengning_scenarier.py
Lager: results/senja_<scenario>.gpkg  (lag: vegnett, boliger, mal)
       results/scenario_oppsummering.csv
"""

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import momepy
import networkx as nx
import shapely

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
NVE = ROOT / "data" 
CRS = 25833

BUFFER_M = 10        # lenker innen 10 m fra en sone regnes som utsatt
TERSKEL_MIN = 0.5    # økning i reisetid (min) før en bolig regnes som "rammet"
KJOR_ENKELTSTENGNING = True   # sett False for å hoppe over B (raskere)

# -------------------------------------------------------------------------
# SCENARIER: navn -> liste med filer i data/nve/ (filnavn uten mappe).
# Flom kan legges til senere, f.eks.:
#   "flom":           ["Flom_Aktsomhetsomrade.geojson"],
#   "skred_100+flom": ["Skred_Faresone100Aar.geojson", "Flom_Aktsomhetsomrade.geojson"],
# -------------------------------------------------------------------------
SCENARIER = {
    "skred_100":   ["Skred_Faresone100Aar.geojson"],
    "skred_1000":  ["Skred_Faresone1000Aar.geojson"],
    "skred_5000":  ["Skred_Faresone5000Aar.geojson"],
}

# =========================================================================
# 1. NETTVERK, BOLIGER OG MÅL FRA BASISANALYSEN
# =========================================================================
gpkg = RES / "senja_analyse.gpkg"
vegnett0 = gpd.read_file(gpkg, layer="vegnett")
boliger0 = gpd.read_file(gpkg, layer="boliger")
mal = gpd.read_file(gpkg, layer="mal")

vegnett0["eid"] = range(len(vegnett0))
G = momepy.gdf_to_nx(vegnett0, approach="primal", length="lengde_m")
eid_til_kant = {d["eid"]: (u, v, k) for u, v, k, d in G.edges(keys=True, data=True)}
print(f"Graf: {G.number_of_nodes()} noder, {G.number_of_edges()} kanter")

node_ids = list(G.nodes)
noder = gpd.GeoDataFrame(geometry=[shapely.Point(n) for n in node_ids], crs=CRS)


def koble_til_nettverk(punkter):
    punkter = punkter.drop(columns=["avstand_veg_m", "index_right"], errors="ignore")
    j = gpd.sjoin_nearest(punkter, noder, how="left", distance_col="avstand_veg_m")
    j = j[~j.index.duplicated()]
    j["node"] = [node_ids[i] for i in j["index_right"]]
    return j.drop(columns="index_right")


boliger0 = koble_til_nettverk(boliger0)
mal = koble_til_nettverk(mal)
malnoder = set(mal["node"])


def reisetid(graf, boliger):
    t = nx.multi_source_dijkstra_path_length(graf, malnoder, weight="tid_min")
    return boliger["node"].map(t)          # NaN = ingen vei til noe mål


boliger0["tid_base"] = reisetid(G, boliger0)


# =========================================================================
# 2. HJELPEFUNKSJONER
# =========================================================================
def les_faresoner(filer):
    deler = []
    for navn in filer:
        f = NVE / navn
        if not f.exists():
            tilgjengelig = ", ".join(p.name for p in sorted(NVE.iterdir()))
            raise SystemExit(f"Fant ikke {f.name} i {NVE}.\nFiler som finnes: {tilgjengelig}")
        g = gpd.read_file(f)
        g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])][["geometry"]]
        g = g.set_crs(CRS) if g.crs is None else g.to_crs(CRS)
        g["faretype"] = f.stem
        deler.append(g)
        print(f"  {f.name}: {len(g)} polygoner")
    fare = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    fare["geometry"] = shapely.force_2d(fare.geometry)
    return fare


def finn_utsatte(vegnett, fare):
    buf = vegnett[["eid", "geometry"]].copy()
    buf["geometry"] = buf.buffer(BUFFER_M)
    treff = gpd.sjoin(buf, fare, predicate="intersects")
    return treff.groupby("eid")["faretype"].agg(lambda s: ", ".join(sorted(set(s))))


# =========================================================================
# 3. KJØR SCENARIENE
# =========================================================================
oppsummering = []
for scenario, filer in SCENARIER.items():
    print(f"\n{'=' * 70}\nSCENARIO: {scenario}\n{'=' * 70}")
    try:
        fare = les_faresoner(filer)
    except SystemExit as e:
        print(f"  Hopper over: {e}")
        continue

    vegnett = vegnett0.copy()
    boliger = boliger0.copy()

    vegnett["faretype"] = vegnett["eid"].map(finn_utsatte(vegnett, fare))
    vegnett["utsatt"] = vegnett["faretype"].notna()
    utsatte = vegnett.loc[vegnett["utsatt"], "eid"].tolist()
    km = vegnett.loc[vegnett["utsatt"], "lengde_m"].sum() / 1000
    print(f"  Utsatte lenker: {len(utsatte)} ({km:.1f} km av "
          f"{vegnett['lengde_m'].sum() / 1000:.0f} km)")

    # --- A: alle utsatte lenker stengt ----------------------------------
    H = G.copy()
    H.remove_edges_from([eid_til_kant[e] for e in utsatte])
    boliger["tid_stengt"] = reisetid(H, boliger)
    boliger["okning_min"] = boliger["tid_stengt"] - boliger["tid_base"]
    boliger["avskaaret"] = boliger["tid_stengt"].isna()
    lengre = boliger["okning_min"] > TERSKEL_MIN

    print(f"  A) Alle stengt: {lengre.sum()} boliger får lengre reisetid, "
          f"{boliger['avskaaret'].sum()} blir avskåret")
    if lengre.any():
        print(f"     Økning: median {boliger.loc[lengre, 'okning_min'].median():.1f} min, "
              f"maks {boliger.loc[lengre, 'okning_min'].max():.1f} min")

    # --- B: én lenke stengt om gangen -----------------------------------
    if KJOR_ENKELTSTENGNING and utsatte:
        base = boliger["tid_base"].to_numpy()
        rader = []
        for e in utsatte:
            u, v, k = eid_til_kant[e]
            data = dict(G.edges[u, v, k])
            G.remove_edge(u, v, k)
            t = reisetid(G, boliger).to_numpy(dtype=float)
            G.add_edge(u, v, key=k, **data)
            okning = t - base
            avsk = np.isnan(t)
            rader.append({
                "eid": e,
                "rammet": int(((okning > TERSKEL_MIN) | avsk).sum()),
                "avskaaret": int(avsk.sum()),
                "sum_okning_min": float(np.nansum(np.where(okning > 0, okning, 0))),
            })
        vegnett = vegnett.merge(pd.DataFrame(rader), on="eid", how="left")

        vis = [c for c in ["adressenavn", "vegkategori", "vegnummer", "faretype",
                           "rammet", "avskaaret", "sum_okning_min"] if c in vegnett]
        topp = vegnett[vegnett["utsatt"]].sort_values(
            ["avskaaret", "rammet"], ascending=False).head(10)
        print("\n  B) 10 mest kritiske utsatte lenker:")
        print(topp[vis].to_string(index=False))

    # --- Lagre ----------------------------------------------------------
    ut = RES / f"senja_{scenario}.gpkg"
    vegnett.to_file(ut, layer="vegnett", driver="GPKG")
    boliger.drop(columns=["node"]).to_file(ut, layer="boliger", driver="GPKG")
    mal.drop(columns=["node"]).to_file(ut, layer="mal", driver="GPKG")
    print(f"\n  Lagret {ut.name}")

    oppsummering.append({
        "scenario": scenario,
        "utsatte_lenker": len(utsatte),
        "utsatt_km": round(km, 1),
        "boliger_lengre_tid": int(lengre.sum()),
        "boliger_avskaaret": int(boliger["avskaaret"].sum()),
        "median_okning_min": round(boliger.loc[lengre, "okning_min"].median(), 1)
                             if lengre.any() else 0,
    })

# =========================================================================
# 4. OPPSUMMERING
# =========================================================================
if oppsummering:
    tab = pd.DataFrame(oppsummering)
    print(f"\n{'=' * 70}\nOPPSUMMERING\n{'=' * 70}")
    print(tab.to_string(index=False))
    tab.to_csv(RES / "scenario_oppsummering.csv", index=False)
    print(f"\nLagret scenario_oppsummering.csv")