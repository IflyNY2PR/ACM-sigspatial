#!/usr/bin/env python3
"""Fetch and prepare the minimum official geography and Census data for GridGuard.

The script uses the 4,994 LSOA21 identifiers in the verified TfL PTAL snapshot
as the canonical Greater London list.  It downloads official Census 2021 bulk files
from Nomis, queries ONS Geography services for 2021 boundaries and the
2011-to-2021 exact-fit lookup, validates the joins, and writes compact derived
assets plus a machine-readable provenance manifest.

Network access is required on the first run.  Census ZIP files are cached and
verified against pinned SHA-256 checksums; ONS feature services are queried on
every run so their retrieval time and resulting checksum remain explicit.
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
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

# Keep coordinate transformations deterministic in environments where the
# optional OSTN15 grid is unavailable.  The ONS geometry itself is already
# supplied in EPSG:27700, so no transform is needed for the canonical output.
os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
import pandas as pd
import certifi


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PTAL_PATH = DATA / "external" / "tfl" / "derived" / "london_lsoa_ptal_2023.csv"
ONS_ROOT = DATA / "external" / "ons"
RAW_DIR = ONS_ROOT / "raw"
DERIVED_DIR = ONS_ROOT / "derived"
MANIFEST_PATH = ONS_ROOT / "manifest.json"

BOUNDARY_ITEM_ID = "68515293204e43ca8ab56fa13ae8a547"
BOUNDARY_QUERY_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Lower_layer_Super_Output_Areas_December_2021_Boundaries_EW_BGC_V5/"
    "FeatureServer/0/query"
)
LOOKUP_ITEM_ID = "cbfe64cc03d74af982c1afec639bafd1"
LOOKUP_QUERY_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "LSOA11_LSOA21_LAD22_EW_LU_v5/FeatureServer/0/query"
)

BOUNDARY_PATH = DERIVED_DIR / "london_lsoa_2021_bgc_v5.gpkg"
LOOKUP_PATH = DERIVED_DIR / "lsoa11_lsoa21_london_exact_fit_v3.csv"
VULNERABILITY_PATH = DERIVED_DIR / "london_census_2021_vulnerability.csv"


@dataclass(frozen=True)
class CensusSource:
    dataset_id: str
    title: str
    filename: str
    member: str
    url: str
    landing_page: str
    sha256: str
    expected_bytes: int


CENSUS_SOURCES = (
    CensusSource(
        dataset_id="TS007A",
        title="Age by five-year age bands",
        filename="census2021-ts007a.zip",
        member="census2021-ts007a-lsoa.csv",
        url=(
            "https://www.nomisweb.co.uk/output/census/2021/"
            "census2021-ts007a.zip"
        ),
        landing_page="https://www.nomisweb.co.uk/datasets/c2021ts007a",
        sha256="041e57fa6d3243fd622772767bba08ea64dece3d57de909f1fbcf675f888cad7",
        expected_bytes=5_714_105,
    ),
    CensusSource(
        dataset_id="TS038",
        title="Disability",
        filename="census2021-ts038.zip",
        member="census2021-ts038-lsoa.csv",
        url=(
            "https://www.nomisweb.co.uk/output/census/2021/"
            "census2021-ts038.zip"
        ),
        landing_page="https://www.nomisweb.co.uk/datasets/c2021ts038",
        sha256="74d42a2b4138d3182a17e99eba1140d571ee2a48edf4a0210ab525e1aca8bff6",
        expected_bytes=3_490_582,
    ),
    CensusSource(
        dataset_id="TS045",
        title="Car or van availability",
        filename="census2021-ts045.zip",
        member="census2021-ts045-lsoa.csv",
        url=(
            "https://www.nomisweb.co.uk/output/census/2021/"
            "census2021-ts045.zip"
        ),
        landing_page="https://www.nomisweb.co.uk/datasets/c2021ts045",
        sha256="95593dcd53247d4458e97edd7454577a63e47fd43be957f0a2460e872efdc070",
        expected_bytes=2_657_395,
    ),
)

USER_AGENT = "GridGuard-OASIS-2026-data-prep/0.1"
LSOA_PATTERN = re.compile(r"E01\d{6}")
TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path) -> str:
    return str(path.relative_to(ROOT))


def chunks(values: list[Any], size: int) -> Iterable[list[Any]]:
    for start in range(0, len(values), size):
        yield values[start : start + size]


def atomic_write_text(path: Path, content: str) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(content, encoding="utf-8")
    os.replace(temp, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temp, index=False)
    os.replace(temp, path)


def request_bytes(
    url: str,
    *,
    form: dict[str, Any] | None = None,
    timeout: int = 120,
) -> bytes:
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
                return response.read()
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2**attempt)
    raise RuntimeError(f"Request failed after 3 attempts: {url}") from last_error


def request_json(url: str, *, form: dict[str, Any]) -> dict[str, Any]:
    payload = request_bytes(url, form=form)
    try:
        result = json.loads(payload)
    except json.JSONDecodeError as error:
        preview = payload[:300].decode("utf-8", errors="replace")
        raise RuntimeError(f"Non-JSON response from {url}: {preview}") from error
    if "error" in result:
        raise RuntimeError(f"ArcGIS query error from {url}: {result['error']}")
    return result


def download_census_source(source: CensusSource, *, force: bool) -> dict[str, Any]:
    destination = RAW_DIR / source.filename
    if destination.exists() and not force:
        actual_hash = sha256_file(destination)
        if actual_hash == source.sha256:
            print(f"  cached  {source.dataset_id}: {relative(destination)}")
            return census_source_manifest(source, destination)
        raise RuntimeError(
            f"Cached file checksum mismatch: {destination}\n"
            f"expected {source.sha256}\nactual   {actual_hash}\n"
            "Re-run with --force to replace this single known target."
        )

    print(f"  fetch   {source.dataset_id}: {source.url}")
    temp = destination.with_name(f".{destination.name}.download")
    payload = request_bytes(source.url)
    temp.write_bytes(payload)
    actual_hash = sha256_file(temp)
    if actual_hash != source.sha256:
        temp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Downloaded checksum mismatch for {source.dataset_id}:\n"
            f"expected {source.sha256}\nactual   {actual_hash}\n"
            "The official bulk file may have changed; inspect before updating the pin."
        )
    actual_bytes = temp.stat().st_size
    if actual_bytes != source.expected_bytes:
        temp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Downloaded size mismatch for {source.dataset_id}: expected "
            f"{source.expected_bytes}, got {actual_bytes}"
        )
    with zipfile.ZipFile(temp) as archive:
        bad_member = archive.testzip()
        if bad_member is not None:
            temp.unlink(missing_ok=True)
            raise RuntimeError(f"Corrupt member in {source.dataset_id}: {bad_member}")
        if source.member not in archive.namelist():
            temp.unlink(missing_ok=True)
            raise RuntimeError(f"Missing expected member: {source.member}")
    os.replace(temp, destination)
    return census_source_manifest(source, destination)


def census_source_manifest(source: CensusSource, path: Path) -> dict[str, Any]:
    retrieved = datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(
        microsecond=0
    )
    return {
        "id": source.dataset_id,
        "title": source.title,
        "publisher": "Office for National Statistics via Nomis",
        "landing_page": source.landing_page,
        "download_url": source.url,
        "source_member": source.member,
        "local_path": relative(path),
        "retrieved_at_utc": retrieved.isoformat(),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "license": "Open Government Licence v3.0",
        "license_url": (
            "https://www.nationalarchives.gov.uk/doc/"
            "open-government-licence/version/3/"
        ),
        "required_attribution": (
            "Source: Office for National Statistics licensed under the "
            "Open Government Licence v.3.0"
        ),
    }


def canonical_lsoa_codes() -> tuple[list[str], pd.DataFrame]:
    ptal = pd.read_csv(PTAL_PATH, dtype={"LSOA21CD": "string"})
    required = {"LSOA21CD", "LSOA21NM"}
    missing = required - set(ptal.columns)
    if missing:
        raise RuntimeError(f"PTAL table lacks required fields: {sorted(missing)}")
    if ptal["LSOA21CD"].isna().any() or ptal["LSOA21CD"].duplicated().any():
        raise RuntimeError("PTAL canonical LSOA21 codes must be non-null and unique")
    codes = sorted(ptal["LSOA21CD"].astype(str))
    malformed = [code for code in codes if LSOA_PATTERN.fullmatch(code) is None]
    if malformed:
        raise RuntimeError(f"Malformed LSOA21 codes in PTAL: {malformed[:5]}")
    if len(codes) != 4_994:
        raise RuntimeError(f"Expected 4,994 London LSOA21 codes, found {len(codes):,}")
    return codes, ptal[["LSOA21CD", "LSOA21NM"]].copy()


def fetch_boundaries(codes: list[str]) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    print("  query   ONS LSOA21 BGC V5 boundary service")
    features: list[dict[str, Any]] = []
    for code_batch in chunks(codes, 750):
        quoted = ",".join(f"'{code}'" for code in code_batch)
        response = request_json(
            BOUNDARY_QUERY_URL,
            form={
                "where": f"LSOA21CD IN ({quoted})",
                "outFields": "LSOA21CD,LSOA21NM,BNG_E,BNG_N,LAT,LONG",
                "returnGeometry": "true",
                "outSR": "27700",
                "f": "geojson",
            },
        )
        batch_features = response.get("features", [])
        if len(batch_features) != len(code_batch):
            returned = {
                feature.get("properties", {}).get("LSOA21CD")
                for feature in batch_features
            }
            absent = sorted(set(code_batch) - returned)
            raise RuntimeError(
                "ONS boundary query did not return the requested batch; "
                f"missing examples: {absent[:10]}"
            )
        features.extend(batch_features)

    frame = gpd.GeoDataFrame.from_features(features, crs="EPSG:27700")
    keep = ["LSOA21CD", "LSOA21NM", "BNG_E", "BNG_N", "LAT", "LONG", "geometry"]
    frame = frame[keep].sort_values("LSOA21CD").reset_index(drop=True)
    returned_codes = set(frame["LSOA21CD"].astype(str))
    if len(frame) != len(codes) or returned_codes != set(codes):
        raise RuntimeError("Combined ONS boundary result does not match canonical codes")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise RuntimeError("ONS boundary result contains null or empty geometry")
    invalid = int((~frame.geometry.is_valid).sum())
    if invalid:
        raise RuntimeError(f"ONS boundary result contains {invalid} invalid geometries")

    temp = BOUNDARY_PATH.with_name(f".{BOUNDARY_PATH.stem}.tmp.gpkg")
    temp.unlink(missing_ok=True)
    frame.to_file(temp, layer="lsoa_2021_london", driver="GPKG")
    os.replace(temp, BOUNDARY_PATH)
    return frame, {
        "id": "ONS-LSOA21-BGC-V5-LONDON",
        "title": "London LSOA 2021 boundaries, BGC V5",
        "publisher": "Office for National Statistics",
        "item_id": BOUNDARY_ITEM_ID,
        "landing_page": (
            "https://www.arcgis.com/home/item.html?id=" + BOUNDARY_ITEM_ID
        ),
        "query_url": BOUNDARY_QUERY_URL,
        "query": (
            "LSOA21CD IN canonical codes from "
            "data/external/tfl/derived/london_lsoa_ptal_2023.csv"
        ),
        "retrieved_at_utc": utc_now(),
        "license": "Open Government Licence v3.0; contains Ordnance Survey IPR",
        "license_url": "https://www.ons.gov.uk/methodology/geography/licences",
        "required_attribution": (
            "Source: Office for National Statistics licensed under the Open "
            "Government Licence v.3.0. Contains OS data © Crown copyright and "
            "database right 2026."
        ),
    }


def arcgis_object_ids(url: str, where: str) -> list[int]:
    response = request_json(
        url,
        form={
            "where": where,
            "returnIdsOnly": "true",
            "returnGeometry": "false",
            "f": "json",
        },
    )
    ids = response.get("objectIds")
    if ids is None:
        raise RuntimeError(f"ArcGIS service returned no objectIds for: {where}")
    return sorted(int(value) for value in ids)


def fetch_exact_fit_lookup(
    canonical_codes: list[str],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    print("  query   ONS LSOA11→LSOA21 exact-fit lookup V3")
    where = "LAD22CD LIKE 'E09%'"
    object_ids = arcgis_object_ids(LOOKUP_QUERY_URL, where)
    records: list[dict[str, Any]] = []
    fields = [
        "LSOA11CD",
        "LSOA11NM",
        "CHGIND",
        "LSOA21CD",
        "LSOA21NM",
        "LAD22CD",
        "LAD22NM",
    ]
    for id_batch in chunks(object_ids, 1_000):
        response = request_json(
            LOOKUP_QUERY_URL,
            form={
                "objectIds": ",".join(str(value) for value in id_batch),
                "outFields": ",".join(fields),
                "returnGeometry": "false",
                "f": "json",
            },
        )
        records.extend(feature["attributes"] for feature in response.get("features", []))
    frame = pd.DataFrame.from_records(records, columns=fields)
    if len(frame) != len(object_ids):
        raise RuntimeError(
            f"Expected {len(object_ids):,} lookup rows, received {len(frame):,}"
        )
    frame = frame.sort_values(["LSOA21CD", "LSOA11CD"]).reset_index(drop=True)
    invalid_indicators = set(frame["CHGIND"].dropna()) - {"U", "S", "M", "X"}
    if invalid_indicators:
        raise RuntimeError(f"Unexpected exact-fit change indicators: {invalid_indicators}")
    missing_2021 = sorted(set(canonical_codes) - set(frame["LSOA21CD"]))
    extra_2021 = sorted(set(frame["LSOA21CD"]) - set(canonical_codes))
    if missing_2021 or extra_2021:
        raise RuntimeError(
            "London lookup coverage differs from canonical codes; "
            f"missing={missing_2021[:5]}, extra={extra_2021[:5]}"
        )
    atomic_write_csv(frame, LOOKUP_PATH)
    return frame, {
        "id": "ONS-LSOA11-LSOA21-LAD22-EXACT-FIT-V3-LONDON",
        "title": (
            "LSOA (2011) to LSOA (2021) to LAD (2022) Exact Fit Lookup "
            "for England and Wales (V3), London subset"
        ),
        "publisher": "Office for National Statistics",
        "item_id": LOOKUP_ITEM_ID,
        "landing_page": "https://www.arcgis.com/home/item.html?id=" + LOOKUP_ITEM_ID,
        "query_url": LOOKUP_QUERY_URL,
        "query": where,
        "retrieved_at_utc": utc_now(),
        "license": "Open Government Licence v3.0",
        "license_url": "https://www.ons.gov.uk/methodology/geography/licences",
        "required_attribution": (
            "Source: Office for National Statistics licensed under the Open "
            "Government Licence v.3.0"
        ),
    }


def read_census_lsoa(source: CensusSource, codes: set[str]) -> pd.DataFrame:
    with zipfile.ZipFile(RAW_DIR / source.filename) as archive:
        with archive.open(source.member) as handle:
            frame = pd.read_csv(handle, dtype={"geography code": "string"})
    frame = frame[frame["geography code"].isin(codes)].copy()
    if len(frame) != len(codes):
        returned = set(frame["geography code"].dropna().astype(str))
        missing = sorted(codes - returned)
        raise RuntimeError(
            f"{source.dataset_id} covers {len(frame):,}/{len(codes):,} canonical "
            f"LSOAs; missing examples: {missing[:10]}"
        )
    if frame["geography code"].duplicated().any():
        raise RuntimeError(f"Duplicate LSOA rows in {source.dataset_id}")
    numeric = [column for column in frame.columns if column not in {"date", "geography", "geography code"}]
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors="raise")
    return frame


def safe_share(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    result = numerator / denominator.where(denominator.ne(0))
    return result.round(6)


def build_vulnerability_table(
    canonical_codes: list[str],
) -> tuple[pd.DataFrame, dict[str, int]]:
    print("  build   interpretable Census 2021 vulnerability indicators")
    by_id = {source.dataset_id: source for source in CENSUS_SOURCES}
    code_set = set(canonical_codes)
    age = read_census_lsoa(by_id["TS007A"], code_set)
    disability = read_census_lsoa(by_id["TS038"], code_set)
    cars = read_census_lsoa(by_id["TS045"], code_set)

    age_total = "Age: Total"
    age_prefix = "Age: Aged "
    age_category_columns = [column for column in age.columns if column.startswith(age_prefix)]
    children_columns = [
        "Age: Aged 4 years and under",
        "Age: Aged 5 to 9 years",
        "Age: Aged 10 to 14 years",
    ]
    older_65_columns = [
        "Age: Aged 65 to 69 years",
        "Age: Aged 70 to 74 years",
        "Age: Aged 75 to 79 years",
        "Age: Aged 80 to 84 years",
        "Age: Aged 85 years and over",
    ]
    older_75_columns = older_65_columns[2:]
    older_85_columns = older_65_columns[-1:]

    disabled_total = "Disability: Total: All usual residents"
    disabled = "Disability: Disabled under the Equality Act"
    disabled_lot = (
        "Disability: Disabled under the Equality Act: Day-to-day activities "
        "limited a lot"
    )
    disabled_little = (
        "Disability: Disabled under the Equality Act: Day-to-day activities "
        "limited a little"
    )
    not_disabled = "Disability: Not disabled under the Equality Act"
    not_disabled_condition = (
        "Disability: Not disabled under the Equality Act: Has long term physical "
        "or mental health condition but day-to-day activities are not limited"
    )
    not_disabled_none = (
        "Disability: Not disabled under the Equality Act: No long term physical "
        "or mental health conditions"
    )

    cars_total = "Number of cars or vans: Total: All households"
    no_cars = "Number of cars or vans: No cars or vans in household"
    car_categories = [
        no_cars,
        "Number of cars or vans: 1 car or van in household",
        "Number of cars or vans: 2 cars or vans in household",
        "Number of cars or vans: 3 or more cars or vans in household",
    ]

    for frame, required, dataset in (
        (
            age,
            {age_total, *children_columns, *older_65_columns},
            "TS007A",
        ),
        (
            disability,
            {
                disabled_total,
                disabled,
                disabled_lot,
                disabled_little,
                not_disabled,
                not_disabled_condition,
                not_disabled_none,
            },
            "TS038",
        ),
        (cars, {cars_total, *car_categories}, "TS045"),
    ):
        missing = required - set(frame.columns)
        if missing:
            raise RuntimeError(f"{dataset} lacks expected columns: {sorted(missing)}")

    output = age[["geography code", "geography", age_total]].rename(
        columns={
            "geography code": "LSOA21CD",
            "geography": "LSOA21NM",
            age_total: "population_total",
        }
    )
    output["children_0_14_count"] = age[children_columns].sum(axis=1).to_numpy()
    output["children_0_14_share"] = safe_share(
        output["children_0_14_count"], output["population_total"]
    )
    output["older_65_plus_count"] = age[older_65_columns].sum(axis=1).to_numpy()
    output["older_65_plus_share"] = safe_share(
        output["older_65_plus_count"], output["population_total"]
    )
    output["older_75_plus_count"] = age[older_75_columns].sum(axis=1).to_numpy()
    output["older_75_plus_share"] = safe_share(
        output["older_75_plus_count"], output["population_total"]
    )
    output["older_85_plus_count"] = age[older_85_columns].sum(axis=1).to_numpy()
    output["older_85_plus_share"] = safe_share(
        output["older_85_plus_count"], output["population_total"]
    )

    disability_narrow = disability[
        ["geography code", disabled_total, disabled, disabled_lot]
    ].rename(
        columns={
            "geography code": "LSOA21CD",
            disabled_total: "disability_population_total",
            disabled: "disabled_count",
            disabled_lot: "disabled_limited_a_lot_count",
        }
    )
    output = output.merge(disability_narrow, on="LSOA21CD", validate="one_to_one")
    output["disabled_share"] = safe_share(
        output["disabled_count"], output["disability_population_total"]
    )
    output["disabled_limited_a_lot_share"] = safe_share(
        output["disabled_limited_a_lot_count"],
        output["disability_population_total"],
    )

    cars_narrow = cars[["geography code", cars_total, no_cars]].rename(
        columns={
            "geography code": "LSOA21CD",
            cars_total: "households_total",
            no_cars: "no_car_households_count",
        }
    )
    output = output.merge(cars_narrow, on="LSOA21CD", validate="one_to_one")
    output["no_car_households_share"] = safe_share(
        output["no_car_households_count"], output["households_total"]
    )
    output["census_date"] = "2021-03-21"
    output = output.sort_values("LSOA21CD").reset_index(drop=True)

    if len(output) != len(canonical_codes) or output.isna().any().any():
        raise RuntimeError("Derived Census table is incomplete")
    if set(output["LSOA21CD"]) != set(canonical_codes):
        raise RuntimeError("Derived Census table identifiers do not match canonical set")

    qa = {
        "age_category_sum_mismatches": int(
            age[age_category_columns].sum(axis=1).ne(age[age_total]).sum()
        ),
        "disabled_subcategory_sum_mismatches": int(
            disability[disabled_lot]
            .add(disability[disabled_little])
            .ne(disability[disabled])
            .sum()
        ),
        "not_disabled_subcategory_sum_mismatches": int(
            disability[not_disabled_condition]
            .add(disability[not_disabled_none])
            .ne(disability[not_disabled])
            .sum()
        ),
        "disability_top_level_sum_mismatches": int(
            disability[disabled]
            .add(disability[not_disabled])
            .ne(disability[disabled_total])
            .sum()
        ),
        "car_category_sum_mismatches": int(
            cars[car_categories].sum(axis=1).ne(cars[cars_total]).sum()
        ),
    }
    atomic_write_csv(output, VULNERABILITY_PATH)
    return output, qa


def derived_manifest_entry(
    path: Path, *, title: str, rows: int, columns: list[str], lineage: list[str]
) -> dict[str, Any]:
    return {
        "title": title,
        "local_path": relative(path),
        "rows": rows,
        "columns": columns,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "lineage": lineage,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-download the three pinned Census ZIP files",
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    codes, ptal_names = canonical_lsoa_codes()
    print(f"Canonical geography: {len(codes):,} LSOA21 codes from {relative(PTAL_PATH)}")

    print("Census sources:")
    census_manifest = [
        download_census_source(source, force=args.force)
        for source in CENSUS_SOURCES
    ]

    print("ONS Geography sources:")
    boundaries, boundary_source = fetch_boundaries(codes)
    lookup, lookup_source = fetch_exact_fit_lookup(codes)
    vulnerability, census_qa = build_vulnerability_table(codes)

    name_comparison = ptal_names.merge(
        vulnerability[["LSOA21CD", "LSOA21NM"]],
        on="LSOA21CD",
        suffixes=("_ptal", "_census"),
        validate="one_to_one",
    )
    name_mismatches = int(
        name_comparison["LSOA21NM_ptal"].ne(name_comparison["LSOA21NM_census"]).sum()
    )
    change_counts = {
        str(key): int(value)
        for key, value in lookup["CHGIND"].value_counts(dropna=False).sort_index().items()
    }

    generated_at = utc_now()
    manifest = {
        "schema_version": 1,
        "generated_at_utc": generated_at,
        "canonical_geography": {
            "type": "Lower layer Super Output Area",
            "vintage": "2021",
            "scope": "Greater London including City of London",
            "crs": "EPSG:27700",
            "identifier_source": relative(PTAL_PATH),
            "expected_count": 4_994,
        },
        "sources": [*census_manifest, boundary_source, lookup_source],
        "derived": [
            derived_manifest_entry(
                BOUNDARY_PATH,
                title="Canonical London LSOA21 boundary layer",
                rows=len(boundaries),
                columns=[str(column) for column in boundaries.columns],
                lineage=[
                    "ONS LSOA 2021 BGC V5 FeatureServer",
                    "filtered to the canonical PTAL LSOA21 identifier set",
                    "written without coordinate transformation as EPSG:27700",
                ],
            ),
            derived_manifest_entry(
                LOOKUP_PATH,
                title="London LSOA11-to-LSOA21 exact-fit lookup",
                rows=len(lookup),
                columns=[str(column) for column in lookup.columns],
                lineage=[
                    "ONS exact-fit V3 lookup FeatureServer",
                    "filtered where LAD22CD begins E09",
                ],
            ),
            derived_manifest_entry(
                VULNERABILITY_PATH,
                title="Interpretable London Census 2021 vulnerability indicators",
                rows=len(vulnerability),
                columns=[str(column) for column in vulnerability.columns],
                lineage=[
                    "Nomis TS007A LSOA rows: age bands",
                    "Nomis TS038 LSOA rows: disability",
                    "Nomis TS045 LSOA rows: car availability",
                    "filtered and one-to-one joined on canonical LSOA21 codes",
                    "counts aggregated only within published categories; no composite score",
                ],
            ),
        ],
        "quality": {
            "boundary_rows": len(boundaries),
            "boundary_invalid_geometries": int((~boundaries.geometry.is_valid).sum()),
            "boundary_missing_geometries": int(boundaries.geometry.isna().sum()),
            "lookup_rows": len(lookup),
            "lookup_unique_lsoa11": int(lookup["LSOA11CD"].nunique()),
            "lookup_unique_lsoa21": int(lookup["LSOA21CD"].nunique()),
            "lookup_change_indicator_counts": change_counts,
            "census_rows": len(vulnerability),
            "census_missing_cells": int(vulnerability.isna().sum().sum()),
            "ptal_to_census_name_mismatches": name_mismatches,
            **census_qa,
        },
        "known_limitations": [
            (
                "Census 2021 applies statistical disclosure control; category totals "
                "can differ slightly between tables."
            ),
            (
                "Exact-fit U, S and M records support direct or aggregate comparison; "
                "X records are irregular and must not be converted without a separate "
                "allocation method."
            ),
            (
                "No composite vulnerability score is supplied. Any weights must be "
                "declared and approved in the human-in-the-loop workflow."
            ),
        ],
    }
    atomic_write_text(MANIFEST_PATH, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    print("Prepared outputs:")
    for path in (BOUNDARY_PATH, LOOKUP_PATH, VULNERABILITY_PATH, MANIFEST_PATH):
        print(f"  {relative(path)}")
    print("QA:")
    print(f"  boundary rows: {len(boundaries):,}; invalid: 0")
    print(
        f"  lookup rows: {len(lookup):,}; LSOA11: {lookup['LSOA11CD'].nunique():,}; "
        f"LSOA21: {lookup['LSOA21CD'].nunique():,}; changes: {change_counts}"
    )
    print(
        f"  Census rows: {len(vulnerability):,}; missing cells: "
        f"{vulnerability.isna().sum().sum():,}; name mismatches: {name_mismatches:,}"
    )
    print(f"  category-sum checks: {census_qa}")


if __name__ == "__main__":
    main()
