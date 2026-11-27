from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import csv
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXCLUDED_PROJECT_PREFIXES = (
    "umbrellascreen-20260419",
    "review-stability-local-self-review-20260419",
    "broadscreen-",
    "broadscreen2-",
)

KEYWORD_GROUPS = {
    "scope": [r"\bscope\b", r"\bnarrow\b", r"\bexternal valid", r"\bclaim", r"\bovergeneral"],
    "baseline": [r"\bbaseline\b", r"\bcomparison\b", r"\bcontrol\b", r"\bstronger baseline"],
    "novelty": [r"\bnovel", r"\boriginal", r"\bnew\b"],
    "method": [r"\bmethod", r"\breproduc", r"\bprotocol", r"\bdefinition", r"\bspecif", r"\bunderspecified"],
    "data": [r"\bdataset", r"\bdata\b", r"\bbenchmark\b", r"\bprompts?\b"],
    "stats": [r"\bseed", r"\bsplit", r"\bbootstrap", r"\bconfidence interval", r"\bvariance\b", r"\bsignificance\b"],
    "compute": [r"\bgpu\b", r"\bruntime\b", r"\bbudget\b", r"\bcompute\b", r"\bmemory\b"],
    "writing": [r"\bclarity\b", r"\bnotation", r"\bwriting\b", r"\bappendix\b", r"\bexample\b"],
}

LABELS = ("continue", "minimal_repair", "stop")


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def safe_read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="latin-1")
        except Exception:
            return None
    except Exception:
        return None


def load_json(path: Path) -> Any:
    text = safe_read_text(path)
    if text is None:
        raise ValueError(f"Could not read {path}")
    return json.loads(text)


def path_relative_to(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


def normalize_text_list(value: Any) -> list[str]:
    items: list[str] = []
    for item in as_list(value):
        if isinstance(item, dict):
            text = item.get("request") or item.get("text") or item.get("message") or ""
        else:
            text = str(item)
        text = text.strip()
        if text:
            items.append(text)
    return items


def get_nested(mapping: Any, *keys: str, default: Any = None) -> Any:
    current = mapping
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def flatten_numeric(obj: Any, prefix: str = "") -> dict[str, float]:
    out: dict[str, float] = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            name = f"{prefix}{key}" if not prefix else f"{prefix}.{key}"
            out.update(flatten_numeric(value, name))
    elif isinstance(obj, list):
        return out
    elif isinstance(obj, bool):
        out[prefix] = float(int(obj))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if math.isfinite(float(obj)):
            out[prefix] = float(obj)
    return out


def mean_or_none(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(sum(clean) / len(clean))


def median_or_none(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(statistics.median(clean))


def keyword_flags(texts: list[str]) -> dict[str, int]:
    blob = " ".join(texts).lower()
    flags: dict[str, int] = {}
    for group, patterns in KEYWORD_GROUPS.items():
        flags[f"flag_{group}"] = int(any(re.search(pattern, blob) for pattern in patterns))
    return flags


def summarize_tasks(tasks: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {
        "planned_task_count": float(len(tasks)),
        "planned_training_task_count": 0.0,
        "planned_analysis_task_count": 0.0,
        "planned_baseline_task_count": 0.0,
        "planned_experiment_task_count": 0.0,
        "planned_low_compute_tasks": 0.0,
        "planned_medium_compute_tasks": 0.0,
        "planned_high_compute_tasks": 0.0,
    }
    for task in tasks:
        if not isinstance(task, dict):
            continue
        task_type = str(task.get("type", "")).strip().lower()
        compute = str(task.get("estimated_compute", "")).strip().lower()
        if "train" in task_type:
            out["planned_training_task_count"] += 1.0
        if task_type == "analysis":
            out["planned_analysis_task_count"] += 1.0
        if task_type == "baseline":
            out["planned_baseline_task_count"] += 1.0
        if task_type == "experiment":
            out["planned_experiment_task_count"] += 1.0
        if compute in {"low", "medium", "high"}:
            out[f"planned_{compute}_compute_tasks"] += 1.0
    return out


def find_projects_root(script_path: Path) -> Path:
    for ancestor in [script_path.parent] + list(script_path.parents):
        if ancestor.name == "projects" and ancestor.is_dir():
            return ancestor
        candidate = ancestor / "projects"
        if candidate.is_dir():
            return candidate
    raise RuntimeError("Could not locate projects root from script path")


@dataclass
class ProjectArtifacts:
    project_dir: Path
    history: dict[str, Any] | None
    revision_status: dict[str, Any] | None
    writing_status: dict[str, Any] | None
    pipeline_results: dict[str, Any] | None
    results_summary: dict[str, Any] | None
    budget_files: list[Path]
    revision_plan_files: list[Path]
    review_files: list[Path]
    review_batch_files: list[Path]
    exp_status_files: list[Path]


def collect_project_artifacts(project_dir: Path) -> ProjectArtifacts:
    writing_dir = project_dir / "writing"
    revisions_dir = writing_dir / "revisions"
    exp_dir = project_dir / "exp"
    history = None
    revision_status = None
    writing_status = None
    pipeline_results = None
    results_summary = None
    try:
        if (revisions_dir / "history.json").exists():
            history = load_json(revisions_dir / "history.json")
    except Exception:
        history = None
    try:
        if (revisions_dir / "status.json").exists():
            revision_status = load_json(revisions_dir / "status.json")
    except Exception:
        revision_status = None
    try:
        if (writing_dir / "status.json").exists():
            writing_status = load_json(writing_dir / "status.json")
    except Exception:
        writing_status = None
    try:
        if (project_dir / "pipeline_results.json").exists():
            pipeline_results = load_json(project_dir / "pipeline_results.json")
    except Exception:
        pipeline_results = None
    try:
        if (exp_dir / "results_summary.json").exists():
            results_summary = load_json(exp_dir / "results_summary.json")
    except Exception:
        results_summary = None
    budget_files = sorted(revisions_dir.glob("round_*/budget_guardrail*.json"))
    revision_plan_files = sorted(exp_dir.glob("*revision*_task_plan*.json")) + sorted(exp_dir.glob("*round*_task_plan*.json"))
    review_files = sorted(revisions_dir.glob("round_*/review.json"))
    review_batch_files = sorted(project_dir.glob("review_batches/**/review.json"))
    exp_status_files = sorted(exp_dir.glob("*/status.json"))
    return ProjectArtifacts(
        project_dir=project_dir,
        history=history,
        revision_status=revision_status,
        writing_status=writing_status,
        pipeline_results=pipeline_results,
        results_summary=results_summary,
        budget_files=budget_files,
        revision_plan_files=revision_plan_files,
        review_files=review_files,
        review_batch_files=review_batch_files,
        exp_status_files=exp_status_files,
    )


def summarize_results_summary(payload: dict[str, Any] | None) -> dict[str, float]:
    features: dict[str, float] = {}
    if not isinstance(payload, dict):
        return features
    tasks = payload.get("tasks")
    if not isinstance(tasks, dict):
        return features
    features["results_summary_task_count"] = float(len(tasks))
    status_counts = Counter()
    numeric_values: defaultdict[str, list[float]] = defaultdict(list)
    all_prefixes: defaultdict[str, set[str]] = defaultdict(set)
    for task_name, task_payload in tasks.items():
        if not isinstance(task_payload, dict):
            continue
        status = str(task_payload.get("status", "")).strip().lower()
        if status:
            status_counts[status] += 1
        if get_nested(task_payload, "summary") and isinstance(task_payload["summary"], dict):
            for key, value in flatten_numeric(task_payload["summary"], prefix="summary").items():
                numeric_values[key].append(value)
        for key, value in flatten_numeric(task_payload).items():
            numeric_values[key].append(value)
        prefix_family = task_payload.get("available_metric_prefix_columns")
        if isinstance(prefix_family, dict):
            for family, cols in prefix_family.items():
                if isinstance(cols, list):
                    all_prefixes[str(family)].update(str(col) for col in cols)
    for status, count in status_counts.items():
        features[f"results_status_{status}_count"] = float(count)
    for family, cols in sorted(all_prefixes.items()):
        features[f"available_metric_family_count::{family}"] = float(len(cols))
    for key, values in numeric_values.items():
        if len(values) <= 1:
            features[f"results_metric::{key}"] = float(values[0])
        else:
            avg = mean_or_none(values)
            if avg is not None:
                features[f"results_metric_mean::{key}"] = avg
    return features


def summarize_pipeline_results(payload: dict[str, Any] | None) -> dict[str, float]:
    features: dict[str, float] = {}
    if not isinstance(payload, dict):
        return features
    revision = payload.get("revision")
    if not isinstance(revision, dict):
        return features
    for key, value in flatten_numeric(revision).items():
        features[f"pipeline_revision::{key}"] = value
    history = revision.get("revision_history")
    if isinstance(history, list):
        features["pipeline_revision_history_count"] = float(len(history))
    return features


def parse_review_state(
    review_path: Path,
    project_name: str,
    artifacts: ProjectArtifacts,
    projects_root: Path,
    history_by_round: dict[int, dict[str, Any]],
    state_group: str,
) -> dict[str, Any] | None:
    try:
        review = load_json(review_path)
    except Exception as exc:
        return {
            "project": project_name,
            "state_id": f"{project_name}:{state_group}:{review_path.parent.name}",
            "state_group": state_group,
            "review_path": path_relative_to(review_path, projects_root),
            "parse_error": str(exc),
        }
    if not isinstance(review, dict):
        return None

    round_match = re.search(r"round_(\d+)", str(review_path))
    review_round = int(round_match.group(1)) if round_match else None
    batch_name = review_path.parent.name
    scores = review.get("scores") if isinstance(review.get("scores"), dict) else {}
    publishability = review.get("publishability_summary") if isinstance(review.get("publishability_summary"), dict) else {}
    weaknesses = normalize_text_list(review.get("weaknesses"))
    required_changes = normalize_text_list(review.get("required_changes"))
    change_requests = as_list(review.get("change_requests"))
    action_history = history_by_round.get(review_round or -1, {})
    scientific_change_requests = 0
    text_only_change_requests = 0
    prioritized_requests = 0
    for item in change_requests:
        if isinstance(item, dict):
            if item.get("text_only") is True:
                text_only_change_requests += 1
            else:
                scientific_change_requests += 1
            if str(item.get("priority", "")).strip():
                prioritized_requests += 1
        else:
            scientific_change_requests += 1

    all_texts = weaknesses + required_changes + normalize_text_list(change_requests)
    row: dict[str, Any] = {
        "project": project_name,
        "state_id": f"{project_name}:{state_group}:{review_round if review_round is not None else batch_name}",
        "state_group": state_group,
        "review_round": review_round,
        "review_path": path_relative_to(review_path, projects_root),
        "batch_name": batch_name,
        "review_parent_dir": review_path.parent.name,
        "overall": float(scores.get("overall")) if scores.get("overall") is not None else None,
        "clarity": float(scores.get("clarity")) if scores.get("clarity") is not None else None,
        "soundness": float(scores.get("soundness")) if scores.get("soundness") is not None else None,
        "significance": float(scores.get("significance")) if scores.get("significance") is not None else None,
        "novelty": float(scores.get("novelty")) if scores.get("novelty") is not None else None,
        "weakness_count": len(weaknesses),
        "required_change_count": len(required_changes),
        "change_request_count": len(change_requests),
        "scientific_gap_count_local": scientific_change_requests,
        "text_only_change_count": text_only_change_requests,
        "prioritized_change_count": prioritized_requests,
        "publishability_text_ready": int(bool(publishability.get("text_ready"))),
        "publishability_scientific_ready": int(bool(publishability.get("scientific_ready"))),
        "has_blocking_reason": int(bool(str(publishability.get("blocking_reason", "")).strip())),
        "strength_count": len(normalize_text_list(review.get("strengths"))),
        "section_feedback_count": len(review.get("section_feedback", {})) if isinstance(review.get("section_feedback"), dict) else 0,
        "external_review_match_score": (
            float(get_nested(review, "external_review", "match_score"))
            if get_nested(review, "external_review", "match_score") is not None
            else None
        ),
        "history_changes_made": int(bool(action_history.get("changes_made"))),
        "history_main_tex_revised": int(bool(action_history.get("main_tex_revised"))),
        "history_repair_performed": int(bool(action_history.get("repair_performed"))),
        "history_sections_revised_count": len(as_list(action_history.get("sections_revised"))),
        "history_action_plan_request_count": len(as_list(get_nested(action_history, "action_plan", "text_edit_requests", default=[]))),
    }
    row.update(keyword_flags(all_texts + [str(publishability.get("blocking_reason", ""))]))
    return row


def collect_rows(project_dir: Path, projects_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    project_name = project_dir.name
    artifacts = collect_project_artifacts(project_dir)
    rows: list[dict[str, Any]] = []
    history = artifacts.history if isinstance(artifacts.history, dict) else {}
    history_entries = history.get("history") if isinstance(history.get("history"), list) else []
    history_by_round: dict[int, dict[str, Any]] = {}
    for entry in history_entries:
        if isinstance(entry, dict) and entry.get("round") is not None:
            try:
                history_by_round[int(entry["round"])] = entry
            except Exception:
                continue

    for review_path in artifacts.review_files:
        row = parse_review_state(
            review_path=review_path,
            project_name=project_name,
            artifacts=artifacts,
            projects_root=projects_root,
            history_by_round=history_by_round,
            state_group="revision_review",
        )
        if row:
            rows.append(row)
    for review_path in artifacts.review_batch_files:
        row = parse_review_state(
            review_path=review_path,
            project_name=project_name,
            artifacts=artifacts,
            projects_root=projects_root,
            history_by_round=history_by_round,
            state_group="review_batch",
        )
        if row:
            rows.append(row)

    budget_payloads: list[dict[str, Any]] = []
    for budget_path in artifacts.budget_files:
        try:
            payload = load_json(budget_path)
            if isinstance(payload, dict):
                budget_payloads.append(payload)
        except Exception:
            continue
    budget_features: defaultdict[str, list[float]] = defaultdict(list)
    for payload in budget_payloads:
        for key, value in flatten_numeric(payload.get("budget", {}), prefix="budget").items():
            budget_features[key].append(value)
        for key, value in flatten_numeric({k: v for k, v in payload.items() if k != "budget"}).items():
            budget_features[f"budget_file::{key}"].append(value)
        for key, value in summarize_tasks(as_list(payload.get("tasks"))).items():
            budget_features[key].append(value)

    plan_features: defaultdict[str, list[float]] = defaultdict(list)
    for plan_path in artifacts.revision_plan_files:
        try:
            payload = load_json(plan_path)
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        for key, value in flatten_numeric(payload.get("resource_requirements", {}), prefix="resources").items():
            plan_features[key].append(value)
        for key, value in summarize_tasks(as_list(payload.get("tasks"))).items():
            plan_features[key].append(value)
        plan_features["plan_file_count"].append(1.0)
        task_types = [str(task.get("type", "")).lower() for task in as_list(payload.get("tasks")) if isinstance(task, dict)]
        if task_types:
            plan_features["plan_unique_task_types"].append(float(len(set(t for t in task_types if t))))

    project_features: dict[str, Any] = {
        "project_dir": path_relative_to(project_dir, projects_root),
        "has_history": int(bool(history)),
        "rounds_completed": int(history.get("rounds_completed", 0) or 0) if history else 0,
        "best_known_score": float(history.get("best_score")) if history.get("best_score") is not None else None,
        "final_known_score": float(history.get("final_score")) if history.get("final_score") is not None else None,
        "accepted": int(bool(history.get("accepted"))) if history else 0,
        "history_scientific_gap_count": int(history.get("scientific_gap_count", 0) or 0) if history else 0,
        "target_self_review_score": (
            float(history.get("target_self_review_score")) if history.get("target_self_review_score") is not None else None
        ),
        "revision_status_state": str(get_nested(artifacts.revision_status or {}, "state", default="") or ""),
        "revision_status_step": str(get_nested(artifacts.revision_status or {}, "step", default="") or ""),
        "writing_status_state": str(get_nested(artifacts.writing_status or {}, "state", default="") or ""),
        "writing_status_step": str(get_nested(artifacts.writing_status or {}, "step", default="") or ""),
        "review_file_count": len(artifacts.review_files),
        "review_batch_file_count": len(artifacts.review_batch_files),
        "exp_status_file_count": len(artifacts.exp_status_files),
        "budget_file_count": len(artifacts.budget_files),
        "revision_plan_file_count": len(artifacts.revision_plan_files),
    }
    for key, values in budget_features.items():
        avg = mean_or_none(values)
        if avg is not None:
            project_features[key] = avg
    for key, values in plan_features.items():
        avg = mean_or_none(values)
        if avg is not None:
            project_features[key] = avg
    project_features.update(summarize_results_summary(artifacts.results_summary))
    project_features.update(summarize_pipeline_results(artifacts.pipeline_results))

    exp_status_counter = Counter()
    for status_path in artifacts.exp_status_files:
        try:
            payload = load_json(status_path)
        except Exception:
            continue
        if isinstance(payload, dict):
            status = str(payload.get("status", "")).strip().lower()
            if status:
                exp_status_counter[status] += 1
    for status, count in exp_status_counter.items():
        project_features[f"exp_status_{status}_count"] = count
    project_features["exp_status_success_fraction"] = (
        float(exp_status_counter.get("success", 0) / max(sum(exp_status_counter.values()), 1))
        if exp_status_counter
        else 0.0
    )

    return rows, project_features


def attach_project_context(rows: list[dict[str, Any]], project_features: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for row in rows:
        project = row.get("project")
        context = project_features.get(str(project), {})
        merged = dict(context)
        merged.update(row)
        enriched.append(merged)
    return enriched


def sort_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
        review_round = row.get("review_round")
        round_key = int(review_round) if isinstance(review_round, int) else 10**9
        path_key = str(row.get("review_path", ""))
        return (str(row.get("project", "")), round_key, str(row.get("state_group", "")), path_key)

    return sorted(rows, key=sort_key)


def fill_project_progress(rows: list[dict[str, Any]]) -> None:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project"))].append(row)
    for project, project_rows in grouped.items():
        project_rows.sort(key=lambda r: (r.get("review_round") if isinstance(r.get("review_round"), int) else 10**9, str(r.get("review_path", ""))))
        running_best = None
        for idx, row in enumerate(project_rows, start=1):
            overall = row.get("overall")
            if isinstance(overall, (int, float)):
                running_best = overall if running_best is None else max(running_best, float(overall))
            row["state_index"] = idx
            row["states_in_project"] = len(project_rows)
            row["prefix_best_overall"] = running_best
            best_known = row.get("best_known_score")
            final_known = row.get("final_known_score")
            row["delta_to_best"] = (
                float(best_known) - float(overall)
                if isinstance(best_known, (int, float)) and isinstance(overall, (int, float))
                else None
            )
            row["delta_to_final"] = (
                float(final_known) - float(overall)
                if isinstance(final_known, (int, float)) and isinstance(overall, (int, float))
                else None
            )
            row["remaining_states_after"] = len(project_rows) - idx


def find_next_history_entry(row: dict[str, Any], history_entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    current_round = row.get("review_round")
    if not isinstance(current_round, int):
        return None
    candidates: list[dict[str, Any]] = []
    for entry in history_entries:
        if not isinstance(entry, dict):
            continue
        try:
            round_num = int(entry.get("round"))
        except Exception:
            continue
        if round_num > current_round:
            candidates.append(entry)
    if not candidates:
        return None
    return sorted(candidates, key=lambda x: int(x.get("round", 10**9)))[0]


def assign_labels(rows: list[dict[str, Any]], histories: dict[str, dict[str, Any]]) -> None:
    for row in rows:
        best_known = row.get("best_known_score")
        final_known = row.get("final_known_score")
        overall = row.get("overall")

        if isinstance(best_known, (int, float)) and best_known >= 6.0:
            original_label = "continue"
        elif (
            isinstance(row.get("delta_to_best"), (int, float))
            and float(row["delta_to_best"]) >= 1.0
        ) or (
            isinstance(final_known, (int, float))
            and isinstance(overall, (int, float))
            and float(final_known) >= float(overall) + 0.5
        ):
            original_label = "minimal_repair"
        else:
            original_label = "stop"
        row["original_score_label"] = original_label

        history = histories.get(str(row.get("project")), {})
        history_entries = history.get("history") if isinstance(history.get("history"), list) else []
        next_entry = find_next_history_entry(row, history_entries)
        current_round = row.get("review_round")
        current_entry = None
        if isinstance(current_round, int):
            for entry in history_entries:
                if isinstance(entry, dict) and entry.get("round") == current_round:
                    current_entry = entry
                    break

        eventually_accepted = int(bool(history.get("accepted")))
        later_round_exists = int(next_entry is not None)
        later_changes_made = int(bool(next_entry and next_entry.get("changes_made")))
        later_sections_revised = len(as_list(get_nested(next_entry or {}, "sections_revised", default=[])))
        current_blockers = (
            int(row.get("scientific_gap_count_local", 0))
            + int(row.get("has_blocking_reason", 0))
            + int(1 - int(row.get("publishability_scientific_ready", 0)))
        )
        next_required_change_count = None
        if next_entry and isinstance(get_nested(next_entry, "scores", "overall"), (int, float)):
            row["next_round_overall"] = float(get_nested(next_entry, "scores", "overall"))
        else:
            row["next_round_overall"] = None
        row["eventually_accepted"] = eventually_accepted
        row["later_round_exists"] = later_round_exists
        row["later_changes_made"] = later_changes_made
        row["later_sections_revised_count"] = later_sections_revised
        row["current_blocker_proxy_count"] = current_blockers

        if next_entry:
            action_plan_requests = len(as_list(get_nested(next_entry, "action_plan", "text_edit_requests", default=[])))
            row["next_action_plan_request_count"] = action_plan_requests
        else:
            row["next_action_plan_request_count"] = 0

        if eventually_accepted and (later_round_exists or int(row.get("publishability_scientific_ready", 0)) == 1):
            alt_label = "continue"
        elif later_round_exists and (later_changes_made or later_sections_revised >= 2):
            alt_label = "minimal_repair"
        elif current_entry and bool(current_entry.get("changes_made")) and int(row.get("accepted", 0)) == 0:
            alt_label = "minimal_repair"
        else:
            alt_label = "stop"
        row["alternative_revision_label"] = alt_label

        blocker_pressure = int(row.get("scientific_gap_count_local", 0)) + int(row.get("required_change_count", 0))
        text_ready = int(row.get("publishability_text_ready", 0))
        scientific_ready = int(row.get("publishability_scientific_ready", 0))
        if eventually_accepted or (scientific_ready and text_ready):
            evidential_label = "continue"
        elif later_round_exists and blocker_pressure <= 12 and int(row.get("flag_method", 0) + row.get("flag_data", 0) + row.get("flag_stats", 0)) <= 2:
            evidential_label = "minimal_repair"
        elif later_round_exists and later_changes_made and blocker_pressure <= 20:
            evidential_label = "minimal_repair"
        else:
            evidential_label = "stop"
        row["alternative_evidence_label"] = evidential_label


def label_agreement(rows: list[dict[str, Any]], left_key: str, right_key: str) -> dict[str, Any]:
    pairs = [(str(row.get(left_key, "")), str(row.get(right_key, ""))) for row in rows if row.get(left_key) and row.get(right_key)]
    total = len(pairs)
    agreement = sum(1 for a, b in pairs if a == b)
    confusion: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for a, b in pairs:
        confusion[a][b] += 1
    return {
        "left_label": left_key,
        "right_label": right_key,
        "n": total,
        "agreement_rate": float(agreement / total) if total else None,
        "confusion": {k: dict(v) for k, v in sorted(confusion.items())},
    }


def choose_earliest_actionable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project"))].append(row)
    selected: list[dict[str, Any]] = []
    for project_rows in grouped.values():
        project_rows = sorted(project_rows, key=lambda r: (r.get("state_index", 10**9), str(r.get("review_path", ""))))
        actionable = [
            r for r in project_rows
            if str(r.get("original_score_label")) != "stop"
            or str(r.get("alternative_revision_label")) != "stop"
            or int(r.get("required_change_count", 0)) > 0
        ]
        selected.append(actionable[0] if actionable else project_rows[0])
    return sort_rows(selected)


def choose_latest(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project"))].append(row)
    selected = []
    for project_rows in grouped.values():
        project_rows = sorted(project_rows, key=lambda r: (r.get("state_index", 10**9), str(r.get("review_path", ""))))
        selected.append(project_rows[-1])
    return sort_rows(selected)


def choose_highest_score(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project"))].append(row)
    selected = []
    for project_rows in grouped.values():
        def score_key(r: dict[str, Any]) -> tuple[float, float]:
            overall = r.get("overall")
            idx = r.get("state_index", 0)
            return (float(overall) if isinstance(overall, (int, float)) else -1e9, float(idx))
        selected.append(max(project_rows, key=score_key))
    return sort_rows(selected)


def build_lopo_folds(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    projects = sorted({str(row.get("project")) for row in rows})
    folds = []
    for project in projects:
        folds.append(
            {
                "fold_id": f"holdout::{project}",
                "holdout_project": project,
                "train_projects": [p for p in projects if p != project],
                "test_projects": [project],
                "n_train_projects": len(projects) - 1,
                "n_test_projects": 1,
                "n_train_rows": sum(1 for row in rows if str(row.get("project")) != project),
                "n_test_rows": sum(1 for row in rows if str(row.get("project")) == project),
            }
        )
    return folds


def detect_research_seed(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    accepted_rows = [r for r in rows if int(r.get("eventually_accepted", 0)) == 1]
    if not accepted_rows:
        return None
    contradiction_rows = [
        r for r in accepted_rows
        if str(r.get("original_score_label")) == "stop" and str(r.get("alternative_revision_label")) == "continue"
    ]
    rate = len(contradiction_rows) / len(accepted_rows)
    if len(contradiction_rows) < 3 or rate < 0.25:
        return None
    evidence_paths = [str(r.get("review_path")) for r in contradiction_rows[:10] if r.get("review_path")]
    return {
        "title": "Score-derived stop labels conflict with successful revision trajectories",
        "summary": (
            f"{len(contradiction_rows)} of {len(accepted_rows)} accepted-state rows were labeled `stop` by the original "
            f"score-derived target but `continue` by the revision-outcome target, suggesting the score label may understate actionable recovery."
        ),
        "seed_type": "label_contradiction",
        "trigger": {
            "accepted_rows": len(accepted_rows),
            "contradiction_rows": len(contradiction_rows),
            "contradiction_rate_within_accepted": rate,
        },
        "follow_up_questions": [
            "Does this contradiction concentrate in low-initial-score but high-editability papers?",
            "Would project-level policies trained on revision-outcome labels recover more accepted projects under fixed intervention budgets?",
            "Which blocker families most often convert from apparent stop states into successful revisions?",
        ],
        "tags": ["label-leakage", "retrospective-triage", "revision-success", "project-level-evaluation"],
        "confidence": 0.77,
        "evidence_paths": evidence_paths,
    }


def sanitize_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, 6)
    if isinstance(value, Path):
        return str(value)
    return value


def rows_to_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            clean = {k: sanitize_value(v) for k, v in row.items()}
            handle.write(json.dumps(clean, ensure_ascii=False) + "\n")


def rows_to_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: sanitize_value(row.get(k)) for k in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def per_project_label_view(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project"))].append(row)
    out = []
    for project, project_rows in sorted(grouped.items()):
        original_counts = Counter(str(r.get("original_score_label")) for r in project_rows)
        alt_counts = Counter(str(r.get("alternative_revision_label")) for r in project_rows)
        evidence_counts = Counter(str(r.get("alternative_evidence_label")) for r in project_rows)
        accepted = int(project_rows[0].get("accepted", 0))
        out.append(
            {
                "project": project,
                "n_states": len(project_rows),
                "accepted": accepted,
                "best_known_score": sanitize_value(project_rows[0].get("best_known_score")),
                "final_known_score": sanitize_value(project_rows[0].get("final_known_score")),
                "original_majority_label": original_counts.most_common(1)[0][0] if original_counts else None,
                "alternative_revision_majority_label": alt_counts.most_common(1)[0][0] if alt_counts else None,
                "alternative_evidence_majority_label": evidence_counts.most_common(1)[0][0] if evidence_counts else None,
                "original_continue_share": round(original_counts.get("continue", 0) / max(len(project_rows), 1), 6),
                "alt_revision_continue_share": round(alt_counts.get("continue", 0) / max(len(project_rows), 1), 6),
                "alt_evidence_continue_share": round(evidence_counts.get("continue", 0) / max(len(project_rows), 1), 6),
            }
        )
    return out


def main() -> None:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    projects_root = find_projects_root(script_path)

    safe_print(f"[{utc_now_iso()}] scanning projects under {projects_root}")
    project_dirs = [
        path for path in sorted(projects_root.iterdir())
        if path.is_dir() and not any(path.name.startswith(prefix) for prefix in EXCLUDED_PROJECT_PREFIXES)
    ]

    all_rows: list[dict[str, Any]] = []
    project_feature_map: dict[str, dict[str, Any]] = {}
    histories: dict[str, dict[str, Any]] = {}
    project_scan_errors: list[dict[str, str]] = []

    for project_dir in project_dirs:
        try:
            rows, project_features = collect_rows(project_dir, projects_root)
            if project_features.get("has_history"):
                artifacts = collect_project_artifacts(project_dir)
                if isinstance(artifacts.history, dict):
                    histories[project_dir.name] = artifacts.history
            if rows:
                all_rows.extend(rows)
                project_feature_map[project_dir.name] = project_features
                safe_print(f"[{utc_now_iso()}] indexed {project_dir.name}: {len(rows)} states")
        except Exception as exc:
            project_scan_errors.append({"project": project_dir.name, "error": str(exc)})
            safe_print(f"[{utc_now_iso()}] warning: failed to scan {project_dir.name}: {exc}")

    if not all_rows:
        results = {
            "status": "error",
            "message": "No eligible project states were found",
            "projects_root": str(projects_root),
            "project_scan_errors": project_scan_errors,
        }
        write_json(out_dir / "results.json", results)
        safe_print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    rows = attach_project_context(all_rows, project_feature_map)
    rows = sort_rows(rows)
    fill_project_progress(rows)
    assign_labels(rows, histories)

    earliest_rows = choose_earliest_actionable(rows)
    latest_rows = choose_latest(rows)
    best_score_rows = choose_highest_score(rows)
    folds_full = build_lopo_folds(rows)
    folds_earliest = build_lopo_folds(earliest_rows)
    folds_latest = build_lopo_folds(latest_rows)
    folds_best = build_lopo_folds(best_score_rows)

    safe_print(f"[{utc_now_iso()}] writing datasets and audits")

    full_csv = out_dir / "project_state_audit_dataset.csv"
    full_jsonl = out_dir / "project_state_audit_dataset.jsonl"
    earliest_csv = out_dir / "earliest_actionable_state_only.csv"
    latest_csv = out_dir / "one_state_per_project_latest.csv"
    best_csv = out_dir / "one_state_per_project_best_score.csv"
    project_view_csv = out_dir / "project_level_label_view.csv"
    folds_json = out_dir / "evaluation_splits.json"
    agreement_json = out_dir / "label_agreement_summary.json"

    rows_to_csv(full_csv, rows)
    rows_to_jsonl(full_jsonl, rows)
    rows_to_csv(earliest_csv, earliest_rows)
    rows_to_csv(latest_csv, latest_rows)
    rows_to_csv(best_csv, best_score_rows)
    rows_to_csv(project_view_csv, per_project_label_view(rows))

    split_payload = {
        "leave_one_project_out_full": folds_full,
        "leave_one_project_out_earliest_actionable": folds_earliest,
        "leave_one_project_out_latest": folds_latest,
        "leave_one_project_out_best_score": folds_best,
    }
    write_json(folds_json, split_payload)

    agreement_payload = {
        "original_vs_alternative_revision": label_agreement(rows, "original_score_label", "alternative_revision_label"),
        "original_vs_alternative_evidence": label_agreement(rows, "original_score_label", "alternative_evidence_label"),
        "alternative_revision_vs_evidence": label_agreement(rows, "alternative_revision_label", "alternative_evidence_label"),
    }
    write_json(agreement_json, agreement_payload)

    label_counts = {
        "original_score_label": dict(Counter(str(row.get("original_score_label")) for row in rows)),
        "alternative_revision_label": dict(Counter(str(row.get("alternative_revision_label")) for row in rows)),
        "alternative_evidence_label": dict(Counter(str(row.get("alternative_evidence_label")) for row in rows)),
    }

    surprising_seed = detect_research_seed(rows)
    if surprising_seed is not None:
        write_json(out_dir / "research_seed.json", surprising_seed)

    results = {
        "status": "ok",
        "generated_at": utc_now_iso(),
        "script_path": str(script_path),
        "projects_root": str(projects_root),
        "n_projects_scanned": len(project_dirs),
        "n_projects_with_states": len({str(row.get("project")) for row in rows}),
        "n_project_states": len(rows),
        "n_earliest_actionable_rows": len(earliest_rows),
        "n_latest_rows": len(latest_rows),
        "n_best_score_rows": len(best_score_rows),
        "n_lopo_folds": len(folds_full),
        "label_counts": label_counts,
        "agreement_summary": agreement_payload,
        "artifacts": {
            "full_dataset_csv": full_csv.name,
            "full_dataset_jsonl": full_jsonl.name,
            "earliest_actionable_csv": earliest_csv.name,
            "latest_state_csv": latest_csv.name,
            "best_score_state_csv": best_csv.name,
            "project_level_view_csv": project_view_csv.name,
            "evaluation_splits_json": folds_json.name,
            "label_agreement_summary_json": agreement_json.name,
        },
        "project_scan_errors": project_scan_errors,
    }
    if surprising_seed is not None:
        results["research_seed"] = surprising_seed

    write_json(out_dir / "results.json", results)
    safe_print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        safe_print(json.dumps({"status": "interrupted"}, ensure_ascii=False))
        raise
    except Exception as exc:
        payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", payload)
        except Exception:
            pass
        safe_print(json.dumps(payload, ensure_ascii=False, indent=2))
        raise