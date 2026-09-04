# GridGuard demo runbook

## 1. Build and verify the reference case

```bash
make resilience-demo frontend-check test
```

Expected result: Level 3, four routes, 361 people assigned, six resource types, three critical facilities and eight output artifacts.

## 2. Start the Agent

```bash
export GRIDGUARD_PROVIDER=qwen
export QWEN_API_KEY="your-workspace-key"
export QWEN_BASE_URL="https://YOUR_WORKSPACE_ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
export QWEN_MODEL="qwen3.8-max"
make agent-web
```

Open <http://127.0.0.1:8765>. Confirm that the top-right status shows Qwen ready.

## 3. Check the real model and tools

In another terminal:

```bash
python3 scripts/smoke_resilience_workflow.py
```

The command must report `status: passed` and confirm the spatial-context, multi-hazard, response-plan and artifact tools.

## 4. Record the complete product path

1. Show the 1 km area and four-stage bar.
2. Choose **1 · Prepare area data**. Point out the building, soil, population, economic and transport results.
3. Expand **Data read by the agent** under the automatic stage-1 briefing.
4. Choose **2 · Run the assessment**. Show the combined score, four hazards and four vulnerability factors.
5. Set Protect people first, Somerset House and Balanced; tick Apply and choose **3 · Confirm parameters**.
6. Choose **4 · Generate outputs**. Show Level 3, four routes, 361 assigned people, six resource types and three protected places.
7. Open **Interactive map**. Switch hazard layers, select a grid cell, and point out the routes, three hubs and critical facilities.
8. Return to the main page and choose **Explain the plan** or **List output files** to show the final Agent tool call.

## 5. Inspect generated files

The live session writes to:

```text
outputs/agent-sessions/<session_id>/
```

The ready-made copy is in `outputs/resilience-demo/`. Review these first:

1. `dashboard.html`;
2. `action-guide.md`;
3. `response-plan.json`;
4. `workflow-result.json`;
5. `run-manifest.json`.

## 6. Build the source package

```bash
make release
```

Review `dist/release-manifest.json` and the printed archive SHA-256. Video production is separate from this target.
