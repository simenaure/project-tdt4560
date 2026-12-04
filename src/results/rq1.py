import geopandas as gpd
import matplotlib.pyplot as plt

rader = []
for aar in (100, 1000, 5000):
    v = gpd.read_file(f"results/troms_skred_{aar}.gpkg", layer="vegnett")
    veg = v[v["er_ferje"] != True]
    total = veg["lengde_m"].sum() / 1000
    ut = veg[veg["utsatt"] == True]
    km = ut["lengde_m"].sum() / 1000
    k = ut.groupby("vegkategori")["lengde_m"].sum() / 1000
    g = lambda *c: sum(k.get(x, 0) for x in c)
    rader.append(f"{aar} & {km:.1f} & {100*km/total:.1f} & {g('E','R'):.1f} & "
                 f"{g('F'):.1f} & {g('K'):.1f} & {g('P','S'):.1f} \\\\")
print("\n".join(rader))


fare = gpd.read_file("results/troms_skred_1000.gpkg", layer="fare")
print(fare.columns.tolist())
print(fare.head())

#not used in report because plots are small
fig, axes = plt.subplots(1, 3, figsize=(13, 5))
for ax, aar in zip(axes, (100, 1000, 5000)):
    v = gpd.read_file(f"results/troms_skred_{aar}.gpkg", layer="vegnett")
    v = v[~v["er_ferje"]]
    v.plot(ax=ax, color="lightgrey", linewidth=0.3)
    v[v["utsatt"]].plot(ax=ax, color="#c0392b", linewidth=1.2)
    ax.set_title(f"{aar} years")
    ax.set_axis_off()
fig.savefig("figures/exposed_links.png", dpi=300, bbox_inches="tight")



for aar in (100, 1000, 5000):
    v = gpd.read_file(f"results/troms_skred_{aar}.gpkg", layer="vegnett")
    v = v[~v["er_ferje"]]

    fig, ax = plt.subplots(figsize=(8, 6))

    v.plot(ax=ax, color="lightgrey", linewidth=0.3)
    v[v["utsatt"]].plot(ax=ax, color="#c0392b", linewidth=1.2)

    
    ax.set_axis_off()

    fig.savefig(
        f"figures/exposed_links_{aar}.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)