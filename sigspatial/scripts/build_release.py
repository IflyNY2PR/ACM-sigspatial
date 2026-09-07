#!/usr/bin/env python3
"""Build a deterministic, self-contained GridGuard reviewer archive."""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "tmp", "dist", "output", "raw"}
REFERENCE_RUNS = {"resilience-demo", "lfb-136884-17082024"}
TEXT_SUFFIXES = {".py", ".m", ".js", ".json", ".geojson", ".html", ".css", ".md", ".txt", ".csv", ".xml", ".svg", ".tex", ".bib", ".yml", ".yaml", ".sh"}


def selected_files(root: Path = ROOT) -> list[Path]:
    selected = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if path.name == ".DS_Store" or path.suffix in {".pyc", ".pyo", ".aux", ".log", ".fls", ".fdb_latexmk", ".bbl", ".blg"}:
            continue
        if path.name.startswith(".env") and path.name != ".env.example":
            continue
        if relative.parts[0] == "outputs" and (len(relative.parts) < 3 or relative.parts[1] not in REFERENCE_RUNS):
            continue
        if relative.parts[0] not in {"app", "data", "docs", "schemas", "scripts", "submission", "tests" , "outputs"} and len(relative.parts) != 1:
            continue
        selected.append(path)
    return sorted(selected, key=lambda path: path.relative_to(root).as_posix())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def archive_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def build(output: Path) -> dict:
    from check_reviewer_release import check_text_and_secrets
    paths = selected_files()
    errors = check_text_and_secrets(paths, ROOT)
    if errors:
        raise RuntimeError("Release refused: " + "; ".join(errors))
    manifest = {
        "schema_version": 2,
        "team": "flags",
        "package": "gridguard-reviewer",
        "reproduction": "The four-stage reference case runs from bundled snapshots without network access or an API key. Live agent conversation requires an operator-supplied compatible API key.",
        "licensing": "MIT covers software only. See THIRD_PARTY_DATA.md and data/reviewer-demo/README.md for separate data terms and unresolved local-input permissions.",
        "files": [{"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": sha256_file(p)} for p in paths],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in paths:
            archive.writestr(archive_info("gridguard-reviewer/" + path.relative_to(ROOT).as_posix()), path.read_bytes())
        archive.writestr(archive_info("gridguard-reviewer/release-manifest.json"), json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    output.with_suffix(".sha256").write_text(sha256_file(output) + "  " + output.name + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "gridguard-reviewer.zip")
    args = parser.parse_args()
    manifest = build(args.output)
    print(f"Built {args.output.name}: {len(manifest['files'])} files, {args.output.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
