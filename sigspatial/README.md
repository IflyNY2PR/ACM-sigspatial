# GridGuard

**Team: flags.** GridGuard is a human-in-the-loop GeoAI application for exploring local hazards and generating resilience response plans, developed for the [OASIS 2026 challenge](https://rsvp.withgoogle.com/events/oasis-2026/). The bundled Somerset House case connects local evidence, four hazard assessments, a human decision and an inspectable response plan.

## Quickstart

Run these commands from this `sigspatial/` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/run_resilience_demo.py
python3 app/server.py
```

Open <http://127.0.0.1:8765>. The compact bundled inputs support the entire demonstration without large downloads. An API key is optional for spatial computation, assessment and planning; it is required for AI explanations and chat.

Follow the [operator guide](docs/operator-guide.md) or the [complete example](docs/full-frontend-demo.md). The reference map is in [outputs/resilience-demo/dashboard.html](outputs/resilience-demo/dashboard.html); it can also be opened through **Open result map** in the application.

## Four-stage workflow

1. **Prepare area data:** build a 1 km × 1 km target area with sixteen 250 m × 250 m cells. Join soil assumptions, buildings, materials, population, housing value, transport and fire history.
2. **Run the assessment:** calculate fire, flood, earthquake and storm scores, plus physical vulnerability, social need, evacuation difficulty and rescue-access gaps.
3. **Confirm parameters:** record the user's objective, priority place, planning style, name and note.
4. **Generate outputs:** rank cells, choose Level 1–4, compute capacity-aware road routes, assign hubs and resources, and create facility protection actions and an interactive map.

The [workflow audit](docs/workflow-audit.md) maps the intended architecture to implemented modules.

## Reference case

Use **Protect people first**, **Somerset House** and **Balanced**.

| Result | Reference value |
| --- | ---: |
| Grid cells | 16 |
| Building footprints | 540 |
| Estimated population | 3,538.4 |
| Historical fires within 2 km | 1,047 |
| Combined area score | 56.8 · High |
| Response level | 3 |
| Routes / hubs | 4 / 3 |
| Assigned people | 361 |
| Resource types / protected facilities | 6 / 3 |
| Output files | 8 |

Two routes assign 184 people to the North hub, which has capacity 210. The other groups are assigned to East and South. The complete route table and comparison procedure are in the [frontend example](docs/full-frontend-demo.md).

## Optional model API for chat

GridGuard supports configurable language models through OpenAI-compatible APIs. Users can choose their own compatible provider and model. Alibaba Cloud / Qwen is the default configuration; NVIDIA NIM and custom compatible endpoints are also supported.

For the default Qwen configuration, set these variables in the same terminal before starting the server:

```bash
export GRIDGUARD_PROVIDER=qwen
export QWEN_API_KEY="YOUR_API_KEY"
export QWEN_BASE_URL="https://YOUR_WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
export QWEN_MODEL="qwen3.8-max"
python3 app/server.py
```

Choose an endpoint and model available to your account. If the provider is unavailable, computed stage results and generated files remain available.

Users can use another model API through the `openai-compatible` provider:

```bash
export GRIDGUARD_PROVIDER=openai-compatible
export PROVIDER_API_KEY="YOUR_API_KEY"
export PROVIDER_BASE_URL="https://YOUR_PROVIDER_HOST/v1"
export PROVIDER_MODEL="YOUR_MODEL_ID"
python3 app/server.py
```

Use the provider's HTTPS API base URL, without `/chat/completions`. The endpoint
must support OpenAI-compatible Chat Completions, bearer authentication, and
function calling (`tools` and `tool_choice`), including the request parameters
`temperature` and `max_tokens`. APIs with a different protocol require an adapter.
You can also pass `--provider openai-compatible --base-url URL --model MODEL`;
the key stays in the server environment. Qwen remains the default, and NVIDIA
remains available with `--provider nvidia` and `NVIDIA_API_KEY` / `NVIDIA_MODEL`.
Model explanations may vary; spatial calculations and plans use the same local
workflow regardless of the selected model.

The agent uses nine allow-listed read tools:

`get_spatial_context`, `get_multihazard_assessment`, `get_response_plan`, `get_incident_overview`, `get_fire_exposure_profile`, `inspect_evidence`, `get_agent_status`, `verify_data_lineage`, and `list_evidence_artifacts`.

GeoPandas and NetworkX calculate all spatial numbers and plans. The agent retrieves exact state and explains it; the human-facing stage endpoints record decisions and execute the workflow. See [runtime and API details](docs/interactive-agent.md).

## Output package

| File | Contents |
| --- | --- |
| `dashboard.html` | Interactive map with risks, routes, hubs and facilities |
| `workflow-result.json` | Complete four-stage result |
| `response-plan.json` | Decision, levels, routes, capacity, resources and facilities |
| `action-guide.md` | Readable plan and Level 1–4 actions |
| `vulnerability-grid.geojson` | Scored grid cells |
| `response-routes.geojson` | Road-network route geometries |
| `analysis.gpkg` | Ten GIS layers |
| `run-manifest.json` | Input/output metadata and SHA-256 hashes |

The command-line reference is saved in `outputs/resilience-demo/`. Browser runs write to `outputs/agent-sessions/<session_id>/`. **Start over** resets the active workflow so you can compare a new decision.

## Data roles

Published LFB, ONS, TfL and OSM snapshots supply historical fire, population, accessibility, building and land-surface evidence. The street network and housing table are local case inputs. Soil, hazard intensities, hubs, capacities, resources and critical assets are declared exercise conditions in `data/scenarios/somerset-house-resilience-demo.json`.

See [data documentation](docs/data-audit.md) and [third-party attribution](THIRD_PARTY_DATA.md). The separate [global dataset catalog](../dataset/README.md) is optional background and is not used as a prerequisite by the bundled run.

## Project map

| Path | Purpose |
| --- | --- |
| `app/resilience_workflow.py` | Deterministic spatial assessment and planning |
| `app/agent_runtime.py` | Provider adapter, tool loop and session state |
| `app/server.py` | HTTP API and artifact delivery |
| `app/static/` | Four-stage browser interface and built-in guide |
| `scripts/run_resilience_demo.py` | Reproducible reference runner |
| `data/` | Bundled demo evidence and scenario configuration |
| `docs/` | English operator, architecture and data documentation |
| `tests/` | Automated checks |
| `outputs/resilience-demo/` | Reference result with map and response plan |

## Local checks

Python 3.11 or newer is required. From this directory:

```bash
python3 scripts/run_resilience_demo.py
python3 -m unittest discover -s tests -v
python3 scripts/check_reviewer_release.py
```

With Node.js installed, `make verify` also checks frontend JavaScript syntax. `make release` builds a reproducible source-and-evidence ZIP under `dist/`. Three raw-source revalidation tests are explicitly skipped when original downloads are absent; checks of the bundled inputs still run. GitHub Actions runs the same validation on Linux without a provider key.

With a running server and a model API configured, the provider smoke check is:

```bash
python3 scripts/smoke_resilience_workflow.py
```

The software is MIT-licensed. Third-party datasets retain their own terms.
