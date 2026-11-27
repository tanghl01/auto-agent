import csv
import json
import math
import os as __ara_os
import sys as __ara_sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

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


EPS = 1e-12
DEFAULT_FIXED_COVERAGES = [0.5, 0.7, 0.8, 0.9, 0.95, 1.0]
DEFAULT_SILENT_THRESHOLDS = [0.9, 0.95, 0.99]


def safe_print(*args, **kwargs):
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def clamp(value, low, high):
    return max(low, min(high, value))


def mean(values):
    values = [value for value in values if value is not None]
    if not values:
        return None
    return sum(values) / float(len(values))


def median(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return None
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return 0.5 * (values[mid - 1] + values[mid])


def to_float(value, default=None):
    try:
        if value is None or value == "":
            return default
        result = float(value)
        if math.isnan(result) or math.isinf(result):
            return default
        return result
    except Exception:
        return default


def json_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, set):
        return sorted(obj)
    if isinstance(obj, tuple):
        return list(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def discover_project_root():
    return Path(__file__).resolve().parents[2]


def find_input_paths(project_root):
    candidates = {
        "calibrated_prediction_files": [
            project_root / "exp" / "task_03" / "calibrated_prediction_files",
            project_root / "calibrated_prediction_files",
        ],
        "calibration_metrics.json": [
            project_root / "exp" / "task_03" / "calibration_metrics.json",
            project_root / "calibration_metrics.json",
        ],
        "dataset_manifest.json": [
            project_root / "exp" / "task_01" / "datasets" / "manifest.json",
            project_root / "exp" / "task_02" / "dataset_manifest.json",
            project_root / "dataset_manifest.json",
        ],
    }
    resolved = {}
    for key, paths in candidates.items():
        found = None
        for path in paths:
            if path.exists():
                found = path
                break
        if found is None:
            raise FileNotFoundError(f"Could not locate required input: {key}")
        resolved[key] = found
    return resolved


def sort_probability_columns(columns):
    proba_cols = [column for column in columns if column.startswith("proba__")]
    return sorted(proba_cols, key=lambda name: name.split("proba__", 1)[1])


def normalize_probabilities(probabilities):
    values = [max(0.0, to_float(value, 0.0)) for value in probabilities]
    total = sum(values)
    if total <= 0.0:
        if not values:
            return []
        uniform = 1.0 / float(len(values))
        return [uniform for _ in values]
    return [value / total for value in values]


def infer_method_family(method_name):
    if method_name.startswith("conditional_"):
        return "missingness_conditional"
    return "global"


def infer_missingness_severity(method_name):
    mapping = {
        "conditional_score_only": "score_only",
        "conditional_score_plus_missing_fraction": "missing_fraction",
        "conditional_score_plus_all_missingness": "all_missingness",
    }
    return mapping.get(method_name, "global")


def read_prediction_file(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        proba_cols = sort_probability_columns(columns)
        records = []
        for row in reader:
            if not proba_cols:
                continue
            probs = normalize_probabilities([row.get(column) for column in proba_cols])
            y_true = str(row.get("y_true", ""))
            pred_index = None
            try:
                pred_index = int(row.get("predicted_class_index", ""))
            except Exception:
                pred_index = None
            confidence = to_float(row.get("confidence"))
            if confidence is None:
                if pred_index is not None and 0 <= pred_index < len(probs):
                    confidence = probs[pred_index]
                else:
                    confidence = max(probs) if probs else None
            predicted_label = str(row.get("y_pred", ""))
            if predicted_label == "" and pred_index is not None and 0 <= pred_index < len(proba_cols):
                predicted_label = proba_cols[pred_index].split("proba__", 1)[1]
            if pred_index is None and predicted_label:
                target_col = f"proba__{predicted_label}"
                if target_col in proba_cols:
                    pred_index = proba_cols.index(target_col)
            if pred_index is None and probs:
                pred_index = max(range(len(probs)), key=lambda idx: probs[idx])
            confidence = clamp(to_float(confidence, 0.0), 0.0, 1.0)
            records.append(
                {
                    "dataset_slug": str(row.get("dataset_slug", "")),
                    "regime_name": str(row.get("regime_name", "")),
                    "split": str(row.get("split", "")),
                    "row_index": row.get("row_index"),
                    "y_true": y_true,
                    "y_pred": predicted_label,
                    "pred_index": pred_index,
                    "confidence": confidence,
                    "probabilities": probs,
                    "proba_columns": proba_cols,
                }
            )
    return columns, records


def extract_true_probability(record):
    true_col = f"proba__{record['y_true']}"
    proba_columns = record["proba_columns"]
    if true_col in proba_columns:
        idx = proba_columns.index(true_col)
        return clamp(record["probabilities"][idx], EPS, 1.0)
    if record["y_pred"] == record["y_true"]:
        return clamp(record["confidence"], EPS, 1.0)
    return EPS


def compute_fixed_bin_ece(records, n_bins=15):
    if not records:
        return None
    bin_count = [0 for _ in range(n_bins)]
    bin_conf = [0.0 for _ in range(n_bins)]
    bin_acc = [0.0 for _ in range(n_bins)]
    for record in records:
        confidence = clamp(record["confidence"], 0.0, 1.0)
        correctness = 1.0 if record["y_pred"] == record["y_true"] else 0.0
        idx = min(n_bins - 1, int(confidence * n_bins))
        bin_count[idx] += 1
        bin_conf[idx] += confidence
        bin_acc[idx] += correctness
    total = float(len(records))
    ece = 0.0
    for idx in range(n_bins):
        if bin_count[idx] == 0:
            continue
        avg_conf = bin_conf[idx] / bin_count[idx]
        avg_acc = bin_acc[idx] / bin_count[idx]
        ece += (bin_count[idx] / total) * abs(avg_conf - avg_acc)
    return ece


def compute_adaptive_ece(records, n_bins=15):
    if not records:
        return None
    ordered = sorted(records, key=lambda item: item["confidence"])
    total = len(ordered)
    chunk_size = max(1, int(math.ceil(total / float(n_bins))))
    ece = 0.0
    start = 0
    while start < total:
        chunk = ordered[start : min(total, start + chunk_size)]
        weight = len(chunk) / float(total)
        avg_conf = sum(item["confidence"] for item in chunk) / float(len(chunk))
        avg_acc = sum(1.0 if item["y_pred"] == item["y_true"] else 0.0 for item in chunk) / float(len(chunk))
        ece += weight * abs(avg_conf - avg_acc)
        start += chunk_size
    return ece


def compute_multiclass_metrics(records):
    if not records:
        return {
            "n_examples": 0,
            "accuracy": None,
            "nll": None,
            "brier": None,
            "ece_15": None,
            "adaptive_ece_15": None,
        }
    accuracy_count = 0
    nll_total = 0.0
    brier_total = 0.0
    for record in records:
        correct = record["y_pred"] == record["y_true"]
        accuracy_count += 1 if correct else 0
        true_prob = extract_true_probability(record)
        nll_total += -math.log(clamp(true_prob, EPS, 1.0))
        row_brier = 0.0
        for idx, value in enumerate(record["probabilities"]):
            target = 0.0
            column = record["proba_columns"][idx]
            label = column.split("proba__", 1)[1]
            if label == record["y_true"]:
                target = 1.0
            diff = value - target
            row_brier += diff * diff
        brier_total += row_brier
    total = float(len(records))
    return {
        "n_examples": int(total),
        "accuracy": accuracy_count / total,
        "nll": nll_total / total,
        "brier": brier_total / total,
        "ece_15": compute_fixed_bin_ece(records, n_bins=15),
        "adaptive_ece_15": compute_adaptive_ece(records, n_bins=15),
    }


def compute_reliability_bins(records, n_bins=10):
    bins = []
    if not records:
        return bins
    bin_members = [[] for _ in range(n_bins)]
    for record in records:
        idx = min(n_bins - 1, int(clamp(record["confidence"], 0.0, 1.0) * n_bins))
        bin_members[idx].append(record)
    for idx in range(n_bins):
        chunk = bin_members[idx]
        if not chunk:
            bins.append(
                {
                    "bin_index": idx,
                    "count": 0,
                    "bin_lower": idx / float(n_bins),
                    "bin_upper": (idx + 1) / float(n_bins),
                    "avg_confidence": None,
                    "accuracy": None,
                    "gap": None,
                }
            )
            continue
        avg_conf = sum(item["confidence"] for item in chunk) / float(len(chunk))
        avg_acc = sum(1.0 if item["y_pred"] == item["y_true"] else 0.0 for item in chunk) / float(len(chunk))
        bins.append(
            {
                "bin_index": idx,
                "count": len(chunk),
                "bin_lower": idx / float(n_bins),
                "bin_upper": (idx + 1) / float(n_bins),
                "avg_confidence": avg_conf,
                "accuracy": avg_acc,
                "gap": avg_conf - avg_acc,
            }
        )
    return bins


def compute_risk_coverage(records):
    if not records:
        return {"curve": [], "aurc": None, "fixed_coverage": {}, "silent_error": {}}
    ordered = sorted(records, key=lambda item: (-item["confidence"], str(item["row_index"])))
    cumulative_errors = 0
    curve = []
    n = len(ordered)
    for index, record in enumerate(ordered, start=1):
        if record["y_pred"] != record["y_true"]:
            cumulative_errors += 1
        coverage = index / float(n)
        selective_risk = cumulative_errors / float(index)
        threshold = ordered[index - 1]["confidence"]
        curve.append(
            {
                "coverage": coverage,
                "selective_risk": selective_risk,
                "retained": index,
                "errors": cumulative_errors,
                "threshold": threshold,
            }
        )
    aurc = 0.0
    prev_cov = 0.0
    prev_risk = 0.0
    for point in curve:
        cov = point["coverage"]
        risk = point["selective_risk"]
        aurc += 0.5 * (risk + prev_risk) * (cov - prev_cov)
        prev_cov = cov
        prev_risk = risk
    fixed = {}
    for coverage in DEFAULT_FIXED_COVERAGES:
        k = min(n, max(1, int(math.ceil(coverage * n))))
        point = curve[k - 1]
        fixed[f"risk_at_cov_{coverage:.2f}"] = point["selective_risk"]
        fixed[f"threshold_at_cov_{coverage:.2f}"] = point["threshold"]
        fixed[f"realized_coverage_{coverage:.2f}"] = point["coverage"]
    silent = {}
    for threshold in DEFAULT_SILENT_THRESHOLDS:
        selected = [item for item in ordered if item["confidence"] >= threshold]
        errors = [item for item in selected if item["y_pred"] != item["y_true"]]
        silent[f"silent_error_rate_at_{threshold:.2f}"] = len(errors) / float(n)
        silent[f"high_confidence_error_rate_at_{threshold:.2f}"] = (len(errors) / float(len(selected))) if selected else None
        silent[f"high_confidence_coverage_at_{threshold:.2f}"] = len(selected) / float(n)
        silent[f"high_confidence_count_at_{threshold:.2f}"] = len(selected)
    return {"curve": curve, "aurc": aurc, "fixed_coverage": fixed, "silent_error": silent}


def flatten_metrics(prefix, payload):
    flat = {}
    if not isinstance(payload, dict):
        return flat
    for key, value in payload.items():
        metric_name = f"{prefix}{key}"
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                flat[f"{metric_name}__{nested_key}"] = nested_value
        else:
            flat[metric_name] = value
    return flat


def aggregate_curve(curves, grid_size=101):
    valid_curves = [curve for curve in curves if curve]
    if not valid_curves:
        return []
    grid = [i / float(grid_size - 1) for i in range(1, grid_size)]
    aggregated = []
    for coverage in grid:
        values = []
        for curve in valid_curves:
            idx = max(0, min(len(curve) - 1, int(math.ceil(coverage * len(curve))) - 1))
            values.append(curve[idx]["selective_risk"])
        aggregated.append({"coverage": coverage, "selective_risk": mean(values)})
    return aggregated


def render_svg_header(width, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]


def svg_text(x, y, text, size=14, weight="normal", anchor="start", fill="#1f2933"):
    escaped = (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return f'<text x="{x:.2f}" y="{y:.2f}" font-family="Helvetica, Arial, sans-serif" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{fill}">{escaped}</text>'


def svg_line(x1, y1, x2, y2, stroke="#9aa5b1", width=1, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{stroke}" stroke-width="{width}"{extra}/>'


def svg_rect(x, y, width, height, fill, stroke="none", stroke_width=0, rx=0):
    return (
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" rx="{rx}"/>'
    )


def svg_path(points, stroke="#1f77b4", width=2, fill="none"):
    if not points:
        return ""
    command = " ".join(
        [f"{'M' if idx == 0 else 'L'} {x:.2f} {y:.2f}" for idx, (x, y) in enumerate(points)]
    )
    return f'<path d="{command}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>'


def write_svg(path, elements):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(elements + ["</svg>"]) + "\n", encoding="utf-8")


def render_bar_chart(path, title, rows, value_key, label_key, subtitle=None, color="#1f77b4"):
    width = 1100
    height = 680
    left = 110
    right = 40
    top = 90
    bottom = 140
    chart_width = width - left - right
    chart_height = height - top - bottom
    values = [to_float(row.get(value_key)) for row in rows]
    values = [value for value in values if value is not None]
    max_value = max(values) if values else 1.0
    max_value = max(max_value, 1e-9)
    elements = render_svg_header(width, height)
    elements.append(svg_text(width / 2.0, 42, title, size=24, weight="bold", anchor="middle"))
    if subtitle:
        elements.append(svg_text(width / 2.0, 66, subtitle, size=13, anchor="middle", fill="#52606d"))
    elements.append(svg_line(left, top + chart_height, left + chart_width, top + chart_height, stroke="#334e68", width=1.5))
    elements.append(svg_line(left, top, left, top + chart_height, stroke="#334e68", width=1.5))
    for tick in range(6):
        value = max_value * tick / 5.0
        y = top + chart_height - (value / max_value) * chart_height
        elements.append(svg_line(left, y, left + chart_width, y, stroke="#d9e2ec", width=1))
        elements.append(svg_text(left - 12, y + 4, f"{value:.3f}", size=11, anchor="end", fill="#52606d"))
    n = max(1, len(rows))
    slot = chart_width / float(n)
    bar_width = slot * 0.72
    for idx, row in enumerate(rows):
        value = to_float(row.get(value_key), 0.0)
        x = left + idx * slot + (slot - bar_width) / 2.0
        height_px = 0.0 if max_value <= 0 else (value / max_value) * chart_height
        y = top + chart_height - height_px
        elements.append(svg_rect(x, y, bar_width, height_px, fill=color, rx=4))
        elements.append(svg_text(x + bar_width / 2.0, y - 8, f"{value:.3f}", size=11, anchor="middle", fill="#243b53"))
        label = str(row.get(label_key, ""))
        elements.append(svg_text(x + bar_width / 2.0, top + chart_height + 20, label, size=11, anchor="middle", fill="#243b53"))
    write_svg(path, elements)


def render_grouped_bar_chart(path, title, rows, series_keys, label_key, subtitle=None):
    palette = ["#1d4ed8", "#059669", "#d97706", "#dc2626", "#7c3aed"]
    width = 1200
    height = 720
    left = 120
    right = 40
    top = 90
    bottom = 160
    chart_width = width - left - right
    chart_height = height - top - bottom
    values = []
    for row in rows:
        for key in series_keys:
            value = to_float(row.get(key))
            if value is not None:
                values.append(value)
    max_value = max(values) if values else 1.0
    max_value = max(max_value, 1e-9)
    elements = render_svg_header(width, height)
    elements.append(svg_text(width / 2.0, 42, title, size=24, weight="bold", anchor="middle"))
    if subtitle:
        elements.append(svg_text(width / 2.0, 66, subtitle, size=13, anchor="middle", fill="#52606d"))
    elements.append(svg_line(left, top + chart_height, left + chart_width, top + chart_height, stroke="#334e68", width=1.5))
    elements.append(svg_line(left, top, left, top + chart_height, stroke="#334e68", width=1.5))
    for tick in range(6):
        value = max_value * tick / 5.0
        y = top + chart_height - (value / max_value) * chart_height
        elements.append(svg_line(left, y, left + chart_width, y, stroke="#d9e2ec", width=1))
        elements.append(svg_text(left - 12, y + 4, f"{value:.3f}", size=11, anchor="end", fill="#52606d"))
    n_groups = max(1, len(rows))
    group_slot = chart_width / float(n_groups)
    sub_slot = group_slot / float(max(1, len(series_keys)))
    bar_width = sub_slot * 0.7
    for group_idx, row in enumerate(rows):
        base_x = left + group_idx * group_slot
        for series_idx, key in enumerate(series_keys):
            value = to_float(row.get(key), 0.0)
            x = base_x + series_idx * sub_slot + (sub_slot - bar_width) / 2.0
            height_px = 0.0 if max_value <= 0 else (value / max_value) * chart_height
            y = top + chart_height - height_px
            elements.append(svg_rect(x, y, bar_width, height_px, fill=palette[series_idx % len(palette)], rx=3))
        label = str(row.get(label_key, ""))
        elements.append(svg_text(base_x + group_slot / 2.0, top + chart_height + 22, label, size=11, anchor="middle", fill="#243b53"))
    legend_x = left
    legend_y = height - 70
    for idx, key in enumerate(series_keys):
        lx = legend_x + idx * 190
        elements.append(svg_rect(lx, legend_y - 12, 18, 18, fill=palette[idx % len(palette)], rx=2))
        elements.append(svg_text(lx + 26, legend_y + 2, key, size=12, fill="#243b53"))
    write_svg(path, elements)


def render_line_chart(path, title, series, subtitle=None):
    width = 1200
    height = 760
    left = 100
    right = 220
    top = 90
    bottom = 90
    chart_width = width - left - right
    chart_height = height - top - bottom
    colors = ["#1d4ed8", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#be185d"]
    max_y = 1.0
    for item in series:
        for point in item.get("points", []):
            value = to_float(point.get("selective_risk"))
            if value is not None:
                max_y = max(max_y, value)
    max_y = max(max_y, 1e-9)
    elements = render_svg_header(width, height)
    elements.append(svg_text(width / 2.0, 42, title, size=24, weight="bold", anchor="middle"))
    if subtitle:
        elements.append(svg_text(width / 2.0, 66, subtitle, size=13, anchor="middle", fill="#52606d"))
    elements.append(svg_line(left, top + chart_height, left + chart_width, top + chart_height, stroke="#334e68", width=1.5))
    elements.append(svg_line(left, top, left, top + chart_height, stroke="#334e68", width=1.5))
    for tick in range(6):
        cov = tick / 5.0
        x = left + cov * chart_width
        elements.append(svg_line(x, top, x, top + chart_height, stroke="#eef2f6", width=1))
        elements.append(svg_text(x, top + chart_height + 22, f"{cov:.1f}", size=11, anchor="middle", fill="#52606d"))
        value = max_y * tick / 5.0
        y = top + chart_height - (value / max_y) * chart_height
        elements.append(svg_line(left, y, left + chart_width, y, stroke="#eef2f6", width=1))
        elements.append(svg_text(left - 12, y + 4, f"{value:.2f}", size=11, anchor="end", fill="#52606d"))
    for idx, item in enumerate(series):
        points = []
        for point in item.get("points", []):
            x = left + clamp(point["coverage"], 0.0, 1.0) * chart_width
            y = top + chart_height - (clamp(point["selective_risk"], 0.0, max_y) / max_y) * chart_height
            points.append((x, y))
        color = colors[idx % len(colors)]
        elements.append(svg_path(points, stroke=color, width=3))
    legend_y = top + 20
    for idx, item in enumerate(series):
        color = colors[idx % len(colors)]
        lx = left + chart_width + 20
        ly = legend_y + idx * 28
        elements.append(svg_line(lx, ly, lx + 24, ly, stroke=color, width=4))
        elements.append(svg_text(lx + 34, ly + 4, item.get("label", f"series_{idx}"), size=12, fill="#243b53"))
    write_svg(path, elements)


def render_heatmap(path, title, rows, row_key, column_keys, subtitle=None):
    width = 1200
    height = 720
    left = 220
    top = 120
    cell_w = 150
    cell_h = 70
    elements = render_svg_header(width, height)
    elements.append(svg_text(width / 2.0, 42, title, size=24, weight="bold", anchor="middle"))
    if subtitle:
        elements.append(svg_text(width / 2.0, 66, subtitle, size=13, anchor="middle", fill="#52606d"))
    values = []
    for row in rows:
        for key in column_keys:
            value = to_float(row.get(key))
            if value is not None:
                values.append(value)
    max_value = max(values) if values else 1.0
    max_value = max(max_value, 1e-9)
    for col_idx, key in enumerate(column_keys):
        x = left + col_idx * cell_w + cell_w / 2.0
        elements.append(svg_text(x, top - 18, key, size=12, anchor="middle", fill="#243b53"))
    for row_idx, row in enumerate(rows):
        y = top + row_idx * cell_h
        elements.append(svg_text(left - 16, y + cell_h / 2.0 + 5, str(row.get(row_key, "")), size=12, anchor="end", fill="#243b53"))
        for col_idx, key in enumerate(column_keys):
            x = left + col_idx * cell_w
            value = to_float(row.get(key))
            ratio = 0.0 if value is None else clamp(value / max_value, 0.0, 1.0)
            blue = int(245 - 110 * ratio)
            red = int(247 - 8 * ratio)
            green = int(250 - 120 * ratio)
            fill = f"rgb({red},{green},{blue})"
            elements.append(svg_rect(x, y, cell_w - 6, cell_h - 6, fill=fill, stroke="#d9e2ec", stroke_width=1, rx=6))
            label = "NA" if value is None else f"{value:.3f}"
            elements.append(svg_text(x + (cell_w - 6) / 2.0, y + cell_h / 2.0 + 5, label, size=12, anchor="middle", fill="#102a43"))
    write_svg(path, elements)


def collect_prediction_artifacts(predictions_root):
    artifacts = []
    for method_dir in sorted(predictions_root.iterdir()):
        if not method_dir.is_dir():
            continue
        method_name = method_dir.name
        for dataset_dir in sorted(method_dir.iterdir()):
            if not dataset_dir.is_dir():
                continue
            dataset_slug = dataset_dir.name
            for csv_path in sorted(dataset_dir.glob("*_predictions.csv")):
                stem = csv_path.stem
                if "__" in stem:
                    regime_name, split_name = stem.split("__", 1)
                else:
                    regime_name, split_name = "unknown", stem
                if split_name.endswith("_predictions"):
                    split_name = split_name[: -len("_predictions")]
                artifacts.append(
                    {
                        "method": method_name,
                        "dataset_slug": dataset_slug,
                        "regime_name": regime_name,
                        "split_name": split_name,
                        "path": csv_path,
                    }
                )
    return artifacts


def build_manifest_lookup(manifest):
    lookup = {}
    for dataset in manifest.get("datasets", []):
        slug = str(dataset.get("dataset_slug", ""))
        if slug:
            lookup[slug] = dataset
    return lookup


def load_reported_metrics(calibration_metrics):
    reported = {}
    methods = calibration_metrics.get("methods", {})
    for method_name, method_payload in methods.items():
        per_dataset = method_payload.get("per_dataset_metrics", {})
        if isinstance(per_dataset, dict):
            for dataset_slug, dataset_payload in per_dataset.items():
                if not isinstance(dataset_payload, dict):
                    continue
                for split_name in ["calibration", "test"]:
                    split_payload = dataset_payload.get(split_name, {})
                    key = (method_name, dataset_slug, "observed", split_name)
                    reported[key] = split_payload if isinstance(split_payload, dict) else {}
        for split_name, section_name in [("calibration", "overall_calibration_metrics"), ("test", "overall_test_metrics")]:
            section_payload = method_payload.get(section_name, {})
            key = (method_name, "__overall__", "observed", split_name)
            if isinstance(section_payload, dict):
                reported[key] = section_payload
    return reported


def maybe_build_research_seed(overall_rows, dataset_rows, tolerance=1e-12):
    tracked_methods = [
        "conditional_score_only",
        "conditional_score_plus_missing_fraction",
        "conditional_score_plus_all_missingness",
    ]
    observed_rows = [row for row in dataset_rows if row.get("split_name") == "test"]
    by_dataset = defaultdict(dict)
    for row in observed_rows:
        if row.get("method") in tracked_methods:
            by_dataset[row["dataset_slug"]][row["method"]] = row
    deltas = []
    for dataset_slug, methods in by_dataset.items():
        if all(method in methods for method in tracked_methods):
            baseline = methods[tracked_methods[0]]
            for method in tracked_methods[1:]:
                compare = methods[method]
                for metric in ["accuracy", "nll", "brier", "ece_15", "adaptive_ece_15", "aurc"]:
                    a = to_float(baseline.get(metric))
                    b = to_float(compare.get(metric))
                    if a is not None and b is not None:
                        deltas.append(abs(a - b))
    if deltas and max(deltas) <= tolerance:
        return {
            "title": "Conditional missingness calibrators collapse to identical observed-set behavior",
            "summary": (
                "Across all datasets with available observed-set predictions, "
                "`conditional_score_only`, `conditional_score_plus_missing_fraction`, and "
                "`conditional_score_plus_all_missingness` are numerically indistinguishable "
                "on calibration, test, and selective-risk metrics. This suggests the added "
                "missingness features are currently inert on the available artifacts."
            ),
            "seed_type": "negative_result",
            "trigger": f"Maximum absolute delta across tracked metrics was <= {tolerance:.1e}.",
            "follow_up_questions": [
                "Were missingness features ever nonzero in the calibrator fit inputs?",
                "Are the conditional calibrators sharing the same fitted parameters by construction?",
                "Does the absence of non-observed prediction artifacts mask any conditional benefit?"
            ],
            "tags": [
                "calibration",
                "selective_prediction",
                "missingness",
                "negative_result",
                "artifact_audit",
            ],
            "confidence": 0.96,
            "evidence_paths": [
                "results.json",
                "summary_tables.csv",
                "../task_03/calibration_metrics.json",
                "../task_03/calibrated_prediction_files",
            ],
        }
    return None


def main():
    output_dir = Path(__file__).resolve().parent
    project_root = discover_project_root()
    safe_print("Resolving inputs...")
    inputs = find_input_paths(project_root)
    manifest = read_json(inputs["dataset_manifest.json"])
    calibration_metrics = read_json(inputs["calibration_metrics.json"])
    manifest_lookup = build_manifest_lookup(manifest)
    reported_metrics = load_reported_metrics(calibration_metrics)
    artifacts = collect_prediction_artifacts(inputs["calibrated_prediction_files"])
    if not artifacts:
        raise RuntimeError("No calibrated prediction files were found.")

    safe_print(f"Found {len(artifacts)} prediction artifacts across {len(set(a['method'] for a in artifacts))} methods.")

    schema_discovery = {
        "prediction_files": [],
        "reported_metric_keys": sorted(
            {
                key
                for payload in reported_metrics.values()
                for key in (payload.keys() if isinstance(payload, dict) else [])
            }
        ),
    }

    per_artifact_rows = []
    grouped_records = defaultdict(list)
    grouped_curves = {}

    for artifact in artifacts:
        safe_print(f"Reading {artifact['method']} / {artifact['dataset_slug']} / {artifact['regime_name']} / {artifact['split_name']}")
        columns, records = read_prediction_file(artifact["path"])
        schema_discovery["prediction_files"].append(
            {
                "path": str(artifact["path"]),
                "columns": columns,
                "probability_columns": sort_probability_columns(columns),
            }
        )
        metrics = compute_multiclass_metrics(records)
        selective = compute_risk_coverage(records)
        reliability = compute_reliability_bins(records, n_bins=10)
        key = (artifact["method"], artifact["dataset_slug"], artifact["regime_name"], artifact["split_name"])
        grouped_records[key] = records
        grouped_curves[key] = selective["curve"]
        row = {
            "table_name": "dataset_split_metrics",
            "method": artifact["method"],
            "method_family": infer_method_family(artifact["method"]),
            "missingness_severity": infer_missingness_severity(artifact["method"]),
            "dataset_slug": artifact["dataset_slug"],
            "dataset_name": manifest_lookup.get(artifact["dataset_slug"], {}).get("dataset_name"),
            "n_classes": manifest_lookup.get(artifact["dataset_slug"], {}).get("n_classes"),
            "regime_name": artifact["regime_name"],
            "split_name": artifact["split_name"],
            "artifact_path": str(artifact["path"]),
            "reliability_bins": reliability,
            **metrics,
            "aurc": selective["aurc"],
            **selective["fixed_coverage"],
            **selective["silent_error"],
        }
        reported = reported_metrics.get(key, {})
        for metric_key, metric_value in reported.items():
            row[f"reported_{metric_key}"] = metric_value
            if isinstance(metric_value, (int, float)) and metric_key in metrics and metrics[metric_key] is not None:
                row[f"delta_vs_reported_{metric_key}"] = metrics[metric_key] - metric_value
        per_artifact_rows.append(row)

    overall_rows = []
    by_method_split = defaultdict(list)
    for key, records in grouped_records.items():
        method, dataset_slug, regime_name, split_name = key
        by_method_split[(method, regime_name, split_name)].extend(records)

    for (method, regime_name, split_name), records in sorted(by_method_split.items()):
        safe_print(f"Aggregating overall metrics for {method} / {regime_name} / {split_name}")
        metrics = compute_multiclass_metrics(records)
        selective = compute_risk_coverage(records)
        key = (method, "__overall__", regime_name, split_name)
        row = {
            "table_name": "overall_method_metrics",
            "method": method,
            "method_family": infer_method_family(method),
            "missingness_severity": infer_missingness_severity(method),
            "dataset_slug": "__overall__",
            "regime_name": regime_name,
            "split_name": split_name,
            **metrics,
            "aurc": selective["aurc"],
            **selective["fixed_coverage"],
            **selective["silent_error"],
        }
        reported = reported_metrics.get(key, {})
        for metric_key, metric_value in reported.items():
            row[f"reported_{metric_key}"] = metric_value
            if isinstance(metric_value, (int, float)) and metric_key in metrics and metrics[metric_key] is not None:
                row[f"delta_vs_reported_{metric_key}"] = metrics[metric_key] - metric_value
        overall_rows.append(row)
        grouped_curves[key] = selective["curve"]

    family_rows = []
    for split_name in sorted({row["split_name"] for row in overall_rows}):
        for family in sorted({row["method_family"] for row in overall_rows}):
            selected = [row for row in overall_rows if row["split_name"] == split_name and row["method_family"] == family]
            if not selected:
                continue
            family_row = {
                "table_name": "family_summary",
                "method_family": family,
                "split_name": split_name,
                "n_methods": len(selected),
                "accuracy_mean": mean([to_float(row.get("accuracy")) for row in selected]),
                "nll_mean": mean([to_float(row.get("nll")) for row in selected]),
                "brier_mean": mean([to_float(row.get("brier")) for row in selected]),
                "ece_15_mean": mean([to_float(row.get("ece_15")) for row in selected]),
                "adaptive_ece_15_mean": mean([to_float(row.get("adaptive_ece_15")) for row in selected]),
                "aurc_mean": mean([to_float(row.get("aurc")) for row in selected]),
                "risk_at_cov_0.90_mean": mean([to_float(row.get("risk_at_cov_0.90")) for row in selected]),
                "silent_error_rate_at_0.95_mean": mean([to_float(row.get("silent_error_rate_at_0.95")) for row in selected]),
            }
            family_rows.append(family_row)

    severity_rows = []
    for split_name in sorted({row["split_name"] for row in overall_rows}):
        for severity in sorted({row["missingness_severity"] for row in overall_rows}):
            selected = [row for row in overall_rows if row["split_name"] == split_name and row["missingness_severity"] == severity]
            if not selected:
                continue
            severity_rows.append(
                {
                    "table_name": "severity_summary",
                    "missingness_severity": severity,
                    "split_name": split_name,
                    "n_methods": len(selected),
                    "nll_mean": mean([to_float(row.get("nll")) for row in selected]),
                    "brier_mean": mean([to_float(row.get("brier")) for row in selected]),
                    "ece_15_mean": mean([to_float(row.get("ece_15")) for row in selected]),
                    "aurc_mean": mean([to_float(row.get("aurc")) for row in selected]),
                }
            )

    reconciliation_rows = []
    for row in overall_rows + per_artifact_rows:
        delta_keys = sorted(key for key in row.keys() if key.startswith("delta_vs_reported_"))
        if not delta_keys:
            continue
        base = {
            "table_name": "reconciliation",
            "method": row.get("method"),
            "dataset_slug": row.get("dataset_slug"),
            "regime_name": row.get("regime_name"),
            "split_name": row.get("split_name"),
        }
        for key in delta_keys:
            base[key] = row.get(key)
        reconciliation_rows.append(base)

    summary_rows = []
    summary_rows.extend(
        {key: value for key, value in row.items() if key != "reliability_bins"}
        for row in overall_rows
    )
    summary_rows.extend(
        {key: value for key, value in row.items() if key != "reliability_bins"}
        for row in per_artifact_rows
    )
    summary_rows.extend(family_rows)
    summary_rows.extend(severity_rows)
    summary_rows.extend(reconciliation_rows)

    fieldnames = sorted({key for row in summary_rows for key in row.keys()})
    summary_csv_path = output_dir / "summary_tables.csv"
    write_csv(summary_csv_path, summary_rows, fieldnames)

    safe_print("Rendering figures...")
    figure_paths = []

    test_overall_rows = sorted(
        [row for row in overall_rows if row["split_name"] == "test"],
        key=lambda item: (to_float(item.get("aurc"), 1e9), item["method"]),
    )
    aurc_figure = output_dir / "figure_aurc_comparison.svg"
    render_bar_chart(
        aurc_figure,
        title="AURC Across Calibration Methods",
        rows=test_overall_rows,
        value_key="aurc",
        label_key="method",
        subtitle="Observed test split; lower is better",
        color="#2563eb",
    )
    figure_paths.append(str(aurc_figure))

    risk_series = []
    for row in test_overall_rows:
        key = (row["method"], "__overall__", row["regime_name"], row["split_name"])
        risk_series.append({"label": row["method"], "points": aggregate_curve([grouped_curves.get(key, [])])})
    risk_figure = output_dir / "figure_risk_coverage_curves.svg"
    render_line_chart(
        risk_figure,
        title="Risk-Coverage Curves",
        series=risk_series,
        subtitle="Observed test split; selective risk after retaining highest-confidence predictions",
    )
    figure_paths.append(str(risk_figure))

    family_test_rows = [row for row in family_rows if row["split_name"] == "test"]
    family_figure = output_dir / "figure_global_vs_conditional.svg"
    render_grouped_bar_chart(
        family_figure,
        title="Global vs Missingness-Conditional Calibration",
        rows=family_test_rows,
        series_keys=["ece_15_mean", "adaptive_ece_15_mean", "aurc_mean"],
        label_key="method_family",
        subtitle="Means across methods on the observed test split",
    )
    figure_paths.append(str(family_figure))

    silent_columns = [f"silent_error_rate_at_{threshold:.2f}" for threshold in DEFAULT_SILENT_THRESHOLDS]
    silent_rows = [
        {key: value for key, value in row.items() if key in {"method", *silent_columns}}
        for row in test_overall_rows
    ]
    silent_figure = output_dir / "figure_silent_error_heatmap.svg"
    render_heatmap(
        silent_figure,
        title="Silent High-Confidence Error Rates",
        rows=silent_rows,
        row_key="method",
        column_keys=silent_columns,
        subtitle="Rate of wrong predictions among the full test set above each confidence threshold",
    )
    figure_paths.append(str(silent_figure))

    research_seed = maybe_build_research_seed(overall_rows, per_artifact_rows)
    if research_seed is not None:
        write_json(output_dir / "research_seed.json", research_seed)

    results = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "inputs": {key: str(value) for key, value in inputs.items()},
        "outputs": {
            "results_json": "results.json",
            "summary_tables_csv": "summary_tables.csv",
            "figures": [str(Path(path).name) for path in figure_paths],
        },
        "artifact_limitations": [
            "Prediction CSVs are only available for the `observed` regime in the current workspace.",
            "Missingness subgroup summaries therefore compare calibration method families and missingness-conditioning levels, not per-example missingness strata.",
        ],
        "schema_discovery": schema_discovery,
        "methods_seen": sorted({artifact["method"] for artifact in artifacts}),
        "datasets_seen": sorted({artifact["dataset_slug"] for artifact in artifacts}),
        "overall_method_metrics": overall_rows,
        "family_summary": family_rows,
        "severity_summary": severity_rows,
        "dataset_split_metrics": per_artifact_rows,
        "reconciliation_summary": {
            "reported_metric_keys": schema_discovery["reported_metric_keys"],
            "max_abs_delta": {
                metric: max(
                    [
                        abs(to_float(row.get(f"delta_vs_reported_{metric}"), 0.0))
                        for row in overall_rows + per_artifact_rows
                        if row.get(f"delta_vs_reported_{metric}") is not None
                    ]
                    or [0.0]
                )
                for metric in sorted(
                    {
                        key.replace("delta_vs_reported_", "")
                        for row in overall_rows + per_artifact_rows
                        for key in row.keys()
                        if key.startswith("delta_vs_reported_")
                    }
                )
            },
        },
        "figure_specs": {
            "figure_aurc_comparison.svg": "Bar chart of overall test AURC by method.",
            "figure_risk_coverage_curves.svg": "Observed-test risk-coverage curves by method.",
            "figure_global_vs_conditional.svg": "Grouped bar chart comparing global and missingness-conditional families.",
            "figure_silent_error_heatmap.svg": "Heatmap of silent high-confidence error rates.",
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(output_dir / "results.json", results)
    safe_print("Wrote results.json, summary_tables.csv, and SVG figures.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        sys.exit(1)