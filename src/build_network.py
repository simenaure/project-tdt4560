"""
Steg 1: Bygg et kjørbart vegnett for Troms + nabokommuner, koble på boliger og
sykehus (fra FKB-Bygning), og beregn avstand (og reisetid) fra hver bolig til nærmeste sykehus og legevakt.

Nabokommunene (Loppa, Alta, Kautokeino, Narvik, Evenes, Lødingen, Sortland) er med
som BUFFER: vegene deres brukes, slik at en bolig nær fylkesgrensen kan kjøre til
et sykehus på andre siden. Resultatene beregnes bare for boliger i Troms.

Mappestruktur (alle filer i en mappe leses og slås sammen):
  data/nvdb/        NVDB Vegnett, én eller flere filer (.gml / .gpkg)
  data/fkb/         FKB-Bygning, én eller flere filer (.gml / .gpkg)
  data/kommuner/    (anbefalt) kommunegrenser fra Kartverket (.gml) – gir
                    sikrest kobling av boliger til kommune

Mål (velges på kommandolinja):
  python3 src/bygg_nettverk.py sykehus     (standard) -> results/troms_analyse.gpkg
      Sykehus finnes automatisk i FKB-Bygning (bygningstype 711-719), se lag_sykehus.
  python3 src/bygg_nettverk.py legevakt               -> results/troms_legevakt_analyse.gpkg
      Legevaktene leses fra en håndlaget CSV (se LEGEVAKT_CSV), fordi FKB ikke har egen
      bygningstype for legevakt.

Lager: results/<PREFIKS>_analyse.gpkg  (lag: vegnett, boliger, mal)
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
from shapely.geometry import LineString
from shapely.ops import substring

# =========================================================================
# INNSTILLINGER
# =========================================================================
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
NVDB_MAPPE = DATA / "nvdb"
FKB_MAPPE = DATA / "fkb"
KOMMUNE_MAPPE = DATA / "kommuner"
RES = ROOT / "results"
OMRADE = "troms"          # prefiks på alle resultatfiler

# Hva boligene måler avstand til: "sykehus" (FKB-bygninger) eller "legevakt" (liste i CSV)
MAAL = sys.argv[1].lower() if len(sys.argv) > 1 else "sykehus"
if MAAL not in ("sykehus", "legevakt"):
    sys.exit("Bruk:  python3 src/bygg_nettverk.py [sykehus|legevakt]")
PREFIKS = OMRADE if MAAL == "sykehus" else f"{OMRADE}_legevakt"   # sykehus beholder gamle filnavn

# Legevakt: håndlaget CSV, én rad per legevakt:  navn;dekker;bygningsnummer;lat;lon
# (kolonnen 'type' er valgfri; er den med, brukes bare rader med type = legevakt).
# Posisjon hentes fra FKB-bygget med bygningsnummeret; uten nummer brukes lat/lon (WGS84).
# Finn bygningsnummer med src/finn_legevakt_bygg.py.
LEGEVAKT_CSV = DATA / "building" / "maal.csv"
CRS = 25833               # EUREF89 UTM 33 (Finnmark-data i UTM 35 regnes om automatisk)

# Boliger i kommuner med disse fylkesnumrene analyseres (55 = Troms).
# Nabokommunene er bare buffer.
ANALYSE_FYLKER = ("55",)

BILVEG_TYPER = ["bilveg", "kanalveg", "rkj"]
FERJE_TYPER = ["bilferje"]
DETALJNIVA = ["VTKB", "KB"]

FERJE_FART_KMH = 20       # ca. 11 knop
FERJE_VENTETID_MIN = 15   # gjennomsnittlig ventetid ved kai (halve avgangsintervallet)

BOLIG_TYPER = (111, 159)  # helårsboliger

# Sykehus i FKB-Bygning (SSB bygningstype): 711 lokalsykehus, 712 sentralsykehus,
# 713 regions-/universitetssykehus, 714 spesialsykehus, 719 annet sykehus.
SYKEHUS_TYPER = (711, 712, 713, 714, 719)
SYKEHUS_KLYNGE_M = 300    # bygninger nærmere enn dette regnes som samme sykehusområde

# Enkeltbygg som skal regnes som sykehus selv om typen ikke er 71x.
# Bygningsnummer fra results/helsebygg.gpkg – SJEKK i QGIS/Norgeskart at det er riktig bygg.
SYKEHUS_EKSTRA_BYGG = {}      # Klinikk Alta tatt bort: ingen akuttmottak (Alta dekkes av legevakt-kjøringen)

# Bygg med type 71x som IKKE skal regnes som sykehus (militære o.l. – ikke åpne for befolkningen).
SYKEHUS_EKSKLUDER_BYGG = {
    11504493:  "Bardu – militært",
    11524567:  "Målselv – militært",
    300780949: "Målselv – militært",
    300858071: "Narvik - ingen akuttmottak",}


MED_REHAB = False         # True: rehabiliteringsinstitusjoner (723) regnes også som mål

MIN_KOMPONENT = 20        # mindre løsrevne vegbiter enn dette (noder) fjernes
MIN_KANT_M = 1.0          # nærmere enn dette fra en lenkeende kobles bolig til enden

STANDARD_FART = {"E": 80, "R": 80, "F": 80, "K": 50, "P": 30, "S": 30}


# =========================================================================
# HJELPEFUNKSJONER
# =========================================================================
def finn_filer(mappe, pakrevd=True):
    filer = sorted(p for p in mappe.glob("*") if p.suffix.lower() in {".gml", ".gpkg", ".geojson"})
    if not filer and pakrevd:
        sys.exit(f"Fant ingen datafiler i {mappe}")
    return filer


def lagnavn(fil):
    return [rad[0] for rad in pyogrio.list_layers(fil)]


def les(fil, lag):
    gdf = gpd.read_file(fil, layer=lag)
    gdf = gdf[gdf.geometry.notna()].explode(index_parts=False)
    gdf["geometry"] = shapely.force_2d(gdf.geometry.values)
    gdf = gdf.set_crs(CRS, allow_override=True) if gdf.crs is None else gdf.to_crs(CRS)
    gdf["kildefil"] = fil.name
    return gdf


def les_alle(filer, lag):
    """Les samme lag fra alle filer, slå sammen og fjern duplikater langs filgrenser."""
    deler = [les(f, lag) for f in filer if lag in lagnavn(f)]
    if not deler:
        return None
    gdf = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    wkb = gdf.geometry.to_wkb()
    return gdf[~wkb.duplicated()].reset_index(drop=True)


def legg_til_attributt(roads, lag, kolonne, nytt_navn, maks_avstand=5):
    """Hent en egenskap fra et annet NVDB-lag til hver veglenke via midtpunktet."""
    if lag is None or kolonne not in lag:
        roads[nytt_navn] = None
        print(f"  {nytt_navn:12s} – laget mangler, hopper over")
        return roads
    mid = roads[["geometry"]].copy()
    mid["geometry"] = roads.geometry.interpolate(0.5, normalized=True)
    j = gpd.sjoin_nearest(mid, lag[[kolonne, "geometry"]], how="left", max_distance=maks_avstand)
    j = j[~j.index.duplicated()]
    roads[nytt_navn] = j[kolonne]
    print(f"  {nytt_navn:12s} {roads[nytt_navn].notna().mean() * 100:5.1f} % av lenkene fikk verdi")
    return roads


def les_kommunegrenser():
    """Les flate-lagene med kommunenummer fra alle filer i kommunemappa."""
    if not KOMMUNE_MAPPE.exists():
        return None
    deler = []
    for f in finn_filer(KOMMUNE_MAPPE, pakrevd=False):
        for lag, gtype in pyogrio.list_layers(f):
            gtype = str(gtype).lower()
            if "polygon" not in gtype and "surface" not in gtype:
                continue                      # hopper over grenselinjer o.l.
            felt = list(pyogrio.read_info(f, layer=lag)["fields"])
            nrkol = next((c for c in felt if c.lower() in ("kommunenummer", "kommunenr")), None)
            if not nrkol:
                continue
            g = gpd.read_file(f, layer=lag)[[nrkol, "geometry"]].rename(columns={nrkol: "kommunenummer"})
            g = g.set_crs(CRS, allow_override=True) if g.crs is None else g.to_crs(CRS)
            deler.append(g)
    if not deler:
        print(f"  ADVARSEL: fant ingen kommuneflater med kommunenummer i {KOMMUNE_MAPPE}")
        return None
    k = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
    k["kommunenummer"] = k["kommunenummer"].astype("string").str.zfill(4)
    print(f"  Kommunegrenser: {k['kommunenummer'].nunique()} kommuner fra {len(deler)} fil(er)")
    return k


def sett_kommune(bygg):
    """Kommunenummer per bygning: kommunegrenser > kolonne i FKB > tall i filnavnet."""
    k = les_kommunegrenser()
    if k is not None:
        j = gpd.sjoin(bygg[["geometry"]], k[["kommunenummer", "geometry"]],
                      predicate="within", how="left")
        j = j[~j.index.duplicated()]
        utenfor = j["kommunenummer"].isna().sum()
        if utenfor:
            print(f"  {utenfor} bygninger ligger utenfor alle kommuneflatene")
        return j["kommunenummer"]
    for c in bygg.columns:
        if c.lower() == "kommunenummer":
            print("  Kommune fra kolonnen i FKB")
            return bygg[c].astype("string").str.zfill(4)
    print("  Kommune fra filnavnet (fant ikke kommunegrenser eller kolonne)")
    return bygg["kildefil"].str.extract(r"(\d{4})")[0].astype("string")


# =========================================================================
# 1. VEGNETT
# =========================================================================
t0 = time.time()
nvdb_filer = finn_filer(NVDB_MAPPE)
print(f"=== 1. Vegnett ({len(nvdb_filer)} NVDB-filer) ===")
roads = les_alle(nvdb_filer, "Veglenke")
if roads is None:
    sys.exit("Fant ikke laget 'Veglenke' i NVDB-filene")
print(f"  Veglenker inn: {len(roads)}")

tv = roads["typeVeg"]
er_bil = tv.isin(BILVEG_TYPER) & roads["detaljnivå"].isin(DETALJNIVA)
er_ferje = tv.isin(FERJE_TYPER)
roads = roads[er_bil | er_ferje].copy()
roads["er_ferje"] = roads["typeVeg"].isin(FERJE_TYPER)
print(f"  Etter filtrering: {len(roads)} lenker, av dem {roads['er_ferje'].sum()} ferjestrekninger")
if roads["er_ferje"].sum() == 0:
    print("  ADVARSEL: ingen bilferje-lenker – øyer uten bru blir uten forbindelse")

roads["lengde_m"] = roads.length

print("\n  Kobler på egenskaper:")
roads = legg_til_attributt(roads, les_alle(nvdb_filer, "Fartsgrense"), "fartsgrenseVerdi", "fart")
roads = legg_til_attributt(roads, les_alle(nvdb_filer, "FunksjonellVegklasse"), "vegklasse", "funk_klasse")

roads["fart"] = pd.to_numeric(roads["fart"], errors="coerce").astype(float)
mangler = roads["fart"].isna() & ~roads["er_ferje"]
roads.loc[mangler, "fart"] = roads.loc[mangler, "vegkategori"].map(STANDARD_FART).fillna(50)
roads.loc[roads["er_ferje"], "fart"] = FERJE_FART_KMH
print(f"  Fart satt fra vegkategori på {mangler.sum()} lenker uten fartsgrense")

roads = roads.drop(columns=["kildefil"]).reset_index(drop=True)

# --- Fjern små løsrevne vegbiter FØR boligene og sykehusene kobles på ------
roads["rid"] = np.arange(len(roads))
G0 = momepy.gdf_to_nx(roads, approach="primal", length="lengde_m")
komponenter = list(nx.connected_components(G0))
store = [c for c in komponenter if len(c) >= MIN_KOMPONENT]
behold_noder = set().union(*store)
behold_rid = {d["rid"] for u, v, d in G0.edges(data=True) if u in behold_noder}
roads = roads[roads["rid"].isin(behold_rid)].drop(columns="rid").reset_index(drop=True)
print(f"\n  Sammenhengende deler: {len(store)} (fjernet {len(komponenter) - len(store)} små biter)")
del G0


# =========================================================================
# 2. BOLIGER (FKB) OG SYKEHUS
# =========================================================================
fkb_filer = finn_filer(FKB_MAPPE)
print(f"\n=== 2. FKB-bygninger ({len(fkb_filer)} filer) og mål: {MAAL} ===")
deler = []
for f in fkb_filer:
    for lag in lagnavn(f):
        felt = list(pyogrio.read_info(f, layer=lag)["fields"])
        typekol = next((x for x in felt if x.lower() == "bygningstype"), None)
        if typekol:
            g = les(f, lag)
            g["bt"] = pd.to_numeric(g[typekol], errors="coerce")
            deler.append(g)
            break
if not deler:
    sys.exit("Fant ingen lag med kolonnen 'bygningstype' i FKB-filene")

bygg = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=CRS)
bygg["geometry"] = bygg.geometry.representative_point()
bygg = bygg[~bygg.geometry.to_wkb().duplicated()].reset_index(drop=True)
bygg["kommune"] = sett_kommune(bygg)
print(f"  Bygninger totalt: {len(bygg)}")

i_omradet = bygg["kommune"].fillna("").str.startswith(ANALYSE_FYLKER)
if not i_omradet.any():
    print("  ADVARSEL: fant ingen bygninger med riktig kommunenummer – analyserer alle")
    i_omradet[:] = True

boliger = bygg[bygg["bt"].between(*BOLIG_TYPER) & i_omradet].copy()
print(f"  Boliger i analyseområdet: {len(boliger)}")


def lag_sykehus(bygg):
    """Ett punkt per sykehusområde: sykehusbygninger som ligger nær hverandre slås sammen."""
    if "bygningsnummer" in bygg:
        nr = pd.to_numeric(bygg["bygningsnummer"], errors="coerce")
    else:
        print("  ADVARSEL: FKB mangler kolonnen 'bygningsnummer' – ekstra/ekskluderte bygg ignoreres")
        nr = pd.Series(np.nan, index=bygg.index)

    typer = list(SYKEHUS_TYPER) + ([723] if MED_REHAB else [])
    ekstra = nr.isin(list(SYKEHUS_EKSTRA_BYGG))
    ekskl = nr.isin(list(SYKEHUS_EKSKLUDER_BYGG))
    syk = bygg[(bygg["bt"].isin(typer) | ekstra) & ~ekskl].copy()

    # Vis hva som ble lagt til / tatt bort, så du kan kontrollere bygningsnumrene
    for tittel, liste, maske in [("Lagt til", SYKEHUS_EKSTRA_BYGG, ekstra),
                                 ("Tatt bort", SYKEHUS_EKSKLUDER_BYGG, ekskl)]:
        if not liste:
            continue
        funnet = bygg[maske]
        ll = funnet.to_crs(4326).geometry
        print(f"  {tittel}:")
        for i, rad in funnet.iterrows():
            bnr = int(nr[i])
            print(f"    {bnr:>10}  type {int(rad['bt'])}  {rad.get('bygningsstatus', '')}  "
                  f"({ll[i].x:.5f}, {ll[i].y:.5f})  {liste.get(bnr, '')}")
        mangler = set(liste) - set(nr[maske].astype(int))
        for bnr in sorted(mangler):
            print(f"    {bnr:>10}  FINNES IKKE i FKB – sjekk nummeret")
    if syk.empty:
        sys.exit("Fant ingen sykehusbygninger i FKB – sjekk SYKEHUS_TYPER")
    flater = shapely.union_all(syk.geometry.buffer(SYKEHUS_KLYNGE_M).values)
    klynger = gpd.GeoDataFrame(geometry=list(shapely.get_parts(flater)), crs=CRS)
    j = gpd.sjoin(syk[["geometry", "bt", "kommune"]], klynger, predicate="within", how="left")
    j["x"], j["y"] = j.geometry.x, j.geometry.y
    m = (j.groupby("index_right")
          .agg(n_bygg=("bt", "size"), bt=("bt", "min"), kommune=("kommune", "first"),
               x=("x", "mean"), y=("y", "mean"))
          .reset_index(drop=True))
    m = gpd.GeoDataFrame(m, geometry=gpd.points_from_xy(m["x"], m["y"]), crs=CRS)
    m["navn"] = "sykehus_" + m.index.astype(str)
    return m


def lag_legevakt_fra_csv(bygg):
    """Legevakter fra den håndlagde CSV-fila, med posisjon fra FKB-bygg (eller lat/lon)."""
    df = pd.read_csv(LEGEVAKT_CSV, sep=";", dtype=str, encoding="utf-8-sig").fillna("")
    df.columns = [c.strip().lower() for c in df.columns]
    if "navn" not in df:
        sys.exit(f"{LEGEVAKT_CSV.name} mangler kolonnen 'navn'. Kolonner i fila: {list(df.columns)}")
    for kol in ("dekker", "bygningsnummer", "lat", "lon"):
        if kol not in df:
            df[kol] = ""
    if "type" in df:
        df = df[df["type"].str.strip().str.lower() == "legevakt"]
    df = df.reset_index(drop=True)
    if df.empty:
        sys.exit(f"Ingen legevakter i {LEGEVAKT_CSV.name}")

    nr = pd.to_numeric(bygg["bygningsnummer"], errors="coerce") if "bygningsnummer" in bygg else None
    rader, feil = [], []
    for _, r in df.iterrows():
        pkt, bt, kommune, kilde = None, np.nan, None, ""
        if r["bygningsnummer"].strip():
            try:
                bnr = int(float(r["bygningsnummer"].replace(" ", "")))
            except ValueError:
                feil.append(f"{r['navn']}: bygningsnummer '{r['bygningsnummer']}' er ikke et tall")
                continue
            b = bygg[nr == bnr] if nr is not None else bygg.iloc[0:0]
            if b.empty:
                feil.append(f"{r['navn']}: bygningsnummer {bnr} FINNES IKKE i FKB")
                continue
            pkt, bt, kommune, kilde = b.geometry.iloc[0], b["bt"].iloc[0], b["kommune"].iloc[0], f"FKB {bnr}"
        elif r["lat"].strip() and r["lon"].strip():
            pkt = gpd.GeoSeries(gpd.points_from_xy([float(r["lon"].replace(",", "."))],
                                                   [float(r["lat"].replace(",", "."))]),
                                crs=4326).to_crs(CRS).iloc[0]
            kilde = "lat/lon"
        else:
            feil.append(f"{r['navn']}: hverken bygningsnummer eller lat/lon")
            continue
        rader.append({"navn": r["navn"].strip(), "dekker": r["dekker"].strip(), "bt": bt,
                      "kommune": kommune, "kilde": kilde, "n_bygg": 1, "geometry": pkt})
    if feil:
        print("  Disse målene ble hoppet over:")
        for f in feil:
            print("    " + f)
    if not rader:
        sys.exit("Ingen mål med gyldig posisjon – se meldingene over")
    m = gpd.GeoDataFrame(rader, crs=CRS)
    m["x"], m["y"] = m.geometry.x, m.geometry.y
    return m


if MAAL == "sykehus":
    mal = lag_sykehus(bygg)                # mål i HELE området, også nabokommuner
    print(f"  Sykehusområder: {len(mal)}  (fra {int(mal['n_bygg'].sum())} bygninger)")
    print(mal[["navn", "kommune", "bt", "n_bygg", "x", "y"]].round(0).to_string(index=False))
else:
    if not LEGEVAKT_CSV.exists():
        sys.exit(f"Fant ikke legevaktlisten {LEGEVAKT_CSV} – lag den med kolonnene navn;dekker;bygningsnummer;lat;lon")
    print(f"  Legevakter fra {LEGEVAKT_CSV.relative_to(ROOT)}")
    mal = lag_legevakt_fra_csv(bygg)
    print(f"  Legevakter: {len(mal)}")
    print(mal[["navn", "dekker", "kommune", "bt", "kilde", "x", "y"]].round({"x": 0, "y": 0}).to_string(index=False))


# =========================================================================
# 3. KOBLE BOLIGER OG SYKEHUS TIL NÆRMESTE PUNKT PÅ VEGEN
# =========================================================================
def splitt_og_koble(roads, punkter, min_kant_m=MIN_KANT_M):
    """
    Finn nærmeste punkt på nærmeste veglenke for hvert punkt, del lenken der og
    returner (nye veglenker, {punktindeks: nodekoordinat}, avstand til vegen).

    Ferjestrekninger brukes ikke som tilkoblingspunkt (de går over vann).
    Ligger fotpunktet nærmere enn min_kant_m fra en ende, brukes enden direkte,
    så det ikke lages bittesmå lenkebiter.
    """
    kandidater = roads[~roads["er_ferje"]]
    j = gpd.sjoin_nearest(punkter[["geometry"]], kandidater[["geometry"]],
                          how="left", distance_col="avstand_veg_m")
    j = j[~j.index.duplicated()]
    rid = j["index_right"].to_numpy()
    linjer = roads.geometry.values[rid]
    langs = shapely.line_locate_point(linjer, punkter.geometry.values)
    print(f"  Punkter uten gyldig fotpunkt: {int(np.isnan(langs).sum())}")

    df = pd.DataFrame({"rid": rid, "d": langs}, index=punkter.index)
    noder, nye, splittet = {}, [], []

    for r, grp in df.groupby("rid"):
        linje = roads.geometry.values[r]
        L = linje.length
        koord = list(linje.coords)
        start, slutt = tuple(koord[0]), tuple(koord[-1])

        for i in grp.index[grp["d"] <= min_kant_m]:
            noder[i] = start
        for i in grp.index[grp["d"] >= L - min_kant_m]:
            noder[i] = slutt
        indre = grp[(grp["d"] > min_kant_m) & (grp["d"] < L - min_kant_m)]
        if indre.empty:
            continue

        # Delingspunkter, slått sammen hvis de ligger nærmere enn min_kant_m
        kutt = []
        for x in np.sort(indre["d"].to_numpy()):
            if not kutt or x - kutt[-1] >= min_kant_m:
                kutt.append(x)
        kutt = np.array(kutt)
        kuttpkt = [tuple(linje.interpolate(x).coords[0]) for x in kutt]

        # Del linja – endene settes eksakt, så bitene deler node med hverandre
        grenser = [0.0, *kutt, L]
        ender = [start, *kuttpkt, slutt]
        for a in range(len(grenser) - 1):
            k = list(substring(linje, grenser[a], grenser[a + 1]).coords)
            if len(k) < 2:
                k = [ender[a], ender[a + 1]]
            k[0], k[-1] = ender[a], ender[a + 1]
            nye.append((r, LineString(k)))

        for i, x in zip(indre.index, indre["d"].to_numpy()):
            noder[i] = kuttpkt[int(np.argmin(np.abs(kutt - x)))]
        splittet.append(r)

    if nye:
        biter = roads.iloc[[r for r, _ in nye]].copy()
        biter["geometry"] = [g for _, g in nye]
        roads = gpd.GeoDataFrame(
            pd.concat([roads.drop(index=splittet), biter], ignore_index=True), crs=CRS)
    return roads, noder, j["avstand_veg_m"], len(splittet)


print(f"\n=== 3. Kobler boliger og {MAAL} til vegnettet ===")
t1 = time.time()
punkter = pd.concat([boliger[["geometry"]].assign(gruppe="bolig", ref=boliger.index),
                     mal[["geometry"]].assign(gruppe="mal", ref=mal.index)], ignore_index=True)
punkter = gpd.GeoDataFrame(punkter, crs=CRS)
roads, punktnode, avstand, n_delt = splitt_og_koble(roads, punkter)
punkter["node"] = punkter.index.map(punktnode)
punkter["avstand_veg_m"] = avstand

for navn, gdf in [("bolig", boliger), ("mal", mal)]:
    p = punkter[punkter["gruppe"] == navn].set_index("ref")
    gdf["node"] = p["node"]
    gdf["avstand_veg_m"] = p["avstand_veg_m"]
print(f"  Delte {n_delt} veglenker, nå {len(roads)} lenker  ({time.time() - t1:.0f} s)")
print(f"  Avstand bolig–veg: median {boliger['avstand_veg_m'].median():.0f} m, "
      f"{(boliger['avstand_veg_m'] > 500).sum()} boliger over 500 m")
print(f"  Avstand {MAAL}–veg (m): {mal['avstand_veg_m'].round(0).tolist()}")

# --- Reisetid per lenke (lengden er endret der lenkene er delt) ------------
roads["lengde_m"] = roads.length
roads["tid_min"] = roads["lengde_m"] / (roads["fart"] / 3.6) / 60
roads.loc[roads["er_ferje"], "tid_min"] += FERJE_VENTETID_MIN

# --- Endelig graf ----------------------------------------------------------
G = momepy.gdf_to_nx(roads, approach="primal", length="lengde_m")
mangler_node = [n for n in set(boliger["node"]) | set(mal["node"]) if n not in G]
print(f"  Graf: {G.number_of_nodes()} noder, {G.number_of_edges()} kanter"
      + (f"  (ADVARSEL: {len(mangler_node)} punkter fikk ingen node)" if mangler_node else ""))

# --- Sammenhengende deler: hvor ligger boligene og sykehusene? -------------
komp = {n: i for i, c in enumerate(nx.connected_components(G)) for n in c}
boliger["komp"] = boliger["node"].map(komp)
mal["komp"] = mal["node"].map(komp)
print("\n  Boliger per sammenhengende del:")
print(boliger.groupby("komp").size().to_string())
print("  Mål per sammenhengende del:")
print(mal.groupby("komp").size().to_string())

# =========================================================================
# 4. AVSTAND TIL NÆRMESTE SYKEHUS
# =========================================================================
kilder = set(mal["node"])
lengde = nx.multi_source_dijkstra_path_length(G, kilder, weight="lengde_m")
tid = nx.multi_source_dijkstra_path_length(G, kilder, weight="tid_min")
boliger["avstand_km"] = boliger["node"].map(lengde) / 1000
boliger["tid_min"] = boliger["node"].map(tid)

print(f"\n=== 4. Avstand til nærmeste {MAAL} ===")
print(f"  Median: {boliger['avstand_km'].median():.1f} km   "
      f"90-persentil: {boliger['avstand_km'].quantile(0.9):.1f} km   "
      f"Maks: {boliger['avstand_km'].max():.1f} km")
print(f"  Uten vegforbindelse til noe mål i dag: {boliger['avstand_km'].isna().sum()} boliger")

per_kommune = (boliger.groupby("kommune")["avstand_km"]
               .agg(boliger="size", median_km="median", maks_km="max").round(1))
print("\n  Per kommune:")
print(per_kommune.to_string())

# =========================================================================
# 5. LAGRE
# =========================================================================
for gdf in (boliger, mal):
    gdf["node_x"] = [n[0] for n in gdf["node"]]
    gdf["node_y"] = [n[1] for n in gdf["node"]]

RES.mkdir(exist_ok=True)
_, kanter = momepy.nx_to_gdf(G)
print(f"\n  Kolonner i vegnett-laget: {list(kanter.columns)}")
ut = RES / f"{PREFIKS}_analyse.gpkg"
kanter.to_file(ut, layer="vegnett", driver="GPKG")
boliger.drop(columns=["node", "kildefil"], errors="ignore").to_file(ut, layer="boliger", driver="GPKG")
mal.drop(columns=["node", "kildefil"], errors="ignore").to_file(ut, layer="mal", driver="GPKG")
print(f"\nLagret {ut.relative_to(ROOT)}  ({time.time() - t0:.0f} s)")