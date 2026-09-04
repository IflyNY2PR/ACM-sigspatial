from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from app.agent_runtime import AgentRuntimeError, GridGuardAgent
from app.resilience_workflow import (
    OUTPUT_NAMES,
    assess_multi_hazard,
    prepare_spatial_context,
    run_response_plan,
)


class FakeProvider:
    provider_id = "fake"
    display_name = "Fake"
    short_name = "Fake"
    api_key_env = "FAKE_API_KEY"
    model = "fake/model"
    configured = True

    def complete(self, *_: object) -> dict:
        return {"role": "assistant", "content": "complete"}


class ResilienceWorkflowTests(unittest.TestCase):
    def test_stage_one_contains_every_spatial_context_branch(self) -> None:
        context = prepare_spatial_context()
        self.assertEqual(context["status"], "complete")
        self.assertEqual(context["target_area"]["grid_cell_count"], 16)
        self.assertEqual(context["target_area"]["area_km2"], 1.0)
        self.assertGreater(context["built_environment"]["building_footprints"], 0)
        self.assertGreater(context["built_environment"]["estimated_volume_m3"], 0)
        self.assertEqual(len(context["soil_health"]["textures"]), 4)
        self.assertGreater(context["social_economic_transport"]["population_estimate"], 0)
        self.assertGreater(context["social_economic_transport"]["road_segments"], 0)
        self.assertGreater(context["historical_fire_context"]["fires_in_2km_context"], 0)
        self.assertEqual(context["spatial_toolbox"]["status"], "complete")

    def test_stage_two_contains_physical_social_and_access_profiles(self) -> None:
        assessment = assess_multi_hazard()
        self.assertEqual(assessment["status"], "complete")
        self.assertEqual(
            set(assessment["hazard_scores"]),
            {"fire", "flood", "earthquake", "storm"},
        )
        self.assertGreater(assessment["physical_vulnerability"]["mean_score"], 0)
        self.assertGreater(assessment["social_vulnerability"]["mean_score"], 0)
        self.assertGreater(assessment["evacuation_resistance"]["mean_score"], 0)
        self.assertGreater(assessment["rescue_blind_spots"]["mean_score"], 0)
        self.assertEqual(len(assessment["priority_cells"]), 4)

    def test_complete_case_writes_routes_resources_actions_and_map(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gridguard-resilience-") as directory:
            output = Path(directory)
            run = run_response_plan(
                output,
                reviewer="Demo Reviewer",
                objective="protect_people",
                priority_asset_id="A-SOMERSET",
                risk_tolerance="balanced",
                note="Complete product demonstration",
            )
            self.assertEqual(run["status"], "complete")
            self.assertEqual(run["response_level"], 3)
            self.assertEqual(run["route_count"], 4)
            self.assertGreater(run["assigned_people"], 0)
            self.assertEqual(run["resource_type_count"], 6)
            self.assertEqual(run["critical_facility_count"], 3)
            self.assertEqual(run["artifact_count"], len(OUTPUT_NAMES))
            for name in OUTPUT_NAMES:
                self.assertTrue((output / name).is_file(), name)
                self.assertGreater((output / name).stat().st_size, 0, name)
            plan = json.loads((output / "response-plan.json").read_text())
            self.assertEqual([item["level"] for item in plan["action_guide"]], [1, 2, 3, 4])
            self.assertEqual(len(plan["routes"]), 4)
            self.assertTrue(
                all(
                    item["route_kind"].startswith("exercise_")
                    for item in plan["routes"]
                )
            )
            self.assertGreaterEqual(
                len({item["shelter_id"] for item in plan["routes"]}), 2
            )
            self.assertTrue(
                all(item["remaining_capacity"] >= 0 for item in plan["shelters"])
            )
            self.assertTrue(plan["resources"]["allocations"])
            self.assertTrue(
                all(
                    item["allocated"] <= item["available"]
                    for item in plan["resources"]["totals"].values()
                )
            )
            self.assertEqual(len(plan["critical_facilities"]), 3)
            dashboard = (output / "dashboard.html").read_text(encoding="utf-8")
            self.assertIn('data-padding-ratio="0.08"', dashboard)
            self.assertIn('id="layer-roads"', dashboard)
            self.assertIn('id="layer-water"', dashboard)
            self.assertIn("River Thames", dashboard)
            self.assertIn('id="zoom-in"', dashboard)
            self.assertIn('id="zoom-out"', dashboard)
            self.assertIn('id="zoom-reset"', dashboard)
            self.assertIn("PRIORITY 1", dashboard)
            self.assertIn("Low &lt;40", dashboard)
            self.assertIn("Moderate 40–54", dashboard)
            self.assertIn("High 55–69", dashboard)
            self.assertIn("Very high ≥70", dashboard)
            self.assertIn(".building{fill:#dce7e4", dashboard)
            self.assertIn("opacity:.2", dashboard)
            for route_number in range(1, 5):
                self.assertIn(f'id="route-arrow-{route_number}"', dashboard)
                self.assertIn(f">Route {route_number}<", dashboard)
            self.assertEqual(dashboard.count('class="route-direction"'), 4)
            route_section = dashboard.split('<g id="layer-routes"', 1)[1].split(
                '<g id="layer-shelters"', 1
            )[0]
            route_coordinates = [
                (float(x), float(y))
                for x, y in re.findall(r"([0-9.]+),([0-9.]+)", route_section)
            ]
            self.assertTrue(route_coordinates)
            self.assertTrue(
                all(0 <= x <= 1000 and 0 <= y <= 860 for x, y in route_coordinates)
            )
            shelter_coordinates = [
                (float(x), float(y))
                for x, y in re.findall(
                    r'class="shelter" cx="([0-9.]+)" cy="([0-9.]+)"',
                    dashboard,
                )
            ]
            self.assertEqual(len(shelter_coordinates), 3)
            self.assertTrue(
                all(20 < x < 980 and 20 < y < 840 for x, y in shelter_coordinates)
            )
            manifest = json.loads((output / "run-manifest.json").read_text())
            self.assertEqual(len(manifest["outputs"]), 7)

    def test_human_risk_tolerance_changes_response_thresholds(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="gridguard-cautious-"
        ) as cautious_dir, tempfile.TemporaryDirectory(
            prefix="gridguard-rapid-"
        ) as rapid_dir:
            cautious = run_response_plan(
                Path(cautious_dir),
                reviewer="Demo Reviewer",
                objective="protect_people",
                priority_asset_id="A-SOMERSET",
                risk_tolerance="cautious",
            )
            rapid = run_response_plan(
                Path(rapid_dir),
                reviewer="Demo Reviewer",
                objective="protect_people",
                priority_asset_id="A-SOMERSET",
                risk_tolerance="rapid",
            )
            self.assertGreater(cautious["response_level"], rapid["response_level"])
            cautious_plan = json.loads(
                (Path(cautious_dir) / "response-plan.json").read_text()
            )
            rapid_plan = json.loads(
                (Path(rapid_dir) / "response-plan.json").read_text()
            )
            self.assertGreater(
                cautious_plan["routes"][0]["weighted_route_cost"],
                rapid_plan["routes"][0]["weighted_route_cost"],
            )

    def test_human_objective_changes_priority_cells_and_routes(self) -> None:
        with tempfile.TemporaryDirectory(
            prefix="gridguard-people-"
        ) as people_dir, tempfile.TemporaryDirectory(
            prefix="gridguard-assets-"
        ) as assets_dir:
            people = run_response_plan(
                Path(people_dir),
                reviewer="Demo Reviewer",
                objective="protect_people",
                priority_asset_id="A-SOMERSET",
                risk_tolerance="balanced",
            )
            assets = run_response_plan(
                Path(assets_dir),
                reviewer="Demo Reviewer",
                objective="protect_cultural_assets",
                priority_asset_id="A-SOMERSET",
                risk_tolerance="balanced",
            )
            self.assertNotEqual(people["priority_cell"], assets["priority_cell"])
            people_plan = json.loads(
                (Path(people_dir) / "response-plan.json").read_text()
            )
            assets_plan = json.loads(
                (Path(assets_dir) / "response-plan.json").read_text()
            )
            self.assertNotEqual(
                [item["origin_cell"] for item in people_plan["routes"]],
                [item["origin_cell"] for item in assets_plan["routes"]],
            )

    def test_session_workflow_enforces_stage_order_and_agent_tools(self) -> None:
        agent = GridGuardAgent(FakeProvider())
        with self.assertRaises(AgentRuntimeError) as raised:
            agent.assess_resilience("workflow01")
        self.assertEqual(raised.exception.status, 409)
        with self.assertRaises(AgentRuntimeError) as raised:
            agent.approve(
                "workflow01",
                reviewer="Demo Reviewer",
                note="too early",
                acknowledged=True,
                objective="protect_people",
                priority_asset="A-SOMERSET",
                risk_tolerance="balanced",
                complete_workflow=True,
            )
        self.assertEqual(raised.exception.status, 409)
        agent.prepare_context("workflow01")
        agent.assess_resilience("workflow01")
        approved = agent.approve(
            "workflow01",
            reviewer="Demo Reviewer",
            note="demo",
            acknowledged=True,
            objective="protect_people",
            priority_asset="A-SOMERSET",
            risk_tolerance="balanced",
        )
        self.assertEqual(
            approved["approval"]["scope"], "complete_resilience_exercise_workflow"
        )
        state = agent.store.get("workflow01")
        context = agent.tools.execute("get_spatial_context", {}, state)
        result = agent.tools.execute("get_multihazard_assessment", {}, state)
        self.assertEqual(context["status"], "complete")
        self.assertEqual(result["status"], "complete")


if __name__ == "__main__":
    unittest.main()
