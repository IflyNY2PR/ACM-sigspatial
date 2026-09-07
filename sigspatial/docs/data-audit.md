# Data inventory and interpretation

The reviewer release includes compact evidence for the Somerset House, London demonstration. Run the default case directly; downloading full London or global products is not a setup requirement.

## Bundled case geometry

The target is a 1,000 m square in British National Grid, EPSG:27700, divided into sixteen 250 m cells. A 2 km context supplies the pre-event fire history; the road context extends beyond the target so routes can reach off-grid hubs.

The historical incident is the Somerset House fire on 17 August 2024. The published incident position is a rounded point. The complete resilience case is a declared multi-hazard planning exercise around that location.

## Input groups

| Input | Role | Use |
| --- | --- | --- |
| LFB incident records | Published historical snapshot | Pre-event fire counts and spatial context |
| ONS Census 2021 and LSOA boundaries | Published population and statistical geography | Population, age, disability and household indicators |
| TfL public-transport accessibility | Published accessibility snapshot | Area-level access indicators |
| OpenStreetMap buildings and surfaces | Published volunteered geographic snapshot | Footprints, surface context and water proximity |
| London street network | Local case input | Road-geometry graph |
| Housing value table | Local case input | Economic exposure proxy |
| Scenario JSON | Exercise assumptions | Soil, hazard intensity, hubs, capacity, inventories and assets |

Source documentation and manifests are retained under `data/external/`. See [third-party attribution](../THIRD_PARTY_DATA.md) for dataset terms. The source snapshots, derived files and compact case extracts have different roles; their labels and provenance should be read together.

## Spatial and temporal processing

- Analysis uses EPSG:27700 for metre-based intersections, distances and areas; web/export geometry is transformed as required.
- Building footprints are clipped to the target. Volume and material class are estimates derived from building type.
- Census indicators are joined to 2021 LSOA geography and transferred to cells using area weights.
- Fire history covers the 24 months before the scenario time. The focal incident is excluded from its own history.
- Street endpoints form a graph. Routing uses its largest connected component and snaps origins and hubs to graph nodes.
- Published snapshots, local case inputs and exercise assumptions remain identified in context and manifest outputs.

Acquisition helpers are retained for source refresh and provenance inspection. They are optional and may require network access, larger storage and source-specific dependencies. They are not part of the default reviewer quickstart.

## Derived assessment

The four physical hazard scores are fire, flood, earthquake and storm. The composite cell score weights physical vulnerability by 0.55, social vulnerability by 0.28, evacuation resistance by 0.11 and rescue-access gaps by 0.06.

The numerical weights and exercise conditions are visible assumptions. The area score combines a population-weighted mean with the highest cell score. A person's goal, selected asset and planning style then affect priority ranking, response thresholds and route cost.

## Optional global dataset catalog

The repository-level `dataset/` directory preserves separate research background:

- global NPP-VIIRS-like nighttime-light archives for 2020 and 2021;
- SoilGrids source metadata and an area-of-interest download helper;
- World Settlement Footprint 3D source metadata and download helpers;
- Global Gravity-based Groundwater Product metadata and download helper;
- previews and machine-readable descriptions.

These products are not automatically used by the London demo. Original source archives retain their original files and Git LFS tracking. The demonstration's soil layer is exercise configuration, not a derived SoilGrids claim.

## Interpretation and remaining gaps

The outputs support a fixed planning exercise. Historical fire counts do not express future fire probabilities. Area-weighted population is an estimate, not an observed headcount. Building area, inferred material and volume do not establish structural condition. Accessibility indices do not provide live service status.

Exercise hubs, capacities, resource inventory and facility actions do not represent verified operational availability. The road graph does not model live closures, turn restrictions or every accessibility constraint. Greedy assignment can depend on cell order, and a dedicated unassigned-demand field is not yet part of the response plan.

A useful review therefore checks source roles, capacity residuals, resource totals, alternative decisions and the machine-readable outputs alongside the map.

## Inspect a completed run

Read these files in `outputs/resilience-demo/`, or in the active session's output directory:

| Artifact | Review question |
| --- | --- |
| `workflow-result.json` | Are context, assessment and decision consistent? |
| `response-plan.json` | Do ranks, routes, capacities, resources and actions match the selected goal? |
| `vulnerability-grid.geojson` | Are all sixteen cells present with the component scores? |
| `response-routes.geojson` | Do route destinations, people and distances match the plan? |
| `analysis.gpkg` | Are all ten analysis layers available? |
| `run-manifest.json` | Which inputs and outputs are recorded, and do their hashes match? |

Hashes describe package integrity; timestamps can make separate runs byte-different even when spatial results are the same.
