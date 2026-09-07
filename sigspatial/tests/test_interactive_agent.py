from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import app.agent_runtime as runtime
import app.server as server_module
from app.agent_runtime import (
    AgentRuntimeError,
    GridGuardAgent,
    GridGuardTools,
    NvidiaChatProvider,
    QwenChatProvider,
    SessionStore,
    create_chat_provider,
    context_snapshot,
)
from app.server import GridGuardHTTPServer
from app.lineage import verify_manifests


ROOT = Path(__file__).resolve().parents[1]


class FakeProvider:
    provider_id = "fake"
    display_name = "Fake Provider"
    short_name = "Fake"
    api_key_env = "FAKE_API_KEY"
    model = "test/tool-model"
    configured = True
    base_url = "https://provider.invalid/v1"

    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.requests: list[tuple[list[dict], list[dict]]] = []

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        self.requests.append((json.loads(json.dumps(messages)), tools))
        return self.responses.pop(0)


class BundledLineageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="gridguard-lineage-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.derived = self.root / "derived.bin"
        self.derived.write_bytes(b"verified derived input")
        self.source = self.root / "raw.bin"
        self.source_content = b"original source download"
        self.manifest = self.root / "manifest.json"
        self.document = {
            "sources": [{"path": "raw.bin", "sha256": hashlib.sha256(self.source_content).hexdigest(), "bytes": len(self.source_content)}],
            "derived": [{"path": "derived.bin", "sha256": hashlib.sha256(self.derived.read_bytes()).hexdigest(), "bytes": self.derived.stat().st_size}],
        }
        self.manifest.write_text(json.dumps(self.document), encoding="utf-8")

    def test_omitted_source_is_not_counted_as_verified(self) -> None:
        result = verify_manifests(self.root, [self.manifest])
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["checked_file_count"], 1)
        self.assertEqual(result["verified_file_count"], 1)
        self.assertEqual(result["omitted_sources_count"], 1)
        self.assertIsNone(result["omitted_sources"][0]["checksum_matches"])

    def test_missing_derived_input_fails_without_skipping(self) -> None:
        self.derived.unlink()
        result = verify_manifests(self.root, [self.manifest])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_files"], ["derived.bin"])
        self.assertEqual(result["checked_file_count"], 0)
        self.assertEqual(result["verified_file_count"], 0)

    def test_modified_derived_input_fails(self) -> None:
        self.derived.write_bytes(b"modified derived input")
        result = verify_manifests(self.root, [self.manifest])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_files"], ["derived.bin"])

    def test_source_is_verified_when_present_and_modified_source_fails(self) -> None:
        self.source.write_bytes(self.source_content)
        result = verify_manifests(self.root, [self.manifest])
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["verified_file_count"], 2)
        self.assertEqual(result["omitted_sources_count"], 0)
        self.source.write_bytes(b"modified source")
        result = verify_manifests(self.root, [self.manifest])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_files"], ["raw.bin"])

    def test_reviewer_inputs_are_required_and_resolved_from_their_manifest(self) -> None:
        directory = self.root / "data" / "reviewer-demo"
        directory.mkdir(parents=True)
        scenario = self.root / "scenario.json"
        scenario.write_text("{}", encoding="utf-8")
        input_path = directory / "input.bin"
        input_path.write_bytes(b"compact input")
        manifest = directory / "manifest.json"
        manifest.write_text(json.dumps({
            "inputs": [{"path": "input.bin", "sha256": hashlib.sha256(input_path.read_bytes()).hexdigest()}],
            "scenario_assumptions": "scenario.json",
            "scenario_config_sha256": hashlib.sha256(scenario.read_bytes()).hexdigest(),
        }), encoding="utf-8")
        result = verify_manifests(self.root, [manifest])
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["verified_file_count"], 2)
        input_path.unlink()
        result = verify_manifests(self.root, [manifest])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["failed_files"], ["data/reviewer-demo/input.bin"])
        self.assertEqual(result["omitted_sources_count"], 0)

    def test_missing_manifest_fails(self) -> None:
        result = verify_manifests(self.root, [self.root / "missing.json"])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(result["manifest_errors"]), 1)


class InteractiveAgentTests(unittest.TestCase):
    def test_context_is_grounded_in_current_artifacts(self) -> None:
        context = context_snapshot()
        self.assertEqual(context["overview"]["incident_id"], "lfb-136884-17082024")
        self.assertEqual(context["overview"]["prior_fires_24_month_2km_context"], 1267)
        self.assertEqual(context["overview"]["building_footprints_intersecting"], 78)
        self.assertEqual(context["agent"]["status"], "awaiting_human_approval")

    def test_lineage_tool_verifies_bundled_inputs_and_reports_omitted_sources(self) -> None:
        result = GridGuardTools().verify_lineage()
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["manifest_count"], 6)
        self.assertGreaterEqual(result["checked_file_count"], 24)
        self.assertEqual(result["checked_file_count"], result["verified_file_count"])
        self.assertEqual(result["checked_file_count"] + result["omitted_sources_count"], 31)
        self.assertIn("required reviewer inputs", result["verification_scope"])
        for source in result["omitted_sources"]:
            self.assertFalse((ROOT / source["path"]).exists())
            self.assertEqual(source["status"], "not_bundled")
            self.assertIsNone(source["checksum_matches"])
        self.assertEqual(result["failure_count"], 0)

    def test_fire_exposure_profile_combines_workflow_inputs(self) -> None:
        profile = GridGuardTools().fire_exposure_profile()
        self.assertEqual(profile["hazard"], "fire")
        self.assertEqual(profile["spatial_context"]["analysis_radius_m"], 250)
        self.assertEqual(profile["physical_exposure"]["building_footprints"], 78)
        self.assertEqual(
            profile["social_and_transport_exposure"]["area_weighted_counts"]["population"],
            582.9,
        )
        self.assertEqual(profile["historical_fire_context"]["fires_within_context"], 1267)

    def test_native_tool_call_is_executed_and_returned_to_model(self) -> None:
        provider = FakeProvider(
            [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-overview",
                            "type": "function",
                            "function": {
                                "name": "get_incident_overview",
                                "arguments": "{}",
                            },
                        }
                    ],
                },
                {"role": "assistant", "content": "Grounded answer."},
            ]
        )
        agent = GridGuardAgent(provider)
        response = agent.chat("Summarize the evidence", "session123")
        self.assertIn("Always answer in English", provider.requests[0][0][0]["content"])
        self.assertEqual(response["answer"], "Grounded answer.")
        self.assertEqual(response["tool_trace"][0]["tool"], "get_incident_overview")
        second_messages = provider.requests[1][0]
        tool_message = next(item for item in second_messages if item["role"] == "tool")
        self.assertIn('"prior_fires_24_month_2km_context": 1267', tool_message["content"])

    def test_conversation_history_is_session_scoped(self) -> None:
        provider = FakeProvider(
            [
                {"role": "assistant", "content": "First answer."},
                {"role": "assistant", "content": "Second answer."},
            ]
        )
        agent = GridGuardAgent(provider)
        agent.chat("First question", "sessionABC")
        agent.chat("Second question", "sessionABC")
        roles_and_text = [
            (item["role"], item.get("content")) for item in provider.requests[1][0]
        ]
        self.assertIn(("user", "First question"), roles_and_text)
        self.assertIn(("assistant", "First answer."), roles_and_text)

    def test_custom_provider_uses_environment_and_function_calling(self) -> None:
        with patch.dict(os.environ, {
            "GRIDGUARD_PROVIDER": "openai-compatible",
            "PROVIDER_API_KEY": "test-key",
            "PROVIDER_BASE_URL": "https://models.example.org/v1/",
            "PROVIDER_MODEL": "reviewer-model",
        }, clear=True):
            provider = create_chat_provider()
        self.assertEqual(provider.provider_id, "openai-compatible")
        with patch("urllib.request.urlopen") as request:
            response = request.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps({"choices": [{"message": {
                "role": "assistant", "content": "ok",
            }}]}).encode()
            tools = [{"type": "function", "function": {"name": "get_agent_status"}}]
            provider.complete([{"role": "user", "content": "status"}], tools)
        sent = request.call_args.args[0]
        self.assertEqual(sent.full_url, "https://models.example.org/v1/chat/completions")
        self.assertEqual(sent.get_header("Authorization"), "Bearer test-key")
        payload = json.loads(sent.data)
        self.assertEqual(payload["model"], "reviewer-model")
        self.assertEqual(payload["tools"], tools)
        self.assertEqual(payload["tool_choice"], "auto")
        self.assertNotIn("enable_thinking", payload)

    def test_custom_provider_requires_model_and_https_endpoint(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(AgentRuntimeError, "PROVIDER_MODEL"):
                create_chat_provider("openai-compatible", base_url="https://models.example.org/v1")
            for endpoint in ("", "http://models.example.org/v1", "https://user:pass@models.example.org/v1"):
                with self.subTest(endpoint=endpoint):
                    with self.assertRaisesRegex(AgentRuntimeError, "credential-free HTTPS"):
                        create_chat_provider("openai-compatible", base_url=endpoint, model="test")
            provider = create_chat_provider("openai-compatible", base_url="https://models.example.org/v1", model="test", api_key="")
            with patch("urllib.request.urlopen") as request:
                with self.assertRaisesRegex(AgentRuntimeError, "PROVIDER_API_KEY"):
                    provider.complete([], [])
                request.assert_not_called()

    def test_missing_key_fails_without_network_request(self) -> None:
        provider = NvidiaChatProvider(api_key="", model="test/model")
        with self.assertRaises(AgentRuntimeError) as raised:
            provider.complete([{"role": "user", "content": "hello"}], [])
        self.assertEqual(raised.exception.status, 503)
        self.assertIn("NVIDIA_API_KEY", str(raised.exception))

    def test_nvidia_client_uses_official_chat_completions_shape(self) -> None:
        class FakeResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self, _: int) -> bytes:
                return json.dumps(
                    {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
                ).encode("utf-8")

        provider = NvidiaChatProvider(
            api_key="test-key-not-a-real-secret",
            base_url="https://integrate.api.nvidia.com/v1",
            model="openai/gpt-oss-120b",
        )
        with patch.object(runtime.urllib.request, "urlopen", return_value=FakeResponse()) as mocked:
            result = provider.complete(
                [{"role": "user", "content": "hello"}],
                [{"type": "function", "function": {"name": "status"}}],
            )
        request = mocked.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, "https://integrate.api.nvidia.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key-not-a-real-secret")
        self.assertEqual(payload["model"], "openai/gpt-oss-120b")
        self.assertEqual(payload["tool_choice"], "auto")
        self.assertNotIn("top_p", payload)
        self.assertFalse(payload["stream"])
        self.assertIs(mocked.call_args.kwargs["context"], provider._ssl_context)
        self.assertEqual(result["content"], "ok")

    def test_qwen_client_uses_workspace_function_calling_shape(self) -> None:
        class FakeResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self, _: int) -> bytes:
                return json.dumps(
                    {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
                ).encode("utf-8")

        provider = QwenChatProvider(
            api_key="test-key-not-a-real-secret",
            base_url=(
                "https://workspace-example.cn-beijing.maas.aliyuncs.com/"
                "compatible-mode/v1"
            ),
            model="qwen3.8-max",
        )
        tools = [{"type": "function", "function": {"name": "get_agent_status"}}]
        with patch.object(runtime.urllib.request, "urlopen", return_value=FakeResponse()) as mocked:
            result = provider.complete([{"role": "user", "content": "hello"}], tools)
        request = mocked.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(
            request.full_url,
            "https://workspace-example.cn-beijing.maas.aliyuncs.com/"
            "compatible-mode/v1/chat/completions",
        )
        self.assertEqual(payload["model"], "qwen3.8-max")
        self.assertEqual(payload["tool_choice"], "auto")
        self.assertFalse(payload["enable_thinking"])
        self.assertEqual(payload["tools"], tools)
        self.assertIs(mocked.call_args.kwargs["context"], provider._ssl_context)
        self.assertEqual(result["content"], "ok")

    def test_provider_factory_defaults_to_qwen_and_allows_nvidia(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsInstance(create_chat_provider(), QwenChatProvider)
            self.assertIsInstance(create_chat_provider("nvidia"), NvidiaChatProvider)

    def test_qwen_rejects_non_provider_host_before_sending_key(self) -> None:
        with self.assertRaises(AgentRuntimeError) as raised:
            QwenChatProvider(
                api_key="test-key-not-a-real-secret",
                base_url="https://attacker.invalid/v1",
            )
        self.assertIn("unexpected host", str(raised.exception))

    def test_nvidia_async_acceptance_returns_retryable_service_error(self) -> None:
        class PendingResponse:
            status = 202

            def __enter__(self):
                return self

            def __exit__(self, *_: object) -> None:
                return None

            def read(self, _: int) -> bytes:
                return b'{"requestId":"pending-request"}'

        provider = NvidiaChatProvider(api_key="test-key", model="test/model")
        with patch.object(
            runtime.urllib.request, "urlopen", return_value=PendingResponse()
        ):
            with self.assertRaises(AgentRuntimeError) as raised:
                provider.complete([{"role": "user", "content": "hello"}], [])
        self.assertEqual(raised.exception.status, 503)
        self.assertIn("Retry", str(raised.exception))

    def test_per_session_request_limit_blocks_thirteenth_chat(self) -> None:
        provider = FakeProvider(
            [{"role": "assistant", "content": f"Answer {number}"} for number in range(12)]
        )
        agent = GridGuardAgent(provider)
        for number in range(12):
            agent.chat(f"Question {number}", "ratelimit01")
        with self.assertRaises(AgentRuntimeError) as raised:
            agent.chat("One too many", "ratelimit01")
        self.assertEqual(raised.exception.status, 429)
        self.assertEqual(len(provider.requests), 12)

    def test_screening_cannot_run_before_human_approval(self) -> None:
        agent = GridGuardAgent(FakeProvider([]))
        with self.assertRaises(AgentRuntimeError) as raised:
            agent.run_approved_screening("blocked01")
        self.assertEqual(raised.exception.status, 409)

    def test_approval_is_narrow_named_and_session_bound(self) -> None:
        agent = GridGuardAgent(FakeProvider([]))
        state = agent.approve(
            "approval01",
            reviewer="Demo Reviewer",
            note="Historical exposure screening only",
            acknowledged=True,
        )
        approval = state["approval"]
        self.assertEqual(approval["scope"], "exposure_screening_with_declared_proxy_only")
        self.assertIn("route generation", approval["does_not_authorise"])
        self.assertIsNone(agent.store.get("approval02").approval)

    def test_agent_status_distinguishes_base_plan_from_effective_session(self) -> None:
        agent = GridGuardAgent(FakeProvider([]))
        agent.approve(
            "statuscheck01",
            reviewer="Demo Reviewer",
            note="Historical screening",
            acknowledged=True,
        )
        state = agent.store.get("statuscheck01")
        status = agent.tools.execute("get_agent_status", {}, state)
        self.assertEqual(status["status"], "awaiting_human_approval")
        self.assertEqual(
            status["current_session"]["effective_geometry_gate"],
            "approved_for_declared_proxy_screening",
        )
        self.assertEqual(status["current_session"]["effective_execution_status"], "not_run")

    def test_approved_run_uses_fixed_script_and_writes_auditable_result(self) -> None:
        agent = GridGuardAgent(FakeProvider([]))
        agent.approve(
            "approvedrun01",
            reviewer="Demo Reviewer",
            note="Historical screening",
            acknowledged=True,
        )
        with tempfile.TemporaryDirectory(prefix="gridguard-web-agent-") as directory:
            temporary_root = Path(directory)

            def fake_run(command: list[str], **_: object):
                output = Path(command[command.index("--output-dir") + 1])
                output.mkdir(parents=True)
                (output / "agent-run.json").write_text(
                    json.dumps(
                        {
                            "status": "complete",
                            "completed_at_utc": "2026-09-04T00:00:00+00:00",
                            "enforced_boundaries": {
                                "routing_status": "disabled",
                                "route_generation_attempted": False,
                            },
                            "artifacts": [{"path": "summary.json", "sha256": "abc"}],
                        }
                    ),
                    encoding="utf-8",
                )
                return type("Completed", (), {"returncode": 0, "stdout": "complete"})()

            with patch.object(runtime, "ROOT", temporary_root), patch.object(
                runtime.subprocess, "run", side_effect=fake_run
            ) as mocked:
                result = agent.run_approved_screening("approvedrun01")
        command = mocked.call_args.args[0]
        self.assertIn("--approve-analytical-proxy", command)
        self.assertNotIn("shell", mocked.call_args.kwargs)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["routing_status"], "disabled")
        self.assertFalse(result["route_generation_attempted"])

    def test_static_frontend_has_no_remote_runtime_or_embedded_secret(self) -> None:
        content = "\n".join(
            (ROOT / "app" / "static" / name).read_text(encoding="utf-8")
            for name in ("index.html", "guide.html", "styles.css", "app.js", "favicon.svg")
        )
        self.assertNotIn("https://integrate.api.nvidia.com", content)
        self.assertNotIn("maas.aliyuncs.com", content)
        self.assertNotIn("nvapi-", content)
        self.assertNotIn("sk-ws-", content)
        self.assertNotIn("sk-sp-", content)
        self.assertNotIn("Authorization", content)

    def test_frontend_ids_are_unique_and_javascript_selectors_exist(self) -> None:
        import re
        from html.parser import HTMLParser

        class IDs(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.values: list[str] = []

            def handle_starttag(self, _: str, attrs: list[tuple[str, str | None]]) -> None:
                self.values.extend(value for key, value in attrs if key == "id" and value)

        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
        parser = IDs()
        parser.feed(html)
        self.assertEqual(len(parser.values), len(set(parser.values)))
        selector_ids = set(re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', script))
        dynamic_ids = {"typing-message"}
        self.assertEqual(selector_ids - set(parser.values) - dynamic_ids, set())

    def test_frontend_exposes_one_clear_four_stage_path(self) -> None:
        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('aria-label="Four-stage analysis workflow"', html)
        self.assertIn("Spatial context", html)
        self.assertIn("Exposure assessment", html)
        self.assertIn("3 · Confirm parameters", html)
        self.assertIn("4 · Generate outputs", html)
        self.assertIn('href="/guide.html"', html)
        self.assertEqual(html.count("data-prompt="), 4)
        self.assertNotIn('class="incident-map"', html)
        self.assertNotIn('class="sidebar', html)
        self.assertNotIn('class="route-lock"', html)
        self.assertNotIn('class="security-copy"', html)

    def test_frontend_copy_stays_focused_on_product_workflow(self) -> None:
        content = "\n".join(
            (ROOT / "app" / "static" / name).read_text(encoding="utf-8")
            for name in ("index.html", "guide.html", "app.js")
        )
        for phrase in (
            "This is a historical demonstration",
            "No route will be created",
            "not the actual fire boundary",
            "cannot approve",
            "privacy information",
            "Your AI key is kept away",
            "does not issue live emergency",
        ):
            self.assertNotIn(phrase, content)

    def test_workflow_guide_covers_the_complete_frontend_path(self) -> None:
        guide = (ROOT / "app" / "static" / "guide.html").read_text(encoding="utf-8")
        self.assertIn("Current analysis input", guide)
        self.assertIn("Spatial context", guide)
        self.assertIn("Exposure assessment", guide)
        self.assertIn("Human decision", guide)
        self.assertIn("Output package", guide)
        self.assertIn("Verify the run", guide)


class AgentHTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        provider = FakeProvider([{"role": "assistant", "content": "HTTP answer."}])
        self.agent = GridGuardAgent(provider, store=SessionStore())
        try:
            self.server = GridGuardHTTPServer(("127.0.0.1", 0), self.agent)
        except PermissionError:
            self.skipTest("This sandbox does not permit local TCP listeners")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method="GET" if body is None else "POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def test_health_and_chat_endpoints(self) -> None:
        status, health = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["api_key_configured"])
        self.assertFalse(health["api_key_exposed_to_browser"])
        self.assertEqual(health["provider"], "fake")
        self.assertEqual(health["api_key_env"], "FAKE_API_KEY")
        status, response = self.request(
            "/api/chat", {"session_id": "httpdemo01", "message": "Hello"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(response["answer"], "HTTP answer.")

    def test_http_run_gate_cannot_be_bypassed(self) -> None:
        status, response = self.request("/api/run", {"session_id": "httpblocked01"})
        self.assertEqual(status, 409)
        self.assertIn("approval", response["error"].lower())

    def test_complete_four_stage_workflow_over_http(self) -> None:
        session_id = "httpflow01"
        status, options = self.request("/api/workflow/options")
        self.assertEqual(status, 200)
        self.assertEqual(len(options["objectives"]), 3)

        status, response = self.request(
            "/api/workflow/assess", {"session_id": session_id}
        )
        self.assertEqual(status, 409)
        self.assertIn("spatial context", response["error"].lower())

        with tempfile.TemporaryDirectory(prefix="gridguard-http-workflow-") as directory:
            temporary_root = Path(directory)
            with patch.object(runtime, "ROOT", temporary_root), patch.object(
                server_module, "ROOT", temporary_root
            ):
                status, response = self.request(
                    "/api/workflow/context", {"session_id": session_id}
                )
                self.assertEqual(status, 200)
                self.assertEqual(response["context"]["target_area"]["grid_cell_count"], 16)

                status, response = self.request(
                    "/api/workflow/assess", {"session_id": session_id}
                )
                self.assertEqual(status, 200)
                self.assertEqual(
                    set(response["assessment"]["hazard_scores"]),
                    {"fire", "flood", "earthquake", "storm"},
                )

                status, response = self.request(
                    "/api/approve",
                    {
                        "session_id": session_id,
                        "reviewer": "HTTP Demo Reviewer",
                        "note": "Complete HTTP workflow test",
                        "acknowledged": True,
                        "objective": "protect_people",
                        "priority_asset": "A-SOMERSET",
                        "risk_tolerance": "balanced",
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(
                    response["session"]["approval"]["scope"],
                    "complete_resilience_exercise_workflow",
                )

                status, response = self.request(
                    "/api/workflow/run", {"session_id": session_id}
                )
                self.assertEqual(status, 200)
                self.assertEqual(response["run"]["response_level"], 3)
                self.assertEqual(response["run"]["route_count"], 4)
                self.assertEqual(response["run"]["artifact_count"], 8)

                for filename in ("dashboard.html", "workflow-result.json"):
                    with urllib.request.urlopen(
                        f"{self.base}/runs/{session_id}/{filename}", timeout=3
                    ) as artifact_response:
                        self.assertEqual(artifact_response.status, 200)
                        self.assertGreater(len(artifact_response.read()), 100)

    def test_frontend_and_dashboard_receive_appropriate_csp(self) -> None:
        with urllib.request.urlopen(self.base + "/", timeout=3) as response:
            html = response.read().decode("utf-8")
            csp = response.headers["Content-Security-Policy"]
        self.assertIn("GridGuard Agent", html)
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        with urllib.request.urlopen(self.base + "/guide.html", timeout=3) as response:
            guide = response.read().decode("utf-8")
            guide_csp = response.headers["Content-Security-Policy"]
        self.assertIn("GridGuard workflow", guide)
        self.assertIn("script-src 'self'", guide_csp)
        self.assertNotIn("unsafe-inline", guide_csp)
        with urllib.request.urlopen(
            self.base + "/artifacts/dashboard.html", timeout=3
        ) as response:
            dashboard_csp = response.headers["Content-Security-Policy"]
            self.assertGreater(len(response.read()), 100_000)
        self.assertIn("script-src 'unsafe-inline'", dashboard_csp)


if __name__ == "__main__":
    unittest.main()
