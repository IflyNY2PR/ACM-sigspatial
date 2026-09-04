from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from scripts.validate_scenario import validate_incident, validate_sites


ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ROOT / "data" / "scenarios"


def read_json(name: str) -> dict:
    return json.loads((SCENARIOS / name).read_text(encoding="utf-8"))


class ScenarioContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.incident = read_json("synthetic-kings-cross-incident.geojson")
        self.sites = read_json("synthetic-kings-cross-response-sites.geojson")

    def test_synthetic_fixture_is_valid_but_not_actionable(self) -> None:
        incident_errors, incident_warnings = validate_incident(self.incident)
        site_errors, site_warnings, actionable = validate_sites(
            self.sites,
            incident_id=self.incident["properties"]["incident_id"],
        )
        self.assertEqual(incident_errors, [])
        self.assertEqual(site_errors, [])
        self.assertGreaterEqual(len(incident_warnings), 1)
        self.assertGreaterEqual(len(site_warnings), 2)
        self.assertEqual(actionable, 0)

    def test_observed_incident_requires_source_url(self) -> None:
        incident = copy.deepcopy(self.incident)
        incident["properties"]["scenario_kind"] = "observed"
        incident["properties"]["status"] = "confirmed"
        incident["properties"]["source"]["source_url"] = None
        errors, _ = validate_incident(incident)
        self.assertIn("observed incidents require an http(s) source_url", errors)

    def test_analytical_proxy_requires_point_and_radius(self) -> None:
        incident = copy.deepcopy(self.incident)
        incident["properties"]["geometry_basis"] = {
            "kind": "analytical_proxy",
            "source_geometry_type": "Polygon",
            "buffer_radius_m": None,
            "method": "Invalid test proxy",
        }
        errors, _ = validate_incident(incident)
        self.assertIn(
            "analytical_proxy geometry must declare a Point source geometry", errors
        )
        self.assertIn(
            "analytical_proxy geometry requires buffer_radius_m from 0 to 20000",
            errors,
        )

    def test_empty_response_sites_are_valid_and_non_actionable(self) -> None:
        sites = copy.deepcopy(self.sites)
        sites["features"] = []
        errors, warnings, actionable = validate_sites(
            sites,
            incident_id=self.incident["properties"]["incident_id"],
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("No response sites" in item for item in warnings))
        self.assertEqual(actionable, 0)

    def test_verified_open_site_with_capacity_is_actionable(self) -> None:
        sites = copy.deepcopy(self.sites)
        sites["metadata"]["scenario_kind"] = "observed"
        sites["features"] = sites["features"][:1]
        properties = sites["features"][0]["properties"]
        properties["verification_status"] = "verified"
        properties["verified_as_of"] = "2026-09-03T00:00:00Z"
        properties["opening_status"] = "open"
        properties["source_url"] = "https://example.gov.test/site/001"
        errors, _, actionable = validate_sites(
            sites,
            incident_id=self.incident["properties"]["incident_id"],
        )
        self.assertEqual(errors, [])
        self.assertEqual(actionable, 1)


if __name__ == "__main__":
    unittest.main()
