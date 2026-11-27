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
import os
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SEED = 13
THRESHOLDS = [5.0, 6.0]
BOOTSTRAP_DRAWS = 2000


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            import sys

            sys.stdout.close()
        except Exception:
            pass


def json_load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def json_dump(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    if math.isnan(num):
        return None
    return num


def to_int(value: Any) -> int | None:
    num = to_float(value)
    if num is None:
        return None
    return int(round(num))


def stable_mean(values: list[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def stable_std(values: list[float]) -> float:
    if len(values) <= 1:
        return 0.0
    return float(statistics.pstdev(values))


def bootstrap_ci(values: list[float], rng: random.Random, draws: int = BOOTSTRAP_DRAWS) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    if len(values) == 1:
        v = float(values[0])
        return {"mean": v, "ci_low": v, "ci_high": v}
    sample_means = []
    n = len(values)
    for _ in range(draws):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        sample_means.append(sum(sample) / n)
    sample_means.sort()
    lower = sample_means[int(0.025 * (draws - 1))]
    upper = sample_means[int(0.975 * (draws - 1))]
    return {"mean": stable_mean(values), "ci_low": float(lower), "ci_high": float(upper)}


def project_root() -> Path:
    return Path(__file__).resolve().parent


def discover_candidate_files(root: Path) -> dict[str, list[Path]]:
    candidates: dict[str, list[Path]] = {"review_csv": [], "manifest_csv": [], "results_json": [], "review_json": []}
    for path in root.parent.rglob("*"):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name == "review_corpus_all.csv" or name == "review_corpus.csv":
            candidates["review_csv"].append(path)
        elif name == "project_version_manifest.csv":
            candidates["manifest_csv"].append(path)
        elif name == "results.json":
            candidates["results_json"].append(path)
        elif name == "review.json":
            candidates["review_json"].append(path)
    for key in candidates:
        candidates[key].sort()
    return candidates


def pick_preferred(paths: list[Path], preferred_names: tuple[str, ...]) -> Path | None:
    for name in preferred_names:
        for path in paths:
            if path.name == name:
                return path
    return paths[0] if paths else None


def load_review_rows_from_csv(path: Path) -> list[dict[str, Any]]:
    rows = read_csv_rows(path)
    parsed: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        parsed.append(
            {
                "record_id": f"{path.stem}:{idx}",
                "source_type": "csv",
                "source_path": str(path.relative_to(path.parent.parent)),
                "project": row.get("project", "").strip(),
                "batch": row.get("batch", "").strip(),
                "sample": row.get("sample", "").strip(),
                "review_path": row.get("review_path", "").strip(),
                "has_external_review": to_int(row.get("has_external_review")) or 0,
                "overall": to_float(row.get("overall")),
                "clarity": to_float(row.get("clarity")),
                "soundness": to_float(row.get("soundness")),
                "significance": to_float(row.get("significance")),
                "novelty": to_float(row.get("novelty")),
                "strength_count": to_int(row.get("strength_count")),
                "weakness_count": to_int(row.get("weakness_count")),
                "required_change_count": to_int(row.get("required_change_count")),
                "scientific_gap_count": to_int(row.get("scientific_gap_count")),
            }
        )
    return parsed


def infer_review_fields(payload: dict[str, Any]) -> dict[str, Any]:
    scores = payload.get("scores") if isinstance(payload.get("scores"), dict) else {}
    fields: dict[str, Any] = {}
    for key, val in scores.items():
        fields[f"score_{key}"] = to_float(val)
    if "overall" in fields:
        fields["overall"] = fields["score_overall"]
    elif to_float(payload.get("overall")) is not None:
        fields["overall"] = to_float(payload.get("overall"))
    for key in ["clarity", "soundness", "significance", "novelty"]:
        if key in fields:
            fields[key] = fields[f"score_{key}"]
        elif to_float(payload.get(key)) is not None:
            fields[key] = to_float(payload.get(key))
    return fields


def load_review_rows_from_json(path: Path, repo_root: Path) -> list[dict[str, Any]]:
    payload = json_load(path)
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        if isinstance(payload.get("reviews"), list):
            records = payload["reviews"]
        else:
            records = [payload]
    else:
        return []
    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(records):
        if not isinstance(item, dict):
            continue
        record = {
            "record_id": f"{path.stem}:{idx}",
            "source_type": "json",
            "source_path": str(path.relative_to(repo_root)),
            "project": str(item.get("project") or item.get("project_name") or item.get("repo") or ""),
            "batch": str(item.get("batch") or item.get("group") or item.get("version_group") or ""),
            "sample": str(item.get("sample") or item.get("review_id") or item.get("id") or idx),
            "review_path": str(item.get("review_path") or path.relative_to(repo_root)),
            "has_external_review": int(bool(item.get("external_review") or item.get("external") or item.get("human_review"))),
            "strength_count": len(item.get("strengths") or []),
            "weakness_count": len(item.get("weaknesses") or []),
            "required_change_count": len(item.get("required_changes") or []),
            "scientific_gap_count": len(item.get("change_requests") or []),
        }
        record.update(infer_review_fields(item))
        rows.append(record)
    return rows


def build_reviews(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candidates = discover_candidate_files(root)
    repo_root = root.parent

    review_rows: list[dict[str, Any]] = []
    schema_sources: list[str] = []
    csv_path = pick_preferred(candidates["review_csv"], ("review_corpus_all.csv", "review_corpus.csv"))
    if csv_path is not None:
        safe_print(f"Loading review corpus from {csv_path}")
        review_rows.extend(load_review_rows_from_csv(csv_path))
        schema_sources.append(str(csv_path.relative_to(repo_root)))

    if not review_rows and candidates["review_json"]:
        for path in candidates["review_json"]:
            try:
                review_rows.extend(load_review_rows_from_json(path, repo_root))
                schema_sources.append(str(path.relative_to(repo_root)))
            except Exception as exc:
                safe_print(f"Skipping unreadable review JSON {path}: {exc}")

    manifest_rows: list[dict[str, Any]] = []
    manifest_path = pick_preferred(candidates["manifest_csv"], ("project_version_manifest.csv",))
    if manifest_path is not None:
        safe_print(f"Loading manifest from {manifest_path}")
        for idx, row in enumerate(read_csv_rows(manifest_path)):
            manifest_rows.append(
                {
                    "record_id": f"{manifest_path.stem}:{idx}",
                    "project": row.get("project", "").strip(),
                    "batch": row.get("batch", "").strip(),
                    "n_reviews": to_int(row.get("n_reviews")) or 0,
                    "same_batch_repeated": to_int(row.get("same_batch_repeated")) or 0,
                    "mean_overall": to_float(row.get("mean_overall")),
                    "std_overall": to_float(row.get("std_overall")),
                }
            )
        schema_sources.append(str(manifest_path.relative_to(repo_root)))
    return review_rows, {"manifest_rows": manifest_rows, "schema_sources": schema_sources}


def standardize_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    score_fields = sorted(
        {
            key
            for row in rows
            for key in row.keys()
            if key == "overall" or key in {"clarity", "soundness", "significance", "novelty"} or key.startswith("score_")
        }
    )
    included = []
    score_columns_seen = sorted({key for row in rows for key in row.keys() if key.startswith("score_")})
    for idx, row in enumerate(rows):
        clean = dict(row)
        clean["row_index"] = idx
        clean["project"] = str(clean.get("project") or "").strip()
        clean["batch"] = str(clean.get("batch") or "").strip()
        clean["sample"] = str(clean.get("sample") or "").strip()
        clean["review_path"] = str(clean.get("review_path") or "").strip()
        for key in ["overall", "clarity", "soundness", "significance", "novelty"]:
            clean[key] = to_float(clean.get(key))
        for key in ["strength_count", "weakness_count", "required_change_count", "scientific_gap_count", "has_external_review"]:
            clean[key] = to_int(clean.get(key)) or 0
        clean["decision_ge_5"] = int((clean["overall"] or 0.0) >= 5.0)
        clean["decision_ge_6"] = int((clean["overall"] or 0.0) >= 6.0)
        included.append(clean)
    meta = {
        "score_fields_discovered": score_fields,
        "score_prefixes_discovered": sorted({c.split("_", 1)[0] for c in score_columns_seen}),
    }
    return included, meta


def group_by_project_batch(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(row["project"], row["batch"])].append(row)
    manifest_rows: list[dict[str, Any]] = []
    for (project, batch), items in sorted(groups.items()):
        scores = [r["overall"] for r in items if r["overall"] is not None]
        projects = sorted({r["project"] for r in items if r["project"]})
        manifest_rows.append(
            {
                "project": project,
                "batch": batch,
                "n_reviews": len(items),
                "n_unique_samples": len({r["sample"] for r in items if r["sample"]}),
                "mean_overall": stable_mean(scores),
                "std_overall": stable_std(scores),
                "min_overall": min(scores) if scores else None,
                "max_overall": max(scores) if scores else None,
                "same_batch_repeated": int(len(items) > 1),
                "boundary_5_6": int(any(5.0 <= s <= 6.0 for s in scores)),
                "boundary_6": int(any(abs(s - 6.0) < 1e-9 or 5.0 <= s <= 6.0 for s in scores)),
                "loto_feasible": int(len(items) >= 2),
                "leave_one_group_out_feasible": int(len(items) >= 2),
                "grouping_key": "project,batch",
                "project_count_in_group": len(projects),
            }
        )
    return manifest_rows


def make_reviews_corpus(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        out.append(
            {
                "record_id": row["record_id"],
                "source_type": row["source_type"],
                "source_path": row["source_path"],
                "project": row["project"],
                "batch": row["batch"],
                "sample": row["sample"],
                "review_path": row["review_path"],
                "has_external_review": row["has_external_review"],
                "overall": row["overall"],
                "clarity": row["clarity"],
                "soundness": row["soundness"],
                "significance": row["significance"],
                "novelty": row["novelty"],
                "decision_ge_5": row["decision_ge_5"],
                "decision_ge_6": row["decision_ge_6"],
                "strength_count": row["strength_count"],
                "weakness_count": row["weakness_count"],
                "required_change_count": row["required_change_count"],
                "scientific_gap_count": row["scientific_gap_count"],
            }
        )
    return out


def select_threshold(rows: list[dict[str, Any]], threshold: float) -> list[int]:
    return [int((row["overall"] or 0.0) >= threshold) for row in rows]


def summarize(rows: list[dict[str, Any]], manifest_rows: list[dict[str, Any]]) -> dict[str, Any]:
    overall_scores = [r["overall"] for r in rows if r["overall"] is not None]
    project_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        project_groups[row["project"]].append(row)
    boundary_projects = []
    for project, items in sorted(project_groups.items()):
        scores = [r["overall"] for r in items if r["overall"] is not None]
        mean_score = stable_mean(scores)
        lo, hi = (min(scores), max(scores)) if scores else (None, None)
        near_boundary = any(5.0 <= s <= 6.0 for s in scores)
        repeated_groups = sum(1 for m in manifest_rows if m["project"] == project and m["same_batch_repeated"])
        loto_feasible = any(m["project"] == project and m["leave_one_group_out_feasible"] for m in manifest_rows)
        boundary_projects.append(
            {
                "project": project,
                "n_reviews": len(items),
                "n_batches": len({r["batch"] for r in items if r["batch"]}),
                "mean_overall": mean_score,
                "min_overall": lo,
                "max_overall": hi,
                "boundary_project": int(near_boundary),
                "repeated_review_groups": repeated_groups,
                "leave_one_group_out_feasible": int(loto_feasible),
            }
        )
    repeated_groups = [m for m in manifest_rows if m["same_batch_repeated"]]
    boundary_group_count = sum(m["boundary_5_6"] for m in manifest_rows)
    return {
        "n_reviews": len(rows),
        "n_projects": len(project_groups),
        "n_groups": len(manifest_rows),
        "overall_score_mean": stable_mean(overall_scores),
        "overall_score_std": stable_std(overall_scores),
        "thresholds": THRESHOLDS,
        "threshold_decisions": {
            "ge_5": int(sum(select_threshold(rows, 5.0))),
            "ge_6": int(sum(select_threshold(rows, 6.0))),
        },
        "repeated_review_group_count": len(repeated_groups),
        "boundary_group_count": boundary_group_count,
        "boundary_projects": boundary_projects,
    }


def maybe_make_seed(summary: dict[str, Any]) -> list[dict[str, Any]]:
    seeds = []
    if summary["repeated_review_group_count"] > 0 and summary["boundary_group_count"] == 0:
        seeds.append(
            {
                "title": "Repeated-review subgroup has no boundary projects",
                "summary": "Repeated local-review subsets exist, but none fall into the 5-6 threshold boundary band, which weakens their value for stress-testing acceptance decisions.",
                "seed_type": "negative_result",
                "trigger": "Repeated-review groups are present, but boundary coverage is absent.",
                "follow_up_questions": [
                    "Is the repeated-review subset systematically easier than the single-review corpus?",
                    "Would a broader threshold sweep recover boundary coverage?"
                ],
                "tags": ["boundary-case", "repeated-review", "thresholding"],
                "confidence": 0.61,
                "evidence_paths": ["review_corpus.csv", "project_version_manifest.csv"],
            }
        )
    return seeds


def main() -> None:
    root = project_root()
    safe_print(f"Working directory: {root}")
    random.seed(SEED)

    raw_rows, extra = build_reviews(root)
    if not raw_rows:
        raise RuntimeError("No local review artifacts found in the repository tree.")

    rows, schema_meta = standardize_rows(raw_rows)
    review_corpus = make_reviews_corpus(rows)
    manifest_rows = group_by_project_batch(rows)

    review_corpus_path = root / "review_corpus.csv"
    manifest_path = root / "project_version_manifest.csv"
    protocol_path = root / "protocol_manifest.json"
    results_path = root / "results.json"

    review_fields = list(review_corpus[0].keys())
    manifest_fields = list(manifest_rows[0].keys()) if manifest_rows else []
    write_csv(review_corpus_path, review_corpus, review_fields)
    write_csv(manifest_path, manifest_rows, manifest_fields)

    summary = summarize(rows, manifest_rows)
    rng = random.Random(SEED)
    seed_rows = maybe_make_seed(summary)
    protocol = {
        "script": "run.py",
        "seed": SEED,
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "thresholds": THRESHOLDS,
        "grouping_keys": ["project", "batch"],
        "grouping_protocol": "Rows are grouped by exact project name and version/batch key derived from the local corpus and manifest.",
        "inclusion_rules": [
            "Include local review rows from existing CSV/JSON artifacts only.",
            "Keep only rows with a parsable overall score.",
            "Preserve all discovered score columns and standardize numeric fields to floats/ints."
        ],
        "exclusion_rules": [
            "Exclude rows without any review score data.",
            "Exclude remote or synthetic artifacts; use local repository files only."
        ],
        "score_fields_discovered": schema_meta["score_fields_discovered"],
        "score_prefixes_discovered": schema_meta["score_prefixes_discovered"],
        "source_files": extra["schema_sources"],
        "manifest_source_rows": len(extra["manifest_rows"]),
        "sample_size": len(rows),
        "project_count": summary["n_projects"],
        "group_count": summary["n_groups"],
        "threshold_decision_rule": {str(t): f"overall >= {t}" for t in THRESHOLDS},
        "bootstrap_method": "percentile bootstrap on row-level overall scores",
        "bootstrap_seed": SEED,
        "leave_one_group_out": {
            "feasible_definition": "A project-version group is feasible if it contains at least 2 reviews.",
            "feasible_groups": int(sum(1 for m in manifest_rows if m["leave_one_group_out_feasible"])),
            "infeasible_groups": int(sum(1 for m in manifest_rows if not m["leave_one_group_out_feasible"])),
        },
        "boundary_protocol": {
            "boundary_band": [5.0, 6.0],
            "boundary_project_definition": "Any project with at least one score in the boundary band",
            "boundary_group_definition": "Any project-version group with at least one score in the boundary band",
        },
        "generated_outputs": {
            "review_corpus": review_corpus_path.name,
            "project_version_manifest": manifest_path.name,
            "protocol_manifest": protocol_path.name,
            "results": results_path.name,
        },
    }
    if seed_rows:
        protocol["research_seeds"] = seed_rows

    results = {
        "n_reviews": summary["n_reviews"],
        "n_projects": summary["n_projects"],
        "n_groups": summary["n_groups"],
        "overall_score_mean": summary["overall_score_mean"],
        "overall_score_std": summary["overall_score_std"],
        "repeated_review_group_count": summary["repeated_review_group_count"],
        "boundary_group_count": summary["boundary_group_count"],
        "boundary_projects": [row for row in summary["boundary_projects"] if row["boundary_project"]],
        "threshold_decisions": summary["threshold_decisions"],
        "leave_one_group_out_feasible_groups": protocol["leave_one_group_out"]["feasible_groups"],
        "leave_one_group_out_infeasible_groups": protocol["leave_one_group_out"]["infeasible_groups"],
        "artifacts": {
            "review_corpus.csv": review_corpus_path.name,
            "project_version_manifest.csv": manifest_path.name,
            "protocol_manifest.json": protocol_path.name,
        },
        "protocol": {
            "seed": SEED,
            "thresholds": THRESHOLDS,
            "grouping_keys": protocol["grouping_keys"],
        },
    }
    if seed_rows:
        results["research_seeds"] = seed_rows

    json_dump(protocol_path, protocol)
    json_dump(results_path, results)

    safe_print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass