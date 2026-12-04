import geopandas as gpd


F = "results/troms_legevakt_skred_5000.gpkg"     # or _1000 / _5000, or troms_legevakt_skred_100.gpkg
N = 39
BUFFER_M = 1      # links that touch (within 2 × BUFFER_M metres) are merged into one stretch

v = gpd.read_file(F, layer="vegnett")
u = v[v["utsatt"]].copy()

# merge connected exposed links into stretches
buf = u.geometry.buffer(BUFFER_M)
samlet = buf.union_all() if hasattr(buf, "union_all") else buf.unary_union
deler = gpd.GeoDataFrame(
    geometry=list(samlet.geoms) if hasattr(samlet, "geoms") else [samlet], crs=u.crs)
deler["strekning"] = range(len(deler))
u = gpd.sjoin(u, deler, predicate="intersects", how="left").drop(columns="index_right")
u = u[~u.index.duplicated()]

# one row per stretch: the worst link gives the numbers, the location and the road
verst = (u.sort_values(["avskaaret", "rammet"], ascending=False)
           .drop_duplicates("strekning"))
sum_ = (u.groupby("strekning")
          .agg(lenker=("eid", "size"), km=("lengde_m", lambda x: x.sum() / 1000)))

s = verst.set_index("strekning").join(sum_)
mid = s.geometry.interpolate(0.5, normalized=True).to_crs(4326)
s["lat"], s["lon"] = mid.y.round(5), mid.x.round(5)
s["osm"] = [f"https://www.openstreetmap.org/?mlat={a}&mlon={b}#map=15/{a}/{b}"
            for a, b in zip(s["lat"], s["lon"])]

s = s.sort_values(["avskaaret", "rammet"], ascending=False)
kol = [c for c in ["adressenavn", "vegkategori", "vegnummer", "kommunenummer",
                   "avskaaret", "rammet", "lenker", "km", "lat", "lon", "osm"] if c in s]

print(f"Utsatte lenker: {len(u)}, sammenhengende strekninger: {len(s)}")
print(f"Strekninger med minst én avskåret bolig: {(s['avskaaret'] > 0).sum()}")
print(s[kol].head(N).round(2).to_string(index=False))
s[kol].head(N).to_csv("results/topp_strekninger_5000_legevakt.csv", index=False)