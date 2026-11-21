import geopandas as gpd, pandas as pd
from pathlib import Path

def navn(k):
    if k == 133: return "Slush flow"
    if 130 <= k <= 139 or k == 151: return "Snow avalanche"
    if 110 <= k <= 113: return "Rock slide"
    if k in (144, 145): return "Soil slide"
    if k == 142: return "Debris flow"
    if k == 140: return "Soil slide, unspecified"
    if k == 190: return "Not specified"
    if k == 200: return "Combined"
    return f"Other ({k})"

filer = [Path("data/nve/Skred_Faresone100Aar.geojson"),
         Path("data/nve/Skred_Faresone1000Aar.geojson"),
         Path("data/nve/Skred_Faresone5000Aar.geojson"),
         Path("data/nve/Skred_Faresone100Aar(nordland_og_finnmark).geojson"),
         Path("data/nve/Skred_Faresone1000Aar(nordland_og_finnmark).geojson"),
         Path("data/nve/Skred_Faresone5000Aar(nordland_og_finnmark).geojson")]

g = pd.concat([gpd.read_file(f) for f in filer], ignore_index=True) 
ut = []
for f in filer:
    g = gpd.read_file(f)
    g["type"] = g["skredtype"].map(navn)
    g["areal_km2"] = g.area / 1e6          # EPSG:25833 is in metres
    t = g.groupby("type").agg(antall=("type", "size"),
                              areal_km2=("areal_km2", "sum")).round(1)
    t.insert(0, "fil", f.stem)
    ut.append(t)
print(pd.concat(ut))


