#!/usr/bin/env python3
"""Build a small, deterministic GridGuard source-and-evidence release archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "dist" / "gridguard-oasis-2026-source.zip"
PACKAGE_PREFIX = "gridguard-oasis-2026"

DIRECT_FILES = [
    ".gitignore",
    ".env.example",
    "Makefile",
    "README.md",
    "THIRD_PARTY_DATA.md",
    "requirements.txt",
    "workflow.png",
    "submission/paper.md",
    "submission/checklist.md",
    "data/external/lfb/README.md",
    "data/external/lfb/manifest.json",
    "data/external/lfb/planning-context-manifest.json",
    "data/external/ons/README.md",
    "data/external/ons/manifest.json",
    "data/external/tfl/README.md",
    "data/external/tfl/manifest.json",
    "data/external/osm/README.md",
    "data/external/tfl/derived/london_lsoa_ptal_2023.csv",
    "data/external/ons/derived/lsoa11_lsoa21_london_exact_fit_v3.csv",
    "data/external/ons/derived/london_census_2021_vulnerability.csv",
    "data/external/lfb/derived/lfb_fire_lsoa_complete_year.csv",
    "data/external/lfb/derived/lfb_lsoa_fire_planning_baseline.csv",
    "outputs/lfb-136884-17082024/agent-plan.json",
    "outputs/lfb-136884-17082024/analysis.gpkg",
    "outputs/lfb-136884-17082024/dashboard.html",
    "outputs/lfb-136884-17082024/report.md",
    "outputs/lfb-136884-17082024/run-manifest.json",
    "outputs/lfb-136884-17082024/summary.json",
    "outputs/agent-sessions/qwenfull20260904/agent-plan.json",
    "outputs/agent-sessions/qwenfull20260904/agent-run.json",
    "outputs/agent-sessions/qwenfull20260904/analysis.gpkg",
    "outputs/agent-sessions/qwenfull20260904/dashboard.html",
    "outputs/agent-sessions/qwenfull20260904/report.md",
    "outputs/agent-sessions/qwenfull20260904/run-manifest.json",
    "outputs/agent-sessions/qwenfull20260904/summary.json",
    "outputs/agent-sessions/qwenfull20260904/workflow-smoke.json",
    "outputs/resilience-demo/action-guide.md",
    "outputs/resilience-demo/analysis.gpkg",
    "outputs/resilience-demo/dashboard.html",
    "outputs/resilience-demo/response-plan.json",
    "outputs/resilience-demo/response-routes.geojson",
    "outputs/resilience-demo/run-manifest.json",
    "outputs/resilience-demo/vulnerability-grid.geojson",
    "outputs/resilience-demo/workflow-result.json",
]

GLOBS = [
    "app/*.py",
    "app/static/*",
    "docs/*.md",
    "schemas/*.json",
    "scripts/*.py",
    "scripts/*.m",
    "tests/*.py",
    "data/scenarios/*.geojson",
    "data/scenarios/*.json",
]

OPTIONAL_FILES = [
    "data/external/osm/manifest.json",
    "data/external/osm/raw/gridguard_demo_context_overpass.json",
    "data/external/osm/derived/gridguard_demo_osm_context.gpkg",
]


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def selected_files() -> list[Path]:
    paths = {ROOT / value for value in DIRECT_FILES}
    for pattern in GLOBS:
        paths.update(path for path in ROOT.glob(pattern) if path.is_file())
    paths.update(ROOT / value for value in OPTIONAL_FILES if (ROOT / value).is_file())
    paths.update(
        path
        for pattern in ("LICENSE", "LICENSE.*", "COPYING", "COPYING.*")
        for path in ROOT.glob(pattern)
        if path.is_file()
    )
    missing = [str(path.relative_to(ROOT)) for path in paths if not path.is_file()]
    if missing:
        raise RuntimeError(f"Required release files are missing: {', '.join(sorted(missing))}")
    return sorted(paths, key=lambda path: str(path.relative_to(ROOT)))


def validate_no_embedded_secrets(paths: list[Path]) -> None:
    pattern = re.compile(rb"(?:sk-(?:ws|sp)-|nvapi-)[A-Za-z0-9._-]{32,}")
    affected = [str(path.relative_to(ROOT)) for path in paths if pattern.search(path.read_bytes())]
    if affected:
        raise RuntimeError(
            "Release refused because provider-like credentials were found in: "
            + ", ".join(affected)
        )


def archive_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def release_manifest(paths: list[Path]) -> dict[str, Any]:
    files = []
    for path in paths:
        files.append(
            {
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    osm_included = any(
        item["path"] == "data/external/osm/manifest.json" for item in files
    )
    code_licence_present = any(
        Path(item["path"]).name.startswith(("LICENSE", "COPYING"))
        for item in files
    )
    return {
        "schema_version": 1,
        "package": PACKAGE_PREFIX,
        "purpose": (
            "Interactive Qwen-backed agent source, tests, contracts, compact "
            "derived tables and a reviewable complete Somerset House resilience run."
        ),
        "determinism": (
            "Members are lexicographically ordered with fixed ZIP timestamps and "
            "permissions; identical inputs produce identical archive bytes."
        ),
        "osm_context_included": osm_included,
        "code_licence_present": code_licence_present,
        "files": files,
        "omitted_by_design": [
            "raw LFB and Census workbooks/archives",
            "full privacy-minimised LFB point GeoPackage",
            "canonical London-wide ONS boundary GeoPackage",
            "legacy provenance-unknown London shapefiles and CSVs",
            "Python caches and temporary files",
            "video files and recording intermediates",
        ],
        "reproduction_note": (
            "The included default dashboard/report/GeoPackage are immediately "
            "reviewable. A clean full recomputation first runs the documented data "
            "fetchers to recreate omitted large artifacts."
        ),
    }


def build(output: Path) -> tuple[dict[str, Any], str]:
    paths = selected_files()
    validate_no_embedded_secrets(paths)
    manifest = release_manifest(paths)
    manifest_bytes = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.tmp")
    with zipfile.ZipFile(
        temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for path in paths:
            relative = str(path.relative_to(ROOT))
            archive.writestr(
                archive_info(f"{PACKAGE_PREFIX}/{relative}"), path.read_bytes()
            )
        archive.writestr(
            archive_info(f"{PACKAGE_PREFIX}/release-manifest.json"), manifest_bytes
        )
    os.replace(temporary, output)
    outside_manifest = output.parent / "release-manifest.json"
    outside_temporary = outside_manifest.with_name(
        f".{outside_manifest.name}.tmp"
    )
    outside_temporary.write_bytes(manifest_bytes)
    os.replace(outside_temporary, outside_manifest)
    digest = sha256_file(output)
    sidecar = output.with_suffix(output.suffix + ".sha256")
    sidecar_temporary = sidecar.with_name(f".{sidecar.name}.tmp")
    sidecar_temporary.write_text(f"{digest}  {output.name}\n", encoding="utf-8")
    os.replace(sidecar_temporary, sidecar)
    return manifest, digest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    manifest, digest = build(args.output)
    total_bytes = sum(item["bytes"] for item in manifest["files"])
    print(
        f"Built {args.output}: {len(manifest['files'])} files, "
        f"{args.output.stat().st_size:,} compressed bytes "
        f"({total_bytes:,} source bytes), sha256 {digest}"
    )
    if not manifest["osm_context_included"]:
        print(
            "WARNING: OSM context snapshot is not included; run "
            "scripts/fetch_osm_context.py after network approval, rerun the scenario, "
            "then rebuild this archive."
        )
    if not manifest["code_licence_present"]:
        print(
            "WARNING: no project code licence is present; the rights holder must "
            "choose one before describing the repository as open source."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
