# GridGuard interactive agent

## Runtime architecture

```text
Browser UI
   │
   ├─ POST /api/workflow/context ──► spatial context engine
   ├─ POST /api/workflow/assess  ──► multi-hazard scoring engine
   ├─ POST /api/approve          ──► human decision in session state
   ├─ POST /api/workflow/run     ──► optimisation and output engine
   │                                  ├─ Level 1–4 actions
   │                                  ├─ road routes + hub capacity
   │                                  ├─ resource allocation
   │                                  └─ critical-facility protection
   └─ POST /api/chat ──► Model API ──► allow-listed read tools
```

The deterministic workflow produces the values and files. The selected model reads the current session through tools and turns those results into a plain-language briefing.

## Agent tools

| Tool | Reads |
| --- | --- |
| `get_spatial_context` | 1 km square with sixteen 250 m cells; soil, buildings, people, economy, transport, fire history and source roles |
| `get_multihazard_assessment` | fire, flood, earthquake, storm, physical, social, evacuation and rescue-access scores |
| `get_response_plan` | human decision, response level, routes, hubs, resources and facilities |
| `list_evidence_artifacts` | generated session files, sizes and SHA-256 values |
| `get_incident_overview` | legacy Somerset House fire evidence summary |
| `get_fire_exposure_profile` | legacy fire-only exposure profile |
| `inspect_evidence` | one legacy evidence section |
| `get_agent_status` | base plan plus effective session progress |
| `verify_data_lineage` | manifest checksum verification |

## Run locally

From the application directory, start the four deterministic stages with:

```bash
python3 app/server.py
```

No AI key is required for spatial processing, assessment, human decisions or
output generation. The compact bundled inputs avoid large data downloads.
To enable explanations and chat, set your provider configuration before
starting the server. GridGuard supports Qwen, NVIDIA NIM and custom
OpenAI-compatible model APIs. The following example uses the default Qwen configuration:

```bash
export GRIDGUARD_PROVIDER=qwen
export QWEN_API_KEY="YOUR_API_KEY"
export QWEN_BASE_URL="https://YOUR_WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
export QWEN_MODEL="qwen3.8-max"
python3 app/server.py
```

Open <http://127.0.0.1:8765>.

Reviewers can use another model API through the `openai-compatible` provider:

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

## API contract

| Method | Path | Effect |
| --- | --- | --- |
| `GET` | `/api/health` | Provider and model readiness |
| `GET` | `/api/session?session_id=…` | Current four-stage state |
| `GET` | `/api/workflow/options` | Available goals, priority assets and planning styles |
| `POST` | `/api/workflow/context` | Builds stage 1 and stores the result |
| `POST` | `/api/workflow/assess` | Requires stage 1, then stores stage 2 |
| `POST` | `/api/approve` | Stores the named stage-3 decision |
| `POST` | `/api/workflow/run` | Requires stages 1–3, then writes stage 4 |
| `POST` | `/api/chat` | Runs the selected model’s function-calling loop |
| `POST` | `/api/reset` | Clears the in-memory state for that session ID |
| `GET` | `/runs/<session_id>/<file>` | Serves an allow-listed generated artifact |

### Example requests

```bash
curl -X POST http://127.0.0.1:8765/api/workflow/context \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo20260904"}'

curl -X POST http://127.0.0.1:8765/api/workflow/assess \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo20260904"}'

curl -X POST http://127.0.0.1:8765/api/approve \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo20260904","reviewer":"Demo Reviewer","note":"Protect visitors first","acknowledged":true,"objective":"protect_people","priority_asset":"A-SOMERSET","risk_tolerance":"balanced"}'

curl -X POST http://127.0.0.1:8765/api/workflow/run \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo20260904"}'
```

## Session and files

Sessions are held in memory. Generated artifacts remain in:

```text
outputs/agent-sessions/<session_id>/
```

The artifact route accepts only the eight workflow filenames declared by the backend.

## Optional checks

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run_resilience_demo.py
```

With a model API configured on the running server, verify native function calls as well:

```bash
python3 scripts/smoke_resilience_workflow.py
```

Inspect the command output for your environment. The provider smoke check
requires an active server and access to the configured model. For the exact
frontend sequence, use the [operator guide](operator-guide.md).
