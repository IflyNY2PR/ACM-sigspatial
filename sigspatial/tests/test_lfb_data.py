from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date, time
from pathlib import Path

import pandas as pd

from scripts.fetch_lfb_data import excel_date, excel_time
from scripts.validate_scenario import validate_incident, validate_sites


ROOT = Path(__file__).resolve().parents[1]
LFB = ROOT / "data" / "external" / "lfb"
FIRES = LFB / "derived" / "lfb_fires_2018_onwards.gpkg"
MONTHLY = LFB / "derived" / "lfb_fire_monthly_borough.csv"
LSOA_YEAR = LFB / "derived" / "lfb_fire_lsoa_year.csv"
SCENARIOS = ROOT / "data" / "scenarios"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class LFBDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(
            (LFB / "manifest.json").read_text(encoding="utf-8")
        )

    def test_pinned_source_and_fire_counts(self) -> None:
        quality = self.manifest["quality"]
        self.assertEqual(quality["all_incident_rows"], 1_028_973)
        self.assertEqual(quality["fire_incident_rows"], 153_723)
        self.assertEqual(quality["unique_fire_incident_numbers"], 153_723)
        self.assertEqual(quality["duplicate_fire_incident_numbers"], 0)
        self.assertEqual(quality["fire_records_with_valid_bng_point"], 153_723)
        self.assertEqual(quality["fire_records_joined_to_lsoa21"], 153_317)
        self.assertEqual(quality["fire_date_min"], "2018-01-01")
        self.assertEqual(quality["fire_date_max"], "2026-07-31")
        self.assertEqual(sum(quality["fire_class_counts"].values()), 153_723)

    def test_derived_manifest_checksums_and_sizes(self) -> None:
        for entry in self.manifest["derived"]:
            path = ROOT / entry["local_path"]
            self.assertTrue(path.is_file(), entry["local_path"])
            self.assertEqual(path.stat().st_size, entry["bytes"])
            self.assertEqual(sha256_file(path), entry["sha256"])

    def test_original_source_checksums_when_downloads_are_available(self) -> None:
        missing = [entry["local_path"] for entry in self.manifest["sources"]
                   if not (ROOT / entry["local_path"]).is_file()]
        if missing:
            self.skipTest("Original LFB downloads are not bundled; raw-source revalidation requires downloading them.")
        for entry in self.manifest["sources"]:
            path = ROOT / entry["local_path"]
            self.assertEqual(path.stat().st_size, entry["bytes"])
            self.assertEqual(sha256_file(path), entry["sha256"])

    def test_derived_aggregates_conserve_incident_counts(self) -> None:
        monthly = pd.read_csv(MONTHLY)
        self.assertEqual(int(monthly["total_fire_incidents"].sum()), 153_723)
        categories = [
            "primary_fire_incidents",
            "secondary_fire_incidents",
            "chimney_fire_incidents",
            "other_fire_incidents",
        ]
        self.assertEqual(int(monthly[categories].sum().sum()), 153_723)
        lsoa_year = pd.read_csv(LSOA_YEAR)
        self.assertEqual(int(lsoa_year["total_fire_incidents"].sum()), 153_317)

    def test_spatial_product_is_privacy_minimised(self) -> None:
        with closing(sqlite3.connect(FIRES)) as connection:
            count = connection.execute(
                "select count(*) from fire_incidents"
            ).fetchone()[0]
            columns = {
                row[1]
                for row in connection.execute(
                    "pragma table_info(fire_incidents)"
                ).fetchall()
            }
            somerset = connection.execute(
                "select fire_class, property_type, borough_name, calls_received "
                "from fire_incidents where incident_number = ?",
                ("136884-17082024",),
            ).fetchone()
        self.assertEqual(count, 153_723)
        self.assertFalse(
            {"postcode_full", "uprn", "usrn", "easting_m", "northing_m"}
            & columns
        )
        self.assertEqual(somerset, ("Primary Fire", "Art Gallery", "Westminster", 32))

    def test_excel_serial_conversion(self) -> None:
        self.assertEqual(excel_date("45292"), date(2024, 1, 1))
        self.assertEqual(excel_time("0.5"), time(12, 0, 0))

    def test_observed_proxy_scenario_contract(self) -> None:
        incident = json.loads(
            (SCENARIOS / "observed-lfb-somerset-house-fire.geojson").read_text(
                encoding="utf-8"
            )
        )
        sites = json.loads(
            (
                SCENARIOS
                / "observed-lfb-somerset-house-no-response-sites.geojson"
            ).read_text(encoding="utf-8")
        )
        incident_errors, incident_warnings = validate_incident(incident)
        site_errors, site_warnings, actionable = validate_sites(
            sites, incident_id=incident["properties"]["incident_id"]
        )
        self.assertEqual(incident_errors, [])
        self.assertEqual(site_errors, [])
        self.assertTrue(any("analytical proxy" in item for item in incident_warnings))
        self.assertTrue(any("No response sites" in item for item in site_warnings))
        self.assertEqual(actionable, 0)


class LFBPipelineTests(unittest.TestCase):
    def test_historical_fire_context_and_route_gate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gridguard-lfb-test-") as directory:
            output = Path(directory) / "result"
            process = subprocess.run(
                [
                    sys.executable,
                    "scripts/run_scenario.py",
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
            self.assertEqual(summary["incident"]["hazard_type"], "fire")
            self.assertEqual(
                summary["incident"]["geometry_basis"]["kind"], "analytical_proxy"
            )
            self.assertEqual(summary["fire_history"]["prior_fire_count_in_context"], 1267)
            self.assertEqual(
                summary["fire_history"]["prior_fire_count_in_analysis_polygon"], 14
            )
            self.assertEqual(summary["response_sites"]["routing_status"], "disabled")
            planning = summary["social_and_access"][
                "historical_fire_planning_context"
            ]
            self.assertEqual(
                (planning["start_year"], planning["end_year"]), (2021, 2023)
            )
            self.assertEqual(planning["context_lsoa_count"], 97)
            report = (output / "report.md").read_text(encoding="utf-8")
            self.assertIn("not a measured fire perimeter or spread prediction", report)
            self.assertIn("not future probabilities", report)
            self.assertIn("Leakage-free window: 2021–2023", report)
            self.assertTrue((output / "dashboard.html").is_file())


if __name__ == "__main__":
    unittest.main()
