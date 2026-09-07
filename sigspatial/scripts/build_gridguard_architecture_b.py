#!/usr/bin/env python3
"""Draw an editable, complete two-row GridGuard architecture (candidate B)."""

from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission/acm/figures/overall_architecture"
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp/matplotlib-architecture-b"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, PathPatch
from matplotlib.path import Path as MplPath

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 6.3,
    "svg.fonttype": "none", "savefig.facecolor": "white",
    "axes.unicode_minus": False,
})

INK = "#193349"
MUTED = "#4A5C69"
BLUE = "#306C9A"
TEAL = "#267C78"
AMBER = "#B17A28"
PURPLE = "#75578E"
GRAY = "#637584"
PALES = {BLUE: "#F0F6FA", TEAL: "#EFF7F4", AMBER: "#FCF7ED", PURPLE: "#F6F2F8"}


def box(ax, x, y, w, h, *, edge=GRAY, fill="white", lw=.65, radius=.7):
    shape = FancyBboxPatch((x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        linewidth=lw, edgecolor=edge, facecolor=fill, zorder=2)
    ax.add_patch(shape)
    return shape


def label(ax, x, y, text, *, size=6.3, color=INK, weight="normal", ha="center", va="center"):
    return ax.text(x, y, text, fontsize=size, color=color, weight=weight,
        ha=ha, va=va, linespacing=1.25, zorder=5)


def line(ax, points, *, color=INK, lw=.85, dash=False, head=True, both=False):
    codes = [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1)
    path = MplPath(points, codes)
    style = "<|-|>" if both else "-|>" if head else "-"
    arrow = FancyArrowPatch(path=path, arrowstyle=style, mutation_scale=5.4,
        lw=lw, color=color, linestyle=(0, (3, 2)) if dash else "solid", zorder=3)
    ax.add_patch(arrow)
    return arrow


def panel(ax, x, y, w, h, number, title, color):
    box(ax, x, y, w, h, edge=color, fill=PALES[color], lw=.8, radius=.9)
    label(ax, x+1.5, y+h-2.6, f"{number}   {title}", size=7.4, weight="bold", color=color, ha="left")


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(7.2, 5.25))
    ax = fig.add_axes((.009, .012, .982, .976))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 74)
    ax.axis("off")

    label(ax, .7, 72.25, "GridGuard: overall architecture and workflow", size=10,
          weight="bold", ha="left")

    panel(ax, .7, 43.6, 37.7, 25.7, "1", "Spatial context", BLUE)
    panel(ax, 41.2, 43.6, 37.1, 25.7, "2", "Vulnerability assessment", TEAL)
    panel(ax, .7, 14.0, 37.7, 23.8, "3", "Human review and choice", AMBER)
    panel(ax, 41.2, 14.0, 37.1, 23.8, "4", "Response planning", PURPLE)
    box(ax, 81.1, 14.0, 18.2, 55.3, edge=BLUE, fill="#F7FAFC", lw=.8, radius=.9)
    label(ax, 90.2, 66.8, "AGENT + RUNTIME", size=6.5, weight="bold", color=BLUE)

    # Input evidence stays visually distinct from derived spatial features.
    label(ax, 2.2, 62.8, "Published   LFB · ONS · TfL · OSM", ha="left", size=6.15)
    label(ax, 2.2, 59.3, "Local   road network · property values", ha="left", size=6.15)
    label(ax, 2.2, 55.8, "Exercise   soil · hazards · hubs · resources · assets", ha="left", size=5.8)
    line(ax, [(19.6, 53.9), (19.6, 52.6)], color=BLUE)
    box(ax, 2.2, 45.2, 34.7, 7.3, edge=BLUE)
    label(ax, 19.55, 50.8, "Validate · EPSG:27700 · clip · spatial join", size=6.2, weight="bold")
    label(ax, 19.55, 48.4, "Density · area weighting · volume/material · road graph", size=5.65)
    label(ax, 19.55, 46.3, "1 km² AOI  /  16 cells of 250 m × 250 m", size=5.9, color=MUTED)
    line(ax, [(36.95, 48.8), (39.8, 48.8), (39.8, 59.2), (41.05, 59.2)], color=BLUE)

    # Physical and social/access branches converge, rather than feed each other.
    box(ax, 42.6, 54.9, 16.3, 9.6, edge=TEAL)
    label(ax, 50.75, 62.4, "Physical", size=6.9, weight="bold", color=TEAL)
    label(ax, 50.75, 59.4, "Fire · Flood\nEarthquake · Storm", size=6.2)
    box(ax, 60.5, 54.9, 16.3, 9.6, edge=TEAL)
    label(ax, 68.65, 62.4, "Social and access", size=6.4, weight="bold", color=TEAL)
    label(ax, 68.65, 59.1, "Social vulnerability\nEvacuation resistance\nRescue-access gaps", size=5.9)
    line(ax, [(50.75, 54.9), (50.75, 53.2), (59.7, 53.2)], color=TEAL, head=False)
    line(ax, [(68.65, 54.9), (68.65, 53.2), (59.7, 53.2), (59.7, 51.8)], color=TEAL)
    box(ax, 44.5, 45.1, 30.7, 6.6, edge=TEAL)
    label(ax, 59.85, 49.7, "Composite grid + area profile", size=6.7, weight="bold")
    label(ax, 59.85, 47.0, "Physical .55 · Social .28 · Evacuation .11 · Rescue .06", size=5.3, color=MUTED)

    # Main workflow crosses rows through one clean, labelled channel.
    line(ax, [(59.85, 45.0), (59.85, 40.4), (19.6, 40.4), (19.6, 37.9)], color=TEAL)
    label(ax, 37.5, 41.5, "scores and spatial evidence", size=5.8, color=TEAL)

    label(ax, 19.55, 31.8, "Inspect the map and component scores", size=6.2)
    box(ax, 2.2, 24.0, 16.7, 5.7, edge=AMBER)
    label(ax, 10.55, 27.8, "Objective", size=6.3, weight="bold", color=AMBER)
    label(ax, 10.55, 25.4, "People / Assets / Access", size=5.6)
    box(ax, 20.1, 24.0, 16.8, 5.7, edge=AMBER)
    label(ax, 28.5, 27.8, "Priority asset", size=6.3, weight="bold", color=AMBER)
    label(ax, 28.5, 25.4, "Selected critical facility", size=5.6)
    box(ax, 2.2, 16.6, 16.7, 5.7, edge=AMBER)
    label(ax, 10.55, 20.4, "Tolerance", size=6.3, weight="bold", color=AMBER)
    label(ax, 10.55, 18.0, "Cautious / Balanced / Rapid", size=5.25)
    box(ax, 20.1, 16.6, 16.8, 5.7, edge=AMBER)
    label(ax, 28.5, 20.4, "Confirm decision", size=6.3, weight="bold", color=AMBER)
    label(ax, 28.5, 18.0, "Reviewer · time · note", size=5.6)
    line(ax, [(38.5, 27.0), (41.1, 27.0)], color=AMBER, lw=1.1)

    box(ax, 42.6, 28.8, 34.2, 4.4, edge=PURPLE)
    label(ax, 59.7, 31.0, "Priority ranking + response Level 1–4", size=6.6,
          weight="bold", color=PURPLE)
    line(ax, [(59.7, 28.8), (59.7, 27.3)], color=PURPLE, head=False)
    line(ax, [(48.0, 27.3), (71.1, 27.3)], color=PURPLE, head=False)
    for cx in (48.0, 59.6, 71.1):
        line(ax, [(cx, 27.3), (cx, 25.7)], color=PURPLE)
    planning = [
        (42.6, 10.8, "Road routes", "Hub assignment\nCapacity-aware"),
        (54.3, 10.6, "Resources", "Allocation within\navailable inventory"),
        (65.8, 11.0, "Facilities", "Protection actions\nAsset priorities"),
    ]
    for x, w, title, desc in planning:
        box(ax, x, 18.0, w, 7.6, edge=PURPLE)
        label(ax, x+w/2, 23.5, title, size=6.1, color=PURPLE, weight="bold")
        label(ax, x+w/2, 20.4, desc, size=5.35)
    label(ax, 59.7, 15.6, "NetworkX routing  ·  GeoPandas spatial operations", size=5.9, color=MUTED)

    # Four compact components expose the real agent/tool/state relationship.
    box(ax, 82.4, 57.8, 15.6, 6.0, edge=BLUE)
    label(ax, 90.2, 61.8, "Qwen3.8-Max", size=6.6, color=BLUE, weight="bold")
    label(ax, 90.2, 59.3, "Questions ↔ explanations", size=5.1)
    line(ax, [(90.2, 57.5), (90.2, 55.3)], color=BLUE, both=True)
    box(ax, 82.4, 48.7, 15.6, 6.3, edge=BLUE)
    label(ax, 90.2, 53.0, "9 read tools", size=6.6, color=BLUE, weight="bold")
    label(ax, 90.2, 50.5, "State · evidence · lineage", size=5.2)
    line(ax, [(90.2, 48.5), (90.2, 45.1)], color=BLUE, both=True)
    label(ax, 92.0, 46.9, "JSON", size=5.1, color=BLUE, ha="left")
    box(ax, 82.4, 35.5, 15.6, 9.3, edge=BLUE)
    label(ax, 90.2, 42.7, "Session + artifacts", size=6.2, color=BLUE, weight="bold")
    label(ax, 90.2, 39.1, "Context · assessment\nApproval · run links", size=5.7)
    line(ax, [(90.2, 28.8), (90.2, 35.2)], color=GRAY, both=True)
    label(ax, 91.9, 32.0, "state", size=5.1, color=MUTED, ha="left")
    box(ax, 82.4, 22.0, 15.6, 6.5, edge=GRAY)
    label(ax, 90.2, 26.4, "Python HTTP API", size=6.0, weight="bold")
    label(ax, 90.2, 23.8, "Stage requests + checks", size=5.2)
    label(ax, 90.2, 17.5, "Browser workflow + chat", size=5.3, color=MUTED)
    line(ax, [(90.2, 19.2), (90.2, 21.7)], color=GRAY, both=True)

    # State feed from completed assessment; the engine/API connection is
    # bidirectional, while an approved human choice enters the planning stage.
    line(ax, [(75.3, 47.0), (79.65, 47.0), (79.65, 40.4), (82.1, 40.4)], color=BLUE, dash=True)
    line(ax, [(78.45, 25.3), (82.1, 25.3)], color=GRAY, both=True)

    # Inspectable exported package spans the deterministic workflow width.
    box(ax, .7, .8, 77.6, 8.7, edge=GRAY, fill="#F8FAFC", lw=.75, radius=.9)
    label(ax, 2.2, 7.2, "OUTPUTS", size=6.5, weight="bold", color=GRAY, ha="left")
    label(ax, 16.0, 7.1, "Interactive map + response plan", size=6.3, weight="bold", ha="left")
    label(ax, 2.2, 3.4, "Level 1–4 guide  ·  Routes + grid GeoJSON  ·  Analysis GeoPackage  ·  JSON results  ·  SHA-256 manifest",
          size=5.7, ha="left")
    line(ax, [(59.7, 13.9), (59.7, 9.65)], color=PURPLE)
    # Output content and metadata are exposed through the same read gateway.
    line(ax, [(78.45, 5.4), (99.95, 5.4), (99.95, 51.8), (98.15, 51.8)],
         color=BLUE, dash=True, lw=.65)
    label(ax, 88.2, 7.7, "artifact reads", size=5.2, color=BLUE)

    for extension in ("png", "svg"):
        path = OUT / f"figure1_overall_b.{extension}"
        fig.savefig(path, dpi=500, bbox_inches="tight", pad_inches=.025)
        print(path)
    plt.close(fig)


if __name__ == "__main__":
    build()
