# Demo runbook

Use the [complete frontend example](full-frontend-demo.md) for a guided case and the [operator guide](operator-guide.md) for all controls.

## Prepare

From `sigspatial/`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/run_resilience_demo.py
python3 app/server.py
```

Open <http://127.0.0.1:8765>. The deterministic workflow uses the bundled inputs and works without an AI key. Configure a supported model API using the [application README](../README.md) if you also want explanations and chat.

## Walk through the full product

1. Click **1 · Prepare area data** and inspect soil, buildings, population, economy, transport and source roles.
2. Click **2 · Run the assessment** and inspect the four hazard scores and four vulnerability components.
3. Select **Protect people first**, **Somerset House** and **Balanced**. Enter the decision maker’s name and note, select the checkbox, then click **3 · Confirm parameters**.
4. Click **4 · Generate outputs**. The reference result is Level 3, four routes, 361 assigned people, six resource types and three protected facilities.
5. Open **Interactive map**. Change risk layers, click cells, routes, hubs, facilities and buildings, then exercise layer switches, pan, zoom and reset.
6. With a model API configured, use the four question shortcuts and expand **Data read by the agent**.
7. Open the action guide, JSON, GeoJSON, GeoPackage and manifest.
8. Save the first result, click **Start over**, and repeat with another goal or planning style.

## File locations

The command-line reference is in `outputs/resilience-demo/`. The browser session writes to `outputs/agent-sessions/<session_id>/`. Start with `dashboard.html`, `action-guide.md`, `response-plan.json`, `workflow-result.json` and `run-manifest.json`.

## Optional checks

Run the automated checks from the application directory:

```bash
python3 -m unittest discover -s tests -v
```

With a running server and configured model API account, run the provider smoke check:

```bash
python3 scripts/smoke_resilience_workflow.py
```

Review the command output in your environment; provider readiness depends on your credentials, endpoint and model access.
