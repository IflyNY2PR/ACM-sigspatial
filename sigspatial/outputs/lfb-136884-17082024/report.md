# GridGuard scenario brief

> **Spatial scope review: the polygon below is an analytical proxy generated from an observed point, not a measured fire perimeter or spread prediction.**

Generated: 2026-09-06T11:17:44+00:00

Incident: `lfb-136884-17082024` — Historical Somerset House fire exposure-screening example

## Spatial scope

- Hazard: `fire`; status: `resolved`; source-record confidence: 1.00
- Analysis polygon: 0.196 km²; context buffer: 2,000 m
- Polygon basis: `analytical_proxy`; Euclidean 250 m buffer in EPSG:27700 around the LFB-published 50 m rounded incident point.
- Fixed BNG-aligned grid: 77 cells of 500 m × 500 m
- Intersecting boroughs: Westminster

## Exposure screening

- Building footprints: 78 intersecting features, with 60,346.1 m² of clipped area; source: OpenStreetMap context snapshot. This measures geometric exposure, not damage, occupancy, or structural risk.
- Land/surface: 11 features; source: OpenStreetMap context snapshot; excluded from composite scoring.
- OSM attribution: © OpenStreetMap contributors; licensed under ODbL 1.0.

Largest land-use overlaps:

- `natural:water`: 63,783.7 m² (32.5% of incident area)
- `leisure:park`: 2,757.8 m² (1.4% of incident area)
- `landuse:religious`: 1,904.0 m² (1.0% of incident area)
- `landuse:retail`: 892.1 m² (0.5% of incident area)
- `landuse:cemetery`: 731.7 m² (0.4% of incident area)

## Social and transport proxies

The incident polygon has positive-area intersections with 2 LSOAs; the London geography covers 69.29% of the incident area.

- Area-weighted population proxy: 582.9
- Children aged 0–14 proxy: 48.6
- Adults aged 65+ proxy: 62.0
- Disabled residents proxy: 75.4
- Households without a car proxy: 279.0
- Area-weighted PTAL accessibility index: 78.694

These counts are area-weighted screening proxies assuming a uniform distribution within each LSOA, not actual affected population counts.


## LFB historical fire context

- Effective window: 2022-08-17T11:59:27 to 2024-08-17T11:59:27 (exclusive end)
- Prior fires in the context area: 1,267; within the analysis polygon: 14
- Classes: Secondary Fire 674, Primary Fire 593
- Median first-pump attendance time: 274.0 seconds

These descriptive counts summarize historical attendance records, not future probabilities, live fire conditions, or causal risk scores.



## LSOA historical planning context

- Leakage-free window: 2021–2023, using only complete years before the incident year
- LSOAs intersecting the context area: 97
- Percentile threshold: 80%; a transparent screening flag, not a risk category

- `E01004734` Westminster 018A: 112 fires over the complete window, including 4 primary dwelling fires; annual dwelling fire rate 0.788 per 1,000 residents, London percentile 75.6%
- `E01004735` Westminster 018B: 90 fires over the complete window, including 7 primary dwelling fires; annual dwelling fire rate 1.155 per 1,000 residents, London percentile 91.6%

Raw counts, areas, and Census 2021 population denominators are retained separately; no weighted composite score is calculated here.


## Human decision review

- Response-site inputs: 0; operationally actionable: 0
- Routing status: `disabled`
- Reason: No verified, open response site with declared capacity is available.

## Warnings and limitations

- Incident polygon is an analytical proxy, not an observed hazard extent.
- No response sites were supplied; operational shelter/routing recommendations are disabled.
- LSOA historical fire percentiles are descriptive comparisons, not future probabilities or causal risk scores.
- Primary-dwelling-fire rates use Census 2021 population as a stable screening denominator; numerator and denominator years differ.
- Only 69.29% of the incident polygon intersects canonical London geography; estimates exclude the remainder.
- Historical LFB incident frequency is descriptive context, not a predicted probability or a live fire-spread signal.
- LFB incident points use published 50 m rounded coordinates; boundary-edge assignments and short distances are approximate.
- OSM buildings and tagged land/surface features reflect the retrieval-time map, not necessarily the event-date inventory; volunteered-data completeness and tagging are not guaranteed.

- This research and planning prototype is not intended for real emergency dispatch.
- Water bodies do not measure flood risk; footprints do not measure structural vulnerability; straight-line distances are not traversable routes.
- Detailed fields, layers, and data lineage are available in `analysis.gpkg`, `summary.json`, and `run-manifest.json`.
