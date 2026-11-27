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
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
except Exception as exc:  # pragma: no cover
    np = None
    NUMPY_IMPORT_ERROR = exc
else:
    NUMPY_IMPORT_ERROR = None

try:
    import pandas as pd
except Exception as exc:  # pragma: no cover
    pd = None
    PANDAS_IMPORT_ERROR = exc
else:
    PANDAS_IMPORT_ERROR = None


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def fail(msg, code=1):
    safe_print(msg)
    raise SystemExit(code)


def detect_project_root():
    return Path(__file__).resolve().parent.parent.parent


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow(row)


def load_npz(path):
    if np is None:
        raise RuntimeError(f"numpy is required to load {path}: {NUMPY_IMPORT_ERROR}")
    data = np.load(path, allow_pickle=True)
    out = {}
    for k in data.files:
        v = data[k]
        if hasattr(v, "tolist") and v.dtype != object:
            out[k] = v
        else:
            out[k] = v.tolist()
    return out


def as_array(x):
    if np is None:
        return x
    return np.asarray(x)


def infer_score_key(arrays):
    candidates = [
        "max_probability",
        "margin",
        "probabilities",
        "scores",
        "score",
        "logits",
    ]
    for key in candidates:
        if key in arrays:
            arr = as_array(arrays[key])
            if arr.ndim == 1:
                return key
            if arr.ndim == 2 and key in ("probabilities", "logits"):
                return key
    for key, val in arrays.items():
        arr = as_array(val)
        if arr.ndim == 1 and arr.dtype.kind in "if":
            return key
        if arr.ndim == 2 and arr.dtype.kind in "if":
            return key
    raise ValueError(f"Could not infer score key from: {list(arrays.keys())}")


def extract_predictions(arrays):
    labels = None
    for key in ("labels", "y_true", "targets", "target"):
        if key in arrays:
            labels = as_array(arrays[key]).astype(int)
            break
    if labels is None:
        raise ValueError("Missing labels in npz")
    pred = None
    for key in ("predicted_labels", "predictions", "preds", "prediction"):
        if key in arrays:
            pred = as_array(arrays[key]).astype(int)
            break
    score_key = infer_score_key(arrays)
    score = as_array(arrays[score_key])
    probs = None
    if "probabilities" in arrays:
        probs = as_array(arrays["probabilities"])
    elif score.ndim == 2:
        probs = score
    return labels, pred, score_key, score, probs


def class_names_from_arrays(arrays, n_classes):
    for key in ("classes", "class_names"):
        if key in arrays:
            vals = arrays[key]
            if isinstance(vals, np.ndarray):
                vals = vals.tolist()
            vals = list(vals)
            if len(vals) == n_classes:
                return [str(v) for v in vals]
    return [str(i) for i in range(n_classes)]


def normalize_scores(score, score_key, probs, pred):
    arr = as_array(score)
    if arr.ndim == 2:
        if score_key == "probabilities":
            return 1.0 - np.max(arr, axis=1), "1-max_probability"
        if score_key == "logits":
            if probs is not None:
                return 1.0 - np.max(probs, axis=1), "1-max_softmax"
            exp = np.exp(arr - np.max(arr, axis=1, keepdims=True))
            p = exp / np.clip(exp.sum(axis=1, keepdims=True), 1e-12, None)
            return 1.0 - np.max(p, axis=1), "1-max_softmax"
    if score_key == "margin":
        return -arr.astype(float), "negative_margin"
    if score_key == "max_probability":
        return 1.0 - arr.astype(float), "1-max_probability"
    if arr.ndim == 1:
        return arr.astype(float), score_key
    if pred is not None:
        return 1.0 - np.max(probs, axis=1), "1-max_softmax"
    raise ValueError(f"Cannot normalize score key {score_key}")


def qhat(values, alpha):
    if len(values) == 0:
        return math.inf
    vals = np.sort(np.asarray(values, dtype=float))
    k = int(math.ceil((len(vals) + 1) * (1.0 - alpha))) - 1
    k = min(max(k, 0), len(vals) - 1)
    return float(vals[k])


def fit_thresholds(scores, labels, conditioning, alpha):
    thresholds = {}
    global_threshold = qhat(scores, alpha)
    thresholds["__global__"] = global_threshold
    for cls in np.unique(conditioning):
        mask = conditioning == cls
        thresholds[int(cls)] = qhat(scores[mask], alpha)
    return thresholds


def predict_accept(scores, conditioning, thresholds):
    out = np.zeros_like(scores, dtype=bool)
    global_threshold = thresholds["__global__"]
    for i, (s, c) in enumerate(zip(scores, conditioning)):
        thr = thresholds.get(int(c), global_threshold)
        out[i] = s <= thr
    return out


def compute_metrics(labels, pred, accept, scores, threshold, classes):
    n = len(labels)
    accepted = accept.astype(bool)
    coverage = float(np.mean(accepted)) if n else float("nan")
    risk = float(np.mean((pred != labels)[accepted])) if accepted.any() else float("nan")
    overall_acc = float(np.mean(pred == labels)) if n else float("nan")
    accepted_acc = float(np.mean(pred[accepted] == labels[accepted])) if accepted.any() else float("nan")
    per_class = []
    for c in classes:
        m = labels == c
        cls_n = int(m.sum())
        cls_accept = float(np.mean(accepted[m])) if cls_n else float("nan")
        cls_disp = float(np.std(scores[m], ddof=0)) if cls_n else float("nan")
        cls_err = float(np.mean(pred[m] != labels[m])) if cls_n else float("nan")
        per_class.append(
            {
                "class": int(c),
                "count": cls_n,
                "accept_rate": cls_accept,
                "dispersion": cls_disp,
                "raw_error_rate": cls_err,
            }
        )
    accept_rates = np.array([r["accept_rate"] for r in per_class if not math.isnan(r["accept_rate"])], dtype=float)
    dispersion = np.array([r["dispersion"] for r in per_class if not math.isnan(r["dispersion"])], dtype=float)
    return {
        "n": n,
        "coverage": coverage,
        "risk": risk,
        "overall_accuracy": overall_acc,
        "accepted_accuracy": accepted_acc,
        "threshold": float(threshold),
        "acceptance_rate_std": float(np.std(accept_rates, ddof=0)) if accept_rates.size else float("nan"),
        "acceptance_rate_range": float(np.max(accept_rates) - np.min(accept_rates)) if accept_rates.size else float("nan"),
        "score_dispersion_mean": float(np.mean(dispersion)) if dispersion.size else float("nan"),
        "score_dispersion_std": float(np.std(dispersion, ddof=0)) if dispersion.size else float("nan"),
        "per_class": per_class,
    }


def summarize_group(metrics_by_group):
    rows = []
    for g, vals in metrics_by_group.items():
        rows.append(
            {
                "group": g,
                "n_runs": len(vals),
                "mean_coverage": float(np.mean([v["coverage"] for v in vals])),
                "mean_risk": float(np.mean([v["risk"] for v in vals])),
                "mean_acceptance_rate_std": float(np.mean([v["acceptance_rate_std"] for v in vals])),
                "mean_score_dispersion_mean": float(np.mean([v["score_dispersion_mean"] for v in vals])),
            }
        )
    return rows


def main():
    root = detect_project_root()
    task_dir = Path(__file__).resolve().parent
    out_dir = task_dir
    safe_print(f"Project root: {root}")
    safe_print(f"Task dir: {task_dir}")

    schema_path = root / "exp" / "task_04" / "artifact_schema_summary.csv"
    if not schema_path.exists():
        schema_path = root / "exp" / "task_02" / "artifact_schema_summary.csv"
    if not schema_path.exists():
        fail(f"Missing artifact schema summary: {schema_path}")

    if pd is None:
        fail(f"pandas is required for this script: {PANDAS_IMPORT_ERROR}")

    schema = pd.read_csv(schema_path)
    required_cols = {"dataset_slug", "model_name", "split", "path", "n_classes"}
    if not required_cols.issubset(schema.columns):
        fail(f"Schema missing required columns: {sorted(required_cols - set(schema.columns))}")

    val_rows = schema[schema["split"] == "validation"].copy()
    test_rows = schema[schema["split"] == "test"].copy()
    if val_rows.empty or test_rows.empty:
        fail("Need both validation and test score files.")

    alpha = 0.1
    target_cov = 1.0 - alpha
    summaries = []
    comparison_rows = []
    ablation_rows = []
    per_class_rows = []
    seeds = []

    merged = val_rows.merge(
        test_rows,
        on=["dataset_slug", "model_name"],
        how="inner",
        suffixes=("_val", "_test"),
        validate="one_to_one",
    )

    for _, row in merged.iterrows():
        val = {
            "dataset_slug": row["dataset_slug"],
            "model_name": row["model_name"],
            "path": row["path_val"],
            "n_classes": row["n_classes_val"],
        }
        test = {
            "dataset_slug": row["dataset_slug"],
            "model_name": row["model_name"],
            "path": row["path_test"],
            "n_classes": row["n_classes_test"],
        }
        dataset = str(val["dataset_slug"])
        model = str(val["model_name"])
        val_data = load_npz(Path(val["path"]))
        test_data = load_npz(Path(test["path"]))
        y_val, pred_val, score_key_val, score_val, probs_val = extract_predictions(val_data)
        y_test, pred_test, score_key_test, score_test, probs_test = extract_predictions(test_data)
        if len(y_val) != len(y_test):
            safe_print(f"Skipping {dataset}/{model}: val/test size mismatch")
            continue
        score_val_1d, norm_name = normalize_scores(score_val, score_key_val, probs_val, pred_val)
        score_test_1d, _ = normalize_scores(score_test, score_key_test, probs_test, pred_test)
        n_classes = int(val["n_classes"])
        classes = np.arange(n_classes)
        pred_val = pred_val if pred_val is not None else np.argmax(probs_val, axis=1)
        pred_test = pred_test if pred_test is not None else np.argmax(probs_test, axis=1)

        global_thr = qhat(score_val_1d, alpha)
        global_accept = score_test_1d <= global_thr
        global_metrics = compute_metrics(y_test, pred_test, global_accept, score_test_1d, global_thr, classes)
        global_metrics["method"] = "global_threshold"

        pred_thresholds = fit_thresholds(score_val_1d, y_val, pred_val, alpha)
        pred_accept = predict_accept(score_test_1d, pred_test, pred_thresholds)
        pred_thr = float(np.mean([v for k, v in pred_thresholds.items() if k != "__global__"]))
        pred_metrics = compute_metrics(y_test, pred_test, pred_accept, score_test_1d, pred_thr, classes)
        pred_metrics["method"] = "predicted_class_threshold"

        true_thresholds = fit_thresholds(score_val_1d, y_val, y_val, alpha)
        true_accept = predict_accept(score_test_1d, y_test, true_thresholds)
        true_thr = float(np.mean([v for k, v in true_thresholds.items() if k != "__global__"]))
        true_metrics = compute_metrics(y_test, pred_test, true_accept, score_test_1d, true_thr, classes)
        true_metrics["method"] = "true_class_threshold"

        hybrid_cond_val = np.where(pred_val == y_val, y_val, pred_val)
        hybrid_cond_test = np.where(pred_test == y_test, y_test, pred_test)
        hybrid_thresholds = fit_thresholds(score_val_1d, y_val, hybrid_cond_val, alpha)
        hybrid_accept = predict_accept(score_test_1d, hybrid_cond_test, hybrid_thresholds)
        hybrid_thr = float(np.mean([v for k, v in hybrid_thresholds.items() if k != "__global__"]))
        hybrid_metrics = compute_metrics(y_test, pred_test, hybrid_accept, score_test_1d, hybrid_thr, classes)
        hybrid_metrics["method"] = "hybrid_conditioning"

        comparison_rows.append(
            {
                "dataset_slug": dataset,
                "model_name": model,
                "score_key": norm_name,
                "global_coverage": global_metrics["coverage"],
                "global_risk": global_metrics["risk"],
                "predicted_class_coverage": pred_metrics["coverage"],
                "predicted_class_risk": pred_metrics["risk"],
                "delta_coverage_pred": pred_metrics["coverage"] - global_metrics["coverage"],
                "delta_risk_pred": pred_metrics["risk"] - global_metrics["risk"],
                "predicted_class_acceptance_std": pred_metrics["acceptance_rate_std"],
                "predicted_class_dispersion_mean": pred_metrics["score_dispersion_mean"],
            }
        )
        ablation_rows.append(
            {
                "dataset_slug": dataset,
                "model_name": model,
                "predicted_class_coverage": pred_metrics["coverage"],
                "true_class_coverage": true_metrics["coverage"],
                "hybrid_coverage": hybrid_metrics["coverage"],
                "delta_cov_true_minus_pred": true_metrics["coverage"] - pred_metrics["coverage"],
                "delta_cov_hybrid_minus_pred": hybrid_metrics["coverage"] - pred_metrics["coverage"],
                "predicted_class_acceptance_std": pred_metrics["acceptance_rate_std"],
                "true_class_acceptance_std": true_metrics["acceptance_rate_std"],
                "hybrid_acceptance_std": hybrid_metrics["acceptance_rate_std"],
                "predicted_class_dispersion_mean": pred_metrics["score_dispersion_mean"],
                "true_class_dispersion_mean": true_metrics["score_dispersion_mean"],
                "hybrid_dispersion_mean": hybrid_metrics["score_dispersion_mean"],
            }
        )
        for row in pred_metrics["per_class"]:
            per_class_rows.append(
                {
                    "dataset_slug": dataset,
                    "model_name": model,
                    "conditioning": "predicted_class",
                    **row,
                }
            )
        for row in true_metrics["per_class"]:
            per_class_rows.append(
                {
                    "dataset_slug": dataset,
                    "model_name": model,
                    "conditioning": "true_class",
                    **row,
                }
            )
        summaries.append(
            {
                "dataset_slug": dataset,
                "model_name": model,
                "global": global_metrics,
                "predicted_class": pred_metrics,
                "true_class": true_metrics,
                "hybrid": hybrid_metrics,
            }
        )

    if not comparison_rows:
        fail("No matched validation/test pairs were processed.")

    comparison_df = pd.DataFrame(comparison_rows)
    ablation_df = pd.DataFrame(ablation_rows)
    per_class_df = pd.DataFrame(per_class_rows)

    comp_path = out_dir / "baseline_comparison.csv"
    abl_path = out_dir / "conditioning_ablation.csv"
    per_class_path = out_dir / "per_class_acceptance_metrics.csv"
    summary_path = out_dir / "results.json"
    reseed_path = out_dir / "research_seed.json"

    comparison_df.to_csv(comp_path, index=False)
    ablation_df.to_csv(abl_path, index=False)
    per_class_df.to_csv(per_class_path, index=False)

    comparison_summary = {
        "mean_delta_coverage_pred": float(comparison_df["delta_coverage_pred"].mean()),
        "mean_delta_risk_pred": float(comparison_df["delta_risk_pred"].mean()),
        "mean_predicted_class_acceptance_std": float(comparison_df["predicted_class_acceptance_std"].mean()),
    }
    ablation_summary = {
        "mean_delta_cov_true_minus_pred": float(ablation_df["delta_cov_true_minus_pred"].mean()),
        "mean_delta_cov_hybrid_minus_pred": float(ablation_df["delta_cov_hybrid_minus_pred"].mean()),
        "mean_predicted_class_acceptance_std": float(ablation_df["predicted_class_acceptance_std"].mean()),
        "mean_true_class_acceptance_std": float(ablation_df["true_class_acceptance_std"].mean()),
        "mean_hybrid_acceptance_std": float(ablation_df["hybrid_acceptance_std"].mean()),
    }

    invalid = []
    if abs(comparison_summary["mean_delta_coverage_pred"]) > 0.08:
        invalid.append("predicted-class baseline deviates materially from target coverage")
    if ablation_summary["mean_true_class_acceptance_std"] > ablation_summary["mean_predicted_class_acceptance_std"] + 0.02:
        seeds.append(
            {
                "title": "True-class conditioning is less uniform than predicted-class conditioning",
                "summary": "On held-out outputs, conditioning thresholds on true labels increases acceptance-rate dispersion relative to predicted-class conditioning, suggesting that the seemingly stronger oracle rule does not better equalize class-specific selectivity.",
                "seed_type": "subgroup_reversal",
                "trigger": "true_class_acceptance_std > predicted_class_acceptance_std by a non-trivial margin",
                "follow_up_questions": [
                    "Does the reversal persist when conditioning is computed only on validation labels and applied to test predictions?",
                    "Is the effect concentrated in low-frequency classes or only in datasets with fewer classes?",
                ],
                "tags": ["conditioning", "selective_conformal", "heterogeneity", "class_imbalance"],
                "confidence": 0.62,
                "evidence_paths": [str(per_class_path), str(abl_path)],
            }
        )

    outputs = {
        "baseline_comparison_csv": str(comp_path),
        "conditioning_ablation_csv": str(abl_path),
        "per_class_acceptance_metrics_csv": str(per_class_path),
    }
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok",
        "task": "heterogeneity_aware_selective_baseline",
        "task_dir": str(task_dir),
        "project_root": str(root),
        "alpha": alpha,
        "target_coverage": target_cov,
        "n_pairs": len(comparison_rows),
        "outputs": outputs,
        "comparison_summary": comparison_summary,
        "ablation_summary": ablation_summary,
        "results_preview": summaries[:5],
        "warnings": invalid,
        "errors": [],
    }
    if seeds:
        result["research_seeds"] = seeds
        write_json(reseed_path, seeds if len(seeds) > 1 else seeds[0])
        result["research_seed_paths"] = [str(reseed_path)]
    write_json(summary_path, result)
    safe_print(f"Wrote {comp_path}")
    safe_print(f"Wrote {abl_path}")
    safe_print(f"Wrote {per_class_path}")
    safe_print(f"Wrote {summary_path}")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise