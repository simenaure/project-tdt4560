from pathlib import Path
import pandas as pd
import geopandas as gpd

R = Path("results")
UT = R / "tables"
UT.mkdir(exist_ok=True)

AAR = (100, 1000, 5000)
MAAL = {
    "Hospital":       dict(gpkg="troms_skred_{a}.gpkg",
                           kom="troms_kommuner_skred_{a}.csv",
                           oppsum="troms_scenario_oppsummering.csv"),
    "Emergency care": dict(gpkg="troms_legevakt_skred_{a}.gpkg",
                           kom="troms_legevakt_kommuner_skred_{a}.csv",
                           oppsum="troms_legevakt_scenario_oppsummering.csv"),
}
NAVN = {5501:"Tromsø",5503:"Harstad",5510:"Kvæfjord",5512:"Tjeldsund",5514:"Ibestad",
        5516:"Gratangen",5518:"Lavangen",5520:"Bardu",5522:"Salangen",5524:"Målselv",
        5526:"Sørreisa",5528:"Dyrøy",5530:"Senja",5532:"Balsfjord",5534:"Karlsøy",
        5536:"Lyngen",5538:"Storfjord",5540:"Kåfjord",5542:"Skjervøy",5544:"Nordreisa",
        5546:"Kvænangen"}
VEGPREFIKS = {"E": "E", "R": "Rv", "F": "Fv", "K": "Kv"}


def tusen(n):                      # 56305 -> 56\,305
    return f"{int(n):,}".replace(",", "\\,")

def skriv(navn, rader):
    (UT / navn).write_text("\n".join(rader) + "\n", encoding="utf-8")
    print(f"\n--- {navn} ---")
    print("\n".join(rader))


# 1. Baseline (same for all scenarios, so the 100-year file is enough)
rader = []
for maal, f in MAAL.items():
    b = gpd.read_file(R / f["gpkg"].format(a=100), layer="boliger")
    t = b["tid_base"].dropna()
    rader.append(f"{maal} & {tusen(len(t))} & {t.median():.1f} & "
                 f"{t.quantile(0.9):.1f} & {t.max():.1f} \\\\")
skriv("baseline_rader.tex", rader)


# 2. Summary table, scenario A
rader = []
for maal, f in MAAL.items():
    d = pd.read_csv(R / f["oppsum"])
    for _, r in d.iterrows():
        aar = int(r["scenario"].split("_")[1])
        n = r["boliger_med_forbindelse"]
        rader.append(f"{maal} & {aar} & "
             f"{100*r['boliger_lengre_tid']/n:.1f} & "
             f"{100*r['boliger_avskaaret']/n:.1f} \\\\")
    rader.append("\\addlinespace")
skriv("oppsummering_rader.tex", rader[:-1])


# 3. Municipalities: cut-off share per return period
for maal, f in MAAL.items():
    ut = None
    for aar in AAR:
        d = pd.read_csv(R / f["kom"].format(a=aar))
        d["kommune"] = d["kommune"].astype(float).astype(int)
        d[f"a{aar}"] = 100 * d["avskaaret"] / d["boliger"]
        d[f"l{aar}"] = 100 * d["lengre_tid"] / d["boliger"]
        keep = d[["kommune", "boliger", f"a{aar}", f"l{aar}"]]
        ut = keep if ut is None else ut.merge(keep.drop(columns="boliger"), on="kommune")
    ut["navn"] = ut["kommune"].map(NAVN)
    ut = ut.sort_values("boliger", ascending=False)
    rader = [f"{r['navn']} & {tusen(r['boliger'])} & {r['a100']:.1f} & "
             f"{r['a1000']:.1f} & {r['a5000']:.1f} \\\\" for _, r in ut.iterrows()]
    skriv(f"kommuner_{maal.split()[0].lower()}_rader.tex", rader)


# 4. Critical roads (scenario B): top roads per return period
def kritiske(fil, topp=10):
    v = gpd.read_file(fil, layer="vegnett")
    e = v[(v["utsatt"] == True) & (v["er_ferje"] != True)].copy()
    num = pd.to_numeric(e["vegnummer"], errors="coerce")
    e["veg"] = (e["vegkategori"].map(VEGPREFIKS).fillna("") + num.fillna(0).astype(int).astype(str))
    e.loc[num.isna(), "veg"] = e["adressenavn"].fillna("Unknown road")
    knr = pd.to_numeric(e["kommunenummer"], errors="coerce").astype("Int64")
    e["kommune"] = knr.map(NAVN)
    g = (e.groupby("veg")
           .agg(km=("lengde_m", lambda s: s.sum() / 1000),
                avskaaret=("avskaaret", "max"),
                rammet=("rammet", "max"),
                kommune=("kommune", lambda s: ", ".join(sorted(set(s.dropna()))))))
    return g.sort_values("avskaaret", ascending=False).head(topp)

for maal, f in MAAL.items():
    for aar in AAR:
        g = kritiske(R / f["gpkg"].format(a=aar))
        rader = [f"{veg} & {r['kommune']} & {r['km']:.1f} & "
                 f"{tusen(r['avskaaret'])} & {tusen(r['rammet'])} \\\\"
                 for veg, r in g.iterrows()]
        skriv(f"kritiske_{maal.split()[0].lower()}_{aar}_rader.tex", rader)