"""
Plott resultatene fra building.py: reisetid fra boliger til nærmeste mål.

Kjør:  python3 src/plott_reisetid.py
Krever: pip install matplotlib folium mapclassify
Lager:  results/reisetid_kart.png, results/reisetid_histogram.png,
        results/reisetid_kart.html (interaktivt kart, åpnes i nettleser)
"""

from pathlib import Path
import geopandas as gpd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
GPKG = ROOT / "results" / "senja_analyse.gpkg"
UT = ROOT / "results"

vegnett = gpd.read_file(GPKG, layer="vegnett")
boliger = gpd.read_file(GPKG, layer="boliger")
mal = gpd.read_file(GPKG, layer="mal")

# --- 1. Kart -----------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10, 10))
vegnett.plot(ax=ax, color="lightgray", linewidth=0.5, zorder=1)
boliger.sort_values("tid_min").plot(
    ax=ax, column="tid_min", cmap="viridis_r", markersize=3, legend=True,
    legend_kwds={"label": "Reisetid til nærmeste mål (min)", "shrink": 0.6},
    zorder=2)
mal.plot(ax=ax, color="red", marker="*", markersize=150,
         edgecolor="black", linewidth=0.5, zorder=3, label="Mål")
ax.legend(loc="lower left")
ax.set_title("Senja – reisetid fra boliger til nærmeste brann-/ambulansestasjon")
ax.set_aspect("equal")
ax.axis("off")
plt.tight_layout()
plt.savefig(UT / "reisetid_kart.png", dpi=200)
print("Lagret reisetid_kart.png")

# --- 2. Histogram ------------------------------------------------------------
fig, ax = plt.subplots(figsize=(8, 4))
boliger["tid_min"].plot.hist(ax=ax, bins=40, color="tab:blue", edgecolor="white")
for p, ls in [(0.5, "--"), (0.9, ":")]:
    v = boliger["tid_min"].quantile(p)
    ax.axvline(v, color="black", linestyle=ls, label=f"{int(p*100)}-persentil: {v:.1f} min")
ax.set_xlabel("Reisetid (min)")
ax.set_ylabel("Antall boliger")
ax.set_title("Fordeling av reisetid til nærmeste mål")
ax.legend()
plt.tight_layout()
plt.savefig(UT / "reisetid_histogram.png", dpi=200)
print("Lagret reisetid_histogram.png")

# --- 3. Interaktivt kart -----------------------------------------------------
m = vegnett.explore(color="gray", style_kwds={"weight": 1}, name="Vegnett")
boliger.explore(m=m, column="tid_min", cmap="viridis_r", marker_kwds={"radius": 3},
                tooltip=["bt", "tid_min", "avstand_veg_m"], name="Boliger")
mal.explore(m=m, color="red", marker_kwds={"radius": 8}, name="Mål")
m.save(UT / "reisetid_kart.html")
print("Lagret reisetid_kart.html – åpne den i nettleseren")

plt.show()