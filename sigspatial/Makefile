.PHONY: data tfl-data census-data lfb-data osm-data fire-baseline fire-scenario audit scenario agent-plan agent-web frontend-check dashboard demo resilience-demo legacy-fire-demo demo-audio demo-kit demo-video synthetic-demo test verify release

data:
	python3 scripts/fetch_tfl_ptal.py
	python3 scripts/fetch_p0_data.py
	python3 scripts/fetch_lfb_data.py
	python3 scripts/build_lfb_fire_baseline.py
	python3 scripts/fetch_osm_context.py

census-data:
	python3 scripts/fetch_tfl_ptal.py
	python3 scripts/fetch_p0_data.py

tfl-data:
	python3 scripts/fetch_tfl_ptal.py

osm-data:
	python3 scripts/fetch_osm_context.py

lfb-data:
	python3 scripts/fetch_lfb_data.py
	python3 scripts/build_lfb_fire_baseline.py

fire-baseline:
	python3 scripts/build_lfb_fire_baseline.py

fire-scenario:
	python3 scripts/build_lfb_fire_scenario.py

audit:
	python3 scripts/audit_data.py

scenario:
	python3 scripts/validate_scenario.py

agent-plan:
	python3 scripts/gridguard_agent.py plan

agent-web:
	python3 app/server.py

frontend-check:
	mkdir -p outputs/frontend-check
	CLANG_MODULE_CACHE_PATH=outputs/frontend-check/clang-module-cache clang \
		-fobjc-arc -framework Foundation -framework JavaScriptCore \
		scripts/check_javascript_syntax.m -o outputs/frontend-check/check-js
	outputs/frontend-check/check-js app/static/app.js

demo: resilience-demo

resilience-demo:
	python3 scripts/run_resilience_demo.py

legacy-fire-demo:
	python3 scripts/run_scenario.py

demo-audio:
	python3 scripts/build_demo_narration.py

demo-kit:
	python3 scripts/build_demo_kit.py

demo-video:
	python3 scripts/build_demo_video.py

dashboard:
	python3 scripts/render_dashboard.py

synthetic-demo:
	python3 scripts/run_scenario.py \
		--incident data/scenarios/synthetic-kings-cross-incident.geojson \
		--sites data/scenarios/synthetic-kings-cross-response-sites.geojson \
		--output-dir outputs/syn-kx-transport-001

test:
	python3 -m unittest discover -s tests -v

verify: audit scenario resilience-demo agent-plan test frontend-check

release: verify
	python3 scripts/build_release.py
