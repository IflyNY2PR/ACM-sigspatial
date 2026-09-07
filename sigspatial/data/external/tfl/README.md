# TfL PTAL snapshot

The original full-source `derived/london_lsoa_ptal_2023.csv` contains the 4,994 attribute rows returned
by Transport for London's public WebCAT LSOA Average PTAL 2023 FeatureServer.
Canonical geometry is kept separately in the ONS product. The reviewer release
loads the compact `data/reviewer-demo/transport-access.csv` subset and does not
require a full-source download.

Optionally reproduce or verify the full cache from the `sigspatial/`
application directory with:

```bash
python3 scripts/fetch_tfl_ptal.py
python3 scripts/fetch_tfl_ptal.py --offline
```

The source service edit timestamp, query, terms, required attribution, quality
checks and SHA-256 are in `manifest.json`. PTAL is not live service, capacity,
step-free access, or evacuation suitability.
