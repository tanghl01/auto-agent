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
import itertools
import json
import math
import os
import random
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "t"}


def parse_float(value, default=0.0):
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def ensure_parent(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)


def read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append({k: (v if v is not None else "") for k, v in row.items()})
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows, fieldnames):
    ensure_parent(path)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, payload):
    ensure_parent(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def normalize_chain(value: str) -> str:
    return (value or "").strip().lower().replace("-", "_")


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054):
    if total <= 0:
        return [None, None]
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    margin = z * math.sqrt((p * (1 - p) + z * z / (4.0 * total)) / total) / denom
    return [max(0.0, center - margin), min(1.0, center + margin)]


def percentile(sorted_values, q):
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    idx = (len(sorted_values) - 1) * q
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return sorted_values[lo]
    frac = idx - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def bootstrap_ci(values, statistic_fn, iterations=4000, seed=42):
    if not values:
        return {"estimate": None, "ci_low": None, "ci_high": None, "iterations": iterations}
    rng = random.Random(seed)
    observed = statistic_fn(values)
    boots = []
    n = len(values)
    for _ in range(iterations):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        boots.append(statistic_fn(sample))
    boots.sort()
    return {
        "estimate": observed,
        "ci_low": percentile(boots, 0.025),
        "ci_high": percentile(boots, 0.975),
        "iterations": iterations,
    }


def auc_from_scores(labels, scores):
    positives = [score for label, score in zip(labels, scores) if label == 1]
    negatives = [score for label, score in zip(labels, scores) if label == 0]
    if not positives or not negatives:
        return None
    wins = 0.0
    total = 0
    for p in positives:
        for n in negatives:
            total += 1
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / total if total else None


def average_precision(labels, scores):
    pairs = sorted(zip(scores, labels), key=lambda item: (-item[0], -item[1]))
    total_pos = sum(labels)
    if total_pos == 0:
        return None
    seen = 0
    hit = 0
    ap_sum = 0.0
    for _, label in pairs:
        seen += 1
        if label == 1:
            hit += 1
            ap_sum += hit / seen
    return ap_sum / total_pos


def cliff_delta(sample_a, sample_b):
    if not sample_a or not sample_b:
        return None
    wins = 0
    losses = 0
    for a in sample_a:
        for b in sample_b:
            if a > b:
                wins += 1
            elif a < b:
                losses += 1
    total = len(sample_a) * len(sample_b)
    return (wins - losses) / total if total else None


def permutation_pvalue(labels, score_a, score_b):
    pos_idx = [i for i, label in enumerate(labels) if label == 1]
    neg_idx = [i for i, label in enumerate(labels) if label == 0]
    if not pos_idx or not neg_idx:
        return None
    observed = auc_from_scores(labels, score_a) - auc_from_scores(labels, score_b)
    diffs = []
    for mask in itertools.product([0, 1], repeat=len(labels)):
        perm_a = []
        perm_b = []
        for i, swap in enumerate(mask):
            if swap:
                perm_a.append(score_b[i])
                perm_b.append(score_a[i])
            else:
                perm_a.append(score_a[i])
                perm_b.append(score_b[i])
        diff = auc_from_scores(labels, perm_a) - auc_from_scores(labels, perm_b)
        diffs.append(diff)
    extreme = sum(1 for diff in diffs if abs(diff) >= abs(observed) - 1e-12)
    return {
        "observed_auc_difference": observed,
        "two_sided_pvalue": extreme / len(diffs),
        "enumerated_assignments": len(diffs),
    }


def fisher_exact_twosided(a, b, c, d):
    row1 = a + b
    row2 = c + d
    col1 = a + c
    total = row1 + row2
    lower = max(0, col1 - row2)
    upper = min(row1, col1)

    def comb(n, k):
        return math.comb(n, k)

    def hypergeom(x):
        return comb(col1, x) * comb(total - col1, row1 - x) / comb(total, row1)

    observed_p = hypergeom(a)
    pvalue = 0.0
    support = []
    for x in range(lower, upper + 1):
        p = hypergeom(x)
        support.append({"a": x, "b": row1 - x, "c": col1 - x, "d": row2 - (col1 - x), "probability": p})
        if p <= observed_p + 1e-15:
            pvalue += p
    odds_ratio = None
    if b * c != 0:
        odds_ratio = (a * d) / (b * c)
    elif a * d > 0:
        odds_ratio = math.inf
    else:
        odds_ratio = 0.0
    return {
        "table": {"a": a, "b": b, "c": c, "d": d},
        "odds_ratio": odds_ratio,
        "two_sided_pvalue": min(1.0, pvalue),
        "support_size": len(support),
    }


def confusion_metrics(labels, predictions):
    tp = sum(1 for y, p in zip(labels, predictions) if y == 1 and p == 1)
    fp = sum(1 for y, p in zip(labels, predictions) if y == 0 and p == 1)
    tn = sum(1 for y, p in zip(labels, predictions) if y == 0 and p == 0)
    fn = sum(1 for y, p in zip(labels, predictions) if y == 1 and p == 0)
    total = tp + fp + tn + fn
    accuracy = (tp + tn) / total if total else None
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    specificity = tn / (tn + fp) if tn + fp else None
    f1 = None
    if precision is not None and recall is not None and precision + recall:
        f1 = 2.0 * precision * recall / (precision + recall)
    denom = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc = ((tp * tn - fp * fn) / denom) if denom else None
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "f1": f1,
        "mcc": mcc,
    }


def score_case(case, necessity_weight):
    artifact_completeness = (
        int(case["has_replay_test_bool"])
        + int(case["rpc_configured_bool"])
        + int(case["metadata_passed_bool"])
    )
    blocker_count = (
        int(case["needs_archive_rpc_bool"])
        + int(case["needs_replay_logic_bool"])
        + int(case["needs_non_evm_harness_bool"])
    )
    anchors_only = 0.0
    anchors_only += 0.5 if case["rpc_configured_bool"] else 0.0
    anchors_only += 0.5 if case["metadata_passed_bool"] else 0.0
    harness_only = (
        1.0
        if case["has_replay_test_bool"] and not case["needs_non_evm_harness_bool"]
        else 0.0
    )
    readiness_numerator = (
        0.40 * int(case["has_replay_test_bool"])
        + 0.20 * int(case["rpc_configured_bool"])
        + 0.15 * int(case["metadata_passed_bool"])
        + 0.15 * (1 - int(case["needs_archive_rpc_bool"]))
        + 0.10 * (1 - int(case["needs_non_evm_harness_bool"]))
        - necessity_weight * 0.35 * int(case["needs_replay_logic_bool"])
        - necessity_weight * 0.20 * int(case["needs_archive_rpc_bool"])
        - necessity_weight * 0.25 * int(case["needs_non_evm_harness_bool"])
    )
    readiness_score = max(0.0, min(1.0, readiness_numerator))
    return {
        "artifact_completeness_count": artifact_completeness,
        "artifact_completeness_score": artifact_completeness / 3.0,
        "anchors_only_score": anchors_only,
        "harness_scaffold_only_score": harness_only,
        "readiness_score": readiness_score,
        "blocker_count": blocker_count,
    }


def build_cases(task_dir: Path):
    project_root = Path(__file__).resolve().parents[3]
    input_paths = {
        "matched": (task_dir / "matched_replay_cases.csv"),
        "taxonomy": (task_dir / "outcome_taxonomy_repaired.csv"),
        "matrix": (project_root / "blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv"),
        "counterfactual": (project_root / "blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv"),
    }
    if not input_paths["matched"].exists():
        alt = task_dir.parent / "revrun_20260514_122352_r01_task_01/matched_replay_cases.csv"
        if alt.exists():
            input_paths["matched"] = alt
    if not input_paths["taxonomy"].exists():
        alt = task_dir.parent / "revrun_20260514_122352_r01_task_01/outcome_taxonomy_repaired.csv"
        if alt.exists():
            input_paths["taxonomy"] = alt

    for name, path in input_paths.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing required input: {name} -> {path}")

    matched_rows, matched_cols = read_csv_rows(input_paths["matched"])
    taxonomy_rows, taxonomy_cols = read_csv_rows(input_paths["taxonomy"])
    matrix_rows, matrix_cols = read_csv_rows(input_paths["matrix"])
    counter_rows, counter_cols = read_csv_rows(input_paths["counterfactual"])

    taxonomy_by_id = {row["stable_case_id"]: row for row in taxonomy_rows}
    matrix_by_key = {
        (row["slug"].strip().lower(), normalize_chain(row["chain"])): row for row in matrix_rows
    }

    cases = []
    for row in matched_rows:
        stable_case_id = row["stable_case_id"]
        taxonomy = taxonomy_by_id.get(stable_case_id, {})
        slug = (row.get("replay_incident_slug") or "").strip().lower()
        chain = normalize_chain(row.get("replay_chain_normalized") or "")
        matrix = matrix_by_key.get((slug, chain))
        if matrix is None and chain == "multi_evm":
            matrix = matrix_by_key.get((slug, "multi_evm"))
        if matrix is None:
            matrix = {}
        case = {}
        case.update(row)
        for key, value in taxonomy.items():
            case[f"taxonomy_{key}"] = value
        for key, value in matrix.items():
            case[f"matrix_{key}"] = value
        case["verified_bool"] = parse_bool(
            taxonomy.get("verified_bool", row.get("revised_outcome_label", "") == "verified")
        )
        case["has_replay_test_bool"] = parse_bool(
            taxonomy.get("has_replay_test_bool", matrix.get("has_replay_test", False))
        )
        case["needs_archive_rpc_bool"] = parse_bool(
            taxonomy.get("needs_archive_rpc_bool", matrix.get("needs_archive_rpc", False))
        )
        case["needs_replay_logic_bool"] = parse_bool(
            taxonomy.get("needs_replay_logic_bool", matrix.get("needs_replay_logic", False))
        )
        case["needs_non_evm_harness_bool"] = parse_bool(
            taxonomy.get("needs_non_evm_harness_bool", matrix.get("needs_non_evm_harness", False))
        )
        case["rpc_configured_bool"] = parse_bool(matrix.get("rpc_configured", False))
        case["metadata_passed_bool"] = parse_bool(matrix.get("metadata_passed", False))
        case["is_attempted_bool"] = case["has_replay_test_bool"] and not case["verified_bool"]
        case["is_unimplemented_bool"] = not case["has_replay_test_bool"]
        case["loss_usd"] = parse_float(row.get("replay_loss_usd_numeric"), 0.0)
        case["case_group"] = (
            "verified" if case["verified_bool"] else "attempted" if case["is_attempted_bool"] else "unimplemented"
        )
        cases.append(case)

    schema = {
        "matched_columns": matched_cols,
        "taxonomy_columns": taxonomy_cols,
        "matrix_columns": matrix_cols,
        "counterfactual_columns": counter_cols,
    }
    return cases, counter_rows, input_paths, schema


def evaluate_metric(cases, score_key, threshold):
    labels = [1 if case["verified_bool"] else 0 for case in cases]
    scores = [float(case[score_key]) for case in cases]
    predictions = [1 if score >= threshold else 0 for score in scores]
    metrics = confusion_metrics(labels, predictions)
    metrics["auc"] = auc_from_scores(labels, scores)
    metrics["average_precision"] = average_precision(labels, scores)
    verified_scores = [score for score, label in zip(scores, labels) if label == 1]
    other_scores = [score for score, label in zip(scores, labels) if label == 0]
    metrics["median_verified_score"] = median(verified_scores) if verified_scores else None
    metrics["median_other_score"] = median(other_scores) if other_scores else None
    metrics["mean_verified_score"] = mean(verified_scores) if verified_scores else None
    metrics["mean_other_score"] = mean(other_scores) if other_scores else None
    metrics["cliff_delta_verified_vs_other"] = cliff_delta(verified_scores, other_scores)
    return metrics


def bootstrap_auc_ci(cases, score_key, iterations=4000, seed=42):
    rng = random.Random(seed)
    labels = [1 if case["verified_bool"] else 0 for case in cases]
    scores = [float(case[score_key]) for case in cases]
    observed = auc_from_scores(labels, scores)
    if observed is None:
        return {"estimate": None, "ci_low": None, "ci_high": None, "iterations": iterations}
    n = len(cases)
    boots = []
    attempts = 0
    while len(boots) < iterations and attempts < iterations * 20:
        attempts += 1
        sample_idx = [rng.randrange(n) for _ in range(n)]
        sample_labels = [labels[i] for i in sample_idx]
        sample_scores = [scores[i] for i in sample_idx]
        auc = auc_from_scores(sample_labels, sample_scores)
        if auc is not None:
            boots.append(auc)
    boots.sort()
    return {
        "estimate": observed,
        "ci_low": percentile(boots, 0.025),
        "ci_high": percentile(boots, 0.975),
        "iterations": len(boots),
    }


def exact_threshold_fisher(cases, score_key, threshold):
    labels = [1 if case["verified_bool"] else 0 for case in cases]
    predictions = [1 if float(case[score_key]) >= threshold else 0 for case in cases]
    metrics = confusion_metrics(labels, predictions)
    fisher = fisher_exact_twosided(metrics["tp"], metrics["fp"], metrics["fn"], metrics["tn"])
    return {"threshold": threshold, "metrics": metrics, "fisher_exact": fisher}


def threshold_sweep(cases, score_key, thresholds):
    rows = []
    for threshold in thresholds:
        metrics = evaluate_metric(cases, score_key, threshold)
        row = {
            "metric_name": score_key,
            "threshold": threshold,
            "accuracy": metrics["accuracy"],
            "precision": metrics["precision"],
            "recall": metrics["recall"],
            "specificity": metrics["specificity"],
            "f1": metrics["f1"],
            "mcc": metrics["mcc"],
            "tp": metrics["tp"],
            "fp": metrics["fp"],
            "tn": metrics["tn"],
            "fn": metrics["fn"],
        }
        rows.append(row)
    return rows


def score_distribution_rows(cases, score_keys):
    rows = []
    for metric in score_keys:
        ordered = sorted(cases, key=lambda case: float(case[metric]))
        for rank, case in enumerate(ordered, start=1):
            rows.append(
                {
                    "plot_type": "score_distribution",
                    "metric_name": metric,
                    "stable_case_id": case["stable_case_id"],
                    "x": rank,
                    "y": float(case[metric]),
                    "group": case["case_group"],
                    "verified_bool": int(case["verified_bool"]),
                }
            )
    return rows


def counterfactual_summary(counter_rows):
    by_type = {}
    for row in counter_rows:
        blocker = row.get("blocker_type", "")
        by_type[blocker] = {
            "observed_blocker_count": parse_float(row.get("observed_blocker_count"), 0.0),
            "necessary_blocker_count": parse_float(row.get("necessary_blocker_count"), 0.0),
            "rpc_fixed_counterfactual_count": parse_float(row.get("rpc_fixed_counterfactual_count"), 0.0),
            "remains_unreplayable_after_rpc_fix_count": parse_float(
                row.get("remains_unreplayable_after_rpc_fix_count"), 0.0
            ),
        }
    return by_type


def generate_research_seed(cases, robustness_rows):
    attempted_scores = [case["readiness_score"] for case in cases if case["case_group"] == "attempted"]
    unimplemented_scores = [case["readiness_score"] for case in cases if case["case_group"] == "unimplemented"]
    if not attempted_scores or not unimplemented_scores:
        return None
    attempted_mean = mean(attempted_scores)
    unimplemented_mean = mean(unimplemented_scores)
    if attempted_mean + 1e-12 < unimplemented_mean:
        return {
            "title": "Attempted-but-unverified cases score below backlog cases under readiness weighting",
            "summary": (
                "The reconstructed readiness score ranks attempted-but-unverified cases below the average "
                "unimplemented backlog case, suggesting the current penalty structure may over-penalize failed replay attempts."
            ),
            "seed_type": "metric_contradiction",
            "trigger": {
                "attempted_mean_readiness": attempted_mean,
                "unimplemented_mean_readiness": unimplemented_mean,
            },
            "follow_up_questions": [
                "Should attempted replay evidence receive explicit credit even when the replay fails?",
                "Does separating implementation completeness from execution success improve predictive validity?"
            ],
            "tags": ["readiness-metric", "robustness", "blockchain-replay"],
            "confidence": 0.74,
            "evidence_paths": [
                "baseline_comparison.csv",
                "robustness_summary.csv",
            ],
        }
    return None


def main():
    task_dir = Path(__file__).resolve().parent
    safe_print("Starting baseline and robustness evaluation...")
    cases, counter_rows, input_paths, schema = build_cases(task_dir)
    safe_print(f"Loaded {len(cases)} repaired matched cases.")

    counter_summary = counterfactual_summary(counter_rows)
    necessity_weight_grid = [0.50, 0.75, 1.00, 1.25, 1.50]
    threshold_grid = [round(x / 100.0, 2) for x in range(20, 91, 10)]
    default_necessity_weight = 1.00
    default_threshold = 0.80

    baseline_rows = []
    robustness_rows = []
    diagnostic_rows = []

    for case in cases:
        case.update(score_case(case, default_necessity_weight))

    metric_keys = [
        "readiness_score",
        "artifact_completeness_score",
        "anchors_only_score",
        "harness_scaffold_only_score",
    ]

    for case in cases:
        row = {
            "stable_case_id": case["stable_case_id"],
            "incident_name": case.get("replay_incident_name", ""),
            "chain": case.get("replay_chain_normalized", ""),
            "revised_outcome_label": case.get("revised_outcome_label", ""),
            "revised_outcome_detail": case.get("revised_outcome_detail", ""),
            "case_group": case["case_group"],
            "verified_bool": int(case["verified_bool"]),
            "has_replay_test_bool": int(case["has_replay_test_bool"]),
            "rpc_configured_bool": int(case["rpc_configured_bool"]),
            "metadata_passed_bool": int(case["metadata_passed_bool"]),
            "needs_archive_rpc_bool": int(case["needs_archive_rpc_bool"]),
            "needs_replay_logic_bool": int(case["needs_replay_logic_bool"]),
            "needs_non_evm_harness_bool": int(case["needs_non_evm_harness_bool"]),
            "artifact_completeness_count": case["artifact_completeness_count"],
            "artifact_completeness_score": round(case["artifact_completeness_score"], 6),
            "anchors_only_score": round(case["anchors_only_score"], 6),
            "harness_scaffold_only_score": round(case["harness_scaffold_only_score"], 6),
            "readiness_score": round(case["readiness_score"], 6),
            "baseline_threshold": default_threshold,
            "pred_readiness": int(case["readiness_score"] >= default_threshold),
            "pred_artifact_completeness": int(case["artifact_completeness_score"] >= default_threshold),
            "pred_anchors_only": int(case["anchors_only_score"] >= default_threshold),
            "pred_harness_scaffold_only": int(case["harness_scaffold_only_score"] >= default_threshold),
            "loss_usd": round(case["loss_usd"], 2),
        }
        baseline_rows.append(row)

    safe_print("Computing metric summaries and inferential tests...")
    inferential = {
        "metadata": {
            "analysis_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "task_directory": str(task_dir),
            "input_paths": {k: str(v) for k, v in input_paths.items()},
            "schema": schema,
            "default_threshold": default_threshold,
            "default_necessity_weight": default_necessity_weight,
            "threshold_grid": threshold_grid,
            "necessity_weight_grid": necessity_weight_grid,
            "counterfactual_summary": counter_summary,
        },
        "metric_performance": {},
        "paired_contrasts": {},
        "threshold_tests": {},
    }

    labels = [1 if case["verified_bool"] else 0 for case in cases]
    for metric in metric_keys:
        eval_default = evaluate_metric(cases, metric, default_threshold)
        auc_ci = bootstrap_auc_ci(cases, metric, iterations=3000, seed=42)
        inferential["metric_performance"][metric] = {
            "default_threshold_metrics": eval_default,
            "auc_bootstrap_ci": auc_ci,
        }
        inferential["threshold_tests"][metric] = exact_threshold_fisher(cases, metric, default_threshold)

    for metric in metric_keys[1:]:
        inferential["paired_contrasts"][f"readiness_vs_{metric}"] = {
            "auc_permutation_test": permutation_pvalue(
                labels,
                [case["readiness_score"] for case in cases],
                [case[metric] for case in cases],
            ),
            "threshold_accuracy_difference": (
                inferential["metric_performance"]["readiness_score"]["default_threshold_metrics"]["accuracy"]
                - inferential["metric_performance"][metric]["default_threshold_metrics"]["accuracy"]
            ),
            "threshold_mcc_difference": (
                (inferential["metric_performance"]["readiness_score"]["default_threshold_metrics"]["mcc"] or 0.0)
                - (inferential["metric_performance"][metric]["default_threshold_metrics"]["mcc"] or 0.0)
            ),
        }

    for threshold in threshold_grid:
        for metric in metric_keys:
            metrics = evaluate_metric(cases, metric, threshold)
            robustness_rows.append(
                {
                    "analysis_type": "threshold_sweep",
                    "metric_name": metric,
                    "necessity_weight": default_necessity_weight,
                    "threshold": threshold,
                    "accuracy": metrics["accuracy"],
                    "precision": metrics["precision"],
                    "recall": metrics["recall"],
                    "specificity": metrics["specificity"],
                    "f1": metrics["f1"],
                    "mcc": metrics["mcc"],
                    "auc": metrics["auc"],
                    "average_precision": metrics["average_precision"],
                    "tp": metrics["tp"],
                    "fp": metrics["fp"],
                    "tn": metrics["tn"],
                    "fn": metrics["fn"],
                    "auc_ci_low": inferential["metric_performance"][metric]["auc_bootstrap_ci"]["ci_low"],
                    "auc_ci_high": inferential["metric_performance"][metric]["auc_bootstrap_ci"]["ci_high"],
                }
            )

    for necessity_weight in necessity_weight_grid:
        rescored = []
        for case in cases:
            updated = dict(case)
            updated.update(score_case(updated, necessity_weight))
            rescored.append(updated)
        for threshold in threshold_grid:
            metrics = evaluate_metric(rescored, "readiness_score", threshold)
            robustness_rows.append(
                {
                    "analysis_type": "necessity_weight_sweep",
                    "metric_name": "readiness_score",
                    "necessity_weight": necessity_weight,
                    "threshold": threshold,
                    "accuracy": metrics["accuracy"],
                    "precision": metrics["precision"],
                    "recall": metrics["recall"],
                    "specificity": metrics["specificity"],
                    "f1": metrics["f1"],
                    "mcc": metrics["mcc"],
                    "auc": metrics["auc"],
                    "average_precision": metrics["average_precision"],
                    "tp": metrics["tp"],
                    "fp": metrics["fp"],
                    "tn": metrics["tn"],
                    "fn": metrics["fn"],
                    "auc_ci_low": None,
                    "auc_ci_high": None,
                }
            )

    loo_rows = []
    for drop_case in cases:
        subset = [case for case in cases if case["stable_case_id"] != drop_case["stable_case_id"]]
        metrics = evaluate_metric(subset, "readiness_score", default_threshold)
        loo_rows.append(metrics["accuracy"])
        robustness_rows.append(
            {
                "analysis_type": "leave_one_out",
                "metric_name": "readiness_score",
                "necessity_weight": default_necessity_weight,
                "threshold": default_threshold,
                "dropped_case_id": drop_case["stable_case_id"],
                "accuracy": metrics["accuracy"],
                "precision": metrics["precision"],
                "recall": metrics["recall"],
                "specificity": metrics["specificity"],
                "f1": metrics["f1"],
                "mcc": metrics["mcc"],
                "auc": metrics["auc"],
                "average_precision": metrics["average_precision"],
                "tp": metrics["tp"],
                "fp": metrics["fp"],
                "tn": metrics["tn"],
                "fn": metrics["fn"],
                "auc_ci_low": None,
                "auc_ci_high": None,
            }
        )

    diagnostic_rows.extend(score_distribution_rows(cases, metric_keys))
    for row in threshold_sweep(cases, "readiness_score", threshold_grid):
        row.update({"plot_type": "threshold_operating_curve", "stable_case_id": "", "x": row["threshold"], "y": row["mcc"], "group": "mcc"})
        diagnostic_rows.append(row)
    for row in threshold_sweep(cases, "readiness_score", threshold_grid):
        diagnostic_rows.append(
            {
                "plot_type": "threshold_operating_curve",
                "metric_name": "readiness_score",
                "stable_case_id": "",
                "x": row["threshold"],
                "y": row["accuracy"],
                "group": "accuracy",
                "verified_bool": "",
            }
        )

    research_seed = generate_research_seed(cases, robustness_rows)
    results = {
        "status": "ok",
        "n_cases": len(cases),
        "n_verified": sum(1 for case in cases if case["verified_bool"]),
        "n_attempted": sum(1 for case in cases if case["case_group"] == "attempted"),
        "n_unimplemented": sum(1 for case in cases if case["case_group"] == "unimplemented"),
        "default_threshold": default_threshold,
        "default_necessity_weight": default_necessity_weight,
        "main_metric": inferential["metric_performance"]["readiness_score"],
        "baseline_metrics": {
            metric: inferential["metric_performance"][metric] for metric in metric_keys[1:]
        },
        "paired_contrasts": inferential["paired_contrasts"],
        "leave_one_out_accuracy_ci": bootstrap_ci(
            [value for value in loo_rows if value is not None], lambda vals: mean(vals), iterations=3000, seed=7
        ),
        "research_seed": research_seed,
    }

    baseline_fields = list(baseline_rows[0].keys()) if baseline_rows else []
    robustness_fields = sorted({key for row in robustness_rows for key in row.keys()})
    diagnostic_fields = sorted({key for row in diagnostic_rows for key in row.keys()})

    write_csv(task_dir / "baseline_comparison.csv", baseline_rows, baseline_fields)
    write_csv(task_dir / "robustness_summary.csv", robustness_rows, robustness_fields)
    write_json(task_dir / "inferential_tests.json", inferential)
    write_csv(task_dir / "metric_diagnostic_plots.csv", diagnostic_rows, diagnostic_fields)
    write_json(task_dir / "results.json", results)
    if research_seed is not None:
        write_json(task_dir / "research_seed.json", research_seed)

    safe_print("Wrote baseline_comparison.csv")
    safe_print("Wrote robustness_summary.csv")
    safe_print("Wrote inferential_tests.json")
    safe_print("Wrote metric_diagnostic_plots.csv")
    safe_print("Wrote results.json")
    if research_seed is not None:
        safe_print("Wrote research_seed.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        safe_print(f"ERROR: {exc}")
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        raise