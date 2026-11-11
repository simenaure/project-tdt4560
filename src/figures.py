"""
Maps for the analysis paper: study area, road network, hazard zones and a
small detail of the network model with its nodes.

Run from the project folder (project-tdt4560):

    python src/figures.py

The figures are saved in the folder given by OUT_DIR, as PNG or PDF (FORMAT).

Everything is drawn in EUREF89 UTM zone 33 (EPSG:25833), so one map unit is
one meter. That is what makes the scale bar correct.
"""

from glob import glob
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from shapely.geometry import Point, box

# ---------------------------------------------------------------- CONFIG ----

CRS = "EPSG:25833"
OUT_DIR = Path("figures")
FORMAT = "png"   # "png" or "pdf"
DPI = 300        # resolution for PNG

# Paths are relative to the project folder. "*" means all matching files.
MUNICIPALITIES = "data/kommuner/*.gml"
ROADS = "web/public/data/nve/vegnett.geojson"
HOSPITALS = "web/public/data/nve/mal.geojson"
CLINICS = "web/public/data/nve/mal_legevakt.geojson"
HAZARD = {  # return period in years -> file
    100: "data/nve/Skred_Faresone100Aar.geojson",
    1000: "data/nve/Skred_Faresone1000Aar.geojson",
    5000: "data/nve/Skred_Faresone5000Aar.geojson",
}
# Homes shown in the network figure. Set to None to leave them out.
BUILDINGS = "results/troms_analyse.gpkg"

# Column with the name of each hospital. Set to None to skip labels.
NAME_COLUMN = None

# Background map (tiles from the internet) in the study area map. Needs the
# package contextily: pip install contextily. If it is missing or there is no
# connection, the map is drawn without a background.
BASEMAP = True

# The network detail: a small square showing edges and nodes.
# DETAIL_CENTER = None lets the script pick a simple area by itself: a square
# with about DETAIL_NODES nodes. To choose the place yourself, give the center
# as (latitude, longitude), the way Google Maps and norgeskart.no show it when
# you right-click a place, for example DETAIL_CENTER = (69.2296, 17.9811).
DETAIL_CENTER = None
DETAIL_SIZE = 1000   # width of the square in meters
DETAIL_NODES = 10    # how many nodes the automatic choice aims for

# One set of colors for all maps, so they can be compared.
COLORS = {
    "land": "#f2f2f2",
    "border": "#9a9a9a",
    "road": "#555555",
    "hospital": "#a45038",
    "clinic": "#1f4e79",
    "hazard": {100: "#b5541c", 1000: "#e08a3c", 5000: "#f3c88f"},
        "building": "#7a7a7a",
    "node": "#1f4e79",
}

# --------------------------------------------------------------- LOADING ----


def read_layer(path, kinds, bbox=None):
    """Read the first layer in a file whose geometries are of the wanted kind.

    GML and GeoPackage files can hold several layers (for example both the
    municipality polygons and their border lines). kinds is a tuple such as
    ("Polygon",) or ("Point", "Polygon").
    """
    layers = [name for name, _ in pyogrio.list_layers(path)]
    empty = None
    for layer in layers:
        gdf = gpd.read_file(path, layer=layer, bbox=bbox)
        if not isinstance(gdf, gpd.GeoDataFrame):  # a table without geometry
            continue
        gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
        if gdf.crs is None:
            raise ValueError(f"{path} ({layer}) has no coordinate system.")
        if len(gdf) == 0:  # nothing inside the area; keep looking
            empty = gdf if empty is None else empty
            continue
        if gdf.geom_type.str.replace("Multi", "").isin(kinds).all():
            print(f"  {path} [{layer}]: {len(gdf)} features")
            return gdf.to_crs(CRS)
    if empty is not None:
        print(f"  {path}: no features in the area")
        return empty.to_crs(CRS)
    raise ValueError(f"No layer with {kinds} geometries in {path}. "
                     f"Layers found: {layers}")


def load(pattern, kinds, bbox=None):
    """Read one file, or all files that match a pattern, as one layer."""
    paths = sorted(glob(pattern))
    if not paths:
        raise FileNotFoundError(f"No files match {pattern}. Run the script from "
                                "the project folder and check the path.")
    parts = [read_layer(p, kinds, bbox) for p in paths]
    gdf = pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0]
    return gpd.GeoDataFrame(gdf, geometry="geometry", crs=CRS)


def as_points(gdf):
    """Buildings drawn as polygons become one point each, so they get a marker."""
    gdf = gdf.copy()
    gdf["geometry"] = gdf.geometry.representative_point()
    return gdf


def nodes_from_edges(edges):
    """The end points of the road links, one point per unique location."""
    seen = set()
    for geom in edges.geometry.explode(index_parts=False):
        for x, y in (geom.coords[0][:2], geom.coords[-1][:2]):
            seen.add((round(x, 1), round(y, 1)))
    return gpd.GeoDataFrame(geometry=[Point(p) for p in seen], crs=edges.crs)


# --------------------------------------------------------------- HELPERS ----


def add_scale_bar(ax, length_km=None):
    """Scale bar just below the lower left corner of the map, outside it.

    Map units must be meters.
    """
    xmin, xmax = ax.get_xlim()
    ymin, ymax = ax.get_ylim()
    width = xmax - xmin
    height = ymax - ymin

    if length_km is None:  # choose a round length close to 1/5 of the map width
        target = width / 5 / 1000
        choices = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100]
        length_km = min(choices, key=lambda c: abs(c - target))

    length_m = length_km * 1000
    label = f"{length_km:g} km" if length_km >= 1 else f"{length_m:g} m"
    y0 = ymin - 0.035 * height
    ax.plot([xmin, xmin + length_m], [y0, y0], color="black", linewidth=2.5,
            solid_capstyle="butt", zorder=10, clip_on=False)
    ax.text(xmin + length_m + 0.015 * width, y0, label, ha="left", va="center",
            fontsize=8, clip_on=False)
    ax.set_xlim(xmin, xmax)  # the bar must not stretch the map
    ax.set_ylim(ymin, ymax)


def add_north_arrow(ax):
    """North arrow just outside the upper right corner of the map.

    In UTM zone 33, grid north differs a little from true north in Troms.
    That is acceptable for an overview map.
    """
    ax.annotate("N", xy=(1.05, 0.99), xytext=(1.05, 0.90),
                xycoords="axes fraction", ha="center", va="center", fontsize=10,
                arrowprops=dict(arrowstyle="-|>", color="black", linewidth=1.2),
                zorder=10, annotation_clip=False)


def finish(fig, ax, handles, filename, frame=False):
    """Scale bar, north arrow, legend and saving, the same for every map.

    All three are placed outside the map, in the corners, so they never
    cover it: scale bar below left, legend below right, north arrow top right.
    """
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    for spine in ax.spines.values():
        spine.set_visible(frame)
        spine.set_edgecolor("#888888")
        spine.set_linewidth(0.8)
    add_scale_bar(ax)
    add_north_arrow(ax)
    ax.legend(handles=handles, loc="upper right", bbox_to_anchor=(1.0, -0.015),
              frameon=False, fontsize=8, borderaxespad=0)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{filename}.{FORMAT}"
    fig.savefig(out, bbox_inches="tight", dpi=DPI)
    plt.close(fig)
    print(f"Saved {out}")


def add_basemap(ax):
    """Put a background map under the layers. Returns True if it worked."""
    if not BASEMAP:
        return False
    try:
        import contextily as cx
        cx.add_basemap(ax, crs=CRS, source=cx.providers.CartoDB.Positron,
                       attribution_size=5)
        return True
    except Exception as error:  # package missing or no internet
        print(f"  No background map ({type(error).__name__}: {error})")
        return False


def mark_detail(ax, zoom_box, extent):
    """Show where the network detail is without covering the network.

    A small dot marks the place. The label stands outside the network, on the
    nearest side, and a thin line connects the two. extent is the bounds of
    the road network: (xmin, ymin, xmax, ymax).
    """
    bxmin, bymin, bxmax, bymax = zoom_box
    x, y = (bxmin + bxmax) / 2, (bymin + bymax) / 2
    xmin, ymin, xmax, ymax = extent
    gap = 0.06 * (xmax - xmin)

    left = (x - xmin) < (xmax - x)  # which side of the network is nearest
    label_x = xmin - gap if left else xmax + gap
    ax.plot(x, y, marker="o", markersize=4, markerfacecolor="black",
            markeredgecolor="white", markeredgewidth=0.6, linestyle="none",
            zorder=8)
    ax.annotate("Network\ndetail", xy=(x, y), xytext=(label_x, y),
                ha="right" if left else "left", va="center", fontsize=8,
                arrowprops=dict(arrowstyle="-", color="black", linewidth=0.7,
                                shrinkA=2, shrinkB=2),
                zorder=8, annotation_clip=False)
    # Make room for the label inside the figure.
    room = 0.22 * (xmax - xmin)
    lo, hi = ax.get_xlim()
    ax.set_xlim(min(lo, xmin - room) if left else lo,
                hi if left else max(hi, xmax + room))


def point_handle(color, marker, label):
    return Line2D([], [], linestyle="none", marker=marker, markersize=7,
                  markerfacecolor=color, markeredgecolor="white", label=label)


def line_handle(color, label, linewidth=1.5):
    return Line2D([], [], color=color, linewidth=linewidth, label=label)


def detail_box(roads):
    """The square shown in the network detail: (xmin, ymin, xmax, ymax).

    With DETAIL_CENTER set, the square is centered there. Otherwise the road
    network is divided into squares, the nodes in each are counted, and the
    square with a node count closest to DETAIL_NODES is used.
    """
    half = DETAIL_SIZE / 2
    if DETAIL_CENTER is not None:
        lat, lon = DETAIL_CENTER
        center = gpd.GeoSeries([Point(lon, lat)], crs="EPSG:4326").to_crs(CRS)
        x, y = center.iloc[0].x, center.iloc[0].y
        return (x - half, y - half, x + half, y + half)

    nodes = nodes_from_edges(roads)
    xs = nodes.geometry.x.to_numpy()
    ys = nodes.geometry.y.to_numpy()
    col = np.floor(xs / DETAIL_SIZE).astype(int)
    row = np.floor(ys / DETAIL_SIZE).astype(int)
    cells, counts = np.unique(np.column_stack([col, row]), axis=0,
                              return_counts=True)
    best = np.argmin(np.abs(counts - DETAIL_NODES))
    xmin = cells[best][0] * DETAIL_SIZE
    ymin = cells[best][1] * DETAIL_SIZE
    box_ = (xmin, ymin, xmin + DETAIL_SIZE, ymin + DETAIL_SIZE)
    center = gpd.GeoSeries([Point(xmin + half, ymin + half)],
                           crs=CRS).to_crs("EPSG:4326").iloc[0]
    print(f"  Network detail chosen automatically: {counts[best]} nodes, "
          f"center at ({center.y:.4f}, {center.x:.4f}).")
    print("  To keep or move it, set DETAIL_CENTER to those numbers.")
    return box_


# ------------------------------------------------------------------ MAPS ----


def study_area_map(municipalities, hospitals, clinics,
                   filename="study_area"):
    """Overview without roads: municipalities, hospitals and emergency clinics."""
    fig, ax = plt.subplots(figsize=(7, 8))

    # Set the extent first, so the background map covers the right area.
    xmin, ymin, xmax, ymax = municipalities.total_bounds
    pad = 0.03 * max(xmax - xmin, ymax - ymin)
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")

    has_background = add_basemap(ax)
    if has_background:
        municipalities.plot(ax=ax, facecolor=(1, 1, 1, 0.25),
                            edgecolor="#555555", linewidth=0.6)
    else:
        municipalities.plot(ax=ax, facecolor=COLORS["land"],
                            edgecolor=COLORS["border"], linewidth=0.5)
    clinics.plot(ax=ax, color=COLORS["clinic"], marker="^", markersize=30,
                 edgecolor="white", linewidth=0.4, zorder=5)
    hospitals.plot(ax=ax, color=COLORS["hospital"], marker="s", markersize=45,
                   edgecolor="white", linewidth=0.4, zorder=6)

    if NAME_COLUMN and NAME_COLUMN in hospitals.columns:
        for _, row in hospitals.iterrows():
            point = row.geometry.representative_point()
            ax.annotate(row[NAME_COLUMN], (point.x, point.y), xytext=(5, 5),
                        textcoords="offset points", fontsize=8)

    handles = [
        point_handle(COLORS["hospital"], "s", "Hospital"),
        point_handle(COLORS["clinic"], "^", "Emergency clinic"),
        Patch(facecolor="none" if has_background else COLORS["land"],
              edgecolor="#555555" if has_background else COLORS["border"],
              label="Municipality"),
    ]
    finish(fig, ax, handles, filename)


def road_network_map(roads, zoom_box=None, filename="road_network"):
    """The whole road network as lines only: no background and no nodes."""
    fig, ax = plt.subplots(figsize=(7, 8))
    roads.plot(ax=ax, color=COLORS["road"], linewidth=0.4)
    if zoom_box is not None:
        mark_detail(ax, zoom_box, roads.total_bounds)

    handles = [line_handle(COLORS["road"], "Road network", linewidth=1)]
    finish(fig, ax, handles, filename)


def hazard_map(municipalities, hazard, roads=None, filename="hazard_zones"):
    """Hazard zones by return period on the municipalities. No roads are drawn.

    hazard is a dict: return period in years -> GeoDataFrame of zones.
    If roads are given, the number of links that intersect a zone is printed.
    """
    fig, ax = plt.subplots(figsize=(7, 8))
    municipalities.plot(ax=ax, facecolor=COLORS["land"],
                        edgecolor=COLORS["border"], linewidth=0.5)

    # The largest zones (5000 years) are drawn first, the 100-year zones on top.
    # The outline makes small zones visible on a map of the whole county.
    for years in sorted(hazard, reverse=True):
        zones = hazard[years]
        if len(zones) == 0:
            continue
        color = COLORS["hazard"][years]
        zones.plot(ax=ax, facecolor=color, edgecolor=color, linewidth=0.8)
        if roads is not None:
            hit = gpd.sjoin(roads, zones[["geometry"]], predicate="intersects")
            print(f"  {hit.index.nunique()} of {len(roads)} road links intersect "
                  f"a {years}-year zone")

    handles = [Patch(facecolor=COLORS["hazard"][years],
                     label=f"Hazard zone, {years} years")
               for years in sorted(hazard)]
    handles.append(Patch(facecolor=COLORS["land"], edgecolor=COLORS["border"],
                         label="Municipality"))
    finish(fig, ax, handles, filename)


def network_model_map(edges, nodes, buildings, hospitals, clinics, zoom_box,
                      filename="network_detail"):
    """Small detail of the graph: edges, nodes and the homes used as origins."""
    area = box(*zoom_box)
    edges = edges[edges.intersects(area)]
    nodes = nodes[nodes.intersects(area)]
    if buildings is not None:
        buildings = buildings[buildings.intersects(area)]
    hospitals = hospitals[hospitals.intersects(area)]
    clinics = clinics[clinics.intersects(area)]

    fig, ax = plt.subplots(figsize=(5, 5))

    if buildings is not None and len(buildings):
        if buildings.geom_type.isin(["Point", "MultiPoint"]).all():
            buildings.plot(ax=ax, color=COLORS["building"], markersize=5,
                           zorder=1)
        else:
            buildings.plot(ax=ax, facecolor=COLORS["building"], edgecolor="none")
    edges.plot(ax=ax, color=COLORS["road"], linewidth=1.4)
    nodes.plot(ax=ax, color="white", edgecolor=COLORS["node"], markersize=22,
               linewidth=1.1, zorder=5)
    if len(clinics):
        clinics.plot(ax=ax, color=COLORS["clinic"], marker="^", markersize=70,
                     edgecolor="white", zorder=6)
    if len(hospitals):
        hospitals.plot(ax=ax, color=COLORS["hospital"], marker="s", markersize=90,
                       edgecolor="white", zorder=7)

    xmin, ymin, xmax, ymax = zoom_box
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)

    handles = [
        line_handle(COLORS["road"], "Edge (road link)"),
        Line2D([], [], linestyle="none", marker="o", markersize=6,
               markerfacecolor="white", markeredgecolor=COLORS["node"],
               label="Node (junction or end point)"),
    ]
    if buildings is not None and len(buildings):
        handles.append(point_handle(COLORS["building"], "o",
                                    "Residential building"))
    if len(hospitals):
        handles.append(point_handle(COLORS["hospital"], "s", "Hospital"))
    if len(clinics):
        handles.append(point_handle(COLORS["clinic"], "^", "Emergency clinic"))

    finish(fig, ax, handles, filename, frame=True)
    print(f"  {len(edges)} edges and {len(nodes)} nodes in the detail")


# ------------------------------------------------------------------- RUN ----

if __name__ == "__main__":
    print("Reading data")
    municipalities = load(MUNICIPALITIES, ("Polygon",))
    roads = load(ROADS, ("LineString",))
    hospitals = as_points(load(HOSPITALS, ("Point", "Polygon")))
    clinics = as_points(load(CLINICS, ("Point", "Polygon")))

    study_area_map(municipalities, hospitals, clinics)

    zoom_box = detail_box(roads)
    road_network_map(roads, zoom_box=zoom_box)

    # Only the zones inside the study area are read (the files may cover Norway).
    hazard = {years: load(path, ("Polygon",), bbox=municipalities)
              for years, path in HAZARD.items()}
    hazard_map(municipalities, hazard, roads=roads)

    # Network detail: the road links in the small square and their end points.
    area = gpd.GeoDataFrame(geometry=[box(*zoom_box)], crs=CRS)
    edges = roads[roads.intersects(area.geometry.iloc[0])]
    nodes = nodes_from_edges(edges)
    buildings = None
    if BUILDINGS:
        try:
            buildings = load(BUILDINGS, ("Point", "Polygon"), bbox=area)
        except (ValueError, FileNotFoundError) as error:
            print(f"  Skipping buildings: {error}")
    network_model_map(edges, nodes, buildings, hospitals, clinics, zoom_box)