#!/usr/bin/env python3
"""Editable, end-to-end GridGuard architecture diagrams (alternatives A and C)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission/acm/figures/overall_architecture"
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp/pdfs/matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / "tmp/architecture-cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

INK = "#213846"
MUTED = "#536773"
BLUE = "#226B99"
TEAL = "#187F77"
AMBER = "#AB700A"
ORANGE = "#BC5A3C"
PURPLE = "#6A58A1"
GRAY = "#687C88"
PALES = {BLUE: "#EFF6FB", TEAL: "#EEF8F5", AMBER: "#FEF7E8", ORANGE: "#FCF2ED", PURPLE: "#F4F1FA", GRAY: "#F4F6F7"}


class Figure:
    def __init__(self, height: int):
        self.width, self.height = 1280, height
        plt.rcParams.update({"font.family": "DejaVu Sans", "svg.fonttype": "none", "font.size": 11.2})
        self.fig = plt.figure(figsize=(12.8, height / 100), facecolor="white")
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set(xlim=(0, self.width), ylim=(height, 0))
        self.ax.axis("off")
        self.text_bounds = []

    def rect(self, x, y, w, h, color=GRAY, fill="white", radius=5, lw=.95, z=1):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                         facecolor=fill, edgecolor=color, linewidth=lw, zorder=z))

    def text(self, x, y, text, *, size=11.2, color=INK, bold=False, align="left", va="center", box=None):
        item = self.ax.text(x, y, text, fontsize=size, color=color, weight="bold" if bold else "normal",
                            ha=align, va=va, linespacing=1.23, zorder=6)
        if box:
            self.text_bounds.append((item, box))
        return item

    def group(self, x, y, w, h, title, color):
        self.rect(x, y, w, h, color, PALES[color], lw=1.1)
        self.text(x + 13, y + 21, title, bold=True, size=12.2, color=color,
                  box=(x + 8, y + 4, w - 16, 34))
        self.ax.plot([x+12, x+w-12], [y+40, y+40], color=color, linewidth=.65, alpha=.3, zorder=2)

    def node(self, x, y, w, h, title, body="", *, color=GRAY, title_size=11.6, body_size=11.1, fill="white"):
        self.rect(x, y, w, h, color, fill, lw=.75)
        if body:
            self.text(x+w/2, y+20, title, align="center", size=title_size, bold=True,
                      box=(x+9,y+5,w-18,31))
            self.text(x+w/2, y+35+(h-39)/2, body, align="center", size=body_size,
                      box=(x+9,y+33,w-18,h-37))
        else:
            self.text(x+w/2,y+h/2,title,align="center",size=title_size,bold=True,
                      box=(x+8,y+5,w-16,h-10))

    def arrow(self, pts, *, color=INK, dashed=False, double=False, label=None, label_at=None):
        if len(pts) == 2:
            self.ax.add_patch(FancyArrowPatch(pts[0],pts[1],arrowstyle="<|-|>" if double else "-|>",
                mutation_scale=10,linewidth=1.05,color=color,linestyle=(0,(4,3)) if dashed else "-",zorder=4,
                shrinkA=1,shrinkB=1))
        else:
            xs,ys=zip(*pts)
            self.ax.plot(xs,ys,color=color,lw=1.05,ls=(0,(4,3)) if dashed else "-",zorder=4)
            a,b=pts[-2:]
            dx,dy=b[0]-a[0],b[1]-a[1]
            norm=(dx*dx+dy*dy)**.5
            start=(b[0]-dx/norm*7,b[1]-dy/norm*7)
            self.ax.add_patch(FancyArrowPatch(start,b,arrowstyle="-|>",mutation_scale=10,lw=1.05,color=color,zorder=4,shrinkB=1))
        if label:
            loc=label_at or ((pts[0][0]+pts[-1][0])/2,(pts[0][1]+pts[-1][1])/2-11)
            t=self.text(*loc,label,size=10.2,color=color,align="center")
            t.set_bbox({"facecolor":"white","edgecolor":"none","pad":1.1})

    def save(self, stem):
        OUT.mkdir(parents=True, exist_ok=True)
        self.fig.canvas.draw()
        renderer=self.fig.canvas.get_renderer()
        errors=[]
        for item,(x,y,w,h) in self.text_bounds:
            bb=item.get_window_extent(renderer).transformed(self.ax.transData.inverted())
            low_y,high_y=sorted((bb.y0,bb.y1))
            if bb.x0<x-.6 or bb.x1>x+w+.6 or low_y<y-.6 or high_y>y+h+.6:
                errors.append(f"{item.get_text()!r}: text=({bb.x0:.1f},{low_y:.1f},{bb.x1:.1f},{high_y:.1f}) box=({x},{y},{x+w},{y+h})")
        if errors:
            raise ValueError("Text does not fit:\n"+"\n".join(errors))
        for extension in ("png","svg"):
            path=OUT/f"{stem}.{extension}"
            self.fig.savefig(path,dpi=300,facecolor="white")
            print(path)
        plt.close(self.fig)


def candidate_a():
    d=Figure(770)
    d.node(222,18,760,59,"Target area and replay scenario", "Somerset House, London  |  1 km² AOI  |  16 cells of 250 m × 250 m",color=BLUE)
    d.arrow([(337,77),(337,104)],color=BLUE)

    d.group(18,104,182,416,"Data inputs",GRAY)
    d.node(30,153,158,111,"Published data", "LFB fire history\nONS Census / TfL\nOSM buildings\nand land surfaces",body_size=10.5)
    d.node(30,278,158,75,"Local case data", "Road network\nHousing values",body_size=10.5)
    d.node(30,367,158,140,"Exercise inputs", "Soil / hazards\nHub capacities\nResources\nCritical assets",body_size=10.5)

    d.group(222,104,230,416,"1  Spatial context",BLUE)
    d.node(235,153,204,91,"Acquire and align", "Check / repair geometry\nTime filter / EPSG:27700",color=BLUE,body_size=10.6)
    d.node(235,258,204,140,"Feature layers", "Soil properties\nBuildings / materials\nPopulation / economy\nTransport / fire history",color=BLUE)
    d.node(235,412,204,95,"Spatial toolbox", "Clip / join / area weights\nDensities / road graph",color=BLUE,body_size=10.4)
    d.arrow([(337,244),(337,258)],color=BLUE)
    d.arrow([(337,398),(337,412)],color=BLUE)

    d.group(476,104,236,416,"2  Vulnerability",TEAL)
    d.node(489,153,210,102,"Physical hazards", "Fire / flood\nEarthquake / storm",color=TEAL)
    d.node(489,270,210,117,"Social and access", "Social vulnerability\nEvacuation resistance\nRescue-access gaps",color=TEAL)
    d.node(489,419,210,88,"Composite profile", "Cell scores + area score\nWeighted P, S, E, R",color=TEAL)
    d.arrow([(489,206),(482,206),(482,405),(560,405),(560,419)],color=TEAL)
    d.arrow([(628,387),(628,419)],color=TEAL)

    d.group(736,104,246,170,"3  Human decision",AMBER)
    d.node(749,153,220,108,"Review and approve", "People / Assets / Access\nPriority asset + tolerance\nReviewer / time / note",color=AMBER,body_size=10.8)
    d.group(736,310,246,210,"4  Response planning",ORANGE)
    d.node(749,359,220,52,"Priority ranking\n+ response Level 1–4",color=ORANGE,title_size=10.5)
    d.node(749,431,104,76,"Routing", "Road risk\nHub capacity",color=ORANGE,body_size=9.6,title_size=10.7)
    d.node(865,431,104,76,"Allocation", "Resources\nFacilities",color=ORANGE,body_size=9.3,title_size=10.5)
    d.arrow([(801,411),(801,431)],color=ORANGE)
    d.arrow([(917,411),(917,431)],color=ORANGE)
    d.arrow([(859,274),(859,310)],color=AMBER)

    d.group(1006,104,256,416,"Results and delivery",PURPLE)
    d.node(1019,153,230,113,"Interactive map", "Vulnerability layers\nRoutes / hubs / facilities\nInspect and compare",color=PURPLE)
    d.node(1019,282,230,88,"Response plan", "Level 1–4 action guide\nRouting and resource tables",color=PURPLE,body_size=10.5)
    d.node(1019,386,230,121,"Reproducible outputs", "Workflow + plan JSON\nGeoJSON / GeoPackage\nInput-output hash manifest",color=PURPLE,body_size=10.4)

    d.arrow([(200,328),(222,328)])
    d.arrow([(452,328),(476,328)])
    d.arrow([(712,463),(724,463),(724,209),(736,209)],color=TEAL)
    d.arrow([(724,385),(736,385)],color=TEAL)
    d.arrow([(982,472),(1006,472)],color=ORANGE)

    d.node(222,563,760,58,"Python backend: stage execution and isolated session state",
           "Context  |  assessment  |  approved choices  |  run metadata",color=GRAY,title_size=11.3,body_size=10.8,fill=PALES[GRAY])
    for x in (337,594,859):
        d.arrow([(x,520),(x,563)],color=GRAY,label="store",label_at=(x+20,542))

    d.node(476,661,236,74,"9 read-only tools", "Context / assessment / plan\nEvidence / lineage / artifacts",color=BLUE,body_size=10.1)
    d.node(736,661,246,74,"Qwen3.8-Max agent", "Tool selection + JSON\nGrounded explanations",color=BLUE,body_size=10.1)
    d.node(1006,661,256,74,"Browser interface", "Run stages / chat / map\nReview and submit choices",color=AMBER,body_size=10.1)
    d.arrow([(594,621),(594,661)],color=BLUE,dashed=True,double=True)
    d.arrow([(712,698),(736,698)],color=BLUE,dashed=True,double=True)
    d.arrow([(982,698),(1006,698)],color=BLUE,dashed=True,double=True)
    d.arrow([(1006,677),(994,677),(994,290),(938,290),(938,274)],color=AMBER,dashed=True)
    d.arrow([(1134,661),(1134,520)],color=PURPLE,dashed=True,double=True,label="display",label_at=(1159,590))
    d.text(18,584,"Application runtime",size=11.2,bold=True,color=GRAY)
    d.text(18,622,"Stateful stage execution\nand tool-based explanation",size=10.5,color=MUTED)
    d.arrow([(22,696),(56,696)],color=INK)
    d.text(66,696,"Data and planning flow",size=10.3)
    d.arrow([(22,726),(56,726)],color=BLUE,dashed=True)
    d.text(66,726,"Read / explain / review",size=10.3)
    d.save("figure1_overall_a")


def candidate_c():
    d=Figure(838)
    d.node(18,18,380,75,"Browser interface", "Stage controls  |  maps  |  choices  |  chat",color=AMBER,body_size=10.5)
    d.node(450,18,380,75,"Qwen3.8-Max agent", "Choose tools → read JSON → explain",color=BLUE,body_size=10.5)
    d.node(880,18,382,75,"9 read-only tools", "Context / assessment / plan / evidence / lineage",color=BLUE,body_size=10.5)
    d.arrow([(398,56),(450,56)],color=BLUE,dashed=True,double=True)
    d.arrow([(830,56),(880,56)],color=BLUE,dashed=True,double=True)
    d.node(18,129,380,64,"Python HTTP backend", "Stage API  |  decision gate  |  chat",color=GRAY,body_size=10.7)
    d.node(450,129,812,64,"Session state and artifact access", "Context  |  assessment  |  human decision  |  plan metadata  |  output files",color=GRAY,body_size=11.0,fill=PALES[GRAY])
    d.arrow([(208,93),(208,129)],color=AMBER,double=True)
    d.arrow([(398,160),(450,160)],color=GRAY,double=True)
    d.arrow([(1071,93),(1071,129)],color=BLUE,dashed=True,double=True)

    d.group(18,244,254,410,"Inputs and scenario",GRAY)
    d.node(31,293,228,69,"London target", "1 km² AOI · 16 × 250 m cells",body_size=10.4)
    d.node(31,376,228,108,"Evidence sources", "LFB / ONS Census / TfL\nOSM buildings / surfaces\nLocal roads and housing",body_size=10.9)
    d.node(31,498,228,142,"Exercise configuration", "Soil / hazard intensity\nHub capacity / access\nResources / critical assets",body_size=10.5)

    d.group(298,244,286,410,"1  Spatial context",BLUE)
    d.node(311,293,260,97,"Validation and alignment", "Schema / time / geometry\nRepair → EPSG:27700 → grid",color=BLUE,body_size=10.7)
    d.node(311,405,260,108,"Feature construction", "Soil / buildings / materials\nPopulation / economy / access\nPre-event fire context",color=BLUE,body_size=10.7)
    d.node(311,528,260,112,"Spatial computation tools", "Intersect / clip / area weighting\nDensities / distances / graph\nGeoPandas + NetworkX",color=BLUE,body_size=10.8)
    d.arrow([(441,390),(441,405)],color=BLUE)
    d.arrow([(441,513),(441,528)],color=BLUE)

    d.group(610,244,314,236,"2  Multi-hazard assessment",TEAL)
    d.node(623,293,288,77,"Physical vulnerability", "Fire / flood / earthquake / storm",color=TEAL,body_size=11.1)
    d.node(623,383,288,55,"Social / evacuation / rescue access",color=TEAL,title_size=10.3)
    d.text(767,459,"Composite cell / area scores",align="center",size=10.9,bold=True,color=TEAL,
           box=(623,442,288,31))

    d.group(950,244,312,236,"3  Human decision",AMBER)
    d.node(963,293,286,76,"Set the planning objective", "Protect people / assets / access",color=AMBER,body_size=10.9)
    d.node(963,383,286,82,"Confirm planning choices", "Priority asset + risk tolerance\nReviewer / approval time / note",color=AMBER,body_size=10.7)

    d.group(610,520,652,134,"4  Response planning",ORANGE)
    d.node(623,570,192,70,"Priority + level", "Rank cells / Level 1–4",color=ORANGE,title_size=10.1,body_size=10.2)
    d.node(838,570,192,70,"Routing and hubs", "Road risk / hub capacity",color=ORANGE,title_size=10.1,body_size=10.0)
    d.node(1053,570,196,70,"Resources + facilities", "Inventory / asset actions",color=ORANGE,title_size=10.3,body_size=9.7)
    d.arrow([(815,605),(838,605)],color=ORANGE)
    d.arrow([(826,605),(826,552),(1151,552),(1151,570)],color=ORANGE)
    d.arrow([(272,450),(298,450)])
    d.arrow([(584,340),(610,340)],color=TEAL)
    d.arrow([(924,340),(950,340)],color=TEAL)
    d.arrow([(767,480),(767,520)],color=TEAL)
    d.arrow([(1106,480),(1106,520)],color=AMBER)
    d.arrow([(584,605),(610,605)],color=BLUE)

    d.arrow([(208,193),(208,218),(441,218),(441,244)],color=GRAY)
    d.arrow([(767,193),(767,244)],color=GRAY,double=True)
    d.arrow([(1106,193),(1106,244)],color=GRAY,double=True)
    d.text(936,218,"stage results and decisions",size=9.8,color=GRAY,align="center")

    d.group(18,704,1244,116,"Outputs and review",PURPLE)
    d.node(31,753,286,54,"Interactive map\nRisk / routes / hubs / assets",color=PURPLE,title_size=10.7)
    d.node(340,753,286,54,"Action guide and plan\nLevel 1–4 / resource tables",color=PURPLE,title_size=10.7)
    d.node(649,753,286,54,"Spatial data exports\nGeoJSON / ten-layer GeoPackage",color=PURPLE,title_size=10.2)
    d.node(958,753,291,54,"Auditable run package\nResult JSON + hash manifest",color=PURPLE,title_size=10.7)
    d.arrow([(936,654),(936,704)],color=PURPLE)
    d.text(944,682,"generate outputs",size=10,color=PURPLE)
    d.save("figure1_overall_c")


if __name__ == "__main__":
    candidate_a()
    candidate_c()
