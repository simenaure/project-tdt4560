import geopandas as gpd
import matplotlib.pyplot as plt

v = gpd.read_file("results/troms_skred_1000.gpkg", layer="vegnett")
b = gpd.read_file("results/troms_skred_1000.gpkg", layer="boliger")

fig, ax = plt.subplots(figsize=(8, 8))
v[~v["er_ferje"]].plot(ax=ax, color="lightgrey", linewidth=0.3)
v[v["utsatt"]].plot(ax=ax, color="#2c7fb8", linewidth=1)
b[b["avskaaret"]].plot(ax=ax, color="#c0392b", markersize=2)
ax.set_axis_off()
fig.savefig("figures/cutoff_homes.png", dpi=300, bbox_inches="tight")