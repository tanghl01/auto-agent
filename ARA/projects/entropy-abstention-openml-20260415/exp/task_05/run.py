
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


#!/usr/bin/env python3
import csv
import json
import math
import os
import statistics
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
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


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    return value


def as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "null", "none"}:
        return None
    try:
        numeric = float(text)
    except ValueError:
        return None
    return numeric if math.isfinite(numeric) else None


def mean(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(sum(clean) / len(clean))


def median(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    return float(statistics.median(clean))


def cohen_d(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None
    if len(clean) == 1:
        return 0.0
    std = statistics.stdev(clean)
    if std == 0.0:
        return 0.0
    return float(statistics.mean(clean) / std)


def share_true(rows: Sequence[Dict[str, Any]], key: str) -> Optional[float]:
    if not rows:
        return None
    return float(sum(1 for row in rows if bool(row.get(key))) / len(rows))


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    if not fieldnames:
        fieldnames = ["empty"]
        rows = [{"empty": ""}]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: sanitize(row.get(key)) for key in fieldnames})


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for parent in resolved.parents:
        if parent.name == "auto-research-agent":
            return parent
    raise RuntimeError(f"Could not derive project root from {resolved}")


def dataset_size_bin(n_rows: Optional[float]) -> str:
    if n_rows is None:
        return "unknown"
    if n_rows <= 2500:
        return "small_<=2.5k"
    if n_rows <= 10000:
        return "medium_2.5k_to_10k"
    return "large_>10k"


def class_count_bin(n_classes: Optional[float]) -> str:
    if n_classes is None:
        return "unknown"
    if n_classes <= 3:
        return "low_<=3"
    if n_classes <= 10:
        return "medium_4_to_10"
    return "high_>=11"


def imbalance_bin(ratio: Optional[float]) -> str:
    if ratio is None:
        return "unknown"
    if ratio < 1.5:
        return "balanced"
    if ratio < 3.0:
        return "moderate_imbalance"
    return "severe_imbalance"


def baseline_calibration_quality(raw_ece: Optional[float]) -> str:
    if raw_ece is None:
        return "unknown"
    if raw_ece < 0.03:
        return "good_ece_<0.03"
    if raw_ece < 0.08:
        return "middling_ece_0.03_to_0.08"
    return "poor_ece_>=0.08"


def model_family_for_name(model_name: str) -> str:
    mapping = {
        "logistic_regression": "linear",
        "random_forest": "tree_ensemble",
        "hist_gradient_boosting": "boosted_tree",
        "mlp": "neural_mlp",
    }
    if model_name in mapping:
        return mapping[model_name]
    lower = model_name.lower()
    if any(token in lower for token in ("bert", "gpt", "llama", "qwen", "transformer")):
        return "transformer"
    return "other"


def validate_required(paths: Dict[str, Path]) -> None:
    missing = {name: str(path) for name, path in paths.items() if not path.exists()}
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")


def build_dataset_meta(manifest: Dict[str, Any], task02_results: Dict[str, Any], task02_dir: Path) -> Dict[str, Dict[str, Any]]:
    meta: Dict[str, Dict[str, Any]] = {}
    for item in manifest.get("datasets", []):
        slug = str(item.get("dataset_slug") or "")
        if not slug:
            continue
        split_sizes = item.get("split_sizes") or {}
        meta[slug] = {
            "dataset_slug": slug,
            "dataset_name": item.get("dataset_name"),
            "data_id": item.get("data_id"),
            "n_rows": item.get("n_rows"),
            "n_classes": item.get("n_classes"),
            "n_features_used": item.get("n_features_used"),
            "n_numeric_features": item.get("n_numeric_features"),
            "n_categorical_features": item.get("n_categorical_features"),
            "train_size": split_sizes.get("train"),
            "calibration_size": split_sizes.get("calibration"),
            "test_size": split_sizes.get("test"),
            "majority_fraction": None,
            "minority_fraction": None,
            "imbalance_ratio": None,
            "label_entropy": None,
        }

    for dataset_entry in task02_results.get("datasets", []):
        slug = str(dataset_entry.get("dataset_slug") or "")
        if not slug:
            continue
        if slug not in meta:
            meta[slug] = {"dataset_slug": slug}
        prediction_csv: Optional[Path] = None
        for model_entry in dataset_entry.get("models", []):
            if model_entry.get("status") != "success":
                continue
            artifacts = model_entry.get("artifacts") or {}
            rel_path = artifacts.get("test_predictions_csv")
            if rel_path:
                candidate = task02_dir / rel_path
                if candidate.exists():
                    prediction_csv = candidate
                    break
        if prediction_csv is None:
            continue
        counts: Dict[str, int] = {}
        for row in read_csv_rows(prediction_csv):
            label = str(row.get("true_label", ""))
            counts[label] = counts.get(label, 0) + 1
        total = sum(counts.values())
        if total <= 0:
            continue
        probs = [count / total for count in sorted(counts.values(), reverse=True)]
        majority = max(probs)
        minority = min(probs)
        ratio = float(majority / minority) if minority > 0 else None
        entropy = float(-sum(p * math.log(p + 1e-12) for p in probs))
        meta[slug]["majority_fraction"] = majority
        meta[slug]["minority_fraction"] = minority
        meta[slug]["imbalance_ratio"] = ratio
        meta[slug]["label_entropy"] = entropy

    for row in meta.values():
        row["dataset_size_bin"] = dataset_size_bin(as_float(row.get("n_rows")))
        row["class_count_bin"] = class_count_bin(as_float(row.get("n_classes")))
        row["imbalance_bin"] = imbalance_bin(as_float(row.get("imbalance_ratio")))
    return meta


def build_model_summary(task02_results: Dict[str, Any], task03_results: Dict[str, Any]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    summary: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for dataset_entry in task02_results.get("datasets", []):
        dataset_slug = str(dataset_entry.get("dataset_slug") or "")
        for model_entry in dataset_entry.get("models", []):
            if model_entry.get("status") != "success":
                continue
            model_name = str(model_entry.get("model_name") or "")
            key = (dataset_slug, model_name)
            test_metrics = (model_entry.get("metrics") or {}).get("test") or {}
            summary[key] = {
                "dataset_slug": dataset_slug,
                "model_name": model_name,
                "training_source": "task_02",
                "model_family": model_family_for_name(model_name),
                "fit_seconds": model_entry.get("fit_seconds"),
                "total_seconds": model_entry.get("total_seconds"),
                "raw_test_accuracy_task02": test_metrics.get("accuracy"),
                "raw_test_log_loss_task02": test_metrics.get("log_loss"),
                "train_size": model_entry.get("train_size"),
                "calibration_size": model_entry.get("calibration_size"),
                "test_size": model_entry.get("test_size"),
            }
    fallback_task03_model = str(task03_results.get("model_name") or "task_03_model")
    for dataset_entry in task03_results.get("datasets", []):
        if dataset_entry.get("status") != "success":
            continue
        dataset_slug = str(dataset_entry.get("dataset_slug") or "")
        model_name = str(dataset_entry.get("model_name") or fallback_task03_model)
        key = (dataset_slug, model_name)
        summary[key] = {
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "training_source": "task_03",
            "model_family": model_family_for_name(model_name),
            "fit_seconds": dataset_entry.get("train_runtime_seconds"),
            "total_seconds": dataset_entry.get("runtime_seconds"),
            "raw_test_accuracy_task02": dataset_entry.get("test_accuracy"),
            "raw_test_log_loss_task02": dataset_entry.get("test_log_loss"),
            "train_size": dataset_entry.get("train_size"),
            "calibration_size": dataset_entry.get("calibration_size"),
            "test_size": dataset_entry.get("test_size"),
        }
    return summary


def load_selective_rows(path: Path) -> List[Dict[str, Any]]:
    numeric_fields = (
        "accuracy",
        "nll",
        "brier",
        "ece",
        "aurc",
        "error_auroc",
        "error_auprc",
    )
    rows: List[Dict[str, Any]] = []
    for raw in read_csv_rows(path):
        row: Dict[str, Any] = dict(raw)
        for field in numeric_fields:
            row[field] = as_float(raw.get(field))
        rows.append(row)
    return rows


def build_paired_rows(
    selective_rows: Sequence[Dict[str, Any]],
    dataset_meta: Dict[str, Dict[str, Any]],
    model_summary: Dict[Tuple[str, str], Dict[str, Any]],
) -> List[Dict[str, Any]]:
    indexed_raw: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    candidate_rows: List[Dict[str, Any]] = []
    for row in selective_rows:
        if row.get("split") != "test":
            continue
        if row.get("score_name") != "entropy":
            continue
        dataset_slug = str(row.get("dataset_slug") or "")
        model_name = str(row.get("model_name") or "")
        task_name = str(row.get("task_name") or "")
        key = (dataset_slug, model_name, task_name)
        candidate_rows.append(row)
        if row.get("calibration_method") == "raw":
            indexed_raw[key] = row

    paired_rows: List[Dict[str, Any]] = []
    for row in candidate_rows:
        calibration_method = str(row.get("calibration_method") or "")
        if calibration_method == "raw":
            continue
        dataset_slug = str(row.get("dataset_slug") or "")
        model_name = str(row.get("model_name") or "")
        task_name = str(row.get("task_name") or "")
        key = (dataset_slug, model_name, task_name)
        raw = indexed_raw.get(key)
        if raw is None:
            continue

        paired: Dict[str, Any] = {
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "task_name": task_name,
            "calibration_method": calibration_method,
            "probability_variant": row.get("probability_variant"),
            "raw_probability_variant": raw.get("probability_variant"),
        }
        for metric in ("accuracy", "nll", "brier", "ece", "aurc", "error_auroc", "error_auprc"):
            raw_value = as_float(raw.get(metric))
            calibrated_value = as_float(row.get(metric))
            paired[f"raw_{metric}"] = raw_value
            paired[f"calibrated_{metric}"] = calibrated_value
            paired[f"delta_{metric}"] = None if raw_value is None or calibrated_value is None else float(calibrated_value - raw_value)

        paired["baseline_calibration_quality"] = baseline_calibration_quality(as_float(paired.get("raw_ece")))
        delta_aurc = as_float(paired.get("delta_aurc"))
        delta_nll = as_float(paired.get("delta_nll"))
        delta_ece = as_float(paired.get("delta_ece"))
        delta_auroc = as_float(paired.get("delta_error_auroc"))
        delta_auprc = as_float(paired.get("delta_error_auprc"))

        paired["selective_improved"] = bool(delta_aurc is not None and delta_aurc < -1e-4)
        paired["ranking_improved"] = bool(
            (delta_auroc is not None and delta_auroc > 1e-2) or (delta_auprc is not None and delta_auprc > 1e-2)
        )
        paired["ranking_worse"] = bool(
            (delta_auroc is not None and delta_auroc < -1e-2) or (delta_auprc is not None and delta_auprc < -1e-2)
        )
        paired["ranking_stable"] = bool((not paired["ranking_improved"]) and (not paired["ranking_worse"]))
        paired["calibration_improved"] = bool(
            (delta_nll is not None and delta_nll < -1e-2) or (delta_ece is not None and delta_ece < -1e-2)
        )
        paired["calibration_only_signature"] = bool(paired["selective_improved"] and paired["ranking_stable"])
        paired["ranking_driven_signature"] = bool(paired["selective_improved"] and paired["ranking_improved"])
        paired["calibration_but_no_selective_gain"] = bool(paired["calibration_improved"] and (not paired["selective_improved"]))
        paired["calibration_but_worse_ranking"] = bool(paired["calibration_improved"] and paired["ranking_worse"])

        paired.update(dataset_meta.get(dataset_slug, {}))
        paired.update(model_summary.get((dataset_slug, model_name), {}))
        paired["regime_key"] = " | ".join(
            [
                str(paired.get("model_family", "unknown")),
                str(paired.get("class_count_bin", "unknown")),
                str(paired.get("imbalance_bin", "unknown")),
                str(paired.get("dataset_size_bin", "unknown")),
                str(paired.get("baseline_calibration_quality", "unknown")),
            ]
        )
        paired_rows.append(paired)
    return paired_rows


def group_rows(rows: Sequence[Dict[str, Any]], keys: Sequence[str]) -> Dict[Tuple[Any, ...], List[Dict[str, Any]]]:
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row.get(part) for part in keys)
        groups.setdefault(key, []).append(row)
    return groups


def summarize_group(rows: Sequence[Dict[str, Any]], regime_col: str) -> Dict[str, Any]:
    sample = rows[0]
    return {
        "calibration_method": sample.get("calibration_method"),
        regime_col: sample.get(regime_col),
        "n_pairs": len(rows),
        "n_datasets": len({row.get("dataset_slug") for row in rows}),
        "n_models": len({row.get("model_name") for row in rows}),
        "mean_delta_aurc": mean(row.get("delta_aurc") for row in rows),
        "median_delta_aurc": median(row.get("delta_aurc") for row in rows),
        "mean_delta_error_auroc": mean(row.get("delta_error_auroc") for row in rows),
        "median_delta_error_auroc": median(row.get("delta_error_auroc") for row in rows),
        "mean_delta_error_auprc": mean(row.get("delta_error_auprc") for row in rows),
        "mean_delta_ece": mean(row.get("delta_ece") for row in rows),
        "mean_delta_nll": mean(row.get("delta_nll") for row in rows),
        "mean_raw_ece": mean(row.get("raw_ece") for row in rows),
        "mean_raw_aurc": mean(row.get("raw_aurc") for row in rows),
        "share_selective_improved": share_true(rows, "selective_improved"),
        "share_ranking_improved": share_true(rows, "ranking_improved"),
        "share_ranking_stable": share_true(rows, "ranking_stable"),
        "share_calibration_only_signature": share_true(rows, "calibration_only_signature"),
        "share_ranking_driven_signature": share_true(rows, "ranking_driven_signature"),
        "share_calibration_but_no_selective_gain": share_true(rows, "calibration_but_no_selective_gain"),
        "share_calibration_but_worse_ranking": share_true(rows, "calibration_but_worse_ranking"),
    }


def effect_group(rows: Sequence[Dict[str, Any]], regime_col: str) -> Dict[str, Any]:
    sample = rows[0]
    ranking_components: List[float] = []
    for row in rows:
        for key in ("delta_error_auroc", "delta_error_auprc"):
            value = as_float(row.get(key))
            if value is not None:
                ranking_components.append(abs(value))

    share_cal_only = share_true(rows, "calibration_only_signature") or 0.0
    share_rank_driven = share_true(rows, "ranking_driven_signature") or 0.0
    share_sel = share_true(rows, "selective_improved") or 0.0
    if share_cal_only >= 0.5:
        effect_signature = "calibration_only_dominant"
    elif share_rank_driven >= 0.5:
        effect_signature = "ranking_assisted"
    elif share_sel < 0.5:
        effect_signature = "no_consistent_selective_gain"
    else:
        effect_signature = "mixed"

    return {
        "calibration_method": sample.get("calibration_method"),
        regime_col: sample.get(regime_col),
        "n_pairs": len(rows),
        "delta_aurc_mean": mean(row.get("delta_aurc") for row in rows),
        "delta_aurc_median": median(row.get("delta_aurc") for row in rows),
        "delta_aurc_cohen_d": cohen_d(row.get("delta_aurc") for row in rows),
        "delta_ece_mean": mean(row.get("delta_ece") for row in rows),
        "delta_ece_cohen_d": cohen_d(row.get("delta_ece") for row in rows),
        "delta_nll_mean": mean(row.get("delta_nll") for row in rows),
        "delta_nll_cohen_d": cohen_d(row.get("delta_nll") for row in rows),
        "delta_error_auroc_mean": mean(row.get("delta_error_auroc") for row in rows),
        "delta_error_auroc_cohen_d": cohen_d(row.get("delta_error_auroc") for row in rows),
        "delta_error_auprc_mean": mean(row.get("delta_error_auprc") for row in rows),
        "delta_error_auprc_cohen_d": cohen_d(row.get("delta_error_auprc") for row in rows),
        "mean_abs_delta_ranking": mean(ranking_components),
        "share_selective_improved": share_true(rows, "selective_improved"),
        "share_calibration_only_signature": share_true(rows, "calibration_only_signature"),
        "share_ranking_driven_signature": share_true(rows, "ranking_driven_signature"),
        "effect_signature": effect_signature,
    }


def make_regime_tables(rows: Sequence[Dict[str, Any]], regime_col: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    grouped = group_rows(rows, ["calibration_method", regime_col])
    ablation_rows: List[Dict[str, Any]] = []
    effect_rows: List[Dict[str, Any]] = []
    for _, group in sorted(grouped.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))):
        ablation_rows.append(summarize_group(group, regime_col))
        effect_rows.append(effect_group(group, regime_col))
    return ablation_rows, effect_rows


def method_summary(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summaries: List[Dict[str, Any]] = []
    for _, group in sorted(group_rows(rows, ["calibration_method"]).items(), key=lambda item: str(item[0][0])):
        sample = group[0]
        summaries.append(
            {
                "calibration_method": sample.get("calibration_method"),
                "n_pairs": len(group),
                "n_datasets": len({row.get("dataset_slug") for row in group}),
                "n_models": len({row.get("model_name") for row in group}),
                "mean_delta_aurc": mean(row.get("delta_aurc") for row in group),
                "median_delta_aurc": median(row.get("delta_aurc") for row in group),
                "mean_delta_error_auroc": mean(row.get("delta_error_auroc") for row in group),
                "median_delta_error_auroc": median(row.get("delta_error_auroc") for row in group),
                "mean_delta_error_auprc": mean(row.get("delta_error_auprc") for row in group),
                "mean_delta_ece": mean(row.get("delta_ece") for row in group),
                "mean_delta_nll": mean(row.get("delta_nll") for row in group),
                "share_selective_improved": share_true(group, "selective_improved"),
                "share_ranking_improved": share_true(group, "ranking_improved"),
                "share_ranking_stable": share_true(group, "ranking_stable"),
                "share_calibration_only_signature": share_true(group, "calibration_only_signature"),
                "share_ranking_driven_signature": share_true(group, "ranking_driven_signature"),
                "share_calibration_but_no_selective_gain": share_true(group, "calibration_but_no_selective_gain"),
                "share_calibration_but_worse_ranking": share_true(group, "calibration_but_worse_ranking"),
            }
        )
    return summaries


def choose_boundary(effect_tables: Dict[str, List[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    for regime_name, rows in effect_tables.items():
        for row in rows:
            score = as_float(row.get("delta_aurc_mean"))
            if score is None:
                continue
            item = dict(row)
            item["regime_name"] = regime_name
            candidates.append(item)
    if not candidates:
        return None
    best = min(candidates, key=lambda row: float(row["delta_aurc_mean"]))
    worst = max(candidates, key=lambda row: float(row["delta_aurc_mean"]))
    return {
        "regime_name": best.get("regime_name"),
        "best_group": sanitize(best),
        "worst_group": sanitize(worst),
        "best_minus_worst_delta_aurc": float(float(best["delta_aurc_mean"]) - float(worst["delta_aurc_mean"])),
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = task_dir.parent
    experiment_dir = exp_dir.parent
    project_root = find_project_root(script_path)

    task01_dir = exp_dir / "task_01"
    task02_dir = exp_dir / "task_02"
    task03_dir = exp_dir / "task_03"
    task04_dir = exp_dir / "task_04"

    manifest_path = task01_dir / "datasets" / "manifest.json"
    task02_results_path = task02_dir / "results.json"
    task03_results_path = task03_dir / "results.json"
    selective_metrics_path = task04_dir / "outputs" / "tables" / "selective_metrics.csv"
    calibration_metrics_path = task04_dir / "outputs" / "tables" / "calibration_metrics.csv"

    required = {
        "task_01_manifest": manifest_path,
        "task_02_results": task02_results_path,
        "task_03_results": task03_results_path,
        "task_04_selective_metrics": selective_metrics_path,
        "task_04_calibration_metrics": calibration_metrics_path,
    }
    validate_required(required)

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    safe_print("Loading task inputs...")
    manifest = load_json(manifest_path)
    task02_results = load_json(task02_results_path)
    task03_results = load_json(task03_results_path)

    safe_print("Building dataset metadata and model-family summaries...")
    dataset_meta = build_dataset_meta(manifest, task02_results, task02_dir)
    model_summary = build_model_summary(task02_results, task03_results)

    safe_print("Reading task_04 selective metrics and pairing raw versus calibrated entropy rows...")
    selective_rows = load_selective_rows(selective_metrics_path)
    paired_rows = build_paired_rows(selective_rows, dataset_meta, model_summary)
    if not paired_rows:
        raise RuntimeError("No paired entropy rows were produced from task_04 selective metrics.")
    paired_rows.sort(key=lambda row: (str(row.get("calibration_method")), str(row.get("dataset_slug")), str(row.get("model_name"))))

    paired_path = tables_dir / "paired_entropy_metrics.csv"
    write_csv(paired_path, paired_rows)

    safe_print("Extracting failure cases where calibration improves but selective behavior does not...")
    failure_cases = [
        row
        for row in paired_rows
        if row.get("calibration_but_no_selective_gain") or row.get("calibration_but_worse_ranking")
    ]
    failure_cases.sort(
        key=lambda row: (
            str(row.get("calibration_method")),
            as_float(row.get("delta_aurc")) if as_float(row.get("delta_aurc")) is not None else 0.0,
            as_float(row.get("delta_ece")) if as_float(row.get("delta_ece")) is not None else 0.0,
            as_float(row.get("delta_nll")) if as_float(row.get("delta_nll")) is not None else 0.0,
        )
    )
    failure_cases_path = tables_dir / "failure_cases.csv"
    write_csv(failure_cases_path, failure_cases)

    regime_columns = [
        "model_family",
        "class_count_bin",
        "imbalance_bin",
        "dataset_size_bin",
        "baseline_calibration_quality",
        "regime_key",
    ]
    regime_tables: Dict[str, List[Dict[str, Any]]] = {}
    effect_tables: Dict[str, List[Dict[str, Any]]] = {}

    safe_print("Writing subgroup ablation tables...")
    for regime_col in regime_columns:
        ablation_rows, effect_rows = make_regime_tables(paired_rows, regime_col)
        regime_tables[regime_col] = ablation_rows
        effect_tables[regime_col] = effect_rows
        write_csv(tables_dir / f"ablation_by_{regime_col}.csv", ablation_rows)
        write_csv(tables_dir / f"effect_sizes_by_{regime_col}.csv", effect_rows)

    safe_print("Computing overall operational-signature summary...")
    selective_improvement_rows = sum(1 for row in paired_rows if row.get("selective_improved"))
    calibration_only_rows = sum(1 for row in paired_rows if row.get("calibration_only_signature"))
    ranking_driven_rows = sum(1 for row in paired_rows if row.get("ranking_driven_signature"))
    calibration_only_share = None
    if selective_improvement_rows > 0:
        calibration_only_share = float(calibration_only_rows / selective_improvement_rows)

    top_calibration_only = [row for row in paired_rows if row.get("calibration_only_signature")]
    top_calibration_only.sort(
        key=lambda row: (
            as_float(row.get("delta_aurc")) if as_float(row.get("delta_aurc")) is not None else 0.0,
            as_float(row.get("delta_ece")) if as_float(row.get("delta_ece")) is not None else 0.0,
            as_float(row.get("delta_nll")) if as_float(row.get("delta_nll")) is not None else 0.0,
        )
    )

    results = {
        "status": "success",
        "script_dir": str(task_dir),
        "experiment_dir": str(experiment_dir),
        "project_root": str(project_root),
        "inputs": {name: str(path) for name, path in required.items()},
        "row_counts": {
            "paired_entropy_rows": len(paired_rows),
            "failure_case_rows": len(failure_cases),
            "dataset_count": len({row.get("dataset_slug") for row in paired_rows}),
            "model_count": len({row.get("model_name") for row in paired_rows}),
        },
        "operational_signature": {
            "selective_improvement_rows": selective_improvement_rows,
            "calibration_only_signature_rows": calibration_only_rows,
            "ranking_driven_signature_rows": ranking_driven_rows,
            "calibration_only_share_of_selective_improvements": calibration_only_share,
        },
        "method_summary": sanitize(method_summary(paired_rows)),
        "regime_boundary": sanitize(choose_boundary(effect_tables)),
        "top_calibration_only_cases": sanitize(top_calibration_only[:10]),
        "table_paths": {
            "paired_entropy_metrics": str(paired_path.relative_to(task_dir)),
            "failure_cases": str(failure_cases_path.relative_to(task_dir)),
            **{
                f"ablation_by_{name}": str((tables_dir / f"ablation_by_{name}.csv").relative_to(task_dir))
                for name in regime_columns
            },
            **{
                f"effect_sizes_by_{name}": str((tables_dir / f"effect_sizes_by_{name}.csv").relative_to(task_dir))
                for name in regime_columns
            },
        },
    }
    write_json(task_dir / "results.json", sanitize(results))

    safe_print(f"Wrote paired table: {paired_path}")
    safe_print(f"Wrote failure cases: {failure_cases_path}")
    safe_print(f"Wrote results summary: {task_dir / 'results.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        script_path = Path(__file__).resolve()
        try:
            project_root = str(find_project_root(script_path))
        except Exception:
            project_root = None
        error_payload = {
            "status": "error",
            "script_dir": str(script_path.parent),
            "project_root": project_root,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(script_path.parent / "results.json", sanitize(error_payload))
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        safe_print(traceback.format_exc())
        raise SystemExit(1)