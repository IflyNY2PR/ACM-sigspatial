from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_release import selected_files
from check_reviewer_release import check_text_and_secrets


class ReviewerReleaseTests(unittest.TestCase):
    def check_fixture(self, name: str, content: str) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / name
            path.write_text(content, encoding="utf-8")
            return check_text_and_secrets([path], root)

    def test_english_text_passes(self) -> None:
        self.assertEqual(self.check_fixture("README.md", "# GridGuard\nTeam: flags.\n"), [])

    def test_escaped_non_english_json_fails(self) -> None:
        self.assertTrue(self.check_fixture("fixture.json", '{"label":"\\u4e2d\\u6587"}'))

    def test_non_english_filename_fails(self) -> None:
        self.assertTrue(self.check_fixture("\u4e2d.md", "English body"))

    def test_embedded_provider_secret_fails(self) -> None:
        fixture = "key=" + "nvapi-" + "x" * 40
        errors = self.check_fixture("fixture.txt", fixture)
        self.assertTrue(any("credential" in item for item in errors))
        self.assertFalse(any(fixture in item for item in errors))

    def test_machine_specific_path_fails(self) -> None:
        self.assertTrue(self.check_fixture("README.md", "/" + "Users/example/project"))

    def test_release_excludes_private_and_temporary_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for value in [".env", ".env.example", "README.md", "app/server.py", "tmp/cache.txt", "data/external/osm/raw/source.json", "outputs/agent-sessions/session/run.json", "outputs/resilience-demo/response-plan.json"]:
                path = root / value
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}", encoding="utf-8")
            names = {path.relative_to(root).as_posix() for path in selected_files(root)}
            self.assertEqual(names, {".env.example", "README.md", "app/server.py", "outputs/resilience-demo/response-plan.json"})


if __name__ == "__main__":
    unittest.main()
