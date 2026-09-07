# London Fire Brigade incident data

This directory documents the pinned official inputs and privacy-minimised fire
products used to prepare GridGuard. The reviewer release retains source
manifests; it does not require the complete source workbooks or London-wide
derived files. The default workflow reads the compact historical subset in
`data/reviewer-demo/`. Machine-readable source hashes, row counts, licensing and
processing details are in `manifest.json`.
The LSOA planning-panel lineage and explicit ranking parameters are in
`planning-context-manifest.json`.

## Official source

- Publisher: London Fire Brigade via London Datastore
- Landing page: <https://data.london.gov.uk/dataset/london-fire-brigade-incident-records-em8xy>
- Licence: [UK Open Government Licence v2](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/2/)
- Snapshot reviewed: portal update of 2026-08-25, with incidents through
  2026-07
- Inputs used: the non-overlapping 2018–2023 and 2024-onwards workbooks, plus
  the official field metadata workbook

The raw resource URL is mutable. `scripts/fetch_lfb_data.py` pins the reviewed
byte lengths and SHA-256 values and stops on change.

## Full-source derived products

The following products describe the original full-data preparation. They are
optional for the reviewer release and may not be present in this directory.

- `derived/lfb_fires_2018_onwards.gpkg`, layer `fire_incidents`: records where
  `IncidentGroup == "Fire"`, represented by the published 50 m rounded BNG
  point and joined to ONS LSOA21 where the point falls within a polygon.
- `derived/lfb_fire_monthly_borough.csv`: monthly category counts and median
  first-pump attendance time by borough.
- `derived/lfb_fire_lsoa_year.csv`: annual category counts and median
  first-pump attendance time for records matched to LSOA21.
- `derived/lfb_fire_lsoa_complete_year.csv`: zero-filled 2018–2025 panel for
  every one of the 4,994 London LSOAs, including primary-dwelling-fire counts.
- `derived/lfb_lsoa_fire_planning_baseline.csv` and `.gpkg`: current 2023–2025
  descriptive baseline with raw counts, annualised density/rate, empirical
  percentiles and transparent 80th-percentile review flags.

The derivation excludes full postcode, UPRN, USRN, exact easting/northing,
latitude and longitude. `postcode_district` and the published 50 m rounded BNG
coordinate are retained. Source clock times are stored as London local time
without fabricating a UTC offset.

## Interpretation limits

- An LFB attendance point is not a fire perimeter, burn scar, smoke plume or
  evacuation zone.
- Historical frequency is not the probability of a future event.
- Percentile flags are review cues, not a risk class. No weighted composite is
  calculated, and historical replays must select only complete pre-event years
  from the annual panel.
- Pump fields, attendance times and notional costs describe operations; they
  are not a hazard-severity scale.
- The 2026 period is partial through July.
- A 50 m rounded point can change small-area assignment near a boundary.

From the `sigspatial/` application directory, regenerate source products with
`python3 scripts/fetch_lfb_data.py`, then run
`python3 scripts/build_lfb_fire_baseline.py`; use `--offline` on the fetch step
to require the cached pinned sources.
