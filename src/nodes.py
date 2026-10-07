"""
Bygg vegnettet for Senja, se på nodene og lagre noder + kanter som GeoPackage.

Kjør:  python vis_noder_senja.py senja.gml
"""

import sys
import geopandas as gpd
import momepy
import networkx as nx
import matplotlib.pyplot as plt
import shapely

path = sys.argv[1] if len(sys.argv) > 1 else "senja.gml"

# --- Bygg grafen ----------------------------
roads = gpd.read_file(path, layer="Veglenke")
roads = roads.explode(index_parts=False)
roads["geometry"] = shapely.force_2d(roads.geometry)
roads["lengde_m"] = roads.length

G = momepy.gdf_to_nx(roads, approach="primal", length="lengde_m")

# --- 1. Se på nodene direkte i Python ------------------------------------
print("Antall noder:", G.number_of_nodes())
print("\nFem første noder (ID = koordinat):")
for n in list(G.nodes)[:5]:
    print("  ", n, " grad:", G.degree(n))

# Eksempel: hvilke veier møtes i én node?
n = list(G.nodes)[0]
print(f"\nKanter rundt node {n}:")
for u, v, data in G.edges(n, data=True):
    print(f"   -> {v}  {data.get('adressenavn')}  {data['lengde_m']:.0f} m")

# --- 2. Gjør grafen om til kartlag ----------------------------------------
nodes, edges = momepy.nx_to_gdf(G)          # GeoDataFrames: punkter og linjer
nodes["grad"] = [G.degree((p.x, p.y)) for p in nodes.geometry]
nodes["type"] = nodes["grad"].map(
    lambda d: "blindvei" if d == 1 else ("vegdeling" if d == 2 else "kryss"))

print("\nNodetyper:")
print(nodes["type"].value_counts())

# --- 3. Lagre som én GeoPackage med to lag --------------------------------
nodes.to_file("senja_nettverk.gpkg", layer="noder", driver="GPKG")
edges.to_file("senja_nettverk.gpkg", layer="kanter", driver="GPKG")
print("\nLagret: senja_nettverk.gpkg (lag: 'noder' og 'kanter')")

# --- 4. Kart: veier i grått, noder farget etter type ----------------------
farger = {"blindvei": "red", "vegdeling": "lightgray", "kryss": "tab:blue"}
fig, ax = plt.subplots(figsize=(9, 9))
edges.plot(ax=ax, color="gray", linewidth=0.4)
for t, c in farger.items():
    nodes[nodes["type"] == t].plot(ax=ax, color=c, markersize=4, label=t)
ax.legend()
ax.set_title("Senja – noder etter type")
ax.set_aspect("equal")
ax.axis("off")
plt.tight_layout()
plt.savefig("senja_noder.png", dpi=200)
plt.show()