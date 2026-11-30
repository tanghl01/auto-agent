"""Cross-process stage concurrency control for ARA pipelines."""

from __future__ import annotations

import logging
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from ara.file_lock import LockBusy, exclusive_lock
from typing import Any, Iterator

logger = logging.getLogger("ara.stage_limiter")


@dataclass
class StageSlot:
    """Represents an acquired stage execution slot."""

    stage: str
    slot_index: int
    lock_path: Path
    waited_seconds: float


def _resolve_lock_dir(cfg: dict[str, Any]) -> Path:
    parallel_cfg = cfg.get("parallel_runtime", {})
    lock_dir = parallel_cfg.get("lock_dir")
    if lock_dir:
        path = Path(lock_dir)
        if path.is_absolute():
            return path
        projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
        return (projects_dir.parent / path).resolve()
    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    return projects_dir.parent / ".ara_stage_locks"


def _stage_limit(cfg: dict[str, Any], stage: str) -> int | None:
    parallel_cfg = cfg.get("parallel_runtime", {})
    if not parallel_cfg.get("enabled", True):
        return None
    limits = parallel_cfg.get("stage_limits", {})
    limit = limits.get(stage)
    if limit is None:
        return None
    try:
        parsed = int(limit)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


@contextmanager
def acquire_stage_slot(
    cfg: dict[str, Any],
    stage: str,
    owner: str,
) -> Iterator[StageSlot | None]:
    """Acquire a stage slot according to configured concurrency limits."""

    limit = _stage_limit(cfg, stage)
    if limit is None:
        yield None
        return

    parallel_cfg = cfg.get("parallel_runtime", {})
    poll_seconds = float(parallel_cfg.get("poll_seconds", 5))
    lock_dir = _resolve_lock_dir(cfg) / stage
    lock_dir.mkdir(parents=True, exist_ok=True)

    start_time = time.monotonic()
    wait_logged = False

    while True:
        for slot_index in range(limit):
            lock_path = lock_dir / f"slot_{slot_index}.lock"
            with ExitStack() as stack:
                try:
                    stack.enter_context(exclusive_lock(lock_path))
                except LockBusy:
                    continue

                waited = time.monotonic() - start_time
                slot = StageSlot(stage, slot_index, lock_path, waited)
                logger.info(
                    "Acquired stage slot: stage=%s slot=%d owner=%s waited=%.1fs",
                    stage,
                    slot_index,
                    owner,
                    waited,
                )
                yield slot
            return

        if not wait_logged:
            logger.info(
                "Waiting for stage slot: stage=%s owner=%s limit=%d",
                stage,
                owner,
                limit,
            )
            wait_logged = True
        time.sleep(poll_seconds)
