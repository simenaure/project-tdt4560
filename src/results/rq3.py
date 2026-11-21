import pandas as pd
import matplotlib.pyplot as plt

NAVN = {5501: "Tromsø", 5503: "Harstad", 5510: "Kvæfjord", 5512: "Tjeldsund",
        5514: "Ibestad", 5516: "Gratangen", 5518: "Lavangen", 5520: "Bardu",
        5522: "Salangen", 5524: "Målselv", 5526: "Sørreisa", 5528: "Dyrøy",
        5530: "Senja", 5532: "Balsfjord", 5534: "Karlsøy", 5536: "Lyngen",
        5538: "Storfjord", 5540: "Kåfjord", 5542: "Skjervøy", 5544: "Nordreisa",
        5546: "Kvænangen"}

andel = {}
for aar in (100, 1000, 5000):
    d = pd.read_csv(f"results/troms_kommuner_skred_{aar}.csv")
    d["kommune"] = d["kommune"].astype(int)
    d = d.set_index("kommune")
    andel[aar] = 100 * d["avskaaret"] / d["boliger"]
df = pd.DataFrame(andel).rename(index=NAVN).sort_values(1000)

fig, ax = plt.subplots(figsize=(7, 7))
y = list(range(len(df)))
ax.hlines(y, df.min(axis=1), df.max(axis=1), color="lightgrey", zorder=1)
for aar, m in zip((100, 1000, 5000), ("o", "s", "^")):
    ax.scatter(df[aar], y, marker=m, label=f"{aar} years", zorder=2)
ax.set_yticks(y)
ax.set_yticklabels(df.index)
ax.set_xlabel("Homes cut off from the nearest hospital (%)")
ax.legend(loc="lower right")
ax.grid(axis="x", alpha=0.3)
fig.savefig("figures/cutoff_municipalities.png", dpi=300, bbox_inches="tight")
print(df.round(1))