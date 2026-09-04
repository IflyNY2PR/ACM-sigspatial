#!/usr/bin/env python3
"""Audit the local datasets used by the OASIS/SIGSPATIAL prototype.

The script is intentionally read-only.  It checks archive integrity, spatial
layers, tabular schemas, temporal coverage, geography compatibility, LFB fire
lineage/privacy minimisation, and the minimum data needed by the current MVP.
"""

from __future__ import annotations

import filecmp
import hashlib
import json
import os
import re
import sqlite3
import warnings
import zipfile
from collections import Counter
from contextlib import closing
from pathlib import Path

# The execution environment cannot download the OSTN15 grid.  Disabling PROJ
# network access makes pyproj use its documented local fallback instead of
# returning infinite coordinates.  This is adequate for kilometre-scale QA;
# production preprocessing must record the selected transformation accuracy.
os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SPATIAL = DATA / "Shapefiles_London"
ONS = DATA / "external" / "ons"
TFL = DATA / "external" / "tfl"
OSM = DATA / "external" / "osm"
LFB = DATA / "external" / "lfb"


def pct(numerator: int | float, denominator: int | float) -> str:
    if not denominator:
        return "n/a"
    return f"{numerator / denominator:.2%}"


def markdown_table(headers: list[str], rows: list[list[object]]) -> None:
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        print("| " + " | ".join(str(value) for value in row) + " |")


def archive_checks() -> list[list[object]]:
    rows: list[list[object]] = []
    archives = sorted(DATA.glob("*.zip")) + sorted((DATA / "external").rglob("*.zip"))
    archives.append(SPATIAL / "Shapefiles_London.zip")
    for archive in archives:
        with zipfile.ZipFile(archive) as handle:
            bad_member = handle.testzip()
            rows.append(
                [
                    archive.relative_to(ROOT),
                    "OK" if bad_member is None else f"BROKEN: {bad_member}",
                    len(handle.infolist()),
                ]
            )
    return rows


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def local_manifest_entries(
    document: dict[str, object], keys: tuple[str, ...]
) -> list[dict[str, object]]:
    """Normalise manifest sections that may be either one object or a list."""

    entries: list[dict[str, object]] = []
    for key in keys:
        value = document.get(key, [])
        if isinstance(value, dict):
            entries.append(value)
        elif isinstance(value, list):
            entries.extend(item for item in value if isinstance(item, dict))
    return entries


def p0_prepared_checks(boroughs: gpd.GeoDataFrame) -> dict[str, object] | None:
    boundary_path = ONS / "derived" / "london_lsoa_2021_bgc_v5.gpkg"
    lookup_path = ONS / "derived" / "lsoa11_lsoa21_london_exact_fit_v3.csv"
    census_path = ONS / "derived" / "london_census_2021_vulnerability.csv"
    ons_manifest_path = ONS / "manifest.json"
    ptal_path = TFL / "derived" / "london_lsoa_ptal_2023.csv"
    tfl_manifest_path = TFL / "manifest.json"
    required_paths = (
        boundary_path,
        lookup_path,
        census_path,
        ons_manifest_path,
        ptal_path,
        tfl_manifest_path,
    )
    if not all(path.exists() for path in required_paths):
        return None

    boundaries = gpd.read_file(boundary_path)
    if boundaries.crs != boroughs.crs:
        boroughs = boroughs.to_crs(boundaries.crs)
    lookup = pd.read_csv(lookup_path, dtype={"LSOA11CD": "string", "LSOA21CD": "string"})
    census = pd.read_csv(census_path, dtype={"LSOA21CD": "string"})
    ptal = pd.read_csv(ptal_path, dtype={"LSOA21CD": "string"})
    manifests = [
        json.loads(ons_manifest_path.read_text(encoding="utf-8")),
        json.loads(tfl_manifest_path.read_text(encoding="utf-8")),
    ]

    boundary_codes = set(boundaries["LSOA21CD"].astype(str))
    census_codes = set(census["LSOA21CD"].astype(str))
    ptal_codes = set(ptal["LSOA21CD"].astype(str))
    boundary_union = boundaries.geometry.union_all()
    borough_union = boroughs.geometry.union_all()
    intersection_share = boundary_union.intersection(borough_union).area / borough_union.area
    symmetric_difference = boundary_union.symmetric_difference(borough_union).area / 1e6

    checked_files = 0
    checksum_mismatches: list[str] = []
    for manifest in manifests:
        for entry in local_manifest_entries(manifest, ("sources", "derived")):
            path_value = entry.get("local_path") or entry.get("path")
            if not path_value or not entry.get("sha256"):
                continue
            checked_files += 1
            path = ROOT / str(path_value)
            if not path.exists() or sha256_file(path) != entry["sha256"]:
                checksum_mismatches.append(str(path_value))

    return {
        "boundaries": boundaries,
        "boundary_count": len(boundaries),
        "boundary_invalid": int((~boundaries.geometry.is_valid).sum()),
        "intersection_share": intersection_share,
        "symmetric_difference_km2": symmetric_difference,
        "boundary_ptal_overlap": len(boundary_codes & ptal_codes),
        "census_count": len(census),
        "census_missing": int(census.isna().sum().sum()),
        "census_ptal_overlap": len(census_codes & ptal_codes),
        "lookup_rows": len(lookup),
        "lookup_lsoa11": int(lookup["LSOA11CD"].nunique()),
        "lookup_lsoa21": int(lookup["LSOA21CD"].nunique()),
        "lookup_changes": lookup["CHGIND"].value_counts().sort_index().to_dict(),
        "manifest_checked_files": checked_files,
        "checksum_mismatches": checksum_mismatches,
        "ptal_source": "Transport for London WebCAT LSOA Average PTAL 2023",
        "complete": (
            len(boundaries) == 4_994
            and boundary_codes == ptal_codes == census_codes
            and int((~boundaries.geometry.is_valid).sum()) == 0
            and int(census.isna().sum().sum()) == 0
            and int(lookup["LSOA11CD"].nunique()) == 4_835
            and int(lookup["LSOA21CD"].nunique()) == 4_994
            and not checksum_mismatches
        ),
    }


def osm_prepared_checks() -> dict[str, object] | None:
    manifest_path = OSM / "manifest.json"
    output_path = OSM / "derived" / "gridguard_demo_osm_context.gpkg"
    if not manifest_path.is_file() or not output_path.is_file():
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checked_files = 0
    checksum_mismatches: list[str] = []
    for entry in local_manifest_entries(manifest, ("sources", "derived")):
        path_value = entry.get("path") or entry.get("local_path")
        if not path_value or not entry.get("sha256"):
            continue
        checked_files += 1
        path = ROOT / str(path_value)
        if not path.is_file() or sha256_file(path) != entry["sha256"]:
            checksum_mismatches.append(str(path_value))
    layers = set(gpd.list_layers(output_path)["name"])
    buildings = (
        gpd.read_file(output_path, layer="buildings")
        if "buildings" in layers
        else gpd.GeoDataFrame()
    )
    surfaces = (
        gpd.read_file(output_path, layer="land_surfaces")
        if "land_surfaces" in layers
        else gpd.GeoDataFrame()
    )
    coverage = (
        gpd.read_file(output_path, layer="query_coverage")
        if "query_coverage" in layers
        else gpd.GeoDataFrame()
    )
    return {
        "layers": sorted(layers),
        "building_features": len(buildings),
        "land_surface_features": len(surfaces),
        "coverage_features": len(coverage),
        "invalid_geometries": sum(
            int((~frame.geometry.is_valid).sum())
            for frame in (buildings, surfaces, coverage)
            if not frame.empty
        ),
        "manifest_checked_files": checked_files,
        "checksum_mismatches": checksum_mismatches,
        "osm_base_timestamp_utc": manifest.get("source", {}).get(
            "osm_base_timestamp_utc"
        ),
        "complete": (
            layers == {"buildings", "land_surfaces", "query_coverage"}
            and len(buildings) > 0
            and len(surfaces) > 0
            and len(coverage) == 2
            and not checksum_mismatches
        ),
    }


def lfb_prepared_checks() -> dict[str, object] | None:
    manifest_path = LFB / "manifest.json"
    fires_path = LFB / "derived" / "lfb_fires_2018_onwards.gpkg"
    monthly_path = LFB / "derived" / "lfb_fire_monthly_borough.csv"
    lsoa_year_path = LFB / "derived" / "lfb_fire_lsoa_year.csv"
    annual_context_path = LFB / "derived" / "lfb_fire_lsoa_complete_year.csv"
    planning_csv_path = LFB / "derived" / "lfb_lsoa_fire_planning_baseline.csv"
    planning_gpkg_path = LFB / "derived" / "lfb_lsoa_fire_planning_baseline.gpkg"
    planning_manifest_path = LFB / "planning-context-manifest.json"
    if not all(
        path.exists()
        for path in (manifest_path, fires_path, monthly_path, lsoa_year_path)
    ):
        return None

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    quality = manifest["quality"]
    checked_files = 0
    checksum_mismatches: list[str] = []
    for entry in [*manifest.get("sources", []), *manifest.get("derived", [])]:
        if "local_path" not in entry or "sha256" not in entry:
            continue
        checked_files += 1
        path = ROOT / entry["local_path"]
        if not path.exists() or sha256_file(path) != entry["sha256"]:
            checksum_mismatches.append(entry["local_path"])

    planning_present = all(
        path.is_file()
        for path in (
            annual_context_path,
            planning_csv_path,
            planning_gpkg_path,
            planning_manifest_path,
        )
    )
    annual_context_rows = 0
    planning_rows = 0
    planning_window: list[int] = []
    planning_fire_total = 0
    planning_dwelling_total = 0
    if planning_present:
        planning_manifest = json.loads(
            planning_manifest_path.read_text(encoding="utf-8")
        )
        for entry in [
            *planning_manifest.get("inputs", []),
            *planning_manifest.get("outputs", []),
        ]:
            path_value = entry.get("path") or entry.get("local_path")
            if not path_value or not entry.get("sha256"):
                continue
            checked_files += 1
            path = ROOT / path_value
            if not path.exists() or sha256_file(path) != entry["sha256"]:
                checksum_mismatches.append(path_value)
        annual_context = pd.read_csv(annual_context_path)
        planning = pd.read_csv(planning_csv_path)
        annual_context_rows = len(annual_context)
        planning_rows = len(planning)
        planning_window = planning_manifest["parameters"][
            "current_baseline_window"
        ]
        planning_fire_total = int(planning["total_fire_incidents"].sum())
        planning_dwelling_total = int(
            planning["primary_dwelling_fire_incidents"].sum()
        )

    with closing(sqlite3.connect(fires_path)) as connection:
        spatial_rows = connection.execute(
            "select count(*) from fire_incidents"
        ).fetchone()[0]
        columns = {
            row[1]
            for row in connection.execute(
                "pragma table_info(fire_incidents)"
            ).fetchall()
        }
    monthly = pd.read_csv(monthly_path)
    lsoa_year = pd.read_csv(lsoa_year_path)
    address_columns = {
        "postcode_full",
        "uprn",
        "usrn",
        "easting_m",
        "northing_m",
        "latitude",
        "longitude",
    }
    return {
        "all_incidents": quality["all_incident_rows"],
        "fire_incidents": quality["fire_incident_rows"],
        "spatial_rows": spatial_rows,
        "lsoa_matches": quality["fire_records_joined_to_lsoa21"],
        "date_min": quality["fire_date_min"],
        "date_max": quality["fire_date_max"],
        "duplicate_ids": quality["duplicate_fire_incident_numbers"],
        "monthly_total": int(monthly["total_fire_incidents"].sum()),
        "lsoa_year_total": int(lsoa_year["total_fire_incidents"].sum()),
        "address_columns_retained": sorted(address_columns & columns),
        "manifest_checked_files": checked_files,
        "checksum_mismatches": checksum_mismatches,
        "planning_present": planning_present,
        "annual_context_rows": annual_context_rows,
        "planning_rows": planning_rows,
        "planning_window": planning_window,
        "planning_fire_total": planning_fire_total,
        "planning_dwelling_total": planning_dwelling_total,
        "complete": (
            quality["fire_incident_rows"] == 153_723
            and spatial_rows == 153_723
            and quality["fire_records_joined_to_lsoa21"] == 153_317
            and quality["duplicate_fire_incident_numbers"] == 0
            and quality["fire_date_min"] == "2018-01-01"
            and quality["fire_date_max"] == "2026-07-31"
            and int(monthly["total_fire_incidents"].sum()) == 153_723
            and int(lsoa_year["total_fire_incidents"].sum()) == 153_317
            and not address_columns & columns
            and not checksum_mismatches
            and planning_present
            and annual_context_rows == 4_994 * 8
            and planning_rows == 4_994
            and planning_window == [2023, 2025]
            and planning_fire_total == 51_723
            and planning_dwelling_total == 14_244
        ),
    }


def duplicate_spatial_checks() -> list[list[object]]:
    extracted = {
        "01_LondonLanduse": DATA / "landuse_shp" / "landuse",
        "01_LondonLSOA": DATA / "lsoa_shp" / "lsoa",
        "01_LondonRailNetwork": DATA / "rail_shp" / "railnetwork",
        "01_LondonTransportStationshp": DATA / "station_shp" / "station",
        "01_LondonStreetNetwork": DATA / "street_shp" / "streetnetwork",
    }
    rows: list[list[object]] = []
    for stem, directory in extracted.items():
        compared = 0
        identical = True
        for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg", ".qix"):
            master = SPATIAL / f"{stem}{suffix}"
            copy = directory / f"{stem}{suffix}"
            if master.exists() and copy.exists():
                compared += 1
                identical &= filecmp.cmp(master, copy, shallow=False)
        rows.append([stem, compared, "identical" if identical else "DIFFERENT"])
    return rows


def spatial_checks() -> tuple[list[list[object]], dict[str, gpd.GeoDataFrame]]:
    rows: list[list[object]] = []
    retained: dict[str, gpd.GeoDataFrame] = {}
    for path in sorted(SPATIAL.glob("*.shp")):
        frame = gpd.read_file(path)
        invalid = int((~frame.geometry.is_valid & frame.geometry.notna()).sum())
        empty = int(frame.geometry.is_empty.sum())
        missing = int(frame.geometry.isna().sum())
        epsg = frame.crs.to_epsg() if frame.crs else None
        geometry_types = ", ".join(
            f"{name}:{count}" for name, count in frame.geom_type.value_counts().items()
        )
        rows.append(
            [
                path.name,
                f"{len(frame):,}",
                epsg,
                geometry_types,
                invalid,
                empty + missing,
            ]
        )
        if path.stem in {
            "01_LondonBoroughs",
            "01_LondonLSOA",
            "01_LondonStreetNetwork",
            "01_LondonTransportStationshp",
        }:
            retained[path.stem] = frame
    return rows, retained


def date_span(columns: pd.Index) -> str:
    month_names = [str(c) for c in columns if re.fullmatch(r"20\d{4}", str(c))]
    daily_names = [
        str(c) for c in columns if re.match(r"20\d{2}-\d{2}-\d{2}", str(c))
    ]
    quarter_names = [str(c) for c in columns if str(c).startswith("Year ending ")]
    if month_names:
        values = pd.to_datetime(month_names, format="%Y%m")
    elif daily_names:
        values = pd.to_datetime(daily_names)
    elif quarter_names:
        values = pd.to_datetime(
            [name.removeprefix("Year ending ") for name in quarter_names],
            format="mixed",
        )
    else:
        embedded_years = sorted(
            {
                int(year)
                for column in columns
                for year in re.findall(r"\b20\d{2}\b", str(column))
            }
        )
        if not embedded_years:
            return "—"
        return f"{embedded_years[0]} to {embedded_years[-1]}"
    return f"{values.min().date()} to {values.max().date()} ({len(values)} periods)"


def tabular_checks() -> tuple[list[list[object]], dict[str, set[str]], pd.DataFrame]:
    specs = {
        "crime_hist.csv": ("utf-8-sig", "LSOA Code"),
        "crime_recent.csv": ("utf-8-sig", "LSOA Code"),
        "demographics.csv": ("latin1", "Lower Super Output Area"),
        "housing.csv": ("utf-8-sig", "LSOA code"),
        "merged_transport_data_wide.csv": ("utf-8-sig", "Station"),
        "ptal.csv": ("utf-8-sig", "LSOA21CD"),
        "sentiment.csv": ("utf-8-sig", "LSOA"),
    }
    rows: list[list[object]] = []
    id_sets: dict[str, set[str]] = {}
    transport: pd.DataFrame | None = None

    for filename, (encoding, key) in specs.items():
        frame = pd.read_csv(DATA / filename, encoding=encoding, low_memory=False)
        missing_cells = int(frame.isna().sum().sum())
        if filename == "housing.csv":
            # This source represents suppressed/unavailable values with a colon.
            missing_cells += int((frame.iloc[:, 4:] == ":").sum().sum())
        key_values = frame[key].dropna().astype(str)
        id_sets[filename] = set(key_values)
        dates = date_span(frame.columns)
        if filename == "demographics.csv":
            # Several headers begin with 2012..2017 as label-disambiguation text;
            # the underlying indicators themselves run only through 2014.
            dates = "2001 to 2014 (mostly Census 2011)"
        elif filename == "ptal.csv":
            dates = "2023"
        rows.append(
            [
                filename,
                f"{len(frame):,}",
                f"{len(frame.columns):,}",
                f"{key_values.nunique():,}",
                pct(missing_cells, frame.size),
                dates,
            ]
        )
        if filename == "merged_transport_data_wide.csv":
            transport = frame

    assert transport is not None
    return rows, id_sets, transport


def street_connectivity(streets: gpd.GeoDataFrame) -> tuple[int, int, int, float]:
    parent: dict[tuple[float, float], tuple[float, float]] = {}
    sizes: dict[tuple[float, float], int] = {}

    def find(node: tuple[float, float]) -> tuple[float, float]:
        parent.setdefault(node, node)
        sizes.setdefault(node, 1)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left: tuple[float, float], right: tuple[float, float]) -> None:
        left_root, right_root = find(left), find(right)
        if left_root == right_root:
            return
        if sizes[left_root] < sizes[right_root]:
            left_root, right_root = right_root, left_root
        parent[right_root] = left_root
        sizes[left_root] += sizes[right_root]

    for geometry in streets.geometry:
        start = tuple(round(value, 3) for value in geometry.coords[0])
        end = tuple(round(value, 3) for value in geometry.coords[-1])
        union(start, end)

    components = Counter(find(node) for node in parent)
    largest = max(components.values())
    return len(streets), len(parent), len(components), largest / len(parent)


def normalized_station_name(value: object) -> str:
    name = str(value).strip().casefold()
    name = re.sub(r"\s+(dlr|nr)$", "", name)
    return re.sub(r"[^a-z0-9]+", "", name)


def main() -> None:
    warnings.filterwarnings("ignore", category=pd.errors.DtypeWarning)

    print("# Local data audit")
    print()
    print("## Archive integrity")
    print()
    markdown_table(["Archive", "Status", "Members"], archive_checks())

    print()
    print("## Duplicate spatial copies")
    print()
    markdown_table(["Layer", "Components compared", "Result"], duplicate_spatial_checks())

    print()
    print("## Spatial layers")
    print()
    spatial_rows, spatial = spatial_checks()
    markdown_table(
        ["Layer", "Features", "EPSG", "Geometry", "Invalid", "Empty/null"],
        spatial_rows,
    )

    print()
    print("## CSV tables")
    print()
    table_rows, identifiers, transport = tabular_checks()
    markdown_table(
        ["Table", "Rows", "Columns", "Unique keys", "Missing cells", "Dates"],
        table_rows,
    )

    boroughs = spatial["01_LondonBoroughs"]
    lsoa = spatial["01_LondonLSOA"]
    streets = spatial["01_LondonStreetNetwork"]
    station_reference = spatial["01_LondonTransportStationshp"]
    borough_union = boroughs.geometry.union_all()
    lsoa_union = lsoa.geometry.union_all()
    old_lsoa = set(lsoa["code"].astype(str))

    print()
    print("## Cross-dataset checks")
    print()
    print(
        f"- LSOA polygons cover {pct(lsoa_union.area, borough_union.area)} of the "
        f"borough boundary area ({lsoa_union.area / 1e6:.1f} of "
        f"{borough_union.area / 1e6:.1f} km²)."
    )
    for filename in (
        "demographics.csv",
        "crime_recent.csv",
        "ptal.csv",
        "sentiment.csv",
    ):
        values = identifiers[filename]
        print(
            f"- `{filename}` overlaps the bundled LSOA polygons on "
            f"{len(values & old_lsoa):,}/{len(values):,} unique identifiers."
        )

    housing_ids = identifiers["housing.csv"]
    demographic_ids = identifiers["demographics.csv"]
    print(
        f"- `housing.csv` is national: {len(housing_ids & demographic_ids):,} "
        f"rows match the complete legacy London demographics and "
        f"{len(housing_ids & old_lsoa):,} match the bundled LSOA polygons."
    )

    crime_ids = identifiers["crime_recent.csv"]
    ptal_ids = identifiers["ptal.csv"]
    print(
        f"- Crime and PTAL share {len(crime_ids & ptal_ids):,} identifiers; "
        f"PTAL has {len(ptal_ids - crime_ids)} additional City of London areas."
    )

    points = gpd.GeoDataFrame(
        transport[["Station", "latitude", "longitude"]].copy(),
        geometry=gpd.points_from_xy(transport["longitude"], transport["latitude"]),
        crs=4326,
    ).to_crs(27700)
    inside = points.geometry.within(borough_union)
    duplicate_coordinates = int(
        transport.duplicated(["latitude", "longitude"], keep=False).sum()
    )
    print(
        f"- Transport time-series coordinates: {int(inside.sum())}/{len(points)} "
        f"inside borough polygons, {int((~inside).sum())} outside/on excluded "
        f"boundaries, {duplicate_coordinates} rows in duplicated coordinate groups."
    )

    reference_by_name: dict[str, list[object]] = {}
    for row in station_reference[station_reference["name"].notna()].to_crs(27700).itertuples():
        reference_by_name.setdefault(normalized_station_name(row.name), []).append(
            row.geometry
        )
    comparison_distances: list[float] = []
    for row in points.itertuples():
        candidates = reference_by_name.get(normalized_station_name(row.Station), [])
        if candidates:
            comparison_distances.append(
                min(row.geometry.distance(candidate) for candidate in candidates)
            )
    over_500m = sum(distance > 500 for distance in comparison_distances)
    over_1km = sum(distance > 1_000 for distance in comparison_distances)
    print(
        f"- Station coordinate sanity check: {len(comparison_distances)}/414 names "
        f"matched the OSM-like point layer; {over_500m} differ by more than 500 m "
        f"and {over_1km} by more than 1 km."
    )

    edges, nodes, components, largest_share = street_connectivity(streets)
    lengths = streets.geometry.length
    print(
        f"- Street geometry forms {components} endpoint-connected component: "
        f"{edges:,} edges, {nodes:,} nodes, largest-node share "
        f"{largest_share:.2%}; median segment length {lengths.median():.1f} m."
    )

    p0 = p0_prepared_checks(boroughs)
    print()
    print("## Prepared P0 official data")
    print()
    if p0 is None:
        print("- Not present. Run `python3 scripts/fetch_p0_data.py` with network access.")
    else:
        print(
            f"- Canonical 2021 boundary: {p0['boundary_count']:,} LSOAs, "
            f"{p0['boundary_invalid']} invalid geometries, "
            f"{p0['boundary_ptal_overlap']:,}/4,994 PTAL identifiers matched."
        )
        print(
            f"- Boundary intersection covers {p0['intersection_share']:.2%} of the "
            f"bundled borough area; the {p0['symmetric_difference_km2']:.2f} km² "
            "symmetric difference reflects boundary vintage/generalisation differences."
        )
        print(
            f"- Census 2021 vulnerability table: {p0['census_count']:,} rows, "
            f"{p0['census_missing']} missing cells, "
            f"{p0['census_ptal_overlap']:,}/4,994 PTAL identifiers matched."
        )
        print(
            f"- Exact-fit lookup: {p0['lookup_rows']:,} relationships covering "
            f"{p0['lookup_lsoa11']:,} LSOA11 and {p0['lookup_lsoa21']:,} LSOA21; "
            f"change records {p0['lookup_changes']}."
        )
        print(
            f"- Provenance manifest checks: {p0['manifest_checked_files']} local "
            f"files verified, {len(p0['checksum_mismatches'])} checksum mismatches."
        )
        print(f"- PTAL source: {p0['ptal_source']} (verified TfL snapshot).")

    osm = osm_prepared_checks()
    print()
    print("## Prepared OpenStreetMap context")
    print()
    if osm is None:
        print(
            "- Not present. Run `python3 scripts/fetch_osm_context.py` with "
            "network access; legacy footprint/land-use layers remain provenance-limited."
        )
    else:
        print(
            f"- OSM base timestamp: {osm['osm_base_timestamp_utc']}; "
            f"{osm['building_features']:,} building polygons and "
            f"{osm['land_surface_features']:,} tagged land/surface polygons."
        )
        print(
            f"- Query coverage fixtures: {osm['coverage_features']}; invalid "
            f"geometries: {osm['invalid_geometries']}; manifest files verified: "
            f"{osm['manifest_checked_files']}, checksum mismatches: "
            f"{len(osm['checksum_mismatches'])}."
        )

    lfb = lfb_prepared_checks()
    print()
    print("## Prepared official LFB fire data")
    print()
    if lfb is None:
        print("- Not present. Run `python3 scripts/fetch_lfb_data.py` with network access.")
    else:
        print(
            f"- Source coverage: {lfb['date_min']} through {lfb['date_max']}; "
            f"{lfb['all_incidents']:,} all attendances yielded "
            f"{lfb['fire_incidents']:,} fire records."
        )
        print(
            f"- Spatial product: {lfb['spatial_rows']:,} published 50 m rounded "
            f"points; {lfb['lsoa_matches']:,} joined to LSOA21."
        )
        print(
            f"- Aggregate conservation: borough-month total "
            f"{lfb['monthly_total']:,}; LSOA-year matched total "
            f"{lfb['lsoa_year_total']:,}; duplicate incident IDs "
            f"{lfb['duplicate_ids']}."
        )
        print(
            f"- Privacy minimisation: address-level columns retained "
            f"{lfb['address_columns_retained'] or 'none'}."
        )
        print(
            f"- Provenance manifest checks: {lfb['manifest_checked_files']} local "
            f"files verified, {len(lfb['checksum_mismatches'])} checksum mismatches."
        )
        if lfb["planning_present"]:
            print(
                f"- Explainable LSOA baseline: {lfb['annual_context_rows']:,} "
                f"LSOA-year rows; current {lfb['planning_window'][0]}–"
                f"{lfb['planning_window'][1]} view covers {lfb['planning_rows']:,} "
                f"LSOAs, {lfb['planning_fire_total']:,} fires and "
                f"{lfb['planning_dwelling_total']:,} primary dwelling fires."
            )
        else:
            print(
                "- Explainable LSOA baseline missing; run "
                "`python3 scripts/build_lfb_fire_baseline.py`."
            )

    print()
    print("## MVP requirement verdict")
    print()
    p0_ready = bool(p0 and p0["complete"])
    fire_ready = bool(lfb and lfb["complete"])
    osm_ready = bool(osm and osm["complete"])
    scenario_contract_ready = all(
        path.exists()
        for path in (
            ROOT / "schemas" / "incident.schema.json",
            ROOT / "schemas" / "response-sites.schema.json",
            DATA / "scenarios" / "synthetic-kings-cross-incident.geojson",
            DATA / "scenarios" / "synthetic-kings-cross-response-sites.geojson",
            DATA / "scenarios" / "observed-lfb-somerset-house-fire.geojson",
            DATA
            / "scenarios"
            / "observed-lfb-somerset-house-no-response-sites.geojson",
            ROOT / "scripts" / "validate_scenario.py",
            ROOT / "scripts" / "run_scenario.py",
            ROOT / "scripts" / "build_lfb_fire_scenario.py",
            ROOT / "scripts" / "build_lfb_fire_baseline.py",
            ROOT / "scripts" / "render_dashboard.py",
            ROOT / "scripts" / "gridguard_agent.py",
        )
    )
    markdown_table(
        ["Requirement", "Status", "Reason"],
        [
            ["Greater London / fixed grid", "READY" if p0_ready and scenario_contract_ready else "PARTIAL", "Canonical LSOA21 boundaries are complete; the runner generates a stable BNG-aligned configurable grid" if p0_ready and scenario_contract_ready else "Canonical boundary or scenario runner is absent"],
            ["2021 statistical geography", "READY" if p0_ready else "MISSING", "4,994 boundary, PTAL, and Census identifiers align; exact-fit lookup retained" if p0_ready else "Run the P0 preparation script"],
            ["Land use and water", "READY FOR MVP" if osm_ready else "PARTIAL", "Pinned OSM tagged land/surface polygons have query bounds, timestamp, ODbL attribution and hashes; tagging remains incomplete and non-authoritative" if osm_ready else "Legacy geometry exists, but source date, provenance, licence, and coverage metadata are absent; run the OSM context fetch"],
            ["Building exposure", "READY FOR MVP" if osm_ready else "PARTIAL", "Pinned OSM footprints support geometry-only screening; height, volume, material, occupancy and condition remain unavailable" if osm_ready else "Legacy footprints support geometry only and lack verified source metadata; run the OSM context fetch"],
            ["Social vulnerability", "READY FOR MVP" if p0_ready else "PARTIAL", "Census 2021 age, disability, and no-car household counts/shares cover all 4,994 LSOAs; no composite score imposed" if p0_ready else "Legacy demographics are outdated and mismatched"],
            ["Road routing", "PARTIAL", "Connected geometry exists; no road class, direction, access, speed, or walkability attributes"],
            ["Transit access", "PARTIAL", "Stops, rail, PTAL, and history exist; no live status/capacity, and coordinate QA found material discrepancies"],
            ["Fire incident history", "READY FOR MVP" if fire_ready else "MISSING", "Pinned official LFB records provide 2018–2026-07 points and a zero-filled 2018–2025 complete-year LSOA panel; historical scenarios select only pre-event years and no composite score is imposed" if fire_ready else "Run the LFB preparation and baseline scripts"],
            ["Hazard / incident footprint", "READY FOR FIRE SCREENING" if scenario_contract_ready and fire_ready else "PARTIAL", "Observed LFB fire point is converted to an explicitly labelled analytical buffer; it is not presented as an observed fire extent" if scenario_contract_ready and fire_ready else "Incident contract or prepared LFB history is absent"],
            ["Safe destinations and capacity", "CONTRACT ONLY" if scenario_contract_ready else "MISSING", "The observed fire scenario intentionally supplies zero sites, so routing remains disabled until verified open sites and capacities exist" if scenario_contract_ready else "No response-site contract or verified data"],
            ["Emergency resources", "MISSING", "No personnel, vehicles, depots, inventories, travel times, or availability"],
            ["Provenance and licences", "PARTIAL", "ONS/Nomis, TfL and LFB assets have URLs, terms/licences, checksums and lineage; OSM context is also pinned under ODbL when present, while the legacy road layer remains undocumented"],
        ],
    )


if __name__ == "__main__":
    main()
