#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO_ROOT))

from ara.config import load_config, resolve_execution_python
from ara.orchestrator import PIPELINE_STAGES


@dataclass
class ProjectSpec:
    name: str
    topic: str


@dataclass
class RunningProject:
    spec: ProjectSpec
    process: subprocess.Popen[str]
    log_path: Path


def parse_spec(raw: str) -> ProjectSpec:
    if "::" not in raw:
        raise argparse.ArgumentTypeError("Expected format: project-name::project topic")
    name, topic = raw.split("::", 1)
    name = name.strip()
    topic = topic.strip()
    if not name or not topic:
        raise argparse.ArgumentTypeError("Both project name and topic must be non-empty")
    return ProjectSpec(name=name, topic=topic)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Launch multiple ARA pipelines in parallel with stage-aware coordination."
    )
    parser.add_argument(
        "--spec",
        action="append",
        required=True,
        type=parse_spec,
        help="Project specification in the form 'project-name::project topic'. Repeat for each project.",
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config.yaml"),
        help="Path to the ARA config file.",
    )
    parser.add_argument(
        "--start-from",
        default="ideation",
        choices=PIPELINE_STAGES,
        help="Pipeline stage to start from for every launched project.",
    )
    parser.add_argument(
        "--stop-after",
        choices=PIPELINE_STAGES,
        default=None,
        help="Optional stage to stop after for every launched project.",
    )
    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=15,
        help="How often to print status updates while waiting for workers.",
    )
    parser.add_argument(
        "--detach",
        action="store_true",
        help="Launch workers and exit immediately after printing log paths.",
    )
    return parser.parse_args()


def build_worker_code(spec: ProjectSpec, config_path: str, start_from: str, stop_after: str | None) -> str:
    stop_after_literal = repr(stop_after)
    return f"""
import json
import logging
from ara.orchestrator import run_pipeline

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
result = run_pipeline(
    topic={spec.topic!r},
    project_name={spec.name!r},
    config_path={config_path!r},
    start_from={start_from!r},
    stop_after={stop_after_literal},
)
print("\\nFINAL_RESULTS_JSON=")
print(json.dumps(result, ensure_ascii=False, indent=2))
"""


def _read_log_tail(log_path: Path, max_bytes: int = 32768) -> str:
    if not log_path.exists():
        return ""
    with log_path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - max_bytes))
        data = handle.read()
    return data.decode("utf-8", errors="replace")


def stage_hint(project_dir: Path, log_path: Path) -> str:
    if (project_dir / "writing" / "submission" / "status.json").exists():
        return "submission"
    if (project_dir / "writing" / "revisions" / "status.json").exists():
        return "revision"
    if (project_dir / "writing" / "paper" / "main.tex").exists():
        return "writing"

    log_tail = _read_log_tail(log_path)
    for stage in reversed(PIPELINE_STAGES):
        if f"STAGE: {stage.upper()}" in log_tail:
            if stage == "experiment" and "Waiting for stage slot: stage=experiment" in log_tail:
                return "experiment(waiting)"
            return stage

    exp_dir = project_dir / "exp"
    if any(exp_dir.glob("task_*")):
        return "experiment"
    if (project_dir / "drafts" / "manuscript_scaffold.md").exists():
        return "legacy-draft"
    if (project_dir / "analysis_reports" / "index.json").exists():
        return "analysis_report"
    if (exp_dir / "results_summary.json").exists():
        return "experiment"
    if (exp_dir / "task_plan.json").exists():
        return "planning"
    if (project_dir / "idea" / "proposal.md").exists():
        return "ideation"
    return "starting"


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    run_log_dir = REPO_ROOT / ".monitor" / "parallel_runs" / timestamp
    run_log_dir.mkdir(parents=True, exist_ok=True)

    python_bin = resolve_execution_python(cfg)
    child_env = os.environ.copy()
    existing_pythonpath = child_env.get("PYTHONPATH")
    repo_root_str = str(REPO_ROOT)
    child_env["PYTHONPATH"] = (
        repo_root_str if not existing_pythonpath else f"{repo_root_str}{os.pathsep}{existing_pythonpath}"
    )
    running: list[RunningProject] = []
    for spec in args.spec:
        log_path = run_log_dir / f"{spec.name}.log"
        handle = log_path.open("w", encoding="utf-8")
        code = build_worker_code(spec, args.config, args.start_from, args.stop_after)
        process = subprocess.Popen(
            [python_bin, "-u", "-c", code],
            cwd=repo_root_str,
            stdout=handle,
            stderr=subprocess.STDOUT,
            text=True,
            env=child_env.copy(),
        )
        running.append(RunningProject(spec=spec, process=process, log_path=log_path))
        print(f"launched {spec.name} pid={process.pid} log={log_path}")

    if args.detach:
        print("detached")
        return 0

    failed = False
    while running:
        still_running: list[RunningProject] = []
        for item in running:
            rc = item.process.poll()
            project_dir = projects_dir / item.spec.name
            hint = stage_hint(project_dir, item.log_path)
            if rc is None:
                print(f"running {item.spec.name} pid={item.process.pid} stage={hint} log={item.log_path}")
                still_running.append(item)
            else:
                print(f"finished {item.spec.name} rc={rc} stage={hint} log={item.log_path}")
                if rc != 0:
                    failed = True
        running = still_running
        if running:
            time.sleep(args.poll_seconds)

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
