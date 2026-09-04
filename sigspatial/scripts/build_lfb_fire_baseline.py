#!/usr/bin/env python3
"""Build an explainable, time-sliceable London LSOA fire-planning baseline.

The annual table keeps complete calendar years so a scenario can select only
years that precede its event date.  The current planning layer uses the latest
three complete years.  Counts and denominators are retained alongside their
London-wide percentiles; no weighted composite or future probability is made.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LFB_ROOT = ROOT / "data" / "external" / "lfb"
ONS_ROOT = ROOT / "data" / "external" / "ons"
FIRES = LFB_ROOT / "derived" / "lfb_fires_2018_onwards.gpkg"
LFB_MANIFEST = LFB_ROOT / "manifest.json"
BOUNDARIES = ONS_ROOT / "derived" / "london_lsoa_2021_bgc_v5.gpkg"
VULNERABILITY = ONS_ROOT / "derived" / "london_census_2021_vulnerability.csv"
ANNUAL = LFB_ROOT / "derived" / "lfb_fire_lsoa_complete_year.csv"
CURRENT_CSV = LFB_ROOT / "derived" / "lfb_lsoa_fire_planning_baseline.csv"
CURRENT_GPKG = LFB_ROOT / "derived" / "lfb_lsoa_fire_planning_baseline.gpkg"
MANIFEST = LFB_ROOT / "planning-context-manifest.json"
HIGH_CONTEXT_PERCENTILE = 0.80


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


def file_entry(path: Path, *, role: str) -> dict[str, Any]:
    return {
        "path": relative(path),
        "role": role,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def atomic_write_text(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


def complete_year_bounds(manifest: dict[str, Any]) -> tuple[int, int]:
    coverage_start = date.fromisoformat(manifest["quality"]["fire_date_min"])
    coverage_end = date.fromisoformat(manifest["quality"]["fire_date_max"])
    first = coverage_start.year if (coverage_start.month, coverage_start.day) == (1, 1) else coverage_start.year + 1
    last = coverage_end.year if (coverage_end.month, coverage_end.day) == (12, 31) else coverage_end.year - 1
    if first > last:
        raise RuntimeError("The prepared LFB snapshot contains no complete calendar year")
    return first, last


def percentile(series: pd.Series) -> pd.Series:
    """London-relative empirical percentile; tied values receive their mean rank."""

    return series.rank(method="average", pct=True).round(6)


def aggregate_window(
    annual: pd.DataFrame,
    boundaries: gpd.GeoDataFrame,
    vulnerability: pd.DataFrame,
    *,
    start_year: int,
    end_year: int,
    high_context_percentile: float = HIGH_CONTEXT_PERCENTILE,
) -> gpd.GeoDataFrame:
    """Aggregate raw annual counts into transparent LSOA planning indicators."""

    years = end_year - start_year + 1
    if years <= 0:
        raise ValueError("end_year must be greater than or equal to start_year")
    window = annual.loc[annual["calendar_year"].between(start_year, end_year)]
    present_years = sorted(window["calendar_year"].unique().tolist())
    expected_years = list(range(start_year, end_year + 1))
    if present_years != expected_years:
        raise ValueError(
            f"Annual table does not contain the requested complete-year window: {expected_years}"
        )

    count_fields = [
        "total_fire_incidents",
        "primary_fire_incidents",
        "primary_dwelling_fire_incidents",
    ]
    counts = window.groupby("LSOA21CD", as_index=False)[count_fields].sum()
    context = boundaries[["LSOA21CD", "LSOA21NM", "geometry"]].merge(
        counts, on="LSOA21CD", how="left", validate="one_to_one"
    )
    for field in count_fields:
        context[field] = context[field].fillna(0).astype("int64")
    context = context.merge(
        vulnerability[
            [
                "LSOA21CD",
                "population_total",
                "older_65_plus_share",
                "disabled_share",
                "no_car_households_share",
                "census_date",
            ]
        ],
        on="LSOA21CD",
        how="left",
        validate="one_to_one",
    )
    context["baseline_start_year"] = start_year
    context["baseline_end_year"] = end_year
    context["baseline_complete_years"] = years
    context["lsoa_area_km2"] = context.geometry.area / 1_000_000
    context["all_fire_annual_mean"] = (
        context["total_fire_incidents"] / years
    ).round(3)
    context["all_fire_density_per_km2_year"] = (
        context["total_fire_incidents"] / years / context["lsoa_area_km2"]
    ).round(3)
    context["primary_dwelling_fire_annual_rate_per_1000"] = (
        context["primary_dwelling_fire_incidents"]
        / years
        / context["population_total"]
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
        context[output] = percentile(context[source])

    context["high_fire_rate_context_flag"] = (
        context["primary_dwelling_fire_rate_percentile"]
        >= high_context_percentile
    )
    for name in ("older_65_plus", "disabled", "no_car_households"):
        context[f"high_{name}_context_flag"] = (
            context[f"{name}_share_percentile"] >= high_context_percentile
        )
    context["high_fire_and_any_vulnerability_context_flag"] = (
        context["high_fire_rate_context_flag"]
        & context[
            [
                "high_older_65_plus_context_flag",
                "high_disabled_context_flag",
                "high_no_car_households_context_flag",
            ]
        ].any(axis=1)
    )
    return gpd.GeoDataFrame(context, geometry="geometry", crs=boundaries.crs)


def build_annual_table(
    fires: pd.DataFrame,
    boundaries: gpd.GeoDataFrame,
    *,
    first_year: int,
    last_year: int,
) -> pd.DataFrame:
    usable = fires.loc[
        fires["calendar_year"].between(first_year, last_year)
        & fires["lsoa21_code"].notna()
    ].copy()
    usable["is_primary"] = usable["fire_class"].eq("Primary Fire")
    usable["is_primary_dwelling"] = usable["is_primary"] & usable[
        "property_category"
    ].eq("Dwelling")
    grouped = usable.groupby(["calendar_year", "lsoa21_code"], as_index=False).agg(
        total_fire_incidents=("incident_number", "size"),
        primary_fire_incidents=("is_primary", "sum"),
        primary_dwelling_fire_incidents=("is_primary_dwelling", "sum"),
        median_first_pump_attendance_seconds=(
            "first_pump_attendance_seconds",
            "median",
        ),
    )
    index = pd.MultiIndex.from_product(
        [
            range(first_year, last_year + 1),
            boundaries["LSOA21CD"].astype(str),
        ],
        names=["calendar_year", "LSOA21CD"],
    ).to_frame(index=False)
    annual = index.merge(
        grouped,
        left_on=["calendar_year", "LSOA21CD"],
        right_on=["calendar_year", "lsoa21_code"],
        how="left",
        validate="one_to_one",
    ).drop(columns="lsoa21_code")
    annual = annual.merge(
        boundaries[["LSOA21CD", "LSOA21NM"]],
        on="LSOA21CD",
        how="left",
        validate="many_to_one",
    )
    count_fields = [
        "total_fire_incidents",
        "primary_fire_incidents",
        "primary_dwelling_fire_incidents",
    ]
    for field in count_fields:
        annual[field] = annual[field].fillna(0).astype("int64")
    columns = [
        "calendar_year",
        "LSOA21CD",
        "LSOA21NM",
        *count_fields,
        "median_first_pump_attendance_seconds",
    ]
    return annual[columns].sort_values(["calendar_year", "LSOA21CD"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline-end-year",
        type=int,
        help="Default: latest complete year in the pinned LFB snapshot",
    )
    parser.add_argument("--window-years", type=int, default=3)
    parser.add_argument(
        "--high-context-percentile",
        type=float,
        default=HIGH_CONTEXT_PERCENTILE,
    )
    args = parser.parse_args()
    if args.window_years < 1:
        parser.error("--window-years must be at least 1")
    if not 0 < args.high_context_percentile <= 1:
        parser.error("--high-context-percentile must be in (0, 1]")

    required = [FIRES, LFB_MANIFEST, BOUNDARIES, VULNERABILITY]
    missing = [relative(path) for path in required if not path.is_file()]
    if missing:
        parser.error("Missing prerequisite data: " + ", ".join(missing))

    LFB_ROOT.joinpath("derived").mkdir(parents=True, exist_ok=True)
    lfb_manifest = json.loads(LFB_MANIFEST.read_text(encoding="utf-8"))
    first_complete, last_complete = complete_year_bounds(lfb_manifest)
    baseline_end = args.baseline_end_year or last_complete
    if not first_complete <= baseline_end <= last_complete:
        parser.error(
            f"--baseline-end-year must be between {first_complete} and {last_complete}"
        )
    baseline_start = baseline_end - args.window_years + 1
    if baseline_start < first_complete:
        parser.error(
            f"{args.window_years} years are not available before {baseline_end}; "
            f"first complete year is {first_complete}"
        )

    print("Loading privacy-minimised LFB fire points...")
    fires = gpd.read_file(
        FIRES,
        ignore_geometry=True,
        columns=[
            "incident_number",
            "calendar_year",
            "fire_class",
            "property_category",
            "first_pump_attendance_seconds",
            "lsoa21_code",
        ],
    )
    boundaries = gpd.read_file(BOUNDARIES)
    vulnerability = pd.read_csv(VULNERABILITY, dtype={"LSOA21CD": "string"})
    if len(boundaries) != 4_994 or len(vulnerability) != 4_994:
        raise RuntimeError("Expected 4,994 canonical London LSOAs and Census rows")

    print(f"Building complete-year panel {first_complete}–{last_complete}...")
    annual = build_annual_table(
        fires,
        boundaries,
        first_year=first_complete,
        last_year=last_complete,
    )
    atomic_write_csv(annual, ANNUAL)

    print(f"Building current {baseline_start}–{baseline_end} planning baseline...")
    current = aggregate_window(
        annual,
        boundaries,
        vulnerability,
        start_year=baseline_start,
        end_year=baseline_end,
        high_context_percentile=args.high_context_percentile,
    )
    atomic_write_csv(pd.DataFrame(current.drop(columns="geometry")), CURRENT_CSV)
    temporary = CURRENT_GPKG.with_name(f".{CURRENT_GPKG.stem}.tmp.gpkg")
    temporary.unlink(missing_ok=True)
    current.to_file(temporary, layer="lsoa_fire_baseline", driver="GPKG")
    os.replace(temporary, CURRENT_GPKG)

    complete_source = fires["calendar_year"].between(first_complete, last_complete)
    matched_source = complete_source & fires["lsoa21_code"].notna()
    manifest = {
        "schema_version": 1,
        "generated_at_utc": utc_now(),
        "purpose": (
            "Descriptive, time-sliceable LSOA fire-planning context; not a future "
            "probability, causal risk score, live spread model or dispatch product."
        ),
        "parameters": {
            "complete_year_panel": [first_complete, last_complete],
            "current_baseline_window": [baseline_start, baseline_end],
            "current_baseline_years": args.window_years,
            "high_context_percentile": args.high_context_percentile,
            "percentile_method": "empirical rank; tied values receive mean rank",
        },
        "inputs": [
            file_entry(FIRES, role="privacy-minimised LFB fire points"),
            file_entry(LFB_MANIFEST, role="pinned LFB lineage"),
            file_entry(BOUNDARIES, role="canonical London LSOA21 geometry"),
            file_entry(VULNERABILITY, role="Census 2021 context indicators"),
        ],
        "outputs": [
            file_entry(ANNUAL, role="zero-filled LSOA complete-year count panel"),
            file_entry(CURRENT_CSV, role="current non-spatial planning baseline"),
            file_entry(CURRENT_GPKG, role="current spatial planning baseline"),
        ],
        "quality": {
            "annual_rows": len(annual),
            "expected_annual_rows": len(boundaries)
            * (last_complete - first_complete + 1),
            "current_lsoa_rows": len(current),
            "complete_year_fire_records": int(complete_source.sum()),
            "complete_year_fire_records_joined_to_lsoa": int(matched_source.sum()),
            "complete_year_fire_records_outside_lsoa": int(
                (complete_source & fires["lsoa21_code"].isna()).sum()
            ),
            "annual_panel_fire_count": int(annual["total_fire_incidents"].sum()),
            "current_window_fire_count": int(current["total_fire_incidents"].sum()),
            "current_window_primary_dwelling_fire_count": int(
                current["primary_dwelling_fire_incidents"].sum()
            ),
            "missing_population_denominators": int(
                current["population_total"].isna().sum()
            ),
            "invalid_geometries": int((~current.geometry.is_valid).sum()),
        },
        "limitations": [
            "LFB points are rounded to a 50 m British National Grid location.",
            "Incident attendance density is descriptive frequency, not fire probability.",
            "Primary-dwelling-fire rates use Census 2021 population as a stable screening denominator, so numerator and denominator years differ.",
            "The 80th-percentile flags are transparent review cues, not an operational classification; the threshold is configurable and no composite weights are applied.",
            "A historical scenario must select only complete years before its event date from the annual panel.",
        ],
    }
    if manifest["quality"]["annual_rows"] != manifest["quality"]["expected_annual_rows"]:
        raise RuntimeError("Annual panel is not a complete LSOA-by-year grid")
    if (
        manifest["quality"]["annual_panel_fire_count"]
        != manifest["quality"]["complete_year_fire_records_joined_to_lsoa"]
    ):
        raise RuntimeError("Annual panel counts do not conserve matched complete-year fires")
    atomic_write_text(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {relative(ANNUAL)} ({len(annual):,} rows)")
    print(f"Wrote {relative(CURRENT_GPKG)} ({len(current):,} LSOAs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
