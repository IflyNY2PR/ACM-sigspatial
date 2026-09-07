#!/usr/bin/env python3
"""Check reviewer-facing language, credential hygiene, and bundled-data integrity."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build_release import TEXT_SUFFIXES, selected_files

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002fa1f]")
SECRET = re.compile(rb"(?:sk-(?:ws|sp)-|nvapi-|sk-proj-)[A-Za-z0-9._-]{32,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")


def check_text_and_secrets(paths: list[Path], root: Path) -> list[str]:
    errors = []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        if HAN.search(relative):
            errors.append(f"Non-English filename: {relative}")
        if path.is_symlink():
            errors.append(f"Symlink is not portable: {relative}")
            continue
        if path.stat().st_size >= 100 * 1024 * 1024:
            errors.append(f"File exceeds standard GitHub limit: {relative}")
        content = path.read_bytes()
        if SECRET.search(content):
            errors.append(f"Possible embedded credential: {relative}")
        if path.suffix in TEXT_SUFFIXES or path.name in {"Makefile", "LICENSE", ".env.example", ".gitignore", ".gitattributes"}:
            try:
                value = content.decode("utf-8")
                if path.suffix in {".json", ".geojson"}:
                    value = json.dumps(json.loads(value), ensure_ascii=False)
                if HAN.search(value):
                    errors.append(f"Non-English text: {relative}")
                if ("/" + "Users/") in value or re.search(r"(?<![:/])/" + r"home/[^/\s]+/", value):
                    errors.append(f"Developer-machine path: {relative}")
            except (UnicodeDecodeError, json.JSONDecodeError):
                errors.append(f"Invalid text encoding or JSON: {relative}")
    return errors


def main() -> int:
    from app.agent_runtime import GridGuardTools
    paths = selected_files()
    errors = check_text_and_secrets(paths, ROOT)
    catalog_files = []
    repository = ROOT.parent
    if (repository / "dataset").is_dir():
        catalog_files = [path for path in (repository / "dataset").rglob("*") if path.is_file() and path.name != ".DS_Store" and "__pycache__" not in path.parts]
        catalog_files += [repository / name for name in ("README.md", ".gitignore", ".gitattributes") if (repository / name).is_file()]
        catalog_files += [path for path in (repository / ".github").rglob("*") if path.is_file()]
        errors += check_text_and_secrets(catalog_files, repository)
    lineage = GridGuardTools().verify_lineage()
    if lineage["status"] != "passed":
        errors.append("Bundled data integrity verification failed")
    result = {"status": "passed" if not errors else "failed", "files_scanned": len(paths) + len(catalog_files), "language_policy": "English authored text and filenames; JSON escapes are decoded before scanning. Original binary data are not translated.", "errors": errors, "lineage": lineage}
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
