#!/usr/bin/env python3
"""Exercise the complete GridGuard HTTP and model tool workflow."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
import uuid
from typing import Any


def request(base_url: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    call = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=payload,
        method="GET" if body is None else "POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(call, timeout=120) as response:
            document = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{path} returned HTTP {exc.code}: {detail[:500]}") from None
    if not isinstance(document, dict):
        raise RuntimeError(f"{path} did not return a JSON object")
    return document


def assert_tools(response: dict[str, Any], expected: set[str]) -> None:
    completed = {
        item.get("tool")
        for item in response.get("tool_trace", [])
        if item.get("status") == "complete"
    }
    missing = expected - completed
    if missing:
        raise RuntimeError(f"Agent did not complete the expected tools: {sorted(missing)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--session-id", default=f"smoke{uuid.uuid4().hex[:12]}")
    parser.add_argument("--reviewer", default="Demo Reviewer")
    args = parser.parse_args()
    common = {"session_id": args.session_id}

    health = request(args.base_url, "/api/health")
    if not health.get("api_key_configured"):
        raise RuntimeError("The server reports that the selected provider API key is not configured")

    context = request(args.base_url, "/api/workflow/context", common)["context"]
    assessment = request(args.base_url, "/api/workflow/assess", common)["assessment"]
    briefing = request(
        args.base_url,
        "/api/chat",
        {
            **common,
            "message": (
                "Call get_spatial_context and get_multihazard_assessment. "
                "Give a concise non-specialist briefing."
            ),
        },
    )
    assert_tools(briefing, {"get_spatial_context", "get_multihazard_assessment"})

    request(
        args.base_url,
        "/api/approve",
        {
            **common,
            "reviewer": args.reviewer,
            "note": "Complete HTTP and Agent smoke test",
            "acknowledged": True,
            "objective": "protect_people",
            "priority_asset": "A-SOMERSET",
            "risk_tolerance": "balanced",
        },
    )
    run = request(args.base_url, "/api/workflow/run", common)["run"]
    final_briefing = request(
        args.base_url,
        "/api/chat",
        {
            **common,
            "message": (
                "Call get_response_plan and list_evidence_artifacts. "
                "Give the final response and output briefing."
            ),
        },
    )
    assert_tools(final_briefing, {"get_response_plan", "list_evidence_artifacts"})

    result = {
        "status": "passed",
        "session_id": args.session_id,
        "provider": health.get("provider"),
        "model": health.get("model"),
        "grid_cells": context["target_area"]["grid_cell_count"],
        "overall_score": assessment["overall_score"],
        "response_level": run["response_level"],
        "route_count": run["route_count"],
        "assigned_people": run["assigned_people"],
        "artifact_count": run["artifact_count"],
        "dashboard": f"{args.base_url.rstrip('/')}/runs/{args.session_id}/dashboard.html",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
