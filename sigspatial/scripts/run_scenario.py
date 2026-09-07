#!/usr/bin/env python3
"""Run the first auditable GridGuard exposure brief for one incident polygon.

The pipeline deliberately stops before safety-critical routing when no verified,
open response site with declared capacity is available.  Social exposure is an
area-weighted LSOA proxy and is labelled as such in every output.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
import pandas as pd
from shapely.geometry import box, shape

from render_dashboard import write_dashboard
from validate_scenario import (
    DEFAULT_INCIDENT,
    DEFAULT_SITES,
    load_json,
    validate_incident,
    validate_sites,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SPATIAL = DATA / "Shapefiles_London"
ONS = DATA / "external" / "ons"
CANONICAL_BOUNDARIES = ONS / "derived" / "london_lsoa_2021_bgc_v5.gpkg"
VULNERABILITY = ONS / "derived" / "london_census_2021_vulnerability.csv"
PTAL = DATA / "external" / "tfl" / "derived" / "london_lsoa_ptal_2023.csv"
BUILDINGS = SPATIAL / "01_LondonBuildings.shp"
LANDUSE = SPATIAL / "01_LondonLanduse.shp"
OSM_ROOT = DATA / "external" / "osm"
OSM_CONTEXT = OSM_ROOT / "derived" / "gridguard_demo_osm_context.gpkg"
OSM_MANIFEST = OSM_ROOT / "manifest.json"
LFB_ROOT = DATA / "external" / "lfb"
LFB_FIRES = LFB_ROOT / "derived" / "lfb_fires_2018_onwards.gpkg"
LFB_MANIFEST = LFB_ROOT / "manifest.json"
LFB_FIRE_ANNUAL = LFB_ROOT / "derived" / "lfb_fire_lsoa_complete_year.csv"
LFB_PLANNING_MANIFEST = LFB_ROOT / "planning-context-manifest.json"

COUNT_PROXY_FIELDS = {
    "population": "population_total",
    "children_0_14": "children_0_14_count",
    "older_65_plus": "older_65_plus_count",
    "older_75_plus": "older_75_plus_count",
    "older_85_plus": "older_85_plus_count",
    "disabled": "disabled_count",
    "disabled_limited_a_lot": "disabled_limited_a_lot_count",
    "households": "households_total",
    "no_car_households": "no_car_households_count",
}


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


def atomic_write_text(path: Path, content: str) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(content, encoding="utf-8")
    os.replace(temp, path)


def make_grid(analysis_geometry: Any, incident_geometry: Any, size: int) -> gpd.GeoDataFrame:
    min_x, min_y, max_x, max_y = analysis_geometry.bounds
    start_x = math.floor(min_x / size) * size
    start_y = math.floor(min_y / size) * size
    end_x = math.ceil(max_x / size) * size
    end_y = math.ceil(max_y / size) * size
    records: list[dict[str, Any]] = []
    for x in range(int(start_x), int(end_x), size):
        for y in range(int(start_y), int(end_y), size):
            cell = box(x, y, x + size, y + size)
            context_area = cell.intersection(analysis_geometry).area
            if context_area <= 0:
                continue
            incident_area = cell.intersection(incident_geometry).area
            records.append(
                {
                    "grid_id": f"E{x}_N{y}_{size}m",
                    "grid_size_m": size,
                    "context_overlap_m2": round(context_area, 3),
                    "context_overlap_share": round(context_area / cell.area, 6),
                    "incident_overlap_m2": round(incident_area, 3),
                    "incident_overlap_share": round(incident_area / cell.area, 6),
                    "geometry": cell,
                }
            )
    return gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:27700")


def incident_frames(
    incident_document: dict[str, Any], sites_document: dict[str, Any]
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    properties = incident_document["properties"]
    incident = gpd.GeoDataFrame(
        [
            {
                "incident_id": properties["incident_id"],
                "title": properties["title"],
                "scenario_kind": properties["scenario_kind"],
                "hazard_type": properties["hazard_type"],
                "status": properties["status"],
                "declared_severity": properties["declared_severity"],
                "valid_from": properties["valid_from"],
                "valid_until": properties["valid_until"],
                "confidence": properties["confidence"],
                "geometry_basis": properties["geometry_basis"]["kind"],
                "source_geometry_type": properties["geometry_basis"][
                    "source_geometry_type"
                ],
                "proxy_buffer_radius_m": properties["geometry_basis"][
                    "buffer_radius_m"
                ],
                "source_record_id": properties["source"].get(
                    "source_record_id"
                ),
            }
        ],
        geometry=[shape(incident_document["geometry"])],
        crs="EPSG:4326",
    ).to_crs(27700)
    if sites_document["features"]:
        sites = gpd.GeoDataFrame.from_features(
            sites_document["features"], crs="EPSG:4326"
        ).to_crs(27700)
    else:
        sites = gpd.GeoDataFrame(
            columns=["geometry"], geometry="geometry", crs="EPSG:4326"
        ).to_crs(27700)
    return incident, sites


def select_positive_area(
    frame: gpd.GeoDataFrame, mask_geometry: Any
) -> gpd.GeoDataFrame:
    selected = frame[frame.geometry.intersects(mask_geometry)].copy()
    if selected.empty:
        return selected
    selected["source_area_m2"] = selected.geometry.area
    clipped = selected.geometry.intersection(mask_geometry)
    selected["overlap_area_m2"] = clipped.area
    selected = selected[selected["overlap_area_m2"].gt(0)].copy()
    selected.geometry = clipped.loc[selected.index]
    selected["overlap_share"] = (
        selected["overlap_area_m2"] / selected["source_area_m2"]
    ).clip(upper=1).round(6)
    return selected


def add_time_safe_fire_context(
    joined: gpd.GeoDataFrame,
    *,
    event_valid_from: str,
    window_years: int = 3,
) -> tuple[gpd.GeoDataFrame, dict[str, Any], list[str]]:
    """Attach London-relative fire context using complete pre-event years only."""

    warnings: list[str] = []
    if not LFB_FIRE_ANNUAL.is_file() or not LFB_PLANNING_MANIFEST.is_file():
        return joined, {
            "available": False,
            "reason": (
                "LSOA fire baseline is missing; run "
                "python3 scripts/build_lfb_fire_baseline.py first."
            ),
        }, warnings
    annual = pd.read_csv(LFB_FIRE_ANNUAL, dtype={"LSOA21CD": "string"})
    available_years = sorted(int(year) for year in annual["calendar_year"].unique())
    event_time = pd.Timestamp(event_valid_from)
    latest_pre_event_year = event_time.year - 1
    end_year = min(latest_pre_event_year, max(available_years))
    start_year = max(min(available_years), end_year - window_years + 1)
    selected_years = list(range(start_year, end_year + 1))
    if not selected_years or end_year < min(available_years):
        return joined, {
            "available": False,
            "reason": "No complete LFB calendar year exists before the event.",
        }, warnings
    if len(selected_years) < window_years:
        warnings.append(
            f"Only {len(selected_years)} complete pre-event LFB years are available "
            f"for the requested {window_years}-year planning window."
        )
    window = annual[annual["calendar_year"].isin(selected_years)]
    if sorted(int(year) for year in window["calendar_year"].unique()) != selected_years:
        raise RuntimeError("LSOA fire annual panel has a missing year in the selected window")
    count_fields = [
        "total_fire_incidents",
        "primary_fire_incidents",
        "primary_dwelling_fire_incidents",
    ]
    counts = window.groupby("LSOA21CD", as_index=False)[count_fields].sum()
    enriched = joined.merge(counts, on="LSOA21CD", how="left", validate="one_to_one")
    for field in count_fields:
        enriched[field] = enriched[field].fillna(0).astype("int64")
    years = len(selected_years)
    enriched["fire_context_start_year"] = start_year
    enriched["fire_context_end_year"] = end_year
    enriched["fire_context_complete_years"] = years
    enriched["lsoa_area_km2"] = enriched.geometry.area / 1_000_000
    enriched["all_fire_annual_mean"] = (
        enriched["total_fire_incidents"] / years
    ).round(3)
    enriched["all_fire_density_per_km2_year"] = (
        enriched["total_fire_incidents"] / years / enriched["lsoa_area_km2"]
    ).round(3)
    enriched["primary_dwelling_fire_annual_rate_per_1000"] = (
        enriched["primary_dwelling_fire_incidents"]
        / years
        / enriched["population_total"]
        * 1_000
    ).round(3)
    ranked = {
        "all_fire_density_percentile": "all_fire_density_per_km2_year",
        "primary_dwelling_fire_rate_percentile": (
            "primary_dwelling_fire_annual_rate_per_1000"
        ),
        "older_65_plus_share_percentile": "older_65_plus_share",
        "disabled_share_percentile": "disabled_share",
        "no_car_households_share_percentile": "no_car_households_share",
    }
    for output, source in ranked.items():
        enriched[output] = (
            enriched[source].rank(method="average", pct=True).round(6)
        )

    planning_manifest = load_json(LFB_PLANNING_MANIFEST)
    threshold = float(
        planning_manifest.get("parameters", {}).get(
            "high_context_percentile", 0.8
        )
    )
    enriched["high_fire_rate_context_flag"] = (
        enriched["primary_dwelling_fire_rate_percentile"] >= threshold
    )
    for name in ("older_65_plus", "disabled", "no_car_households"):
        enriched[f"high_{name}_context_flag"] = (
            enriched[f"{name}_share_percentile"] >= threshold
        )
    enriched["high_fire_and_any_vulnerability_context_flag"] = (
        enriched["high_fire_rate_context_flag"]
        & enriched[
            [
                "high_older_65_plus_context_flag",
                "high_disabled_context_flag",
                "high_no_car_households_context_flag",
            ]
        ].any(axis=1)
    )
    warnings.extend(
        [
            "LSOA historical fire percentiles are descriptive comparisons, not "
            "future probabilities or causal risk scores.",
            "Primary-dwelling-fire rates use Census 2021 population as a stable "
            "screening denominator; numerator and denominator years differ.",
        ]
    )
    return enriched, {
        "available": True,
        "source_path": relative(LFB_FIRE_ANNUAL),
        "start_year": start_year,
        "end_year": end_year,
        "complete_year_count": years,
        "latest_year_rule": "last complete calendar year strictly before event year",
        "high_context_percentile_threshold": threshold,
        "method": (
            "London-wide empirical percentiles with tied values assigned their mean "
            "rank. Raw incident counts, area and Census population denominators are "
            "retained; no weighted composite is calculated."
        ),
    }, warnings


def lsoa_context_records(selected: gpd.GeoDataFrame) -> list[dict[str, Any]]:
    fields = [
        "LSOA21CD",
        "LSOA21NM",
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
    ]
    if not set(fields).issubset(selected.columns):
        return []
    records: list[dict[str, Any]] = []
    for row in selected[fields].itertuples(index=False, name=None):
        item: dict[str, Any] = {}
        for field, value in zip(fields, row, strict=True):
            if pd.isna(value):
                item[field] = None
            elif field.endswith("_flag"):
                item[field] = bool(value)
            elif field in {
                "total_fire_incidents",
                "primary_dwelling_fire_incidents",
            }:
                item[field] = int(value)
            elif field.startswith("LSOA"):
                item[field] = str(value)
            else:
                item[field] = float(value)
        records.append(item)
    return records


def load_lsoa_exposure(
    incident_geometry: Any,
    context_geometry: Any,
    *,
    event_valid_from: str,
    include_fire_context: bool,
) -> tuple[
    gpd.GeoDataFrame,
    gpd.GeoDataFrame,
    dict[str, Any],
    list[str],
]:
    boundaries = gpd.read_file(CANONICAL_BOUNDARIES)
    vulnerability = pd.read_csv(VULNERABILITY, dtype={"LSOA21CD": "string"})
    ptal = pd.read_csv(PTAL, dtype={"LSOA21CD": "string"})
    ptal_fields = ["LSOA21CD", "borough", "mean_AI", "MEAN_PTAL_2023"]
    joined = boundaries.merge(vulnerability, on=["LSOA21CD", "LSOA21NM"], validate="one_to_one")
    joined = joined.merge(ptal[ptal_fields], on="LSOA21CD", validate="one_to_one")
    warnings: list[str] = []
    fire_planning_summary: dict[str, Any] | None = None
    if include_fire_context:
        joined, fire_planning_summary, planning_warnings = add_time_safe_fire_context(
            joined, event_valid_from=event_valid_from
        )
        warnings.extend(planning_warnings)
    london_union = joined.geometry.union_all()
    incident_area = incident_geometry.area
    london_coverage = incident_geometry.intersection(london_union).area / incident_area
    if london_coverage <= 0:
        raise RuntimeError("Incident polygon does not intersect the canonical London LSOA layer")
    if london_coverage < 0.99:
        warnings.append(
            f"Only {london_coverage:.2%} of the incident polygon intersects canonical "
            "London geography; estimates exclude the remainder."
        )

    selected = select_positive_area(joined, incident_geometry)
    if selected.empty:
        raise RuntimeError("No positive-area LSOA intersection was found")
    proxies = {
        name: round(float((selected[column] * selected["overlap_share"]).sum()), 1)
        for name, column in COUNT_PROXY_FIELDS.items()
    }
    overlap_total = float(selected["overlap_area_m2"].sum())
    ptal_mean = None
    if overlap_total and selected["mean_AI"].notna().any():
        ptal_mean = round(
            float(
                (selected["mean_AI"] * selected["overlap_area_m2"]).sum()
                / overlap_total
            ),
            3,
        )
    ptal_distribution: dict[str, float] = {}
    if overlap_total:
        grouped = selected.groupby("MEAN_PTAL_2023", dropna=False)[
            "overlap_area_m2"
        ].sum()
        ptal_distribution = {
            str(level): round(float(area / overlap_total), 6)
            for level, area in grouped.sort_index().items()
        }
    summary = {
        "intersecting_lsoa_count": len(selected),
        "boroughs": sorted(selected["borough"].dropna().astype(str).unique()),
        "incident_london_coverage_share": round(float(london_coverage), 6),
        "area_weighted_count_proxies": proxies,
        "area_weighted_mean_accessibility_index": ptal_mean,
        "ptal_class_share_by_intersection_area": ptal_distribution,
        "method": (
            "Published LSOA counts multiplied by incident-area/LSOA-area. This assumes "
            "uniform within-LSOA distribution and is a screening proxy, not a headcount."
        ),
    }
    planning_context = gpd.GeoDataFrame(
        columns=["geometry"], geometry="geometry", crs="EPSG:27700"
    )
    if fire_planning_summary is not None:
        if fire_planning_summary.get("available"):
            planning_context = select_positive_area(joined, context_geometry)
            fire_planning_summary["context_lsoa_count"] = len(planning_context)
            fire_planning_summary["incident_lsoa_context"] = lsoa_context_records(
                selected
            )
        summary["historical_fire_planning_context"] = fire_planning_summary
    return selected, planning_context, summary, warnings


def osm_snapshot_covers(incident_geometry: Any) -> bool:
    if not OSM_CONTEXT.is_file() or not OSM_MANIFEST.is_file():
        return False
    try:
        manifest = load_json(OSM_MANIFEST)
    except (OSError, json.JSONDecodeError):
        return False
    entries: list[tuple[str, dict[str, Any]]] = []
    for section in ("sources", "derived"):
        value = manifest.get(section, [])
        if isinstance(value, dict):
            entries.append((section, value))
        elif isinstance(value, list):
            entries.extend((section, item) for item in value if isinstance(item, dict))
    context_verified = False
    for section, entry in entries:
        path_value = entry.get("path") or entry.get("local_path")
        expected = entry.get("sha256")
        if not path_value or not expected:
            if section == "derived":
                return False
            continue
        path = ROOT / str(path_value)
        if section == "sources" and not path.is_file():
            # Source download provenance remains in the original manifest;
            # the reviewer release verifies the derived snapshot independently.
            continue
        if (
            not path.is_file()
            or sha256_file(path) != expected
            or (
                entry.get("bytes") is not None
                and path.stat().st_size != int(entry["bytes"])
            )
        ):
            return False
        if section == "derived" and path.resolve() == OSM_CONTEXT.resolve():
            context_verified = True
    if not context_verified:
        return False
    layers = set(gpd.list_layers(OSM_CONTEXT)["name"])
    if "query_coverage" not in layers:
        return False
    coverage = gpd.read_file(
        OSM_CONTEXT, layer="query_coverage", bbox=incident_geometry.bounds
    )
    if coverage.empty:
        return False
    if coverage.crs.to_epsg() != 27700:
        coverage = coverage.to_crs(27700)
    return incident_geometry.difference(coverage.geometry.union_all()).area <= 1.0


def load_building_exposure(incident_geometry: Any) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    use_osm = osm_snapshot_covers(incident_geometry)
    if use_osm:
        candidates = gpd.read_file(
            OSM_CONTEXT, layer="buildings", bbox=incident_geometry.bounds
        )
        source_path = relative(OSM_CONTEXT)
        source_label = "OpenStreetMap context snapshot"
        provenance_status = "verified in data/external/osm/manifest.json"
    else:
        candidates = gpd.read_file(BUILDINGS, bbox=incident_geometry.bounds)
        source_path = relative(BUILDINGS)
        source_label = "bundled legacy building layer"
        provenance_status = "missing upstream URL/licence"
    if candidates.crs.to_epsg() != 27700:
        candidates = candidates.to_crs(27700)
    selected = select_positive_area(candidates, incident_geometry)
    intersected_area = float(selected["overlap_area_m2"].sum()) if not selected.empty else 0.0
    summary = {
        "intersecting_footprint_count": len(selected),
        "intersected_footprint_area_m2": round(intersected_area, 1),
        "incident_area_footprint_share": round(
            intersected_area / incident_geometry.area, 6
        ),
        "source_path": source_path,
        "source_label": source_label,
        "source_provenance_status": provenance_status,
        "required_attribution": "© OpenStreetMap contributors" if use_osm else None,
        "method": (
            "Count and clipped area of intersecting footprint polygons. No occupancy, "
            "damage, material or structural-safety inference is made."
        ),
    }
    return selected, summary


def load_landuse_exposure(
    incident_geometry: Any, incident_wgs84_geometry: Any
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    use_osm = osm_snapshot_covers(incident_geometry)
    if use_osm:
        candidates = gpd.read_file(
            OSM_CONTEXT, layer="land_surfaces", bbox=incident_geometry.bounds
        )
        source_path = relative(OSM_CONTEXT)
        source_label = "OpenStreetMap context snapshot"
        provenance_status = "verified in data/external/osm/manifest.json"
    else:
        candidates = gpd.read_file(
            LANDUSE, bbox=incident_wgs84_geometry.bounds
        ).to_crs(27700)
        source_path = relative(LANDUSE)
        source_label = "bundled legacy land-use layer"
        provenance_status = "missing upstream URL/licence"
    if candidates.crs.to_epsg() != 27700:
        candidates = candidates.to_crs(27700)
    selected = select_positive_area(candidates, incident_geometry)
    classes: list[dict[str, Any]] = []
    if not selected.empty:
        for landuse_class, group in selected.groupby("fclass", dropna=False):
            union_area = float(group.geometry.union_all().area)
            classes.append(
                {
                    "fclass": "unknown" if pd.isna(landuse_class) else str(landuse_class),
                    "feature_count": len(group),
                    "union_overlap_area_m2": round(union_area, 1),
                    "incident_area_share": round(union_area / incident_geometry.area, 6),
                }
            )
    classes.sort(key=lambda item: item["union_overlap_area_m2"], reverse=True)
    covered_area = float(selected.geometry.union_all().area) if not selected.empty else 0.0
    summary = {
        "intersecting_feature_count": len(selected),
        "union_covered_area_m2": round(covered_area, 1),
        "incident_area_covered_share": round(covered_area / incident_geometry.area, 6),
        "classes": classes,
        "source_path": source_path,
        "source_label": source_label,
        "source_provenance_status": provenance_status,
        "required_attribution": "© OpenStreetMap contributors" if use_osm else None,
        "method": (
            "Land-use geometries clipped to the incident. Class areas use a per-class "
            "union and classes may overlap. No authoritative completeness is assumed."
        ),
    }
    return selected, summary


def top_counts(values: pd.Series, *, limit: int = 5) -> dict[str, int]:
    counts = values.fillna("missing").astype(str).value_counts().head(limit)
    return {str(name): int(count) for name, count in counts.items()}


def load_fire_history(
    context_geometry: Any,
    incident_geometry: Any,
    *,
    valid_from: str,
    lookback_months: int,
    source_record_id: str | None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any], list[str]]:
    warnings: list[str] = []
    if not LFB_FIRES.is_file() or not LFB_MANIFEST.is_file():
        empty = gpd.GeoDataFrame(
            columns=["geometry"], geometry="geometry", crs="EPSG:27700"
        )
        summary = {
            "available": False,
            "lookback_months_requested": lookback_months,
            "reason": (
                "Prepared LFB fire history is missing; run "
                "python3 scripts/fetch_lfb_data.py first."
            ),
        }
        warnings.append(summary["reason"])
        return empty, summary, warnings

    event_time = pd.Timestamp(valid_from)
    if event_time.tzinfo is not None:
        event_time = event_time.tz_localize(None)
    requested_start = event_time - pd.DateOffset(months=lookback_months)
    manifest = load_json(LFB_MANIFEST)
    quality = manifest["quality"]
    coverage_start = pd.Timestamp(quality["fire_date_min"])
    coverage_end = pd.Timestamp(quality["fire_date_max"]) + pd.Timedelta(days=1)
    effective_start = max(requested_start, coverage_start)
    effective_end = min(event_time, coverage_end)

    candidates = gpd.read_file(LFB_FIRES, bbox=context_geometry.bounds)
    if candidates.crs.to_epsg() != 27700:
        candidates = candidates.to_crs(27700)
    call_times = pd.to_datetime(candidates["call_datetime_local"], errors="coerce")
    mask = call_times.ge(effective_start) & call_times.lt(effective_end)
    if source_record_id:
        mask &= candidates["incident_number"].ne(source_record_id)
    history = candidates.loc[mask & candidates.geometry.intersects(context_geometry)].copy()
    history["inside_analysis_polygon"] = history.geometry.intersects(incident_geometry)
    history["distance_to_analysis_polygon_m"] = (
        history.geometry.distance(incident_geometry).round(1)
    )

    if requested_start < coverage_start:
        warnings.append(
            "Requested LFB lookback predates the prepared 2018-01-01 coverage; "
            "the historical window is left-truncated."
        )
    if event_time > coverage_end:
        warnings.append(
            "The scenario time is later than the LFB snapshot cutoff; the history "
            "ends at 2026-07-31."
        )
    warnings.append(
        "Historical LFB incident frequency is descriptive context, not a predicted "
        "probability or a live fire-spread signal."
    )
    warnings.append(
        "LFB incident points use published 50 m rounded coordinates; boundary-edge "
        "assignments and short distances are approximate."
    )

    attendance = pd.to_numeric(
        history.get("first_pump_attendance_seconds"), errors="coerce"
    ).dropna()
    summary = {
        "available": True,
        "source_path": relative(LFB_FIRES),
        "source_snapshot_cutoff": quality["fire_date_max"],
        "lookback_months_requested": lookback_months,
        "requested_start_local": requested_start.isoformat(),
        "effective_start_local": effective_start.isoformat(),
        "as_of_exclusive_local": effective_end.isoformat(),
        "prior_fire_count_in_context": len(history),
        "prior_fire_count_in_analysis_polygon": int(
            history["inside_analysis_polygon"].sum()
        ),
        "fire_class_counts_in_context": top_counts(history["fire_class"]),
        "property_category_counts_in_context": top_counts(
            history["property_category"]
        ),
        "median_first_pump_attendance_seconds": (
            round(float(attendance.median()), 1) if not attendance.empty else None
        ),
        "method": (
            "Prior LFB fire points within the buffered analysis context and the "
            "declared lookback window; the focal record is excluded by ID and the "
            "event time is an exclusive upper bound."
        ),
    }
    return history, summary, warnings


def prepare_response_sites(
    sites: gpd.GeoDataFrame, incident_geometry: Any, actionable: int
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    sites = sites.copy()
    sites["distance_to_incident_m"] = sites.geometry.distance(incident_geometry).round(1)
    routing_status = "enabled_for_prototype" if actionable else "disabled"
    reason = (
        None
        if actionable
        else "No verified, open response site with declared capacity is available."
    )
    return sites, {
        "candidate_count": len(sites),
        "operationally_actionable_count": actionable,
        "routing_status": routing_status,
        "routing_block_reason": reason,
        "distance_method": "Straight-line geometry distance; not a network travel distance.",
    }


def write_analysis_geopackage(
    output: Path,
    layers: list[tuple[str, gpd.GeoDataFrame]],
) -> None:
    temp = output.with_name(f".{output.stem}.tmp.gpkg")
    temp.unlink(missing_ok=True)
    first = True
    for layer_name, frame in layers:
        if frame.empty:
            continue
        frame.to_file(
            temp,
            layer=layer_name,
            driver="GPKG",
            mode="w" if first else "a",
        )
        first = False
    if first:
        raise RuntimeError("No non-empty analysis layers were generated")
    os.replace(temp, output)


def render_report(summary: dict[str, Any]) -> str:
    incident = summary["incident"]
    social = summary["social_and_access"]
    proxy = social["area_weighted_count_proxies"]
    buildings = summary["building_exposure"]
    landuse = summary["landuse_exposure"]
    response = summary["response_sites"]
    fire_history = summary.get("fire_history")
    fire_planning = social.get("historical_fire_planning_context")
    synthetic_banner = ""
    if incident["scenario_kind"] == "synthetic":
        synthetic_banner = (
            "> **SYNTHETIC EXERCISE — Not a real incident, verified facility status, or operational recommendation.**\n\n"
        )
    geometry_banner = ""
    geometry_basis = incident["geometry_basis"]
    if geometry_basis["kind"] == "analytical_proxy":
        geometry_banner = (
            "> **Spatial scope review: the polygon below is an analytical proxy generated from an observed point, "
            "not a measured fire perimeter or spread prediction.**\n\n"
        )
    landuse_lines = "\n".join(
        f"- `{item['fclass']}`: {item['union_overlap_area_m2']:,.1f} m² "
        f"({item['incident_area_share']:.1%} of incident area)"
        for item in landuse["classes"][:5]
    ) or "- No intersecting land-use features."
    osm_attribution = ""
    if buildings.get("required_attribution"):
        osm_attribution = (
            "\n- OSM attribution: © OpenStreetMap contributors; licensed under ODbL 1.0."
        )
    warnings = "\n".join(f"- {warning}" for warning in summary["warnings"])
    if not warnings:
        warnings = "- No additional runtime warnings."
    fire_history_section = ""
    if fire_history is not None:
        if fire_history["available"]:
            class_lines = ", ".join(
                f"{name} {count:,}"
                for name, count in fire_history[
                    "fire_class_counts_in_context"
                ].items()
            ) or "None"
            fire_history_section = f"""
## LFB historical fire context

- Effective window: {fire_history['effective_start_local']} to {fire_history['as_of_exclusive_local']} (exclusive end)
- Prior fires in the context area: {fire_history['prior_fire_count_in_context']:,}; within the analysis polygon: {fire_history['prior_fire_count_in_analysis_polygon']:,}
- Classes: {class_lines}
- Median first-pump attendance time: {fire_history['median_first_pump_attendance_seconds']} seconds

These descriptive counts summarize historical attendance records, not future probabilities, live fire conditions, or causal risk scores.
"""
        else:
            fire_history_section = f"""
## LFB historical fire context

- Not loaded: {fire_history['reason']}
"""
    fire_planning_section = ""
    if fire_planning is not None:
        if fire_planning["available"]:
            rows = fire_planning.get("incident_lsoa_context", [])
            row_lines = "\n".join(
                "- `{code}` {name}: {fires:,} fires over the complete window, including "
                "{dwelling:,} primary dwelling fires; annual dwelling fire rate "
                "{rate:.3f} per 1,000 residents, London percentile {pct:.1%}".format(
                    code=row["LSOA21CD"],
                    name=row["LSOA21NM"],
                    fires=row["total_fire_incidents"],
                    dwelling=row["primary_dwelling_fire_incidents"],
                    rate=row["primary_dwelling_fire_annual_rate_per_1000"],
                    pct=row["primary_dwelling_fire_rate_percentile"],
                )
                for row in rows
            ) or "- No LSOAs intersect the incident area."
            fire_planning_section = f"""
## LSOA historical planning context

- Leakage-free window: {fire_planning['start_year']}–{fire_planning['end_year']}, using only complete years before the incident year
- LSOAs intersecting the context area: {fire_planning['context_lsoa_count']}
- Percentile threshold: {fire_planning['high_context_percentile_threshold']:.0%}; a transparent screening flag, not a risk category

{row_lines}

Raw counts, areas, and Census 2021 population denominators are retained separately; no weighted composite score is calculated here.
"""
        else:
            fire_planning_section = f"""
## LSOA historical planning context

- Not loaded: {fire_planning['reason']}
"""
    return f"""# GridGuard scenario brief

{synthetic_banner}{geometry_banner}Generated: {summary['run']['generated_at_utc']}

Incident: `{incident['incident_id']}` — {incident['title']}

## Spatial scope

- Hazard: `{incident['hazard_type']}`; status: `{incident['status']}`; source-record confidence: {incident['confidence']:.2f}
- Analysis polygon: {incident['area_km2']:.3f} km²; context buffer: {incident['context_buffer_m']:,} m
- Polygon basis: `{geometry_basis['kind']}`; {geometry_basis['method']}
- Fixed BNG-aligned grid: {summary['grid']['cell_count']} cells of {summary['grid']['cell_size_m']:,} m × {summary['grid']['cell_size_m']:,} m
- Intersecting boroughs: {', '.join(summary['boroughs'])}

## Exposure screening

- Building footprints: {buildings['intersecting_footprint_count']:,} intersecting features, with {buildings['intersected_footprint_area_m2']:,.1f} m² of clipped area; source: {buildings['source_label']}. This measures geometric exposure, not damage, occupancy, or structural risk.
- Land/surface: {landuse['intersecting_feature_count']:,} features; source: {landuse['source_label']}; excluded from composite scoring.{osm_attribution}

Largest land-use overlaps:

{landuse_lines}

## Social and transport proxies

The incident polygon has positive-area intersections with {social['intersecting_lsoa_count']} LSOAs; the London geography covers {social['incident_london_coverage_share']:.2%} of the incident area.

- Area-weighted population proxy: {proxy['population']:,.1f}
- Children aged 0–14 proxy: {proxy['children_0_14']:,.1f}
- Adults aged 65+ proxy: {proxy['older_65_plus']:,.1f}
- Disabled residents proxy: {proxy['disabled']:,.1f}
- Households without a car proxy: {proxy['no_car_households']:,.1f}
- Area-weighted PTAL accessibility index: {social['area_weighted_mean_accessibility_index']}

These counts are area-weighted screening proxies assuming a uniform distribution within each LSOA, not actual affected population counts.

{fire_history_section}

{fire_planning_section}

## Human decision review

- Response-site inputs: {response['candidate_count']}; operationally actionable: {response['operationally_actionable_count']}
- Routing status: `{response['routing_status']}`
- Reason: {response['routing_block_reason'] or 'Minimum site-validation checks passed; any subsequent routes remain prototype outputs.'}

## Warnings and limitations

{warnings}

- This research and planning prototype is not intended for real emergency dispatch.
- Water bodies do not measure flood risk; footprints do not measure structural vulnerability; straight-line distances are not traversable routes.
- Detailed fields, layers, and data lineage are available in `analysis.gpkg`, `summary.json`, and `run-manifest.json`.
"""


def shapefile_components(path: Path) -> list[Path]:
    return [
        path.with_suffix(suffix)
        for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg")
        if path.with_suffix(suffix).exists()
    ]


def input_manifest_entry(path: Path, *, role: str, provenance: str) -> dict[str, Any]:
    return {
        "path": relative(path),
        "role": role,
        "provenance_status": provenance,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def software_provenance() -> dict[str, Any]:
    packages: dict[str, str] = {}
    for name in ("geopandas", "pandas", "pyproj", "shapely"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "not-installed"
    scripts = [
        Path(__file__).resolve(),
        ROOT / "scripts" / "validate_scenario.py",
        ROOT / "scripts" / "render_dashboard.py",
        ROOT / "scripts" / "build_lfb_fire_baseline.py",
    ]
    return {
        "python": platform.python_version(),
        "packages": packages,
        "pipeline_files": [
            input_manifest_entry(
                path,
                role="executable pipeline source",
                provenance="local source snapshot",
            )
            for path in scripts
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incident", type=Path, default=DEFAULT_INCIDENT)
    parser.add_argument("--sites", type=Path, default=DEFAULT_SITES)
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="default: outputs/<incident_id>",
    )
    args = parser.parse_args()

    incident_document = load_json(args.incident)
    sites_document = load_json(args.sites)
    incident_errors, incident_warnings = validate_incident(incident_document)
    incident_id = incident_document.get("properties", {}).get("incident_id")
    site_errors, site_warnings, actionable = validate_sites(
        sites_document,
        incident_id=incident_id if isinstance(incident_id, str) else None,
    )
    errors = [*incident_errors, *site_errors]
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    assert isinstance(incident_id, str)
    output_dir = args.output_dir or ROOT / "outputs" / incident_id
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = utc_now()

    incident_frame, sites = incident_frames(incident_document, sites_document)
    incident_geometry = incident_frame.geometry.iloc[0]
    incident_wgs84_geometry = shape(incident_document["geometry"])
    properties = incident_document["properties"]
    context_buffer = properties["analysis"]["context_buffer_m"]
    grid_size = properties["analysis"]["grid_size_m"]
    context_geometry = incident_geometry.buffer(context_buffer)
    context_frame = gpd.GeoDataFrame(
        [
            {
                "incident_id": incident_id,
                "context_buffer_m": context_buffer,
                "area_m2": round(context_geometry.area, 3),
            }
        ],
        geometry=[context_geometry],
        crs="EPSG:27700",
    )
    grid = make_grid(context_geometry, incident_geometry, grid_size)

    print("Loading canonical LSOA, Census 2021 and PTAL data...")
    lsoa, lsoa_fire_context, social_summary, spatial_warnings = load_lsoa_exposure(
        incident_geometry,
        context_geometry,
        event_valid_from=properties["valid_from"],
        include_fire_context=properties["hazard_type"] == "fire",
    )
    print("Calculating building footprint exposure...")
    buildings, building_summary = load_building_exposure(incident_geometry)
    print("Calculating land-use geometry overlap...")
    landuse, landuse_summary = load_landuse_exposure(
        incident_geometry, incident_wgs84_geometry
    )
    boroughs = social_summary["boroughs"]
    fire_history = None
    fire_history_frame = gpd.GeoDataFrame(
        columns=["geometry"], geometry="geometry", crs="EPSG:27700"
    )
    fire_warnings: list[str] = []
    if properties["hazard_type"] == "fire":
        fire_history_frame, fire_history, fire_warnings = load_fire_history(
            context_geometry,
            incident_geometry,
            valid_from=properties["valid_from"],
            lookback_months=properties["analysis"].get(
                "fire_history_lookback_months", 24
            ),
            source_record_id=properties["source"].get("source_record_id"),
        )
    sites, response_summary = prepare_response_sites(
        sites, incident_geometry, actionable
    )
    warnings = [
        *incident_warnings,
        *site_warnings,
        *spatial_warnings,
        *fire_warnings,
    ]
    if building_summary["source_provenance_status"].startswith("verified"):
        warnings.append(
            "OSM buildings and tagged land/surface features reflect the retrieval-time "
            "map, not necessarily the event-date inventory; volunteered-data "
            "completeness and tagging are not guaranteed."
        )
    else:
        warnings.append(
            "Legacy building and land-use layers lack verified upstream source "
            "metadata; run scripts/fetch_osm_context.py to replace them in the demo."
        )

    summary = {
        "schema_version": 3,
        "run": {
            "generated_at_utc": generated_at,
            "analysis_crs": "EPSG:27700",
            "display_crs": "OGC:CRS84 (longitude, latitude)",
            "transformation_note": (
                "PROJ network disabled; local fallback transform used for scenario "
                "WGS84→BNG and is not survey-grade."
            ),
        },
        "incident": {
            "incident_id": incident_id,
            "title": properties["title"],
            "scenario_kind": properties["scenario_kind"],
            "hazard_type": properties["hazard_type"],
            "status": properties["status"],
            "declared_severity": properties["declared_severity"],
            "confidence": properties["confidence"],
            "valid_from": properties["valid_from"],
            "valid_until": properties["valid_until"],
            "area_km2": round(float(incident_geometry.area / 1e6), 6),
            "context_buffer_m": context_buffer,
            "geometry_basis": properties["geometry_basis"],
            "source": properties["source"],
        },
        "boroughs": boroughs,
        "grid": {
            "cell_size_m": grid_size,
            "cell_count": len(grid),
            "alignment": "British National Grid multiples of cell_size_m",
        },
        "building_exposure": building_summary,
        "landuse_exposure": landuse_summary,
        "social_and_access": social_summary,
        "fire_history": fire_history,
        "response_sites": response_summary,
        "warnings": warnings,
    }

    analysis_path = output_dir / "analysis.gpkg"
    summary_path = output_dir / "summary.json"
    report_path = output_dir / "report.md"
    dashboard_path = output_dir / "dashboard.html"
    manifest_path = output_dir / "run-manifest.json"
    write_analysis_geopackage(
        analysis_path,
        [
            ("incident", incident_frame),
            ("analysis_context", context_frame),
            ("grid", grid),
            ("lsoa_exposure_proxy", lsoa),
            ("lsoa_fire_planning_context", lsoa_fire_context),
            ("building_footprints", buildings),
            ("landuse_overlap", landuse),
            ("historical_lfb_fires", fire_history_frame),
            ("response_site_candidates", sites),
        ],
    )
    atomic_write_text(summary_path, json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    atomic_write_text(report_path, render_report(summary))
    write_dashboard(
        summary,
        {
            "incident": incident_frame,
            "analysis_context": context_frame,
            "grid": grid,
            "lsoa_fire_planning_context": lsoa_fire_context,
            "building_footprints": buildings,
            "landuse_overlap": landuse,
            "historical_lfb_fires": fire_history_frame,
            "response_site_candidates": sites,
        },
        dashboard_path,
    )

    data_inputs = [
        input_manifest_entry(args.incident, role="incident contract input", provenance="declared"),
        input_manifest_entry(args.sites, role="response-site contract input", provenance="declared"),
        input_manifest_entry(
            CANONICAL_BOUNDARIES,
            role="canonical LSOA21 geometry",
            provenance="verified in data/external/ons/manifest.json",
        ),
        input_manifest_entry(
            VULNERABILITY,
            role="Census 2021 indicators",
            provenance="verified in data/external/ons/manifest.json",
        ),
        input_manifest_entry(
            PTAL,
            role="2023 public transport accessibility",
            provenance="verified in data/external/tfl/manifest.json",
        ),
    ]
    if fire_history is not None and fire_history.get("available"):
        data_inputs.extend(
            [
                input_manifest_entry(
                    LFB_FIRES,
                    role="privacy-minimised historical LFB fire incident points",
                    provenance="verified in data/external/lfb/manifest.json",
                ),
                input_manifest_entry(
                    LFB_MANIFEST,
                    role="LFB source and processing lineage",
                    provenance="derived manifest with pinned source hashes",
                ),
            ]
        )
    planning_summary = social_summary.get("historical_fire_planning_context")
    if planning_summary is not None and planning_summary.get("available"):
        data_inputs.extend(
            [
                input_manifest_entry(
                    LFB_FIRE_ANNUAL,
                    role="complete-year LSOA fire count panel",
                    provenance="verified in data/external/lfb/planning-context-manifest.json",
                ),
                input_manifest_entry(
                    LFB_PLANNING_MANIFEST,
                    role="LSOA fire planning context lineage",
                    provenance="derived manifest with explicit temporal and ranking methods",
                ),
            ]
        )
    if building_summary["source_provenance_status"].startswith("verified"):
        data_inputs.extend(
            [
                input_manifest_entry(
                    OSM_CONTEXT,
                    role="OSM building and tagged land/surface context",
                    provenance="verified in data/external/osm/manifest.json; ODbL",
                ),
                input_manifest_entry(
                    OSM_MANIFEST,
                    role="OSM query, licence and snapshot lineage",
                    provenance="source and derived manifest with pinned hashes",
                ),
            ]
        )
    else:
        for component in shapefile_components(BUILDINGS):
            data_inputs.append(
                input_manifest_entry(
                    component,
                    role="building footprint source component",
                    provenance="missing upstream URL/licence",
                )
            )
        for component in shapefile_components(LANDUSE):
            data_inputs.append(
                input_manifest_entry(
                    component,
                    role="land-use source component",
                    provenance="missing upstream URL/licence",
                )
            )

    run_manifest = {
        "schema_version": 2,
        "generated_at_utc": generated_at,
        "incident_id": incident_id,
        "data_inputs": data_inputs,
        "software": software_provenance(),
        "outputs": [
            input_manifest_entry(
                analysis_path, role="multi-layer spatial analysis", provenance="derived"
            ),
            input_manifest_entry(
                summary_path, role="machine-readable result", provenance="derived"
            ),
            input_manifest_entry(
                report_path, role="human-readable result", provenance="derived"
            ),
            input_manifest_entry(
                dashboard_path,
                role="portable interactive evidence dashboard",
                provenance="derived; embedded GeoJSON; no remote runtime dependencies",
            ),
        ],
        "decision_gate": response_summary,
    }
    atomic_write_text(
        manifest_path, json.dumps(run_manifest, ensure_ascii=False, indent=2) + "\n"
    )

    print(f"Scenario complete: {incident_id}")
    print(f"  {relative(report_path)}")
    print(f"  {relative(summary_path)}")
    print(f"  {relative(analysis_path)}")
    print(f"  {relative(dashboard_path)}")
    print(f"  routing: {response_summary['routing_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
