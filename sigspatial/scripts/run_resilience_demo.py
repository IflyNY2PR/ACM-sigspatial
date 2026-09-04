#!/usr/bin/env python3
"""Run the complete bundled GridGuard resilience demonstration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.resilience_workflow import run_response_plan  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs" / "resilience-demo")
    parser.add_argument("--reviewer", default="Demo Reviewer")
    parser.add_argument(
        "--objective",
        choices=("protect_people", "protect_cultural_assets", "maintain_transport_access"),
        default="protect_people",
    )
    parser.add_argument(
        "--priority-asset",
        choices=("A-SOMERSET", "A-STRAND", "A-EMBANKMENT"),
        default="A-SOMERSET",
    )
    parser.add_argument(
        "--risk-tolerance",
        choices=("cautious", "balanced", "rapid"),
        default="balanced",
    )
    parser.add_argument(
        "--note",
        default="Protect visitors first and keep access to Somerset House clear.",
    )
    args = parser.parse_args()
    result = run_response_plan(
        args.output_dir,
        reviewer=args.reviewer,
        objective=args.objective,
        priority_asset_id=args.priority_asset,
        risk_tolerance=args.risk_tolerance,
        note=args.note,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
