PYTHON ?= python3
NODE ?= node
.PHONY: demo resilience-demo agent-web test verify frontend-check release audit data census-data tfl-data lfb-data osm-data fire-baseline fire-scenario scenario agent-plan dashboard legacy-fire-demo synthetic-demo

demo resilience-demo:
	$(PYTHON) scripts/run_resilience_demo.py

agent-web:
	$(PYTHON) app/server.py

test:
	$(PYTHON) -m unittest discover -s tests -v

frontend-check:
	$(NODE) --check app/static/app.js

audit:
	$(PYTHON) scripts/check_reviewer_release.py

verify: demo test frontend-check audit

release: verify
	$(PYTHON) scripts/build_release.py

data: census-data lfb-data osm-data

census-data: tfl-data
	$(PYTHON) scripts/fetch_p0_data.py

tfl-data:
	$(PYTHON) scripts/fetch_tfl_ptal.py

lfb-data:
	$(PYTHON) scripts/fetch_lfb_data.py
	$(PYTHON) scripts/build_lfb_fire_baseline.py

osm-data:
	$(PYTHON) scripts/fetch_osm_context.py

fire-baseline:
	$(PYTHON) scripts/build_lfb_fire_baseline.py

fire-scenario:
	$(PYTHON) scripts/build_lfb_fire_scenario.py

scenario:
	$(PYTHON) scripts/validate_scenario.py

agent-plan:
	$(PYTHON) scripts/gridguard_agent.py plan

dashboard:
	$(PYTHON) scripts/render_dashboard.py

legacy-fire-demo:
	$(PYTHON) scripts/run_scenario.py

synthetic-demo:
	$(PYTHON) scripts/run_scenario.py --incident data/scenarios/synthetic-kings-cross-incident.geojson --sites data/scenarios/synthetic-kings-cross-response-sites.geojson --output-dir outputs/syn-kx-transport-001
