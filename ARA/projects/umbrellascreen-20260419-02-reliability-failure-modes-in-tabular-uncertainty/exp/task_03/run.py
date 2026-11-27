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

import bisect
import csv
import json
import math
import os
import sys
import traceback
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path


EPS = 1e-12


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def clamp(value, low, high):
    return max(low, min(high, value))


def sigmoid(x):
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def stable_log(x):
    return math.log(clamp(x, EPS, 1.0))


def logit(p):
    p = clamp(p, EPS, 1.0 - EPS)
    return math.log(p / (1.0 - p))


def mean(values):
    if not values:
        return 0.0
    return sum(values) / float(len(values))


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, sort_keys=False)


def read_json(path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [row for row in reader]
    return fieldnames, rows


def sort_probability_columns(columns):
    proba_cols = [col for col in columns if col.startswith("proba__")]
    return sorted(proba_cols, key=lambda name: name.split("proba__", 1)[1])


def normalize_probs(probs):
    clipped = [max(0.0, float(x)) for x in probs]
    total = sum(clipped)
    if total <= 0.0:
        n = len(clipped)
        if n == 0:
            return []
        return [1.0 / n for _ in clipped]
    return [x / total for x in clipped]


def apply_temperature_to_probs(probs, temperature):
    inv_t = 1.0 / clamp(temperature, 0.05, 20.0)
    adjusted = [max(p, EPS) ** inv_t for p in probs]
    return normalize_probs(adjusted)


def preserve_top_label_distribution(probs, calibrated_top_prob):
    probs = normalize_probs(probs)
    n_classes = len(probs)
    if n_classes <= 1:
        return probs[:]
    top_index = max(range(n_classes), key=lambda idx: probs[idx])
    top_prob = probs[top_index]
    other_indices = [idx for idx in range(n_classes) if idx != top_index]
    max_other = max(probs[idx] for idx in other_indices) if other_indices else 0.0
    if top_prob >= 1.0 - EPS:
        q = clamp(calibrated_top_prob, EPS, 1.0 - EPS)
        remainder = 1.0 - q
        share = remainder / float(len(other_indices)) if other_indices else 0.0
        new_probs = [share for _ in probs]
        new_probs[top_index] = q
        return normalize_probs(new_probs)
    q_min = max_other / max(EPS, (1.0 - top_prob + max_other))
    q = clamp(max(calibrated_top_prob, q_min + 1e-9), EPS, 1.0 - EPS)
    factor = (1.0 - q) / max(EPS, 1.0 - top_prob)
    new_probs = []
    for idx, value in enumerate(probs):
        if idx == top_index:
            new_probs.append(q)
        else:
            new_probs.append(value * factor)
    return normalize_probs(new_probs)


def multiclass_metrics(records):
    if not records:
        return {
            "n_examples": 0,
            "accuracy": None,
            "nll": None,
            "brier": None,
            "ece_15": None,
        }
    total = len(records)
    correct = 0
    nll_sum = 0.0
    brier_sum = 0.0
    n_bins = 15
    bin_counts = [0 for _ in range(n_bins)]
    bin_conf = [0.0 for _ in range(n_bins)]
    bin_acc = [0.0 for _ in range(n_bins)]
    for record in records:
        probs = record["calibrated_probs"]
        labels = record["labels"]
        y_true = record["y_true"]
        pred_index = max(range(len(probs)), key=lambda idx: probs[idx])
        pred_label = labels[pred_index]
        if pred_label == y_true:
            correct += 1
        true_index = record["label_to_index"].get(y_true)
        true_prob = probs[true_index] if true_index is not None else EPS
        true_prob = clamp(true_prob, EPS, 1.0)
        nll_sum += -math.log(true_prob)
        for idx, prob in enumerate(probs):
            target = 1.0 if labels[idx] == y_true else 0.0
            diff = prob - target
            brier_sum += diff * diff
        conf = probs[pred_index]
        acc = 1.0 if pred_label == y_true else 0.0
        bin_index = min(n_bins - 1, int(conf * n_bins))
        bin_counts[bin_index] += 1
        bin_conf[bin_index] += conf
        bin_acc[bin_index] += acc
    ece = 0.0
    for idx in range(n_bins):
        if bin_counts[idx] == 0:
            continue
        avg_conf = bin_conf[idx] / bin_counts[idx]
        avg_acc = bin_acc[idx] / bin_counts[idx]
        ece += (bin_counts[idx] / total) * abs(avg_conf - avg_acc)
    return {
        "n_examples": total,
        "accuracy": correct / total,
        "nll": nll_sum / total,
        "brier": brier_sum / total,
        "ece_15": ece,
    }


class IsotonicCalibrator:
    def __init__(self):
        self.block_upper_bounds = []
        self.block_values = []

    def fit(self, scores, targets):
        pairs = sorted(zip(scores, targets), key=lambda item: item[0])
        blocks = []
        for score, target in pairs:
            blocks.append({
                "sum_y": float(target),
                "weight": 1.0,
                "min_x": float(score),
                "max_x": float(score),
            })
            while len(blocks) >= 2:
                prev = blocks[-2]
                curr = blocks[-1]
                if (prev["sum_y"] / prev["weight"]) <= (curr["sum_y"] / curr["weight"]):
                    break
                merged = {
                    "sum_y": prev["sum_y"] + curr["sum_y"],
                    "weight": prev["weight"] + curr["weight"],
                    "min_x": prev["min_x"],
                    "max_x": curr["max_x"],
                }
                blocks[-2:] = [merged]
        self.block_upper_bounds = [block["max_x"] for block in blocks]
        self.block_values = [block["sum_y"] / block["weight"] for block in blocks]
        return self

    def predict(self, score):
        if not self.block_upper_bounds:
            return clamp(score, EPS, 1.0 - EPS)
        index = bisect.bisect_right(self.block_upper_bounds, score)
        index = min(index, len(self.block_values) - 1)
        return clamp(self.block_values[index], EPS, 1.0 - EPS)


class LogisticFeatureCalibrator:
    def __init__(self, feature_names, l2=1e-3, max_iter=50):
        self.feature_names = list(feature_names)
        self.l2 = float(l2)
        self.max_iter = int(max_iter)
        self.weights = [0.0 for _ in self.feature_names]
        self.means = [0.0 for _ in self.feature_names]
        self.scales = [1.0 for _ in self.feature_names]

    def _prepare(self, feature_rows):
        columns = list(zip(*feature_rows)) if feature_rows else []
        self.means = []
        self.scales = []
        transformed = []
        for j, values in enumerate(columns):
            if j == 0:
                self.means.append(0.0)
                self.scales.append(1.0)
            else:
                m = mean(values)
                variance = mean([(value - m) ** 2 for value in values])
                scale = math.sqrt(max(variance, EPS))
                if scale < 1e-8:
                    scale = 1.0
                self.means.append(m)
                self.scales.append(scale)
        for row in feature_rows:
            transformed.append(self.transform(row))
        return transformed

    def transform(self, row):
        output = []
        for j, value in enumerate(row):
            if j == 0:
                output.append(1.0)
            else:
                output.append((float(value) - self.means[j]) / self.scales[j])
        return output

    def fit(self, feature_rows, targets):
        if not feature_rows:
            return self
        transformed = self._prepare(feature_rows)
        dim = len(self.feature_names)
        self.weights = [0.0 for _ in range(dim)]
        for _ in range(self.max_iter):
            gradient = [0.0 for _ in range(dim)]
            hessian = [[0.0 for _ in range(dim)] for _ in range(dim)]
            for row, target in zip(transformed, targets):
                score = sum(weight * value for weight, value in zip(self.weights, row))
                prob = sigmoid(score)
                residual = prob - target
                for i in range(dim):
                    gradient[i] += residual * row[i]
                curvature = prob * (1.0 - prob)
                for i in range(dim):
                    ri = row[i]
                    for j in range(dim):
                        hessian[i][j] += curvature * ri * row[j]
            for i in range(1, dim):
                gradient[i] += self.l2 * self.weights[i]
                hessian[i][i] += self.l2
            try:
                step = solve_linear_system(hessian, gradient)
            except ValueError:
                break
            max_step = 0.0
            for i in range(dim):
                self.weights[i] -= step[i]
                max_step = max(max_step, abs(step[i]))
            if max_step < 1e-6:
                break
        return self

    def predict(self, row):
        transformed = self.transform(row)
        score = sum(weight * value for weight, value in zip(self.weights, transformed))
        return clamp(sigmoid(score), EPS, 1.0 - EPS)


def solve_linear_system(matrix, vector):
    n = len(vector)
    aug = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda row: abs(aug[row][col]))
        pivot_val = aug[pivot_row][col]
        if abs(pivot_val) < 1e-12:
            raise ValueError("Singular matrix")
        if pivot_row != col:
            aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= pivot
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            if factor == 0.0:
                continue
            for j in range(col, n + 1):
                aug[row][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


def golden_section_search(objective, low, high, max_iter=60):
    phi = (1 + 5 ** 0.5) / 2.0
    inv_phi = 1.0 / phi
    c = high - (high - low) * inv_phi
    d = low + (high - low) * inv_phi
    fc = objective(c)
    fd = objective(d)
    for _ in range(max_iter):
        if abs(high - low) < 1e-5:
            break
        if fc < fd:
            high, d, fd = d, c, fc
            c = high - (high - low) * inv_phi
            fc = objective(c)
        else:
            low, c, fc = c, d, fd
            d = low + (high - low) * inv_phi
            fd = objective(d)
    return (low + high) / 2.0


class TemperatureScaler:
    def __init__(self):
        self.temperature = 1.0

    def fit(self, records):
        def objective(temp):
            losses = 0.0
            for record in records:
                adjusted = apply_temperature_to_probs(record["probs"], temp)
                true_index = record["label_to_index"].get(record["y_true"])
                true_prob = adjusted[true_index] if true_index is not None else EPS
                losses += -math.log(clamp(true_prob, EPS, 1.0))
            return losses / max(1, len(records))

        self.temperature = golden_section_search(objective, 0.05, 20.0)
        return self

    def calibrate(self, record):
        return apply_temperature_to_probs(record["probs"], self.temperature)


class TopLabelModelCalibrator:
    def __init__(self, mode, model):
        self.mode = mode
        self.model = model

    def calibrate(self, record):
        score = clamp(record["confidence"], EPS, 1.0 - EPS)
        if self.mode == "isotonic":
            calibrated = self.model.predict(score)
        else:
            calibrated = self.model.predict(record["features"])
        return preserve_top_label_distribution(record["probs"], calibrated)


def build_missingness_lookup(task01_manifest, baseline_metrics):
    lookup = {}
    manifest_datasets = task01_manifest.get("datasets", [])
    for item in manifest_datasets:
        dataset_slug = item.get("dataset_slug")
        quality = item.get("quality_stats", {})
        n_rows = float(item.get("n_rows") or quality.get("n_instances") or 0.0)
        n_features = float(item.get("n_features_used") or quality.get("n_features") or 0.0)
        n_missing_values = float(quality.get("n_missing_values") or 0.0)
        missing_fraction = float(quality.get("missing_fraction") or 0.0)
        lookup[dataset_slug] = {
            "dataset_missing_fraction": missing_fraction,
            "dataset_missing_values": n_missing_values,
            "dataset_missing_per_feature": (n_missing_values / max(1.0, n_features)) if n_features else 0.0,
            "dataset_missing_per_row": (n_missing_values / max(1.0, n_rows)) if n_rows else 0.0,
            "dataset_n_features": n_features,
            "dataset_n_rows": n_rows,
        }
    for item in baseline_metrics.get("datasets", []):
        dataset_slug = item.get("dataset_slug")
        regime = (item.get("regime_details") or {}).get("applied_missingness", {})
        entry = lookup.setdefault(dataset_slug, {})
        columns_with_missingness = regime.get("columns_with_missingness") or []
        applied_missing_fraction = float(regime.get("applied_missing_fraction") or 0.0)
        n_features = float(item.get("n_features") or entry.get("dataset_n_features") or 0.0)
        entry.update({
            "applied_missing_fraction": applied_missing_fraction,
            "applied_missing_columns_count": float(len(columns_with_missingness)),
            "applied_missing_columns_fraction": (float(len(columns_with_missingness)) / max(1.0, n_features)) if n_features else 0.0,
            "has_any_missingness": 1.0 if (applied_missing_fraction > 0.0 or columns_with_missingness) else 0.0,
        })
    return lookup


def make_feature_vector(record, subset):
    score = clamp(record["confidence"], EPS, 1.0 - EPS)
    feats = record["missingness_features"]
    base = {
        "bias": 1.0,
        "score": score,
        "score_logit": logit(score),
        "score_squared": score * score,
        "dataset_missing_fraction": float(feats.get("dataset_missing_fraction", 0.0)),
        "dataset_missing_values": float(feats.get("dataset_missing_values", 0.0)),
        "dataset_missing_per_feature": float(feats.get("dataset_missing_per_feature", 0.0)),
        "dataset_missing_per_row": float(feats.get("dataset_missing_per_row", 0.0)),
        "applied_missing_fraction": float(feats.get("applied_missing_fraction", 0.0)),
        "applied_missing_columns_count": float(feats.get("applied_missing_columns_count", 0.0)),
        "applied_missing_columns_fraction": float(feats.get("applied_missing_columns_fraction", 0.0)),
        "has_any_missingness": float(feats.get("has_any_missingness", 0.0)),
    }
    if subset == "score_only":
        names = ["bias", "score", "score_logit", "score_squared"]
    elif subset == "score_plus_missing_fraction":
        names = ["bias", "score", "score_logit", "score_squared", "dataset_missing_fraction", "applied_missing_fraction", "has_any_missingness"]
    elif subset == "score_plus_all_missingness":
        names = [
            "bias",
            "score",
            "score_logit",
            "score_squared",
            "dataset_missing_fraction",
            "dataset_missing_values",
            "dataset_missing_per_feature",
            "dataset_missing_per_row",
            "applied_missing_fraction",
            "applied_missing_columns_count",
            "applied_missing_columns_fraction",
            "has_any_missingness",
        ]
    else:
        raise ValueError(f"Unknown feature subset: {subset}")
    vector = [base[name] for name in names]
    return names, vector


def prepare_records(task02_dir, missingness_lookup):
    raw_dir = task02_dir / "raw_prediction_files"
    prepared = []
    for dataset_dir in sorted(path for path in raw_dir.iterdir() if path.is_dir()):
        dataset_slug = dataset_dir.name
        for split_name in ("calibration", "test"):
            csv_path = dataset_dir / f"observed__{split_name}_predictions.csv"
            if not csv_path.exists():
                continue
            fieldnames, rows = read_csv_rows(csv_path)
            proba_cols = sort_probability_columns(fieldnames)
            labels = [col.split("proba__", 1)[1] for col in proba_cols]
            label_to_index = {label: idx for idx, label in enumerate(labels)}
            for row in rows:
                probs = normalize_probs([float(row[col]) for col in proba_cols])
                pred_index = max(range(len(probs)), key=lambda idx: probs[idx])
                confidence = float(row.get("confidence") or probs[pred_index])
                missingness_features = deepcopy(missingness_lookup.get(dataset_slug, {}))
                record = {
                    "dataset_slug": row.get("dataset_slug") or dataset_slug,
                    "regime_name": row.get("regime_name") or "observed",
                    "split": row.get("split") or split_name,
                    "row_index": row.get("row_index"),
                    "y_true": row.get("y_true"),
                    "y_pred": row.get("y_pred"),
                    "predicted_class_index": row.get("predicted_class_index"),
                    "fieldnames": fieldnames,
                    "original_row": row,
                    "source_path": csv_path,
                    "proba_cols": proba_cols,
                    "labels": labels,
                    "label_to_index": label_to_index,
                    "probs": probs,
                    "confidence": confidence,
                    "correct": 1.0 if row.get("y_true") == row.get("y_pred") else 0.0,
                    "missingness_features": missingness_features,
                }
                _, score_only = make_feature_vector(record, "score_only")
                _, score_plus_fraction = make_feature_vector(record, "score_plus_missing_fraction")
                _, score_plus_all = make_feature_vector(record, "score_plus_all_missingness")
                record["feature_vectors"] = {
                    "score_only": score_only,
                    "score_plus_missing_fraction": score_plus_fraction,
                    "score_plus_all_missingness": score_plus_all,
                }
                prepared.append(record)
    return prepared


def clone_record_with_probs(record, calibrated_probs):
    updated = {
        "dataset_slug": record["dataset_slug"],
        "split": record["split"],
        "y_true": record["y_true"],
        "labels": record["labels"],
        "label_to_index": record["label_to_index"],
        "calibrated_probs": normalize_probs(calibrated_probs),
    }
    return updated


def summarise_by_dataset(method_name, calibrated_records):
    by_dataset = {}
    for record in calibrated_records:
        by_dataset.setdefault(record["dataset_slug"], {"calibration": [], "test": []})
        by_dataset[record["dataset_slug"]][record["split"]].append(record)
    dataset_metrics = {}
    for dataset_slug, split_map in by_dataset.items():
        dataset_metrics[dataset_slug] = {
            "method": method_name,
            "calibration": multiclass_metrics(split_map.get("calibration", [])),
            "test": multiclass_metrics(split_map.get("test", [])),
        }
    return dataset_metrics


def aggregate_split_metrics(calibrated_records, split_name):
    subset = [record for record in calibrated_records if record["split"] == split_name]
    return multiclass_metrics(subset)


def write_calibrated_predictions(output_root, method_name, original_records, calibrated_records):
    lookup = {}
    for original, calibrated in zip(original_records, calibrated_records):
        key = (original["dataset_slug"], original["split"], original["row_index"])
        lookup[key] = (original, calibrated)
    grouped = {}
    for original in original_records:
        grouped.setdefault((original["dataset_slug"], original["split"]), []).append(original)
    for (dataset_slug, split_name), items in grouped.items():
        dataset_dir = output_root / method_name / dataset_slug
        dataset_dir.mkdir(parents=True, exist_ok=True)
        output_path = dataset_dir / f"observed__{split_name}_predictions.csv"
        fieldnames = items[0]["fieldnames"]
        with output_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for original in items:
                key = (original["dataset_slug"], original["split"], original["row_index"])
                _, calibrated = lookup[key]
                probs = calibrated["calibrated_probs"]
                labels = original["labels"]
                pred_index = max(range(len(probs)), key=lambda idx: probs[idx])
                new_row = dict(original["original_row"])
                new_row["confidence"] = f"{probs[pred_index]:.16g}"
                new_row["predicted_class_index"] = str(pred_index)
                new_row["y_pred"] = labels[pred_index]
                for idx, col in enumerate(original["proba_cols"]):
                    new_row[col] = f"{probs[idx]:.16g}"
                writer.writerow(new_row)


def discover_metric_columns(summary_csv_path):
    fieldnames, _ = read_csv_rows(summary_csv_path)
    metric_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    families = {}
    for prefix in metric_prefixes:
        matched = sorted([col for col in fieldnames if col.startswith(prefix)])
        if matched:
            families[prefix] = matched
    return {
        "available_columns": fieldnames,
        "metric_families": families,
    }


def main():
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    task01_dir = exp_dir / "task_01"
    task02_dir = exp_dir / "task_02"
    results_path = task_dir / "results.json"
    calibration_metrics_path = task_dir / "calibration_metrics.json"
    ablation_path = task_dir / "ablation_outputs.json"
    output_dir = task_dir / "calibrated_prediction_files"

    safe_print("Loading upstream artifacts...")
    baseline_metrics = read_json(task02_dir / "baseline_metrics.json")
    task01_manifest = read_json(task01_dir / "datasets" / "manifest.json")
    schema_discovery = discover_metric_columns(task02_dir / "per_dataset_summary.csv")
    missingness_lookup = build_missingness_lookup(task01_manifest, baseline_metrics)
    all_records = prepare_records(task02_dir, missingness_lookup)

    if not all_records:
        raise RuntimeError("No prediction records were found under task_02/raw_prediction_files.")

    calibration_records = [record for record in all_records if record["split"] == "calibration"]
    test_records = [record for record in all_records if record["split"] == "test"]
    safe_print(f"Loaded {len(calibration_records)} calibration rows and {len(test_records)} test rows.")

    methods = {}

    safe_print("Fitting pooled temperature scaling...")
    temp_scaler = TemperatureScaler().fit(calibration_records)
    methods["temperature_scaling"] = {
        "type": "global_temperature_scaling",
        "model": temp_scaler,
        "fit_summary": {"temperature": temp_scaler.temperature},
    }

    safe_print("Fitting pooled isotonic regression...")
    iso_model = IsotonicCalibrator().fit(
        [record["confidence"] for record in calibration_records],
        [record["correct"] for record in calibration_records],
    )
    methods["isotonic_regression"] = {
        "type": "global_top_label_isotonic",
        "model": TopLabelModelCalibrator("isotonic", iso_model),
        "fit_summary": {"n_blocks": len(iso_model.block_values)},
    }

    safe_print("Fitting pooled beta calibration...")
    beta_feature_names, _ = make_feature_vector(calibration_records[0], "score_only")
    beta_model = LogisticFeatureCalibrator(beta_feature_names, l2=1e-3, max_iter=40).fit(
        [record["feature_vectors"]["score_only"] for record in calibration_records],
        [record["correct"] for record in calibration_records],
    )
    methods["beta_calibration"] = {
        "type": "global_beta_like_logistic",
        "model": TopLabelModelCalibrator("logistic", beta_model),
        "fit_summary": {"feature_names": beta_feature_names, "weights": beta_model.weights},
    }

    safe_print("Fitting missingness-conditional calibrator and ablations...")
    conditional_methods = {}
    for subset_name in ("score_only", "score_plus_missing_fraction", "score_plus_all_missingness"):
        feature_names, _ = make_feature_vector(calibration_records[0], subset_name)
        model = LogisticFeatureCalibrator(feature_names, l2=5e-3, max_iter=50).fit(
            [record["feature_vectors"][subset_name] for record in calibration_records],
            [record["correct"] for record in calibration_records],
        )
        method_name = f"conditional_{subset_name}"
        conditional_methods[method_name] = {
            "type": "missingness_conditional_logistic",
            "subset": subset_name,
            "model": TopLabelModelCalibrator("logistic", model),
            "fit_summary": {"feature_names": feature_names, "weights": model.weights},
        }
    methods.update(conditional_methods)

    safe_print("Applying calibrators and writing calibrated prediction files...")
    output_dir.mkdir(parents=True, exist_ok=True)
    method_outputs = {}
    for method_name, method_info in methods.items():
        calibrated = []
        for record in all_records:
            if method_name == "temperature_scaling":
                probs = method_info["model"].calibrate(record)
            else:
                probs = method_info["model"].calibrate({
                    **record,
                    "features": record["feature_vectors"][method_info.get("subset", "score_only")],
                })
            calibrated.append(clone_record_with_probs(record, probs))
        write_calibrated_predictions(output_dir, method_name, all_records, calibrated)
        method_outputs[method_name] = {
            "method_type": method_info["type"],
            "fit_summary": method_info["fit_summary"],
            "overall_calibration_metrics": aggregate_split_metrics(calibrated, "calibration"),
            "overall_test_metrics": aggregate_split_metrics(calibrated, "test"),
            "per_dataset_metrics": summarise_by_dataset(method_name, calibrated),
        }

    raw_baseline = {
        "overall_calibration_metrics": multiclass_metrics([
            clone_record_with_probs(record, record["probs"]) for record in calibration_records
        ]),
        "overall_test_metrics": multiclass_metrics([
            clone_record_with_probs(record, record["probs"]) for record in test_records
        ]),
        "per_dataset_metrics": summarise_by_dataset(
            "raw_baseline",
            [clone_record_with_probs(record, record["probs"]) for record in all_records],
        ),
    }

    calibration_metrics = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifact_schema_discovery": schema_discovery,
        "raw_baseline": raw_baseline,
        "methods": method_outputs,
    }
    write_json(calibration_metrics_path, calibration_metrics)

    ablation_outputs = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ablation_methods": {
            name: method_outputs[name]
            for name in sorted(method_outputs)
            if name.startswith("conditional_")
        },
    }
    write_json(ablation_path, ablation_outputs)

    research_seeds = []
    missingness_variance = []
    for feature_name in (
        "dataset_missing_fraction",
        "dataset_missing_values",
        "dataset_missing_per_feature",
        "dataset_missing_per_row",
        "applied_missing_fraction",
        "applied_missing_columns_count",
        "applied_missing_columns_fraction",
        "has_any_missingness",
    ):
        values = [float(record["missingness_features"].get(feature_name, 0.0)) for record in calibration_records]
        if values:
            missingness_variance.append((feature_name, max(values) - min(values)))
    no_missingness_signal = bool(missingness_variance) and all(span <= 1e-12 for _, span in missingness_variance)
    raw_test_nll = raw_baseline["overall_test_metrics"]["nll"]
    score_only_nll = method_outputs["conditional_score_only"]["overall_test_metrics"]["nll"]
    full_conditional_nll = method_outputs["conditional_score_plus_all_missingness"]["overall_test_metrics"]["nll"]
    if no_missingness_signal and abs(full_conditional_nll - score_only_nll) <= 1e-6:
        research_seeds.append({
            "title": "Observed-only benchmark makes missingness-conditional calibration unidentifiable",
            "summary": "All discovered missingness summary features are constant at zero across the pooled calibration data, so the proposed missingness-conditional calibrator collapses to the score-only ablation.",
            "seed_type": "broken_assumption",
            "trigger": {
                "all_missingness_feature_spans": {name: span for name, span in missingness_variance},
                "score_only_test_nll": score_only_nll,
                "full_conditional_test_nll": full_conditional_nll,
            },
            "follow_up_questions": [
                "Can the benchmark be regenerated with explicit missing-data regimes so conditional calibration is identifiable?",
                "Do row-level missingness indicators change calibration quality once missingness is non-zero?",
                "Is dataset-shift metadata a better conditioning signal than missingness summaries for observed-only runs?"
            ],
            "tags": ["calibration", "missingness", "benchmark-design", "negative-result"],
            "confidence": 0.93,
            "evidence_paths": [
                "calibration_metrics.json",
                "../task_01/datasets/manifest.json",
                "../task_02/baseline_metrics.json",
            ],
        })
    if raw_test_nll is not None and method_outputs["temperature_scaling"]["overall_test_metrics"]["nll"] is not None:
        temp_nll = method_outputs["temperature_scaling"]["overall_test_metrics"]["nll"]
        calib_nll = method_outputs["temperature_scaling"]["overall_calibration_metrics"]["nll"]
        if temp_nll > raw_test_nll + 0.01 and calib_nll < raw_baseline["overall_calibration_metrics"]["nll"] - 0.005:
            research_seeds.append({
                "title": "Pooled temperature scaling improves calibration split but hurts pooled test NLL",
                "summary": "A single temperature tuned on pooled validation predictions reduces calibration-split NLL but degrades pooled test NLL, suggesting cross-dataset over-regularization or split mismatch.",
                "seed_type": "negative_result",
                "trigger": {
                    "raw_test_nll": raw_test_nll,
                    "temperature_test_nll": temp_nll,
                    "raw_calibration_nll": raw_baseline["overall_calibration_metrics"]["nll"],
                    "temperature_calibration_nll": calib_nll,
                },
                "follow_up_questions": [
                    "Does fitting one temperature per dataset remove the pooled degradation?",
                    "Which datasets dominate the pooled optimum?",
                    "Does weighting datasets equally rather than rows equally change the result?"
                ],
                "tags": ["temperature-scaling", "cross-dataset", "negative-result"],
                "confidence": 0.68,
                "evidence_paths": ["calibration_metrics.json"],
            })

    results = {
        "status": "success",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(task_dir),
        "inputs": {
            "task01_manifest": str(task01_dir / "datasets" / "manifest.json"),
            "baseline_metrics": str(task02_dir / "baseline_metrics.json"),
            "raw_prediction_dir": str(task02_dir / "raw_prediction_files"),
            "per_dataset_summary_csv": str(task02_dir / "per_dataset_summary.csv"),
        },
        "outputs": {
            "results_json": "results.json",
            "calibration_metrics_json": "calibration_metrics.json",
            "ablation_outputs_json": "ablation_outputs.json",
            "calibrated_prediction_files": "calibrated_prediction_files",
        },
        "data_summary": {
            "n_total_rows": len(all_records),
            "n_calibration_rows": len(calibration_records),
            "n_test_rows": len(test_records),
            "dataset_slugs": sorted({record["dataset_slug"] for record in all_records}),
            "schema_discovery": schema_discovery,
        },
        "methods": {
            "raw_baseline": {
                "overall_calibration_metrics": raw_baseline["overall_calibration_metrics"],
                "overall_test_metrics": raw_baseline["overall_test_metrics"],
            },
            **{
                name: {
                    "method_type": details["method_type"],
                    "overall_calibration_metrics": details["overall_calibration_metrics"],
                    "overall_test_metrics": details["overall_test_metrics"],
                }
                for name, details in method_outputs.items()
            },
        },
        "best_by_test_nll": min(
            [{"method": "raw_baseline", "nll": raw_baseline["overall_test_metrics"]["nll"]}] +
            [{"method": name, "nll": details["overall_test_metrics"]["nll"]} for name, details in method_outputs.items()],
            key=lambda item: item["nll"] if item["nll"] is not None else float("inf"),
        ),
    }
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(task_dir / "research_seed.json", research_seeds[0])
            results["research_seed"] = research_seeds[0]
        else:
            write_json(task_dir / "research_seeds.json", research_seeds)
            results["research_seeds"] = research_seeds
    write_json(results_path, results)
    safe_print("Finished. Wrote results.json, calibration_metrics.json, ablation_outputs.json, and calibrated prediction files.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)