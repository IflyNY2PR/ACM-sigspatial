#!/usr/bin/env python3
"""Deterministic, auditable HITL controller for the GridGuard MVP.

This controller is intentionally small: it plans named local tools, verifies
their data lineage, and enforces explicit human approval when an incident area
is an analytical proxy.  Approval covers exposure screening only and never
authorises dispatch, evacuation, routing, or a claim about fire extent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from validate_scenario import (
    DEFAULT_INCIDENT,
    DEFAULT_SITES,
    load_json,
    validate_incident,
    validate_sites,
)


ROOT = Path(__file__).resolve().parents[1]
LFB_MANIFEST = ROOT / "data" / "external" / "lfb" / "manifest.json"
LFB_PLANNING_MANIFEST = (
    ROOT / "data" / "external" / "lfb" / "planning-context-manifest.json"
)
ONS_MANIFEST = ROOT / "data" / "external" / "ons" / "manifest.json"
TFL_MANIFEST = ROOT / "data" / "external" / "tfl" / "manifest.json"
OSM_MANIFEST = ROOT / "data" / "external" / "osm" / "manifest.json"
RUNNER = ROOT / "scripts" / "run_scenario.py"


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


def atomic_write_json(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def manifest_entries(document: dict[str, Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for key in ("sources", "derived", "inputs", "outputs"):
        value = document.get(key, [])
        if isinstance(value, dict):
            entries.append(value)
        elif isinstance(value, list):
            entries.extend(item for item in value if isinstance(item, dict))
    return entries


def verify_lineage(manifests: list[Path]) -> dict[str, Any]:
    checked: dict[str, dict[str, Any]] = {}
    manifest_errors: list[str] = []
    for manifest_path in manifests:
        if not manifest_path.is_file():
            manifest_errors.append(f"Missing manifest: {relative(manifest_path)}")
            continue
        try:
            document = load_json(manifest_path)
        except (OSError, json.JSONDecodeError) as exc:
            manifest_errors.append(f"Unreadable manifest {relative(manifest_path)}: {exc}")
            continue
        for entry in manifest_entries(document):
            path_value = entry.get("local_path") or entry.get("path")
            expected_hash = entry.get("sha256")
            if not path_value or not expected_hash:
                continue
            path = ROOT / str(path_value)
            key = str(path.resolve())
            if key in checked:
                continue
            result: dict[str, Any] = {
                "path": relative(path),
                "exists": path.is_file(),
                "checksum_matches": False,
            }
            if path.is_file():
                actual_bytes = path.stat().st_size
                actual_hash = sha256_file(path)
                result.update(
                    {
                        "bytes": actual_bytes,
                        "expected_bytes": entry.get("bytes"),
                        "sha256": actual_hash,
                        "checksum_matches": actual_hash == expected_hash,
                        "size_matches": (
                            entry.get("bytes") is None
                            or actual_bytes == int(entry["bytes"])
                        ),
                    }
                )
            checked[key] = result
    failures = [
        item["path"]
        for item in checked.values()
        if not item["exists"]
        or not item["checksum_matches"]
        or not item.get("size_matches", True)
    ]
    return {
        "status": "passed" if not manifest_errors and not failures else "failed",
        "manifests": [relative(path) for path in manifests],
        "checked_file_count": len(checked),
        "manifest_errors": manifest_errors,
        "failed_files": failures,
    }


def input_fingerprint(incident_path: Path, sites_path: Path) -> str:
    digest = hashlib.sha256()
    paths = [
        incident_path,
        sites_path,
        LFB_MANIFEST,
        LFB_PLANNING_MANIFEST,
        ONS_MANIFEST,
        TFL_MANIFEST,
        RUNNER,
        Path(__file__).resolve(),
    ]
    if OSM_MANIFEST.is_file():
        paths.append(OSM_MANIFEST)
    for path in paths:
        digest.update(relative(path).encode("utf-8"))
        if path.is_file():
            digest.update(sha256_file(path).encode("ascii"))
    return digest.hexdigest()


def build_plan(
    incident_path: Path,
    sites_path: Path,
    output_dir: Path | None,
) -> tuple[dict[str, Any], Path]:
    incident = load_json(incident_path)
    sites = load_json(sites_path)
    incident_errors, incident_warnings = validate_incident(incident)
    incident_id = incident.get("properties", {}).get("incident_id")
    site_errors, site_warnings, actionable = validate_sites(
        sites,
        incident_id=incident_id if isinstance(incident_id, str) else None,
    )
    if not isinstance(incident_id, str):
        incident_id = "invalid-incident"
    resolved_output = output_dir or ROOT / "outputs" / incident_id

    lineage_manifests = [
        ONS_MANIFEST,
        TFL_MANIFEST,
        LFB_MANIFEST,
        LFB_PLANNING_MANIFEST,
    ]
    if OSM_MANIFEST.is_file():
        lineage_manifests.append(OSM_MANIFEST)
    lineage = verify_lineage(lineage_manifests)
    errors = [*incident_errors, *site_errors]
    if lineage["status"] != "passed":
        errors.append("One or more data lineage checks failed")
    properties = incident.get("properties", {})
    basis = properties.get("geometry_basis", {})
    proxy_approval_required = basis.get("kind") == "analytical_proxy"
    lfb_cutoff = None
    if LFB_MANIFEST.is_file():
        lfb_cutoff = load_json(LFB_MANIFEST).get("quality", {}).get("fire_date_max")

    if errors:
        status = "blocked_by_validation"
    elif proxy_approval_required:
        status = "awaiting_human_approval"
    else:
        status = "ready_for_screening"
    plan = {
        "schema_version": 1,
        "controller": {
            "name": "GridGuard deterministic HITL controller",
            "version": "0.1.0",
            "source_path": relative(Path(__file__)),
            "source_sha256": sha256_file(Path(__file__)),
            "claim_boundary": (
                "Local validation and orchestration scaffold; not an autonomous "
                "emergency decision-maker."
            ),
        },
        "plan_id": f"gg-{input_fingerprint(incident_path, sites_path)[:16]}",
        "created_at_utc": utc_now(),
        "status": status,
        "objective": (
            "Generate a reproducible historical fire exposure-screening brief for "
            "human review while enforcing geometry and routing safety gates."
        ),
        "inputs": {
            "incident": relative(incident_path),
            "response_sites": relative(sites_path),
            "output_directory": relative(resolved_output),
            "incident_id": incident_id,
            "hazard_type": properties.get("hazard_type"),
            "valid_from": properties.get("valid_from"),
            "geometry_basis": basis,
        },
        "observations": {
            "contract_errors": errors,
            "warnings": [*incident_warnings, *site_warnings],
            "data_lineage": lineage,
            "lfb_snapshot_cutoff": lfb_cutoff,
        },
        "gates": {
            "geometry_scope": {
                "status": (
                    "awaiting_human_approval"
                    if proxy_approval_required
                    else "not_required"
                ),
                "approval_required": proxy_approval_required,
                "approval_scope": "exposure_screening_with_declared_proxy_only",
                "reason": (
                    "The polygon is a buffer around a rounded incident point, not an "
                    "observed fire perimeter."
                    if proxy_approval_required
                    else None
                ),
                "not_authorised_by_approval": [
                    "claiming an observed or predicted fire extent",
                    "evacuation or dispatch instructions",
                    "route generation",
                ],
            },
            "routing": {
                "status": "blocked" if actionable == 0 else "manual_review_required",
                "actionable_site_count": actionable,
                "reason": (
                    "No verified open destination with declared capacity is available."
                    if actionable == 0
                    else "Minimum site fields exist, but no operational route is generated by this controller."
                ),
            },
        },
        "tool_plan": [
            {
                "step": 1,
                "tool": "scenario_contract_validator",
                "status": "complete" if not incident_errors and not site_errors else "failed",
                "output": "geometry, time, source, analysis and site contract checks",
            },
            {
                "step": 2,
                "tool": "manifest_lineage_verifier",
                "status": "complete" if lineage["status"] == "passed" else "failed",
                "output": "local byte-size and SHA-256 verification",
            },
            {
                "step": 3,
                "tool": "human_geometry_scope_gate",
                "status": "pending" if proxy_approval_required else "not_required",
                "output": "narrow approval record for proxy-based exposure screening",
            },
            {
                "step": 4,
                "tool": "time_safe_fire_context_selector",
                "status": "blocked_by_step_3" if proxy_approval_required else "ready",
                "output": "complete calendar years strictly before event year",
            },
            {
                "step": 5,
                "tool": "spatial_exposure_engine",
                "status": "blocked_by_step_3" if proxy_approval_required else "ready",
                "output": "GeoPackage, JSON summary and Markdown brief",
            },
            {
                "step": 6,
                "tool": "portable_dashboard_renderer",
                "status": "blocked_by_step_3" if proxy_approval_required else "ready",
                "output": "offline interactive SVG evidence dashboard",
            },
            {
                "step": 7,
                "tool": "routing_gate",
                "status": "blocked" if actionable == 0 else "manual_review_required",
                "output": "no operational route generated",
            },
        ],
    }
    return plan, resolved_output


def command_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--incident", type=Path, default=DEFAULT_INCIDENT)
    common.add_argument("--sites", type=Path, default=DEFAULT_SITES)
    common.add_argument("--output-dir", type=Path)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", parents=[common], help="Write an auditable tool plan")
    execute = commands.add_parser(
        "execute", parents=[common], help="Execute a validated and approved plan"
    )
    execute.add_argument("--approve-analytical-proxy", action="store_true")
    execute.add_argument("--approved-by")
    execute.add_argument("--approval-note", default="")
    return parser


def main() -> int:
    args = command_parser().parse_args()
    plan, output_dir = build_plan(args.incident, args.sites, args.output_dir)
    plan_path = output_dir / "agent-plan.json"
    atomic_write_json(plan_path, plan)
    print(f"Plan status: {plan['status']}")
    print(f"  {relative(plan_path)}")
    if args.command == "plan":
        return 1 if plan["status"] == "blocked_by_validation" else 0
    if plan["status"] == "blocked_by_validation":
        for error in plan["observations"]["contract_errors"]:
            print(f"ERROR: {error}")
        return 1

    gate = plan["gates"]["geometry_scope"]
    if gate["approval_required"] and not args.approve_analytical_proxy:
        print(
            "APPROVAL REQUIRED: rerun execute with --approve-analytical-proxy "
            "and --approved-by <reviewer>."
        )
        return 2
    if gate["approval_required"] and not args.approved_by:
        print("APPROVAL REQUIRED: --approved-by must identify the human reviewer.")
        return 2

    approval = {
        "decision": "approved" if gate["approval_required"] else "not_required",
        "approved_by": args.approved_by if gate["approval_required"] else None,
        "approved_at_utc": utc_now() if gate["approval_required"] else None,
        "scope": gate["approval_scope"],
        "note": args.approval_note,
        "does_not_authorise": gate["not_authorised_by_approval"],
    }
    command = [
        sys.executable,
        str(RUNNER),
        "--incident",
        str(args.incident),
        "--sites",
        str(args.sites),
        "--output-dir",
        str(output_dir),
    ]
    completed = subprocess.run(command, cwd=ROOT, check=False)
    if completed.returncode != 0:
        print(f"Exposure engine failed with exit code {completed.returncode}")
        return completed.returncode

    summary_path = output_dir / "summary.json"
    summary = load_json(summary_path)
    artifacts = []
    for name in (
        "analysis.gpkg",
        "summary.json",
        "report.md",
        "dashboard.html",
        "run-manifest.json",
    ):
        path = output_dir / name
        artifacts.append(
            {
                "path": relative(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    run_record = {
        "schema_version": 1,
        "controller": plan["controller"],
        "plan_id": plan["plan_id"],
        "plan_sha256": sha256_file(plan_path),
        "completed_at_utc": utc_now(),
        "status": "complete",
        "human_approval": approval,
        "enforced_boundaries": {
            "geometry_remains_labelled": summary["incident"]["geometry_basis"]["kind"],
            "routing_status": summary["response_sites"]["routing_status"],
            "route_generation_attempted": False,
            "historical_frequency_claim": "descriptive_not_predictive",
        },
        "artifacts": artifacts,
    }
    run_path = output_dir / "agent-run.json"
    atomic_write_json(run_path, run_record)
    print(f"Agent run complete: {relative(run_path)}")
    print(f"  routing: {summary['response_sites']['routing_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
