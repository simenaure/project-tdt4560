import geopandas as gpd

for navn, fil in [("Hospital", "results/troms_skred_100.gpkg"),
                  ("Emergency care", "results/troms_legevakt_skred_100.gpkg")]:
    b = gpd.read_file(fil, layer="boliger")
    t = b["tid_base"].dropna()
    print(f"{navn} & {t.median():.1f} & {t.quantile(0.9):.1f} & {t.max():.1f} \\\\")


print("NEW TASK")


b = gpd.read_file("results/troms_skred_100.gpkg", layer="boliger")
print(b.sort_values("tid_base", ascending=False).head(10)[["kommune", "tid_base"]])

print("NEW TASK")

import geopandas as gpd
b = gpd.read_file("results/troms_skred_100.gpkg", layer="boliger")

k = b[b["kommune"].astype(str) == "5546"]
print(k["tid_base"].describe().round(1))
print((k["tid_base"] > 400).sum(), "homes over 400 min of", len(k))

lang = k.sort_values("tid_base", ascending=False).head(1).to_crs(4326)
print(lang.geometry.iloc[0].y, lang.geometry.iloc[0].x)     # latitude, longitude


import geopandas as gpd
b = gpd.read_file("results/troms_skred_100.gpkg", layer="boliger")

far = b[b["avstand_veg_m"] > 500]
print(len(far), "homes more than 500 m from the road")
print(far.groupby("kommune").size().sort_values(ascending=False).head(8))
print(far["avskaaret"].value_counts())

# the homes with no baseline at all
print(b["tid_base"].isna().sum(), "homes without baseline")
print(b[b["tid_base"].isna()].groupby("kommune").size().sort_values(ascending=False).head(5))