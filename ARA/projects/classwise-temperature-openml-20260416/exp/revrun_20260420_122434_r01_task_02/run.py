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
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK01_RERUN_ROOT = EXP_ROOT / "revrun_20260420_122434_r01_task_01"
TASK01_ROOT = EXP_ROOT / "task_01"
TASK02_ROOT = EXP_ROOT / "task_02"
TASK03_ROOT = EXP_ROOT / "task_03"
RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"

BASE_METHODS = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
]
STRONGER_BASELINE = "vector_scaling"
ALL_METHODS = BASE_METHODS + [STRONGER_BASELINE]
MODEL_GRID = ["hist_gradient_boosting", "logistic_regression", "mlp", "ft_transformer"]
ROBUSTNESS_REPEATS = 6
BOOTSTRAP_REPEATS = 300
VECTOR_SCALING_STEPS = 80
VECTOR_SCALING_LR = 0.06
VECTOR_SCALING_L2 = 1e-4
EPS = 1e-12


_PRINT_ENABLED = True


def safe_print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def json_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, tuple):
        return list(obj)
    return obj


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def write_csv(path, rows, fieldnames=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if fieldnames is None:
        seen = []
        seen_set = set()
        for row in rows:
            for key in row.keys():
                if key not in seen_set:
                    seen.append(key)
                    seen_set.add(key)
        fieldnames = seen
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv_rows(path):
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def parse_float(value, default=None):
    if value is None or value == "":
        return default
    try:
        return float(value)
    except Exception:
        return default


def parse_int(value, default=None):
    if value is None or value == "":
        return default
    try:
        return int(value)
    except Exception:
        return default


def mean(values):
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return None
    return sum(vals) / len(vals)


def stdev(values):
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if len(vals) < 2:
        return 0.0
    return statistics.stdev(vals)


def quantile(sorted_values, q):
    if not sorted_values:
        return None
    if q <= 0:
        return sorted_values[0]
    if q >= 1:
        return sorted_values[-1]
    pos = (len(sorted_values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def t_critical_975(df):
    table = {
        1: 12.706,
        2: 4.303,
        3: 3.182,
        4: 2.776,
        5: 2.571,
        6: 2.447,
        7: 2.365,
        8: 2.306,
        9: 2.262,
        10: 2.228,
        11: 2.201,
        12: 2.179,
        13: 2.160,
        14: 2.145,
        15: 2.131,
        16: 2.120,
        17: 2.110,
        18: 2.101,
        19: 2.093,
        20: 2.086,
        21: 2.080,
        22: 2.074,
        23: 2.069,
        24: 2.064,
        25: 2.060,
        26: 2.056,
        27: 2.052,
        28: 2.048,
        29: 2.045,
        30: 2.042,
    }
    if df <= 0:
        return None
    if df in table:
        return table[df]
    return 1.96


def normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def softmax(scores):
    max_score = max(scores)
    exps = [math.exp(max(min(s - max_score, 60.0), -60.0)) for s in scores]
    denom = sum(exps)
    if denom <= 0:
        return [1.0 / len(scores)] * len(scores)
    return [v / denom for v in exps]


def normalize_probs(probs):
    clipped = [max(float(v), EPS) for v in probs]
    denom = sum(clipped)
    if denom <= 0:
        return [1.0 / len(clipped)] * len(clipped)
    return [v / denom for v in clipped]


def load_prediction_table(path):
    rows = read_csv_rows(path)
    if not rows:
        raise ValueError("empty prediction table")
    columns = list(rows[0].keys())
    prob_cols = sorted(
        [col for col in columns if str(col).startswith("prob_")],
        key=lambda name: int(str(name).split("_", 1)[1]) if str(name).split("_", 1)[1].isdigit() else str(name),
    )
    if not prob_cols:
        raise ValueError(f"no prob_* columns in {path}")
    y_key = None
    for candidate in ["y_true", "label", "labels", "target", "y"]:
        if candidate in columns:
            y_key = candidate
            break
    if y_key is None:
        raise ValueError(f"no label column in {path}")
    labels = []
    probabilities = []
    for row in rows:
        label = parse_int(row.get(y_key))
        if label is None:
            raise ValueError(f"non-integer label in {path}")
        labels.append(label)
        probs = [parse_float(row.get(col), 0.0) for col in prob_cols]
        probabilities.append(normalize_probs(probs))
    predictions = [max(range(len(probs)), key=lambda idx: probs[idx]) for probs in probabilities]
    confidences = [max(probs) for probs in probabilities]
    return {
        "path": str(path),
        "columns": columns,
        "probability_columns": prob_cols,
        "n_classes": len(prob_cols),
        "labels": labels,
        "probabilities": probabilities,
        "predictions": predictions,
        "confidences": confidences,
        "n_rows": len(rows),
    }


def negative_log_likelihood(probabilities, labels):
    total = 0.0
    for probs, label in zip(probabilities, labels):
        total += -math.log(max(min(probs[label], 1.0), EPS))
    return total / max(len(labels), 1)


def ece_score(probabilities, labels, n_bins=15):
    bins = [i / n_bins for i in range(n_bins + 1)]
    total = len(labels)
    value = 0.0
    for idx in range(n_bins):
        lo = bins[idx]
        hi = bins[idx + 1]
        bucket = []
        for probs, label in zip(probabilities, labels):
            conf = max(probs)
            pred = max(range(len(probs)), key=lambda j: probs[j])
            if idx == n_bins - 1:
                in_bin = lo <= conf <= hi
            else:
                in_bin = lo <= conf < hi
            if in_bin:
                bucket.append((1.0 if pred == label else 0.0, conf))
        if not bucket:
            continue
        acc = sum(item[0] for item in bucket) / len(bucket)
        avg_conf = sum(item[1] for item in bucket) / len(bucket)
        value += (len(bucket) / total) * abs(acc - avg_conf)
    return value


def multiclass_brier(probabilities, labels, n_classes):
    total = 0.0
    for probs, label in zip(probabilities, labels):
        row = 0.0
        for idx in range(n_classes):
            target = 1.0 if idx == label else 0.0
            row += (probs[idx] - target) ** 2
        total += row
    return total / max(len(labels), 1)


def risk_coverage_curve(probabilities, labels):
    scored = []
    for probs, label in zip(probabilities, labels):
        pred = max(range(len(probs)), key=lambda idx: probs[idx])
        conf = probs[pred]
        correct = 1.0 if pred == label else 0.0
        scored.append((conf, correct))
    scored.sort(key=lambda item: item[0], reverse=True)
    n = len(scored)
    curve = []
    kept = 0
    correct_total = 0.0
    last_conf = None
    for conf, correct in scored:
        kept += 1
        correct_total += correct
        if last_conf is None or conf != last_conf:
            coverage = kept / n
            acc = correct_total / kept
            curve.append({"threshold": conf, "coverage": coverage, "risk": 1.0 - acc, "accuracy": acc})
            last_conf = conf
        else:
            coverage = kept / n
            acc = correct_total / kept
            curve[-1] = {"threshold": conf, "coverage": coverage, "risk": 1.0 - acc, "accuracy": acc}
    if curve and curve[0]["coverage"] != 0.0:
        curve.insert(0, {"threshold": 1.0, "coverage": 0.0, "risk": 0.0, "accuracy": None})
    return curve


def aurc_from_curve(curve):
    valid = [row for row in curve if row.get("risk") is not None]
    if len(valid) < 2:
        return None
    area = 0.0
    prev = valid[0]
    for row in valid[1:]:
        dx = row["coverage"] - prev["coverage"]
        area += dx * (row["risk"] + prev["risk"]) / 2.0
        prev = row
    return area


def summarize_metrics(probabilities, labels):
    n_classes = len(probabilities[0]) if probabilities else 0
    preds = [max(range(len(probs)), key=lambda idx: probs[idx]) for probs in probabilities]
    acc = sum(1 for pred, label in zip(preds, labels) if pred == label) / max(len(labels), 1)
    curve = risk_coverage_curve(probabilities, labels)
    summary = {
        "accuracy": acc,
        "nll": negative_log_likelihood(probabilities, labels),
        "ece_15": ece_score(probabilities, labels, 15),
        "brier": multiclass_brier(probabilities, labels, n_classes),
        "avg_confidence": sum(max(probs) for probs in probabilities) / max(len(probabilities), 1),
        "aurc": aurc_from_curve(curve),
    }
    return summary, curve


def fit_vector_scaling(calibration_probs, calibration_labels, steps=VECTOR_SCALING_STEPS, lr=VECTOR_SCALING_LR, l2=VECTOR_SCALING_L2, max_fit_rows=2000):
    if not calibration_probs:
        raise ValueError("empty calibration data")
    if len(calibration_probs) > max_fit_rows:
        rng = random.Random(0)
        keep = sorted(rng.sample(range(len(calibration_probs)), max_fit_rows))
        calibration_probs = [calibration_probs[idx] for idx in keep]
        calibration_labels = [calibration_labels[idx] for idx in keep]
    n_classes = len(calibration_probs[0])
    log_scores = []
    for probs in calibration_probs:
        log_scores.append([math.log(max(min(p, 1.0), EPS)) for p in normalize_probs(probs)])
    weights = [1.0] * n_classes
    biases = [0.0] * n_classes
    m_w = [0.0] * n_classes
    v_w = [0.0] * n_classes
    m_b = [0.0] * n_classes
    v_b = [0.0] * n_classes
    beta1 = 0.9
    beta2 = 0.999
    for step in range(1, steps + 1):
        grad_w = [0.0] * n_classes
        grad_b = [0.0] * n_classes
        for row, label in zip(log_scores, calibration_labels):
            scores = [weights[j] * row[j] + biases[j] for j in range(n_classes)]
            probs = softmax(scores)
            for j in range(n_classes):
                diff = probs[j] - (1.0 if j == label else 0.0)
                grad_w[j] += diff * row[j]
                grad_b[j] += diff
        inv_n = 1.0 / max(len(log_scores), 1)
        for j in range(n_classes):
            grad_w[j] = grad_w[j] * inv_n + l2 * (weights[j] - 1.0)
            grad_b[j] = grad_b[j] * inv_n + l2 * biases[j]
            m_w[j] = beta1 * m_w[j] + (1.0 - beta1) * grad_w[j]
            v_w[j] = beta2 * v_w[j] + (1.0 - beta2) * (grad_w[j] ** 2)
            m_b[j] = beta1 * m_b[j] + (1.0 - beta1) * grad_b[j]
            v_b[j] = beta2 * v_b[j] + (1.0 - beta2) * (grad_b[j] ** 2)
            m_w_hat = m_w[j] / (1.0 - beta1 ** step)
            v_w_hat = v_w[j] / (1.0 - beta2 ** step)
            m_b_hat = m_b[j] / (1.0 - beta1 ** step)
            v_b_hat = v_b[j] / (1.0 - beta2 ** step)
            weights[j] -= lr * m_w_hat / (math.sqrt(v_w_hat) + 1e-8)
            biases[j] -= lr * m_b_hat / (math.sqrt(v_b_hat) + 1e-8)
            weights[j] = min(max(weights[j], 0.05), 20.0)
            biases[j] = min(max(biases[j], -8.0), 8.0)
    return {"weights": weights, "biases": biases, "steps": steps, "lr": lr, "l2": l2}


def apply_vector_scaling(probabilities, params):
    transformed = []
    weights = params["weights"]
    biases = params["biases"]
    n_classes = len(weights)
    for probs in probabilities:
        row = [math.log(max(min(p, 1.0), EPS)) for p in normalize_probs(probs)]
        scores = [weights[j] * row[j] + biases[j] for j in range(n_classes)]
        transformed.append(softmax(scores))
    return transformed


def bootstrap_indices(n, rng):
    return [rng.randrange(n) for _ in range(n)]


def stratified_bootstrap_indices(labels, rng):
    by_class = defaultdict(list)
    for idx, label in enumerate(labels):
        by_class[label].append(idx)
    output = []
    for idxs in by_class.values():
        for _ in range(len(idxs)):
            output.append(idxs[rng.randrange(len(idxs))])
    rng.shuffle(output)
    return output


def subset_rows(items, indices):
    return [items[idx] for idx in indices]


def compute_metric_table_for_unit(unit_dir, unit_name):
    unit_metrics = []
    curves = []
    schema_notes = {}
    cached_tables = {}
    for method in BASE_METHODS:
        calibration_path = unit_dir / f"{method}__calibration.csv"
        test_path = unit_dir / f"{method}__test.csv"
        calibration = load_prediction_table(calibration_path)
        test = load_prediction_table(test_path)
        cached_tables[method] = {"calibration": calibration, "test": test}
        schema_notes[method] = {
            "calibration_columns": calibration["columns"],
            "test_columns": test["columns"],
            "probability_columns": test["probability_columns"],
        }
        calib_metrics, _ = summarize_metrics(calibration["probabilities"], calibration["labels"])
        test_metrics, curve = summarize_metrics(test["probabilities"], test["labels"])
        row = {
            "unit": unit_name,
            "method": method,
            "calibration_path": calibration["path"],
            "test_path": test["path"],
            "n_classes": test["n_classes"],
            "calib_accuracy": calib_metrics["accuracy"],
            "calib_nll": calib_metrics["nll"],
            "calib_ece_15": calib_metrics["ece_15"],
            "calib_brier": calib_metrics["brier"],
            "calib_avg_confidence": calib_metrics["avg_confidence"],
            "calib_aurc": calib_metrics["aurc"],
            "test_accuracy": test_metrics["accuracy"],
            "test_nll": test_metrics["nll"],
            "test_ece_15": test_metrics["ece_15"],
            "test_brier": test_metrics["brier"],
            "test_avg_confidence": test_metrics["avg_confidence"],
            "test_aurc": test_metrics["aurc"],
        }
        unit_metrics.append(row)
        for point in curve:
            point_row = {
                "unit": unit_name,
                "method": method,
                "threshold": point["threshold"],
                "coverage": point["coverage"],
                "risk": point["risk"],
                "accuracy": point["accuracy"],
            }
            curves.append(point_row)

    raw_calibration = cached_tables["raw_confidence"]["calibration"]
    raw_test = cached_tables["raw_confidence"]["test"]
    params = fit_vector_scaling(raw_calibration["probabilities"], raw_calibration["labels"])
    calib_vs = apply_vector_scaling(raw_calibration["probabilities"], params)
    test_vs = apply_vector_scaling(raw_test["probabilities"], params)
    calib_metrics, _ = summarize_metrics(calib_vs, raw_calibration["labels"])
    test_metrics, curve = summarize_metrics(test_vs, raw_test["labels"])
    unit_metrics.append(
        {
            "unit": unit_name,
            "method": STRONGER_BASELINE,
            "calibration_path": raw_calibration["path"],
            "test_path": raw_test["path"],
            "n_classes": raw_test["n_classes"],
            "calib_accuracy": calib_metrics["accuracy"],
            "calib_nll": calib_metrics["nll"],
            "calib_ece_15": calib_metrics["ece_15"],
            "calib_brier": calib_metrics["brier"],
            "calib_avg_confidence": calib_metrics["avg_confidence"],
            "calib_aurc": calib_metrics["aurc"],
            "test_accuracy": test_metrics["accuracy"],
            "test_nll": test_metrics["nll"],
            "test_ece_15": test_metrics["ece_15"],
            "test_brier": test_metrics["brier"],
            "test_avg_confidence": test_metrics["avg_confidence"],
            "test_aurc": test_metrics["aurc"],
            "vector_scaling_weights": json.dumps(params["weights"]),
            "vector_scaling_biases": json.dumps(params["biases"]),
        }
    )
    for point in curve:
        curves.append(
            {
                "unit": unit_name,
                "method": STRONGER_BASELINE,
                "threshold": point["threshold"],
                "coverage": point["coverage"],
                "risk": point["risk"],
                "accuracy": point["accuracy"],
            }
        )
    return unit_metrics, curves, schema_notes, cached_tables, params


def compute_repeated_vector_scaling(unit_name, raw_tables, seed_base):
    calibration = raw_tables["calibration"]
    test = raw_tables["test"]
    rows = []
    for repeat_idx in range(ROBUSTNESS_REPEATS):
        rng = random.Random(seed_base + repeat_idx)
        indices = stratified_bootstrap_indices(calibration["labels"], rng)
        calib_probs = subset_rows(calibration["probabilities"], indices)
        calib_labels = subset_rows(calibration["labels"], indices)
        params = fit_vector_scaling(calib_probs, calib_labels)
        test_probs = apply_vector_scaling(test["probabilities"], params)
        test_metrics, _ = summarize_metrics(test_probs, test["labels"])
        rows.append(
            {
                "unit": unit_name,
                "method": STRONGER_BASELINE,
                "repeat_id": repeat_idx,
                "resample_seed": seed_base + repeat_idx,
                "n_calibration_rows": len(indices),
                "test_accuracy": test_metrics["accuracy"],
                "test_nll": test_metrics["nll"],
                "test_ece_15": test_metrics["ece_15"],
                "test_brier": test_metrics["brier"],
                "test_avg_confidence": test_metrics["avg_confidence"],
                "test_aurc": test_metrics["aurc"],
            }
        )
    return rows


def paired_bootstrap(values, rng_seed=0, repeats=BOOTSTRAP_REPEATS):
    values = [float(v) for v in values]
    if not values:
        return None
    rng = random.Random(rng_seed)
    means = []
    n = len(values)
    for _ in range(repeats):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return {
        "bootstrap_mean": sum(means) / len(means),
        "bootstrap_ci_low": quantile(means, 0.025),
        "bootstrap_ci_high": quantile(means, 0.975),
    }


def exact_sign_test_p(values):
    nonzero = [v for v in values if abs(v) > 1e-15]
    n = len(nonzero)
    if n == 0:
        return 1.0
    pos = sum(1 for v in nonzero if v > 0)
    neg = n - pos
    tail = min(pos, neg)
    cumulative = 0.0
    for k in range(tail + 1):
        cumulative += math.comb(n, k) * (0.5 ** n)
    p_value = min(1.0, 2.0 * cumulative)
    return p_value


def paired_comparison(rows_by_unit, metric_name, method_a, method_b, seed):
    deltas = []
    detailed = []
    for unit, method_map in rows_by_unit.items():
        if method_a not in method_map or method_b not in method_map:
            continue
        a = method_map[method_a].get(metric_name)
        b = method_map[method_b].get(metric_name)
        if a is None or b is None:
            continue
        delta = a - b
        deltas.append(delta)
        detailed.append({"unit": unit, "delta": delta})
    n = len(deltas)
    if n == 0:
        return None
    delta_mean = sum(deltas) / n
    delta_sd = stdev(deltas)
    se = delta_sd / math.sqrt(n) if n > 0 else None
    tcrit = t_critical_975(n - 1)
    if se is not None and tcrit is not None:
        t_low = delta_mean - tcrit * se
        t_high = delta_mean + tcrit * se
    else:
        t_low = None
        t_high = None
    if se is not None and se > 0:
        z = abs(delta_mean / se)
        normal_p = 2.0 * (1.0 - normal_cdf(z))
    else:
        normal_p = 1.0
    bootstrap = paired_bootstrap(deltas, rng_seed=seed, repeats=BOOTSTRAP_REPEATS)
    wins_a = sum(1 for v in deltas if v < 0)
    wins_b = sum(1 for v in deltas if v > 0)
    return {
        "metric": metric_name,
        "method_a": method_a,
        "method_b": method_b,
        "n_units": n,
        "mean_delta_a_minus_b": delta_mean,
        "sd_delta": delta_sd,
        "t_ci_low": t_low,
        "t_ci_high": t_high,
        "normal_approx_p": normal_p,
        "sign_test_p": exact_sign_test_p(deltas),
        "wins_method_a": wins_a,
        "wins_method_b": wins_b,
        "ties": n - wins_a - wins_b,
        "unit_deltas": detailed,
        "bootstrap_mean": bootstrap["bootstrap_mean"] if bootstrap else None,
        "bootstrap_ci_low": bootstrap["bootstrap_ci_low"] if bootstrap else None,
        "bootstrap_ci_high": bootstrap["bootstrap_ci_high"] if bootstrap else None,
    }


def parse_unit_name(unit_name):
    parts = unit_name.split("__")
    dataset_slug = parts[0] if len(parts) > 0 else None
    model_name = parts[1] if len(parts) > 1 else None
    seed = parts[2].replace("seed", "") if len(parts) > 2 else None
    return dataset_slug, model_name, seed


def build_benchmark_audit(retained_units):
    manifest = read_json(TASK01_ROOT / "datasets" / "manifest.json")
    datasets = [row["dataset_slug"] for row in manifest.get("datasets", []) if row.get("dataset_slug")]
    dataset_meta = {row["dataset_slug"]: row for row in manifest.get("datasets", []) if row.get("dataset_slug")}
    task02 = read_json(TASK02_ROOT / "results.json")
    task03 = read_json(TASK03_ROOT / "results.json")
    logistic_failures = {}
    for row in task02.get("errors", []):
        logistic_failures[(row.get("dataset_slug"), row.get("model_name"))] = row
    task03_selected = {row["dataset_slug"] for row in task03.get("selected_datasets", []) if row.get("dataset_slug")}
    task03_runs = {(row.get("dataset_slug"), row.get("model_name")): row for row in task03.get("runs", [])}
    retained_set = set(retained_units)
    audit_rows = []
    for dataset_slug in datasets:
        for model_name in MODEL_GRID:
            unit = f"{dataset_slug}__{model_name}__seed0"
            dataset_row = dataset_meta.get(dataset_slug, {})
            retained_match = None
            for retained in retained_set:
                dslug, mname, _ = parse_unit_name(retained)
                if dslug == dataset_slug and mname == model_name:
                    retained_match = retained
                    break
            if retained_match:
                audit_rows.append(
                    {
                        "unit": retained_match,
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "candidate_grid_included": True,
                        "retained": True,
                        "status": "retained",
                        "failure_mode": "",
                        "failure_reason": "",
                        "source_stage": "task_01_recalibration_outputs",
                        "n_rows": dataset_row.get("n_rows"),
                        "n_classes": dataset_row.get("n_classes"),
                    }
                )
                continue
            failure_mode = None
            failure_reason = None
            source_stage = None
            if model_name == "logistic_regression":
                err = logistic_failures.get((dataset_slug, model_name))
                if err:
                    failure_mode = "training_failure"
                    failure_reason = err.get("error")
                    source_stage = "task_02"
                else:
                    failure_mode = "not_found"
                    failure_reason = "Missing task_02 record for logistic_regression candidate"
                    source_stage = "task_02"
            elif model_name in {"mlp", "ft_transformer"}:
                if dataset_slug in task03_selected:
                    if (dataset_slug, model_name) in task03_runs:
                        failure_mode = "unexpected_missing_recalibration_output"
                        failure_reason = "task_03 run exists but retained recalibration output missing"
                        source_stage = "task_03/task_04"
                    else:
                        failure_mode = "model_not_trained"
                        failure_reason = "selected for task_03 but run missing"
                        source_stage = "task_03"
                else:
                    failure_mode = "excluded_by_design"
                    failure_reason = f"task_03 dataset_limit={task03.get('config', {}).get('dataset_limit')} restricted neural models to selected datasets"
                    source_stage = "task_03"
            elif model_name == "hist_gradient_boosting":
                failure_mode = "unexpected_missing_recalibration_output"
                failure_reason = "Expected retained HGBT unit not found"
                source_stage = "task_02/task_04"
            else:
                failure_mode = "unknown"
                failure_reason = "No audit rule matched"
                source_stage = "unknown"
            audit_rows.append(
                {
                    "unit": unit,
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "candidate_grid_included": True,
                    "retained": False,
                    "status": "dropped",
                    "failure_mode": failure_mode,
                    "failure_reason": failure_reason,
                    "source_stage": source_stage,
                    "n_rows": dataset_row.get("n_rows"),
                    "n_classes": dataset_row.get("n_classes"),
                }
            )
    return audit_rows


def aggregate_method_rows(metric_rows):
    grouped = defaultdict(list)
    for row in metric_rows:
        grouped[row["method"]].append(row)
    output = []
    for method, rows in grouped.items():
        output.append(
            {
                "method": method,
                "n_units": len(rows),
                "mean_test_accuracy": mean([row.get("test_accuracy") for row in rows]),
                "mean_test_nll": mean([row.get("test_nll") for row in rows]),
                "mean_test_ece_15": mean([row.get("test_ece_15") for row in rows]),
                "mean_test_brier": mean([row.get("test_brier") for row in rows]),
                "mean_test_avg_confidence": mean([row.get("test_avg_confidence") for row in rows]),
                "mean_test_aurc": mean([row.get("test_aurc") for row in rows]),
                "median_test_nll": quantile(sorted([row.get("test_nll") for row in rows if row.get("test_nll") is not None]), 0.5),
                "median_test_aurc": quantile(sorted([row.get("test_aurc") for row in rows if row.get("test_aurc") is not None]), 0.5),
            }
        )
    output.sort(key=lambda row: (row["mean_test_aurc"], row["mean_test_nll"], row["method"]))
    return output


def build_rows_by_unit(metric_rows):
    output = defaultdict(dict)
    for row in metric_rows:
        output[row["unit"]][row["method"]] = row
    return output


def leave_group_out_sensitivity(metric_rows, metric_name):
    rows_by_method = defaultdict(list)
    for row in metric_rows:
        rows_by_method[row["method"]].append(row)
    units = sorted({row["unit"] for row in metric_rows})
    groups = []
    for unit in units:
        dataset_slug, model_name, _ = parse_unit_name(unit)
        groups.append(("dataset", dataset_slug))
        groups.append(("model", model_name))
    groups = sorted(set(groups))
    output = []
    for group_type, group_value in groups:
        subset = []
        for row in metric_rows:
            dataset_slug, model_name, _ = parse_unit_name(row["unit"])
            if group_type == "dataset" and dataset_slug == group_value:
                continue
            if group_type == "model" and model_name == group_value:
                continue
            subset.append(row)
        if not subset:
            continue
        agg = aggregate_method_rows(subset)
        output.append(
            {
                "group_type": group_type,
                "group_value": group_value,
                "metric": metric_name,
                "best_method_by_aurc": agg[0]["method"] if agg else None,
                "best_aurc": agg[0]["mean_test_aurc"] if agg else None,
                "best_method_by_nll": sorted(agg, key=lambda row: (row["mean_test_nll"], row["mean_test_aurc"], row["method"]))[0]["method"] if agg else None,
                "best_nll": sorted(agg, key=lambda row: (row["mean_test_nll"], row["mean_test_aurc"], row["method"]))[0]["mean_test_nll"] if agg else None,
                "n_units_remaining": len({row["unit"] for row in subset}),
            }
        )
    return output


def exclusion_sensitivity(metric_rows, audit_rows):
    retained_count = sum(1 for row in audit_rows if row["retained"])
    dropped_count = sum(1 for row in audit_rows if not row["retained"])
    methods = sorted({row["method"] for row in metric_rows})
    deltas_by_pair = defaultdict(lambda: {"aurc": [], "nll": []})
    metric_bounds = {"aurc": [], "nll": []}
    for row in metric_rows:
        if row.get("test_aurc") is not None:
            metric_bounds["aurc"].append(row["test_aurc"])
        if row.get("test_nll") is not None:
            metric_bounds["nll"].append(row["test_nll"])
    min_metric = {k: min(v) if v else None for k, v in metric_bounds.items()}
    max_metric = {k: max(v) if v else None for k, v in metric_bounds.items()}
    rows_by_unit = build_rows_by_unit(metric_rows)
    for unit, method_map in rows_by_unit.items():
        for method_a in methods:
            for method_b in methods:
                if method_a >= method_b:
                    continue
                if method_a not in method_map or method_b not in method_map:
                    continue
                deltas_by_pair[(method_a, method_b)]["aurc"].append(method_map[method_a]["test_aurc"] - method_map[method_b]["test_aurc"])
                deltas_by_pair[(method_a, method_b)]["nll"].append(method_map[method_a]["test_nll"] - method_map[method_b]["test_nll"])
    output = []
    for (method_a, method_b), metric_map in deltas_by_pair.items():
        for metric_name, deltas in metric_map.items():
            observed_mean = mean(deltas)
            if observed_mean is None:
                continue
            optimistic_imputed = min(deltas) if deltas else 0.0
            pessimistic_imputed = max(deltas) if deltas else 0.0
            feasible_min = None
            feasible_max = None
            if min_metric[metric_name] is not None and max_metric[metric_name] is not None:
                feasible_min = min_metric[metric_name] - max_metric[metric_name]
                feasible_max = max_metric[metric_name] - min_metric[metric_name]
            worst_for_a = feasible_max if feasible_max is not None else pessimistic_imputed
            best_for_a = feasible_min if feasible_min is not None else optimistic_imputed
            total = retained_count + dropped_count
            pessimistic_mean = ((observed_mean * retained_count) + (worst_for_a * dropped_count)) / total
            optimistic_mean = ((observed_mean * retained_count) + (best_for_a * dropped_count)) / total
            output.append(
                {
                    "method_a": method_a,
                    "method_b": method_b,
                    "metric": metric_name,
                    "retained_count": retained_count,
                    "dropped_count": dropped_count,
                    "observed_mean_delta_a_minus_b": observed_mean,
                    "observed_min_delta": min(deltas),
                    "observed_max_delta": max(deltas),
                    "feasible_min_delta": feasible_min,
                    "feasible_max_delta": feasible_max,
                    "optimistic_mean_if_drops_match_best_for_a": optimistic_mean,
                    "pessimistic_mean_if_drops_match_worst_for_a": pessimistic_mean,
                    "ranking_overturned_in_pessimistic_case": (observed_mean < 0 <= pessimistic_mean) or (observed_mean > 0 >= pessimistic_mean),
                }
            )
    return output


def maybe_build_research_seed(aggregate_rows, paired_rows, sensitivity_rows):
    aurc_sorted = sorted(aggregate_rows, key=lambda row: (row["mean_test_aurc"], row["mean_test_nll"], row["method"]))
    nll_sorted = sorted(aggregate_rows, key=lambda row: (row["mean_test_nll"], row["mean_test_aurc"], row["method"]))
    if not aurc_sorted or not nll_sorted:
        return None
    aurc_best = aurc_sorted[0]["method"]
    nll_best = nll_sorted[0]["method"]
    if aurc_best == "raw_confidence" and nll_best == "raw_confidence":
        relevant = [row for row in paired_rows if row["method_a"] in {"global_temperature_scaling", "classwise_temperature_scaling", "shrinkage_classwise_scaling", "frequency_aware_shrinkage", STRONGER_BASELINE} and row["method_b"] == "raw_confidence" and row["metric"] in {"test_aurc", "test_nll"}]
        if relevant and all((row["mean_delta_a_minus_b"] or 0.0) >= 0.0 for row in relevant):
            overturned = any(row["ranking_overturned_in_pessimistic_case"] for row in sensitivity_rows if row["method_a"] != "raw_confidence" and row["method_b"] == "raw_confidence")
            if not overturned:
                return {
                    "title": "Raw confidence remains strongest after adding vector scaling",
                    "summary": "Across retained benchmark units, raw confidence outperformed both temperature-based methods and the stronger vector-scaling baseline on mean AURC and mean NLL, and the observed ranking did not require an exclusion-sensitive reversal in the simple worst-case analysis.",
                    "seed_type": "negative_result",
                    "trigger": "Aggregate retained-unit ranking plus pairwise deltas versus raw_confidence remained unfavorable to all post-hoc baselines.",
                    "follow_up_questions": [
                        "Are these models already so sharply separated that post-hoc multiclass calibration mostly harms ranking-based selective metrics?",
                        "Would weaker base learners or harder datasets restore a benefit for multiclass recalibration?",
                        "Is classwise calibration mainly useful only in low-calibration-sample regimes rather than the full-split regime used here?"
                    ],
                    "tags": ["calibration", "selective-classification", "negative-result", "vector-scaling", "benchmark-robustness"],
                    "confidence": 0.72,
                    "evidence_paths": [
                        "aggregate_method_metrics.csv",
                        "paired_method_deltas.csv",
                        "exclusion_sensitivity.csv",
                    ],
                }
    return None


def main():
    try:
        safe_print(f"[{utc_now()}] Starting robustness and baseline evaluation")
        if not TASK01_RERUN_ROOT.exists():
            raise FileNotFoundError(f"Missing task_01 rerun root: {TASK01_RERUN_ROOT}")
        recal_dir = TASK01_RERUN_ROOT / "recalibrated_predictions"
        if not recal_dir.exists():
            raise FileNotFoundError(f"Missing recalibrated predictions dir: {recal_dir}")

        unit_dirs = sorted(path for path in recal_dir.iterdir() if path.is_dir())
        retained_units = [path.name for path in unit_dirs]
        safe_print(f"[{utc_now()}] Found {len(retained_units)} retained units")

        metric_rows = []
        curve_rows = []
        robustness_rows = []
        schema_rows = []
        fitted_param_rows = []

        for idx, unit_dir in enumerate(unit_dirs, start=1):
            safe_print(f"[{utc_now()}] Processing {unit_dir.name} ({idx}/{len(unit_dirs)})")
            unit_metrics, curves, schema_notes, cached_tables, params = compute_metric_table_for_unit(unit_dir, unit_dir.name)
            metric_rows.extend(unit_metrics)
            curve_rows.extend(curves)
            for method, note in schema_notes.items():
                schema_rows.append(
                    {
                        "unit": unit_dir.name,
                        "method": method,
                        "calibration_columns": json.dumps(note["calibration_columns"]),
                        "test_columns": json.dumps(note["test_columns"]),
                        "probability_columns": json.dumps(note["probability_columns"]),
                    }
                )
            fitted_param_rows.append(
                {
                    "unit": unit_dir.name,
                    "method": STRONGER_BASELINE,
                    "weights": json.dumps(params["weights"]),
                    "biases": json.dumps(params["biases"]),
                    "optimization_steps": params["steps"],
                    "learning_rate": params["lr"],
                    "l2": params["l2"],
                }
            )
            robustness_rows.extend(compute_repeated_vector_scaling(unit_dir.name, cached_tables["raw_confidence"], seed_base=5000 + idx * 100))

        rows_by_unit = build_rows_by_unit(metric_rows)
        aggregate_rows = aggregate_method_rows(metric_rows)
        pairwise_rows = []
        comparison_pairs = [
            ("shrinkage_classwise_scaling", "raw_confidence"),
            ("shrinkage_classwise_scaling", "global_temperature_scaling"),
            ("frequency_aware_shrinkage", "raw_confidence"),
            ("frequency_aware_shrinkage", "global_temperature_scaling"),
            (STRONGER_BASELINE, "raw_confidence"),
            (STRONGER_BASELINE, "global_temperature_scaling"),
            (STRONGER_BASELINE, "shrinkage_classwise_scaling"),
        ]
        for metric_name in ["test_aurc", "test_nll"]:
            for method_a, method_b in comparison_pairs:
                row = paired_comparison(rows_by_unit, metric_name, method_a, method_b, seed=1234 + len(pairwise_rows))
                if row is not None:
                    pairwise_rows.append(row)

        audit_rows = build_benchmark_audit(retained_units)
        audit_summary = []
        grouped_audit = defaultdict(int)
        for row in audit_rows:
            key = (row["status"], row.get("model_name"), row.get("failure_mode") or "retained")
            grouped_audit[key] += 1
        for (status, model_name, failure_mode), count in sorted(grouped_audit.items()):
            audit_summary.append(
                {
                    "status": status,
                    "model_name": model_name,
                    "failure_mode": failure_mode,
                    "count": count,
                }
            )

        sensitivity_rows = exclusion_sensitivity(metric_rows, audit_rows)
        loo_rows = leave_group_out_sensitivity(metric_rows, "test_aurc")

        aggregate_path = ROOT / "aggregate_method_metrics.csv"
        per_unit_path = ROOT / "per_unit_method_metrics.csv"
        curve_path = ROOT / "risk_coverage_curves.csv"
        paired_path = ROOT / "paired_method_deltas.csv"
        robustness_path = ROOT / "vector_scaling_resampling.csv"
        audit_path = ROOT / "benchmark_audit.csv"
        audit_summary_path = ROOT / "benchmark_audit_summary.csv"
        sensitivity_path = ROOT / "exclusion_sensitivity.csv"
        loo_path = ROOT / "leave_group_out_sensitivity.csv"
        schema_path = ROOT / "artifact_schema_audit.csv"
        fitted_params_path = ROOT / "vector_scaling_params.csv"

        write_csv(per_unit_path, metric_rows)
        write_csv(aggregate_path, aggregate_rows)
        write_csv(curve_path, curve_rows)
        write_csv(
            paired_path,
            [
                {k: (json.dumps(v) if isinstance(v, list) else v) for k, v in row.items()}
                for row in pairwise_rows
            ],
        )
        write_csv(robustness_path, robustness_rows)
        write_csv(audit_path, audit_rows)
        write_csv(audit_summary_path, audit_summary)
        write_csv(sensitivity_path, sensitivity_rows)
        write_csv(loo_path, loo_rows)
        write_csv(schema_path, schema_rows)
        write_csv(fitted_params_path, fitted_param_rows)

        robustness_summary = []
        robustness_by_unit = defaultdict(list)
        for row in robustness_rows:
            robustness_by_unit[row["unit"]].append(row)
        for unit, rows in sorted(robustness_by_unit.items()):
            robustness_summary.append(
                {
                    "unit": unit,
                    "method": STRONGER_BASELINE,
                    "repeats": len(rows),
                    "mean_test_aurc": mean([row["test_aurc"] for row in rows]),
                    "std_test_aurc": stdev([row["test_aurc"] for row in rows]),
                    "mean_test_nll": mean([row["test_nll"] for row in rows]),
                    "std_test_nll": stdev([row["test_nll"] for row in rows]),
                }
            )
        robustness_summary_path = ROOT / "vector_scaling_resampling_summary.csv"
        write_csv(robustness_summary_path, robustness_summary)

        research_seed = maybe_build_research_seed(aggregate_rows, pairwise_rows, sensitivity_rows)
        if research_seed:
            write_json(RESEARCH_SEED_PATH, research_seed)
        else:
            if RESEARCH_SEED_PATH.exists():
                RESEARCH_SEED_PATH.unlink()
            if RESEARCH_SEEDS_PATH.exists():
                RESEARCH_SEEDS_PATH.unlink()

        best_aurc = min(aggregate_rows, key=lambda row: (row["mean_test_aurc"], row["mean_test_nll"], row["method"])) if aggregate_rows else None
        best_nll = min(aggregate_rows, key=lambda row: (row["mean_test_nll"], row["mean_test_aurc"], row["method"])) if aggregate_rows else None

        results = {
            "status": "success",
            "generated_at": utc_now(),
            "project_root": str(ROOT),
            "inputs": {
                "task01_rerun_root": str(TASK01_RERUN_ROOT),
                "task01_manifest": str(TASK01_ROOT / "datasets" / "manifest.json"),
                "task02_results": str(TASK02_ROOT / "results.json"),
                "task03_results": str(TASK03_ROOT / "results.json"),
            },
            "counts": {
                "retained_units": len(retained_units),
                "candidate_units": len(audit_rows),
                "dropped_units": sum(1 for row in audit_rows if not row["retained"]),
                "methods_evaluated": len(ALL_METHODS),
                "vector_scaling_resampling_repeats": ROBUSTNESS_REPEATS,
            },
            "methods": ALL_METHODS,
            "aggregate_ranking": {
                "best_by_mean_test_aurc": best_aurc,
                "best_by_mean_test_nll": best_nll,
                "rows": aggregate_rows,
            },
            "paired_comparisons": pairwise_rows,
            "benchmark_audit_summary": audit_summary,
            "sensitivity_summary": {
                "n_rows": len(sensitivity_rows),
                "rows": sensitivity_rows,
            },
            "leave_group_out_summary": loo_rows,
            "outputs": {
                "per_unit_metrics_csv": str(per_unit_path.relative_to(ROOT)),
                "aggregate_method_metrics_csv": str(aggregate_path.relative_to(ROOT)),
                "risk_coverage_curves_csv": str(curve_path.relative_to(ROOT)),
                "paired_method_deltas_csv": str(paired_path.relative_to(ROOT)),
                "vector_scaling_resampling_csv": str(robustness_path.relative_to(ROOT)),
                "vector_scaling_resampling_summary_csv": str(robustness_summary_path.relative_to(ROOT)),
                "benchmark_audit_csv": str(audit_path.relative_to(ROOT)),
                "benchmark_audit_summary_csv": str(audit_summary_path.relative_to(ROOT)),
                "exclusion_sensitivity_csv": str(sensitivity_path.relative_to(ROOT)),
                "leave_group_out_sensitivity_csv": str(loo_path.relative_to(ROOT)),
                "artifact_schema_audit_csv": str(schema_path.relative_to(ROOT)),
                "vector_scaling_params_csv": str(fitted_params_path.relative_to(ROOT)),
            },
        }
        if research_seed:
            results["research_seed"] = research_seed
        write_json(RESULTS_PATH, results)
        safe_print(f"[{utc_now()}] Finished successfully")
        return 0
    except Exception as exc:
        payload = {
            "status": "failed",
            "generated_at": utc_now(),
            "project_root": str(ROOT),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_PATH, payload)
        safe_print(f"[{utc_now()}] Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())