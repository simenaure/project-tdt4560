from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

#  settings 
F = "results/troms_legevakt_skred_100.gpkg"   # or _1000 / _5000, troms_legevakt_skred_100.gpkg, ...
BUFFER_M = 1                          # links that touch (within 2 × BUFFER_M m) form one stretch
TOPP_TEKST = 10                       # rows in the table in the text
CAPTION = "Stretches where closing a single link affects homes (\\ldots{} stretches)."   

KOMMUNER = {"5501": "Tromsø", "5503": "Harstad", "5510": "Kvæfjord", "5512": "Tjeldsund",
            "5514": "Ibestad", "5516": "Gratangen", "5518": "Lavangen", "5520": "Bardu",
            "5522": "Salangen", "5524": "Målselv", "5526": "Sørreisa", "5528": "Dyrøy",
            "5530": "Senja", "5532": "Balsfjord", "5534": "Karlsøy", "5536": "Lyngen",
            "5538": "Storfjord", "5540": "Kåfjord", "5542": "Skjervøy", "5544": "Nordreisa",
            "5546": "Kvænangen"}
KAT = {"E": "E", "R": "Rv", "F": "Fv", "K": "Kv", "P": "Pv"}

UT = Path("results/tables")
UT.mkdir(parents=True, exist_ok=True)
NAVN = Path(F).stem                  

# read and merge into stretches 
v = gpd.read_file(F, layer="vegnett")
u = v[v["utsatt"]].copy()

buf = u.geometry.buffer(BUFFER_M)
samlet = buf.union_all() if hasattr(buf, "union_all") else buf.unary_union
deler = gpd.GeoDataFrame(
    geometry=list(samlet.geoms) if hasattr(samlet, "geoms") else [samlet], crs=u.crs)
deler["strekning"] = range(len(deler))
u = gpd.sjoin(u, deler, predicate="intersects", how="left").drop(columns="index_right")
u = u[~u.index.duplicated()]

# one row per stretch: the worst link gives the numbers, road and location
verst = u.sort_values(["avskaaret", "rammet"], ascending=False).drop_duplicates("strekning")
sum_ = u.groupby("strekning").agg(lenker=("eid", "size"), km=("lengde_m", lambda x: x.sum() / 1000))
s = verst.set_index("strekning").join(sum_)
s = s.sort_values(["avskaaret", "rammet"], ascending=False)

mid = s.geometry.interpolate(0.5, normalized=True).to_crs(4326)
s["lat"], s["lon"] = mid.y.round(5), mid.x.round(5)
s["osm"] = [f"https://www.openstreetmap.org/?mlat={a}&mlon={b}#map=15/{a}/{b}"
            for a, b in zip(s["lat"], s["lon"])]
s["kommune"] = s["kommunenummer"].astype(str).map(KOMMUNER).fillna(s["kommunenummer"].astype(str))


def vei(r):
    nr = r["vegnummer"]
    if nr != nr:                                    # NaN
        return ""
    k = KAT.get(r["vegkategori"], r["vegkategori"])
    return f"{k}{int(nr)}" if k == "E" else f"{k} {int(nr)}"


s["vei"] = s.apply(vei, axis=1)

print(f"Utsatte lenker: {len(u)}, sammenhengende strekninger: {len(s)}")
print(f"Strekninger med minst én avskåret bolig: {(s['avskaaret'] > 0).sum()}")
print(f"Strekninger med minst én rammet bolig:   {(s['rammet'] > 0).sum()}")
print(s.head(TOPP_TEKST)[["adressenavn", "vei", "kommune", "avskaaret", "rammet"]].to_string(index=False))

# CSV 
tekst = s.head(TOPP_TEKST)[["adressenavn", "vei", "kommune", "avskaaret", "rammet"]]
vedlegg = s[s["rammet"] > 0][["adressenavn", "vei", "kommune", "avskaaret", "rammet",
                              "km", "lat", "lon", "osm"]]
tekst.to_csv(UT / f"{NAVN}_topp{TOPP_TEKST}.csv", index=False)
vedlegg.to_csv(UT / f"{NAVN}_alle.csv", index=False)


#LaTeX
def esc(x):
    return str(x).replace("&", r"\&").replace("_", r"\_").replace("%", r"\%").replace("#", r"\#")


def vei_kort(r):                     
    nr = r["vegnummer"]
    if nr != nr:
        return ""
    return f"{KAT.get(r['vegkategori'], r['vegkategori'])}{int(nr)}"


def kart(lat, lon):
    url = f"https://www.openstreetmap.org/?mlat={lat}\\&mlon={lon}\\#map=15/{lat}/{lon}"
    return f"\\href{{{url}}}{{map}}"


# table in the text: Road & Municipality & Exposed (km) & Cut off & Affected
with open(UT / f"{NAVN}_topp{TOPP_TEKST}.tex", "w") as f:
    for _, r in s.head(TOPP_TEKST).iterrows():
        f.write(f"{esc(vei_kort(r))} & {esc(r['kommune'])} & {r['km']:.1f} & "
                f"{int(r['avskaaret'])} & {int(r['rammet'])} \\\\\n")

# appendix: Road & Municipality & Exposed (km) & Cut off & Affected & Lat. & Lon. & Map
with open(UT / f"{NAVN}_alle.tex", "w") as f:
    for _, r in s[s["rammet"] > 0].iterrows():
        f.write(f"{esc(vei_kort(r))} & {esc(r['kommune'])} & {r['km']:.1f} & "
                f"{int(r['avskaaret'])} & {int(r['rammet'])} & "
                f"{r['lat']:.4f} & {r['lon']:.4f} & {kart(r['lat'], r['lon'])} \\\\\n")

print(f"\nSkrev {NAVN}_topp{TOPP_TEKST}.tex og {NAVN}_alle.tex i {UT}/")

bins = [-1, 0, 10, 100, 1000, np.inf]
etiketter = ["None", "1–10", "11–100", "101–1,000", "More than\n1,000"]
antall = pd.cut(s["avskaaret"], bins=bins, labels=etiketter).value_counts().reindex(etiketter)

fig, ax = plt.subplots(figsize=(7, 5))
ax.bar(etiketter, antall.values, color="#c0392b")
for i, n in enumerate(antall.values):
    ax.text(i, n, f"{n}", ha="center", va="bottom")
ax.set_xlabel("Homes cut off if the worst link in the stretch alone is closed")
ax.set_ylabel("Number of exposed stretches")
ax.spines[["top", "right"]].set_visible(False)
fig.savefig("figures/single_link_classes_skred_100_legevakt.png", dpi=250, bbox_inches="tight")