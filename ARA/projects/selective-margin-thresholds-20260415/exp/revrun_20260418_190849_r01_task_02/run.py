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
import os
import sys
import traceback
from dataclasses import dataclass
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


try:
    import numpy as np
    import pandas as pd
except Exception as exc:
    safe_print(f"Failed to import required packages: {exc}")
    result = {
        "status": "error",
        "error": f"Failed to import required packages: {exc}",
        "traceback": traceback.format_exc(),
    }
    Path("results.json").write_text(json.dumps(result, indent=2))
    raise


BOOTSTRAP_REPS = 200
PERMUTATION_REPS = 5000
RNG_SEED = 42
DEFAULT_TARGET_COVERAGES = [0.60, 0.70, 0.80, 0.90, 0.95]


@dataclass
class RunArtifacts:
    canonical_dataset: str
    dataset_slug: str
    task_type: str
    class_count: int
    model_name: str
    seed: Optional[int]
    test_calibrated_path: Optional[Path]
    validation_calibrated_path: Optional[Path]
    metrics_json_path: Optional[Path]
    thresholds_json_path: Optional[Path]
    source_trail: str


def find_project_context(script_path: Path) -> Dict[str, Path]:
    current = script_path.resolve()
    for parent in [current.parent] + list(current.parents):
        candidates = list(parent.glob("revrun_*_task_01/benchmark_audit.csv"))
        if candidates:
            task01_dir = candidates[0].parent
            return {
                "task_dir": current.parent,
                "exp_dir": parent,
                "project_root": parent.parent,
                "task01_dir": task01_dir,
                "benchmark_audit_csv": candidates[0],
                "artifact_inventory_json": task01_dir / "artifact_inventory.json",
            }
    raise FileNotFoundError("Could not locate sibling task_01 audit artifacts from script path.")


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def parse_jsonish(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    text = str(value).strip()
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception:
        return default


def read_audit_table(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "canonical_dataset" not in df.columns:
        raise ValueError(f"Missing canonical_dataset in {path}")
    return df


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def resolve_path(exp_dir: Path, raw_value: Any) -> Optional[Path]:
    if not raw_value or not isinstance(raw_value, str):
        return None
    path = Path(raw_value)
    if path.is_absolute():
        return path if path.exists() else None
    candidate = exp_dir / path
    return candidate if candidate.exists() else None


def infer_model_name(run_dict: Dict[str, Any]) -> str:
    for key in ["model_name", "model", "baseline", "estimator_name"]:
        value = run_dict.get(key)
        if value:
            return str(value)
    split_info = run_dict.get("splits", {})
    for split_name in ["test", "validation"]:
        split_dict = split_info.get(split_name, {})
        for value in split_dict.values():
            if isinstance(value, str):
                parts = Path(value).parts
                if len(parts) >= 3:
                    return parts[-2]
    return "unknown_model"


def collect_run_artifacts(
    inventory: Any,
    exp_dir: Path,
    audited: pd.DataFrame,
) -> List[RunArtifacts]:
    canonical_meta = audited.set_index("canonical_dataset").to_dict(orient="index")
    records: List[RunArtifacts] = []

    def visit(node: Any, trail: str, dataset_slug_hint: Optional[str], canonical_hint: Optional[str]) -> None:
        if isinstance(node, dict):
            next_dataset_slug = dataset_slug_hint
            next_canonical = canonical_hint
            if trail.endswith(".dataset_variants") or trail.endswith(".runs"):
                pass
            if "calibrated_predictions" in node or "task04_metrics_json" in node:
                calibrated = node.get("calibrated_predictions", {})
                temperature = calibrated.get("temperature", {}) if isinstance(calibrated, dict) else {}
                none_paths = calibrated.get("none", {}) if isinstance(calibrated, dict) else {}
                test_path = resolve_path(exp_dir, temperature.get("test")) or resolve_path(exp_dir, none_paths.get("test"))
                val_path = resolve_path(exp_dir, temperature.get("validation")) or resolve_path(exp_dir, none_paths.get("validation"))
                metrics_json = None
                thresholds_json = None
                metrics_map = node.get("task04_metrics_json", {})
                thresholds_map = node.get("task04_thresholds_json", {})
                if isinstance(metrics_map, dict):
                    metrics_json = resolve_path(exp_dir, metrics_map.get("temperature")) or resolve_path(exp_dir, metrics_map.get("none"))
                if isinstance(thresholds_map, dict):
                    thresholds_json = resolve_path(exp_dir, thresholds_map.get("temperature")) or resolve_path(exp_dir, thresholds_map.get("none"))
                dataset_slug = next_dataset_slug or "unknown_dataset"
                canonical_dataset = next_canonical or dataset_slug.split("-")[0]
                if canonical_dataset in canonical_meta and (test_path or val_path):
                    meta = canonical_meta[canonical_dataset]
                    class_count = int(float(meta.get("class_count") or 0) or 0)
                    records.append(
                        RunArtifacts(
                            canonical_dataset=canonical_dataset,
                            dataset_slug=dataset_slug,
                            task_type=str(meta.get("task_type") or "unknown"),
                            class_count=class_count,
                            model_name=infer_model_name(node),
                            seed=int(node["seed"]) if str(node.get("seed", "")).strip().isdigit() else None,
                            test_calibrated_path=test_path,
                            validation_calibrated_path=val_path,
                            metrics_json_path=metrics_json,
                            thresholds_json_path=thresholds_json,
                            source_trail=trail,
                        )
                    )
            for key, value in node.items():
                child_dataset_slug = next_dataset_slug
                child_canonical = next_canonical
                if ".dataset_variants" in trail:
                    child_dataset_slug = key
                elif trail == "root" and key in canonical_meta:
                    child_canonical = key
                visit(value, f"{trail}.{key}", child_dataset_slug, child_canonical)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                visit(value, f"{trail}[{index}]", dataset_slug_hint, canonical_hint)

    visit(inventory, "root", None, None)

    dedup: Dict[Tuple[str, str, str, Optional[int], Optional[str], Optional[str]], RunArtifacts] = {}
    for record in records:
        key = (
            record.canonical_dataset,
            record.dataset_slug,
            record.model_name,
            record.seed,
            str(record.test_calibrated_path) if record.test_calibrated_path else None,
            str(record.validation_calibrated_path) if record.validation_calibrated_path else None,
        )
        dedup[key] = record
    return list(dedup.values())


def load_npz_predictions(path: Path) -> Dict[str, Any]:
    data = np.load(path, allow_pickle=True)
    arrays: Dict[str, Any] = {key: data[key] for key in data.files}
    data.close()
    return arrays


def normalize_probabilities(probabilities: np.ndarray) -> np.ndarray:
    probs = np.asarray(probabilities, dtype=float)
    if probs.ndim == 1:
        probs = np.stack([1.0 - probs, probs], axis=1)
    row_sums = probs.sum(axis=1, keepdims=True)
    valid = row_sums.squeeze(-1) > 0
    probs = probs.copy()
    probs[~valid] = 1.0 / probs.shape[1]
    probs[valid] = probs[valid] / row_sums[valid]
    return np.clip(probs, 1e-12, 1.0)


def prepare_arrays(arrays: Dict[str, Any]) -> Dict[str, Any]:
    if "probabilities" not in arrays or "targets" not in arrays:
        raise ValueError(f"NPZ missing required keys. Available keys: {sorted(arrays)}")
    probs = normalize_probabilities(arrays["probabilities"])
    targets = np.asarray(arrays["targets"]).astype(int)
    if probs.shape[0] != targets.shape[0]:
        raise ValueError("Prediction and target lengths do not match.")
    row_ids = np.asarray(arrays["row_ids"]) if "row_ids" in arrays else np.arange(len(targets))
    predicted = probs.argmax(axis=1)
    sorted_probs = np.sort(probs, axis=1)
    top1 = sorted_probs[:, -1]
    top2 = sorted_probs[:, -2] if probs.shape[1] > 1 else np.zeros_like(top1)
    margin = top1 - top2
    correct = (predicted == targets).astype(float)
    true_prob = probs[np.arange(len(targets)), targets]
    return {
        "probabilities": probs,
        "targets": targets,
        "row_ids": row_ids,
        "predicted": predicted,
        "max_probability": top1,
        "margin": margin,
        "correct": correct,
        "true_probability": true_prob,
        "class_count": probs.shape[1],
    }


def quantile_threshold_for_coverage(scores: np.ndarray, target_coverage: float) -> float:
    scores = np.asarray(scores, dtype=float)
    if scores.size == 0:
        return float("nan")
    target_coverage = min(max(float(target_coverage), 0.0), 1.0)
    if target_coverage <= 0.0:
        return float(np.nextafter(scores.max(), np.inf))
    if target_coverage >= 1.0:
        return float(scores.min())
    k = int(math.ceil((1.0 - target_coverage) * scores.size))
    if k <= 0:
        return float(scores.min())
    k = min(k, scores.size - 1)
    partitioned = np.partition(scores, k)
    return float(partitioned[k])


def selective_metrics_from_accept(correct: np.ndarray, accepted: np.ndarray) -> Dict[str, float]:
    accepted = np.asarray(accepted, dtype=bool)
    accepted_count = int(accepted.sum())
    coverage = float(accepted.mean()) if accepted.size else float("nan")
    if accepted_count == 0:
        return {
            "coverage": coverage,
            "accepted_count": accepted_count,
            "selective_risk": float("nan"),
            "selective_accuracy": float("nan"),
        }
    selective_accuracy = float(correct[accepted].mean())
    return {
        "coverage": coverage,
        "accepted_count": accepted_count,
        "selective_risk": float(1.0 - selective_accuracy),
        "selective_accuracy": selective_accuracy,
    }


def aurc_curve(scores: np.ndarray, correct: np.ndarray) -> Dict[str, Any]:
    if scores.size == 0:
        return {"aurc": float("nan"), "coverage": [], "risk": []}
    order = np.argsort(-scores, kind="mergesort")
    sorted_correct = correct[order]
    coverage = np.arange(1, len(sorted_correct) + 1, dtype=float) / float(len(sorted_correct))
    cumulative_errors = np.cumsum(1.0 - sorted_correct)
    risk = cumulative_errors / np.arange(1, len(sorted_correct) + 1, dtype=float)
    aurc = float(np.trapezoid(risk, coverage))
    return {"aurc": aurc, "coverage": coverage.tolist(), "risk": risk.tolist()}


def compute_conformal_threshold(nonconformity: np.ndarray, target_coverage: float) -> float:
    alpha = 1.0 - float(target_coverage)
    scores = np.sort(np.asarray(nonconformity, dtype=float))
    n = scores.size
    if n == 0:
        return float("nan")
    rank = int(math.ceil((n + 1) * (1.0 - alpha))) - 1
    rank = min(max(rank, 0), n - 1)
    return float(scores[rank])


def conformal_acceptance(probabilities: np.ndarray, qhat: float) -> np.ndarray:
    tau = 1.0 - float(qhat)
    included = probabilities >= tau
    return included.sum(axis=1) == 1


def conformal_curve_proxy(probabilities: np.ndarray, correct: np.ndarray) -> Dict[str, Any]:
    top1 = probabilities.max(axis=1)
    if probabilities.shape[1] == 1:
        return aurc_curve(top1, correct)
    sorted_probs = np.sort(probabilities, axis=1)
    top2 = sorted_probs[:, -2]
    score = np.clip(top1 - top2, 0.0, 1.0)
    return aurc_curve(score, correct)


def bootstrap_ci(samples: Sequence[float]) -> Tuple[float, float]:
    arr = np.asarray([x for x in samples if np.isfinite(x)], dtype=float)
    if arr.size == 0:
        return float("nan"), float("nan")
    return float(np.quantile(arr, 0.025)), float(np.quantile(arr, 0.975))


def paired_sign_permutation_test(deltas: Sequence[float], rng: np.random.Generator, reps: int = PERMUTATION_REPS) -> Dict[str, Any]:
    arr = np.asarray([x for x in deltas if np.isfinite(x)], dtype=float)
    n = int(arr.size)
    if n == 0:
        return {"n": 0, "observed_mean": float("nan"), "p_value": float("nan")}
    observed = float(arr.mean())
    signs = rng.choice([-1.0, 1.0], size=(reps, n))
    perm_means = (signs * arr[None, :]).mean(axis=1)
    p_value = float((np.sum(np.abs(perm_means) >= abs(observed)) + 1) / (reps + 1))
    return {"n": n, "observed_mean": observed, "p_value": p_value}


def stringify_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): stringify_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [stringify_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [stringify_jsonable(v) for v in value]
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return value


def metric_entry(base: Dict[str, Any], prefix: str, payload: Dict[str, Any]) -> None:
    for key, value in payload.items():
        base[f"{prefix}_{key}"] = value


def build_dataset_results(
    record: RunArtifacts,
    test_arrays: Dict[str, Any],
    val_arrays: Dict[str, Any],
    target_coverages: List[float],
    rng: np.random.Generator,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    correct_test = test_arrays["correct"]
    correct_val = val_arrays["correct"]
    probs_test = test_arrays["probabilities"]
    probs_val = val_arrays["probabilities"]

    rules: Dict[str, Dict[str, Any]] = {
        "calibrated_margin": {
            "curve": aurc_curve(test_arrays["margin"], correct_test),
        },
        "calibrated_confidence": {
            "curve": aurc_curve(test_arrays["max_probability"], correct_test),
        },
        "split_conformal_singleton": {
            "curve": conformal_curve_proxy(probs_test, correct_test),
        },
    }

    val_nonconformity = 1.0 - val_arrays["true_probability"]

    for coverage in target_coverages:
        margin_threshold = quantile_threshold_for_coverage(val_arrays["margin"], coverage)
        margin_accept = test_arrays["margin"] >= margin_threshold
        rules["calibrated_margin"][coverage] = {
            "threshold": float(margin_threshold),
            **selective_metrics_from_accept(correct_test, margin_accept),
        }

        conf_threshold = quantile_threshold_for_coverage(val_arrays["max_probability"], coverage)
        conf_accept = test_arrays["max_probability"] >= conf_threshold
        rules["calibrated_confidence"][coverage] = {
            "threshold": float(conf_threshold),
            **selective_metrics_from_accept(correct_test, conf_accept),
        }

        qhat = compute_conformal_threshold(val_nonconformity, coverage)
        conformal_accept = conformal_acceptance(probs_test, qhat)
        rules["split_conformal_singleton"][coverage] = {
            "qhat": float(qhat),
            "tau": float(1.0 - qhat),
            **selective_metrics_from_accept(correct_test, conformal_accept),
        }

    bootstrap_store: Dict[str, Dict[str, List[float]]] = {
        rule_name: {"aurc": []} for rule_name in rules
    }
    for rule_name in rules:
        for coverage in target_coverages:
            bootstrap_store[rule_name][f"risk_at_cov_{coverage:.2f}"] = []
            bootstrap_store[rule_name][f"coverage_at_cov_{coverage:.2f}"] = []

    n_test = len(correct_test)
    for _ in range(BOOTSTRAP_REPS):
        sample_idx = rng.integers(0, n_test, size=n_test)
        sampled_correct = correct_test[sample_idx]
        bootstrap_store["calibrated_margin"]["aurc"].append(
            aurc_curve(test_arrays["margin"][sample_idx], sampled_correct)["aurc"]
        )
        bootstrap_store["calibrated_confidence"]["aurc"].append(
            aurc_curve(test_arrays["max_probability"][sample_idx], sampled_correct)["aurc"]
        )
        bootstrap_store["split_conformal_singleton"]["aurc"].append(
            conformal_curve_proxy(probs_test[sample_idx], sampled_correct)["aurc"]
        )
        for coverage in target_coverages:
            for rule_name, accept_mask in [
                ("calibrated_margin", test_arrays["margin"][sample_idx] >= rules["calibrated_margin"][coverage]["threshold"]),
                ("calibrated_confidence", test_arrays["max_probability"][sample_idx] >= rules["calibrated_confidence"][coverage]["threshold"]),
                ("split_conformal_singleton", conformal_acceptance(probs_test[sample_idx], rules["split_conformal_singleton"][coverage]["qhat"])),
            ]:
                metrics = selective_metrics_from_accept(sampled_correct, accept_mask)
                bootstrap_store[rule_name][f"risk_at_cov_{coverage:.2f}"].append(metrics["selective_risk"])
                bootstrap_store[rule_name][f"coverage_at_cov_{coverage:.2f}"].append(metrics["coverage"])

    rows: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {
        "dataset_slug": record.dataset_slug,
        "canonical_dataset": record.canonical_dataset,
        "task_type": record.task_type,
        "class_count": int(record.class_count),
        "model_name": record.model_name,
        "seed": record.seed,
        "binary_margin_maxprob_redundant": bool(record.class_count == 2),
        "rules": {},
    }

    for rule_name, payload in rules.items():
        row: Dict[str, Any] = {
            "canonical_dataset": record.canonical_dataset,
            "dataset_slug": record.dataset_slug,
            "task_type": record.task_type,
            "class_count": int(record.class_count),
            "binary_margin_maxprob_redundant": bool(record.class_count == 2),
            "model_name": record.model_name,
            "seed": record.seed,
            "rule": rule_name,
            "aurc": float(payload["curve"]["aurc"]),
            "aurc_ci_low": bootstrap_ci(bootstrap_store[rule_name]["aurc"])[0],
            "aurc_ci_high": bootstrap_ci(bootstrap_store[rule_name]["aurc"])[1],
            "curve_json": json.dumps(
                {
                    "coverage": payload["curve"]["coverage"],
                    "risk": payload["curve"]["risk"],
                },
                separators=(",", ":"),
            ),
        }
        rule_summary: Dict[str, Any] = {
            "aurc": float(payload["curve"]["aurc"]),
            "aurc_ci": list(bootstrap_ci(bootstrap_store[rule_name]["aurc"])),
            "matched_coverage": {},
        }
        for coverage in target_coverages:
            cov_key = f"{coverage:.2f}"
            metrics = payload[coverage]
            row[f"risk_at_cov_{cov_key}"] = metrics["selective_risk"]
            row[f"coverage_at_cov_{cov_key}"] = metrics["coverage"]
            row[f"accepted_count_at_cov_{cov_key}"] = metrics["accepted_count"]
            if "threshold" in metrics:
                row[f"threshold_at_cov_{cov_key}"] = metrics["threshold"]
            if "qhat" in metrics:
                row[f"qhat_at_cov_{cov_key}"] = metrics["qhat"]
                row[f"tau_at_cov_{cov_key}"] = metrics["tau"]
            row[f"risk_at_cov_{cov_key}_ci_low"] = bootstrap_ci(bootstrap_store[rule_name][f"risk_at_cov_{coverage:.2f}"])[0]
            row[f"risk_at_cov_{cov_key}_ci_high"] = bootstrap_ci(bootstrap_store[rule_name][f"risk_at_cov_{coverage:.2f}"])[1]
            row[f"coverage_at_cov_{cov_key}_ci_low"] = bootstrap_ci(bootstrap_store[rule_name][f"coverage_at_cov_{coverage:.2f}"])[0]
            row[f"coverage_at_cov_{cov_key}_ci_high"] = bootstrap_ci(bootstrap_store[rule_name][f"coverage_at_cov_{coverage:.2f}"])[1]
            rule_summary["matched_coverage"][cov_key] = {
                k: float(v) if isinstance(v, (int, float, np.floating)) and np.isfinite(v) else v
                for k, v in metrics.items()
            }
            rule_summary["matched_coverage"][cov_key]["risk_ci"] = list(
                bootstrap_ci(bootstrap_store[rule_name][f"risk_at_cov_{coverage:.2f}"])
            )
            rule_summary["matched_coverage"][cov_key]["coverage_ci"] = list(
                bootstrap_ci(bootstrap_store[rule_name][f"coverage_at_cov_{coverage:.2f}"])
            )
        rows.append(row)
        summary["rules"][rule_name] = rule_summary
    return rows, summary


def choose_target_coverages(records: Iterable[RunArtifacts]) -> List[float]:
    discovered: set[float] = set()
    for record in records:
        if record.thresholds_json_path and record.thresholds_json_path.exists():
            try:
                payload = load_json(record.thresholds_json_path)
            except Exception:
                continue
            if isinstance(payload, dict):
                for family in payload.values():
                    if isinstance(family, dict):
                        for key in family:
                            try:
                                discovered.add(round(float(key), 2))
                            except Exception:
                                continue
    if not discovered:
        return DEFAULT_TARGET_COVERAGES[:]
    return sorted(discovered)


def select_best_runs(records: List[RunArtifacts]) -> List[RunArtifacts]:
    grouped: Dict[str, List[RunArtifacts]] = {}
    for record in records:
        grouped.setdefault(record.canonical_dataset, []).append(record)
    selected: List[RunArtifacts] = []
    for canonical_dataset, group in grouped.items():
        best_record = None
        best_aurc = float("inf")
        for record in group:
            aurc = float("inf")
            if record.metrics_json_path and record.metrics_json_path.exists():
                try:
                    payload = load_json(record.metrics_json_path)
                    validation_metrics = payload.get("validation_metrics", {})
                    margin_metrics = validation_metrics.get("calibrated_margin") or validation_metrics.get("raw_margin") or {}
                    aurc = float(margin_metrics.get("aurc", float("inf")))
                except Exception:
                    aurc = float("inf")
            if not np.isfinite(aurc):
                aurc = float("inf")
            if best_record is None or aurc < best_aurc:
                best_record = record
                best_aurc = aurc
        if best_record is not None:
            selected.append(best_record)
            safe_print(
                f"Selected run for {canonical_dataset}: slug={best_record.dataset_slug}, "
                f"model={best_record.model_name}, seed={best_record.seed}, val_margin_aurc={best_aurc:.6f}"
            )
    return selected


def aggregate_comparisons(per_dataset_df: pd.DataFrame, target_coverages: List[float]) -> Dict[str, Any]:
    margin_df = per_dataset_df[per_dataset_df["rule"] == "calibrated_margin"].copy()
    outputs: Dict[str, Any] = {}
    strata = {
        "overall": per_dataset_df["canonical_dataset"].notna(),
        "binary_only": per_dataset_df["task_type"] == "binary",
        "multiclass_only": per_dataset_df["task_type"] == "multiclass",
    }
    for stratum_name, mask in strata.items():
        stratum_margin = margin_df[mask.loc[margin_df.index]]
        stratum_result: Dict[str, Any] = {
            "dataset_count": int(stratum_margin["canonical_dataset"].nunique()),
            "comparisons": {},
        }
        for comparator in ["calibrated_confidence", "split_conformal_singleton"]:
            comp_df = per_dataset_df[(per_dataset_df["rule"] == comparator) & mask.loc[per_dataset_df.index]].copy()
            merged = stratum_margin.merge(
                comp_df,
                on=["canonical_dataset", "dataset_slug", "task_type", "class_count", "binary_margin_maxprob_redundant", "model_name", "seed"],
                suffixes=("_margin", "_comp"),
            )
            deltas = {
                "delta_aurc": (merged["aurc_comp"] - merged["aurc_margin"]).tolist(),
            }
            merged["delta_aurc"] = merged["aurc_comp"] - merged["aurc_margin"]
            for coverage in target_coverages:
                key = f"{coverage:.2f}"
                margin_col = f"risk_at_cov_{key}_margin"
                comp_col = f"risk_at_cov_{key}_comp"
                if margin_col in merged.columns and comp_col in merged.columns:
                    delta_col = f"delta_risk_at_cov_{key}"
                    merged[delta_col] = merged[comp_col] - merged[margin_col]
                    deltas[delta_col] = merged[delta_col].tolist()
            available_delta_cols = [col for col in merged.columns if col.startswith("delta_risk_at_cov_")]
            if available_delta_cols:
                merged["delta_mean_matched_risk"] = merged[available_delta_cols].mean(axis=1, skipna=True)
                deltas["delta_mean_matched_risk"] = merged["delta_mean_matched_risk"].tolist()
            rng = np.random.default_rng(RNG_SEED)
            comp_result: Dict[str, Any] = {
                "n_datasets": int(len(merged)),
                "mean_deltas": {},
                "win_counts": {},
                "paired_tests": {},
                "best_outcomes": {},
                "worst_outcomes": {},
            }
            for delta_name, values in deltas.items():
                arr = np.asarray([x for x in values if np.isfinite(x)], dtype=float)
                comp_result["mean_deltas"][delta_name] = float(arr.mean()) if arr.size else float("nan")
                comp_result["win_counts"][delta_name] = {
                    "margin_better": int(np.sum(arr > 0)),
                    "comparator_better": int(np.sum(arr < 0)),
                    "ties": int(np.sum(arr == 0)),
                }
                comp_result["paired_tests"][delta_name] = paired_sign_permutation_test(arr.tolist(), rng)
            if len(merged):
                best_idx = merged["delta_aurc"].idxmax()
                worst_idx = merged["delta_aurc"].idxmin()
                best_row = merged.loc[best_idx]
                worst_row = merged.loc[worst_idx]
                comp_result["best_outcomes"]["margin_advantage_aurc"] = {
                    "canonical_dataset": best_row["canonical_dataset"],
                    "dataset_slug": best_row["dataset_slug"],
                    "delta_aurc": float(best_row["delta_aurc"]),
                }
                comp_result["worst_outcomes"]["margin_advantage_aurc"] = {
                    "canonical_dataset": worst_row["canonical_dataset"],
                    "dataset_slug": worst_row["dataset_slug"],
                    "delta_aurc": float(worst_row["delta_aurc"]),
                }
            stratum_result["comparisons"][comparator] = comp_result
        outputs[stratum_name] = stratum_result
    return outputs


def build_method_card(target_coverages: List[float], dataset_summaries: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "task": "Compact re-evaluation of selective metrics from stored prediction artifacts",
        "selection_policy": {
            "audited_dataset_filter": {
                "benchmark_selected_15": True,
                "completed_task04": True,
            },
            "run_selection": "For each canonical dataset, pick the available run with the lowest validation calibrated-margin AURC from task_04 metrics.",
        },
        "score_rules": {
            "calibrated_margin": {
                "definition": "Top-1 calibrated probability minus top-2 calibrated probability on stored temperature-scaled probabilities.",
                "matched_coverage_tuning": "Threshold chosen on validation scores to target each requested coverage.",
            },
            "calibrated_confidence": {
                "definition": "Top-1 calibrated probability on stored temperature-scaled probabilities.",
                "matched_coverage_tuning": "Threshold chosen on validation max-probability scores to target each requested coverage.",
            },
            "split_conformal_singleton": {
                "definition": "Split-conformal singleton acceptance using validation nonconformity 1 - p_true on calibrated validation probabilities.",
                "matched_coverage_tuning": "qhat = ceil((n + 1) * target_coverage) validation quantile of nonconformity; accept a test example only when the induced conformal label set is a singleton.",
                "aurc_proxy": "AURC is reported from a singleton-separation proxy curve based on calibrated top1-top2 gap because singleton acceptance is not nested across all conformal thresholds.",
            },
        },
        "target_coverages": target_coverages,
        "uncertainty": {
            "bootstrap_repetitions": BOOTSTRAP_REPS,
            "bootstrap_unit": "test examples only; validation thresholds are held fixed",
            "paired_test": {
                "method": "two-sided sign-flip permutation test on per-dataset deltas",
                "repetitions": PERMUTATION_REPS,
            },
        },
        "tuning_budget": "No model retraining. Uses only stored calibrated validation/test probabilities and task_04 metrics when available for run selection.",
        "binary_note": "On binary tasks, calibrated margin is a monotonic transform of calibrated max-probability, so ranking-based differences should collapse; this is marked explicitly in outputs.",
        "dataset_count": len(dataset_summaries),
    }


def main() -> None:
    script_path = Path(__file__)
    context = find_project_context(script_path)
    safe_print(f"Project root: {context['project_root']}")
    safe_print(f"Using audit file: {context['benchmark_audit_csv']}")
    audited = read_audit_table(context["benchmark_audit_csv"])
    audited = audited[
        audited["benchmark_selected_15"].map(to_bool)
        & audited["completed_task04"].map(to_bool)
    ].copy()
    safe_print(f"Audited completed datasets: {len(audited)}")

    inventory = load_json(context["artifact_inventory_json"])
    all_records = collect_run_artifacts(inventory, context["exp_dir"], audited)
    safe_print(f"Discovered candidate calibrated runs: {len(all_records)}")
    selected_records = select_best_runs(all_records)
    target_coverages = choose_target_coverages(selected_records)
    safe_print(f"Target coverages: {target_coverages}")

    per_dataset_rows: List[Dict[str, Any]] = []
    dataset_summaries: List[Dict[str, Any]] = []
    dataset_errors: List[Dict[str, Any]] = []
    rng = np.random.default_rng(RNG_SEED)

    for record in selected_records:
        safe_print(f"Processing {record.canonical_dataset} / {record.model_name} / seed={record.seed}")
        try:
            if not record.test_calibrated_path or not record.validation_calibrated_path:
                raise FileNotFoundError("Missing calibrated test or validation predictions.")
            test_arrays = prepare_arrays(load_npz_predictions(record.test_calibrated_path))
            val_arrays = prepare_arrays(load_npz_predictions(record.validation_calibrated_path))
            rows, summary = build_dataset_results(record, test_arrays, val_arrays, target_coverages, rng)
            per_dataset_rows.extend(rows)
            dataset_summaries.append(summary)
        except Exception as exc:
            error_info = {
                "canonical_dataset": record.canonical_dataset,
                "dataset_slug": record.dataset_slug,
                "model_name": record.model_name,
                "seed": record.seed,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
            dataset_errors.append(error_info)
            safe_print(f"Failed on {record.canonical_dataset}: {exc}")

    per_dataset_df = pd.DataFrame(per_dataset_rows)
    if per_dataset_df.empty:
        raise RuntimeError("No dataset metrics were computed successfully.")

    risk_cols = sorted([col for col in per_dataset_df.columns if col.startswith("risk_at_cov_") and not col.endswith(("_ci_low", "_ci_high"))])
    coverage_cols = sorted([col for col in per_dataset_df.columns if col.startswith("coverage_at_cov_") and not col.endswith(("_ci_low", "_ci_high"))])
    threshold_cols = sorted([col for col in per_dataset_df.columns if col.startswith(("threshold_", "qhat_", "tau_"))])
    ordered_cols = [
        "canonical_dataset",
        "dataset_slug",
        "task_type",
        "class_count",
        "binary_margin_maxprob_redundant",
        "model_name",
        "seed",
        "rule",
        "aurc",
        "aurc_ci_low",
        "aurc_ci_high",
    ] + risk_cols + sorted([c for c in per_dataset_df.columns if c.startswith("risk_at_cov_") and c.endswith(("_ci_low", "_ci_high"))]) + coverage_cols + sorted([c for c in per_dataset_df.columns if c.startswith("coverage_at_cov_") and c.endswith(("_ci_low", "_ci_high"))]) + sorted([c for c in per_dataset_df.columns if c.startswith("accepted_count_at_cov_")]) + threshold_cols + ["curve_json"]
    ordered_cols = [col for col in ordered_cols if col in per_dataset_df.columns]
    per_dataset_df = per_dataset_df.loc[:, ordered_cols]
    per_dataset_df.to_csv("per_dataset_metrics.csv", index=False)

    aggregate = aggregate_comparisons(pd.DataFrame(per_dataset_rows), target_coverages)
    Path("aggregate_comparisons.json").write_text(json.dumps(stringify_jsonable(aggregate), indent=2))

    method_card = build_method_card(target_coverages, dataset_summaries)
    Path("baseline_method_card.json").write_text(json.dumps(stringify_jsonable(method_card), indent=2))

    results = {
        "status": "ok",
        "project_root": str(context["project_root"]),
        "audit_file": str(context["benchmark_audit_csv"]),
        "artifact_inventory": str(context["artifact_inventory_json"]),
        "audited_completed_dataset_count": int(len(audited)),
        "successful_dataset_count": int(len({row["canonical_dataset"] for row in per_dataset_rows})),
        "error_dataset_count": int(len(dataset_errors)),
        "target_coverages": target_coverages,
        "outputs": {
            "per_dataset_metrics_csv": "per_dataset_metrics.csv",
            "aggregate_comparisons_json": "aggregate_comparisons.json",
            "baseline_method_card_json": "baseline_method_card.json",
        },
        "binary_margin_maxprob_redundancy_note": "Binary tasks are flagged because calibrated margin and calibrated max-probability are monotonic transforms and should induce the same ranking/AURC.",
        "aggregate_summary": aggregate,
        "dataset_errors": dataset_errors,
    }
    Path("results.json").write_text(json.dumps(stringify_jsonable(results), indent=2))
    safe_print("Wrote per_dataset_metrics.csv, aggregate_comparisons.json, baseline_method_card.json, results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"Fatal error: {exc}")
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        Path("results.json").write_text(json.dumps(error_payload, indent=2))
        sys.exit(1)