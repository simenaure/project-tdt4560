"""
Steg 3: Eksporter resultatene til nettsiden (web/public/data/nve/).

Leser results/<PREFIKS>_<scenario>.gpkg fra stengning.py (lag: vegnett, boliger,
mal, fare) for hvert mål (sykehus og legevakt) og skriver små GeoJSON-filer i lengde/bredde (EPSG:4326) som
Mapbox-kartet i web/ laster inn. Faresonene hentes fra gpkg-en, så kartet viser
nøyaktig de sonene analysen brukte.

For at nettsiden skal være rask med hele Troms:
  - bakgrunnsvegnettet tar bare med offentlige veger (E, R, F, K) og ferjer
  - geometrien forenkles og koordinatene rundes av til ~1 m

Filnavn på nettsiden (sykehus beholder de gamle navnene, legevakt får suffikset _legevakt):
  vegnett.geojson, fare_<scenario>.geojson        felles
  mal.geojson, boliger_<scenario>.geojson, veger_<scenario>.geojson           sykehus
  mal_legevakt.geojson, boliger_<scenario>_legevakt.geojson, veger_<scenario>_legevakt.geojson
oppsummering.json har "scenarier" (sykehus, som før) og "maal" med begge målene.

Kjør:  python3 src/eksporter_web.py
"""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import shapely

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
UT = ROOT / "web" / "public" / "data" / "nve"
OMRADE = "troms"
OMRADE_NAVN = "Troms"
TERSKEL_MIN = 0.5            # må stemme med TERSKEL_MIN i stengning.py

VEGNETT_KATEGORIER = ["E", "R", "F", "K"]   # private veger (P) og skogsbilveger (S) utelates på nettsiden

# mål: id -> (filprefiks fra stengning.py, filsuffiks på nettsiden, tittel)
MAAL = {
    "sykehus":  (OMRADE,               "",          "Sykehus"),
    "legevakt": (f"{OMRADE}_legevakt", "_legevakt", "Legevakt"),
}

# scenarionavn i stengning.py -> tittel på nettsiden
SCENARIER = {
    "skred_100":  "1/100 år",
    "skred_1000": "1/1000 år",
    "skred_5000": "1/5000 år",
}


def som_bool(s):
    return s.fillna(0).astype(int).astype(bool)


def lagre(gdf, navn, forenkle_m=0):
    """Forenkle (i meter), gjør om til WGS84, rund av til ~1 m og lagre som GeoJSON."""
    g = gdf.copy()
    if forenkle_m:
        g["geometry"] = g.simplify(forenkle_m)
    g = g.to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-5)
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    for kol in g.columns:
        if kol != "geometry" and pd.api.types.is_float_dtype(g[kol]):
            g[kol] = g[kol].round(1)
    fil = UT / f"{navn}.geojson"
    fil.write_text(g.to_json(na="null", drop_id=True), encoding="utf-8")
    print(f"  {fil.name:28s} {len(g):7d} objekter  {fil.stat().st_size / 1e6:6.2f} MB")


UT.mkdir(parents=True, exist_ok=True)
print(f"Skriver til {UT}\n")

vegnett_lagret = False
fare_lagret = set()
oppsummering = {"omrade": OMRADE_NAVN, "scenarier": [], "maks_rammet": 1, "bbox": None, "maal": {}}

for maal, (prefiks, sfx, maal_tittel) in MAAL.items():
    scenarier_ut = []
    mal_lagret = False
    for scenario, tittel in SCENARIER.items():
        gpkg = RES / f"{prefiks}_{scenario}.gpkg"
        if not gpkg.exists():
            print(f"[{maal}] Fant ikke {gpkg.name}, hopper over")
            continue
        lag = {rad[0] for rad in pyogrio.list_layers(gpkg)}
        if not {"vegnett", "boliger", "mal", "fare"} <= lag:
            print(f"[{maal}] {gpkg.name} mangler laget 'fare' (laget med en eldre versjon) – "
                  f"kjør stengning.py på nytt. Hopper over")
            continue
        print(f"=== {maal}: {scenario} ===")

        vegnett = gpd.read_file(gpkg, layer="vegnett")
        boliger = gpd.read_file(gpkg, layer="boliger")
        mal = gpd.read_file(gpkg, layer="mal")
        fare = gpd.read_file(gpkg, layer="fare")
        vegnett["er_ferje"] = som_bool(vegnett["er_ferje"]) if "er_ferje" in vegnett else False

        # --- Felles lag (likt for alle scenarier og mål), lagres én gang -------
        if not vegnett_lagret:
            bakgrunn = vegnett[vegnett["vegkategori"].isin(VEGNETT_KATEGORIER) | vegnett["er_ferje"]]
            lagre(bakgrunn[["vegkategori", "er_ferje", "geometry"]], "vegnett", forenkle_m=10)
            x0, y0, x1, y1 = boliger.to_crs(4326).total_bounds
            oppsummering["bbox"] = [[round(x0, 4), round(y0, 4)], [round(x1, 4), round(y1, 4)]]
            vegnett_lagret = True

        # --- Målpunkter (én gang per mål) ----------------------------------------
        if not mal_lagret:
            kol_mal = [c for c in ["navn", "dekker"] if c in mal]
            lagre(mal[kol_mal + ["geometry"]], f"mal{sfx}")
            mal_lagret = True

        # --- Utsatte veglenker ---------------------------------------------------
        vegnett["utsatt"] = som_bool(vegnett["utsatt"])
        utsatt = vegnett[vegnett["utsatt"]].copy()
        if "vegnummer" in utsatt:
            nr = pd.to_numeric(utsatt["vegnummer"], errors="coerce").astype("Int64")
            utsatt["vegnummer"] = nr.astype(str).where(nr.notna(), None)
        kol = [c for c in ["adressenavn", "vegnummer", "vegkategori", "kommunenummer",
                           "rammet", "avskaaret", "sum_okning_min"] if c in utsatt]
        lagre(utsatt[kol + ["geometry"]], f"veger_{scenario}{sfx}", forenkle_m=2)
        if "rammet" in utsatt and len(utsatt):
            oppsummering["maks_rammet"] = max(oppsummering["maks_rammet"], int(utsatt["rammet"].max()))

        # --- Boliger (bare de som har forbindelse i dag) ---------------------------
        boliger = boliger[boliger["tid_base"].notna()].copy()
        boliger["avskaaret"] = som_bool(boliger["avskaaret"])
        lengre = (boliger["okning_min"] > TERSKEL_MIN) & ~boliger["avskaaret"]
        boliger["status"] = "upåvirket"
        boliger.loc[lengre, "status"] = "lengre reisetid"
        boliger.loc[boliger["avskaaret"], "status"] = "avskåret"
        lagre(boliger[["status", "tid_base", "tid_stengt", "okning_min", "geometry"]],
              f"boliger_{scenario}{sfx}")

        # --- Faresoner: samme for begge mål, lagres én gang per scenario -----------
        if scenario not in fare_lagret:
            xmin, ymin, xmax, ymax = vegnett.total_bounds
            lagre(fare.cx[xmin:xmax, ymin:ymax][["geometry"]], f"fare_{scenario}", forenkle_m=5)
            fare_lagret.add(scenario)

        scenarier_ut.append({
            "id": scenario,
            "navn": tittel,
            "utsatte_lenker": int(len(utsatt)),
            "utsatt_km": round(float(utsatt.length.sum()) / 1000, 1),
            "boliger_totalt": int(len(boliger)),
            "boliger_lengre_tid": int(lengre.sum()),
            "boliger_avskaaret": int(boliger["avskaaret"].sum()),
            "median_okning_min": round(float(boliger.loc[lengre, "okning_min"].median()), 1)
                                 if lengre.any() else 0,
        })
        print()

    if scenarier_ut:
        oppsummering["maal"][maal] = {
            "navn": maal_tittel,
            "mal_fil": f"mal{sfx}.geojson",
            "boliger_fil": f"boliger_{{scenario}}{sfx}.geojson",
            "veger_fil": f"veger_{{scenario}}{sfx}.geojson",
            "scenarier": scenarier_ut,
        }

# Bakoverkompatibelt: toppnivå-"scenarier" er sykehus (som før), ellers første mål som finnes
standard = oppsummering["maal"].get("sykehus") or next(iter(oppsummering["maal"].values()), None)
if standard:
    oppsummering["scenarier"] = standard["scenarier"]

(UT / "oppsummering.json").write_text(
    json.dumps(oppsummering, ensure_ascii=False, indent=2), encoding="utf-8")
print("  oppsummering.json")
print("\nFerdig. Start nettsiden med:  cd web && npm run dev")