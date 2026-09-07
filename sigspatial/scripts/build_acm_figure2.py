#!/usr/bin/env python3
"""Build Figure 2 for the ACM report: reference map plus trade-off curves."""

from __future__ import annotations

import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GPKG_PATH = ROOT / "outputs" / "resilience-demo" / "analysis.gpkg"
PLAN_PATH = ROOT / "outputs" / "resilience-demo" / "response-plan.json"
OUTPUT = (
    ROOT
    / "submission"
    / "acm"
    / "figures"
    / "gridguard-results-map-tradeoffs.png"
)

SENSITIVITY = {
    "People": [7391.8, 5542.9, 4156.2],
    "Assets": [5934.3, 4523.9, 3435.1],
    "Access": [6449.5, 4845.8, 3636.4],
}
ROUTED_PEOPLE = {"People": 361, "Assets": 241, "Access": 272}
TOLERANCES = ["Cautious", "Balanced", "Rapid"]


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "pdfs" / "matplotlib"))

    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    from shapely.geometry import box

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.0,
            "axes.titlesize": 11.0,
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "legend.fontsize": 8.2,
        }
    )

    plan = load_json(PLAN_PATH)
    grid = gpd.read_file(GPKG_PATH, layer="vulnerability_grid")
    roads = gpd.read_file(GPKG_PATH, layer="street_network")
    land = gpd.read_file(GPKG_PATH, layer="land_surface_context")
    buildings = gpd.read_file(GPKG_PATH, layer="building_context")
    routes = gpd.read_file(GPKG_PATH, layer="exercise_routes")
    shelters = gpd.read_file(GPKG_PATH, layer="exercise_shelters")
    assets = gpd.read_file(GPKG_PATH, layer="critical_assets")

    if "route_id" in routes.columns:
        routes = routes.sort_values("route_id")

    frames = [grid, routes, shelters, assets]
    nonempty = [frame for frame in frames if not frame.empty]
    minx = min(frame.total_bounds[0] for frame in nonempty)
    miny = min(frame.total_bounds[1] for frame in nonempty)
    maxx = max(frame.total_bounds[2] for frame in nonempty)
    maxy = max(frame.total_bounds[3] for frame in nonempty)
    pad = 0.075 * max(maxx - minx, maxy - miny)
    bounds = (minx - pad, miny - pad, maxx + pad, maxy + pad)
    clip = box(*bounds)

    roads = roads[roads.intersects(clip)]
    land = land[land.intersects(clip)].copy()
    land["geometry"] = land.geometry.intersection(clip)
    buildings = buildings[buildings.intersects(clip)].copy()
    buildings["geometry"] = buildings.geometry.intersection(clip)
    water = land[
        land["surface_class"].astype(str).str.contains("water", case=False, na=False)
    ]

    risk_cmap = LinearSegmentedColormap.from_list(
        "gridguard-risk", ["#E6F1D5", "#F5D06F", "#E87D4A", "#A63D4D"]
    )
    risk_norm = Normalize(vmin=35, vmax=70)
    route_colors = ["#0072B2", "#D55E00", "#009E73", "#CC79A7"]

    fig = plt.figure(figsize=(11.4, 4.25), dpi=300, facecolor="white")
    layout = fig.add_gridspec(1, 2, width_ratios=[1.30, 1.0], wspace=0.24)
    map_ax = fig.add_subplot(layout[0, 0])
    trade_ax = fig.add_subplot(layout[0, 1])

    # Panel (a): the full spatial decision, including off-grid hubs.
    map_ax.set_facecolor("#F3F7F8")
    if not water.empty:
        water.plot(
            ax=map_ax,
            facecolor="#B9E0EE",
            edgecolor="#70B3CC",
            linewidth=0.5,
            zorder=1,
        )
    if not roads.empty:
        roads.plot(
            ax=map_ax,
            color="#91A5AD",
            linewidth=0.34,
            alpha=0.58,
            zorder=2,
        )
    if not buildings.empty:
        buildings.plot(
            ax=map_ax,
            facecolor="#6F7D82",
            edgecolor="none",
            alpha=0.15,
            zorder=3,
        )
    grid.plot(
        ax=map_ax,
        column="composite_score",
        cmap=risk_cmap,
        norm=risk_norm,
        edgecolor="white",
        linewidth=1.1,
        alpha=0.80,
        zorder=4,
    )

    for row in grid.itertuples():
        center = row.geometry.centroid
        map_ax.text(
            center.x,
            center.y,
            str(row.cell_id),
            ha="center",
            va="center",
            fontsize=7.3,
            weight="bold",
            color="#24353B",
            zorder=7,
        )

    for index, row in enumerate(routes.itertuples()):
        color = route_colors[index]
        coordinates = list(row.geometry.coords)
        xs, ys = zip(*coordinates)
        map_ax.plot(xs, ys, color="white", linewidth=5.0, zorder=8)
        map_ax.plot(xs, ys, color=color, linewidth=2.8, zorder=9)
        middle = row.geometry.interpolate(0.53, normalized=True)
        map_ax.text(
            middle.x,
            middle.y,
            str(index + 1),
            ha="center",
            va="center",
            fontsize=7.2,
            weight="bold",
            color="white",
            bbox={
                "boxstyle": "circle,pad=0.20",
                "facecolor": color,
                "edgecolor": "white",
                "linewidth": 0.9,
            },
            zorder=11,
        )
        arrow_start = row.geometry.interpolate(0.70, normalized=True)
        arrow_end = row.geometry.interpolate(0.78, normalized=True)
        map_ax.annotate(
            "",
            xy=(arrow_end.x, arrow_end.y),
            xytext=(arrow_start.x, arrow_start.y),
            arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.8},
            zorder=10,
        )

    assigned: dict[str, int] = {}
    for item in plan["routes"]:
        site_id = str(item["shelter_id"])
        assigned[site_id] = assigned.get(site_id, 0) + int(item["assigned_people"])

    shelters.plot(
        ax=map_ax,
        marker="^",
        color="#006D5B",
        edgecolor="white",
        linewidth=1.0,
        markersize=92,
        zorder=12,
    )
    for row in shelters.itertuples():
        label = str(row.name).replace(" assembly hub", "")
        east = label == "East"
        map_ax.annotate(
            f"{label} hub ({assigned.get(str(row.site_id), 0)})",
            xy=(row.geometry.x, row.geometry.y),
            xytext=((-6, 6) if east else (5, 6)),
            textcoords="offset points",
            fontsize=7.0,
            weight="bold",
            color="#075E59",
            ha=("right" if east else "left"),
            bbox={
                "boxstyle": "round,pad=0.18",
                "facecolor": "white",
                "edgecolor": "#7FAEA5",
                "linewidth": 0.6,
                "alpha": 0.96,
            },
            zorder=13,
            clip_on=True,
        )

    assets.plot(
        ax=map_ax,
        marker="*",
        color="#F0A202",
        edgecolor="#613C00",
        linewidth=0.7,
        markersize=110,
        zorder=12,
    )
    for row in assets.itertuples():
        if str(row.asset_id) == "A-SOMERSET":
            map_ax.annotate(
                "Somerset House",
                xy=(row.geometry.x, row.geometry.y),
                xytext=(-8, -16),
                textcoords="offset points",
                fontsize=7.0,
                weight="bold",
                color="#613C00",
                ha="right",
                bbox={
                    "boxstyle": "round,pad=0.18",
                    "facecolor": "#FFF7DF",
                    "edgecolor": "#D7A72D",
                    "linewidth": 0.6,
                },
                zorder=13,
                clip_on=True,
            )

    if not water.empty:
        river = max(water.geometry, key=lambda geometry: geometry.area)
        river_point = river.representative_point()
        map_ax.text(
            river_point.x,
            river_point.y,
            "River Thames",
            fontsize=7.4,
            color="#2B6E88",
            style="italic",
            ha="center",
            zorder=5,
            clip_on=True,
        )

    span_x = bounds[2] - bounds[0]
    span_y = bounds[3] - bounds[1]
    scale_x = bounds[0] + 0.035 * span_x
    scale_y = bounds[1] + 0.055 * span_y
    map_ax.plot([scale_x, scale_x + 250], [scale_y, scale_y], color="#263940", lw=2.2)
    map_ax.plot([scale_x, scale_x], [scale_y - 10, scale_y + 10], color="#263940", lw=1.2)
    map_ax.plot(
        [scale_x + 250, scale_x + 250],
        [scale_y - 10, scale_y + 10],
        color="#263940",
        lw=1.2,
    )
    map_ax.text(scale_x + 125, scale_y + 20, "250 m", fontsize=7.0, ha="center")

    north_x = bounds[2] - 0.045 * span_x
    north_y = bounds[3] - 0.075 * span_y
    map_ax.annotate(
        "N",
        xy=(north_x, north_y),
        xytext=(north_x, north_y - 105),
        ha="center",
        fontsize=7.2,
        weight="bold",
        arrowprops={"arrowstyle": "-|>", "color": "#263940", "lw": 1.4},
    )

    colorbar = fig.colorbar(
        plt.cm.ScalarMappable(norm=risk_norm, cmap=risk_cmap),
        ax=map_ax,
        orientation="vertical",
        fraction=0.027,
        pad=0.012,
    )
    colorbar.set_label("Composite screening score", fontsize=8.0)
    colorbar.ax.tick_params(labelsize=7.2, length=2.5)
    map_ax.set_xlim(bounds[0], bounds[2])
    map_ax.set_ylim(bounds[1], bounds[3])
    map_ax.set_aspect("equal", adjustable="box")
    map_ax.set_xticks([])
    map_ax.set_yticks([])
    map_ax.set_title("(a) Reference evacuation plan", loc="left", weight="bold", pad=7)
    for spine in map_ax.spines.values():
        spine.set_color("#AFC0C6")
        spine.set_linewidth(0.7)

    # Panel (b): the assumption trade-off made visible in the paper.
    series_style = {
        "People": ("#0072B2", "o", "-"),
        "Assets": ("#D55E00", "s", "--"),
        "Access": ("#009E73", "^", "-."),
    }
    x_values = list(range(len(TOLERANCES)))
    for objective, values in SENSITIVITY.items():
        color, marker, line_style = series_style[objective]
        trade_ax.plot(
            x_values,
            values,
            color=color,
            marker=marker,
            linestyle=line_style,
            linewidth=2.2,
            markersize=6.8,
            markeredgecolor="white",
            markeredgewidth=0.8,
            label=f"{objective} ({ROUTED_PEOPLE[objective]} routed)",
            zorder=3,
        )

    trade_ax.axvline(1, color="#83969D", linewidth=1.0, linestyle=":", zorder=1)
    trade_ax.set_title("(b) Cost tolerance trade-off", loc="left", weight="bold", pad=7)
    trade_ax.set_xticks(
        x_values,
        ["Cautious\nLevel 4", "Balanced\nLevel 3", "Rapid\nLevel 3"],
    )
    trade_ax.set_ylabel("Summed hazard-weighted route cost")
    trade_ax.set_ylim(3000, 7800)
    trade_ax.set_yticks([3000, 4000, 5000, 6000, 7000], ["3,000", "4,000", "5,000", "6,000", "7,000"])
    trade_ax.set_xlim(-0.15, 2.15)
    trade_ax.grid(axis="y", color="#D7E0E3", linewidth=0.7)
    trade_ax.set_axisbelow(True)
    trade_ax.legend(loc="upper right", frameon=False, handlelength=2.5)
    trade_ax.spines["top"].set_visible(False)
    trade_ax.spines["right"].set_visible(False)
    trade_ax.spines["left"].set_color("#83969D")
    trade_ax.spines["bottom"].set_color("#83969D")

    fig.subplots_adjust(left=0.025, right=0.985, top=0.92, bottom=0.13)
    fig.savefig(OUTPUT, dpi=300, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
