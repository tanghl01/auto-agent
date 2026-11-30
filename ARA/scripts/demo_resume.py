"""Exercise a real worker-process interruption with fixture stages and no model calls."""

import argparse
import multiprocessing
from pathlib import Path
import tempfile
import time

from ara.checkpoint import run_path
from ara.orchestrator import Orchestrator
from frontend.task_store import TaskStore


class DemoStage:
    def __init__(self, project, stage: str, interrupt_when_running: bool):
        self.project = project
        self.stage = stage
        self.interrupt_when_running = interrupt_when_running

    def run(self, **kwargs):
        if self.stage == "ideation":
            path = self.project.write_text("idea/proposal.md", "# Offline research proposal\n")
            return {"status": "completed", "proposal_path": str(path)}
        if self.interrupt_when_running:
            self.project.write_text("exp/worker-ready", "ready")
            while True:
                time.sleep(1)
        path = self.project.write_json("exp/task_plan.json", {"tasks": []})
        return {"status": "completed", "plan_path": str(path)}


def demo_worker(runtime_dir: Path, task_id: str, interrupt_when_running: bool):
    store = TaskStore(runtime_dir)
    if not store.claim(task_id):
        raise RuntimeError("Demo worker could not claim its task.")
    task = store.get(task_id)
    projects = Path(task["project_root"]).parent
    cfg = {"output": {"projects_dir": str(projects)}, "llm": {"backend": "codex-cli"}}
    runner = Orchestrator(cfg, task["project_name"])
    runner.agents = {
        stage: DemoStage(runner.project, stage, interrupt_when_running)
        for stage in ("ideation", "planning")
    }
    results = runner.run(
        task["topic"], task["start_from"], task["stop_after"],
        run_id=task_id, resume_from_run=task["resumed_from"],
    )
    succeeded = all(result.get("status") == "completed" for result in results.values())
    store.finish(task_id, "completed" if succeeded else "failed")


def run_demo(root: Path, discard_proposal: bool) -> None:
    store = TaskStore(root / "task-store")
    project = root / "projects" / "resume-demo"
    admission = {
        "project_root": project, "project_name": "resume-demo", "config_path": "demo",
        "topic": "Offline task recovery demonstration", "start_from": "ideation", "stop_after": "planning",
    }
    first, created = store.reserve(**admission)
    duplicate, created_again = store.reserve(**admission)
    assert created and not created_again and first["task_id"] == duplicate["task_id"]
    print(f"Duplicate request reused {first['task_id']}", flush=True)

    context = multiprocessing.get_context("spawn")
    worker = context.Process(target=demo_worker, args=(store.root, first["task_id"], True))
    worker.start()
    try:
        marker = project / "exp" / "worker-ready"
        deadline = time.monotonic() + 30
        while not marker.is_file() and worker.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        if not marker.is_file():
            raise RuntimeError("Demo worker never reached the planning stage.")
    finally:
        if worker.is_alive():
            worker.terminate()
        worker.join(10)
    store.reap_stale(stale_after=0)
    interrupted = store.get(first["task_id"])
    assert interrupted["status"] == "interrupted"
    assert store.run_status(interrupted)["state"] == "interrupted"
    print("Worker stopped during planning. Recorded as interrupted.", flush=True)

    if discard_proposal:
        (project / "idea" / "proposal.md").unlink()
        print("Removed the demo proposal to test artifact invalidation.", flush=True)
    next_task, created = store.reserve(**admission, resumed_from=first["task_id"])
    assert created
    resumed = context.Process(target=demo_worker, args=(store.root, next_task["task_id"], False))
    resumed.start()
    resumed.join(30)
    if resumed.is_alive():
        resumed.terminate()
        resumed.join(10)
        raise RuntimeError("Resumed demo worker did not finish.")
    assert resumed.exitcode == 0
    assert store.get(next_task["task_id"])["status"] == "completed"
    events = (project / run_path(next_task["task_id"], "pipeline_events.jsonl")).read_text(encoding="utf-8")
    assert ('"event": "stage_reused"' in events) != discard_proposal
    assert (project / "exp" / "task_plan.json").is_file()
    action = "Recomputed missing ideation artifact" if discard_proposal else "Reused verified ideation artifact"
    print(f"{action}. Planning completed in {next_task['task_id']}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discard-proposal", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ara-resume-demo-") as directory:
        run_demo(Path(directory), args.discard_proposal)
