#!/usr/bin/env python3
"""Validate GridGuard incident and response-site GeoJSON inputs.

This lightweight validator enforces the operational rules that matter before
analysis (valid WGS84 geometry, provenance, scenario labelling, time order,
unique site IDs, and verification requirements).  The companion JSON Schema
files under ``schemas/`` provide a language-neutral structural contract.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[1]
DATA_SCENARIOS = ROOT / "data" / "scenarios"
DEFAULT_INCIDENT = DATA_SCENARIOS / "observed-lfb-somerset-house-fire.geojson"
DEFAULT_SITES = (
    DATA_SCENARIOS / "observed-lfb-somerset-house-no-response-sites.geojson"
)
SYNTHETIC_INCIDENT = DATA_SCENARIOS / "synthetic-kings-cross-incident.geojson"
SYNTHETIC_SITES = DATA_SCENARIOS / "synthetic-kings-cross-response-sites.geojson"

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
HAZARD_TYPES = {
    "transport_disruption",
    "flood",
    "fire",
    "extreme_heat",
    "wind",
    "other",
}
SITE_TYPES = {
    "candidate_staging_point",
    "assembly_point",
    "rest_centre",
    "hospital",
    "depot",
    "other",
}


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Top-level JSON value must be an object: {path}")
    return value


def parse_datetime(value: Any, field: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str):
        errors.append(f"{field} must be an ISO 8601 date-time string")
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field} is not a valid ISO 8601 date-time: {value!r}")
        return None
    if parsed.tzinfo is None:
        errors.append(f"{field} must include a UTC offset")
        return None
    return parsed


def valid_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def validate_lon_lat_bounds(
    bounds: tuple[float, float, float, float], field: str, errors: list[str]
) -> None:
    min_x, min_y, max_x, max_y = bounds
    if not (-180 <= min_x <= max_x <= 180 and -90 <= min_y <= max_y <= 90):
        errors.append(
            f"{field} must use RFC 7946 longitude/latitude coordinates; bounds={bounds}"
        )


def validate_incident(document: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if document.get("type") != "Feature":
        errors.append("incident.type must be 'Feature'")

    geometry_data = document.get("geometry")
    if not isinstance(geometry_data, dict):
        errors.append("incident.geometry must be an object")
    else:
        if geometry_data.get("type") not in {"Polygon", "MultiPolygon"}:
            errors.append("incident.geometry must be Polygon or MultiPolygon")
        try:
            geometry = shape(geometry_data)
        except Exception as error:  # Shapely exposes several parse exception types.
            errors.append(f"incident.geometry cannot be parsed: {error}")
        else:
            if geometry.is_empty:
                errors.append("incident.geometry must not be empty")
            if not geometry.is_valid:
                errors.append("incident.geometry must be topologically valid")
            validate_lon_lat_bounds(geometry.bounds, "incident.geometry", errors)

    properties = document.get("properties")
    if not isinstance(properties, dict):
        errors.append("incident.properties must be an object")
        return errors, warnings

    required = {
        "incident_id",
        "title",
        "scenario_kind",
        "hazard_type",
        "status",
        "declared_severity",
        "valid_from",
        "valid_until",
        "confidence",
        "geometry_basis",
        "analysis",
        "source",
        "assumptions",
    }
    missing = sorted(required - set(properties))
    if missing:
        errors.append(f"incident.properties missing fields: {missing}")

    incident_id = properties.get("incident_id")
    if not isinstance(incident_id, str) or ID_PATTERN.fullmatch(incident_id) is None:
        errors.append("incident_id must be 3–64 safe identifier characters")
    if not isinstance(properties.get("title"), str) or not properties.get("title", "").strip():
        errors.append("title must be a non-empty string")

    scenario_kind = properties.get("scenario_kind")
    if scenario_kind not in {"observed", "synthetic"}:
        errors.append("scenario_kind must be observed or synthetic")
    status = properties.get("status")
    if status not in {"exercise", "reported", "confirmed", "resolved"}:
        errors.append("status is not recognised")
    if scenario_kind == "synthetic":
        if status != "exercise":
            errors.append("synthetic incidents must use status='exercise'")
        warnings.append("Incident is synthetic and must be labelled as an exercise in outputs.")
    elif scenario_kind == "observed" and status == "exercise":
        errors.append("observed incidents cannot use status='exercise'")

    if properties.get("hazard_type") not in HAZARD_TYPES:
        errors.append(f"hazard_type must be one of {sorted(HAZARD_TYPES)}")
    severity = properties.get("declared_severity")
    if severity is not None and (type(severity) is not int or not 1 <= severity <= 4):
        errors.append("declared_severity must be null or an integer from 1 to 4")
    confidence = properties.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        errors.append("confidence must be numeric")
    elif not 0 <= confidence <= 1:
        errors.append("confidence must be between 0 and 1")

    geometry_basis = properties.get("geometry_basis")
    if not isinstance(geometry_basis, dict):
        errors.append("geometry_basis must be an object")
    else:
        basis_kind = geometry_basis.get("kind")
        source_geometry_type = geometry_basis.get("source_geometry_type")
        buffer_radius = geometry_basis.get("buffer_radius_m")
        method = geometry_basis.get("method")
        if basis_kind not in {
            "observed_extent",
            "analytical_proxy",
            "modelled_extent",
            "user_defined",
        }:
            errors.append("geometry_basis.kind is not recognised")
        if source_geometry_type not in {"Point", "Polygon", "MultiPolygon"}:
            errors.append("geometry_basis.source_geometry_type is not recognised")
        if not isinstance(method, str) or not method.strip():
            errors.append("geometry_basis.method must be non-empty")
        if basis_kind == "analytical_proxy":
            if source_geometry_type != "Point":
                errors.append(
                    "analytical_proxy geometry must declare a Point source geometry"
                )
            if (
                isinstance(buffer_radius, bool)
                or not isinstance(buffer_radius, (int, float))
                or not 0 < buffer_radius <= 20_000
            ):
                errors.append(
                    "analytical_proxy geometry requires buffer_radius_m from 0 to 20000"
                )
            warnings.append(
                "Incident polygon is an analytical proxy, not an observed hazard extent."
            )
        elif buffer_radius is not None:
            errors.append(
                "geometry_basis.buffer_radius_m must be null unless kind is analytical_proxy"
            )
        if scenario_kind == "observed" and basis_kind == "user_defined":
            warnings.append(
                "Observed incident uses a user-defined polygon; verify its spatial basis."
            )

    start = parse_datetime(properties.get("valid_from"), "valid_from", errors)
    end_value = properties.get("valid_until")
    end = None
    if end_value is not None:
        end = parse_datetime(end_value, "valid_until", errors)
    if start is not None and end is not None and end <= start:
        errors.append("valid_until must be later than valid_from")

    analysis = properties.get("analysis")
    if not isinstance(analysis, dict):
        errors.append("analysis must be an object")
    else:
        grid_size = analysis.get("grid_size_m")
        buffer_size = analysis.get("context_buffer_m")
        if type(grid_size) is not int or not 100 <= grid_size <= 5_000:
            errors.append("analysis.grid_size_m must be an integer from 100 to 5000")
        if type(buffer_size) is not int or not 0 <= buffer_size <= 20_000:
            errors.append(
                "analysis.context_buffer_m must be an integer from 0 to 20000"
            )
        fire_lookback = analysis.get("fire_history_lookback_months")
        if fire_lookback is not None and (
            type(fire_lookback) is not int or not 1 <= fire_lookback <= 120
        ):
            errors.append(
                "analysis.fire_history_lookback_months must be an integer from 1 to 120"
            )

    source = properties.get("source")
    if not isinstance(source, dict):
        errors.append("source must be an object")
    else:
        if not isinstance(source.get("publisher"), str) or not source.get(
            "publisher", ""
        ).strip():
            errors.append("source.publisher must be non-empty")
        parse_datetime(source.get("retrieved_at"), "source.retrieved_at", errors)
        source_url = source.get("source_url")
        if scenario_kind == "observed" and not valid_url(source_url):
            errors.append("observed incidents require an http(s) source_url")
        elif source_url is not None and not valid_url(source_url):
            errors.append("source.source_url must be null or an http(s) URL")
        supporting_urls = source.get("supporting_urls")
        if supporting_urls is not None and (
            not isinstance(supporting_urls, list)
            or any(not valid_url(value) for value in supporting_urls)
        ):
            errors.append("source.supporting_urls must be an array of http(s) URLs")

    assumptions = properties.get("assumptions")
    if not isinstance(assumptions, list) or any(
        not isinstance(value, str) or not value.strip() for value in assumptions
    ):
        errors.append("assumptions must be an array of non-empty strings")
    return errors, warnings


def validate_sites(
    document: dict[str, Any], *, incident_id: str | None
) -> tuple[list[str], list[str], int]:
    errors: list[str] = []
    warnings: list[str] = []
    actionable = 0
    if document.get("type") != "FeatureCollection":
        errors.append("response sites type must be 'FeatureCollection'")
    metadata = document.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("response sites metadata must be an object")
        metadata = {}
    if incident_id and metadata.get("generated_for_incident") != incident_id:
        errors.append("response sites generated_for_incident does not match incident_id")
    scenario_kind = metadata.get("scenario_kind")
    if scenario_kind not in {"observed", "synthetic"}:
        errors.append("response sites metadata.scenario_kind must be observed or synthetic")
    if not isinstance(metadata.get("disclaimer"), str) or not metadata.get(
        "disclaimer", ""
    ).strip():
        errors.append("response sites metadata.disclaimer must be non-empty")

    features = document.get("features")
    if not isinstance(features, list):
        errors.append("response sites features must be an array")
        return errors, warnings, actionable
    if not features:
        warnings.append(
            "No response sites were supplied; operational shelter/routing "
            "recommendations are disabled."
        )
        return errors, warnings, actionable

    seen_ids: set[str] = set()
    unverified_count = 0
    for index, feature in enumerate(features):
        prefix = f"features[{index}]"
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            errors.append(f"{prefix} must be a GeoJSON Feature")
            continue
        geometry_data = feature.get("geometry")
        if not isinstance(geometry_data, dict) or geometry_data.get("type") != "Point":
            errors.append(f"{prefix}.geometry must be a Point")
        else:
            try:
                geometry = shape(geometry_data)
            except Exception as error:
                errors.append(f"{prefix}.geometry cannot be parsed: {error}")
            else:
                if geometry.is_empty:
                    errors.append(f"{prefix}.geometry must not be empty")
                validate_lon_lat_bounds(geometry.bounds, f"{prefix}.geometry", errors)

        properties = feature.get("properties")
        if not isinstance(properties, dict):
            errors.append(f"{prefix}.properties must be an object")
            continue
        required = {
            "site_id",
            "name",
            "site_type",
            "verification_status",
            "verified_as_of",
            "capacity_people",
            "wheelchair_access",
            "opening_status",
            "source_url",
            "notes",
        }
        missing = sorted(required - set(properties))
        if missing:
            errors.append(f"{prefix}.properties missing fields: {missing}")

        site_id = properties.get("site_id")
        if not isinstance(site_id, str) or ID_PATTERN.fullmatch(site_id) is None:
            errors.append(f"{prefix}.site_id is invalid")
        elif site_id in seen_ids:
            errors.append(f"duplicate site_id: {site_id}")
        else:
            seen_ids.add(site_id)
        if not isinstance(properties.get("name"), str) or not properties.get(
            "name", ""
        ).strip():
            errors.append(f"{prefix}.name must be non-empty")
        if properties.get("site_type") not in SITE_TYPES:
            errors.append(f"{prefix}.site_type is not recognised")

        verification = properties.get("verification_status")
        if verification not in {"verified", "unverified", "synthetic"}:
            errors.append(f"{prefix}.verification_status is not recognised")
        if scenario_kind == "synthetic" and verification != "synthetic":
            errors.append(f"{prefix} must be marked synthetic with synthetic metadata")
        capacity = properties.get("capacity_people")
        if capacity is not None and (type(capacity) is not int or capacity < 0):
            errors.append(f"{prefix}.capacity_people must be null or non-negative integer")
        if properties.get("wheelchair_access") not in {"yes", "no", "unknown"}:
            errors.append(f"{prefix}.wheelchair_access is not recognised")
        opening = properties.get("opening_status")
        if opening not in {"open", "closed", "unknown"}:
            errors.append(f"{prefix}.opening_status is not recognised")

        source_url = properties.get("source_url")
        verified_as_of = properties.get("verified_as_of")
        if verification == "verified":
            if not valid_url(source_url):
                errors.append(f"{prefix}: verified sites require an http(s) source_url")
            if verified_as_of is None:
                errors.append(f"{prefix}: verified sites require verified_as_of")
            else:
                parse_datetime(verified_as_of, f"{prefix}.verified_as_of", errors)
            if opening == "open" and capacity is not None:
                actionable += 1
        else:
            unverified_count += 1
            if verified_as_of is not None:
                errors.append(f"{prefix}: non-verified sites must not set verified_as_of")
            if source_url is not None and not valid_url(source_url):
                errors.append(f"{prefix}.source_url must be null or an http(s) URL")

    if scenario_kind == "synthetic":
        warnings.append(
            "Response sites are synthetic; outputs may call them candidates only."
        )
    elif unverified_count:
        warnings.append(f"{unverified_count} response site(s) are not verified.")
    if actionable == 0:
        warnings.append(
            "No verified, open site with declared capacity is available; operational "
            "shelter/routing recommendations are disabled."
        )
    return errors, warnings, actionable


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incident", type=Path, default=DEFAULT_INCIDENT)
    parser.add_argument("--sites", type=Path, default=DEFAULT_SITES)
    args = parser.parse_args()

    try:
        incident = load_json(args.incident)
        sites = load_json(args.sites)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"INVALID: {error}")
        return 1

    incident_errors, incident_warnings = validate_incident(incident)
    incident_id = None
    properties = incident.get("properties")
    if isinstance(properties, dict) and isinstance(properties.get("incident_id"), str):
        incident_id = properties["incident_id"]
    site_errors, site_warnings, actionable = validate_sites(
        sites, incident_id=incident_id
    )
    errors = [*incident_errors, *site_errors]
    warnings = [*incident_warnings, *site_warnings]
    if errors:
        print("INVALID")
        for error in errors:
            print(f"  ERROR: {error}")
    else:
        print("VALID")
        print(f"  incident: {incident_id}")
        print(f"  response sites: {len(sites['features'])}")
        print(f"  operationally actionable sites: {actionable}")
    for warning in warnings:
        print(f"  WARNING: {warning}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
