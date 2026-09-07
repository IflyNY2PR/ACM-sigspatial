# Reviewer release validation

Validation date: 6 September 2026. Team: flags.

## Executed checks

- 75 unit and integration tests: 72 passed, no failures, three explicitly skipped original-download revalidation tests. All four HTTP integration tests executed successfully.
- The skipped checks require the original LFB workbooks, ONS archives and OSM Overpass JSON. Their original provenance manifests remain unchanged. These downloads are not required for the bundled reference run.
- Six manifests verify 24 available data files; seven omitted source files are reported separately and are not counted as checksum-verified.
- Full four-stage reference reproduction from the compact case snapshots matches the original data pipeline: 16 cells, 540 buildings, combined score 56.8, Level 3, four routes and 361 assigned people.
- Bundled and original workflow inputs were compared for values, geometry and feature order. Assessment values and route metrics match.
- Frontend JavaScript syntax, Markdown links, English text/filenames, decoded JSON text, local developer paths and credential-like patterns were checked. GeoPackage text columns and the supplied four-page PDF were also inspected for non-English text.

## Scope

Live model API calls (Qwen, NVIDIA, or a configured compatible provider) require the reviewer's own provider credentials; no credentials are shipped. Automated HTTP tests exercise the application and controlled provider responses, not current availability of a paid model endpoint.

The published-data manifests retain their original source URLs, timestamps and hashes. Compact local street and housing inputs have not had their redistribution permissions established; consult `THIRD_PARTY_DATA.md` before public publication. The MIT licence applies only to the software.

The supplied final PDF is preserved unchanged. The editable companion manuscript predates the team's final PDF edits.

## Recheck

From `sigspatial/`, with Python dependencies and Node.js installed:

```bash
make verify
```

The language/credential and integrity check alone is:

```bash
python3 scripts/check_reviewer_release.py
```
