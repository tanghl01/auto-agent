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
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_PRINT_ENABLED = True
_ORIG_PRINT = print


def print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(clean_text(item) for item in value if clean_text(item))
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True)
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_token(value: Any, missing: str = "__missing__") -> str:
    text = clean_text(value)
    return text if text else missing


def slugify(value: Any, missing: str = "__missing__") -> str:
    text = clean_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text if text else missing


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for candidate in [resolved.parent] + list(resolved.parents):
        if (candidate / "exp").exists():
            return candidate
    raise RuntimeError("Could not derive project root from Path(__file__).resolve()")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} of {path}: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected object on line {line_number} of {path}")
            rows.append(parsed)
    return rows


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{clean_text(k): clean_text(v) for k, v in row.items()} for row in reader]


def choose_first_present(row: dict[str, Any], keys: list[str]) -> str:
    for key in keys:
        if key in row:
            value = clean_text(row.get(key))
            if value:
                return value
    return ""


def basename_or_value(path_like: str) -> str:
    value = clean_text(path_like)
    if not value:
        return ""
    if value == "Multiple":
        return value
    return Path(value).name if any(sep in value for sep in ("/", "\\")) else value


def extract_function_name(row: dict[str, Any]) -> str:
    direct = choose_first_present(
        row,
        [
            "function_name",
            "inferred_function",
            "function",
            "method",
            "symbol",
        ],
    )
    if direct:
        return direct
    if "inferred_function" in row or "file_function_cluster_id" in row:
        return ""
    text = " ".join(
        clean_text(row.get(key))
        for key in (
            "title",
            "description",
            "code_snippet",
            "raw_location",
        )
        if clean_text(row.get(key))
    )
    patterns = [
        r"`([A-Za-z_][A-Za-z0-9_]*)`",
        r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(",
        r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return clean_text(match.group(1))
    return ""


def extract_protocol(row: dict[str, Any]) -> str:
    return choose_first_present(row, ["protocol", "protocol_family", "protocol_slug", "chain"])


def extract_line_token(row: dict[str, Any]) -> str:
    for key in ("location_span", "line", "location_line", "raw_location"):
        value = clean_text(row.get(key))
        if value:
            return value
    start = clean_text(row.get("location_line"))
    end = clean_text(row.get("location_end_line"))
    if start and end and start != end:
        return f"{start}-{end}"
    if start:
        return start
    return ""


def extract_file_token(row: dict[str, Any]) -> str:
    for key in ("file", "location_file"):
        value = basename_or_value(clean_text(row.get(key)))
        if value:
            return value
    raw_location = clean_text(row.get("raw_location"))
    if raw_location:
        prefix = raw_location.split(":", 1)[0].strip()
        if prefix:
            return basename_or_value(prefix)
    return ""


def extract_detector_label(row: dict[str, Any]) -> str:
    return choose_first_present(
        row,
        [
            "normalized_issue_family",
            "analyzer",
            "category",
            "analyzer_category",
            "manual_validation_label",
            "title",
        ],
    )


def extract_scanner_native_label(row: dict[str, Any]) -> str:
    evidence_label = choose_first_present(row, ["evidence_label", "source_label"])
    source_type = choose_first_present(row, ["source_type", "source_provenance"])
    file_token = extract_file_token(row)
    line_token = extract_line_token(row)
    title = clean_text(row.get("title"))
    parts = [
        extract_protocol(row),
        evidence_label,
        source_type,
        file_token,
        line_token,
        title,
    ]
    if any(clean_text(part) for part in parts[1:]):
        return "|".join(normalize_token(part) for part in parts)
    fallback = choose_first_present(row, ["artifact_id", "record_id", "source_id"])
    return "|".join(normalize_token(part) for part in [extract_protocol(row), fallback])


def compute_group_key(row: dict[str, Any], mode: str) -> str:
    protocol = extract_protocol(row)
    file_token = extract_file_token(row)
    line_token = extract_line_token(row)
    function_token = extract_function_name(row)
    detector_label = extract_detector_label(row)
    if mode == "file_line":
        return "|".join(normalize_token(part) for part in [protocol, file_token, line_token])
    if mode == "file_function":
        return "|".join(normalize_token(part) for part in [protocol, file_token, function_token or "__unknown_function__"])
    if mode == "detector_label":
        return "|".join(normalize_token(part) for part in [protocol, detector_label])
    if mode == "scanner_native":
        return extract_scanner_native_label(row)
    raise ValueError(f"Unsupported grouping mode: {mode}")


def identify_row(row: dict[str, Any], fallback_index: int) -> str:
    return choose_first_present(
        row,
        [
            "artifact_id",
            "record_id",
            "finding_id",
            "row_id",
            "source_id",
            "anchor_id",
        ],
    ) or f"row_{fallback_index:06d}"


def build_group_payload(rows: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, row in enumerate(rows):
        group_id = compute_group_key(row, mode)
        groups[group_id].append(
            {
                "artifact_id": identify_row(row, index),
                "incident_id": clean_text(row.get("incident_id")),
                "protocol": extract_protocol(row),
                "file": extract_file_token(row),
                "line": extract_line_token(row),
                "function_name": extract_function_name(row),
                "detector_label": extract_detector_label(row),
                "title": clean_text(row.get("title")),
            }
        )
    output_groups: list[dict[str, Any]] = []
    for group_id in sorted(groups):
        members = sorted(groups[group_id], key=lambda item: item["artifact_id"])
        output_groups.append(
            {
                "group_id": group_id,
                "mode": mode,
                "size": len(members),
                "members": members,
            }
        )
    return {
        "mode": mode,
        "group_count": len(output_groups),
        "record_count": len(rows),
        "groups": output_groups,
    }


def pair_confusion(reference_labels: list[str], predicted_labels: list[str]) -> dict[str, int]:
    ref_counts = Counter(reference_labels)
    pred_counts = Counter(predicted_labels)
    contingency = Counter(zip(reference_labels, predicted_labels))
    tp = sum(count * (count - 1) // 2 for count in contingency.values())
    ref_pairs = sum(count * (count - 1) // 2 for count in ref_counts.values())
    pred_pairs = sum(count * (count - 1) // 2 for count in pred_counts.values())
    fp = pred_pairs - tp
    fn = ref_pairs - tp
    total_pairs = len(reference_labels) * (len(reference_labels) - 1) // 2
    tn = total_pairs - tp - fp - fn
    return {
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }


def adjusted_rand_index(reference_labels: list[str], predicted_labels: list[str]) -> float:
    n = len(reference_labels)
    if n <= 1:
        return 1.0
    ref_counts = Counter(reference_labels)
    pred_counts = Counter(predicted_labels)
    contingency = Counter(zip(reference_labels, predicted_labels))
    comb = lambda x: x * (x - 1) / 2.0
    sum_ij = sum(comb(count) for count in contingency.values())
    sum_a = sum(comb(count) for count in ref_counts.values())
    sum_b = sum(comb(count) for count in pred_counts.values())
    total = comb(n)
    if total == 0.0:
        return 1.0
    expected = (sum_a * sum_b) / total
    max_index = 0.5 * (sum_a + sum_b)
    denominator = max_index - expected
    if abs(denominator) < 1e-12:
        return 1.0 if abs(sum_ij - expected) < 1e-12 else 0.0
    return float((sum_ij - expected) / denominator)


def cluster_index(labels: list[str]) -> dict[str, list[int]]:
    result: dict[str, list[int]] = defaultdict(list)
    for idx, label in enumerate(labels):
        result[label].append(idx)
    return dict(result)


def compute_metrics(reference_labels: list[str], predicted_labels: list[str], heuristic: str) -> dict[str, Any]:
    confusion = pair_confusion(reference_labels, predicted_labels)
    tp = confusion["tp"]
    fp = confusion["fp"]
    fn = confusion["fn"]
    tn = confusion["tn"]
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    ref_clusters = cluster_index(reference_labels)
    pred_clusters = cluster_index(predicted_labels)
    exact_group_recovery_count = 0
    split_reference_group_count = 0
    for ref_label, ref_members in ref_clusters.items():
        predicted_for_ref = {predicted_labels[idx] for idx in ref_members}
        if len(predicted_for_ref) > 1:
            split_reference_group_count += 1
        if len(predicted_for_ref) == 1:
            pred_label = next(iter(predicted_for_ref))
            if set(pred_clusters[pred_label]) == set(ref_members):
                exact_group_recovery_count += 1
    overmerged_predicted_group_count = 0
    for pred_members in pred_clusters.values():
        if len({reference_labels[idx] for idx in pred_members}) > 1:
            overmerged_predicted_group_count += 1
    return {
        "heuristic": heuristic,
        "n_rows": len(reference_labels),
        "reference_group_count": len(ref_clusters),
        "predicted_group_count": len(pred_clusters),
        "exact_group_recovery_count": exact_group_recovery_count,
        "exact_group_recovery_rate": exact_group_recovery_count / len(ref_clusters) if ref_clusters else 0.0,
        "split_reference_group_count": split_reference_group_count,
        "split_reference_group_rate": split_reference_group_count / len(ref_clusters) if ref_clusters else 0.0,
        "overmerged_predicted_group_count": overmerged_predicted_group_count,
        "overmerged_predicted_group_rate": overmerged_predicted_group_count / len(pred_clusters) if pred_clusters else 0.0,
        "pair_true_positive": tp,
        "pair_false_positive": fp,
        "pair_false_negative": fn,
        "pair_true_negative": tn,
        "pair_precision": precision,
        "pair_recall": recall,
        "pair_f1": f1,
        "adjusted_rand_index": adjusted_rand_index(reference_labels, predicted_labels),
    }


def infer_reference_column(rows: list[dict[str, str]]) -> str:
    candidate_columns = [
        "reference_cluster_id",
        "canonical_finding_id",
        "validated_alert_id",
        "evidence_aware_cluster_id",
    ]
    available = [name for name in candidate_columns if rows and name in rows[0]]
    for column in available:
        if any(clean_text(row.get(column)) for row in rows):
            return column
    raise ValueError("Could not infer reference cluster column from pilot benchmark rows")


def compare_metrics(
    produced: list[dict[str, Any]],
    reference_rows: list[dict[str, str]],
) -> dict[str, Any]:
    reference_index = {clean_text(row.get("heuristic")): row for row in reference_rows}
    produced_index = {clean_text(row.get("heuristic")): row for row in produced}
    common_heuristics = sorted(set(reference_index) & set(produced_index))
    all_columns = sorted(
        {
            key
            for row in reference_rows
            for key in row.keys()
            if key not in {"heuristic"}
        }
    )
    numeric_columns: list[str] = []
    for column in all_columns:
        numeric_seen = False
        valid = True
        for heuristic in common_heuristics:
            value = clean_text(reference_index[heuristic].get(column))
            if not value:
                continue
            try:
                float(value)
                numeric_seen = True
            except ValueError:
                valid = False
                break
        if numeric_seen and valid:
            numeric_columns.append(column)
    per_heuristic: list[dict[str, Any]] = []
    max_abs_delta = 0.0
    mean_abs_delta_values: list[float] = []
    mismatched_columns: list[dict[str, Any]] = []
    for heuristic in common_heuristics:
        produced_row = produced_index[heuristic]
        reference_row = reference_index[heuristic]
        column_deltas: dict[str, float] = {}
        for column in numeric_columns:
            produced_value = produced_row.get(column)
            reference_value = reference_row.get(column)
            if produced_value is None or clean_text(reference_value) == "":
                continue
            try:
                produced_float = float(produced_value)
                reference_float = float(reference_value)
            except (TypeError, ValueError):
                continue
            delta = produced_float - reference_float
            column_deltas[column] = delta
            abs_delta = abs(delta)
            max_abs_delta = max(max_abs_delta, abs_delta)
            mean_abs_delta_values.append(abs_delta)
            if abs_delta > 1e-9:
                mismatched_columns.append(
                    {
                        "heuristic": heuristic,
                        "metric": column,
                        "produced": produced_float,
                        "reference": reference_float,
                        "delta": delta,
                    }
                )
        per_heuristic.append(
            {
                "heuristic": heuristic,
                "metric_deltas": column_deltas,
            }
        )
    mean_abs_delta = sum(mean_abs_delta_values) / len(mean_abs_delta_values) if mean_abs_delta_values else 0.0
    return {
        "matched_heuristics": common_heuristics,
        "numeric_columns_compared": numeric_columns,
        "max_abs_delta": max_abs_delta,
        "mean_abs_delta": mean_abs_delta,
        "exact_match": max_abs_delta <= 1e-9,
        "per_heuristic": per_heuristic,
        "mismatches": mismatched_columns,
    }


def collect_schema_summary(rows: list[dict[str, Any]], sample_size: int = 5) -> dict[str, Any]:
    keys = sorted({key for row in rows for key in row.keys()})
    return {
        "row_count": len(rows),
        "columns": keys,
        "sample_rows": rows[:sample_size],
    }


def maybe_extract_research_seed(
    local_group_payloads: dict[str, dict[str, Any]],
    reproduction_report: dict[str, Any],
    output_dir: Path,
) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    largest_local_group = 0
    largest_mode = ""
    for mode, payload in local_group_payloads.items():
        mode_max = max((group["size"] for group in payload["groups"]), default=0)
        if mode_max > largest_local_group:
            largest_local_group = mode_max
            largest_mode = mode
    if largest_local_group >= 20 and largest_mode == "detector_label":
        seeds.append(
            {
                "title": "Detector-label baseline collapses large cross-artifact alert sets",
                "summary": "The local detector-label heuristic forms at least one very large cluster, suggesting that semantic label-only grouping may overmerge unrelated findings in broad protocol/analyzer buckets.",
                "seed_type": "negative_result",
                "trigger": {
                    "mode": largest_mode,
                    "largest_group_size": largest_local_group,
                },
                "follow_up_questions": [
                    "How much of the large detector-label cluster can be recovered by adding file or function anchors?",
                    "Are certain analyzers disproportionately responsible for label-only overmerge behavior?",
                ],
                "tags": ["grouping", "overmerge", "baseline", "static-analysis"],
                "confidence": 0.73,
                "evidence_paths": [
                    str(output_dir / "baseline_groups_detector_label.json"),
                    str(output_dir / "baseline_metrics.json"),
                ],
            }
        )
    if not reproduction_report.get("comparison", {}).get("exact_match", False):
        max_delta = reproduction_report.get("comparison", {}).get("max_abs_delta", 0.0)
        if max_delta > 0.05:
            seeds.append(
                {
                    "title": "Benchmark baseline formula mismatch exceeds tolerance",
                    "summary": "At least one reproduced pilot baseline metric differs materially from the stored reference, indicating either a field-mapping mismatch or a hidden preprocessing step in the original benchmark pipeline.",
                    "seed_type": "broken_assumption",
                    "trigger": {
                        "max_abs_delta": max_delta,
                        "matched_heuristics": reproduction_report.get("comparison", {}).get("matched_heuristics", []),
                    },
                    "follow_up_questions": [
                        "Did the pilot benchmark normalize file, line, or function fields differently before grouping?",
                        "Was any subset filtering applied before pairwise metrics were computed in the pilot run?",
                    ],
                    "tags": ["reproduction", "benchmark", "pipeline-assumption", "grouping"],
                    "confidence": 0.68,
                    "evidence_paths": [
                        str(output_dir / "baseline_reproduction_report.json"),
                        reproduction_report.get("pilot_grouping_baselines_path", ""),
                        reproduction_report.get("pilot_pair_metrics_path", ""),
                    ],
                }
            )
    return seeds


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    task01_dir = task_dir.parent / "task_01"
    normalized_path = task01_dir / "normalized_findings.jsonl"
    anchor_candidates_path = task01_dir / "anchor_candidates.jsonl"
    pilot_dir = project_root.parent / "blockchain-security-pilot" / "exp" / "revrun_20260513_115409_r03_task_02"
    pilot_grouping_path = pilot_dir / "artifact_level_grouping_baselines.csv"
    pilot_pair_metrics_path = pilot_dir / "artifact_level_pair_metrics.csv"
    results_path = task_dir / "results.json"
    baseline_metrics_path = task_dir / "baseline_metrics.json"
    reproduction_report_path = task_dir / "baseline_reproduction_report.json"

    safe_print("Loading local normalized findings...")
    if not normalized_path.exists():
        raise FileNotFoundError(f"Missing required input: {normalized_path}")
    if not anchor_candidates_path.exists():
        raise FileNotFoundError(f"Missing required input: {anchor_candidates_path}")
    normalized_rows = load_jsonl(normalized_path)
    anchor_rows = load_jsonl(anchor_candidates_path)
    if not normalized_rows:
        raise ValueError("normalized_findings.jsonl is empty")

    grouping_modes = ["file_line", "file_function", "detector_label", "scanner_native"]
    local_group_payloads: dict[str, dict[str, Any]] = {}
    for mode in grouping_modes:
        safe_print(f"Building local baseline groups: {mode}")
        payload = build_group_payload(normalized_rows, mode)
        local_group_payloads[mode] = payload
        write_json(task_dir / f"baseline_groups_{mode}.json", payload)

    safe_print("Loading pilot benchmark reference tables...")
    benchmark_available = pilot_grouping_path.exists() and pilot_pair_metrics_path.exists()
    produced_metrics: list[dict[str, Any]] = []
    reproduction_report: dict[str, Any] = {
        "benchmark_available": benchmark_available,
        "pilot_grouping_baselines_path": str(pilot_grouping_path),
        "pilot_pair_metrics_path": str(pilot_pair_metrics_path),
        "status": "skipped" if not benchmark_available else "ok",
        "notes": [],
    }

    if benchmark_available:
        pilot_rows = load_csv_rows(pilot_grouping_path)
        pair_metric_rows = load_csv_rows(pilot_pair_metrics_path)
        if not pilot_rows:
            raise ValueError("Pilot grouping baseline CSV is empty")
        reference_column = infer_reference_column(pilot_rows)
        reproduction_report["reference_column"] = reference_column
        reproduction_report["pilot_schema"] = collect_schema_summary(pilot_rows)
        for mode in grouping_modes:
            safe_print(f"Reproducing pilot metrics: {mode}")
            reference_labels = [clean_text(row.get(reference_column)) for row in pilot_rows]
            predicted_labels = [compute_group_key(row, mode) for row in pilot_rows]
            produced_metrics.append(compute_metrics(reference_labels, predicted_labels, mode))
        comparison = compare_metrics(produced_metrics, pair_metric_rows)
        reproduction_report["comparison"] = comparison
        if comparison["exact_match"]:
            reproduction_report["notes"].append("Produced metrics exactly match the stored pilot pair metrics within floating-point tolerance.")
        else:
            reproduction_report["notes"].append("Produced metrics differ from the stored pilot pair metrics; see mismatches for details.")
    else:
        reproduction_report["notes"].append("Pilot benchmark CSVs were not found; local grouping outputs were still produced.")

    write_json(baseline_metrics_path, {"metrics": produced_metrics})
    write_json(reproduction_report_path, reproduction_report)

    local_summary: dict[str, Any] = {}
    for mode, payload in local_group_payloads.items():
        group_sizes = [group["size"] for group in payload["groups"]]
        local_summary[mode] = {
            "group_count": payload["group_count"],
            "record_count": payload["record_count"],
            "singleton_group_count": sum(1 for size in group_sizes if size == 1),
            "max_group_size": max(group_sizes) if group_sizes else 0,
            "mean_group_size": (sum(group_sizes) / len(group_sizes)) if group_sizes else 0.0,
        }

    results: dict[str, Any] = {
        "status": "success",
        "generated_at": utc_now(),
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "inputs": {
            "normalized_findings": str(normalized_path),
            "anchor_candidates": str(anchor_candidates_path),
            "pilot_grouping_baselines": str(pilot_grouping_path),
            "pilot_pair_metrics": str(pilot_pair_metrics_path),
        },
        "schemas": {
            "normalized_findings": collect_schema_summary(normalized_rows),
            "anchor_candidates": collect_schema_summary(anchor_rows),
        },
        "local_grouping_summary": local_summary,
        "benchmark_reproduction": reproduction_report,
        "baseline_metrics": produced_metrics,
        "outputs": {
            "baseline_groups_file_line": str(task_dir / "baseline_groups_file_line.json"),
            "baseline_groups_file_function": str(task_dir / "baseline_groups_file_function.json"),
            "baseline_groups_detector_label": str(task_dir / "baseline_groups_detector_label.json"),
            "baseline_groups_scanner_native": str(task_dir / "baseline_groups_scanner_native.json"),
            "baseline_metrics": str(baseline_metrics_path),
            "baseline_reproduction_report": str(reproduction_report_path),
        },
    }

    research_seeds = maybe_extract_research_seed(local_group_payloads, reproduction_report, task_dir)
    if research_seeds:
        seed_path = task_dir / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
        if len(research_seeds) == 1:
            write_json(seed_path, research_seeds[0])
            results["research_seed"] = research_seeds[0]
        else:
            write_json(seed_path, research_seeds)
            results["research_seeds"] = research_seeds
        results["outputs"][seed_path.stem] = str(seed_path)

    write_json(results_path, results)
    safe_print("Completed structural grouping baselines and benchmark reproduction.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        raise SystemExit(1)