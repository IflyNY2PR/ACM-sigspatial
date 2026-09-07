# Third-party data and attribution

This project combines MIT-licensed software with separately licensed public
datasets. The GridGuard MIT licence does **not** replace the terms below. The
machine-readable manifests contain the exact source URLs, retrieval times,
byte sizes, SHA-256 hashes and processing lineage.

## London Fire Brigade

The incident records are published by London Fire Brigade through the London
Datastore under the UK Open Government Licence v2.0.

Required attribution used by this project:

> Contains public sector information licensed under the Open Government
> Licence v2.0; source: London Fire Brigade.

- Dataset: <https://data.london.gov.uk/dataset/london-fire-brigade-incident-records-em8xy>
- Licence: <https://www.nationalarchives.gov.uk/doc/open-government-licence/version/2/>
- Manifest: `data/external/lfb/manifest.json`

## Office for National Statistics and Nomis

Census 2021 tables, statistical geography and the exact-fit lookup are sourced
from the Office for National Statistics, including delivery through Nomis,
under the Open Government Licence v3.0. The boundary product contains
Ordnance Survey intellectual property.

Required attribution used by this project:

> Source: Office for National Statistics licensed under the Open Government
> Licence v.3.0. Contains OS data © Crown copyright and database right 2026.

- Geography licences: <https://www.ons.gov.uk/methodology/geography/licences>
- OGL v3.0: <https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/>
- Manifest: `data/external/ons/manifest.json`

## Transport for London

Public Transport Accessibility Level attributes are from the TfL WebCAT LSOA
Average PTAL 2023 service and are subject to TfL WebCAT terms. The cached file
contains attributes only; canonical geometry is supplied by ONS.

Required attribution used by this project:

> Public Transport Accessibility Levels: Transport for London. LSOA names:
> Office for National Statistics.

- TfL open data: <https://tfl.gov.uk/info-for/open-data-users/our-open-data>
- WebCAT terms: <https://tfl.gov.uk/corporate/terms-and-conditions/webcat>
- Manifest: `data/external/tfl/manifest.json`

## OpenStreetMap context snapshot

The bundled building and tagged land/surface context is derived from
OpenStreetMap through the public Overpass API. OpenStreetMap data are available
under the Open Database License (ODbL) 1.0.

Required attribution:

> © OpenStreetMap contributors

- Copyright and licence: <https://www.openstreetmap.org/copyright>
- ODbL 1.0: <https://opendatacommons.org/licenses/odbl/1-0/>
- Manifest after retrieval: `data/external/osm/manifest.json`

## Local case inputs and omitted legacy layers

The original building, land-use, road, rail, station, water and borough
Shapefiles arrived without a verified upstream URL, date or licence. Full copies are
excluded from the reviewer repository. A bounded road subset and intersecting housing-table rows are included for exact reference-case reproduction in `data/reviewer-demo/`. Their provenance and unverified redistribution terms are recorded in that directory's README and manifest. The software's MIT licence does not grant rights over those inputs; their redistribution permissions still require confirmation before public publication.

The runtime can still use legacy building
and land-use geometry as an explicitly labelled local fallback when the pinned
OSM snapshot is unavailable; such fallback output must not be redistributed as
if its licence or provenance had been established.
