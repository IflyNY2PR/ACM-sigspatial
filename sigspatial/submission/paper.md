# GridGuard: A Human-in-the-Loop GeoAI Agent for Multi-Hazard Urban Resilience Planning

**Authors:** [AUTHOR NAMES — REQUIRED BEFORE SUBMISSION]  
**Affiliations:** [AFFILIATIONS — REQUIRED]  
**Contact:** [CORRESPONDING EMAIL — REQUIRED]

> Transfer this content into the official OASIS 2026 paper template and apply its page and anonymity rules before submission.

## Abstract

GridGuard is a human-in-the-loop GeoAI agent that converts heterogeneous urban data into an explainable multi-hazard response plan. The system implements four connected stages: (1) spatial context construction over a 1 km × 1 km target grid; (2) physical and social vulnerability assessment for fire, flood, earthquake and storm scenarios; (3) a human decision interface for planning objective, priority asset and risk tolerance; and (4) generation of Level 1–4 actions, capacity-aware assembly-hub routes, resource allocation, critical-facility protection and an interactive map. A deterministic spatial engine produces the scores and plans, while Qwen3.8-Max uses allow-listed tools to read the current session and explain results in plain language. We demonstrate the complete workflow around Somerset House, London. The case combines London Fire Brigade history, ONS Census geography and vulnerability indicators, Transport for London accessibility, OpenStreetMap buildings and surfaces, and fixed-case road and housing inputs with declared exercise soil, hazard, hub and inventory parameters. The engine processes 540 buildings, an estimated population of 3,538.4 and 1,047 prior fires within 2 km across sixteen 250 m cells. The combined score is 56.8 (High). Under a “Protect people first / Somerset House / Balanced” human decision, GridGuard activates Level 3, ranks G1-2 first, creates four road-network routes, assigns 361 people across three hubs without exceeding capacity, allocates six resource types and creates protection actions for three critical facilities. Eight hashed artifacts make the full run inspectable and repeatable.

## 1. Motivation

Urban resilience planning requires physical, environmental and social evidence that is commonly split across incompatible files and geographic units. A planning team must also translate evidence into decisions: which locations come first, how early to escalate, where people should assemble and how limited resources should be distributed.

GridGuard addresses this end-to-end task while keeping two responsibilities distinct. A deterministic geospatial engine calculates evidence, scores, constraints and files. A language-model agent retrieves those exact session results through bounded tools and communicates them to a human decision maker. The human selects the objective and planning style before the response plan is generated.

The contributions are:

1. one reproducible 1 km grid contract spanning environmental, built, social, economic and transport context;
2. interpretable per-hazard, physical, social, evacuation and rescue-access indicators;
3. a human decision layer whose choices change cell priorities, response thresholds and route costs;
4. capacity-aware road routing, level-scaled resource allocation and critical-facility actions; and
5. a Qwen tool interface and eight-file audit package linking explanation to machine-readable results.

## 2. Four-stage workflow

![GridGuard target workflow](../workflow.png)

### 2.1 Spatial context

The fixed Somerset House target is a 1,000 m square in British National Grid coordinates, divided into a 4 × 4 array of 250 m cells. The engine clips or joins all input layers to these cells and performs bounds, time-order, missing-value, geometry-validity and duplicate-incident checks.

Each cell receives:

- soil texture, bearing capacity, water storage and infiltration;
- building count, clipped footprint area, estimated volume and material class;
- mapped surface and water proximity;
- population, age, disability, households and car availability;
- public-transport accessibility and housing-value context;
- street distance and candidate-hub distance; and
- historical fire count within the event’s preceding 24 months.

### 2.2 Multi-hazard vulnerability

Four independent physical scores are calculated on a 0–100 scale:

- **Fire:** historical fire density, building density, focal-event proximity, material factor and exercise intensity;
- **Flood:** water proximity, soil infiltration, soil water storage, impervious surface and exercise intensity;
- **Earthquake:** exercise intensity, building volume, material factor and soil bearing capacity;
- **Storm:** exercise intensity, open exposure, building density and material factor.

The physical score is the scenario-weighted mean of those hazards. Social vulnerability combines population density, children, older people, disability and households without a car. Evacuation resistance combines car availability, population, public-transport access and road distance. Rescue blind spots combine hub distance, transport access and road distance.

The cell composite is:

```text
0.55 × physical + 0.28 × social + 0.11 × evacuation + 0.06 × rescue access
```

The area score combines the population-weighted cell mean (72%) and the maximum cell (28%). All component scores remain in the output so the composite can be decomposed.

### 2.3 Human decision and optimisation

The interface asks for:

- planning objective: protect people, protect cultural assets, or maintain transport access;
- one priority asset;
- risk tolerance: cautious, balanced, or rapid;
- decision-maker name and plan note.

The objective selects a transparent priority formula. Cultural-asset mode, for example, increases the contributions of fire, economic exposure and proximity to the selected asset. Risk tolerance selects Level thresholds and a road-risk penalty. In the bundled case, the same underlying decision score produces Level 4 under Cautious and Level 3 under Rapid.

### 2.4 Response plan

Street segments become a NetworkX graph. Edge cost equals length multiplied by a risk penalty derived from the composite score of the crossed cell. Each of the first four priority cells generates an exercise demand group from its population and social score. The solver selects an open, accessible exercise hub with sufficient remaining capacity and subtracts each assignment.

Resources are allocated in priority order with a multiplier set by response level, and no allocation can exceed declared inventory. Critical facilities inherit their containing cell’s score and receive named protection actions. The result contains all four levels and marks the selected level active.

## 3. Data

### 3.1 Published observations

- **London Fire Brigade:** privacy-minimised, 50 m-rounded incident points; the analysis uses only records before the replay time. [Source](https://data.london.gov.uk/dataset/london-fire-brigade-incident-records-em8xy)
- **ONS and Nomis:** 2021 LSOA geometry, population, age, disability and vehicle availability. [ONS geography](https://www.ons.gov.uk/methodology/geography/licences), [Nomis Census](https://www.nomisweb.co.uk/census/2021/bulk)
- **Transport for London:** 2023 PTAL accessibility. [TfL open data](https://tfl.gov.uk/info-for/open-data-users/our-open-data)
- **OpenStreetMap:** building footprints and tagged land/surface polygons. [© OpenStreetMap contributors, ODbL](https://www.openstreetmap.org/copyright)

### 3.2 Fixed-case and exercise inputs

The local housing table supplies the economic indicator and the London street layer supplies route geometry. The scenario JSON declares soil values, the four hazard intensities and weights, three accessible hubs with capacities, six resource inventories and three critical facilities. Each result and manifest labels these roles, allowing a reviewer to distinguish observation, local case input and exercise assumption.

## 4. Agent architecture

The browser communicates with a dependency-light Python HTTP backend. Stage endpoints call the deterministic engine and store results in an isolated in-memory session. Qwen3.8-Max receives three workflow tools—`get_spatial_context`, `get_multihazard_assessment` and `get_response_plan`—plus lineage, artifact and legacy fire-evidence readers.

The model has no generic shell or write tool. It receives structured function results, produces a plain-language briefing and returns its tool trace to the interface. A separate human form records the planning decision, and a separate run control starts optimisation. This design makes the language model a grounded analysis and communication layer while preserving deterministic plan generation.

## 5. Demonstration results

### 5.1 Spatial and vulnerability results

| Measure | Result |
| --- | ---: |
| Grid cells | 16 |
| Buildings | 540 |
| Clipped building area | 316,904.1 m² |
| Estimated building volume | 3,334,681.6 m³ |
| Population estimate | 3,538.4 |
| Road segments loaded | 1,609 |
| Prior fires in the 2 km context | 1,047 |
| Fire mean | 51.0 |
| Flood mean | 59.4 |
| Earthquake mean | 47.5 |
| Storm mean | 55.9 |
| Combined area score | 56.8 · High |

### 5.2 Human decision and routing

The reference decision is Protect people first, Somerset House and Balanced. It produces decision score 59.0 and activates Level 3.

| Priority cell | Assigned hub | People | Network distance |
| --- | --- | ---: | ---: |
| G1-2 | North assembly hub | 91 | 427.5 m |
| G3-1 | North assembly hub | 93 | 811.0 m |
| G1-1 | East assembly hub | 98 | 1,250.5 m |
| G2-2 | South assembly hub | 79 | 835.2 m |

The North hub starts with capacity 210 and retains 26 places after its two assignments. The East and South hubs receive the remaining groups. All six resource classes remain within inventory, and the plan creates protection items for Somerset House, the Strand access corridor and the Victoria Embankment access corridor.

## 6. Outputs and verification

Every run writes:

1. a self-contained interactive dashboard;
2. the complete four-stage JSON result;
3. the response-plan JSON;
4. a readable Level 1–4 action guide;
5. vulnerability-grid GeoJSON;
6. response-route GeoJSON;
7. a ten-layer GeoPackage; and
8. a run manifest containing input and output SHA-256 values.

Automated tests verify all workflow branches, stage order, four hazards, both social-access submodels, objective-dependent priority changes, risk-tolerance-dependent level and cost changes, route count, multi-hub capacity allocation, inventory limits, critical facilities and artifact completeness. HTTP acceptance tests separately verify same-origin endpoints and downloadable session artifacts.

## 7. Scope and next steps

This submission evaluates the complete product interaction on one fixed London exercise. Flood, earthquake, storm, soil, hub and inventory values are declared scenario inputs rather than live feeds; route geometry lacks live closure and turn semantics. The architecture already separates these inputs from published observations, so authoritative hazard, facility and network services can replace them without changing the user workflow. Future work will add user-selected London areas, live scenario updates and side-by-side plan comparison.

## 8. Conclusion

GridGuard demonstrates a complete human–agent planning loop: spatial evidence becomes a decomposable multi-hazard profile; a person sets goals; deterministic optimisation produces levels, routes and allocations; and the Agent explains the result using exact session tools. The reference case is reproducible, visually inspectable and packaged with machine-verifiable provenance.
