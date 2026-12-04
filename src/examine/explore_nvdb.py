import geopandas as gpd, pyogrio, shapely
from pathlib import Path
import pandas as pd


ROOT = Path("/Users/simenaure/Desktop/project-tdt4560")
NVDB_MAPPE = ROOT / "data" / "nvdb"

BILVEG_TYPER = ["bilveg", "kanalveg", "rkj"]
FERJE_TYPER = ["bilferje"]
DETALJNIVA = ["VTKB", "KB"]

UGYLDIG_Z = -1000      # NVDB bruker -999999 der høyde mangler
MAKS_DZ = 2.0          # endepunkter med høydeforskjell over dette regnes som ulikt nivå (m)

filer = sorted(p for p in NVDB_MAPPE.glob("*") if p.is_file())
print(len(filer), "filer i", NVDB_MAPPE)

alle_per, ender = [], []

for f in filer:
    # --- 1. Lag og grunninfo ---
    try:
        lag = [r[0] for r in pyogrio.list_layers(f)]
    except Exception as e:
        print(f"\n{f.name}: kan ikke leses som kartdata ({type(e).__name__})")
        continue
    print(f"\n{f.name}: {len(lag)} lag\n   {lag}")
    if "Veglenke" not in lag:
        continue

    info = pyogrio.read_info(f, layer="Veglenke")
    g = gpd.read_file(f, layer="Veglenke")
    g = g[g.geometry.notna()].explode(index_parts=False)
    print(f"  Veglenke: {info['geometry_type']}, {info['features']} objekter, "
          f"andel med z: {g.geometry.has_z.mean():.2f}")

    # --- 2. Alle punkter med alle flagg, én gang ---
    er_modell = ((g["typeVeg"].isin(BILVEG_TYPER) & g["detaljnivå"].isin(DETALJNIVA))
                 | g["typeVeg"].isin(FERJE_TYPER))
    c, idx = shapely.get_coordinates(g.geometry.values, include_z=True, return_index=True)
    d = pd.DataFrame({"i": idx, "x": c[:, 0], "y": c[:, 1], "z": c[:, 2]})
    d["modell"] = er_modell.to_numpy()[idx]
    d["nan"] = d["z"].isna()
    d["null"] = d["z"] == 0
    d["ugyldig"] = d["z"] < UGYLDIG_Z

    # --- 3. Per lenke ---
    per = d.groupby("i").agg(modell=("modell", "first"), punkter=("z", "size"),
                             nan=("nan", "any"), alle_null=("null", "all"),
                             n_ugyldig=("ugyldig", "sum"),
                             noen_ugyldig=("ugyldig", "any"), alle_ugyldig=("ugyldig", "all"))
    alle_per.append(per)

    gz = d.loc[~d["nan"] & ~d["ugyldig"], "z"]
    zspenn = f"z {gz.min():.0f} til {gz.max():.0f} m" if len(gz) else "ingen gyldig z"
    print(f"  {len(per)} lenker | uten z: {int(per['nan'].sum())} | "
          f"z=0 overalt: {int(per['alle_null'].sum())} | "
          f"punkter uten høyde: {int(per['n_ugyldig'].sum())} | "
          f"lenker med noen: {int(per['noen_ugyldig'].sum())} | "
          f"helt uten: {int(per['alle_ugyldig'].sum())} | {zspenn}")

    # --- 4. Endepunkter for modellenker ---
    dm = d[d["modell"]]
    ender.append(pd.concat([dm.drop_duplicates("i", keep="first"),
                            dm.drop_duplicates("i", keep="last")]))


def rapport(p, tittel):
    n, pkt, ug = len(p), int(p["punkter"].sum()), int(p["n_ugyldig"].sum())
    print(f"\n{tittel}: {n} lenker, {pkt} punkter")
    print(f"  lenker med manglende z (NaN):          {int(p['nan'].sum())}")
    print(f"  lenker med z=0 overalt:                {int(p['alle_null'].sum())}")
    print(f"  punkter uten høyde:                    {ug} ({ug / pkt * 100:.2f} %)")
    print(f"  lenker med minst ett punkt uten høyde: {int(p['noen_ugyldig'].sum())} "
          f"({p['noen_ugyldig'].mean() * 100:.2f} %)")
    print(f"  lenker helt uten høyde:                {int(p['alle_ugyldig'].sum())} "
          f"({p['alle_ugyldig'].mean() * 100:.2f} %)")


per = pd.concat(alle_per, ignore_index=True)
rapport(per, "Alle lenker")
rapport(per[per["modell"]], "Lenker modellen bruker")

# --- 5. Høydeavvik i felles endepunkter ---
e = pd.concat(ender)
e = e[e["z"] > UGYLDIG_Z].round({"x": 1, "y": 1})
s = e.groupby(["x", "y"])["z"].agg(["min", "max", "size"])
feil = s[s["max"] - s["min"] > MAKS_DZ]
print(f"\nEndepunkter med gyldig høyde: {len(s)}")
print(f"  av dem med høydeforskjell > {MAKS_DZ} m mellom lenkene: {len(feil)}")
if len(feil):
    print("\nEksempler (x, y, laveste z, høyeste z, antall lenkeender):")
    print(feil.assign(dz=feil["max"] - feil["min"]).sort_values("dz", ascending=False).head(10).to_string())
      