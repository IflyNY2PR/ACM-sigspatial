"""Verify bundled data without claiming that omitted source downloads were checked."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def verify_manifests(root: Path, manifests: list[Path]) -> dict[str, Any]:
    root = root.resolve()
    checked: dict[str, dict[str, Any]] = {}
    omitted: dict[str, dict[str, Any]] = {}
    expectations: dict[str, tuple[str, int | None]] = {}
    errors: list[str] = []
    reviewer_manifest = root / "data" / "reviewer-demo" / "manifest.json"

    for manifest_path in manifests:
        manifest_name = str(manifest_path.resolve().relative_to(root))
        try:
            document = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                raise ValueError("Expected a JSON object")
        except (OSError, ValueError) as exc:
            errors.append(f"Unreadable manifest {manifest_name}: {exc}")
            continue
        is_reviewer_manifest = manifest_path.resolve() == reviewer_manifest
        entries: list[tuple[str, dict[str, Any]]] = []
        for section in ("sources", "derived", "inputs", "outputs"):
            value = document.get(section, [])
            if isinstance(value, dict):
                value = [value]
            if not isinstance(value, list):
                errors.append(f"Invalid {section} entries in {manifest_name}")
                continue
            entries.extend((section, item) for item in value if isinstance(item, dict))
        if is_reviewer_manifest:
            if not document.get("inputs"):
                errors.append(f"No required release inputs in {manifest_name}")
            entries.append(("scenario", {
                "path": document.get("scenario_assumptions"),
                "sha256": document.get("scenario_config_sha256"),
            }))
        for section, entry in entries:
            path_value = entry.get("local_path") or entry.get("path")
            expected = entry.get("sha256")
            if not path_value or not expected:
                if section != "sources":
                    errors.append(f"Missing path or SHA-256 for {section} in {manifest_name}")
                continue
            base = manifest_path.parent if is_reviewer_manifest and section != "scenario" else root
            path = (base / str(path_value)).resolve()
            try:
                name = str(path.relative_to(root))
                expected_bytes = int(entry["bytes"]) if entry.get("bytes") is not None else None
            except (ValueError, TypeError):
                errors.append(f"Invalid path or byte count in {manifest_name}: {path_value}")
                continue
            expectation = (str(expected), expected_bytes)
            previous = expectations.get(name)
            if previous is not None and (
                previous[0] != expectation[0]
                or (previous[1] is not None and expected_bytes is not None and previous[1] != expected_bytes)
            ):
                errors.append(f"Conflicting manifest expectations for {name}")
            expectations[name] = expectation
            if not path.is_file() and section == "sources":
                omitted[name] = {
                    "path": name,
                    "status": "not_bundled",
                    "checksum_matches": None,
                    "expected_sha256": expected,
                }
                continue
            if name in checked:
                # A later manifest can add a size constraint to a repeated file.
                if expected_bytes is not None:
                    checked[name]["size_matches"] = checked[name]["bytes"] == expected_bytes
                continue
            exists = path.is_file()
            actual_bytes = None
            actual = None
            if exists:
                try:
                    actual_bytes = path.stat().st_size
                    digest = hashlib.sha256()
                    with path.open("rb") as handle:
                        for block in iter(lambda: handle.read(1024 * 1024), b""):
                            digest.update(block)
                    actual = digest.hexdigest()
                except OSError as exc:
                    errors.append(f"Cannot read {name}: {exc}")
            checked[name] = {
                "path": name,
                "exists": exists,
                "bytes": actual_bytes,
                "sha256": actual,
                "checksum_matches": actual == expected,
                "size_matches": exists and (expected_bytes is None or actual_bytes == expected_bytes),
            }
    failures = [name for name, item in checked.items()
                if not item["checksum_matches"] or not item["size_matches"]]
    return {
        "status": "passed" if not errors and not failures else "failed",
        "verification_scope": "Bundled derived data and required reviewer inputs; original source downloads are checked only when present.",
        "manifest_count": len(manifests),
        "manifests": [str(path.resolve().relative_to(root)) for path in manifests],
        "checked_file_count": sum(item["sha256"] is not None for item in checked.values()),
        "verified_file_count": sum(item["checksum_matches"] and item["size_matches"] for item in checked.values()),
        "omitted_sources_count": len(omitted),
        "omitted_sources": list(omitted.values()),
        "failure_count": len(failures) + len(errors),
        "failed_files": failures,
        "manifest_errors": errors,
        "verified_at_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
