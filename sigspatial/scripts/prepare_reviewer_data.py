#!/usr/bin/env python3
"""Extract the exact reference-case inputs from an existing full data checkout.

The bundled snapshots are sufficient to run the Somerset House workflow. This
maintenance command does not download data or generate synthetic observations.
It preserves the original geometry, values, feature order and source hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, box


ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True,
                        help="Checkout containing the original full input files")
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "data" / "reviewer-demo")
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    config_path = source_root / "data/scenarios/somerset-house-resilience-demo.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    target = config["target_area"]
    cx, cy = target["center_easting"], target["center_northing"]
    half = target["size_m"] / 2
    area = box(cx - half, cy - half, cx + half, cy + half)
    context = Point(cx, cy).buffer(target["context_radius_m"])
    road_bbox = (cx - half - 800, cy - half - 800,
                 cx + half + 800, cy + half + 800)
    records: list[dict] = []

    def record(source: Path, destination: Path, role: str, count: int,
               selection: str, layer: str | None = None,
               licence_status: str = "See the source manifest in data/external.") -> None:
        item = {
            "path": str(destination.relative_to(output)),
            "source_path": str(source.relative_to(source_root)),
            "source_sha256": digest(source),
            "sha256": digest(destination),
            "bytes": destination.stat().st_size,
            "records": count,
            "role": role,
            "selection": selection,
            "licence_status": licence_status,
        }
        if layer:
            item["layer"] = layer
        records.append(item)

    def spatial(source_relative: str, name: str, role: str, layer: str | None,
                selection_geometry, *, historical: bool = False,
                licence_status: str = "See the source manifest in data/external."):
        source = source_root / source_relative
        frame = gpd.read_file(source, layer=layer,
                              bbox=selection_geometry.bounds)
        frame = frame.loc[frame.geometry.intersects(selection_geometry)].copy()
        selection = "Features intersecting the stated case extent; geometries are not clipped."
        if historical:
            end = pd.Timestamp(config["scenario_time"]).tz_localize(None)
            start = end - pd.DateOffset(months=24)
            calls = pd.to_datetime(frame["call_datetime_local"], errors="coerce")
            frame = frame.loc[(calls >= start) & (calls < end)
                              & (frame["incident_number"] != "136884-17082024")].copy()
            selection += f" Local call time in [{start.isoformat()}, {end.isoformat()}); replay event excluded."
        destination = output / name
        if destination.suffix == ".shp":
            frame.to_file(destination, driver="ESRI Shapefile", index=False)
        else:
            # A rebuilt R-tree can change GDAL's bbox iteration order. These
            # tiny subsets use sequential scans to retain the source query
            # order and therefore deterministic feature and route tie-breaking.
            frame.to_file(destination, layer=layer, driver="GPKG", index=False,
                          layer_options={"SPATIAL_INDEX": "NO"})
        # GeoPackage inserts may update checksums after a later layer is written;
        # all destination hashes are therefore refreshed below.
        record(source, destination, role, len(frame), selection, layer,
               licence_status)
        return frame

    osm_source = "data/external/osm/derived/gridguard_demo_osm_context.gpkg"
    spatial(osm_source, "osm-context.gpkg", "Published building footprints",
            "buildings", area)
    spatial(osm_source, "osm-context.gpkg", "Published land and water surfaces",
            "land_surfaces", area)
    lsoa = spatial("data/external/ons/derived/london_lsoa_2021_bgc_v5.gpkg",
                   "lsoa-boundaries.gpkg", "Published statistical-area geometry",
                   "lsoa_2021_london", area)
    spatial("data/external/lfb/derived/lfb_fires_2018_onwards.gpkg",
            "historical-fires.gpkg", "Published pre-event historical fire observations",
            "fire_incidents", context, historical=True)
    unverified = ("Original source and redistribution terms have not been independently "
                  "verified. This is a subset of the project-provided local case input; "
                  "the repository code licence does not grant rights to this dataset.")
    spatial("data/Shapefiles_London/01_LondonStreetNetwork.shp",
            "street-network.shp", "Local case street-network geometry",
            None, box(*road_bbox), licence_status=unverified)
    # The shapefile attributes, projection and index are part of the input too.
    for suffix in (".dbf", ".prj", ".shx", ".cpg"):
        source = source_root / f"data/Shapefiles_London/01_LondonStreetNetwork{suffix}"
        destination = output / f"street-network{suffix}"
        if source.exists() and destination.exists():
            record(source, destination, "Street-network shapefile companion", 0,
                   "Companion file for the extracted street-network geometry.",
                   licence_status=unverified)

    ids = set(lsoa["LSOA21CD"])
    for source_relative, name, key, columns, role in (
        ("data/external/ons/derived/london_census_2021_vulnerability.csv",
         "census.csv", "LSOA21CD", None, "Published population and social indicators"),
        ("data/external/tfl/derived/london_lsoa_ptal_2023.csv",
         "transport-access.csv", "LSOA21CD", None, "Published public transport accessibility"),
        ("data/housing.csv", "housing.csv", "LSOA code",
         ["LSOA code", "Year ending Mar 2023"], "Local case economic exposure indicator"),
    ):
        source = source_root / source_relative
        # Reading as text retains the source's decimal strings and missing-value
        # markers; the workflow applies its original numeric parsing unchanged.
        frame = pd.read_csv(source, usecols=columns, dtype=str, keep_default_na=False)
        frame = frame.loc[frame[key].isin(ids)].copy()
        destination = output / name
        frame.to_csv(destination, index=False)
        record(source, destination, role, len(frame),
               "Original rows matching the LSOA codes intersecting the 1 km target area.",
               licence_status=unverified if name == "housing.csv" else
               "See the source manifest in data/external.")

    for item in records:
        destination = output / item["path"]
        item["sha256"] = digest(destination)
        item["bytes"] = destination.stat().st_size
    manifest = {
        "schema_version": 1,
        "scenario_id": config["scenario_id"],
        "scenario_config_sha256": digest(config_path),
        "purpose": "Exact compact inputs for the four-stage Somerset House reference case",
        "crs": target["crs"],
        "target_bounds": list(area.bounds),
        "road_query_bounds": list(road_bbox),
        "historical_fire_context_radius_m": target["context_radius_m"],
        "transformations": ["spatial and temporal row selection", "column selection for housing", "file-format serialization"],
        "unchanged": ["source geometry coordinates", "source attribute values", "source feature order", "source observation provenance"],
        "scenario_assumptions": "data/scenarios/somerset-house-resilience-demo.json",
        "inputs": records,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output_directory": str(output), "layers_or_tables": len(records),
                      "files": len({item["path"] for item in records})}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
