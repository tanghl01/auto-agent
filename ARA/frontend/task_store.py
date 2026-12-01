"""Persistent task admission, heartbeats, and run log access for the dashboard."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid

from ara.checkpoint import run_path
from ara.file_lock import LockBusy, exclusive_lock
from ara.shared_fs import atomic_write_json


HEARTBEAT_SECONDS = 5
STALE_SECONDS = 45


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskStore:
    def __init__(self, root: Path):
        self.root = root
        self.database = root / "tasks.sqlite3"

    @contextmanager
    def connect(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY, project_key TEXT NOT NULL,
                    project_root TEXT NOT NULL, project_name TEXT NOT NULL,
                    config_path TEXT NOT NULL, topic TEXT NOT NULL,
                    start_from TEXT NOT NULL, stop_after TEXT,
                    resumed_from TEXT, status TEXT NOT NULL,
                    heartbeat REAL NOT NULL, started_at TEXT NOT NULL,
                    completed_at TEXT, error TEXT, model_provider TEXT, model_id TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_task_per_project
                    ON tasks (project_key) WHERE status IN ('queued', 'running');
            """)
            columns = {column["name"] for column in db.execute("PRAGMA table_info(tasks)")}
            if not {"model_provider", "model_id"} <= columns:
                db.execute("BEGIN IMMEDIATE")
                columns = {column["name"] for column in db.execute("PRAGMA table_info(tasks)")}
                for name in ("model_provider", "model_id"):
                    if name not in columns:
                        db.execute(f"ALTER TABLE tasks ADD COLUMN {name} TEXT")
                db.commit()
            yield db

    def reserve(self, *, project_root: Path, project_name: str, config_path: str, topic: str,
                start_from: str, stop_after: str | None, resumed_from: str | None = None,
                model_provider: str | None = None, model_id: str | None = None):
        self.reap_stale()
        project_key = os.path.normcase(str(project_root.resolve()))
        task_id = "run_" + uuid.uuid4().hex
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            active = db.execute(
                "SELECT * FROM tasks WHERE project_key = ? AND status IN ('queued', 'running')",
                (project_key,),
            ).fetchone()
            if active:
                return dict(active), False
            db.execute("""
                INSERT INTO tasks (task_id, project_key, project_root, project_name, config_path,
                    topic, start_from, stop_after, resumed_from, status, heartbeat, started_at, model_provider, model_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)
            """, (task_id, project_key, str(project_root), project_name, config_path,
                  topic, start_from, stop_after, resumed_from, time.time(), timestamp(), model_provider, model_id))
            return dict(db.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()), True

    def get(self, task_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list_recent(self, limit: int = 50) -> list[dict]:
        self.reap_stale()
        with self.connect() as db:
            rows = db.execute("""
                SELECT * FROM tasks
                ORDER BY CASE WHEN status IN ('queued', 'running') THEN 0 ELSE 1 END, started_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
        return [dict(row) for row in rows]

    def claim(self, task_id: str) -> bool:
        with self.connect() as db:
            return db.execute(
                "UPDATE tasks SET status = 'running', heartbeat = ? WHERE task_id = ? AND status = 'queued'",
                (time.time(), task_id),
            ).rowcount == 1

    def pulse(self, task_id: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE tasks SET heartbeat = ? WHERE task_id = ? AND status = 'running'",
                       (time.time(), task_id))

    def finish(self, task_id: str, status: str, error: str | None = None) -> None:
        with self.connect() as db:
            db.execute("""
                UPDATE tasks SET status = ?, completed_at = ?, error = ?
                WHERE task_id = ? AND status IN ('queued', 'running')
            """, (status, timestamp(), error, task_id))

    @staticmethod
    def run_status(task: dict) -> dict:
        path = Path(task["project_root"]) / run_path(task["task_id"], "pipeline_status.json")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return payload if isinstance(payload, dict) and payload.get("run_id") == task["task_id"] else {}

    def reap_stale(self, stale_after: float = STALE_SECONDS) -> None:
        cutoff = time.time() - stale_after
        with self.connect() as db:
            rows = db.execute("""
                SELECT * FROM tasks WHERE status IN ('queued', 'running') AND heartbeat < ?
            """, (cutoff,)).fetchall()
        for row in rows:
            task = dict(row)
            try:
                with exclusive_lock(Path(task["project_root"]) / ".ara-project.lock"):
                    state = self.run_status(task)
                    status = {"completed": "completed", "error": "failed"}.get(state.get("state"), "interrupted")
                    error = state.get("error")
                    if status == "interrupted":
                        error = "Worker heartbeat stopped. Resume using saved stage checkpoints."
                    completed_at = timestamp()
                    with self.connect() as db:
                        changed = db.execute("""
                            UPDATE tasks SET status = ?, completed_at = ?, error = ?
                            WHERE task_id = ? AND status IN ('queued', 'running') AND heartbeat < ?
                        """, (status, completed_at, error, task["task_id"], cutoff)).rowcount
                    if changed and status == "interrupted" and state:
                        self.record_interruption(task, state, completed_at, error)
            except LockBusy:
                continue

    @staticmethod
    def record_interruption(task: dict, status: dict, completed_at: str, error: str) -> None:
        root = Path(task["project_root"])
        run_id = task["task_id"]
        fields = {"state": "interrupted", "updated_at": completed_at,
                  "completed_at": completed_at, "message": error}
        atomic_write_json(root / run_path(run_id, "pipeline_status.json"), {**status, **fields})
        for name in ("pipeline_status.json", "pipeline_run.json", run_path(run_id, "pipeline_run.json")):
            path = root / name
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(current, dict) and current.get("run_id") == run_id:
                atomic_write_json(path, {**current, **fields})

    def log_path(self, task_id: str) -> Path:
        return self.root / "logs" / (Path(run_path(task_id)).name + ".log")

    def logs(self, task_id: str, limit: int) -> list[dict]:
        try:
            with self.log_path(task_id).open("rb") as handle:
                size = handle.seek(0, os.SEEK_END)
                handle.seek(max(0, size - 128 * 1024))
                if size > 128 * 1024:
                    handle.readline()
                lines = handle.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            return []
        entries = []
        for line in lines[-limit:]:
            time_text, _, message = line.partition("\t")
            entries.append({"timestamp": time_text if message else "", "message": message or time_text})
        return entries
