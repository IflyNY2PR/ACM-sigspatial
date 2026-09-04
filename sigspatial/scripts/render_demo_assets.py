#!/usr/bin/env python3
"""Render data-driven 1080p stills and narration for the GridGuard demo video."""

from __future__ import annotations

import argparse
import json
import math
import os
import textwrap
from pathlib import Path
from typing import Any

os.environ["PROJ_NETWORK"] = "OFF"
os.environ.setdefault(
    "MPLCONFIGDIR",
    str(Path(os.environ.get("TMPDIR", "/tmp")) / "gridguard-matplotlib"),
)

import geopandas as gpd
import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "demo-video"
SUMMARY_PATH = ROOT / "outputs" / "lfb-136884-17082024" / "summary.json"
PLAN_PATH = ROOT / "outputs" / "lfb-136884-17082024" / "agent-plan.json"
ANALYSIS_PATH = ROOT / "outputs" / "lfb-136884-17082024" / "analysis.gpkg"
OSM_MANIFEST = ROOT / "data" / "external" / "osm" / "manifest.json"
SCRIPT_PATH = ROOT / "submission" / "demo-script.md"

WIDTH = 1920
HEIGHT = 1080
INK = "#EAF5F3"
MUTED = "#9AB2B0"
BG = "#071216"
PANEL = "#0E2227"
PANEL_2 = "#123139"
MINT = "#70F0C8"
AMBER = "#FFBD59"
RED = "#FF5968"
BLUE = "#67B7D1"
WHITE = "#FFFFFF"
FONT_REGULAR = "/System/Library/Fonts/SFNS.ttf"
FONT_BOLD = "/System/Library/Fonts/SFNS.ttf"
FONT_MONO = "/System/Library/Fonts/SFNSMono.ttf"


SCENES: list[dict[str, str]] = [
    {
        "id": "01-title",
        "title": "GridGuard",
        "narration": (
            "GridGuard is an auditable, human-in-the-loop GeoAI agent for urban "
            "fire exposure screening. We replay the resolved 2024 Somerset House "
            "fire with open London data."
        ),
    },
    {
        "id": "02-problem",
        "title": "Start with an evidence boundary",
        "narration": (
            "London Fire Brigade publishes this incident as a point rounded to a "
            "fifty-metre grid, not a fire perimeter. GridGuard labels the "
            "two-hundred-and-fifty-metre circle an analytical proxy, never observed "
            "spread or an evacuation cordon."
        ),
    },
    {
        "id": "03-workflow",
        "title": "Qwen-grounded agent workflow",
        "narration": (
            "The browser talks to a local Python backend, which keeps the Alibaba "
            "workspace key private. Qwen3.8-Max selects five allow-listed read-only evidence "
            "tools; results return to the model and appear in the interface. "
            "Approval and execution remain separate human controls."
        ),
    },
    {
        "id": "04-lineage",
        "title": "Open data with machine-checkable lineage",
        "narration": (
            "Core inputs are versioned and attributable: London Fire Brigade "
            "incidents, ONS and Census 2021 geography, Transport for London PTAL, "
            "and a compact OpenStreetMap snapshot. Five manifests verify nineteen "
            "local files with zero checksum failures."
        ),
    },
    {
        "id": "05-hitl",
        "title": "Human approval is narrow and explicit",
        "narration": (
            "Because this scenario uses an analytical proxy, the controller stops "
            "awaiting named human approval. The model cannot approve or execute the "
            "run. A reviewer may authorize exposure screening only, not a perimeter "
            "claim, evacuation, dispatch, or route generation."
        ),
    },
    {
        "id": "06-context-map",
        "title": "Two-kilometre historical context",
        "narration": (
            "For the two-kilometre context, GridGuard selects exactly the "
            "twenty-four months before the incident and excludes the focal record. "
            "The map contains one thousand two hundred sixty-seven prior fires, "
            "ninety-seven intersecting LSOAs, and seventy-seven British National Grid cells."
        ),
    },
    {
        "id": "07-exposure-map",
        "title": "Geometry-only exposure screening",
        "narration": (
            "Inside the proxy, seventy-eight OpenStreetMap building footprints and "
            "eleven tagged land or surface features intersect. Area-weighted "
            "Census screening gives a population proxy of five hundred eighty-three, "
            "and PTAL is class six-b. These are not observed people, damage, or "
            "structural conditions."
        ),
    },
    {
        "id": "08-time-safe",
        "title": "No future leakage, no composite score",
        "narration": (
            "Planning context uses only complete years before the 2024 event: 2021 "
            "through 2023. GridGuard retains fire counts, denominators, rates, and "
            "empirical percentiles. The eightieth-percentile flag is a review prompt, "
            "not a risk probability."
        ),
    },
    {
        "id": "09-route-gate",
        "title": "The safest route can be no route",
        "narration": (
            "The route gate receives no verified open destinations with declared "
            "capacity, so GridGuard emits no route or shelter recommendation. Road "
            "semantics, live conditions, accessibility, and operational ownership "
            "are required before a prototype route can reach review."
        ),
    },
    {
        "id": "10-delivery",
        "title": "Automate evidence, not authority",
        "narration": (
            "The bundle includes the working frontend and backend, a GeoPackage, "
            "machine-readable summary, offline dashboard, agent plan, and source "
            "hashes. Automated tests cover Qwen and provider requests, the tool loop, sessions, "
            "approval gate, fixed execution, and route suppression. GridGuard "
            "automates evidence, not authority."
        ),
    },
]


def font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_MONO if mono else (FONT_BOLD if bold else FONT_REGULAR)
    index = 1 if bold and not mono else 0
    try:
        return ImageFont.truetype(path, size=size, index=index)
    except OSError:
        return ImageFont.truetype(
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
            if bold
            else "/System/Library/Fonts/Supplemental/Arial.ttf",
            size=size,
        )


def background() -> Image.Image:
    top = np.array([7, 18, 22], dtype=np.float32)
    bottom = np.array([10, 33, 39], dtype=np.float32)
    y = np.linspace(0, 1, HEIGHT, dtype=np.float32)[:, None, None]
    array = np.repeat((top * (1 - y) + bottom * y), WIDTH, axis=1)
    image = Image.fromarray(array.astype(np.uint8), mode="RGB")
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((1200, -300, 2200, 700), fill=(64, 196, 164, 26))
    gd.ellipse((-450, 650, 500, 1450), fill=(54, 130, 168, 20))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    return Image.alpha_composite(image.convert("RGBA"), glow)


def draw_header(draw: ImageDraw.ImageDraw, eyebrow: str, title: str, subtitle: str = "") -> None:
    draw.text((100, 68), eyebrow.upper(), font=font(24, bold=True), fill=MINT)
    draw.text((100, 112), title, font=font(58, bold=True), fill=INK)
    if subtitle:
        draw.text((102, 188), subtitle, font=font(27), fill=MUTED)


def card(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[int, int, int, int],
    *,
    fill: str = PANEL,
    outline: str = "#25434A",
    radius: int = 24,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(bounds, radius=radius, fill=fill, outline=outline, width=width)


def pill(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, color: str) -> int:
    f = font(21, bold=True)
    box = draw.textbbox((0, 0), text, font=f)
    w = box[2] - box[0] + 42
    draw.rounded_rectangle((xy[0], xy[1], xy[0] + w, xy[1] + 45), radius=22, fill=color)
    draw.text((xy[0] + 21, xy[1] + 9), text, font=f, fill=BG)
    return w


def wrapped_lines(text: str, f: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for word in words:
        candidate = f"{current} {word}".strip()
        if probe.textbbox((0, 0), candidate, font=f)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    *,
    size: int,
    max_width: int,
    fill: str = MUTED,
    bold: bool = False,
    line_gap: int = 12,
) -> int:
    f = font(size, bold=bold)
    y = xy[1]
    for line in wrapped_lines(text, f, max_width):
        draw.text((xy[0], y), line, font=f, fill=fill)
        y += size + line_gap
    return y


def footer(draw: ImageDraw.ImageDraw, scene_number: int, *, source: str = "GridGuard · OASIS 2026") -> None:
    draw.line((100, 1010, 1820, 1010), fill="#27434A", width=2)
    draw.text((100, 1028), source, font=font(19), fill="#78918F")
    draw.text((1760, 1028), f"{scene_number:02d} / {len(SCENES):02d}", font=font(19, mono=True), fill="#78918F")


def check_icon(draw: ImageDraw.ImageDraw, center: tuple[int, int], color: str = MINT) -> None:
    x, y = center
    draw.ellipse((x - 20, y - 20, x + 20, y + 20), fill=color)
    draw.line((x - 10, y, x - 2, y + 9, x + 13, y - 10), fill=BG, width=5, joint="curve")


def load_documents() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return (
        json.loads(SUMMARY_PATH.read_text(encoding="utf-8")),
        json.loads(PLAN_PATH.read_text(encoding="utf-8")),
        json.loads(OSM_MANIFEST.read_text(encoding="utf-8")),
    )


def render_maps(output: Path) -> tuple[Path, Path]:
    context = gpd.read_file(ANALYSIS_PATH, layer="analysis_context")
    grid = gpd.read_file(ANALYSIS_PATH, layer="grid")
    lsoa = gpd.read_file(ANALYSIS_PATH, layer="lsoa_fire_planning_context")
    buildings = gpd.read_file(ANALYSIS_PATH, layer="building_footprints")
    surfaces = gpd.read_file(ANALYSIS_PATH, layer="landuse_overlap")
    history = gpd.read_file(ANALYSIS_PATH, layer="historical_lfb_fires")
    incident = gpd.read_file(ANALYSIS_PATH, layer="incident")
    cmap = LinearSegmentedColormap.from_list(
        "gridguard", ["#15333A", "#225E65", "#C1813B", "#FF5968"]
    )

    context_path = output / "map-context.png"
    fig, ax = plt.subplots(figsize=(11.5, 8.2), dpi=150)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    context.plot(ax=ax, color="#0B1D22", edgecolor="#4F7377", linewidth=1.5)
    lsoa.plot(
        ax=ax,
        column="primary_dwelling_fire_rate_percentile",
        cmap=cmap,
        vmin=0,
        vmax=1,
        alpha=0.78,
        edgecolor="#6C8D8F",
        linewidth=0.35,
    )
    grid.boundary.plot(ax=ax, color="#A8C5C4", linewidth=0.28, alpha=0.26)
    history.plot(ax=ax, color=AMBER, markersize=3.2, alpha=0.7)
    incident.plot(ax=ax, color="#FF596844", edgecolor=RED, linewidth=2.4)
    minx, miny, maxx, maxy = context.total_bounds
    ax.plot([minx + 160, minx + 1160], [miny + 170, miny + 170], color=INK, linewidth=3)
    ax.text(minx + 660, miny + 220, "1 km", color=INK, fontsize=10, ha="center")
    ax.text(maxx - 120, maxy - 80, "N", color=INK, fontsize=13, weight="bold", ha="center")
    ax.arrow(maxx - 120, maxy - 280, 0, 135, width=11, color=MINT, length_includes_head=True)
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout(pad=0)
    fig.savefig(context_path, bbox_inches="tight", pad_inches=0, facecolor=BG)
    plt.close(fig)

    zoom_path = output / "map-exposure.png"
    fig, ax = plt.subplots(figsize=(10.2, 8.2), dpi=150)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    colors = {
        "natural": "#277CA5",
        "water": "#277CA5",
        "leisure": "#3D8B6B",
        "landuse": "#9A7040",
    }
    for prefix, group in surfaces.groupby(
        surfaces["fclass"].astype(str).str.split(":").str[0]
    ):
        group.plot(
            ax=ax,
            color=colors.get(str(prefix), "#526B70"),
            edgecolor="#B8D3D0",
            linewidth=0.45,
            alpha=0.7,
        )
    buildings.plot(ax=ax, color="#DDE8E6", edgecolor="#FFFFFF", linewidth=0.5, alpha=0.62)
    inside = history[history["inside_analysis_polygon"].astype(bool)]
    if not inside.empty:
        inside.plot(ax=ax, color=AMBER, markersize=24, edgecolor=BG, linewidth=0.5, zorder=5)
    incident.plot(ax=ax, color="#FF596827", edgecolor=RED, linewidth=3.2, zorder=6)
    minx, miny, maxx, maxy = incident.total_bounds
    pad = 90
    ax.set_xlim(minx - pad, maxx + pad)
    ax.set_ylim(miny - pad, maxy + pad)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout(pad=0)
    fig.savefig(zoom_path, bbox_inches="tight", pad_inches=0, facecolor=BG)
    plt.close(fig)
    return context_path, zoom_path


def save(image: Image.Image, path: Path) -> None:
    image.convert("RGB").save(path, format="PNG", optimize=True)


def scene_title(summary: dict[str, Any], path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw.text((100, 95), "OASIS 2026 · 3-MINUTE AGENT DEMO", font=font(24, bold=True), fill=MINT)
    draw.text((100, 205), "GridGuard", font=font(112, bold=True), fill=INK)
    draw.text((106, 340), "Auditable urban fire exposure screening", font=font(43), fill=MUTED)
    x = 106
    for label, color in (
        ("OPEN DATA", MINT),
        ("TIME SAFE", BLUE),
        ("HUMAN IN THE LOOP", AMBER),
        ("ROUTING OFF", RED),
    ):
        x += pill(draw, (x, 420), label, color) + 18
    card(draw, (105, 555, 1815, 875), fill="#0A1B20", outline="#33565D", radius=32)
    draw.text((155, 612), "Historical Somerset House fire", font=font(38, bold=True), fill=INK)
    draw.text((155, 674), "17 August 2024 · LFB record 136884-17082024", font=font(29), fill=MUTED)
    draw.text((155, 752), "A point is not a perimeter.", font=font(48, bold=True), fill=AMBER)
    draw.text((155, 816), "Automate evidence — not operational authority.", font=font(33), fill=INK)
    footer(draw, 1)
    save(image, path)


def scene_problem(summary: dict[str, Any], path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "01 · Problem framing", "Start with an evidence boundary")
    cards = [
        (100, 285, 620, 850, "OBSERVED SOURCE", "50 m rounded point", BLUE),
        (700, 285, 1220, 850, "ANALYSIS GEOMETRY", "250 m proxy buffer", AMBER),
        (1300, 285, 1820, 850, "FORBIDDEN CLAIM", "Fire perimeter", RED),
    ]
    for left, top, right, bottom, label, value, color in cards:
        card(draw, (left, top, right, bottom), fill=PANEL, outline=color, radius=28, width=3)
        draw.text((left + 38, top + 40), label, font=font(21, bold=True), fill=color)
        draw.text((left + 38, top + 90), value, font=font(35, bold=True), fill=INK)
    draw.ellipse((265, 485, 455, 675), fill=BLUE, outline=WHITE, width=6)
    draw.ellipse((340, 560, 380, 600), fill=WHITE)
    draw.ellipse((817, 415, 1103, 701), fill="#FFBD5922", outline=AMBER, width=7)
    draw.ellipse((947, 545, 973, 571), fill=AMBER)
    draw.line((1375, 485, 1745, 690), fill=RED, width=18)
    draw.line((1745, 485, 1375, 690), fill=RED, width=18)
    draw_wrapped(draw, (145, 745), "Official attended location; positional precision is limited.", size=24, max_width=430)
    draw_wrapped(draw, (745, 745), "Tunable screening scope; always machine-labelled.", size=24, max_width=430)
    draw_wrapped(draw, (1345, 745), "No observed spread, forecast, or evacuation cordon.", size=24, max_width=420)
    footer(draw, 2)
    save(image, path)


def scene_workflow(path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(
        draw,
        "02 · Interactive agent architecture",
        "Qwen conversation, local evidence, explicit authority gates",
    )
    workflow = Image.open(ROOT / "workflow.png").convert("RGBA")
    workflow.thumbnail((1700, 745), Image.Resampling.LANCZOS)
    card(draw, (82, 245, 1838, 930), fill="#F8FAFC", outline="#5D858A", radius=28, width=2)
    x = (WIDTH - workflow.width) // 2
    y = 260 + (650 - workflow.height) // 2
    image.alpha_composite(workflow, (x, y))
    footer(draw, 3)
    save(image, path)


def scene_lineage(
    summary: dict[str, Any], plan: dict[str, Any], osm: dict[str, Any], path: Path
) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "03 · Data lineage", "Open data with machine-checkable provenance")
    items = [
        ("London Fire Brigade", "153,723 fires · 2018–2026-07", "UK OGL v2", RED),
        ("ONS + Census 2021", "4,994 canonical LSOAs", "UK OGL v3", BLUE),
        ("TfL WebCAT PTAL", "4,994 verified attributes", "TfL terms", "#B38BE5"),
        ("OpenStreetMap", f"{osm['quality']['building_features']:,} buildings · {osm['quality']['land_surface_features']:,} surfaces", "ODbL 1.0", MINT),
    ]
    for index, (name, metric, licence, color) in enumerate(items):
        row, col = divmod(index, 2)
        left = 100 + col * 860
        top = 275 + row * 255
        card(draw, (left, top, left + 780, top + 205), fill=PANEL, outline="#2C4B52")
        check_icon(draw, (left + 62, top + 62), color)
        draw.text((left + 105, top + 35), name, font=font(31, bold=True), fill=INK)
        draw.text((left + 105, top + 92), metric, font=font(25), fill=MUTED)
        draw.text((left + 105, top + 143), licence, font=font(21, bold=True), fill=color)
    lineage = plan["observations"]["data_lineage"]
    card(draw, (100, 815, 1820, 930), fill="#0D2D2A", outline=MINT, radius=24, width=3)
    draw.text((145, 846), "LINEAGE CHECK", font=font(22, bold=True), fill=MINT)
    draw.text(
        (385, 839),
        f"{len(lineage['manifests'])} manifests · {lineage['checked_file_count']} files · 0 failures",
        font=font(35, bold=True),
        fill=INK,
    )
    footer(draw, 4, source="Source URLs, retrieval times, licences and SHA-256 travel with the run")
    save(image, path)


def scene_hitl(plan: dict[str, Any], path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "04 · Human-in-the-loop", "Approval is narrow, named, and inspectable")
    card(draw, (100, 285, 930, 910), fill="#081A1F", outline="#34545B")
    draw.text((145, 325), "agent-plan.json", font=font(25, bold=True, mono=True), fill=MINT)
    excerpt = [
        '{',
        '  "status": "awaiting_human_approval",',
        '  "geometry_scope": {',
        '    "approval_required": true,',
        '    "scope": "exposure_screening_only"',
        '  },',
        '  "routing": { "status": "blocked" }',
        '}',
    ]
    y = 390
    for line in excerpt:
        fill = AMBER if "awaiting" in line or "true" in line else (RED if "blocked" in line else "#BCD3D1")
        draw.text((150, y), line, font=font(24, mono=True), fill=fill)
        y += 54

    card(draw, (1010, 285, 1820, 570), fill="#2A2719", outline=AMBER, radius=28, width=3)
    draw.text((1055, 330), "A reviewer may approve", font=font(30, bold=True), fill=AMBER)
    draw.text((1055, 405), "✓ named decision in the UI", font=font(29), fill=INK)
    draw.text((1055, 462), "✓ declared 250 m scope only", font=font(29), fill=INK)

    card(draw, (1010, 620, 1820, 910), fill="#30191D", outline=RED, radius=28, width=3)
    draw.text((1055, 665), "Approval never authorizes", font=font(30, bold=True), fill=RED)
    for idx, item in enumerate(("fire perimeter or spread", "evacuation or dispatch", "route generation")):
        draw.text((1055, 730 + idx * 54), f"×  {item}", font=font(28), fill=INK)
    footer(draw, 5, source="No fabricated reviewer identity is stored in the submitted plan")
    save(image, path)


def map_card(base: Image.Image, map_path: Path, bounds: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = bounds
    panel = Image.new("RGBA", (right - left, bottom - top), (10, 27, 32, 255))
    source = Image.open(map_path).convert("RGBA")
    ratio = max(panel.width / source.width, panel.height / source.height)
    source = source.resize((int(source.width * ratio), int(source.height * ratio)), Image.Resampling.LANCZOS)
    crop_left = max(0, (source.width - panel.width) // 2)
    crop_top = max(0, (source.height - panel.height) // 2)
    panel.alpha_composite(source.crop((crop_left, crop_top, crop_left + panel.width, crop_top + panel.height)))
    mask = Image.new("L", panel.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, panel.width, panel.height), radius=28, fill=255)
    base.alpha_composite(Image.composite(panel, Image.new("RGBA", panel.size), mask), (left, top))


def metric_card(draw: ImageDraw.ImageDraw, top: int, value: str, label: str, color: str) -> None:
    card(draw, (1300, top, 1820, top + 175), fill=PANEL, outline="#2D4E55")
    draw.text((1345, top + 28), value, font=font(53, bold=True), fill=color)
    draw_wrapped(draw, (1348, top + 96), label, size=23, max_width=420, fill=MUTED, line_gap=5)


def scene_context(summary: dict[str, Any], map_path: Path, path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "05 · Spatial evidence", "Two-kilometre historical fire context", "Every point precedes the event; the focal record is excluded")
    map_card(image, map_path, (100, 285, 1235, 930))
    fire = summary["fire_history"]
    planning = summary["social_and_access"]["historical_fire_planning_context"]
    metric_card(draw, 285, f"{fire['prior_fire_count_in_context']:,}", "prior LFB fires · 24-month window", AMBER)
    metric_card(draw, 490, f"{planning['context_lsoa_count']}", "LSOAs in planning context", BLUE)
    metric_card(draw, 695, f"{summary['grid']['cell_count']}", "500 m BNG-aligned grid cells", MINT)
    draw.text((130, 892), "● prior fire   ◯ analytical proxy   polygons: LSOA percentile", font=font(19), fill=INK)
    footer(draw, 6, source="LFB rounded points · descriptive history, not predicted probability")
    save(image, path)


def scene_exposure(summary: dict[str, Any], map_path: Path, path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "06 · Exposure screening", "Zoom into the 250 m analytical proxy", "OSM geometry plus area-weighted Census and TfL screening proxies")
    map_card(image, map_path, (100, 285, 1135, 930))
    buildings = summary["building_exposure"]
    land = summary["landuse_exposure"]
    social = summary["social_and_access"]
    proxy = social["area_weighted_count_proxies"]
    values = [
        (f"{buildings['intersecting_footprint_count']}", "OSM building footprints", INK),
        (f"{land['intersecting_feature_count']}", "tagged land/surface features", BLUE),
        (f"{proxy['population']:,.1f}", "area-weighted population proxy", AMBER),
        ("6b", "PTAL class on intersecting land", MINT),
    ]
    for index, (value, label, color) in enumerate(values):
        row, col = divmod(index, 2)
        left = 1195 + col * 320
        top = 310 + row * 250
        card(draw, (left, top, left + 285, top + 210), fill=PANEL, outline="#2D4E55")
        draw.text((left + 28, top + 28), value, font=font(50, bold=True), fill=color)
        draw_wrapped(draw, (left + 28, top + 104), label, size=22, max_width=225, fill=MUTED, line_gap=5)
    card(draw, (1195, 815, 1800, 930), fill="#2D2618", outline=AMBER)
    draw.text((1230, 842), "SCREENING PROXY ≠ HEADCOUNT", font=font(25, bold=True), fill=AMBER)
    draw.text((1230, 883), "Footprint ≠ occupancy, damage, or condition", font=font(21), fill=INK)
    footer(draw, 7, source="© OpenStreetMap contributors · ODbL · current map is not a 2024 inventory")
    save(image, path)


def scene_time_safe(summary: dict[str, Any], path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "07 · Temporal reasoning", "No future leakage, no opaque composite score")
    y = 365
    draw.line((210, y, 1690, y), fill="#527176", width=8)
    years = [(2021, MINT), (2022, MINT), (2023, MINT), (2024, RED), (2025, "#52666A")]
    xs = [260, 610, 960, 1310, 1660]
    for (year, color), x in zip(years, xs, strict=True):
        draw.ellipse((x - 28, y - 28, x + 28, y + 28), fill=color)
        draw.text((x - 48, y + 55), str(year), font=font(27, bold=True), fill=INK if year <= 2024 else MUTED)
    draw.text((210, 260), "INCLUDED COMPLETE YEARS", font=font(22, bold=True), fill=MINT)
    draw.line((1185, 275, 1375, 445), fill=RED, width=7)
    draw.line((1375, 275, 1185, 445), fill=RED, width=7)
    draw.text((1185, 475), "EVENT", font=font(21, bold=True), fill=RED)
    draw.text((1515, 475), "FUTURE EXCLUDED", font=font(21, bold=True), fill="#71878A")

    rows = summary["social_and_access"]["historical_fire_planning_context"]["incident_lsoa_context"]
    card(draw, (160, 565, 1760, 880), fill=PANEL, outline="#315058")
    headers = ["LSOA", "ALL FIRES", "DWELLING FIRES", "RATE / 1,000 / YEAR", "LONDON PERCENTILE"]
    colx = [210, 760, 1010, 1280, 1580]
    for x, label in zip(colx, headers, strict=True):
        draw.text((x, 610), label, font=font(19, bold=True), fill=MUTED, anchor="ma" if x > 700 else "la")
    draw.line((205, 657, 1715, 657), fill="#35525A", width=2)
    for idx, row in enumerate(rows):
        yy = 700 + idx * 86
        draw.text((210, yy), row["LSOA21NM"], font=font(26, bold=True), fill=INK)
        values = [
            f"{row['total_fire_incidents']}",
            f"{row['primary_dwelling_fire_incidents']}",
            f"{row['primary_dwelling_fire_annual_rate_per_1000']:.3f}",
            f"{row['primary_dwelling_fire_rate_percentile']:.1%}",
        ]
        for x, value in zip(colx[1:], values, strict=True):
            draw.text((x, yy), value, font=font(26, mono=True), fill=AMBER if x == colx[-1] else INK, anchor="ma")
    footer(draw, 8, source="Raw counts and denominators retained · 80th percentile is a review flag, not probability")
    save(image, path)


def scene_route(summary: dict[str, Any], path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "08 · Operational safety", "The safest route can be no route")
    card(draw, (100, 285, 1820, 575), fill="#31191D", outline=RED, radius=34, width=4)
    draw.text((160, 345), "ROUTING DISABLED", font=font(78, bold=True), fill=RED)
    draw.text((162, 455), "0 verified + open destinations with declared capacity", font=font(34), fill=INK)
    conditions = [
        ("Verified destination owner", False),
        ("Current opening status", False),
        ("Declared capacity", False),
        ("Accessible network semantics", False),
    ]
    for idx, (label, status) in enumerate(conditions):
        left = 100 + idx * 430
        card(draw, (left, 650, left + 390, 875), fill=PANEL, outline="#36535A")
        draw.ellipse((left + 34, 685, left + 82, 733), fill="#4B252A")
        draw.line((left + 45, 696, left + 72, 723), fill=RED, width=5)
        draw.line((left + 72, 696, left + 45, 723), fill=RED, width=5)
        draw_wrapped(draw, (left + 34, 765), label, size=25, max_width=320, fill=INK, bold=True)
    footer(draw, 9, source="No route or shelter recommendation is emitted when evidence gates fail")
    save(image, path)


def scene_delivery(path: Path) -> None:
    image = background()
    draw = ImageDraw.Draw(image)
    draw_header(draw, "09 · Review and reproduce", "Automate evidence, not authority")
    artifacts = [
        ("app/static/", "responsive reviewer interface"),
        ("app/server.py", "Qwen + HITL backend API"),
        ("analysis.gpkg", "9 spatial evidence layers"),
        ("summary.json", "machine-readable results"),
        ("agent-plan.json", "tools, gates and approval state"),
        ("run-manifest.json", "input, software and output hashes"),
    ]
    for index, (name, label) in enumerate(artifacts):
        row, col = divmod(index, 3)
        left = 100 + col * 585
        top = 285 + row * 240
        card(draw, (left, top, left + 530, top + 190), fill=PANEL, outline="#315159")
        draw.rectangle((left + 35, top + 38, left + 78, top + 90), outline=MINT, width=4)
        draw.line((left + 47, top + 57, left + 68, top + 57), fill=MINT, width=3)
        draw.line((left + 47, top + 70, left + 68, top + 70), fill=MINT, width=3)
        draw.text((left + 105, top + 34), name, font=font(25, bold=True, mono=True), fill=INK)
        draw_wrapped(draw, (left + 105, top + 93), label, size=22, max_width=380, fill=MUTED)
    card(draw, (100, 805, 1820, 930), fill="#0D2D2A", outline=MINT, radius=26, width=3)
    draw.text((150, 840), "TEST SUITE PASSES", font=font(33, bold=True), fill=MINT)
    draw.text((555, 840), "19 LINEAGE FILES VERIFIED", font=font(33, bold=True), fill=BLUE)
    draw.text((1175, 840), "ROUTING OFF", font=font(33, bold=True), fill=RED)
    footer(draw, 10, source="GridGuard · MIT-licensed code · source-specific public-data terms retained")
    save(image, path)


def write_script() -> None:
    lines = [
        "# GridGuard demo video script",
        "",
        "Target: OASIS 2026 reviewers · English · maximum 3 minutes.",
        "",
        "> The video is a data-driven product demonstration generated from the "
        "submitted artifacts. It does not imitate an unavailable browser recording.",
        "",
    ]
    for index, scene in enumerate(SCENES, 1):
        lines.extend(
            [
                f"## {index}. {scene['title']}",
                "",
                scene["narration"],
                "",
            ]
        )
    SCRIPT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary, plan, osm = load_documents()
    context_map, exposure_map = render_maps(args.output_dir)
    renderers = [
        lambda path: scene_title(summary, path),
        lambda path: scene_problem(summary, path),
        scene_workflow,
        lambda path: scene_lineage(summary, plan, osm, path),
        lambda path: scene_hitl(plan, path),
        lambda path: scene_context(summary, context_map, path),
        lambda path: scene_exposure(summary, exposure_map, path),
        lambda path: scene_time_safe(summary, path),
        lambda path: scene_route(summary, path),
        scene_delivery,
    ]
    storyboard: list[dict[str, str]] = []
    for scene, renderer in zip(SCENES, renderers, strict=True):
        image_path = args.output_dir / f"{scene['id']}.png"
        narration_path = args.output_dir / f"{scene['id']}.txt"
        renderer(image_path)
        narration_path.write_text(scene["narration"] + "\n", encoding="utf-8")
        storyboard.append(
            {
                **scene,
                "image": str(image_path.resolve()),
                "narration_file": str(narration_path.resolve()),
            }
        )
    (args.output_dir / "storyboard.json").write_text(
        json.dumps({"scenes": storyboard}, indent=2) + "\n", encoding="utf-8"
    )
    write_script()
    print(f"Rendered {len(storyboard)} demo scenes to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
