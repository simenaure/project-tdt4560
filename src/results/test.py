import geopandas as gpd
import matplotlib.pyplot as plt

fil = "results/troms_skred_1000.gpkg"
v = gpd.read_file(fil, layer="vegnett")
b = gpd.read_file(fil, layer="boliger")
m = gpd.read_file(fil, layer="mal")

fig, ax = plt.subplots(figsize=(8, 8))
v[~v["er_ferje"]].plot(ax=ax, color="#eeeeee", linewidth=0.3)
b.plot(ax=ax, column="tid_base", cmap="viridis", markersize=1.5, legend=True,
       legend_kwds={"label": "Travel time to the nearest hospital, no closures (min)", "shrink": 0.6})
m.plot(ax=ax, color="red", marker="*", markersize=120)
ax.set_axis_off()
fig.savefig("figures/baseline_map.png", dpi=300, bbox_inches="tight")
