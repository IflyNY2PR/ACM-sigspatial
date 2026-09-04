#!/usr/bin/env python3
"""Fetch, validate and prepare the pinned London Fire Brigade incident snapshot.

The official workbook contains every LFB attendance, not just fires.  This
script keeps only records whose high-level ``IncidentGroup`` is ``Fire``, uses
the published 50 metre rounded British National Grid coordinates, removes
address-level identifiers, and writes compact spatial and aggregate products.

The portal resource is mutable.  The byte length and SHA-256 below pin the
snapshot published on 2026-08-25 (records through 2026-07); an upstream change
therefore fails loudly instead of silently changing a competition result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time as datetime_time, timedelta
from numbers import Integral
from pathlib import Path
from typing import Any, Iterator
from xml.etree import ElementTree as ET

os.environ["PROJ_NETWORK"] = "OFF"

import certifi
import geopandas as gpd
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LFB_ROOT = ROOT / "data" / "external" / "lfb"
RAW_DIR = LFB_ROOT / "raw"
DERIVED_DIR = LFB_ROOT / "derived"
SOURCE_PATH = RAW_DIR / "LFB Incident data from 2024 onwards.xlsx"
HISTORIC_PATH = RAW_DIR / "LFB Incident Data from 2018 - 2023.xlsx"
METADATA_PATH = RAW_DIR / "Metadata.xlsx"
FIRES_PATH = DERIVED_DIR / "lfb_fires_2018_onwards.gpkg"
MONTHLY_PATH = DERIVED_DIR / "lfb_fire_monthly_borough.csv"
LSOA_YEAR_PATH = DERIVED_DIR / "lfb_fire_lsoa_year.csv"
MANIFEST_PATH = LFB_ROOT / "manifest.json"
LSOA_PATH = (
    ROOT
    / "data"
    / "external"
    / "ons"
    / "derived"
    / "london_lsoa_2021_bgc_v5.gpkg"
)

LANDING_PAGE = (
    "https://data.london.gov.uk/dataset/"
    "london-fire-brigade-incident-records-em8xy"
)
OGL_V2_URL = (
    "https://www.nationalarchives.gov.uk/doc/"
    "open-government-licence/version/2/"
)
USER_AGENT = "GridGuard-OASIS-2026-LFB-data-prep/0.1"
XML_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
CELL_REFERENCE = re.compile(r"^([A-Z]+)\d+$")
NULL_VALUES = {"", "NULL"}
TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())


@dataclass(frozen=True)
class PinnedSource:
    title: str
    url: str
    path: Path
    expected_bytes: int
    sha256: str
    portal_resource_hash: str


INCIDENT_SOURCE = PinnedSource(
    title="LFB Incident data from 2024 onwards.xlsx",
    url=(
        "https://data.london.gov.uk/download/em8xy/58m/"
        "LFB%20Incident%20data%20from%202024%20onwards.xlsx"
    ),
    path=SOURCE_PATH,
    expected_bytes=80_971_686,
    sha256="7375b381eed1f5e1504d355047847ca94dbb1009b9ea7458f558feaab0fdf5d6",
    portal_resource_hash="f4a9909c85e86d83c081269b0618cf40-16",
)
HISTORIC_SOURCE = PinnedSource(
    title="LFB Incident Data from 2018 - 2023.xlsx",
    url=(
        "https://data.london.gov.uk/download/em8xy/"
        "f5066d66-c7a3-415f-9629-026fbda61822/"
        "LFB%20Incident%20data%20from%202018%20-%202023.xlsx"
    ),
    path=HISTORIC_PATH,
    expected_bytes=153_449_276,
    sha256="3248bc20f2bf9bac0c8c17c48d4cabd5a7cc1dc142078d85548b3e12beced9fe",
    portal_resource_hash="d99b833de7228a24ca61e23559ab422b-30",
)
METADATA_SOURCE = PinnedSource(
    title="LFB incident records metadata.xlsx",
    url=(
        "https://data.london.gov.uk/download/em8xy/"
        "cb9d6550-e502-40a9-a5e4-1f055f31316f/Metadata.xlsx"
    ),
    path=METADATA_PATH,
    expected_bytes=12_382,
    sha256="95de52cfeb4e7a2555c10bac2876bca8a6ab81c97b9105945f9f51dd8944e969",
    portal_resource_hash="6d377bb506ed13c3576d3cd53ed65c07",
)

EXPECTED_HEADERS = (
    "IncidentNumber",
    "DateOfCall",
    "CalYear",
    "TimeOfCall",
    "HourOfCall",
    "IncidentGroup",
    "StopCodeDescription",
    "SpecialServiceType",
    "PropertyCategory",
    "PropertyType",
    "AddressQualifier",
    "Postcode_full",
    "Postcode_district",
    "UPRN",
    "USRN",
    "IncGeo_BoroughCode",
    "IncGeo_BoroughName",
    "ProperCase",
    "IncGeo_WardCode",
    "IncGeo_WardName",
    "IncGeo_WardNameNew",
    "Easting_m",
    "Northing_m",
    "Easting_rounded",
    "Northing_rounded",
    "Latitude",
    "Longitude",
    "FRS",
    "IncidentStationGround",
    "FirstPumpArriving_AttendanceTime",
    "FirstPumpArriving_DeployedFromStation",
    "SecondPumpArriving_AttendanceTime",
    "SecondPumpArriving_DeployedFromStation",
    "NumStationsWithPumpsAttending",
    "NumPumpsAttending",
    "PumpCount",
    "PumpMinutesRounded",
    "Notional Cost (£)",
    "NumCalls",
)

READ_FIELDS = {
    "IncidentNumber",
    "DateOfCall",
    "CalYear",
    "TimeOfCall",
    "HourOfCall",
    "IncidentGroup",
    "StopCodeDescription",
    "PropertyCategory",
    "PropertyType",
    "Postcode_district",
    "IncGeo_BoroughCode",
    "IncGeo_BoroughName",
    "ProperCase",
    "IncGeo_WardCode",
    "IncGeo_WardName",
    "IncGeo_WardNameNew",
    "Easting_rounded",
    "Northing_rounded",
    "FRS",
    "IncidentStationGround",
    "FirstPumpArriving_AttendanceTime",
    "FirstPumpArriving_DeployedFromStation",
    "SecondPumpArriving_AttendanceTime",
    "SecondPumpArriving_DeployedFromStation",
    "NumStationsWithPumpsAttending",
    "NumPumpsAttending",
    "PumpCount",
    "PumpMinutesRounded",
    "Notional Cost (£)",
    "NumCalls",
}

INTEGER_SOURCE_FIELDS = {
    "CalYear": "calendar_year",
    "HourOfCall": "hour_of_call",
    "Easting_rounded": "easting_rounded",
    "Northing_rounded": "northing_rounded",
    "FirstPumpArriving_AttendanceTime": "first_pump_attendance_seconds",
    "SecondPumpArriving_AttendanceTime": "second_pump_attendance_seconds",
    "NumStationsWithPumpsAttending": "stations_with_pumps_attending",
    "NumPumpsAttending": "pumps_attending",
    "PumpCount": "pump_count",
    "PumpMinutesRounded": "pump_minutes_rounded",
    "Notional Cost (£)": "notional_cost_gbp",
    "NumCalls": "calls_received",
}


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


def portal_multipart_hash(path: Path, *, part_size: int = 5 * 1024 * 1024) -> str:
    """Reproduce the London Datastore/S3 ETag shown in portal metadata."""

    part_digests: list[bytes] = []
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(part_size), b""):
            digest = hashlib.md5(usedforsecurity=False)
            digest.update(block)
            part_digests.append(digest.digest())
    if not part_digests:
        digest = hashlib.md5(usedforsecurity=False)
        return digest.hexdigest()
    if len(part_digests) == 1:
        return part_digests[0].hex()
    combined = hashlib.md5(usedforsecurity=False)
    combined.update(b"".join(part_digests))
    return f"{combined.hexdigest()}-{len(part_digests)}"


def atomic_write_text(path: Path, content: str) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(content, encoding="utf-8")
    os.replace(temp, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temp, index=False)
    os.replace(temp, path)


def download(source: PinnedSource, *, force: bool) -> None:
    if source.path.exists() and not force:
        return
    print(f"  fetch   {source.title}")
    temp = source.path.with_name(f".{source.path.name}.download")
    request = urllib.request.Request(
        source.url, headers={"User-Agent": USER_AGENT}
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request, timeout=180, context=TLS_CONTEXT
            ) as response, temp.open("wb") as output:
                for block in iter(lambda: response.read(1024 * 1024), b""):
                    output.write(block)
            break
        except (OSError, urllib.error.URLError, TimeoutError) as error:
            last_error = error
            temp.unlink(missing_ok=True)
            if attempt < 2:
                time.sleep(2**attempt)
    else:
        raise RuntimeError(f"Download failed after 3 attempts: {source.url}") from last_error

    try:
        validate_pinned_source(source, path=temp)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    os.replace(temp, source.path)


def validate_pinned_source(source: PinnedSource, *, path: Path | None = None) -> None:
    target = path or source.path
    if not target.is_file():
        raise RuntimeError(f"Missing pinned source: {target}")
    size = target.stat().st_size
    if size != source.expected_bytes:
        raise RuntimeError(
            f"Pinned byte length changed for {source.title}: expected "
            f"{source.expected_bytes}, got {size}. Inspect and deliberately repin."
        )
    actual_hash = sha256_file(target)
    if actual_hash != source.sha256:
        raise RuntimeError(
            f"Pinned checksum changed for {source.title}: expected "
            f"{source.sha256}, got {actual_hash}. Inspect and deliberately repin."
        )
    actual_portal_hash = portal_multipart_hash(target)
    if actual_portal_hash != source.portal_resource_hash:
        raise RuntimeError(
            f"Portal resource hash mismatch for {source.title}: expected "
            f"{source.portal_resource_hash}, got {actual_portal_hash}"
        )
    try:
        with zipfile.ZipFile(target) as archive:
            bad_member = archive.testzip()
    except zipfile.BadZipFile as error:
        raise RuntimeError(f"Invalid XLSX archive: {target}") from error
    if bad_member is not None:
        raise RuntimeError(f"Corrupt XLSX member in {target}: {bad_member}")


def shared_strings(archive: zipfile.ZipFile) -> list[str]:
    values: list[str] = []
    with archive.open("xl/sharedStrings.xml") as handle:
        for _, element in ET.iterparse(handle, events=("end",)):
            if element.tag == f"{XML_NS}si":
                values.append(
                    "".join(node.text or "" for node in element.iter(f"{XML_NS}t"))
                )
                element.clear()
    return values


def column_number(reference: str) -> int:
    match = CELL_REFERENCE.fullmatch(reference)
    if match is None:
        raise RuntimeError(f"Invalid XLSX cell reference: {reference!r}")
    result = 0
    for character in match.group(1):
        result = result * 26 + ord(character) - ord("A") + 1
    return result - 1


def cell_value(cell: ET.Element, strings: list[str]) -> str | None:
    value = cell.find(f"{XML_NS}v")
    if value is None or value.text is None:
        inline = cell.find(f"{XML_NS}is")
        if inline is None:
            return None
        return "".join(node.text or "" for node in inline.iter(f"{XML_NS}t"))
    raw = value.text
    if cell.get("t") == "s":
        return strings[int(raw)]
    return raw


def iter_workbook_records(path: Path) -> Iterator[dict[str, str | None]]:
    """Yield selected columns from the first worksheet without openpyxl."""

    with zipfile.ZipFile(path) as archive:
        strings = shared_strings(archive)
        headers: dict[int, str] | None = None
        wanted_indexes: set[int] = set()
        with archive.open("xl/worksheets/sheet1.xml") as handle:
            for _, row in ET.iterparse(handle, events=("end",)):
                if row.tag != f"{XML_NS}row":
                    continue
                cells = {
                    column_number(cell.get("r", "")): cell_value(cell, strings)
                    for cell in row.findall(f"{XML_NS}c")
                }
                if headers is None:
                    headers = {
                        index: value
                        for index, value in cells.items()
                        if value is not None
                    }
                    observed = tuple(headers[index] for index in sorted(headers))
                    if observed != EXPECTED_HEADERS:
                        missing = sorted(set(EXPECTED_HEADERS) - set(observed))
                        extra = sorted(set(observed) - set(EXPECTED_HEADERS))
                        raise RuntimeError(
                            "LFB workbook schema drift detected. "
                            f"missing={missing}, extra={extra}, "
                            f"observed_columns={len(observed)}"
                        )
                    wanted_indexes = {
                        index for index, name in headers.items() if name in READ_FIELDS
                    }
                else:
                    yield {
                        headers[index]: cells.get(index)
                        for index in wanted_indexes
                    }
                row.clear()


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return None if cleaned in NULL_VALUES else cleaned


def optional_int(value: Any) -> int | None:
    cleaned = clean_text(value)
    if cleaned is None:
        return None
    number = float(cleaned)
    if not number.is_integer():
        raise ValueError(f"Expected integer-like value, got {cleaned!r}")
    return int(number)


def excel_date(value: Any) -> date:
    cleaned = clean_text(value)
    if cleaned is None:
        raise ValueError("Excel date is missing")
    try:
        return date(1899, 12, 30) + timedelta(days=int(float(cleaned)))
    except ValueError:
        return datetime.fromisoformat(cleaned).date()


def excel_time(value: Any) -> datetime_time:
    cleaned = clean_text(value)
    if cleaned is None:
        raise ValueError("Excel time is missing")
    try:
        seconds = round(float(cleaned) * 86_400) % 86_400
        return datetime_time(
            hour=seconds // 3_600,
            minute=(seconds % 3_600) // 60,
            second=seconds % 60,
        )
    except ValueError:
        return datetime_time.fromisoformat(cleaned)


def normalise_fire_record(source: dict[str, Any]) -> dict[str, Any]:
    call_date = excel_date(source.get("DateOfCall"))
    call_time = excel_time(source.get("TimeOfCall"))
    result: dict[str, Any] = {
        "incident_number": clean_text(source.get("IncidentNumber")),
        "date_of_call": call_date.isoformat(),
        "time_of_call_local": call_time.isoformat(),
        "call_datetime_local": datetime.combine(call_date, call_time).isoformat(),
        "incident_group": clean_text(source.get("IncidentGroup")),
        "fire_class": clean_text(source.get("StopCodeDescription")),
        "property_category": clean_text(source.get("PropertyCategory")),
        "property_type": clean_text(source.get("PropertyType")),
        "postcode_district": clean_text(source.get("Postcode_district")),
        "borough_code": clean_text(source.get("IncGeo_BoroughCode")),
        "borough_name": clean_text(source.get("ProperCase"))
        or clean_text(source.get("IncGeo_BoroughName")),
        "ward_code": clean_text(source.get("IncGeo_WardCode")),
        "ward_name": clean_text(source.get("IncGeo_WardNameNew"))
        or clean_text(source.get("IncGeo_WardName")),
        "fire_rescue_service": clean_text(source.get("FRS")),
        "incident_station_ground": clean_text(source.get("IncidentStationGround")),
        "first_pump_deployed_from_station": clean_text(
            source.get("FirstPumpArriving_DeployedFromStation")
        ),
        "second_pump_deployed_from_station": clean_text(
            source.get("SecondPumpArriving_DeployedFromStation")
        ),
    }
    for source_name, output_name in INTEGER_SOURCE_FIELDS.items():
        result[output_name] = optional_int(source.get(source_name))
    return result


def valid_bng_point(easting: Any, northing: Any) -> bool:
    return (
        isinstance(easting, Integral)
        and not isinstance(easting, bool)
        and isinstance(northing, Integral)
        and not isinstance(northing, bool)
        and 0 <= easting <= 700_000
        and 0 <= northing <= 1_300_000
    )


def fire_category(value: Any) -> str:
    text = (clean_text(value) or "").casefold()
    if text == "primary fire":
        return "primary"
    if text == "secondary fire":
        return "secondary"
    if text == "chimney fire":
        return "chimney"
    return "other"


def nullable_integer_columns(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for column in INTEGER_SOURCE_FIELDS.values():
        frame[column] = pd.array(frame[column], dtype="Int64")
    return frame


def attach_lsoa(points: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, int]:
    boundaries = gpd.read_file(LSOA_PATH)[["LSOA21CD", "LSOA21NM", "geometry"]]
    if boundaries.crs.to_epsg() != 27700:
        boundaries = boundaries.to_crs(27700)
    joined = gpd.sjoin(points, boundaries, how="left", predicate="within")
    joined = joined.drop(columns=["index_right"])
    joined = joined.rename(
        columns={"LSOA21CD": "lsoa21_code", "LSOA21NM": "lsoa21_name"}
    )
    matched = int(joined["lsoa21_code"].notna().sum())
    joined["inside_london_lsoa"] = joined["lsoa21_code"].notna()
    return joined, matched


def make_monthly_borough(frame: pd.DataFrame) -> pd.DataFrame:
    values = frame.copy()
    values["call_month"] = values["date_of_call"].str.slice(0, 7)
    values["category"] = values["fire_class"].map(fire_category)
    values["has_spatial_point"] = [
        valid_bng_point(easting, northing)
        for easting, northing in zip(
            values["easting_rounded"], values["northing_rounded"], strict=True
        )
    ]
    for category in ("primary", "secondary", "chimney", "other"):
        values[f"{category}_fire_incidents"] = values["category"].eq(category).astype(int)
    grouped = values.groupby(
        ["call_month", "borough_code", "borough_name"],
        dropna=False,
        as_index=False,
    ).agg(
        total_fire_incidents=("incident_number", "size"),
        primary_fire_incidents=("primary_fire_incidents", "sum"),
        secondary_fire_incidents=("secondary_fire_incidents", "sum"),
        chimney_fire_incidents=("chimney_fire_incidents", "sum"),
        other_fire_incidents=("other_fire_incidents", "sum"),
        incidents_with_spatial_point=("has_spatial_point", "sum"),
        median_first_pump_attendance_seconds=(
            "first_pump_attendance_seconds",
            "median",
        ),
    )
    grouped["median_first_pump_attendance_seconds"] = grouped[
        "median_first_pump_attendance_seconds"
    ].round(1)
    return grouped.sort_values(["call_month", "borough_code"], na_position="last")


def make_lsoa_year(points: gpd.GeoDataFrame) -> pd.DataFrame:
    matched = points[points["lsoa21_code"].notna()].copy()
    matched["category"] = matched["fire_class"].map(fire_category)
    for category in ("primary", "secondary", "chimney", "other"):
        matched[f"{category}_fire_incidents"] = matched["category"].eq(category).astype(int)
    grouped = matched.groupby(
        ["calendar_year", "lsoa21_code", "lsoa21_name"], as_index=False
    ).agg(
        total_fire_incidents=("incident_number", "size"),
        primary_fire_incidents=("primary_fire_incidents", "sum"),
        secondary_fire_incidents=("secondary_fire_incidents", "sum"),
        chimney_fire_incidents=("chimney_fire_incidents", "sum"),
        other_fire_incidents=("other_fire_incidents", "sum"),
        median_first_pump_attendance_seconds=(
            "first_pump_attendance_seconds",
            "median",
        ),
    )
    grouped["median_first_pump_attendance_seconds"] = grouped[
        "median_first_pump_attendance_seconds"
    ].round(1)
    return grouped.sort_values(["calendar_year", "lsoa21_code"])


def source_manifest(source: PinnedSource, *, verified_at: str) -> dict[str, Any]:
    local_mtime = datetime.fromtimestamp(source.path.stat().st_mtime, UTC).replace(
        microsecond=0
    )
    return {
        "title": source.title,
        "publisher": "London Fire Brigade via London Datastore",
        "landing_page": LANDING_PAGE,
        "download_url": source.url,
        "local_path": relative(source.path),
        "bytes": source.path.stat().st_size,
        "sha256": sha256_file(source.path),
        "portal_resource_hash": source.portal_resource_hash,
        "local_file_mtime_utc": local_mtime.isoformat(),
        "verified_at_utc": verified_at,
        "license": "UK Open Government Licence v2",
        "license_url": OGL_V2_URL,
        "required_attribution": (
            "Contains public sector information licensed under the "
            "Open Government Licence v2.0; source: London Fire Brigade."
        ),
    }


def derived_manifest(path: Path, *, role: str, rows: int) -> dict[str, Any]:
    return {
        "role": role,
        "local_path": relative(path),
        "rows": rows,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def prepare() -> dict[str, Any]:
    print("Reading the pinned workbooks with a streaming XLSX parser...")
    total_rows = 0
    group_counts: Counter[str] = Counter()
    fire_records: list[dict[str, Any]] = []
    fire_ids: set[str] = set()
    duplicate_fire_ids: list[str] = []
    source_min_date: date | None = None
    source_max_date: date | None = None
    source_ranges: list[dict[str, Any]] = []

    for pinned in (HISTORIC_SOURCE, INCIDENT_SOURCE):
        source_rows = 0
        source_fire_rows = 0
        local_min: date | None = None
        local_max: date | None = None
        for row in iter_workbook_records(pinned.path):
            total_rows += 1
            source_rows += 1
            group = clean_text(row.get("IncidentGroup")) or "missing"
            group_counts[group] += 1
            row_date = excel_date(row.get("DateOfCall"))
            local_min = row_date if local_min is None else min(local_min, row_date)
            local_max = row_date if local_max is None else max(local_max, row_date)
            source_min_date = (
                row_date if source_min_date is None else min(source_min_date, row_date)
            )
            source_max_date = (
                row_date if source_max_date is None else max(source_max_date, row_date)
            )
            if group != "Fire":
                continue
            source_fire_rows += 1
            record = normalise_fire_record(row)
            incident_number = record["incident_number"]
            if incident_number in fire_ids:
                duplicate_fire_ids.append(str(incident_number))
            else:
                fire_ids.add(str(incident_number))
            fire_records.append(record)
        source_ranges.append(
            {
                "local_path": relative(pinned.path),
                "all_incident_rows": source_rows,
                "fire_incident_rows": source_fire_rows,
                "date_min": local_min.isoformat() if local_min else None,
                "date_max": local_max.isoformat() if local_max else None,
            }
        )

    if not fire_records or source_min_date is None or source_max_date is None:
        raise RuntimeError("No fire records were found in the official workbook")
    if duplicate_fire_ids:
        raise RuntimeError(
            f"Duplicate fire incident numbers found: {duplicate_fire_ids[:10]}"
        )
    if source_min_date != date(2018, 1, 1) or source_max_date != date(2026, 7, 31):
        raise RuntimeError(
            "Pinned source time range changed: expected 2018-01-01 through "
            f"2026-07-31, got {source_min_date} through {source_max_date}"
        )
    expected_ranges = [
        ("2018-01-01", "2023-12-30"),
        ("2024-01-01", "2026-07-31"),
    ]
    observed_ranges = [(item["date_min"], item["date_max"]) for item in source_ranges]
    if observed_ranges != expected_ranges:
        raise RuntimeError(
            f"Pinned per-file time ranges changed: expected {expected_ranges}, "
            f"got {observed_ranges}"
        )

    fires = nullable_integer_columns(pd.DataFrame.from_records(fire_records))
    spatial_mask = [
        valid_bng_point(easting, northing)
        for easting, northing in zip(
            fires["easting_rounded"], fires["northing_rounded"], strict=True
        )
    ]
    spatial = fires.loc[spatial_mask].copy()
    points = gpd.GeoDataFrame(
        spatial,
        geometry=gpd.points_from_xy(
            spatial["easting_rounded"], spatial["northing_rounded"]
        ),
        crs="EPSG:27700",
    )
    points, matched_lsoa = attach_lsoa(points)

    print("Writing privacy-minimised incident and aggregate products...")
    temp_gpkg = FIRES_PATH.with_name(f".{FIRES_PATH.stem}.tmp.gpkg")
    temp_gpkg.unlink(missing_ok=True)
    points.to_file(temp_gpkg, layer="fire_incidents", driver="GPKG")
    os.replace(temp_gpkg, FIRES_PATH)

    monthly = make_monthly_borough(fires)
    lsoa_year = make_lsoa_year(points)
    atomic_write_csv(monthly, MONTHLY_PATH)
    atomic_write_csv(lsoa_year, LSOA_YEAR_PATH)

    fire_class_counts = Counter(
        (clean_text(value) or "missing") for value in fires["fire_class"]
    )
    property_category_counts = Counter(
        (clean_text(value) or "missing") for value in fires["property_category"]
    )
    generated = utc_now()
    manifest = {
        "schema_version": 1,
        "generated_at_utc": generated,
        "dataset": "London Fire Brigade incident records — fire subset",
        "snapshot": {
            "portal_updated_at_utc": "2026-08-25T11:52:27Z",
            "portal_declared_from": "2018-01",
            "portal_declared_to": "2026-07",
        },
        "sources": [
            source_manifest(HISTORIC_SOURCE, verified_at=generated),
            source_manifest(INCIDENT_SOURCE, verified_at=generated),
            source_manifest(METADATA_SOURCE, verified_at=generated),
        ],
        "processing": {
            "selector": "IncidentGroup == 'Fire'",
            "geometry": (
                "Point from Easting_rounded/Northing_rounded in EPSG:27700; "
                "the LFB metadata describes these coordinates as rounded up to "
                "the nearest 50 metres."
            ),
            "time_basis": (
                "DateOfCall and TimeOfCall retained as Europe/London local clock "
                "values; the source does not encode a UTC offset."
            ),
            "privacy_minimisation": (
                "Full postcode, UPRN, USRN, exact easting/northing, latitude and "
                "longitude are excluded from derived products."
            ),
            "lsoa_join": (
                "Point-within-polygon join to ONS LSOA 2021 BGC V5. Unmatched "
                "points are retained without an LSOA assignment."
            ),
        },
        "quality": {
            "all_incident_rows": total_rows,
            "source_file_ranges": source_ranges,
            "incident_group_counts": dict(sorted(group_counts.items())),
            "fire_incident_rows": len(fires),
            "unique_fire_incident_numbers": len(fire_ids),
            "duplicate_fire_incident_numbers": len(duplicate_fire_ids),
            "source_date_min": source_min_date.isoformat(),
            "source_date_max": source_max_date.isoformat(),
            "fire_date_min": str(fires["date_of_call"].min()),
            "fire_date_max": str(fires["date_of_call"].max()),
            "fire_records_with_valid_bng_point": len(points),
            "fire_records_without_valid_bng_point": len(fires) - len(points),
            "fire_records_joined_to_lsoa21": matched_lsoa,
            "fire_class_counts": dict(sorted(fire_class_counts.items())),
            "property_category_counts": dict(
                sorted(property_category_counts.items())
            ),
        },
        "derived": [
            derived_manifest(
                FIRES_PATH,
                role="privacy-minimised LFB fire incident points, EPSG:27700",
                rows=len(points),
            ),
            derived_manifest(
                MONTHLY_PATH,
                role="monthly fire counts by London borough",
                rows=len(monthly),
            ),
            derived_manifest(
                LSOA_YEAR_PATH,
                role="annual fire counts by joined LSOA21",
                rows=len(lsoa_year),
            ),
        ],
        "limitations": [
            "An attended incident point is not a fire perimeter or spread model.",
            "Incident frequency is not probability for a future individual event.",
            "Pump counts, response times and notional cost are operational fields, not a severity scale.",
            "The 2026 calendar year is partial through July and must not be compared with complete years without normalisation.",
            "Rounded coordinates can change boundary/LSOA assignment near polygon edges.",
        ],
    }
    atomic_write_text(MANIFEST_PATH, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="redownload only the two pinned official source targets",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="require cached pinned sources and do not use the network",
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    if not LSOA_PATH.is_file():
        raise RuntimeError(
            f"Canonical ONS LSOA data is required first: {relative(LSOA_PATH)}"
        )
    for source in (HISTORIC_SOURCE, INCIDENT_SOURCE, METADATA_SOURCE):
        if args.offline:
            validate_pinned_source(source)
        else:
            download(source, force=args.force_download)
            validate_pinned_source(source)

    manifest = prepare()
    quality = manifest["quality"]
    print("LFB fire data ready")
    print(f"  source incidents: {quality['all_incident_rows']:,}")
    print(f"  fire incidents:   {quality['fire_incident_rows']:,}")
    print(f"  spatial points:   {quality['fire_records_with_valid_bng_point']:,}")
    print(f"  LSOA matched:     {quality['fire_records_joined_to_lsoa21']:,}")
    print(f"  manifest:         {relative(MANIFEST_PATH)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
