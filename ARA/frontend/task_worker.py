"""Detached supervisor for a single persisted dashboard task."""

import argparse
import logging
from pathlib import Path
import sys
from threading import Event, Thread

from ara.api_providers import configure_api_model
from ara.config import load_config
from ara.orchestrator import Orchestrator, validate_pipeline_request
from frontend.task_store import HEARTBEAT_SECONDS, TaskStore


def run_task(store: TaskStore, task_id: str) -> int:
    if not store.claim(task_id):
        return 1
    task = store.get(task_id)
    stopping = Event()

    def heartbeat():
        while not stopping.wait(HEARTBEAT_SECONDS):
            try:
                store.pulse(task_id)
            except Exception:
                logging.exception("Unable to record worker heartbeat")

    ticker = Thread(target=heartbeat, daemon=True)
    ticker.start()
    try:
        cfg = load_config(task["config_path"])
        configure_api_model(cfg, task.get("model_provider"), task.get("model_id"))
        name = validate_pipeline_request(
            cfg, task["topic"], task["project_name"],
            start_from=task["start_from"], stop_after=task["stop_after"],
        )
        if (Path(cfg["output"]["projects_dir"]) / name).resolve() != Path(task["project_root"]):
            raise ValueError("Configured project directory changed. Start a new run.")
        cfg.setdefault("orchestrator", {})["pause_between_agents"] = False
        orchestrator = Orchestrator(cfg, name, config_path=task["config_path"])
        parent = task["resumed_from"]
        if parent and not (Path(task["project_root"]) / ".ara-runs" / parent / "pipeline_run.json").is_file():
            parent = None  # The prior worker stopped before committing its first checkpoint.
        results = orchestrator.run(
            task["topic"], task["start_from"], task["stop_after"],
            run_id=task_id, resume_from_run=parent,
        )
        failure = next((value for value in results.values() if value.get("status") == "error"), None)
        if failure is None:
            store.finish(task_id, "completed")
            return 0
        store.finish(task_id, "failed", failure.get("error") or "Pipeline stage failed.")
    except KeyboardInterrupt:
        store.finish(task_id, "interrupted", "Worker interrupted.")
        return 130
    except Exception as exc:
        logging.exception("Pipeline worker failed")
        store.finish(task_id, "failed", str(exc)[:500])
    finally:
        stopping.set()
        ticker.join()
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime_dir", type=Path)
    parser.add_argument("task_id")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s\t%(levelname)s %(name)s: %(message)s")
    sys.exit(run_task(TaskStore(args.runtime_dir), args.task_id))
