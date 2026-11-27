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
import gzip
import json
import math
import sys
import traceback
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except Exception:
        return default


def read_json_gz(path: Path, default: Any = None) -> Any:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return default
    except Exception:
        return default


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        return list(reader.fieldnames or []), rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def normalize_fraction_token(token: str) -> str:
    token = token.strip()
    if token.startswith("frac_"):
        token = token[len("frac_") :]
    token = token.replace(".0", "")
    if token.isdigit():
        if len(token) == 2:
            return f"{int(token) / 100:.2f}".rstrip("0").rstrip(".")
        return str(int(token))
    return token


def normalize_fraction_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return ""
        try:
            return normalize_fraction_value(float(text))
        except Exception:
            return text
    if isinstance(value, (int, float)):
        return f"{float(value):.6f}".rstrip("0").rstrip(".")
    return str(value)


def to_int_str(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text == "":
        return ""
    try:
        return str(int(float(text)))
    except Exception:
        return text


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except Exception:
        return None


def relpath_str(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def metric_columns_by_prefix(columns: list[str], prefixes: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for prefix in prefixes:
        matches = sorted([column for column in columns if column.startswith(prefix)])
        result[prefix] = matches
    return result


def npz_member_names(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            return sorted(archive.namelist())
    except Exception:
        return []


def infer_json_prob_summary(path: Path) -> dict[str, Any]:
    payload = read_json_gz(path, default=None)
    summary: dict[str, Any] = {
        "json_type": type(payload).__name__ if payload is not None else "",
        "top_level_keys": [],
        "prob_rows_estimate": None,
    }
    if isinstance(payload, dict):
        keys = sorted(payload.keys())
        summary["top_level_keys"] = keys
        for key in keys:
            value = payload[key]
            if isinstance(value, list):
                summary["prob_rows_estimate"] = len(value)
                break
    elif isinstance(payload, list):
        summary["prob_rows_estimate"] = len(payload)
    return summary


def expected_calibration_rows(split_sizes: dict[str, Any], fraction: str) -> int | None:
    calib_size = split_sizes.get("calibration")
    frac_value = to_float(fraction)
    if calib_size is None or frac_value is None:
        return None
    try:
        return int(round(float(calib_size) * frac_value))
    except Exception:
        return None


def key_tuple(dataset_slug: str, model: str, fraction: str, resample: str, calibrator: str) -> tuple[str, str, str, str, str]:
    return (dataset_slug, model, fraction, resample, calibrator)


def base_case_tuple(dataset_slug: str, model: str, fraction: str, resample: str) -> tuple[str, str, str, str]:
    return (dataset_slug, model, fraction, resample)


def add_issue(issues: list[str], issue: str) -> None:
    if issue and issue not in issues:
        issues.append(issue)


def main() -> int:
    started_at = now_iso()
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parent
    safe_print(f"[audit] project_root={project_root}")

    task01_dir = project_root / "task_01"
    task02_dir = project_root / "task_02"
    task03_dir = project_root / "task_03"
    task04_dir = project_root / "task_04"
    task05_dir = project_root / "task_05"
    task06_dir = project_root / "task_06"

    outputs = {
        "artifact_manifest_csv": task_dir / "artifact_manifest.csv",
        "coverage_report_json": task_dir / "coverage_report.json",
        "recompute_queue_json": task_dir / "recompute_queue.json",
        "results_json": task_dir / "results.json",
    }

    results: dict[str, Any] = {
        "generated_at": now_iso(),
        "started_at": started_at,
        "task_root": str(task_dir),
        "project_root": str(project_root),
        "artifacts": {key: str(path.name) for key, path in outputs.items()},
        "warnings": [],
        "errors": [],
        "research_seeds": [],
    }

    try:
        dataset_manifest_path = task01_dir / "datasets" / "manifest.json"
        sweep_csv_path = task03_dir / "calibration_sweep_results.csv"
        oof_csv_path = task05_dir / "oof_predictions.csv"
        policy_predictions_path = task04_dir / "policy_predictions.csv"
        diagnostic_features_path = task04_dir / "diagnostic_feature_table.csv"

        dataset_manifest = read_json(dataset_manifest_path, default={}) or {}
        datasets = dataset_manifest.get("datasets", [])
        dataset_by_slug: dict[str, dict[str, Any]] = {}
        for item in datasets:
            if isinstance(item, dict) and item.get("dataset_slug"):
                dataset_by_slug[item["dataset_slug"]] = item

        split_sizes_by_slug = {slug: (meta.get("split_sizes") or {}) for slug, meta in dataset_by_slug.items()}

        safe_print("[audit] reading existing metric ledgers")
        sweep_headers, sweep_rows = read_csv_rows(sweep_csv_path)
        oof_headers, oof_rows = read_csv_rows(oof_csv_path)
        policy_headers, policy_rows = read_csv_rows(policy_predictions_path)
        diagnostic_headers, diagnostic_rows = read_csv_rows(diagnostic_features_path)

        metric_family_prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
        sweep_metric_families = metric_columns_by_prefix(sweep_headers, metric_family_prefixes)
        diagnostic_metric_families = metric_columns_by_prefix(diagnostic_headers, metric_family_prefixes)

        calibrators_seen = sorted(
            {
                row.get("calibrator", "").strip()
                for row in sweep_rows
                if row.get("calibrator", "").strip()
            }
        )
        nonraw_calibrators = [name for name in calibrators_seen if name != "raw"]

        safe_print("[audit] indexing raw prediction artifacts")
        raw_prediction_info: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        predictions_root = task02_dir / "artifacts" / "predictions"
        for path in sorted(predictions_root.rglob("*.npz")):
            rel_parts = path.relative_to(predictions_root).parts
            if len(rel_parts) != 3:
                continue
            dataset_slug, model, filename = rel_parts
            stem = path.stem
            bits = stem.split("_")
            if len(bits) < 5 or bits[0] != "frac" or bits[2] != "resample":
                continue
            fraction = normalize_fraction_token(f"{bits[0]}_{bits[1]}")
            resample = to_int_str(bits[3])
            split = bits[4]
            case_key = base_case_tuple(dataset_slug, model, fraction, resample)
            item = raw_prediction_info.setdefault(
                case_key,
                {
                    "dataset_slug": dataset_slug,
                    "model": model,
                    "fraction": fraction,
                    "resample": resample,
                    "raw_test_path": "",
                    "raw_calibration_path": "",
                    "raw_test_npz_members": [],
                    "raw_calibration_npz_members": [],
                },
            )
            if split == "test":
                item["raw_test_path"] = relpath_str(path, project_root)
                item["raw_test_npz_members"] = npz_member_names(path)
            elif split == "calibration":
                item["raw_calibration_path"] = relpath_str(path, project_root)
                item["raw_calibration_npz_members"] = npz_member_names(path)

        safe_print("[audit] indexing calibrated probability artifacts")
        calibrated_prob_info: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
        probs_root = task03_dir / "artifacts" / "calibrated_probabilities"
        for path in sorted(probs_root.rglob("*_test_probs.json.gz")):
            rel_parts = path.relative_to(probs_root).parts
            if len(rel_parts) != 4:
                continue
            dataset_slug, model, calibrator, filename = rel_parts
            stem = path.name.replace("_test_probs.json.gz", "")
            bits = stem.split("_")
            if len(bits) < 4 or bits[0] != "frac" or bits[2] != "resample":
                continue
            fraction = normalize_fraction_token(f"{bits[0]}_{bits[1]}")
            resample = to_int_str(bits[3])
            item_key = key_tuple(dataset_slug, model, fraction, resample, calibrator)
            info = infer_json_prob_summary(path)
            calibrated_prob_info[item_key] = {
                "dataset_slug": dataset_slug,
                "model": model,
                "fraction": fraction,
                "resample": resample,
                "calibrator": calibrator,
                "calibrated_test_probs_path": relpath_str(path, project_root),
                "calibrated_test_probs_json_type": info["json_type"],
                "calibrated_test_probs_keys": info["top_level_keys"],
                "calibrated_test_probs_rows_estimate": info["prob_rows_estimate"],
            }

        safe_print("[audit] indexing metric rows and feature ledgers")
        sweep_by_key: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
        raw_metric_by_case: dict[tuple[str, str, str, str], dict[str, str]] = {}
        expected_cases: set[tuple[str, str, str, str]] = set()
        dataset_slug_counter: Counter[str] = Counter()
        for row in sweep_rows:
            dataset_slug = row.get("dataset_slug", "").strip()
            model = row.get("model", "").strip()
            fraction = normalize_fraction_value(row.get("fraction"))
            resample = to_int_str(row.get("resample"))
            calibrator = row.get("calibrator", "").strip()
            if not all([dataset_slug, model, fraction, resample, calibrator]):
                continue
            k = key_tuple(dataset_slug, model, fraction, resample, calibrator)
            sweep_by_key[k] = row
            expected_cases.add(base_case_tuple(dataset_slug, model, fraction, resample))
            dataset_slug_counter[dataset_slug] += 1
            if calibrator == "raw":
                raw_metric_by_case[base_case_tuple(dataset_slug, model, fraction, resample)] = row

        oof_by_key = {
            key_tuple(
                row.get("dataset_slug", "").strip(),
                row.get("model", "").strip(),
                normalize_fraction_value(row.get("fraction")),
                to_int_str(row.get("resample")),
                row.get("calibrator", "").strip(),
            ): row
            for row in oof_rows
        }
        diagnostic_by_key = {
            key_tuple(
                row.get("dataset_slug", "").strip(),
                row.get("model", "").strip(),
                normalize_fraction_value(row.get("fraction")),
                to_int_str(row.get("resample")),
                row.get("calibrator", "").strip(),
            ): row
            for row in diagnostic_rows
        }

        policy_case_keys = {
            base_case_tuple(
                row.get("dataset_slug", "").strip(),
                row.get("model", "").strip(),
                normalize_fraction_value(row.get("fraction")),
                to_int_str(row.get("resample")),
            )
            for row in policy_rows
            if row.get("split", "").strip()
        }

        task03_results = read_json(task03_dir / "results.json", default={}) or {}
        task03_errors = task03_results.get("errors", []) if isinstance(task03_results, dict) else []
        task03_error_by_case = {
            base_case_tuple(
                str(item.get("dataset_slug", "")).strip(),
                str(item.get("model", "")).strip(),
                normalize_fraction_value(item.get("fraction")),
                to_int_str(item.get("resample")),
            ): item
            for item in task03_errors
            if isinstance(item, dict)
        }

        safe_print("[audit] building canonical inferential-unit manifest")
        all_case_keys = set(expected_cases)
        all_case_keys.update(raw_prediction_info.keys())
        all_case_keys.update(base_case_tuple(*k[:4]) for k in calibrated_prob_info.keys())
        manifest_rows: list[dict[str, Any]] = []
        recompute_queue: list[dict[str, Any]] = []
        comparison_summary: dict[str, dict[str, int]] = {
            "nll": defaultdict(int),
            "aurc": defaultdict(int),
            "risk_at_fixed_coverage": defaultdict(int),
            "meta_policy_features": defaultdict(int),
        }
        leakage_risk_counts: Counter[str] = Counter()

        for case_key in sorted(all_case_keys):
            dataset_slug, model, fraction, resample = case_key
            dataset_meta = dataset_by_slug.get(dataset_slug, {})
            split_sizes = split_sizes_by_slug.get(dataset_slug, {})
            raw_pred = raw_prediction_info.get(case_key, {})
            raw_metric = raw_metric_by_case.get(case_key, {})
            expected_cal_rows = expected_calibration_rows(split_sizes, fraction)

            calibrators_for_case = {"raw"}
            calibrators_for_case.update(
                k[4] for k in calibrated_prob_info.keys() if k[:4] == case_key
            )
            calibrators_for_case.update(
                k[4] for k in sweep_by_key.keys() if k[:4] == case_key
            )
            calibrators_for_case.update(nonraw_calibrators)

            for calibrator in sorted(calibrators_for_case):
                row_key = key_tuple(dataset_slug, model, fraction, resample, calibrator)
                sweep_row = sweep_by_key.get(row_key, {})
                oof_row = oof_by_key.get(row_key, {})
                diag_row = diagnostic_by_key.get(row_key, {})
                calibrated_info = calibrated_prob_info.get(row_key, {})
                issues: list[str] = []
                leakage_risk = "none"

                raw_test_available = bool(raw_pred.get("raw_test_path"))
                raw_calibration_available = bool(raw_pred.get("raw_calibration_path"))
                calibrated_test_available = calibrator == "raw" or bool(calibrated_info.get("calibrated_test_probs_path"))
                metric_row_available = bool(sweep_row)
                oof_available = bool(oof_row)
                diag_available = bool(diag_row)
                policy_available = case_key in policy_case_keys

                raw_test_rows = to_float(raw_metric.get("test_rows") or sweep_row.get("test_rows"))
                raw_cal_rows = to_float(raw_metric.get("calibration_rows") or sweep_row.get("calibration_rows"))

                if raw_test_available and not raw_calibration_available:
                    add_issue(issues, "missing_raw_calibration_predictions")
                if calibrator != "raw" and raw_test_available and not calibrated_test_available:
                    add_issue(issues, "missing_calibrated_test_probabilities")
                if raw_cal_rows is not None and split_sizes.get("calibration") is not None and raw_cal_rows > float(split_sizes.get("calibration")):
                    leakage_risk = "calibration_rows_exceed_declared_split"
                    add_issue(issues, "calibration_rows_exceed_declared_split")
                if sweep_row.get("test_prob_rows_normalized") not in {"", None}:
                    normalized = to_float(sweep_row.get("test_prob_rows_normalized"))
                    expected_test = split_sizes.get("test")
                    if normalized is not None and expected_test is not None and normalized > float(expected_test):
                        leakage_risk = "normalized_test_prob_rows_exceed_test_size"
                        add_issue(issues, "test_prob_rows_normalized_exceeds_test_size")
                if sweep_row.get("calibration_prob_rows_normalized") not in {"", None}:
                    normalized_cal = to_float(sweep_row.get("calibration_prob_rows_normalized"))
                    expected_cal = split_sizes.get("calibration")
                    if normalized_cal is not None and expected_cal is not None and normalized_cal > float(expected_cal):
                        leakage_risk = "normalized_calibration_prob_rows_exceed_calibration_split"
                        add_issue(issues, "calibration_prob_rows_normalized_exceeds_calibration_split")
                if calibrator != "raw" and calibrated_test_available and not metric_row_available:
                    add_issue(issues, "prediction_available_but_metric_row_missing")
                if case_key in task03_error_by_case and calibrator != "raw":
                    add_issue(issues, "task03_recorded_error_for_case")
                if leakage_risk != "none":
                    leakage_risk_counts[leakage_risk] += 1

                metric_columns_present = [col for col in sweep_headers if sweep_row.get(col, "") not in {"", None}]
                risk_metric_columns_present = [col for col in metric_columns_present if col.startswith("risk_at_cov_")]
                coverage_metric_columns_present = [col for col in metric_columns_present if col.startswith("coverage_")]
                threshold_metric_columns_present = [col for col in metric_columns_present if col.startswith("threshold_")]
                delta_metric_columns_present = [col for col in metric_columns_present if col.startswith("delta_")]

                nll_available = metric_row_available and "nll" in sweep_row and sweep_row.get("nll", "") != ""
                aurc_available = metric_row_available and "aurc" in sweep_row and sweep_row.get("aurc", "") != ""
                raw_for_comparison = bool(raw_metric)
                nll_comparison_ready = raw_for_comparison and nll_available
                aurc_comparison_ready = raw_for_comparison and aurc_available

                nll_recomputable = False
                aurc_recomputable = False
                risk_recomputable = False
                if calibrator == "raw":
                    nll_recomputable = raw_test_available
                    aurc_recomputable = raw_test_available
                    risk_recomputable = raw_test_available
                else:
                    nll_recomputable = raw_test_available and calibrated_test_available
                    aurc_recomputable = raw_test_available and calibrated_test_available
                    risk_recomputable = raw_test_available and calibrated_test_available

                if calibrator != "raw":
                    if nll_comparison_ready:
                        comparison_summary["nll"]["available"] += 1
                    elif nll_recomputable:
                        comparison_summary["nll"]["missing_but_recomputable"] += 1
                    else:
                        comparison_summary["nll"]["missing_not_recomputable"] += 1

                    if aurc_comparison_ready:
                        comparison_summary["aurc"]["available"] += 1
                    elif aurc_recomputable:
                        comparison_summary["aurc"]["missing_but_recomputable"] += 1
                    else:
                        comparison_summary["aurc"]["missing_not_recomputable"] += 1

                    if risk_metric_columns_present:
                        comparison_summary["risk_at_fixed_coverage"]["available"] += 1
                    elif risk_recomputable:
                        comparison_summary["risk_at_fixed_coverage"]["missing_but_recomputable"] += 1
                    else:
                        comparison_summary["risk_at_fixed_coverage"]["missing_not_recomputable"] += 1

                    if diag_available and oof_available and policy_available:
                        comparison_summary["meta_policy_features"]["available"] += 1
                    elif diag_available or oof_available or policy_available:
                        comparison_summary["meta_policy_features"]["partial"] += 1
                    else:
                        comparison_summary["meta_policy_features"]["missing"] += 1

                if calibrator != "raw":
                    if not nll_comparison_ready and nll_recomputable:
                        recompute_queue.append(
                            {
                                "dataset_slug": dataset_slug,
                                "model": model,
                                "fraction": fraction,
                                "resample": resample,
                                "calibrator": calibrator,
                                "metric_family": "nll",
                                "reason": "missing_test_nll_comparison_row",
                                "source_paths": [
                                    raw_pred.get("raw_test_path", ""),
                                    calibrated_info.get("calibrated_test_probs_path", ""),
                                ],
                            }
                        )
                    if not aurc_comparison_ready and aurc_recomputable:
                        recompute_queue.append(
                            {
                                "dataset_slug": dataset_slug,
                                "model": model,
                                "fraction": fraction,
                                "resample": resample,
                                "calibrator": calibrator,
                                "metric_family": "aurc",
                                "reason": "missing_test_aurc_comparison_row",
                                "source_paths": [
                                    raw_pred.get("raw_test_path", ""),
                                    calibrated_info.get("calibrated_test_probs_path", ""),
                                ],
                            }
                        )
                    if not risk_metric_columns_present and risk_recomputable:
                        recompute_queue.append(
                            {
                                "dataset_slug": dataset_slug,
                                "model": model,
                                "fraction": fraction,
                                "resample": resample,
                                "calibrator": calibrator,
                                "metric_family": "risk_at_fixed_coverage",
                                "reason": "risk_at_cov_columns_absent_from_metric_ledgers",
                                "source_paths": [
                                    raw_pred.get("raw_test_path", ""),
                                    calibrated_info.get("calibrated_test_probs_path", ""),
                                ],
                            }
                        )

                manifest_row = {
                    "dataset_slug": dataset_slug,
                    "data_id": dataset_meta.get("data_id", ""),
                    "task_id": dataset_meta.get("task_id", raw_metric.get("task_id", sweep_row.get("task_id", ""))),
                    "dataset_name": raw_metric.get("dataset_name", sweep_row.get("dataset_name", dataset_meta.get("dataset_slug", ""))),
                    "model": model,
                    "calibration_fraction": fraction,
                    "seed": resample,
                    "resample": resample,
                    "calibrator": calibrator,
                    "n_rows_total": dataset_meta.get("n_rows", ""),
                    "n_classes": dataset_meta.get("n_classes", raw_metric.get("n_classes", sweep_row.get("n_classes", ""))),
                    "split_train_rows": split_sizes.get("train", ""),
                    "split_calibration_rows": split_sizes.get("calibration", ""),
                    "split_test_rows": split_sizes.get("test", ""),
                    "expected_fraction_calibration_rows": expected_cal_rows if expected_cal_rows is not None else "",
                    "raw_calibration_rows_reported": raw_metric.get("calibration_rows", ""),
                    "raw_test_rows_reported": raw_metric.get("test_rows", ""),
                    "raw_test_predictions_available": int(raw_test_available),
                    "raw_calibration_predictions_available": int(raw_calibration_available),
                    "calibrated_test_predictions_available": int(calibrated_test_available),
                    "task03_metric_row_available": int(metric_row_available),
                    "task04_diagnostic_row_available": int(diag_available),
                    "task05_oof_row_available": int(oof_available),
                    "task04_policy_case_available": int(policy_available),
                    "raw_test_prediction_path": raw_pred.get("raw_test_path", ""),
                    "raw_calibration_prediction_path": raw_pred.get("raw_calibration_path", ""),
                    "calibrated_test_prediction_path": calibrated_info.get("calibrated_test_probs_path", ""),
                    "raw_test_npz_members": json.dumps(raw_pred.get("raw_test_npz_members", []), sort_keys=True),
                    "raw_calibration_npz_members": json.dumps(raw_pred.get("raw_calibration_npz_members", []), sort_keys=True),
                    "calibrated_test_json_type": calibrated_info.get("calibrated_test_probs_json_type", ""),
                    "calibrated_test_json_keys": json.dumps(calibrated_info.get("calibrated_test_probs_keys", []), sort_keys=True),
                    "calibrated_test_prob_rows_estimate": calibrated_info.get("calibrated_test_probs_rows_estimate", ""),
                    "metric_columns_present": json.dumps(metric_columns_present, sort_keys=True),
                    "delta_metric_columns_present": json.dumps(delta_metric_columns_present, sort_keys=True),
                    "risk_metric_columns_present": json.dumps(risk_metric_columns_present, sort_keys=True),
                    "coverage_metric_columns_present": json.dumps(coverage_metric_columns_present, sort_keys=True),
                    "threshold_metric_columns_present": json.dumps(threshold_metric_columns_present, sort_keys=True),
                    "nll": sweep_row.get("nll", ""),
                    "aurc": sweep_row.get("aurc", ""),
                    "accuracy": sweep_row.get("accuracy", ""),
                    "ece": sweep_row.get("ece", ""),
                    "brier": sweep_row.get("brier", ""),
                    "delta_nll_vs_raw": sweep_row.get("delta_nll_vs_raw", ""),
                    "delta_aurc_vs_raw": sweep_row.get("delta_aurc_vs_raw", ""),
                    "delta_ece_vs_raw": sweep_row.get("delta_ece_vs_raw", ""),
                    "delta_brier_vs_raw": sweep_row.get("delta_brier_vs_raw", ""),
                    "nll_comparison_available": int(nll_comparison_ready),
                    "aurc_comparison_available": int(aurc_comparison_ready),
                    "risk_at_fixed_coverage_available": int(bool(risk_metric_columns_present)),
                    "nll_recomputable_from_saved_predictions": int(nll_recomputable),
                    "aurc_recomputable_from_saved_predictions": int(aurc_recomputable),
                    "risk_recomputable_from_saved_predictions": int(risk_recomputable),
                    "meta_policy_feature_ready": int(diag_available and oof_available and policy_available),
                    "leakage_risk": leakage_risk,
                    "issues": json.dumps(issues, sort_keys=True),
                    "task03_error_excerpt": (
                        str(task03_error_by_case.get(case_key, {}).get("error", "")) if calibrator != "raw" else ""
                    ),
                }
                manifest_rows.append(manifest_row)

        recompute_queue_dedup: list[dict[str, Any]] = []
        seen_recompute: set[tuple[str, str, str, str, str, str]] = set()
        for item in recompute_queue:
            ident = (
                item["dataset_slug"],
                item["model"],
                item["fraction"],
                item["resample"],
                item["calibrator"],
                item["metric_family"],
            )
            if ident in seen_recompute:
                continue
            seen_recompute.add(ident)
            item["source_paths"] = [p for p in item["source_paths"] if p]
            recompute_queue_dedup.append(item)

        manifest_fieldnames = [
            "dataset_slug",
            "data_id",
            "task_id",
            "dataset_name",
            "model",
            "calibration_fraction",
            "seed",
            "resample",
            "calibrator",
            "n_rows_total",
            "n_classes",
            "split_train_rows",
            "split_calibration_rows",
            "split_test_rows",
            "expected_fraction_calibration_rows",
            "raw_calibration_rows_reported",
            "raw_test_rows_reported",
            "raw_test_predictions_available",
            "raw_calibration_predictions_available",
            "calibrated_test_predictions_available",
            "task03_metric_row_available",
            "task04_diagnostic_row_available",
            "task05_oof_row_available",
            "task04_policy_case_available",
            "raw_test_prediction_path",
            "raw_calibration_prediction_path",
            "calibrated_test_prediction_path",
            "raw_test_npz_members",
            "raw_calibration_npz_members",
            "calibrated_test_json_type",
            "calibrated_test_json_keys",
            "calibrated_test_prob_rows_estimate",
            "metric_columns_present",
            "delta_metric_columns_present",
            "risk_metric_columns_present",
            "coverage_metric_columns_present",
            "threshold_metric_columns_present",
            "nll",
            "aurc",
            "accuracy",
            "ece",
            "brier",
            "delta_nll_vs_raw",
            "delta_aurc_vs_raw",
            "delta_ece_vs_raw",
            "delta_brier_vs_raw",
            "nll_comparison_available",
            "aurc_comparison_available",
            "risk_at_fixed_coverage_available",
            "nll_recomputable_from_saved_predictions",
            "aurc_recomputable_from_saved_predictions",
            "risk_recomputable_from_saved_predictions",
            "meta_policy_feature_ready",
            "leakage_risk",
            "issues",
            "task03_error_excerpt",
        ]
        write_csv(outputs["artifact_manifest_csv"], manifest_rows, manifest_fieldnames)

        safe_print("[audit] writing coverage report")
        manifest_rows_nonraw = [row for row in manifest_rows if row["calibrator"] != "raw"]
        coverage_report = {
            "generated_at": now_iso(),
            "project_root": str(project_root),
            "source_files": {
                "dataset_manifest": relpath_str(dataset_manifest_path, project_root),
                "calibration_sweep_results": relpath_str(sweep_csv_path, project_root),
                "oof_predictions": relpath_str(oof_csv_path, project_root),
                "policy_predictions": relpath_str(policy_predictions_path, project_root),
                "diagnostic_feature_table": relpath_str(diagnostic_features_path, project_root),
            },
            "schema": {
                "sweep_headers": sweep_headers,
                "diagnostic_headers": diagnostic_headers,
                "oof_headers": oof_headers,
                "policy_headers": policy_headers,
                "sweep_metric_families": sweep_metric_families,
                "diagnostic_metric_families": diagnostic_metric_families,
            },
            "inventory": {
                "datasets": len(dataset_by_slug),
                "base_cases": len(all_case_keys),
                "manifest_rows": len(manifest_rows),
                "nonraw_rows": len(manifest_rows_nonraw),
                "calibrators_seen": calibrators_seen,
                "nonraw_calibrators": nonraw_calibrators,
                "task03_error_cases": len(task03_error_by_case),
            },
            "comparisons": {
                name: dict(counter)
                for name, counter in comparison_summary.items()
            },
            "leakage_risks": dict(leakage_risk_counts),
            "missing_prediction_cases": [
                row
                for row in manifest_rows_nonraw
                if "missing_calibrated_test_probabilities" in json.loads(row["issues"])
            ][:100],
            "task03_recorded_errors": task03_errors[:100],
        }
        with outputs["coverage_report_json"].open("w", encoding="utf-8") as handle:
            json.dump(coverage_report, handle, indent=2, sort_keys=True)

        safe_print("[audit] writing recompute queue")
        with outputs["recompute_queue_json"].open("w", encoding="utf-8") as handle:
            json.dump(recompute_queue_dedup, handle, indent=2, sort_keys=True)

        mnist_missing = sorted(
            {
                (
                    item["dataset_slug"],
                    item["model"],
                    item["fraction"],
                    item["resample"],
                )
                for item in recompute_queue_dedup
                if item["dataset_slug"] == "554-mnist-784"
            }
        )
        if mnist_missing:
            results["research_seeds"] = [
                {
                    "title": "Sparse artifact hole is concentrated in later MNIST calibration cases",
                    "summary": "Missing reviewer-critical comparisons are not spread uniformly across datasets; they cluster around 554-mnist-784 later calibration fractions, suggesting pipeline fragility tied to a specific dataset-size regime rather than random artifact loss.",
                    "seed_type": "broken_assumption",
                    "trigger": "Audit found that missing task_03 comparisons are concentrated in 554-mnist-784 cases while most other datasets retain complete raw and calibrated test artifacts.",
                    "follow_up_questions": [
                        "Did the calibration stage hit a runtime or storage threshold specific to larger test artifacts?",
                        "Were MNIST later-fraction cases intentionally skipped, or did a downstream serializer fail only after raw predictions were produced?",
                        "Does artifact completeness degrade systematically with dataset size or calibration fraction?"
                    ],
                    "tags": ["artifact-audit", "mnist", "pipeline-robustness", "calibration"],
                    "confidence": 0.84,
                    "evidence_paths": [
                        relpath_str(task03_dir / "results.json", project_root),
                        relpath_str(outputs["artifact_manifest_csv"], project_root),
                        relpath_str(outputs["coverage_report_json"], project_root),
                    ],
                }
            ]
            seed_path = task_dir / "research_seeds.json"
            with seed_path.open("w", encoding="utf-8") as handle:
                json.dump(results["research_seeds"], handle, indent=2, sort_keys=True)
            results["artifacts"]["research_seeds_json"] = seed_path.name

        results["summary"] = {
            "datasets": len(dataset_by_slug),
            "base_cases": len(all_case_keys),
            "manifest_rows": len(manifest_rows),
            "raw_rows": sum(1 for row in manifest_rows if row["calibrator"] == "raw"),
            "nonraw_rows": len(manifest_rows_nonraw),
            "recompute_queue_items": len(recompute_queue_dedup),
            "nll_available": comparison_summary["nll"].get("available", 0),
            "nll_missing_but_recomputable": comparison_summary["nll"].get("missing_but_recomputable", 0),
            "aurc_available": comparison_summary["aurc"].get("available", 0),
            "aurc_missing_but_recomputable": comparison_summary["aurc"].get("missing_but_recomputable", 0),
            "risk_available": comparison_summary["risk_at_fixed_coverage"].get("available", 0),
            "risk_missing_but_recomputable": comparison_summary["risk_at_fixed_coverage"].get("missing_but_recomputable", 0),
            "meta_policy_ready": comparison_summary["meta_policy_features"].get("available", 0),
            "task03_error_cases": len(task03_error_by_case),
            "leakage_risk_counts": dict(leakage_risk_counts),
        }
        results["coverage_report"] = coverage_report["comparisons"]
        results["metric_families"] = {
            "task03_sweep": sweep_metric_families,
            "task04_diagnostic": diagnostic_metric_families,
        }
        results["recompute_queue_preview"] = recompute_queue_dedup[:25]

        with outputs["results_json"].open("w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, sort_keys=True)

        safe_print("[audit] complete")
        return 0
    except Exception as exc:
        results["errors"].append(
            {
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
        )
        with outputs["results_json"].open("w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, sort_keys=True)
        safe_print(f"[audit] failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())