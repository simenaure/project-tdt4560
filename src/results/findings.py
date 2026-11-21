import geopandas as gpd, pandas as pd


for aar in (100, 1000, 5000):
    fil = f"results/troms_skred_{aar}.gpkg"
    print("\n=====", aar, "years =====")
    v = gpd.read_file(fil, layer="vegnett")
    b = gpd.read_file(fil, layer="boliger")
    fare = gpd.read_file(fil, layer="fare")


    # 1. Exposed km by road category, and share of the network
    veg = v[v["er_ferje"] != True]
    total_km = veg["lengde_m"].sum() / 1000
    ut = veg[veg["utsatt"] == True]
    print("network km", round(total_km), "exposed km", round(ut["lengde_m"].sum() / 1000, 1),
        "share %", round(100 * ut["lengde_m"].sum() / 1000 / total_km, 1))
    print((ut.groupby("vegkategori")["lengde_m"].sum() / 1000).round(1))

    # 2. Homes inside the zones
    inni = gpd.sjoin(b, fare[["geometry"]], predicate="within")
    n_inni = inni.index.nunique()
    print("homes in zones", n_inni, "of", len(b))
    print("cut off and in zone", b.loc[inni.index.unique(), "avskaaret"].sum(), "of", b["avskaaret"].sum())

    # 3. Size of the increase for homes with a longer travel time
    lengre = b[(b["okning_min"] > 0.5) & (~b["avskaaret"])]
    klasser = pd.cut(lengre["okning_min"], [0.5, 15, 60, float("inf")], labels=["0.5-15", "15-60", ">60"])
    print(klasser.value_counts().sort_index())

    # 4. Concentration (scenario B)
    e = v[v["utsatt"] == True]
    print("exposed links", len(e), "with any effect", (e["rammet"] > 0).sum(),
        "cut off >100 homes", (e["avskaaret"] > 100).sum())