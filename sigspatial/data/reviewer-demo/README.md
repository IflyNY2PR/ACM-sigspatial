# Bundled reference-case inputs

These compact snapshots reproduce the four-stage Somerset House case from the
original project inputs. They contain selected observations and original
geometry coordinates, with no invented records or resampling. The workflow
loads them directly from a clean checkout and requires no private desktop data.

The target is the 1 km square centred at British National Grid coordinates
530750 E, 180750 N. The street graph includes the target plus an 800 m margin.
Historical fires are restricted to the 2 km context and the 24 months before
17 August 2024 at 11:59:27 local time; the replay incident is excluded. LSOA,
census, accessibility and housing rows cover statistical areas intersecting the
target. Building and land-surface geometries are selected by intersection and
are not clipped. These subsets are specific to this area and historical window.

| File | Role |
| --- | --- |
| `osm-context.gpkg` | Published OSM building footprints and land/water surfaces |
| `lsoa-boundaries.gpkg` | Published ONS LSOA 2021 geometry |
| `census.csv` | Published ONS population and social indicators |
| `transport-access.csv` | Published TfL public transport accessibility |
| `historical-fires.gpkg` | Published LFB fire observations before the replay event |
| `street-network.*` | Geometry subset of the project's local street-network input |
| `housing.csv` | Local housing-table rows and the March 2023 value field |
| `manifest.json` | Source paths, source and subset hashes, selections and record counts |

The original source and redistribution terms for the local street network and
housing table have not been independently verified. Their presence records the
inputs used in this case; the repository's MIT code licence does not grant
rights to these datasets. Published-source attribution and terms are recorded
in the corresponding `data/external/` manifests. Soil, material mappings,
hazard intensities, shelters, resources and response demand remain exercise
assumptions, as described in `data/scenarios/somerset-house-resilience-demo.json`
and the workflow code.

To rebuild these subsets from a full project data checkout:

```sh
python scripts/prepare_reviewer_data.py --source-root /path/to/full-data-checkout
```

The original files are read-only inputs to that command. A normal reviewer run
does not need to rebuild or download them:

```sh
python scripts/run_resilience_demo.py
```

The default people-first, balanced reference decision produces an overall
assessment score of 56.8, response Level 3, four routes and 361 assigned people.
Other objectives and tolerance settings reuse the same observed inputs. For a
different target area or historical window, provide appropriately scoped full
inputs and rebuild the snapshots before running the workflow.
