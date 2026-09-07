# OpenStreetMap demo context

This directory retains source metadata and a small Overpass snapshot for the
Somerset House and King's Cross fixture areas, not a London-wide extract.
The complete reviewer workflow reads the compact building and surface subset
in `data/reviewer-demo/osm-context.gpkg`. A fresh network download is optional.

From the `sigspatial/` application directory, source preparation uses:

```bash
# Reuse and verify an existing cache; no network request when complete.
python3 scripts/fetch_osm_context.py --offline

# Deliberately replace it with a new mutable OSM snapshot.
python3 scripts/fetch_osm_context.py --refresh
```

The runner selects the derived layers only when their query-coverage polygons
fully contain the incident geometry. Otherwise it emits an explicit legacy
fallback warning.

OpenStreetMap data are © OpenStreetMap contributors and made available under
the Open Database License (ODbL): <https://www.openstreetmap.org/copyright>.
The snapshot describes the map at retrieval time, not necessarily the 2024
event-date inventory; completeness, tagging and positional accuracy are not
guaranteed.
