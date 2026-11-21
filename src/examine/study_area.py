from pathlib import Path
import geopandas as gpd
import pandas as pd
import pyogrio
import matplotlib.pyplot as plt

def les_kommuner(mappe):
    deler = []
    for f in sorted(Path(mappe).glob("*.gml")):
        for navn, _ in pyogrio.list_layers(f):
            g = gpd.read_file(f, layer=navn)
            kol = [c for c in g.columns if c.lower() == "kommunenummer"]
            if kol and "geometry" in g.columns:
                deler.append(g.rename(columns={kol[0]: "nr"})[["nr", "geometry"]])
    kom = gpd.GeoDataFrame(pd.concat(deler, ignore_index=True), crs=deler[0].crs)
    kom["nr"] = kom["nr"].astype(str)
    return kom.dissolve(by="nr", as_index=False)

kom = les_kommuner("data/kommuner")
print(kom["nr"].nunique(), "municipalities")        # 29

troms = kom[kom["nr"].str.startswith("55")]
naboer = kom[~kom["nr"].str.startswith("55")]

fig, ax = plt.subplots(figsize=(8, 7))
naboer.plot(ax=ax, color="#e6e6e6", edgecolor="white", linewidth=0.4)
troms.plot(ax=ax, color="#d9a79b", edgecolor="white", linewidth=0.4)
troms.dissolve().boundary.plot(ax=ax, color="black", linewidth=1)
ax.set_axis_off()
fig.savefig("figures/study_area.png", dpi=300, bbox_inches="tight")