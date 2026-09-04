# GridGuard demo video script

Target: OASIS 2026 reviewers · English · maximum 3 minutes.

> The video is a data-driven product demonstration generated from the submitted artifacts. It does not imitate an unavailable browser recording.

## 1. GridGuard

GridGuard is an auditable, human-in-the-loop GeoAI agent for urban fire exposure screening. We replay the resolved 2024 Somerset House fire with open London data.

## 2. Start with an evidence boundary

London Fire Brigade publishes this incident as a point rounded to a fifty-metre grid, not a fire perimeter. GridGuard labels the two-hundred-and-fifty-metre circle an analytical proxy, never observed spread or an evacuation cordon.

## 3. Qwen-grounded agent workflow

The browser talks to a local Python backend, which keeps the Alibaba workspace key private. Qwen3.8-Max selects five allow-listed read-only evidence tools; results return to the model and appear in the interface. Approval and execution remain separate human controls.

## 4. Open data with machine-checkable lineage

Core inputs are versioned and attributable: London Fire Brigade incidents, ONS and Census 2021 geography, Transport for London PTAL, and a compact OpenStreetMap snapshot. Five manifests verify nineteen local files with zero checksum failures.

## 5. Human approval is narrow and explicit

Because this scenario uses an analytical proxy, the controller stops awaiting named human approval. The model cannot approve or execute the run. A reviewer may authorize exposure screening only, not a perimeter claim, evacuation, dispatch, or route generation.

## 6. Two-kilometre historical context

For the two-kilometre context, GridGuard selects exactly the twenty-four months before the incident and excludes the focal record. The map contains one thousand two hundred sixty-seven prior fires, ninety-seven intersecting LSOAs, and seventy-seven British National Grid cells.

## 7. Geometry-only exposure screening

Inside the proxy, seventy-eight OpenStreetMap building footprints and eleven tagged land or surface features intersect. Area-weighted Census screening gives a population proxy of five hundred eighty-three, and PTAL is class six-b. These are not observed people, damage, or structural conditions.

## 8. No future leakage, no composite score

Planning context uses only complete years before the 2024 event: 2021 through 2023. GridGuard retains fire counts, denominators, rates, and empirical percentiles. The eightieth-percentile flag is a review prompt, not a risk probability.

## 9. The safest route can be no route

The route gate receives no verified open destinations with declared capacity, so GridGuard emits no route or shelter recommendation. Road semantics, live conditions, accessibility, and operational ownership are required before a prototype route can reach review.

## 10. Automate evidence, not authority

The bundle includes the working frontend and backend, a GeoPackage, machine-readable summary, offline dashboard, agent plan, and source hashes. Automated tests cover Qwen and provider requests, the tool loop, sessions, approval gate, fixed execution, and route suppression. GridGuard automates evidence, not authority.
