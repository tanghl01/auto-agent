#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from ara.night_run import run_night_batch


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a local-only unattended ARA night-run controller batch."
    )
    parser.add_argument(
        "--projects",
        nargs="+",
        required=True,
        help="Project names under the configured projects directory. Comma-separated names are also accepted.",
    )
    parser.add_argument("--config", dest="config_path", help="Path to config YAML. Defaults to config.yaml.")
    parser.add_argument("--projects-dir", help="Override the project root directory.")
    parser.add_argument("--evidence-dir", help="Directory for night-run evidence snapshots.")
    parser.add_argument("--max-hours", type=float, default=8.0, help="Wall-clock budget for the controller batch.")
    parser.add_argument("--max-projects", type=int, help="Maximum number of requested projects to inspect.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Inspect and snapshot evidence without executing project commands. This is the default.",
    )
    parser.add_argument(
        "--execute-local",
        dest="dry_run",
        action="store_false",
        help="Reserved for future local execution; currently returns a blocked controller result.",
    )
    parser.add_argument("--json", action="store_true", help="Print the full controller result as JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = run_night_batch(
            args.projects,
            config_path=args.config_path,
            projects_dir=args.projects_dir,
            evidence_root=args.evidence_dir,
            max_hours=args.max_hours,
            dry_run=args.dry_run,
            max_projects=args.max_projects,
        )
    except Exception as exc:
        if args.json:
            print(json.dumps({"state": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"night-run failed: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"night-run {payload['run_id']} state={payload['state']} "
            f"projects={len(payload.get('projects', []))} evidence={payload['evidence_dir']}"
        )
        for project in payload.get("projects", []):
            print(
                f"- {project.get('project_name')} state={project.get('state')} "
                f"evidence={project.get('evidence_dir')}"
            )
    return 0 if payload.get("state") != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
