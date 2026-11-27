#!/usr/bin/env python3
import importlib.util
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.pipeline import Pipeline

PRINT_OK = True
CALIBRATION_METHODS = ["temperature", "vector_scaling"]


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_OK
    if not PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): json_default(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_default(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=json_default) + "\n", encoding="utf-8")


def build_lightgbm_estimator(task02_module: Any, schema: Dict[str, Any], seed: int) -> Pipeline:
    preprocessor = task02_module.build_tree_preprocessor(schema, use_one_hot=True)
    estimator = LGBMClassifier(
        objective="multiclass",
        n_estimators=200,
        learning_rate=0.05,
        num_leaves=31,
        subsample=0.8,
        colsample_bytree=0.8,
        min_child_samples=20,
        random_state=int(seed),
        n_jobs=-1,
        verbosity=-1,
    )
    return Pipeline(steps=[("preprocess", preprocessor), ("model", estimator)])


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    exp_dir = script_dir.parent
    project_dir = exp_dir.parent

    base = load_module("rev04_base_module", exp_dir / "rev02_task_01" / "run.py")
    rev03 = load_module("rev04_rev03_module", exp_dir / "rev03_task_02" / "run.py")
    task01_module = load_module("rev04_task01_module", exp_dir / "task_01" / "run.py")
    task02_module = load_module("rev04_task02_module", exp_dir / "task_02" / "run.py")
    datasets, _, _ = base.load_task_inputs(script_dir)

    results_path = script_dir / "results.json"
    metrics_path = script_dir / "lightgbm_score_metrics.csv"
    fit_path = script_dir / "lightgbm_fit_summary.csv"
    baseline_comparison_path = script_dir / "baseline_comparison.csv"
    baseline_tests_path = script_dir / "baseline_dataset_tests.csv"
    entropy_tests_path = script_dir / "entropy_cluster_tests.csv"

    summary: Dict[str, Any] = {
        "status": "running",
        "script_dir": str(script_dir),
        "config": {
            "model_name": "lightgbm",
            "calibration_methods": ["raw"] + CALIBRATION_METHODS,
            "seeds": base.SEEDS,
        },
        "errors": [],
    }
    started_at = time.time()
    try:
        score_metric_rows: List[Dict[str, Any]] = []
        fit_rows: List[Dict[str, Any]] = []

        for dataset_idx, dataset_info in enumerate(datasets, start=1):
            dataset_slug = str(dataset_info["dataset_slug"])
            safe_print(f"[{dataset_idx}/{len(datasets)}] dataset={dataset_slug}")
            try:
                schema = base.load_schema(project_dir, dataset_info)
                frame = task02_module.load_openml_frame(int(dataset_info["data_id"]), str(dataset_info["target_name"]))
                features, target = task02_module.prepare_features(frame, schema, str(dataset_info["target_name"]))

                for seed in base.SEEDS:
                    safe_print(f"  seed={seed}")
                    split_map = task01_module.split_indices(target, seed, float(0.6), float(0.2), float(0.2))
                    train_indices = np.asarray(split_map["train"], dtype=np.int64)
                    calibration_indices = np.asarray(split_map["calibration"], dtype=np.int64)
                    test_indices = np.asarray(split_map["test"], dtype=np.int64)

                    x_train = features.iloc[train_indices].reset_index(drop=True)
                    y_train = target.iloc[train_indices].reset_index(drop=True)
                    x_calibration = features.iloc[calibration_indices].reset_index(drop=True)
                    y_calibration = target.iloc[calibration_indices].reset_index(drop=True)
                    x_test = features.iloc[test_indices].reset_index(drop=True)
                    y_test = target.iloc[test_indices].reset_index(drop=True)

                    try:
                        model = build_lightgbm_estimator(task02_module, schema, seed)
                        _, y_train_enc, y_calibration_enc, y_test_enc = task02_module.encode_labels(
                            y_train, y_calibration, y_test
                        )
                        model.fit(x_train, y_train_enc)

                        raw_calibration_probs = task02_module.normalize_probabilities(model.predict_proba(x_calibration))
                        raw_test_probs = task02_module.normalize_probabilities(model.predict_proba(x_test))
                        raw_calibration_logits = base.probs_to_logits(raw_calibration_probs)
                        raw_test_logits = base.probs_to_logits(raw_test_probs)

                        raw_detector = rev03.ErrorDetector()
                        raw_detector_info = raw_detector.fit(raw_calibration_probs, y_calibration_enc)
                        fit_rows.append(
                            {
                                "dataset_slug": dataset_slug,
                                "dataset_name": dataset_info["dataset_name"],
                                "model_name": "lightgbm",
                                "model_family": "boosted_tree_modern",
                                "seed": int(seed),
                                "calibration_method": "raw",
                                "validation_nll_raw": rev03.multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                "validation_nll_calibrated": rev03.multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                "validation_ece_raw": rev03.expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                "validation_ece_calibrated": rev03.expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                **raw_detector_info,
                            }
                        )
                        score_metric_rows.extend(
                            rev03.compute_score_metrics(
                                dataset_info=dataset_info,
                                model_name="lightgbm",
                                seed=seed,
                                calibration_method="raw",
                                probability_variant="raw",
                                y_true=y_test_enc,
                                probs=raw_test_probs,
                                detector=raw_detector,
                                model_family="boosted_tree_modern",
                            )
                        )

                        for method in CALIBRATION_METHODS:
                            calibrator, fit_info = rev03.fit_calibrator(
                                base,
                                method,
                                raw_probs=raw_calibration_probs,
                                raw_logits=raw_calibration_logits,
                                targets=y_calibration_enc,
                            )
                            calibrated_calibration_probs = rev03.transform_probabilities(
                                base,
                                method,
                                calibrator,
                                raw_probs=raw_calibration_probs,
                                raw_logits=raw_calibration_logits,
                            )
                            calibrated_test_probs = rev03.transform_probabilities(
                                base,
                                method,
                                calibrator,
                                raw_probs=raw_test_probs,
                                raw_logits=raw_test_logits,
                            )
                            detector = rev03.ErrorDetector()
                            detector_info = detector.fit(calibrated_calibration_probs, y_calibration_enc)
                            fit_rows.append(
                                {
                                    "dataset_slug": dataset_slug,
                                    "dataset_name": dataset_info["dataset_name"],
                                    "model_name": "lightgbm",
                                    "model_family": "boosted_tree_modern",
                                    "seed": int(seed),
                                    "calibration_method": method,
                                    "validation_nll_raw": rev03.multiclass_nll(y_calibration_enc, raw_calibration_probs),
                                    "validation_nll_calibrated": rev03.multiclass_nll(y_calibration_enc, calibrated_calibration_probs),
                                    "validation_ece_raw": rev03.expected_calibration_error(y_calibration_enc, raw_calibration_probs),
                                    "validation_ece_calibrated": rev03.expected_calibration_error(y_calibration_enc, calibrated_calibration_probs),
                                    **fit_info,
                                    **detector_info,
                                }
                            )
                            score_metric_rows.extend(
                                rev03.compute_score_metrics(
                                    dataset_info=dataset_info,
                                    model_name="lightgbm",
                                    seed=seed,
                                    calibration_method=method,
                                    probability_variant="calibrated",
                                    y_true=y_test_enc,
                                    probs=calibrated_test_probs,
                                    detector=detector,
                                    model_family="boosted_tree_modern",
                                )
                            )
                    except Exception as exc:
                        summary["errors"].append(
                            {
                                "dataset_slug": dataset_slug,
                                "seed": int(seed),
                                "error": str(exc),
                                "traceback": traceback.format_exc(),
                            }
                        )
                        safe_print(f"    failed: {exc}")
            except Exception as exc:
                summary["errors"].append(
                    {
                        "dataset_slug": dataset_slug,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                )
                safe_print(f"  dataset failed: {exc}")

        metrics_df = pd.DataFrame(score_metric_rows).sort_values(
            ["dataset_slug", "seed", "calibration_method", "score_name"]
        ).reset_index(drop=True)
        fit_df = pd.DataFrame(fit_rows).sort_values(
            ["dataset_slug", "seed", "calibration_method"]
        ).reset_index(drop=True)
        metrics_df.to_csv(metrics_path, index=False)
        fit_df.to_csv(fit_path, index=False)

        pair_df = base.build_entropy_pair_rows(metrics_df)
        entropy_tests_df = rev03.build_cluster_aware_entropy_tests(pair_df)
        baseline_comparison_df = rev03.build_baseline_comparison(metrics_df)
        baseline_tests_df = rev03.build_baseline_dataset_tests(metrics_df)

        entropy_tests_df.to_csv(entropy_tests_path, index=False)
        baseline_comparison_df.to_csv(baseline_comparison_path, index=False)
        baseline_tests_df.to_csv(baseline_tests_path, index=False)

        summary["status"] = "success"
        summary["elapsed_seconds"] = float(time.time() - started_at)
        summary["artifacts"] = {
            "lightgbm_score_metrics_csv": str(metrics_path),
            "lightgbm_fit_summary_csv": str(fit_path),
            "entropy_cluster_tests_csv": str(entropy_tests_path),
            "baseline_comparison_csv": str(baseline_comparison_path),
            "baseline_dataset_tests_csv": str(baseline_tests_path),
        }
        lookup = {
            (row["comparison"], row["calibration_method"], row["metric"]): row
            for row in baseline_tests_df.to_dict(orient="records")
        }
        summary["key_findings"] = {
            "raw_entropy_vs_max_probability_aurc": lookup.get(("entropy_vs_max_probability", "raw", "aurc")),
            "temperature_entropy_vs_max_probability_aurc": lookup.get(("entropy_vs_max_probability", "temperature", "aurc")),
            "vector_scaling_entropy_vs_max_probability_aurc": lookup.get(("entropy_vs_max_probability", "vector_scaling", "aurc")),
            "raw_entropy_vs_learned_error_detector_aurc": lookup.get(("entropy_vs_learned_error_detector", "raw", "aurc")),
            "temperature_entropy_vs_learned_error_detector_aurc": lookup.get(("entropy_vs_learned_error_detector", "temperature", "aurc")),
        }
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "ok", "results": str(results_path)}, ensure_ascii=False))
        return 0
    except Exception as exc:
        summary["status"] = "error"
        summary["elapsed_seconds"] = float(time.time() - started_at)
        summary["fatal_error"] = str(exc)
        summary["traceback"] = traceback.format_exc()
        write_json(results_path, summary)
        safe_print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
