from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

import geopandas as gpd
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LFB = ROOT / "data" / "external" / "lfb"
ANNUAL = LFB / "derived" / "lfb_fire_lsoa_complete_year.csv"
BASELINE = LFB / "derived" / "lfb_lsoa_fire_planning_baseline.csv"
BASELINE_GPKG = LFB / "derived" / "lfb_lsoa_fire_planning_baseline.gpkg"
PLANNING_MANIFEST = LFB / "planning-context-manifest.json"


class _DashboardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.remote_runtime_assets: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        attributes = dict(attrs)
        if attributes.get("id"):
            self.ids.append(str(attributes["id"]))
        if tag == "script" and str(attributes.get("src", "")).startswith(
            ("http://", "https://")
        ):
            self.remote_runtime_assets.append(str(attributes["src"]))
        if tag == "link" and str(attributes.get("href", "")).startswith(
            ("http://", "https://")
        ):
            self.remote_runtime_assets.append(str(attributes["href"]))


class FirePlanningBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(PLANNING_MANIFEST.read_text(encoding="utf-8"))
        cls.annual = pd.read_csv(ANNUAL)
        cls.baseline = pd.read_csv(BASELINE)

    def test_complete_year_panel_is_zero_filled_and_conserves_counts(self) -> None:
        quality = self.manifest["quality"]
        self.assertEqual(self.manifest["parameters"]["complete_year_panel"], [2018, 2025])
        self.assertEqual(len(self.annual), 4_994 * 8)
        self.assertEqual(quality["annual_rows"], 4_994 * 8)
        self.assertEqual(
            int(self.annual["total_fire_incidents"].sum()),
            quality["complete_year_fire_records_joined_to_lsoa"],
        )
        self.assertEqual(
            self.annual.groupby("calendar_year")["LSOA21CD"].nunique().tolist(),
            [4_994] * 8,
        )

    def test_current_baseline_is_explainable_not_a_composite_score(self) -> None:
        self.assertEqual(self.manifest["parameters"]["current_baseline_window"], [2023, 2025])
        self.assertEqual(len(self.baseline), 4_994)
        self.assertEqual(len(gpd.read_file(BASELINE_GPKG)), 4_994)
        self.assertEqual(int(self.baseline["total_fire_incidents"].sum()), 51_723)
        self.assertEqual(
            int(self.baseline["primary_dwelling_fire_incidents"].sum()), 14_244
        )
        self.assertFalse(any("score" in column.lower() for column in self.baseline.columns))
        for column in (
            "all_fire_density_percentile",
            "primary_dwelling_fire_rate_percentile",
            "older_65_plus_share_percentile",
            "disabled_share_percentile",
            "no_car_households_share_percentile",
        ):
            self.assertTrue(self.baseline[column].between(0, 1).all(), column)


class DashboardAndAgentTests(unittest.TestCase):
    def test_default_dashboard_is_portable_and_contains_expected_layers(self) -> None:
        dashboard = ROOT / "outputs" / "lfb-136884-17082024" / "dashboard.html"
        text = dashboard.read_text(encoding="utf-8")
        parser = _DashboardParser()
        parser.feed(text)
        duplicate_ids = {value for value in parser.ids if parser.ids.count(value) > 1}
        self.assertEqual(duplicate_ids, set())
        self.assertEqual(parser.remote_runtime_assets, [])
        match = re.search(
            r'<script id="gridguard-data" type="application/json">(.*?)</script>',
            text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        assert match is not None
        payload = json.loads(match.group(1))
        counts = {layer["id"]: layer["count"] for layer in payload["layers"]}
        self.assertEqual(counts["lsoa_fire_planning_context"], 97)
        self.assertEqual(counts["historical_lfb_fires"], 1_267)
        self.assertEqual(counts["building_footprints"], 78)
        self.assertEqual(counts["landuse_overlap"], 11)
        self.assertEqual(counts["response_site_candidates"], 0)
        self.assertIn("not a measured fire perimeter", text)
        self.assertIn("ROUTING OFF", text)
        self.assertIn("© OpenStreetMap contributors", text)

    def test_agent_refuses_unapproved_analytical_proxy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gridguard-agent-gate-") as directory:
            output = Path(directory) / "result"
            process = subprocess.run(
                [
                    sys.executable,
                    "scripts/gridguard_agent.py",
                    "execute",
                    "--output-dir",
                    str(output),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(process.returncode, 2, process.stderr or process.stdout)
            plan = json.loads((output / "agent-plan.json").read_text(encoding="utf-8"))
            self.assertEqual(plan["status"], "awaiting_human_approval")
            self.assertEqual(plan["observations"]["data_lineage"]["status"], "passed")
            self.assertTrue(plan["gates"]["geometry_scope"]["approval_required"])
            self.assertEqual(plan["gates"]["routing"]["status"], "blocked")
            self.assertFalse((output / "summary.json").exists())

    def test_agent_executes_non_proxy_fixture_without_fabricated_approval(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gridguard-agent-run-") as directory:
            output = Path(directory) / "result"
            process = subprocess.run(
                [
                    sys.executable,
                    "scripts/gridguard_agent.py",
                    "execute",
                    "--incident",
                    "data/scenarios/synthetic-kings-cross-incident.geojson",
                    "--sites",
                    "data/scenarios/synthetic-kings-cross-response-sites.geojson",
                    "--output-dir",
                    str(output),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(process.returncode, 0, process.stderr or process.stdout)
            run = json.loads((output / "agent-run.json").read_text(encoding="utf-8"))
            self.assertEqual(run["status"], "complete")
            self.assertEqual(run["human_approval"]["decision"], "not_required")
            self.assertFalse(run["enforced_boundaries"]["route_generation_attempted"])
            self.assertEqual(run["enforced_boundaries"]["routing_status"], "disabled")
            self.assertTrue((output / "dashboard.html").is_file())


if __name__ == "__main__":
    unittest.main()
