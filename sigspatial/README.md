# GridGuard

GridGuard is a human-in-the-loop GeoAI resilience-planning agent for the [OASIS 2026 challenge](https://rsvp.withgoogle.com/events/oasis-2026/). It turns place data, four hazard scenarios and a human planning decision into an interactive response package.

The bundled Somerset House case now runs the complete product workflow:

1. prepare a 1 km × 1 km target area and 16 grid cells;
2. combine soil, buildings, materials, people, economy, transport and fire history;
3. score fire, flood, earthquake, storm, social vulnerability, evacuation difficulty and rescue-access gaps;
4. accept a human goal, priority asset and risk tolerance;
5. generate a Level 1–4 response, capacity-aware hub routes, resource allocation, critical-facility actions and an interactive map.

## Quick start

Install the Python dependencies and build the complete reference case:

```bash
cd /Users/goffy/Desktop/sigspatial
python3 -m pip install -r requirements.txt
python3 scripts/run_resilience_demo.py
```

The command writes the validated result to `outputs/resilience-demo/`.

To run the web Agent with Qwen3.8-Max:

```bash
export GRIDGUARD_PROVIDER=qwen
export QWEN_API_KEY="your-workspace-key"
export QWEN_BASE_URL="https://YOUR_WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
export QWEN_MODEL="qwen3.8-max"
python3 app/server.py
```

Open <http://127.0.0.1:8765> and follow the four numbered buttons.

## Complete reference result

The default decision is:

- goal: Protect people first;
- priority place: Somerset House;
- planning style: Balanced;
- decision maker: Demo Reviewer.

It produces:

| Result | Value |
| --- | ---: |
| Target grid | 16 × 250 m cells |
| Buildings | 540 |
| Population estimate | 3,538.4 |
| Historical fires in 2 km | 1,047 |
| Combined area score | 56.8 · High |
| Active response | Level 3 |
| Hub routes | 4 |
| People assigned | 361 |
| Resource types | 6 |
| Critical facilities | 3 |
| Output artifacts | 8 |

The North hub capacity is limited to 210 people. After two assignments use 184 places, the route planner sends the remaining priority groups to the East and South hubs. This demonstrates capacity-aware assignment rather than nearest-point drawing.

## Four-stage frontend

### 1. Spatial context

`Prepare area data` reads and cleans the fixed case, creates the 1 km grid and calculates soil, building, population, economic and transport fields per cell.

### 2. Exposure assessment

`Run the assessment` creates independent physical and social indicators plus one explainable composite profile. The Qwen Agent calls `get_spatial_context` and `get_multihazard_assessment` to explain the exact result.

### 3. Human decision

The user chooses:

- `protect_people`, `protect_cultural_assets` or `maintain_transport_access`;
- one priority facility;
- `cautious`, `balanced` or `rapid` planning.

Those choices change grid ranking, response thresholds and the route risk penalty.

### 4. Response plan

`Generate outputs` creates all four response levels, activates the selected level, searches the street graph, checks hub capacity, allocates resources and builds the visual terminal. The Agent can then call `get_response_plan` and `list_evidence_artifacts` for a final briefing.

The result map automatically fits the grid, every generated route, all hubs and critical assets with 8% padding. It includes roads, the River Thames, place names, a north arrow, a dynamic scale, explicit risk bands, a highlighted priority cell, four coloured directional routes, independent layer switches, feature details, pan, zoom and reset.

## Output package

Each completed run contains:

- `dashboard.html` — self-contained interactive SVG map;
- `workflow-result.json` — all four stages in one document;
- `response-plan.json` — decision, levels, routes, hubs, resources and facilities;
- `action-guide.md` — readable active plan;
- `vulnerability-grid.geojson` — 16 scored cells;
- `response-routes.geojson` — generated network routes;
- `analysis.gpkg` — ten GIS layers;
- `run-manifest.json` — input/output sizes and SHA-256 hashes.

Web sessions write to `outputs/agent-sessions/<session_id>/`. The ready-made result is available at `outputs/resilience-demo/`.

## Data roles

| Input | Use in the demo |
| --- | --- |
| London Fire Brigade records | Published fire history |
| ONS Census 2021 and LSOA | Population and social indicators |
| TfL PTAL | Public-transport accessibility |
| OpenStreetMap | Building footprints and land surfaces |
| Local London road layer | Geometry graph for exercise routing |
| Local housing table | Economic exposure indicator |
| `somerset-house-resilience-demo.json` | Exercise soil, hazard intensity, hubs, capacity, resources and protected places |

OSM output retains the required © OpenStreetMap contributors attribution. Source and derived manifests remain under `data/external/`.

## Agent architecture

```text
Browser
  ├─ stage 1/2/4 deterministic workflow calls ─► Python backend ─► spatial engine
  ├─ stage 3 human decision ───────────────────► session state
  └─ questions ─► Qwen3.8-Max ─► allow-listed read tools ─► current session results
```

The Agent tools are:

- `get_spatial_context`;
- `get_multihazard_assessment`;
- `get_response_plan`;
- `get_incident_overview`;
- `get_fire_exposure_profile`;
- `inspect_evidence`;
- `get_agent_status`;
- `verify_data_lineage`;
- `list_evidence_artifacts`.

## HTTP API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Provider/model readiness |
| GET | `/api/session?session_id=…` | Four-stage session state |
| GET | `/api/workflow/options` | Human-decision choices |
| POST | `/api/workflow/context` | Run stage 1 |
| POST | `/api/workflow/assess` | Run stage 2 |
| POST | `/api/approve` | Save stage 3 choices |
| POST | `/api/workflow/run` | Run stage 4 |
| POST | `/api/chat` | Run the Agent tool loop |
| POST | `/api/reset` | Start the workflow again |
| GET | `/runs/<session_id>/<artifact>` | Open one generated session artifact |

## Verification

```bash
python3 -m unittest discover -s tests -v
make frontend-check
```

The tests cover data contracts, the legacy fire pipeline, provider tool calls, session isolation, the four workflow stages, four hazard scores, decision-dependent response levels, capacity-aware routes, resource allocation, critical facilities and all eight output artifacts.

With the web server and Qwen configured, run the real-provider check:

```bash
python3 scripts/smoke_resilience_workflow.py
```

## Project map

- `app/resilience_workflow.py` — complete deterministic workflow engine;
- `app/agent_runtime.py` — Qwen provider, tools and per-session state;
- `app/server.py` — same-origin HTTP API and artifact serving;
- `app/static/` — four-step frontend and built-in guide;
- `scripts/run_resilience_demo.py` — reproducible reference-case runner;
- `data/scenarios/somerset-house-resilience-demo.json` — scenario, decision choices and exercise resources;
- `tests/test_resilience_workflow.py` — full-workflow acceptance tests;
- `docs/operator-guide.zh-CN.md` — complete Chinese operating manual;
- `docs/full-frontend-demo.zh-CN.md` — exact end-to-end demonstration;
- `docs/workflow-gap-audit.zh-CN.md` — module-by-module completion audit.

The original fire-only evidence pipeline remains available through `scripts/run_scenario.py` and its existing tests.
