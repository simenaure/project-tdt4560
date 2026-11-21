import pandas as pd

R = "results/"
SC = ["skred_100", "skred_1000", "skred_5000"]
AAR = {"skred_100": 100, "skred_1000": 1000, "skred_5000": 5000}

def oppsummering(fil, navn):
    d = pd.read_csv(R + fil)
    d["lengre_pst"] = 100 * d["boliger_lengre_tid"] / d["boliger_med_forbindelse"]
    d["avskaaret_pst"] = 100 * d["boliger_avskaaret"] / d["boliger_med_forbindelse"]
    rader = []
    for _, r in d.iterrows():
        rader.append(f"{navn} & {AAR[r['scenario']]} & {r['utsatt_km']:.1f} & "
                     f"{r['lengre_pst']:.1f} & {r['avskaaret_pst']:.1f} \\\\")
    return rader

print("\n".join(oppsummering("troms_scenario_oppsummering.csv", "Hospital")))
print("\n".join(oppsummering("troms_legevakt_scenario_oppsummering.csv", "Emergency care")))

# Municipality table for one scenario and target
def kommunetabell(fil, min_boliger=500, topp=10):
    d = pd.read_csv(R + fil)
    d = d[d["boliger"] >= min_boliger].copy()
    d["lengre_pst"] = 100 * d["lengre_tid"] / d["boliger"]
    d["avskaaret_pst"] = 100 * d["avskaaret"] / d["boliger"]
    d = d.sort_values("avskaaret_pst", ascending=False).head(topp)
    for _, r in d.iterrows():
        print(f"{r['kommune']} & {int(r['boliger'])} & {r['lengre_pst']:.1f} & {r['avskaaret_pst']:.1f} \\\\")

kommunetabell("troms_kommuner_skred_1000.csv")


import pandas as pd

NAVN = {5501:"Tromsø",5503:"Harstad",5510:"Kvæfjord",5512:"Tjeldsund",5514:"Ibestad",
        5516:"Gratangen",5518:"Lavangen",5520:"Bardu",5522:"Salangen",5524:"Målselv",
        5526:"Sørreisa",5528:"Dyrøy",5530:"Senja",5532:"Balsfjord",5534:"Karlsøy",
        5536:"Lyngen",5538:"Storfjord",5540:"Kåfjord",5542:"Skjervøy",5544:"Nordreisa",
        5546:"Kvænangen"}

def tabell(prefix):
    ut = None
    for aar in (100, 1000, 5000):
        d = pd.read_csv(f"results/{prefix}_{aar}.csv")
        d["kommune"] = d["kommune"].astype(int)
        d[f"avskaaret_{aar}"] = 100 * d["avskaaret"] / d["boliger"]
        d = d[["kommune", "boliger", f"avskaaret_{aar}"]]
        ut = d if ut is None else ut.merge(d[["kommune", f"avskaaret_{aar}"]], on="kommune")
    ut["navn"] = ut["kommune"].map(NAVN)
    return ut.sort_values("boliger", ascending=False)

t = tabell("troms_kommuner_skred")
print(t.to_string(index=False))
for _, r in t.iterrows():
    print(f"{r['navn']} & {int(r['boliger'])} & {r['avskaaret_100']:.1f} & "
          f"{r['avskaaret_1000']:.1f} & {r['avskaaret_5000']:.1f} \\\\")
    


import geopandas as gpd, fiona


fil = "results/troms_skred_1000.gpkg"
print(fiona.listlayers(fil))
v = gpd.read_file(fil)          # add layer="..." if there are several layers
print(v.columns.tolist())
print(v.sort_values("avskaaret", ascending=False).head(10))



import pyogrio

file = "results/troms_skred_1000.gpkg"

# List available layers
print(pyogrio.list_layers(file))

# Inspect each layer
for layer, geometry_type in pyogrio.list_layers(file):
    gdf = gpd.read_file(file, layer=layer)

    print(f"\nLayer: {layer}")
    print("Rows:", len(gdf))
    print("Columns:", gdf.columns.tolist())
    print("Geometry:", geometry_type)
    print(gdf.head())