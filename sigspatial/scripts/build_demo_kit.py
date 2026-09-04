#!/usr/bin/env python3
"""Assemble the GridGuard recording kit without creating or modifying video."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "submission" / "demo-kit"
OUTPUT = ROOT / "dist" / "gridguard-demo-kit.zip"
PREFIX = "gridguard-demo-kit"

COPIES = {
    ROOT / "workflow.png": KIT / "assets" / "system-workflow.png",
    ROOT / "app" / "static" / "favicon.svg": KIT / "assets" / "gridguard-mark.svg",
    ROOT / "outputs" / "resilience-demo" / "workflow-result.json": KIT / "evidence" / "workflow-result.json",
    ROOT / "outputs" / "resilience-demo" / "response-plan.json": KIT / "evidence" / "response-plan.json",
    ROOT / "outputs" / "resilience-demo" / "action-guide.md": KIT / "evidence" / "action-guide.md",
    ROOT / "outputs" / "resilience-demo" / "dashboard.html": KIT / "evidence" / "dashboard.html",
    ROOT / "outputs" / "resilience-demo" / "run-manifest.json": KIT / "evidence" / "run-manifest.json",
    ROOT / "outputs" / "resilience-demo" / "vulnerability-grid.geojson": KIT / "evidence" / "vulnerability-grid.geojson",
    ROOT / "outputs" / "resilience-demo" / "response-routes.geojson": KIT / "evidence" / "response-routes.geojson",
    ROOT / "docs" / "operator-guide.zh-CN.md": KIT / "operator-guide.zh-CN.md",
    ROOT / "docs" / "full-frontend-demo.zh-CN.md": KIT / "full-frontend-demo.zh-CN.md",
    ROOT / "docs" / "workflow-gap-audit.zh-CN.md": KIT / "workflow-gap-audit.zh-CN.md",
}

REQUIRED_AUTHORED = [
    KIT / "README.zh-CN.md",
    KIT / "shot-list.md",
    KIT / "narration.en.md",
    KIT / "narration.zh-CN.md",
    KIT / "prompts.json",
    KIT / "facts.json",
    KIT / "recording-checklist.md",
    KIT / "credits-and-attribution.md",
    KIT / "submission-copy.md",
    KIT / "final-qa.md",
    KIT / "editing-guide.zh-CN.md",
]

SECRET_PATTERN = re.compile(rb"(?:sk-(?:ws|sp)-|nvapi-)[A-Za-z0-9._-]{32,}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_if_changed(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise RuntimeError(f"Missing demo-kit source: {source.relative_to(ROOT)}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.is_file() or sha256(source) != sha256(destination):
        shutil.copyfile(source, destination)


def validate_materials(paths: list[Path]) -> None:
    forbidden_video = [path for path in paths if path.suffix.lower() in {".mp4", ".mov"}]
    if forbidden_video:
        raise RuntimeError("Demo kit must not contain final video files")
    leaked = [str(path.relative_to(ROOT)) for path in paths if SECRET_PATTERN.search(path.read_bytes())]
    if leaked:
        raise RuntimeError("Provider-like credentials found in: " + ", ".join(leaked))
    for path in (KIT / "facts.json", KIT / "prompts.json"):
        json.loads(path.read_text(encoding="utf-8"))


def archive_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def write_manifest(paths: list[Path]) -> Path:
    manifest_path = KIT / "manifest.json"
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "package": PREFIX,
        "purpose": "Recording plan, narration draft and complete-case evidence for the GridGuard OASIS 2026 agent demo.",
        "target_duration_seconds": 165,
        "maximum_duration_seconds": 180,
        "frame": {"width": 1920, "height": 1080, "fps": 30},
        "final_video_included": False,
        "final_video_generated_by_this_build": False,
        "files": [
            {
                "path": str(path.relative_to(KIT)),
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
            for path in paths
        ],
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest_path


def build() -> tuple[int, str]:
    for path in REQUIRED_AUTHORED:
        if not path.is_file():
            raise RuntimeError(f"Missing authored demo material: {path.relative_to(ROOT)}")
    for source, destination in COPIES.items():
        copy_if_changed(source, destination)

    paths = sorted(
        set(REQUIRED_AUTHORED) | set(COPIES.values()),
        key=lambda path: str(path.relative_to(KIT)),
    )
    validate_materials(paths)
    manifest_path = write_manifest(paths)
    packaged = sorted([*paths, manifest_path], key=lambda path: str(path.relative_to(KIT)))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_name(f".{OUTPUT.name}.tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in packaged:
            archive.writestr(
                archive_info(f"{PREFIX}/{path.relative_to(KIT)}"),
                path.read_bytes(),
            )
    os.replace(temporary, OUTPUT)
    digest = sha256(OUTPUT)
    sidecar = OUTPUT.with_suffix(OUTPUT.suffix + ".sha256")
    sidecar.write_text(f"{digest}  {OUTPUT.name}\n", encoding="utf-8")
    return len(packaged), digest


def main() -> int:
    count, digest = build()
    print(
        f"Built {OUTPUT.relative_to(ROOT)}: {count} files, "
        f"{OUTPUT.stat().st_size:,} bytes, sha256 {digest}"
    )
    print("No MP4 was created, modified, or packaged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
