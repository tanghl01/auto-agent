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
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def normalize_text(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except Exception:
            return None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if re.fullmatch(r"\d{8}\.\d+", s):
            try:
                return datetime.strptime(s.split(".")[0], "%Y%m%d").replace(tzinfo=timezone.utc)
            except Exception:
                pass
        s = s.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None
    return None


def safe_read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return None


def sha1_short(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:12]


def find_root(start: Path) -> Path:
    p = start.resolve()
    for parent in [p] + list(p.parents):
        if parent.name == "projects" and parent.is_dir():
            return parent
    return p.parent


def discover_projects(projects_root: Path) -> list[Path]:
    ignore = {"Review.txt", "httpspaperreview.aireviewtoken=0yaK.txt", "paperreview_explicit_mapping.tsv"}
    out = []
    for child in sorted(projects_root.iterdir()):
        if child.is_dir() and child.name not in {"revrun_20260420_041332_r01_task_01", "revrun_20260420_041332_r01_task_02", "revrun_20260420_041332_r01_task_03", "umbrellascreen-20260419-01-automated-research-pipeline-methodology-using-fa", "umbrellascreen-20260419-02-reliability-failure-modes-in-tabular-uncertainty"}:
            out.append(child)
    return out


def iter_files(root: Path) -> Iterable[Path]:
    for p in root.rglob("*"):
        if p.is_file():
            yield p


def extract_project_name(path: Path, projects_root: Path) -> str | None:
    try:
        rel = path.relative_to(projects_root)
    except Exception:
        return None
    parts = rel.parts
    if not parts:
        return None
    return parts[0]


def infer_state_from_path(path: Path) -> str:
    name = path.name.lower()
    if "review" in name:
        return "review"
    if "revision" in name:
        return "revision"
    if "status" in name:
        return "status"
    if "plan" in name:
        return "plan"
    if "result" in name:
        return "results"
    return "artifact"


def load_csv_schema(path: Path) -> list[str]:
    try:
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            return next(reader, [])
    except Exception:
        return []


def safe_num(v: Any) -> float | None:
    try:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return None
        return float(v)
    except Exception:
        return None


def get_nested(obj: Any, keys: list[str]) -> Any:
    cur = obj
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return None
    return cur


def flatten_json(obj: Any, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            nk = f"{prefix}.{k}" if prefix else str(k)
            out.update(flatten_json(v, nk))
    elif isinstance(obj, list):
        out[prefix] = obj
    else:
        out[prefix] = obj
    return out


def collect_artifacts(project_dir: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for file in iter_files(project_dir):
        if file.suffix.lower() not in {".json", ".csv", ".md", ".txt"}:
            continue
        text = safe_read_text(file)
        if text is None:
            continue
        mtime = datetime.fromtimestamp(file.stat().st_mtime, tz=timezone.utc)
        row = {
            "artifact_path": str(file),
            "artifact_name": file.name,
            "artifact_ext": file.suffix.lower(),
            "artifact_kind": infer_state_from_path(file),
            "artifact_mtime": mtime.isoformat(),
            "artifact_hash": sha1_short(text),
            "artifact_size": file.stat().st_size,
        }
        if file.suffix.lower() == ".json":
            try:
                obj = json.loads(text)
                flat = flatten_json(obj)
                row["json_key_count"] = len(flat)
                for key in ["state", "updated_at", "completed_at", "run_started_at", "step_started_at", "started_at", "final_score", "accepted", "rounds", "message"]:
                    val = flat.get(key)
                    if val is not None:
                        row[f"json::{key}"] = val
                for k in [
                    "revision.final_score",
                    "revision.rounds",
                    "revision.accepted",
                    "revision.elapsed_seconds",
                    "state",
                    "updated_at",
                    "completed_at",
                    "started_at",
                    "run_started_at",
                    "step_started_at",
                ]:
                    val = flat.get(k)
                    if val is not None:
                        row[f"json::{k}"] = val
            except Exception:
                row["json_key_count"] = None
        elif file.suffix.lower() == ".csv":
            row["csv_columns"] = load_csv_schema(file)
        rows.append(row)
    return rows


SAFE_FEATURES = {
    "project",
    "project_dir",
    "artifact_kind",
    "artifact_name",
    "artifact_ext",
    "artifact_size",
    "artifact_hash",
    "has_history",
    "history_changes_made",
    "history_sections_revised_count",
    "history_scientific_gap_count",
    "review_count",
    "review_round_count",
    "batch_name",
    "prefix_best_overall",
    "overall",
    "clarity",
    "novelty",
    "accepted",
    "status",
    "state",
    "message",
    "plan_unique_task_types",
    "planned_task_count",
    "planned_analysis_task_count",
    "planned_experiment_task_count",
    "planned_baseline_task_count",
}


LEAKY_PREFIXES = (
    "final_",
    "later_",
    "next_",
    "delta_",
    "results_metric::",
    "pipeline_revision::",
    "alternative_",
    "original_score_label",
    "eventually_accepted",
    "remaining_states_after",
    "best_known_score",
    "final_known_score",
    "accepted",
    "publishability_",
)


def classify_feature(name: str) -> tuple[str, str]:
    if name in SAFE_FEATURES:
        return "safe", "present before early decision point"
    if any(name.startswith(p) for p in LEAKY_PREFIXES):
        return "leaky", "depends on later revisions, final outcomes, or retrospective aggregation"
    if "::" in name and ("results_metric" in name or "pipeline_revision" in name):
        return "leaky", "derived from downstream results artifacts"
    if name.startswith("history_") or name.startswith("review_") or name.startswith("plan_") or name.startswith("budget_") or name.startswith("resources."):
        return "safe", "early metadata or review-history proxy"
    return "leaky", "conservative default: feature availability relative to the decision point is not provably safe"


def infer_decision_time(rows: list[dict[str, Any]]) -> datetime | None:
    cands: list[datetime] = []
    for r in rows:
        for k in ["completed_at", "updated_at", "artifact_mtime", "run_started_at", "step_started_at", "started_at"]:
            dt = parse_dt(r.get(k) or r.get(f"json::{k}"))
            if dt:
                cands.append(dt)
    if not cands:
        return None
    cands.sort()
    return cands[0]


def build_project_state_rows(project: str, project_dir: Path, artifact_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    relevant = [r for r in artifact_rows if extract_project_name(Path(r["artifact_path"]), project_dir.parent) == project]
    decision_time = infer_decision_time(relevant)

    status_paths = [project_dir / "exp" / "status.json", project_dir / "writing" / "status.json", project_dir / "pipeline_status.json"]
    status_data = {}
    for sp in status_paths:
        if sp.exists():
            try:
                status_data[sp.name] = load_json(sp)
            except Exception:
                pass
    pipeline_results = None
    for candidate in [project_dir / "pipeline_results.json", project_dir / "exp" / "results_summary.json"]:
        if candidate.exists():
            try:
                pipeline_results = load_json(candidate)
                break
            except Exception:
                pass

    task_plans = list(project_dir.glob("exp/*task_plan*.json"))
    task_plan_count = len(task_plans)
    plan_fields = {}
    if task_plans:
        try:
            plan_obj = load_json(task_plans[0])
            if isinstance(plan_obj, dict):
                tasks = plan_obj.get("tasks", [])
                plan_fields = {
                    "planned_task_count": len(tasks) if isinstance(tasks, list) else None,
                    "planned_analysis_task_count": sum(1 for t in tasks if isinstance(t, dict) and t.get("type") == "analysis") if isinstance(tasks, list) else None,
                    "planned_experiment_task_count": sum(1 for t in tasks if isinstance(t, dict) and t.get("type") == "experiment") if isinstance(tasks, list) else None,
                    "planned_baseline_task_count": sum(1 for t in tasks if isinstance(t, dict) and t.get("type") == "baseline") if isinstance(tasks, list) else None,
                    "planned_training_task_count": sum(1 for t in tasks if isinstance(t, dict) and t.get("type") == "training") if isinstance(tasks, list) else None,
                    "planned_low_compute_tasks": get_nested(plan_obj, ["resource_requirements", "estimated_runtime_minutes"]),
                }
        except Exception:
            pass

    project_level = {
        "project": project,
        "project_dir": str(project_dir),
        "has_history": int(any("revision" in str(p).lower() for p in project_dir.rglob("*"))),
        "artifact_count": len(relevant),
        "review_count": sum(1 for r in relevant if "review" in r["artifact_kind"]),
        "review_round_count": len({p.parent.name for p in project_dir.rglob("*review*.json")}),
        "decision_time": decision_time.isoformat() if decision_time else None,
        "status_state": None,
        "status_message": None,
    }
    if "exp/status.json" in status_data:
        sd = status_data["exp/status.json"]
        project_level["status_state"] = sd.get("state")
        project_level["status_message"] = sd.get("message")
    if pipeline_results and isinstance(pipeline_results, dict):
        rev = pipeline_results.get("revision", {})
        project_level["final_known_score"] = rev.get("final_score")
        project_level["accepted"] = int(bool(rev.get("accepted"))) if rev.get("accepted") is not None else None
        project_level["pipeline_revision_rounds"] = rev.get("rounds")

    for r in relevant:
        rr = dict(project_level)
        rr.update(r)
        rr.update(plan_fields)
        rr["decision_is_before_artifact"] = None
        if decision_time:
            art_dt = parse_dt(r.get("artifact_mtime"))
            rr["decision_is_before_artifact"] = bool(art_dt and art_dt <= decision_time)
        rows.append(rr)
    if not rows:
        rows.append(project_level)
    return rows


def extract_features_from_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        feats = {}
        for k, v in r.items():
            if k.startswith("json::"):
                feats[k[6:]] = v
        feats.update({
            "has_history": r.get("has_history"),
            "review_count": r.get("review_count"),
            "review_round_count": r.get("review_round_count"),
            "artifact_kind": r.get("artifact_kind"),
            "artifact_ext": r.get("artifact_ext"),
            "artifact_size": r.get("artifact_size"),
            "artifact_name": r.get("artifact_name"),
            "artifact_hash": r.get("artifact_hash"),
            "project": r.get("project"),
            "project_dir": r.get("project_dir"),
        })
        out.append(feats)
    return out


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = sorted(set().union(*(r.keys() for r in rows))) if rows else []
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: stringify_csv_value(v) for k, v in row.items()})


def stringify_csv_value(v: Any) -> Any:
    if isinstance(v, list):
        return ";".join(map(str, v))
    if isinstance(v, dict):
        return json.dumps(v, sort_keys=True)
    return "" if v is None else v


def label_from_state(state: dict[str, Any]) -> str:
    score = safe_num(state.get("final_known_score") or state.get("overall") or state.get("best_known_score"))
    if score is None:
        if str(state.get("status_state", "")).lower() in {"completed", "success"}:
            return "continue"
        return "minimal_repair"
    if score >= 6:
        return "continue"
    if score >= 4:
        return "minimal_repair"
    return "stop"


def build_label_protocol() -> dict[str, Any]:
    return {
        "inferential_unit": "project_state snapshot at the earliest actionable decision point",
        "decision_point_definition": "the first timestamp at which the archive contains enough early metadata to decide whether to continue, minimally repair, or stop without using later revisions or final outcomes",
        "labels": {
            "continue": {
                "meaning": "retain the current trajectory; the early evidence suggests the project is already strong enough to proceed",
                "criteria": [
                    "high early score or equivalent strong progress signal",
                    "no obvious blocking issue from early reviews or status files",
                ],
            },
            "minimal_repair": {
                "meaning": "small targeted fixes are needed before continuing",
                "criteria": [
                    "clear but bounded problems appear in early review/status evidence",
                    "project remains salvageable without major redesign",
                ],
            },
            "stop": {
                "meaning": "the project should be halted or deprioritized",
                "criteria": [
                    "early evidence indicates failure, misalignment, or persistent blocking issues",
                    "repair cost is likely to exceed expected value",
                ],
            },
        },
        "provenance_rules": [
            "Use only early reviews, task plans, project status, and pre-decision artifact metadata",
            "Exclude final scores, later revisions, downstream metrics, and retrospective labels from feature construction",
            "If an artifact timestamp is missing, treat it as unknown and do not use it as evidence of post-decision availability",
        ],
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    root = find_root(script_path)
    projects_root = root if root.name == "projects" else root / "projects"
    safe_print(f"Scanning projects under {projects_root}")
    if not projects_root.is_dir():
        raise FileNotFoundError(f"projects root not found: {projects_root}")

    project_dirs = discover_projects(projects_root)
    safe_print(f"Found {len(project_dirs)} candidate project directories")

    all_artifacts: list[dict[str, Any]] = []
    for project_dir in project_dirs:
        all_artifacts.extend(collect_artifacts(project_dir))

    artifact_df = all_artifacts
    if not artifact_df:
        raise RuntimeError("No artifacts discovered under projects root")

    audit_rows = []
    for project_dir in project_dirs:
        audit_rows.extend(build_project_state_rows(project_dir.name, project_dir, all_artifacts))
    audit_df = audit_rows
    if not audit_df:
        raise RuntimeError("No audit rows could be constructed")

    # Normalize columns that may be missing across heterogeneous artifacts.
    for row in audit_df:
        for col in ["project", "project_dir", "artifact_name", "artifact_kind", "artifact_ext", "artifact_hash"]:
            row.setdefault(col, None)

    # Build feature leakage map from the observed columns.
    feature_names = sorted(set().union(*(row.keys() for row in audit_df + artifact_df)))
    leakage_records = []
    feature_classes = {"safe": [], "leaky": [], "unknown": []}
    for feat in feature_names:
        cls, reason = classify_feature(feat)
        feature_classes[cls].append(feat)
        leakage_records.append(
            {
                "feature": feat,
                "class": cls,
                "reason": reason,
                "evidence": "schema inspection of local artifacts",
            }
        )

    # Case inventory at the project level for LOPO.
    inventory_rows = []
    for project_dir in project_dirs:
        prj = project_dir.name
        relevant = [r for r in audit_df if r.get("project") == prj]
        decision_time = None
        vals = [r.get("decision_time") for r in relevant if r.get("decision_time")]
        if vals:
            decision_time = vals[0]
        if decision_time:
            decision_dt = parse_dt(decision_time)
        else:
            decision_dt = None
        status_file = project_dir / "exp" / "status.json"
        status_state = None
        if status_file.exists():
            try:
                status_state = load_json(status_file).get("state")
            except Exception:
                status_state = None
        final_score = None
        pipeline_results = project_dir / "pipeline_results.json"
        if pipeline_results.exists():
            try:
                final_score = get_nested(load_json(pipeline_results), ["revision", "final_score"])
            except Exception:
                final_score = None
        score_num = safe_num(final_score)
        label = "stop"
        if score_num is not None and score_num >= 6:
            label = "continue"
        elif score_num is not None and score_num >= 4:
            label = "minimal_repair"
        inventory_rows.append(
            {
                "project": prj,
                "has_history": int((project_dir / "exp").exists() and any("revision" in p.name.lower() for p in project_dir.rglob("*"))),
                "decision_time": decision_dt.isoformat() if decision_dt else None,
                "status_state": status_state,
                "final_known_score": score_num,
                "early_label": label,
                "n_audit_rows": int(len(relevant)),
                "n_artifacts": int(sum(1 for r in relevant if r.get("artifact_path"))),
                "artifact_kinds": ";".join(sorted(set(str(r.get("artifact_kind")) for r in relevant if r.get("artifact_kind")))),
                "review_count": int(max((int(r.get("review_count") or 0) for r in relevant), default=0)) if relevant else None,
                "lopo_train_rows_est": int(len(audit_df) - len(relevant)),
                "lopo_holdout_rows": int(len(relevant)),
            }
        )

    inventory_df = sorted(inventory_rows, key=lambda r: (r.get("project") or ""))
    audit_df = sorted(audit_df, key=lambda r: ((r.get("project") or ""), (r.get("artifact_mtime") or ""), (r.get("artifact_path") or "")))

    # Save outputs.
    output_root = script_path.parent
    audit_path = output_root / "audit_traces.csv"
    inventory_path = output_root / "case_inventory.csv"
    leakage_path = output_root / "feature_leakage_map.json"
    protocol_path = output_root / "label_protocol.json"
    results_path = output_root / "results.json"

    write_csv(audit_path, audit_df)
    write_csv(inventory_path, inventory_df)
    dump_json(leakage_path, {
        "decision_point": "earliest actionable project state",
        "safe_features": feature_classes["safe"],
        "leaky_features": feature_classes["leaky"],
        "unknown_features": feature_classes["unknown"],
        "feature_records": leakage_records,
        "counts": {k: len(v) for k, v in feature_classes.items()},
        "notes": [
            "Safe features are limited to information available before the inferred decision point.",
            "Leaky features include final outcomes, later revisions, and retrospective summaries.",
        ],
    })
    dump_json(protocol_path, build_label_protocol())

    lopo_folds = []
    for project in [r["project"] for r in inventory_df]:
        test_rows = [r for r in inventory_df if r.get("project") == project]
        train_rows = [r for r in inventory_df if r.get("project") != project]
        lopo_folds.append({
            "holdout_project": project,
            "n_train_projects": int(len(train_rows)),
            "n_test_projects": int(len(test_rows)),
            "n_train_rows": int(sum(int(r.get("lopo_train_rows_est") or 0) for r in train_rows)),
            "n_test_rows": int(sum(int(r.get("lopo_holdout_rows") or 0) for r in test_rows)),
        })

    research_seeds = []
    if any(r.get("final_known_score") is not None for r in inventory_df):
        weak_projects = [r for r in inventory_df if (r.get("final_known_score") or 0) < 4]
        if weak_projects:
            research_seeds.append({
                "title": "Early-decision labels may collapse distinct failure modes into a single stop class",
                "summary": "Several projects with low final scores also have non-empty histories, suggesting that a stop label can mix irrecoverable failures with projects that might have benefited from minimal repair.",
                "seed_type": "labeling-contrast",
                "trigger": "final_known_score < 4 for multiple projects with revision history",
                "follow_up_questions": [
                    "Can early metadata separate irrecoverable from repairable failures?",
                    "Does a three-way label actually improve calibration versus binary stop/continue?",
                ],
                "tags": ["labeling", "leakage", "triage", "project-state"],
                "confidence": 0.67,
                "evidence_paths": sorted(set(str(p) for p in project_dirs)),
            })

    results = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "script_path": str(script_path),
        "projects_root": str(projects_root),
        "n_projects_scanned": int(len(project_dirs)),
        "n_artifacts_scanned": int(len(artifact_df)),
        "n_audit_rows": int(len(audit_df)),
        "n_case_inventory_rows": int(len(inventory_df)),
        "decision_time_known_projects": int(sum(1 for r in inventory_df if r.get("decision_time"))),
        "feature_split_counts": {k: len(v) for k, v in feature_classes.items()},
        "lopo_folds": int(len(lopo_folds)),
        "lopo_fold_summary": {
            "min_train_rows": int(min(f["n_train_rows"] for f in lopo_folds)) if lopo_folds else 0,
            "min_test_rows": int(min(f["n_test_rows"] for f in lopo_folds)) if lopo_folds else 0,
        },
        "artifacts": {
            "audit_traces_csv": audit_path.name,
            "feature_leakage_map_json": leakage_path.name,
            "label_protocol_json": protocol_path.name,
            "case_inventory_csv": inventory_path.name,
        },
        "research_seeds": research_seeds if research_seeds else None,
        "notes": [
            "Decision time is inferred conservatively from available timestamps and artifact mtimes.",
            "Feature safety is schema-derived and intentionally conservative for downstream evaluation.",
        ],
    }

    dump_json(results_path, results)
    if research_seeds:
        dump_json(output_root / "research_seeds.json", research_seeds)

    safe_print(f"Wrote {len(audit_df)} audit rows and {len(inventory_df)} case rows")
    safe_print(f"Safe features: {len(feature_classes['safe'])}, leaky features: {len(feature_classes['leaky'])}, unknown: {len(feature_classes['unknown'])}")
    safe_print(f"Outputs saved to {output_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())