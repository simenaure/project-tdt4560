
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle

F = "results/troms_skred_1000.gpkg"
MARGIN = 3000          # m of space around the zoom area
Path("figures").mkdir(exist_ok=True)

v = gpd.read_file(F, layer="vegnett")
u = v[v["utsatt"] & (v["avskaaret"] > 0)].sort_values("avskaaret")  # darkest drawn last

# zoom area: links with nearly as many cut-off homes as the worst link, within 25 km of it
mx = u["avskaaret"].max()
verst = u.loc[u["avskaaret"].idxmax(), "geometry"].centroid
naer = u[(u["avskaaret"] >= 0.8 * mx) & (u.geometry.distance(verst) < 25000)]
xmin, ymin, xmax, ymax = naer.total_bounds
xmin, ymin, xmax, ymax = xmin - MARGIN, ymin - MARGIN, xmax + MARGIN, ymax + MARGIN
print(f"Største enkeltstengning: {int(mx)} boliger. "
      f"Zoomområde: {(xmax-xmin)/1000:.1f} × {(ymax-ymin)/1000:.1f} km")

cmap = "OrRd"
norm = Normalize(vmin=1, vmax=mx)

fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 6.5))

# left: whole area
v.plot(ax=a1, color="#615b5b", linewidth=0.2)
u.plot(ax=a1, column="avskaaret", cmap=cmap, norm=norm, linewidth=1.5)
a1.add_patch(Rectangle((xmin, ymin), xmax - xmin, ymax - ymin,
                       fill=False, edgecolor="black", linewidth=1))
a1.set_title("Troms")

# right: zoom
v.cx[xmin:xmax, ymin:ymax].plot(ax=a2, color="#615b5b", linewidth=0.5)
u.cx[xmin:xmax, ymin:ymax].plot(ax=a2, column="avskaaret", cmap=cmap, norm=norm, linewidth=3)
a2.set_xlim(xmin, xmax)
a2.set_ylim(ymin, ymax)
a2.set_title("Kåfjord")

for a in (a1, a2):
    a.set_axis_off()
    a.set_aspect("equal")

sm = ScalarMappable(norm=norm, cmap=cmap)
cb = fig.colorbar(sm, ax=[a1, a2], shrink=0.6, pad=0.02)
cb.set_label("Homes cut off when the link is closed alone")

fig.savefig("figures/critical_links.png", dpi=250, bbox_inches="tight")
