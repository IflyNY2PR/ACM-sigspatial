#!/usr/bin/env python3
"""Fetch and validate TfL's 2023 LSOA-aggregated PTAL snapshot.

The source is the public WebCAT LSOA FeatureServer whose service description
attributes the PTAL measure to Transport for London.  Only attributes are
redistributed here; the canonical geometry continues to come from ONS.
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
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import certifi
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
TFL_ROOT = ROOT / "data" / "external" / "tfl"
DERIVED = TFL_ROOT / "derived"
OUTPUT = DERIVED / "london_lsoa_ptal_2023.csv"
MANIFEST = TFL_ROOT / "manifest.json"
LEGACY_REFERENCE = ROOT / "data" / "ptal.csv"
ITEM_ID = "c60141d49a384a4c8b506ebb25e5159a"
SERVICE = (
    "https://services1.arcgis.com/YswvgzOodUvqkoCN/arcgis/rest/services/"
    "WebCAT_LSOA_Average_PTAL_2023/FeatureServer/0"
)
QUERY = SERVICE + "/query"
LANDING_PAGE = f"https://www.arcgis.com/home/item.html?id={ITEM_ID}"
TFL_OPEN_DATA = "https://tfl.gov.uk/info-for/open-data-users/our-open-data"
WEBCAT_TERMS = "https://tfl.gov.uk/corporate/terms-and-conditions/webcat"
EXPECTED_ROWS = 4_994
EXPECTED_SERVICE_LAST_EDIT_MS = 1_743_696_512_271
USER_AGENT = "GridGuard-OASIS-2026-TfL-data-prep/0.1"
TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())
LSOA_PATTERN = re.compile(r"E01\d{6}")


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def utc_from_milliseconds(value: int | float | None) -> str | None:
    if value is None:
        return None
    return datetime.fromtimestamp(float(value) / 1_000, UTC).replace(
        microsecond=0
    ).isoformat()


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_text(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def request_json(
    url: str, *, form: dict[str, Any] | None = None, timeout: int = 120
) -> dict[str, Any]:
    body = None
    headers = {"User-Agent": USER_AGENT}
    if form is not None:
        body = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=body, headers=headers)
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request, timeout=timeout, context=TLS_CONTEXT
            ) as response:
                payload = response.read()
            result = json.loads(payload)
            if "error" in result:
                raise RuntimeError(f"ArcGIS response error: {result['error']}")
            return result
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2**attempt)
    raise RuntimeError(f"Request failed after 3 attempts: {url}") from last_error


def fetch_records() -> tuple[pd.DataFrame, dict[str, Any]]:
    metadata = request_json(SERVICE + "?f=json")
    edit_ms = metadata.get("editingInfo", {}).get("lastEditDate")
    if edit_ms is not None and int(edit_ms) != EXPECTED_SERVICE_LAST_EDIT_MS:
        raise RuntimeError(
            "TfL PTAL service edit timestamp changed; inspect the upstream revision "
            "before accepting a new snapshot."
        )
    ids_response = request_json(
        QUERY,
        form={
            "where": "1=1",
            "returnIdsOnly": "true",
            "returnGeometry": "false",
            "f": "json",
        },
    )
    object_ids = sorted(int(value) for value in ids_response.get("objectIds", []))
    if len(object_ids) != EXPECTED_ROWS:
        raise RuntimeError(
            f"Expected {EXPECTED_ROWS:,} PTAL objects, got {len(object_ids):,}"
        )
    fields = [
        "LSOA21CD",
        "LSOA21NM",
        "borough",
        "mean_AI",
        "average_ptal_2023_num",
        "average_ptal_2023_cat",
    ]
    records: list[dict[str, Any]] = []
    for start in range(0, len(object_ids), 1_000):
        response = request_json(
            QUERY,
            form={
                "objectIds": ",".join(
                    str(value) for value in object_ids[start : start + 1_000]
                ),
                "outFields": ",".join(fields),
                "returnGeometry": "false",
                "f": "json",
            },
        )
        records.extend(
            feature["attributes"] for feature in response.get("features", [])
        )
    frame = pd.DataFrame.from_records(records, columns=fields).rename(
        columns={"average_ptal_2023_cat": "MEAN_PTAL_2023"}
    )
    frame = frame.sort_values("LSOA21CD").reset_index(drop=True)
    return frame, metadata


def validate(frame: pd.DataFrame) -> dict[str, Any]:
    if len(frame) != EXPECTED_ROWS:
        raise RuntimeError(f"Expected {EXPECTED_ROWS:,} PTAL rows, got {len(frame):,}")
    if frame["LSOA21CD"].isna().any() or frame["LSOA21CD"].duplicated().any():
        raise RuntimeError("PTAL LSOA identifiers must be non-null and unique")
    malformed = [
        value
        for value in frame["LSOA21CD"].astype(str)
        if LSOA_PATTERN.fullmatch(value) is None
    ]
    if malformed:
        raise RuntimeError(f"Malformed LSOA codes: {malformed[:5]}")
    if frame[["mean_AI", "MEAN_PTAL_2023"]].isna().any().any():
        raise RuntimeError("PTAL access index/category contains missing values")
    allowed = {"0", "1a", "1b", "2", "3", "4", "5", "6a", "6b"}
    unexpected = set(frame["MEAN_PTAL_2023"].astype(str)) - allowed
    if unexpected:
        raise RuntimeError(f"Unexpected PTAL categories: {sorted(unexpected)}")

    comparison: dict[str, Any] = {"legacy_reference_available": False}
    if LEGACY_REFERENCE.is_file():
        legacy = pd.read_csv(
            LEGACY_REFERENCE, dtype={"LSOA21CD": "string"}
        )[["LSOA21CD", "mean_AI", "MEAN_PTAL_2023"]]
        compared = frame.merge(
            legacy,
            on="LSOA21CD",
            suffixes=("_official", "_legacy"),
            validate="one_to_one",
        )
        comparison = {
            "legacy_reference_available": True,
            "legacy_reference_path": relative(LEGACY_REFERENCE),
            "matched_rows": len(compared),
            "max_absolute_mean_ai_difference": float(
                (
                    compared["mean_AI_official"]
                    - compared["mean_AI_legacy"]
                ).abs().max()
            ),
            "ptal_category_mismatches": int(
                compared["MEAN_PTAL_2023_official"]
                .ne(compared["MEAN_PTAL_2023_legacy"])
                .sum()
            ),
        }
        if (
            comparison["max_absolute_mean_ai_difference"] > 1e-9
            or comparison["ptal_category_mismatches"]
        ):
            raise RuntimeError("Existing PTAL values differ from the TfL service")
    return comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="query the pinned upstream service even when a cached output exists",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="require and validate the cached derived CSV without network access",
    )
    args = parser.parse_args()
    if args.refresh and args.offline:
        parser.error("--refresh and --offline are mutually exclusive")
    DERIVED.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, Any] = {}
    if OUTPUT.is_file() and not args.refresh:
        print(f"Using cached {relative(OUTPUT)}")
        frame = pd.read_csv(OUTPUT, dtype={"LSOA21CD": "string"})
        if MANIFEST.is_file():
            existing = json.loads(MANIFEST.read_text(encoding="utf-8"))
            expected = existing.get("derived", {}).get("sha256")
            if expected and sha256_file(OUTPUT) != expected:
                raise RuntimeError("Cached TfL PTAL checksum differs from its manifest")
        elif args.offline:
            raise RuntimeError("Offline mode requires data/external/tfl/manifest.json")
    else:
        if args.offline:
            parser.error(f"Offline cache is missing: {relative(OUTPUT)}")
        print("Querying TfL WebCAT LSOA PTAL 2023 service...")
        frame, metadata = fetch_records()
        temporary = OUTPUT.with_name(f".{OUTPUT.name}.tmp")
        frame.to_csv(temporary, index=False)
        os.replace(temporary, OUTPUT)

    comparison = validate(frame)
    if not metadata and MANIFEST.is_file():
        existing = json.loads(MANIFEST.read_text(encoding="utf-8"))
        source = existing.get("source", {})
        service_last_edit_utc = source.get("service_last_edit_utc")
        retrieved_at = source.get("retrieved_at_utc")
        copyright_text = source.get("copyright_text")
    else:
        service_last_edit_utc = utc_from_milliseconds(
            metadata.get("editingInfo", {}).get("lastEditDate")
        )
        retrieved_at = utc_now()
        copyright_text = metadata.get("copyrightText") or (
            "Transport for London (TfL). LSOA geography: Office for National "
            "Statistics licensed under the Open Government Licence v3.0; "
            "contains OS data © Crown copyright and database right."
        )
    manifest = {
        "schema_version": 1,
        "source": {
            "title": "WebCAT LSOA Average PTAL 2023",
            "publisher": "Transport for London (service hosted on ArcGIS Online)",
            "item_id": ITEM_ID,
            "landing_page": LANDING_PAGE,
            "query_url": QUERY,
            "query": (
                "all object IDs; selected PTAL attributes; returnGeometry=false; "
                "batches of 1,000"
            ),
            "retrieved_at_utc": retrieved_at,
            "service_last_edit_utc": service_last_edit_utc,
            "copyright_text": copyright_text,
            "terms_url": WEBCAT_TERMS,
            "open_data_page": TFL_OPEN_DATA,
            "required_attribution": (
                "Public Transport Accessibility Levels: Transport for London. "
                "LSOA names: Office for National Statistics."
            ),
        },
        "derived": {
            "path": relative(OUTPUT),
            "rows": len(frame),
            "columns": list(frame.columns),
            "bytes": OUTPUT.stat().st_size,
            "sha256": sha256_file(OUTPUT),
            "geometry_included": False,
        },
        "quality": {
            "unique_lsoa21_codes": int(frame["LSOA21CD"].nunique()),
            "missing_cells": int(frame.isna().sum().sum()),
            "mean_ai_min": float(frame["mean_AI"].min()),
            "mean_ai_max": float(frame["mean_AI"].max()),
            "ptal_category_counts": {
                str(key): int(value)
                for key, value in frame["MEAN_PTAL_2023"]
                .value_counts()
                .sort_index()
                .items()
            },
            "comparison_to_preexisting_file": comparison,
        },
        "limitations": [
            "PTAL measures access to the public transport network, not live service status, capacity, step-free access, or evacuation suitability.",
            "The service aggregates a 100 m PTAL grid to LSOA; within-LSOA variation is hidden.",
            "Use is subject to TfL WebCAT terms; this cache contains attributes only and uses the separate canonical ONS geometry.",
        ],
    }
    atomic_write_text(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(
        f"Verified {len(frame):,} LSOAs; SHA-256 {manifest['derived']['sha256']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
