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
import re
import sys
import traceback
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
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


def json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return sorted(json_ready(item) for item in value)
    if isinstance(value, tuple):
        return [json_ready(item) for item in value]
    if isinstance(value, list):
        return [json_ready(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_ready(val) for key, val in value.items()}
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=json_ready), encoding="utf-8")


def write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: format_csv_value(row.get(key)) for key in fieldnames})


def format_csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set, dict)):
        return json.dumps(json_ready(value), sort_keys=True)
    return value


def find_exp_root(start: Path) -> Path:
    for candidate in [start] + list(start.parents):
        if (candidate / "task_01").exists() and (candidate / "results_summary.json").exists():
            return candidate
    raise FileNotFoundError("Could not derive experiment root from script path.")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


def normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace("_", "-")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def canonical_name_from_slug(slug: str) -> str:
    slug = normalize_text(slug)
    if re.search(r"-\d+$", slug):
        slug = re.sub(r"-\d+$", "", slug)
    return slug


def canonical_name_from_dataset_name(name: str) -> str:
    return normalize_text(name)


def infer_task_type(class_count: Any) -> str:
    try:
        count = int(float(str(class_count)))
    except Exception:
        return "unknown"
    if count == 2:
        return "binary"
    if count > 2:
        return "multiclass"
    return "unknown"


def parse_artifact_mapping(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    text = str(value).strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        import ast

        parsed = ast.literal_eval(text)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def discover_metric_columns(rows: List[Dict[str, str]]) -> Dict[str, List[str]]:
    if not rows:
        return {}
    columns = list(rows[0].keys())
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_", "sr_cov_", "ach_cov_", "cov_risk_", "ach_risk_", "thr_at_", "cov_at_", "srisk_at_"]:
        matches = sorted(col for col in columns if col.startswith(prefix))
        if matches:
            families[prefix] = matches
    return families


def inspect_npz_members(path: Path) -> Dict[str, Any]:
    try:
        with zipfile.ZipFile(path, "r") as archive:
            members = sorted(archive.namelist())
        return {"exists": True, "members": members}
    except Exception as exc:
        return {"exists": False, "error": f"{type(exc).__name__}: {exc}"}


def collect_task_01_context(exp_root: Path) -> Dict[str, Any]:
    task01_dir = exp_root / "task_01"
    results = read_json(task01_dir / "results.json", {})
    outputs_manifest = read_json(task01_dir / "outputs" / "manifest.json", [])
    benchmark_manifest = read_json(task01_dir / "benchmark_outputs" / "manifest.json", [])
    excluded = read_json(task01_dir / "benchmark_outputs" / "excluded_datasets.json", [])
    qc_rows = read_csv_rows(task01_dir / "benchmark_outputs" / "quality_control_report.csv")
    return {
        "task01_dir": task01_dir,
        "results": results,
        "outputs_manifest": outputs_manifest if isinstance(outputs_manifest, list) else [],
        "benchmark_manifest": benchmark_manifest if isinstance(benchmark_manifest, list) else [],
        "excluded": excluded if isinstance(excluded, list) else [],
        "qc_rows": qc_rows,
    }


def add_dataset_record(ledger: Dict[str, Dict[str, Any]], canonical: str) -> Dict[str, Any]:
    if canonical not in ledger:
        ledger[canonical] = {
            "canonical_dataset": canonical,
            "display_name": canonical,
            "paper_candidate": False,
            "paper_selected_27": False,
            "benchmark_selected_15": False,
            "completed_task02": False,
            "completed_task03": False,
            "completed_task04": False,
            "completed_task05": False,
            "completed_any": False,
            "exclusion_reason": "",
            "exclusion_stage": "",
            "task_type": "unknown",
            "class_count": None,
            "source_dataset_names": set(),
            "observed_slugs": set(),
            "observed_data_ids": set(),
            "selected_manifest_slugs": set(),
            "benchmark_manifest_slugs": set(),
            "task02_slugs": set(),
            "task03_slugs": set(),
            "task04_slugs": set(),
            "task05_slugs": set(),
            "artifact_flags": Counter(),
            "split_identifiers": set(),
            "notes": set(),
            "reuse_blockers": set(),
            "selection_status": "unseen",
        }
    return ledger[canonical]


def integrate_task01_manifests(context: Dict[str, Any], ledger: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    results = context["results"]
    candidates = list(results.get("config", {}).get("candidate_datasets", []) or [])
    candidate_canonicals = {canonical_name_from_dataset_name(name) for name in candidates}
    selected_names = set(results.get("selected_datasets", []) or [])
    output_entries = context["outputs_manifest"]
    benchmark_entries = context["benchmark_manifest"]
    excluded_entries = context["excluded"]

    for candidate_name in candidates:
        canonical = canonical_name_from_dataset_name(candidate_name)
        row = add_dataset_record(ledger, canonical)
        row["paper_candidate"] = True
        row["source_dataset_names"].add(candidate_name)
        row["display_name"] = candidate_name

    for name in selected_names:
        canonical = canonical_name_from_dataset_name(name)
        row = add_dataset_record(ledger, canonical)
        row["paper_candidate"] = True
        row["paper_selected_27"] = True
        row["source_dataset_names"].add(name)
        row["display_name"] = name

    for entry in output_entries:
        dataset_name = entry.get("dataset_name") or entry.get("dataset_slug") or "unknown"
        canonical = canonical_name_from_dataset_name(dataset_name)
        row = add_dataset_record(ledger, canonical)
        row["paper_selected_27"] = True
        row["source_dataset_names"].add(dataset_name)
        row["display_name"] = dataset_name
        slug = entry.get("dataset_slug")
        if slug:
            row["observed_slugs"].add(slug)
            row["selected_manifest_slugs"].add(slug)
        if entry.get("num_classes") is not None:
            row["class_count"] = entry.get("num_classes")
            row["task_type"] = infer_task_type(entry.get("num_classes"))
        data_files = entry.get("data_files", {})
        if isinstance(data_files, dict):
            row["split_identifiers"].update(sorted(data_files.keys()))

    for entry in benchmark_entries:
        dataset_name = entry.get("dataset_name") or entry.get("dataset_slug") or "unknown"
        canonical = canonical_name_from_dataset_name(dataset_name)
        row = add_dataset_record(ledger, canonical)
        row["benchmark_selected_15"] = True
        row["source_dataset_names"].add(dataset_name)
        row["display_name"] = dataset_name
        slug = entry.get("dataset_slug")
        if slug:
            row["observed_slugs"].add(slug)
            row["benchmark_manifest_slugs"].add(slug)
        if entry.get("data_id") not in (None, ""):
            row["observed_data_ids"].add(str(entry.get("data_id")))
        if entry.get("class_count") is not None:
            row["class_count"] = entry.get("class_count")
            row["task_type"] = infer_task_type(entry.get("class_count"))
        artifacts = parse_artifact_mapping(entry.get("artifacts"))
        for key in artifacts:
            row["artifact_flags"][f"benchmark_{key}"] += 1
        split_sizes = entry.get("split_sizes", {})
        if isinstance(split_sizes, dict):
            row["split_identifiers"].update(sorted(split_sizes.keys()))

    for entry in excluded_entries:
        candidate = entry.get("candidate", {}) if isinstance(entry, dict) else {}
        name = candidate.get("name") or candidate.get("dataset_name") or "unknown"
        canonical = canonical_name_from_dataset_name(name)
        row = add_dataset_record(ledger, canonical)
        row["paper_candidate"] = canonical in candidate_canonicals
        row["source_dataset_names"].add(name)
        row["display_name"] = name
        if not row["exclusion_reason"]:
            row["exclusion_reason"] = str(entry.get("reason", "")).strip()
            row["exclusion_stage"] = "task_01_benchmark_outputs"

    counts = results.get("counts", {})
    return {
        "task01_candidates_count": counts.get("candidates"),
        "task01_selected_count": counts.get("selected"),
        "task01_excluded_count": counts.get("excluded"),
        "task01_benchmark_manifest_count": len(benchmark_entries),
        "task01_outputs_manifest_count": len(output_entries),
        "task01_excluded_manifest_count": len(excluded_entries),
    }


def integrate_qc_rows(context: Dict[str, Any], ledger: Dict[str, Dict[str, Any]]) -> None:
    for row_data in context["qc_rows"]:
        dataset_name = row_data.get("dataset_name") or "unknown"
        canonical = canonical_name_from_dataset_name(dataset_name)
        row = add_dataset_record(ledger, canonical)
        if row_data.get("class_count"):
            row["class_count"] = row_data["class_count"]
            row["task_type"] = infer_task_type(row_data["class_count"])
        row["split_identifiers"].update(
            key.replace("_size", "")
            for key in row_data
            if key.endswith("_size") and row_data.get(key) not in ("", None)
        )


def integrate_task_results(exp_root: Path, ledger: Dict[str, Dict[str, Any]], errors: List[str]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "task02_successful_runs": 0,
        "task03_successful_runs": 0,
        "task04_runs": 0,
        "task05_successful_datasets": 0,
        "task05_failed_datasets": 0,
    }

    task02 = read_json(exp_root / "task_02" / "results.json", {})
    for run in task02.get("successful_runs", []) or []:
        dataset_name = run.get("dataset_name") or run.get("dataset_slug") or "unknown"
        canonical = canonical_name_from_dataset_name(dataset_name)
        row = add_dataset_record(ledger, canonical)
        row["completed_task02"] = True
        row["completed_any"] = True
        row["task02_slugs"].add(run.get("dataset_slug", ""))
        if run.get("dataset_slug"):
            row["observed_slugs"].add(run["dataset_slug"])
        if run.get("data_id") is not None:
            row["observed_data_ids"].add(str(run["data_id"]))
        if run.get("class_count") is not None:
            row["class_count"] = run.get("class_count")
            row["task_type"] = infer_task_type(run.get("class_count"))
        artifacts = run.get("artifacts", {})
        if isinstance(artifacts, dict):
            for key in artifacts:
                row["artifact_flags"][f"task02_{key}"] += 1
        thresholds = run.get("thresholds", {})
        if isinstance(thresholds, dict):
            row["artifact_flags"]["task02_thresholds"] += len(thresholds)
        summary["task02_successful_runs"] += 1

    task03 = read_json(exp_root / "task_03" / "results.json", {})
    for run in task03.get("successful_runs", []) or []:
        dataset_name = run.get("dataset_name") or run.get("dataset_slug") or "unknown"
        canonical = canonical_name_from_dataset_name(dataset_name)
        row = add_dataset_record(ledger, canonical)
        row["completed_task03"] = True
        row["completed_any"] = True
        row["task03_slugs"].add(run.get("dataset_slug", ""))
        if run.get("dataset_slug"):
            row["observed_slugs"].add(run["dataset_slug"])
        if run.get("data_id") is not None:
            row["observed_data_ids"].add(str(run["data_id"]))
        if run.get("class_count") is not None:
            row["class_count"] = run.get("class_count")
            row["task_type"] = infer_task_type(run.get("class_count"))
        artifacts = run.get("artifacts", {})
        if isinstance(artifacts, dict):
            for key in artifacts:
                row["artifact_flags"][f"task03_{key}"] += 1
        thresholds = run.get("thresholds", {})
        if isinstance(thresholds, dict):
            row["artifact_flags"]["task03_thresholds"] += len(thresholds)
        if row.get("benchmark_selected_15") and row.get("dataset_name") != run.get("dataset_slug"):
            pass
        summary["task03_successful_runs"] += 1

    task04 = read_json(exp_root / "task_04" / "results.json", {})
    summary["task04_runs"] = len(task04.get("runs", []) or [])

    task05 = read_json(exp_root / "task_05" / "results.json", {})
    datasets = task05.get("datasets", {}) or {}
    for dataset_slug, payload in datasets.items():
        canonical = canonical_name_from_slug(dataset_slug)
        row = add_dataset_record(ledger, canonical)
        row["completed_task05"] = True
        row["completed_any"] = True
        row["task05_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        if isinstance(payload, dict):
            artifacts = payload.get("artifacts", {})
            if isinstance(artifacts, dict):
                for key in artifacts:
                    row["artifact_flags"][f"task05_{key}"] += 1
        summary["task05_successful_datasets"] += 1

    for error in task05.get("errors", []) or []:
        dataset_slug = error.get("dataset_slug") or "unknown"
        canonical = canonical_name_from_slug(dataset_slug)
        row = add_dataset_record(ledger, canonical)
        row["task05_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        row["notes"].add("task_05_failure")
        row["reuse_blockers"].add(str(error.get("error", "task_05 failed")))
        summary["task05_failed_datasets"] += 1

    if task05.get("errors"):
        errors.extend(str(item.get("error", "task_05 error")) for item in task05.get("errors", []))
    return summary


def parse_task02_task03_artifacts(exp_root: Path, ledger: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    inventory: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    counts = Counter()
    base_roots = [
        ("task_02", exp_root / "task_02" / "outputs"),
        ("task_03", exp_root / "task_03" / "outputs"),
    ]
    pattern = re.compile(r"seed_(\d+)_(validation|test)_(predictions|scores)\.(csv|npz)$")

    for task_name, base in base_roots:
        if not base.exists():
            continue
        for root, _, files in os.walk(base):
            for file_name in files:
                path = Path(root) / file_name
                rel = path.relative_to(base).parts
                if len(rel) < 4:
                    continue
                folder, dataset_slug, model_name = rel[0], rel[1], rel[2]
                canonical = canonical_name_from_slug(dataset_slug)
                row = add_dataset_record(ledger, canonical)
                row["observed_slugs"].add(dataset_slug)
                match = pattern.match(file_name)
                if not match:
                    continue
                seed, split, kind, ext = match.groups()
                rec = inventory[canonical][dataset_slug].setdefault(
                    f"{task_name}:{model_name}:seed_{seed}",
                    {
                        "task": task_name,
                        "dataset_slug": dataset_slug,
                        "canonical_dataset": canonical,
                        "model_name": model_name,
                        "seed": int(seed),
                        "splits": defaultdict(dict),
                        "score_family_files": [],
                        "prediction_family_files": [],
                        "reusable_without_retraining": False,
                        "reuse_requirements_missing": [],
                    },
                )
                rec["splits"][split][f"{kind}_{ext}"] = str(path.relative_to(exp_root))
                if kind == "scores":
                    rec["score_family_files"].append(str(path.relative_to(exp_root)))
                else:
                    rec["prediction_family_files"].append(str(path.relative_to(exp_root)))
                row["artifact_flags"][f"{task_name}_{folder}_{kind}_{ext}"] += 1
                row["split_identifiers"].add(split)
                counts[f"{task_name}_{kind}_{ext}"] += 1

    threshold_pattern = re.compile(r"seed_(\d+)_thresholds\.json$")
    for task_name in ["task_02", "task_03"]:
        threshold_root = exp_root / task_name / "outputs" / "thresholds"
        if not threshold_root.exists():
            continue
        for path in threshold_root.rglob("*.json"):
            rel = path.relative_to(threshold_root).parts
            if len(rel) < 3:
                continue
            dataset_slug, model_name, file_name = rel[0], rel[1], rel[2]
            match = threshold_pattern.match(file_name)
            if not match:
                continue
            seed = match.group(1)
            canonical = canonical_name_from_slug(dataset_slug)
            rec = inventory[canonical][dataset_slug].setdefault(
                f"{task_name}:{model_name}:seed_{seed}",
                {
                    "task": task_name,
                    "dataset_slug": dataset_slug,
                    "canonical_dataset": canonical,
                    "model_name": model_name,
                    "seed": int(seed),
                    "splits": defaultdict(dict),
                    "score_family_files": [],
                    "prediction_family_files": [],
                    "reusable_without_retraining": False,
                    "reuse_requirements_missing": [],
                },
            )
            rec["thresholds_json"] = str(path.relative_to(exp_root))
            add_dataset_record(ledger, canonical)["artifact_flags"][f"{task_name}_thresholds_json"] += 1
            counts[f"{task_name}_thresholds_json"] += 1

    return {"inventory": inventory, "counts": counts}


def parse_task04_artifacts(exp_root: Path, ledger: Dict[str, Dict[str, Any]], inventory: Dict[str, Any]) -> Counter:
    counts = Counter()
    task04_dir = exp_root / "task_04" / "outputs"
    if not task04_dir.exists():
        return counts

    threshold_pattern = re.compile(r"seed_(\d+)_(none|temperature)_thresholds\.json$")
    metric_pattern = re.compile(r"seed_(\d+)_(none|temperature)_metrics\.json$")
    calibrated_pattern = re.compile(r"seed_(\d+)_(validation|test)_(none|temperature)\.npz$")
    selective_pattern = re.compile(r"seed_(\d+)_test_(none|temperature)_selective\.csv$")

    for path in (task04_dir / "calibrated_predictions").rglob("*.npz"):
        rel = path.relative_to(task04_dir / "calibrated_predictions").parts
        if len(rel) < 3:
            continue
        dataset_slug = rel[1] if rel[0] == "predictions" else rel[0]
        match = calibrated_pattern.match(path.name)
        if not match:
            continue
        seed, split, calibration = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        model_candidates = [
            key
            for key in inventory.get(canonical, {}).get(dataset_slug, {})
            if key.endswith(f"seed_{seed}")
        ]
        if model_candidates:
            for key in model_candidates:
                inventory[canonical][dataset_slug][key].setdefault("calibrated_predictions", {}).setdefault(calibration, {})[split] = str(path.relative_to(exp_root))
        row = add_dataset_record(ledger, canonical)
        row["completed_task04"] = True
        row["completed_any"] = True
        row["task04_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        row["artifact_flags"][f"task04_calibrated_{calibration}_{split}_npz"] += 1
        counts[f"task04_calibrated_{calibration}_{split}_npz"] += 1

    for path in (task04_dir / "metrics").rglob("*.json"):
        rel = path.relative_to(task04_dir / "metrics").parts
        if len(rel) < 3:
            continue
        dataset_slug = rel[1] if rel[0] == "predictions" else rel[0]
        match = metric_pattern.match(path.name)
        if not match:
            continue
        seed, calibration = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        for key in inventory.get(canonical, {}).get(dataset_slug, {}):
            if key.endswith(f"seed_{seed}"):
                inventory[canonical][dataset_slug][key].setdefault("task04_metrics_json", {})[calibration] = str(path.relative_to(exp_root))
        row = add_dataset_record(ledger, canonical)
        row["completed_task04"] = True
        row["completed_any"] = True
        row["task04_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        row["artifact_flags"][f"task04_metrics_{calibration}_json"] += 1
        counts[f"task04_metrics_{calibration}_json"] += 1

    for path in (task04_dir / "thresholds").rglob("*.json"):
        rel = path.relative_to(task04_dir / "thresholds").parts
        if len(rel) < 3:
            continue
        dataset_slug = rel[1] if rel[0] == "predictions" else rel[0]
        match = threshold_pattern.match(path.name)
        if not match:
            continue
        seed, calibration = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        for key in inventory.get(canonical, {}).get(dataset_slug, {}):
            if key.endswith(f"seed_{seed}"):
                inventory[canonical][dataset_slug][key].setdefault("task04_thresholds_json", {})[calibration] = str(path.relative_to(exp_root))
        row = add_dataset_record(ledger, canonical)
        row["completed_task04"] = True
        row["completed_any"] = True
        row["task04_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        row["artifact_flags"][f"task04_thresholds_{calibration}_json"] += 1
        counts[f"task04_thresholds_{calibration}_json"] += 1

    for path in (task04_dir / "selective_outputs").rglob("*.csv"):
        rel = path.relative_to(task04_dir / "selective_outputs").parts
        if len(rel) < 3:
            continue
        dataset_slug = rel[1] if rel[0] == "predictions" else rel[0]
        match = selective_pattern.match(path.name)
        if not match:
            continue
        seed, calibration = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        for key in inventory.get(canonical, {}).get(dataset_slug, {}):
            if key.endswith(f"seed_{seed}"):
                inventory[canonical][dataset_slug][key].setdefault("task04_selective_csv", {})[calibration] = str(path.relative_to(exp_root))
        row = add_dataset_record(ledger, canonical)
        row["completed_task04"] = True
        row["completed_any"] = True
        row["task04_slugs"].add(dataset_slug)
        row["observed_slugs"].add(dataset_slug)
        row["artifact_flags"][f"task04_selective_{calibration}_csv"] += 1
        counts[f"task04_selective_{calibration}_csv"] += 1

    return counts


def parse_task05_artifacts(exp_root: Path, ledger: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    base = exp_root / "task_05" / "outputs"
    inventory: Dict[str, Dict[str, Any]] = defaultdict(dict)
    counts = Counter()
    if not base.exists():
        return {"inventory": inventory, "counts": counts}

    ensemble_pattern = re.compile(r"(.+?)_(test|validation)_ensemble\.npz$")
    mc_pattern = re.compile(r"(.+?)_(test|validation)_mc_samples\.npz$")
    mc_summary_pattern = re.compile(r"(.+?)_mc_summary\.json$")
    conformal_csv_pattern = re.compile(r"(.+?)_conformal_thresholds\.csv$")
    conformal_json_pattern = re.compile(r"(.+?)_conformal_(summary|nonconformity)\.json$")

    for path in (base / "ensemble_predictions").glob("*.npz"):
        match = ensemble_pattern.match(path.name)
        if not match:
            continue
        dataset_slug, split = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        rec = inventory[canonical].setdefault(dataset_slug, {"dataset_slug": dataset_slug, "artifact_types": defaultdict(dict)})
        rec["artifact_types"]["ensemble_npz"][split] = {
            "path": str(path.relative_to(exp_root)),
            "npz": inspect_npz_members(path),
        }
        add_dataset_record(ledger, canonical)["artifact_flags"][f"task05_ensemble_{split}_npz"] += 1
        counts[f"task05_ensemble_{split}_npz"] += 1

    for path in (base / "mc_dropout").glob("*.npz"):
        match = mc_pattern.match(path.name)
        if not match:
            continue
        dataset_slug, split = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        rec = inventory[canonical].setdefault(dataset_slug, {"dataset_slug": dataset_slug, "artifact_types": defaultdict(dict)})
        rec["artifact_types"]["mc_dropout_npz"][split] = {
            "path": str(path.relative_to(exp_root)),
            "npz": inspect_npz_members(path),
        }
        add_dataset_record(ledger, canonical)["artifact_flags"][f"task05_mc_{split}_npz"] += 1
        counts[f"task05_mc_{split}_npz"] += 1

    for path in (base / "mc_dropout").glob("*.json"):
        match = mc_summary_pattern.match(path.name)
        if not match:
            continue
        dataset_slug = match.group(1)
        canonical = canonical_name_from_slug(dataset_slug)
        rec = inventory[canonical].setdefault(dataset_slug, {"dataset_slug": dataset_slug, "artifact_types": defaultdict(dict)})
        rec["artifact_types"]["mc_summary_json"] = str(path.relative_to(exp_root))
        add_dataset_record(ledger, canonical)["artifact_flags"]["task05_mc_summary_json"] += 1
        counts["task05_mc_summary_json"] += 1

    for path in (base / "conformal").glob("*.csv"):
        match = conformal_csv_pattern.match(path.name)
        if not match:
            continue
        dataset_slug = match.group(1)
        canonical = canonical_name_from_slug(dataset_slug)
        rec = inventory[canonical].setdefault(dataset_slug, {"dataset_slug": dataset_slug, "artifact_types": defaultdict(dict)})
        rec["artifact_types"]["conformal_thresholds_csv"] = str(path.relative_to(exp_root))
        add_dataset_record(ledger, canonical)["artifact_flags"]["task05_conformal_thresholds_csv"] += 1
        counts["task05_conformal_thresholds_csv"] += 1

    for path in (base / "conformal").glob("*.json"):
        match = conformal_json_pattern.match(path.name)
        if not match:
            continue
        dataset_slug, kind = match.groups()
        canonical = canonical_name_from_slug(dataset_slug)
        rec = inventory[canonical].setdefault(dataset_slug, {"dataset_slug": dataset_slug, "artifact_types": defaultdict(dict)})
        rec["artifact_types"][f"conformal_{kind}_json"] = str(path.relative_to(exp_root))
        add_dataset_record(ledger, canonical)["artifact_flags"][f"task05_conformal_{kind}_json"] += 1
        counts[f"task05_conformal_{kind}_json"] += 1

    return {"inventory": inventory, "counts": counts}


def finalize_inventory(exp_root: Path, inventory: Dict[str, Any], heavy_inventory: Dict[str, Any], ledger: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    artifact_inventory: Dict[str, Any] = {}
    reusable_count = 0

    for canonical in sorted(set(inventory.keys()) | set(heavy_inventory.keys())):
        artifact_inventory[canonical] = {"dataset_variants": {}, "reusable_combinations": [], "notes": []}

        for dataset_slug in sorted(set(inventory.get(canonical, {}).keys()) | set(heavy_inventory.get(canonical, {}).keys())):
            variant_payload: Dict[str, Any] = {"runs": [], "heavy_baselines": {}}

            for _, run_data in sorted(inventory.get(canonical, {}).get(dataset_slug, {}).items()):
                missing = []
                has_prediction = bool(run_data.get("prediction_family_files"))
                has_scores = bool(run_data.get("score_family_files"))
                if not has_prediction and not has_scores:
                    missing.append("predictions_or_scores")
                if "validation" not in run_data.get("splits", {}) or "test" not in run_data.get("splits", {}):
                    missing.append("both_validation_and_test_artifacts")
                run_data["reusable_without_retraining"] = len(missing) == 0
                run_data["reuse_requirements_missing"] = missing
                variant_payload["runs"].append(json_ready(run_data))
                if run_data["reusable_without_retraining"]:
                    reusable_count += 1
                    artifact_inventory[canonical]["reusable_combinations"].append(
                        {
                            "dataset_slug": dataset_slug,
                            "task": run_data["task"],
                            "model_name": run_data["model_name"],
                            "seed": run_data["seed"],
                            "available_calibrations": sorted((run_data.get("calibrated_predictions") or {}).keys()),
                            "has_thresholds": bool(run_data.get("thresholds_json") or run_data.get("task04_thresholds_json")),
                            "has_selective_outputs": bool(run_data.get("task04_selective_csv")),
                        }
                    )

            if dataset_slug in heavy_inventory.get(canonical, {}):
                variant_payload["heavy_baselines"] = json_ready(heavy_inventory[canonical][dataset_slug]["artifact_types"])

            artifact_inventory[canonical]["dataset_variants"][dataset_slug] = variant_payload

        row = ledger.get(canonical)
        if row is not None:
            if not row["paper_candidate"] and (row["completed_any"] or row["benchmark_selected_15"]):
                row["notes"].add("observed_outside_original_32_candidate_list")
            if row["paper_selected_27"] and not row["benchmark_selected_15"]:
                row["notes"].add("selected_in_task01_outputs_but_absent_from_15_dataset_benchmark_subset")
            if row["benchmark_selected_15"] and not row["paper_selected_27"]:
                row["notes"].add("present_in_15_dataset_benchmark_subset_without_corresponding_task01_selected_name")
            if row["completed_task05"] and row["reuse_blockers"]:
                row["notes"].add("task05_partial_failure")

    artifact_inventory["_summary"] = {
        "canonical_dataset_count": len([key for key in artifact_inventory.keys() if key != "_summary"]),
        "reusable_combination_count": reusable_count,
    }
    return artifact_inventory


def build_selection_status(row: Dict[str, Any]) -> str:
    if row["benchmark_selected_15"]:
        return "benchmark_subset_15"
    if row["paper_selected_27"]:
        return "selected_in_task01_27_only"
    if row["paper_candidate"]:
        return "candidate_only"
    if row["completed_any"]:
        return "downstream_only"
    return "unseen"


def build_ledger_rows(ledger: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for canonical in sorted(ledger):
        row = ledger[canonical]
        row["selection_status"] = build_selection_status(row)
        if not row["completed_any"]:
            if row["benchmark_selected_15"]:
                row["reuse_blockers"].add("no_downstream_runs_found")
            elif row["paper_selected_27"]:
                row["reuse_blockers"].add("not_promoted_into_observed_benchmark_runs")
            elif row["paper_candidate"] and row["exclusion_reason"]:
                row["reuse_blockers"].add("excluded_before_reusable_artifacts_were_generated")

        output_row = {
            "canonical_dataset": canonical,
            "display_name": row["display_name"],
            "paper_candidate": row["paper_candidate"],
            "paper_selected_27": row["paper_selected_27"],
            "benchmark_selected_15": row["benchmark_selected_15"],
            "completed_task02": row["completed_task02"],
            "completed_task03": row["completed_task03"],
            "completed_task04": row["completed_task04"],
            "completed_task05": row["completed_task05"],
            "completed_any": row["completed_any"],
            "selection_status": row["selection_status"],
            "exclusion_stage": row["exclusion_stage"],
            "exclusion_reason": row["exclusion_reason"],
            "task_type": row["task_type"],
            "class_count": row["class_count"],
            "source_dataset_names": sorted(item for item in row["source_dataset_names"] if item),
            "observed_slugs": sorted(item for item in row["observed_slugs"] if item),
            "observed_data_ids": sorted(item for item in row["observed_data_ids"] if item),
            "selected_manifest_slugs": sorted(item for item in row["selected_manifest_slugs"] if item),
            "benchmark_manifest_slugs": sorted(item for item in row["benchmark_manifest_slugs"] if item),
            "task02_slugs": sorted(item for item in row["task02_slugs"] if item),
            "task03_slugs": sorted(item for item in row["task03_slugs"] if item),
            "task04_slugs": sorted(item for item in row["task04_slugs"] if item),
            "task05_slugs": sorted(item for item in row["task05_slugs"] if item),
            "split_identifiers": sorted(item for item in row["split_identifiers"] if item),
            "artifact_flags": dict(sorted(row["artifact_flags"].items())),
            "artifact_flag_count": int(sum(row["artifact_flags"].values())),
            "notes": sorted(item for item in row["notes"] if item),
            "reuse_blockers": sorted(item for item in row["reuse_blockers"] if item),
        }
        rows.append(output_row)
    return rows


def summarize_counts(ledger_rows: List[Dict[str, Any]], metric_families: Dict[str, List[str]]) -> Dict[str, Any]:
    status_counts = Counter(row["selection_status"] for row in ledger_rows)
    task_type_counts = Counter(row["task_type"] for row in ledger_rows)
    candidate_rows = [row for row in ledger_rows if row["paper_candidate"]]
    selected_rows = [row for row in ledger_rows if row["paper_selected_27"]]
    benchmark_rows = [row for row in ledger_rows if row["benchmark_selected_15"]]
    downstream_only_rows = [row for row in ledger_rows if row["selection_status"] == "downstream_only"]
    completed_rows = [row for row in ledger_rows if row["completed_any"]]

    return {
        "final_counts": {
            "ledger_rows_total": len(ledger_rows),
            "paper_candidates_32": len(candidate_rows),
            "paper_selected_27": len(selected_rows),
            "benchmark_subset_15": len(benchmark_rows),
            "completed_any": len(completed_rows),
            "downstream_only_not_in_original_candidates": len(downstream_only_rows),
        },
        "selection_status_counts": dict(sorted(status_counts.items())),
        "task_type_counts": dict(sorted(task_type_counts.items())),
        "candidate_exclusions": [
            {
                "canonical_dataset": row["canonical_dataset"],
                "display_name": row["display_name"],
                "exclusion_reason": row["exclusion_reason"],
            }
            for row in ledger_rows
            if row["paper_candidate"] and row["exclusion_reason"]
        ],
        "selected_but_not_benchmark_subset": sorted(
            row["canonical_dataset"]
            for row in ledger_rows
            if row["paper_selected_27"] and not row["benchmark_selected_15"]
        ),
        "benchmark_or_downstream_not_in_original_32": sorted(
            row["canonical_dataset"]
            for row in ledger_rows
            if not row["paper_candidate"] and (row["benchmark_selected_15"] or row["completed_any"])
        ),
        "metric_column_families_detected": metric_families,
    }


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    results_path = script_dir / "results.json"
    benchmark_csv = script_dir / "benchmark_audit.csv"
    artifact_json = script_dir / "artifact_inventory.json"
    accounting_json = script_dir / "dataset_accounting_summary.json"

    safe_print("Deriving experiment root from script path")
    errors: List[str] = []
    try:
        exp_root = find_exp_root(script_dir)
        safe_print(f"Experiment root: {exp_root}")

        ledger: Dict[str, Dict[str, Any]] = {}
        context = collect_task_01_context(exp_root)
        count_summary = integrate_task01_manifests(context, ledger)
        integrate_qc_rows(context, ledger)
        downstream_summary = integrate_task_results(exp_root, ledger, errors)

        safe_print("Scanning prediction, score, calibration, and heavy-baseline artifacts")
        base_inventory_result = parse_task02_task03_artifacts(exp_root, ledger)
        task04_counts = parse_task04_artifacts(exp_root, ledger, base_inventory_result["inventory"])
        task05_inventory_result = parse_task05_artifacts(exp_root, ledger)

        metrics_rows = read_csv_rows(exp_root / "task_04" / "outputs" / "tables" / "metrics_table.csv")
        merged_rows = read_csv_rows(exp_root / "task_06" / "merged_results.csv")
        metric_families = {
            "task_04_metrics_table": discover_metric_columns(metrics_rows),
            "task_06_merged_results": discover_metric_columns(merged_rows),
        }

        artifact_inventory = finalize_inventory(
            exp_root,
            base_inventory_result["inventory"],
            task05_inventory_result["inventory"],
            ledger,
        )
        ledger_rows = build_ledger_rows(ledger)
        accounting = summarize_counts(ledger_rows, metric_families)
        accounting["derived_from"] = {
            "script_dir": str(script_dir),
            "experiment_root": str(exp_root),
            "count_summary": count_summary,
            "downstream_summary": downstream_summary,
            "artifact_scan_counts": {
                **dict(base_inventory_result["counts"]),
                **dict(task04_counts),
                **dict(task05_inventory_result["counts"]),
            },
        }

        safe_print(f"Writing {benchmark_csv.name}")
        csv_fieldnames = [
            "canonical_dataset",
            "display_name",
            "paper_candidate",
            "paper_selected_27",
            "benchmark_selected_15",
            "completed_task02",
            "completed_task03",
            "completed_task04",
            "completed_task05",
            "completed_any",
            "selection_status",
            "exclusion_stage",
            "exclusion_reason",
            "task_type",
            "class_count",
            "source_dataset_names",
            "observed_slugs",
            "observed_data_ids",
            "selected_manifest_slugs",
            "benchmark_manifest_slugs",
            "task02_slugs",
            "task03_slugs",
            "task04_slugs",
            "task05_slugs",
            "split_identifiers",
            "artifact_flag_count",
            "artifact_flags",
            "notes",
            "reuse_blockers",
        ]
        write_csv(benchmark_csv, csv_fieldnames, ledger_rows)

        safe_print(f"Writing {artifact_json.name}")
        write_json(artifact_json, artifact_inventory)

        safe_print(f"Writing {accounting_json.name}")
        write_json(accounting_json, accounting)

        results = {
            "status": "success",
            "script_dir": str(script_dir),
            "experiment_root": str(exp_root),
            "outputs": {
                "benchmark_audit_csv": benchmark_csv.name,
                "artifact_inventory_json": artifact_json.name,
                "dataset_accounting_summary_json": accounting_json.name,
            },
            "ledger_row_count": len(ledger_rows),
            "paper_candidates_32": accounting["final_counts"]["paper_candidates_32"],
            "paper_selected_27": accounting["final_counts"]["paper_selected_27"],
            "benchmark_subset_15": accounting["final_counts"]["benchmark_subset_15"],
            "completed_any": accounting["final_counts"]["completed_any"],
            "reusable_combination_count": artifact_inventory["_summary"]["reusable_combination_count"],
            "errors_detected": errors,
            "metric_column_families_detected": metric_families,
        }
        write_json(results_path, results)
        safe_print("Audit complete")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "script_dir": str(script_dir),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "errors_detected": errors,
        }
        write_json(results_path, error_payload)
        safe_print(error_payload["error"])
        return 1


if __name__ == "__main__":
    sys.exit(main())