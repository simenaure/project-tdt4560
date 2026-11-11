"""
Steg 2: Steng veglenker i skredfaresoner og sammenlign reisetid med basis.

  Scenario A: alle utsatte lenker stengt samtidig
  Scenario B: én utsatt lenke stengt om gangen -> rangering av svake punkter

Ferjestrekninger stenges aldri (de krysser vann, ikke skredløp).
Boliger som ikke har vegforbindelse til noen stasjon i dag, holdes utenfor tallene.

Kjør:  python3 src/stengning.py [sykehus|legevakt]     (standard: sykehus)
Leser: results/troms_analyse.gpkg  (sykehus)  eller  results/troms_legevakt_analyse.gpkg  (legevakt)
Lager: results/<PREFIKS>_<scenario>.gpkg   (lag: vegnett, boliger, mal, fare)
       results/<PREFIKS>_scenario_oppsummering.csv
       results/<PREFIKS>_kommuner_<scenario>.csv
der PREFIKS er "troms" for sykehus og "troms_legevakt" for legevakt.
"""

import sys

import time
from pathlib import Path

import geopandas as gpd
import momepy
import networkx as nx
import numpy as np
import pandas as pd
import pyogrio
import shapely

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
NVE = ROOT / "data" / "nve"
OMRADE = "troms"
CRS = 25833

MAAL = sys.argv[1].lower() if len(sys.argv) > 1 else "sykehus"
if MAAL not in ("sykehus", "legevakt"):
    sys.exit("Bruk:  python3 src/stengning.py [sykehus|legevakt]")
PREFIKS = OMRADE if MAAL == "sykehus" else f"{OMRADE}_legevakt"   # må stemme med bygg_nettverk.py
print(f"Mål: {MAAL}")

BUFFER_M = 10                 # lenker innen 10 m fra en sone regnes som utsatt
TERSKEL_MIN = 0.5             # økning (min) før en bolig regnes som "rammet"
KJOR_ENKELTSTENGNING = True   # scenario B – sett False for en rask kjøring

# -------------------------------------------------------------------------
# SCENARIER: navn -> liste med kilder. Hver kilde er enten
#   - et filnavn i data/nve/ (første flate-lag i fila brukes), eller
#   - en ordbok som velger lag og filtrerer ut riktige soner:
#       {"fil": "Skredfaresoner.gml",
#        "lag": "SkredFaresone",                              # valgfri
#        "filter": {"skredStatistikkSannsynlighet": "100"},   # valgfri, kolonne: verdi(er)
#        "navn": "skred_faresone_100"}                        # valgfri, vises i faretype
# Kjør src/sjekk_nve.py for å se hvilke lag, kolonner og verdier filene har.
# -------------------------------------------------------------------------
SCENARIER = {
    "skred_100":  ["Skred_Faresone100Aar.geojson"],
    "skred_1000": ["Skred_Faresone1000Aar.geojson"],
    "skred_5000": ["Skred_Faresone5000Aar.geojson"],
}

# =========================================================================
# 1. NETTVERK, BOLIGER OG MÅL
# =========================================================================
gpkg = RES / f"{PREFIKS}_analyse.gpkg"
vegnett0 = gpd.read_file(gpkg, layer="vegnett")
boliger0 = gpd.read_file(gpkg, layer="boliger")
mal = gpd.read_file(gpkg, layer="mal")

vegnett0["eid"] = range(len(vegnett0))
vegnett0["er_ferje"] = vegnett0["er_ferje"].fillna(False).astype(bool)
G = momepy.gdf_to_nx(vegnett0, approach="primal", length="lengde_m")
eid_til_kant = {d["eid"]: (u, v, k) for u, v, k, d in G.edges(keys=True, data=True)}
print(f"Graf: {G.number_of_nodes()} noder, {G.number_of_edges()} kanter")

node_ids = list(G.nodes)
noder = gpd.GeoDataFrame(geometry=[shapely.Point(n) for n in node_ids], crs=CRS)


def koble_til_nettverk(punkter):
    """Bruk tilkoblingspunktet på vegen fra bygg_nettverk.py (node_x/node_y).
    Finnes det ikke (eldre resultatfil), brukes nærmeste node som før."""
    if {"node_x", "node_y"} <= set(punkter.columns):
        p = punkter.copy()
        p["node"] = list(zip(p["node_x"], p["node_y"]))
        mangler = ~p["node"].isin(G.nodes)
        if mangler.any():
            print(f"  ADVARSEL: {mangler.sum()} punkter har en node som ikke finnes i grafen")
        return p
    punkter = punkter.drop(columns=["avstand_veg_m", "index_right"], errors="ignore")
    j = gpd.sjoin_nearest(punkter, noder, how="left", distance_col="avstand_veg_m")
    j = j[~j.index.duplicated()]
    j["node"] = [node_ids[i] for i in j["index_right"]]
    return j.drop(columns="index_right")


boliger0 = koble_til_nettverk(boliger0)
mal = koble_til_nettverk(mal)
malnoder = set(mal["node"])


def avstander(graf):
    return nx.multi_source_dijkstra_path_length(graf, malnoder, weight="tid_min")


def reisetid(dist, boliger):
    return boliger["node"].map(dist).to_numpy(dtype=float)   # NaN = ingen forbindelse


basis_dist = avstander(G)
boliger0["tid_base"] = reisetid(basis_dist, boliger0)
har_forbindelse = boliger0["tid_base"].notna()
print(f"Boliger: {len(boliger0)}, av dem {(~har_forbindelse).sum()} uten forbindelse i dag "
      f"(holdes utenfor tallene)")


def er_stram(u, v, k):
    """Ligger kanten på en korteste vei? Hvis ikke kan stengning ikke endre noen reisetid."""
    if u not in basis_dist or v not in basis_dist:
        return False
    w = G.edges[u, v, k]["tid_min"]
    return (abs(basis_dist[u] + w - basis_dist[v]) < 1e-9 or
            abs(basis_dist[v] + w - basis_dist[u]) < 1e-9)


def forste_flatelag(fil):
    """Første lag med flater. GeoJSON og enkelte GML-filer oppgir ofte geometritypen som
    'Unknown' (blandet Polygon/MultiPolygon) – da brukes laget likevel, og les_kilde
    beholder bare flatene."""
    lagliste = list(pyogrio.list_layers(fil))
    for lag, gtype in lagliste:
        t = str(gtype).lower()
        if "polygon" in t or "surface" in t:
            return lag
    for lag, gtype in lagliste:
        t = str(gtype).lower()
        if t in ("unknown", "none", "") or "geometrycollection" in t:
            return lag
    if len(lagliste) == 1:
        return lagliste[0][0]
    raise ValueError(f"{fil.name} har ingen flate-lag (lag: {lagliste})")


def les_kilde(kilde):
    if isinstance(kilde, str):
        kilde = {"fil": kilde}
    f = NVE / kilde["fil"]
    if not f.exists():
        raise FileNotFoundError(f"Fant ikke {f.name} i {NVE}")
    lag = kilde.get("lag") or forste_flatelag(f)
    g = gpd.read_file(f, layer=lag)
    for kol, verdi in kilde.get("filter", {}).items():
        if kol not in g:
            raise KeyError(f"{f.name} [{lag}] har ikke kolonnen '{kol}'")
        verdier = verdi if isinstance(verdi, (list, tuple, set)) else [verdi]
        g = g[g[kol].astype(str).isin([str(v) for v in verdier])]
    g = g.explode(index_parts=False)
    g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])][["geometry"]]
    g = g.set_crs(CRS) if g.crs is None else g.to_crs(CRS)
    g["faretype"] = kilde.get("navn", f.stem)
    filtertekst = f"  filter {kilde['filter']}" if kilde.get("filter") else ""
    print(f"  {f.name} [{lag}]{filtertekst}: {len(g)} polygoner")
    if len(g) == 0:
        print("    ADVARSEL: ingen polygoner – sjekk lag og filter med sjekk_nve.py")
    return g


def les_faresoner(kilder):
    deler = [les_kilde(k) for k in kilder]
    fare = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    fare["geometry"] = shapely.force_2d(fare.geometry.values)
    xmin, ymin, xmax, ymax = vegnett0.total_bounds
    return fare.cx[xmin:xmax, ymin:ymax]


def finn_utsatte(vegnett, fare):
    veg = vegnett[~vegnett["er_ferje"]][["eid", "geometry"]].copy()
    veg["geometry"] = veg.buffer(BUFFER_M)
    treff = gpd.sjoin(veg, fare, predicate="intersects")
    return treff.groupby("eid")["faretype"].agg(lambda s: ", ".join(sorted(set(s))))


# =========================================================================
# 2. KJØR SCENARIENE
# =========================================================================
oppsummering = []
for scenario, filer in SCENARIER.items():
    print(f"\n{'=' * 70}\nSCENARIO: {scenario}\n{'=' * 70}")
    t0 = time.time()
    try:
        fare = les_faresoner(filer)
    except (FileNotFoundError, KeyError, ValueError) as e:
        print(f"  Hopper over: {e}")
        continue

    vegnett = vegnett0.copy()
    boliger = boliger0.copy()

    vegnett["faretype"] = vegnett["eid"].map(finn_utsatte(vegnett, fare))
    vegnett["utsatt"] = vegnett["faretype"].notna()
    utsatte = vegnett.loc[vegnett["utsatt"], "eid"].tolist()
    km = vegnett.loc[vegnett["utsatt"], "lengde_m"].sum() / 1000
    print(f"  Utsatte lenker: {len(utsatte)} ({km:.1f} km)")

    # --- A: alle utsatte lenker stengt -----------------------------------
    H = G.copy()
    H.remove_edges_from([eid_til_kant[e] for e in utsatte])
    boliger["tid_stengt"] = reisetid(avstander(H), boliger)
    boliger["okning_min"] = boliger["tid_stengt"] - boliger["tid_base"]
    boliger["avskaaret"] = boliger["tid_stengt"].isna() & har_forbindelse
    lengre = (boliger["okning_min"] > TERSKEL_MIN) & ~boliger["avskaaret"]

    print(f"  A) Alle stengt: {lengre.sum()} boliger får lengre reisetid, "
          f"{boliger['avskaaret'].sum()} blir avskåret")

    per_kommune = (boliger[har_forbindelse]
                   .assign(lengre=lengre[har_forbindelse])
                   .groupby("kommune")
                   .agg(boliger=("node", "size"), lengre_tid=("lengre", "sum"),
                        avskaaret=("avskaaret", "sum"),
                        median_okning_min=("okning_min", lambda s: s[s > TERSKEL_MIN].median()))
                   .round(1)
                   .sort_values("avskaaret", ascending=False))
    per_kommune.to_csv(RES / f"{PREFIKS}_kommuner_{scenario}.csv")
    print("\n  Mest rammede kommuner:")
    print(per_kommune.head(8).to_string())

    # --- B: én lenke stengt om gangen ------------------------------------
    if KJOR_ENKELTSTENGNING and utsatte:
        base = boliger["tid_base"].to_numpy(dtype=float)
        rader = []
        hoppet = 0
        start = time.time()
        for i, e in enumerate(utsatte, 1):
            u, v, k = eid_til_kant[e]
            if not er_stram(u, v, k):
                rader.append({"eid": e, "rammet": 0, "avskaaret": 0, "sum_okning_min": 0.0})
                hoppet += 1
                continue
            data = dict(G.edges[u, v, k])
            G.remove_edge(u, v, k)
            t = reisetid(avstander(G), boliger)
            G.add_edge(u, v, key=k, **data)

            okning = t - base
            avsk = np.isnan(t) & ~np.isnan(base)
            rader.append({
                "eid": e,
                "rammet": int(((okning > TERSKEL_MIN) | avsk).sum()),
                "avskaaret": int(avsk.sum()),
                "sum_okning_min": float(np.nansum(np.where(okning > 0, okning, 0))),
            })
            if i % 100 == 0 or i == len(utsatte):
                brukt = time.time() - start
                igjen = brukt / i * (len(utsatte) - i)
                print(f"  B) {i}/{len(utsatte)}  (~{igjen / 60:.1f} min igjen)")
        print(f"  B) {hoppet} lenker hoppet over (ikke på noen korteste vei)")
        vegnett = vegnett.merge(pd.DataFrame(rader), on="eid", how="left")

        vis = [c for c in ["adressenavn", "vegkategori", "vegnummer", "kommunenummer",
                           "rammet", "avskaaret"] if c in vegnett]
        topp = vegnett[vegnett["utsatt"]].sort_values(["rammet", "avskaaret"], ascending=False)
        print("\n  10 mest kritiske utsatte lenker:")
        print(topp[vis].head(10).to_string(index=False))

    # --- Lagre -----------------------------------------------------------
    ut = RES / f"{PREFIKS}_{scenario}.gpkg"
    vegnett.to_file(ut, layer="vegnett", driver="GPKG")
    boliger.drop(columns=["node"]).to_file(ut, layer="boliger", driver="GPKG")
    mal.drop(columns=["node"]).to_file(ut, layer="mal", driver="GPKG")
    fare.to_file(ut, layer="fare", driver="GPKG")       # faresonene som ble brukt (til nettsiden)
    print(f"\n  Lagret {ut.name}  ({(time.time() - t0) / 60:.1f} min)")

    oppsummering.append({
        "scenario": scenario,
        "utsatte_lenker": len(utsatte),
        "utsatt_km": round(km, 1),
        "boliger_med_forbindelse": int(har_forbindelse.sum()),
        "boliger_lengre_tid": int(lengre.sum()),
        "boliger_avskaaret": int(boliger["avskaaret"].sum()),
        "median_okning_min": round(float(boliger.loc[lengre, "okning_min"].median()), 1)
                             if lengre.any() else 0,
    })

# =========================================================================
# 3. OPPSUMMERING
# =========================================================================
if oppsummering:
    tab = pd.DataFrame(oppsummering)
    print(f"\n{'=' * 70}\nOPPSUMMERING\n{'=' * 70}")
    print(tab.to_string(index=False))
    tab.to_csv(RES / f"{PREFIKS}_scenario_oppsummering.csv", index=False)