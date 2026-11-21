import geopandas as gpd
import pandas as pd

v = gpd.read_file("results/troms_skred_1000.gpkg", layer="vegnett")
e = v[v["utsatt"] & ~v["er_ferje"]].copy()
e["lengre"] = e["rammet"] - e["avskaaret"]
e["snitt_min"] = e["sum_okning_min"] / e["lengre"].where(e["lengre"] > 0)

# 1. How a typical single closure affects homes
print("exposed pieces:", len(e))
print("affect at least one home:", (e["rammet"] > 0).sum())
print("cut off at least one home:", (e["avskaaret"] > 0).sum())
print("cut off more than 100 homes:", (e["avskaaret"] > 100).sum())
print(e[["rammet", "avskaaret", "lengre"]].describe().round(1))

# 2. The worst single link in each municipality, as a share of its homes
hjem = pd.read_csv("results/troms_kommuner_skred_1000.csv")
hjem["kommune"] = hjem["kommune"].astype(int)
verst = (e.sort_values("avskaaret", ascending=False)
           .groupby("kommunenummer").head(1)
           [["kommunenummer", "vegnummer", "avskaaret", "lengre", "snitt_min"]])
verst["kommunenummer"] = verst["kommunenummer"].astype(int)
verst = verst.merge(hjem[["kommune", "boliger"]],
                    left_on="kommunenummer", right_on="kommune")
verst["andel_avskaaret_%"] = (100 * verst["avskaaret"] / verst["boliger"]).round(1)
print(verst.sort_values("andel_avskaaret_%", ascending=False).round(1))


import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt

v = gpd.read_file("results/troms_skred_1000.gpkg", layer="vegnett")
e = v[v["utsatt"] & ~v["er_ferje"]]

klasser = pd.cut(e["avskaaret"], bins=[-1, 0, 10, 100, 1000, float("inf")],
                 labels=["0", "1–10", "11–100", "101–1,000", ">1,000"])
n = klasser.value_counts().sort_index()
print(n)

fig, ax = plt.subplots(figsize=(6, 4))
ax.bar(n.index.astype(str), n.values, color="#c0392b")
for i, val in enumerate(n.values):
    ax.text(i, val, str(val), ha="center", va="bottom")
ax.set_xlabel("Homes cut off if this piece alone is closed")
ax.set_ylabel("Number of exposed pieces")
ax.set_xticklabels(["None", "1–10", "11–100", "101–1,000", "More than \n 1,000"])
ax.spines[["top", "right"]].set_visible(False)
fig.savefig("figures/single_link_classes.png", dpi=300, bbox_inches="tight")

