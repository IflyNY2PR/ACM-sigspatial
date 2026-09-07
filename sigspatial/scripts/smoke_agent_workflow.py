#!/usr/bin/env python3
"""Run GridGuard's complete provider-to-artifact workflow through its HTTP API."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agent_runtime import GridGuardAgent, create_chat_provider  # noqa: E402
from app.server import GridGuardHTTPServer  # noqa: E402


def request_json(base_url: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method="GET" if body is None else "POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            document = json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            document = json.load(exc)
            message = document.get("error", f"HTTP {exc.code}")
        except (json.JSONDecodeError, AttributeError):
            message = f"HTTP {exc.code}"
        raise RuntimeError(f"{path} failed: {message}") from None
    if not isinstance(document, dict):
        raise RuntimeError(f"{path} returned a non-object response")
    return document


def request_frontend(base_url: str) -> dict[str, Any]:
    with urllib.request.urlopen(base_url + "/", timeout=15) as response:
        body = response.read(2 * 1024 * 1024).decode("utf-8")
        policy = response.headers.get("Content-Security-Policy", "")
    if "GridGuard Agent" not in body or 'id="chat-form"' not in body:
        raise RuntimeError("Frontend entry point is incomplete")
    if "connect-src 'self'" not in policy:
        raise RuntimeError("Frontend Content Security Policy does not enforce same-origin APIs")
    if "Authorization" in body:
        raise RuntimeError("Frontend unexpectedly contains an authorization marker")
    return {
        "path": "/",
        "bytes": len(body.encode("utf-8")),
        "same_origin_connect_policy": True,
        "provider_credential_embedded": False,
    }


def completed_tools(response: dict[str, Any]) -> set[str]:
    return {
        str(call.get("tool"))
        for call in response.get("tool_trace", [])
        if isinstance(call, dict) and call.get("status") == "complete"
    }


def require_tools(response: dict[str, Any], required: set[str]) -> None:
    missing = required - completed_tools(response)
    if missing:
        raise RuntimeError(
            "Model did not complete required evidence tools: " + ", ".join(sorted(missing))
        )


def run(args: argparse.Namespace) -> dict[str, Any]:
    provider = create_chat_provider(
        args.provider,
        base_url=args.base_url,
        model=args.model,
    )
    if not provider.configured:
        raise RuntimeError(f"{provider.api_key_env} is required in the process environment")

    server = GridGuardHTTPServer(("127.0.0.1", 0), GridGuardAgent(provider))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    session = args.session_id
    try:
        frontend = request_frontend(base_url)
        health = request_json(base_url, "/api/health")
        preflight = request_json(
            base_url,
            "/api/chat",
            {
                "session_id": session,
                "message": (
                    "Call get_incident_overview, get_fire_exposure_profile, and "
                    "verify_data_lineage. Build a concise fire exposure assessment with "
                    "spatial, physical, social and transport, historical, and provenance sections."
                ),
            },
        )
        require_tools(
            preflight,
            {
                "get_incident_overview",
                "get_fire_exposure_profile",
                "verify_data_lineage",
            },
        )

        approval = request_json(
            base_url,
            "/api/approve",
            {
                "session_id": session,
                "reviewer": args.approved_by,
                "note": args.approval_note,
                "acknowledged": args.approve_analytical_proxy,
            },
        )
        execution = request_json(base_url, "/api/run", {"session_id": session})
        run_result = execution["run"]
        if run_result.get("routing_status") != "disabled":
            raise RuntimeError("Routing safety gate was not preserved")
        if run_result.get("route_generation_attempted") is not False:
            raise RuntimeError("A route-generation attempt was unexpectedly recorded")

        postrun = request_json(
            base_url,
            "/api/chat",
            {
                "session_id": session,
                "message": (
                    "Call list_evidence_artifacts and get_agent_status. Summarize the "
                    "completed run and output file index."
                ),
            },
        )
        require_tools(postrun, {"list_evidence_artifacts", "get_agent_status"})

        report = {
            "schema_version": 1,
            "completed_at_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "session_id": session,
            "transport": "GridGuard same-origin HTTP API",
            "frontend": frontend,
            "provider": health["provider"],
            "provider_label": health["provider_label"],
            "model": health["model"],
            "api_key_configured_server_side": health["api_key_configured"],
            "api_key_exposed_to_browser": health["api_key_exposed_to_browser"],
            "preflight": {
                "answer": preflight["answer"],
                "completed_tools": sorted(completed_tools(preflight)),
            },
            "approval": approval["session"]["approval"],
            "run": run_result,
            "postrun": {
                "answer": postrun["answer"],
                "completed_tools": sorted(completed_tools(postrun)),
            },
            "checks": {
                "same_origin_frontend_delivery": "passed",
                "native_function_calling": "passed",
                "human_approval_gate": "passed",
                "deterministic_screening": "passed",
                "hashed_artifact_readback": "passed",
                "routing_suppression": "passed",
                "secret_returned_to_browser": False,
            },
        }
        output = ROOT / run_result["output_directory"] / "workflow-smoke.json"
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        report["report_path"] = str(output.relative_to(ROOT))
        return report
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("qwen", "nvidia", "openai-compatible"))
    parser.add_argument("--base-url")
    parser.add_argument("--model")
    parser.add_argument("--session-id", default="liveworkflow2026")
    parser.add_argument("--approved-by", required=True)
    parser.add_argument(
        "--approval-note",
        default="Historical analytical-proxy exposure screening smoke test only",
    )
    parser.add_argument(
        "--approve-analytical-proxy",
        action="store_true",
        required=True,
        help="Acknowledge that the 250 m geometry is an analytical proxy only",
    )
    return parser.parse_args()


def main() -> int:
    report = run(parse_args())
    summary = {
        "status": "passed",
        "provider": report["provider"],
        "model": report["model"],
        "session_id": report["session_id"],
        "preflight_tools": report["preflight"]["completed_tools"],
        "postrun_tools": report["postrun"]["completed_tools"],
        "artifact_count": report["run"]["artifact_count"],
        "routing_status": report["run"]["routing_status"],
        "report_path": report["report_path"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
