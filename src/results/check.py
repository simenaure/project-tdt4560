import geopandas as gpd

v = gpd.read_file("results/troms_skred_1000.gpkg", layer="vegnett")

# Only exposed links, and not ferries
e = v[(v["utsatt"] == True) & (v["er_ferje"] != True)].copy()

# A readable road name: E6, F87 ... or the street name if the road has no number
e["veg"] = (e["vegkategori"].fillna("").astype(str)
            + e["vegnummer"].fillna(0).astype(int).astype(str))
e.loc[e["vegnummer"].isna(), "veg"] = e["adressenavn"].fillna("Unknown road")

# One row per road
veger = (e.groupby("veg")
           .agg(deler=("avskaaret", "size"),                    # number of exposed pieces
                km=("lengde_m", lambda s: s.sum() / 1000),     # exposed length
                maks_avskaaret=("avskaaret", "max"),            # worst single piece, homes cut off
                maks_rammet=("rammet", "max"),
                maks_okning_min=("sum_okning_min", "max"))
           .sort_values("maks_avskaaret", ascending=False))
print(veger.head(15).round(1))


NAVN = {5501:"Tromsø",5503:"Harstad",5510:"Kvæfjord",5512:"Tjeldsund",5514:"Ibestad",
        5516:"Gratangen",5518:"Lavangen",5520:"Bardu",5522:"Salangen",5524:"Målselv",
        5526:"Sørreisa",5528:"Dyrøy",5530:"Senja",5532:"Balsfjord",5534:"Karlsøy",
        5536:"Lyngen",5538:"Storfjord",5540:"Kåfjord",5542:"Skjervøy",5544:"Nordreisa",
        5546:"Kvænangen"}
e["kommune"] = e["kommunenummer"].astype(float).astype(int).map(NAVN)
kom = e.groupby("veg")["kommune"].agg(lambda s: ", ".join(sorted(set(s.dropna())))) 
veger["kommune"] = kom
print(veger.head(15)[["kommune", "km", "maks_avskaaret".replace("aa","aa"), "maks_rammet"]].round(1))


import geopandas as gpd

fil = "results/troms_skred_1000.gpkg"

# Scenario A: from the homes
b = gpd.read_file(fil, layer="boliger")
n = len(b[b["tid_base"].notna()])
a_avskaaret = b["avskaaret"].sum()
a_lengre = ((b["okning_min"] > 0.5) & (~b["avskaaret"])).sum()    # threshold TERSKEL_MIN = 0.5
print("A: homes", n, "cut off", a_avskaaret, "longer", a_lengre)

# Scenario B: from the links
v = gpd.read_file(fil, layer="vegnett")
e = v[v["utsatt"] == True]
print("B: exposed links", len(e), "worst single link cuts off", e["avskaaret"].max())