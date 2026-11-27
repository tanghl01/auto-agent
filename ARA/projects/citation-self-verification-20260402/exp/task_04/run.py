import csv
import json
import math
import os
import sys
import time
from datetime import datetime, timezone

TASK_NAME = "aggregate_metrics_for_paper_writing"

REQUIRED_CONDITIONS = [
    "retrieval_only",
    "intrinsic_verify",
    "metadata_verify",
    "evidence_aware",
]

HIGHER_IS_BETTER_METRICS = {
    "support_rate",
    "observed_supported_rate",
    "accuracy",
    "f1",
    "precision",
    "recall",
    "pass_rate",
    "win_rate",
    "score",
    "overall_score",
    "composite_score",
}

LOWER_IS_BETTER_KEYWORDS = [
    "fabrication",
    "error",
    "hallucination",
    "abstention",
    "loss",
    "latency",
    "runtime",
]


def print_progress(message):
    print(message, flush=True)


def ensure_parent_dir(path):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def is_finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def to_float(value):
    if is_finite_number(value):
        return float(value)
    return None


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, payload):
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def write_csv(path, rows, fieldnames):
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def normalize_condition_name(name):
    text = str(name or "").strip().lower()
    for source, target in [
        (" ", "_"),
        ("-", "_"),
        ("/", "_"),
        (":", "_"),
        (".", "_"),
    ]:
        text = text.replace(source, target)
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


def find_input_file():
    candidates = [
        os.path.join("runs", "metrics", "condition_summary.json"),
        os.path.join(".", "runs", "metrics", "condition_summary.json"),
        os.path.join("..", "task_03", "runs", "metrics", "condition_summary.json"),
        os.path.join("..", "task03", "runs", "metrics", "condition_summary.json"),
    ]

    for path in candidates:
        if os.path.isfile(path):
            return path

    raise FileNotFoundError(
        "Could not find condition_summary.json. Tried: {}".format(", ".join(candidates))
    )


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON in {}: {}".format(path, exc)) from exc


def extract_condition_records(data):
    if isinstance(data, dict):
        records = []
        for key, value in data.items():
            if not isinstance(value, dict):
                raise ValueError("Expected condition '{}' to map to a JSON object".format(key))
            record = dict(value)
            record["condition"] = normalize_condition_name(key)
            records.append(record)
        return records

    if isinstance(data, list):
        records = []
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError("Condition entry at index {} is not a JSON object".format(index))
            name = item.get("condition") or item.get("name") or item.get("id")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Condition entry at index {} is missing a valid name".format(index))
            record = dict(item)
            record["condition"] = normalize_condition_name(name)
            records.append(record)
        return records

    raise ValueError("Input JSON must be a dict or list of condition summaries")


def collect_numeric_metrics(record):
    metrics = {}
    for key, value in record.items():
        if key == "condition":
            continue
        numeric = to_float(value)
        if numeric is not None:
            metrics[key] = numeric
    return metrics


def metric_direction(metric_name):
    normalized = str(metric_name).strip().lower()
    if normalized in HIGHER_IS_BETTER_METRICS:
        return "higher"
    for keyword in LOWER_IS_BETTER_KEYWORDS:
        if keyword in normalized:
            return "lower"
    if normalized.endswith("_rate"):
        return "higher"
    return "higher"


def round_or_none(value, digits=6):
    if value is None:
        return None
    return round(float(value), digits)


def build_condition_summary(records):
    conditions = {}
    for record in records:
        name = record["condition"]
        metrics = collect_numeric_metrics(record)
        if not metrics:
            raise ValueError("No numeric metrics found for condition '{}'".format(name))
        conditions[name] = metrics
    return conditions


def validate_conditions(conditions):
    missing = [name for name in REQUIRED_CONDITIONS if name not in conditions]
    extra = [name for name in conditions.keys() if name not in REQUIRED_CONDITIONS]

    if missing:
        raise ValueError("Missing required conditions: {}".format(", ".join(sorted(missing))))
    if extra:
        print_progress("Ignoring extra conditions: {}".format(", ".join(sorted(extra))))

    filtered = {}
    for name in REQUIRED_CONDITIONS:
        filtered[name] = conditions[name]

    counts = set()
    for name, metrics in filtered.items():
        count_value = metrics.get("count")
        if count_value is not None:
            counts.add(int(count_value))
    if len(counts) > 1:
        raise ValueError("Condition counts do not match across conditions: {}".format(sorted(counts)))

    return filtered


def compute_metric_deltas(conditions, baseline_name):
    baseline_metrics = conditions[baseline_name]
    condition_reports = []

    all_metric_names = sorted(
        {
            metric_name
            for metrics in conditions.values()
            for metric_name in metrics.keys()
        }
    )

    for condition_name in REQUIRED_CONDITIONS:
        metrics = conditions[condition_name]
        metric_details = {}

        for metric_name in all_metric_names:
            current = metrics.get(metric_name)
            baseline = baseline_metrics.get(metric_name)

            if current is None:
                continue

            absolute_delta = None
            relative_delta = None
            improvement_absolute = None
            improvement_relative = None

            if baseline is not None:
                absolute_delta = current - baseline
                if baseline != 0:
                    relative_delta = absolute_delta / abs(baseline)

                direction = metric_direction(metric_name)
                sign = 1.0 if direction == "higher" else -1.0
                improvement_absolute = sign * absolute_delta
                if baseline != 0:
                    improvement_relative = improvement_absolute / abs(baseline)

            metric_details[metric_name] = {
                "value": round_or_none(current),
                "baseline_value": round_or_none(baseline),
                "absolute_delta_vs_retrieval": round_or_none(absolute_delta),
                "relative_delta_vs_retrieval": round_or_none(relative_delta),
                "relative_delta_vs_retrieval_pct": round_or_none(
                    None if relative_delta is None else relative_delta * 100.0
                ),
                "improvement_direction": metric_direction(metric_name),
                "absolute_improvement_vs_retrieval": round_or_none(improvement_absolute),
                "relative_improvement_vs_retrieval": round_or_none(improvement_relative),
                "relative_improvement_vs_retrieval_pct": round_or_none(
                    None if improvement_relative is None else improvement_relative * 100.0
                ),
            }

        condition_reports.append(
            {
                "condition": condition_name,
                "metrics": metric_details,
            }
        )

    return all_metric_names, condition_reports


def choose_primary_metric(all_metric_names):
    for metric_name in ["support_rate", "observed_supported_rate", "overall_score", "score"]:
        if metric_name in all_metric_names:
            return metric_name
    return all_metric_names[0] if all_metric_names else None


def build_csv_rows(condition_reports, all_metric_names):
    rows = []
    fieldnames = ["condition"]

    selected_metrics = []
    for metric_name in all_metric_names:
        if metric_name == "count":
            continue
        selected_metrics.append(metric_name)

    for metric_name in selected_metrics:
        fieldnames.extend(
            [
                metric_name,
                "{}__abs_delta_vs_retrieval".format(metric_name),
                "{}__rel_delta_vs_retrieval_pct".format(metric_name),
                "{}__abs_improvement_vs_retrieval".format(metric_name),
                "{}__rel_improvement_vs_retrieval_pct".format(metric_name),
            ]
        )

    if "count" in all_metric_names:
        fieldnames.append("count")

    for report in condition_reports:
        row = {"condition": report["condition"]}
        for metric_name in selected_metrics:
            details = report["metrics"].get(metric_name, {})
            row[metric_name] = details.get("value")
            row["{}__abs_delta_vs_retrieval".format(metric_name)] = details.get("absolute_delta_vs_retrieval")
            row["{}__rel_delta_vs_retrieval_pct".format(metric_name)] = details.get("relative_delta_vs_retrieval_pct")
            row["{}__abs_improvement_vs_retrieval".format(metric_name)] = details.get("absolute_improvement_vs_retrieval")
            row["{}__rel_improvement_vs_retrieval_pct".format(metric_name)] = details.get(
                "relative_improvement_vs_retrieval_pct"
            )

        if "count" in all_metric_names:
            row["count"] = report["metrics"].get("count", {}).get("value")

        rows.append(row)

    return rows, fieldnames


def summarize_key_metrics(condition_reports):
    key_metric_names = [
        "support_rate",
        "fabrication_rate",
        "abstention_rate",
        "observed_supported_rate",
        "observed_fabricated_rate",
        "observed_abstained_rate",
    ]

    summary = {}
    for report in condition_reports:
        condition_name = report["condition"]
        summary[condition_name] = {}
        for metric_name in key_metric_names:
            if metric_name in report["metrics"]:
                summary[condition_name][metric_name] = report["metrics"][metric_name]
    return summary


def build_results_payload(input_path, condition_reports, all_metric_names, started_at):
    primary_metric = choose_primary_metric(all_metric_names)

    best_condition = None
    best_primary_value = None
    baseline_primary_value = None
    best_primary_improvement = None

    for report in condition_reports:
        if primary_metric not in report["metrics"]:
            continue
        value = report["metrics"][primary_metric]["value"]
        if report["condition"] == "retrieval_only":
            baseline_primary_value = value
        if value is not None and (best_primary_value is None or value > best_primary_value):
            best_primary_value = value
            best_condition = report["condition"]
            best_primary_improvement = report["metrics"][primary_metric]["absolute_improvement_vs_retrieval"]

    evidence_fabrication = None
    retrieval_fabrication = None
    for report in condition_reports:
        if report["condition"] == "evidence_aware":
            evidence_fabrication = report["metrics"].get("fabrication_rate", {}).get("value")
        if report["condition"] == "retrieval_only":
            retrieval_fabrication = report["metrics"].get("fabrication_rate", {}).get("value")

    success_checks = {
        "has_all_four_conditions": len(condition_reports) == 4,
        "has_retrieval_baseline": any(r["condition"] == "retrieval_only" for r in condition_reports),
        "has_clear_deltas_vs_retrieval": all(
            any(
                details.get("absolute_delta_vs_retrieval") is not None
                for details in report["metrics"].values()
            )
            for report in condition_reports
        ),
        "evidence_aware_reduces_fabrication_vs_retrieval": (
            evidence_fabrication is not None
            and retrieval_fabrication is not None
            and evidence_fabrication < retrieval_fabrication
        ),
    }

    return {
        "task": TASK_NAME,
        "status": "success",
        "success": all(bool(value) for value in success_checks.values()),
        "generated_at_utc": now_utc(),
        "runtime_seconds": round(time.time() - started_at, 6),
        "input_file": input_path,
        "output_files": [
            os.path.join("reports", "final_metrics.json"),
            os.path.join("reports", "final_metrics.csv"),
            "results.json",
        ],
        "num_conditions": len(condition_reports),
        "baseline_condition": "retrieval_only",
        "primary_metric": primary_metric,
        "best_condition_by_primary_metric": best_condition,
        "best_primary_metric_value": best_primary_value,
        "baseline_primary_metric_value": baseline_primary_value,
        "best_primary_metric_improvement_vs_retrieval": best_primary_improvement,
        "success_criteria": success_checks,
        "key_metrics": summarize_key_metrics(condition_reports),
    }


def main():
    started_at = time.time()
    output_json_path = os.path.join("reports", "final_metrics.json")
    output_csv_path = os.path.join("reports", "final_metrics.csv")
    results_path = "results.json"

    print_progress("Locating input summary")
    input_path = find_input_file()

    print_progress("Loading metrics from {}".format(input_path))
    raw_data = load_json(input_path)

    print_progress("Parsing condition summaries")
    raw_records = extract_condition_records(raw_data)
    conditions = build_condition_summary(raw_records)
    conditions = validate_conditions(conditions)

    print_progress("Computing deltas versus retrieval baseline")
    all_metric_names, condition_reports = compute_metric_deltas(conditions, baseline_name="retrieval_only")

    final_report = {
        "task": TASK_NAME,
        "generated_at_utc": now_utc(),
        "input_file": input_path,
        "baseline_condition": "retrieval_only",
        "metric_fields": all_metric_names,
        "conditions": condition_reports,
    }

    csv_rows, csv_fieldnames = build_csv_rows(condition_reports, all_metric_names)
    results_payload = build_results_payload(input_path, condition_reports, all_metric_names, started_at)

    print_progress("Writing {}".format(output_json_path))
    write_json(output_json_path, final_report)

    print_progress("Writing {}".format(output_csv_path))
    write_csv(output_csv_path, csv_rows, csv_fieldnames)

    print_progress("Writing {}".format(results_path))
    write_json(results_path, results_payload)

    print_progress("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        failure = {
            "task": TASK_NAME,
            "status": "failed",
            "success": False,
            "generated_at_utc": now_utc(),
            "error": str(exc),
            "output_files": [
                os.path.join("reports", "final_metrics.json"),
                os.path.join("reports", "final_metrics.csv"),
                "results.json",
            ],
        }
        try:
            write_json("results.json", failure)
        except Exception:
            pass
        print_progress("Error: {}".format(exc))
        sys.exit(1)