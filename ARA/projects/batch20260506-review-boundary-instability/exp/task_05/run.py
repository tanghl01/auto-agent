from __future__ import annotations

import csv
import json
import math
import os as __ara_os
import pickle
import random
import sys as __ara_sys
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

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


SEED = 42
TARGET_FLIP_FRACTION = 0.80


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        pass


def ensure_jsonable(value: Any) -> Any:
    try:
        import numpy as np  # type: ignore
    except Exception:
        np = None
    if isinstance(value, dict):
        return {str(k): ensure_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [ensure_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if np is not None:
        if isinstance(value, (np.integer,)):
            return int(value)
        if isinstance(value, (np.floating,)):
            value = float(value)
            return None if math.isnan(value) else value
        if isinstance(value, np.ndarray):
            return [ensure_jsonable(v) for v in value.tolist()]
    if isinstance(value, float):
        return None if math.isnan(value) else value
    return value


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(ensure_jsonable(obj), indent=2, sort_keys=True), encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_csv(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(ensure_jsonable(row), sort_keys=True) + "\n")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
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
            writer.writerow({key: row.get(key) for key in fieldnames})


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        value = float(value)
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = float(text)
            return value if math.isfinite(value) else None
        except ValueError:
            return None
    return None


def first_existing_path(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def choose_first_column(columns: Sequence[str], candidates: Sequence[str], contains: Sequence[str] = ()) -> Optional[str]:
    lowered = {col.lower(): col for col in columns}
    for candidate in candidates:
        if candidate in columns:
            return candidate
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    for col in columns:
        low = col.lower()
        if all(piece in low for piece in contains):
            return col
    return None


def sanitize_name(name: str) -> str:
    chars = []
    for ch in name.lower():
        if ch.isalnum():
            chars.append(ch)
        else:
            chars.append("_")
    sanitized = "".join(chars).strip("_")
    while "__" in sanitized:
        sanitized = sanitized.replace("__", "_")
    return sanitized or "artifact"


def rankdata(values: Sequence[float]) -> List[float]:
    pairs = sorted((value, idx) for idx, value in enumerate(values))
    ranks = [0.0] * len(values)
    i = 0
    while i < len(pairs):
        j = i + 1
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + j - 1) / 2.0 + 1.0
        for k in range(i, j):
            ranks[pairs[k][1]] = avg_rank
        i = j
    return ranks


def pearson_corr(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    if len(x) != len(y) or len(x) < 2:
        return None
    mean_x = sum(x) / len(x)
    mean_y = sum(y) / len(y)
    num = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    den_x = math.sqrt(sum((a - mean_x) ** 2 for a in x))
    den_y = math.sqrt(sum((b - mean_y) ** 2 for b in y))
    if den_x <= 0.0 or den_y <= 0.0:
        return None
    return num / (den_x * den_y)


def spearman_corr(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    return pearson_corr(rankdata(list(x)), rankdata(list(y)))


def average_precision_score_manual(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    positives = sum(1 for y in y_true if y == 1)
    if positives == 0:
        return 0.0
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


def roc_auc_score_manual(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    positives = [score for score, y in zip(y_score, y_true) if y == 1]
    negatives = [score for score, y in zip(y_score, y_true) if y == 0]
    if not positives or not negatives:
        return 0.5
    wins = 0.0
    total = 0.0
    for pos in positives:
        for neg in negatives:
            total += 1.0
            if pos > neg:
                wins += 1.0
            elif pos == neg:
                wins += 0.5
    return wins / total if total else 0.5


def brier_score(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    if not y_true:
        return float("nan")
    return sum((float(y) - float(p)) ** 2 for y, p in zip(y_true, y_score)) / len(y_true)


def make_group_folds(groups: Sequence[str], max_splits: int = 5) -> List[Tuple[List[int], List[int]]]:
    unique_groups = []
    seen = set()
    for group in groups:
        if group not in seen:
            seen.add(group)
            unique_groups.append(group)
    n_groups = len(unique_groups)
    if n_groups < 2:
        raise RuntimeError("not_enough_groups_for_cross_validation")
    n_splits = min(max_splits, n_groups)
    if n_splits < 2:
        raise RuntimeError("not_enough_group_splits")
    buckets: List[List[str]] = [[] for _ in range(n_splits)]
    for idx, group in enumerate(unique_groups):
        buckets[idx % n_splits].append(group)
    group_to_fold: Dict[str, int] = {}
    for fold_idx, bucket in enumerate(buckets):
        for group in bucket:
            group_to_fold[group] = fold_idx
    folds: List[Tuple[List[int], List[int]]] = []
    for fold_idx in range(n_splits):
        test_idx = [i for i, group in enumerate(groups) if group_to_fold[group] == fold_idx]
        train_idx = [i for i, group in enumerate(groups) if group_to_fold[group] != fold_idx]
        if train_idx and test_idx:
            folds.append((train_idx, test_idx))
    if len(folds) < 2:
        raise RuntimeError("cross_validation_fold_construction_failed")
    return folds


def load_replay_rows(task04_dir: Path) -> Tuple[List[Dict[str, Any]], Path]:
    path = first_existing_path([task04_dir / "replay_results.jsonl", task04_dir / "replay_results.csv"])
    if path is None:
        raise FileNotFoundError("missing replay results from task_04")
    rows = load_jsonl(path) if path.suffix == ".jsonl" else load_csv(path)
    if not rows:
        raise RuntimeError("empty replay results")
    return rows, path


def load_margin_rows(task03_dir: Path) -> Tuple[List[Dict[str, Any]], Path]:
    path = task03_dir / "per_paper_signed_margin.jsonl"
    if not path.exists():
        raise FileNotFoundError("missing canonical margins from task_03")
    rows = load_jsonl(path)
    if not rows:
        raise RuntimeError("empty canonical margins")
    return rows, path


def load_optional_task01_rows(task01_dir: Path) -> Tuple[List[Dict[str, Any]], Optional[Path]]:
    paths = [
        task01_dir / "normalized_all.jsonl",
        task01_dir / "test.jsonl",
        task01_dir / "validation.jsonl",
        task01_dir / "train.jsonl",
    ]
    for path in paths:
        if path.exists():
            rows = load_jsonl(path)
            if rows:
                return rows, path
    return [], None


def build_optional_aspect_features(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    if not rows:
        return {}
    columns = list(rows[0].keys())
    aspect_columns = [col for col in columns if col.startswith("aspect_")]
    features: Dict[str, Dict[str, float]] = {}
    for row in rows:
        paper_id = row.get("paper_id")
        if not paper_id:
            continue
        values = []
        for col in aspect_columns:
            val = to_float(row.get(col))
            if val is not None:
                values.append(val)
        if not values:
            continue
        mean_val = sum(values) / len(values)
        variance = sum((v - mean_val) ** 2 for v in values) / len(values)
        min_val = min(values)
        max_val = max(values)
        features[str(paper_id)] = {
            "aspect_score_mean": mean_val,
            "aspect_score_std": math.sqrt(max(0.0, variance)),
            "aspect_score_min": min_val,
            "aspect_score_max": max_val,
            "aspect_score_range": max_val - min_val,
            "aspect_score_nonnull": float(len(values)),
        }
    return features


def build_dataset(base_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    task01_dir = base_dir / "exp" / "task_01"
    task03_dir = base_dir / "exp" / "task_03"
    task04_dir = base_dir / "exp" / "task_04"

    replay_rows, replay_path = load_replay_rows(task04_dir)
    margin_rows, margin_path = load_margin_rows(task03_dir)
    optional_task01_rows, optional_task01_path = load_optional_task01_rows(task01_dir)

    replay_columns = list(replay_rows[0].keys())
    margin_columns = list(margin_rows[0].keys())

    replay_margin_col = choose_first_column(replay_columns, ["canonical_margin", "signed_margin", "margin"], contains=("margin",))
    replay_magnitude_col = choose_first_column(replay_columns, ["perturbation_magnitude"], contains=("magnitude",))
    replay_flip_col = choose_first_column(replay_columns, ["flip_label", "flip", "flipped"], contains=("flip",))
    replay_score_delta_col = choose_first_column(replay_columns, ["score_delta"], contains=("score", "delta"))
    replay_score_col = choose_first_column(replay_columns, ["perturbed_score", "score"], contains=("score",))
    replay_template_col = choose_first_column(replay_columns, ["perturbation_id", "template_id"], contains=("perturbation", "id"))
    replay_family_col = choose_first_column(replay_columns, ["perturbation_family", "template_family"], contains=("family",))
    replay_paper_col = choose_first_column(replay_columns, ["paper_id", "forum", "id"])

    margin_paper_col = choose_first_column(margin_columns, ["paper_id", "forum", "id"])
    margin_signed_col = choose_first_column(margin_columns, ["signed_margin", "canonical_margin", "margin"], contains=("margin",))
    margin_score_col = choose_first_column(margin_columns, ["predicted_score", "score"], contains=("score",))
    margin_threshold_col = choose_first_column(margin_columns, ["decision_threshold", "threshold"], contains=("threshold",))
    margin_decision_col = choose_first_column(margin_columns, ["decision"], contains=("decision",))

    required = {
        "replay_paper_col": replay_paper_col,
        "replay_margin_col": replay_margin_col,
        "replay_magnitude_col": replay_magnitude_col,
        "replay_flip_col": replay_flip_col,
        "replay_template_col": replay_template_col,
        "margin_paper_col": margin_paper_col,
        "margin_signed_col": margin_signed_col,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        raise RuntimeError(f"missing required columns: {missing}")

    margin_by_paper: Dict[str, Dict[str, Any]] = {}
    for row in margin_rows:
        paper_id = str(row.get(margin_paper_col))
        if not paper_id:
            continue
        if paper_id not in margin_by_paper:
            margin_by_paper[paper_id] = row

    aspect_features = build_optional_aspect_features(optional_task01_rows)

    dataset: List[Dict[str, Any]] = []
    skipped = 0
    for row in replay_rows:
        paper_id = str(row.get(replay_paper_col))
        if not paper_id:
            skipped += 1
            continue
        margin_row = margin_by_paper.get(paper_id, {})
        signed_margin = to_float(margin_row.get(margin_signed_col))
        if signed_margin is None:
            signed_margin = to_float(row.get(replay_margin_col))
        perturbation_magnitude = to_float(row.get(replay_magnitude_col))
        if signed_margin is None or perturbation_magnitude is None:
            skipped += 1
            continue
        flip_raw = row.get(replay_flip_col)
        if isinstance(flip_raw, str):
            flip = 1 if flip_raw.strip().lower() in {"flip", "flipped", "1", "true", "yes"} else 0
        else:
            flip = 1 if bool(flip_raw) else 0
        threshold = to_float(margin_row.get(margin_threshold_col))
        canonical_score = to_float(margin_row.get(margin_score_col))
        perturbed_score = to_float(row.get(replay_score_col))
        score_delta = to_float(row.get(replay_score_delta_col))
        if score_delta is None and canonical_score is not None and perturbed_score is not None:
            score_delta = perturbed_score - canonical_score
        abs_margin = abs(signed_margin)
        base_record: Dict[str, Any] = {
            "paper_id": paper_id,
            "template_id": str(row.get(replay_template_col)),
            "template_family": str(row.get(replay_family_col) or ""),
            "flip": int(flip),
            "signed_margin": signed_margin,
            "abs_margin": abs_margin,
            "perturbation_magnitude": perturbation_magnitude,
            "canonical_score": canonical_score,
            "perturbed_score": perturbed_score,
            "score_delta": score_delta,
            "decision_threshold": threshold,
            "canonical_decision": margin_row.get(margin_decision_col),
        }
        if paper_id in aspect_features:
            base_record.update(aspect_features[paper_id])
        dataset.append(base_record)

    if not dataset:
        raise RuntimeError("no usable rows after schema-aware merge")

    metadata = {
        "inputs": {
            "task_04_replay": str(replay_path),
            "task_03_margins": str(margin_path),
            "task_01_optional": str(optional_task01_path) if optional_task01_path else None,
        },
        "schema": {
            "replay_columns": replay_columns,
            "margin_columns": margin_columns,
            "resolved_columns": {
                "replay_paper_col": replay_paper_col,
                "replay_margin_col": replay_margin_col,
                "replay_magnitude_col": replay_magnitude_col,
                "replay_flip_col": replay_flip_col,
                "replay_score_delta_col": replay_score_delta_col,
                "replay_score_col": replay_score_col,
                "replay_template_col": replay_template_col,
                "replay_family_col": replay_family_col,
                "margin_paper_col": margin_paper_col,
                "margin_signed_col": margin_signed_col,
                "margin_score_col": margin_score_col,
                "margin_threshold_col": margin_threshold_col,
                "margin_decision_col": margin_decision_col,
            },
        },
        "row_counts": {
            "replay_rows": len(replay_rows),
            "margin_rows": len(margin_rows),
            "task01_optional_rows": len(optional_task01_rows),
            "usable_rows": len(dataset),
            "skipped_rows": skipped,
        },
    }
    return dataset, metadata


def choose_group_key(rows: Sequence[Dict[str, Any]]) -> str:
    paper_groups = len({row["paper_id"] for row in rows if row.get("paper_id")})
    template_groups = len({row["template_id"] for row in rows if row.get("template_id")})
    if paper_groups >= 3:
        return "paper_id"
    if template_groups >= 3:
        return "template_id"
    raise RuntimeError("not enough groups for grouped cross-validation")


def get_optional_feature_names(rows: Sequence[Dict[str, Any]]) -> List[str]:
    candidates = [
        "aspect_score_mean",
        "aspect_score_std",
        "aspect_score_min",
        "aspect_score_max",
        "aspect_score_range",
        "aspect_score_nonnull",
    ]
    names = []
    for name in candidates:
        if any(to_float(row.get(name)) is not None for row in rows):
            names.append(name)
    return names


def extract_matrix(rows: Sequence[Dict[str, Any]], feature_names: Sequence[str]):
    import numpy as np  # type: ignore

    matrix = []
    for row in rows:
        values = []
        for feature in feature_names:
            val = to_float(row.get(feature))
            values.append(0.0 if val is None else float(val))
        matrix.append(values)
    return np.asarray(matrix, dtype=float)


def fit_column_means(rows: Sequence[Dict[str, Any]], feature_names: Sequence[str]) -> Dict[str, float]:
    means = {}
    for feature in feature_names:
        vals = [to_float(row.get(feature)) for row in rows]
        numeric = [float(v) for v in vals if v is not None]
        means[feature] = sum(numeric) / len(numeric) if numeric else 0.0
    return means


def add_piecewise_features(matrix, feature_names: Sequence[str]):
    import numpy as np  # type: ignore

    abs_idx = feature_names.index("abs_margin")
    mag_idx = feature_names.index("perturbation_magnitude")
    abs_values = matrix[:, abs_idx]
    mag_values = matrix[:, mag_idx]
    max_abs = float(np.max(abs_values)) if len(abs_values) else 1.0
    knots = [0.01, 0.025, 0.05, 0.10]
    hinge_columns = []
    for knot in knots:
        hinge_columns.append(np.maximum(0.0, knot - abs_values))
    hinge_columns.append(abs_values * mag_values)
    hinge_columns.append(np.maximum(0.0, 0.05 - abs_values) * mag_values)
    extra = np.vstack(hinge_columns).T if hinge_columns else np.zeros((matrix.shape[0], 0))
    combined = np.concatenate([matrix, extra], axis=1)
    extra_names = [f"hinge_lt_{str(knot).replace('.', 'p')}" for knot in knots] + [
        "abs_margin_x_magnitude",
        "boundary_band_x_magnitude",
    ]
    return combined, list(feature_names) + extra_names, {"max_abs_margin_observed": max_abs, "knots": knots}


def maybe_add_group_one_hot(train_rows: Sequence[Dict[str, Any]], test_rows: Sequence[Dict[str, Any]], base_feature_names: Sequence[str], group_key: str):
    import numpy as np  # type: ignore

    allowed_keys = ["template_id", "template_family"]
    if group_key not in allowed_keys:
        return None
    train_groups = [str(row.get(group_key) or "") for row in train_rows]
    unique_groups = sorted({group for group in train_groups if group})
    if len(unique_groups) < 2 or len(unique_groups) > 50:
        return None
    mapping = {group: idx for idx, group in enumerate(unique_groups)}

    def encode(rows: Sequence[Dict[str, Any]]):
        base = extract_matrix(rows, base_feature_names)
        extra = np.zeros((len(rows), len(unique_groups)), dtype=float)
        for row_idx, row in enumerate(rows):
            group = str(row.get(group_key) or "")
            if group in mapping:
                extra[row_idx, mapping[group]] = 1.0
        names = list(base_feature_names) + [f"{group_key}__{sanitize_name(group)}" for group in unique_groups]
        return np.concatenate([base, extra], axis=1), names

    train_matrix, names = encode(train_rows)
    test_matrix, _ = encode(test_rows)
    return train_matrix, test_matrix, names, {"group_key": group_key, "n_group_dummies": len(unique_groups)}


def fit_logistic(train_x, train_y, random_state: int):
    from sklearn.linear_model import LogisticRegression  # type: ignore

    model = LogisticRegression(
        solver="lbfgs",
        max_iter=2000,
        class_weight="balanced",
        random_state=random_state,
    )
    model.fit(train_x, train_y)
    return model


def predict_proba_binary(model, x):
    probs = model.predict_proba(x)
    return [float(row[1]) for row in probs]


def evaluate_predictions(y_true: Sequence[int], y_score: Sequence[float]) -> Dict[str, float]:
    y_true_list = [int(y) for y in y_true]
    y_score_list = [float(p) for p in y_score]
    mean_prob = sum(y_score_list) / len(y_score_list) if y_score_list else 0.0
    predicted_labels = [1 if p >= 0.5 else 0 for p in y_score_list]
    accuracy = sum(int(y == pred) for y, pred in zip(y_true_list, predicted_labels)) / max(1, len(y_true_list))
    return {
        "n": len(y_true_list),
        "positive_rate": sum(y_true_list) / max(1, len(y_true_list)),
        "mean_predicted_probability": mean_prob,
        "auroc": roc_auc_score_manual(y_true_list, y_score_list),
        "auprc": average_precision_score_manual(y_true_list, y_score_list),
        "brier": brier_score(y_true_list, y_score_list),
        "accuracy_at_0p5": accuracy,
    }


def fit_and_predict_model(model_name: str, train_rows: Sequence[Dict[str, Any]], test_rows: Sequence[Dict[str, Any]], optional_features: Sequence[str], group_key: str, seed_offset: int):
    import numpy as np  # type: ignore

    train_y = np.asarray([int(row["flip"]) for row in train_rows], dtype=int)
    base_feature_names = ["abs_margin", "perturbation_magnitude"] + list(optional_features)
    score_only_feature_names = ["canonical_score", "perturbation_magnitude"] + list(optional_features)

    if model_name == "uniform_instability":
        mean_rate = float(np.mean(train_y)) if len(train_y) else 0.0
        return {
            "probs": [mean_rate for _ in test_rows],
            "artifact": {"model_type": model_name, "train_flip_rate": mean_rate},
        }

    if model_name == "random_ranking":
        rng = random.Random(SEED + seed_offset)
        return {
            "probs": [rng.random() for _ in test_rows],
            "artifact": {"model_type": model_name, "seed": SEED + seed_offset},
        }

    if model_name == "linear_score_only":
        train_x = extract_matrix(train_rows, score_only_feature_names)
        test_x = extract_matrix(test_rows, score_only_feature_names)
        model = fit_logistic(train_x, train_y, SEED + seed_offset)
        return {
            "probs": predict_proba_binary(model, test_x),
            "artifact": {
                "model_type": model_name,
                "feature_names": score_only_feature_names,
                "intercept": model.intercept_.tolist(),
                "coef": model.coef_.tolist(),
                "model": model,
            },
        }

    if model_name == "boundary_logistic":
        train_x = extract_matrix(train_rows, base_feature_names)
        test_x = extract_matrix(test_rows, base_feature_names)
        model = fit_logistic(train_x, train_y, SEED + seed_offset)
        return {
            "probs": predict_proba_binary(model, test_x),
            "artifact": {
                "model_type": model_name,
                "feature_names": base_feature_names,
                "intercept": model.intercept_.tolist(),
                "coef": model.coef_.tolist(),
                "model": model,
            },
        }

    if model_name == "boundary_piecewise_logistic":
        train_x_base = extract_matrix(train_rows, base_feature_names)
        test_x_base = extract_matrix(test_rows, base_feature_names)
        train_x, expanded_feature_names, transform_meta = add_piecewise_features(train_x_base, base_feature_names)
        test_x, _, _ = add_piecewise_features(test_x_base, base_feature_names)
        model = fit_logistic(train_x, train_y, SEED + seed_offset)
        return {
            "probs": predict_proba_binary(model, test_x),
            "artifact": {
                "model_type": model_name,
                "feature_names": expanded_feature_names,
                "transform_meta": transform_meta,
                "intercept": model.intercept_.tolist(),
                "coef": model.coef_.tolist(),
                "model": model,
            },
        }

    if model_name == "boundary_group_intercept":
        encoded = maybe_add_group_one_hot(train_rows, test_rows, base_feature_names, group_key)
        if encoded is None:
            return None
        train_x, test_x, feature_names, transform_meta = encoded
        model = fit_logistic(train_x, train_y, SEED + seed_offset)
        return {
            "probs": predict_proba_binary(model, test_x),
            "artifact": {
                "model_type": model_name,
                "feature_names": feature_names,
                "transform_meta": transform_meta,
                "intercept": model.intercept_.tolist(),
                "coef": model.coef_.tolist(),
                "model": model,
            },
        }

    raise RuntimeError(f"unknown_model_name: {model_name}")


def cross_validate(rows: Sequence[Dict[str, Any]], group_key: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    optional_features = get_optional_feature_names(rows)
    groups = [str(row[group_key]) for row in rows]
    folds = make_group_folds(groups, max_splits=5)
    model_names = [
        "uniform_instability",
        "random_ranking",
        "linear_score_only",
        "boundary_logistic",
        "boundary_piecewise_logistic",
    ]
    group_intercept_possible = group_key in {"template_id", "template_family"} and len({row[group_key] for row in rows}) >= 2
    if group_intercept_possible:
        model_names.append("boundary_group_intercept")

    predictions: List[Dict[str, Any]] = []
    per_fold_summary: Dict[str, List[Dict[str, Any]]] = {name: [] for name in model_names}

    for fold_idx, (train_idx, test_idx) in enumerate(folds):
        safe_print(f"cross-validation fold {fold_idx + 1}/{len(folds)}")
        train_rows = [rows[i] for i in train_idx]
        test_rows = [rows[i] for i in test_idx]
        test_y = [int(row["flip"]) for row in test_rows]
        for model_pos, model_name in enumerate(model_names):
            fitted = fit_and_predict_model(model_name, train_rows, test_rows, optional_features, group_key, seed_offset=1000 * fold_idx + model_pos)
            if fitted is None:
                continue
            probs = [min(1.0, max(0.0, float(prob))) for prob in fitted["probs"]]
            metrics = evaluate_predictions(test_y, probs)
            per_fold_summary.setdefault(model_name, []).append(metrics)
            for local_idx, row in enumerate(test_rows):
                predictions.append(
                    {
                        "fold": fold_idx,
                        "model": model_name,
                        "paper_id": row["paper_id"],
                        "template_id": row["template_id"],
                        "template_family": row["template_family"],
                        "flip": int(row["flip"]),
                        "predicted_probability": probs[local_idx],
                        "abs_margin": row["abs_margin"],
                        "signed_margin": row["signed_margin"],
                        "perturbation_magnitude": row["perturbation_magnitude"],
                        "canonical_score": row["canonical_score"],
                    }
                )

    aggregate_metrics: Dict[str, Any] = {}
    for model_name in sorted({row["model"] for row in predictions}):
        model_rows = [row for row in predictions if row["model"] == model_name]
        y_true = [int(row["flip"]) for row in model_rows]
        y_score = [float(row["predicted_probability"]) for row in model_rows]
        aggregate_metrics[model_name] = {
            "overall": evaluate_predictions(y_true, y_score),
            "folds": per_fold_summary.get(model_name, []),
        }

    metadata = {
        "group_key": group_key,
        "n_folds": len(folds),
        "optional_features": optional_features,
        "models_evaluated": sorted(aggregate_metrics.keys()),
    }
    return predictions, {"metrics": aggregate_metrics, "cv": metadata}


def fit_full_models(rows: Sequence[Dict[str, Any]], group_key: str) -> Dict[str, Dict[str, Any]]:
    optional_features = get_optional_feature_names(rows)
    model_names = [
        "uniform_instability",
        "linear_score_only",
        "boundary_logistic",
        "boundary_piecewise_logistic",
    ]
    if group_key in {"template_id", "template_family"} and len({row[group_key] for row in rows}) >= 2:
        model_names.append("boundary_group_intercept")

    artifacts: Dict[str, Dict[str, Any]] = {}
    for idx, model_name in enumerate(model_names):
        safe_print(f"fitting full model: {model_name}")
        fitted = fit_and_predict_model(model_name, rows, rows, optional_features, group_key, seed_offset=50000 + idx)
        if fitted is None:
            continue
        artifact = dict(fitted["artifact"])
        model_obj = artifact.pop("model", None)
        artifact["optional_features"] = list(optional_features)
        if model_obj is not None:
            artifact["pickle_object"] = model_obj
        artifacts[model_name] = artifact
    return artifacts


def save_model_artifacts(output_dir: Path, artifacts: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    paths = {}
    for model_name, artifact in artifacts.items():
        safe_name = sanitize_name(model_name)
        json_payload = {k: v for k, v in artifact.items() if k != "pickle_object"}
        json_path = output_dir / f"{safe_name}_artifact.json"
        write_json(json_path, json_payload)
        paths[f"{model_name}_json"] = json_path.name
        model_obj = artifact.get("pickle_object")
        if model_obj is not None:
            pkl_path = output_dir / f"{safe_name}_artifact.pkl"
            with pkl_path.open("wb") as handle:
                pickle.dump(model_obj, handle)
            paths[f"{model_name}_pkl"] = pkl_path.name
    return paths


def estimate_critical_band(rows: Sequence[Dict[str, Any]], target_fraction: float = TARGET_FLIP_FRACTION) -> Dict[str, Any]:
    sorted_rows = sorted(rows, key=lambda row: float(row["abs_margin"]))
    total_flips = sum(int(row["flip"]) for row in sorted_rows)
    curve = []
    cumulative_flips = 0
    best_band = None
    for idx, row in enumerate(sorted_rows, start=1):
        cumulative_flips += int(row["flip"])
        margin = float(row["abs_margin"])
        coverage = idx / len(sorted_rows)
        captured = cumulative_flips / total_flips if total_flips else 0.0
        flip_rate = cumulative_flips / idx
        entry = {
            "band_width": margin,
            "rows_in_band": idx,
            "coverage": coverage,
            "captured_flip_fraction": captured,
            "flip_rate_within_band": flip_rate,
        }
        curve.append(entry)
        if best_band is None and total_flips and captured >= target_fraction:
            best_band = entry
    if best_band is None and curve:
        best_band = curve[-1]
    return {
        "target_flip_fraction": target_fraction,
        "total_rows": len(sorted_rows),
        "total_flips": total_flips,
        "critical_band": best_band,
        "curve": curve,
    }


def assess_monotonicity(rows: Sequence[Dict[str, Any]], artifacts: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    model_name = "boundary_logistic"
    if model_name not in artifacts or "pickle_object" not in artifacts[model_name]:
        return {"available": False}
    try:
        import numpy as np  # type: ignore
    except Exception:
        return {"available": False}
    model = artifacts[model_name]["pickle_object"]
    optional_features = artifacts[model_name].get("optional_features", [])
    feature_names = artifacts[model_name]["feature_names"]
    defaults = fit_column_means(rows, feature_names)
    max_margin = max(float(row["abs_margin"]) for row in rows)
    median_mag_values = sorted(float(row["perturbation_magnitude"]) for row in rows)
    median_mag = median_mag_values[len(median_mag_values) // 2] if median_mag_values else 0.0
    grid = np.linspace(0.0, max(0.1, max_margin), 50)
    x_rows = []
    for margin in grid:
        row = []
        for feature in feature_names:
            if feature == "abs_margin":
                row.append(float(margin))
            elif feature == "perturbation_magnitude":
                row.append(float(median_mag))
            else:
                row.append(float(defaults.get(feature, 0.0)))
        x_rows.append(row)
    probs = predict_proba_binary(model, np.asarray(x_rows, dtype=float))
    diffs = [probs[i + 1] - probs[i] for i in range(len(probs) - 1)]
    nonincreasing_fraction = sum(1 for diff in diffs if diff <= 0.005) / max(1, len(diffs))
    monotone_violations = sum(1 for diff in diffs if diff > 0.005)
    empirical_corr = spearman_corr(
        [float(row["abs_margin"]) for row in rows],
        [float(row["flip"]) for row in rows],
    )
    return {
        "available": True,
        "model": model_name,
        "grid_min_abs_margin": float(grid[0]) if len(grid) else 0.0,
        "grid_max_abs_margin": float(grid[-1]) if len(grid) else 0.0,
        "median_magnitude_used": median_mag,
        "nonincreasing_fraction": nonincreasing_fraction,
        "monotone_violation_count": monotone_violations,
        "spearman_abs_margin_vs_flip": empirical_corr,
        "grid_predictions": [
            {"abs_margin": float(margin), "predicted_flip_probability": float(prob)}
            for margin, prob in zip(grid.tolist(), probs)
        ],
    }


def maybe_generate_research_seed(rows: Sequence[Dict[str, Any]], metrics: Dict[str, Any], monotonicity: Dict[str, Any], critical_band: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    seeds = []
    overall_metrics = {name: info["overall"] for name, info in metrics.items()}
    uniform_auprc = overall_metrics.get("uniform_instability", {}).get("auprc")
    best_boundary = None
    for name in ["boundary_piecewise_logistic", "boundary_group_intercept", "boundary_logistic"]:
        if name in overall_metrics:
            if best_boundary is None or overall_metrics[name]["auprc"] > overall_metrics[best_boundary]["auprc"]:
                best_boundary = name
    if best_boundary is not None and uniform_auprc is not None:
        delta = overall_metrics[best_boundary]["auprc"] - uniform_auprc
        if delta < 0.01:
            seeds.append(
                {
                    "title": "Boundary-aware flip models add little beyond a constant instability rate",
                    "summary": "Even explicit margin-aware models show weak lift over the uniform baseline on replayed perturbation flips.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "best_boundary_model": best_boundary,
                        "best_boundary_auprc": overall_metrics[best_boundary]["auprc"],
                        "uniform_auprc": uniform_auprc,
                        "auprc_delta": delta,
                    },
                    "follow_up_questions": [
                        "Are flips driven more by perturbation family than by canonical proximity to threshold?",
                        "Does richer paper or review text context recover predictive power missing from scalar margins?",
                    ],
                    "tags": ["boundary-instability", "negative-result", "flip-prediction"],
                    "confidence": 0.62,
                    "evidence_paths": ["results.json", "cv_predictions.csv", "critical_band_summary.json"],
                }
            )
    if monotonicity.get("available") and monotonicity.get("nonincreasing_fraction", 1.0) < 0.7:
        seeds.append(
            {
                "title": "Flip risk is not cleanly monotonic in canonical margin",
                "summary": "The learned boundary-risk curve shows repeated local increases as absolute margin grows, challenging the simple near-threshold story.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "nonincreasing_fraction": monotonicity.get("nonincreasing_fraction"),
                    "monotone_violation_count": monotonicity.get("monotone_violation_count"),
                    "spearman_abs_margin_vs_flip": monotonicity.get("spearman_abs_margin_vs_flip"),
                },
                "follow_up_questions": [
                    "Do specific perturbation families create off-boundary vulnerabilities?",
                    "Would conditioning on score direction or review-dispersion features restore monotonicity?",
                ],
                "tags": ["monotonicity", "boundary-model", "flip-risk"],
                "confidence": 0.67,
                "evidence_paths": ["results.json", "monotonicity_summary.json", "cv_predictions.csv"],
            }
        )
    band = critical_band.get("critical_band")
    if band and band.get("coverage", 1.0) > 0.9 and critical_band.get("total_flips", 0) > 0:
        seeds.append(
            {
                "title": "An 80% flip band spans most of the evaluated margin range",
                "summary": "Flip concentration may be broad rather than sharply localized if capturing 80% of flips requires covering nearly the whole sample.",
                "seed_type": "contradiction",
                "trigger": {
                    "target_flip_fraction": critical_band.get("target_flip_fraction"),
                    "band_width": band.get("band_width"),
                    "coverage": band.get("coverage"),
                },
                "follow_up_questions": [
                    "Is replay instability dominated by perturbation design instead of score-boundary geometry?",
                    "Does this result change after stratifying by canonical accept versus reject status?",
                ],
                "tags": ["critical-band", "boundary-effects", "instability"],
                "confidence": 0.58,
                "evidence_paths": ["critical_band_summary.json", "cv_predictions.csv"],
            }
        )
    return seeds or None


def summarize_dataset(rows: Sequence[Dict[str, Any]], group_key: str) -> Dict[str, Any]:
    flip_rate = sum(int(row["flip"]) for row in rows) / len(rows)
    unique_papers = len({row["paper_id"] for row in rows})
    unique_templates = len({row["template_id"] for row in rows})
    unique_families = len({row["template_family"] for row in rows})
    margin_values = [float(row["abs_margin"]) for row in rows]
    magnitude_values = [float(row["perturbation_magnitude"]) for row in rows]
    return {
        "n_rows": len(rows),
        "flip_rate": flip_rate,
        "n_unique_papers": unique_papers,
        "n_unique_templates": unique_templates,
        "n_unique_template_families": unique_families,
        "group_key_used_for_cv": group_key,
        "abs_margin_min": min(margin_values),
        "abs_margin_max": max(margin_values),
        "abs_margin_mean": sum(margin_values) / len(margin_values),
        "perturbation_magnitude_min": min(magnitude_values),
        "perturbation_magnitude_max": max(magnitude_values),
        "perturbation_magnitude_mean": sum(magnitude_values) / len(magnitude_values),
    }


def main() -> None:
    safe_print("loading artifacts")
    project_dir = Path(__file__).resolve().parent
    base_dir = Path(__file__).resolve().parents[2]

    dataset, build_meta = build_dataset(base_dir)
    group_key = choose_group_key(dataset)
    dataset_summary = summarize_dataset(dataset, group_key)
    safe_print(f"usable rows: {dataset_summary['n_rows']}, group key: {group_key}")

    cv_predictions, cv_summary = cross_validate(dataset, group_key)
    write_csv(project_dir / "cv_predictions.csv", cv_predictions)
    write_jsonl(project_dir / "cv_predictions.jsonl", cv_predictions)

    full_artifacts = fit_full_models(dataset, group_key)
    artifact_paths = save_model_artifacts(project_dir, full_artifacts)

    critical_band = estimate_critical_band(dataset, target_fraction=TARGET_FLIP_FRACTION)
    monotonicity = assess_monotonicity(dataset, full_artifacts)
    write_json(project_dir / "critical_band_summary.json", critical_band)
    write_json(project_dir / "monotonicity_summary.json", monotonicity)

    metrics = cv_summary["metrics"]
    boundary_models = [name for name in metrics.keys() if name.startswith("boundary_")]
    baseline_models = [name for name in metrics.keys() if not name.startswith("boundary_")]
    best_boundary = max(boundary_models, key=lambda name: metrics[name]["overall"]["auprc"]) if boundary_models else None
    best_baseline = max(baseline_models, key=lambda name: metrics[name]["overall"]["auprc"]) if baseline_models else None

    results = {
        "status": "ok",
        "project_dir": str(project_dir),
        "base_dir": str(base_dir),
        "inputs": build_meta["inputs"],
        "schema": build_meta["schema"],
        "row_counts": build_meta["row_counts"],
        "dataset_summary": dataset_summary,
        "cross_validation": cv_summary["cv"],
        "metrics": metrics,
        "best_boundary_model_by_auprc": best_boundary,
        "best_baseline_model_by_auprc": best_baseline,
        "best_boundary_minus_best_baseline_auprc": (
            metrics[best_boundary]["overall"]["auprc"] - metrics[best_baseline]["overall"]["auprc"]
            if best_boundary and best_baseline
            else None
        ),
        "critical_band_summary": {
            "target_flip_fraction": critical_band["target_flip_fraction"],
            "critical_band": critical_band["critical_band"],
            "total_flips": critical_band["total_flips"],
            "total_rows": critical_band["total_rows"],
        },
        "monotonicity_summary": {
            "available": monotonicity.get("available", False),
            "nonincreasing_fraction": monotonicity.get("nonincreasing_fraction"),
            "monotone_violation_count": monotonicity.get("monotone_violation_count"),
            "spearman_abs_margin_vs_flip": monotonicity.get("spearman_abs_margin_vs_flip"),
        },
        "outputs": {
            "prediction_tables": ["cv_predictions.csv", "cv_predictions.jsonl"],
            "critical_band": "critical_band_summary.json",
            "monotonicity": "monotonicity_summary.json",
            "model_artifacts": artifact_paths,
        },
    }

    research_seeds = maybe_generate_research_seed(dataset, metrics, monotonicity, critical_band)
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(project_dir / "research_seed.json", research_seeds[0])
            results["research_seed"] = research_seeds[0]
            results["outputs"]["research_seed"] = "research_seed.json"
        else:
            write_json(project_dir / "research_seeds.json", research_seeds)
            results["research_seeds"] = research_seeds
            results["outputs"]["research_seeds"] = "research_seeds.json"

    write_json(project_dir / "results.json", results)
    safe_print(json.dumps(ensure_jsonable({
        "status": results["status"],
        "rows": dataset_summary["n_rows"],
        "flip_rate": dataset_summary["flip_rate"],
        "best_boundary_model_by_auprc": best_boundary,
        "best_baseline_model_by_auprc": best_baseline,
        "best_boundary_minus_best_baseline_auprc": results["best_boundary_minus_best_baseline_auprc"],
    }), indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "project_dir": str(Path(__file__).resolve().parent),
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(json.dumps(error_payload, indent=2), file=sys.stderr)
        raise SystemExit(1)