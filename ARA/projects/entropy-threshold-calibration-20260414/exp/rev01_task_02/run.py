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

from pathlib import Path
import ast
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_int(value, default=None):
    if value is None:
        return default
    try:
        return int(float(str(value).strip()))
    except Exception:
        return default


def to_float(value, default=None):
    if value is None:
        return default
    try:
        return float(str(value).strip())
    except Exception:
        return default


def read_csv_dicts(path):
    rows = []
    if not path.exists():
        return rows, []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        for row in reader:
            rows.append(row)
    return rows, fieldnames


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def markdown_escape(text):
    return str(text).replace("|", r"\|")


def write_markdown_table(path, rows, fieldnames, title=None):
    lines = []
    if title:
        lines.append(f"# {title}")
        lines.append("")
    lines.append("| " + " | ".join(fieldnames) + " |")
    lines.append("| " + " | ".join(["---"] * len(fieldnames)) + " |")
    for row in rows:
        vals = [markdown_escape(row.get(col, "")) for col in fieldnames]
        lines.append("| " + " | ".join(vals) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_literal(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return ast.literal_eval(text)
    except Exception:
        return text


def load_json(path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def canonicalize_setting(row):
    dataset_slug = str(row.get("dataset_slug", "")).strip()
    dataset_name = str(row.get("dataset_name", "")).strip()
    method = str(row.get("method", "")).strip()
    split_id = str(row.get("split_id", "")).strip()
    model_name = str(row.get("model_name", "")).strip()
    calibration = str(row.get("calibration", "")).strip()
    threshold_protocol = str(row.get("threshold_protocol", "")).strip()
    target_coverage = str(row.get("target_coverage", "")).strip()
    n_validation = str(row.get("n_validation", "")).strip()
    setting_id = "::".join(
        [
            dataset_slug or "unknown_dataset",
            method or "unknown_method",
            f"split={split_id or 'na'}",
            f"val={n_validation or 'na'}",
            f"cov={target_coverage or 'na'}",
            f"proto={threshold_protocol or 'na'}",
        ]
    )
    config_id = "::".join(
        [
            dataset_slug or "unknown_dataset",
            method or "unknown_method",
            model_name or "unknown_model",
            calibration or "unknown_calibration",
            threshold_protocol or "unknown_protocol",
            f"cov={target_coverage or 'na'}",
            f"val={n_validation or 'na'}",
        ]
    )
    return {
        "setting_id": setting_id,
        "config_id": config_id,
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_name,
        "split_id": split_id,
        "model_name": model_name,
        "calibration": calibration,
        "method": method,
        "threshold_protocol": threshold_protocol,
        "target_coverage": target_coverage,
        "n_validation": n_validation,
    }


def classify_row(row, available_by_setting, summary_rows_by_config):
    norm = canonicalize_setting(row)
    key = (
        norm["dataset_slug"],
        norm["method"],
        norm["model_name"],
        norm["calibration"],
        norm["threshold_protocol"],
        norm["target_coverage"],
        norm["n_validation"],
    )
    source_rows = available_by_setting.get(norm["setting_id"], [])
    status = "included" if source_rows else "excluded"
    reason_code = "observed_in_run_logs" if source_rows else "not_observed_in_available_logs"
    reason_detail = ""
    if not source_rows:
        if key in summary_rows_by_config:
            reason_code = "summary_only"
            reason_detail = "present in summary tables but absent from run-level logs"
    return {**norm, "status": status, "reason_code": reason_code, "reason_detail": reason_detail}


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = task_dir.parent.parent
    benchmark_root = project_root / "exp" / "rev01_task_01" / "benchmark_outputs"

    safe_print(f"[audit] task_dir={task_dir}")
    safe_print(f"[audit] project_root={project_root}")

    inputs = {
        "all_runs_csv": benchmark_root / "all_runs.csv",
        "paper_dataset_summary_csv": benchmark_root / "paper_dataset_summary.csv",
        "threshold_distribution_csv": task_dir / "outputs" / "raw_distributions" / "threshold_distribution_runs.csv",
        "bootstrap_replicates_csv": task_dir / "outputs" / "raw_distributions" / "bootstrap_replicates.csv",
        "bootstrap_summary_csv": task_dir / "outputs" / "tables" / "bootstrap_summary_by_condition.csv",
        "entropy_vs_baseline_gaps_csv": task_dir / "outputs" / "tables" / "entropy_vs_baseline_gaps.csv",
        "paired_method_gap_summary_csv": task_dir / "outputs" / "tables" / "paired_method_gap_summary.csv",
        "representative_settings_csv": task_dir / "outputs" / "tables" / "representative_settings.csv",
        "validation_axis_csv": task_dir / "outputs" / "tables" / "validation_axis.csv",
        "available_imbalance_axis_csv": task_dir / "outputs" / "tables" / "available_imbalance_axis.csv",
        "results_json": task_dir / "results.json",
        "status_json": task_dir / "status.json",
        "ara_status_json": task_dir / ".ara_codex_status.json",
    }

    all_runs, all_runs_cols = read_csv_dicts(inputs["all_runs_csv"])
    rep_rows, rep_cols = read_csv_dicts(inputs["representative_settings_csv"])
    val_rows, val_cols = read_csv_dicts(inputs["validation_axis_csv"])
    imbalance_rows, imbalance_cols = read_csv_dicts(inputs["available_imbalance_axis_csv"])
    summary_rows, summary_cols = read_csv_dicts(inputs["bootstrap_summary_csv"])
    gap_rows, gap_cols = read_csv_dicts(inputs["entropy_vs_baseline_gaps_csv"])
    paired_rows, paired_cols = read_csv_dicts(inputs["paired_method_gap_summary_csv"])
    dist_rows, dist_cols = read_csv_dicts(inputs["threshold_distribution_csv"])
    bootstrap_rows, bootstrap_cols = read_csv_dicts(inputs["bootstrap_replicates_csv"])
    results_meta = load_json(inputs["results_json"]) or {}
    status_meta = load_json(inputs["status_json"]) or {}
    ara_meta = load_json(inputs["ara_status_json"]) or {}

    safe_print(f"[audit] loaded all_runs={len(all_runs)} cols={len(all_runs_cols)}")
    safe_print(f"[audit] loaded representative_settings={len(rep_rows)}")
    safe_print(f"[audit] loaded bootstrap_summary={len(summary_rows)}")

    available_by_setting = defaultdict(list)
    for row in dist_rows:
        key = "::".join(
            [
                str(row.get("dataset_slug", "")).strip(),
                str(row.get("method", "")).strip(),
                f"split={str(row.get('split_id', '')).strip()}",
                f"val={str(row.get('n_validation', '')).strip()}",
                f"cov={str(row.get('target_coverage', '')).strip()}",
                f"proto={str(row.get('threshold_protocol', '')).strip()}",
            ]
        )
        available_by_setting[key].append(row)

    summary_by_config = set()
    for row in summary_rows:
        norm = canonicalize_setting(row)
        summary_by_config.add(
            (
                norm["dataset_slug"],
                norm["method"],
                norm["model_name"],
                norm["calibration"],
                norm["threshold_protocol"],
                norm["target_coverage"],
                norm["n_validation"],
            )
        )

    audit_rows = []
    seen_setting_ids = set()
    for row in sorted(all_runs, key=lambda r: (
        str(r.get("dataset_slug", "")),
        str(r.get("split_id", "")),
        str(r.get("method", "")),
        str(r.get("n_validation", "")),
    )):
        audited = classify_row(row, available_by_setting, summary_by_config)
        if audited["setting_id"] in seen_setting_ids:
            continue
        seen_setting_ids.add(audited["setting_id"])
        audited["source"] = "all_runs"
        audited["split_id"] = audited["split_id"] or "na"
        audit_rows.append(audited)

    # Add explicit omission rows for supported-by-metadata but absent analyses.
    omission_rows = []
    if not imbalance_rows:
        omission_rows.append(
            {
                "setting_id": "analysis_axis::imbalance",
                "config_id": "analysis_axis::imbalance",
                "dataset_slug": "",
                "dataset_name": "imbalance_axis",
                "split_id": "na",
                "model_name": "",
                "calibration": "",
                "method": "",
                "threshold_protocol": "",
                "target_coverage": "",
                "n_validation": "",
                "source": "available_imbalance_axis.csv",
                "status": "excluded",
                "reason_code": "no_supported_imbalance_axis_rows",
                "reason_detail": "available_imbalance_axis.csv is empty, so imbalance-axis analysis was omitted",
            }
        )

    missing_summary_settings = []
    for row in rep_rows:
        norm = canonicalize_setting(row)
        if norm["config_id"] not in {r["config_id"] for r in audit_rows}:
            missing_summary_settings.append(
                {
                    **norm,
                    "source": "representative_settings.csv",
                    "status": "excluded",
                    "reason_code": "summary_only",
                    "reason_detail": "listed in representative_settings.csv but absent from run-level logs",
                }
            )

    combined_rows = audit_rows + omission_rows + missing_summary_settings

    # Normalize final schema.
    fieldnames = [
        "setting_id",
        "config_id",
        "dataset_slug",
        "dataset_name",
        "split_id",
        "model_name",
        "calibration",
        "method",
        "threshold_protocol",
        "target_coverage",
        "n_validation",
        "source",
        "status",
        "reason_code",
        "reason_detail",
    ]
    combined_rows = [{k: str(r.get(k, "")) for k in fieldnames} for r in combined_rows]

    # Deduplicate exactly by setting_id/source/status/reason_code.
    deduped = []
    seen = set()
    for row in combined_rows:
        key = (row["setting_id"], row["source"], row["status"], row["reason_code"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)

    included_count = sum(1 for r in deduped if r["status"] == "included")
    excluded_count = sum(1 for r in deduped if r["status"] != "included")
    unique_datasets = sorted({r["dataset_slug"] for r in deduped if r["dataset_slug"]})
    unique_methods = sorted({r["method"] for r in deduped if r["method"]})

    out_csv = task_dir / "audit_attempted_settings.csv"
    out_md = task_dir / "appendix_audit_table.md"
    out_txt = task_dir / "appendix_failed_or_omitted_summary.txt"

    write_csv(out_csv, deduped, fieldnames)
    write_markdown_table(out_md, deduped, fieldnames, title="Audit of attempted settings")

    summary_lines = []
    summary_lines.append(f"Included settings: {included_count}")
    summary_lines.append(f"Excluded or omitted settings: {excluded_count}")
    if unique_datasets:
        summary_lines.append("Datasets covered: " + ", ".join(unique_datasets))
    if unique_methods:
        summary_lines.append("Methods covered: " + ", ".join(unique_methods))
    summary_lines.append("")
    summary_lines.append("Failed or omitted configurations in available logs:")
    if omitted := [r for r in deduped if r["status"] != "included"]:
        for row in omitted:
            label = row["setting_id"]
            reason = row["reason_code"]
            detail = row["reason_detail"]
            summary_lines.append(f"- {label}: {reason}" + (f" ({detail})" if detail else ""))
    else:
        summary_lines.append("- None in the current run-level logs.")
    out_txt.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "input_files": {k: str(v) for k, v in inputs.items() if k != "results_json"},
        "input_schemas": {
            "all_runs_columns": all_runs_cols,
            "representative_settings_columns": rep_cols,
            "validation_axis_columns": val_cols,
            "available_imbalance_axis_columns": imbalance_cols,
            "bootstrap_summary_columns": summary_cols,
            "entropy_vs_baseline_gaps_columns": gap_cols,
            "paired_method_gap_summary_columns": paired_cols,
            "threshold_distribution_columns": dist_cols,
            "bootstrap_replicates_columns": bootstrap_cols,
        },
        "counts": {
            "all_runs_rows": len(all_runs),
            "representative_settings_rows": len(rep_rows),
            "audit_rows": len(deduped),
            "included_rows": included_count,
            "excluded_rows": excluded_count,
            "datasets": len(unique_datasets),
            "methods": len(unique_methods),
        },
        "outputs": {
            "audit_csv": str(out_csv),
            "audit_markdown": str(out_md),
            "appendix_summary": str(out_txt),
        },
        "status_snapshot": status_meta,
        "run_metadata_snapshot": ara_meta,
        "source_results_snapshot": results_meta,
    }
    inputs["results_json"].write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    safe_print(f"[audit] wrote {out_csv}")
    safe_print(f"[audit] wrote {out_md}")
    safe_print(f"[audit] wrote {out_txt}")
    safe_print(f"[audit] wrote results.json with {len(deduped)} audit rows")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as exc:
        safe_print(f"[audit] error: {exc}")
        raise