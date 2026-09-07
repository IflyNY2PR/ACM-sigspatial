from __future__ import annotations

import hashlib
import json
import os
import unittest
from pathlib import Path

os.environ["PROJ_NETWORK"] = "OFF"

import geopandas as gpd
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ONS = DATA / "external" / "ons"
TFL = DATA / "external" / "tfl"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class P0DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ptal = pd.read_csv(
            TFL / "derived" / "london_lsoa_ptal_2023.csv",
            dtype={"LSOA21CD": "string"},
        )
        cls.boundaries = gpd.read_file(
            ONS / "derived" / "london_lsoa_2021_bgc_v5.gpkg"
        )
        cls.census = pd.read_csv(
            ONS / "derived" / "london_census_2021_vulnerability.csv",
            dtype={"LSOA21CD": "string"},
        )
        cls.lookup = pd.read_csv(
            ONS / "derived" / "lsoa11_lsoa21_london_exact_fit_v3.csv",
            dtype={"LSOA11CD": "string", "LSOA21CD": "string"},
        )
        cls.manifest = json.loads(
            (ONS / "manifest.json").read_text(encoding="utf-8")
        )
        cls.tfl_manifest = json.loads(
            (TFL / "manifest.json").read_text(encoding="utf-8")
        )

    def test_canonical_identifier_alignment(self) -> None:
        ptal_codes = set(self.ptal["LSOA21CD"])
        self.assertEqual(len(ptal_codes), 4_994)
        self.assertEqual(ptal_codes, set(self.boundaries["LSOA21CD"]))
        self.assertEqual(ptal_codes, set(self.census["LSOA21CD"]))
        self.assertEqual(ptal_codes, set(self.lookup["LSOA21CD"]))

    def test_boundary_geometry(self) -> None:
        self.assertEqual(self.boundaries.crs.to_epsg(), 27700)
        self.assertFalse(self.boundaries.geometry.isna().any())
        self.assertFalse(self.boundaries.geometry.is_empty.any())
        self.assertTrue(self.boundaries.geometry.is_valid.all())

    def test_vulnerability_values(self) -> None:
        self.assertFalse(self.census.isna().any().any())
        count_columns = [
            column
            for column in self.census.columns
            if column.endswith("_count") or column.endswith("_total")
        ]
        share_columns = [
            column for column in self.census.columns if column.endswith("_share")
        ]
        self.assertTrue((self.census[count_columns] >= 0).all().all())
        self.assertTrue(
            self.census[share_columns].apply(lambda values: values.between(0, 1)).all().all()
        )
        self.assertTrue(
            (
                self.census["children_0_14_count"]
                <= self.census["population_total"]
            ).all()
        )
        self.assertTrue(
            (self.census["disabled_count"] <= self.census["disability_population_total"]).all()
        )
        self.assertTrue(
            (self.census["no_car_households_count"] <= self.census["households_total"]).all()
        )

    def test_exact_fit_semantics(self) -> None:
        self.assertEqual(set(self.lookup["CHGIND"]), {"U", "S", "M"})
        unchanged = self.lookup[self.lookup["CHGIND"].eq("U")]
        self.assertTrue(unchanged["LSOA11CD"].eq(unchanged["LSOA21CD"]).all())
        split = self.lookup[self.lookup["CHGIND"].eq("S")]
        merged = self.lookup[self.lookup["CHGIND"].eq("M")]
        self.assertTrue(split.groupby("LSOA11CD")["LSOA21CD"].nunique().gt(1).all())
        self.assertTrue(merged.groupby("LSOA21CD")["LSOA11CD"].nunique().gt(1).all())

    def test_derived_manifest_local_checksums(self) -> None:
        checked = 0
        for entry in [
            *self.manifest.get("derived", []),
        ]:
            if "local_path" not in entry or "sha256" not in entry:
                continue
            path = ROOT / entry["local_path"]
            self.assertTrue(path.is_file(), entry["local_path"])
            self.assertEqual(sha256_file(path), entry["sha256"], entry["local_path"])
            checked += 1
        self.assertEqual(checked, 3)

    def test_original_source_checksums_when_downloads_are_available(self) -> None:
        sources = [entry for entry in self.manifest.get("sources", [])
                   if entry.get("local_path") and entry.get("sha256")]
        if any(not (ROOT / entry["local_path"]).is_file() for entry in sources):
            self.skipTest("Original ONS downloads are not bundled; raw-source revalidation requires downloading them.")
        for entry in sources:
            self.assertEqual(sha256_file(ROOT / entry["local_path"]), entry["sha256"])

    def test_known_ptal_name_typo_is_isolated(self) -> None:
        compared = self.ptal[["LSOA21CD", "LSOA21NM"]].merge(
            self.census[["LSOA21CD", "LSOA21NM"]],
            on="LSOA21CD",
            suffixes=("_ptal", "_census"),
            validate="one_to_one",
        )
        mismatches = compared[
            compared["LSOA21NM_ptal"].ne(compared["LSOA21NM_census"])
        ]
        self.assertEqual(mismatches["LSOA21CD"].tolist(), ["E01000084"])

    def test_tfl_ptal_snapshot_is_verified(self) -> None:
        derived = self.tfl_manifest["derived"]
        path = ROOT / derived["path"]
        self.assertEqual(derived["rows"], 4_994)
        self.assertEqual(sha256_file(path), derived["sha256"])
        comparison = self.tfl_manifest["quality"][
            "comparison_to_preexisting_file"
        ]
        self.assertLess(comparison["max_absolute_mean_ai_difference"], 1e-9)
        self.assertEqual(comparison["ptal_category_mismatches"], 0)


if __name__ == "__main__":
    unittest.main()
