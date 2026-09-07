# GridGuard operator guide

This guide covers the complete browser workflow for the fixed Somerset House, London case. Use the [complete example](full-frontend-demo.md) for a ready-to-follow decision and its expected results.

## Start the application

From the application directory, install dependencies once and start the server:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/run_resilience_demo.py
python3 app/server.py
```

Open <http://127.0.0.1:8765>. The four numbered stages work without an AI key. To enable AI explanations and chat, configure a supported model API as described in the [application README](../README.md) and restart the server.

The top card identifies a 1 km × 1 km area divided into sixteen 250 m blocks. The progress bar uses **Start**, **Ready**, **Waiting** and **Done**. A disabled button becomes available when its preceding stage is complete.

## 1. Prepare the area

Click **1 · Prepare area data**.

The backend loads the bundled case, aligns spatial evidence and calculates grid-level building, soil, population, economic and transport measures. The panel displays grid count, building area, estimated volume, material groups, soil capacity, home value, transit access and road sections. The top card fills in building count, population estimate and historical fires.

Source labels identify published data, local case inputs and exercise conditions. The soil, hazard intensity, hub capacity and resource fields are declared exercise inputs.

## 2. Assess the area

Click **2 · Run the assessment**.

Read the **Combined area score**, the leading block and the four hazard averages: **Fire**, **Flood**, **Earthquake** and **Storm**. The lower row separates **Physical**, **People**, **Evacuation difficulty** and **Rescue access gaps**.

The assessment ranks the combined vulnerability of blocks. The final response priority can change after your objective is applied in stage 4. With a model API configured, a briefing explains the stored stage results.

## 3. Record your planning decision

Fill the fields in **Set the planning priorities**:

| Field | Choices and effect |
| --- | --- |
| **Main goal** | **Protect people first** emphasizes population, social need and evacuation difficulty. **Protect cultural assets** emphasizes fire, economic exposure and proximity to the chosen asset. **Keep access routes open** emphasizes evacuation, rescue gaps, flood and storm. |
| **Priority place** | Somerset House, Strand public access corridor, or Victoria Embankment access corridor. The selected facility leads the protection list and contributes to asset-focused ranking. |
| **Planning style** | **Cautious — act earlier** uses earlier response thresholds and a stronger road-risk penalty. **Balanced** uses the middle profile. **Rapid — shortest practical routes** reduces the road-risk penalty. |
| **Decision maker** | Your name or a demonstration user name, 2–100 characters. |
| **Plan note** | Your reason for the decision, up to 500 characters. |

Select **Apply these choices to the response plan.**, then click **3 · Confirm parameters**. The choices are recorded with the decision maker, time and note, and stage 4 becomes available.

## 4. Generate the response package

Click **4 · Generate outputs**.

The backend ranks the sixteen blocks for your objective, sets the active response level, searches the street graph, assigns groups to hubs within capacity, allocates six resource types and prepares actions for three critical facilities. The card displays the response level, route count, assigned people, resource types and protected places.

The generated links open the current session's map, action guide, JSON, GeoJSON, GeoPackage and manifest. With a model API configured, the agent can explain the final plan.

## Explore the map

Click **Interactive map** in the generated results, or **Open result map** at the top of the page.

- Switch **Combined**, **Fire**, **Flood**, **Earthquake**, **Storm** and **People** to compare scores.
- Click a grid block to inspect its component scores and estimated population.
- Click a numbered route to view its origin, destination hub, assigned people, network distance and weighted cost.
- Click a hub to inspect capacity, assigned people and remaining places.
- Click a facility to inspect its protection actions. Click a building to inspect its footprint, estimated volume and material group.
- Toggle **Roads**, **River**, **Buildings**, **Routes**, **Hubs**, **Assets** and **Names** independently.
- Drag to pan; use the mouse wheel or **+ / −** to zoom; use the reset control to restore the complete extent.
- Use the River Thames, place names, north arrow, scale and numeric risk legend to interpret location and severity.
- Read the side panels for level-specific actions, hub assignments and resource use.

## Ask the agent

Chat requires a configured provider. The four shortcuts are:

| Button | Main tool | Purpose |
| --- | --- | --- |
| **Explain the area** | `get_spatial_context` | Summarize soil, buildings, population, economy and transport |
| **Explain the risks** | `get_multihazard_assessment` | Explain hazards, component scores and leading blocks |
| **Explain the plan** | `get_response_plan` | Explain level, routes, hubs, resources and facility actions |
| **List output files** | `list_evidence_artifacts` | List current-session files, sizes and hashes |

You can also type a question and click **Ask**, or press Enter. Expand **Data read by the agent** below a response to inspect the tool calls and returned JSON. Tool selection and wording may vary, while numeric claims should follow the returned data.

## Compare another decision

Open the current map in a separate tab or save its result files. Click **Start over**, repeat stages 1 and 2, then select a different goal or planning style in stage 3 and generate a new plan.

Reset before comparing a completed plan: the backend may reuse a completed run within the same session. Files already generated remain on disk; a later run for the same session can replace that session's filenames, so save copies you want to retain.

## Find the files

The command-line reference run is in `outputs/resilience-demo/`. Browser runs are in `outputs/agent-sessions/<session_id>/`.

The eight files are `dashboard.html`, `workflow-result.json`, `response-plan.json`, `action-guide.md`, `vulnerability-grid.geojson`, `response-routes.geojson`, `analysis.gpkg` and `run-manifest.json`.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| The page does not open | Check that the terminal server is running on port 8765 and use the printed address. |
| A numbered button is disabled | Complete the preceding stage. |
| Confirmation does not submit | Enter a valid decision-maker name and select the checkbox. |
| AI summary is offline | Continue the four deterministic stages. Configure the provider environment and restart the server for chat. |
| Chat refers to an unavailable stage | Complete that stage, then ask again. |
| A completed plan is unchanged | Save the previous outputs, use **Start over**, and repeat the four stages. |
| Files are missing | Run `python3 scripts/run_resilience_demo.py` for the reference package, or complete stage 4 for session files. |
