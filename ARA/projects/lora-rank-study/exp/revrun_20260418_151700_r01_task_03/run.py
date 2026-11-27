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
import struct
import sys
import traceback
import zlib
from collections import Counter, defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def derive_paths():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = None
    project_root = None
    for parent in [task_dir] + list(task_dir.parents):
        if parent.name == "exp":
            exp_dir = parent
            project_root = parent.parent
            break
    if exp_dir is None:
        exp_dir = task_dir.parent
        project_root = exp_dir.parent
    return {
        "script_path": script_path,
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "project_root": project_root,
        "task01_dir": exp_dir / "revrun_20260418_151700_r01_task_01",
        "task02_dir": exp_dir / "revrun_20260418_151700_r01_task_02",
    }


def require_package(name):
    try:
        module = __import__(name)
        return module
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' is unavailable: {exc}") from exc


def get_matplotlib():
    try:
        matplotlib = __import__("matplotlib")
        matplotlib.use("Agg")
        return matplotlib
    except Exception:
        return None


def read_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")


def create_canvas(width, height, background=(255, 255, 255)):
    return [[list(background) for _ in range(width)] for _ in range(height)]


def draw_rect(canvas, x0, y0, x1, y1, color):
    height = len(canvas)
    width = len(canvas[0]) if height else 0
    x0 = max(0, min(width, int(round(x0))))
    x1 = max(0, min(width, int(round(x1))))
    y0 = max(0, min(height, int(round(y0))))
    y1 = max(0, min(height, int(round(y1))))
    if x1 <= x0 or y1 <= y0:
        return
    for y in range(y0, y1):
        row = canvas[y]
        for x in range(x0, x1):
            row[x][0] = color[0]
            row[x][1] = color[1]
            row[x][2] = color[2]


def draw_line(canvas, x0, y0, x1, y1, color, thickness=1):
    dx = x1 - x0
    dy = y1 - y0
    steps = int(max(abs(dx), abs(dy), 1))
    for step in range(steps + 1):
        t = step / steps if steps else 0.0
        x = x0 + dx * t
        y = y0 + dy * t
        draw_rect(
            canvas,
            x - thickness // 2,
            y - thickness // 2,
            x + thickness // 2 + 1,
            y + thickness // 2 + 1,
            color,
        )


def save_png(path, canvas):
    height = len(canvas)
    width = len(canvas[0]) if height else 0
    raw = bytearray()
    for row in canvas:
        raw.append(0)
        for pixel in row:
            raw.extend(bytes(pixel[:3]))

    def chunk(tag, data):
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(chunk(b"IHDR", ihdr))
    png.extend(chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
    png.extend(chunk(b"IEND", b""))
    path.write_bytes(bytes(png))


def draw_simple_bar_chart(path, labels, values, colors, title_variant="default", stacked_values=None):
    width, height = 1000, 600
    canvas = create_canvas(width, height, background=(255, 255, 255))
    margin_left, margin_right, margin_top, margin_bottom = 80, 40, 50, 80
    plot_x0, plot_y0 = margin_left, margin_top
    plot_x1, plot_y1 = width - margin_right, height - margin_bottom
    draw_line(canvas, plot_x0, plot_y1, plot_x1, plot_y1, (0, 0, 0), thickness=2)
    draw_line(canvas, plot_x0, plot_y0, plot_x0, plot_y1, (0, 0, 0), thickness=2)
    max_value = max(values) if values else 1
    if stacked_values:
        max_value = max(max(sum(parts) for parts in stacked_values), 1)
    max_value = max(max_value, 1)
    count = max(len(labels), 1)
    slot = (plot_x1 - plot_x0) / count
    bar_width = slot * 0.55
    for idx in range(1, 6):
        y = plot_y1 - (plot_y1 - plot_y0) * idx / 5.0
        draw_line(canvas, plot_x0, y, plot_x1, y, (220, 220, 220), thickness=1)
    for i, label in enumerate(labels):
        center_x = plot_x0 + slot * (i + 0.5)
        x0 = center_x - bar_width / 2
        x1 = center_x + bar_width / 2
        if stacked_values:
            cumulative = 0.0
            for value, color in zip(stacked_values[i], colors):
                if value <= 0:
                    continue
                y1 = plot_y1 - (plot_y1 - plot_y0) * cumulative / max_value
                cumulative += value
                y0 = plot_y1 - (plot_y1 - plot_y0) * cumulative / max_value
                draw_rect(canvas, x0, y0, x1, y1, color)
        else:
            value = values[i]
            y0 = plot_y1 - (plot_y1 - plot_y0) * value / max_value
            draw_rect(canvas, x0, y0, x1, plot_y1, colors[i % len(colors)])
        draw_line(canvas, x0, plot_y1, x0, plot_y1 + 8, (0, 0, 0), thickness=1)
    if title_variant == "uncertainty_placeholder":
        draw_rect(canvas, 120, 18, 880, 36, (230, 230, 230))
        draw_rect(canvas, 120, 40, 760, 52, (240, 240, 240))
    save_png(path, canvas)


def normalize_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def maybe_number(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        num = float(text)
    except Exception:
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def choose_metric_columns(fieldnames, rows):
    numeric_candidates = []
    excluded = {
        "shot",
        "seed",
        "rank",
    }
    protected_prefixes = ("expected_",)
    protected_suffixes = ("_consistent",)
    family_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    for name in fieldnames:
        if name in excluded:
            continue
        if any(name.startswith(prefix) for prefix in protected_prefixes):
            continue
        if any(name.endswith(suffix) for suffix in protected_suffixes):
            continue
        if name in {
            "primary_metric_value",
            "gold_tier",
            "diagnostic_only",
        }:
            numeric_candidates.append(name)
            continue
        if any(name.startswith(prefix) for prefix in family_prefixes):
            numeric_candidates.append(name)
            continue
        values = [maybe_number(row.get(name)) for row in rows]
        if any(v is not None for v in values):
            numeric_candidates.append(name)
    numeric_candidates = list(dict.fromkeys(numeric_candidates))
    family_sorted = []
    other_sorted = []
    for name in numeric_candidates:
        if any(name.startswith(prefix) for prefix in family_prefixes):
            family_sorted.append(name)
        else:
            other_sorted.append(name)

    def family_key(name):
        suffix = name.split("_")[-1]
        try:
            return float(suffix)
        except Exception:
            return float("inf")

    family_sorted = sorted(family_sorted, key=family_key)
    return other_sorted + family_sorted


def summarize_manifest(manifest_rows):
    status_counts = Counter()
    recoverability_counts = Counter()
    error_mode_counts = Counter()
    dataset_status = defaultdict(Counter)
    method_status = defaultdict(Counter)
    backbone_status = defaultdict(Counter)
    for row in manifest_rows:
        status = row.get("status", "") or "unknown"
        recoverability = row.get("recoverability", "") or "unknown"
        error_mode = row.get("error_mode", "") or ""
        dataset = row.get("dataset", "") or "unknown"
        method = row.get("method", "") or "unknown"
        backbone = row.get("backbone_tag", "") or "unknown"
        status_counts[status] += 1
        recoverability_counts[recoverability] += 1
        if error_mode:
            error_mode_counts[error_mode] += 1
        dataset_status[dataset][status] += 1
        method_status[method][status] += 1
        backbone_status[backbone][status] += 1
    return {
        "status_counts": dict(status_counts),
        "recoverability_counts": dict(recoverability_counts),
        "error_mode_counts": dict(error_mode_counts),
        "dataset_status": {k: dict(v) for k, v in dataset_status.items()},
        "method_status": {k: dict(v) for k, v in method_status.items()},
        "backbone_status": {k: dict(v) for k, v in backbone_status.items()},
    }


def build_benchmark_accounting(manifest_rows, manifest_summary):
    rows = []
    datasets = sorted({row.get("dataset", "") or "unknown" for row in manifest_rows})
    for dataset in datasets:
        subset = [row for row in manifest_rows if (row.get("dataset", "") or "unknown") == dataset]
        status_counts = Counter((row.get("status", "") or "unknown") for row in subset)
        recoverable = sum(1 for row in subset if (row.get("recoverability", "") or "") == "recoverable")
        rows.append(
            {
                "scope": "dataset",
                "group": dataset,
                "expected_runs": len(subset),
                "completed_runs": status_counts.get("completed", 0),
                "failed_runs": status_counts.get("failed", 0),
                "mismatched_runs": status_counts.get("mismatched", 0),
                "missing_runs": status_counts.get("missing", 0),
                "recoverable_runs": recoverable,
                "completion_rate": round(status_counts.get("completed", 0) / len(subset), 6) if subset else 0.0,
            }
        )
    methods = sorted({row.get("method", "") or "unknown" for row in manifest_rows})
    for method in methods:
        subset = [row for row in manifest_rows if (row.get("method", "") or "unknown") == method]
        status_counts = Counter((row.get("status", "") or "unknown") for row in subset)
        recoverable = sum(1 for row in subset if (row.get("recoverability", "") or "") == "recoverable")
        rows.append(
            {
                "scope": "method",
                "group": method,
                "expected_runs": len(subset),
                "completed_runs": status_counts.get("completed", 0),
                "failed_runs": status_counts.get("failed", 0),
                "mismatched_runs": status_counts.get("mismatched", 0),
                "missing_runs": status_counts.get("missing", 0),
                "recoverable_runs": recoverable,
                "completion_rate": round(status_counts.get("completed", 0) / len(subset), 6) if subset else 0.0,
            }
        )
    total = manifest_summary.get("formal_benchmark_spec", {}).get("expected_total", len(manifest_rows))
    status_counts = Counter((row.get("status", "") or "unknown") for row in manifest_rows)
    rows.insert(
        0,
        {
            "scope": "overall",
            "group": "canonical_grid",
            "expected_runs": total,
            "completed_runs": status_counts.get("completed", 0),
            "failed_runs": status_counts.get("failed", 0),
            "mismatched_runs": status_counts.get("mismatched", 0),
            "missing_runs": status_counts.get("missing", 0),
            "recoverable_runs": sum(1 for row in manifest_rows if (row.get("recoverability", "") or "") == "recoverable"),
            "completion_rate": round(status_counts.get("completed", 0) / total, 6) if total else 0.0,
        },
    )
    return rows


def build_provenance_tiers(control_rows, gold_rows, omission_report, control_summary):
    method_rows = []
    methods = sorted({row.get("method", "") or "unknown" for row in control_rows})
    methods_from_summary = sorted((control_summary.get("methods") or {}).keys())
    for method in methods_from_summary:
        if method not in methods:
            methods.append(method)
    methods = sorted(dict.fromkeys(methods))
    for method in methods:
        subset = [row for row in control_rows if (row.get("method", "") or "unknown") == method]
        gold_subset = [row for row in gold_rows if (row.get("method", "") or "unknown") == method]
        status_counts = Counter((row.get("status", "") or "unknown") for row in subset)
        canonical_status_counts = Counter((row.get("canonical_status", "") or "unknown") for row in subset)
        omission_reason_counts = Counter((row.get("omission_reason", "") or "none") for row in subset)
        recoverability_counts = Counter((row.get("canonical_recoverability", "") or "unknown") for row in subset)
        metric_rows = sum(1 for row in subset if maybe_number(row.get("primary_metric_value")) is not None)
        method_rows.append(
            {
                "method": method,
                "target_rows": int(control_summary.get("canonical_target_count", 0) or 0),
                "observed_rows": len(subset),
                "gold_tier_rows": len(gold_subset),
                "diagnostic_only_rows": sum(1 for row in subset if normalize_bool(row.get("diagnostic_only"))),
                "rows_with_primary_metric": metric_rows,
                "status_completed": status_counts.get("completed", 0),
                "status_failed": status_counts.get("failed", 0),
                "status_mismatched": status_counts.get("mismatched", 0),
                "status_missing": status_counts.get("missing", 0),
                "canonical_failed": canonical_status_counts.get("failed", 0),
                "canonical_mismatched": canonical_status_counts.get("mismatched", 0),
                "canonical_missing": canonical_status_counts.get("missing", 0),
                "recoverable_rows": recoverability_counts.get("recoverable", 0),
                "top_omission_reason": omission_reason_counts.most_common(1)[0][0] if omission_reason_counts else "none",
            }
        )
    tier_rows = [
        {
            "tier": "gold",
            "definition": "Seed-level row with metric present and all canonical provenance checks consistent",
            "rows": len(gold_rows),
            "claim_scope": "confirmatory",
        },
        {
            "tier": "diagnostic",
            "definition": "Canonical or near-canonical row lacking metric support or containing mismatches",
            "rows": sum(1 for row in control_rows if normalize_bool(row.get("diagnostic_only"))),
            "claim_scope": "descriptive",
        },
        {
            "tier": "unsupported",
            "definition": "Comparative framing without gold-tier metric evidence under the canonical SST-2 control slice",
            "rows": max(len(control_rows) - len(gold_rows), 0),
            "claim_scope": "unsupported",
        },
    ]
    omission_notes = omission_report.get("methods", {})
    for row in method_rows:
        method_note = omission_notes.get(row["method"], {})
        row["comparative_supported"] = bool(method_note.get("supported", False))
        row["omission_note"] = method_note.get("reason", "") or method_note.get("summary", "") or ""
    return method_rows + tier_rows


def confidence_interval(values):
    n = len(values)
    if n == 0:
        return None, None, None
    mean = sum(values) / n
    if n == 1:
        return mean, mean, mean
    variance = sum((x - mean) ** 2 for x in values) / (n - 1)
    std = math.sqrt(variance)
    half_width = 1.96 * std / math.sqrt(n)
    return mean, mean - half_width, mean + half_width


def build_uncertainty_payload(control_rows, metric_columns):
    preferred = []
    if "primary_metric_value" in metric_columns:
        preferred.append("primary_metric_value")
    preferred.extend([name for name in metric_columns if name != "primary_metric_value"])
    chosen_metric = None
    for candidate in preferred:
        values = [maybe_number(row.get(candidate)) for row in control_rows]
        if any(v is not None for v in values):
            chosen_metric = candidate
            break
    data = []
    if chosen_metric is None:
        return {"metric_name": None, "series": data}
    label_name = None
    for row in control_rows:
        if row.get("primary_metric_name"):
            label_name = row.get("primary_metric_name")
            break
    for method in sorted({row.get("method", "") or "unknown" for row in control_rows}):
        subset = [row for row in control_rows if (row.get("method", "") or "unknown") == method]
        values = [maybe_number(row.get(chosen_metric)) for row in subset]
        values = [v for v in values if v is not None]
        mean, low, high = confidence_interval(values)
        data.append(
            {
                "method": method,
                "seed_count": len(values),
                "values": values,
                "mean": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    return {"metric_name": label_name or chosen_metric, "metric_column": chosen_metric, "series": data}


def plot_uncertainty_figure(output_path, uncertainty_payload, control_rows, control_summary):
    matplotlib = get_matplotlib()
    if matplotlib is None:
        methods = sorted((control_summary.get("methods") or {}).keys()) or sorted(
            {row.get("method", "") or "unknown" for row in control_rows}
        )
        status_matrix = []
        for method in methods:
            subset = [row for row in control_rows if (row.get("method", "") or "unknown") == method]
            counts = Counter((row.get("canonical_status", "") or row.get("status", "") or "unknown") for row in subset)
            status_matrix.append([counts.get("failed", 0), counts.get("mismatched", 0), counts.get("missing", 0)])
        draw_simple_bar_chart(
            output_path,
            methods,
            [sum(parts) for parts in status_matrix],
            [(214, 39, 40), (255, 127, 14), (127, 127, 127)],
            title_variant="uncertainty_placeholder",
            stacked_values=status_matrix,
        )
        return

    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 6))
    series = uncertainty_payload.get("series", [])
    metric_name = uncertainty_payload.get("metric_name")
    numeric_series = [item for item in series if item.get("seed_count", 0) > 0 and item.get("mean") is not None]
    if numeric_series:
        x_positions = list(range(len(numeric_series)))
        for idx, item in enumerate(numeric_series):
            values = item["values"]
            ax.scatter([idx] * len(values), values, s=60, alpha=0.8, color="#1f77b4")
            ax.errorbar(
                idx,
                item["mean"],
                yerr=[[item["mean"] - item["ci_low"]], [item["ci_high"] - item["mean"]]],
                fmt="o",
                color="#d62728",
                capsize=6,
                linewidth=2,
            )
        ax.set_xticks(x_positions, [item["method"] for item in numeric_series], rotation=20, ha="right")
        ax.set_ylabel(metric_name or "metric")
        ax.set_title("SST-2 control slice seed-level uncertainty")
        ax.grid(axis="y", linestyle="--", alpha=0.3)
    else:
        methods = sorted((control_summary.get("methods") or {}).keys()) or sorted(
            {row.get("method", "") or "unknown" for row in control_rows}
        )
        status_matrix = []
        for method in methods:
            subset = [row for row in control_rows if (row.get("method", "") or "unknown") == method]
            counts = Counter((row.get("canonical_status", "") or row.get("status", "") or "unknown") for row in subset)
            status_matrix.append((method, counts.get("failed", 0), counts.get("mismatched", 0), counts.get("missing", 0)))
        x_positions = list(range(len(status_matrix)))
        failed = [item[1] for item in status_matrix]
        mismatched = [item[2] for item in status_matrix]
        missing = [item[3] for item in status_matrix]
        ax.bar(x_positions, failed, label="failed", color="#d62728")
        ax.bar(x_positions, mismatched, bottom=failed, label="mismatched", color="#ff7f0e")
        ax.bar(
            x_positions,
            missing,
            bottom=[f + m for f, m in zip(failed, mismatched)],
            label="missing",
            color="#7f7f7f",
        )
        ax.set_xticks(x_positions, [item[0] for item in status_matrix], rotation=20, ha="right")
        ax.set_ylabel("rows")
        ax.set_title("SST-2 control slice: no gold-tier seed metrics available")
        ax.legend(frameon=False)
        ax.grid(axis="y", linestyle="--", alpha=0.3)
        note = (
            "All control methods lack canonical seed-level metrics in the current artifact set.\n"
            "This panel therefore reports audited row status rather than uncertainty intervals."
        )
        fig.text(0.5, 0.01, note, ha="center", va="bottom", fontsize=10)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_audit_status_breakdown(output_path, manifest_rows, error_mode_rows):
    status_counts = Counter((row.get("status", "") or "unknown") for row in manifest_rows)
    error_counts = {}
    for row in error_mode_rows:
        count = maybe_number(row.get("count"))
        error_counts[row.get("error_mode", "") or "unknown"] = int(count or 0)
    top_errors = sorted(error_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]

    matplotlib = get_matplotlib()
    if matplotlib is None:
        labels = ["completed", "failed", "mismatched", "missing"]
        values = [status_counts.get(name, 0) for name in labels]
        draw_simple_bar_chart(
            output_path,
            labels,
            values,
            [(44, 160, 44), (214, 39, 40), (255, 127, 14), (127, 127, 127)],
        )
        return

    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    statuses = ["completed", "failed", "mismatched", "missing"]
    counts = [status_counts.get(name, 0) for name in statuses]
    colors = ["#2ca02c", "#d62728", "#ff7f0e", "#7f7f7f"]
    axes[0].bar(statuses, counts, color=colors)
    axes[0].set_title("Canonical grid status counts")
    axes[0].set_ylabel("runs")
    axes[0].grid(axis="y", linestyle="--", alpha=0.3)

    error_names = [name for name, _ in top_errors]
    error_vals = [value for _, value in top_errors]
    if error_names:
        axes[1].barh(error_names, error_vals, color="#4c78a8")
        axes[1].invert_yaxis()
    axes[1].set_title("Top failure and mismatch signatures")
    axes[1].set_xlabel("count")
    axes[1].grid(axis="x", linestyle="--", alpha=0.3)

    fig.tight_layout()
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def build_claims_ledger(manifest_summary, control_summary, control_rows, omission_report, searched_paths):
    status_counts = manifest_summary.get("status_counts", {})
    missing_runs = int((manifest_summary.get("missing_run_accounting") or {}).get("missing_runs", 0) or 0)
    expected_total = int((manifest_summary.get("formal_benchmark_spec") or {}).get("expected_total", 0) or 0)
    gold_rows = sum(1 for row in control_rows if normalize_bool(row.get("gold_tier")))
    rows_with_metrics = sum(1 for row in control_rows if maybe_number(row.get("primary_metric_value")) is not None)
    ledger = [
        {
            "claim_id": "benchmark_accounting",
            "statement": f"The reconciled canonical benchmark contains {expected_total} expected DistilBERT LoRA runs across ag_news, emotion, and SST-2.",
            "status": "confirmatory",
            "evidence": {
                "source": "canonical_grid_summary.json",
                "expected_total": expected_total,
                "formula": (manifest_summary.get("formal_benchmark_spec") or {}).get("expected_total_formula", ""),
            },
        },
        {
            "claim_id": "benchmark_recoverability",
            "statement": f"All {expected_total} canonical runs are currently classified as recoverable, but 0 are completed; the benchmark is audit-complete rather than experiment-complete.",
            "status": "confirmatory",
            "evidence": {
                "recoverability_counts": manifest_summary.get("recoverability_counts", {}),
                "status_counts": status_counts,
            },
        },
        {
            "claim_id": "comparative_control_suite",
            "statement": "The SST-2 control slice supports a comparative conclusion among full fine-tuning, LoRA-r4, adapters, and prefix tuning under the canonical protocol.",
            "status": "unsupported",
            "evidence": {
                "comparative_framing_supported": bool(omission_report.get("comparative_framing_supported", False)),
                "gold_tier_rows": gold_rows,
                "rows_with_primary_metric": rows_with_metrics,
                "control_row_count": len(control_rows),
            },
        },
        {
            "claim_id": "sst2_uncertainty",
            "statement": "Seed-level uncertainty can be quantified for the canonical SST-2 control slice.",
            "status": "unsupported" if rows_with_metrics == 0 else "confirmatory",
            "evidence": {
                "rows_with_primary_metric": rows_with_metrics,
                "metric_keys_discovered": control_summary.get("metric_keys_discovered", []),
            },
        },
        {
            "claim_id": "benchmark_conditional_scope",
            "statement": "Any remaining paper claims should be narrowed to benchmark-conditional descriptive statements about audit status, provenance gaps, and recoverability rather than performance superiority.",
            "status": "descriptive",
            "evidence": {
                "failed_runs": status_counts.get("failed", 0),
                "mismatched_runs": status_counts.get("mismatched", 0),
                "missing_runs": missing_runs,
            },
        },
        {
            "claim_id": "backbone_labeling",
            "statement": "Figures and captions should refer to DistilBERT, not RoBERTa, for the reconciled benchmark evidence package.",
            "status": "confirmatory",
            "evidence": {
                "canonical_backbone": (manifest_summary.get("formal_benchmark_spec") or {}).get("backbone", ""),
                "searched_metadata_paths": searched_paths,
            },
        },
        {
            "claim_id": "mechanistic_or_taskwise_figures",
            "statement": "Non-canonical mechanistic or task-wise result figures should be removed or relabeled as non-canonical diagnostics.",
            "status": "descriptive",
            "evidence": {
                "reason": "Current evidence package is audit-native and does not include canonical mechanistic/task-wise result support.",
                "control_comparative_supported": bool(omission_report.get("comparative_framing_supported", False)),
            },
        },
    ]
    return ledger


def scan_manuscript_metadata(project_root):
    patterns = ("*figure*", "*caption*", "*manuscript*", "*.md", "*.tex")
    candidates = []
    for pattern in patterns:
        candidates.extend(project_root.rglob(pattern))
    unique = []
    seen = set()
    for path in candidates:
        if not path.is_file():
            continue
        if ".git" in path.parts:
            continue
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(path)
    hits = []
    keywords = ("DistilBERT", "RoBERTa", "figure", "caption", "mechanistic", "task-wise", "task wise", "claim")
    for path in unique:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        text_lower = text.lower()
        matched = [kw for kw in keywords if kw.lower() in text_lower]
        if matched:
            hits.append({"path": str(path.resolve()), "keywords": matched[:6]})
    return hits[:50]


def build_caption_package(manifest_summary, control_summary, manuscript_hits):
    canonical_backbone = (manifest_summary.get("formal_benchmark_spec") or {}).get("backbone", "distilbert-base-uncased")
    expected_total = (manifest_summary.get("formal_benchmark_spec") or {}).get("expected_total", 0)
    status_counts = manifest_summary.get("status_counts", {})
    return {
        "canonical_backbone_label": canonical_backbone,
        "caption_guidance": {
            "figure_sst2_control_uncertainty": (
                "SST-2 control-slice evidence under the reconciled canonical protocol. "
                "No gold-tier seed-level metrics were recoverable for full fine-tuning, LoRA-r4, adapters, or prefix tuning, "
                "so the panel reports audited row status rather than comparative uncertainty intervals."
            ),
            "figure_audit_status_breakdown": (
                f"Status accounting for the {expected_total}-run canonical DistilBERT benchmark grid. "
                f"Completed={status_counts.get('completed', 0)}, failed={status_counts.get('failed', 0)}, "
                f"mismatched={status_counts.get('mismatched', 0)}, missing={status_counts.get('missing', 0)}. "
                "Right panel summarizes the dominant recoverable failure signatures."
            ),
        },
        "rewrite_rules": [
            {
                "if_caption_mentions": "RoBERTa",
                "action": f"Replace with '{canonical_backbone}' unless the figure is explicitly marked non-canonical legacy analysis.",
            },
            {
                "if_figure_type": "mechanistic",
                "action": "Remove from the main paper or relabel as non-canonical diagnostic.",
            },
            {
                "if_figure_type": "task-wise result comparison",
                "action": "Keep only if the figure is limited to the reconciled canonical benchmark; otherwise move to appendix as descriptive audit context.",
            },
        ],
        "manuscript_metadata_hits": manuscript_hits,
        "control_summary_excerpt": {
            "row_count": control_summary.get("row_count", 0),
            "primary_metric": control_summary.get("primary_metric"),
            "comparative_framing_supported": control_summary.get("comparative_framing_supported"),
        },
    }


def build_revision_notes(accounting_csv, provenance_csv, fig_uncertainty, fig_breakdown, claims_json, caption_json):
    return "\n".join(
        [
            "# Revision notes",
            "",
            "Insert the benchmark accounting table in the methods or audit section as the primary protocol-status summary.",
            f"- Source file: {accounting_csv.name}",
            "",
            "Insert the provenance tiers table adjacent to the SST-2 control discussion to separate confirmatory evidence from diagnostic-only rows.",
            f"- Source file: {provenance_csv.name}",
            "",
            "Use the audit-status figure as the main benchmark evidence figure.",
            f"- Figure file: {fig_breakdown.name}",
            "",
            "Use the SST-2 uncertainty figure only as a guardrail panel for the comparative slice.",
            f"- Figure file: {fig_uncertainty.name}",
            "- Current output explicitly reports that no gold-tier seed metrics are available; keep that wording in the caption.",
            "",
            "Rewrite the claims section against the claims ledger and remove unsupported comparative statements.",
            f"- Ledger file: {claims_json.name}",
            "",
            "Apply caption and labeling fixes from the caption package before final manuscript export.",
            f"- Caption package: {caption_json.name}",
            "- Backbone labeling should be DistilBERT for canonical evidence; relabel or remove RoBERTa references unless they are clearly marked non-canonical.",
            "- Non-canonical mechanistic or task-wise figures should be removed from the main paper or relabeled as diagnostics.",
            "",
        ]
    )


def main():
    safe_print("Starting benchmark synthesis analysis...")
    paths = derive_paths()
    task_dir = paths["task_dir"]
    task01_dir = paths["task01_dir"]
    task02_dir = paths["task02_dir"]

    manifest_path = task01_dir / "canonical_grid_manifest.csv"
    manifest_summary_path = task01_dir / "canonical_grid_summary.json"
    error_modes_path = task01_dir / "error_modes.csv"
    control_path = task02_dir / "sst2_control_slice.csv"
    control_summary_path = task02_dir / "sst2_control_summary.json"
    gold_path = task02_dir / "gold_tier_rows.csv"
    omission_path = task02_dir / "comparative_omission_report.json"

    required_paths = [
        manifest_path,
        manifest_summary_path,
        error_modes_path,
        control_path,
        control_summary_path,
        gold_path,
        omission_path,
    ]
    missing_inputs = [str(path) for path in required_paths if not path.exists()]
    if missing_inputs:
        raise FileNotFoundError(f"Missing required input artifacts: {missing_inputs}")

    safe_print("Loading audit and control artifacts...")
    manifest_rows, manifest_fields = read_csv_rows(manifest_path)
    error_mode_rows, error_mode_fields = read_csv_rows(error_modes_path)
    control_rows, control_fields = read_csv_rows(control_path)
    gold_rows, gold_fields = read_csv_rows(gold_path)
    manifest_summary = read_json(manifest_summary_path)
    control_summary = read_json(control_summary_path)
    omission_report = read_json(omission_path)

    safe_print("Inspecting schemas and discovering metric columns...")
    metric_columns = choose_metric_columns(control_fields, control_rows)
    manifest_overview = summarize_manifest(manifest_rows)

    safe_print("Building benchmark accounting table...")
    benchmark_accounting_rows = build_benchmark_accounting(manifest_rows, manifest_summary)
    accounting_path = task_dir / "table_benchmark_accounting.csv"
    accounting_fields = [
        "scope",
        "group",
        "expected_runs",
        "completed_runs",
        "failed_runs",
        "mismatched_runs",
        "missing_runs",
        "recoverable_runs",
        "completion_rate",
    ]
    write_csv(accounting_path, benchmark_accounting_rows, accounting_fields)

    safe_print("Building provenance tiers table...")
    provenance_rows = build_provenance_tiers(control_rows, gold_rows, omission_report, control_summary)
    provenance_path = task_dir / "table_provenance_tiers.csv"
    provenance_fields = [
        "method",
        "target_rows",
        "observed_rows",
        "gold_tier_rows",
        "diagnostic_only_rows",
        "rows_with_primary_metric",
        "status_completed",
        "status_failed",
        "status_mismatched",
        "status_missing",
        "canonical_failed",
        "canonical_mismatched",
        "canonical_missing",
        "recoverable_rows",
        "top_omission_reason",
        "comparative_supported",
        "omission_note",
        "tier",
        "definition",
        "rows",
        "claim_scope",
    ]
    write_csv(provenance_path, provenance_rows, provenance_fields)

    safe_print("Generating figures...")
    uncertainty_payload = build_uncertainty_payload(control_rows, metric_columns)
    uncertainty_path = task_dir / "figure_sst2_control_uncertainty.png"
    plot_uncertainty_figure(uncertainty_path, uncertainty_payload, control_rows, control_summary)

    audit_breakdown_path = task_dir / "figure_audit_status_breakdown.png"
    plot_audit_status_breakdown(audit_breakdown_path, manifest_rows, error_mode_rows)

    safe_print("Scanning manuscript metadata for caption and figure guardrails...")
    manuscript_hits = scan_manuscript_metadata(paths["project_root"])
    caption_package = build_caption_package(manifest_summary, control_summary, manuscript_hits)
    caption_path = task_dir / "figure_caption_package.json"
    write_json(caption_path, caption_package)

    safe_print("Writing claims ledger and revision notes...")
    claims_ledger = build_claims_ledger(manifest_summary, control_summary, control_rows, omission_report, manuscript_hits)
    claims_path = task_dir / "claims_ledger.json"
    write_json(claims_path, claims_ledger)

    revision_notes_path = task_dir / "revision_notes.md"
    revision_notes_path.write_text(
        build_revision_notes(
            accounting_path,
            provenance_path,
            uncertainty_path,
            audit_breakdown_path,
            claims_path,
            caption_path,
        ),
        encoding="utf-8",
    )

    results = {
        "status": "ok",
        "project_root": str(paths["project_root"]),
        "inputs": {
            "manifest": str(manifest_path),
            "manifest_summary": str(manifest_summary_path),
            "error_modes": str(error_modes_path),
            "control_slice": str(control_path),
            "control_summary": str(control_summary_path),
            "gold_tier_rows": str(gold_path),
            "comparative_omission_report": str(omission_path),
        },
        "schemas": {
            "manifest_columns": manifest_fields,
            "error_mode_columns": error_mode_fields,
            "control_columns": control_fields,
            "gold_columns": gold_fields,
            "discovered_metric_columns": metric_columns,
        },
        "summary": {
            "manifest_status_counts": manifest_overview["status_counts"],
            "manifest_recoverability_counts": manifest_overview["recoverability_counts"],
            "manifest_error_mode_counts": manifest_overview["error_mode_counts"],
            "control_row_count": len(control_rows),
            "gold_tier_row_count": len(gold_rows),
            "rows_with_primary_metric": sum(1 for row in control_rows if maybe_number(row.get("primary_metric_value")) is not None),
            "comparative_framing_supported": bool(control_summary.get("comparative_framing_supported", False)),
            "uncertainty_metric_column": uncertainty_payload.get("metric_column"),
        },
        "outputs": {
            "table_benchmark_accounting_csv": str(accounting_path),
            "table_provenance_tiers_csv": str(provenance_path),
            "figure_sst2_control_uncertainty_png": str(uncertainty_path),
            "figure_audit_status_breakdown_png": str(audit_breakdown_path),
            "claims_ledger_json": str(claims_path),
            "figure_caption_package_json": str(caption_path),
            "revision_notes_md": str(revision_notes_path),
        },
    }
    results_path = task_dir / "results.json"
    write_json(results_path, results)
    safe_print(f"Wrote outputs to {task_dir}")
    safe_print("Analysis complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        safe_print(traceback.format_exc(), file=sys.stderr)
        sys.exit(1)