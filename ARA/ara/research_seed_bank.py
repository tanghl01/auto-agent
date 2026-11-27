"""Utilities for storing and reusing research-seed observations."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SEED_STOPWORDS = {
    "about",
    "after",
    "again",
    "among",
    "around",
    "because",
    "being",
    "between",
    "could",
    "dataset",
    "datasets",
    "during",
    "empirical",
    "evidence",
    "from",
    "have",
    "into",
    "method",
    "methods",
    "model",
    "models",
    "paper",
    "project",
    "result",
    "results",
    "score",
    "study",
    "task",
    "that",
    "their",
    "there",
    "these",
    "this",
    "under",
    "with",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def project_seed_bank_path(project_root: Path) -> Path:
    return project_root / "idea" / "seeds" / "experiment_seed_bank.json"


def global_seed_bank_dir(project_root: Path) -> Path:
    return project_root.resolve().parents[1] / "research_seed_bank"


def global_project_seed_path(project_root: Path, project_name: str) -> Path:
    return global_seed_bank_dir(project_root) / f"{project_name}.json"


def load_seed_entries(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def normalize_seed_entry(
    entry: dict[str, Any],
    *,
    source_project: str,
    source_task_id: str | None = None,
    source_stage: str = "experiment",
) -> dict[str, Any]:
    title = str(entry.get("title") or entry.get("summary") or "Untitled research seed").strip()
    summary = str(entry.get("summary") or title).strip()
    seed_type = str(entry.get("seed_type") or entry.get("type") or "observation").strip().lower()
    tags = entry.get("tags") or []
    if not isinstance(tags, list):
        tags = [str(tags)]
    normalized = {
        "seed_id": str(entry.get("seed_id") or ""),
        "source_project": source_project,
        "source_stage": source_stage,
        "source_task_id": source_task_id or entry.get("source_task_id"),
        "created_at": str(entry.get("created_at") or now_iso()),
        "title": title,
        "summary": summary,
        "seed_type": seed_type,
        "trigger": str(entry.get("trigger") or ""),
        "follow_up_questions": [str(item) for item in (entry.get("follow_up_questions") or [])],
        "tags": [str(tag).strip().lower() for tag in tags if str(tag).strip()],
        "confidence": str(entry.get("confidence") or "medium").lower(),
        "evidence_paths": [str(item) for item in (entry.get("evidence_paths") or [])],
    }
    if not normalized["seed_id"]:
        task_part = normalized["source_task_id"] or "project"
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "seed"
        normalized["seed_id"] = f"{source_project}:{task_part}:{slug}"
    return normalized


def merge_seed_entries(
    existing: list[dict[str, Any]],
    new_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for item in existing + new_entries:
        if not isinstance(item, dict):
            continue
        seed_id = str(item.get("seed_id") or "")
        if not seed_id:
            continue
        previous = merged.get(seed_id, {})
        combined = dict(previous)
        combined.update(item)
        if previous.get("follow_up_questions") or item.get("follow_up_questions"):
            questions = list(previous.get("follow_up_questions") or []) + list(item.get("follow_up_questions") or [])
            combined["follow_up_questions"] = list(dict.fromkeys(str(q) for q in questions if str(q).strip()))
        if previous.get("tags") or item.get("tags"):
            tags = list(previous.get("tags") or []) + list(item.get("tags") or [])
            combined["tags"] = list(dict.fromkeys(str(tag).strip().lower() for tag in tags if str(tag).strip()))
        if previous.get("evidence_paths") or item.get("evidence_paths"):
            paths = list(previous.get("evidence_paths") or []) + list(item.get("evidence_paths") or [])
            combined["evidence_paths"] = list(dict.fromkeys(str(path) for path in paths if str(path).strip()))
        merged[seed_id] = combined
    return sorted(
        merged.values(),
        key=lambda item: (
            str(item.get("created_at") or ""),
            str(item.get("seed_id") or ""),
        ),
        reverse=True,
    )


def write_seed_bank(project_root: Path, project_name: str, entries: list[dict[str, Any]]) -> dict[str, str]:
    project_path = project_seed_bank_path(project_root)
    project_path.parent.mkdir(parents=True, exist_ok=True)
    project_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

    global_path = global_project_seed_path(project_root, project_name)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "project_seed_bank_path": str(project_path),
        "global_seed_bank_path": str(global_path),
    }


def _topic_tokens(topic: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{4,}", (topic or "").lower())
        if token not in SEED_STOPWORDS
    }


def rank_seed_entries_for_topic(entries: list[dict[str, Any]], topic: str, limit: int = 8) -> list[dict[str, Any]]:
    topic_tokens = _topic_tokens(topic)
    if not entries or limit <= 0:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for entry in entries:
        text_blob = " ".join(
            [
                str(entry.get("title") or ""),
                str(entry.get("summary") or ""),
                " ".join(str(tag) for tag in (entry.get("tags") or [])),
                " ".join(str(item) for item in (entry.get("follow_up_questions") or [])),
            ]
        ).lower()
        overlap = sum(1 for token in topic_tokens if token in text_blob)
        scored.append((overlap, entry))

    if topic_tokens:
        scored.sort(key=lambda pair: (pair[0], str(pair[1].get("created_at") or "")), reverse=True)
        relevant = [entry for score, entry in scored if score > 0]
        if relevant:
            return relevant[:limit]

    # Fallback to the most recent seeds if no lexical match was found.
    by_time = sorted(entries, key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return by_time[:limit]


def load_ranked_seed_context(project_root: Path, topic: str, limit: int = 8) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    local_entries = load_seed_entries(project_seed_bank_path(project_root))
    entries.extend(local_entries)

    bank_dir = global_seed_bank_dir(project_root)
    if bank_dir.exists():
        for path in sorted(bank_dir.glob("*.json")):
            for item in load_seed_entries(path):
                entries.append(item)

    deduped = merge_seed_entries([], entries)
    return rank_seed_entries_for_topic(deduped, topic, limit=limit)
