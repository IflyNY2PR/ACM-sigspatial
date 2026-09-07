#!/usr/bin/env python3
"""Render a portable, basemap-free GridGuard evidence dashboard.

The result is one HTML file with embedded GeoJSON and dependency-free SVG map
controls.  It deliberately avoids remote tiles, API keys and CDN JavaScript so
the review artifact remains usable offline.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "lfb-136884-17082024"

LAYER_SPECS: list[dict[str, Any]] = [
    {
        "id": "analysis_context",
        "label": "2 km analysis context",
        "fields": ["incident_id", "context_buffer_m"],
        "simplify": 0.000015,
        "default": True,
    },
    {
        "id": "lsoa_fire_planning_context",
        "label": "LSOA historical planning context",
        "fields": [
            "LSOA21CD",
            "LSOA21NM",
            "fire_context_start_year",
            "fire_context_end_year",
            "total_fire_incidents",
            "primary_dwelling_fire_incidents",
            "all_fire_density_per_km2_year",
            "all_fire_density_percentile",
            "primary_dwelling_fire_annual_rate_per_1000",
            "primary_dwelling_fire_rate_percentile",
            "older_65_plus_share_percentile",
            "disabled_share_percentile",
            "no_car_households_share_percentile",
            "high_fire_and_any_vulnerability_context_flag",
        ],
        "simplify": 0.00001,
        "default": True,
    },
    {
        "id": "grid",
        "label": "500 m BNG grid",
        "fields": [
            "grid_id",
            "grid_size_m",
            "context_overlap_share",
            "incident_overlap_share",
        ],
        "simplify": None,
        "default": True,
    },
    {
        "id": "building_footprints",
        "label": "Intersecting building footprints",
        "fields": [
            "osm_type",
            "osm_id",
            "building",
            "name",
            "source_area_m2",
            "overlap_area_m2",
            "overlap_share",
        ],
        "simplify": 0.000002,
        "default": True,
    },
    {
        "id": "landuse_overlap",
        "label": "Land-use overlaps",
        "fields": [
            "osm_type",
            "osm_id",
            "fclass",
            "name",
            "source_area_m2",
            "overlap_area_m2",
            "overlap_share",
        ],
        "simplify": 0.000002,
        "default": False,
    },
    {
        "id": "historical_lfb_fires",
        "label": "LFB fires before the incident",
        "fields": [
            "incident_number",
            "date_of_call",
            "fire_class",
            "property_category",
            "inside_analysis_polygon",
            "distance_to_analysis_polygon_m",
        ],
        "simplify": None,
        "default": True,
    },
    {
        "id": "incident",
        "label": "Incident analysis proxy",
        "fields": [
            "incident_id",
            "title",
            "hazard_type",
            "geometry_basis",
            "proxy_buffer_radius_m",
        ],
        "simplify": None,
        "default": True,
    },
    {
        "id": "response_site_candidates",
        "label": "Verified response sites",
        "fields": [
            "site_id",
            "name",
            "site_type",
            "status",
            "declared_capacity",
            "distance_to_incident_m",
        ],
        "simplify": None,
        "default": True,
    },
]


def empty_feature_collection() -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": []}


def frame_to_geojson(
    frame: gpd.GeoDataFrame | None,
    *,
    fields: list[str],
    simplify: float | None,
) -> dict[str, Any]:
    if frame is None or frame.empty:
        return empty_feature_collection()
    selected_fields = [field for field in fields if field in frame.columns]
    display = frame[[*selected_fields, "geometry"]].copy().to_crs(4326)
    if simplify:
        display.geometry = display.geometry.simplify(
            simplify, preserve_topology=True
        )
    return json.loads(display.to_json(drop_id=True))


def write_dashboard(
    summary: dict[str, Any],
    frames: dict[str, gpd.GeoDataFrame],
    output: Path,
) -> None:
    layers: list[dict[str, Any]] = []
    for spec in LAYER_SPECS:
        geojson = frame_to_geojson(
            frames.get(spec["id"]),
            fields=spec["fields"],
            simplify=spec["simplify"],
        )
        layers.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "default": spec["default"],
                "count": len(geojson["features"]),
                "data": geojson,
            }
        )
    payload = json.dumps(
        {"summary": summary, "layers": layers},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = HTML_TEMPLATE.replace("__GRIDGUARD_PAYLOAD__", payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.tmp")
    temporary.write_text(html, encoding="utf-8")
    os.replace(temporary, output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    summary_path = args.output_dir / "summary.json"
    analysis_path = args.output_dir / "analysis.gpkg"
    if not summary_path.is_file() or not analysis_path.is_file():
        parser.error("Output directory must contain summary.json and analysis.gpkg")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    available = set(gpd.list_layers(analysis_path)["name"])
    frames = {
        spec["id"]: gpd.read_file(analysis_path, layer=spec["id"])
        for spec in LAYER_SPECS
        if spec["id"] in available
    }
    output = args.output_dir / "dashboard.html"
    write_dashboard(summary, frames, output)
    print(f"Wrote {output}")
    return 0


HTML_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>GridGuard · Fire Evidence Console</title>
  <style>
    :root {
      --ink: #eaf5f3; --muted: #92aaa8; --panel: #0d1c20; --panel-2: #10252a;
      --line: rgba(181, 222, 215, .16); --mint: #70f0c8; --amber: #ffbd59;
      --red: #ff5465; --blue: #67b7d1; --shadow: 0 18px 60px rgba(0,0,0,.34);
    }
    * { box-sizing: border-box; }
    html, body { height: 100%; margin: 0; background: #071216; color: var(--ink); }
    body { font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; overflow: hidden; }
    button, input { font: inherit; }
    .shell { display: grid; grid-template-rows: 64px 1fr; height: 100%; }
    header { display:flex; align-items:center; justify-content:space-between; padding:0 24px; border-bottom:1px solid var(--line); background:rgba(7,18,22,.96); z-index:5; }
    .brand { display:flex; align-items:center; gap:12px; font-weight:760; letter-spacing:-.02em; }
    .mark { width:30px; height:30px; border:1px solid var(--mint); border-radius:8px; display:grid; place-items:center; color:var(--mint); box-shadow:inset 0 0 22px rgba(112,240,200,.1); }
    .brand small { display:block; color:var(--muted); font-size:10px; letter-spacing:.16em; margin-top:2px; font-weight:600; }
    .statuses { display:flex; align-items:center; gap:8px; }
    .pill { border:1px solid var(--line); border-radius:99px; padding:7px 10px; font-size:11px; letter-spacing:.08em; font-weight:750; }
    .pill.amber { color:var(--amber); border-color:rgba(255,189,89,.42); background:rgba(255,189,89,.07); }
    .pill.red { color:#ff8793; border-color:rgba(255,84,101,.42); background:rgba(255,84,101,.08); }
    main { min-height:0; display:grid; grid-template-columns:380px minmax(0,1fr); }
    aside { min-height:0; overflow:auto; padding:26px 24px 32px; border-right:1px solid var(--line); background:linear-gradient(180deg,#0d1d21,#09171b); }
    .eyebrow { color:var(--mint); font-size:11px; letter-spacing:.15em; font-weight:760; margin-bottom:9px; }
    h1 { font-size:25px; line-height:1.14; letter-spacing:-.035em; margin:0 0 9px; }
    .subtitle { color:var(--muted); font-size:13px; line-height:1.55; margin:0 0 18px; }
    .gate { padding:13px 14px; border:1px solid rgba(255,189,89,.3); border-left:3px solid var(--amber); background:rgba(255,189,89,.065); border-radius:8px; font-size:12px; line-height:1.55; }
    .gate b { color:var(--amber); display:block; letter-spacing:.04em; margin-bottom:3px; }
    .metrics { display:grid; grid-template-columns:repeat(2,1fr); gap:9px; margin:18px 0; }
    .metric { padding:12px; border-radius:9px; border:1px solid var(--line); background:rgba(18,43,48,.62); }
    .metric strong { display:block; font-size:22px; letter-spacing:-.04em; }
    .metric span { color:var(--muted); font-size:10px; line-height:1.3; display:block; margin-top:3px; }
    .section { border-top:1px solid var(--line); padding-top:17px; margin-top:17px; }
    .section-title { display:flex; justify-content:space-between; align-items:center; font-size:11px; font-weight:780; letter-spacing:.1em; color:#cde1de; margin:0 0 11px; }
    .section-title em { color:var(--mint); font-style:normal; font-size:10px; }
    .window { font-size:13px; line-height:1.55; }
    .window strong { color:var(--mint); }
    .method { color:var(--muted); font-size:11px; line-height:1.55; }
    .lsoa-card { margin-top:9px; border:1px solid var(--line); border-radius:8px; padding:10px 11px; background:rgba(255,255,255,.015); }
    .lsoa-card b { display:block; font-size:12px; margin-bottom:5px; }
    .lsoa-card .row { display:flex; justify-content:space-between; color:var(--muted); font-size:11px; line-height:1.65; }
    .lsoa-card .row strong { color:var(--ink); }
    .layers { display:grid; gap:6px; }
    .layer { display:flex; align-items:center; gap:9px; padding:7px 8px; border-radius:7px; cursor:pointer; font-size:12px; color:#cee0de; }
    .layer:hover { background:rgba(255,255,255,.035); }
    .layer input { accent-color:var(--mint); }
    .layer .count { margin-left:auto; color:var(--muted); font-variant-numeric:tabular-nums; }
    .map-panel { min-width:0; min-height:0; position:relative; background:#08161a; }
    .map-toolbar { position:absolute; z-index:3; top:18px; right:18px; display:flex; gap:7px; }
    .map-button { color:var(--ink); border:1px solid var(--line); background:rgba(13,31,36,.92); border-radius:8px; padding:9px 12px; cursor:pointer; box-shadow:var(--shadow); font-size:12px; }
    .map-button:hover { border-color:rgba(112,240,200,.55); }
    #map { width:100%; height:100%; display:block; touch-action:none; cursor:grab; background-color:#08161a; background-image:linear-gradient(rgba(112,240,200,.028) 1px,transparent 1px),linear-gradient(90deg,rgba(112,240,200,.028) 1px,transparent 1px); background-size:32px 32px; }
    #map.dragging { cursor:grabbing; }
    .feature { vector-effect:non-scaling-stroke; transition:opacity .15s; }
    .feature:hover { filter:brightness(1.35); }
    .tooltip { display:none; position:absolute; z-index:6; max-width:310px; pointer-events:none; padding:10px 12px; border-radius:8px; border:1px solid rgba(112,240,200,.25); background:rgba(5,16,20,.96); box-shadow:var(--shadow); color:#deeeeb; font-size:11px; white-space:pre-line; line-height:1.5; }
    .map-meta { position:absolute; left:18px; right:18px; bottom:16px; display:flex; justify-content:space-between; align-items:flex-end; gap:14px; pointer-events:none; }
    .legend, .source { border:1px solid var(--line); background:rgba(8,22,26,.91); box-shadow:var(--shadow); border-radius:9px; padding:10px 12px; font-size:10px; color:var(--muted); }
    .legend-title { color:var(--ink); margin-bottom:7px; font-weight:700; }
    .ramp { display:flex; width:160px; height:7px; border-radius:8px; overflow:hidden; margin-bottom:5px; }
    .ramp i { flex:1; }
    .source { max-width:470px; text-align:right; line-height:1.45; }
    .source strong { color:var(--amber); }
    .source a { color:var(--mint); }
    .north { position:absolute; top:20px; left:20px; color:var(--muted); font-size:10px; letter-spacing:.12em; text-align:center; pointer-events:none; }
    .north:before { content:""; display:block; width:0; height:0; margin:0 auto 5px; border-left:6px solid transparent; border-right:6px solid transparent; border-bottom:16px solid var(--mint); }
    .empty { color:var(--muted); font-size:11px; }
    noscript { position:absolute; inset:20px; z-index:10; background:#111; padding:20px; }
    @media (max-width: 820px) {
      body { overflow:auto; } .shell { height:auto; min-height:100%; } header { padding:0 14px; }
      .statuses .amber { display:none; } main { grid-template-columns:1fr; grid-template-rows:auto 70vh; }
      aside { overflow:visible; border-right:0; border-bottom:1px solid var(--line); padding:22px 18px; }
      .map-panel { min-height:560px; } .source { display:none; }
    }
  </style>
</head>
<body>
<div class="shell">
  <header>
    <div class="brand"><span class="mark">G</span><span>GridGuard<small>FIRE EVIDENCE CONSOLE</small></span></div>
    <div class="statuses"><span class="pill amber">HISTORICAL REPLAY</span><span class="pill red" id="route-pill">ROUTING OFF</span></div>
  </header>
  <main>
    <aside>
      <div class="eyebrow">OASIS 2026 · FIRE-FIRST MVP</div>
      <h1 id="incident-title">GridGuard scenario</h1>
      <p class="subtitle" id="incident-meta"></p>
      <div class="gate"><b>Human review · Analysis proxy</b><span id="geometry-gate"></span></div>
      <div class="metrics">
        <div class="metric"><strong id="m-buildings">—</strong><span>Intersecting footprints<br>Geometric exposure, not damage</span></div>
        <div class="metric"><strong id="m-history">—</strong><span>Prior fires in the area<br>Historical counts, not predictions</span></div>
        <div class="metric"><strong id="m-population">—</strong><span>Area-weighted population<br>Screening estimate</span></div>
        <div class="metric"><strong id="m-grid">—</strong><span>Fixed BNG grid<br>Reproducible spatial units</span></div>
      </div>
      <section class="section">
        <div class="section-title">Historical LSOA context <em>NO LEAKAGE</em></div>
        <div class="window" id="fire-window"></div>
        <div id="lsoa-cards"></div>
        <p class="method" id="fire-method"></p>
      </section>
      <section class="section">
        <div class="section-title">Evidence layers <em>OFFLINE SVG</em></div>
        <div class="layers" id="layer-controls"></div>
      </section>
      <section class="section">
        <div class="section-title">Human decision review <em>HITL</em></div>
        <p class="method" id="route-gate"></p>
        <p class="method">Review the evidence and assumptions here. Approving the analysis proxy does not approve an evacuation perimeter, route, or dispatch recommendation.</p>
      </section>
    </aside>
    <section class="map-panel" aria-label="GridGuard evidence map">
      <div class="map-toolbar"><button class="map-button" id="reset-view" type="button">Reset view</button></div>
      <div class="north">N</div>
      <svg id="map" viewBox="0 0 1000 760" role="img" aria-label="Somerset House fire evidence map"><g id="viewport"></g></svg>
      <div class="tooltip" id="tooltip"></div>
      <div class="map-meta">
        <div class="legend"><div class="legend-title">Annual dwelling fire rate · London percentile</div><div class="ramp"><i style="background:#235660"></i><i style="background:#33857e"></i><i style="background:#d7a642"></i><i style="background:#ef754f"></i><i style="background:#f0445a"></i></div><div style="display:flex;justify-content:space-between;width:160px"><span>Low</span><span>High</span></div></div>
        <div class="source"><strong>Basemap-free evidence view</strong><br>LFB 50 m rounded points · ONS Census 2021 / LSOA21 · TfL PTAL<br>When OSM layers are loaded: <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors · ODbL</a><br>Historical frequency is not a prediction; footprints do not show structural condition</div>
      </div>
    </section>
  </main>
</div>
<noscript>This offline map requires JavaScript. Structured results are also available in summary.json and analysis.gpkg.</noscript>
<script id="gridguard-data" type="application/json">__GRIDGUARD_PAYLOAD__</script>
<script>
(() => {
  "use strict";
  const bundle = JSON.parse(document.getElementById("gridguard-data").textContent);
  const summary = bundle.summary;
  const layers = bundle.layers;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.getElementById("map");
  const viewport = document.getElementById("viewport");
  const tooltip = document.getElementById("tooltip");
  const fmt = new Intl.NumberFormat("en-GB", {maximumFractionDigits: 1});
  const pct = value => value == null ? "—" : `${(Number(value) * 100).toFixed(1)}%`;
  const num = value => value == null ? "—" : fmt.format(Number(value));

  document.getElementById("incident-title").textContent = summary.incident.title;
  document.getElementById("incident-meta").textContent = `${summary.incident.incident_id} · ${summary.boroughs.join(" / ")} · ${summary.incident.valid_from}`;
  const basis = summary.incident.geometry_basis;
  document.getElementById("geometry-gate").textContent = basis.kind === "analytical_proxy"
    ? `${basis.buffer_radius_m} m buffer around an LFB observation point, not a measured fire perimeter or spread prediction.`
    : `Geometry basis: ${basis.kind}.`;
  document.getElementById("m-buildings").textContent = num(summary.building_exposure.intersecting_footprint_count);
  document.getElementById("m-history").textContent = num(summary.fire_history?.prior_fire_count_in_analysis_polygon);
  document.getElementById("m-population").textContent = num(summary.social_and_access.area_weighted_count_proxies.population);
  document.getElementById("m-grid").textContent = num(summary.grid.cell_count);
  const route = summary.response_sites;
  document.getElementById("route-pill").textContent = route.routing_status === "disabled" ? "ROUTING OFF" : "ROUTE GATE PASSED";
  document.getElementById("route-gate").textContent = route.routing_status === "disabled"
    ? `Routing disabled: ${route.routing_block_reason}`
    : "Site inputs meet the minimum validation checks; this prototype has not generated operational routes.";

  const planning = summary.social_and_access.historical_fire_planning_context;
  const cards = document.getElementById("lsoa-cards");
  if (planning?.available) {
    document.getElementById("fire-window").innerHTML = `<strong>${planning.start_year}–${planning.end_year}</strong> · ${planning.complete_year_count} complete years before the incident<br>${planning.context_lsoa_count} LSOAs in the context area`;
    document.getElementById("fire-method").textContent = `${planning.method} The 80th percentile is an adjustable review threshold.`;
    for (const row of planning.incident_lsoa_context) {
      const card = document.createElement("div"); card.className = "lsoa-card";
      const title = document.createElement("b"); title.textContent = `${row.LSOA21NM} · ${row.LSOA21CD}`; card.appendChild(title);
      const lines = [
        ["Annual dwelling fire rate", `${num(row.primary_dwelling_fire_annual_rate_per_1000)} / 1,000`],
        ["London annual-rate percentile", pct(row.primary_dwelling_fire_rate_percentile)],
        ["All-fire density percentile", pct(row.all_fire_density_percentile)],
        ["No-car household share percentile", pct(row.no_car_households_share_percentile)]
      ];
      for (const [label, value] of lines) {
        const line = document.createElement("div"); line.className = "row";
        const a = document.createElement("span"); a.textContent = label;
        const b = document.createElement("strong"); b.textContent = value;
        line.append(a, b); card.appendChild(line);
      }
      cards.appendChild(card);
    }
  } else {
    document.getElementById("fire-window").textContent = planning?.reason || "No historical LSOA context provided.";
    document.getElementById("fire-method").textContent = "";
  }

  function walkCoordinates(value, visit) {
    if (!Array.isArray(value)) return;
    if (value.length >= 2 && typeof value[0] === "number" && typeof value[1] === "number") { visit(value[0], value[1]); return; }
    for (const child of value) walkCoordinates(child, visit);
  }
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  const contextLayer = layers.find(layer => layer.id === "analysis_context");
  const boundsLayers = contextLayer?.count ? [contextLayer] : layers;
  for (const layer of boundsLayers) for (const feature of layer.data.features) walkCoordinates(feature.geometry?.coordinates, (lon, lat) => {
    minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon); minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
  });
  if (!Number.isFinite(minLon)) { minLon=-.15; maxLon=-.1; minLat=51.49; maxLat=51.53; }
  const midLat = (minLat + maxLat) / 2;
  const lonFactor = Math.cos(midLat * Math.PI / 180);
  const spanX = Math.max((maxLon-minLon)*lonFactor, 1e-8), spanY = Math.max(maxLat-minLat, 1e-8);
  const pad = 54, fit = Math.min((1000-pad*2)/spanX, (760-pad*2)/spanY);
  const usedW = spanX*fit, usedH = spanY*fit, offsetX=(1000-usedW)/2, offsetY=(760-usedH)/2;
  const project = coord => [offsetX+(coord[0]-minLon)*lonFactor*fit, offsetY+(maxLat-coord[1])*fit];
  function ringPath(ring) { return ring.map((coord,i) => { const [x,y]=project(coord); return `${i?"L":"M"}${x.toFixed(2)},${y.toFixed(2)}`; }).join("")+"Z"; }
  function geometryPath(geometry) {
    if (!geometry) return "";
    if (geometry.type === "Polygon") return geometry.coordinates.map(ringPath).join("");
    if (geometry.type === "MultiPolygon") return geometry.coordinates.flatMap(polygon => polygon.map(ringPath)).join("");
    if (geometry.type === "LineString") return geometry.coordinates.map((coord,i) => { const [x,y]=project(coord); return `${i?"L":"M"}${x.toFixed(2)},${y.toFixed(2)}`; }).join("");
    if (geometry.type === "MultiLineString") return geometry.coordinates.map(line => geometryPath({type:"LineString",coordinates:line})).join("");
    return "";
  }
  function lsoaColor(value) {
    value = Number(value || 0); if (value >= .8) return "#f0445a"; if (value >= .6) return "#ef754f"; if (value >= .4) return "#d7a642"; if (value >= .2) return "#33857e"; return "#235660";
  }
  function featureStyle(layerId, properties) {
    if (layerId === "analysis_context") return {fill:"rgba(0,0,0,0)",stroke:"#7bb4b2","stroke-width":"1.2","stroke-dasharray":"6 5"};
    if (layerId === "lsoa_fire_planning_context") return {fill:lsoaColor(properties.primary_dwelling_fire_rate_percentile),"fill-opacity":".42",stroke:"rgba(211,239,233,.6)","stroke-width":".7"};
    if (layerId === "grid") return {fill:Number(properties.incident_overlap_share)>0?"rgba(255,84,101,.11)":"rgba(0,0,0,0)",stroke:"rgba(143,184,181,.38)","stroke-width":".55"};
    if (layerId === "building_footprints") return {fill:"rgba(212,231,229,.22)",stroke:"rgba(223,242,239,.68)","stroke-width":".45"};
    if (layerId === "landuse_overlap") return {fill:"rgba(112,240,200,.2)",stroke:"#70f0c8","stroke-width":".65"};
    if (layerId === "incident") return {fill:"rgba(255,84,101,.27)",stroke:"#ff5465","stroke-width":"2.2"};
    if (layerId === "response_site_candidates") return {fill:"#70f0c8",stroke:"#051417","stroke-width":"1"};
    return {fill:"none",stroke:"#fff","stroke-width":"1"};
  }
  function tooltipText(layerId, p) {
    const yes = value => value ? "Yes" : "No";
    if (layerId === "lsoa_fire_planning_context") return `${p.LSOA21NM} · ${p.LSOA21CD}\nAll fires (${p.fire_context_start_year}–${p.fire_context_end_year}): ${num(p.total_fire_incidents)}\nPrimary dwelling fires: ${num(p.primary_dwelling_fire_incidents)}\nAnnual dwelling fire rate: ${num(p.primary_dwelling_fire_annual_rate_per_1000)} / 1,000\nDwelling fire rate percentile: ${pct(p.primary_dwelling_fire_rate_percentile)}\nDisabled residents share percentile: ${pct(p.disabled_share_percentile)}\nNo-car household share percentile: ${pct(p.no_car_households_share_percentile)}\nHigh fire + vulnerability flag: ${yes(p.high_fire_and_any_vulnerability_context_flag)}`;
    if (layerId === "historical_lfb_fires") return `${p.fire_class || "Fire"} · ${p.date_of_call || ""}\n${p.property_category || ""}\nInside analysis proxy: ${yes(p.inside_analysis_polygon)}\nLFB 50 m rounded point`;
    if (layerId === "incident") return `Incident analysis proxy\n${p.proxy_buffer_radius_m || "—"} m buffer\nNot a measured fire perimeter`;
    if (layerId === "building_footprints") return `Building footprint overlap\nOverlap area: ${num(p.overlap_area_m2)} m²\n${p.osm_id ? `OSM ${p.osm_type} ${p.osm_id}` : "See run-manifest for the source"}\nDoes not measure occupancy, damage, or structural condition`;
    if (layerId === "grid") return `${p.grid_id}\nIncident area overlap: ${pct(p.incident_overlap_share)}`;
    if (layerId === "analysis_context") return `${num(p.context_buffer_m)} m analysis context`;
    if (layerId === "landuse_overlap") return `Land/surface: ${p.fclass || "unknown"}\n${p.osm_id ? `OSM ${p.osm_type} ${p.osm_id}` : "See run-manifest for the source"}`;
    if (layerId === "response_site_candidates") return `${p.name || p.site_id}\nDeclared capacity: ${num(p.declared_capacity)}`;
    return layerId;
  }
  function attachTooltip(element, layerId, properties) {
    element.addEventListener("pointerenter", () => { tooltip.textContent=tooltipText(layerId,properties); tooltip.style.display="block"; });
    element.addEventListener("pointermove", event => { const panel=svg.parentElement.getBoundingClientRect(); tooltip.style.left=`${Math.min(event.clientX-panel.left+13,panel.width-325)}px`; tooltip.style.top=`${Math.min(event.clientY-panel.top+13,panel.height-150)}px`; });
    element.addEventListener("pointerleave", () => { tooltip.style.display="none"; });
  }
  for (const layer of layers) {
    const group = document.createElementNS(ns,"g"); group.id=`layer-${layer.id}`; group.dataset.layer=layer.id; group.style.display=layer.default?"":"none"; viewport.appendChild(group);
    for (const feature of layer.data.features) {
      const properties = feature.properties || {}; let element;
      if (feature.geometry?.type === "Point") {
        const [x,y]=project(feature.geometry.coordinates); element=document.createElementNS(ns,"circle"); element.setAttribute("cx",x); element.setAttribute("cy",y);
        if (layer.id === "historical_lfb_fires") { element.setAttribute("r",properties.inside_analysis_polygon?2.35:1.55); element.setAttribute("fill",properties.inside_analysis_polygon?"#ff5465":"#ffbd59"); element.setAttribute("fill-opacity",properties.inside_analysis_polygon?".92":".58"); element.setAttribute("stroke","rgba(6,18,22,.5)"); element.setAttribute("stroke-width",".35"); }
        else { const style=featureStyle(layer.id,properties); for (const [key,value] of Object.entries(style)) element.setAttribute(key,value); element.setAttribute("r","4"); }
      } else {
        element=document.createElementNS(ns,"path"); element.setAttribute("d",geometryPath(feature.geometry)); element.setAttribute("fill-rule","evenodd");
        const style=featureStyle(layer.id,properties); for (const [key,value] of Object.entries(style)) element.setAttribute(key,value);
      }
      element.classList.add("feature"); attachTooltip(element,layer.id,properties); group.appendChild(element);
    }
  }

  const controls=document.getElementById("layer-controls");
  for (const layer of layers) {
    const label=document.createElement("label"); label.className="layer";
    const input=document.createElement("input"); input.type="checkbox"; input.checked=layer.default; input.disabled=layer.count===0;
    const name=document.createElement("span"); name.textContent=layer.label;
    const count=document.createElement("span"); count.className="count"; count.textContent=fmt.format(layer.count);
    input.addEventListener("change",()=>{document.getElementById(`layer-${layer.id}`).style.display=input.checked?"":"none";});
    label.append(input,name,count); controls.appendChild(label);
  }

  let transform={scale:1,x:0,y:0};
  function applyTransform(){viewport.setAttribute("transform",`translate(${transform.x} ${transform.y}) scale(${transform.scale})`);}
  document.getElementById("reset-view").addEventListener("click",()=>{transform={scale:1,x:0,y:0};applyTransform();});
  svg.addEventListener("wheel",event=>{event.preventDefault();const rect=svg.getBoundingClientRect();const px=(event.clientX-rect.left)*1000/rect.width;const py=(event.clientY-rect.top)*760/rect.height;const old=transform.scale;const next=Math.max(1,Math.min(12,old*Math.exp(-event.deltaY*.0012)));transform.x=px-(px-transform.x)*(next/old);transform.y=py-(py-transform.y)*(next/old);transform.scale=next;applyTransform();},{passive:false});
  let drag=null;
  svg.addEventListener("pointerdown",event=>{drag={id:event.pointerId,x:event.clientX,y:event.clientY,tx:transform.x,ty:transform.y};svg.setPointerCapture(event.pointerId);svg.classList.add("dragging");});
  svg.addEventListener("pointermove",event=>{if(!drag||event.pointerId!==drag.id)return;const rect=svg.getBoundingClientRect();transform.x=drag.tx+(event.clientX-drag.x)*1000/rect.width;transform.y=drag.ty+(event.clientY-drag.y)*760/rect.height;applyTransform();});
  function endDrag(event){if(drag&&event.pointerId===drag.id){drag=null;svg.classList.remove("dragging");}}
  svg.addEventListener("pointerup",endDrag);svg.addEventListener("pointercancel",endDrag);
})();
</script>
</body>
</html>
'''


if __name__ == "__main__":
    raise SystemExit(main())
