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
import hashlib
import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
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


def ensure_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): ensure_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(ensure_jsonable(obj), indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(ensure_jsonable(row), sort_keys=True) + "\n")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name) for name in fieldnames})


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def iter_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return None


def to_int_label(value: Any) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if float(value) > 0 else 0
    text = str(value).strip().lower()
    return 1 if text in {"1", "true", "yes", "flip", "positive"} else 0


def sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def average(values: Sequence[float]) -> float:
    return sum(values) / max(1, len(values))


def stdev(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    mu = average(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def roc_auc_score_manual(y_true: Sequence[int], y_score: Sequence[float]) -> Optional[float]:
    pos = [s for s, y in zip(y_score, y_true) if y == 1]
    neg = [s for s, y in zip(y_score, y_true) if y == 0]
    if not pos or not neg:
        return None
    wins = 0.0
    total = 0
    for p in pos:
        for n in neg:
            total += 1
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / total if total else None


def average_precision_score_manual(y_true: Sequence[int], y_score: Sequence[float]) -> Optional[float]:
    positives = sum(1 for y in y_true if y == 1)
    if positives == 0:
        return None
    ordered = sorted(zip(y_score, y_true), key=lambda pair: pair[0], reverse=True)
    tp = 0
    fp = 0
    last_recall = 0.0
    ap = 0.0
    for _, label in ordered:
        if label == 1:
            tp += 1
        else:
            fp += 1
        recall = tp / positives
        precision = tp / max(1, tp + fp)
        ap += precision * max(0.0, recall - last_recall)
        last_recall = recall
    return ap


def brier_score(y_true: Sequence[int], y_prob: Sequence[float]) -> Optional[float]:
    if not y_true:
        return None
    return sum((p - y) ** 2 for y, p in zip(y_true, y_prob)) / len(y_true)


def calibration_bins(y_true: Sequence[int], y_prob: Sequence[float], bins: int = 10) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for idx in range(bins):
        left = idx / bins
        right = (idx + 1) / bins
        members: List[Tuple[int, float]] = []
        for y, p in zip(y_true, y_prob):
            in_bin = (p >= left and p < right) or (idx == bins - 1 and p == right)
            if in_bin:
                members.append((y, p))
        if members:
            mean_label = sum(y for y, _ in members) / len(members)
            mean_pred = sum(p for _, p in members) / len(members)
            gap = abs(mean_pred - mean_label)
        else:
            mean_label = None
            mean_pred = None
            gap = None
        output.append(
            {
                "bin_index": idx,
                "bin_left": left,
                "bin_right": right,
                "count": len(members),
                "mean_label": mean_label,
                "mean_prediction": mean_pred,
                "abs_gap": gap,
            }
        )
    return output


def expected_calibration_error(y_true: Sequence[int], y_prob: Sequence[float], bins: int = 10) -> Optional[float]:
    if not y_true:
        return None
    rows = calibration_bins(y_true, y_prob, bins=bins)
    total = len(y_true)
    score = 0.0
    for row in rows:
        if row["count"] and row["abs_gap"] is not None:
            score += (row["count"] / total) * float(row["abs_gap"])
    return score


def accuracy_at_threshold(y_true: Sequence[int], y_prob: Sequence[float], threshold: float = 0.5) -> Optional[float]:
    if not y_true:
        return None
    correct = 0
    for y, p in zip(y_true, y_prob):
        pred = 1 if p >= threshold else 0
        if pred == y:
            correct += 1
    return correct / len(y_true)


def summarize_metrics(y_true: Sequence[int], y_prob: Sequence[float]) -> Dict[str, Any]:
    positive_rate = (sum(y_true) / len(y_true)) if y_true else None
    return {
        "n": len(y_true),
        "positive_rate": positive_rate,
        "mean_predicted_probability": (sum(y_prob) / len(y_prob)) if y_prob else None,
        "accuracy_at_0p5": accuracy_at_threshold(y_true, y_prob, 0.5),
        "auroc": roc_auc_score_manual(y_true, y_prob),
        "auprc": average_precision_score_manual(y_true, y_prob),
        "brier": brier_score(y_true, y_prob),
        "ece": expected_calibration_error(y_true, y_prob, bins=10),
        "calibration_bins": calibration_bins(y_true, y_prob, bins=10),
    }


class Standardizer:
    def __init__(self, names: Sequence[str]) -> None:
        self.names = list(names)
        self.means: Dict[str, float] = {}
        self.stds: Dict[str, float] = {}

    def fit(self, rows: Sequence[Dict[str, Any]]) -> None:
        for name in self.names:
            values = [float(row.get(name, 0.0) or 0.0) for row in rows]
            mu = average(values) if values else 0.0
            sigma = stdev(values) if values else 1.0
            if sigma <= 1e-12:
                sigma = 1.0
            self.means[name] = mu
            self.stds[name] = sigma

    def transform_value(self, name: str, value: Any) -> float:
        raw = float(value or 0.0)
        return (raw - self.means[name]) / self.stds[name]


class FeatureEncoder:
    def __init__(self, numeric_features: Sequence[str], categorical_features: Sequence[str]) -> None:
        self.numeric_features = list(numeric_features)
        self.categorical_features = list(categorical_features)
        self.standardizer = Standardizer(self.numeric_features)
        self.category_maps: Dict[str, List[str]] = {}
        self.feature_names: List[str] = []

    def fit(self, rows: Sequence[Dict[str, Any]]) -> None:
        self.standardizer.fit(rows)
        for name in self.categorical_features:
            seen = sorted({str(row.get(name, "__MISSING__")) for row in rows})
            self.category_maps[name] = seen
        feature_names = ["bias"]
        feature_names.extend(self.numeric_features)
        for name in self.categorical_features:
            for category in self.category_maps.get(name, []):
                feature_names.append(f"{name}={category}")
        self.feature_names = feature_names

    def transform_row(self, row: Dict[str, Any]) -> List[float]:
        values = [1.0]
        for name in self.numeric_features:
            values.append(self.standardizer.transform_value(name, row.get(name, 0.0)))
        for name in self.categorical_features:
            current = str(row.get(name, "__MISSING__"))
            categories = self.category_maps.get(name, [])
            for category in categories:
                values.append(1.0 if current == category else 0.0)
        return values

    def transform(self, rows: Sequence[Dict[str, Any]]) -> List[List[float]]:
        return [self.transform_row(row) for row in rows]


class LogisticRegressionGD:
    def __init__(self, l2: float = 0.1, epochs: int = 800, lr: float = 0.05) -> None:
        self.l2 = l2
        self.epochs = epochs
        self.lr = lr
        self.weights: List[float] = []

    def fit(self, x_rows: Sequence[List[float]], y_true: Sequence[int]) -> None:
        if not x_rows:
            self.weights = []
            return
        dim = len(x_rows[0])
        self.weights = [0.0] * dim
        n = len(x_rows)
        for _ in range(self.epochs):
            grads = [0.0] * dim
            for x, y in zip(x_rows, y_true):
                z = sum(w * xv for w, xv in zip(self.weights, x))
                p = sigmoid(z)
                error = p - y
                for j, xv in enumerate(x):
                    grads[j] += error * xv
            for j in range(dim):
                grads[j] /= n
                if j > 0 and self.l2 > 0.0:
                    grads[j] += self.l2 * self.weights[j]
                self.weights[j] -= self.lr * grads[j]

    def predict_proba(self, x_rows: Sequence[List[float]]) -> List[float]:
        if not self.weights:
            return [0.5 for _ in x_rows]
        probs = []
        for x in x_rows:
            z = sum(w * xv for w, xv in zip(self.weights, x))
            probs.append(sigmoid(z))
        return probs


def first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def group_hash(text: str, seed: int) -> int:
    payload = f"{seed}::{text}".encode("utf-8")
    return int(hashlib.md5(payload).hexdigest(), 16)


def assign_outer_fold(group_id: str, n_folds: int, seed: int) -> int:
    return group_hash(group_id, seed) % n_folds


def assign_inner_bucket(group_id: str, seed: int) -> int:
    return group_hash(group_id, seed + 100003) % 5


def build_split_manifest(groups: Sequence[str], n_folds: int, seed: int) -> List[Dict[str, Any]]:
    manifest: List[Dict[str, Any]] = []
    for fold in range(n_folds):
        for group_id in groups:
            outer = assign_outer_fold(group_id, n_folds, seed)
            if outer == fold:
                split = "test"
            else:
                split = "validation" if assign_inner_bucket(group_id, seed + fold) == 0 else "train"
            manifest.append({"fold": fold, "group_id": group_id, "split": split})
    return manifest


def choose_rate(train_rows: Sequence[Dict[str, Any]], key: str, value: str) -> Tuple[int, int]:
    positives = 0
    total = 0
    for row in train_rows:
        if str(row.get(key)) == value:
            total += 1
            positives += int(row["flip"])
    return positives, total


def smoothed_rate(positives: int, total: int, prior: float, strength: float = 5.0) -> float:
    return (positives + strength * prior) / (total + strength) if total + strength > 0 else prior


def fit_rate_tables(train_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    global_rate = sum(int(row["flip"]) for row in train_rows) / max(1, len(train_rows))
    family_counts: Dict[str, List[int]] = {}
    template_counts: Dict[str, List[int]] = {}
    for row in train_rows:
        family = str(row["perturbation_family"])
        template = str(row["perturbation_id"])
        family_counts.setdefault(family, [0, 0])
        template_counts.setdefault(template, [0, 0])
        family_counts[family][0] += int(row["flip"])
        family_counts[family][1] += 1
        template_counts[template][0] += int(row["flip"])
        template_counts[template][1] += 1
    return {
        "global_rate": global_rate,
        "family_counts": family_counts,
        "template_counts": template_counts,
    }


def predict_rate_baseline(model: Dict[str, Any], rows: Sequence[Dict[str, Any]]) -> List[float]:
    global_rate = float(model["global_rate"])
    family_counts = model["family_counts"]
    template_counts = model["template_counts"]
    probs: List[float] = []
    for row in rows:
        family = str(row["perturbation_family"])
        template = str(row["perturbation_id"])
        if template in template_counts:
            family_prior = global_rate
            if family in family_counts and family_counts[family][1] > 0:
                family_prior = family_counts[family][0] / family_counts[family][1]
            pos, total = template_counts[template]
            probs.append(smoothed_rate(pos, total, family_prior, strength=5.0))
        elif family in family_counts:
            pos, total = family_counts[family]
            probs.append(smoothed_rate(pos, total, global_rate, strength=5.0))
        else:
            probs.append(global_rate)
    return probs


def train_logistic_model(
    train_rows: Sequence[Dict[str, Any]],
    val_rows: Sequence[Dict[str, Any]],
    numeric_features: Sequence[str],
    categorical_features: Sequence[str],
) -> Dict[str, Any]:
    encoder = FeatureEncoder(numeric_features=numeric_features, categorical_features=categorical_features)
    encoder.fit(train_rows)
    x_train = encoder.transform(train_rows)
    y_train = [int(row["flip"]) for row in train_rows]
    x_val = encoder.transform(val_rows)
    y_val = [int(row["flip"]) for row in val_rows]
    best: Optional[Dict[str, Any]] = None
    for l2 in [0.0, 0.001, 0.01, 0.1, 0.5]:
        model = LogisticRegressionGD(l2=l2, epochs=900, lr=0.05)
        model.fit(x_train, y_train)
        val_prob = model.predict_proba(x_val)
        metric = average_precision_score_manual(y_val, val_prob)
        score = -1.0 if metric is None else metric
        candidate = {
            "model": model,
            "l2": l2,
            "val_auprc": metric,
            "score": score,
        }
        if best is None or candidate["score"] > best["score"]:
            best = candidate
    assert best is not None
    return {
        "encoder": encoder,
        "model": best["model"],
        "selected_l2": best["l2"],
        "validation_auprc": best["val_auprc"],
        "feature_names": encoder.feature_names,
        "numeric_features": list(numeric_features),
        "categorical_features": list(categorical_features),
    }


def predict_logistic_model(bundle: Dict[str, Any], rows: Sequence[Dict[str, Any]]) -> List[float]:
    encoder = bundle["encoder"]
    model = bundle["model"]
    x_rows = encoder.transform(rows)
    return model.predict_proba(x_rows)


def build_aspect_feature_map(normalized_path: Path) -> Tuple[Dict[str, Dict[str, float]], List[str]]:
    aspect_rows: Dict[str, Dict[str, float]] = {}
    discovered_aspect_columns: Optional[List[str]] = None
    for row in iter_jsonl(normalized_path):
        if discovered_aspect_columns is None:
            discovered_aspect_columns = sorted(
                [
                    key
                    for key in row.keys()
                    if key.startswith("aspect_") and key not in {"aspect_main_review", "aspect_review", "aspect_title", "aspect_summary_of_the_paper", "aspect_summary_of_the_review"}
                ]
            )
        paper_id = str(row.get("paper_id", "")).strip()
        if not paper_id:
            continue
        values: List[float] = []
        for key in discovered_aspect_columns or []:
            value = to_float(row.get(key))
            if value is not None:
                values.append(value)
        if values:
            stats = {
                "aspect_score_mean": average(values),
                "aspect_score_std": stdev(values),
                "aspect_score_min": min(values),
                "aspect_score_max": max(values),
                "aspect_score_range": max(values) - min(values),
                "aspect_score_nonnull": float(len(values)),
            }
        else:
            stats = {
                "aspect_score_mean": 0.0,
                "aspect_score_std": 0.0,
                "aspect_score_min": 0.0,
                "aspect_score_max": 0.0,
                "aspect_score_range": 0.0,
                "aspect_score_nonnull": 0.0,
            }
        aspect_rows[paper_id] = stats
    return aspect_rows, (discovered_aspect_columns or [])


def load_dataset(root: Path) -> Dict[str, Any]:
    task_dir = root
    exp_dir = task_dir.parent
    replay_path = first_existing(
        [
            exp_dir / "task_04" / "replay_results.csv",
            task_dir / "replay_results.csv",
        ]
    )
    threshold_path = first_existing(
        [
            exp_dir / "task_01" / "threshold_metadata.json",
            task_dir / "threshold_metadata.json",
        ]
    )
    normalized_path = first_existing(
        [
            exp_dir / "task_01" / "normalized_all.jsonl",
            task_dir / "normalized_all.jsonl",
        ]
    )
    prior_artifact_path = first_existing(
        [
            exp_dir / "task_05" / "boundary_logistic_artifact.json",
            task_dir / "boundary_logistic_artifact.json",
        ]
    )
    missing = [name for name, path in [("replay_results", replay_path), ("threshold_metadata", threshold_path), ("normalized_all", normalized_path)] if path is None]
    if missing:
        raise FileNotFoundError(f"Missing required artifacts: {', '.join(missing)}")

    replay_rows = read_csv(replay_path)
    threshold_metadata = read_json(threshold_path)
    aspect_map, aspect_columns = build_aspect_feature_map(normalized_path)
    prior_artifact = read_json(prior_artifact_path) if prior_artifact_path is not None else None

    source_columns = list(replay_rows[0].keys()) if replay_rows else []
    disallowed_columns_present = [
        col
        for col in source_columns
        if col in {"perturbed_score", "score_delta", "perturbed_decision", "flip_label"}
    ]
    safe_print("Loaded replay rows:", len(replay_rows))
    safe_print("Replay schema columns:", source_columns)
    safe_print("Disallowed outcome-derived columns present but excluded from features:", disallowed_columns_present)

    threshold = to_float(threshold_metadata.get("threshold"))
    if threshold is None:
        raise ValueError("Threshold metadata does not contain a valid numeric threshold.")

    dataset_rows: List[Dict[str, Any]] = []
    for row in replay_rows:
        paper_id = str(row.get("paper_id", "")).strip()
        if not paper_id:
            continue
        canonical_margin = to_float(row.get("canonical_margin"))
        perturbation_magnitude = to_float(row.get("perturbation_magnitude"))
        if canonical_margin is None:
            canonical_score = to_float(row.get("canonical_score"))
            canonical_margin = canonical_score - threshold if canonical_score is not None else None
        if canonical_margin is None:
            continue
        features = aspect_map.get(paper_id, {})
        dataset_row: Dict[str, Any] = {
            "paper_id": paper_id,
            "group_id": paper_id,
            "perturbation_id": str(row.get("perturbation_id", "")),
            "perturbation_family": str(row.get("perturbation_family", "")),
            "canonical_replay": 1 if str(row.get("perturbation_id", "")).strip().lower() == "canonical" else 0,
            "flip": to_int_label(row.get("flip_label")),
            "signed_margin": canonical_margin,
            "abs_margin": abs(canonical_margin),
            "perturbation_magnitude": perturbation_magnitude or 0.0,
            "threshold": threshold,
        }
        for key, value in features.items():
            dataset_row[key] = float(value)
        dataset_rows.append(dataset_row)

    if not dataset_rows:
        raise ValueError("No usable replay rows were loaded after schema validation.")

    return {
        "rows": dataset_rows,
        "replay_path": replay_path,
        "threshold_path": threshold_path,
        "normalized_path": normalized_path,
        "threshold_metadata": threshold_metadata,
        "aspect_columns": aspect_columns,
        "prior_artifact": prior_artifact,
        "source_columns": source_columns,
        "disallowed_columns_present": disallowed_columns_present,
    }


def evaluate_models(dataset_rows: Sequence[Dict[str, Any]], n_folds: int, seed: int) -> Dict[str, Any]:
    group_ids = sorted({str(row["group_id"]) for row in dataset_rows})
    split_manifest = build_split_manifest(group_ids, n_folds=n_folds, seed=seed)
    membership_lookup = {(row["fold"], row["group_id"]): row["split"] for row in split_manifest}

    model_specs = [
        {
            "name": "original_boundary_logistic",
            "kind": "logistic",
            "numeric_features": [
                "abs_margin",
                "perturbation_magnitude",
                "aspect_score_mean",
                "aspect_score_std",
                "aspect_score_min",
                "aspect_score_max",
                "aspect_score_range",
                "aspect_score_nonnull",
            ],
            "categorical_features": [],
        },
        {
            "name": "margin_only_logistic",
            "kind": "logistic",
            "numeric_features": ["abs_margin"],
            "categorical_features": [],
        },
        {
            "name": "family_template_rate",
            "kind": "rate",
            "numeric_features": [],
            "categorical_features": ["perturbation_family", "perturbation_id"],
        },
        {
            "name": "family_plus_margin_logistic",
            "kind": "logistic",
            "numeric_features": ["abs_margin"],
            "categorical_features": ["perturbation_family"],
        },
    ]

    predictions: List[Dict[str, Any]] = []
    training_audit: List[Dict[str, Any]] = []
    metric_summary: Dict[str, Any] = {}
    canonical_excluded_rows: List[Dict[str, Any]] = []

    for fold in range(n_folds):
        safe_print(f"Evaluating fold {fold + 1}/{n_folds}")
        train_rows = [row for row in dataset_rows if membership_lookup[(fold, str(row["group_id"]))] == "train"]
        val_rows = [row for row in dataset_rows if membership_lookup[(fold, str(row["group_id"]))] == "validation"]
        test_rows = [row for row in dataset_rows if membership_lookup[(fold, str(row["group_id"]))] == "test"]
        if not train_rows or not val_rows or not test_rows:
            raise ValueError(f"Fold {fold} produced an empty split: train={len(train_rows)} val={len(val_rows)} test={len(test_rows)}")

        for spec in model_specs:
            model_name = spec["name"]
            safe_print(f"  fitting {model_name}")
            if spec["kind"] == "rate":
                fitted = fit_rate_tables(train_rows)
                val_prob = predict_rate_baseline(fitted, val_rows)
                test_prob = predict_rate_baseline(fitted, test_rows)
                training_audit.append(
                    {
                        "fold": fold,
                        "model": model_name,
                        "kind": spec["kind"],
                        "global_train_flip_rate": fitted["global_rate"],
                        "validation_auprc": average_precision_score_manual([int(r["flip"]) for r in val_rows], val_prob),
                        "feature_names": ["perturbation_family", "perturbation_id"],
                    }
                )
            else:
                fitted = train_logistic_model(
                    train_rows=train_rows,
                    val_rows=val_rows,
                    numeric_features=spec["numeric_features"],
                    categorical_features=spec["categorical_features"],
                )
                test_prob = predict_logistic_model(fitted, test_rows)
                training_audit.append(
                    {
                        "fold": fold,
                        "model": model_name,
                        "kind": spec["kind"],
                        "selected_l2": fitted["selected_l2"],
                        "validation_auprc": fitted["validation_auprc"],
                        "feature_names": fitted["feature_names"],
                        "numeric_features": fitted["numeric_features"],
                        "categorical_features": fitted["categorical_features"],
                    }
                )

            for row, prob in zip(test_rows, test_prob):
                pred_row = {
                    "fold": fold,
                    "split": "test",
                    "model": model_name,
                    "group_id": row["group_id"],
                    "paper_id": row["paper_id"],
                    "perturbation_id": row["perturbation_id"],
                    "perturbation_family": row["perturbation_family"],
                    "canonical_replay": row["canonical_replay"],
                    "true_flip_label": row["flip"],
                    "predicted_probability": prob,
                    "signed_margin": row["signed_margin"],
                    "abs_margin": row["abs_margin"],
                    "perturbation_magnitude": row["perturbation_magnitude"],
                }
                predictions.append(pred_row)
                if row["canonical_replay"] == 0:
                    canonical_excluded_rows.append(pred_row)

    model_names = [spec["name"] for spec in model_specs]
    for model_name in model_names:
        model_preds = [row for row in predictions if row["model"] == model_name]
        y_true = [int(row["true_flip_label"]) for row in model_preds]
        y_prob = [float(row["predicted_probability"]) for row in model_preds]
        overall = summarize_metrics(y_true, y_prob)
        folds: List[Dict[str, Any]] = []
        for fold in range(n_folds):
            fold_preds = [row for row in model_preds if int(row["fold"]) == fold]
            fold_y = [int(row["true_flip_label"]) for row in fold_preds]
            fold_p = [float(row["predicted_probability"]) for row in fold_preds]
            metrics = summarize_metrics(fold_y, fold_p)
            metrics["fold"] = fold
            folds.append(metrics)
        canon_preds = [row for row in canonical_excluded_rows if row["model"] == model_name]
        canon_y = [int(row["true_flip_label"]) for row in canon_preds]
        canon_p = [float(row["predicted_probability"]) for row in canon_preds]
        metric_summary[model_name] = {
            "overall": overall,
            "folds": folds,
            "canonical_excluded_overall": summarize_metrics(canon_y, canon_p),
        }

    metric_rows: List[Dict[str, Any]] = []
    for model_name, payload in metric_summary.items():
        overall_row = {"model": model_name, "condition": "overall"}
        overall_row.update({k: v for k, v in payload["overall"].items() if k != "calibration_bins"})
        metric_rows.append(overall_row)
        canon_row = {"model": model_name, "condition": "canonical_excluded"}
        canon_row.update({k: v for k, v in payload["canonical_excluded_overall"].items() if k != "calibration_bins"})
        metric_rows.append(canon_row)
        for fold_metrics in payload["folds"]:
            fold_row = {"model": model_name, "condition": f"fold_{fold_metrics['fold']}"}
            fold_row.update({k: v for k, v in fold_metrics.items() if k not in {"calibration_bins", "fold"}})
            metric_rows.append(fold_row)

    return {
        "split_manifest": split_manifest,
        "predictions": predictions,
        "metric_summary": metric_summary,
        "metric_rows": metric_rows,
        "training_audit": training_audit,
    }


def maybe_generate_research_seed(metric_summary: Dict[str, Any], prediction_rows: Sequence[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    seeds: List[Dict[str, Any]] = []
    boundary = metric_summary.get("original_boundary_logistic", {}).get("overall", {})
    family = metric_summary.get("family_template_rate", {}).get("overall", {})
    margin = metric_summary.get("margin_only_logistic", {}).get("overall", {})
    boundary_auprc = boundary.get("auprc")
    family_auprc = family.get("auprc")
    margin_auprc = margin.get("auprc")

    if isinstance(boundary_auprc, float) and isinstance(family_auprc, float) and family_auprc > boundary_auprc + 0.03:
        seeds.append(
            {
                "title": "Template identity beats boundary-only features under leakage-free grouping",
                "summary": "The perturbation family/template baseline outperformed the original boundary logistic by a meaningful AUPRC margin under grouped held-out evaluation, suggesting that instability depends strongly on perturbation type rather than only boundary proximity.",
                "seed_type": "negative_result",
                "trigger": {
                    "original_boundary_logistic_auprc": boundary_auprc,
                    "family_template_rate_auprc": family_auprc,
                },
                "follow_up_questions": [
                    "Does template-conditioned calibration generalize across venues or years?",
                    "Are specific perturbation templates intrinsically high-risk regardless of margin?",
                    "Would a hierarchical Bayesian family-template model dominate simple boundary models more broadly?",
                ],
                "tags": ["boundary-instability", "perturbation-template", "grouped-evaluation", "auditing"],
                "confidence": 0.79,
                "evidence_paths": ["metric_summary.json", "prediction_table.csv", "canonical_excluded_metrics.csv"],
            }
        )

    if isinstance(boundary_auprc, float) and isinstance(margin_auprc, float) and margin_auprc >= boundary_auprc - 0.01:
        seeds.append(
            {
                "title": "Original boundary logistic adds little beyond margin alone",
                "summary": "The original boundary logistic was not materially better than the margin-only logistic after removing leakage pathways, indicating that previously used auxiliary pre-perturbation features may contribute limited incremental signal.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "original_boundary_logistic_auprc": boundary_auprc,
                    "margin_only_logistic_auprc": margin_auprc,
                },
                "follow_up_questions": [
                    "Are aspect-score statistics too noisy or weakly aligned with instability risk?",
                    "Would monotone calibration on margin alone recover most of the useful signal?",
                    "Does performance separation shrink further after excluding canonical replays?",
                ],
                "tags": ["margin", "ablation", "boundary-instability", "review-baseline"],
                "confidence": 0.67,
                "evidence_paths": ["metric_summary.json", "model_cards_and_training_audit.json"],
            }
        )

    return seeds or None


def main() -> int:
    root = Path(__file__).resolve().parent
    results_path = root / "results.json"
    try:
        safe_print("Resolving artifacts from", root)
        loaded = load_dataset(root)
        rows = loaded["rows"]
        safe_print("Prepared evaluation rows:", len(rows))
        safe_print("Unique groups:", len({row['group_id'] for row in rows}))

        evaluation = evaluate_models(rows, n_folds=5, seed=42)

        prediction_rows = evaluation["predictions"]
        split_manifest = evaluation["split_manifest"]
        metric_summary = evaluation["metric_summary"]
        metric_rows = evaluation["metric_rows"]
        training_audit = evaluation["training_audit"]

        write_csv(root / "prediction_table.csv", prediction_rows)
        write_jsonl(root / "prediction_table.jsonl", prediction_rows)
        write_csv(root / "split_manifest.csv", split_manifest)
        write_json(root / "split_manifest.json", {"folds": 5, "memberships": split_manifest})
        write_csv(
            root / "canonical_excluded_metrics.csv",
            [row for row in metric_rows if row.get("condition") == "canonical_excluded"],
        )
        write_csv(root / "metric_summary.csv", metric_rows)
        write_json(root / "metric_summary.json", metric_summary)
        write_json(root / "model_cards_and_training_audit.json", training_audit)

        research_seeds = maybe_generate_research_seed(metric_summary, prediction_rows)
        if research_seeds:
            if len(research_seeds) == 1:
                write_json(root / "research_seed.json", research_seeds[0])
            else:
                write_json(root / "research_seeds.json", research_seeds)

        results = {
            "status": "ok",
            "task": "Leakage-Free Baseline And Protocol Repair",
            "artifacts": {
                "replay_source": loaded["replay_path"],
                "threshold_source": loaded["threshold_path"],
                "normalized_source": loaded["normalized_path"],
                "prediction_table_csv": "prediction_table.csv",
                "prediction_table_jsonl": "prediction_table.jsonl",
                "split_manifest_csv": "split_manifest.csv",
                "split_manifest_json": "split_manifest.json",
                "metric_summary_csv": "metric_summary.csv",
                "metric_summary_json": "metric_summary.json",
                "canonical_excluded_metrics_csv": "canonical_excluded_metrics.csv",
                "training_audit_json": "model_cards_and_training_audit.json",
            },
            "protocol": {
                "split_type": "grouped_5_fold_train_validation_test",
                "group_column": "paper_id",
                "validation_construction": "deterministic grouped hash split from non-test groups",
                "seed": 42,
                "no_outcome_derived_features_used": True,
                "disallowed_columns_present_but_excluded": loaded["disallowed_columns_present"],
            },
            "data_summary": {
                "n_rows": len(rows),
                "n_groups": len({row["group_id"] for row in rows}),
                "n_canonical_replays": sum(int(row["canonical_replay"]) for row in rows),
                "n_noncanonical_replays": sum(1 for row in rows if int(row["canonical_replay"]) == 0),
                "positive_rate": sum(int(row["flip"]) for row in rows) / max(1, len(rows)),
                "source_columns": loaded["source_columns"],
                "derived_aspect_feature_source_columns": loaded["aspect_columns"],
            },
            "threshold_metadata": loaded["threshold_metadata"],
            "prior_boundary_artifact": loaded["prior_artifact"],
            "metrics": metric_summary,
        }
        if research_seeds:
            results["research_seeds"] = research_seeds
        write_json(results_path, results)
        safe_print("Wrote results to", results_path)
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print("Run failed:", type(exc).__name__, str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())