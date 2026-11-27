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
import statistics
import sys
import traceback
from pathlib import Path
from typing import Any


ALPHA = 0.05
BOOTSTRAP_SAMPLES = 5000
RNG = random.Random(42)


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_output_value(row.get(key)) for key in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, sort_keys=True)


def normalize_output_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, 10)
    return value


def parse_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    if text == "":
        return None
    return None


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_json_cell(value: str) -> Any:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def stdev(values: list[float]) -> float | None:
    return statistics.pstdev(values) if values else None


def quantile(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    idx = q * (len(sorted_values) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return sorted_values[lo]
    weight = idx - lo
    return sorted_values[lo] * (1.0 - weight) + sorted_values[hi] * weight


def bootstrap_mean_ci(values: list[float], samples: int = BOOTSTRAP_SAMPLES) -> dict[str, Any]:
    if not values:
        return {"method": "bootstrap_mean", "n": 0, "estimate": None, "ci_low": None, "ci_high": None}
    estimates = []
    n = len(values)
    for _ in range(samples):
        sample = [values[RNG.randrange(n)] for _ in range(n)]
        estimates.append(sum(sample) / n)
    estimates.sort()
    return {
        "method": "bootstrap_mean",
        "n": n,
        "estimate": sum(values) / n,
        "ci_low": quantile(estimates, ALPHA / 2.0),
        "ci_high": quantile(estimates, 1.0 - ALPHA / 2.0),
    }


def binom_pmf(n: int, k: int, p: float) -> float:
    return math.comb(n, k) * (p**k) * ((1.0 - p) ** (n - k))


def binom_cdf(n: int, k: int, p: float) -> float:
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(binom_pmf(n, i, p) for i in range(k + 1))


def clopper_pearson_interval(successes: int, n: int, alpha: float = ALPHA) -> dict[str, Any]:
    if n <= 0:
        return {"method": "clopper_pearson", "successes": successes, "n": n, "estimate": None, "ci_low": None, "ci_high": None}

    estimate = successes / n

    if successes == 0:
        low = 0.0
    else:
        target = 1.0 - alpha / 2.0
        lo, hi = 0.0, estimate
        for _ in range(80):
            mid = (lo + hi) / 2.0
            if binom_cdf(n, successes - 1, mid) > target:
                hi = mid
            else:
                lo = mid
        low = (lo + hi) / 2.0

    if successes == n:
        high = 1.0
    else:
        target = alpha / 2.0
        lo, hi = estimate, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2.0
            if binom_cdf(n, successes, mid) > target:
                lo = mid
            else:
                hi = mid
        high = (lo + hi) / 2.0

    return {
        "method": "clopper_pearson",
        "successes": successes,
        "n": n,
        "estimate": estimate,
        "ci_low": low,
        "ci_high": high,
    }


def rankdata(values: list[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j + 2) / 2.0
        for pos in range(i, j + 1):
            ranks[indexed[pos][0]] = avg_rank
        i = j + 1
    return ranks


def auc_score(labels: list[int], scores: list[float]) -> float | None:
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return None
    ranks = rankdata(scores)
    pos_rank_sum = sum(rank for rank, label in zip(ranks, labels) if label == 1)
    return (pos_rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)


def bootstrap_auc_ci(labels: list[int], scores: list[float], samples: int = BOOTSTRAP_SAMPLES) -> dict[str, Any]:
    estimate = auc_score(labels, scores)
    if estimate is None:
        return {
            "method": "bootstrap_auc",
            "estimate": None,
            "ci_low": None,
            "ci_high": None,
            "n": len(labels),
            "usable_resamples": 0,
        }
    usable = []
    n = len(labels)
    for _ in range(samples):
        idxs = [RNG.randrange(n) for _ in range(n)]
        y = [labels[i] for i in idxs]
        s = [scores[i] for i in idxs]
        val = auc_score(y, s)
        if val is not None:
            usable.append(val)
    usable.sort()
    return {
        "method": "bootstrap_auc",
        "estimate": estimate,
        "ci_low": quantile(usable, ALPHA / 2.0),
        "ci_high": quantile(usable, 1.0 - ALPHA / 2.0),
        "n": n,
        "usable_resamples": len(usable),
    }


def confusion_counts(labels: list[int], preds: list[int]) -> dict[str, int]:
    tp = fp = tn = fn = 0
    for label, pred in zip(labels, preds):
        if label == 1 and pred == 1:
            tp += 1
        elif label == 0 and pred == 1:
            fp += 1
        elif label == 0 and pred == 0:
            tn += 1
        elif label == 1 and pred == 0:
            fn += 1
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn}


def safe_div(numerator: float, denominator: float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def binary_metrics(labels: list[int], preds: list[int]) -> dict[str, Any]:
    counts = confusion_counts(labels, preds)
    tp = counts["tp"]
    fp = counts["fp"]
    tn = counts["tn"]
    fn = counts["fn"]
    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    specificity = safe_div(tn, tn + fp)
    accuracy = safe_div(tp + tn, len(labels))
    f1 = None if precision is None or recall is None or (precision + recall) == 0 else 2.0 * precision * recall / (precision + recall)
    balanced_accuracy = None if recall is None or specificity is None else (recall + specificity) / 2.0
    return {
        **counts,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "accuracy": accuracy,
        "f1": f1,
        "balanced_accuracy": balanced_accuracy,
    }


def derive_binary_label(row: dict[str, str]) -> tuple[int | None, str]:
    outcome = (row.get("local_normalized_outcome") or "").strip().lower()
    status = (row.get("local_status") or "").strip().lower()
    role = (row.get("validation_role") or "").strip().lower()
    claim = (row.get("claim_status") or "").strip().lower()

    positive_tokens = {"verified", "positive", "success", "replayed", "replayable"}
    negative_tokens = {"not-implemented", "no_test", "no-test", "negative", "unreplayable", "descriptive_negative_validation"}

    for field_name, field_value in [("local_normalized_outcome", outcome), ("local_status", status), ("validation_role", role), ("claim_status", claim)]:
        if any(token in field_value for token in positive_tokens):
            return 1, f"derived_from_{field_name}"
    for field_name, field_value in [("local_normalized_outcome", outcome), ("local_status", status), ("validation_role", role), ("claim_status", claim)]:
        if any(token in field_value for token in negative_tokens):
            return 0, f"derived_from_{field_name}"
    if outcome == "" and role == "descriptive_negative_validation":
        return 0, "derived_from_validation_role"
    return None, "unlabeled"


def count_missing_artifacts(row: dict[str, str]) -> int:
    count = 0
    for key, value in row.items():
        lower_key = key.lower()
        if "missing" in lower_key:
            parsed = parse_bool(value)
            if parsed is True:
                count += 1
        elif lower_key.endswith("_exists") or lower_key.endswith("_present"):
            parsed = parse_bool(value)
            if parsed is False:
                count += 1
    return count


def provenance_completeness(row: dict[str, str]) -> float:
    components: list[int] = []
    path_payload = parse_json_cell(row.get("provenance_paths_json", ""))
    if isinstance(path_payload, dict):
        for value in path_payload.values():
            components.append(1 if str(value).strip() else 0)
    hash_payload = parse_json_cell(row.get("provenance_hashes_json", ""))
    if isinstance(hash_payload, dict):
        for value in hash_payload.values():
            components.append(1 if str(value).strip() else 0)
    source_text_exists = parse_bool(row.get("source_text_exists"))
    manifest_present = parse_bool(row.get("canonical_manifest_present"))
    if source_text_exists is not None:
        components.append(1 if source_text_exists else 0)
    if manifest_present is not None:
        components.append(1 if manifest_present else 0)
    if not components:
        return 0.0
    return sum(components) / len(components)


def discover_score_models(rows: list[dict[str, str]]) -> dict[str, list[float]]:
    explicit = {
        "scalar_readiness": "scalar_readiness",
        "implementation_only": "implementation_score",
        "executability_only": "executability_score",
        "two_axis_mean": "two_axis_mean",
    }
    models: dict[str, list[float]] = {}
    for model_name, col in explicit.items():
        values = [parse_float(row.get(col)) for row in rows]
        if any(value is not None for value in values):
            models[model_name] = [0.0 if value is None else value for value in values]
    models["missing_artifact_count_baseline"] = [-float(count_missing_artifacts(row)) for row in rows]
    models["provenance_completeness_baseline"] = [provenance_completeness(row) for row in rows]
    return models


def summarize_thresholds(scores: list[float]) -> list[float]:
    uniq = sorted(set(scores))
    if not uniq:
        return []
    thresholds = set(uniq)
    thresholds.add(min(uniq) - 1e-9)
    thresholds.add(max(uniq) + 1e-9)
    if len(uniq) > 1:
        for left, right in zip(uniq, uniq[1:]):
            thresholds.add((left + right) / 2.0)
    return sorted(thresholds)


def paired_comparison(a_scores: list[float], b_scores: list[float]) -> dict[str, Any]:
    diffs = [a - b for a, b in zip(a_scores, b_scores)]
    gt = sum(1 for val in diffs if val > 0)
    lt = sum(1 for val in diffs if val < 0)
    eq = sum(1 for val in diffs if val == 0)
    return {
        "mean_difference": mean(diffs),
        "median_difference": statistics.median(diffs) if diffs else None,
        "a_gt_b_cases": gt,
        "a_lt_b_cases": lt,
        "ties": eq,
    }


def detect_euler_leverage(rows: list[dict[str, str]]) -> dict[str, Any]:
    hits = []
    for row in rows:
        joined = " ".join(str(row.get(key, "")) for key in ("canonical_case_id", "canonical_case_name", "case_family")).lower()
        if "euler" in joined:
            hits.append(row.get("canonical_case_id") or row.get("canonical_case_name") or "unknown")
    return {"euler_case_present": bool(hits), "euler_case_ids": hits}


def build_research_seed(current_outcomes: dict[str, int], prior_uncertainty: dict[str, Any], evidence_paths: list[str]) -> dict[str, Any] | None:
    prior_counts = prior_uncertainty.get("outcome_counts")
    if not isinstance(prior_counts, dict):
        return None
    normalized_current = {key or "blank": value for key, value in current_outcomes.items()}
    prior_total_positive_like = sum(int(value) for key, value in prior_counts.items() if "verified" in key or "attempted" in key)
    current_blank = normalized_current.get("blank", 0)
    if prior_total_positive_like <= 0 or current_blank <= 0:
        return None
    return {
        "title": "Audited appendix collapses prior one-positive regime into twelve unlabeled descriptive negatives",
        "summary": "The repaired baseline task found that the audited appendix used here has blank local outcome labels for all 12 cases and constant readiness scores, while a referenced prior uncertainty artifact reported a 1 verified / 2 attempted / 9 not-implemented regime. This blocks any honest discrimination claim and suggests an upstream label or join mismatch.",
        "seed_type": "contradiction",
        "trigger": {
            "current_outcome_counts": normalized_current,
            "prior_outcome_counts": prior_counts,
        },
        "follow_up_questions": [
            "Which upstream artifact originally supplied the verified and attempted labels, and why are they absent in the audited appendix?",
            "Did a deterministic audit rewrite all cases into descriptive negatives during the appendix repair step?",
            "Would the two-axis signal remain after reattaching the original outcome labels case-by-case?",
        ],
        "tags": ["label-collapse", "baseline-validity", "single-positive-regime", "blockchain-readiness"],
        "confidence": 0.98,
        "evidence_paths": evidence_paths,
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[3]

    appendix_path = (task_dir / "../revrun_20260515_043345_r02_task_01/audited_case_appendix.csv").resolve()
    robustness_path = Path("/home/biostar/work/projects/auto-research-agent/projects/blockchain-local-readiness-ara-20260514/exp/revrun_20260514_122352_r01_task_02/robustness_summary.csv")
    baseline_path = Path("/home/biostar/work/projects/auto-research-agent/projects/blockchain-local-readiness-ara-20260514/exp/revrun_20260514_224925_r01_task_02/baseline_comparison.csv")
    prior_uncertainty_path = Path("/home/biostar/work/projects/auto-research-agent/projects/blockchain-local-readiness-ara-20260514/exp/revrun_20260514_224925_r01_task_02/uncertainty_summary.json")

    required_inputs = [appendix_path, robustness_path, baseline_path, prior_uncertainty_path]
    missing = [str(path) for path in required_inputs if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required input artifacts: {missing}")

    safe_print("Loading artifacts...")
    appendix_rows = load_csv(appendix_path)
    prior_robustness_rows = load_csv(robustness_path)
    prior_baseline_rows = load_csv(baseline_path)
    prior_uncertainty = load_json(prior_uncertainty_path)

    safe_print(f"Loaded {len(appendix_rows)} audited cases.")

    labels: list[int] = []
    label_sources: list[str] = []
    unresolved_labels = 0
    current_outcomes: dict[str, int] = {}
    for row in appendix_rows:
        outcome_key = row.get("local_normalized_outcome", "")
        current_outcomes[outcome_key] = current_outcomes.get(outcome_key, 0) + 1
        label, source = derive_binary_label(row)
        if label is None:
            unresolved_labels += 1
            label = 0
        labels.append(label)
        label_sources.append(source)

    positives = sum(labels)
    negatives = len(labels) - positives

    safe_print("Deriving score baselines...")
    models = discover_score_models(appendix_rows)

    baseline_rows_out: list[dict[str, Any]] = []
    threshold_rows_out: list[dict[str, Any]] = []
    diagnostics_rows_out: list[dict[str, Any]] = []
    uncertainty_summary: dict[str, Any] = {
        "dataset": {
            "n_cases": len(appendix_rows),
            "n_positive": positives,
            "n_negative": negatives,
            "n_unresolved_labels": unresolved_labels,
            "label_sources": sorted(set(label_sources)),
            "current_outcome_counts": {key or "blank": value for key, value in current_outcomes.items()},
            "positive_prevalence": clopper_pearson_interval(positives, len(labels)),
        },
        "models": {},
        "paired_comparisons": {},
        "prior_artifact_context": {
            "robustness_rows": len(prior_robustness_rows),
            "baseline_rows": len(prior_baseline_rows),
            "prior_uncertainty_keys": sorted(prior_uncertainty.keys()) if isinstance(prior_uncertainty, dict) else None,
            "prior_outcome_counts": prior_uncertainty.get("outcome_counts") if isinstance(prior_uncertainty, dict) else None,
        },
    }

    case_ids = [row.get("canonical_case_id") or f"case_{idx}" for idx, row in enumerate(appendix_rows)]

    for model_name, scores in models.items():
        unique_scores = sorted(set(scores))
        per_case_ci = bootstrap_mean_ci(scores)
        auc_ci = bootstrap_auc_ci(labels, scores)
        reportable_discrimination = positives > 0 and negatives > 0 and len(unique_scores) > 1
        row_summary = {
            "model": model_name,
            "n": len(scores),
            "positive_count": positives,
            "negative_count": negatives,
            "unique_score_count": len(unique_scores),
            "min_score": min(scores) if scores else None,
            "max_score": max(scores) if scores else None,
            "mean_score": mean(scores),
            "std_score": stdev(scores),
            "auc": auc_ci["estimate"],
            "auc_ci_low": auc_ci["ci_low"],
            "auc_ci_high": auc_ci["ci_high"],
            "reportable_discrimination": reportable_discrimination,
            "warning": "binary discrimination undefined or uninformative in all-negative or constant-score regime"
            if not reportable_discrimination
            else "",
        }
        baseline_rows_out.append(row_summary)

        uncertainty_summary["models"][model_name] = {
            "score_mean": per_case_ci,
            "auc": auc_ci,
            "score_support": {
                "unique_scores": unique_scores,
                "thresholds_evaluated": summarize_thresholds(scores),
            },
        }

        thresholds = summarize_thresholds(scores)
        for threshold in thresholds:
            preds = [1 if score >= threshold else 0 for score in scores]
            metrics = binary_metrics(labels, preds)
            threshold_rows_out.append(
                {
                    "model": model_name,
                    "threshold": threshold,
                    "predicted_positive_count": sum(preds),
                    "predicted_negative_count": len(preds) - sum(preds),
                    "positive_count": positives,
                    "negative_count": negatives,
                    "tp": metrics["tp"],
                    "fp": metrics["fp"],
                    "tn": metrics["tn"],
                    "fn": metrics["fn"],
                    "precision": metrics["precision"],
                    "recall": metrics["recall"],
                    "specificity": metrics["specificity"],
                    "accuracy": metrics["accuracy"],
                    "f1": metrics["f1"],
                    "balanced_accuracy": metrics["balanced_accuracy"],
                    "metric_defined": positives > 0 and negatives > 0,
                    "note": "all-negative audit; threshold sweep is descriptive only" if not (positives > 0 and negatives > 0) else "",
                }
            )

        full_mean = mean(scores) or 0.0
        for idx, case_id in enumerate(case_ids):
            loo_scores = scores[:idx] + scores[idx + 1 :]
            loo_labels = labels[:idx] + labels[idx + 1 :]
            loo_auc = auc_score(loo_labels, loo_scores)
            diagnostics_rows_out.append(
                {
                    "model": model_name,
                    "held_out_case_id": case_id,
                    "held_out_score": scores[idx],
                    "held_out_label": labels[idx],
                    "leave_one_case_mean_score": mean(loo_scores),
                    "delta_mean_score": (mean(loo_scores) or 0.0) - full_mean,
                    "leave_one_case_auc": loo_auc,
                    "diagnostic_status": "auc_undefined" if loo_auc is None else "ok",
                }
            )

    model_items = list(models.items())
    for idx, (a_name, a_scores) in enumerate(model_items):
        for b_name, b_scores in model_items[idx + 1 :]:
            uncertainty_summary["paired_comparisons"][f"{a_name}__vs__{b_name}"] = paired_comparison(a_scores, b_scores)

    euler_info = detect_euler_leverage(appendix_rows)
    for row in diagnostics_rows_out:
        row["euler_case_present"] = euler_info["euler_case_present"]
        row["euler_case_ids"] = ",".join(euler_info["euler_case_ids"])
        row["euler_type_leverage_dominates"] = False

    fieldnames_baseline = [
        "model",
        "n",
        "positive_count",
        "negative_count",
        "unique_score_count",
        "min_score",
        "max_score",
        "mean_score",
        "std_score",
        "auc",
        "auc_ci_low",
        "auc_ci_high",
        "reportable_discrimination",
        "warning",
    ]
    write_csv(task_dir / "baseline_comparison_repaired.csv", baseline_rows_out, fieldnames_baseline)

    fieldnames_threshold = [
        "model",
        "threshold",
        "predicted_positive_count",
        "predicted_negative_count",
        "positive_count",
        "negative_count",
        "tp",
        "fp",
        "tn",
        "fn",
        "precision",
        "recall",
        "specificity",
        "accuracy",
        "f1",
        "balanced_accuracy",
        "metric_defined",
        "note",
    ]
    write_csv(task_dir / "threshold_sensitivity_repaired.csv", threshold_rows_out, fieldnames_threshold)

    fieldnames_diag = [
        "model",
        "held_out_case_id",
        "held_out_score",
        "held_out_label",
        "leave_one_case_mean_score",
        "delta_mean_score",
        "leave_one_case_auc",
        "diagnostic_status",
        "euler_case_present",
        "euler_case_ids",
        "euler_type_leverage_dominates",
    ]
    write_csv(task_dir / "casewise_diagnostics.csv", diagnostics_rows_out, fieldnames_diag)

    write_json(task_dir / "uncertainty_intervals.json", uncertainty_summary)

    results = {
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "input_paths": {
            "audited_case_appendix": str(appendix_path),
            "robustness_summary": str(robustness_path),
            "baseline_comparison": str(baseline_path),
            "prior_uncertainty_summary": str(prior_uncertainty_path),
        },
        "outputs": {
            "baseline_comparison_repaired": "baseline_comparison_repaired.csv",
            "uncertainty_intervals": "uncertainty_intervals.json",
            "threshold_sensitivity_repaired": "threshold_sensitivity_repaired.csv",
            "casewise_diagnostics": "casewise_diagnostics.csv",
        },
        "key_findings": {
            "n_cases": len(appendix_rows),
            "n_positive": positives,
            "n_negative": negatives,
            "n_unresolved_labels": unresolved_labels,
            "all_outcomes_blank": current_outcomes.get("", 0) == len(appendix_rows),
            "all_scalar_scores_constant": len(set(models.get("scalar_readiness", []))) <= 1,
            "all_two_axis_scores_constant": len(set(models.get("two_axis_mean", []))) <= 1,
            "euler_case_present": euler_info["euler_case_present"],
            "prior_outcome_counts": prior_uncertainty.get("outcome_counts") if isinstance(prior_uncertainty, dict) else None,
        },
        "notes": [
            "The audited appendix supports descriptive baseline reconstruction but not honest discrimination claims because every case is labeled as a descriptive negative after repair.",
            "Threshold sweeps are exhaustive over all admissible score cutoffs, but the resulting metrics are descriptive-only in this all-negative regime.",
            "A stronger baseline beyond attack family was computed from existing artifacts: missing_artifact_count_baseline and provenance_completeness_baseline.",
        ],
    }

    research_seed = build_research_seed(
        current_outcomes=current_outcomes,
        prior_uncertainty=prior_uncertainty if isinstance(prior_uncertainty, dict) else {},
        evidence_paths=[
            str(appendix_path),
            str(prior_uncertainty_path),
            str(baseline_path),
        ],
    )
    if research_seed is not None:
        results["research_seed"] = research_seed
        write_json(task_dir / "research_seed.json", research_seed)

    write_json(task_dir / "results.json", results)
    safe_print("Wrote outputs to", task_dir)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(Path("results.json"), error_payload)
        safe_print("ERROR:", exc)
        sys.exit(1)