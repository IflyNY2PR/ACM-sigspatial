from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DemoPipelineTests(unittest.TestCase):
    def test_synthetic_demo_stops_at_route_gate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gridguard-test-") as directory:
            output = Path(directory) / "result"
            process = subprocess.run(
                [
                    sys.executable,
                    "scripts/run_scenario.py",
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
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["incident"]["scenario_kind"], "synthetic")
            self.assertEqual(summary["grid"]["cell_count"], 18)
            self.assertEqual(summary["social_and_access"]["intersecting_lsoa_count"], 12)
            self.assertEqual(
                summary["building_exposure"]["intersecting_footprint_count"], 658
            )
            self.assertEqual(
                summary["building_exposure"]["source_provenance_status"],
                "verified in data/external/osm/manifest.json",
            )
            self.assertEqual(summary["response_sites"]["routing_status"], "disabled")
            self.assertEqual(
                summary["response_sites"]["operationally_actionable_count"], 0
            )
            report = (output / "report.md").read_text(encoding="utf-8")
            self.assertIn("SYNTHETIC EXERCISE", report)
            self.assertIn("not actual affected population counts", report)
            self.assertTrue((output / "analysis.gpkg").is_file())
            self.assertTrue((output / "run-manifest.json").is_file())
            self.assertTrue((output / "dashboard.html").is_file())
            manifest = json.loads(
                (output / "run-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["schema_version"], 2)
            self.assertIn("geopandas", manifest["software"]["packages"])
            self.assertEqual(len(manifest["software"]["pipeline_files"]), 4)


if __name__ == "__main__":
    unittest.main()
