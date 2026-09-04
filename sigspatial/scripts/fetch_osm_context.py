#!/usr/bin/env python3
"""Fetch and prepare a small, auditable OSM context snapshot for demo fixtures.

The live Overpass response is cached byte-for-byte.  Derived polygon layers are
limited to buildings and tagged land/surface features around the two bundled
scenario polygons.  OSM is mutable, so repeatable runs should reuse the cached
raw response; ``--refresh`` deliberately creates a new source snapshot.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ["PROJ_NETWORK"] = "OFF"

import certifi
import geopandas as gpd
from pyproj import network
from shapely import make_valid
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import polygonize, unary_union

network.set_network_enabled(False)


ROOT = Path(__file__).resolve().parents[1]
OSM_ROOT = ROOT / "data" / "external" / "osm"
RAW_DIR = OSM_ROOT / "raw"
DERIVED_DIR = OSM_ROOT / "derived"
RAW = RAW_DIR / "gridguard_demo_context_overpass.json"
OUTPUT = DERIVED_DIR / "gridguard_demo_osm_context.gpkg"
MANIFEST = OSM_ROOT / "manifest.json"
OVERPASS_ENDPOINT = "https://overpass-api.de/api/interpreter"
OSM_COPYRIGHT = "https://www.openstreetmap.org/copyright"
ODBL = "https://opendatacommons.org/licenses/odbl/1-0/"
ATTRIBUTION_GUIDELINES = (
    "https://osmfoundation.org/wiki/Licence/Attribution_Guidelines"
)
USER_AGENT = "GridGuard-OASIS-2026-OSM-context-prep/0.1"
TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())
PADDING_DEGREES = 0.0025
SCENARIOS = [
    ROOT / "data" / "scenarios" / "observed-lfb-somerset-house-fire.geojson",
    ROOT / "data" / "scenarios" / "synthetic-kings-cross-incident.geojson",
]


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_bytes(path: Path, content: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)


def atomic_write_text(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def scenario_coverage() -> tuple[gpd.GeoDataFrame, list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    query_areas: list[dict[str, Any]] = []
    for path in SCENARIOS:
        document = json.loads(path.read_text(encoding="utf-8"))
        scenario_id = str(document["properties"]["incident_id"])
        west, south, east, north = shape(document["geometry"]).bounds
        bounds = (
            west - PADDING_DEGREES,
            south - PADDING_DEGREES,
            east + PADDING_DEGREES,
            north + PADDING_DEGREES,
        )
        records.append(
            {
                "scenario_id": scenario_id,
                "padding_degrees": PADDING_DEGREES,
                "geometry": box(*bounds),
            }
        )
        query_areas.append(
            {
                "scenario_id": scenario_id,
                "source_scenario": relative(path),
                "bbox_wgs84": [round(value, 7) for value in bounds],
            }
        )
    coverage = gpd.GeoDataFrame(records, geometry="geometry", crs=4326).to_crs(27700)
    return coverage, query_areas


def build_query(query_areas: list[dict[str, Any]]) -> str:
    selectors = (
        'way["building"]',
        'relation["building"]',
        'way["landuse"]',
        'relation["landuse"]',
        'way["leisure"]',
        'relation["leisure"]',
        'way["natural"]',
        'relation["natural"]',
        'way["water"]',
        'relation["water"]',
    )
    clauses: list[str] = []
    for area in query_areas:
        west, south, east, north = area["bbox_wgs84"]
        bbox = f"({south},{west},{north},{east})"
        clauses.extend(f"  {selector}{bbox};" for selector in selectors)
    return "\n".join(
        ["[out:json][timeout:180];", "(", *clauses, ");", "out meta geom;"]
    )


def fetch_raw(query: str) -> bytes:
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    request = urllib.request.Request(
        OVERPASS_ENDPOINT,
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request, timeout=240, context=TLS_CONTEXT
            ) as response:
                payload = response.read()
            document = json.loads(payload)
            if not isinstance(document.get("elements"), list):
                raise RuntimeError("Overpass response has no elements array")
            return payload
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2**attempt)
    raise RuntimeError("Overpass request failed after three attempts") from last_error


def coordinates(values: list[dict[str, Any]]) -> list[tuple[float, float]]:
    return [
        (float(value["lon"]), float(value["lat"]))
        for value in values
        if value.get("lon") is not None and value.get("lat") is not None
    ]


def polygon_from_element(element: dict[str, Any]) -> Any | None:
    if element.get("type") == "way":
        coords = coordinates(element.get("geometry", []))
        if len(coords) < 4 or coords[0] != coords[-1]:
            return None
        geometry = Polygon(coords)
    elif element.get("type") == "relation":
        outer_lines: list[LineString] = []
        inner_lines: list[LineString] = []
        for member in element.get("members", []):
            if member.get("type") != "way":
                continue
            coords = coordinates(member.get("geometry", []))
            if len(coords) < 2:
                continue
            line = LineString(coords)
            if member.get("role") == "inner":
                inner_lines.append(line)
            else:
                outer_lines.append(line)
        outer_parts = list(polygonize(unary_union(outer_lines)))
        if not outer_parts:
            return None
        geometry = unary_union(outer_parts)
        inner_parts = list(polygonize(unary_union(inner_lines)))
        if inner_parts:
            geometry = geometry.difference(unary_union(inner_parts))
    else:
        return None
    geometry = make_valid(geometry)
    polygons = [
        part
        for part in getattr(geometry, "geoms", [geometry])
        if part.geom_type in {"Polygon", "MultiPolygon"} and not part.is_empty
    ]
    if not polygons:
        return None
    return unary_union(polygons)


def base_record(element: dict[str, Any], geometry: Any) -> dict[str, Any]:
    tags = element.get("tags", {})
    return {
        "osm_type": element.get("type"),
        "osm_id": int(element["id"]),
        "osm_version": element.get("version"),
        "osm_timestamp": element.get("timestamp"),
        "name": tags.get("name"),
        "building": tags.get("building"),
        "landuse": tags.get("landuse"),
        "leisure": tags.get("leisure"),
        "natural": tags.get("natural"),
        "water": tags.get("water"),
        "geometry": geometry,
    }


def surface_class(tags: dict[str, Any]) -> str | None:
    for key in ("landuse", "leisure", "natural", "water"):
        value = tags.get(key)
        if value:
            return f"{key}:{value}"
    return None


def derive(document: dict[str, Any]) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, dict[str, int]]:
    buildings: list[dict[str, Any]] = []
    surfaces: list[dict[str, Any]] = []
    skipped_non_polygon = 0
    seen: set[tuple[str, int]] = set()
    for element in document.get("elements", []):
        key = (str(element.get("type")), int(element.get("id", -1)))
        if key in seen:
            continue
        seen.add(key)
        tags = element.get("tags", {})
        geometry = polygon_from_element(element)
        if geometry is None:
            skipped_non_polygon += 1
            continue
        record = base_record(element, geometry)
        if tags.get("building"):
            buildings.append(record.copy())
        fclass = surface_class(tags)
        if fclass:
            surface_record = record.copy()
            surface_record["fclass"] = fclass
            surfaces.append(surface_record)
    base_columns = [
        "osm_type",
        "osm_id",
        "osm_version",
        "osm_timestamp",
        "name",
        "building",
        "landuse",
        "leisure",
        "natural",
        "water",
        "geometry",
    ]
    building_frame = gpd.GeoDataFrame(
        buildings if buildings else {column: [] for column in base_columns},
        geometry="geometry",
        crs=4326,
    ).to_crs(27700)
    surface_columns = [*base_columns[:-1], "fclass", "geometry"]
    surface_frame = gpd.GeoDataFrame(
        surfaces if surfaces else {column: [] for column in surface_columns},
        geometry="geometry",
        crs=4326,
    ).to_crs(27700)
    quality = {
        "unique_overpass_elements": len(seen),
        "skipped_non_polygon_elements": skipped_non_polygon,
        "building_features": len(building_frame),
        "land_surface_features": len(surface_frame),
        "invalid_building_geometries": int((~building_frame.geometry.is_valid).sum()),
        "invalid_land_surface_geometries": int((~surface_frame.geometry.is_valid).sum()),
    }
    return building_frame, surface_frame, quality


def write_geopackage(
    buildings: gpd.GeoDataFrame,
    surfaces: gpd.GeoDataFrame,
    coverage: gpd.GeoDataFrame,
) -> None:
    temporary = OUTPUT.with_name(f".{OUTPUT.stem}.tmp.gpkg")
    temporary.unlink(missing_ok=True)
    buildings.to_file(temporary, layer="buildings", driver="GPKG", mode="w")
    surfaces.to_file(temporary, layer="land_surfaces", driver="GPKG", mode="a")
    coverage.to_file(temporary, layer="query_coverage", driver="GPKG", mode="a")
    os.replace(temporary, OUTPUT)


def verify_cached() -> dict[str, Any] | None:
    if not all(path.is_file() for path in (RAW, OUTPUT, MANIFEST)):
        return None
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for entry in [*manifest.get("sources", []), *manifest.get("derived", [])]:
        path = ROOT / entry["path"]
        if not path.is_file() or sha256_file(path) != entry["sha256"]:
            return None
    layers = set(gpd.list_layers(OUTPUT)["name"])
    if layers != {"buildings", "land_surfaces", "query_coverage"}:
        return None
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="replace the cached raw response with a fresh mutable OSM snapshot",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="require a complete cached raw/derived/manifest set",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="rebuild the GeoPackage and manifest from the cached raw response",
    )
    args = parser.parse_args()
    if args.refresh and args.offline:
        parser.error("--refresh and --offline are mutually exclusive")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DERIVED_DIR.mkdir(parents=True, exist_ok=True)

    cached = verify_cached()
    if cached is not None and not args.refresh and not args.rebuild:
        quality = cached["quality"]
        print(
            f"Verified cached {relative(OUTPUT)}: "
            f"{quality['building_features']:,} buildings, "
            f"{quality['land_surface_features']:,} land/surface features"
        )
        return 0
    if args.offline and not RAW.is_file():
        parser.error(f"Offline cache is missing: {relative(RAW)}")

    coverage, query_areas = scenario_coverage()
    query = build_query(query_areas)
    retrieved_at = utc_now()
    if args.refresh or not RAW.is_file():
        if args.offline:
            parser.error(f"Offline cache is missing: {relative(RAW)}")
        print("Querying the public Overpass API for the two demo contexts...")
        atomic_write_bytes(RAW, fetch_raw(query))
    elif MANIFEST.is_file():
        retrieved_at = json.loads(MANIFEST.read_text(encoding="utf-8")).get(
            "source", {}
        ).get("retrieved_at_utc", retrieved_at)

    document = json.loads(RAW.read_text(encoding="utf-8"))
    buildings, surfaces, quality = derive(document)
    if buildings.empty:
        raise RuntimeError("OSM snapshot produced no building polygons")
    if surfaces.empty:
        raise RuntimeError("OSM snapshot produced no land/surface polygons")
    write_geopackage(buildings, surfaces, coverage)
    osm_base = document.get("osm3s", {}).get("timestamp_osm_base")
    manifest = {
        "schema_version": 1,
        "source": {
            "title": "OpenStreetMap building and tagged land/surface context",
            "publisher": "OpenStreetMap contributors",
            "endpoint": OVERPASS_ENDPOINT,
            "retrieved_at_utc": retrieved_at,
            "osm_base_timestamp_utc": osm_base,
            "query": query,
            "query_areas": query_areas,
            "copyright_url": OSM_COPYRIGHT,
            "licence": "Open Database License (ODbL) 1.0",
            "licence_url": ODBL,
            "attribution_guidelines": ATTRIBUTION_GUIDELINES,
            "required_attribution": "© OpenStreetMap contributors",
        },
        "sources": [
            {
                "path": relative(RAW),
                "bytes": RAW.stat().st_size,
                "sha256": sha256_file(RAW),
                "format": "Overpass JSON",
            }
        ],
        "derived": [
            {
                "path": relative(OUTPUT),
                "bytes": OUTPUT.stat().st_size,
                "sha256": sha256_file(OUTPUT),
                "layers": ["buildings", "land_surfaces", "query_coverage"],
                "crs": "EPSG:27700",
            }
        ],
        "quality": quality,
        "processing": {
            "polygon_rules": (
                "Closed ways become polygons; multipolygon relation member lines are "
                "polygonized by outer/inner role; invalid outputs are repaired with "
                "Shapely make_valid. Open/non-polygon features are excluded."
            ),
            "data_minimisation": (
                "Derived layers retain OSM object ID/type/version/timestamp and a small "
                "tag subset; contributor usernames, UIDs and changesets are omitted."
            ),
        },
        "limitations": [
            "OpenStreetMap is a mutable volunteered database; the cached raw response and its hash define this reproducible snapshot.",
            "The snapshot reflects the retrieval-time map, not necessarily the 2024 Somerset House event-date building or land-use inventory.",
            "Feature completeness, tagging consistency and positional accuracy are not guaranteed.",
            "Footprints do not establish occupancy, material, height, damage or structural condition.",
            "Tagged land/surface classes can overlap and do not constitute a complete authoritative land-use inventory.",
        ],
    }
    atomic_write_text(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(
        f"Prepared {quality['building_features']:,} buildings and "
        f"{quality['land_surface_features']:,} land/surface features from "
        f"OSM base {osm_base or 'unknown'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
