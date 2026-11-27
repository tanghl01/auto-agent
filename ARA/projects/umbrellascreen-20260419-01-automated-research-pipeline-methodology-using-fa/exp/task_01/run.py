from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd


KEYWORD_FLAGS = {
    "scope_flag": [r"\bscope\b", r"\bexternal valid", r"\bnarrow\b", r"\bselected benchmark\b", r"\bcurated\b"],
    "baseline_flag": [r"\bbaseline\b", r"\bcomparison\b", r"\bstronger\b"],
    "novelty_flag": [r"\bnovel", r"\boriginal", r"\bnew\b"],
    "method_flag": [r"\bmethod", r"\breproduc", r"\bprotocol", r"\bdetails?\b"],
    "data_flag": [r"\bdataset", r"\bdata\b", r"\bpool\b"],
    "stats_flag": [r"\bseed", r"\bsplit", r"\bstat", r"\bbootstrap", r"\bconfidence interval", r"\bvariance\b"],
}

EXCLUDED_PROJECT_PREFIXES = (
    "umbrellascreen-20260419",
    "review-stability-local-self-review-20260419",
)


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def infer_project_name(path: Path) -> str:
    if path.parent.name.startswith("run_"):
        return path.parent.parent.name
    return path.parent.name


def normalize_text_list(values) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(item).strip() for item in values if str(item).strip()]


def flag_text_blob(text: str) -> dict[str, int]:
    lowered = text.lower()
    flags = {}
    for name, patterns in KEYWORD_FLAGS.items():
        flags[name] = int(any(re.search(pattern, lowered) for pattern in patterns))
    return flags


def main() -> None:
    root = repo_root()
    out_dir = Path(__file__).resolve().parent

    histories = {}
    for path in root.glob("projects/*/writing/revisions/history.json"):
        project = path.parents[2].name
        payload = load_json(path)
        histories[project] = payload

    review_paths = sorted(root.glob("review_batches/**/review.json"))
    rows = []
    project_best_from_reviews = {}
    project_review_counts = {}

    for path in review_paths:
        project = infer_project_name(path)
        if project.startswith(EXCLUDED_PROJECT_PREFIXES):
            continue
        payload = load_json(path)
        scores = payload.get("scores", {}) if isinstance(payload.get("scores"), dict) else {}
        overall = float(scores.get("overall", 0) or 0)
        weaknesses = normalize_text_list(payload.get("weaknesses"))
        required = normalize_text_list(payload.get("required_changes"))
        changes = payload.get("change_requests") if isinstance(payload.get("change_requests"), list) else []
        scientific_gap_count = sum(
            1 for item in changes if isinstance(item, dict) and not bool(item.get("text_only", False))
        )
        text_blob = " ".join(weaknesses + required)
        row = {
            "project": project,
            "review_path": str(path.relative_to(root)),
            "batch_name": path.parents[1].name,
            "overall": overall,
            "clarity": float(scores.get("clarity", 0) or 0),
            "soundness": float(scores.get("soundness", 0) or 0),
            "significance": float(scores.get("significance", 0) or 0),
            "novelty": float(scores.get("novelty", 0) or 0),
            "weakness_count": len(weaknesses),
            "required_change_count": len(required),
            "scientific_gap_count": scientific_gap_count,
            "publishability_text_ready": int(
                bool((payload.get("publishability_summary") or {}).get("text_ready", False))
            ),
            "publishability_scientific_ready": int(
                bool((payload.get("publishability_summary") or {}).get("scientific_ready", False))
            ),
        }
        row.update(flag_text_blob(text_blob))
        rows.append(row)
        project_best_from_reviews[project] = max(project_best_from_reviews.get(project, overall), overall)
        project_review_counts[project] = project_review_counts.get(project, 0) + 1

    traces = pd.DataFrame(rows)
    if traces.empty:
        raise RuntimeError("No review traces found")

    project_rows = []
    for project in sorted(traces["project"].unique()):
        history = histories.get(project, {})
        best_score = history.get("best_score")
        final_score = history.get("final_score")
        if best_score is None:
            best_score = project_best_from_reviews.get(project, 0)
        if final_score is None:
            final_score = project_best_from_reviews.get(project, 0)
        project_rows.append(
            {
                "project": project,
                "has_history": int(bool(history)),
                "best_known_score": float(best_score or 0),
                "final_known_score": float(final_score or 0),
                "accepted": int(bool(history.get("accepted", False))) if history else int(float(best_score or 0) >= 6),
                "rounds_completed": int(history.get("rounds_completed", 0) or 0),
                "history_scientific_gap_count": int(history.get("scientific_gap_count", 0) or 0),
                "review_count": int(project_review_counts.get(project, 0)),
            }
        )
    project_summary = pd.DataFrame(project_rows)

    traces = traces.merge(project_summary, on="project", how="left")
    traces = traces.sort_values(["project", "batch_name", "review_path"]).reset_index(drop=True)
    traces["prefix_review_index"] = traces.groupby("project").cumcount() + 1
    traces["prefix_best_overall"] = traces.groupby("project")["overall"].cummax()
    traces["delta_to_best"] = traces["best_known_score"] - traces["overall"]
    traces["delta_to_final"] = traces["final_known_score"] - traces["overall"]
    traces["boundary_5_6"] = ((traces["overall"] >= 5.0) & (traces["overall"] <= 6.0)).astype(int)

    def label_action(row):
        if row["best_known_score"] >= 6.0:
            return "continue"
        if row["delta_to_best"] >= 1.0 or row["final_known_score"] >= row["overall"] + 0.5:
            return "minimal_repair"
        return "stop"

    traces["triage_label"] = traces.apply(label_action, axis=1)
    label_counts = traces["triage_label"].value_counts().to_dict()

    trace_path = out_dir / "trace_dataset.csv"
    summary_path = out_dir / "project_summary.csv"
    manifest_path = out_dir / "labeling_manifest.json"

    traces.to_csv(trace_path, index=False)
    project_summary.to_csv(summary_path, index=False)

    manifest = {
        "num_trace_rows": int(len(traces)),
        "num_projects": int(project_summary["project"].nunique()),
        "projects_with_history": int(project_summary["has_history"].sum()),
        "label_counts": label_counts,
        "review_count_stats": {
            "min": int(project_summary["review_count"].min()),
            "max": int(project_summary["review_count"].max()),
            "median": float(project_summary["review_count"].median()),
        },
        "notes": [
            "best_known_score uses revision history when available, else the best observed local review in review_batches",
            "prefix_review_index and prefix_best_overall are computed from reviews sorted by batch_name/review_path and are safe for ex-ante feature construction",
            "triage labels are retrospective and archive-based rather than externally validated",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    results = {
        "num_trace_rows": manifest["num_trace_rows"],
        "num_projects": manifest["num_projects"],
        "projects_with_history": manifest["projects_with_history"],
        "label_counts": label_counts,
        "trace_dataset": str(trace_path.relative_to(project_root())),
        "project_summary": str(summary_path.relative_to(project_root())),
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
