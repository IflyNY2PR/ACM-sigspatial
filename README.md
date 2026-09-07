# GridGuard — flags

GridGuard is a human-in-the-loop GeoAI application for exploring local hazards and generating resilience response plans. It was developed for the [OASIS 2026 Student Challenge](https://rsvp.withgoogle.com/events/oasis-2026/). The complete Somerset House, London demonstration turns local spatial evidence and a human planning decision into multi-hazard scores, response levels, road routes, hub assignments, resources and an interactive map.

## Quickstart

From the repository root, run:

```bash
cd sigspatial
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/run_resilience_demo.py
python3 app/server.py
```

Open <http://127.0.0.1:8765> and follow the four numbered buttons. The bundled demonstration includes the compact spatial inputs needed for a complete run; no large dataset downloads are required. The four deterministic stages work without an AI API key. A configured model API key enables the agent's explanations and chat.

## Guides and examples

- [Operator guide](sigspatial/docs/operator-guide.md): exact frontend instructions, controls and troubleshooting.
- [Complete frontend example](sigspatial/docs/full-frontend-demo.md): one decision and its expected outputs.
- [Application README](sigspatial/README.md): architecture, API and repository layout.
- [Final four-page paper](sigspatial/submission/GridGuard.pdf) and [editable manuscript and architecture figures](sigspatial/submission/README.md).
- [Reference result map](sigspatial/outputs/resilience-demo/dashboard.html): download or open locally; GitHub does not execute HTML.
- [Reference response plan](sigspatial/outputs/resilience-demo/response-plan.json) and [action guide](sigspatial/outputs/resilience-demo/action-guide.md).
- [Workflow coverage](sigspatial/docs/workflow-audit.md) and [data roles](sigspatial/docs/data-audit.md).
- [Validation record](sigspatial/docs/reviewer-validation.md): executed tests, reproduction checks and verification scope.

The reference decision, **Protect people first + Somerset House + Balanced**, produces **Level 3**, four routes, 361 assigned people, six resource types, three protected facilities and eight result files.

## Agent and human responsibilities

The browser runs four backend stages: prepare spatial context, assess vulnerability, record the human decision, and generate the response package. GeoPandas and NetworkX perform the spatial calculations. The agent uses nine read-only tools to explain the current session and its evidence. The user chooses the objective, priority place and planning style.

GridGuard supports configurable language models through OpenAI-compatible APIs. Users can use their preferred compatible provider and model; Alibaba Cloud / Qwen is the default configuration, and NVIDIA NIM is also supported.

To enable chat with another provider, configure the server environment before starting it:

```bash
export GRIDGUARD_PROVIDER=openai-compatible
export PROVIDER_API_KEY="YOUR_API_KEY"
export PROVIDER_BASE_URL="https://YOUR_PROVIDER_HOST/v1"
export PROVIDER_MODEL="YOUR_MODEL_ID"
python3 app/server.py
```

Use an HTTPS endpoint and model enabled for your own provider account. The API must support Chat Completions with function calling, bearer authentication, and the `temperature` and `max_tokens` parameters. Set the base URL without `/chat/completions`. Keys belong in the server environment. See the [provider setup instructions](sigspatial/README.md#optional-model-api-for-chat) for Qwen, NVIDIA and custom configuration.

## Repository layout

| Directory | Contents |
| --- | --- |
| `sigspatial/` | Runnable application, compact case data, documentation, tests and reference outputs |
| `dataset/` | Optional background dataset catalogs, previews, download helpers and retained source archives |

The global nighttime-light, soil, building and groundwater products under [dataset](dataset/README.md) are optional research background. They are not prerequisites for the London demo. Existing source ZIP archives and their Git LFS tracking are retained.

## Data and license

The London demonstration combines published LFB, ONS, TfL and OSM snapshots with local case inputs and declared exercise assumptions. Soil values, hazard intensities, hub capacities, resource inventories and protected assets are exercise configuration. See [third-party data attribution](sigspatial/THIRD_PARTY_DATA.md). The software is released under the [MIT License](sigspatial/LICENSE); third-party data retain their own terms.
