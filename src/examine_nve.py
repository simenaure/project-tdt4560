"""
Vis hva som ligger i NVE-filene i data/nve/: lag, geometritype, antall objekter,
kolonner, og verdiene i kolonner som skiller mellom gjentaksintervall/faretyper.
"""

from pathlib import Path

import pyogrio

ROOT = Path(__file__).resolve().parent.parent
NVE = ROOT / "data" / "nve"

# Kolonner som ofte forteller hvilken sone/periode/faretype et objekt hører til
NOKKELORD = ("sannsynlighet", "gjentak", "aar", "år", "periode", "skredtype",
             "flomsone", "faresone", "klasse", "objekttype", "type", "omr")

filer = sorted(p for p in NVE.glob("*") if p.suffix.lower() in {".gml", ".geojson", ".gpkg"})
print(f"{len(filer)} filer i {NVE}\n")

for f in filer:
    print(f"=== {f.name}  ({f.stat().st_size / 1e6:.1f} MB)")
    try:
        lagliste = pyogrio.list_layers(f)
    except Exception as e:
        print(f"   Kunne ikke lese: {e}\n")
        continue
    for lag, gtype in lagliste:
        info = pyogrio.read_info(f, layer=lag, force_feature_count=True)
        felt = list(info["fields"])
        print(f"   [{lag}]  {gtype}  {info['features']} objekter  {info['crs']}")
        print(f"      kolonner: {felt}")
        nokkel = [k for k in felt if any(o in k.lower() for o in NOKKELORD)]
        if nokkel and info["features"]:
            df = pyogrio.read_dataframe(f, layer=lag, columns=nokkel, read_geometry=False)
            for k in nokkel:
                verdier = df[k].dropna().unique()
                if 0 < len(verdier) <= 15:
                    print(f"      {k}: {sorted(map(str, verdier))}")
    print()