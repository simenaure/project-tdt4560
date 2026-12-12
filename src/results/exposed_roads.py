import sys
import fiona
import geopandas as gpd

fil = "results/troms_analyse.gpkg"
print("Lag i fila:", fiona.listlayers(fil))
lag = "vegnett"

v = gpd.read_file(fil, layer=lag)
v = v[~v["er_ferje"].astype(bool)]          # ferjer holdes utenfor, som i rapporten

nett_km = v.groupby("vegkategori")["lengde_m"].sum() / 1000
print("\nNettverk per vegkategori (km):")
print(nett_km.round(1))
print("Sum:", round(nett_km.sum(), 1), "km  (skal være ca. 14 444)")

# Eksponert km fra tabellen i rapporten
utsatt = {
    100:  {"E": 26.7, "F": 57.9,  "K": 19.6,  "P": 19.2,  "S": 1.5},
    1000: {"E": 58.9, "F": 148.4, "K": 62.0,  "P": 64.5,  "S": 3.1},
    5000: {"E": 76.2, "F": 221.6, "K": 103.5, "P": 119.7, "S": 5.7},
}
print("\nAndel av hver kategori som er eksponert (%):")
for aar, d in utsatt.items():
    andel = {k: round(100 * km / nett_km[k], 1) for k, km in d.items() if k in nett_km}
    print(aar, andel)