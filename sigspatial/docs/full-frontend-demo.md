# Complete frontend example

This example demonstrates all four stages, the result map and the optional agent tool loop. Use the bundled Somerset House case and the reference decision below.

## Open the case

Start the application as described in the [operator guide](operator-guide.md), then open <http://127.0.0.1:8765>. If a previous session is displayed, click **Start over**.

The title is **Somerset House · Multi-hazard plan**. Model API readiness is relevant only to explanations and chat; local assessment and planning can run without it.

## Prepare spatial context

Click **1 · Prepare area data** and inspect these reference values:

| Measure | Value |
| --- | ---: |
| Target area | 1 km × 1 km |
| 250 m × 250 m cells | 16 |
| Buildings | 540 |
| Clipped building footprint area | 316,904.1 m² |
| Estimated building volume | 3,334,681.6 m³ |
| Material groups | 5 |
| Exercise soil bearing capacity | 148–195 kPa |
| Estimated population | 3,538.4 |
| Transit accessibility index | 78.7 |
| Road segments | 1,609 |
| Historical fires within 2 km | 1,047 |

Inspect the source labels for published data, local inputs and exercise conditions.

## Run the assessment

Click **2 · Run the assessment**.

| Measure | Reference score |
| --- | ---: |
| Combined area score | 56.8 · High |
| Fire mean | 51.0 |
| Flood mean | 59.4 |
| Earthquake mean | 47.5 |
| Storm mean | 55.9 |
| Physical mean | 54.0 |
| Social mean | 49.9 |
| Evacuation difficulty mean | 53.7 |
| Rescue-access gap mean | 45.8 |

With chat configured, click **Explain the risks** and expand **Data read by the agent**. The agent reads the completed assessment rather than inventing the scores.

## Confirm the reference decision

Set:

| Frontend field | Value |
| --- | --- |
| **Main goal** | Protect people first |
| **Priority place** | Somerset House |
| **Planning style** | Balanced |
| **Decision maker** | Demo Reviewer |
| **Plan note** | Protect visitors first and keep access to Somerset House clear. |

Select **Apply these choices to the response plan.** and click **3 · Confirm parameters**.

## Generate the plan

Click **4 · Generate outputs**.

Expected reference outcome: **Level 3**, first priority **G1-2**, four routes, 361 people assigned, six resource types, three protected facilities and eight output files.

| Route | Origin block | Hub | Assigned people | Network distance |
| --- | --- | --- | ---: | ---: |
| 1 | G1-2 | North | 91 | 427.5 m |
| 2 | G3-1 | North | 93 | 811.0 m |
| 3 | G1-1 | East | 98 | 1,250.5 m |
| 4 | G2-2 | South | 79 | 835.2 m |

North receives 184 people against capacity 210, leaving 26 places. East receives 98 and South receives 79. This is a capacity-constrained exercise assignment.

## Inspect all map functions

Open **Interactive map**.

1. Switch **Combined**, **Fire**, **Flood**, **Earthquake**, **Storm** and **People**.
2. Click G1-2, then another grid cell, to compare scores and estimated population.
3. Click Route 3 and check 98 assigned people, 1,250.5 m and East hub.
4. Click North hub and check capacity 210, assigned 184 and remaining 26.
5. Click a critical facility to inspect its actions; click a building to inspect its attributes.
6. Toggle Buildings, Roads, Routes, Hubs and Assets off and on.
7. Zoom in, pan, and reset the extent. Check that all three hubs and all four routes are visible.
8. Inspect the Thames, place labels, scale, north arrow, risk legend, response actions and resource totals.

## Demonstrate the agent

Return to the main page and use **Explain the area**, **Explain the risks**, **Explain the plan** and **List output files**. Expand the tool trace under each answer.

For a free-text example, ask:

```text
Why did GridGuard choose Level 3, and how did the North hub capacity affect route assignments?
```

For the wider evidence tools, ask:

```text
Read the incident overview and fire exposure profile. Inspect the fire-history evidence section and explain how it relates to this case.
```

```text
Check the current agent status, verify the data lineage, and list the output artifacts.
```

The four stage-specific tools read the current workflow; the incident evidence tools read the retained historical fire summary. The tool trace makes that distinction visible.

## Show that human choices matter

Save the first result files. Click **Start over** and repeat the first two stages. Keep **Protect people first** and **Somerset House**, but choose **Cautious — act earlier**, confirm and generate again. The reference comparison activates **Level 4** instead of Level 3.

For an objective comparison, reset again and select **Protect cultural assets + Somerset House + Balanced**. The reference result prioritizes **G2-2** and assigns **241 people**, rather than G1-2 and 361. Compare the new priority geography and hub assignment with the first run.

## Inspect the result package

Open the action guide, response-plan JSON, workflow-result JSON, grid GeoJSON, route GeoJSON, GeoPackage and manifest from the generated output links. The [operator guide](operator-guide.md) explains each file and the complete set of controls.
