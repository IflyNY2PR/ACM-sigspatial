#!/usr/bin/env python3
"""Deterministic four-stage resilience workflow for the bundled London demo.

The module deliberately separates published observations from exercise inputs.  It
turns both into a repeatable 1 km grid assessment, then applies a human-selected
objective and risk tolerance to create routes, allocations and response actions.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import os
import threading
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import pandas as pd
from pyproj.transformer import TransformerGroup
from shapely.geometry import LineString, Point, box, mapping
from shapely.ops import transform as transform_geometry


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "data" / "scenarios" / "somerset-house-resilience-demo.json"
REVIEWER_DATA = ROOT / "data" / "reviewer-demo"


def _case_input(snapshot_name: str, full_relative_path: str) -> Path:
    """Prefer the exact bundled case subset; retain the full-checkout fallback."""

    snapshot = REVIEWER_DATA / snapshot_name
    return snapshot if snapshot.is_file() else ROOT / full_relative_path


OSM_PATH = _case_input("osm-context.gpkg", "data/external/osm/derived/gridguard_demo_osm_context.gpkg")
LSOA_PATH = _case_input("lsoa-boundaries.gpkg", "data/external/ons/derived/london_lsoa_2021_bgc_v5.gpkg")
CENSUS_PATH = _case_input("census.csv", "data/external/ons/derived/london_census_2021_vulnerability.csv")
PTAL_PATH = _case_input("transport-access.csv", "data/external/tfl/derived/london_lsoa_ptal_2023.csv")
LFB_PATH = _case_input("historical-fires.gpkg", "data/external/lfb/derived/lfb_fires_2018_onwards.gpkg")
ROAD_PATH = _case_input("street-network.shp", "data/Shapefiles_London/01_LondonStreetNetwork.shp")
HOUSING_PATH = _case_input("housing.csv", "data/housing.csv")

OBJECTIVE_LABELS = {
    "protect_people": "Protect people first",
    "protect_cultural_assets": "Protect cultural assets",
    "maintain_transport_access": "Keep access routes open",
}
RISK_LABELS = {
    "cautious": "Cautious",
    "balanced": "Balanced",
    "rapid": "Rapid",
}
OUTPUT_NAMES = (
    "dashboard.html",
    "workflow-result.json",
    "response-plan.json",
    "action-guide.md",
    "vulnerability-grid.geojson",
    "response-routes.geojson",
    "analysis.gpkg",
    "run-manifest.json",
)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise RuntimeError(f"Expected a JSON object: {path}")
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path.resolve())


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def normalise(values: list[float]) -> list[float]:
    if not values:
        return []
    low, high = min(values), max(values)
    if math.isclose(low, high):
        return [0.5 for _ in values]
    return [(value - low) / (high - low) for value in values]


def round_value(value: Any, digits: int = 3) -> Any:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return round(value, digits)
    return value


@lru_cache(maxsize=4)
def _finite_transformer(source: int, target: int, sample: tuple[float, float]):
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="Best transformation is not available due to missing Grid"
        )
        group = TransformerGroup(source, target, always_xy=True, allow_ballpark=True)
    for transformer in group.transformers:
        x, y = transformer.transform(*sample)
        if math.isfinite(x) and math.isfinite(y):
            return transformer
    raise RuntimeError(f"No usable coordinate transform from EPSG:{source} to EPSG:{target}")


def _to_wgs84(geometry: Any) -> Any:
    transformer = _finite_transformer(27700, 4326, (530750, 180750))
    return transform_geometry(transformer.transform, geometry)


def frame_to_geojson(frame: gpd.GeoDataFrame) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for record in frame.to_dict("records"):
        geometry = record.pop("geometry")
        properties = {
            key: round_value(value)
            for key, value in record.items()
            if not isinstance(value, (list, dict))
        }
        for key, value in record.items():
            if isinstance(value, (list, dict)):
                properties[key] = value
        features.append(
            {
                "type": "Feature",
                "properties": properties,
                "geometry": mapping(_to_wgs84(geometry)),
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _material(building_type: Any) -> tuple[str, float, float, int]:
    value = str(building_type or "").lower()
    if value in {"church", "cathedral", "chapel", "civic", "government"}:
        return "masonry", 0.42, 0.68, 4
    if value in {"industrial", "warehouse", "commercial"}:
        return "steel / masonry", 0.38, 0.52, 3
    if value in {"apartments", "hotel", "office"}:
        return "mixed masonry", 0.46, 0.61, 5
    if value in {"house", "residential", "terrace", "detached"}:
        return "mixed residential", 0.58, 0.55, 3
    return "mixed urban", 0.5, 0.58, 3


def _make_grid(config: dict[str, Any]) -> tuple[Any, gpd.GeoDataFrame]:
    target = config["target_area"]
    half = target["size_m"] / 2
    minx = target["center_easting"] - half
    miny = target["center_northing"] - half
    maxx = target["center_easting"] + half
    maxy = target["center_northing"] + half
    area = box(minx, miny, maxx, maxy)
    size = target["cell_size_m"]
    count = int(target["size_m"] / size)
    records: list[dict[str, Any]] = []
    geometries = []
    for row in range(count):
        for column in range(count):
            x0 = minx + column * size
            y1 = maxy - row * size
            geometries.append(box(x0, y1 - size, x0 + size, y1))
            records.append(
                {
                    "cell_id": f"G{row + 1}-{column + 1}",
                    "grid_row": row + 1,
                    "grid_column": column + 1,
                }
            )
    return area, gpd.GeoDataFrame(records, geometry=geometries, crs="EPSG:27700")


@dataclass
class AnalysisBundle:
    config: dict[str, Any]
    context: dict[str, Any]
    assessment: dict[str, Any]
    area: gpd.GeoDataFrame
    grid: gpd.GeoDataFrame
    buildings: gpd.GeoDataFrame
    land: gpd.GeoDataFrame
    fires: gpd.GeoDataFrame
    lsoa: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame


_CACHE: AnalysisBundle | None = None
_CACHE_LOCK = threading.Lock()


def _load_bundle() -> AnalysisBundle:
    global _CACHE
    with _CACHE_LOCK:
        if _CACHE is None:
            _CACHE = _build_bundle()
        return _CACHE


def _copy_bundle(bundle: AnalysisBundle) -> AnalysisBundle:
    return AnalysisBundle(
        config=json.loads(json.dumps(bundle.config)),
        context=json.loads(json.dumps(bundle.context)),
        assessment=json.loads(json.dumps(bundle.assessment)),
        area=bundle.area.copy(),
        grid=bundle.grid.copy(),
        buildings=bundle.buildings.copy(),
        land=bundle.land.copy(),
        fires=bundle.fires.copy(),
        lsoa=bundle.lsoa.copy(),
        roads=bundle.roads.copy(),
    )


def _build_bundle() -> AnalysisBundle:
    config = load_json(CONFIG_PATH)
    area_geometry, grid = _make_grid(config)
    target = config["target_area"]
    minx, miny, maxx, maxy = area_geometry.bounds
    context_geometry = Point(target["center_easting"], target["center_northing"]).buffer(
        target["context_radius_m"]
    )

    buildings = gpd.read_file(OSM_PATH, layer="buildings", bbox=area_geometry.bounds)
    buildings = buildings[buildings.geometry.intersects(area_geometry)].copy()
    buildings["footprint_area_m2"] = buildings.geometry.intersection(area_geometry).area
    mapped = buildings["building"].apply(_material)
    buildings["material_class"] = mapped.str[0]
    buildings["fire_material_factor"] = mapped.str[1]
    buildings["seismic_material_factor"] = mapped.str[2]
    buildings["estimated_floors"] = mapped.str[3]
    buildings["estimated_volume_m3"] = (
        buildings["footprint_area_m2"] * buildings["estimated_floors"] * 3.2
    )

    land = gpd.read_file(OSM_PATH, layer="land_surfaces", bbox=area_geometry.bounds)
    land = land[land.geometry.intersects(area_geometry)].copy()
    land["surface_class"] = land.apply(
        lambda item: next(
            (
                f"{key}:{item[key]}"
                for key in ("water", "natural", "landuse", "leisure")
                if key in item and pd.notna(item[key])
            ),
            "other",
        ),
        axis=1,
    )

    lsoa = gpd.read_file(
        LSOA_PATH, layer="lsoa_2021_london", bbox=area_geometry.bounds
    )
    lsoa = lsoa[lsoa.geometry.intersects(area_geometry)].copy()
    census = pd.read_csv(CENSUS_PATH)
    ptal = pd.read_csv(PTAL_PATH)
    housing = pd.read_csv(
        HOUSING_PATH,
        usecols=["LSOA code", "Year ending Mar 2023"],
        na_values=[":"],
        thousands=",",
    ).rename(
        columns={
            "LSOA code": "LSOA21CD",
            "Year ending Mar 2023": "median_property_value_gbp",
        }
    )
    lsoa = lsoa.merge(census, on="LSOA21CD", how="left", suffixes=("", "_census"))
    lsoa = lsoa.merge(
        ptal[["LSOA21CD", "borough", "mean_AI", "MEAN_PTAL_2023"]],
        on="LSOA21CD",
        how="left",
    )
    lsoa = lsoa.merge(housing, on="LSOA21CD", how="left")
    lsoa["source_area_m2"] = lsoa.geometry.area

    event_end = pd.Timestamp(config["scenario_time"]).tz_localize(None)
    event_start = event_end - pd.DateOffset(months=24)
    fires = gpd.read_file(LFB_PATH, layer="fire_incidents", bbox=context_geometry.bounds)
    calls = pd.to_datetime(fires["call_datetime_local"], errors="coerce")
    fires = fires[
        (calls >= event_start)
        & (calls < event_end)
        & fires.geometry.intersects(context_geometry)
        & (fires["incident_number"] != "136884-17082024")
    ].copy()

    road_bbox = (minx - 800, miny - 800, maxx + 800, maxy + 800)
    roads = gpd.read_file(ROAD_PATH, bbox=road_bbox)
    roads = roads[roads.geometry.intersects(box(*road_bbox))].copy()

    water = land[
        land["surface_class"].str.contains("water", case=False, na=False)
    ].geometry
    shelter_points = [
        Point(item["easting"], item["northing"]) for item in config["shelters"]
    ]
    road_union = roads.geometry.union_all()
    area_m2 = float(target["cell_size_m"] ** 2)

    for index, cell in grid.iterrows():
        geometry = cell.geometry
        centroid = geometry.centroid
        row = int(cell["grid_row"]) - 1
        column = int(cell["grid_column"]) - 1

        local_buildings = buildings[buildings.geometry.intersects(geometry)]
        clipped_areas = local_buildings.geometry.intersection(geometry).area
        grid.loc[index, "building_count"] = len(local_buildings)
        grid.loc[index, "building_footprint_m2"] = float(clipped_areas.sum())
        grid.loc[index, "building_area_ratio"] = clamp(clipped_areas.sum() / area_m2)
        if len(local_buildings):
            area_weights = clipped_areas / max(float(clipped_areas.sum()), 1.0)
            grid.loc[index, "building_volume_m3"] = float(
                (
                    clipped_areas
                    * local_buildings["estimated_floors"].to_numpy()
                    * 3.2
                ).sum()
            )
            grid.loc[index, "fire_material_factor"] = float(
                (local_buildings["fire_material_factor"].to_numpy() * area_weights).sum()
            )
            grid.loc[index, "seismic_material_factor"] = float(
                (local_buildings["seismic_material_factor"].to_numpy() * area_weights).sum()
            )
            grid.loc[index, "dominant_material"] = str(
                local_buildings.groupby("material_class")["footprint_area_m2"]
                .sum()
                .idxmax()
            )
        else:
            grid.loc[index, "building_volume_m3"] = 0.0
            grid.loc[index, "fire_material_factor"] = 0.25
            grid.loc[index, "seismic_material_factor"] = 0.25
            grid.loc[index, "dominant_material"] = "open space"

        local_land = land[land.geometry.intersects(geometry)]
        covered = (
            local_land.geometry.intersection(geometry).union_all().area
            if len(local_land)
            else 0.0
        )
        grid.loc[index, "mapped_surface_ratio"] = clamp(covered / area_m2)
        grid.loc[index, "open_surface_ratio"] = clamp(
            1.0 - float(grid.loc[index, "building_area_ratio"])
        )
        grid.loc[index, "water_distance_m"] = (
            float(water.distance(centroid).min()) if len(water) else 1000.0
        )

        local_fires = fires[fires.geometry.intersects(geometry)]
        grid.loc[index, "historical_fire_count"] = len(local_fires)

        overlaps: list[tuple[pd.Series, float]] = []
        for _, zone in lsoa[lsoa.geometry.intersects(geometry)].iterrows():
            overlap = float(zone.geometry.intersection(geometry).area)
            if overlap > 0:
                overlaps.append((zone, overlap))
        overlap_total = sum(value for _, value in overlaps)
        count_fields = {
            "population_estimate": "population_total",
            "children_estimate": "children_0_14_count",
            "older_estimate": "older_65_plus_count",
            "disabled_estimate": "disabled_count",
            "households_estimate": "households_total",
            "no_car_households_estimate": "no_car_households_count",
        }
        for output_field, source_field in count_fields.items():
            grid.loc[index, output_field] = sum(
                float(zone.get(source_field, 0) or 0)
                * overlap
                / max(float(zone["source_area_m2"]), 1.0)
                for zone, overlap in overlaps
            )
        mean_fields = {
            "children_share": "children_0_14_share",
            "older_share": "older_65_plus_share",
            "disabled_share": "disabled_share",
            "no_car_share": "no_car_households_share",
            "accessibility_index": "mean_AI",
            "median_property_value_gbp": "median_property_value_gbp",
        }
        for output_field, source_field in mean_fields.items():
            valid = [
                (zone, overlap)
                for zone, overlap in overlaps
                if pd.notna(zone.get(source_field))
            ]
            valid_total = sum(value for _, value in valid)
            grid.loc[index, output_field] = (
                sum(float(zone[source_field]) * overlap for zone, overlap in valid)
                / valid_total
                if valid_total
                else 0.0
            )
        grid.loc[index, "census_coverage_ratio"] = clamp(overlap_total / area_m2)
        grid.loc[index, "road_distance_m"] = float(centroid.distance(road_union))
        grid.loc[index, "nearest_shelter_distance_m"] = min(
            centroid.distance(point) for point in shelter_points
        )

        pattern = (row * 2 + column) % 4
        texture = config["soil_model"]["textures"][pattern]
        grid.loc[index, "soil_texture"] = texture
        grid.loc[index, "soil_bearing_capacity_kpa"] = [195, 172, 158, 148][pattern]
        grid.loc[index, "soil_water_storage_mm"] = [88, 112, 128, 136][pattern]
        grid.loc[index, "soil_infiltration_mm_h"] = [12.5, 8.0, 5.2, 3.8][pattern]

    fire_norm = normalise(grid["historical_fire_count"].astype(float).tolist())
    building_norm = normalise(grid["building_area_ratio"].astype(float).tolist())
    volume_norm = normalise(grid["building_volume_m3"].astype(float).tolist())
    impervious_norm = normalise(
        (
            grid["building_area_ratio"]
            + 0.45 * grid["mapped_surface_ratio"]
        ).clip(upper=1.0).astype(float).tolist()
    )
    infiltration_inverse = normalise(
        (-grid["soil_infiltration_mm_h"]).astype(float).tolist()
    )
    water_storage_inverse = normalise(
        (-grid["soil_water_storage_mm"]).astype(float).tolist()
    )
    bearing_capacity_inverse = normalise(
        (-grid["soil_bearing_capacity_kpa"]).astype(float).tolist()
    )
    open_norm = normalise(grid["open_surface_ratio"].astype(float).tolist())
    population_norm = normalise(grid["population_estimate"].astype(float).tolist())
    children_norm = normalise(grid["children_share"].astype(float).tolist())
    older_norm = normalise(grid["older_share"].astype(float).tolist())
    disabled_norm = normalise(grid["disabled_share"].astype(float).tolist())
    no_car_norm = normalise(grid["no_car_share"].astype(float).tolist())
    inverse_access = normalise((-grid["accessibility_index"]).astype(float).tolist())
    road_distance_norm = normalise(grid["road_distance_m"].astype(float).tolist())
    shelter_distance_norm = normalise(
        grid["nearest_shelter_distance_m"].astype(float).tolist()
    )
    economic_norm = normalise(grid["median_property_value_gbp"].astype(float).tolist())

    fire_intensity = config["hazard_scenario"]["fire"]["intensity"]
    flood_intensity = config["hazard_scenario"]["flood"]["intensity"]
    earthquake_intensity = config["hazard_scenario"]["earthquake"]["intensity"]
    storm_intensity = config["hazard_scenario"]["storm"]["intensity"]
    for position, (index, cell) in enumerate(grid.iterrows()):
        centroid = cell.geometry.centroid
        incident_proximity = 1 - clamp(
            centroid.distance(Point(target["center_easting"], target["center_northing"]))
            / 720
        )
        water_proximity = 1 - clamp(float(cell["water_distance_m"]) / 650)
        fire_score = 100 * (
            0.28 * fire_norm[position]
            + 0.24 * building_norm[position]
            + 0.22 * incident_proximity
            + 0.12 * float(cell["fire_material_factor"])
            + 0.14 * fire_intensity
        )
        flood_score = 100 * (
            0.25 * water_proximity
            + 0.18 * infiltration_inverse[position]
            + 0.12 * water_storage_inverse[position]
            + 0.23 * impervious_norm[position]
            + 0.22 * flood_intensity
        )
        earthquake_score = 100 * (
            0.34 * earthquake_intensity
            + 0.29 * volume_norm[position]
            + 0.22 * float(cell["seismic_material_factor"])
            + 0.15 * bearing_capacity_inverse[position]
        )
        storm_score = 100 * (
            0.38 * storm_intensity
            + 0.28 * open_norm[position]
            + 0.22 * building_norm[position]
            + 0.12 * float(cell["fire_material_factor"])
        )
        physical_score = (
            fire_score * config["hazard_scenario"]["fire"]["weight"]
            + flood_score * config["hazard_scenario"]["flood"]["weight"]
            + earthquake_score * config["hazard_scenario"]["earthquake"]["weight"]
            + storm_score * config["hazard_scenario"]["storm"]["weight"]
        )
        if float(cell["census_coverage_ratio"]) > 0:
            social_score = 100 * (
                0.25 * population_norm[position]
                + 0.16 * children_norm[position]
                + 0.2 * older_norm[position]
                + 0.22 * disabled_norm[position]
                + 0.17 * no_car_norm[position]
            )
            evacuation_score = 100 * (
                0.42 * no_car_norm[position]
                + 0.25 * population_norm[position]
                + 0.23 * inverse_access[position]
                + 0.1 * road_distance_norm[position]
            )
        else:
            social_score = 0.0
            evacuation_score = 15.0 * road_distance_norm[position]
        rescue_score = 100 * (
            0.43 * shelter_distance_norm[position]
            + 0.32 * inverse_access[position]
            + 0.25 * road_distance_norm[position]
        )
        composite = (
            0.55 * physical_score
            + 0.28 * social_score
            + 0.11 * evacuation_score
            + 0.06 * rescue_score
        )
        values = {
            "fire_score": fire_score,
            "flood_score": flood_score,
            "earthquake_score": earthquake_score,
            "storm_score": storm_score,
            "physical_score": physical_score,
            "social_score": social_score,
            "evacuation_resistance_score": evacuation_score,
            "rescue_blind_spot_score": rescue_score,
            "economic_exposure_score": 100 * economic_norm[position],
            "composite_score": composite,
        }
        for key, value in values.items():
            grid.loc[index, key] = round(value, 1)
        grid.loc[index, "risk_band"] = (
            "Very high"
            if composite >= 70
            else "High"
            if composite >= 55
            else "Moderate"
            if composite >= 40
            else "Low"
        )

    area_frame = gpd.GeoDataFrame(
        [
            {
                "scenario_id": config["scenario_id"],
                "area_size_m": target["size_m"],
                "cell_size_m": target["cell_size_m"],
            }
        ],
        geometry=[area_geometry],
        crs="EPSG:27700",
    )

    population_total = float(grid["population_estimate"].sum())
    population_weights = (grid["population_estimate"] + 1).astype(float)
    weighted_composite = float(
        (grid["composite_score"] * population_weights).sum()
        / population_weights.sum()
    )
    overall = round(0.72 * weighted_composite + 0.28 * float(grid["composite_score"].max()), 1)
    priority = grid.sort_values("composite_score", ascending=False).head(4)
    hazards = {}
    for hazard in ("fire", "flood", "earthquake", "storm"):
        series = grid[f"{hazard}_score"]
        hazards[hazard] = {
            "mean_score": round(float(series.mean()), 1),
            "maximum_score": round(float(series.max()), 1),
            "highest_cell": str(grid.loc[series.idxmax(), "cell_id"]),
            "scenario_label": config["hazard_scenario"][hazard]["label"],
        }

    materials = (
        buildings.groupby("material_class")["footprint_area_m2"]
        .sum()
        .sort_values(ascending=False)
    )
    context = {
        "stage": "spatial_context",
        "status": "complete",
        "scenario_id": config["scenario_id"],
        "title": config["title"],
        "target_area": {
            "label": "1 km × 1 km target area",
            "crs": target["crs"],
            "center_easting": target["center_easting"],
            "center_northing": target["center_northing"],
            "area_km2": 1.0,
            "grid_cell_size_m": target["cell_size_m"],
            "grid_cell_count": len(grid),
        },
        "retrieval_and_cleaning": {
            "status": "complete",
            "records_loaded": int(len(buildings) + len(land) + len(fires) + len(lsoa) + len(roads)),
            "spatial_reference": "British National Grid",
            "time_window": "24 months before the replayed event",
            "quality_checks": ["spatial bounds", "time ordering", "missing values", "geometry validity", "duplicate incident exclusion"],
        },
        "soil_health": {
            "input_kind": "exercise_assumption",
            "bearing_capacity_kpa": [
                int(grid["soil_bearing_capacity_kpa"].min()),
                int(grid["soil_bearing_capacity_kpa"].max()),
            ],
            "water_storage_capacity_mm": [
                int(grid["soil_water_storage_mm"].min()),
                int(grid["soil_water_storage_mm"].max()),
            ],
            "infiltration_mm_h": [
                round(float(grid["soil_infiltration_mm_h"].min()), 1),
                round(float(grid["soil_infiltration_mm_h"].max()), 1),
            ],
            "textures": sorted(set(grid["soil_texture"].astype(str))),
        },
        "built_environment": {
            "building_footprints": len(buildings),
            "footprint_area_m2": round(float(buildings["footprint_area_m2"].sum()), 1),
            "estimated_volume_m3": round(float(buildings["estimated_volume_m3"].sum()), 1),
            "material_mix_by_area": {
                str(key): round(float(value), 1) for key, value in materials.items()
            },
            "material_method": "OSM building type mapped to a demo material class",
        },
        "social_economic_transport": {
            "population_estimate": round(population_total, 1),
            "households_estimate": round(float(grid["households_estimate"].sum()), 1),
            "no_car_households_estimate": round(float(grid["no_car_households_estimate"].sum()), 1),
            "mean_accessibility_index": round(float(grid.loc[grid["census_coverage_ratio"] > 0, "accessibility_index"].mean()), 1),
            "median_property_value_gbp": round(float(grid.loc[grid["median_property_value_gbp"] > 0, "median_property_value_gbp"].median())),
            "road_segments": len(roads),
        },
        "historical_fire_context": {
            "fires_in_2km_context": len(fires),
            "fires_in_target_area": int(grid["historical_fire_count"].sum()),
        },
        "spatial_toolbox": {
            "status": "complete",
            "operations": ["1 km grid", "polygon overlay", "distance", "density", "area weighting", "road graph"],
        },
        "sources": [
            {"name": "London Fire Brigade incidents", "kind": "published", "path": relative(LFB_PATH)},
            {"name": "ONS Census 2021 and LSOA boundaries", "kind": "published", "path": relative(CENSUS_PATH)},
            {"name": "TfL public transport access", "kind": "published", "path": relative(PTAL_PATH)},
            {"name": "OpenStreetMap buildings and surfaces", "kind": "published", "path": relative(OSM_PATH)},
            {"name": "London street network", "kind": "local_input", "path": relative(ROAD_PATH)},
            {"name": "Local housing value table", "kind": "local_input", "path": relative(HOUSING_PATH)},
            {"name": "Soil, shelters, resources and hazard intensities", "kind": "exercise_input", "path": relative(CONFIG_PATH)},
        ],
    }

    assessment = {
        "stage": "multi_hazard_assessment",
        "status": "complete",
        "overall_score": overall,
        "overall_band": (
            "Very high" if overall >= 70 else "High" if overall >= 55 else "Moderate" if overall >= 40 else "Low"
        ),
        "hazard_scores": hazards,
        "physical_vulnerability": {
            "mean_score": round(float(grid["physical_score"].mean()), 1),
            "maximum_score": round(float(grid["physical_score"].max()), 1),
            "inputs": ["fire", "flood", "earthquake", "storm", "building volume", "material class", "soil"],
        },
        "social_vulnerability": {
            "mean_score": round(float(grid["social_score"].mean()), 1),
            "maximum_score": round(float(grid["social_score"].max()), 1),
            "population_estimate": round(population_total, 1),
        },
        "evacuation_resistance": {
            "mean_score": round(float(grid["evacuation_resistance_score"].mean()), 1),
            "maximum_score": round(float(grid["evacuation_resistance_score"].max()), 1),
        },
        "rescue_blind_spots": {
            "mean_score": round(float(grid["rescue_blind_spot_score"].mean()), 1),
            "maximum_score": round(float(grid["rescue_blind_spot_score"].max()), 1),
        },
        "priority_cells": [
            {
                "cell_id": str(item.cell_id),
                "score": float(item.composite_score),
                "band": str(item.risk_band),
                "population_estimate": round(float(item.population_estimate), 1),
                "main_driver": max(
                    ("Fire", float(item.fire_score)),
                    ("Flood", float(item.flood_score)),
                    ("Earthquake", float(item.earthquake_score)),
                    ("Storm", float(item.storm_score)),
                    key=lambda value: value[1],
                )[0],
            }
            for item in priority.itertuples()
        ],
        "model": {
            "physical_weight": 0.55,
            "social_weight": 0.28,
            "evacuation_weight": 0.11,
            "rescue_access_weight": 0.06,
            "cell_count": len(grid),
            "hazard_formulas": {
                "fire": ["historical fire density", "building density", "incident proximity", "material", "exercise intensity"],
                "flood": ["water proximity", "soil infiltration", "soil storage", "impervious surface", "exercise intensity"],
                "earthquake": ["exercise intensity", "building volume", "material", "soil bearing capacity"],
                "storm": ["exercise intensity", "open exposure", "building density", "material"],
            },
        },
    }
    return AnalysisBundle(
        config=config,
        context=context,
        assessment=assessment,
        area=area_frame,
        grid=grid,
        buildings=buildings,
        land=land,
        fires=fires,
        lsoa=lsoa,
        roads=roads,
    )


def prepare_spatial_context() -> dict[str, Any]:
    """Run stage 1 and return a compact, JSON-safe context summary."""

    return _copy_bundle(_load_bundle()).context


def assess_multi_hazard() -> dict[str, Any]:
    """Run stage 2 and return the physical/social composite profile."""

    return _copy_bundle(_load_bundle()).assessment


def decision_options() -> dict[str, Any]:
    config = _load_bundle().config
    return {
        "objectives": [
            {"value": value, "label": OBJECTIVE_LABELS[value]}
            for value in config["decision_options"]["objectives"]
        ],
        "risk_tolerances": [
            {"value": value, "label": RISK_LABELS[value]}
            for value in config["decision_options"]["risk_tolerances"]
        ],
        "priority_assets": [
            {"value": item["asset_id"], "label": item["name"]}
            for item in config["critical_assets"]
        ],
    }


def _cell_at_point(grid: gpd.GeoDataFrame, point: Point) -> pd.Series:
    matches = grid[grid.geometry.covers(point)]
    if not matches.empty:
        return matches.iloc[0]
    index = grid.geometry.distance(point).idxmin()
    return grid.loc[index]


def _build_graph(roads: gpd.GeoDataFrame, grid: gpd.GeoDataFrame, risk_factor: float) -> nx.Graph:
    graph = nx.Graph()
    for geometry in roads.geometry:
        parts = list(geometry.geoms) if geometry.geom_type == "MultiLineString" else [geometry]
        for line in parts:
            coordinates = list(line.coords)
            for start, end in zip(coordinates, coordinates[1:]):
                a = (round(float(start[0]), 3), round(float(start[1]), 3))
                b = (round(float(end[0]), 3), round(float(end[1]), 3))
                length = math.dist(a, b)
                midpoint = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                local_risk = float(_cell_at_point(grid, midpoint)["composite_score"])
                graph.add_edge(
                    a,
                    b,
                    length_m=length,
                    local_risk=local_risk,
                    cost=length * (1 + risk_factor * local_risk / 100),
                )
    return graph


def _nearest_node(nodes: list[tuple[float, float]], point: Point) -> tuple[float, float]:
    return min(nodes, key=lambda value: (value[0] - point.x) ** 2 + (value[1] - point.y) ** 2)


def _route_plan(
    bundle: AnalysisBundle,
    ranked: gpd.GeoDataFrame,
    risk_tolerance: str,
) -> tuple[list[dict[str, Any]], gpd.GeoDataFrame, gpd.GeoDataFrame]:
    risk_factor = {"cautious": 2.2, "balanced": 1.2, "rapid": 0.45}[risk_tolerance]
    graph = _build_graph(bundle.roads, bundle.grid, risk_factor)
    largest = max(nx.connected_components(graph), key=len)
    graph = graph.subgraph(largest).copy()
    nodes = list(graph.nodes)
    shelters = [
        dict(item)
        for item in bundle.config["shelters"]
        if item["open"] and item["accessible"]
    ]
    for shelter in shelters:
        shelter["remaining_capacity"] = int(shelter["capacity"])
        shelter["node"] = _nearest_node(
            nodes, Point(shelter["easting"], shelter["northing"])
        )

    route_records: list[dict[str, Any]] = []
    route_geometries = []
    for rank, item in enumerate(ranked.head(4).itertuples(), start=1):
        origin = item.geometry.centroid
        origin_node = _nearest_node(nodes, origin)
        demand = max(24, int(round(float(item.population_estimate) * 0.22 + float(item.social_score) * 0.35)))
        candidates = []
        for shelter in shelters:
            if shelter["remaining_capacity"] < demand:
                continue
            try:
                cost = nx.shortest_path_length(
                    graph, origin_node, shelter["node"], weight="cost"
                )
                candidates.append((cost, shelter))
            except nx.NetworkXNoPath:
                continue
        if not candidates:
            candidates = [
                (
                    nx.shortest_path_length(graph, origin_node, shelter["node"], weight="cost"),
                    shelter,
                )
                for shelter in shelters
                if nx.has_path(graph, origin_node, shelter["node"])
            ]
        cost, selected = min(candidates, key=lambda value: value[0])
        assigned = min(demand, selected["remaining_capacity"])
        selected["remaining_capacity"] -= assigned
        path = nx.shortest_path(graph, origin_node, selected["node"], weight="cost")
        geometry = LineString(path)
        edge_lengths = []
        edge_risks = []
        for a, b in zip(path, path[1:]):
            data = graph[a][b]
            edge_lengths.append(float(data["length_m"]))
            edge_risks.append(float(data["local_risk"]) * float(data["length_m"]))
        distance = sum(edge_lengths)
        average_risk = sum(edge_risks) / max(distance, 1)
        route_id = f"ROUTE-{rank}"
        route_records.append(
            {
                "route_id": route_id,
                "origin_cell": str(item.cell_id),
                "shelter_id": selected["site_id"],
                "shelter_name": selected["name"],
                "assigned_people": assigned,
                "network_distance_m": round(distance, 1),
                "average_route_risk": round(average_risk, 1),
                "weighted_route_cost": round(float(cost), 1),
                "risk_tolerance": risk_tolerance,
                "route_kind": "exercise_hazard_weighted_network_route",
            }
        )
        route_geometries.append(geometry)

    route_frame = gpd.GeoDataFrame(
        route_records, geometry=route_geometries, crs="EPSG:27700"
    )
    shelter_frame = gpd.GeoDataFrame(
        [
            {
                key: value
                for key, value in shelter.items()
                if key not in {"node", "easting", "northing"}
            }
            for shelter in shelters
        ],
        geometry=[Point(item["easting"], item["northing"]) for item in shelters],
        crs="EPSG:27700",
    )
    return route_records, route_frame, shelter_frame


def _resource_plan(
    config: dict[str, Any], ranked: gpd.GeoDataFrame, response_level: int, objective: str
) -> dict[str, Any]:
    priorities = [str(item) for item in ranked.head(4)["cell_id"]]
    demand_patterns = {
        "R-FIRE": [2, 2, 2, 1],
        "R-MED": [2, 1, 1, 1],
        "R-SEARCH": [1, 1, 1, 1],
        "R-TRAFFIC": [2, 1, 1, 1],
        "R-BARRIER": [4, 3, 3, 2],
        "R-HERITAGE": [2, 1, 1, 1],
    }
    level_scale = {1: 0.35, 2: 0.6, 3: 0.85, 4: 1.0}[response_level]
    allocations = []
    totals = {}
    for resource in config["resources"]:
        available = int(resource["available"])
        used = 0
        pattern = demand_patterns[resource["resource_id"]]
        if objective == "protect_cultural_assets" and resource["resource_id"] == "R-HERITAGE":
            pattern = [3, 1, 1, 0]
        for cell_id, requested in zip(priorities, pattern):
            quantity = min(available - used, max(0, int(math.ceil(requested * level_scale))))
            if quantity:
                allocations.append(
                    {
                        "resource_id": resource["resource_id"],
                        "resource": resource["name"],
                        "cell_id": cell_id,
                        "quantity": quantity,
                        "unit": resource["unit"],
                    }
                )
                used += quantity
            if used >= available:
                break
        totals[resource["resource_id"]] = {
            "name": resource["name"],
            "allocated": used,
            "available": available,
            "unit": resource["unit"],
        }
    return {"allocations": allocations, "totals": totals}


def _action_guide(thresholds: list[int]) -> list[dict[str, Any]]:
    return [
        {
            "level": 1,
            "name": "Monitor",
            "trigger": f"Decision score below {thresholds[0]}",
            "actions": ["Keep data feeds running", "Confirm contact list", "Watch the highest-scoring grid cells"],
        },
        {
            "level": 2,
            "name": "Prepare",
            "trigger": f"Decision score from {thresholds[0]} to below {thresholds[1]}",
            "actions": ["Open the coordination desk", "Check assembly-hub capacity", "Pre-position access-control teams"],
        },
        {
            "level": 3,
            "name": "Deploy",
            "trigger": f"Decision score from {thresholds[1]} to below {thresholds[2]}",
            "actions": ["Activate assigned hubs", "Deploy resources to priority cells", "Use the generated exercise routes", "Protect the selected critical asset"],
        },
        {
            "level": 4,
            "name": "Full response",
            "trigger": f"Decision score of {thresholds[2]} or higher",
            "actions": ["Activate all coordination functions", "Use all available hub capacity", "Recalculate routes after every hazard update", "Request additional mutual-aid resources"],
        },
    ]


def _rank_cells(
    grid: gpd.GeoDataFrame, objective: str, priority_asset: dict[str, Any]
) -> gpd.GeoDataFrame:
    ranked = grid.copy()
    asset_point = Point(priority_asset["easting"], priority_asset["northing"])
    asset_proximity = normalise(
        (-ranked.geometry.centroid.distance(asset_point)).astype(float).tolist()
    )
    if objective == "protect_people":
        ranked["priority_score"] = (
            0.48 * ranked["composite_score"]
            + 0.24 * ranked["social_score"]
            + 0.16 * ranked["evacuation_resistance_score"]
            + 0.12 * ranked["fire_score"]
        )
    elif objective == "protect_cultural_assets":
        ranked["priority_score"] = (
            0.4 * ranked["composite_score"]
            + 0.22 * ranked["fire_score"]
            + 0.18 * ranked["economic_exposure_score"]
            + 20 * pd.Series(asset_proximity, index=ranked.index)
        )
    else:
        ranked["priority_score"] = (
            0.42 * ranked["composite_score"]
            + 0.23 * ranked["evacuation_resistance_score"]
            + 0.2 * ranked["rescue_blind_spot_score"]
            + 0.15 * ((ranked["flood_score"] + ranked["storm_score"]) / 2)
        )
    ranked["priority_score"] = ranked["priority_score"].round(1)
    return ranked.sort_values(["priority_score", "composite_score"], ascending=False)


def _response_level(score: float, risk_tolerance: str) -> tuple[int, list[int]]:
    thresholds = {
        "cautious": [25, 42, 58],
        "balanced": [32, 50, 68],
        "rapid": [40, 58, 75],
    }[risk_tolerance]
    level = 1 + sum(score >= threshold for threshold in thresholds)
    return level, thresholds


def _critical_asset_plan(
    bundle: AnalysisBundle, selected_asset_id: str, ranked: gpd.GeoDataFrame
) -> tuple[list[dict[str, Any]], gpd.GeoDataFrame]:
    records = []
    for asset in bundle.config["critical_assets"]:
        point = Point(asset["easting"], asset["northing"])
        cell = _cell_at_point(ranked, point)
        records.append(
            {
                "asset_id": asset["asset_id"],
                "name": asset["name"],
                "category": asset["category"],
                "selected_priority": asset["asset_id"] == selected_asset_id,
                "grid_cell": str(cell["cell_id"]),
                "local_composite_score": float(cell["composite_score"]),
                "actions": asset["protection_actions"],
                "geometry": point,
            }
        )
    records.sort(key=lambda value: (not value["selected_priority"], -value["local_composite_score"]))
    frame_records = [
        {**item, "actions": " | ".join(item["actions"])} for item in records
    ]
    public_records = [
        {key: value for key, value in item.items() if key != "geometry"}
        for item in records
    ]
    return public_records, gpd.GeoDataFrame(frame_records, geometry="geometry", crs="EPSG:27700")


def _write_geopackage(path: Path, layers: list[tuple[str, gpd.GeoDataFrame]]) -> None:
    temporary = path.with_name(f".{path.stem}.tmp.gpkg")
    temporary.unlink(missing_ok=True)
    first = True
    for name, frame in layers:
        if frame.empty:
            continue
        safe = frame.copy()
        for column in safe.columns:
            if column != "geometry" and safe[column].apply(lambda value: isinstance(value, (list, dict))).any():
                safe[column] = safe[column].apply(
                    lambda value: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
                )
        safe.to_file(temporary, layer=name, driver="GPKG", mode="w" if first else "a")
        first = False
    os.replace(temporary, path)


def _dashboard_bounds(
    frames: list[gpd.GeoDataFrame],
    *,
    width: float = 1000,
    height: float = 860,
    padding_ratio: float = 0.08,
) -> tuple[float, float, float, float]:
    """Return an equal-scale map extent around every operational feature."""

    extents = []
    for frame in frames:
        if frame is None or frame.empty:
            continue
        extent = tuple(float(value) for value in frame.total_bounds)
        if all(math.isfinite(value) for value in extent):
            extents.append(extent)
    if not extents:
        raise RuntimeError("Cannot render a dashboard without mapped features")
    minx = min(item[0] for item in extents)
    miny = min(item[1] for item in extents)
    maxx = max(item[2] for item in extents)
    maxy = max(item[3] for item in extents)
    span_x = max(maxx - minx, 1.0)
    span_y = max(maxy - miny, 1.0)
    minx -= span_x * padding_ratio
    maxx += span_x * padding_ratio
    miny -= span_y * padding_ratio
    maxy += span_y * padding_ratio

    target_ratio = width / height
    span_x = maxx - minx
    span_y = maxy - miny
    current_ratio = span_x / span_y
    if current_ratio < target_ratio:
        extra = (span_y * target_ratio - span_x) / 2
        minx -= extra
        maxx += extra
    elif current_ratio > target_ratio:
        extra = (span_x / target_ratio - span_y) / 2
        miny -= extra
        maxy += extra
    return minx, miny, maxx, maxy


def _svg_xy(
    point: Point,
    bounds: tuple[float, float, float, float],
    *,
    width: float = 1000,
    height: float = 860,
) -> tuple[float, float]:
    minx, miny, maxx, maxy = bounds
    return (
        (point.x - minx) / (maxx - minx) * width,
        (maxy - point.y) / (maxy - miny) * height,
    )


def _svg_path(
    geometry: Any,
    bounds: tuple[float, float, float, float],
    *,
    width: float = 1000,
    height: float = 860,
) -> str:
    if geometry is None or geometry.is_empty:
        return ""

    def point(value: tuple[float, float]) -> str:
        x, y = _svg_xy(Point(value[0], value[1]), bounds, width=width, height=height)
        return f"{x:.1f},{y:.1f}"

    def line(coords: Any, *, close: bool = False) -> str:
        values = list(coords)
        if not values:
            return ""
        suffix = " Z" if close else ""
        return "M " + " L ".join(point(item) for item in values) + suffix

    kind = geometry.geom_type
    if kind == "Polygon":
        parts = [line(geometry.exterior.coords, close=True)]
        parts.extend(line(ring.coords, close=True) for ring in geometry.interiors)
        return " ".join(item for item in parts if item)
    if kind in {"LineString", "LinearRing"}:
        return line(geometry.coords, close=kind == "LinearRing")
    if kind in {
        "MultiPolygon",
        "MultiLineString",
        "GeometryCollection",
    }:
        return " ".join(
            item
            for item in (
                _svg_path(part, bounds, width=width, height=height)
                for part in geometry.geoms
            )
            if item
        )
    return ""


def _render_dashboard(
    result: dict[str, Any],
    bundle: AnalysisBundle,
    routes: gpd.GeoDataFrame,
    shelters: gpd.GeoDataFrame,
    assets: gpd.GeoDataFrame,
) -> str:
    map_width = 1000
    map_height = 860
    bounds = _dashboard_bounds(
        [bundle.area, routes, shelters, assets],
        width=map_width,
        height=map_height,
        padding_ratio=0.08,
    )
    map_clip = box(*bounds)
    plan = result["response_plan"]
    priority_cell = str(plan["priority_cells"][0]["cell_id"])

    water_mask = (
        bundle.land["natural"].astype(str).str.lower().eq("water")
        | bundle.land["water"].astype(str).str.lower().eq("river")
        | bundle.land["surface_class"]
        .astype(str)
        .str.contains("water|river", case=False, na=False)
    )
    water_geometries = []
    for geometry in bundle.land.loc[water_mask, "geometry"]:
        clipped = geometry.intersection(map_clip)
        if not clipped.is_empty:
            water_geometries.append(clipped.simplify(1.5, preserve_topology=True))
    water_paths = "".join(
        f'<path class="water" d="{_svg_path(geometry, bounds)}"/>'
        for geometry in water_geometries
    )

    green_mask = (
        bundle.land["landuse"].astype(str).str.lower().isin({"grass", "flowerbed"})
        | bundle.land["leisure"].astype(str).str.lower().isin({"park", "garden"})
        | bundle.land["natural"].astype(str).str.lower().isin({"wood", "wetland"})
    )
    green_paths = "".join(
        f'<path class="green-space" d="{_svg_path(clipped, bounds)}"/>'
        for geometry in bundle.land.loc[green_mask, "geometry"]
        if not (clipped := geometry.intersection(map_clip)).is_empty
    )
    road_paths = "".join(
        f'<path class="road" d="{_svg_path(clipped.simplify(0.75), bounds)}"/>'
        for geometry in bundle.roads.loc[bundle.roads.intersects(map_clip), "geometry"]
        if not (clipped := geometry.intersection(map_clip)).is_empty
    )

    building_paths_list: list[str] = []
    building_records: list[dict[str, Any]] = []
    for number, item in enumerate(bundle.buildings.itertuples(), start=1):
        clipped = item.geometry.intersection(map_clip)
        path = _svg_path(clipped, bounds)
        if not path:
            continue
        building_id = f"B-{number}"
        raw_name = getattr(item, "name", None)
        name = (
            str(raw_name)
            if raw_name is not None and not pd.isna(raw_name)
            else "Mapped building"
        )
        building_paths_list.append(
            f'<path class="building" data-building-id="{building_id}" '
            f'd="{path}"><title>{html.escape(name)}</title></path>'
        )
        building_records.append(
            {
                "building_id": building_id,
                "name": name,
                "material": str(getattr(item, "material_class", "mapped")),
                "footprint_area_m2": round(
                    float(getattr(item, "footprint_area_m2", clipped.area)), 1
                ),
                "estimated_volume_m3": round(
                    float(getattr(item, "estimated_volume_m3", 0.0)), 1
                ),
            }
        )
    building_paths = "".join(building_paths_list)

    cell_paths = []
    grid_labels = []
    for item in bundle.grid.itertuples():
        cell_id = str(item.cell_id)
        priority_class = " priority" if cell_id == priority_cell else ""
        cell_paths.append(
            f'<path class="cell{priority_class}" tabindex="0" role="button" '
            f'aria-label="Grid cell {html.escape(cell_id)}" data-cell="{html.escape(cell_id)}" '
            f'd="{_svg_path(item.geometry, bounds)}"/>'
        )
        x, y = _svg_xy(item.geometry.centroid, bounds)
        caption = (
            f'<text class="priority-caption" x="{x:.1f}" y="{y + 19:.1f}">PRIORITY 1</text>'
            if cell_id == priority_cell
            else ""
        )
        grid_labels.append(
            f'<g class="grid-label{priority_class}"><text x="{x:.1f}" y="{y + 4:.1f}">{html.escape(cell_id)}</text>{caption}</g>'
        )

    route_colours = ["#43d9ff", "#ff5fa2", "#ffd166", "#9be564"]
    route_markers = []
    route_paths = []
    route_rows = []
    route_records = []
    for number, (frame_item, public_item) in enumerate(
        zip(routes.itertuples(), plan["routes"]), start=1
    ):
        colour = route_colours[(number - 1) % len(route_colours)]
        route_id = str(frame_item.route_id)
        route_markers.append(
            f'<marker id="route-arrow-{number}" viewBox="0 0 10 10" refX="8" refY="5" '
            f'markerUnits="userSpaceOnUse" markerWidth="14" markerHeight="14" '
            f'orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{colour}"/></marker>'
        )
        middle = frame_item.geometry.interpolate(0.53, normalized=True)
        label_x, label_y = _svg_xy(middle, bounds)
        direction_start = frame_item.geometry.interpolate(0.76, normalized=True)
        direction_end = frame_item.geometry.interpolate(0.80, normalized=True)
        direction_x, direction_y = _svg_xy(direction_start, bounds)
        direction_end_x, direction_end_y = _svg_xy(direction_end, bounds)
        direction_angle = math.degrees(
            math.atan2(direction_end_y - direction_y, direction_end_x - direction_x)
        )
        route_paths.append(
            f'<g class="route-feature" tabindex="0" role="button" '
            f'aria-label="Route {number}" data-route-id="{html.escape(route_id)}" '
            f'style="--route-color:{colour}">'
            f'<path class="route-casing" d="{_svg_path(frame_item.geometry, bounds)}"/>'
            f'<path class="route-line" marker-end="url(#route-arrow-{number})" '
            f'd="{_svg_path(frame_item.geometry, bounds)}"/>'
            f'<g class="route-number" transform="translate({label_x:.1f} {label_y:.1f})">'
            f'<circle r="13"/><text y="4">{number}</text></g>'
            f'<g class="route-direction" transform="translate({direction_x:.1f} '
            f'{direction_y:.1f}) rotate({direction_angle:.1f})">'
            f'<path d="M -8 -6 L 9 0 L -8 6 Z"/></g>'
            f'<title>Route {number}: {html.escape(str(frame_item.origin_cell))} to '
            f'{html.escape(str(frame_item.shelter_name))}</title></g>'
        )
        route_rows.append(
            f'<tr class="route-row" data-route-id="{html.escape(route_id)}">'
            f'<td><span class="route-swatch" style="background:{colour}"></span>{number}</td>'
            f'<td>{html.escape(public_item["origin_cell"])}</td>'
            f'<td>{html.escape(public_item["shelter_name"])}</td>'
            f'<td>{public_item["assigned_people"]}</td>'
            f'<td>{public_item["network_distance_m"]:.0f} m</td></tr>'
        )
        route_records.append({**public_item, "display_number": number, "colour": colour})

    assigned_by_shelter: dict[str, int] = {}
    for item in plan["routes"]:
        shelter_id = str(item["shelter_id"])
        assigned_by_shelter[shelter_id] = assigned_by_shelter.get(shelter_id, 0) + int(
            item["assigned_people"]
        )
    shelter_points = []
    shelter_records = []
    for item in shelters.itertuples():
        site_id = str(item.site_id)
        x, y = _svg_xy(item.geometry, bounds)
        label = str(item.name).replace(" assembly hub", " hub")
        if site_id == "S-EAST":
            label_x, label_y, anchor = x - 15, y + 5, "end"
        elif site_id == "S-SOUTH":
            label_x, label_y, anchor = x, y - 18, "middle"
        else:
            label_x, label_y, anchor = x + 15, y + 5, "start"
        shelter_points.append(
            f'<g class="shelter-feature" tabindex="0" role="button" '
            f'aria-label="{html.escape(str(item.name))}" data-site-id="{html.escape(site_id)}">'
            f'<circle class="shelter-halo" cx="{x:.1f}" cy="{y:.1f}" r="15"/>'
            f'<circle class="shelter" cx="{x:.1f}" cy="{y:.1f}" r="9"/>'
            f'<text class="shelter-label" text-anchor="{anchor}" x="{label_x:.1f}" '
            f'y="{label_y:.1f}">{html.escape(label)}</text></g>'
        )
        shelter_records.append(
            {
                "site_id": site_id,
                "name": str(item.name),
                "capacity": int(item.capacity),
                "remaining_capacity": int(item.remaining_capacity),
                "assigned_people": assigned_by_shelter.get(site_id, 0),
                "accessible": bool(item.accessible),
                "open": bool(item.open),
            }
        )

    asset_points = []
    asset_records = []
    for number, (item, public_item) in enumerate(
        zip(assets.itertuples(), plan["critical_facilities"]), start=1
    ):
        asset_id = str(item.asset_id)
        x, y = _svg_xy(item.geometry, bounds)
        offsets = {
            "A-SOMERSET": (17, -16, "start"),
            "A-STRAND": (17, 24, "start"),
            "A-EMBANKMENT": (17, -16, "start"),
        }
        dx, dy, anchor = offsets.get(asset_id, (17, -14, "start"))
        selected_class = " selected-priority" if bool(item.selected_priority) else ""
        asset_points.append(
            f'<g class="asset-feature{selected_class}" tabindex="0" role="button" '
            f'aria-label="{html.escape(str(item.name))}" data-asset-id="{html.escape(asset_id)}">'
            f'<line class="asset-leader" x1="{x:.1f}" y1="{y:.1f}" '
            f'x2="{x + dx - 3:.1f}" y2="{y + dy + 3:.1f}"/>'
            f'<rect class="asset-symbol" x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" '
            f'height="12" transform="rotate(45 {x:.1f} {y:.1f})"/>'
            f'<text class="asset-label" text-anchor="{anchor}" x="{x + dx:.1f}" '
            f'y="{y + dy:.1f}">{html.escape(str(item.name))}</text></g>'
        )
        asset_records.append({**public_item, "display_number": number})

    place_labels = []
    preferred_places = [
        ("Covent Garden Market", "Covent Garden", -18, -14),
        ("Royal Courts of Justice", "Royal Courts of Justice", 0, -17),
        ("National Theatre", "National Theatre", 0, 24),
        ("Charing Cross Railway Station", "Charing Cross", -12, 24),
    ]
    for source_name, display_name, dx, dy in preferred_places:
        matches = bundle.buildings.loc[bundle.buildings["name"] == source_name]
        if matches.empty:
            continue
        point = matches.geometry.iloc[0].centroid
        if not map_clip.covers(point):
            continue
        x, y = _svg_xy(point, bounds)
        place_labels.append(
            f'<text class="place-label" x="{x + dx:.1f}" y="{y + dy:.1f}">'
            f'{html.escape(display_name)}</text>'
        )
    if water_geometries:
        river = max(water_geometries, key=lambda geometry: geometry.area)
        point = river.representative_point()
        x, y = _svg_xy(point, bounds)
        place_labels.append(
            f'<text class="river-label" x="{x:.1f}" y="{y:.1f}">River Thames</text>'
        )

    cells = [
        {
            "cell_id": str(item.cell_id),
            "composite_score": float(item.composite_score),
            "fire_score": float(item.fire_score),
            "flood_score": float(item.flood_score),
            "earthquake_score": float(item.earthquake_score),
            "storm_score": float(item.storm_score),
            "social_score": float(item.social_score),
            "population_estimate": round(float(item.population_estimate), 1),
            "risk_band": str(item.risk_band),
            "priority_rank": next(
                (
                    int(priority["rank"])
                    for priority in plan["priority_cells"]
                    if priority["cell_id"] == str(item.cell_id)
                ),
                None,
            ),
        }
        for item in bundle.grid.itertuples()
    ]
    resource_rows = "".join(
        f"<tr><td>{html.escape(value['name'])}</td><td>{value['allocated']} / "
        f"{value['available']} {html.escape(value['unit'])}</td></tr>"
        for value in plan["resources"]["totals"].values()
    )
    active_actions = next(
        item for item in plan["action_guide"] if item["level"] == plan["response_level"]
    )
    action_items = "".join(
        f"<li>{html.escape(item)}</li>" for item in active_actions["actions"]
    )

    def json_for_script(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")

    template = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GridGuard response dashboard</title><style>
:root{--bg:#071113;--panel:#0e2023;--panel-2:#091719;--line:#294145;--text:#eef8f5;--muted:#9eb1ad;--mint:#70efc6;--blue:#43d9ff;--amber:#ffc464;--danger:#ff5d67}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px Inter,ui-sans-serif,system-ui,sans-serif}header{padding:22px max(22px,calc((100vw - 1440px)/2));border-bottom:1px solid var(--line);background:#0a181b}h1{margin:5px 0;font-size:28px}.eyebrow{color:var(--mint);font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase}.meta{color:var(--muted)}.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.chip{padding:8px 11px;border:1px solid var(--line);border-radius:9px;background:var(--panel)}.chip b{color:var(--mint)}main{width:min(1440px,calc(100% - 28px));margin:16px auto 32px;display:grid;grid-template-columns:minmax(660px,1.55fr) minmax(370px,.75fr);gap:14px}section{border:1px solid var(--line);border-radius:15px;background:var(--panel)}.map-panel{padding:14px;min-width:0}.toolbar{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;margin-bottom:10px}.toolbar h2{margin:3px 0 0}.metric-controls,.overlay-controls{display:flex;gap:5px;flex-wrap:wrap}.control-block{display:grid;gap:6px}.control-label{color:var(--muted);font-size:10px;font-weight:750;letter-spacing:.08em;text-transform:uppercase}button{border:1px solid var(--line);border-radius:8px;padding:7px 10px;color:var(--muted);background:#0a181b;cursor:pointer;font:inherit}button:hover{border-color:#557277;color:var(--text)}button.active{border-color:#3c8c76;color:#071113;background:var(--mint)}button:focus-visible{outline:2px solid #fff;outline-offset:2px}.map-options{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 10px;padding:10px;border:1px solid #20383c;border-radius:11px;background:#0a181b}.map-shell{position:relative;overflow:hidden;border:1px solid #20383c;border-radius:12px;background:#0a171b}.map-shell svg{display:block;width:100%;height:auto;aspect-ratio:1000/860;background:#0a171b;cursor:grab;touch-action:none;user-select:none}.map-shell svg.dragging{cursor:grabbing}.map-layer.is-hidden{display:none}.water{fill:#225f79;fill-opacity:.92;stroke:#4e9db5;stroke-width:1;fill-rule:evenodd}.green-space{fill:#214b3f;fill-opacity:.72;stroke:#376a59;stroke-width:.7}.cell{stroke:#b9cbc8;stroke-width:1.2;fill:#355;fill-opacity:.72;cursor:pointer;vector-effect:non-scaling-stroke}.cell:hover,.cell:focus,.cell.selected{stroke:#fff;stroke-width:3;outline:none}.cell.priority{stroke:#ffe08a;stroke-width:4;filter:drop-shadow(0 0 5px #ffc857);fill-opacity:.82}.road{fill:none;stroke:#d8e2df;stroke-width:1.15;stroke-opacity:.52;vector-effect:non-scaling-stroke}.building{fill:#dce7e4;stroke:#c8d7d3;stroke-width:.35;opacity:.2;cursor:pointer;vector-effect:non-scaling-stroke}.building:hover,.building.selected{opacity:.62;fill:#fff;stroke:#fff;stroke-width:1.4}.area-boundary{fill:none;stroke:#fff;stroke-width:2.2;stroke-dasharray:4 4;stroke-opacity:.72;vector-effect:non-scaling-stroke}.grid-label{pointer-events:none}.grid-label text{fill:#fff;font-size:12px;font-weight:850;text-anchor:middle;paint-order:stroke;stroke:#071113;stroke-width:3}.grid-label .priority-caption{fill:#ffe08a;font-size:8px;letter-spacing:.08em}.route-casing,.route-line{fill:none;vector-effect:non-scaling-stroke}.route-casing{stroke:#041012;stroke-width:8;stroke-opacity:.9}.route-line{stroke:var(--route-color);stroke-width:4.6;stroke-dasharray:10 5;filter:drop-shadow(0 1px 2px #000)}.route-feature{cursor:pointer}.route-feature:hover .route-line,.route-feature:focus .route-line,.route-feature.selected .route-line{stroke-width:7;stroke-dasharray:none;outline:none}.route-number circle{fill:var(--route-color);stroke:#071113;stroke-width:3;vector-effect:non-scaling-stroke}.route-number text{fill:#071113;font-size:11px;font-weight:900;text-anchor:middle}.shelter-feature,.asset-feature{cursor:pointer}.shelter-halo{fill:var(--mint);opacity:.22}.shelter{fill:var(--mint);stroke:#06211a;stroke-width:3;vector-effect:non-scaling-stroke}.shelter-feature:hover .shelter,.shelter-feature:focus .shelter,.shelter-feature.selected .shelter{stroke:#fff;stroke-width:5;outline:none}.shelter-label,.asset-label,.place-label,.river-label{fill:#fff;font-weight:800;paint-order:stroke;stroke:#071113;stroke-width:4;stroke-linejoin:round}.shelter-label{font-size:12px}.asset-symbol{fill:var(--amber);stroke:#241800;stroke-width:2;vector-effect:non-scaling-stroke}.asset-feature.selected-priority .asset-symbol{fill:#fff0ad;stroke:#fff;stroke-width:3}.asset-feature:hover .asset-symbol,.asset-feature:focus .asset-symbol,.asset-feature.selected .asset-symbol{stroke:#fff;stroke-width:5;outline:none}.asset-leader{stroke:#ffc464;stroke-width:1.2;stroke-dasharray:3 3;vector-effect:non-scaling-stroke}.asset-label{font-size:10px}.place-label{fill:#c7d7d4;font-size:10px;font-weight:650;letter-spacing:.02em;text-anchor:middle;opacity:.9}.river-label{fill:#a9e8ff;font-size:13px;font-style:italic;letter-spacing:.11em;text-anchor:middle}.map-controls{position:absolute;top:12px;right:12px;display:grid;gap:5px}.map-controls button{width:36px;height:36px;padding:0;background:#071113e8;color:#fff;font-size:19px;font-weight:800;box-shadow:0 2px 9px #0006}.north-arrow{position:absolute;top:14px;left:14px;width:42px;padding:5px 0;border:1px solid #50666a;border-radius:8px;background:#071113df;text-align:center;color:#fff;font-size:10px;font-weight:850;letter-spacing:.08em}.north-arrow span{display:block;color:var(--mint);font-size:24px;line-height:22px}.scale{position:absolute;left:14px;bottom:14px;padding:7px 9px;border-radius:7px;background:#071113df;color:#fff;font-size:10px}.scale-line{height:6px;margin-bottom:3px;border:solid #fff;border-width:0 2px 2px}.map-hint{position:absolute;right:14px;bottom:14px;padding:6px 8px;border-radius:7px;background:#071113cf;color:#c1d1ce;font-size:10px}.legend-panel{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:10px}.risk-legend,.symbol-legend,.route-legend{display:flex;align-items:center;gap:9px;flex-wrap:wrap;color:var(--muted);font-size:10px}.legend-item{display:inline-flex;align-items:center;gap:5px}.legend-swatch{width:12px;height:12px;border-radius:3px;border:1px solid #ffffff35}.legend-line{width:18px;height:4px;border-radius:3px}.legend-hub{width:11px;height:11px;border-radius:50%;background:var(--mint)}.legend-asset{width:9px;height:9px;background:var(--amber);transform:rotate(45deg)}.legend-priority{width:14px;height:14px;border:3px solid #ffe08a;background:#f08c46}.side{display:grid;gap:14px;align-content:start}.card{padding:17px}.card h2{margin:0 0 10px;font-size:17px}.detail{min-height:128px;padding:13px;border-radius:10px;background:var(--panel-2);color:var(--muted);line-height:1.58}.detail h3{margin:1px 0 8px;color:#fff;font-size:17px}.detail-kicker{color:var(--mint);font-size:10px;font-weight:800;letter-spacing:.08em;text-transform:uppercase}.detail-line{padding:3px 0;border-top:1px solid #183035}.detail-line:first-of-type{border-top:0}table{width:100%;border-collapse:collapse;font-size:12px}th,td{padding:8px 6px;text-align:left;border-bottom:1px solid var(--line)}th{color:var(--muted)}.route-row{cursor:pointer}.route-row:hover{background:#10272a}.route-swatch{display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:50%}ul{margin:8px 0 0;padding-left:20px;line-height:1.65}@media(max-width:1050px){main{grid-template-columns:1fr}.map-shell svg{max-height:78vh}}@media(max-width:720px){main{width:min(100% - 16px,1440px)}.toolbar{flex-direction:column}.map-options{grid-template-columns:1fr}.map-hint{display:none}.asset-label,.place-label{font-size:9px}}
.route-direction path{fill:var(--route-color);stroke:#071113;stroke-width:2;vector-effect:non-scaling-stroke}
</style></head><body><header><span class="eyebrow">GridGuard · complete workflow result</span><h1>__TITLE__</h1><div class="meta">1 km target area · 16 grid cells · complete road-network response plan</div><div class="chips"><span class="chip">Response <b>Level __LEVEL__</b></span><span class="chip">Overall score <b>__OVERALL__</b></span><span class="chip">Objective <b>__OBJECTIVE__</b></span><span class="chip">Priority asset <b>__PRIORITY_ASSET__</b></span><span class="chip">Priority cell <b>__PRIORITY_CELL__</b></span></div></header>
<main><section class="map-panel"><div class="toolbar"><div><span class="eyebrow">Operational map</span><h2>Risk, routes and destinations</h2></div><span class="meta">Drag to pan · scroll to zoom · select any feature</span></div><div class="map-options"><div class="control-block"><span class="control-label">Risk view</span><div class="metric-controls" role="group" aria-label="Risk metric"><button class="active" data-metric="composite_score">Combined</button><button data-metric="fire_score">Fire</button><button data-metric="flood_score">Flood</button><button data-metric="earthquake_score">Earthquake</button><button data-metric="storm_score">Storm</button><button data-metric="social_score">People</button></div></div><div class="control-block"><span class="control-label">Map layers</span><div class="overlay-controls" role="group" aria-label="Map layers"><button class="active" aria-pressed="true" data-overlay="roads">Roads</button><button class="active" aria-pressed="true" data-overlay="water">River</button><button class="active" aria-pressed="true" data-overlay="buildings">Buildings</button><button class="active" aria-pressed="true" data-overlay="routes">Routes</button><button class="active" aria-pressed="true" data-overlay="shelters">Hubs</button><button class="active" aria-pressed="true" data-overlay="assets">Assets</button><button class="active" aria-pressed="true" data-overlay="labels">Names</button></div></div></div>
<div class="map-shell" id="map-shell"><svg id="risk-map" viewBox="0 0 1000 860" data-projected-bounds="__PROJECTED_BOUNDS__" data-padding-ratio="0.08" role="img" aria-label="Map of central London showing risk grid, roads, River Thames, four exercise routes, three assembly hubs and critical assets"><defs>__ROUTE_MARKERS__</defs><g id="map-world"><g id="layer-water" class="map-layer">__GREEN_PATHS____WATER_PATHS__</g><g id="layer-cells" class="map-layer">__CELL_PATHS__</g><g id="layer-roads" class="map-layer">__ROAD_PATHS__</g><g id="layer-buildings" class="map-layer">__BUILDING_PATHS__</g><path class="area-boundary" d="__AREA_PATH__"/><g id="layer-grid-labels" class="map-layer">__GRID_LABELS__</g><g id="layer-routes" class="map-layer">__ROUTE_PATHS__</g><g id="layer-shelters" class="map-layer">__SHELTER_POINTS__</g><g id="layer-assets" class="map-layer">__ASSET_POINTS__</g><g id="layer-labels" class="map-layer">__PLACE_LABELS__</g></g></svg><div class="north-arrow" aria-label="North"><span>↑</span>N</div><div class="map-controls" aria-label="Map controls"><button id="zoom-in" aria-label="Zoom in">+</button><button id="zoom-out" aria-label="Zoom out">−</button><button id="zoom-reset" aria-label="Reset map">↺</button></div><div class="scale" aria-label="Map scale"><div id="scale-line" class="scale-line"></div><span id="scale-label">200 m</span></div><div class="map-hint">British National Grid · metres</div></div>
<div class="legend-panel"><div class="risk-legend" aria-label="Risk classes"><span class="legend-item"><i class="legend-swatch" style="background:#2e8b79"></i>Low &lt;40</span><span class="legend-item"><i class="legend-swatch" style="background:#e5bd55"></i>Moderate 40–54</span><span class="legend-item"><i class="legend-swatch" style="background:#f08c46"></i>High 55–69</span><span class="legend-item"><i class="legend-swatch" style="background:#e5484d"></i>Very high ≥70</span><span class="legend-item"><i class="legend-priority"></i>Priority 1</span></div><div class="route-legend">__ROUTE_LEGEND__</div><div class="symbol-legend"><span class="legend-item"><i class="legend-hub"></i>Hub</span><span class="legend-item"><i class="legend-asset"></i>Critical asset</span></div></div></section>
<div class="side"><section class="card"><span class="eyebrow">Map selection</span><div id="map-detail" class="detail" aria-live="polite">Select a grid, route, hub, asset or building.</div></section><section class="card"><h2>Active action guide · Level __LEVEL__ __ACTION_NAME__</h2><ul>__ACTION_ITEMS__</ul></section><section class="card"><h2>Route and hub assignments</h2><table><thead><tr><th>Route</th><th>From</th><th>Hub</th><th>People</th><th>Distance</th></tr></thead><tbody>__ROUTE_ROWS__</tbody></table></section><section class="card"><h2>Resource allocation</h2><table><tbody>__RESOURCE_ROWS__</tbody></table></section></div></main>
<script>
const cells=__CELLS_DATA__;const routes=__ROUTES_DATA__;const shelters=__SHELTERS_DATA__;const assets=__ASSETS_DATA__;const buildings=__BUILDINGS_DATA__;const priorityCell=__PRIORITY_CELL_JSON__;const byCell=Object.fromEntries(cells.map(item=>[item.cell_id,item]));const byRoute=Object.fromEntries(routes.map(item=>[item.route_id,item]));const byShelter=Object.fromEntries(shelters.map(item=>[item.site_id,item]));const byAsset=Object.fromEntries(assets.map(item=>[item.asset_id,item]));const byBuilding=Object.fromEntries(buildings.map(item=>[item.building_id,item]));const cellPaths=[...document.querySelectorAll('.cell')];const svg=document.getElementById('risk-map');const shell=document.getElementById('map-shell');const detail=document.getElementById('map-detail');let metric='composite_score';
function riskColour(value){if(value>=70)return'#e5484d';if(value>=55)return'#f08c46';if(value>=40)return'#e5bd55';return'#2e8b79'}
function riskBand(value){if(value>=70)return'Very high';if(value>=55)return'High';if(value>=40)return'Moderate';return'Low'}
function clearSelection(){document.querySelectorAll('.selected').forEach(item=>item.classList.remove('selected'))}
function showDetail(kicker,title,lines){detail.replaceChildren();const label=document.createElement('div');label.className='detail-kicker';label.textContent=kicker;const heading=document.createElement('h3');heading.textContent=title;detail.append(label,heading);lines.forEach(value=>{const line=document.createElement('div');line.className='detail-line';line.textContent=value;detail.append(line)})}
function paint(){cellPaths.forEach(path=>{const item=byCell[path.dataset.cell];const value=item[metric];path.style.fill=riskColour(value);path.querySelector('title')?.remove();const title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent=`${item.cell_id} · ${metric.replaceAll('_',' ')} ${value} · ${riskBand(value)}`;path.append(title)})}
function showCell(id){const item=byCell[id];clearSelection();document.querySelector(`[data-cell="${id}"]`)?.classList.add('selected');const rank=item.priority_rank?` · Priority ${item.priority_rank}`:'';showDetail('Risk grid',`${item.cell_id} · ${item.risk_band}${rank}`,[`Combined ${item.composite_score} · Fire ${item.fire_score} · Flood ${item.flood_score}`,`Earthquake ${item.earthquake_score} · Storm ${item.storm_score} · People ${item.social_score}`,`Estimated population ${item.population_estimate.toLocaleString()}`])}
function showRoute(id){const item=byRoute[id];clearSelection();document.querySelector(`[data-route-id="${id}"]`)?.classList.add('selected');showDetail('Exercise route',`Route ${item.display_number} · ${item.origin_cell} → ${item.shelter_name}`,[`${item.assigned_people} people assigned`,`Road-network distance ${Math.round(item.network_distance_m).toLocaleString()} m`,`Average route risk ${item.average_route_risk} · weighted cost ${item.weighted_route_cost}`])}
function showShelter(id){const item=byShelter[id];clearSelection();document.querySelector(`[data-site-id="${id}"]`)?.classList.add('selected');showDetail('Assembly hub',item.name,[`${item.assigned_people} people assigned`,`Capacity ${item.capacity} · ${item.remaining_capacity} places remaining`,`${item.open?'Open':'Closed'} · ${item.accessible?'Accessible':'Not accessible'}`])}
function showAsset(id){const item=byAsset[id];clearSelection();document.querySelector(`[data-asset-id="${id}"]`)?.classList.add('selected');showDetail(item.selected_priority?'Priority asset':'Critical asset',item.name,[`${item.category} · grid ${item.grid_cell}`,`Local combined score ${item.local_composite_score}`,`Actions: ${item.actions.join(' · ')}`])}
function showBuilding(id){const item=byBuilding[id];clearSelection();document.querySelector(`[data-building-id="${id}"]`)?.classList.add('selected');showDetail('Building',item.name,[`Material class: ${item.material}`,`Footprint ${Math.round(item.footprint_area_m2).toLocaleString()} m²`,`Estimated volume ${Math.round(item.estimated_volume_m3).toLocaleString()} m³`])}
function activate(event,callback){event.currentTarget.addEventListener('click',()=>{if(!drag.moved)callback()});event.currentTarget.addEventListener('keydown',key=>{if(key.key==='Enter'||key.key===' '){key.preventDefault();callback()}})}
cellPaths.forEach(path=>activate({currentTarget:path},()=>showCell(path.dataset.cell)));document.querySelectorAll('.route-feature').forEach(item=>activate({currentTarget:item},()=>showRoute(item.dataset.routeId)));document.querySelectorAll('.shelter-feature').forEach(item=>activate({currentTarget:item},()=>showShelter(item.dataset.siteId)));document.querySelectorAll('.asset-feature').forEach(item=>activate({currentTarget:item},()=>showAsset(item.dataset.assetId)));document.querySelectorAll('.building').forEach(item=>item.addEventListener('click',()=>{if(!drag.moved)showBuilding(item.dataset.buildingId)}));document.querySelectorAll('.route-row').forEach(item=>item.addEventListener('click',()=>showRoute(item.dataset.routeId)));
document.querySelectorAll('[data-metric]').forEach(button=>button.addEventListener('click',()=>{metric=button.dataset.metric;document.querySelectorAll('[data-metric]').forEach(item=>item.classList.toggle('active',item===button));paint()}));document.querySelectorAll('[data-overlay]').forEach(button=>button.addEventListener('click',()=>{const visible=!button.classList.contains('active');button.classList.toggle('active',visible);button.setAttribute('aria-pressed',String(visible));document.getElementById(`layer-${button.dataset.overlay}`)?.classList.toggle('is-hidden',!visible)}));
const initial={x:0,y:0,w:1000,h:860};let view={...initial};const drag={active:false,moved:false,x:0,y:0,startX:0,startY:0};function clampView(){view.w=Math.min(initial.w,Math.max(220,view.w));view.h=view.w*initial.h/initial.w;view.x=Math.max(0,Math.min(initial.w-view.w,view.x));view.y=Math.max(0,Math.min(initial.h-view.h,view.y))}function applyView(){clampView();svg.setAttribute('viewBox',`${view.x} ${view.y} ${view.w} ${view.h}`);updateScale()}function zoom(factor,clientX,clientY){const rect=svg.getBoundingClientRect();const px=clientX===undefined?.5:(clientX-rect.left)/rect.width;const py=clientY===undefined?.5:(clientY-rect.top)/rect.height;const nextW=Math.min(initial.w,Math.max(220,view.w*factor));const nextH=nextW*initial.h/initial.w;view.x+=px*(view.w-nextW);view.y+=py*(view.h-nextH);view.w=nextW;view.h=nextH;applyView()}svg.addEventListener('wheel',event=>{event.preventDefault();zoom(event.deltaY>0?1.18:.84,event.clientX,event.clientY)},{passive:false});svg.addEventListener('pointerdown',event=>{drag.active=true;drag.moved=false;drag.x=event.clientX;drag.y=event.clientY;drag.startX=event.clientX;drag.startY=event.clientY;svg.setPointerCapture(event.pointerId);svg.classList.add('dragging')});svg.addEventListener('pointermove',event=>{if(!drag.active)return;const rect=svg.getBoundingClientRect();const dx=(event.clientX-drag.x)/rect.width*view.w;const dy=(event.clientY-drag.y)/rect.height*view.h;if(Math.hypot(event.clientX-drag.startX,event.clientY-drag.startY)>4)drag.moved=true;view.x-=dx;view.y-=dy;drag.x=event.clientX;drag.y=event.clientY;applyView()});function stopDrag(){drag.active=false;svg.classList.remove('dragging');setTimeout(()=>{drag.moved=false},0)}svg.addEventListener('pointerup',stopDrag);svg.addEventListener('pointercancel',stopDrag);document.getElementById('zoom-in').addEventListener('click',()=>zoom(.78));document.getElementById('zoom-out').addEventListener('click',()=>zoom(1.28));document.getElementById('zoom-reset').addEventListener('click',()=>{view={...initial};applyView()});
const projectedBounds=svg.dataset.projectedBounds.split(',').map(Number);const projectedWidth=projectedBounds[2]-projectedBounds[0];function updateScale(){const rect=svg.getBoundingClientRect();if(!rect.width)return;const metresPerPixel=projectedWidth/initial.w*view.w/rect.width;const choices=[25,50,100,200,500,1000];let value=choices[0];for(const choice of choices){if(choice/metresPerPixel<=145)value=choice}document.getElementById('scale-line').style.width=`${Math.max(28,value/metresPerPixel)}px`;document.getElementById('scale-label').textContent=value>=1000?`${value/1000} km`:`${value} m`}window.addEventListener('resize',updateScale);paint();applyView();showCell(priorityCell);
</script></body></html>"""
    projected_bounds = ",".join(f"{value:.1f}" for value in bounds)
    route_legend = "".join(
        f'<span class="legend-item"><i class="legend-line" style="background:{colour}"></i>Route {number}</span>'
        for number, colour in enumerate(route_colours[: len(route_records)], start=1)
    )
    replacements = {
        "__TITLE__": html.escape(result["title"]),
        "__LEVEL__": str(plan["response_level"]),
        "__OVERALL__": str(result["assessment"]["overall_score"]),
        "__OBJECTIVE__": html.escape(plan["decision"]["objective_label"]),
        "__PRIORITY_ASSET__": html.escape(plan["decision"]["priority_asset_name"]),
        "__PRIORITY_CELL__": html.escape(priority_cell),
        "__PRIORITY_CELL_JSON__": json_for_script(priority_cell),
        "__ACTION_NAME__": html.escape(active_actions["name"]),
        "__ACTION_ITEMS__": action_items,
        "__PROJECTED_BOUNDS__": projected_bounds,
        "__ROUTE_MARKERS__": "".join(route_markers),
        "__GREEN_PATHS__": green_paths,
        "__WATER_PATHS__": water_paths,
        "__CELL_PATHS__": "".join(cell_paths),
        "__ROAD_PATHS__": road_paths,
        "__BUILDING_PATHS__": building_paths,
        "__AREA_PATH__": _svg_path(bundle.area.geometry.iloc[0], bounds),
        "__GRID_LABELS__": "".join(grid_labels),
        "__ROUTE_PATHS__": "".join(route_paths),
        "__SHELTER_POINTS__": "".join(shelter_points),
        "__ASSET_POINTS__": "".join(asset_points),
        "__PLACE_LABELS__": "".join(place_labels),
        "__ROUTE_LEGEND__": route_legend,
        "__ROUTE_ROWS__": "".join(route_rows),
        "__RESOURCE_ROWS__": resource_rows,
        "__CELLS_DATA__": json_for_script(cells),
        "__ROUTES_DATA__": json_for_script(route_records),
        "__SHELTERS_DATA__": json_for_script(shelter_records),
        "__ASSETS_DATA__": json_for_script(asset_records),
        "__BUILDINGS_DATA__": json_for_script(building_records),
    }
    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)
    return template


def _render_markdown(result: dict[str, Any]) -> str:
    assessment = result["assessment"]
    plan = result["response_plan"]
    hazards = assessment["hazard_scores"]
    active = next(item for item in plan["action_guide"] if item["level"] == plan["response_level"])
    routes = "\n".join(
        f"- {item['origin_cell']} → {item['shelter_name']}: {item['assigned_people']} people, {item['network_distance_m']:.0f} m"
        for item in plan["routes"]
    )
    actions = "\n".join(f"- {item}" for item in active["actions"])
    all_levels = "\n\n".join(
        "### Level {level} — {name}{active_label}\n\nTrigger: {trigger}\n\n{items}".format(
            level=item["level"],
            name=item["name"],
            active_label=" (active)" if item["level"] == plan["response_level"] else "",
            trigger=item["trigger"],
            items="\n".join(f"- {action}" for action in item["actions"]),
        )
        for item in plan["action_guide"]
    )
    resources = "\n".join(
        f"- {item['name']}: {item['allocated']} / {item['available']} {item['unit']} allocated"
        for item in plan["resources"]["totals"].values()
    )
    assets = "\n".join(
        f"- {item['name']} ({item['grid_cell']}): " + "; ".join(item["actions"])
        for item in plan["critical_facilities"]
    )
    return f"""# GridGuard complete demo result

Generated: {result['generated_at_utc']}

## 1. Spatial context

- Target area: 1 km × 1 km, split into 16 cells of 250 m × 250 m
- Buildings: {result['context']['built_environment']['building_footprints']:,}
- Population estimate: {result['context']['social_economic_transport']['population_estimate']:,.1f}
- Historical fires in the 2 km context: {result['context']['historical_fire_context']['fires_in_2km_context']:,}

## 2. Multi-hazard profile

- Combined score: {assessment['overall_score']} ({assessment['overall_band']})
- Fire: {hazards['fire']['mean_score']} · Flood: {hazards['flood']['mean_score']} · Earthquake: {hazards['earthquake']['mean_score']} · Storm: {hazards['storm']['mean_score']}
- Highest-priority cell: {assessment['priority_cells'][0]['cell_id']}

## 3. Human decision

- Reviewer: {plan['decision']['reviewer']}
- Objective: {plan['decision']['objective_label']}
- Priority asset: {plan['decision']['priority_asset_name']}
- Risk tolerance: {plan['decision']['risk_tolerance_label']}

## 4. Response plan — Level {plan['response_level']} {active['name']}

### Actions

{actions}

## Complete Level 1–4 guide

{all_levels}

## Exercise route and hub assignments

{routes}

## Resource allocation

{resources}

## Critical-facility protection

{assets}
"""


def run_response_plan(
    output_dir: Path,
    *,
    reviewer: str,
    objective: str,
    priority_asset_id: str,
    risk_tolerance: str,
    note: str = "",
) -> dict[str, Any]:
    """Run stages 3–4 and write a complete, auditable output package."""

    bundle = _copy_bundle(_load_bundle())
    config = bundle.config
    if objective not in config["decision_options"]["objectives"]:
        raise ValueError("Unknown planning objective")
    if risk_tolerance not in config["decision_options"]["risk_tolerances"]:
        raise ValueError("Unknown risk tolerance")
    assets_by_id = {item["asset_id"]: item for item in config["critical_assets"]}
    if priority_asset_id not in assets_by_id:
        raise ValueError("Unknown priority asset")
    priority_asset = assets_by_id[priority_asset_id]
    ranked = _rank_cells(bundle.grid, objective, priority_asset)
    decision_score = round(
        0.7 * float(bundle.assessment["overall_score"])
        + 0.3 * float(ranked.iloc[0]["priority_score"]),
        1,
    )
    level, thresholds = _response_level(decision_score, risk_tolerance)
    routes, route_frame, shelter_frame = _route_plan(bundle, ranked, risk_tolerance)
    resources = _resource_plan(config, ranked, level, objective)
    critical_facilities, asset_frame = _critical_asset_plan(
        bundle, priority_asset_id, ranked
    )
    action_guide = _action_guide(thresholds)
    generated_at = utc_now()
    decision = {
        "reviewer": reviewer,
        "approved_at_utc": generated_at,
        "objective": objective,
        "objective_label": OBJECTIVE_LABELS[objective],
        "priority_asset_id": priority_asset_id,
        "priority_asset_name": priority_asset["name"],
        "risk_tolerance": risk_tolerance,
        "risk_tolerance_label": RISK_LABELS[risk_tolerance],
        "note": note,
    }
    response_plan = {
        "status": "complete",
        "response_level": level,
        "decision_score": decision_score,
        "decision_thresholds": thresholds,
        "decision": decision,
        "optimization": {
            "cell_ranking": f"weighted for {objective}",
            "response_threshold_profile": risk_tolerance,
            "route_cost": "street length multiplied by the selected risk penalty and each crossed cell's composite score",
            "route_demand": "22% of the cell population estimate plus 35% of its social score, with a minimum exercise group of 24",
            "resource_rule": "level-scaled inventory assigned in priority-cell order without exceeding availability",
            "constraints": ["open exercise hubs", "remaining hub capacity", "connected street graph", "declared resource inventory"],
        },
        "priority_cells": [
            {
                "rank": rank,
                "cell_id": str(item.cell_id),
                "priority_score": float(item.priority_score),
                "composite_score": float(item.composite_score),
                "population_estimate": round(float(item.population_estimate), 1),
            }
            for rank, item in enumerate(ranked.head(4).itertuples(), start=1)
        ],
        "routes": routes,
        "shelters": [
            {
                key: round_value(value)
                for key, value in record.items()
                if key != "geometry"
            }
            for record in shelter_frame.to_dict("records")
        ],
        "resources": resources,
        "critical_facilities": critical_facilities,
        "action_guide": action_guide,
    }
    result = {
        "schema_version": 1,
        "workflow_status": "complete",
        "scenario_id": config["scenario_id"],
        "title": config["title"],
        "generated_at_utc": generated_at,
        "completed_stages": [
            "spatial_context",
            "multi_hazard_assessment",
            "human_decision",
            "response_plan",
        ],
        "context": bundle.context,
        "assessment": bundle.assessment,
        "response_plan": response_plan,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    bundle.grid["priority_score"] = bundle.grid["cell_id"].map(
        ranked.set_index("cell_id")["priority_score"]
    )
    vulnerability_path = output_dir / "vulnerability-grid.geojson"
    routes_path = output_dir / "response-routes.geojson"
    result_path = output_dir / "workflow-result.json"
    plan_path = output_dir / "response-plan.json"
    guide_path = output_dir / "action-guide.md"
    dashboard_path = output_dir / "dashboard.html"
    analysis_path = output_dir / "analysis.gpkg"
    manifest_path = output_dir / "run-manifest.json"
    atomic_write_text(
        vulnerability_path,
        json.dumps(frame_to_geojson(bundle.grid), ensure_ascii=False, indent=2) + "\n",
    )
    atomic_write_text(
        routes_path,
        json.dumps(frame_to_geojson(route_frame), ensure_ascii=False, indent=2) + "\n",
    )
    atomic_write_text(result_path, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    atomic_write_text(plan_path, json.dumps(response_plan, ensure_ascii=False, indent=2) + "\n")
    atomic_write_text(guide_path, _render_markdown(result))
    atomic_write_text(
        dashboard_path,
        _render_dashboard(result, bundle, route_frame, shelter_frame, asset_frame),
    )
    _write_geopackage(
        analysis_path,
        [
            ("target_area", bundle.area),
            ("vulnerability_grid", bundle.grid),
            ("building_context", bundle.buildings),
            ("land_surface_context", bundle.land),
            ("historical_fires", bundle.fires),
            ("social_context", bundle.lsoa),
            ("street_network", bundle.roads),
            ("exercise_routes", route_frame),
            ("exercise_shelters", shelter_frame),
            ("critical_assets", asset_frame),
        ],
    )
    output_files = [
        vulnerability_path,
        routes_path,
        result_path,
        plan_path,
        guide_path,
        dashboard_path,
        analysis_path,
    ]
    source_files = [
        (CONFIG_PATH, "scenario, soil, hazards, hubs, resources and assets", "exercise_input"),
        (OSM_PATH, "buildings and land surfaces", "published_snapshot"),
        (LSOA_PATH, "statistical-area geometry", "published_snapshot"),
        (CENSUS_PATH, "population and social indicators", "published_snapshot"),
        (PTAL_PATH, "public transport accessibility", "published_snapshot"),
        (LFB_PATH, "historical fire incidents", "published_snapshot"),
        (ROAD_PATH, "street geometry graph", "local_case_input"),
        (HOUSING_PATH, "economic exposure indicator", "local_case_input"),
    ]
    if ROAD_PATH.suffix == ".shp":
        source_files.extend(
            (companion, "street-network attributes, projection or index", "local_case_input")
            for suffix in (".dbf", ".prj", ".shx", ".cpg")
            if (companion := ROAD_PATH.with_suffix(suffix)).is_file()
        )
    if any(path.parent == REVIEWER_DATA for path, _, _ in source_files):
        subset_manifest = REVIEWER_DATA / "manifest.json"
        if subset_manifest.is_file():
            source_files.append((subset_manifest, "case subset provenance and original source hashes", "provenance"))
    manifest = {
        "schema_version": 1,
        "scenario_id": config["scenario_id"],
        "generated_at_utc": generated_at,
        "human_decision": decision,
        "inputs": [
            {
                "path": relative(path),
                "role": role,
                "input_kind": input_kind,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path, role, input_kind in source_files
        ],
        "outputs": [
            {"path": path.name, "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            for path in output_files
        ],
    }
    atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    artifacts = [
        {"name": path.name, "bytes": path.stat().st_size, "sha256": sha256_file(path)}
        for path in [*output_files, manifest_path]
    ]
    return {
        "status": "complete",
        "completed_at_utc": generated_at,
        "output_directory": relative(output_dir),
        "response_level": level,
        "decision_score": decision_score,
        "priority_cell": str(ranked.iloc[0]["cell_id"]),
        "route_count": len(route_frame),
        "assigned_people": sum(item["assigned_people"] for item in routes),
        "resource_type_count": len(resources["totals"]),
        "critical_facility_count": len(critical_facilities),
        "artifact_count": len(artifacts),
        "artifacts": artifacts,
        "links": {
            "dashboard": "dashboard.html",
            "report": "action-guide.md",
            "result": "workflow-result.json",
            "plan": "response-plan.json",
        },
    }
