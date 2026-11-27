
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
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


PRINT_BROKEN = False
EPS = 1e-12
DEFAULT_DOWNSAMPLE_FRACTIONS = (1.0, 0.5, 0.25, 0.1)
DEFAULT_DOWNSAMPLE_REPEATS = 5
MIN_CLASSWISE_SUPPORT = 5


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_BROKEN
    if PRINT_BROKEN:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        out = float(value)
        return out if math.isfinite(out) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def to_float(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except Exception:
        return None
    return out if math.isfinite(out) else None


def to_int(value: Any) -> Optional[int]:
    out = to_float(value)
    if out is None:
        return None
    try:
        return int(round(out))
    except Exception:
        return None


def sort_metric_names(names: Iterable[str]) -> List[str]:
    def key(name: str) -> Tuple[int, float, str]:
        if name == "aurc":
            return (0, 0.0, name)
        if name.startswith("risk_at_cov_"):
            suffix = name[len("risk_at_cov_"):]
            try:
                return (1, float(suffix), name)
            except Exception:
                return (1, float("inf"), name)
        return (99, float("inf"), name)

    return sorted(set(str(name) for name in names), key=key)


def project_root_from_script(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parents = [resolved.parent] + list(resolved.parents)
    for parent in parents:
        if parent.name == "exp" and (parent / "task_01").exists() and (parent / "task_04").exists():
            return parent.parent
    for parent in parents:
        if (parent / "exp" / "task_01").exists() and (parent / "exp" / "task_04").exists():
            return parent
    raise FileNotFoundError("Could not derive project root from Path(__file__).resolve()")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_task04_metric_names(task4_dir: Path) -> List[str]:
    results_path = task4_dir / "results.json"
    discovered: List[str] = ["aurc"]
    if results_path.exists():
        payload = load_json(results_path)
        if isinstance(payload, dict):
            prefix_map = payload.get("available_metric_prefix_columns")
            if isinstance(prefix_map, dict):
                for prefix, columns in prefix_map.items():
                    if str(prefix).startswith("risk_at_cov_") or prefix == "risk_at_cov_":
                        if isinstance(columns, list):
                            for column in columns:
                                if isinstance(column, str):
                                    discovered.append(column)
    return sort_metric_names(discovered)


def load_dataset_metadata(task1_dir: Path) -> pd.DataFrame:
    results_path = task1_dir / "results.json"
    payload = load_json(results_path)
    rows: List[Dict[str, Any]] = []
    datasets = payload.get("datasets") if isinstance(payload, dict) else None
    if isinstance(datasets, list):
        for item in datasets:
            if not isinstance(item, dict):
                continue
            split_sizes = item.get("split_sizes") if isinstance(item.get("split_sizes"), dict) else {}
            rows.append(
                {
                    "dataset_slug": item.get("dataset_slug"),
                    "data_id": to_int(item.get("data_id")),
                    "n_rows": to_int(item.get("n_rows")),
                    "n_classes_meta": to_int(item.get("n_classes")),
                    "train_size_meta": to_int(split_sizes.get("train")),
                    "validation_size_meta": to_int(split_sizes.get("calibration")),
                    "test_size_meta": to_int(split_sizes.get("test")),
                }
            )
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(
            columns=[
                "dataset_slug",
                "data_id",
                "n_rows",
                "n_classes_meta",
                "train_size_meta",
                "validation_size_meta",
                "test_size_meta",
            ]
        )
    return df.drop_duplicates(subset=["dataset_slug"], keep="first")


def load_artifact_schema(task4_dir: Path) -> pd.DataFrame:
    schema_path = task4_dir / "artifact_schema_summary.csv"
    df = pd.read_csv(schema_path)
    rename_map = {}
    if "dataset" in df.columns and "dataset_slug" not in df.columns:
        rename_map["dataset"] = "dataset_slug"
    if "model" in df.columns and "model_name" not in df.columns:
        rename_map["model"] = "model_name"
    if rename_map:
        df = df.rename(columns=rename_map)
    required = {"dataset_slug", "model_name", "split", "path"}
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise RuntimeError(f"Artifact schema is missing columns: {missing}")
    return df


def build_artifact_map(schema_df: pd.DataFrame) -> Dict[Tuple[str, str], Dict[str, Any]]:
    artifact_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for _, row in schema_df.iterrows():
        dataset_slug = str(row["dataset_slug"])
        model_name = str(row["model_name"])
        split = str(row["split"])
        entry = artifact_map.setdefault((dataset_slug, model_name), {})
        entry[split] = Path(str(row["path"]))
        if "model_family" in schema_df.columns:
            entry["model_family"] = row.get("model_family")
        if "n_classes" in schema_df.columns and "n_classes" not in entry:
            entry["n_classes"] = to_int(row.get("n_classes"))
    return artifact_map


def load_npz_dict(path: Path) -> Dict[str, np.ndarray]:
    with np.load(path, allow_pickle=True) as payload:
        return {key: np.asarray(payload[key]) for key in payload.files}


def first_present(payload: Dict[str, np.ndarray], keys: Sequence[str]) -> Optional[np.ndarray]:
    for key in keys:
        if key in payload:
            return np.asarray(payload[key])
    return None


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    denom = np.clip(np.sum(exps, axis=1, keepdims=True), EPS, None)
    return exps / denom


def canonicalize_score_artifact(payload: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    probabilities = first_present(payload, ("probabilities",))
    logits = first_present(payload, ("logits",))
    labels = first_present(payload, ("labels", "y", "targets", "true_labels"))
    predictions = first_present(payload, ("predicted_labels", "predictions"))
    indices = first_present(payload, ("indices", "index", "row_indices"))
    classes = first_present(payload, ("classes", "class_names"))

    if probabilities is None and logits is None:
        available_2d = [key for key, value in payload.items() if np.asarray(value).ndim == 2]
        if not available_2d:
            raise RuntimeError(f"Could not infer score matrix from keys={sorted(payload)}")
        chosen = available_2d[0]
        logits = np.asarray(payload[chosen], dtype=np.float64)
    if probabilities is None:
        probabilities = softmax(np.asarray(logits, dtype=np.float64))
    probabilities = np.asarray(probabilities, dtype=np.float64)
    if probabilities.ndim != 2:
        raise RuntimeError(f"probabilities must be 2D, got shape={probabilities.shape}")
    probabilities = np.clip(probabilities, EPS, 1.0)
    probabilities = probabilities / np.clip(probabilities.sum(axis=1, keepdims=True), EPS, None)
    if logits is None:
        logits = np.log(probabilities)
    logits = np.asarray(logits, dtype=np.float64)
    if logits.ndim != 2:
        raise RuntimeError(f"logits must be 2D, got shape={logits.shape}")
    if labels is None:
        labels = np.argmax(probabilities, axis=1)
    labels = np.asarray(labels).astype(int)
    if predictions is None:
        predictions = np.argmax(probabilities, axis=1)
    predictions = np.asarray(predictions).astype(int)
    if indices is None:
        indices = np.arange(probabilities.shape[0], dtype=int)
    indices = np.asarray(indices)
    if classes is None or np.asarray(classes).ndim != 1 or len(np.asarray(classes)) != probabilities.shape[1]:
        classes = np.arange(probabilities.shape[1], dtype=int)
    classes = np.asarray(classes)
    if len(labels) != probabilities.shape[0] or len(predictions) != probabilities.shape[0]:
        raise RuntimeError("Artifact label/prediction lengths do not match score rows")
    return {
        "probabilities": probabilities,
        "logits": logits,
        "labels": labels,
        "predictions": predictions,
        "indices": indices,
        "classes": classes,
        "available_keys": np.array(sorted(payload.keys()), dtype=object),
    }


def compute_margin(probabilities: np.ndarray) -> np.ndarray:
    if probabilities.shape[1] < 2:
        return probabilities[:, 0].astype(np.float64)
    top_two = np.partition(probabilities, kth=probabilities.shape[1] - 2, axis=1)[:, -2:]
    return np.max(top_two, axis=1) - np.min(top_two, axis=1)


def summarize_label_counts(labels: np.ndarray) -> Dict[str, Any]:
    labels = np.asarray(labels).astype(int)
    if labels.size == 0:
        return {
            "validation_size_observed": 0,
            "observed_classes": 0,
            "min_per_class_validation_count": None,
            "mean_per_class_validation_count": None,
            "max_per_class_validation_count": None,
            "imbalance_ratio": None,
        }
    _, counts = np.unique(labels, return_counts=True)
    counts = counts[counts > 0]
    min_count = int(counts.min()) if counts.size else None
    max_count = int(counts.max()) if counts.size else None
    imbalance_ratio = None
    if min_count is not None and min_count > 0 and max_count is not None:
        imbalance_ratio = float(max_count / min_count)
    return {
        "validation_size_observed": int(labels.size),
        "observed_classes": int(len(counts)),
        "min_per_class_validation_count": min_count,
        "mean_per_class_validation_count": float(np.mean(counts)) if counts.size else None,
        "max_per_class_validation_count": max_count,
        "imbalance_ratio": imbalance_ratio,
    }


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    labels = np.asarray(labels).astype(int)
    logits = np.asarray(logits, dtype=np.float64)
    if logits.size == 0:
        return 1.0
    classes = np.arange(logits.shape[1], dtype=int)
    best_temp = 1.0
    best_loss = float("inf")
    grid = np.concatenate(
        [
            np.linspace(0.05, 0.5, 10),
            np.linspace(0.6, 2.0, 15),
            np.linspace(2.5, 8.0, 12),
        ]
    )
    for temp in grid:
        probs = softmax(logits / float(temp))
        chosen = probs[np.arange(len(labels)), np.clip(labels, classes.min(), classes.max())]
        loss = -float(np.mean(np.log(np.clip(chosen, EPS, 1.0))))
        if math.isfinite(loss) and loss < best_loss:
            best_loss = loss
            best_temp = float(temp)
    return best_temp


def classwise_zscore_transform(
    val_scores: np.ndarray,
    val_pred: np.ndarray,
    test_scores: np.ndarray,
    test_pred: np.ndarray,
) -> Optional[np.ndarray]:
    out = np.asarray(test_scores, dtype=np.float64).copy()
    touched = False
    for class_id in np.unique(val_pred):
        val_mask = val_pred == class_id
        if int(np.sum(val_mask)) < MIN_CLASSWISE_SUPPORT:
            continue
        touched = True
        class_scores = val_scores[val_mask]
        mean = float(np.mean(class_scores))
        std = float(np.std(class_scores))
        test_mask = test_pred == class_id
        out[test_mask] = (test_scores[test_mask] - mean) / max(std, EPS)
    return out if touched else None


def classwise_percentile_transform(
    val_scores: np.ndarray,
    val_pred: np.ndarray,
    test_scores: np.ndarray,
    test_pred: np.ndarray,
) -> Optional[np.ndarray]:
    out = np.asarray(test_scores, dtype=np.float64).copy()
    touched = False
    for class_id in np.unique(val_pred):
        val_mask = val_pred == class_id
        if int(np.sum(val_mask)) < MIN_CLASSWISE_SUPPORT:
            continue
        touched = True
        class_scores = np.sort(val_scores[val_mask])
        test_mask = test_pred == class_id
        out[test_mask] = np.searchsorted(class_scores, test_scores[test_mask], side="right") / max(len(class_scores), 1)
    return out if touched else None


def compute_scores_for_methods(
    validation: Dict[str, np.ndarray],
    test: Dict[str, np.ndarray],
    validation_indices: np.ndarray,
) -> Dict[str, np.ndarray]:
    v_logits = validation["logits"][validation_indices]
    v_probs = validation["probabilities"][validation_indices]
    v_labels = validation["labels"][validation_indices]
    v_pred = validation["predictions"][validation_indices]
    t_logits = test["logits"]
    t_probs = test["probabilities"]
    t_pred = test["predictions"]

    score_map: Dict[str, np.ndarray] = {}
    score_map["raw_max_probability"] = np.max(t_probs, axis=1)
    margin_val = compute_margin(v_probs)
    margin_test = compute_margin(t_probs)
    score_map["raw_margin"] = margin_test
    temp = fit_temperature(v_logits, v_labels)
    score_map["temperature_scaling"] = np.max(softmax(t_logits / float(max(temp, EPS))), axis=1)

    zscore = classwise_zscore_transform(margin_val, v_pred, margin_test, t_pred)
    if zscore is not None:
        score_map["classwise_zscore"] = zscore
    percentile = classwise_percentile_transform(margin_val, v_pred, margin_test, t_pred)
    if percentile is not None:
        score_map["classwise_percentile"] = percentile
    return score_map


def compute_aurc(scores: np.ndarray, labels: np.ndarray, predictions: np.ndarray) -> Optional[float]:
    if len(scores) == 0:
        return None
    order = np.argsort(-np.asarray(scores, dtype=np.float64), kind="mergesort")
    errors = (predictions[order] != labels[order]).astype(np.float64)
    cumulative_risk = np.cumsum(errors) / np.arange(1, len(errors) + 1, dtype=np.float64)
    return float(np.mean(cumulative_risk))


def compute_risk_at_coverage(scores: np.ndarray, labels: np.ndarray, predictions: np.ndarray, coverage: float) -> Optional[float]:
    if len(scores) == 0:
        return None
    keep = max(1, int(math.ceil(len(scores) * float(coverage))))
    chosen = np.argsort(-np.asarray(scores, dtype=np.float64), kind="mergesort")[:keep]
    if len(chosen) == 0:
        return None
    return float(np.mean(predictions[chosen] != labels[chosen]))


def compute_metrics(score_map: Dict[str, np.ndarray], labels: np.ndarray, predictions: np.ndarray, metric_names: Sequence[str]) -> Dict[str, Dict[str, Optional[float]]]:
    out: Dict[str, Dict[str, Optional[float]]] = {}
    for method, scores in score_map.items():
        metrics: Dict[str, Optional[float]] = {}
        if "aurc" in metric_names:
            metrics["aurc"] = compute_aurc(scores, labels, predictions)
        for metric_name in metric_names:
            if not metric_name.startswith("risk_at_cov_"):
                continue
            coverage = to_float(metric_name[len("risk_at_cov_"):])
            if coverage is None:
                metrics[metric_name] = None
                continue
            metrics[metric_name] = compute_risk_at_coverage(scores, labels, predictions, coverage)
        out[method] = metrics
    return out


def class_count_bin(n_classes: Optional[int]) -> str:
    if n_classes is None:
        return "unknown"
    if n_classes <= 3:
        return "3_or_less"
    if n_classes <= 5:
        return "4_to_5"
    if n_classes <= 10:
        return "6_to_10"
    if n_classes <= 20:
        return "11_to_20"
    return "21_plus"


def imbalance_bin(ratio: Optional[float]) -> str:
    if ratio is None:
        return "unknown"
    if ratio < 2.0:
        return "balanced"
    if ratio < 5.0:
        return "mild"
    if ratio < 10.0:
        return "moderate"
    return "severe"


def validation_size_bin(size_value: Optional[int]) -> str:
    if size_value is None:
        return "unknown"
    if size_value < 10:
        return "lt10"
    if size_value < 25:
        return "10_to_24"
    if size_value < 50:
        return "25_to_49"
    if size_value < 100:
        return "50_to_99"
    if size_value < 250:
        return "100_to_249"
    return "250_plus"


def build_group_fields(base_row: Dict[str, Any]) -> Dict[str, Any]:
    n_classes = to_int(base_row.get("n_classes"))
    imbalance_ratio = to_float(base_row.get("imbalance_ratio"))
    min_per_class = to_int(base_row.get("min_per_class_validation_count"))
    validation_size = to_int(base_row.get("validation_size_observed"))
    return {
        "class_count_bin": class_count_bin(n_classes),
        "imbalance_severity": imbalance_bin(imbalance_ratio),
        "validation_sample_size_bin": validation_size_bin(min_per_class),
        "validation_set_size_bin": validation_size_bin(validation_size),
    }


def aggregate_gain_summary(pair_df: pd.DataFrame, metric_names: Sequence[str]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    if pair_df.empty:
        return pd.DataFrame()
    group_dims = ["class_count_bin", "imbalance_severity", "validation_sample_size_bin", "validation_set_size_bin"]
    for group_dim in group_dims:
        if group_dim not in pair_df.columns:
            continue
        for (pair_label, group_value), subset in pair_df.groupby(["pair_label", group_dim], dropna=False):
            if subset.empty:
                continue
            row: Dict[str, Any] = {
                "group_dimension": group_dim,
                "group_value": group_value,
                "pair_label": pair_label,
                "n_runs": int(len(subset)),
                "n_datasets": int(subset["dataset_slug"].nunique()) if "dataset_slug" in subset.columns else 0,
                "n_models": int(subset["model_name"].nunique()) if "model_name" in subset.columns else 0,
            }
            for metric_name in metric_names:
                delta_col = f"delta_{metric_name}"
                if delta_col not in subset.columns:
                    continue
                values = pd.to_numeric(subset[delta_col], errors="coerce").dropna()
                if values.empty:
                    continue
                direction = values < 0 if metric_name.startswith("risk_") or metric_name == "aurc" else values > 0
                row[f"mean_{delta_col}"] = float(values.mean())
                row[f"median_{delta_col}"] = float(values.median())
                row[f"std_{delta_col}"] = float(values.std(ddof=0))
                row[f"wins_{delta_col}"] = int(direction.sum())
                row[f"losses_{delta_col}"] = int((~direction & (values != 0)).sum())
                row[f"ties_{delta_col}"] = int((values == 0).sum())
            rows.append(row)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    sort_cols = [col for col in ["group_dimension", "group_value", "pair_label"] if col in out.columns]
    return out.sort_values(sort_cols).reset_index(drop=True)


def build_subset_comparison_tables(pair_df: pd.DataFrame, metric_names: Sequence[str]) -> Dict[str, Any]:
    output: Dict[str, Any] = {}
    if pair_df.empty:
        return output
    group_dims = ["imbalance_severity", "class_count_bin", "validation_sample_size_bin", "validation_set_size_bin"]
    for group_dim in group_dims:
        if group_dim not in pair_df.columns:
            continue
        dimension_tables: Dict[str, Any] = {}
        for pair_label, pair_subset in pair_df.groupby("pair_label", dropna=False):
            metric_table: Dict[str, Any] = {}
            grouped = pair_subset.groupby(group_dim, dropna=False)
            for metric_name in metric_names:
                delta_col = f"delta_{metric_name}"
                if delta_col not in pair_subset.columns:
                    continue
                records: List[Dict[str, Any]] = []
                for group_value, subset in grouped:
                    values = pd.to_numeric(subset[delta_col], errors="coerce").dropna()
                    if values.empty:
                        continue
                    records.append(
                        {
                            group_dim: group_value,
                            "n_runs": int(len(values)),
                            "mean_delta": float(values.mean()),
                            "median_delta": float(values.median()),
                            "min_delta": float(values.min()),
                            "max_delta": float(values.max()),
                        }
                    )
                metric_table[metric_name] = records
            dimension_tables[pair_label] = metric_table
        output[group_dim] = dimension_tables
    return output


def save_curves_dataframe(df: pd.DataFrame, path: Path) -> Tuple[str, Optional[str]]:
    try:
        df.to_parquet(path, index=False)
        return ("ok", None)
    except Exception as exc:
        fallback = path.with_suffix(".csv")
        df.to_csv(fallback, index=False)
        return ("csv_fallback", f"{type(exc).__name__}: {exc}; wrote {fallback.name} instead")


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    results_path = task_dir / "results.json"
    summary_csv_path = task_dir / "ablation_summary.csv"
    tables_json_path = task_dir / "subset_comparison_tables.json"
    curves_parquet_path = task_dir / "validation_sample_size_sensitivity_curves.parquet"

    results: Dict[str, Any] = {
        "task": "imbalance_and_data_regime_ablations",
        "task_dir": task_dir,
        "status": "failed",
        "errors": [],
        "warnings": [],
    }

    try:
        safe_print("Discovering project layout")
        project_root = project_root_from_script(Path(__file__))
        exp_dir = project_root / "exp"
        task1_dir = exp_dir / "task_01"
        task4_dir = exp_dir / "task_04"
        results["project_root"] = project_root

        safe_print("Inspecting upstream schemas")
        metric_names = discover_task04_metric_names(task4_dir)
        metadata_df = load_dataset_metadata(task1_dir)
        schema_df = load_artifact_schema(task4_dir)
        artifact_map = build_artifact_map(schema_df)
        available_schema_columns = schema_df.columns.tolist()

        pairings = [
            ("temperature_scaling", "raw_max_probability"),
            ("classwise_zscore", "raw_margin"),
            ("classwise_percentile", "raw_margin"),
        ]
        fractions = list(DEFAULT_DOWNSAMPLE_FRACTIONS)
        repeats = int(DEFAULT_DOWNSAMPLE_REPEATS)
        rng = np.random.default_rng(42)

        run_rows: List[Dict[str, Any]] = []
        sensitivity_rows: List[Dict[str, Any]] = []
        errors: List[Dict[str, Any]] = []

        valid_pairs = []
        for key, entry in artifact_map.items():
            if "validation" in entry and "test" in entry:
                valid_pairs.append((key, entry))
        safe_print(f"Processing {len(valid_pairs)} dataset-model pairs")

        for index, ((dataset_slug, model_name), entry) in enumerate(sorted(valid_pairs), start=1):
            safe_print(f"[{index}/{len(valid_pairs)}] {dataset_slug} / {model_name}")
            try:
                validation_path = Path(entry["validation"])
                test_path = Path(entry["test"])
                validation = canonicalize_score_artifact(load_npz_dict(validation_path))
                test = canonicalize_score_artifact(load_npz_dict(test_path))
                if validation["logits"].shape[1] != test["logits"].shape[1]:
                    raise RuntimeError("Validation/test class dimension mismatch")

                meta_match = metadata_df.loc[metadata_df["dataset_slug"] == dataset_slug]
                meta_row = meta_match.iloc[0].to_dict() if not meta_match.empty else {}
                observed = summarize_label_counts(validation["labels"])
                n_classes = entry.get("n_classes")
                if n_classes is None:
                    n_classes = meta_row.get("n_classes_meta")
                base_row: Dict[str, Any] = {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": entry.get("model_family"),
                    "n_classes": to_int(n_classes) or observed["observed_classes"],
                    "data_id": meta_row.get("data_id"),
                    "n_rows": meta_row.get("n_rows"),
                    "train_size_meta": meta_row.get("train_size_meta"),
                    "validation_size_meta": meta_row.get("validation_size_meta"),
                    "test_size_meta": meta_row.get("test_size_meta"),
                    **observed,
                }
                base_row.update(build_group_fields(base_row))

                full_indices = np.arange(len(validation["labels"]), dtype=int)
                full_scores = compute_scores_for_methods(validation, test, full_indices)
                full_metrics = compute_metrics(full_scores, test["labels"], test["predictions"], metric_names)

                for fraction in fractions:
                    sample_size = max(1, int(round(len(full_indices) * float(fraction))))
                    effective_repeats = 1 if math.isclose(float(fraction), 1.0) else repeats
                    for repeat_idx in range(effective_repeats):
                        if sample_size >= len(full_indices):
                            subset_indices = full_indices
                        else:
                            subset_indices = np.sort(rng.choice(full_indices, size=sample_size, replace=False))
                        subset_stats = summarize_label_counts(validation["labels"][subset_indices])
                        row_base = {
                            **base_row,
                            "downsample_fraction": float(fraction),
                            "downsample_repeat": int(repeat_idx),
                            "validation_size_subset": int(sample_size),
                            "subset_min_per_class_validation_count": subset_stats["min_per_class_validation_count"],
                            "subset_mean_per_class_validation_count": subset_stats["mean_per_class_validation_count"],
                            "subset_imbalance_ratio": subset_stats["imbalance_ratio"],
                        }
                        row_base["subset_validation_sample_size_bin"] = validation_size_bin(
                            to_int(row_base["subset_min_per_class_validation_count"])
                        )
                        score_map = full_scores if sample_size == len(full_indices) else compute_scores_for_methods(validation, test, subset_indices)
                        metrics_map = full_metrics if sample_size == len(full_indices) else compute_metrics(score_map, test["labels"], test["predictions"], metric_names)

                        for method_name, metrics in metrics_map.items():
                            run_row = {
                                **row_base,
                                "method_name": method_name,
                            }
                            for metric_name, value in metrics.items():
                                run_row[metric_name] = value
                            run_rows.append(run_row)

                        for improved_method, baseline_method in pairings:
                            if improved_method not in metrics_map or baseline_method not in metrics_map:
                                continue
                            curve_row = {
                                **row_base,
                                "pair_label": f"{improved_method}_vs_{baseline_method}",
                                "improved_method": improved_method,
                                "baseline_method": baseline_method,
                            }
                            for metric_name in metric_names:
                                improved_value = metrics_map[improved_method].get(metric_name)
                                baseline_value = metrics_map[baseline_method].get(metric_name)
                                curve_row[f"{metric_name}_improved"] = improved_value
                                curve_row[f"{metric_name}_baseline"] = baseline_value
                                if improved_value is None or baseline_value is None:
                                    curve_row[f"delta_{metric_name}"] = None
                                else:
                                    curve_row[f"delta_{metric_name}"] = float(improved_value - baseline_value)
                            sensitivity_rows.append(curve_row)
            except Exception as exc:
                errors.append(
                    {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

        run_df = pd.DataFrame(run_rows)
        pair_df = pd.DataFrame(sensitivity_rows)
        summary_df = aggregate_gain_summary(pair_df, metric_names)
        subset_tables = build_subset_comparison_tables(pair_df, metric_names)
        curve_status, curve_warning = save_curves_dataframe(pair_df, curves_parquet_path)
        if curve_warning:
            results["warnings"].append(curve_warning)
        summary_df.to_csv(summary_csv_path, index=False)
        write_json(tables_json_path, subset_tables)

        normalized_methods = sorted(
            [method for method in pair_df["improved_method"].dropna().unique().tolist()] if not pair_df.empty and "improved_method" in pair_df.columns else []
        )

        results.update(
            {
                "status": "success" if not errors else "partial_ok",
                "metric_names": metric_names,
                "available_task04_schema_columns": available_schema_columns,
                "datasets_processed": int(pair_df["dataset_slug"].nunique()) if not pair_df.empty else 0,
                "model_runs_processed": int(len(valid_pairs)),
                "run_rows": int(len(run_df)),
                "pair_rows": int(len(pair_df)),
                "normalized_methods_evaluated": normalized_methods,
                "pairings_evaluated": [f"{a}_vs_{b}" for a, b in pairings],
                "downsample_fractions": fractions,
                "downsample_repeats": repeats,
                "outputs": {
                    "ablation_summary_csv": str(summary_csv_path),
                    "subset_comparison_tables_json": str(tables_json_path),
                    "validation_sample_size_sensitivity_curves": {
                        "path": str(curves_parquet_path),
                        "status": curve_status,
                    },
                },
                "summary_preview": summary_df.head(20).to_dict(orient="records"),
                "schema_preview": run_df.head(5).to_dict(orient="records") if not run_df.empty else [],
                "errors": errors,
            }
        )
        if not pair_df.empty:
            pair_level: Dict[str, Any] = {}
            for pair_label, subset in pair_df.groupby("pair_label", dropna=False):
                pair_summary: Dict[str, Any] = {"n_runs": int(len(subset))}
                for metric_name in metric_names:
                    delta_col = f"delta_{metric_name}"
                    if delta_col not in subset.columns:
                        continue
                    values = pd.to_numeric(subset[delta_col], errors="coerce").dropna()
                    if values.empty:
                        continue
                    pair_summary[f"mean_{delta_col}"] = float(values.mean())
                    pair_summary[f"median_{delta_col}"] = float(values.median())
                pair_level[str(pair_label)] = pair_summary
            results["pair_level_summary"] = pair_level

        safe_print(f"Finished with status={results['status']} pair_rows={results['pair_rows']}")
    except Exception as exc:
        results["fatal_error"] = f"{type(exc).__name__}: {exc}"
        results["traceback"] = traceback.format_exc()
        safe_print(f"Failed: {results['fatal_error']}")
    finally:
        write_json(results_path, results)

    return 0 if results.get("status") in {"success", "partial_ok"} else 1


if __name__ == "__main__":
    raise SystemExit(main())