#!/usr/bin/env python3
"""Build three publication-ready alternatives for GridGuard Figure 1."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "submission" / "acm" / "figures" / "figure1_candidates"

NAVY = "#18324A"
BLUE = "#2A6F97"
TEAL = "#238B7E"
AMBER = "#D99418"
ORANGE = "#C95D3A"
PURPLE = "#6554C0"
RED = "#B4473A"
INK = "#20323C"
MUTED = "#5B6B73"
LINE = "#9AABB3"
PALE_BLUE = "#EAF3F8"
PALE_TEAL = "#E9F5F2"
PALE_AMBER = "#FFF5DD"
PALE_ORANGE = "#FBEDE7"
PALE_PURPLE = "#F0EDFB"
PALE_GRAY = "#F5F7F8"
WHITE = "#FFFFFF"


def canvas(height: float):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8,
            "axes.linewidth": 0.7,
        }
    )
    fig, ax = plt.subplots(figsize=(7.2, height), dpi=320)
    fig.patch.set_facecolor(WHITE)
    fig.subplots_adjust(left=0.008, right=0.992, bottom=0.025, top=0.975)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    return fig, ax


def rounded_box(
    ax,
    x,
    y,
    width,
    height,
    *,
    face=WHITE,
    edge=LINE,
    linewidth=0.9,
    radius=2.0,
    zorder=2,
):
    patch = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle=f"round,pad=0.22,rounding_size={radius}",
        facecolor=face,
        edgecolor=edge,
        linewidth=linewidth,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def straight_arrow(ax, x1, y1, x2, y2, *, color=MUTED, width=1.0, style="-|>", zorder=4):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle=style,
            mutation_scale=9,
            linewidth=width,
            color=color,
            shrinkA=0,
            shrinkB=0,
            zorder=zorder,
        )
    )


def curved_arrow(
    ax,
    x1,
    y1,
    x2,
    y2,
    *,
    color=MUTED,
    width=1.0,
    rad=0.12,
    style="-|>",
    zorder=4,
):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            arrowstyle=style,
            mutation_scale=9,
            linewidth=width,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=0,
            shrinkB=0,
            zorder=zorder,
        )
    )


def stage_card(ax, x, y, width, height, number, title, lines, color, pale, gate=False):
    rounded_box(ax, x, y, width, height, face=WHITE, edge=color, linewidth=1.1, radius=2.1)
    ax.add_patch(
        Rectangle(
            (x + 0.15, y + height - 11.5),
            width - 0.3,
            11.35,
            facecolor=pale,
            edgecolor="none",
            zorder=3,
        )
    )
    ax.add_patch(Circle((x + 3.5, y + height - 5.8), 2.7, facecolor=color, edgecolor=WHITE, linewidth=0.7, zorder=5))
    ax.text(x + 3.5, y + height - 5.8, str(number), color=WHITE, fontsize=6.6, weight="bold", ha="center", va="center", zorder=6)
    ax.text(x + 6.7, y + height - 5.8, title, color=INK, fontsize=7.25, weight="bold", ha="left", va="center", zorder=6)
    ax.text(x + width / 2, y + height / 2 - 4.8, "\n".join(lines), color=INK, fontsize=6.2, ha="center", va="center", linespacing=1.25, zorder=6)
    if gate:
        rounded_box(ax, x + width - 10.8, y + height - 3.2, 10.2, 5.8, face=PALE_AMBER, edge=AMBER, linewidth=0.8, radius=1.8, zorder=7)
        ax.text(x + width - 5.7, y + height - 0.3, "HUMAN GATE", color="#7A4A00", fontsize=5.2, weight="bold", ha="center", va="center", zorder=8)


def save(fig, stem):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUTPUT_DIR / f"{stem}.png"
    svg_path = OUTPUT_DIR / f"{stem}.svg"
    fig.savefig(png_path, dpi=320, bbox_inches="tight", pad_inches=0.035, facecolor=WHITE)
    fig.savefig(svg_path, bbox_inches="tight", pad_inches=0.035, facecolor=WHITE)
    plt.close(fig)
    print(png_path)
    print(svg_path)


def build_candidate_a():
    """Compact four-stage pipeline with explicit responsibility bands."""
    fig, ax = canvas(2.02)

    rounded_box(ax, 1.2, 82.5, 97.6, 14.0, face=PALE_BLUE, edge=BLUE, linewidth=0.9, radius=2.0)
    ax.text(3.2, 89.5, "Qwen3.8-Max agent", color=BLUE, fontsize=7.2, weight="bold", ha="left", va="center")
    ax.text(
        25.0,
        89.5,
        "9 allow-listed read tools  |  explains stored state  |  cannot approve, optimize, or write",
        color=INK,
        fontsize=6.2,
        ha="left",
        va="center",
    )

    xs = [1.2, 26.1, 51.0, 75.9]
    width = 22.9
    y = 28.5
    height = 45.5
    stages = [
        (1, "Spatial context", ["Acquire + validate", "1 km grid", "Buildings / roads"], BLUE, PALE_BLUE, False),
        (2, "Vulnerability", ["Fire / flood", "Earthquake / storm", "Social / evacuation / rescue"], TEAL, PALE_TEAL, False),
        (3, "Human decision", ["Objective / priority asset", "Risk tolerance", "Reviewer note"], AMBER, PALE_AMBER, True),
        (4, "Response plan", ["Level 1-4", "Capacity-aware routes", "Resources / facility actions"], ORANGE, PALE_ORANGE, False),
    ]
    for x, stage in zip(xs, stages):
        stage_card(ax, x, y, width, height, *stage)
    for left, right in zip(xs[:-1], xs[1:]):
        straight_arrow(ax, left + width + 0.5, 51.0, right - 0.6, 51.0, color=NAVY, width=1.0)

    for x in (xs[1] + width / 2, xs[3] + width / 2):
        straight_arrow(ax, x, 82.3, x, 74.6, color=BLUE, width=0.9, style="-|>")

    rounded_box(ax, 1.2, 6.0, 47.8, 14.5, face=PALE_GRAY, edge=LINE, linewidth=0.8, radius=1.8)
    ax.text(25.1, 15.5, "DETERMINISTIC GEOAI", color=INK, fontsize=6.4, weight="bold", ha="center", va="center")
    ax.text(25.1, 10.7, "GeoPandas + NetworkX  |  validate - align - score", color=MUTED, fontsize=5.6, ha="center", va="center")
    rounded_box(ax, 51.0, 6.0, 22.9, 14.5, face=PALE_AMBER, edge=AMBER, linewidth=0.8, radius=1.8)
    ax.text(62.45, 15.5, "RECORDED CHOICE", color="#7A4A00", fontsize=6.2, weight="bold", ha="center", va="center")
    ax.text(62.45, 10.7, "reviewer + time + note", color="#7A4A00", fontsize=5.5, ha="center", va="center")
    rounded_box(ax, 75.9, 6.0, 22.9, 14.5, face=PALE_GRAY, edge=LINE, linewidth=0.8, radius=1.8)
    ax.text(87.35, 15.5, "DETERMINISTIC PLANNER", color=INK, fontsize=5.9, weight="bold", ha="center", va="center")
    ax.text(87.35, 10.7, "capacity + inventory", color=MUTED, fontsize=5.5, ha="center", va="center")

    save(fig, "figure1_candidate_a_four_stage")


def build_candidate_b():
    """Architecture view emphasizing the control boundary and source of truth."""
    fig, ax = canvas(2.22)

    rounded_box(ax, 1.3, 10.0, 20.4, 80.5, face=PALE_AMBER, edge=AMBER, linewidth=1.0, radius=2.4)
    ax.text(11.5, 84.3, "BROWSER + REVIEWER", color="#7A4A00", fontsize=6.2, weight="bold", ha="center", va="center")
    ax.text(11.5, 71.8, "Run stages", color=INK, fontsize=7.4, weight="bold", ha="center", va="center")
    ax.text(11.5, 60.2, "Inspect evidence", color=INK, fontsize=7.4, weight="bold", ha="center", va="center")
    ax.text(11.5, 46.0, "Choose objective / asset\n/ risk tolerance", color=INK, fontsize=6.6, weight="bold", ha="center", va="center", linespacing=1.25)
    rounded_box(ax, 4.0, 18.0, 15.0, 12.0, face=WHITE, edge=AMBER, linewidth=0.9, radius=1.6)
    ax.text(11.5, 24.0, "Approve + execute", color="#7A4A00", fontsize=7.0, weight="bold", ha="center", va="center")

    rounded_box(ax, 26.2, 5.0, 47.8, 90.0, face=PALE_GRAY, edge=NAVY, linewidth=1.15, radius=2.4)
    ax.text(50.1, 89.0, "PYTHON BACKEND - SOURCE OF TRUTH", color=NAVY, fontsize=7.2, weight="bold", ha="center", va="center")
    mini_xs = [28.8, 40.0, 51.2, 62.4]
    mini_colors = [(BLUE, PALE_BLUE), (TEAL, PALE_TEAL), (AMBER, PALE_AMBER), (ORANGE, PALE_ORANGE)]
    mini_titles = ["1  Context", "2  Assess", "3  Gate", "4  Plan"]
    mini_sub = ["validate", "score", "record", "optimize"]
    for x, title, sub, (color, pale) in zip(mini_xs, mini_titles, mini_sub, mini_colors):
        rounded_box(ax, x, 60.0, 9.4, 19.0, face=pale, edge=color, linewidth=0.85, radius=1.5)
        ax.text(x + 4.7, 71.4, title, color=INK, fontsize=6.4, weight="bold", ha="center", va="center")
        ax.text(x + 4.7, 64.9, sub, color=MUTED, fontsize=5.9, ha="center", va="center")
    for x1, x2 in zip(mini_xs[:-1], mini_xs[1:]):
        straight_arrow(ax, x1 + 9.7, 69.5, x2 - 0.3, 69.5, color=NAVY, width=0.85)

    rounded_box(ax, 31.2, 26.0, 37.8, 22.0, face=WHITE, edge=LINE, linewidth=0.9, radius=1.8)
    ax.text(50.1, 41.0, "ISOLATED SESSION STATE", color=NAVY, fontsize=7.5, weight="bold", ha="center", va="center")
    ax.text(50.1, 33.2, "evidence  |  decisions  |  lineage  |  artifacts", color=INK, fontsize=6.6, ha="center", va="center")
    straight_arrow(ax, 50.1, 59.5, 50.1, 48.6, color=NAVY, width=0.85)
    ax.text(50.1, 14.0, "GeoPandas + NetworkX own every spatial number, route, and file", color=MUTED, fontsize=6.4, ha="center", va="center")

    rounded_box(ax, 78.3, 10.0, 20.4, 80.5, face=PALE_BLUE, edge=BLUE, linewidth=1.0, radius=2.4)
    ax.text(88.5, 84.3, "LLM AGENT", color=BLUE, fontsize=8.2, weight="bold", ha="center", va="center")
    ax.text(88.5, 70.0, "Qwen3.8-Max", color=INK, fontsize=7.6, weight="bold", ha="center", va="center")
    ax.text(88.5, 57.0, "9 JSON read tools", color=INK, fontsize=7.1, ha="center", va="center")
    ax.text(88.5, 45.0, "Explain + summarize", color=INK, fontsize=7.1, ha="center", va="center")
    rounded_box(ax, 80.6, 18.0, 15.8, 12.5, face=PALE_ORANGE, edge=RED, linewidth=0.8, radius=1.5)
    ax.text(88.5, 24.3, "NO WRITE / APPROVE\n/ OPTIMIZE", color=RED, fontsize=5.4, weight="bold", ha="center", va="center", linespacing=1.15)

    straight_arrow(ax, 21.9, 67.0, 25.7, 67.0, color=NAVY, width=0.9)
    ax.text(23.8, 71.0, "requests", color=MUTED, fontsize=5.4, ha="center", va="bottom")
    straight_arrow(ax, 25.7, 42.0, 21.9, 42.0, color=NAVY, width=0.9)
    ax.text(23.8, 35.8, "results", color=MUTED, fontsize=5.4, ha="center", va="bottom")
    straight_arrow(ax, 74.3, 37.0, 77.8, 37.0, color=BLUE, width=0.95)
    ax.text(76.0, 41.0, "read only", color=BLUE, fontsize=5.4, ha="center", va="bottom")
    straight_arrow(ax, 77.8, 96.0, 22.1, 96.0, color=BLUE, width=0.9)
    ax.text(
        50.0,
        96.0,
        "plain-language briefing",
        color=BLUE,
        fontsize=6.1,
        weight="bold",
        ha="center",
        va="center",
        bbox={"facecolor": WHITE, "edgecolor": "none", "pad": 0.8},
        zorder=6,
    )

    save(fig, "figure1_candidate_b_control_boundary")


def build_candidate_c():
    """Swimlane view emphasizing orchestration, guards, and graceful degradation."""
    fig, ax = canvas(2.28)

    lane_specs = [
        (67.0, 29.0, PALE_AMBER, AMBER, "HUMAN CONTROL"),
        (36.0, 27.0, PALE_BLUE, BLUE, "LLM COMMUNICATION"),
        (4.0, 28.0, PALE_TEAL, TEAL, "DETERMINISTIC GEOAI"),
    ]
    for y, height, face, edge, label in lane_specs:
        rounded_box(ax, 1.2, y, 97.6, height, face=face, edge=edge, linewidth=0.75, radius=1.8, zorder=1)
        ax.text(3.0, y + height - 4.2, label, color=edge, fontsize=6.1, weight="bold", ha="left", va="top", zorder=3)

    # Deterministic backbone.
    engine_nodes = [
        (5.5, "1  Context", "validate + align", BLUE),
        (25.0, "2  Vulnerability", "score 4 hazards", TEAL),
        (64.5, "4  Response plan", "route + allocate", ORANGE),
        (83.0, "Artifacts", "map + files + hashes", PURPLE),
    ]
    for x, title, sub, color in engine_nodes:
        rounded_box(ax, x, 9.5, 15.2, 15.5, face=WHITE, edge=color, linewidth=0.95, radius=1.5, zorder=3)
        ax.text(x + 7.6, 19.8, title, color=INK, fontsize=6.6, weight="bold", ha="center", va="center", zorder=4)
        ax.text(x + 7.6, 14.1, sub, color=MUTED, fontsize=5.8, ha="center", va="center", zorder=4)
    straight_arrow(ax, 20.9, 17.2, 24.5, 17.2, color=NAVY, width=0.9)
    straight_arrow(ax, 40.4, 17.2, 64.0, 17.2, color=NAVY, width=0.9)
    straight_arrow(ax, 79.9, 17.2, 82.5, 17.2, color=NAVY, width=0.9)

    # Agent explanation nodes read from deterministic state but do not control it.
    rounded_box(ax, 26.2, 42.8, 20.0, 13.0, face=WHITE, edge=BLUE, linewidth=0.9, radius=1.5, zorder=3)
    ax.text(36.2, 51.0, "Explain assessment", color=INK, fontsize=6.8, weight="bold", ha="center", va="center")
    ax.text(36.2, 46.2, "allow-listed read tools", color=MUTED, fontsize=5.7, ha="center", va="center")
    rounded_box(ax, 73.8, 42.8, 20.0, 13.0, face=WHITE, edge=BLUE, linewidth=0.9, radius=1.5, zorder=3)
    ax.text(83.8, 51.0, "Explain plan", color=INK, fontsize=6.8, weight="bold", ha="center", va="center")
    ax.text(83.8, 46.2, "state remains unchanged", color=MUTED, fontsize=5.7, ha="center", va="center")
    straight_arrow(ax, 32.6, 25.4, 34.8, 42.2, color=BLUE, width=0.85)
    straight_arrow(ax, 87.0, 25.4, 85.2, 42.2, color=BLUE, width=0.85)

    # Human decision gate.
    rounded_box(ax, 43.0, 73.3, 28.0, 15.8, face=WHITE, edge=AMBER, linewidth=1.0, radius=1.6, zorder=3)
    ax.text(57.0, 83.4, "3  Select + approve", color="#7A4A00", fontsize=7.1, weight="bold", ha="center", va="center")
    ax.text(57.0, 77.5, "objective / asset / tolerance / note", color=INK, fontsize=5.9, ha="center", va="center")
    straight_arrow(ax, 42.8, 55.8, 51.2, 72.8, color=AMBER, width=0.9)
    straight_arrow(ax, 62.8, 72.8, 70.7, 25.6, color=AMBER, width=1.0)

    # Guard rails in the available negative space.
    rounded_box(ax, 4.8, 69.8, 29.0, 10.2, face=WHITE, edge=RED, linewidth=0.75, radius=1.4, zorder=3)
    ax.text(19.3, 74.9, "Invalid schema / CRS / time  ->  STOP", color=RED, fontsize=5.7, weight="bold", ha="center", va="center")
    rounded_box(ax, 74.2, 69.8, 21.5, 10.2, face=WHITE, edge=BLUE, linewidth=0.75, radius=1.4, zorder=3)
    ax.text(84.95, 74.9, "LLM outage  ->  results persist", color=BLUE, fontsize=5.7, weight="bold", ha="center", va="center")

    save(fig, "figure1_candidate_c_guarded_swimlanes")


def main():
    build_candidate_a()
    build_candidate_b()
    build_candidate_c()


if __name__ == "__main__":
    main()
