"""
Senja: bygg et kjørbart vegnett med fartsgrense og reisetid, koble FKB-bygninger
til nettverket og beregn reisetid fra hver bolig til nærmeste målbygning.

Kjør:  python bygg_nettverk_senja.py senja.gml fkb_bygning.gml
Krever: pip install geopandas pyogrio momepy networkx pandas
Resultat: senja_analyse.gpkg  (lag: vegnett, boliger, mal)
"""

import sys
import geopandas as gpd
import pandas as pd
import pyogrio
import momepy
import networkx as nx
import shapely

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VEG = ROOT / "data" / "senja.gml"
FKB = ROOT / "data" / "senja_fkb_bygg.gml"
CRS = 25833  #EUREF89 / UTM zone 33N

# Målbygninger: matrikkelens bygningstyper. 711-719 = sykehus.
# Bytt f.eks. til range(731, 740) for legekontor/helsesenter, eller sett
# MAL_KOORDINAT = (x, y) i EPSG:25833 hvis målet ligger utenfor FKB-fila.
MAL_TYPER = [822]
MAL_KOORDINAT = None

# Fallback-fart når Fartsgrense mangler, etter vegkategori
STANDARD_FART = {"E": 80, "R": 80, "F": 80, "K": 50, "P": 30, "S": 30}


def les(path, layer):
    gdf = gpd.read_file(path, layer=layer)
    gdf = gdf[gdf.geometry.notna()].explode(index_parts=False)
    gdf["geometry"] = shapely.force_2d(gdf.geometry)
    return gdf.set_crs(CRS, allow_override=True) if gdf.crs is None else gdf.to_crs(CRS)


def legg_til_attributt(roads, path, layer, kolonne, nytt_navn, maks_avstand=5):
    """Hent en egenskap fra et annet NVDB-lag til hver veglenke via midtpunktet."""
    lag = les(path, layer)[[kolonne, "geometry"]]
    mid = roads[["geometry"]].copy()
    mid["geometry"] = roads.geometry.interpolate(0.5, normalized=True)
    j = gpd.sjoin_nearest(mid, lag, how="left", max_distance=maks_avstand)
    j = j[~j.index.duplicated()]
    roads[nytt_navn] = j[kolonne]
    dekket = roads[nytt_navn].notna().mean() * 100
    print(f"  {layer:22s} -> '{nytt_navn}'  ({dekket:.0f} % av veglenkene fikk verdi)")
    return roads


# =========================================================================
# 1. VEGNETT
# =========================================================================
print("=== 1. Vegnett ===")
roads = les(VEG, "Veglenke")
print(f"  Veglenker inn: {len(roads)}")
print("\n  typeVeg:\n", roads["typeVeg"].value_counts(dropna=False).to_string())
print("\n  detaljnivå:\n", roads["detaljnivå"].value_counts(dropna=False).to_string())

# Behold kjørbare veier, og bare ett detaljnivå (vegtrasé), så parallelle
# kjørebaner/kjørefelt ikke dobbeltteller samme veg.
bilveg_typer = ["bilveg", "kanalveg", "rkj"]
roads = roads[
    roads["typeVeg"].isin(bilveg_typer)
    & roads["detaljnivå"].isin(["VTKB", "KB"])
].copy()
print(f"\n  Veglenker etter filtrering: {len(roads)}")
if len(roads) == 0:
    sys.exit("Filteret fjernet alt – se verdiene over og juster filtrene.")

roads["lengde_m"] = roads.length

# --- Egenskaper fra andre lag ---------------------------------------------
print("\n  Kobler på egenskaper:")
roads = legg_til_attributt(roads, VEG, "Fartsgrense", "fartsgrenseVerdi", "fart")
roads = legg_til_attributt(roads, VEG, "FunksjonellVegklasse", "vegklasse", "funk_klasse")
roads = legg_til_attributt(roads, VEG, "VærutsattVeg", "navn", "vaerutsatt", maks_avstand=2)

roads["fart"] = pd.to_numeric(roads["fart"], errors="coerce")
mangler = roads["fart"].isna()
roads.loc[mangler, "fart"] = (roads.loc[mangler, "vegkategori"]
                              .map(STANDARD_FART).fillna(50))
print(f"  Fart satt fra vegkategori på {mangler.sum()} lenker uten fartsgrense")

roads["tid_min"] = roads["lengde_m"] / (roads["fart"] / 3.6) / 60

# --- Graf -----------------------------------------------------------------
G = momepy.gdf_to_nx(roads, approach="primal", length="lengde_m")
G = G.subgraph(max(nx.connected_components(G), key=len)).copy()
print(f"\n  Graf: {G.number_of_nodes()} noder, {G.number_of_edges()} kanter "
      f"(største sammenhengende del)")

node_ids = list(G.nodes)
noder = gpd.GeoDataFrame(geometry=[shapely.Point(n) for n in node_ids], crs=CRS)


def koble_til_nettverk(punkter):
    """Finn nærmeste node for hvert punkt."""
    j = gpd.sjoin_nearest(punkter, noder, how="left", distance_col="avstand_veg_m")
    j = j[~j.index.duplicated()]
    j["node"] = [node_ids[i] for i in j["index_right"]]
    return j.drop(columns="index_right")


# =========================================================================
# 2. FKB-BYGNINGER
# =========================================================================
print("\n=== 2. FKB-bygninger ===")
bygglag, typekol = None, None
for name, geomtype in pyogrio.list_layers(FKB):
    felt = list(pyogrio.read_info(FKB, layer=name)["fields"])
    print(f"  {name:30s} {geomtype}")
    treff = [f for f in felt if f.lower() == "bygningstype"]
    if treff and bygglag is None:
        bygglag, typekol = name, treff[0]

if bygglag is None:
    sys.exit("Fant ikke kolonnen 'bygningstype' i noe lag – sjekk lagene over.")

bygg = les(FKB, bygglag)
bygg["bt"] = pd.to_numeric(bygg[typekol], errors="coerce")
bygg["geometry"] = bygg.geometry.representative_point()   # ett punkt per bygning
print(f"\n  Bruker lag '{bygglag}': {len(bygg)} bygninger")

boliger = bygg[bygg["bt"].between(111, 159)].copy()
print(f"  Boliger (bygningstype 111–159): {len(boliger)}")

if MAL_KOORDINAT is not None:
    mal = gpd.GeoDataFrame(geometry=[shapely.Point(MAL_KOORDINAT)], crs=CRS)
else:
    mal = bygg[bygg["bt"].isin(MAL_TYPER)].copy()
print(f"  Målbygninger: {len(mal)}")
if len(mal) == 0:
    helse = bygg[bygg["bt"].between(700, 799)]["bt"].value_counts()
    print("  Helse/omsorgsbygg funnet (type: antall):\n", helse.to_string())
    sys.exit("Ingen målbygninger – endre MAL_TYPER eller sett MAL_KOORDINAT.")

boliger = koble_til_nettverk(boliger)
mal = koble_til_nettverk(mal)

# =========================================================================
# 3. REISETID: fra hver bolig til nærmeste mål
# =========================================================================
tider = nx.multi_source_dijkstra_path_length(G, set(mal["node"]), weight="tid_min")
boliger["tid_min"] = boliger["node"].map(tider)

print("\n=== 3. Reisetid til nærmeste mål ===")
print(f"  Median: {boliger['tid_min'].median():.1f} min")
print(f"  90-persentil: {boliger['tid_min'].quantile(0.9):.1f} min")
print(f"  Maks: {boliger['tid_min'].max():.1f} min")
print(f"  Uten forbindelse: {boliger['tid_min'].isna().sum()} boliger")
print(f"  Mer enn 500 m fra nærmeste node: "
      f"{(boliger['avstand_veg_m'] > 500).sum()} boliger")

# =========================================================================
# 4. LAGRE
# =========================================================================
_, kanter = momepy.nx_to_gdf(G)
ut = ROOT / "results" / "senja_analyse.gpkg"
ut.parent.mkdir(exist_ok=True)   # lager results-mappa hvis den mangler
kanter.to_file(ut, layer="vegnett", driver="GPKG")
boliger.drop(columns=["node"]).to_file(ut, layer="boliger", driver="GPKG")
mal.drop(columns=["node"]).to_file(ut, layer="mal", driver="GPKG")
print(f"\nLagret {ut} (lag: vegnett, boliger, mal)")