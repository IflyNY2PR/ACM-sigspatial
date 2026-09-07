# Workflow implementation audit

This document maps the intended four-stage architecture to the bundled `somerset-house-resilience-demo` case. The implementation includes deterministic spatial analysis and planning, a human decision gate, and one conversational agent with nine read tools.

## Module coverage

| Stage | Module | Implementation and inspectable output |
| --- | --- | --- |
| 1 | Target area | A fixed 1 km × 1 km area containing sixteen 250 m × 250 m cells |
| 1 | Retrieval and cleaning | Bundled published snapshots and case inputs; bounds, time, missing-value, geometry and duplicate checks |
| 1 | Soil context | Four exercise soil textures with bearing capacity, water storage and infiltration |
| 1 | Built environment | Building footprints, clipped area, estimated volume and material classes |
| 1 | Population, economy and transport | Census indicators, local housing values, TfL accessibility and road geometry |
| 2 | Spatial toolbox | Grid construction, intersections, distances, densities, area weighting and road graphs |
| 2 | Physical vulnerability | Separate fire, flood, earthquake and storm scores and a weighted physical component |
| 2 | Social and access vulnerability | Social need, evacuation resistance and rescue-access gaps |
| 2 | Composite profile | Sixteen scored cells, risk bands, leading cells and the overall area score |
| 2 | Agent interpretation | `get_spatial_context` and `get_multihazard_assessment` expose completed state |
| 3 | Human decision interface | Goal, priority place, planning style, decision maker and note |
| 3 | Decision recording | Explicit confirmation stored before response planning is enabled |
| 3–4 | Choice-dependent recomputation | Objective changes ranking; tolerance changes response thresholds and road-risk penalties |
| 4 | Response guidance | Level 1–4 threshold profiles and action templates |
| 4 | Routing and hub assignment | Hazard-weighted paths on the connected road graph; open/accessibility and capacity checks |
| 4 | Resources and facilities | Six inventory-constrained resource classes and protection actions for three critical assets |
| 4 | Visual and machine-readable outputs | Interactive map, action guide, JSON, GeoJSON, GeoPackage and hash manifest |

## Actual control flow

The browser calls a Python HTTP backend. The backend stores spatial context, assessment, approval and run metadata in isolated session state. GeoPandas and NetworkX perform the calculations. The agent reads state and evidence through allow-listed tools; it does not independently approve a decision or invoke the planner.

The stages must run in order. Missing prerequisites return a conflict response; invalid decision values return a validation error. A model-provider failure leaves deterministic results intact.

To compare a completed plan with another decision, save its outputs and use **Start over** before repeating the workflow. The fixed case supports repeated scenario choices; it is not a live-feed replanning service.

## Reference result

With **Protect people first + Somerset House + Balanced**, the documented reference produces a combined area score of 56.8, Level 3, priority block G1-2, four routes to three hubs, 361 assigned people, six resource types, three protected facilities and eight artifacts. See the [complete example](full-frontend-demo.md) for the exact route table.

## Input roles

- **Published snapshots:** London Fire Brigade history, ONS Census/LSOA, TfL accessibility and OpenStreetMap.
- **Local case inputs:** street geometry and housing values.
- **Exercise conditions:** soil, hazard intensities, hubs, capacities, inventories and critical assets.

The compact inputs included with this release support the fixed London run. Global products in the repository's optional dataset catalog are not prerequisites.

## Evaluation boundaries

The implementation supports internal consistency checks, decision comparisons and inspectable outputs. It does not establish operational outcome accuracy. The area and evidence are fixed; routing is greedy and depends on cell order; roads omit live closures and turn restrictions; soil and hazard intensity are exercise assumptions.

A disconnected graph or exhausted hub capacity can prevent a complete assignment. The current plan does not provide a dedicated unassigned-demand field, so inspect assigned totals and remaining capacity. See [data roles and limitations](data-audit.md) for the interpretation of observations and assumptions.
