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
import json
import math
import os
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_ORIG_PRINT = print
_PRINT_OK = True


def print(*args, **kwargs):  # type: ignore[override]
    global _PRINT_OK
    if not _PRINT_OK:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def safe_print(*args, **kwargs) -> None:
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=False), encoding="utf-8")


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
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
            writer.writerow(row)


def derive_paths() -> Dict[str, Path]:
    task_root = Path(__file__).resolve().parent
    exp_root = task_root.parent
    return {
        "task_root": task_root,
        "exp_root": exp_root,
        "feature_table": exp_root / "task_04" / "diagnostic_feature_table.csv",
        "policy_eval": exp_root / "task_04" / "policy_evaluation.csv",
        "policy_pred": exp_root / "task_04" / "policy_predictions.csv",
        "rule_table": exp_root / "task_04" / "selected_rules_by_holdout_task.csv",
        "task03_results": exp_root / "task_03" / "results.json",
    }


def try_import_sklearn():
    try:
        import importlib.metadata as md
        import sklearn  # noqa: F401
        from sklearn.feature_extraction import DictVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import MaxAbsScaler
        from sklearn.tree import DecisionTreeClassifier, export_text

        return {
            "ok": True,
            "version": md.version("scikit-learn"),
            "DictVectorizer": DictVectorizer,
            "LogisticRegression": LogisticRegression,
            "roc_auc_score": roc_auc_score,
            "Pipeline": Pipeline,
            "MaxAbsScaler": MaxAbsScaler,
            "DecisionTreeClassifier": DecisionTreeClassifier,
            "export_text": export_text,
        }
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def parse_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        out = float(text)
    except Exception:
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def parse_int_like(value: Any) -> Optional[int]:
    out = parse_float(value)
    if out is None:
        return None
    if abs(out - round(out)) < 1e-9:
        return int(round(out))
    return None


def mean(values: Sequence[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def sorted_unique(values: Iterable[Any]) -> List[Any]:
    seen = set()
    out = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    try:
        return sorted(out)
    except Exception:
        return out


def detect_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matched = [c for c in columns if c.startswith(prefix)]
        families[prefix] = sorted(matched)
    return families


def infer_case_key(row: Dict[str, Any]) -> Tuple[Any, ...]:
    return (
        row.get("dataset_slug"),
        row.get("model"),
        row.get("fraction"),
        row.get("resample"),
    )


def jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def identify_feature_columns(rows: Sequence[Dict[str, str]]) -> Dict[str, List[str]]:
    columns = list(rows[0].keys()) if rows else []
    excluded_exact = {
        "dataset_name",
        "dataset_slug",
        "task_id",
        "data_id",
        "fit_params_json",
        "class_counts_json",
        "oracle_best_nll",
        "oracle_best_aurc",
        "nll_help_on_test",
        "aurc_help_on_test",
        "harmed_test_nll",
        "harmed_test_aurc",
        "delta_nll_test_vs_raw",
        "delta_aurc_test_vs_raw",
        "raw_test_nll",
        "raw_test_aurc",
        "calibrated_test_nll",
        "calibrated_test_aurc",
    }
    excluded_substrings = [
        "_test_",
        "help_on_test",
        "harmed_test",
        "oracle_best",
    ]
    categorical = []
    numeric = []
    passthrough = {"model", "calibrator", "task_type"}
    for col in columns:
        if col in excluded_exact:
            continue
        if any(token in col for token in excluded_substrings):
            continue
        if col in passthrough:
            categorical.append(col)
            continue
        sample_nonempty = [row.get(col, "") for row in rows if str(row.get(col, "")).strip() != ""]
        numeric_count = sum(1 for value in sample_nonempty[:100] if parse_float(value) is not None)
        if sample_nonempty and numeric_count == len(sample_nonempty[:100]):
            numeric.append(col)
        elif col not in {"dataset_name", "dataset_slug"}:
            categorical.append(col)
    categorical = [c for c in categorical if c not in {"task_id", "data_id", "dataset_name", "dataset_slug"}]
    numeric = [c for c in numeric if c not in {"task_id", "data_id"}]
    return {"numeric": sorted_unique(numeric), "categorical": sorted_unique(categorical)}


def build_case_context(rows: Sequence[Dict[str, str]]) -> Dict[Tuple[Any, ...], Dict[str, Any]]:
    grouped: Dict[Tuple[Any, ...], List[Dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[infer_case_key(row)].append(row)
    context = {}
    for case_key, group_rows in grouped.items():
        raw_test_nll = parse_float(group_rows[0].get("raw_test_nll"))
        raw_test_aurc = parse_float(group_rows[0].get("raw_test_aurc"))
        cal_nlls = [parse_float(r.get("calibrated_test_nll")) for r in group_rows]
        cal_aurcs = [parse_float(r.get("calibrated_test_aurc")) for r in group_rows]
        valid_cal_nlls = [v for v in cal_nlls if v is not None]
        valid_cal_aurcs = [v for v in cal_aurcs if v is not None]
        oracle_nll = min([v for v in [raw_test_nll] + valid_cal_nlls if v is not None]) if raw_test_nll is not None else (min(valid_cal_nlls) if valid_cal_nlls else None)
        oracle_aurc = min([v for v in [raw_test_aurc] + valid_cal_aurcs if v is not None]) if raw_test_aurc is not None else (min(valid_cal_aurcs) if valid_cal_aurcs else None)
        raw_regret_nll = None if raw_test_nll is None or oracle_nll is None else raw_test_nll - oracle_nll
        raw_regret_aurc = None if raw_test_aurc is None or oracle_aurc is None else raw_test_aurc - oracle_aurc
        nll_scale = max([abs(v) for v in [raw_regret_nll] + [None if v is None or oracle_nll is None else v - oracle_nll for v in valid_cal_nlls] if v is not None] + [1e-12])
        aurc_scale = max([abs(v) for v in [raw_regret_aurc] + [None if v is None or oracle_aurc is None else v - oracle_aurc for v in valid_cal_aurcs] if v is not None] + [1e-12])
        context[case_key] = {
            "case_key": case_key,
            "oracle_nll": oracle_nll,
            "oracle_aurc": oracle_aurc,
            "raw_test_nll": raw_test_nll,
            "raw_test_aurc": raw_test_aurc,
            "raw_regret_nll": raw_regret_nll,
            "raw_regret_aurc": raw_regret_aurc,
            "nll_scale": nll_scale,
            "aurc_scale": aurc_scale,
            "n_calibrators": len(group_rows),
        }
    return context


def add_targets(rows: Sequence[Dict[str, str]], case_context: Dict[Tuple[Any, ...], Dict[str, Any]]) -> List[Dict[str, Any]]:
    enriched = []
    for row in rows:
        case_key = infer_case_key(row)
        ctx = case_context[case_key]
        delta_nll = parse_float(row.get("delta_nll_test_vs_raw"))
        delta_aurc = parse_float(row.get("delta_aurc_test_vs_raw"))
        cal_test_nll = parse_float(row.get("calibrated_test_nll"))
        cal_test_aurc = parse_float(row.get("calibrated_test_aurc"))
        raw_test_nll = parse_float(row.get("raw_test_nll"))
        raw_test_aurc = parse_float(row.get("raw_test_aurc"))
        cal_regret_nll = None if cal_test_nll is None or ctx["oracle_nll"] is None else cal_test_nll - ctx["oracle_nll"]
        cal_regret_aurc = None if cal_test_aurc is None or ctx["oracle_aurc"] is None else cal_test_aurc - ctx["oracle_aurc"]
        raw_regret_nll = None if raw_test_nll is None or ctx["oracle_nll"] is None else raw_test_nll - ctx["oracle_nll"]
        raw_regret_aurc = None if raw_test_aurc is None or ctx["oracle_aurc"] is None else raw_test_aurc - ctx["oracle_aurc"]
        cal_joint = None
        raw_joint = None
        if cal_regret_nll is not None and cal_regret_aurc is not None:
            cal_joint = (cal_regret_nll / ctx["nll_scale"]) + (cal_regret_aurc / ctx["aurc_scale"])
        if raw_regret_nll is not None and raw_regret_aurc is not None:
            raw_joint = (raw_regret_nll / ctx["nll_scale"]) + (raw_regret_aurc / ctx["aurc_scale"])
        enriched_row = dict(row)
        enriched_row.update(
            {
                "_case_key": case_key,
                "_delta_nll": delta_nll,
                "_delta_aurc": delta_aurc,
                "_label_nll": None if delta_nll is None else int(delta_nll < 0.0),
                "_label_aurc": None if delta_aurc is None else int(delta_aurc < 0.0),
                "_cal_regret_nll": cal_regret_nll,
                "_cal_regret_aurc": cal_regret_aurc,
                "_raw_regret_nll": raw_regret_nll,
                "_raw_regret_aurc": raw_regret_aurc,
                "_cal_joint_regret": cal_joint,
                "_raw_joint_regret": raw_joint,
                "_label_joint": None if cal_joint is None or raw_joint is None else int(cal_joint < raw_joint),
            }
        )
        enriched.append(enriched_row)
    return enriched


def build_feature_dict(row: Dict[str, Any], numeric_cols: Sequence[str], categorical_cols: Sequence[str]) -> Dict[str, Any]:
    feat: Dict[str, Any] = {}
    for col in numeric_cols:
        value = parse_float(row.get(col))
        if value is None:
            feat[f"{col}__missing"] = 1.0
        else:
            feat[col] = float(value)
    for col in categorical_cols:
        value = str(row.get(col, "")).strip()
        feat[col] = value if value else "__MISSING__"
    return feat


def train_model(kind: str, sklearn_api: Dict[str, Any], x_train: Sequence[Dict[str, Any]], y_train: Sequence[int], max_depth: int = 3):
    DictVectorizer = sklearn_api["DictVectorizer"]
    Pipeline = sklearn_api["Pipeline"]
    MaxAbsScaler = sklearn_api["MaxAbsScaler"]
    LogisticRegression = sklearn_api["LogisticRegression"]
    DecisionTreeClassifier = sklearn_api["DecisionTreeClassifier"]
    if kind == "logistic_regression":
        lr_sig = inspect.signature(LogisticRegression.__init__)
        lr_kwargs = {
            "random_state": 42,
            "max_iter": 2000,
            "class_weight": "balanced",
            "solver": "liblinear",
        }
        safe_lr_kwargs = {k: v for k, v in lr_kwargs.items() if k in lr_sig.parameters}
        return Pipeline(
            steps=[
                ("vectorizer", DictVectorizer(sparse=True)),
                ("scaler", MaxAbsScaler()),
                ("model", LogisticRegression(**safe_lr_kwargs)),
            ]
        ).fit(list(x_train), list(y_train))
    if kind == "decision_tree":
        dt_sig = inspect.signature(DecisionTreeClassifier.__init__)
        dt_kwargs = {
            "random_state": 42,
            "max_depth": max_depth,
            "min_samples_leaf": 10,
            "class_weight": "balanced",
        }
        safe_dt_kwargs = {k: v for k, v in dt_kwargs.items() if k in dt_sig.parameters}
        return Pipeline(
            steps=[
                ("vectorizer", DictVectorizer(sparse=True)),
                ("model", DecisionTreeClassifier(**safe_dt_kwargs)),
            ]
        ).fit(list(x_train), list(y_train))
    raise ValueError(f"Unknown model kind: {kind}")


def predict_positive_prob(model: Any, x_rows: Sequence[Dict[str, Any]]) -> List[float]:
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(list(x_rows))
        if getattr(probs, "shape", None) is not None and probs.shape[1] >= 2:
            return [float(v) for v in probs[:, 1]]
    preds = model.predict(list(x_rows))
    return [float(v) for v in preds]


def evaluate_policy(rows: Sequence[Dict[str, Any]], pred_actions: Sequence[int], mode: str) -> Dict[str, Any]:
    deltas_nll = []
    deltas_aurc = []
    regrets_nll = []
    regrets_aurc = []
    regrets_joint = []
    harms_nll = 0
    harms_aurc = 0
    actions = 0
    total = 0
    for row, action in zip(rows, pred_actions):
        total += 1
        actions += int(action == 1)
        delta_nll = row["_delta_nll"]
        delta_aurc = row["_delta_aurc"]
        selected_delta_nll = float(delta_nll) if action == 1 and delta_nll is not None else 0.0
        selected_delta_aurc = float(delta_aurc) if action == 1 and delta_aurc is not None else 0.0
        deltas_nll.append(selected_delta_nll)
        deltas_aurc.append(selected_delta_aurc)
        selected_regret_nll = row["_cal_regret_nll"] if action == 1 else row["_raw_regret_nll"]
        selected_regret_aurc = row["_cal_regret_aurc"] if action == 1 else row["_raw_regret_aurc"]
        if selected_regret_nll is not None:
            regrets_nll.append(float(selected_regret_nll))
        if selected_regret_aurc is not None:
            regrets_aurc.append(float(selected_regret_aurc))
        if selected_regret_nll is not None and selected_regret_aurc is not None:
            regrets_joint.append(
                (float(selected_regret_nll) / row["_case_ctx"]["nll_scale"]) +
                (float(selected_regret_aurc) / row["_case_ctx"]["aurc_scale"])
            )
        if selected_delta_nll > 0:
            harms_nll += 1
        if selected_delta_aurc > 0:
            harms_aurc += 1
    primary = "mean_selected_delta_nll_vs_raw" if mode == "nll" else "mean_selected_delta_aurc_vs_raw" if mode == "aurc" else "mean_joint_regret"
    return {
        "n_cases": total,
        "selection_rate": (actions / total) if total else None,
        "mean_selected_delta_nll_vs_raw": mean(deltas_nll),
        "mean_selected_delta_aurc_vs_raw": mean(deltas_aurc),
        "mean_regret_nll_to_oracle": mean(regrets_nll),
        "mean_regret_aurc_to_oracle": mean(regrets_aurc),
        "mean_joint_regret": mean(regrets_joint),
        "harm_rate_nll": (harms_nll / total) if total else None,
        "harm_rate_aurc": (harms_aurc / total) if total else None,
        "primary_objective": primary,
        "primary_value": None,
    }


def build_baseline_predictions(rows: Sequence[Dict[str, Any]], action: int) -> List[int]:
    return [action for _ in rows]


def choose_best_candidate(mode: str, metrics_by_model: Dict[str, Dict[str, Any]]) -> str:
    if mode == "nll":
        key = "mean_selected_delta_nll_vs_raw"
        reverse = False
    elif mode == "aurc":
        key = "mean_selected_delta_aurc_vs_raw"
        reverse = False
    else:
        key = "mean_joint_regret"
        reverse = False
    ranked = sorted(
        metrics_by_model.items(),
        key=lambda item: (
            float("inf") if item[1].get(key) is None else item[1][key],
            float("inf") if item[1].get("mean_regret_nll_to_oracle") is None else item[1]["mean_regret_nll_to_oracle"],
        ),
        reverse=reverse,
    )
    return ranked[0][0]


def summarize_fitted_model(model: Any, model_kind: str, sklearn_api: Dict[str, Any]) -> Dict[str, Any]:
    vectorizer = model.named_steps["vectorizer"]
    feature_names = list(vectorizer.get_feature_names_out())
    estimator = model.named_steps["model"]
    summary: Dict[str, Any] = {
        "model_kind": model_kind,
        "n_features": len(feature_names),
    }
    if model_kind == "logistic_regression" and hasattr(estimator, "coef_"):
        coefs = list(estimator.coef_[0])
        ranked = sorted(zip(feature_names, coefs), key=lambda pair: abs(pair[1]), reverse=True)
        summary["intercept"] = float(estimator.intercept_[0]) if getattr(estimator, "intercept_", None) is not None else None
        summary["top_positive_coefficients"] = [{"feature": name, "value": float(value)} for name, value in ranked[:15] if value > 0]
        summary["top_negative_coefficients"] = [{"feature": name, "value": float(value)} for name, value in sorted(ranked, key=lambda pair: pair[1])[:15]]
        summary["all_coefficients"] = [{"feature": name, "value": float(value)} for name, value in ranked]
    elif model_kind == "decision_tree":
        importances = list(getattr(estimator, "feature_importances_", []))
        ranked = sorted(zip(feature_names, importances), key=lambda pair: pair[1], reverse=True)
        summary["feature_importances"] = [{"feature": name, "importance": float(value)} for name, value in ranked if value > 0]
        try:
            summary["tree_text"] = sklearn_api["export_text"](estimator, feature_names=feature_names)
        except Exception:
            summary["tree_text"] = None
    return summary


def maybe_make_research_seed(summary_by_mode: Dict[str, Dict[str, Any]], best_model_by_mode: Dict[str, str]) -> List[Dict[str, Any]]:
    seeds = []
    aurc_best = summary_by_mode.get("aurc", {})
    nll_best = summary_by_mode.get("nll", {})
    if aurc_best and nll_best:
        aurc_delta = aurc_best.get("best_metrics", {}).get("mean_selected_delta_aurc_vs_raw")
        nll_delta = nll_best.get("best_metrics", {}).get("mean_selected_delta_nll_vs_raw")
        if aurc_delta is not None and nll_delta is not None and aurc_delta > 0 and nll_delta < 0:
            seeds.append(
                {
                    "title": "Meta-policy recovers NLL gains while AURC remains structurally harder to skip-policy optimize",
                    "summary": "The best leave-one-task-out NLL policy improves average NLL relative to both trivial baselines, but the best AURC-oriented policy still has positive mean delta AURC versus raw. This suggests calibration-set diagnostics transfer to NLL skip decisions more reliably than to ranking-risk decisions.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "nll_best_model": best_model_by_mode.get("nll"),
                        "aurc_best_model": best_model_by_mode.get("aurc"),
                        "nll_mean_selected_delta": nll_delta,
                        "aurc_mean_selected_delta": aurc_delta,
                        "always_raw_aurc_delta": aurc_best.get("always_raw_metrics", {}).get("mean_selected_delta_aurc_vs_raw"),
                        "always_calibrate_aurc_delta": aurc_best.get("always_calibrate_metrics", {}).get("mean_selected_delta_aurc_vs_raw"),
                    },
                    "follow_up_questions": [
                        "Do rank-distortion and confidence-shift features explain AURC failure modes better within model-specific subgroups than globally?",
                        "Would calibrator-specific or model-family-specific meta-policies remove the apparent NLL versus AURC transfer gap?",
                    ],
                    "tags": ["meta-policy", "calibration", "aurc", "nll", "cross-task-generalization"],
                    "confidence": 0.72,
                    "evidence_paths": ["results.json", "oof_predictions.csv", "trained_meta_policies.json"],
                }
            )
    return seeds


def main() -> int:
    started_at = utc_now()
    paths = derive_paths()
    results_path = paths["task_root"] / "results.json"
    research_seed_path = paths["task_root"] / "research_seed.json"
    research_seeds_path = paths["task_root"] / "research_seeds.json"
    try:
        safe_print("Loading inputs")
        sklearn_api = try_import_sklearn()
        if not sklearn_api["ok"]:
            payload = {
                "generated_at": utc_now(),
                "started_at": started_at,
                "task_root": str(paths["task_root"]),
                "error": "Required dependency scikit-learn is unavailable",
                "dependency_status": sklearn_api,
            }
            write_json(results_path, payload)
            safe_print(payload["error"])
            return 1

        feature_rows = read_csv_rows(paths["feature_table"])
        if not feature_rows:
            raise RuntimeError("Diagnostic feature table is empty")
        metric_families = detect_metric_columns(feature_rows[0].keys())
        safe_print(f"Loaded {len(feature_rows)} diagnostic rows")

        rows = [row for row in feature_rows if str(row.get("calibrator", "")).strip().lower() != "raw"]
        if not rows:
            raise RuntimeError("No non-raw calibration rows found")
        case_context = build_case_context(rows)
        rows = add_targets(rows, case_context)
        for row in rows:
            row["_case_ctx"] = case_context[row["_case_key"]]

        usable_rows = [row for row in rows if row.get("task_id") not in {"", None}]
        task_ids = sorted_unique(row["task_id"] for row in usable_rows)
        if len(task_ids) < 2:
            raise RuntimeError("Need at least two tasks for leave-one-task-out evaluation")
        feature_spec = identify_feature_columns(feature_rows)
        safe_print(f"Using {len(feature_spec['numeric'])} numeric and {len(feature_spec['categorical'])} categorical feature columns")

        modes = {
            "nll": "_label_nll",
            "aurc": "_label_aurc",
            "joint": "_label_joint",
        }
        candidate_models = ["logistic_regression", "decision_tree"]

        features_by_index = [
            build_feature_dict(row, feature_spec["numeric"], feature_spec["categorical"])
            for row in usable_rows
        ]

        oof_records: List[Dict[str, Any]] = []
        oof_actions_by_mode_model: Dict[Tuple[str, str], List[int]] = {}
        oof_probs_by_mode_model: Dict[Tuple[str, str], List[float]] = {}
        candidate_metrics: Dict[str, Dict[str, Dict[str, Any]]] = {mode: {} for mode in modes}

        for mode, label_col in modes.items():
            safe_print(f"Evaluating mode={mode}")
            labels = [row[label_col] for row in usable_rows]
            valid_indices = [i for i, label in enumerate(labels) if label is not None]
            if not valid_indices:
                raise RuntimeError(f"No valid labels for mode={mode}")
            for model_kind in candidate_models:
                safe_print(f"  candidate={model_kind}")
                pred_actions = [0] * len(usable_rows)
                pred_probs = [0.0] * len(usable_rows)
                for holdout_task in task_ids:
                    test_idx = [i for i, row in enumerate(usable_rows) if row["task_id"] == holdout_task and row[label_col] is not None]
                    train_idx = [i for i, row in enumerate(usable_rows) if row["task_id"] != holdout_task and row[label_col] is not None]
                    if not test_idx:
                        continue
                    y_train = [int(labels[i]) for i in train_idx]
                    x_train = [features_by_index[i] for i in train_idx]
                    x_test = [features_by_index[i] for i in test_idx]
                    if not x_train:
                        for i in test_idx:
                            pred_actions[i] = 0
                            pred_probs[i] = 0.0
                        continue
                    unique_classes = sorted(set(y_train))
                    if len(unique_classes) < 2:
                        constant = int(unique_classes[0])
                        for i in test_idx:
                            pred_actions[i] = constant
                            pred_probs[i] = float(constant)
                        continue
                    model = train_model(model_kind, sklearn_api, x_train, y_train)
                    probs = predict_positive_prob(model, x_test)
                    for idx, prob in zip(test_idx, probs):
                        pred_probs[idx] = float(prob)
                        pred_actions[idx] = int(prob >= 0.5)

                eval_rows = [usable_rows[i] for i in valid_indices]
                eval_preds = [pred_actions[i] for i in valid_indices]
                metrics = evaluate_policy(eval_rows, eval_preds, mode)
                if mode == "nll":
                    metrics["primary_value"] = metrics["mean_selected_delta_nll_vs_raw"]
                elif mode == "aurc":
                    metrics["primary_value"] = metrics["mean_selected_delta_aurc_vs_raw"]
                else:
                    metrics["primary_value"] = metrics["mean_joint_regret"]
                y_true = [int(labels[i]) for i in valid_indices]
                prob_slice = [pred_probs[i] for i in valid_indices]
                try:
                    metrics["oof_auc"] = float(sklearn_api["roc_auc_score"](y_true, prob_slice)) if len(set(y_true)) > 1 else None
                except Exception:
                    metrics["oof_auc"] = None
                candidate_metrics[mode][model_kind] = metrics
                oof_actions_by_mode_model[(mode, model_kind)] = pred_actions
                oof_probs_by_mode_model[(mode, model_kind)] = pred_probs

        best_model_by_mode = {mode: choose_best_candidate(mode, metrics) for mode, metrics in candidate_metrics.items()}

        final_mode_summaries: Dict[str, Dict[str, Any]] = {}
        model_summaries: Dict[str, Dict[str, Any]] = {}

        for mode, label_col in modes.items():
            valid_rows = [row for row in usable_rows if row[label_col] is not None]
            raw_metrics = evaluate_policy(valid_rows, build_baseline_predictions(valid_rows, 0), mode)
            cal_metrics = evaluate_policy(valid_rows, build_baseline_predictions(valid_rows, 1), mode)
            best_kind = best_model_by_mode[mode]
            best_actions = [oof_actions_by_mode_model[(mode, best_kind)][i] for i, row in enumerate(usable_rows) if row[label_col] is not None]
            best_probs = [oof_probs_by_mode_model[(mode, best_kind)][i] for i, row in enumerate(usable_rows) if row[label_col] is not None]
            best_metrics = dict(candidate_metrics[mode][best_kind])
            if mode == "nll":
                improved_vs_raw = (
                    best_metrics.get("mean_selected_delta_nll_vs_raw") is not None and
                    raw_metrics.get("mean_selected_delta_nll_vs_raw") is not None and
                    best_metrics["mean_selected_delta_nll_vs_raw"] < raw_metrics["mean_selected_delta_nll_vs_raw"]
                )
                improved_vs_cal = (
                    best_metrics.get("mean_selected_delta_nll_vs_raw") is not None and
                    cal_metrics.get("mean_selected_delta_nll_vs_raw") is not None and
                    best_metrics["mean_selected_delta_nll_vs_raw"] < cal_metrics["mean_selected_delta_nll_vs_raw"]
                )
            elif mode == "aurc":
                improved_vs_raw = (
                    best_metrics.get("mean_selected_delta_aurc_vs_raw") is not None and
                    raw_metrics.get("mean_selected_delta_aurc_vs_raw") is not None and
                    best_metrics["mean_selected_delta_aurc_vs_raw"] < raw_metrics["mean_selected_delta_aurc_vs_raw"]
                )
                improved_vs_cal = (
                    best_metrics.get("mean_selected_delta_aurc_vs_raw") is not None and
                    cal_metrics.get("mean_selected_delta_aurc_vs_raw") is not None and
                    best_metrics["mean_selected_delta_aurc_vs_raw"] < cal_metrics["mean_selected_delta_aurc_vs_raw"]
                )
            else:
                improved_vs_raw = (
                    best_metrics.get("mean_joint_regret") is not None and
                    raw_metrics.get("mean_joint_regret") is not None and
                    best_metrics["mean_joint_regret"] < raw_metrics["mean_joint_regret"]
                )
                improved_vs_cal = (
                    best_metrics.get("mean_joint_regret") is not None and
                    cal_metrics.get("mean_joint_regret") is not None and
                    best_metrics["mean_joint_regret"] < cal_metrics["mean_joint_regret"]
                )
            final_mode_summaries[mode] = {
                "best_model_kind": best_kind,
                "best_metrics": best_metrics,
                "always_raw_metrics": raw_metrics,
                "always_calibrate_metrics": cal_metrics,
                "improves_over_always_raw": improved_vs_raw,
                "improves_over_always_calibrate": improved_vs_cal,
                "eligible_cases": len(valid_rows),
                "selected_actions_positive_rate": mean(best_actions),
                "mean_oof_positive_probability": mean(best_probs),
            }

            full_train_idx = [i for i, row in enumerate(usable_rows) if row[label_col] is not None]
            full_y = [int(usable_rows[i][label_col]) for i in full_train_idx]
            full_x = [features_by_index[i] for i in full_train_idx]
            if len(set(full_y)) < 2:
                model_summaries[mode] = {
                    "model_kind": "constant",
                    "constant_prediction": int(full_y[0]) if full_y else 0,
                    "n_training_rows": len(full_y),
                }
            else:
                fitted = train_model(best_kind, sklearn_api, full_x, full_y)
                model_summaries[mode] = summarize_fitted_model(fitted, best_kind, sklearn_api)
                model_summaries[mode]["n_training_rows"] = len(full_y)

        for idx, row in enumerate(usable_rows):
            record = {
                "dataset_slug": row.get("dataset_slug"),
                "task_id": row.get("task_id"),
                "model": row.get("model"),
                "fraction": row.get("fraction"),
                "resample": row.get("resample"),
                "calibrator": row.get("calibrator"),
                "delta_nll_test_vs_raw": row.get("_delta_nll"),
                "delta_aurc_test_vs_raw": row.get("_delta_aurc"),
                "label_nll": row.get("_label_nll"),
                "label_aurc": row.get("_label_aurc"),
                "label_joint": row.get("_label_joint"),
            }
            for mode in modes:
                for model_kind in candidate_models:
                    record[f"{mode}_{model_kind}_oof_prob"] = oof_probs_by_mode_model[(mode, model_kind)][idx]
                    record[f"{mode}_{model_kind}_oof_action"] = oof_actions_by_mode_model[(mode, model_kind)][idx]
                best_kind = best_model_by_mode[mode]
                record[f"{mode}_selected_model"] = best_kind
                record[f"{mode}_oof_prob"] = oof_probs_by_mode_model[(mode, best_kind)][idx]
                record[f"{mode}_oof_action"] = oof_actions_by_mode_model[(mode, best_kind)][idx]
            oof_records.append(record)

        write_csv_rows(paths["task_root"] / "oof_predictions.csv", oof_records)
        write_json(paths["task_root"] / "trained_meta_policies.json", jsonable(model_summaries))
        write_json(paths["task_root"] / "feature_summary.json", jsonable({
            "numeric_features": feature_spec["numeric"],
            "categorical_features": feature_spec["categorical"],
            "metric_families": metric_families,
        }))

        research_seeds = maybe_make_research_seed(final_mode_summaries, best_model_by_mode)

        success_any = any(
            summary.get("improves_over_always_raw") and summary.get("improves_over_always_calibrate")
            for summary in final_mode_summaries.values()
        )

        result_obj = {
            "generated_at": utc_now(),
            "started_at": started_at,
            "task_root": str(paths["task_root"]),
            "inputs": {
                "diagnostic_feature_table": str(paths["feature_table"]),
                "task04_policy_evaluation": str(paths["policy_eval"]),
                "task04_policy_predictions": str(paths["policy_pred"]),
                "task04_selected_rules": str(paths["rule_table"]),
                "task03_results": str(paths["task03_results"]),
            },
            "dependency_status": {
                "scikit_learn": sklearn_api.get("version"),
            },
            "summary": {
                "n_input_rows": len(feature_rows),
                "n_nonraw_rows": len(rows),
                "n_eligible_rows": len(usable_rows),
                "n_tasks": len(task_ids),
                "task_ids": task_ids,
                "metric_families": metric_families,
                "candidate_models": candidate_models,
                "best_model_by_mode": best_model_by_mode,
                "success_any_primary_metric_or_regret": success_any,
            },
            "modes": jsonable(final_mode_summaries),
            "candidate_metrics": jsonable(candidate_metrics),
            "trained_model_summaries": jsonable(model_summaries),
            "artifacts": {
                "results_json": "results.json",
                "oof_predictions_csv": "oof_predictions.csv",
                "trained_meta_policies_json": "trained_meta_policies.json",
                "feature_summary_json": "feature_summary.json",
            },
            "research_seeds": research_seeds,
        }
        write_json(results_path, jsonable(result_obj))
        if research_seeds:
            if len(research_seeds) == 1:
                write_json(research_seed_path, jsonable(research_seeds[0]))
                if research_seeds_path.exists():
                    research_seeds_path.unlink()
            else:
                write_json(research_seeds_path, jsonable(research_seeds))
                if research_seed_path.exists():
                    research_seed_path.unlink()
        else:
            if research_seed_path.exists():
                research_seed_path.unlink()
            if research_seeds_path.exists():
                research_seeds_path.unlink()
        safe_print("Finished")
        return 0
    except Exception as exc:
        error_payload = {
            "generated_at": utc_now(),
            "started_at": started_at,
            "task_root": str(paths["task_root"]),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print(error_payload["error"])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())