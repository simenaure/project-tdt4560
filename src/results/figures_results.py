"""
Result figures for the report (the study area maps are in figures_study_area.py).

    python src/figures_results.py

Output (figures/)                                 Shows
------------------------------------------------  -------------------------------------------
cutoff_homes.png                                  Exposed links and cut-off homes, 1000 years
baseline_map.png                                  Travel time to nearest hospital, no closures
critical_links.png                                Homes cut off per link, Troms + zoom on the worst area
exposed_links_{100,1000,5000}.png                 Exposed links per return period
cutoff_municipalities.png                         % cut off per municipality, all return periods
single_link_classes_skred_{aar}[_legevakt].png    Stretches by homes cut off (classes)
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle

from common import (FIGURES, RESULTS, TARGETS, YEARS, municipality_names, read,
                    stretches)

RED = "#c0392b"


def save(fig, name, dpi=300):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / name, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {FIGURES / name}")


def cutoff_homes(year=1000):
    v = read("hospital", year, "vegnett")
    b = read("hospital", year, "boliger")
    fig, ax = plt.subplots(figsize=(8, 8))
    v[v["er_ferje"] != True].plot(ax=ax, color="lightgrey", linewidth=0.3)
    v[v["utsatt"] == True].plot(ax=ax, color="#2c7fb8", linewidth=1)
    b[b["avskaaret"] == True].plot(ax=ax, color=RED, markersize=2)
    ax.set_axis_off()
    save(fig, "cutoff_homes.png")


def baseline_map(year=1000):
    v = read("hospital", year, "vegnett")
    b = read("hospital", year, "boliger")
    m = read("hospital", year, "mal")
    fig, ax = plt.subplots(figsize=(8, 8))
    v[v["er_ferje"] != True].plot(ax=ax, color="#eeeeee", linewidth=0.3)
    b.plot(ax=ax, column="tid_base", cmap="viridis", markersize=1.5, legend=True,
           legend_kwds={"label": "Travel time to the nearest hospital, no closures (min)",
                        "shrink": 0.6})
    m.plot(ax=ax, color="red", marker="*", markersize=120)
    ax.set_axis_off()
    save(fig, "baseline_map.png")


def critical_links(year=1000, margin=3000):
    """Left: all of Troms. Right: zoom on the links that cut off nearly as many
    homes as the worst link (at least 80 %, within 25 km of it)."""
    v = read("hospital", year, "vegnett")
    u = v[(v["utsatt"] == True) & (v["avskaaret"] > 0)].sort_values("avskaaret")  # darkest on top

    mx = u["avskaaret"].max()
    worst = u.loc[u["avskaaret"].idxmax()]
    near = u[(u["avskaaret"] >= 0.8 * mx) & (u.geometry.distance(worst.geometry.centroid) < 25000)]
    xmin, ymin, xmax, ymax = near.total_bounds
    xmin, ymin, xmax, ymax = xmin - margin, ymin - margin, xmax + margin, ymax + margin
    place = municipality_names([worst["kommunenummer"]]).iloc[0]
    print(f"Largest single closure: {int(mx)} homes in {place}. "
          f"Zoom area: {(xmax - xmin) / 1000:.1f} x {(ymax - ymin) / 1000:.1f} km")

    cmap, norm = "OrRd", Normalize(vmin=1, vmax=mx)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 6.5))

    v.plot(ax=a1, color="#615b5b", linewidth=0.2)
    u.plot(ax=a1, column="avskaaret", cmap=cmap, norm=norm, linewidth=1.5)
    a1.add_patch(Rectangle((xmin, ymin), xmax - xmin, ymax - ymin,
                           fill=False, edgecolor="black", linewidth=1))
    a1.set_title("Troms")

    v.cx[xmin:xmax, ymin:ymax].plot(ax=a2, color="#615b5b", linewidth=0.5)
    u.cx[xmin:xmax, ymin:ymax].plot(ax=a2, column="avskaaret", cmap=cmap, norm=norm,
                                    linewidth=3)
    a2.set_xlim(xmin, xmax)
    a2.set_ylim(ymin, ymax)
    a2.set_title(place if isinstance(place, str) else "")

    for a in (a1, a2):
        a.set_axis_off()
        a.set_aspect("equal")
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=[a1, a2], shrink=0.6, pad=0.02)
    cb.set_label("Homes cut off when the link is closed alone")
    save(fig, "critical_links.png", dpi=250)


def exposed_links():
    """One map per return period."""
    for year in YEARS:
        v = read("hospital", year, "vegnett")
        v = v[v["er_ferje"] != True]
        fig, ax = plt.subplots(figsize=(8, 6))
        v.plot(ax=ax, color="grey", linewidth=0.3)
        v[v["utsatt"] == True].plot(ax=ax, color=RED, linewidth=1.2)
        ax.set_axis_off()
        save(fig, f"exposed_links_{year}.png")


def cutoff_municipalities():
    """Dot plot: % of homes cut off from the nearest hospital per municipality."""
    share = {}
    for year in YEARS:
        d = pd.read_csv(RESULTS / TARGETS["hospital"]["kom"].format(a=year))
        d["kommune"] = pd.to_numeric(d["kommune"]).astype(int)
        d = d.set_index("kommune")
        share[year] = 100 * d["avskaaret"] / d["boliger"]
    df = pd.DataFrame(share)
    df.index = municipality_names(df.index).fillna(pd.Series(df.index.astype(str))).values
    df = df.sort_values(1000)

    fig, ax = plt.subplots(figsize=(7, 7))
    y = list(range(len(df)))
    ax.hlines(y, df.min(axis=1), df.max(axis=1), color="lightgrey", zorder=1)
    for year, marker in zip(YEARS, ("o", "s", "^")):
        ax.scatter(df[year], y, marker=marker, label=f"{year} years", zorder=2)
    ax.set_yticks(y)
    ax.set_yticklabels(df.index)
    ax.set_xlabel("Homes cut off from the nearest hospital (%)")
    ax.legend(loc="lower right")
    ax.grid(axis="x", alpha=0.3)
    save(fig, "cutoff_municipalities.png")
    print(df.round(1))


def single_link_classes():
    """Bar chart: exposed stretches by how many homes the worst link cuts off."""
    bins = [-1, 0, 10, 100, 1000, np.inf]
    labels = ["None", "1–10", "11–100", "101–1,000", "More than\n1,000"]
    for key, t in TARGETS.items():
        for year in YEARS:
            _, s = stretches(read(key, year, "vegnett"))
            n = (pd.cut(s["avskaaret"], bins=bins, labels=labels)
                   .value_counts().reindex(labels).fillna(0).astype(int))
            fig, ax = plt.subplots(figsize=(7, 5))
            ax.bar(labels, n.values, color=RED)
            for i, k in enumerate(n.values):
                ax.text(i, k, f"{k}", ha="center", va="bottom")
            ax.set_xlabel("Homes cut off if the worst link in the stretch alone is closed")
            ax.set_ylabel("Number of exposed stretches")
            ax.spines[["top", "right"]].set_visible(False)
            save(fig, f"single_link_classes_skred_{year}{t['suffix']}.png", dpi=250)


if __name__ == "__main__":
    cutoff_homes()
    baseline_map()
    critical_links()
    exposed_links()
    cutoff_municipalities()
    single_link_classes()
