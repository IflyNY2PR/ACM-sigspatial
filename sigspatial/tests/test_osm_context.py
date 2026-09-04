from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fetch_osm_context", ROOT / "scripts" / "fetch_osm_context.py"
)
assert SPEC is not None and SPEC.loader is not None
OSM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OSM)


def ring(west: float, south: float, east: float, north: float) -> list[dict[str, float]]:
    return [
        {"lon": west, "lat": south},
        {"lon": east, "lat": south},
        {"lon": east, "lat": north},
        {"lon": west, "lat": north},
        {"lon": west, "lat": south},
    ]


class OsmContextTests(unittest.TestCase):
    def test_cached_snapshot_matches_manifest(self) -> None:
        manifest = json.loads(OSM.MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(
            manifest["source"]["osm_base_timestamp_utc"],
            "2026-09-03T15:34:51Z",
        )
        self.assertEqual(manifest["quality"]["building_features"], 2_076)
        self.assertEqual(manifest["quality"]["land_surface_features"], 350)
        self.assertEqual(manifest["quality"]["invalid_building_geometries"], 0)
        self.assertEqual(manifest["quality"]["invalid_land_surface_geometries"], 0)
        self.assertIsNotNone(OSM.verify_cached())

    def test_query_covers_both_fixtures_and_required_tags(self) -> None:
        _, areas = OSM.scenario_coverage()
        query = OSM.build_query(areas)
        self.assertEqual(len(areas), 2)
        self.assertIn('way["building"]', query)
        self.assertIn('relation["landuse"]', query)
        self.assertIn("out meta geom", query)
        for area in areas:
            self.assertIn(area["scenario_id"], {item["scenario_id"] for item in areas})

    def test_closed_way_and_multipolygon_relation_are_derived(self) -> None:
        document = {
            "elements": [
                {
                    "type": "way",
                    "id": 10,
                    "version": 2,
                    "timestamp": "2026-01-01T00:00:00Z",
                    "tags": {"building": "yes", "name": "Fixture"},
                    "geometry": ring(-0.12, 51.50, -0.119, 51.501),
                },
                {
                    "type": "relation",
                    "id": 20,
                    "version": 3,
                    "timestamp": "2026-01-02T00:00:00Z",
                    "tags": {"type": "multipolygon", "landuse": "grass"},
                    "members": [
                        {
                            "type": "way",
                            "role": "outer",
                            "geometry": ring(-0.13, 51.50, -0.125, 51.505),
                        },
                        {
                            "type": "way",
                            "role": "inner",
                            "geometry": ring(-0.129, 51.501, -0.128, 51.502),
                        },
                    ],
                },
            ]
        }
        buildings, surfaces, quality = OSM.derive(document)
        self.assertEqual(len(buildings), 1)
        self.assertEqual(len(surfaces), 1)
        self.assertEqual(surfaces.iloc[0]["fclass"], "landuse:grass")
        self.assertTrue(buildings.geometry.is_valid.all())
        self.assertTrue(surfaces.geometry.is_valid.all())
        self.assertEqual(quality["skipped_non_polygon_elements"], 0)


if __name__ == "__main__":
    unittest.main()
