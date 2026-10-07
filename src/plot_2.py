"""
Kart og figurer fra stengningsscenariene (close_scenario.py / stengning_scenarier.py).

For hvert scenario lages et kart med to paneler:
  venstre: boliger – upåvirket, lengre reisetid, eller avskåret
  høyre:   skredutsatte veglenker farget etter hvor mange boliger de rammer
pluss et interaktivt HTML-kart og et stolpediagram som sammenligner scenariene.

Kjør:  python3 src/plott_scenarier.py
Krever: pip install matplotlib folium mapclassify contextily
Lager i results/:
  kart_<scenario>.png, kart_<scenario>.html, scenario_sammenligning.png
"""

from pathlib import Path
import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import contextily as ctx

# Bakgrunnskart (uten API-nøkkel). Kartverkets topografiske kart brukes både
# i PNG- og HTML-kartene. Hvis det blir blankt, bytt til Esri-linjene under.
TILES = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png"
ATTR = "© Kartverket"
# TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
# ATTR = "Tiles © Esri"
BAKGRUNN = TILES

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
NVE = ROOT / "data" 
CRS = 25833
TERSKEL_MIN = 0.5

SCENARIER = {
    "skred_100":  ("Skred_Faresone100Aar.geojson",  "1/100 år"),
    "skred_1000": ("Skred_Faresone1000Aar.geojson", "1/1000 år"),
    "skred_5000": ("Skred_Faresone5000Aar.geojson", "1/5000 år"),
}

GRA, ORANSJE, ROD = "#bdbdbd", "#f4a259", "#c0392b"


def som_bool(s):
    return s.fillna(0).astype(int).astype(bool)


for scenario, (farefil, tittel) in SCENARIER.items():
    gpkg = RES / f"senja_{scenario}.gpkg"
    if not gpkg.exists():
        print(f"Fant ikke {gpkg.name}, hopper over")
        continue

    vegnett = gpd.read_file(gpkg, layer="vegnett")
    boliger = gpd.read_file(gpkg, layer="boliger")
    mal = gpd.read_file(gpkg, layer="mal")
    fare = gpd.read_file(NVE / farefil).to_crs(CRS)

    vegnett["utsatt"] = som_bool(vegnett["utsatt"])
    boliger["avskaaret"] = som_bool(boliger["avskaaret"])
    lengre = (boliger["okning_min"] > TERSKEL_MIN) & ~boliger["avskaaret"]
    upav = ~lengre & ~boliger["avskaaret"]
    utsatt = vegnett[vegnett["utsatt"]].copy()

    xmin, ymin, xmax, ymax = vegnett.total_bounds
    fare = fare.cx[xmin:xmax, ymin:ymax]

    # ---------------------------------------------------------------------
    # PNG: to paneler
    # ---------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 9))

    # Venstre: boliger
    vegnett.plot(ax=ax1, color=GRA, linewidth=0.4, zorder=1)
    fare.plot(ax=ax1, color=ORANSJE, alpha=0.35, linewidth=0, zorder=2)
    boliger[upav].plot(ax=ax1, color="#9e9e9e", markersize=2, zorder=3)
    if lengre.any():
        boliger[lengre].plot(ax=ax1, column="okning_min", cmap="viridis_r",
                             markersize=8, zorder=4, legend=True,
                             legend_kwds={"label": "Økt reisetid (min)", "shrink": 0.5})
    boliger[boliger["avskaaret"]].plot(ax=ax1, color=ROD, markersize=8, marker="x", zorder=5)
    mal.plot(ax=ax1, color="black", marker="*", markersize=120, zorder=6)
    ax1.legend(handles=[
        Patch(color=ORANSJE, alpha=0.5, label=f"Skredfaresone {tittel}"),
        Line2D([], [], marker="o", ls="", color="#9e9e9e", label=f"Upåvirket ({upav.sum()})"),
        Line2D([], [], marker="o", ls="", color="#3b8f7a", label=f"Lengre reisetid ({lengre.sum()})"),
        Line2D([], [], marker="x", ls="", color=ROD, label=f"Avskåret ({boliger['avskaaret'].sum()})"),
        Line2D([], [], marker="*", ls="", color="black", markersize=12, label="Brann-/ambulansestasjon"),
    ], loc="lower left", fontsize=9)
    ax1.set_title("Boliger når alle utsatte veger er stengt")

    # Høyre: kritiske veglenker
    vegnett.plot(ax=ax2, color=GRA, linewidth=0.4, zorder=1)
    if "rammet" in utsatt and len(utsatt):
        utsatt.sort_values("rammet").plot(
            ax=ax2, column="rammet", cmap="YlOrRd", linewidth=3, zorder=2, legend=True,
            vmin=0, legend_kwds={"label": "Boliger rammet når lenken stenges alene",
                                 "shrink": 0.5})
    mal.plot(ax=ax2, color="black", marker="*", markersize=120, zorder=3)
    ax2.set_title("Skredutsatte veglenker – konsekvens av enkeltstengning")

    for ax in (ax1, ax2):
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_aspect("equal")
        try:
            ctx.add_basemap(ax, crs=vegnett.crs, source=BAKGRUNN,
                            attribution=ATTR, attribution_size=6)
        except Exception as e:
            print(f"  Fikk ikke hentet bakgrunnskart: {e}")
        ax.axis("off")

    fig.suptitle(f"Senja – vegstengning ved skred, faresone {tittel}", fontsize=15)
    plt.tight_layout()
    plt.savefig(RES / f"kart_{scenario}.png", dpi=200)
    plt.close(fig)
    print(f"Lagret kart_{scenario}.png")

    # ---------------------------------------------------------------------
    # HTML: interaktivt kart med lag som kan slås av og på
    # ---------------------------------------------------------------------
    boliger["status"] = "upåvirket"
    boliger.loc[lengre, "status"] = "lengre reisetid"
    boliger.loc[boliger["avskaaret"], "status"] = "avskåret"

    m = vegnett.explore(color="gray", style_kwds={"weight": 1}, name="Vegnett",
                        tiles=TILES, attr=ATTR)
    fare.explore(m=m, color=ORANSJE, style_kwds={"fillOpacity": 0.35, "weight": 0},
                 name=f"Faresone {tittel}")
    if len(utsatt):
        tips = [c for c in ["adressenavn", "vegnummer", "rammet", "avskaaret"] if c in utsatt]
        utsatt.explore(m=m, column="rammet", cmap="YlOrRd", style_kwds={"weight": 5},
                       tooltip=tips, name="Utsatte veglenker")
    boliger.explore(m=m, column="status", categorical=True,
                    cmap=["#c0392b", "#3b8f7a", "#9e9e9e"],
                    marker_kwds={"radius": 3},
                    tooltip=["status", "tid_base", "tid_stengt", "okning_min"],
                    name="Boliger")
    mal.explore(m=m, color="black", marker_kwds={"radius": 7}, name="Stasjoner")
    import folium
    folium.LayerControl().add_to(m)
    m.save(RES / f"kart_{scenario}.html")
    print(f"Lagret kart_{scenario}.html")

# -------------------------------------------------------------------------
# Stolpediagram: sammenligning av scenariene
# -------------------------------------------------------------------------
csv = RES / "scenario_oppsummering.csv"
if csv.exists():
    tab = pd.read_csv(csv)
    tab["navn"] = tab["scenario"].map({k: v[1] for k, v in SCENARIER.items()}).fillna(tab["scenario"])
    x = range(len(tab))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([i - 0.2 for i in x], tab["boliger_lengre_tid"], width=0.4,
           color="#3b8f7a", label="Lengre reisetid")
    ax.bar([i + 0.2 for i in x], tab["boliger_avskaaret"], width=0.4,
           color=ROD, label="Avskåret")
    for i, r in tab.iterrows():
        ax.text(i - 0.2, r["boliger_lengre_tid"], int(r["boliger_lengre_tid"]),
                ha="center", va="bottom", fontsize=9)
        ax.text(i + 0.2, r["boliger_avskaaret"], int(r["boliger_avskaaret"]),
                ha="center", va="bottom", fontsize=9)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{n}\n{km} km utsatt veg" for n, km in zip(tab["navn"], tab["utsatt_km"])])
    ax.set_ylabel("Antall boliger")
    ax.set_title("Boliger rammet når alle skredutsatte veger stenges")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(RES / "scenario_sammenligning.png", dpi=200)
    print("Lagret scenario_sammenligning.png")