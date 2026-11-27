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
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return text


def normalize_casefold(value: Any, default: str = "__unknown__") -> str:
    text = normalize_text(value)
    return text.casefold() if text else default


def normalize_pathish(value: Any, default: str = "__unknown_file__") -> str:
    text = normalize_text(value)
    if not text:
        return default
    return Path(text).name or default


def normalize_line(value: Any, default: str = "__unknown_line__") -> str:
    if value is None or value == "":
        return default
    try:
        if isinstance(value, float) and math.isnan(value):
            return default
    except Exception:
        pass
    text = normalize_text(value)
    return text or default


def find_existing_path(candidates: Iterable[Path]) -> Optional[Path]:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def locate_inputs(script_path: Path) -> Dict[str, Optional[Path]]:
    task_dir = script_path.parent
    experiment_root = task_dir.parents[1]
    workspace_projects_root = task_dir.parents[2]
    workspace_root = task_dir.parents[3]

    locations: Dict[str, List[Path]] = {
        "normalized_findings": [
            task_dir / "../task_01/normalized_findings.json",
            experiment_root / "task_01/normalized_findings.json",
        ],
        "summary_md": [
            task_dir / "../blockchain-security/findings/summary.md",
            workspace_projects_root / "blockchain-security/findings/summary.md",
            workspace_root / "projects/blockchain-security/findings/summary.md",
        ],
        "grouping_baselines_csv": [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_grouping_baselines.csv",
            workspace_projects_root / "blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_grouping_baselines.csv",
            workspace_root / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_grouping_baselines.csv",
        ],
        "pair_metrics_csv": [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_pair_metrics.csv",
            workspace_projects_root / "blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_pair_metrics.csv",
            workspace_root / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_02/artifact_level_pair_metrics.csv",
        ],
    }
    return {name: find_existing_path(paths) for name, paths in locations.items()}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def infer_key_columns(rows: List[Dict[str, Any]]) -> Dict[str, Optional[str]]:
    if not rows:
        return {
            "protocol": None,
            "analyzer": None,
            "category": None,
            "severity": None,
            "file": None,
            "function": None,
            "line_start": None,
            "title": None,
        }
    keys = set(rows[0].keys())
    options = {
        "protocol": ["protocol"],
        "analyzer": ["analyzer"],
        "category": ["category"],
        "severity": ["severity"],
        "file": ["file", "filepath", "source_file"],
        "function": ["function", "function_name", "inferred_function"],
        "line_start": ["line_start", "line", "line_number"],
        "title": ["title", "message", "description"],
    }
    inferred = {}
    for logical_name, candidates in options.items():
        inferred[logical_name] = next((name for name in candidates if name in keys), None)
    return inferred


def get_value(row: Dict[str, Any], key: Optional[str]) -> Any:
    if key is None:
        return None
    return row.get(key)


def build_group_key(row: Dict[str, Any], schema: Dict[str, Optional[str]], strategy: str) -> str:
    protocol = normalize_casefold(get_value(row, schema["protocol"]), "__unknown_protocol__")
    analyzer = normalize_casefold(get_value(row, schema["analyzer"]), "__unknown_analyzer__")
    category = normalize_casefold(get_value(row, schema["category"]), "__unknown_category__")
    file_name = normalize_pathish(get_value(row, schema["file"]))
    function_name = normalize_casefold(get_value(row, schema["function"]), "__unknown_function__")
    line_start = normalize_line(get_value(row, schema["line_start"]))
    title = normalize_casefold(get_value(row, schema["title"]), "__unknown_title__")
    if strategy == "category_only":
        return "|".join([protocol, analyzer, category])
    if strategy == "file_line":
        return "|".join([protocol, analyzer, file_name, line_start])
    if strategy == "file_function":
        return "|".join([protocol, analyzer, file_name, function_name])
    if strategy == "detector_label":
        return "|".join([protocol, analyzer, category])
    if strategy == "scanner_native":
        return "|".join([protocol, analyzer, title, file_name, line_start])
    raise ValueError(f"Unsupported strategy: {strategy}")


def aggregate_counts(rows: List[Dict[str, Any]], schema: Dict[str, Optional[str]]) -> Dict[str, Any]:
    total_alerts = len(rows)
    protocol_counts = Counter()
    analyzer_counts = Counter()
    category_counts = Counter()
    severity_counts = Counter()
    protocol_analyzer_counts = Counter()
    protocol_category_counts = Counter()
    analyzer_category_counts = Counter()
    analyzer_severity_counts = Counter()
    protocol_analyzer_category_counts = Counter()
    protocol_analyzer_severity_counts = Counter()

    for row in rows:
        protocol = normalize_casefold(get_value(row, schema["protocol"]), "__unknown_protocol__")
        analyzer = normalize_casefold(get_value(row, schema["analyzer"]), "__unknown_analyzer__")
        category = normalize_casefold(get_value(row, schema["category"]), "__unknown_category__")
        severity = normalize_casefold(get_value(row, schema["severity"]), "__unknown_severity__")

        protocol_counts[protocol] += 1
        analyzer_counts[analyzer] += 1
        category_counts[category] += 1
        severity_counts[severity] += 1
        protocol_analyzer_counts[(protocol, analyzer)] += 1
        protocol_category_counts[(protocol, category)] += 1
        analyzer_category_counts[(analyzer, category)] += 1
        analyzer_severity_counts[(analyzer, severity)] += 1
        protocol_analyzer_category_counts[(protocol, analyzer, category)] += 1
        protocol_analyzer_severity_counts[(protocol, analyzer, severity)] += 1

    return {
        "total_alerts": total_alerts,
        "by_protocol": dict(sorted(protocol_counts.items())),
        "by_analyzer": dict(sorted(analyzer_counts.items())),
        "by_category": dict(sorted(category_counts.items())),
        "by_severity": dict(sorted(severity_counts.items())),
        "by_protocol_analyzer": [
            {"protocol": k[0], "analyzer": k[1], "count": v}
            for k, v in sorted(protocol_analyzer_counts.items())
        ],
        "by_protocol_category": [
            {"protocol": k[0], "category": k[1], "count": v}
            for k, v in sorted(protocol_category_counts.items())
        ],
        "by_analyzer_category": [
            {"analyzer": k[0], "category": k[1], "count": v}
            for k, v in sorted(analyzer_category_counts.items())
        ],
        "by_analyzer_severity": [
            {"analyzer": k[0], "severity": k[1], "count": v}
            for k, v in sorted(analyzer_severity_counts.items())
        ],
        "by_protocol_analyzer_category": [
            {"protocol": k[0], "analyzer": k[1], "category": k[2], "count": v}
            for k, v in sorted(protocol_analyzer_category_counts.items())
        ],
        "by_protocol_analyzer_severity": [
            {"protocol": k[0], "analyzer": k[1], "severity": k[2], "count": v}
            for k, v in sorted(protocol_analyzer_severity_counts.items())
        ],
    }


def compute_reductions(rows: List[Dict[str, Any]], schema: Dict[str, Optional[str]]) -> Dict[str, Any]:
    strategies = ["category_only", "file_line", "file_function", "detector_label", "scanner_native"]
    total = len(rows)
    overall: Dict[str, Dict[str, Any]] = {}
    per_protocol_analyzer: Dict[Tuple[str, str], Dict[str, Any]] = defaultdict(dict)
    unique_counts_by_strategy: Dict[str, Counter] = {}

    for strategy in strategies:
        overall_unique_keys = set()
        pair_unique_keys: Dict[Tuple[str, str], set] = defaultdict(set)
        for row in rows:
            protocol = normalize_casefold(get_value(row, schema["protocol"]), "__unknown_protocol__")
            analyzer = normalize_casefold(get_value(row, schema["analyzer"]), "__unknown_analyzer__")
            key = build_group_key(row, schema, strategy)
            overall_unique_keys.add(key)
            pair_unique_keys[(protocol, analyzer)].add(key)
        unique_count = len(overall_unique_keys)
        overall[strategy] = {
            "raw_alert_count": total,
            "grouped_alert_count": unique_count,
            "alerts_removed": total - unique_count,
            "reduction_rate": round((total - unique_count) / total, 6) if total else 0.0,
        }
        counter = Counter({pair: len(keys) for pair, keys in pair_unique_keys.items()})
        unique_counts_by_strategy[strategy] = counter

    raw_counts = Counter(
        (
            normalize_casefold(get_value(row, schema["protocol"]), "__unknown_protocol__"),
            normalize_casefold(get_value(row, schema["analyzer"]), "__unknown_analyzer__"),
        )
        for row in rows
    )
    for pair, raw_count in sorted(raw_counts.items()):
        protocol, analyzer = pair
        entry = {
            "protocol": protocol,
            "analyzer": analyzer,
            "raw_alert_count": raw_count,
        }
        for strategy in strategies:
            grouped_count = unique_counts_by_strategy[strategy].get(pair, raw_count)
            entry[f"{strategy}_grouped_count"] = grouped_count
            entry[f"{strategy}_alerts_removed"] = raw_count - grouped_count
            entry[f"{strategy}_reduction_rate"] = round((raw_count - grouped_count) / raw_count, 6) if raw_count else 0.0
        per_protocol_analyzer[pair] = entry

    return {
        "overall": overall,
        "per_protocol_analyzer": [per_protocol_analyzer[pair] for pair in sorted(per_protocol_analyzer)],
    }


def summarize_grouping_reference(
    grouping_rows: List[Dict[str, str]],
    grouping_columns: List[str],
    pair_rows: List[Dict[str, str]],
    pair_columns: List[str],
) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "grouping_baselines": {
            "row_count": len(grouping_rows),
            "columns": grouping_columns,
        },
        "pair_metrics": {
            "row_count": len(pair_rows),
            "columns": pair_columns,
        },
    }

    heuristic_column = "heuristic" if pair_rows and "heuristic" in pair_rows[0] else None
    if heuristic_column:
        per_heuristic: List[Dict[str, Any]] = []
        numeric_prefixes = ("pair_", "adjusted_", "exact_", "split_", "overmerged_", "reference_", "predicted_", "n_rows")
        for row in pair_rows:
            record: Dict[str, Any] = {"heuristic": row.get("heuristic", "")}
            for column, value in row.items():
                if column == heuristic_column:
                    continue
                if column.startswith(numeric_prefixes):
                    try:
                        numeric_value = float(value)
                        if numeric_value.is_integer():
                            record[column] = int(numeric_value)
                        else:
                            record[column] = numeric_value
                    except Exception:
                        record[column] = value
            per_heuristic.append(record)
        summary["pair_metrics"]["per_heuristic"] = per_heuristic

    grouping_strategy_map = {
        "evidence_aware_cluster_id": "evidence_aware",
        "file_line_cluster_id": "file_line",
        "file_function_cluster_id": "file_function",
        "detector_label_cluster_id": "detector_label",
        "scanner_native_cluster_id": "scanner_native",
        "reference_cluster_id": "reference",
    }
    available_grouping_columns = [col for col in grouping_strategy_map if col in grouping_columns]
    if grouping_rows and available_grouping_columns:
        by_protocol_strategy: List[Dict[str, Any]] = []
        protocol_to_rows: Dict[str, List[Dict[str, str]]] = defaultdict(list)
        for row in grouping_rows:
            protocol_to_rows[normalize_casefold(row.get("protocol"), "__unknown_protocol__")].append(row)
        for protocol, items in sorted(protocol_to_rows.items()):
            base_count = len(items)
            entry: Dict[str, Any] = {"protocol": protocol, "artifact_rows": base_count}
            for column in available_grouping_columns:
                grouped_count = len(
                    {
                        normalize_text(item.get(column)) or "__missing_cluster__"
                        for item in items
                    }
                )
                strategy_name = grouping_strategy_map[column]
                entry[f"{strategy_name}_grouped_count"] = grouped_count
                entry[f"{strategy_name}_reduction_rate"] = round((base_count - grouped_count) / base_count, 6) if base_count else 0.0
            by_protocol_strategy.append(entry)
        summary["grouping_baselines"]["per_protocol"] = by_protocol_strategy
    return summary


def load_summary_excerpt(path: Optional[Path], max_lines: int = 12) -> Dict[str, Any]:
    if path is None or not path.exists():
        return {"exists": False, "path": None, "excerpt": []}
    excerpt: List[str] = []
    with path.open("r", encoding="utf-8") as handle:
        for _, line in zip(range(max_lines), handle):
            excerpt.append(line.rstrip("\n"))
    return {"exists": True, "path": str(path), "excerpt": excerpt}


def build_baseline_table(
    rows: List[Dict[str, Any]],
    schema: Dict[str, Optional[str]],
    reductions: Dict[str, Any],
    pair_metric_reference: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    raw_counts = Counter()
    severity_counts = defaultdict(Counter)
    category_counts = defaultdict(Counter)

    for row in rows:
        pair = (
            normalize_casefold(get_value(row, schema["protocol"]), "__unknown_protocol__"),
            normalize_casefold(get_value(row, schema["analyzer"]), "__unknown_analyzer__"),
        )
        raw_counts[pair] += 1
        severity_counts[pair][normalize_casefold(get_value(row, schema["severity"]), "__unknown_severity__")] += 1
        category_counts[pair][normalize_casefold(get_value(row, schema["category"]), "__unknown_category__")] += 1

    reduction_lookup = {
        (item["protocol"], item["analyzer"]): item
        for item in reductions["per_protocol_analyzer"]
    }
    table_rows: List[Dict[str, Any]] = []
    for pair in sorted(raw_counts):
        protocol, analyzer = pair
        reduction_row = reduction_lookup[pair]
        top_category, top_category_count = ("", 0)
        if category_counts[pair]:
            top_category, top_category_count = category_counts[pair].most_common(1)[0]
        row = {
            "protocol": protocol,
            "analyzer": analyzer,
            "raw_alert_count": raw_counts[pair],
            "critical_count": severity_counts[pair].get("critical", 0),
            "high_count": severity_counts[pair].get("high", 0),
            "medium_count": severity_counts[pair].get("medium", 0),
            "low_count": severity_counts[pair].get("low", 0),
            "top_category": top_category,
            "top_category_count": top_category_count,
            "category_only_grouped_count": reduction_row["category_only_grouped_count"],
            "category_only_reduction_rate": reduction_row["category_only_reduction_rate"],
            "file_line_grouped_count": reduction_row["file_line_grouped_count"],
            "file_line_reduction_rate": reduction_row["file_line_reduction_rate"],
            "file_function_grouped_count": reduction_row["file_function_grouped_count"],
            "file_function_reduction_rate": reduction_row["file_function_reduction_rate"],
            "detector_label_grouped_count": reduction_row["detector_label_grouped_count"],
            "detector_label_reduction_rate": reduction_row["detector_label_reduction_rate"],
            "scanner_native_grouped_count": reduction_row["scanner_native_grouped_count"],
            "scanner_native_reduction_rate": reduction_row["scanner_native_reduction_rate"],
            "reference_file_line_pair_f1": pair_metric_reference.get("file_line", {}).get("pair_f1", ""),
            "reference_file_line_ari": pair_metric_reference.get("file_line", {}).get("adjusted_rand_index", ""),
            "reference_file_function_pair_f1": pair_metric_reference.get("file_function", {}).get("pair_f1", ""),
            "reference_file_function_ari": pair_metric_reference.get("file_function", {}).get("adjusted_rand_index", ""),
            "reference_detector_label_pair_f1": pair_metric_reference.get("detector_label", {}).get("pair_f1", ""),
            "reference_detector_label_ari": pair_metric_reference.get("detector_label", {}).get("adjusted_rand_index", ""),
            "reference_scanner_native_pair_f1": pair_metric_reference.get("scanner_native", {}).get("pair_f1", ""),
            "reference_scanner_native_ari": pair_metric_reference.get("scanner_native", {}).get("adjusted_rand_index", ""),
        }
        table_rows.append(row)
    return table_rows


def maybe_build_research_seed(
    reductions: Dict[str, Any],
    grouping_reference: Dict[str, Any],
    evidence_paths: List[str],
) -> Optional[Dict[str, Any]]:
    overall = reductions.get("overall", {})
    category_rate = overall.get("category_only", {}).get("reduction_rate", 0.0)
    file_function_rate = overall.get("file_function", {}).get("reduction_rate", 0.0)
    scanner_native_rate = overall.get("scanner_native", {}).get("reduction_rate", 0.0)
    pair_metrics = grouping_reference.get("pair_metrics", {}).get("per_heuristic", [])
    pair_lookup = {item.get("heuristic"): item for item in pair_metrics}
    file_line_f1 = pair_lookup.get("file_line", {}).get("pair_f1")
    detector_label_f1 = pair_lookup.get("detector_label", {}).get("pair_f1")

    if (
        isinstance(file_line_f1, (int, float))
        and isinstance(detector_label_f1, (int, float))
        and category_rate > 0.6
        and file_function_rate > category_rate
        and detector_label_f1 > file_line_f1
        and scanner_native_rate < 0.05
    ):
        return {
            "title": "Category labels collapse alerts strongly while title-level native keys barely reduce volume",
            "summary": (
                "The unfiltered baseline shows heavy redundancy under category and file/function grouping, "
                "but scanner-native title-plus-location keys remove very little. This suggests analyzer output "
                "templates may overstate issue diversity while native labels remain too fragmented to serve as a useful control."
            ),
            "seed_type": "broken_assumption",
            "trigger": {
                "category_only_reduction_rate": category_rate,
                "file_function_reduction_rate": file_function_rate,
                "scanner_native_reduction_rate": scanner_native_rate,
                "detector_label_pair_f1": detector_label_f1,
                "file_line_pair_f1": file_line_f1,
            },
            "follow_up_questions": [
                "Do analyzers emit repeated findings that differ mostly by line granularity within the same semantic detector family?",
                "Would title normalization or AST-level function anchoring materially improve scanner-native deduplication?",
                "Are the weakest native-label controls concentrated in specific analyzers such as reentrancy or arithmetic scanners?",
            ],
            "tags": ["baseline", "deduplication", "blockchain-security", "control-baseline"],
            "confidence": "medium",
            "evidence_paths": evidence_paths,
        }
    return None


def main() -> int:
    script_path = Path(__file__).resolve()
    output_dir = script_path.parent
    safe_print("Locating inputs...")
    inputs = locate_inputs(script_path)
    normalized_path = inputs["normalized_findings"]
    if normalized_path is None:
        raise FileNotFoundError("Could not locate normalized_findings.json")

    safe_print(f"Loading findings from {normalized_path}")
    findings = load_json(normalized_path)
    if not isinstance(findings, list):
        raise ValueError("normalized_findings.json must contain a top-level list")
    if findings and not isinstance(findings[0], dict):
        raise ValueError("normalized_findings.json must contain objects")

    schema = infer_key_columns(findings)
    safe_print(f"Detected normalized findings schema keys: {schema}")

    baseline_metrics = aggregate_counts(findings, schema)
    reductions = compute_reductions(findings, schema)

    grouping_rows: List[Dict[str, str]] = []
    grouping_columns: List[str] = []
    pair_rows: List[Dict[str, str]] = []
    pair_columns: List[str] = []

    if inputs["grouping_baselines_csv"] is not None:
        safe_print(f"Loading grouping baseline reference from {inputs['grouping_baselines_csv']}")
        grouping_rows, grouping_columns = load_csv(inputs["grouping_baselines_csv"])
    else:
        safe_print("Grouping baseline reference CSV not found; continuing without it.")

    if inputs["pair_metrics_csv"] is not None:
        safe_print(f"Loading pair metrics reference from {inputs['pair_metrics_csv']}")
        pair_rows, pair_columns = load_csv(inputs["pair_metrics_csv"])
    else:
        safe_print("Pair metrics reference CSV not found; continuing without it.")

    grouping_reference = summarize_grouping_reference(grouping_rows, grouping_columns, pair_rows, pair_columns)
    summary_excerpt = load_summary_excerpt(inputs["summary_md"])

    pair_metric_reference = {
        row.get("heuristic", ""): {
            key: (
                float(value)
                if key != "heuristic" and normalize_text(value) not in ("", "nan", "NaN")
                else value
            )
            for key, value in row.items()
        }
        for row in pair_rows
        if "heuristic" in row
    }
    baseline_table_rows = build_baseline_table(findings, schema, reductions, pair_metric_reference)

    safe_print("Writing baseline outputs...")
    write_json(output_dir / "baseline_metrics.json", baseline_metrics)
    write_json(
        output_dir / "control_reductions.json",
        {
            "normalized_findings_schema": schema,
            "overall": reductions["overall"],
            "per_protocol_analyzer": reductions["per_protocol_analyzer"],
            "grouping_reference": grouping_reference,
            "summary_md": summary_excerpt,
        },
    )
    write_csv(
        output_dir / "baseline_tables.csv",
        baseline_table_rows,
        [
            "protocol",
            "analyzer",
            "raw_alert_count",
            "critical_count",
            "high_count",
            "medium_count",
            "low_count",
            "top_category",
            "top_category_count",
            "category_only_grouped_count",
            "category_only_reduction_rate",
            "file_line_grouped_count",
            "file_line_reduction_rate",
            "file_function_grouped_count",
            "file_function_reduction_rate",
            "detector_label_grouped_count",
            "detector_label_reduction_rate",
            "scanner_native_grouped_count",
            "scanner_native_reduction_rate",
            "reference_file_line_pair_f1",
            "reference_file_line_ari",
            "reference_file_function_pair_f1",
            "reference_file_function_ari",
            "reference_detector_label_pair_f1",
            "reference_detector_label_ari",
            "reference_scanner_native_pair_f1",
            "reference_scanner_native_ari",
        ],
    )

    evidence_paths = [str(normalized_path)]
    if inputs["grouping_baselines_csv"] is not None:
        evidence_paths.append(str(inputs["grouping_baselines_csv"]))
    if inputs["pair_metrics_csv"] is not None:
        evidence_paths.append(str(inputs["pair_metrics_csv"]))
    if inputs["summary_md"] is not None:
        evidence_paths.append(str(inputs["summary_md"]))

    research_seed = maybe_build_research_seed(reductions, grouping_reference, evidence_paths)
    if research_seed is not None:
        write_json(output_dir / "research_seed.json", research_seed)

    results = {
        "status": "ok",
        "script_path": str(script_path),
        "output_dir": str(output_dir),
        "inputs": {key: (str(path) if path is not None else None) for key, path in inputs.items()},
        "normalized_findings_count": len(findings),
        "baseline_total_alerts": baseline_metrics["total_alerts"],
        "protocol_count": len(baseline_metrics["by_protocol"]),
        "analyzer_count": len(baseline_metrics["by_analyzer"]),
        "category_count": len(baseline_metrics["by_category"]),
        "severity_count": len(baseline_metrics["by_severity"]),
        "overall_control_reductions": reductions["overall"],
        "grouping_reference_available": {
            "grouping_baselines_csv": inputs["grouping_baselines_csv"] is not None,
            "pair_metrics_csv": inputs["pair_metrics_csv"] is not None,
            "summary_md": inputs["summary_md"] is not None,
        },
        "output_files": {
            "baseline_metrics_json": "baseline_metrics.json",
            "control_reductions_json": "control_reductions.json",
            "baseline_tables_csv": "baseline_tables.csv",
            "results_json": "results.json",
            "research_seed_json": "research_seed.json" if research_seed is not None else None,
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed

    write_json(output_dir / "results.json", results)
    safe_print("Completed baseline benchmark generation.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise