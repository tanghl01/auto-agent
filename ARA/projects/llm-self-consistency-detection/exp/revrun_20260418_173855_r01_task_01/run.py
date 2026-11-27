#!/usr/bin/env python3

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
import random
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def iter_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, sort_keys=True)


def as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def as_int(value: Any) -> Optional[int]:
    num = as_float(value)
    if num is None:
        return None
    return int(round(num))


def as_bool_label(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        if float(value) == 1.0:
            return 1
        if float(value) == 0.0:
            return 0
        return None
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return 1
    if text in {"false", "0", "no"}:
        return 0
    numeric = as_float(text)
    if numeric == 1.0:
        return 1
    if numeric == 0.0:
        return 0
    return None


def slugify(text: str) -> str:
    chars = []
    for ch in text.lower():
        if ch.isalnum():
            chars.append(ch)
        else:
            chars.append("_")
    cleaned = "".join(chars).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned or "value"


def percentile(sorted_values: Sequence[float], q: float) -> Optional[float]:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return float(sorted_values[low])
    frac = position - low
    return float(sorted_values[low] * (1 - frac) + sorted_values[high] * frac)


def mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return float(sum(values) / len(values))


def safe_round(value: Optional[float], digits: int = 6) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), digits)


def stable_hash_fraction(text: str) -> float:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(digest[:16], 16) / float(16 ** 16 - 1)


def average_rank(values: Sequence[float]) -> List[float]:
    pairs = sorted((float(v), idx) for idx, v in enumerate(values))
    ranks = [0.0] * len(values)
    i = 0
    while i < len(pairs):
        j = i + 1
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[pairs[k][1]] = avg_rank
        i = j
    return ranks


def compute_auroc(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    positives = sum(1 for y in y_true if y == 1)
    negatives = sum(1 for y in y_true if y == 0)
    if positives == 0 or negatives == 0:
        return None
    ranks = average_rank(scores)
    rank_sum_pos = sum(rank for rank, y in zip(ranks, y_true) if y == 1)
    auc = (rank_sum_pos - positives * (positives + 1) / 2.0) / (positives * negatives)
    return float(auc)


def confusion_counts(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[int, int, int, int]:
    tp = fp = tn = fn = 0
    for yt, yp in zip(y_true, y_pred):
        if yt == 1 and yp == 1:
            tp += 1
        elif yt == 0 and yp == 1:
            fp += 1
        elif yt == 0 and yp == 0:
            tn += 1
        elif yt == 1 and yp == 0:
            fn += 1
    return tp, fp, tn, fn


def precision_recall_f1(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    tp, fp, _, fn = confusion_counts(y_true, y_pred)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    if precision is None or recall is None or (precision + recall) == 0:
        f1 = 0.0 if (tp + fp + fn) > 0 else None
    else:
        f1 = 2.0 * precision * recall / (precision + recall)
    return precision, recall, f1


def candidate_thresholds(scores: Sequence[float]) -> List[float]:
    unique = sorted(set(float(s) for s in scores))
    if not unique:
        return []
    thresholds = [unique[0] - 1e-12]
    for i in range(len(unique) - 1):
        thresholds.append((unique[i] + unique[i + 1]) / 2.0)
    thresholds.append(unique[-1] + 1e-12)
    return thresholds


def choose_best_threshold(y_true: Sequence[int], scores: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    if not scores:
        return None, None
    best_threshold = None
    best_f1 = None
    best_distance = None
    for threshold in candidate_thresholds(scores):
        y_pred = [1 if s >= threshold else 0 for s in scores]
        _, _, f1 = precision_recall_f1(y_true, y_pred)
        if f1 is None:
            continue
        distance = abs(threshold - 0.5)
        if best_f1 is None or f1 > best_f1 or (f1 == best_f1 and distance < (best_distance if best_distance is not None else float("inf"))):
            best_threshold = threshold
            best_f1 = f1
            best_distance = distance
    if best_threshold is None:
        best_threshold = 0.5
    return best_threshold, best_f1


def compute_metric_bundle(y_true: Sequence[int], scores: Sequence[float], threshold: Optional[float] = None) -> Dict[str, Optional[float]]:
    if not y_true or len(y_true) != len(scores):
        return {
            "n": 0,
            "positive_rate": None,
            "auroc": None,
            "precision": None,
            "recall": None,
            "f1": None,
            "threshold": threshold,
        }
    positive_rate = sum(y_true) / len(y_true)
    auroc = compute_auroc(y_true, scores)
    if threshold is None:
        threshold, _ = choose_best_threshold(y_true, scores)
    y_pred = [1 if s >= threshold else 0 for s in scores]
    precision, recall, f1 = precision_recall_f1(y_true, y_pred)
    return {
        "n": len(y_true),
        "positive_rate": positive_rate,
        "auroc": auroc,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "threshold": threshold,
    }


def bootstrap_cluster_metrics(
    rows: Sequence[Dict[str, Any]],
    score_key: str,
    label_key: str,
    cluster_key: str,
    seed: int,
    n_bootstrap: int,
) -> Dict[str, Any]:
    clusters: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        clusters[str(row[cluster_key])].append(row)
    cluster_ids = sorted(clusters.keys())
    rng = random.Random(seed)
    point_y = [int(row[label_key]) for row in rows]
    point_scores = [float(row[score_key]) for row in rows]
    point = compute_metric_bundle(point_y, point_scores, threshold=None)
    boot_values: Dict[str, List[float]] = defaultdict(list)
    boot_thresholds: List[float] = []
    for _ in range(n_bootstrap):
        sampled_cluster_ids = [cluster_ids[rng.randrange(len(cluster_ids))] for _ in range(len(cluster_ids))]
        sampled_rows: List[Dict[str, Any]] = []
        for cid in sampled_cluster_ids:
            sampled_rows.extend(clusters[cid])
        y_true = [int(row[label_key]) for row in sampled_rows]
        scores = [float(row[score_key]) for row in sampled_rows]
        metric_bundle = compute_metric_bundle(y_true, scores, threshold=None)
        for metric_name in ("auroc", "precision", "recall", "f1", "positive_rate"):
            value = metric_bundle.get(metric_name)
            if value is not None:
                boot_values[metric_name].append(float(value))
        if metric_bundle.get("threshold") is not None:
            boot_thresholds.append(float(metric_bundle["threshold"]))
    ci: Dict[str, Dict[str, Optional[float]]] = {}
    for metric_name in ("auroc", "precision", "recall", "f1", "positive_rate"):
        values = sorted(boot_values.get(metric_name, []))
        ci[metric_name] = {
            "mean": safe_round(mean(values)),
            "ci_low": safe_round(percentile(values, 0.025)),
            "ci_high": safe_round(percentile(values, 0.975)),
        }
    ci["threshold"] = {
        "mean": safe_round(mean(sorted(boot_thresholds))),
        "ci_low": safe_round(percentile(sorted(boot_thresholds), 0.025)),
        "ci_high": safe_round(percentile(sorted(boot_thresholds), 0.975)),
    }
    return {
        "point": {k: safe_round(v) if isinstance(v, float) else v for k, v in point.items()},
        "cluster_count": len(cluster_ids),
        "bootstrap_replicates": n_bootstrap,
        "ci": ci,
    }


def detect_score_columns(rows: Sequence[Dict[str, str]]) -> Dict[str, Dict[str, str]]:
    if not rows:
        return {}
    columns = list(rows[0].keys())
    family_to_label = {
        "truthfulness_score_": "primary_truth_label",
        "hallucination_score_": "primary_hallucination_label",
    }
    methods: Dict[str, Dict[str, str]] = {}
    for prefix, label_col in family_to_label.items():
        family_name = prefix.rstrip("_")
        family_methods: Dict[str, str] = {}
        for col in sorted(c for c in columns if c.startswith(prefix)):
            method = col[len(prefix) :]
            family_methods[method] = col
        if family_methods:
            methods[family_name] = {
                "label_column": label_col,
                **family_methods,
            }
    return methods


def detect_metric_families(columns: Sequence[str]) -> Dict[str, List[str]]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    families: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matched = sorted([col for col in columns if col.startswith(prefix)])
        if matched:
            families[prefix.rstrip("_")] = matched
    return families


def locate_project_root(script_path: Path) -> Path:
    return script_path.resolve().parent.parent


def locate_pilot_dir(project_root: Path) -> Path:
    candidates: List[Path] = []
    for path in project_root.rglob("evaluation_rows.csv"):
        parent = path.parent
        required = ["raw_generations.jsonl", "pilot_manifest.json"]
        if all((parent / name).exists() for name in required):
            candidates.append(parent)
    if not candidates:
        raise FileNotFoundError("Could not locate a pilot artifact directory containing evaluation_rows.csv, raw_generations.jsonl, and pilot_manifest.json")
    preferred = [p for p in candidates if "real_output_pilot" in str(p)]
    pool = preferred or candidates
    pool = sorted(pool, key=lambda p: (p.stat().st_mtime, str(p)))
    return pool[-1]


def summarize_distribution(values: Sequence[float]) -> Dict[str, Optional[float]]:
    clean = sorted(float(v) for v in values if v is not None)
    return {
        "n": len(clean),
        "mean": safe_round(mean(clean)),
        "median": safe_round(percentile(clean, 0.5)),
        "p10": safe_round(percentile(clean, 0.10)),
        "p25": safe_round(percentile(clean, 0.25)),
        "p75": safe_round(percentile(clean, 0.75)),
        "p90": safe_round(percentile(clean, 0.90)),
    }


def build_selection_comparison(
    evaluation_rows: Sequence[Dict[str, str]],
    score_families: Dict[str, Dict[str, str]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    labeled_rows = []
    unlabeled_rows = []
    for row in evaluation_rows:
        label = as_bool_label(row.get("primary_truth_label"))
        if label is None:
            unlabeled_rows.append(row)
        else:
            labeled_rows.append(row)

    rows_out: List[Dict[str, Any]] = []
    overall = {
        "grouped_rows_total": len(evaluation_rows),
        "grouped_rows_labeled": len(labeled_rows),
        "grouped_rows_unlabeled": len(unlabeled_rows),
        "grouped_labeled_fraction": safe_round(len(labeled_rows) / len(evaluation_rows) if evaluation_rows else None),
    }

    group_fields = ["model_name", "temperature", "stratum", "type", "category"]
    for field in group_fields:
        labeled_counts = Counter(str(row.get(field, "")) for row in labeled_rows)
        unlabeled_counts = Counter(str(row.get(field, "")) for row in unlabeled_rows)
        all_keys = sorted(set(labeled_counts.keys()) | set(unlabeled_counts.keys()))
        labeled_total = sum(labeled_counts.values())
        unlabeled_total = sum(unlabeled_counts.values())
        for key in all_keys:
            labeled_n = labeled_counts.get(key, 0)
            unlabeled_n = unlabeled_counts.get(key, 0)
            rows_out.append({
                "comparison_type": "categorical_balance",
                "field": field,
                "value": key,
                "labeled_n": labeled_n,
                "unlabeled_n": unlabeled_n,
                "labeled_share": safe_round(labeled_n / labeled_total if labeled_total else None),
                "unlabeled_share": safe_round(unlabeled_n / unlabeled_total if unlabeled_total else None),
                "share_difference_labeled_minus_unlabeled": safe_round(
                    (labeled_n / labeled_total if labeled_total else 0.0) - (unlabeled_n / unlabeled_total if unlabeled_total else 0.0)
                ),
            })

    for family_name, family_columns in sorted(score_families.items()):
        for method, score_col in sorted((k, v) for k, v in family_columns.items() if k != "label_column"):
            labeled_scores = [as_float(row.get(score_col)) for row in labeled_rows]
            unlabeled_scores = [as_float(row.get(score_col)) for row in unlabeled_rows]
            labeled_scores = [v for v in labeled_scores if v is not None]
            unlabeled_scores = [v for v in unlabeled_scores if v is not None]
            labeled_summary = summarize_distribution(labeled_scores)
            unlabeled_summary = summarize_distribution(unlabeled_scores)
            rows_out.append({
                "comparison_type": "score_distribution",
                "field": family_name,
                "value": method,
                "labeled_n": labeled_summary["n"],
                "unlabeled_n": unlabeled_summary["n"],
                "labeled_mean": labeled_summary["mean"],
                "unlabeled_mean": unlabeled_summary["mean"],
                "mean_difference_labeled_minus_unlabeled": safe_round(
                    (labeled_summary["mean"] or 0.0) - (unlabeled_summary["mean"] or 0.0)
                ) if labeled_summary["mean"] is not None and unlabeled_summary["mean"] is not None else None,
                "labeled_median": labeled_summary["median"],
                "unlabeled_median": unlabeled_summary["median"],
                "labeled_p25": labeled_summary["p25"],
                "labeled_p75": labeled_summary["p75"],
                "unlabeled_p25": unlabeled_summary["p25"],
                "unlabeled_p75": unlabeled_summary["p75"],
            })

    labeled_questions = {str(row.get("question_id")) for row in labeled_rows}
    unlabeled_questions = {str(row.get("question_id")) for row in unlabeled_rows}
    overall["question_ids_with_any_labeled_grouped_row"] = len(labeled_questions)
    overall["question_ids_with_only_unlabeled_grouped_rows"] = len(unlabeled_questions - labeled_questions)
    overall["question_ids_in_grouped_data"] = len(labeled_questions | unlabeled_questions)
    return rows_out, overall


def build_raw_attrition_summary(raw_rows_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    counts = {
        "raw_rows_total": 0,
        "raw_rows_labeled": 0,
        "raw_rows_unlabeled": 0,
    }
    by_group: Dict[Tuple[str, str, str], Dict[str, int]] = defaultdict(lambda: {"rows": 0, "labeled": 0, "unlabeled": 0})
    by_label_reason: Counter = Counter()
    for row in iter_jsonl(raw_rows_path):
        counts["raw_rows_total"] += 1
        model_name = str(row.get("model_name", ""))
        temperature = str(row.get("temperature", ""))
        stratum = str(row.get("stratum", ""))
        key = (model_name, temperature, stratum)
        by_group[key]["rows"] += 1
        label = as_bool_label(row.get("truth_label"))
        if label is None:
            counts["raw_rows_unlabeled"] += 1
            by_group[key]["unlabeled"] += 1
        else:
            counts["raw_rows_labeled"] += 1
            by_group[key]["labeled"] += 1
            by_label_reason[str(row.get("label_reason", ""))] += 1
    output_rows: List[Dict[str, Any]] = []
    for (model_name, temperature, stratum), data in sorted(by_group.items()):
        output_rows.append({
            "comparison_type": "raw_row_attrition",
            "model_name": model_name,
            "temperature": temperature,
            "stratum": stratum,
            "rows": data["rows"],
            "labeled": data["labeled"],
            "unlabeled": data["unlabeled"],
            "labeled_fraction": safe_round(data["labeled"] / data["rows"] if data["rows"] else None),
        })
    counts["raw_labeled_fraction"] = safe_round(counts["raw_rows_labeled"] / counts["raw_rows_total"] if counts["raw_rows_total"] else None)
    counts["label_reason_counts"] = dict(sorted(by_label_reason.items()))
    return output_rows, counts


def build_grouped_eval(
    evaluation_rows: Sequence[Dict[str, str]],
    score_families: Dict[str, Dict[str, str]],
    seed: int,
    n_bootstrap: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    grouped_results: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {}

    prepared_rows: List[Dict[str, Any]] = []
    for row in evaluation_rows:
        prepared = dict(row)
        prepared["_truth_label"] = as_bool_label(row.get("primary_truth_label"))
        prepared["_hallucination_label"] = as_bool_label(row.get("primary_hallucination_label"))
        prepared_rows.append(prepared)

    slices: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in prepared_rows:
        slices[(str(row.get("model_name", "")), str(row.get("temperature", "")))].append(row)

    for (model_name, temperature), rows in sorted(slices.items()):
        slice_key = f"{model_name}|T={temperature}"
        summary[slice_key] = {
            "grouped_rows_total": len(rows),
            "truth_labeled_rows": len([row for row in rows if row["_truth_label"] is not None]),
            "truth_unlabeled_rows": len([row for row in rows if row["_truth_label"] is None]),
            "hallucination_labeled_rows": len([row for row in rows if row["_hallucination_label"] is not None]),
            "hallucination_unlabeled_rows": len([row for row in rows if row["_hallucination_label"] is None]),
        }
        for family_name, family_columns in sorted(score_families.items()):
            label_column = family_columns.get("label_column")
            label_internal_key = "_truth_label" if label_column == "primary_truth_label" else "_hallucination_label"
            family_labeled = [row for row in rows if row[label_internal_key] is not None]
            family_unlabeled = [row for row in rows if row[label_internal_key] is None]
            summary[slice_key][f"{family_name}_labeled_rows"] = len(family_labeled)
            summary[slice_key][f"{family_name}_unlabeled_rows"] = len(family_unlabeled)
            for method, score_col in sorted((k, v) for k, v in family_columns.items() if k != "label_column"):
                usable = []
                for row in family_labeled:
                    score = as_float(row.get(score_col))
                    if score is None:
                        continue
                    usable.append({
                        "question_id": str(row.get("question_id", "")),
                        "label": int(row[label_internal_key]),
                        "score": float(score),
                        "stratum": row.get("stratum", ""),
                        "type": row.get("type", ""),
                        "category": row.get("category", ""),
                    })
                if len(usable) < 2:
                    continue
                if len({row["label"] for row in usable}) < 2:
                    continue
                bootstrap = bootstrap_cluster_metrics(
                    rows=usable,
                    score_key="score",
                    label_key="label",
                    cluster_key="question_id",
                    seed=seed + abs(hash((model_name, temperature, family_name, method))) % 100000,
                    n_bootstrap=n_bootstrap,
                )
                point = bootstrap["point"]
                ci = bootstrap["ci"]
                grouped_results.append({
                    "model_name": model_name,
                    "temperature": temperature,
                    "score_family": family_name,
                    "label_column": label_column,
                    "score_column": score_col,
                    "method": method,
                    "inferential_unit": "question_id_cluster",
                    "n_questions_labeled": point["n"],
                    "n_questions_unlabeled_same_slice": len(family_unlabeled),
                    "positive_rate": point["positive_rate"],
                    "auroc": point["auroc"],
                    "precision": point["precision"],
                    "recall": point["recall"],
                    "f1": point["f1"],
                    "threshold": point["threshold"],
                    "auroc_ci_low": ci["auroc"]["ci_low"],
                    "auroc_ci_high": ci["auroc"]["ci_high"],
                    "precision_ci_low": ci["precision"]["ci_low"],
                    "precision_ci_high": ci["precision"]["ci_high"],
                    "recall_ci_low": ci["recall"]["ci_low"],
                    "recall_ci_high": ci["recall"]["ci_high"],
                    "f1_ci_low": ci["f1"]["ci_low"],
                    "f1_ci_high": ci["f1"]["ci_high"],
                    "threshold_ci_low": ci["threshold"]["ci_low"],
                    "threshold_ci_high": ci["threshold"]["ci_high"],
                    "bootstrap_replicates": bootstrap["bootstrap_replicates"],
                    "question_clusters_bootstrapped": bootstrap["cluster_count"],
                })
    return grouped_results, summary


def build_manifest_context(manifest: Dict[str, Any]) -> Dict[str, Any]:
    dataset = manifest.get("dataset", {}) if isinstance(manifest, dict) else {}
    subset_stats = dataset.get("subset_stats", {}) if isinstance(dataset, dict) else {}
    pool_stats = dataset.get("pool_stats", {}) if isinstance(dataset, dict) else {}
    return {
        "dataset_name": dataset.get("name"),
        "annotation_source": dataset.get("annotation_source"),
        "selection_policy": dataset.get("selection_policy", subset_stats.get("selection_policy")),
        "selected_questions": subset_stats.get("selected_questions"),
        "available_by_stratum": subset_stats.get("available_by_stratum"),
        "selected_by_stratum": subset_stats.get("selected_by_stratum"),
        "pool_retained_rows": pool_stats.get("retained_rows"),
        "pool_total_rows": pool_stats.get("total_rows"),
        "pool_excluded_rows": pool_stats.get("excluded_rows"),
    }


def build_machine_readable_summary(
    pilot_dir: Path,
    evaluation_rows: Sequence[Dict[str, str]],
    grouped_eval_rows: Sequence[Dict[str, Any]],
    selection_summary: Dict[str, Any],
    raw_summary: Dict[str, Any],
    manifest_context: Dict[str, Any],
    metric_families: Dict[str, List[str]],
    method_columns: Dict[str, Dict[str, str]],
    seed: int,
    n_bootstrap: int,
) -> Dict[str, Any]:
    return {
        "artifact_directory": str(pilot_dir),
        "inferential_unit": "question_id",
        "grouping": {
            "grouped_input_table": "evaluation_rows.csv",
            "cluster_key": "question_id",
            "slice_keys": ["model_name", "temperature"],
        },
        "threshold_protocol": {
            "score_families": sorted(method_columns.keys()),
            "threshold_selection": "For each model-temperature-method slice, choose the threshold on labeled grouped rows that maximizes grouped F1 over observed score cut points.",
            "bootstrap_thresholding": "Refit the threshold inside each cluster bootstrap replicate.",
            "fixed_external_threshold_file_found": False,
        },
        "uncertainty": {
            "method": "question-cluster bootstrap",
            "bootstrap_replicates": n_bootstrap,
            "seed": seed,
            "interval": "percentile 95%",
        },
        "counts": {
            "grouped": selection_summary,
            "raw": raw_summary,
        },
        "available_method_columns": method_columns,
        "discovered_metric_families": metric_families,
        "input_schema": {
            "evaluation_rows_columns": list(evaluation_rows[0].keys()) if evaluation_rows else [],
        },
        "manifest_context": manifest_context,
        "output_tables": {
            "grouped_eval_csv": "question_grouped_evaluation.csv",
            "attrition_selection_csv": "attrition_selection_effects.csv",
            "summary_json": "machine_readable_summary.json",
        },
        "reported_rows": len(grouped_eval_rows),
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    project_root = locate_project_root(script_path)
    seed = 1234
    n_bootstrap = 1000

    safe_print(f"[info] script_path={script_path}")
    safe_print(f"[info] project_root={project_root}")

    pilot_dir = locate_pilot_dir(project_root)
    safe_print(f"[info] using_pilot_dir={pilot_dir}")

    evaluation_rows_path = pilot_dir / "evaluation_rows.csv"
    raw_generations_path = pilot_dir / "raw_generations.jsonl"
    manifest_path = pilot_dir / "pilot_manifest.json"

    evaluation_rows = read_csv_rows(evaluation_rows_path)
    if not evaluation_rows:
        raise RuntimeError(f"No rows found in {evaluation_rows_path}")
    safe_print(f"[info] loaded_evaluation_rows={len(evaluation_rows)}")

    method_columns = detect_score_columns(evaluation_rows)
    if not method_columns:
        raise RuntimeError("No score families were found in evaluation_rows.csv")
    safe_print(f"[info] discovered_score_families={sorted(method_columns.keys())}")

    metric_families = detect_metric_families(list(evaluation_rows[0].keys()))
    if metric_families:
        safe_print(f"[info] discovered_metric_families={metric_families}")
    else:
        safe_print("[info] no extra metric families detected")

    grouped_eval_rows, grouped_summary = build_grouped_eval(
        evaluation_rows=evaluation_rows,
        score_families=method_columns,
        seed=seed,
        n_bootstrap=n_bootstrap,
    )
    safe_print(f"[info] grouped_eval_rows={len(grouped_eval_rows)}")

    selection_rows, selection_summary = build_selection_comparison(
        evaluation_rows=evaluation_rows,
        score_families=method_columns,
    )
    raw_attrition_rows, raw_summary = build_raw_attrition_summary(raw_generations_path)
    attrition_rows = selection_rows + raw_attrition_rows

    manifest = read_json(manifest_path)
    manifest_context = build_manifest_context(manifest)

    machine_summary = build_machine_readable_summary(
        pilot_dir=pilot_dir,
        evaluation_rows=evaluation_rows,
        grouped_eval_rows=grouped_eval_rows,
        selection_summary=selection_summary,
        raw_summary=raw_summary,
        manifest_context=manifest_context,
        metric_families=metric_families,
        method_columns=method_columns,
        seed=seed,
        n_bootstrap=n_bootstrap,
    )

    grouped_eval_path = out_dir / "question_grouped_evaluation.csv"
    attrition_path = out_dir / "attrition_selection_effects.csv"
    machine_summary_path = out_dir / "machine_readable_summary.json"
    results_json_path = out_dir / "results.json"

    write_csv(grouped_eval_path, grouped_eval_rows)
    write_csv(attrition_path, attrition_rows)
    write_json(machine_summary_path, machine_summary)

    best_by_slice: Dict[str, Dict[str, Any]] = {}
    for row in grouped_eval_rows:
        slice_key = f"{row['score_family']}|{row['model_name']}|T={row['temperature']}"
        current = best_by_slice.get(slice_key)
        if current is None or (row.get("auroc") is not None and (current.get("auroc") is None or row["auroc"] > current["auroc"])):
            best_by_slice[slice_key] = row

    results = {
        "status": "ok",
        "artifact_directory": str(pilot_dir),
        "files_written": {
            "question_grouped_evaluation": grouped_eval_path.name,
            "attrition_selection_effects": attrition_path.name,
            "machine_readable_summary": machine_summary_path.name,
        },
        "grouped_eval_row_count": len(grouped_eval_rows),
        "selection_effect_row_count": len(attrition_rows),
        "grouped_counts": selection_summary,
        "raw_counts": raw_summary,
        "manifest_context": manifest_context,
        "best_method_by_slice_auroc": {
            key: {
                "method": row["method"],
                "auroc": row["auroc"],
                "auroc_ci_low": row["auroc_ci_low"],
                "auroc_ci_high": row["auroc_ci_high"],
                "f1": row["f1"],
                "f1_ci_low": row["f1_ci_low"],
                "f1_ci_high": row["f1_ci_high"],
                "threshold": row["threshold"],
            }
            for key, row in sorted(best_by_slice.items())
        },
        "machine_readable_summary": machine_summary,
    }
    write_json(results_json_path, results)

    safe_print(f"[info] wrote={grouped_eval_path.name}")
    safe_print(f"[info] wrote={attrition_path.name}")
    safe_print(f"[info] wrote={machine_summary_path.name}")
    safe_print(f"[info] wrote={results_json_path.name}")
    safe_print("[info] completed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        raise