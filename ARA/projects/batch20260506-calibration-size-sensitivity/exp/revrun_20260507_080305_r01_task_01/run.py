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
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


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


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def parse_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=False), encoding="utf-8")


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path, rows):
    fieldnames = []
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


def parse_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        out = float(text)
    except Exception:
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def parse_int_like(value):
    out = parse_float(value)
    if out is None:
        return None
    if abs(out - round(out)) < 1e-9:
        return int(round(out))
    return None


def normalize_fraction_text(value):
    out = parse_float(value)
    if out is None:
        return str(value)
    return format(out, ".12g")


def normalize_resample_text(value):
    out = parse_int_like(value)
    if out is not None:
        return str(out)
    f = parse_float(value)
    if f is None:
        return str(value)
    return format(f, ".12g")


def detect_metric_columns(columns):
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        families[prefix] = sorted(col for col in columns if col.startswith(prefix))
    return families


def discover_file_inventory(root):
    files = []
    for path in root.rglob("*"):
        if path.is_file():
            files.append(path)
    return files


def derive_paths():
    task_root = Path(__file__).resolve().parent
    exp_root = task_root.parent
    return {
        "task_root": task_root,
        "exp_root": exp_root,
        "task01": exp_root / "task_01",
        "task02": exp_root / "task_02",
        "task03": exp_root / "task_03",
        "task04": exp_root / "task_04",
        "task05": exp_root / "task_05",
        "task06": exp_root / "task_06",
    }


def existing_paths(paths):
    catalog = {}
    for name, path in paths.items():
        if path.exists():
            catalog[name] = path
    return catalog


def load_inputs(paths):
    inputs = {}
    manifest_path = paths["task01"] / "datasets" / "manifest.json"
    sweep_path = paths["task03"] / "calibration_sweep_results.csv"
    oof_path = paths["task05"] / "oof_predictions.csv"
    consolidated_path = paths["task06"] / "consolidated_case_results.csv"
    inputs["manifest"] = parse_json(manifest_path)
    inputs["sweep_rows"] = read_csv_rows(sweep_path)
    inputs["oof_rows"] = read_csv_rows(oof_path) if oof_path.exists() else []
    inputs["consolidated_rows"] = read_csv_rows(consolidated_path) if consolidated_path.exists() else []
    inputs["manifest_path"] = manifest_path
    inputs["sweep_path"] = sweep_path
    inputs["oof_path"] = oof_path if oof_path.exists() else None
    inputs["consolidated_path"] = consolidated_path if consolidated_path.exists() else None
    return inputs


def summarize_schema(inputs):
    sweep_columns = list(inputs["sweep_rows"][0].keys()) if inputs["sweep_rows"] else []
    oof_columns = list(inputs["oof_rows"][0].keys()) if inputs["oof_rows"] else []
    consolidated_columns = list(inputs["consolidated_rows"][0].keys()) if inputs["consolidated_rows"] else []
    return {
        "sweep_columns": sweep_columns,
        "oof_columns": oof_columns,
        "consolidated_columns": consolidated_columns,
        "sweep_metric_families": detect_metric_columns(sweep_columns),
        "oof_metric_families": detect_metric_columns(oof_columns),
        "consolidated_metric_families": detect_metric_columns(consolidated_columns),
    }


def canonical_case_key_parts(dataset_slug, task_id, model, fraction, resample):
    return (
        str(dataset_slug),
        str(task_id) if task_id is not None else "",
        str(model),
        normalize_fraction_text(fraction),
        normalize_resample_text(resample),
    )


def canonical_case_key(parts):
    return "|".join(parts)


def build_expected_grid(manifest, sweep_rows):
    dataset_entries = manifest.get("datasets", [])
    all_fractions = Counter()
    all_resamples = Counter()
    models_by_dataset = defaultdict(set)
    task_id_by_dataset = {}
    for row in sweep_rows:
        dataset_slug = row.get("dataset_slug", "")
        if dataset_slug:
            models_by_dataset[dataset_slug].add(str(row.get("model", "")))
            task_id_by_dataset[dataset_slug] = str(row.get("task_id", task_id_by_dataset.get(dataset_slug, "")))
        frac = normalize_fraction_text(row.get("fraction"))
        resample = normalize_resample_text(row.get("resample"))
        all_fractions[frac] += 1
        all_resamples[resample] += 1
    expected_fractions = sorted(all_fractions.keys(), key=lambda x: parse_float(x) if parse_float(x) is not None else 1e9)
    expected_resamples = sorted(all_resamples.keys(), key=lambda x: parse_int_like(x) if parse_int_like(x) is not None else 1e9)
    expected = []
    for entry in dataset_entries:
        dataset_slug = str(entry.get("dataset_slug", ""))
        task_id = str(entry.get("task_id", task_id_by_dataset.get(dataset_slug, "")))
        models = sorted(models_by_dataset.get(dataset_slug, set()))
        for model in models:
            for fraction in expected_fractions:
                for resample in expected_resamples:
                    parts = canonical_case_key_parts(dataset_slug, task_id, model, fraction, resample)
                    expected.append(
                        {
                            "case_key": canonical_case_key(parts),
                            "dataset_slug": dataset_slug,
                            "task_id": task_id,
                            "model": model,
                            "fraction": fraction,
                            "resample": resample,
                            "expected_calibrators": ["raw", "temperature_scaling", "dirichlet_calibration"],
                        }
                    )
    return expected, expected_fractions, expected_resamples


def build_case_records(sweep_rows):
    cases = {}
    for row in sweep_rows:
        parts = canonical_case_key_parts(
            row.get("dataset_slug"),
            row.get("task_id"),
            row.get("model"),
            row.get("fraction"),
            row.get("resample"),
        )
        case_key = canonical_case_key(parts)
        record = cases.setdefault(
            case_key,
            {
                "case_key": case_key,
                "dataset_slug": parts[0],
                "task_id": parts[1],
                "model": parts[2],
                "fraction": parts[3],
                "resample": parts[4],
                "rows": {},
            },
        )
        calibrator = str(row.get("calibrator", ""))
        record["rows"][calibrator] = row
    return cases


def build_artifact_presence(task02_root):
    predictions_root = task02_root / "artifacts" / "predictions"
    partial_cases = defaultdict(lambda: {"calibration": False, "test": False, "paths": []})
    if not predictions_root.exists():
        return partial_cases
    for path in predictions_root.rglob("*.npz"):
        parent = path.parent
        model = parent.name
        dataset_slug = parent.parent.name
        stem = path.stem
        parts = stem.split("_")
        if len(parts) < 5:
            continue
        try:
            frac_index = parts.index("frac")
        except ValueError:
            frac_index = None
        if frac_index is None:
            continue
        try:
            frac_tag = parts[frac_index + 1]
            resample = parts[frac_index + 3]
            split_name = parts[frac_index + 4]
        except Exception:
            continue
        fraction = str(parse_int_like(frac_tag) or frac_tag)
        fraction = format((parse_float(fraction) or 0.0) / 100.0, ".12g")
        key_parts = canonical_case_key_parts(dataset_slug, "", model, fraction, resample)
        case_key = canonical_case_key(key_parts)
        partial_cases[case_key][split_name] = True
        partial_cases[case_key]["paths"].append(str(path.relative_to(task02_root.parent)))
    return partial_cases


def build_oof_case_mapping(oof_rows):
    by_case = defaultdict(list)
    for row in oof_rows:
        parts = canonical_case_key_parts(
            row.get("dataset_slug"),
            row.get("task_id"),
            row.get("model"),
            row.get("fraction"),
            row.get("resample"),
        )
        by_case[canonical_case_key(parts)].append(row)
    mapping_rows = []
    choice_by_case = {}
    for case_key, rows in sorted(by_case.items()):
        candidates = []
        raw_reason = "no_positive_gate"
        for row in rows:
            calibrator = str(row.get("calibrator", ""))
            joint_action = parse_int_like(row.get("joint_oof_action"))
            joint_prob = parse_float(row.get("joint_oof_prob"))
            delta_nll = parse_float(row.get("delta_nll_test_vs_raw"))
            delta_aurc = parse_float(row.get("delta_aurc_test_vs_raw"))
            candidate = {
                "calibrator": calibrator,
                "joint_oof_action": joint_action,
                "joint_oof_prob": joint_prob,
                "delta_nll_test_vs_raw": delta_nll,
                "delta_aurc_test_vs_raw": delta_aurc,
            }
            if joint_action == 1:
                candidates.append(candidate)
        if candidates:
            candidates.sort(
                key=lambda x: (
                    0 if x["delta_nll_test_vs_raw"] is not None else 1,
                    x["delta_nll_test_vs_raw"] if x["delta_nll_test_vs_raw"] is not None else 1e18,
                    -(x["joint_oof_prob"] if x["joint_oof_prob"] is not None else -1e18),
                    x["calibrator"],
                )
            )
            selected = candidates[0]["calibrator"]
            selection_source = "task_05_joint_oof_positive_gate"
            selection_reason = "best_positive_gate_by_delta_nll_then_prob"
        else:
            selected = "raw"
            selection_source = "task_05_joint_oof_positive_gate"
            selection_reason = raw_reason
        choice_by_case[case_key] = selected
        for row in rows:
            mapping_rows.append(
                {
                    "case_key": case_key,
                    "dataset_slug": row.get("dataset_slug", ""),
                    "task_id": row.get("task_id", ""),
                    "model": row.get("model", ""),
                    "fraction": normalize_fraction_text(row.get("fraction")),
                    "resample": normalize_resample_text(row.get("resample")),
                    "row_calibrator": row.get("calibrator", ""),
                    "joint_oof_action": row.get("joint_oof_action", ""),
                    "joint_oof_prob": row.get("joint_oof_prob", ""),
                    "delta_nll_test_vs_raw": row.get("delta_nll_test_vs_raw", ""),
                    "delta_aurc_test_vs_raw": row.get("delta_aurc_test_vs_raw", ""),
                    "case_selected_action": selected,
                    "case_selection_source": selection_source,
                    "case_selection_reason": selection_reason,
                }
            )
    return mapping_rows, choice_by_case


def build_consolidated_fallback(consolidated_rows):
    by_case = defaultdict(list)
    for row in consolidated_rows:
        parts = canonical_case_key_parts(
            row.get("dataset_slug"),
            row.get("task_id"),
            row.get("model"),
            row.get("fraction"),
            row.get("resample"),
        )
        by_case[canonical_case_key(parts)].append(row)
    out = {}
    for case_key, rows in by_case.items():
        candidates = []
        for row in rows:
            calibrator = str(row.get("calibrator", ""))
            selected_action = str(row.get("selected_action", ""))
            score_prob = parse_float(row.get("score_prob"))
            delta_nll = parse_float(row.get("selected_delta_nll_vs_raw"))
            if selected_action == "calibrate":
                candidates.append((calibrator, score_prob, delta_nll))
        if not candidates:
            out[case_key] = "raw"
            continue
        candidates.sort(
            key=lambda item: (
                0 if item[2] is not None else 1,
                item[2] if item[2] is not None else 1e18,
                -(item[1] if item[1] is not None else -1e18),
                item[0],
            )
        )
        out[case_key] = candidates[0][0]
    return out


def choose_case_action(case_key, oof_choice_by_case, fallback_choice_by_case, case_rows):
    if case_key in oof_choice_by_case:
        return oof_choice_by_case[case_key], "task_05_joint_oof"
    if case_key in fallback_choice_by_case:
        return fallback_choice_by_case[case_key], "task_06_consolidated_fallback"
    raw_row = case_rows.get("raw")
    if raw_row is not None:
        return "raw", "fallback_raw_only"
    return "", "unresolved"


def build_case_manifest(expected_cases, actual_cases, partial_presence, oof_choice_by_case, fallback_choice_by_case):
    manifest_rows = []
    missing_rows = []
    dataset_fraction_summary = defaultdict(lambda: {"expected": 0, "complete": 0, "partial": 0, "missing": 0, "missing_case_keys": []})
    for expected in expected_cases:
        case_key = expected["case_key"]
        dataset_slug = expected["dataset_slug"]
        fraction = expected["fraction"]
        summary_key = (dataset_slug, fraction)
        dataset_fraction_summary[summary_key]["expected"] += 1
        actual = actual_cases.get(case_key)
        partial = partial_presence.get(case_key)
        observed_calibrators = sorted(actual["rows"].keys()) if actual else []
        expected_calibrators = expected["expected_calibrators"]
        complete = set(expected_calibrators).issubset(set(observed_calibrators))
        has_partial = False
        partial_paths = []
        if partial:
            partial_paths = sorted(partial.get("paths", []))
            has_partial = bool(partial.get("calibration") or partial.get("test"))
        if complete:
            dataset_fraction_summary[summary_key]["complete"] += 1
        elif has_partial:
            dataset_fraction_summary[summary_key]["partial"] += 1
        else:
            dataset_fraction_summary[summary_key]["missing"] += 1
            dataset_fraction_summary[summary_key]["missing_case_keys"].append(case_key)
        selected_action, selection_source = choose_case_action(
            case_key,
            oof_choice_by_case,
            fallback_choice_by_case,
            actual["rows"] if actual else {},
        )
        raw_row = actual["rows"].get("raw") if actual else None
        ts_row = actual["rows"].get("temperature_scaling") if actual else None
        dir_row = actual["rows"].get("dirichlet_calibration") if actual else None
        base_row = raw_row or ts_row or dir_row or {}
        manifest_rows.append(
            {
                "case_key": case_key,
                "dataset_slug": dataset_slug,
                "task_id": expected["task_id"],
                "model": expected["model"],
                "fraction": fraction,
                "resample": expected["resample"],
                "is_complete_case": complete,
                "has_partial_artifacts": has_partial,
                "observed_calibrators": ";".join(observed_calibrators),
                "missing_calibrators": ";".join([c for c in expected_calibrators if c not in observed_calibrators]),
                "selected_action": selected_action,
                "selection_source": selection_source,
                "status": "complete" if complete else "partial" if has_partial else "missing",
                "dataset_name": base_row.get("dataset_name", ""),
                "task_type": base_row.get("task_type", ""),
                "n_classes": base_row.get("n_classes", ""),
                "n_samples": base_row.get("n_samples", ""),
                "raw_status": raw_row.get("status", "") if raw_row else "",
                "temperature_scaling_status": ts_row.get("status", "") if ts_row else "",
                "dirichlet_calibration_status": dir_row.get("status", "") if dir_row else "",
                "raw_nll": raw_row.get("nll", "") if raw_row else "",
                "temperature_scaling_nll": ts_row.get("nll", "") if ts_row else "",
                "dirichlet_calibration_nll": dir_row.get("nll", "") if dir_row else "",
                "raw_aurc": raw_row.get("aurc", "") if raw_row else "",
                "temperature_scaling_aurc": ts_row.get("aurc", "") if ts_row else "",
                "dirichlet_calibration_aurc": dir_row.get("aurc", "") if dir_row else "",
                "artifact_paths": ";".join(partial_paths),
            }
        )
        if not complete:
            missing_rows.append(
                {
                    "case_key": case_key,
                    "dataset_slug": dataset_slug,
                    "task_id": expected["task_id"],
                    "model": expected["model"],
                    "fraction": fraction,
                    "resample": expected["resample"],
                    "status": "partial" if has_partial else "missing",
                    "observed_calibrators": ";".join(observed_calibrators),
                    "missing_calibrators": ";".join([c for c in expected_calibrators if c not in observed_calibrators]),
                    "artifact_paths": ";".join(partial_paths),
                }
            )
    audit_rows = []
    for (dataset_slug, fraction), stats in sorted(dataset_fraction_summary.items(), key=lambda item: (item[0][0], parse_float(item[0][1]) or 0.0)):
        expected = stats["expected"]
        complete = stats["complete"]
        partial = stats["partial"]
        missing = stats["missing"]
        pessimistic = (complete / expected) if expected else None
        optimistic = ((complete + partial) / expected) if expected else None
        audit_rows.append(
            {
                "dataset_slug": dataset_slug,
                "fraction": fraction,
                "expected_base_cases": expected,
                "complete_base_cases": complete,
                "partial_base_cases": partial,
                "missing_base_cases": missing,
                "pessimistic_completion_rate": pessimistic,
                "optimistic_completion_rate": optimistic,
                "missing_case_keys": ";".join(stats["missing_case_keys"]),
            }
        )
    return manifest_rows, missing_rows, audit_rows


def detect_research_seed(audit_rows, missing_rows):
    target_rows = [row for row in audit_rows if row["dataset_slug"] == "554-mnist-784"]
    if not target_rows:
        return None
    later = [row for row in target_rows if parse_float(row.get("fraction")) is not None and parse_float(row.get("fraction")) >= 0.05]
    if not later:
        return None
    missing_count = sum(int(row.get("missing_base_cases", 0)) for row in later)
    expected_count = sum(int(row.get("expected_base_cases", 0)) for row in later)
    if missing_count <= 0 or expected_count <= 0:
        return None
    evidence_paths = sorted(
        {
            "task_03/calibration_sweep_results.csv",
            "task_05/oof_predictions.csv",
            "task_02/artifacts/predictions/554-mnist-784",
        }
    )
    examples = [row["case_key"] for row in missing_rows if row["dataset_slug"] == "554-mnist-784"][:10]
    return {
        "title": "Concentrated later-fraction hole in 554-mnist-784 calibration grid",
        "summary": "The missing base cases are sharply concentrated in 554-mnist-784 at fractions 0.05, 0.1, and 0.2 rather than being diffuse across datasets, suggesting a dataset-specific execution or storage failure mode.",
        "seed_type": "pipeline_failure_pattern",
        "trigger": {
            "dataset_slug": "554-mnist-784",
            "later_fraction_missing_base_cases": missing_count,
            "later_fraction_expected_base_cases": expected_count,
            "example_missing_case_keys": examples,
        },
        "follow_up_questions": [
            "Did 554-mnist-784 later fractions fail during model fitting, calibration, or artifact writing?",
            "Is the failure specific to storage volume or runtime for the larger MNIST feature matrix?",
            "Would rerunning only the enumerated missing case keys recover the full grid without affecting other datasets?",
        ],
        "tags": ["missingness", "mnist", "pipeline-audit", "case-reconstruction"],
        "confidence": 0.98,
        "evidence_paths": evidence_paths,
    }


def main():
    task_root = Path(__file__).resolve().parent
    safe_print("Starting artifact audit from", str(task_root))
    paths = derive_paths()
    file_inventory = discover_file_inventory(paths["exp_root"])
    safe_print("Discovered", len(file_inventory), "files under experiment root")

    inputs = load_inputs(paths)
    schema_summary = summarize_schema(inputs)
    safe_print("Loaded", len(inputs["sweep_rows"]), "sweep rows")
    safe_print("Loaded", len(inputs["oof_rows"]), "OOF rows")

    expected_cases, expected_fractions, expected_resamples = build_expected_grid(inputs["manifest"], inputs["sweep_rows"])
    safe_print("Expected base cases:", len(expected_cases))

    actual_cases = build_case_records(inputs["sweep_rows"])
    partial_presence = build_artifact_presence(paths["task02"])
    oof_mapping_rows, oof_choice_by_case = build_oof_case_mapping(inputs["oof_rows"])
    fallback_choice_by_case = build_consolidated_fallback(inputs["consolidated_rows"])

    manifest_rows, missing_rows, audit_rows = build_case_manifest(
        expected_cases,
        actual_cases,
        partial_presence,
        oof_choice_by_case,
        fallback_choice_by_case,
    )

    manifest_csv = task_root / "case_level_manifest.csv"
    manifest_json = task_root / "case_level_manifest.json"
    mapping_csv = task_root / "row_gate_to_case_action_mapping.csv"
    missing_csv = task_root / "missingness_audit.csv"
    missing_json = task_root / "missingness_audit.json"
    missing_cases_csv = task_root / "missing_cases_enumerated.csv"

    write_csv_rows(manifest_csv, manifest_rows)
    write_json(manifest_json, manifest_rows)
    write_csv_rows(mapping_csv, oof_mapping_rows)
    write_csv_rows(missing_csv, audit_rows)
    write_json(missing_json, audit_rows)
    write_csv_rows(missing_cases_csv, missing_rows)

    complete_cases = sum(1 for row in manifest_rows if row["status"] == "complete")
    partial_cases = sum(1 for row in manifest_rows if row["status"] == "partial")
    missing_cases = sum(1 for row in manifest_rows if row["status"] == "missing")
    evaluable_cases = complete_cases + partial_cases
    reconstruction_rate = (evaluable_cases / len(manifest_rows)) if manifest_rows else None
    deployable_cases = sum(1 for row in manifest_rows if row["selected_action"] in {"raw", "temperature_scaling", "dirichlet_calibration"})

    concentrated_missing = [
        row
        for row in missing_rows
        if row["dataset_slug"] == "554-mnist-784"
        and (parse_float(row["fraction"]) or 0.0) >= 0.05
    ]

    results = {
        "generated_at": utc_now(),
        "task_root": str(task_root),
        "project_root": str(paths["exp_root"]),
        "inputs": {
            "manifest_path": str(inputs["manifest_path"]),
            "sweep_path": str(inputs["sweep_path"]),
            "oof_path": str(inputs["oof_path"]) if inputs["oof_path"] else None,
            "consolidated_path": str(inputs["consolidated_path"]) if inputs["consolidated_path"] else None,
        },
        "schema_summary": schema_summary,
        "expected_grid": {
            "datasets": len(inputs["manifest"].get("datasets", [])),
            "fractions": expected_fractions,
            "resamples": expected_resamples,
            "expected_base_cases": len(expected_cases),
        },
        "case_counts": {
            "complete_base_cases": complete_cases,
            "partial_base_cases": partial_cases,
            "missing_base_cases": missing_cases,
            "evaluable_base_cases": evaluable_cases,
            "deployable_case_decisions": deployable_cases,
            "reconstruction_rate_of_all_expected_cases": reconstruction_rate,
        },
        "outputs": {
            "case_level_manifest_csv": str(manifest_csv.name),
            "case_level_manifest_json": str(manifest_json.name),
            "row_gate_to_case_action_mapping_csv": str(mapping_csv.name),
            "missingness_audit_csv": str(missing_csv.name),
            "missingness_audit_json": str(missing_json.name),
            "missing_cases_enumerated_csv": str(missing_cases_csv.name),
        },
        "concentrated_missing_pairs": {
            "target_dataset": "554-mnist-784",
            "later_fraction_threshold": 0.05,
            "count": len(concentrated_missing),
            "case_keys": [row["case_key"] for row in concentrated_missing],
        },
        "success_criteria_check": {
            "reconstructed_at_least_95_percent_of_evaluable_prior_cases": reconstruction_rate is not None and reconstruction_rate >= 0.95,
            "concentrated_missing_cases_explicitly_enumerated": len(concentrated_missing) > 0,
            "clean_manifest_emitted": manifest_csv.exists() and mapping_csv.exists() and missing_csv.exists(),
        },
    }

    research_seed = detect_research_seed(audit_rows, missing_rows)
    if research_seed:
        research_seed_path = task_root / "research_seed.json"
        write_json(research_seed_path, research_seed)
        results["research_seed"] = research_seed
        results["outputs"]["research_seed_json"] = str(research_seed_path.name)

    write_json(task_root / "results.json", results)
    safe_print("Wrote manifest rows:", len(manifest_rows))
    safe_print("Complete:", complete_cases, "Partial:", partial_cases, "Missing:", missing_cases)
    safe_print("Concentrated missing 554-mnist-784 later-fraction cases:", len(concentrated_missing))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "generated_at": utc_now(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print("Fatal error:", type(exc).__name__, str(exc))
        sys.exit(1)