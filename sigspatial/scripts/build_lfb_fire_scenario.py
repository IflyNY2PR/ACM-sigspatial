#!/usr/bin/env python3
"""Build a safely labelled historical fire scenario from prepared LFB points.

LFB incident records contain points, not fire perimeters.  The output polygon
is therefore a tunable metric buffer marked as an analytical proxy in both the
input contract and downstream report.  The builder also emits an intentionally
empty response-site collection so routing stays disabled until real operational
sites, status and capacity are supplied by an authorised source.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
from shapely.geometry import mapping

from validate_scenario import validate_incident, validate_sites


ROOT = Path(__file__).resolve().parents[1]
LFB_ROOT = ROOT / "data" / "external" / "lfb"
FIRES_PATH = LFB_ROOT / "derived" / "lfb_fires_2018_onwards.gpkg"
MANIFEST_PATH = LFB_ROOT / "manifest.json"
SCENARIOS = ROOT / "data" / "scenarios"
DEFAULT_RECORD = "136884-17082024"
DEFAULT_INCIDENT_OUTPUT = SCENARIOS / "observed-lfb-somerset-house-fire.geojson"
DEFAULT_SITES_OUTPUT = SCENARIOS / "observed-lfb-somerset-house-no-response-sites.geojson"
DATASET_URL = (
    "https://data.london.gov.uk/dataset/"
    "london-fire-brigade-incident-records-em8xy"
)
SOMERSET_HOUSE_URL = (
    "https://www.london-fire.gov.uk/incidents/2024/august/"
    "fire-somerset-house/"
)
SAFE_RECORD_ID = re.compile(r"^[A-Za-z0-9-]+$")


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"Expected JSON object: {path}")
    return value


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temp, path)


def rounded_geojson_geometry(geometry: Any, digits: int = 7) -> dict[str, Any]:
    raw = mapping(geometry)

    def rounded(value: Any) -> Any:
        if isinstance(value, (tuple, list)):
            return [rounded(item) for item in value]
        if isinstance(value, float):
            return round(value, digits)
        return value

    return {"type": raw["type"], "coordinates": rounded(raw["coordinates"])}


def scenario_id(record_id: str) -> str:
    return f"lfb-{record_id.lower()}"


def build_documents(
    *, incident_number: str, buffer_radius_m: int
) -> tuple[dict[str, Any], dict[str, Any]]:
    if SAFE_RECORD_ID.fullmatch(incident_number) is None:
        raise RuntimeError("incident number contains unsafe SQL/identifier characters")
    if not FIRES_PATH.is_file() or not MANIFEST_PATH.is_file():
        raise RuntimeError(
            "Prepared LFB data is missing; run python3 scripts/fetch_lfb_data.py first."
        )
    matches = gpd.read_file(
        FIRES_PATH,
        where=f"incident_number = '{incident_number}'",
    )
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one LFB record for {incident_number}, got {len(matches)}"
        )
    record = matches.iloc[0]
    point = matches.geometry.iloc[0]
    proxy = gpd.GeoSeries(
        [point.buffer(buffer_radius_m)], crs="EPSG:27700"
    ).to_crs(4326).iloc[0]
    manifest = load_json(MANIFEST_PATH)

    local_naive = datetime.fromisoformat(str(record["call_datetime_local"]))
    local_time = local_naive.replace(tzinfo=ZoneInfo("Europe/London"))
    incident_id = scenario_id(incident_number)
    is_somerset_house = incident_number == DEFAULT_RECORD
    title = (
        "Historical Somerset House fire exposure-screening example"
        if is_somerset_house
        else (
            f"Historical LFB {record['fire_class']} screening example — "
            f"{record['borough_name']}"
        )
    )
    supporting_urls = [SOMERSET_HOUSE_URL] if is_somerset_house else []
    incident = {
        "type": "Feature",
        "geometry": rounded_geojson_geometry(proxy),
        "properties": {
            "incident_id": incident_id,
            "title": title,
            "scenario_kind": "observed",
            "hazard_type": "fire",
            "status": "resolved",
            "declared_severity": None,
            "valid_from": local_time.isoformat(),
            "valid_until": None,
            "confidence": 1.0,
            "geometry_basis": {
                "kind": "analytical_proxy",
                "source_geometry_type": "Point",
                "buffer_radius_m": buffer_radius_m,
                "method": (
                    f"Euclidean {buffer_radius_m} m buffer in EPSG:27700 around "
                    "the LFB-published 50 m rounded incident point."
                ),
            },
            "analysis": {
                "grid_size_m": 500,
                "context_buffer_m": 2_000,
                "fire_history_lookback_months": 24,
            },
            "source": {
                "publisher": "London Fire Brigade via London Datastore",
                "source_url": DATASET_URL,
                "retrieved_at": manifest["generated_at_utc"],
                "license": "UK Open Government Licence v2",
                "source_record_id": incident_number,
                "supporting_urls": supporting_urls,
            },
            "assumptions": [
                "The LFB record confirms an attended fire point but does not publish a fire perimeter.",
                f"The {buffer_radius_m} m radius is a tunable screening proxy and must not be interpreted as observed spread or an evacuation cordon.",
                "The published rounded coordinate can be displaced by up to the source's stated 50 m resolution.",
                "Pump attendance, response time and notional cost are not converted into a hazard-severity score.",
            ],
            "notes": (
                "The confidence value applies to the official incident record, not "
                "to the analytical buffer. Address-level identifiers are omitted."
            ),
        },
    }
    sites = {
        "type": "FeatureCollection",
        "metadata": {
            "generated_for_incident": incident_id,
            "scenario_kind": "observed",
            "source": "No response-site dataset supplied",
            "disclaimer": (
                "No verified, open response site with declared capacity is available; "
                "operational shelter and routing recommendations are disabled."
            ),
        },
        "features": [],
    }

    incident_errors, _ = validate_incident(incident)
    site_errors, _, _ = validate_sites(sites, incident_id=incident_id)
    errors = [*incident_errors, *site_errors]
    if errors:
        raise RuntimeError("Generated invalid scenario: " + "; ".join(errors))
    return incident, sites


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incident-number", default=DEFAULT_RECORD)
    parser.add_argument(
        "--buffer-radius-m",
        type=int,
        default=250,
        choices=range(50, 2_001, 50),
        metavar="{50,100,...,2000}",
    )
    parser.add_argument("--incident-output", type=Path, default=DEFAULT_INCIDENT_OUTPUT)
    parser.add_argument("--sites-output", type=Path, default=DEFAULT_SITES_OUTPUT)
    args = parser.parse_args()

    incident, sites = build_documents(
        incident_number=args.incident_number,
        buffer_radius_m=args.buffer_radius_m,
    )
    args.incident_output.parent.mkdir(parents=True, exist_ok=True)
    args.sites_output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.incident_output, incident)
    atomic_write_json(args.sites_output, sites)
    print(f"Historical LFB scenario ready: {incident['properties']['incident_id']}")
    print(f"  incident: {args.incident_output}")
    print(f"  response sites: {args.sites_output} (empty by safety gate)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
