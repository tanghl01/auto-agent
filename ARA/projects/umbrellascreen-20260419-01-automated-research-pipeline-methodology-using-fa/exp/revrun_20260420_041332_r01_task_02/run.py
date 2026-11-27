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
import inspect
import importlib.util
import json
import math
import os
import random
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PRINT_ENABLED = True
RANDOM_SEED = 42
LABELS = ["continue", "minimal_repair", "stop"]
PROMISING_LABEL = "continue"


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def mean(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return sum(clean) / len(clean)


def median(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.median(values))


def try_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    lowered = text.lower()
    if lowered in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except Exception:
        return None


def try_int(value: Any) -> int | None:
    parsed = try_float(value)
    if parsed is None:
        return None
    try:
        return int(parsed)
    except Exception:
        return None


def sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def softmax(logits: list[float]) -> list[float]:
    if not logits:
        return []
    max_logit = max(logits)
    exps = [math.exp(clamp(x - max_logit, -60.0, 60.0)) for x in logits]
    total = sum(exps)
    if total <= 0.0:
        return [1.0 / len(logits)] * len(logits)
    return [value / total for value in exps]


def brier_score_binary(y_true: list[int], y_prob: list[float]) -> float | None:
    if not y_true:
        return None
    return sum((float(prob) - float(label)) ** 2 for label, prob in zip(y_true, y_prob)) / len(y_true)


def log_loss_binary(y_true: list[int], y_prob: list[float]) -> float | None:
    if not y_true:
        return None
    total = 0.0
    for label, prob in zip(y_true, y_prob):
        p = clamp(float(prob), 1e-9, 1.0 - 1e-9)
        total += -(label * math.log(p) + (1 - label) * math.log(1.0 - p))
    return total / len(y_true)


def ece_binary(y_true: list[int], y_prob: list[float], bins: int = 10) -> float | None:
    if not y_true:
        return None
    n = len(y_true)
    total = 0.0
    for bin_idx in range(bins):
        lo = bin_idx / bins
        hi = (bin_idx + 1) / bins
        bucket = [idx for idx, prob in enumerate(y_prob) if (prob >= lo and (prob < hi or (bin_idx == bins - 1 and prob <= hi)))]
        if not bucket:
            continue
        acc = sum(y_true[idx] for idx in bucket) / len(bucket)
        conf = sum(y_prob[idx] for idx in bucket) / len(bucket)
        total += len(bucket) / n * abs(acc - conf)
    return total


def json_dump(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    if fieldnames is None:
        seen: list[str] = []
        seen_set: set[str] = set()
        for row in rows:
            for key in row.keys():
                if key not in seen_set:
                    seen_set.add(key)
                    seen.append(key)
        fieldnames = seen
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def find_project_root(script_path: Path) -> Path:
    for ancestor in [script_path.parent] + list(script_path.parents):
        if ancestor.name == "projects" and ancestor.is_dir():
            return ancestor
        candidate = ancestor / "projects"
        if candidate.is_dir():
            return candidate
    raise RuntimeError("Could not locate projects root from Path(__file__).resolve()")


def inspect_environment() -> dict[str, Any]:
    packages = {}
    for name in ["numpy", "pandas", "sklearn", "torch", "transformers", "datasets", "accelerate", "peft"]:
        spec = importlib.util.find_spec(name)
        packages[name] = {
            "available": bool(spec),
            "origin": None if spec is None else spec.origin,
        }
    return {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "cwd": str(Path.cwd()),
        "packages": packages,
        "csv_module_available": True,
        "logistic_impl": "pure_python_softmax_regression",
        "boosting_impl": "pure_python_samme_stumps",
    }


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def discover_metric_columns(rows: list[dict[str, Any]], prefixes: list[str]) -> dict[str, list[str]]:
    keys = sorted(rows[0].keys()) if rows else []
    found = {}
    for prefix in prefixes:
        cols = [key for key in keys if key.startswith(prefix)]
        cols.sort()
        found[prefix] = cols
    return found


def add_trace_sequential_features(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("project", ""))].append(row)
    output: list[dict[str, Any]] = []
    for project in sorted(grouped):
        ordered = sorted(
            grouped[project],
            key=lambda item: (
                try_int(item.get("prefix_review_index")) or 0,
                str(item.get("batch_name", "")),
                str(item.get("review_path", "")),
            ),
        )
        prior_scores: list[float] = []
        no_improve_streak = 0
        last_score: float | None = None
        running_best = None
        for row in ordered:
            score = try_float(row.get("overall")) or 0.0
            prior_mean = mean(prior_scores) or score
            prior_var = 0.0
            if len(prior_scores) >= 2:
                prior_var = statistics.pvariance(prior_scores)
            score_delta_prev = 0.0 if last_score is None else score - last_score
            if running_best is None:
                running_best = score
            else:
                running_best = max(running_best, score)
            improved = score > (max(prior_scores) if prior_scores else score)
            if prior_scores:
                if improved:
                    no_improve_streak = 0
                else:
                    no_improve_streak += 1
            blocker_proxy = (try_float(row.get("scientific_gap_count")) or 0.0) + (try_float(row.get("required_change_count")) or 0.0)
            history_gap = try_float(row.get("history_scientific_gap_count")) or 0.0
            attempts = try_float(row.get("prefix_review_index")) or 1.0
            enriched = dict(row)
            enriched["seq_prior_mean_overall"] = prior_mean
            enriched["seq_prior_variance_overall"] = prior_var
            enriched["seq_score_delta_prev"] = score_delta_prev
            enriched["seq_no_improve_streak"] = float(no_improve_streak)
            enriched["seq_running_best"] = running_best
            enriched["seq_stagnation"] = float(1 if attempts >= 2 and score_delta_prev <= 0.0 else 0)
            enriched["seq_blocker_pressure"] = blocker_proxy
            enriched["seq_blocker_persistence"] = blocker_proxy + max(history_gap * 0.25, 0.0)
            enriched["seq_failed_repairs_proxy"] = float(max((try_int(row.get("prefix_review_index")) or 1) - 1, 0))
            output.append(enriched)
            prior_scores.append(score)
            last_score = score
    return output


def load_view_configs(base_dir: Path) -> list[dict[str, Any]]:
    task_simple_dir = base_dir.parent / "task_01"
    audit_dir = base_dir.parent / "revrun_20260420_041332_r01_task_01"
    configs: list[dict[str, Any]] = []

    trace_path = task_simple_dir / "trace_dataset.csv"
    if trace_path.exists():
        trace_rows = add_trace_sequential_features(load_csv_rows(trace_path))
        configs.append(
            {
                "view_name": "trace_main",
                "dataset_path": str(trace_path),
                "rows": trace_rows,
                "project_key": "project",
                "row_id_key": "review_path",
                "label_key": "triage_label",
                "subset_name": "all",
                "notes": "Full trace-level dataset from task_01 with derived sequential features.",
            }
        )

    audit_views = [
        ("latest_original", audit_dir / "one_state_per_project_latest.csv", "original_score_label"),
        ("best_score_original", audit_dir / "one_state_per_project_best_score.csv", "original_score_label"),
        ("earliest_actionable_original", audit_dir / "earliest_actionable_state_only.csv", "original_score_label"),
        ("latest_alt_revision", audit_dir / "one_state_per_project_latest.csv", "alternative_revision_label"),
        ("latest_alt_evidence", audit_dir / "one_state_per_project_latest.csv", "alternative_evidence_label"),
    ]
    for view_name, path, label_key in audit_views:
        if path.exists():
            rows = load_csv_rows(path)
            if rows and label_key in rows[0]:
                configs.append(
                    {
                        "view_name": view_name,
                        "dataset_path": str(path),
                        "rows": rows,
                        "project_key": "project",
                        "row_id_key": "state_id" if "state_id" in rows[0] else ("review_path" if "review_path" in rows[0] else "project"),
                        "label_key": label_key,
                        "subset_name": "all",
                        "notes": "Project-level robustness view from task_01 audit export.",
                    }
                )
                if "has_history" in rows[0]:
                    configs.append(
                        {
                            "view_name": view_name,
                            "dataset_path": str(path),
                            "rows": [row for row in rows if (try_int(row.get("has_history")) or 0) == 1],
                            "project_key": "project",
                            "row_id_key": "state_id" if "state_id" in rows[0] else ("review_path" if "review_path" in rows[0] else "project"),
                            "label_key": label_key,
                            "subset_name": "history_only",
                            "notes": "History-only subset for robustness.",
                        }
                    )
                if "overall" in rows[0]:
                    configs.append(
                        {
                            "view_name": view_name,
                            "dataset_path": str(path),
                            "rows": [
                                row
                                for row in rows
                                if (try_float(row.get("overall")) is not None and 5.0 <= float(try_float(row.get("overall"))) <= 6.0)
                            ],
                            "project_key": "project",
                            "row_id_key": "state_id" if "state_id" in rows[0] else ("review_path" if "review_path" in rows[0] else "project"),
                            "label_key": label_key,
                            "subset_name": "boundary_5_6",
                            "notes": "Boundary-score subset for robustness.",
                        }
                    )
    filtered = []
    for config in configs:
        rows = config["rows"]
        if not rows:
            continue
        label_key = config["label_key"]
        cleaned_rows = [row for row in rows if str(row.get(label_key, "")).strip() in LABELS]
        projects = sorted({str(row.get(config["project_key"], "")).strip() for row in cleaned_rows if str(row.get(config["project_key"], "")).strip()})
        if cleaned_rows and len(projects) >= 2:
            clone = dict(config)
            clone["rows"] = cleaned_rows
            filtered.append(clone)
    return filtered


def infer_numeric_features(rows: list[dict[str, Any]], preferred: list[str]) -> list[str]:
    if not rows:
        return []
    available = set(rows[0].keys())
    features: list[str] = []
    for name in preferred:
        if name in available:
            numeric_count = sum(1 for row in rows if try_float(row.get(name)) is not None)
            if numeric_count >= max(2, int(0.5 * len(rows))):
                features.append(name)
    return features


def feature_specs(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    score_only = infer_numeric_features(rows, ["overall"])
    seq_pref = [
        "overall",
        "prefix_best_overall",
        "delta_to_best",
        "delta_to_final",
        "prefix_review_index",
        "seq_prior_mean_overall",
        "seq_prior_variance_overall",
        "seq_score_delta_prev",
        "seq_no_improve_streak",
        "seq_stagnation",
        "seq_blocker_pressure",
        "seq_blocker_persistence",
        "seq_failed_repairs_proxy",
        "scientific_gap_count",
        "scientific_gap_count_local",
        "required_change_count",
        "current_blocker_proxy_count",
        "history_scientific_gap_count",
        "remaining_states_after",
        "state_index",
        "states_in_project",
        "review_count",
        "boundary_5_6",
    ]
    failure_pref = seq_pref + [
        "clarity",
        "soundness",
        "significance",
        "novelty",
        "weakness_count",
        "publishability_text_ready",
        "publishability_scientific_ready",
        "scope_flag",
        "baseline_flag",
        "novelty_flag",
        "method_flag",
        "data_flag",
        "stats_flag",
        "flag_scope",
        "flag_baseline",
        "flag_novelty",
        "flag_method",
        "flag_data",
        "flag_stats",
        "flag_writing",
        "exp_status_failed_count",
        "later_round_exists",
        "has_blocking_reason",
    ]
    return {
        "score_only": score_only,
        "trajectory_aware": infer_numeric_features(rows, seq_pref),
        "failure_aware": infer_numeric_features(rows, failure_pref),
    }


def standardize_features(rows: list[dict[str, Any]], feature_names: list[str], stats: dict[str, dict[str, float]] | None = None) -> tuple[list[list[float]], dict[str, dict[str, float]]]:
    if stats is None:
        stats = {}
        for name in feature_names:
            values = [try_float(row.get(name)) for row in rows]
            clean = [float(value) for value in values if value is not None and math.isfinite(float(value))]
            med = median(clean) if clean else 0.0
            mean_value = mean(clean) if clean else 0.0
            variance = mean([(value - mean_value) ** 2 for value in clean]) if clean else 0.0
            std = math.sqrt(variance) if variance > 1e-12 else 1.0
            stats[name] = {"median": med, "mean": mean_value, "std": std}
    matrix: list[list[float]] = []
    for row in rows:
        values: list[float] = []
        for name in feature_names:
            value = try_float(row.get(name))
            if value is None or not math.isfinite(float(value)):
                value = stats[name]["median"]
            scaled = (float(value) - stats[name]["mean"]) / stats[name]["std"]
            values.append(scaled)
        matrix.append(values)
    return matrix, stats


def raw_features(rows: list[dict[str, Any]], feature_names: list[str], medians: dict[str, float] | None = None) -> tuple[list[list[float]], dict[str, float]]:
    if medians is None:
        medians = {}
        for name in feature_names:
            vals = [try_float(row.get(name)) for row in rows]
            clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
            medians[name] = median(clean) if clean else 0.0
    matrix: list[list[float]] = []
    for row in rows:
        values = []
        for name in feature_names:
            value = try_float(row.get(name))
            if value is None or not math.isfinite(float(value)):
                value = medians[name]
            values.append(float(value))
        matrix.append(values)
    return matrix, medians


class SoftmaxRegression:
    def __init__(self, labels: list[str], learning_rate: float = 0.05, epochs: int = 300, l2: float = 0.1) -> None:
        self.labels = list(labels)
        self.learning_rate = float(learning_rate)
        self.epochs = int(epochs)
        self.l2 = float(l2)
        self.weights: list[list[float]] = []
        self.bias: list[float] = []

    def fit(self, x: list[list[float]], y: list[str]) -> None:
        if not x:
            raise ValueError("SoftmaxRegression.fit received no training rows")
        n_features = len(x[0])
        n_classes = len(self.labels)
        label_to_idx = {label: idx for idx, label in enumerate(self.labels)}
        self.weights = [[0.0 for _ in range(n_features)] for _ in range(n_classes)]
        self.bias = [0.0 for _ in range(n_classes)]
        for _epoch in range(self.epochs):
            grad_w = [[0.0 for _ in range(n_features)] for _ in range(n_classes)]
            grad_b = [0.0 for _ in range(n_classes)]
            n = len(x)
            for features, label in zip(x, y):
                logits = []
                for class_idx in range(n_classes):
                    score = self.bias[class_idx]
                    weights = self.weights[class_idx]
                    for feat_idx, value in enumerate(features):
                        score += weights[feat_idx] * value
                    logits.append(score)
                probs = softmax(logits)
                gold_idx = label_to_idx[label]
                for class_idx in range(n_classes):
                    error = probs[class_idx] - (1.0 if class_idx == gold_idx else 0.0)
                    grad_b[class_idx] += error
                    for feat_idx, value in enumerate(features):
                        grad_w[class_idx][feat_idx] += error * value
            scale = self.learning_rate / max(len(x), 1)
            for class_idx in range(n_classes):
                for feat_idx in range(n_features):
                    reg = self.l2 * self.weights[class_idx][feat_idx]
                    self.weights[class_idx][feat_idx] -= scale * (grad_w[class_idx][feat_idx] + reg)
                self.bias[class_idx] -= scale * grad_b[class_idx]

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        probs: list[list[float]] = []
        for features in x:
            logits = []
            for class_idx in range(len(self.labels)):
                score = self.bias[class_idx]
                for feat_idx, value in enumerate(features):
                    score += self.weights[class_idx][feat_idx] * value
                logits.append(score)
            probs.append(softmax(logits))
        return probs


@dataclass
class Stump:
    feature_idx: int
    threshold: float
    left_class: str
    right_class: str
    alpha: float


class SammeStumps:
    def __init__(self, labels: list[str], n_estimators: int = 15) -> None:
        self.labels = list(labels)
        self.n_estimators = int(n_estimators)
        self.stumps: list[Stump] = []

    def fit(self, x: list[list[float]], y: list[str]) -> None:
        if not x:
            raise ValueError("SammeStumps.fit received no training rows")
        n_samples = len(x)
        n_features = len(x[0])
        n_classes = len(self.labels)
        sample_weights = [1.0 / n_samples] * n_samples
        self.stumps = []
        for _ in range(self.n_estimators):
            best = None
            best_err = 1.0
            for feature_idx in range(n_features):
                values = sorted({row[feature_idx] for row in x})
                if not values:
                    continue
                thresholds = []
                if len(values) == 1:
                    thresholds = [values[0]]
                else:
                    thresholds = [(values[i] + values[i + 1]) / 2.0 for i in range(len(values) - 1)]
                for threshold in thresholds:
                    left_counts: Counter[str] = Counter()
                    right_counts: Counter[str] = Counter()
                    for idx, row in enumerate(x):
                        if row[feature_idx] <= threshold:
                            left_counts[y[idx]] += sample_weights[idx]
                        else:
                            right_counts[y[idx]] += sample_weights[idx]
                    left_class = left_counts.most_common(1)[0][0] if left_counts else self.labels[0]
                    right_class = right_counts.most_common(1)[0][0] if right_counts else self.labels[0]
                    err = 0.0
                    for idx, row in enumerate(x):
                        pred = left_class if row[feature_idx] <= threshold else right_class
                        if pred != y[idx]:
                            err += sample_weights[idx]
                    if err < best_err:
                        best_err = err
                        best = (feature_idx, threshold, left_class, right_class)
            if best is None:
                break
            err = clamp(best_err, 1e-9, 1.0 - 1e-9)
            if err >= 1.0 - (1.0 / max(n_classes, 2)):
                break
            alpha = math.log((1.0 - err) / err) + math.log(max(n_classes - 1, 1))
            feature_idx, threshold, left_class, right_class = best
            stump = Stump(feature_idx, threshold, left_class, right_class, alpha)
            self.stumps.append(stump)
            total = 0.0
            for idx, row in enumerate(x):
                pred = left_class if row[feature_idx] <= threshold else right_class
                if pred != y[idx]:
                    sample_weights[idx] *= math.exp(alpha)
                total += sample_weights[idx]
            if total <= 0.0:
                break
            sample_weights = [weight / total for weight in sample_weights]

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        if not self.stumps:
            uniform = [1.0 / len(self.labels)] * len(self.labels)
            return [list(uniform) for _ in x]
        label_to_idx = {label: idx for idx, label in enumerate(self.labels)}
        output = []
        for row in x:
            scores = [0.0] * len(self.labels)
            for stump in self.stumps:
                pred = stump.left_class if row[stump.feature_idx] <= stump.threshold else stump.right_class
                scores[label_to_idx[pred]] += stump.alpha
            output.append(softmax(scores))
        return output


def probs_to_prediction(prob_rows: list[list[float]], labels: list[str]) -> tuple[list[str], list[float], list[float]]:
    preds: list[str] = []
    continue_probs: list[float] = []
    confidences: list[float] = []
    continue_idx = labels.index(PROMISING_LABEL)
    for probs in prob_rows:
        best_idx = max(range(len(probs)), key=lambda idx: probs[idx])
        preds.append(labels[best_idx])
        continue_probs.append(float(probs[continue_idx]))
        confidences.append(float(max(probs)))
    return preds, continue_probs, confidences


def macro_f1(y_true: list[str], y_pred: list[str], labels: list[str]) -> float:
    f1s = []
    for label in labels:
        tp = sum(1 for gold, pred in zip(y_true, y_pred) if gold == label and pred == label)
        fp = sum(1 for gold, pred in zip(y_true, y_pred) if gold != label and pred == label)
        fn = sum(1 for gold, pred in zip(y_true, y_pred) if gold == label and pred != label)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 0.0 if (precision + recall) <= 0 else 2.0 * precision * recall / (precision + recall)
        f1s.append(f1)
    return sum(f1s) / len(f1s) if f1s else 0.0


def per_label_f1(y_true: list[str], y_pred: list[str], labels: list[str]) -> dict[str, float]:
    out = {}
    for label in labels:
        tp = sum(1 for gold, pred in zip(y_true, y_pred) if gold == label and pred == label)
        fp = sum(1 for gold, pred in zip(y_true, y_pred) if gold != label and pred == label)
        fn = sum(1 for gold, pred in zip(y_true, y_pred) if gold == label and pred != label)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        out[label] = 0.0 if (precision + recall) <= 0 else 2.0 * precision * recall / (precision + recall)
    return out


def project_group_metrics(rows: list[dict[str, Any]], label_key: str, pred_key: str, project_key: str) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get(project_key, ""))].append(row)
    metrics = []
    for project in sorted(grouped):
        project_rows = grouped[project]
        y_true = [str(row[label_key]) for row in project_rows]
        y_pred = [str(row[pred_key]) for row in project_rows]
        accuracy = sum(1 for gold, pred in zip(y_true, y_pred) if gold == pred) / len(y_true)
        macro = macro_f1(y_true, y_pred, LABELS)
        promising_recall_den = sum(1 for value in y_true if value == PROMISING_LABEL)
        promising_recall_num = sum(1 for gold, pred in zip(y_true, y_pred) if gold == PROMISING_LABEL and pred == PROMISING_LABEL)
        stop_pred_den = sum(1 for value in y_pred if value == "stop")
        stop_pred_num = sum(1 for gold, pred in zip(y_true, y_pred) if gold == "stop" and pred == "stop")
        row = {
            "project": project,
            "accuracy": accuracy,
            "macro_f1": macro,
            "continue_recall": promising_recall_num / promising_recall_den if promising_recall_den else 0.0,
            "stop_precision": stop_pred_num / stop_pred_den if stop_pred_den else 0.0,
        }
        row.update({f"f1_{label}": value for label, value in per_label_f1(y_true, y_pred, LABELS).items()})
        metrics.append(row)
    return metrics


def overall_metrics(rows: list[dict[str, Any]], label_key: str, pred_key: str, prob_key: str, project_key: str) -> dict[str, Any]:
    y_true = [str(row[label_key]) for row in rows]
    y_pred = [str(row[pred_key]) for row in rows]
    continue_truth = [1 if value == PROMISING_LABEL else 0 for value in y_true]
    continue_prob = [float(row.get(prob_key, 0.0) or 0.0) for row in rows]
    project_rows = project_group_metrics(rows, label_key, pred_key, project_key)
    macro_values = [float(row["macro_f1"]) for row in project_rows]
    accuracy_values = [float(row["accuracy"]) for row in project_rows]
    continue_recall_values = [float(row["continue_recall"]) for row in project_rows]
    stop_precision_values = [float(row["stop_precision"]) for row in project_rows]
    return {
        "n_rows": len(rows),
        "n_projects": len({str(row.get(project_key, "")) for row in rows}),
        "row_accuracy": sum(1 for gold, pred in zip(y_true, y_pred) if gold == pred) / len(y_true) if y_true else 0.0,
        "row_macro_f1": macro_f1(y_true, y_pred, LABELS),
        "project_avg_accuracy": mean(accuracy_values),
        "project_avg_macro_f1": mean(macro_values),
        "project_avg_continue_recall": mean(continue_recall_values),
        "project_avg_stop_precision": mean(stop_precision_values),
        "project_metrics": project_rows,
        "calibration": {
            "brier_promising": brier_score_binary(continue_truth, continue_prob),
            "log_loss_promising": log_loss_binary(continue_truth, continue_prob),
            "ece_promising": ece_binary(continue_truth, continue_prob, bins=10),
            "mean_predicted_promising": mean(continue_prob),
            "observed_promising_rate": mean([float(value) for value in continue_truth]),
        },
    }


def utility_sweep(rows: list[dict[str, Any]], label_key: str, continue_prob_key: str) -> list[dict[str, Any]]:
    thresholds = sorted({round(float(row.get(continue_prob_key, 0.0) or 0.0), 6) for row in rows})
    thresholds = sorted(set([0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0] + thresholds))
    schemes = [
        {"name": "miss3_save1", "miss_cost": 3.0, "save_reward": 1.0},
        {"name": "miss2_save1", "miss_cost": 2.0, "save_reward": 1.0},
        {"name": "miss1_save1", "miss_cost": 1.0, "save_reward": 1.0},
    ]
    sweep_rows = []
    for threshold in thresholds:
        n_promising = 0
        missed_promising = 0
        stopped = 0
        saved_effort_total = 0.0
        for row in rows:
            prob = float(row.get(continue_prob_key, 0.0) or 0.0)
            is_promising = str(row.get(label_key, "")) == PROMISING_LABEL
            future_effort = try_float(row.get("remaining_states_after"))
            if future_effort is None:
                review_count = try_float(row.get("review_count"))
                prefix_index = try_float(row.get("prefix_review_index"))
                if review_count is not None and prefix_index is not None:
                    future_effort = max(review_count - prefix_index, 0.0)
                else:
                    future_effort = 1.0
            stop_now = prob < threshold
            if is_promising:
                n_promising += 1
                if stop_now:
                    missed_promising += 1
            if stop_now:
                stopped += 1
                saved_effort_total += max(float(future_effort), 0.0)
        recall_promising = 1.0 - (missed_promising / n_promising) if n_promising else 0.0
        stop_rate = stopped / len(rows) if rows else 0.0
        avg_saved_effort = saved_effort_total / len(rows) if rows else 0.0
        sweep_row = {
            "threshold": threshold,
            "n_rows": len(rows),
            "promising_recall": recall_promising,
            "missed_promising": missed_promising,
            "missed_promising_rate": missed_promising / n_promising if n_promising else 0.0,
            "stop_rate": stop_rate,
            "avg_saved_effort": avg_saved_effort,
            "total_saved_effort": saved_effort_total,
        }
        for scheme in schemes:
            utility = scheme["save_reward"] * saved_effort_total - scheme["miss_cost"] * missed_promising
            sweep_row[f"utility_{scheme['name']}"] = utility
        sweep_rows.append(sweep_row)
    return sweep_rows


def majority_label(rows: list[dict[str, Any]], label_key: str) -> str:
    counter = Counter(str(row.get(label_key, "")) for row in rows if str(row.get(label_key, "")) in LABELS)
    if not counter:
        return "stop"
    return counter.most_common(1)[0][0]


def heuristic_score_threshold(row: dict[str, Any]) -> tuple[str, list[float]]:
    overall = try_float(row.get("overall")) or 0.0
    if overall >= 6.0:
        probs = [0.80, 0.15, 0.05]
    elif overall >= 5.0:
        proximity = clamp((overall - 5.0) / 1.0, 0.0, 1.0)
        probs = [0.15 + 0.20 * proximity, 0.65 - 0.10 * proximity, 0.20 - 0.10 * proximity]
    else:
        probs = [0.05, 0.20, 0.75]
    pred = LABELS[max(range(len(probs)), key=lambda idx: probs[idx])]
    return pred, probs


def heuristic_sequential(row: dict[str, Any]) -> tuple[str, list[float]]:
    overall = try_float(row.get("overall")) or 0.0
    delta_to_best = max(try_float(row.get("delta_to_best")) or 0.0, 0.0)
    score_delta_prev = try_float(row.get("seq_score_delta_prev")) or 0.0
    no_improve = try_float(row.get("seq_no_improve_streak")) or 0.0
    variance = try_float(row.get("seq_prior_variance_overall")) or 0.0
    blocker_pressure = (try_float(row.get("seq_blocker_persistence")) or 0.0)
    failed_repairs = try_float(row.get("seq_failed_repairs_proxy"))
    if failed_repairs is None:
        failed_repairs = float(max((try_int(row.get("state_index")) or try_int(row.get("prefix_review_index")) or 1) - 1, 0))
    continue_score = overall - 0.7 * delta_to_best + 0.5 * max(score_delta_prev, 0.0) - 0.08 * blocker_pressure - 0.25 * failed_repairs
    repair_score = 5.2 - 0.2 * abs(overall - 5.5) - 0.15 * blocker_pressure - 0.2 * no_improve + 0.1 * variance
    stop_score = 4.2 + 0.55 * delta_to_best + 0.22 * blocker_pressure + 0.35 * failed_repairs + 0.25 * no_improve - 0.4 * max(score_delta_prev, 0.0)
    logits = [continue_score, repair_score, stop_score]
    probs = softmax(logits)
    pred = LABELS[max(range(len(probs)), key=lambda idx: probs[idx])]
    return pred, probs


def heuristic_majority(train_rows: list[dict[str, Any]], label_key: str, n_rows: int) -> tuple[list[str], list[list[float]]]:
    label = majority_label(train_rows, label_key)
    probs = []
    preds = []
    for _ in range(n_rows):
        if label == "continue":
            row_probs = [0.7, 0.2, 0.1]
        elif label == "minimal_repair":
            row_probs = [0.15, 0.7, 0.15]
        else:
            row_probs = [0.1, 0.2, 0.7]
        preds.append(label)
        probs.append(row_probs)
    return preds, probs


def internal_group_folds(train_rows: list[dict[str, Any]], project_key: str) -> list[tuple[list[dict[str, Any]], list[dict[str, Any]]]]:
    projects = sorted({str(row.get(project_key, "")) for row in train_rows})
    if len(projects) <= 1:
        return [(train_rows, train_rows)]
    folds = []
    for holdout in projects:
        fold_train = [row for row in train_rows if str(row.get(project_key, "")) != holdout]
        fold_valid = [row for row in train_rows if str(row.get(project_key, "")) == holdout]
        if fold_train and fold_valid:
            folds.append((fold_train, fold_valid))
    return folds or [(train_rows, train_rows)]


def fit_predict_logreg(train_rows: list[dict[str, Any]], test_rows: list[dict[str, Any]], label_key: str, feature_names: list[str], params: dict[str, Any]) -> tuple[list[str], list[list[float]], dict[str, Any]]:
    x_train, stats = standardize_features(train_rows, feature_names)
    x_test, _ = standardize_features(test_rows, feature_names, stats=stats)
    y_train = [str(row[label_key]) for row in train_rows]
    model = SoftmaxRegression(
        labels=LABELS,
        learning_rate=float(params.get("learning_rate", 0.05)),
        epochs=int(params.get("epochs", 300)),
        l2=float(params.get("l2", 0.1)),
    )
    model.fit(x_train, y_train)
    probs = model.predict_proba(x_test)
    preds, _, _ = probs_to_prediction(probs, LABELS)
    return preds, probs, {"feature_count": len(feature_names), "params": dict(params)}


def fit_predict_boost(train_rows: list[dict[str, Any]], test_rows: list[dict[str, Any]], label_key: str, feature_names: list[str], params: dict[str, Any]) -> tuple[list[str], list[list[float]], dict[str, Any]]:
    x_train, medians = raw_features(train_rows, feature_names)
    x_test, _ = raw_features(test_rows, feature_names, medians=medians)
    y_train = [str(row[label_key]) for row in train_rows]
    model = SammeStumps(labels=LABELS, n_estimators=int(params.get("n_estimators", 15)))
    model.fit(x_train, y_train)
    probs = model.predict_proba(x_test)
    preds, _, _ = probs_to_prediction(probs, LABELS)
    return preds, probs, {"feature_count": len(feature_names), "params": dict(params), "stump_count": len(model.stumps)}


def select_best_params(
    train_rows: list[dict[str, Any]],
    label_key: str,
    project_key: str,
    model_name: str,
    feature_names: list[str],
    param_grid: list[dict[str, Any]],
) -> dict[str, Any]:
    folds = internal_group_folds(train_rows, project_key)
    best_params = dict(param_grid[0]) if param_grid else {}
    best_score = -1e18
    for params in param_grid:
        fold_scores: list[float] = []
        for fold_train, fold_valid in folds:
            if model_name == "logreg":
                preds, probs, _ = fit_predict_logreg(fold_train, fold_valid, label_key, feature_names, params)
            elif model_name == "boosted_stumps":
                preds, probs, _ = fit_predict_boost(fold_train, fold_valid, label_key, feature_names, params)
            else:
                raise ValueError(f"Unknown model_name for tuning: {model_name}")
            _ = probs
            y_true = [str(row[label_key]) for row in fold_valid]
            fold_scores.append(macro_f1(y_true, preds, LABELS))
        score = mean(fold_scores) if fold_scores else -1e18
        if score is not None and score > best_score:
            best_score = score
            best_params = dict(params)
    return best_params


def evaluate_view(config: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    rows = config["rows"]
    label_key = config["label_key"]
    project_key = config["project_key"]
    row_id_key = config["row_id_key"]
    spec = feature_specs(rows)
    feature_sets = {
        "score_only": spec["score_only"],
        "failure_aware": spec["failure_aware"] or spec["trajectory_aware"] or spec["score_only"],
    }
    if not feature_sets["score_only"]:
        raise RuntimeError(f"No usable score feature for view {config['view_name']}")
    if not feature_sets["failure_aware"]:
        feature_sets["failure_aware"] = feature_sets["score_only"]

    projects = sorted({str(row.get(project_key, "")) for row in rows})
    all_predictions: list[dict[str, Any]] = []
    tuning_rows: list[dict[str, Any]] = []
    by_model_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)

    safe_print(f"[view] {config['view_name']} subset={config['subset_name']} rows={len(rows)} projects={len(projects)}")
    for fold_project in projects:
        safe_print(f"  [fold] holdout={fold_project}")
        train_rows = [row for row in rows if str(row.get(project_key, "")) != fold_project]
        test_rows = [row for row in rows if str(row.get(project_key, "")) == fold_project]
        if not train_rows or not test_rows:
            continue

        score_preds = []
        score_probs = []
        seq_preds = []
        seq_probs = []
        for row in test_rows:
            pred, probs = heuristic_score_threshold(row)
            score_preds.append(pred)
            score_probs.append(probs)
            pred, probs = heuristic_sequential(row)
            seq_preds.append(pred)
            seq_probs.append(probs)
        majority_preds, majority_probs = heuristic_majority(train_rows, label_key, len(test_rows))

        logreg_params = select_best_params(
            train_rows=train_rows,
            label_key=label_key,
            project_key=project_key,
            model_name="logreg",
            feature_names=feature_sets["failure_aware"],
            param_grid=[
                {"learning_rate": 0.03, "epochs": 250, "l2": 0.05},
                {"learning_rate": 0.05, "epochs": 400, "l2": 0.10},
                {"learning_rate": 0.08, "epochs": 500, "l2": 0.20},
            ],
        )
        boost_params = select_best_params(
            train_rows=train_rows,
            label_key=label_key,
            project_key=project_key,
            model_name="boosted_stumps",
            feature_names=feature_sets["failure_aware"],
            param_grid=[
                {"n_estimators": 8},
                {"n_estimators": 16},
                {"n_estimators": 24},
            ],
        )
        tuning_rows.append(
            {
                "view_name": config["view_name"],
                "subset_name": config["subset_name"],
                "fold_project": fold_project,
                "model": "logreg_failure_aware",
                "feature_count": len(feature_sets["failure_aware"]),
                "feature_names": "|".join(feature_sets["failure_aware"]),
                "selected_params": json.dumps(logreg_params, ensure_ascii=False, sort_keys=True),
            }
        )
        tuning_rows.append(
            {
                "view_name": config["view_name"],
                "subset_name": config["subset_name"],
                "fold_project": fold_project,
                "model": "boosted_stumps_failure_aware",
                "feature_count": len(feature_sets["failure_aware"]),
                "feature_names": "|".join(feature_sets["failure_aware"]),
                "selected_params": json.dumps(boost_params, ensure_ascii=False, sort_keys=True),
            }
        )

        log_preds, log_probs, _ = fit_predict_logreg(train_rows, test_rows, label_key, feature_sets["failure_aware"], logreg_params)
        boost_preds, boost_probs, _ = fit_predict_boost(train_rows, test_rows, label_key, feature_sets["failure_aware"], boost_params)

        packed = [
            ("score_threshold", score_preds, score_probs),
            ("sequential_heuristic", seq_preds, seq_probs),
            ("majority_train", majority_preds, majority_probs),
            ("logreg_failure_aware", log_preds, log_probs),
            ("boosted_stumps_failure_aware", boost_preds, boost_probs),
        ]

        for model_name, preds, probs in packed:
            for row, pred, prob in zip(test_rows, preds, probs):
                pred_row = {
                    "view_name": config["view_name"],
                    "subset_name": config["subset_name"],
                    "fold_project": fold_project,
                    "model": model_name,
                    "dataset_path": config["dataset_path"],
                    "project": row.get(project_key),
                    "row_id": row.get(row_id_key),
                    "gold_label": row.get(label_key),
                    "pred_label": pred,
                    "continue_prob": prob[LABELS.index("continue")],
                    "minimal_repair_prob": prob[LABELS.index("minimal_repair")],
                    "stop_prob": prob[LABELS.index("stop")],
                    "max_prob": max(prob),
                    "overall": row.get("overall"),
                    "prefix_review_index": row.get("prefix_review_index"),
                    "state_index": row.get("state_index"),
                    "remaining_states_after": row.get("remaining_states_after"),
                    "review_count": row.get("review_count"),
                }
                all_predictions.append(pred_row)
                by_model_rows[model_name].append(pred_row)

    metrics_rows: list[dict[str, Any]] = []
    project_metrics_rows: list[dict[str, Any]] = []
    utility_rows: list[dict[str, Any]] = []
    calibration_rows: list[dict[str, Any]] = []
    summary_by_model: dict[str, Any] = {}
    for model_name in sorted(by_model_rows):
        model_rows = by_model_rows[model_name]
        metrics = overall_metrics(model_rows, "gold_label", "pred_label", "continue_prob", "project")
        summary_by_model[model_name] = metrics
        metric_row = {
            "view_name": config["view_name"],
            "subset_name": config["subset_name"],
            "model": model_name,
            "n_rows": metrics["n_rows"],
            "n_projects": metrics["n_projects"],
            "row_accuracy": metrics["row_accuracy"],
            "row_macro_f1": metrics["row_macro_f1"],
            "project_avg_accuracy": metrics["project_avg_accuracy"],
            "project_avg_macro_f1": metrics["project_avg_macro_f1"],
            "project_avg_continue_recall": metrics["project_avg_continue_recall"],
            "project_avg_stop_precision": metrics["project_avg_stop_precision"],
            "feature_count": len(feature_sets["failure_aware"]) if "failure_aware" in model_name else None,
        }
        metrics_rows.append(metric_row)
        calibration_rows.append(
            {
                "view_name": config["view_name"],
                "subset_name": config["subset_name"],
                "model": model_name,
                **metrics["calibration"],
            }
        )
        for row in metrics["project_metrics"]:
            project_metrics_rows.append({"view_name": config["view_name"], "subset_name": config["subset_name"], "model": model_name, **row})
        for row in utility_sweep(model_rows, "gold_label", "continue_prob"):
            utility_rows.append({"view_name": config["view_name"], "subset_name": config["subset_name"], "model": model_name, **row})

    safe_view = f"{config['view_name']}__{config['subset_name']}"
    pred_dir = output_dir / "predictions" / safe_view
    pred_dir.mkdir(parents=True, exist_ok=True)
    for model_name in sorted(by_model_rows):
        write_csv(pred_dir / f"{model_name}.csv", by_model_rows[model_name])
    return {
        "view_name": config["view_name"],
        "subset_name": config["subset_name"],
        "dataset_path": config["dataset_path"],
        "label_key": label_key,
        "project_key": project_key,
        "feature_sets": feature_sets,
        "metric_columns_discovered": discover_metric_columns(rows, ["risk_at_cov_", "coverage_", "threshold_", "delta_"]),
        "all_predictions": all_predictions,
        "metrics_rows": metrics_rows,
        "project_metrics_rows": project_metrics_rows,
        "utility_rows": utility_rows,
        "calibration_rows": calibration_rows,
        "tuning_rows": tuning_rows,
        "summary_by_model": summary_by_model,
    }


def extract_top_threshold_row(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not rows:
        return None
    best = None
    best_value = -1e18
    for row in rows:
        utility = try_float(row.get("utility_miss3_save1"))
        if utility is None:
            continue
        if utility > best_value:
            best_value = utility
            best = row
    return best


def comparison_artifact(metrics_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in metrics_rows:
        key = (str(row.get("view_name")), str(row.get("subset_name")))
        grouped[key].append(row)
    out = []
    for (view_name, subset_name), rows in sorted(grouped.items()):
        ordered = sorted(rows, key=lambda item: float(item.get("project_avg_macro_f1") or -1e18), reverse=True)
        best = ordered[0] if ordered else None
        baseline = next((row for row in ordered if row.get("model") == "score_threshold"), None)
        seq = next((row for row in ordered if row.get("model") == "sequential_heuristic"), None)
        learned = next((row for row in ordered if str(row.get("model", "")).startswith(("logreg_", "boosted_"))), None)
        out.append(
            {
                "view_name": view_name,
                "subset_name": subset_name,
                "best_model": None if best is None else best.get("model"),
                "best_project_avg_macro_f1": None if best is None else best.get("project_avg_macro_f1"),
                "score_threshold_project_avg_macro_f1": None if baseline is None else baseline.get("project_avg_macro_f1"),
                "sequential_project_avg_macro_f1": None if seq is None else seq.get("project_avg_macro_f1"),
                "best_learned_model": None if learned is None else learned.get("model"),
                "best_learned_project_avg_macro_f1": None if learned is None else learned.get("project_avg_macro_f1"),
                "ranking": " > ".join(str(row.get("model")) for row in ordered[:5]),
            }
        )
    return out


def maybe_research_seeds(comparison_rows: list[dict[str, Any]], utility_rows: list[dict[str, Any]], output_dir: Path) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    trace_main = [row for row in comparison_rows if row.get("view_name") == "trace_main" and row.get("subset_name") == "all"]
    if trace_main:
        row = trace_main[0]
        best_model = row.get("best_model")
        learned_model = row.get("best_learned_model")
        best_score = try_float(row.get("best_project_avg_macro_f1")) or 0.0
        baseline_score = try_float(row.get("sequential_project_avg_macro_f1")) or 0.0
        if best_model == "sequential_heuristic" and best_score >= baseline_score and learned_model is not None:
            learned_score = try_float(row.get("best_learned_project_avg_macro_f1")) or 0.0
            if best_score - learned_score >= 0.05:
                seeds.append(
                    {
                        "title": "Simple trajectory-aware baseline beats tuned learned models on LOPO project transfer",
                        "summary": "On the main trace-level leave-one-project-out evaluation, the interpretable sequential heuristic outperformed the best minimally tuned learned model by at least 0.05 project-averaged macro-F1.",
                        "seed_type": "negative_result",
                        "trigger": {
                            "view_name": row.get("view_name"),
                            "subset_name": row.get("subset_name"),
                            "best_model": best_model,
                            "best_project_avg_macro_f1": best_score,
                            "best_learned_model": learned_model,
                            "best_learned_project_avg_macro_f1": learned_score,
                        },
                        "follow_up_questions": [
                            "Which project traits make simple trajectory signals more transferable than learned feature mixtures?",
                            "Does stronger regularization or explicit monotonicity constraints close the gap for learned models?",
                            "Is the advantage concentrated in stagnation-heavy projects or boundary-score projects?",
                        ],
                        "tags": ["baseline", "sequential", "project-transfer", "negative-result"],
                        "confidence": 0.69,
                        "evidence_paths": [
                            str(output_dir / "comparison_artifact.csv"),
                            str(output_dir / "aggregate_metrics.csv"),
                        ],
                    }
                )
    utility_group = defaultdict(list)
    for row in utility_rows:
        if row.get("view_name") == "trace_main" and row.get("subset_name") == "all":
            utility_group[str(row.get("model"))].append(row)
    for model_name, rows in utility_group.items():
        best = extract_top_threshold_row(rows)
        if not best:
            continue
        recall = try_float(best.get("promising_recall")) or 0.0
        avg_saved_effort = try_float(best.get("avg_saved_effort")) or 0.0
        if recall >= 0.9 and avg_saved_effort >= 0.75:
            seeds.append(
                {
                    "title": "High-recall early stopping may save substantial repair effort",
                    "summary": "A utility-sweep threshold on the promising score retained at least 90% recall for promising projects while still saving notable downstream repair effort.",
                    "seed_type": "surprising_tradeoff",
                    "trigger": {
                        "model": model_name,
                        "threshold": best.get("threshold"),
                        "promising_recall": recall,
                        "avg_saved_effort": avg_saved_effort,
                        "utility_miss3_save1": best.get("utility_miss3_save1"),
                    },
                    "follow_up_questions": [
                        "Would this tradeoff persist under external labels rather than archive-derived labels?",
                        "Can a reviewer-facing abstain option improve the same frontier further?",
                        "How sensitive is the frontier to project size or review-count heterogeneity?",
                    ],
                    "tags": ["utility", "triage", "effort", "recall"],
                    "confidence": 0.58,
                    "evidence_paths": [str(output_dir / "utility_sweep.csv")],
                }
            )
            break
    return seeds


def main() -> None:
    random.seed(RANDOM_SEED)
    script_path = Path(__file__).resolve()
    output_dir = script_path.parent
    project_root = find_project_root(script_path)
    env = inspect_environment()
    results: dict[str, Any] = {
        "status": "started",
        "generated_at": utc_now_iso(),
        "script_path": str(script_path),
        "project_root": str(project_root),
        "environment": env,
    }
    try:
        safe_print("[start] loading datasets")
        views = load_view_configs(output_dir)
        if not views:
            raise RuntimeError("No evaluation views could be loaded from task_01 artifacts")

        aggregate_metrics_rows: list[dict[str, Any]] = []
        project_metrics_rows: list[dict[str, Any]] = []
        utility_rows: list[dict[str, Any]] = []
        calibration_rows: list[dict[str, Any]] = []
        tuning_rows: list[dict[str, Any]] = []
        combined_predictions: list[dict[str, Any]] = []
        per_view_summary: list[dict[str, Any]] = []

        for config in views:
            if not config["rows"]:
                continue
            view_result = evaluate_view(config, output_dir)
            aggregate_metrics_rows.extend(view_result["metrics_rows"])
            project_metrics_rows.extend(view_result["project_metrics_rows"])
            utility_rows.extend(view_result["utility_rows"])
            calibration_rows.extend(view_result["calibration_rows"])
            tuning_rows.extend(view_result["tuning_rows"])
            combined_predictions.extend(view_result["all_predictions"])
            per_view_summary.append(
                {
                    "view_name": view_result["view_name"],
                    "subset_name": view_result["subset_name"],
                    "dataset_path": view_result["dataset_path"],
                    "label_key": view_result["label_key"],
                    "feature_sets": view_result["feature_sets"],
                    "metric_columns_discovered": view_result["metric_columns_discovered"],
                }
            )

        comparison_rows = comparison_artifact(aggregate_metrics_rows)
        research_seeds = maybe_research_seeds(comparison_rows, utility_rows, output_dir)

        write_csv(output_dir / "aggregate_metrics.csv", aggregate_metrics_rows)
        write_csv(output_dir / "per_project_metrics.csv", project_metrics_rows)
        write_csv(output_dir / "calibration_summary.csv", calibration_rows)
        write_csv(output_dir / "utility_sweep.csv", utility_rows)
        write_csv(output_dir / "fold_tuning_choices.csv", tuning_rows)
        write_csv(output_dir / "all_predictions.csv", combined_predictions)
        write_csv(output_dir / "comparison_artifact.csv", comparison_rows)

        if research_seeds:
            if len(research_seeds) == 1:
                json_dump(output_dir / "research_seed.json", research_seeds[0])
            else:
                json_dump(output_dir / "research_seeds.json", research_seeds)

        best_main = None
        for row in aggregate_metrics_rows:
            if row.get("view_name") == "trace_main" and row.get("subset_name") == "all":
                if best_main is None or float(row.get("project_avg_macro_f1") or -1e18) > float(best_main.get("project_avg_macro_f1") or -1e18):
                    best_main = row

        results.update(
            {
                "status": "ok",
                "views_evaluated": per_view_summary,
                "n_views": len(per_view_summary),
                "n_prediction_rows": len(combined_predictions),
                "n_metric_rows": len(aggregate_metrics_rows),
                "best_main_view_model": None if best_main is None else best_main.get("model"),
                "best_main_view_project_avg_macro_f1": None if best_main is None else best_main.get("project_avg_macro_f1"),
                "artifacts": {
                    "results_json": "results.json",
                    "aggregate_metrics_csv": "aggregate_metrics.csv",
                    "per_project_metrics_csv": "per_project_metrics.csv",
                    "calibration_summary_csv": "calibration_summary.csv",
                    "utility_sweep_csv": "utility_sweep.csv",
                    "fold_tuning_choices_csv": "fold_tuning_choices.csv",
                    "all_predictions_csv": "all_predictions.csv",
                    "comparison_artifact_csv": "comparison_artifact.csv",
                    "predictions_dir": "predictions",
                },
                "comparison_artifact": comparison_rows,
                "research_seeds": research_seeds,
            }
        )
        json_dump(output_dir / "results.json", results)
        safe_print(json.dumps(results, ensure_ascii=False, indent=2))
    except Exception as exc:
        results.update(
            {
                "status": "error",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "transformers_training_arguments_signature": None,
            }
        )
        try:
            if importlib.util.find_spec("transformers") is not None:
                import transformers  # type: ignore

                signature = None
                if hasattr(transformers, "TrainingArguments") and hasattr(transformers.TrainingArguments, "__init__"):
                    signature = str(inspect.signature(transformers.TrainingArguments.__init__))
                results["transformers_training_arguments_signature"] = signature
        except Exception:
            results["transformers_training_arguments_signature"] = None
        json_dump(output_dir / "results.json", results)
        safe_print(json.dumps(results, ensure_ascii=False, indent=2))
        raise


if __name__ == "__main__":
    main()