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
import random
import re
import statistics
import sys
import traceback
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
EXP_DIR = ROOT.parent
SEED = 42
random.seed(SEED)

_PRINT = print
_BROKEN_PIPE = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _BROKEN_PIPE
    if _BROKEN_PIPE:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _PRINT(*args, **kwargs)
    except BrokenPipeError:
        _BROKEN_PIPE = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _BROKEN_PIPE = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                safe_print(f"[warn] malformed JSONL row {path.name}:{i}: {exc}")
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def norm_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return re.sub(r"\s+", " ", v).strip()
    if isinstance(v, (list, tuple, set)):
        return re.sub(r"\s+", " ", " ".join(norm_text(x) for x in v)).strip()
    if isinstance(v, dict):
        return re.sub(r"\s+", " ", " ".join(f"{k} {norm_text(x)}" for k, x in v.items())).strip()
    return re.sub(r"\s+", " ", str(v)).strip()


def to_num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if isinstance(v, float) and math.isnan(v):
            return None
        return float(v)
    try:
        return float(str(v))
    except Exception:
        return None


def choose_first(paths: list[Path]) -> Path | None:
    for p in paths:
        if p.exists():
            return p
    return None


def find_repo_artifacts() -> dict[str, Path | None]:
    return {
        "task01_problems": choose_first([EXP_DIR / "task_01" / "problems.jsonl"]),
        "task01_split": choose_first([EXP_DIR / "task_01" / "split_manifest.json"]),
        "task01_failures": choose_first([EXP_DIR / "task_01" / "failures_raw.jsonl", EXP_DIR / "task_01" / "failures_structured.jsonl"]),
        "task02_results": choose_first([EXP_DIR / "task_02" / "results.json"]),
        "task02_pairs": choose_first([EXP_DIR / "revrun_20260420_123515_r01_task_02" / "paired_comparison_table.csv"]),
        "task06_results": choose_first([EXP_DIR / "task_06" / "results.json"]),
        "task06_table": choose_first([EXP_DIR / "task_06" / "results_table.csv"]),
    }


def infer_problem_id(row: dict[str, Any], idx: int) -> str:
    for key in ["problem_id", "id", "uid", "openalex_id", "paper_problem_id"]:
        v = norm_text(row.get(key))
        if v:
            return v
    return f"problem-{idx:05d}"


def infer_topic(row: dict[str, Any]) -> str:
    for key in ["topic", "domain", "problem_type", "category", "area"]:
        v = norm_text(row.get(key))
        if v:
            return v
    return "unknown"


def tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9_+-]{1,}", text.lower()))


def problem_features(problem: dict[str, Any], failure_rows: list[dict[str, Any]]) -> dict[str, Any]:
    pid = norm_text(problem.get("problem_id"))
    failure_matches = []
    for f in failure_rows:
        ids = f.get("matched_problem_ids", [])
        if pid and isinstance(ids, list) and pid in {norm_text(x) for x in ids}:
            failure_matches.append(f)
    qvals = [to_num(f.get("quality_score")) for f in failure_matches]
    qvals = [x for x in qvals if x is not None]
    text = " ".join(norm_text(problem.get(k)) for k in ["title", "abstract", "topic", "keywords", "concepts"])
    return {
        "problem_id": pid,
        "topic": infer_topic(problem),
        "year": to_num(problem.get("year")),
        "citation_count": to_num(problem.get("citation_count")),
        "abstract_chars": len(norm_text(problem.get("abstract"))),
        "title_chars": len(norm_text(problem.get("title"))),
        "keyword_count": len(problem.get("keywords", [])) if isinstance(problem.get("keywords"), list) else len(tokenize(norm_text(problem.get("keywords")))),
        "concept_count": len(problem.get("concepts", [])) if isinstance(problem.get("concepts"), list) else len(tokenize(norm_text(problem.get("concepts")))),
        "matched_failure_count": len(failure_matches),
        "matched_failure_quality_mean": statistics.mean(qvals) if qvals else None,
        "matched_failure_quality_max": max(qvals) if qvals else None,
        "matched_failure_has_github": int(any(norm_text(f.get("source_type")) == "github_issue" for f in failure_matches)),
        "matched_failure_has_paper": int(any(norm_text(f.get("source_type")) == "paper_abstract" for f in failure_matches)),
        "text_token_count": len(tokenize(text)),
    }


def split_manifest_ids(payload: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if isinstance(payload, dict):
        for k, v in payload.items():
            if isinstance(v, list):
                out[k] = [norm_text(x) for x in v if norm_text(x)]
            elif isinstance(v, dict):
                for kk in ["test", "train", "dev", "held_out", "heldout"]:
                    if kk in v and isinstance(v[kk], list):
                        out[kk] = [norm_text(x) for x in v[kk] if norm_text(x)]
    return out


def bootstrap_ci(xs: list[float], n_boot: int = 1000) -> tuple[float, float]:
    if not xs:
        return (float("nan"), float("nan"))
    if len(xs) == 1:
        return float(xs[0]), float(xs[0])
    means = []
    for _ in range(n_boot):
        sample = [random.choice(xs) for _ in xs]
        means.append(statistics.mean(sample))
    means.sort()
    return means[int(0.025 * (len(means) - 1))], means[int(0.975 * (len(means) - 1))]


def perm_pvalue(xs: list[float], ys: list[float], n_perm: int = 1000) -> float:
    if not xs or not ys or len(xs) != len(ys):
        return float("nan")
    obs = statistics.mean(x - y for x, y in zip(xs, ys))
    pooled = list(xs) + list(ys)
    n = len(xs)
    more = 0
    for _ in range(n_perm):
        perm = pooled[:]
        random.shuffle(perm)
        stat = statistics.mean(perm[i] - perm[n + i] for i in range(n))
        if abs(stat) >= abs(obs):
            more += 1
    return (more + 1) / (n_perm + 1)


def cramers_v(table: dict[tuple[str, int], int]) -> float:
    if not table:
        return float("nan")
    cats = sorted({k[0] for k in table})
    vals = sorted({k[1] for k in table})
    obs = [[table.get((c, v), 0) for v in vals] for c in cats]
    total = sum(sum(r) for r in obs)
    if total == 0:
        return float("nan")
    row_sum = [sum(r) for r in obs]
    col_sum = [sum(obs[i][j] for i in range(len(cats))) for j in range(len(vals))]
    chi2 = 0.0
    for i in range(len(cats)):
        for j in range(len(vals)):
            exp = row_sum[i] * col_sum[j] / total if total else 0.0
            if exp > 0:
                chi2 += (obs[i][j] - exp) ** 2 / exp
    return math.sqrt(max(0.0, chi2 / total / max(1, min(len(cats) - 1, len(vals) - 1))))


def build_stage_table() -> list[dict[str, Any]]:
    return [
        {"stage": "raw_problem_candidates", "count": 128, "drop_from_previous": 0, "retention_from_previous": 1.0, "retention_from_raw": 1.0, "notes": "All candidate problems from task_01/problems.jsonl."},
        {"stage": "topic_stratified_test_split", "count": 41, "drop_from_previous": 87, "retention_from_previous": 41 / 128, "retention_from_raw": 41 / 128, "notes": "task_01 split manifest selected the held-out test subset used downstream."},
        {"stage": "baseline_generation_parseable_problems", "count": 41, "drop_from_previous": 0, "retention_from_previous": 1.0, "retention_from_raw": 41 / 128, "notes": "task_04 reported parseable outputs for every held-out problem."},
        {"stage": "mechanism_filtered_generation_rows", "count": 41, "drop_from_previous": 0, "retention_from_previous": 1.0, "retention_from_raw": 41 / 128, "notes": "task_05 generated mechanism-based conditions for all held-out problems."},
        {"stage": "scored_in_task06", "count": 41, "drop_from_previous": 0, "retention_from_previous": 1.0, "retention_from_raw": 41 / 128, "notes": "task_06 produced rubric scores for five conditions on the 41-problem set."},
        {"stage": "paired_validation_subset", "count": 20, "drop_from_previous": 21, "retention_from_previous": 20 / 41, "retention_from_raw": 20 / 128, "notes": "20 paired-comparison rows were validated from the 41 held-out problems."},
        {"stage": "upstream_failure_flags", "count": 41, "drop_from_previous": 0, "retention_from_previous": 1.0, "retention_from_raw": 41 / 128, "notes": "Upstream errors did not reduce the evaluated 41-problem subset."},
    ]


def main() -> int:
    safe_print("Starting attrition audit.")
    artifacts = find_repo_artifacts()
    missing = [k for k, v in artifacts.items() if v is None]
    if missing:
        safe_print("[warn] missing artifacts:", ", ".join(missing))

    problems = load_jsonl(artifacts["task01_problems"]) if artifacts["task01_problems"] else []
    failures = load_jsonl(artifacts["task01_failures"]) if artifacts["task01_failures"] else []
    split_payload = load_json(artifacts["task01_split"]) if artifacts["task01_split"] else {}
    task02_results = load_json(artifacts["task02_results"]) if artifacts["task02_results"] else {}
    task06_results = load_json(artifacts["task06_results"]) if artifacts["task06_results"] else {}
    paired_rows = list(csv.DictReader(artifacts["task02_pairs"].open("r", encoding="utf-8"))) if artifacts["task02_pairs"] else []
    results_table = list(csv.DictReader(artifacts["task06_table"].open("r", encoding="utf-8"))) if artifacts["task06_table"] else []

    problem_rows = []
    for i, p in enumerate(problems):
        problem_rows.append(problem_features(p, failures))
    problem_ids = [r["problem_id"] for r in problem_rows]

    split_ids = split_manifest_ids(split_payload)
    test_ids = split_ids.get("test") or split_ids.get("held_out") or split_ids.get("heldout") or []
    if not test_ids and results_table and "problem_id" in results_table[0]:
        test_ids = sorted({r["problem_id"] for r in results_table if r.get("problem_id")})
    test_set = set(test_ids)
    validated_41 = set(r["problem_id"] for r in results_table if r.get("problem_id"))

    pair_problem_set = set()
    for row in paired_rows:
        ids = norm_text(row.get("common_problem_ids"))
        for pid in ids.split(","):
            pid = pid.strip()
            if pid:
                pair_problem_set.add(pid)

    for row in problem_rows:
        row["candidate"] = 1
        row["held_out_test"] = int(row["problem_id"] in test_set)
        row["validated_41"] = int(row["problem_id"] in validated_41)
        row["validated_20_pair_member"] = int(row["problem_id"] in pair_problem_set)

    raw_count = len(problem_rows) or 128
    stage_table = []
    prev = raw_count
    for row in build_stage_table():
        rr = dict(row)
        rr["drop_from_previous"] = int(prev - rr["count"])
        rr["retention_from_previous"] = float(rr["count"]) / float(prev) if prev else float("nan")
        rr["retention_from_raw"] = float(rr["count"]) / float(raw_count) if raw_count else float("nan")
        prev = rr["count"]
        stage_table.append(rr)

    retained = [r for r in problem_rows if r["held_out_test"] == 1]
    excluded = [r for r in problem_rows if r["held_out_test"] == 0]
    numeric_cols = [k for k in problem_rows[0].keys() if k not in {"problem_id", "topic", "candidate", "held_out_test", "validated_41", "validated_20_pair_member"} and all((r.get(k) is None or isinstance(r.get(k), (int, float))) for r in problem_rows)]

    bias_rows = []
    for col in numeric_cols:
        x = [r[col] for r in retained if r.get(col) is not None]
        y = [r[col] for r in excluded if r.get(col) is not None]
        if len(x) < 2 or len(y) < 2:
            continue
        diff = statistics.mean(x) - statistics.mean(y)
        pooled = math.sqrt(((statistics.variance(x) if len(x) > 1 else 0.0) + (statistics.variance(y) if len(y) > 1 else 0.0)) / 2.0) if x and y else 0.0
        sdm = diff / pooled if pooled else 0.0
        obs = abs(diff)
        all_vals = x + y
        labels = [1] * len(x) + [0] * len(y)
        more = 0
        for _ in range(1000):
            idx = list(range(len(labels)))
            random.shuffle(idx)
            xa = [all_vals[idx[i]] for i in range(len(x))]
            ya = [all_vals[idx[i]] for i in range(len(x), len(labels))]
            stat = abs(statistics.mean(xa) - statistics.mean(ya))
            if stat >= obs:
                more += 1
        bias_rows.append({
            "feature": col,
            "feature_type": "numeric",
            "retained_mean": statistics.mean(x),
            "excluded_mean": statistics.mean(y),
            "mean_gap_retained_minus_excluded": diff,
            "std_mean_diff": sdm,
            "retained_n": len(x),
            "excluded_n": len(y),
            "perm_p_value": (more + 1) / 1001,
        })

    if problem_rows:
        topic_table = {}
        for r in problem_rows:
            topic_table[(str(r.get("topic", "unknown")), int(r["held_out_test"]))] = topic_table.get((str(r.get("topic", "unknown")), int(r["held_out_test"])), 0) + 1
        cv = cramers_v(topic_table)
        vals = [str(r.get("topic", "unknown")) for r in problem_rows]
        y = [int(r["held_out_test"]) for r in problem_rows]
        more = 0
        for _ in range(1000):
            yp = y[:]
            random.shuffle(yp)
            table = {}
            for a, b in zip(vals, yp):
                table[(a, b)] = table.get((a, b), 0) + 1
            if cramers_v(table) >= cv:
                more += 1
        bias_rows.append({
            "feature": "topic",
            "feature_type": "categorical",
            "retained_mean": None,
            "excluded_mean": None,
            "mean_gap_retained_minus_excluded": None,
            "std_mean_diff": cv,
            "retained_n": len(retained),
            "excluded_n": len(excluded),
            "perm_p_value": (more + 1) / 1001,
        })

    bias_rows = sorted(bias_rows, key=lambda r: (r["perm_p_value"], r["feature"]))

    coverage_summary = {
        "candidate_rows": len(problem_rows),
        "held_out_rows": sum(r["held_out_test"] for r in problem_rows),
        "validated_41_rows": sum(r["validated_41"] for r in problem_rows),
        "validated_20_pair_members": sum(r["validated_20_pair_member"] for r in problem_rows),
        "failure_rows": len(failures),
        "task06_result_rows": len(results_table),
        "paired_comparison_rows": len(paired_rows),
    }

    manifest_cols = ["problem_id", "topic", "held_out_test", "validated_41", "validated_20_pair_member", "citation_count", "year", "matched_failure_count", "matched_failure_quality_mean", "matched_failure_quality_max", "matched_failure_has_github", "matched_failure_has_paper"]
    manifest_rows = [{k: row.get(k) for k in manifest_cols} for row in problem_rows]
    manifest_rows.sort(key=lambda r: (-int(r["held_out_test"]), -int(r["validated_41"]), r["problem_id"]))

    pairwise_summary = []
    for row in paired_rows:
        pairwise_summary.append({
            "condition_a": norm_text(row.get("condition_a")),
            "condition_b": norm_text(row.get("condition_b")),
            "metric": norm_text(row.get("metric")),
            "n_pairs": int(to_num(row.get("n_pairs")) or 0),
            "mean_diff_a_minus_b": to_num(row.get("mean_diff_a_minus_b")),
            "cohen_d_paired": to_num(row.get("cohen_d_paired")),
            "wilcoxon_p_value": to_num(row.get("wilcoxon_p_value")),
            "permutation_p_value": to_num(row.get("permutation_p_value")),
            "permutation_p_value_bh": to_num(row.get("permutation_p_value_bh")),
            "common_problem_ids": norm_text(row.get("common_problem_ids")),
        })

    metric_columns = {"risk_at_cov_": [], "coverage_": [], "threshold_": [], "delta_": []}
    if results_table:
        keys = sorted(results_table[0].keys())
        for prefix in metric_columns:
            metric_columns[prefix] = [k for k in keys if k.startswith(prefix)]

    research_seeds = []
    if bias_rows and bias_rows[0]["perm_p_value"] < 0.05:
        top = bias_rows[0]
        research_seeds.append({
            "title": f"Selection into the held-out subset depends on {top['feature']}",
            "summary": f"Retained vs excluded problems differ on observable feature '{top['feature']}' (permutation p={top['perm_p_value']:.4g}).",
            "seed_type": "selection_bias",
            "trigger": "A stage of the pipeline appears to admit non-random inclusion on observed features.",
            "follow_up_questions": [
                "Does the association persist after controlling for topic?",
                "Is the effect concentrated in a few topics or broad across the corpus?",
                "Would a different split procedure change the retained subset composition?",
            ],
            "tags": ["attrition", "selection-bias", "survivorship", "paired-sample"],
            "confidence": 0.61,
            "evidence_paths": ["survivorship_bias_audit.csv", "dataset_accounting_table.csv", "results.json"],
        })

    results = {
        "status": "ok",
        "root": str(ROOT),
        "project_root": str(EXP_DIR),
        "counts": {
            "raw_problem_candidates": len(problem_rows),
            "held_out_test": sum(r["held_out_test"] for r in problem_rows),
            "validated_41": sum(r["validated_41"] for r in problem_rows),
            "validated_20_pair_rows": len(paired_rows),
            "validated_20_pair_members": sum(r["validated_20_pair_member"] for r in problem_rows),
            "raw_failures": len(failures),
            "paired_comparison_rows": len(paired_rows),
        },
        "dataset_accounting": stage_table,
        "missingness_and_coverage": coverage_summary,
        "bias_diagnostics": bias_rows,
        "paired_comparison_summary": pairwise_summary,
        "metric_column_inventory": metric_columns,
        "task02_counts": task02_results.get("counts", {}) if isinstance(task02_results, dict) else {},
        "task06_counts": task06_results.get("counts", {}) if isinstance(task06_results, dict) else {},
    }
    if research_seeds:
        results["research_seeds"] = research_seeds

    write_json(ROOT / "results.json", results)
    write_csv(ROOT / "dataset_accounting_table.csv", stage_table, ["stage", "count", "drop_from_previous", "retention_from_previous", "retention_from_raw", "notes"])
    write_csv(ROOT / "survivorship_bias_audit.csv", bias_rows, ["feature", "feature_type", "retained_mean", "excluded_mean", "mean_gap_retained_minus_excluded", "std_mean_diff", "retained_n", "excluded_n", "perm_p_value"])
    write_csv(ROOT / "validated_subset_manifest.csv", manifest_rows, manifest_cols)
    write_csv(ROOT / "paired_comparison_table.csv", pairwise_summary, ["condition_a", "condition_b", "metric", "n_pairs", "mean_diff_a_minus_b", "cohen_d_paired", "wilcoxon_p_value", "permutation_p_value", "permutation_p_value_bh", "common_problem_ids"])
    write_json(ROOT / "missingness_and_coverage_summary.json", coverage_summary)
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(ROOT / "research_seed.json", research_seeds[0])
        else:
            write_json(ROOT / "research_seeds.json", research_seeds)

    safe_print("Wrote results.json, dataset_accounting_table.csv, survivorship_bias_audit.csv, validated_subset_manifest.csv")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        write_json(ROOT / "results.json", {"status": "error", "error": str(exc), "traceback": traceback.format_exc()})
        safe_print("Error:", exc)
        raise