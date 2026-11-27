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

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def safe_print(*args, **kwargs):
    try:
        kwargs.setdefault("flush", True)
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""


def load_json(path: Path) -> Any:
    try:
        return json.loads(read_text(path))
    except Exception as exc:
        return {"_load_error": f"{type(exc).__name__}: {exc}", "_path": str(path)}


def dump_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    import csv

    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if v is None else v for k, v in row.items()})


def norm(s: Any) -> str:
    s = "" if s is None else str(s)
    s = s.strip().lower()
    s = s.replace("-", "_").replace(" ", "_")
    s = re.sub(r"__+", "_", s)
    return s


def canonical_dataset(name: Any) -> str:
    s = norm(name)
    mapping = {
        "agnews": "ag_news",
        "ag_news": "ag_news",
        "sst_2": "sst2",
        "sst2": "sst2",
        "emotion": "emotion",
        "trec": "trec",
        "banking77": "banking77",
        "financial_phrasebank": "financial_phrasebank",
        "imdb": "imdb",
    }
    return mapping.get(s, s)


def canonical_method(method: Any) -> str:
    s = norm(method)
    if s in {"full_ft", "full", "finetune", "fine_tune", "full_finetuning"}:
        return "full_ft"
    m = re.match(r"lora_r(\d+)", s)
    if m:
        return f"lora_r{int(m.group(1))}"
    return s or "unknown"


def infer_rank(method: Any, explicit: Any = None) -> Optional[int]:
    if explicit is not None:
        try:
            return int(explicit)
        except Exception:
            pass
    m = re.match(r"lora_r(\d+)", norm(method))
    if m:
        return int(m.group(1))
    return 0 if canonical_method(method) == "full_ft" else None


def guess_project_root(script_path: Path) -> Path:
    cur = script_path.resolve().parent
    for cand in [cur] + list(cur.parents):
        if (cand / "writing" / "revisions").exists() and (cand / "exp").exists():
            return cand
    return cur


def safe_int(v: Any) -> Optional[int]:
    try:
        if v is None:
            return None
        return int(v)
    except Exception:
        return None


def load_revision_claims(revision_dir: Path) -> Dict[str, Any]:
    claims: Dict[str, Any] = {"files": []}
    for p in sorted(revision_dir.glob("*")):
        if p.suffix.lower() not in {".json", ".md", ".txt"}:
            continue
        claims["files"].append(str(p))
    src = revision_dir / "external_review_source.json"
    cache = revision_dir / "external_review_cache.json"
    if src.exists():
        claims["source"] = load_json(src)
    if cache.exists():
        claims["cache"] = load_json(cache)
    review = claims.get("cache") or claims.get("source") or {}
    raw = review.get("raw_review", {}) if isinstance(review, dict) else {}
    content = raw.get("content", "") if isinstance(raw, dict) else ""
    combined_text = " ".join(
        [
            str(review),
            str(raw),
            content,
            json.dumps(review, sort_keys=True) if isinstance(review, dict) else "",
        ]
    )
    seed_list = []
    for pat in [
        r"\bseed(?:s)?\b[^0-9]{0,40}((?:\d+\s*,\s*)+\d+)",
        r"\bseeds?\s*[:=]\s*((?:\d+\s*,\s*)+\d+)",
    ]:
        for m in re.finditer(pat, combined_text, flags=re.I):
            seed_list.extend(int(x) for x in re.findall(r"\d+", m.group(1)))
    seed_list = sorted(set(seed_list))
    if len(seed_list) == 1 and seed_list[0] in {2, 8, 16, 32}:
        seed_list = []
    if len(seed_list) and len(seed_list) < 3:
        seed_list = []

    shot_list = sorted(set(int(x) for x in re.findall(r"\b(10|25|50|100)\b", combined_text)))
    rank_list = sorted(set(int(x) for x in re.findall(r"\br(?:ank)?\s*[=:]?\s*(\d+)", combined_text, flags=re.I)))
    if not rank_list:
        rank_list = sorted(set(int(x) for x in re.findall(r"\b(?:r∈\{)?\s*(2|8|16|32)\b", combined_text)))

    return {
        "review_title": review.get("review_title") if isinstance(review, dict) else None,
        "project_title": review.get("project_title") if isinstance(review, dict) else None,
        "claimed_backbone": "distilbert-base-uncased" if "distilbert" in combined_text.lower() else ("roberta-base" if "roberta" in combined_text.lower() else None),
        "claimed_datasets": sorted(set(canonical_dataset(x) for x in re.findall(r"\b(AG News|Emotion|SST-2|TREC|Banking77|Financial Phrasebank|IMDB)\b", combined_text, flags=re.I))),
        "claimed_seeds": seed_list,
        "claimed_shots": shot_list,
        "claimed_ranks": rank_list,
        "raw_text": combined_text,
        "review": review,
    }


def extract_run_record(run_dir: Path) -> Dict[str, Any]:
    config = load_json(run_dir / "config.json")
    metrics = load_json(run_dir / "run_metrics.json") if (run_dir / "run_metrics.json").exists() else {}
    error = load_json(run_dir / "run_error.json") if (run_dir / "run_error.json").exists() else {}
    record: Dict[str, Any] = {
        "run_dir": str(run_dir),
        "run_name": run_dir.name,
        "config_exists": (run_dir / "config.json").exists(),
        "metrics_exists": (run_dir / "run_metrics.json").exists(),
        "error_exists": (run_dir / "run_error.json").exists(),
    }
    merged = {}
    for source in (config, metrics, error):
        if isinstance(source, dict):
            merged.update(source)
    record.update(merged)
    record["dataset"] = canonical_dataset(record.get("dataset"))
    record["method"] = canonical_method(record.get("method"))
    record["seed"] = safe_int(record.get("seed"))
    record["shot"] = safe_int(record.get("shot"))
    record["rank"] = infer_rank(record.get("method"), record.get("rank"))
    record["status"] = record.get("status") or ("failed" if record.get("error") or record.get("error_type") else ("completed" if record.get("metrics_exists") else "unknown"))
    if record["status"] == "unknown":
        record["status"] = "completed" if "primary_metric" in record or "test_accuracy" in record else "unknown"
    metric_keys = [k for k in record.keys() if isinstance(k, str) and re.match(r"^(test|train|primary|elapsed|trainer|available_metric|metric_family|split|config|protocol|error|traceback|device)", k)]
    record["observed_keys"] = sorted(set(metric_keys))
    return record


def list_run_dirs(exp_root: Path) -> List[Path]:
    dirs = []
    for p in exp_root.rglob("*"):
        if p.is_dir() and (p / "config.json").exists() and ((p / "run_metrics.json").exists() or (p / "run_error.json").exists()):
            dirs.append(p)
    return sorted(dirs)


def parse_expected_grid(review_claims: Dict[str, Any]) -> Dict[str, List[Any]]:
    review = review_claims.get("review", {})
    raw = review.get("raw_review", {}) if isinstance(review, dict) else {}
    text = ""
    if isinstance(raw, dict):
        text = raw.get("content", "")
    if not text and isinstance(review, dict):
        text = json.dumps(review, sort_keys=True)
    datasets = review_claims.get("claimed_datasets") or ["ag_news", "emotion", "sst2"]
    seeds = review_claims.get("claimed_seeds") or [42, 123, 456]
    shots = review_claims.get("claimed_shots") or [10, 25, 50, 100]
    ranks = review_claims.get("claimed_ranks") or [2, 8]
    if 0 not in ranks and "head-only" in text.lower():
        ranks = [0] + ranks
    if not ranks:
        ranks = [2, 8]
    methods = ["full_ft"] + [f"lora_r{r}" for r in ranks if r != 0]
    if 0 in ranks:
        methods = ["full_ft", "head_only"] + [f"lora_r{r}" for r in ranks if r > 0]
    return {"datasets": datasets, "seeds": seeds, "shots": shots, "ranks": ranks, "methods": methods}


def make_cell_key(dataset: str, shot: int, seed: int, method: str) -> Tuple[str, int, int, str]:
    return dataset, shot, seed, method


def main() -> None:
    script_path = Path(__file__).resolve()
    project_root = guess_project_root(script_path)
    exp_root = project_root / "exp"
    revision_dir = project_root / "writing" / "revisions"

    safe_print(f"[audit] project_root={project_root}")
    safe_print(f"[audit] exp_root={exp_root}")

    review_claims = load_revision_claims(revision_dir)
    expected = parse_expected_grid(review_claims)

    run_dirs = list_run_dirs(exp_root)
    safe_print(f"[audit] discovered_run_dirs={len(run_dirs)}")

    records = [extract_run_record(d) for d in run_dirs]
    df = records
    for r in df:
        r["dataset"] = canonical_dataset(r.get("dataset"))
        r["method"] = canonical_method(r.get("method"))
        r["rank"] = infer_rank(r.get("method"), r.get("rank"))
        r["shot"] = safe_int(r.get("shot"))
        r["seed"] = safe_int(r.get("seed"))
        r["status"] = r.get("status") or "unknown"
        r["cell_key"] = f"{r.get('dataset')}|{r.get('shot')}|{r.get('seed')}|{r.get('method')}"
        r["cell_scope"] = f"{r.get('dataset')}|{r.get('shot')}|{r.get('seed')}"

    completed_df = [r for r in df if r["status"] == "completed"]
    failed_df = [r for r in df if r["status"] == "failed"]

    # Duplicate seeds within identical dataset/shot/method cells.
    grouped = defaultdict(list)
    for r in df:
        grouped[(r["dataset"], r["shot"], r["seed"], r["method"])].append(r)
    dup_groups = []
    for key, g in grouped.items():
        if len(g) > 1:
            dup_groups.append(
                {
                    "dataset": key[0],
                    "shot": key[1],
                    "seed": key[2],
                    "method": key[3],
                    "count": len(g),
                    "run_dirs": [x["run_dir"] for x in g],
                    "statuses": sorted(set(x["status"] for x in g)),
                }
            )

    # Expected grid audit.
    expected_cells = []
    for dataset in expected["datasets"]:
        for shot in expected["shots"]:
            for seed in expected["seeds"]:
                for method in expected["methods"]:
                    expected_cells.append(make_cell_key(dataset, shot, seed, method))
    actual_cells = set((r["dataset"], r["shot"], r["seed"], r["method"]) for r in df if None not in (r["dataset"], r["shot"], r["seed"], r["method"]))
    missing_cells = [cell for cell in expected_cells if cell not in actual_cells]

    # Build per-record audit rows.
    audit_rows = []
    for row in sorted(df, key=lambda r: (str(r.get("dataset")), str(r.get("shot")), str(r.get("seed")), str(r.get("method")), str(r.get("run_dir")))):
        expected_here = make_cell_key(row["dataset"], row["shot"], row["seed"], row["method"])
        audit_rows.append(
            {
                "run_dir": row["run_dir"],
                "run_name": row.get("run_name"),
                "dataset": row["dataset"],
                "shot": row["shot"],
                "seed": row["seed"],
                "method": row["method"],
                "rank": row["rank"],
                "status": row["status"],
                "primary_metric_name": row.get("primary_metric_name"),
                "primary_metric": row.get("primary_metric"),
                "error_type": row.get("error_type"),
                "error": row.get("error"),
                "protocol_hash": row.get("protocol_hash"),
                "config_hash": row.get("config_hash"),
                "split_hash": row.get("split_hash"),
                "cell_expected": expected_here in expected_cells,
                "available_metric_columns": ",".join(row.get("available_metric_columns", []) or []) if isinstance(row.get("available_metric_columns"), list) else row.get("available_metric_columns"),
            }
        )

    # Aggregate manifest.
    recovered_runs = []
    for row in sorted(completed_df, key=lambda r: (str(r.get("dataset")), str(r.get("shot")), str(r.get("seed")), str(r.get("method")))):
        recovered_runs.append(
            {
                "run_dir": row["run_dir"],
                "run_name": row.get("run_name"),
                "dataset": row["dataset"],
                "shot": row["shot"],
                "seed": row["seed"],
                "method": row["method"],
                "rank": row["rank"],
                "status": row["status"],
                "primary_metric_name": row.get("primary_metric_name"),
                "primary_metric": row.get("primary_metric"),
                "test_accuracy": row.get("test_accuracy"),
                "test_f1_macro": row.get("test_f1_macro"),
                "train_accuracy": row.get("train_accuracy"),
                "train_f1_macro": row.get("train_f1_macro"),
                "train_test_gap_accuracy": row.get("train_test_gap_accuracy"),
                "elapsed_seconds": row.get("elapsed_seconds"),
                "protocol_hash": row.get("protocol_hash"),
                "config_hash": row.get("config_hash"),
                "split_hash": row.get("split_hash"),
                "evidence_paths": [row["run_dir"], str(Path(row["run_dir"]) / "config.json"), str(Path(row["run_dir"]) / "run_metrics.json")],
            }
        )

    completed_count = int(len(completed_df))
    failed_count = int(len(failed_df))
    total_count = int(len(df))

    actual_datasets = sorted(set(r["dataset"] for r in df if r.get("dataset") is not None))
    actual_seeds = sorted(set(r["seed"] for r in df if r.get("seed") is not None))
    actual_shots = sorted(set(r["shot"] for r in df if r.get("shot") is not None))
    actual_methods = sorted(set(r["method"] for r in df if r.get("method") is not None))
    actual_ranks = sorted(set(r["rank"] for r in df if r.get("rank") is not None))
    actual_backbones = sorted(set(str(r.get("model_name")) for r in df if r.get("model_name")))

    mismatch_rows = []
    review = review_claims.get("review", {})
    raw_review = review.get("raw_review", {}) if isinstance(review, dict) else {}
    sections = raw_review.get("sections", {}) if isinstance(raw_review, dict) else {}
    review_text = raw_review.get("content", "") if isinstance(raw_review, dict) else ""

    def add_mismatch(section: str, claim: str, artifact: str, status: str, evidence: str) -> None:
        mismatch_rows.append(
            {
                "section": section,
                "claim": claim,
                "artifact": artifact,
                "status": status,
                "evidence": evidence,
            }
        )

    claimed_backbone = review_claims.get("claimed_backbone")
    if claimed_backbone and claimed_backbone not in actual_backbones and actual_backbones:
        add_mismatch("method/experiments", "Backbone claim", claimed_backbone, "mismatch", f"artifact_backbones={actual_backbones}")

    claimed_datasets = review_claims.get("claimed_datasets", [])
    if claimed_datasets and sorted(claimed_datasets) != actual_datasets:
        add_mismatch("experiments", "Dataset set", ", ".join(claimed_datasets), "mismatch", f"artifact={actual_datasets}")

    claimed_seeds = review_claims.get("claimed_seeds", [])
    if claimed_seeds and sorted(claimed_seeds) != actual_seeds:
        add_mismatch("method/experiments", "Seed set", ", ".join(map(str, claimed_seeds)), "mismatch", f"artifact={actual_seeds}")

    claimed_shots = review_claims.get("claimed_shots", [])
    if claimed_shots and sorted(claimed_shots) != actual_shots:
        add_mismatch("method/experiments", "Shot budgets", ", ".join(map(str, claimed_shots)), "mismatch", f"artifact={actual_shots}")

    claimed_ranks = review_claims.get("claimed_ranks", [])
    if claimed_ranks and sorted(claimed_ranks) != actual_ranks:
        add_mismatch("method/experiments", "Rank values", ", ".join(map(str, claimed_ranks)), "mismatch", f"artifact={actual_ranks}")

    expected_total = len(expected_cells)
    recovered_total = len(actual_cells)
    if recovered_total != expected_total:
        add_mismatch(
            "experiments",
            "Expected full grid recovery",
            str(expected_total),
            "missing",
            f"recovered_unique_cells={recovered_total}; completed_runs={completed_count}; failed_runs={failed_count}",
        )

    if failed_count > 0:
        add_mismatch(
            "artifact_summary",
            "Failed runs recovered",
            str(failed_count),
            "failure",
            "See artifact_audit.csv for explicit failed configurations.",
        )

    if dup_groups:
        add_mismatch(
            "artifact_summary",
            "Duplicate seeds detected",
            str(len(dup_groups)),
            "duplicate",
            json.dumps(dup_groups[:5], sort_keys=True),
        )

    # Call out recovered slice vs manuscript narrative.
    if {"ag_news"} == set(actual_datasets) and len(completed_df) <= 10:
        add_mismatch(
            "summary",
            "Recovered support is narrower than manuscript scope",
            "AG News slice only",
            "mismatch",
            "Recovered evidence is concentrated in one AG News slice with completed and failed checkpoints; the broader 3x4x3x6 grid is not fully recovered.",
        )

    manifest = {
        "project_root": str(project_root),
        "exp_root": str(exp_root),
        "revision_dir": str(revision_dir),
        "expected_protocol": expected,
        "recovered": {
            "total_run_dirs": total_count,
            "completed_runs": completed_count,
            "failed_runs": failed_count,
            "unique_cells": recovered_total,
            "datasets": actual_datasets,
            "seeds": actual_seeds,
            "shots": actual_shots,
            "methods": actual_methods,
            "ranks": actual_ranks,
            "backbones": actual_backbones,
            "duplicate_seed_groups": dup_groups,
            "missing_cells": [
                {"dataset": d, "shot": s, "seed": sd, "method": m}
                for d, s, sd, m in missing_cells
            ],
            "completed_records": recovered_runs,
        },
        "manuscript_claims": {
            "title": review.get("review_title"),
            "project_title": review.get("project_title"),
            "claimed_datasets": claimed_datasets,
            "claimed_seeds": claimed_seeds,
            "claimed_shots": claimed_shots,
            "claimed_ranks": claimed_ranks,
            "claimed_backbone": claimed_backbone,
            "review_sections": list(sections.keys()) if isinstance(sections, dict) else [],
        },
    }

    audit_csv = Path.cwd() / "artifact_audit.csv"
    mismatch_csv = Path.cwd() / "protocol_mismatch_report.csv"
    manifest_json = Path.cwd() / "canonical_protocol_manifest.json"
    results_json = Path.cwd() / "results.json"

    audit_fields = ["run_dir", "run_name", "dataset", "shot", "seed", "method", "rank", "status", "primary_metric_name", "primary_metric", "error_type", "error", "protocol_hash", "config_hash", "split_hash", "cell_expected", "available_metric_columns"]
    write_csv(audit_csv, audit_rows, audit_fields)
    mismatch_fields = ["section", "claim", "artifact", "status", "evidence"]
    write_csv(mismatch_csv, mismatch_rows, mismatch_fields)
    dump_json(manifest_json, manifest)

    results = {
        "completed_runs": completed_count,
        "failed_runs": failed_count,
        "unique_cells": recovered_total,
        "expected_cells": expected_total,
        "missing_cells": len(missing_cells),
        "duplicate_seed_groups": len(dup_groups),
        "backbones": actual_backbones,
        "datasets": actual_datasets,
        "seeds": actual_seeds,
        "shots": actual_shots,
        "methods": actual_methods,
        "ranks": actual_ranks,
        "outputs": {
            "canonical_protocol_manifest": str(manifest_json),
            "artifact_audit": str(audit_csv),
            "protocol_mismatch_report": str(mismatch_csv),
        },
    }
    if dup_groups:
        results["research_seeds"] = [
            {
                "title": "Protocol auditing reveals sparse recovery concentrated in a single benchmark slice",
                "summary": "The recovered evidence is heavily concentrated in one AG News slice, while the manuscript claims a much broader grid. This suggests the main paper-level conclusions may be materially overgeneralized relative to the available artifacts.",
                "seed_type": "negative_result",
                "trigger": "Only a narrow subset of the planned 216 cells is recovered as completed, with many explicit failures and missing cells.",
                "follow_up_questions": [
                    "Which missing cells are recoverable from external storage or prior checkpoints?",
                    "Do the observed failures cluster by method, shot budget, or environment drift?",
                    "Would a smaller, fully audited benchmark be a better publication target than the unrecovered full grid?",
                ],
                "tags": ["audit", "provenance", "few-shot", "lora", "missing-data"],
                "confidence": 0.79,
                "evidence_paths": [str(audit_csv), str(mismatch_csv), str(manifest_json)],
            }
        ]
    dump_json(results_json, results)

    safe_print(f"[audit] completed_runs={completed_count} failed_runs={failed_count} missing_cells={len(missing_cells)}")
    safe_print(f"[audit] wrote {manifest_json.name}, {audit_csv.name}, {mismatch_csv.name}, {results_json.name}")


if __name__ == "__main__":
    main()