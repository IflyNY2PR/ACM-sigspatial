#!/usr/bin/env python3
"""Serve the GridGuard frontend and provider-backed agent API."""

from __future__ import annotations

import argparse
import ipaddress
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

try:
    from .agent_runtime import (
        AgentRuntimeError,
        GridGuardAgent,
        create_chat_provider,
        context_snapshot,
    )
except ImportError:  # direct execution: python3 app/server.py
    from agent_runtime import (
        AgentRuntimeError,
        GridGuardAgent,
        create_chat_provider,
        context_snapshot,
    )

try:
    from .resilience_workflow import OUTPUT_NAMES, decision_options
except ImportError:  # direct execution: python3 app/server.py
    from resilience_workflow import OUTPUT_NAMES, decision_options


ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
DEFAULT_OUTPUT = ROOT / "outputs" / "resilience-demo"
MAX_REQUEST_BYTES = 64 * 1024

STATIC_ROUTES = {
    "/": STATIC / "index.html",
    "/guide.html": STATIC / "guide.html",
    "/app.js": STATIC / "app.js",
    "/styles.css": STATIC / "styles.css",
    "/favicon.svg": STATIC / "favicon.svg",
    "/artifacts/dashboard.html": DEFAULT_OUTPUT / "dashboard.html",
    "/artifacts/report.md": DEFAULT_OUTPUT / "action-guide.md",
    "/artifacts/summary.json": DEFAULT_OUTPUT / "workflow-result.json",
    "/artifacts/agent-plan.json": DEFAULT_OUTPUT / "response-plan.json",
}


class GridGuardHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], agent: GridGuardAgent) -> None:
        super().__init__(address, GridGuardHandler)
        self.agent = agent


class GridGuardHandler(BaseHTTPRequestHandler):
    server: GridGuardHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Request bodies and Authorization headers are never logged.
        super().log_message(format, *args)

    def security_headers(self, content_security_policy: str | None = None) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header(
            "Content-Security-Policy",
            content_security_policy
            or "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'",
        )

    def send_bytes(
        self,
        body: bytes,
        *,
        status: int = 200,
        content_type: str = "application/octet-stream",
        cache: str = "no-store",
        content_security_policy: str | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.security_headers(content_security_policy)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # A browser may cancel a large artifact request after receiving headers.
            return

    def send_json(self, document: dict[str, Any], *, status: int = 200) -> None:
        self.send_bytes(
            (json.dumps(document, ensure_ascii=False) + "\n").encode("utf-8"),
            status=status,
            content_type="application/json; charset=utf-8",
        )

    def send_error_json(self, error: Exception) -> None:
        if isinstance(error, AgentRuntimeError):
            status = error.status
            message = str(error)
        else:
            status = 500
            message = "Unexpected server error."
        self.send_json({"error": message, "status": status}, status=status)

    def read_json(self) -> dict[str, Any]:
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if content_type != "application/json":
            raise AgentRuntimeError("Content-Type must be application/json.", status=415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise AgentRuntimeError("Invalid Content-Length.", status=400) from exc
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise AgentRuntimeError("Request body must be 1–65536 bytes.", status=413)
        try:
            document = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as exc:
            raise AgentRuntimeError("Request body is not valid JSON.", status=400) from exc
        if not isinstance(document, dict):
            raise AgentRuntimeError("Request JSON must be an object.", status=400)
        return document

    def do_GET(self) -> None:  # noqa: N802
        target = urlsplit(self.path)
        try:
            if target.path == "/api/health":
                provider = self.server.agent.provider
                self.send_json(
                    {
                        "status": "ready" if self.server.agent.configured else "needs_api_key",
                        "provider": provider.provider_id,
                        "provider_label": provider.display_name,
                        "provider_short_name": provider.short_name,
                        "model": provider.model,
                        "endpoint": "server-side OpenAI-compatible endpoint",
                        "api_key_env": provider.api_key_env,
                        "api_key_configured": self.server.agent.configured,
                        "api_key_exposed_to_browser": False,
                    }
                )
                return
            if target.path == "/api/context":
                self.send_json(context_snapshot())
                return
            if target.path == "/api/workflow/options":
                self.send_json(decision_options())
                return
            if target.path == "/api/session":
                requested = parse_qs(target.query).get("session_id", [None])[0]
                self.send_json(self.server.agent.store.get(requested).public())
                return
            path = STATIC_ROUTES.get(target.path)
            is_session_dashboard = False
            if path is None and target.path.startswith("/runs/"):
                parts = target.path.strip("/").split("/")
                if (
                    len(parts) == 3
                    and parts[0] == "runs"
                    and 8 <= len(parts[1]) <= 64
                    and all(character.isalnum() or character in "_-" for character in parts[1])
                    and parts[2] in OUTPUT_NAMES
                ):
                    candidate = ROOT / "outputs" / "agent-sessions" / parts[1] / parts[2]
                    if candidate.is_file():
                        path = candidate
                        is_session_dashboard = parts[2] == "dashboard.html"
            if path is None or not path.is_file():
                self.send_json({"error": "Not found.", "status": 404}, status=404)
                return
            content_type, _ = mimetypes.guess_type(path.name)
            if path.suffix == ".md":
                content_type = "text/markdown"
            self.send_bytes(
                path.read_bytes(),
                content_type=f"{content_type or 'application/octet-stream'}; charset=utf-8"
                if (content_type or "").startswith(("text/", "application/json", "image/svg"))
                else (content_type or "application/octet-stream"),
                cache=(
                    "no-store"
                    if target.path.startswith(("/runs/", "/artifacts/"))
                    else "no-cache"
                    if target.path == "/"
                    else "public, max-age=300"
                ),
                content_security_policy=(
                    "default-src 'none'; script-src 'unsafe-inline'; "
                    "style-src 'unsafe-inline'; img-src data:; object-src 'none'; "
                    "base-uri 'none'"
                    if target.path == "/artifacts/dashboard.html" or is_session_dashboard
                    else None
                ),
            )
        except Exception as exc:  # handled into a non-secret JSON error
            self.send_error_json(exc)

    def do_POST(self) -> None:  # noqa: N802
        target = urlsplit(self.path).path
        try:
            body = self.read_json()
            session_id = body.get("session_id")
            if session_id is not None and not isinstance(session_id, str):
                raise AgentRuntimeError("session_id must be a string.", status=400)
            if target == "/api/chat":
                message = body.get("message")
                if not isinstance(message, str):
                    raise AgentRuntimeError("message must be a string.", status=400)
                self.send_json(self.server.agent.chat(message, session_id))
                return
            if target == "/api/workflow/context":
                self.send_json(self.server.agent.prepare_context(session_id))
                return
            if target == "/api/workflow/assess":
                self.send_json(self.server.agent.assess_resilience(session_id))
                return
            if target == "/api/approve":
                reviewer = body.get("reviewer")
                note = body.get("note", "")
                if not isinstance(reviewer, str) or not isinstance(note, str):
                    raise AgentRuntimeError("reviewer and note must be strings.", status=400)
                objective = body.get("objective", "protect_people")
                priority_asset = body.get("priority_asset", "A-SOMERSET")
                risk_tolerance = body.get("risk_tolerance", "balanced")
                if not all(
                    isinstance(value, str)
                    for value in (objective, priority_asset, risk_tolerance)
                ):
                    raise AgentRuntimeError(
                        "Decision parameters must be strings.", status=400
                    )
                session = self.server.agent.approve(
                    session_id,
                    reviewer=reviewer,
                    note=note,
                    acknowledged=body.get("acknowledged") is True,
                    objective=objective,
                    priority_asset=priority_asset,
                    risk_tolerance=risk_tolerance,
                    complete_workflow=all(
                        key in body
                        for key in ("objective", "priority_asset", "risk_tolerance")
                    ),
                )
                self.send_json({"session": session})
                return
            if target == "/api/run":
                run = self.server.agent.run_approved_screening(session_id)
                state = self.server.agent.store.get(session_id).public()
                self.send_json({"run": run, "session": state})
                return
            if target == "/api/workflow/run":
                run = self.server.agent.run_complete_workflow(session_id)
                state = self.server.agent.store.get(session_id).public()
                self.send_json({"run": run, "session": state})
                return
            if target == "/api/reset":
                if not isinstance(session_id, str):
                    raise AgentRuntimeError("session_id is required.", status=400)
                self.send_json({"session": self.server.agent.store.reset(session_id).public()})
                return
            self.send_json({"error": "Not found.", "status": 404}, status=404)
        except Exception as exc:  # handled into a non-secret JSON error
            self.send_error_json(exc)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--provider",
        choices=("qwen", "nvidia", "openai-compatible"),
        help="Inference provider (default: GRIDGUARD_PROVIDER or qwen)",
    )
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Explicitly allow a non-loopback bind; no user authentication is provided",
    )
    args = parser.parse_args()
    is_loopback = args.host == "localhost"
    try:
        is_loopback = is_loopback or ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        pass
    if not is_loopback and not args.allow_remote:
        parser.error("non-loopback --host requires the explicit --allow-remote flag")
    provider = create_chat_provider(
        args.provider,
        model=args.model,
        base_url=args.base_url,
    )
    server = GridGuardHTTPServer((args.host, args.port), GridGuardAgent(provider))
    print(f"GridGuard agent: http://{args.host}:{server.server_port}")
    print(f"Provider: {provider.display_name}")
    print(f"Model: {provider.model}")
    print(
        f"{provider.api_key_env}: configured server-side"
        if provider.configured
        else f"{provider.api_key_env}: missing; export it before starting"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping GridGuard agent.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
