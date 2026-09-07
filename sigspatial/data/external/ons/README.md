# ONS / Nomis P0 data

This directory documents the official 2021 geography and social-vulnerability
inputs used to prepare GridGuard. The reviewer release retains source
manifests and loads compact case extracts from `data/reviewer-demo/`; national
Census archives and full London products are optional. The canonical geography is
the set of 4,994 Greater London LSOA21 identifiers in `data/external/tfl/derived/london_lsoa_ptal_2023.csv`, including
the six City of London areas absent from Metropolitan Police crime data.

## Reproduce

For optional full-source preparation, run from the `sigspatial/` application
directory with network access:

```bash
python3 scripts/fetch_tfl_ptal.py
python3 scripts/fetch_p0_data.py
python3 -m unittest discover -s tests -p test_p0_data.py -v
```

Use `--force` only when deliberately replacing the three cached Census ZIPs.
Their expected byte sizes and SHA-256 hashes are pinned in the fetch script so
an upstream change fails closed and can be reviewed.

## Full-source outputs

The original preparation produces the files below. These full London products
are not prerequisites for the compact bundled demonstration.

| File | Rows | Purpose |
| --- | ---: | --- |
| `derived/london_lsoa_2021_bgc_v5.gpkg` | 4,994 | Canonical London LSOA21 polygons, EPSG:27700, ONS BGC 20 m generalisation |
| `derived/lsoa11_lsoa21_london_exact_fit_v3.csv` | 5,016 | Explicit 2011→2021 relationships and ONS change indicator |
| `derived/london_census_2021_vulnerability.csv` | 4,994 | Census counts and proportions for age, disability and households without a car/van |
| `manifest.json` | — | URLs, item IDs, retrieval timestamps, licences, checksums, lineage and QA results |

When full-source preparation is run, the raw directory caches the national
Nomis bulk ZIPs for TS007A, TS038 and TS045. Only their LSOA members and only
the canonical London rows enter the derived table.

## Vulnerability fields

The prepared CSV intentionally supplies no composite score. It contains:

- usual-resident total and counts/shares for ages 0–14, 65+, 75+ and 85+;
- disabled residents and residents whose activities are limited a lot;
- total households and households with no car or van;
- both Census population denominators because disclosure control can produce
  small differences between topic tables.

Any later score must expose its selected indicators, transformations and
weights for human approval. Counts should be used for estimating affected
people; proportions should be used for comparing local concentration.

## Geography caveats

`CHGIND` in the exact-fit lookup means:

- `U`: unchanged; direct comparison is possible;
- `S`: one LSOA11 split into multiple LSOA21s; aggregate the 2021 children for
  comparison, but do not copy a 2011 value to every child;
- `M`: multiple LSOA11s merged into one LSOA21; aggregate the 2011 parents;
- `X`: irregular/fragmented; a separate allocation method is required.

London has 4,659 `U` rows, 313 `S` relationships and 44 `M` relationships in
this file; there are no `X` records. During original preparation, the 2021 layer intersected 99.93% of the
local borough polygon area. The remaining 2.16 km² symmetric difference was a
boundary-vintage/generalisation difference, not missing LSOAs.

The PTAL source contains one name typo for `E01000084`
(`ZBarking and Dagenham 013D`). Codes are authoritative; derived names come
from Census 2021 and the source PTAL file is preserved unchanged.

## Licence and attribution

ONS boundary and lookup products are supplied under the Open Government
Licence v3.0. Reproductions of the boundary must include:

> Source: Office for National Statistics licensed under the Open Government
> Licence v.3.0. Contains OS data © Crown copyright and database right 2026.

Lookup and Census reproductions must credit the Office for National Statistics.
See `manifest.json` and the ONS geography licence page linked there for the
machine-readable source record and current terms.
