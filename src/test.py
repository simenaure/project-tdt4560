"""
Sjekk om en GML-fil med vegnett kan brukes til nettverksanalyse i NetworkX.

Kjør:  python sjekk_nettverk_senja.py senja.gml
"""

import sys
import geopandas as gpd
import pyogrio
import momepy
import networkx as nx
import matplotlib.pyplot as plt
import shapely

path = sys.argv[1] if len(sys.argv) > 1 else "senja.gml"

# --- 1. Hvilke lag finnes i fila? ---------------------------------------
print("\n=== LAG I FILA ===")
layers = pyogrio.list_layers(path)
for name, geomtype in layers:
    print(f"  {name:40s} {geomtype}")

# --- 2. Les hvert lag og se hva det inneholder --------------------------
line_layers = []
for name, _ in layers:
    try:
        gdf = gpd.read_file(path, layer=name)
    except Exception as e:
        print(f"\n[{name}] kunne ikke leses: {e}")
        continue
    types = gdf.geom_type.value_counts().to_dict()
    print(f"\n=== LAG: {name} ===")
    print(f"  Antall objekter: {len(gdf)}")
    print(f"  Geometrityper:   {types}")
    print(f"  CRS:             {gdf.crs}")
    print(f"  Kolonner:        {list(gdf.columns)[:25]}")
    if any("Line" in t for t in types):
        line_layers.append((name, gdf))

if not line_layers:
    sys.exit("\nFant ingen linjelag – fila kan ikke brukes som vegnett slik den er.")

# Bruk linjelaget med flest objekter
name, roads = max(line_layers, key=lambda x: len(x[1]))
print(f"\n>>> Bruker laget '{name}' ({len(roads)} linjer) som vegnett")

# --- 3. Rydd geometrien --------------------------------------------------
roads = roads[roads.geometry.notna()].copy()
roads = roads[roads.geom_type.isin(["LineString", "MultiLineString"])]
roads = roads.explode(index_parts=False)              # MultiLine -> enkeltlinjer
roads["geometry"] = shapely.force_2d(roads.geometry)   # fjern høyde (Z)

if roads.crs is None:
    print("ADVARSEL: ingen CRS i fila – antar EUREF89 UTM33 (EPSG:25833)")
    roads = roads.set_crs(25833)
elif roads.crs.is_geographic:
    roads = roads.to_crs(25833)                        # grader -> meter

roads["lengde_m"] = roads.length
print(f"  Total veglengde: {roads['lengde_m'].sum() / 1000:.1f} km")

# --- 4. Bygg grafen -----------------------------------------------------
G = momepy.gdf_to_nx(roads, approach="primal", length="lengde_m")
U = nx.Graph(G)  # urettet, enkel graf for sjekkene under

comps = sorted(nx.connected_components(U), key=len, reverse=True)
largest = comps[0]
print("\n=== NETTVERK ===")
print(f"  Noder:                   {U.number_of_nodes()}")
print(f"  Kanter:                  {U.number_of_edges()}")
print(f"  Sammenhengende deler:    {len(comps)}")
print(f"  Største del:             {len(largest)} noder "
      f"({100 * len(largest) / U.number_of_nodes():.1f} % av alle)")
print(f"  Noder med grad 1 (blindveier/løse ender): "
      f"{sum(1 for _, d in U.degree() if d == 1)}")

# --- 5. Prøv en korteste vei i største del ------------------------------
nodes = list(largest)
a, b = nodes[0], nodes[len(nodes) // 2]
dist = nx.shortest_path_length(U, a, b, weight="lengde_m")
print(f"\n  Test: korteste vei mellom to noder = {dist / 1000:.2f} km  ✔")

# --- 6. Kart: største del i blått, resten i rødt ------------------------
fig, ax = plt.subplots(figsize=(9, 9))
in_largest = [(u in largest) for u, v in U.edges()]
for (u, v), ok in zip(U.edges(), in_largest):
    xs, ys = zip(u, v)
    ax.plot(xs, ys, color="tab:blue" if ok else "red", lw=0.6 if ok else 1.5)
ax.set_title(f"Senja – største sammenhengende nettverk (blått), "
             f"løsrevne biter (rødt)")
ax.set_aspect("equal")
ax.axis("off")
plt.tight_layout()
plt.savefig("senja_nettverk.png", dpi=200)
print("\n  Kart lagret som senja_nettverk.png")
plt.show()