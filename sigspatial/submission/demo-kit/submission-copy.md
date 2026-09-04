# Suggested submission copy

## Short description

GridGuard is a human-in-the-loop GeoAI agent that turns a 1 km urban data grid into a multi-hazard response plan. It combines fire, flood, earthquake and storm vulnerability with social and access factors, then applies a human-selected objective, priority asset and risk tolerance to generate Level 1–4 actions, capacity-aware hub routes, resource allocations, critical-facility protection and an interactive map.

## Demo description

This demonstration runs the complete Somerset House case. Qwen3.8-Max reads spatial context, multi-hazard assessment and response-plan tools while a deterministic backend performs the calculations. The reference decision produces Level 3, four road routes, 361 assigned people across three hubs, six resource types, three protected places and eight hashed output files.

## Repository highlights

- four-stage browser workflow with Qwen tool traces;
- 16-cell multi-hazard vulnerability GeoJSON;
- human-controlled decision optimisation;
- capacity- and inventory-constrained plan generation;
- self-contained interactive SVG dashboard;
- reproducible example, tests and SHA-256 manifest.
