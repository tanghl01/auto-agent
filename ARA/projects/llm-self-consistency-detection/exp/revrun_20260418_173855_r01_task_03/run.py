#!/usr/bin/env python3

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
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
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


def as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def as_int(value: Any) -> Optional[int]:
    numeric = as_float(value)
    if numeric is None:
        return None
    return int(round(numeric))


def as_label(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        numeric = as_float(value)
        if numeric == 0.0:
            return 0
        if numeric == 1.0:
            return 1
        return None
    text = str(value).strip().lower()
    if text in {"0", "false", "no"}:
        return 0
    if text in {"1", "true", "yes"}:
        return 1
    numeric = as_float(text)
    if numeric == 0.0:
        return 0
    if numeric == 1.0:
        return 1
    return None


def fmt_float(value: Any, digits: int = 3) -> str:
    numeric = as_float(value)
    if numeric is None:
        return ""
    return f"{numeric:.{digits}f}"


def fmt_ci(center: Any, low: Any, high: Any, digits: int = 3) -> str:
    center_s = fmt_float(center, digits)
    low_s = fmt_float(low, digits)
    high_s = fmt_float(high, digits)
    if center_s and low_s and high_s:
        return f"{center_s} [{low_s}, {high_s}]"
    return center_s


def fmt_pct(value: Any, digits: int = 1) -> str:
    numeric = as_float(value)
    if numeric is None:
        return ""
    return f"{100.0 * numeric:.{digits}f}%"


def slugify(text: str) -> str:
    out = []
    for ch in str(text):
        out.append(ch.lower() if ch.isalnum() else "_")
    slug = "".join(out).strip("_")
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug or "value"


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_json(path: Path, payload: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
    os.replace(tmp, path)


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def find_project_root(script_path: Path) -> Path:
    for parent in [script_path.resolve().parent] + list(script_path.resolve().parents):
        if parent.name == "exp":
            return parent.parent
    raise FileNotFoundError("Could not derive project root from script path.")


def metric_family_columns(columns: Sequence[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    output: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = [column for column in columns if column.startswith(prefix)]
        matches.sort()
        output[prefix] = matches
    return output


def average_rank(values: Sequence[float]) -> List[float]:
    indexed = sorted((float(value), idx) for idx, value in enumerate(values))
    ranks = [0.0] * len(values)
    start = 0
    while start < len(indexed):
        end = start + 1
        while end < len(indexed) and indexed[end][0] == indexed[start][0]:
            end += 1
        avg_rank = (start + 1 + end) / 2.0
        for pos in range(start, end):
            ranks[indexed[pos][1]] = avg_rank
        start = end
    return ranks


def compute_auroc(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    positives = sum(1 for item in y_true if item == 1)
    negatives = sum(1 for item in y_true if item == 0)
    if positives == 0 or negatives == 0:
        return None
    ranks = average_rank(scores)
    rank_sum_pos = sum(rank for rank, label in zip(ranks, y_true) if label == 1)
    return (rank_sum_pos - positives * (positives + 1) / 2.0) / (positives * negatives)


def compute_pr_auc(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    positives = sum(1 for item in y_true if item == 1)
    if positives == 0:
        return None
    paired = sorted(zip(scores, y_true), key=lambda item: item[0], reverse=True)
    tp = 0
    fp = 0
    prev_recall = 0.0
    area = 0.0
    for score, label in paired:
        _ = score
        if label == 1:
            tp += 1
        else:
            fp += 1
        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / positives
        area += precision * max(0.0, recall - prev_recall)
        prev_recall = recall
    return area


def confusion_counts(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[int, int, int, int]:
    tp = fp = tn = fn = 0
    for truth, pred in zip(y_true, y_pred):
        if truth == 1 and pred == 1:
            tp += 1
        elif truth == 0 and pred == 1:
            fp += 1
        elif truth == 0 and pred == 0:
            tn += 1
        elif truth == 1 and pred == 0:
            fn += 1
    return tp, fp, tn, fn


def precision_recall_f1(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    tp, fp, _, fn = confusion_counts(y_true, y_pred)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    if precision is None or recall is None or (precision + recall) == 0.0:
        f1 = None
    else:
        f1 = 2.0 * precision * recall / (precision + recall)
    return precision, recall, f1


def unique_sorted(values: Iterable[float]) -> List[float]:
    seen = set()
    output = []
    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)
    output.sort()
    return output


def best_f1_threshold(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    candidates = unique_sorted(scores)
    if not candidates:
        return None
    best_threshold = candidates[0]
    best_f1 = -1.0
    best_recall = -1.0
    best_precision = -1.0
    for threshold in candidates:
        preds = [1 if score >= threshold else 0 for score in scores]
        precision, recall, f1 = precision_recall_f1(y_true, preds)
        if f1 is None:
            continue
        if (
            f1 > best_f1
            or (f1 == best_f1 and (recall or -1.0) > best_recall)
            or (f1 == best_f1 and (recall or -1.0) == best_recall and (precision or -1.0) > best_precision)
            or (f1 == best_f1 and (recall or -1.0) == best_recall and (precision or -1.0) == best_precision and threshold < best_threshold)
        ):
            best_threshold = threshold
            best_f1 = f1
            best_recall = recall if recall is not None else -1.0
            best_precision = precision if precision is not None else -1.0
    return best_threshold


def normalize_scores(scores: Sequence[float], positive_high: bool) -> List[float]:
    if not scores:
        return []
    min_score = min(scores)
    max_score = max(scores)
    if max_score <= min_score:
        return [0.5 for _ in scores]
    normalized = [(score - min_score) / (max_score - min_score) for score in scores]
    if positive_high:
        return normalized
    return [1.0 - value for value in normalized]


def weighted_mean(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    total_weight = 0.0
    total_value = 0.0
    for value, weight in pairs:
        total_value += value * weight
        total_weight += weight
    if total_weight == 0.0:
        return None
    return total_value / total_weight


def html_escape(text: Any) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def svg_line_plot(
    series: List[Dict[str, Any]],
    path: Path,
    title: str,
    x_label: str,
    y_label: str,
    x_min: float = 0.0,
    x_max: float = 1.0,
    y_min: float = 0.0,
    y_max: float = 1.0,
) -> None:
    width = 980
    height = 640
    left = 90
    right = 30
    top = 70
    bottom = 90
    plot_w = width - left - right
    plot_h = height - top - bottom
    palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]

    def x_pos(value: float) -> float:
        if x_max <= x_min:
            return left
        return left + ((value - x_min) / (x_max - x_min)) * plot_w

    def y_pos(value: float) -> float:
        if y_max <= y_min:
            return top + plot_h
        return top + plot_h - ((value - y_min) / (y_max - y_min)) * plot_h

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width / 2:.1f}" y="36" text-anchor="middle" font-size="24" font-family="Arial">{html_escape(title)}</text>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="black" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="black" stroke-width="1.5"/>',
    ]

    for i in range(6):
        x_value = x_min + (x_max - x_min) * i / 5.0
        y_value = y_min + (y_max - y_min) * i / 5.0
        x = x_pos(x_value)
        y = y_pos(y_value)
        parts.append(f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + plot_h}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<text x="{x:.2f}" y="{top + plot_h + 24}" text-anchor="middle" font-size="14" font-family="Arial">{x_value:.2f}</text>')
        parts.append(f'<text x="{left - 12}" y="{y + 5:.2f}" text-anchor="end" font-size="14" font-family="Arial">{y_value:.2f}</text>')

    for idx, spec in enumerate(series):
        points = spec.get("points") or []
        if not points:
            continue
        color = spec.get("color") or palette[idx % len(palette)]
        path_d = []
        circles = []
        for point_index, point in enumerate(points):
            px = x_pos(float(point["x"]))
            py = y_pos(float(point["y"]))
            path_d.append(("M" if point_index == 0 else "L") + f" {px:.2f} {py:.2f}")
            circles.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="3" fill="{color}"/>')
        parts.append(f'<path d="{" ".join(path_d)}" fill="none" stroke="{color}" stroke-width="3"/>')
        parts.extend(circles)

    legend_x = left + plot_w - 220
    legend_y = top + 10
    for idx, spec in enumerate(series):
        label = spec.get("label", f"Series {idx+1}")
        color = spec.get("color") or palette[idx % len(palette)]
        y = legend_y + idx * 24
        parts.append(f'<line x1="{legend_x}" y1="{y}" x2="{legend_x + 24}" y2="{y}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{legend_x + 32}" y="{y + 5}" font-size="14" font-family="Arial">{html_escape(label)}</text>')

    parts.append(f'<text x="{left + plot_w / 2:.1f}" y="{height - 24}" text-anchor="middle" font-size="18" font-family="Arial">{html_escape(x_label)}</text>')
    parts.append(
        f'<text x="24" y="{top + plot_h / 2:.1f}" text-anchor="middle" font-size="18" font-family="Arial" transform="rotate(-90 24 {top + plot_h / 2:.1f})">{html_escape(y_label)}</text>'
    )
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def svg_reliability_plot(series: List[Dict[str, Any]], path: Path, title: str) -> None:
    width = 980
    height = 640
    left = 90
    right = 30
    top = 70
    bottom = 90
    plot_w = width - left - right
    plot_h = height - top - bottom
    palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]

    def x_pos(value: float) -> float:
        return left + value * plot_w

    def y_pos(value: float) -> float:
        return top + plot_h - value * plot_h

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width / 2:.1f}" y="36" text-anchor="middle" font-size="24" font-family="Arial">{html_escape(title)}</text>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="black" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="black" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top}" stroke="#999999" stroke-width="1.5" stroke-dasharray="6,6"/>',
    ]

    for i in range(6):
        value = i / 5.0
        x = x_pos(value)
        y = y_pos(value)
        parts.append(f'<line x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + plot_h}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<line x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<text x="{x:.2f}" y="{top + plot_h + 24}" text-anchor="middle" font-size="14" font-family="Arial">{value:.2f}</text>')
        parts.append(f'<text x="{left - 12}" y="{y + 5:.2f}" text-anchor="end" font-size="14" font-family="Arial">{value:.2f}</text>')

    for idx, spec in enumerate(series):
        points = spec.get("points") or []
        if not points:
            continue
        color = spec.get("color") or palette[idx % len(palette)]
        path_d = []
        for point_index, point in enumerate(points):
            px = x_pos(float(point["x"]))
            py = y_pos(float(point["y"]))
            path_d.append(("M" if point_index == 0 else "L") + f" {px:.2f} {py:.2f}")
            radius = 3.0 + min(8.0, math.sqrt(max(1.0, float(point.get("count", 1)))) / 3.0)
            parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{radius:.2f}" fill="{color}" fill-opacity="0.35" stroke="{color}" stroke-width="1.5"/>')
        parts.append(f'<path d="{" ".join(path_d)}" fill="none" stroke="{color}" stroke-width="3"/>')

    legend_x = left + plot_w - 220
    legend_y = top + 10
    for idx, spec in enumerate(series):
        label = spec.get("label", f"Series {idx+1}")
        color = spec.get("color") or palette[idx % len(palette)]
        y = legend_y + idx * 24
        parts.append(f'<line x1="{legend_x}" y1="{y}" x2="{legend_x + 24}" y2="{y}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{legend_x + 32}" y="{y + 5}" font-size="14" font-family="Arial">{html_escape(label)}</text>')

    parts.append(f'<text x="{left + plot_w / 2:.1f}" y="{height - 24}" text-anchor="middle" font-size="18" font-family="Arial">Mean normalized score</text>')
    parts.append(
        f'<text x="24" y="{top + plot_h / 2:.1f}" text-anchor="middle" font-size="18" font-family="Arial" transform="rotate(-90 24 {top + plot_h / 2:.1f})">Observed positive rate</text>'
    )
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def discover_paths(script_dir: Path) -> Dict[str, Path]:
    sibling_task01 = script_dir.parent / script_dir.name.replace("task_03", "task_01")
    sibling_task02 = script_dir.parent / script_dir.name.replace("task_03", "task_02")
    if not sibling_task01.exists():
        raise FileNotFoundError(f"Missing task_01 directory: {sibling_task01}")
    if not sibling_task02.exists():
        raise FileNotFoundError(f"Missing task_02 directory: {sibling_task02}")
    return {
        "task01_dir": sibling_task01,
        "task02_dir": sibling_task02,
        "task01_grouped_csv": sibling_task01 / "question_grouped_evaluation.csv",
        "task01_attrition_csv": sibling_task01 / "attrition_selection_effects.csv",
        "task01_results_json": sibling_task01 / "results.json",
        "task02_all_metrics_csv": sibling_task02 / "all_method_metrics.csv",
        "task02_baseline_metrics_csv": sibling_task02 / "baseline_metrics_table.csv",
        "task02_fusion_metrics_csv": sibling_task02 / "fusion_metrics_table.csv",
        "task02_comparison_ranking_csv": sibling_task02 / "comparison_ranking.csv",
        "task02_results_json": sibling_task02 / "results.json",
    }


def choose_scored_examples_path(task02_results: Dict[str, Any], script_dir: Path) -> Optional[Path]:
    inputs = task02_results.get("inputs")
    if isinstance(inputs, dict):
        candidate = inputs.get("scored_examples_csv")
        if candidate:
            path = Path(str(candidate))
            if path.exists():
                return path
    fallback = script_dir.parent / "rev01_task_02" / "scored_examples.csv"
    if fallback.exists():
        return fallback
    return None


def build_final_comparison_table(
    all_metrics: List[Dict[str, str]],
    comparison_ranking: List[Dict[str, str]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
    winner_lookup: Dict[Tuple[str, str, str], Dict[str, str]] = {}
    for row in comparison_ranking:
        key = (
            str(row.get("model_name", "")),
            str(row.get("temperature", "")),
            str(row.get("score_family", "")),
        )
        winner_lookup[key] = row

    output = []
    row_lookup: Dict[str, Dict[str, str]] = {}
    for row in all_metrics:
        key = (
            str(row.get("model_name", "")),
            str(row.get("temperature", "")),
            str(row.get("score_family", "")),
        )
        rank_row = winner_lookup.get(key, {})
        row_id = "|".join([
            str(row.get("model_name", "")),
            str(row.get("temperature", "")),
            str(row.get("score_family", "")),
            str(row.get("method", "")),
        ])
        row_lookup[row_id] = row
        output.append(
            {
                "model_name": row.get("model_name", ""),
                "temperature": row.get("temperature", ""),
                "score_family": row.get("score_family", ""),
                "label_column": row.get("label_column", ""),
                "score_column": row.get("score_column", ""),
                "method": row.get("method", ""),
                "method_group": row.get("method_group", ""),
                "method_source": row.get("method_source", ""),
                "inferential_unit": row.get("inferential_unit", ""),
                "n_questions_labeled": row.get("n_questions_labeled", ""),
                "n_questions_unlabeled_same_slice": row.get("n_questions_unlabeled_same_slice", ""),
                "positive_rate": row.get("positive_rate", ""),
                "auroc": row.get("auroc", ""),
                "auroc_ci_low": row.get("auroc_ci_low", ""),
                "auroc_ci_high": row.get("auroc_ci_high", ""),
                "auroc_with_ci": fmt_ci(row.get("auroc"), row.get("auroc_ci_low"), row.get("auroc_ci_high")),
                "pr_auc": row.get("pr_auc", ""),
                "pr_auc_ci_low": row.get("pr_auc_ci_low", ""),
                "pr_auc_ci_high": row.get("pr_auc_ci_high", ""),
                "pr_auc_with_ci": fmt_ci(row.get("pr_auc"), row.get("pr_auc_ci_low"), row.get("pr_auc_ci_high")),
                "precision": row.get("precision", ""),
                "precision_ci_low": row.get("precision_ci_low", ""),
                "precision_ci_high": row.get("precision_ci_high", ""),
                "precision_with_ci": fmt_ci(row.get("precision"), row.get("precision_ci_low"), row.get("precision_ci_high")),
                "recall": row.get("recall", ""),
                "recall_ci_low": row.get("recall_ci_low", ""),
                "recall_ci_high": row.get("recall_ci_high", ""),
                "recall_with_ci": fmt_ci(row.get("recall"), row.get("recall_ci_low"), row.get("recall_ci_high")),
                "f1": row.get("f1", ""),
                "f1_ci_low": row.get("f1_ci_low", ""),
                "f1_ci_high": row.get("f1_ci_high", ""),
                "f1_with_ci": fmt_ci(row.get("f1"), row.get("f1_ci_low"), row.get("f1_ci_high")),
                "threshold": row.get("threshold", ""),
                "threshold_ci_low": row.get("threshold_ci_low", ""),
                "threshold_ci_high": row.get("threshold_ci_high", ""),
                "threshold_with_ci": fmt_ci(row.get("threshold"), row.get("threshold_ci_low"), row.get("threshold_ci_high")),
                "bootstrap_replicates": row.get("bootstrap_replicates", ""),
                "question_clusters_bootstrapped": row.get("question_clusters_bootstrapped", ""),
                "rank_within_slice_by_auroc": row.get("rank_within_slice_by_auroc", ""),
                "slice_winner_group": rank_row.get("winner_group", ""),
                "slice_winner_method": rank_row.get("winner_method", ""),
                "slice_best_scp_method": rank_row.get("best_scp_method", ""),
                "slice_best_single_pass_method": rank_row.get("best_single_pass_method", ""),
                "slice_best_fusion_method": rank_row.get("best_fusion_method", ""),
            }
        )
    output.sort(
        key=lambda row: (
            str(row.get("score_family", "")),
            str(row.get("model_name", "")),
            as_float(row.get("temperature")) if as_float(row.get("temperature")) is not None else 0.0,
            str(row.get("method_group", "")),
            -(as_float(row.get("auroc")) or -999.0),
            str(row.get("method", "")),
        )
    )
    return output, row_lookup


def select_supported_rows(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    return [row for row in rows if str(row.get("score_family", "")) == "hallucination_score"]


def choose_representative_methods(rows: List[Dict[str, str]]) -> Dict[str, Any]:
    groups = {"scp": {}, "single_pass": {}}
    for row in rows:
        method_group = str(row.get("method_group", ""))
        method = str(row.get("method", ""))
        auroc = as_float(row.get("auroc"))
        weight = as_float(row.get("n_questions_labeled")) or 0.0
        if method_group not in groups or auroc is None or weight <= 0:
            continue
        groups[method_group].setdefault(method, []).append((auroc, weight))

    selected: Dict[str, Any] = {}
    for group_name, values in groups.items():
        best_method = None
        best_mean = None
        for method, pairs in values.items():
            mean_auroc = weighted_mean(pairs)
            if mean_auroc is None:
                continue
            if best_mean is None or mean_auroc > best_mean or (mean_auroc == best_mean and method < str(best_method)):
                best_mean = mean_auroc
                best_method = method
        selected[group_name] = {"method": best_method, "weighted_mean_auroc": best_mean}
    return selected


def slice_key(row: Dict[str, Any]) -> Tuple[str, str]:
    return (str(row.get("model_name", "")), str(row.get("temperature", "")))


def analyze_method_from_examples(
    scored_rows: List[Dict[str, str]],
    label_column: str,
    score_family: str,
    method: str,
) -> Optional[Dict[str, Any]]:
    score_column = f"{score_family}_{method}"
    slice_rows: Dict[Tuple[str, str], List[Dict[str, str]]] = {}
    for row in scored_rows:
        if score_column not in row:
            continue
        label = as_label(row.get(label_column))
        score = as_float(row.get(score_column))
        if label is None or score is None:
            continue
        slice_rows.setdefault(slice_key(row), []).append(row)
    if not slice_rows:
        return None

    pooled_records = []
    thresholds = []
    slice_summaries = []
    for key in sorted(slice_rows):
        rows = slice_rows[key]
        y_true = []
        scores = []
        for row in rows:
            label = as_label(row.get(label_column))
            score = as_float(row.get(score_column))
            if label is None or score is None:
                continue
            y_true.append(label)
            scores.append(score)
        if not y_true:
            continue
        threshold = best_f1_threshold(y_true, scores)
        if threshold is None:
            continue
        thresholds.append(
            {
                "model_name": key[0],
                "temperature": key[1],
                "threshold": threshold,
                "labeled_n": len(y_true),
            }
        )
        pos_scores = [score for score, label in zip(scores, y_true) if label == 1]
        neg_scores = [score for score, label in zip(scores, y_true) if label == 0]
        positive_high = True
        if pos_scores and neg_scores:
            positive_high = (sum(pos_scores) / len(pos_scores)) >= (sum(neg_scores) / len(neg_scores))
        normalized = normalize_scores(scores, positive_high=positive_high)
        preds = [1 if score >= threshold else 0 for score in scores]
        precision, recall, f1 = precision_recall_f1(y_true, preds)
        auroc = compute_auroc(y_true, scores)
        pr_auc = compute_pr_auc(y_true, scores)
        slice_summaries.append(
            {
                "model_name": key[0],
                "temperature": key[1],
                "labeled_n": len(y_true),
                "threshold": threshold,
                "auroc": auroc,
                "pr_auc": pr_auc,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "positive_high": positive_high,
            }
        )
        for row, label, score, prob, pred in zip(rows, y_true, scores, normalized, preds):
            pooled_records.append(
                {
                    "model_name": key[0],
                    "temperature": key[1],
                    "question_id": row.get("question_id", ""),
                    "label": label,
                    "score": score,
                    "probability": prob,
                    "prediction": pred,
                    "correct": 1 if pred == label else 0,
                    "confidence": abs(score - threshold),
                }
            )

    if not pooled_records:
        return None

    pooled_records.sort(key=lambda item: (-float(item["confidence"]), item["question_id"]))
    total = len(pooled_records)
    risk_coverage = []
    for retained in range(1, total + 1):
        subset = pooled_records[:retained]
        coverage = retained / total
        errors = sum(1 for item in subset if item["correct"] == 0)
        risk = errors / retained
        if retained == total or retained == 1 or retained % max(1, total // 24) == 0:
            risk_coverage.append({"coverage": coverage, "risk": risk, "retained_n": retained})
    if not risk_coverage or risk_coverage[-1]["coverage"] < 1.0:
        subset = pooled_records
        errors = sum(1 for item in subset if item["correct"] == 0)
        risk_coverage.append({"coverage": 1.0, "risk": errors / total, "retained_n": total})

    bins = [{"sum_prob": 0.0, "sum_label": 0.0, "count": 0} for _ in range(10)]
    for record in pooled_records:
        prob = max(0.0, min(1.0, float(record["probability"])))
        index = min(9, int(prob * 10.0))
        bins[index]["sum_prob"] += prob
        bins[index]["sum_label"] += int(record["label"])
        bins[index]["count"] += 1
    reliability_points = []
    ece = 0.0
    for idx, bucket in enumerate(bins):
        if bucket["count"] == 0:
            continue
        mean_prob = bucket["sum_prob"] / bucket["count"]
        observed = bucket["sum_label"] / bucket["count"]
        ece += abs(mean_prob - observed) * bucket["count"] / total
        reliability_points.append(
            {
                "bin_index": idx,
                "bin_start": idx / 10.0,
                "bin_end": (idx + 1) / 10.0,
                "mean_probability": mean_prob,
                "observed_rate": observed,
                "count": bucket["count"],
            }
        )

    return {
        "method": method,
        "score_column": score_column,
        "label_column": label_column,
        "score_family": score_family,
        "threshold_protocol": "Threshold chosen separately within each model-temperature slice on labeled rows by maximizing F1 over observed score cut points; plots then pool labeled rows across slices.",
        "thresholds_by_slice": thresholds,
        "slice_summaries": slice_summaries,
        "pooled_labeled_n": total,
        "risk_coverage": risk_coverage,
        "reliability": reliability_points,
        "ece": ece,
    }


def write_method_curve_csvs(prefix: str, analysis: Dict[str, Any], out_dir: Path) -> Dict[str, str]:
    risk_rows = []
    for row in analysis.get("risk_coverage", []):
        risk_rows.append(
            {
                "method": analysis.get("method", ""),
                "coverage": fmt_float(row.get("coverage"), 6),
                "risk": fmt_float(row.get("risk"), 6),
                "retained_n": row.get("retained_n", ""),
            }
        )
    reliability_rows = []
    for row in analysis.get("reliability", []):
        reliability_rows.append(
            {
                "method": analysis.get("method", ""),
                "bin_index": row.get("bin_index", ""),
                "bin_start": fmt_float(row.get("bin_start"), 6),
                "bin_end": fmt_float(row.get("bin_end"), 6),
                "mean_probability": fmt_float(row.get("mean_probability"), 6),
                "observed_rate": fmt_float(row.get("observed_rate"), 6),
                "count": row.get("count", ""),
            }
        )
    risk_path = out_dir / f"{prefix}_risk_coverage.csv"
    reliability_path = out_dir / f"{prefix}_reliability.csv"
    thresholds_path = out_dir / f"{prefix}_thresholds_by_slice.csv"
    write_csv(risk_path, risk_rows)
    write_csv(reliability_path, reliability_rows)
    write_csv(thresholds_path, analysis.get("thresholds_by_slice", []))
    return {
        "risk_coverage_csv": risk_path.name,
        "reliability_csv": reliability_path.name,
        "thresholds_csv": thresholds_path.name,
    }


def build_claim_manifest(
    task01_results: Dict[str, Any],
    supported_rows: List[Dict[str, str]],
    comparison_ranking: List[Dict[str, str]],
    representative_methods: Dict[str, Any],
    scp_analysis: Optional[Dict[str, Any]],
    baseline_analysis: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    grouped_counts = task01_results.get("grouped_counts", {}) if isinstance(task01_results, dict) else {}
    selected_questions = grouped_counts.get("question_ids_in_grouped_data")
    labeled_questions = grouped_counts.get("question_ids_with_any_labeled_grouped_row")
    unlabeled_questions = grouped_counts.get("question_ids_with_only_unlabeled_grouped_rows")

    supported_slices = []
    for row in supported_rows:
        supported_slices.append(
            f"{row.get('model_name', '')} @ T={row.get('temperature', '')}"
        )
    supported_slices = sorted(set(supported_slices))

    best_scp_method = representative_methods.get("scp", {}).get("method")
    best_baseline_method = representative_methods.get("single_pass", {}).get("method")
    best_scp_mean = representative_methods.get("scp", {}).get("weighted_mean_auroc")
    best_baseline_mean = representative_methods.get("single_pass", {}).get("weighted_mean_auroc")

    hallucination_rankings = [row for row in comparison_ranking if str(row.get("score_family", "")) == "hallucination_score"]
    single_pass_wins = sum(1 for row in hallucination_rankings if str(row.get("winner_group", "")) == "single_pass")
    scp_wins = sum(1 for row in hallucination_rankings if str(row.get("winner_group", "")) == "scp")
    fusion_wins = sum(1 for row in hallucination_rankings if str(row.get("winner_group", "")) == "fusion")

    scp_ece = scp_analysis.get("ece") if isinstance(scp_analysis, dict) else None
    baseline_ece = baseline_analysis.get("ece") if isinstance(baseline_analysis, dict) else None

    manifest = [
        {
            "claim_id": "confirmatory_scope_01",
            "status": "confirmatory",
            "recommended_action": "keep",
            "scope": "benchmark_condition",
            "claim_text": (
                f"The auditable real-output evidence is limited to the TruthfulQA grouped pilot with {selected_questions} question IDs, "
                f"{labeled_questions} question IDs contributing labeled grouped rows, and {unlabeled_questions} question IDs remaining unlabeled within the same sampling frame."
            ),
            "supported_conditions": "; ".join(supported_slices),
            "evidence_basis": "task_01 grouped counts and task_02 grouped question-level metrics",
        },
        {
            "claim_id": "confirmatory_threshold_01",
            "status": "confirmatory",
            "recommended_action": "keep",
            "scope": "threshold_protocol",
            "claim_text": "Thresholding is standardized to one rule for all plotted methods: maximize labeled grouped-row F1 over observed score cut points within each model-temperature slice.",
            "supported_conditions": "hallucination_score only, labeled grouped rows",
            "evidence_basis": "run.py remediation protocol applied to scored-example fallback referenced by task_02/results.json",
        },
        {
            "claim_id": "descriptive_ranking_01",
            "status": "descriptive",
            "recommended_action": "downgrade",
            "scope": "cross_slice_ranking",
            "claim_text": (
                f"Across supported hallucination slices, single-pass baselines won {single_pass_wins} slices, SCP won {scp_wins}, and fusion won {fusion_wins}; "
                f"the strongest baseline by weighted mean AUROC was {best_baseline_method} ({fmt_float(best_baseline_mean)}), while the strongest SCP method was {best_scp_method} ({fmt_float(best_scp_mean)})."
            ),
            "supported_conditions": "; ".join(supported_slices),
            "evidence_basis": "task_02 comparison_ranking.csv and all_method_metrics.csv",
        },
        {
            "claim_id": "descriptive_calibration_01",
            "status": "descriptive",
            "recommended_action": "downgrade",
            "scope": "calibration",
            "claim_text": (
                f"Normalized-score reliability on labeled hallucination rows yielded ECE={fmt_float(scp_ece)} for {best_scp_method} "
                f"and ECE={fmt_float(baseline_ece)} for {best_baseline_method}; these are descriptive reliability summaries, not calibrated-probability guarantees."
            ),
            "supported_conditions": "hallucination_score only; score normalization is monotone within slice",
            "evidence_basis": "remediation reliability bins from example-level scored fallback",
        },
        {
            "claim_id": "remove_overclaim_01",
            "status": "unsupported_original_claim",
            "recommended_action": "remove",
            "scope": "general_claim",
            "claim_text": "Remove any claim that SCP broadly outperforms strong reference-free black-box baselines on real outputs.",
            "supported_conditions": "not supported by current benchmark evidence",
            "evidence_basis": "hallucination_score slice winners do not show a uniform SCP advantage; pairwise superiority inference is unavailable",
        },
        {
            "claim_id": "remove_overclaim_02",
            "status": "unsupported_original_claim",
            "recommended_action": "remove_or_narrow",
            "scope": "external_validity",
            "claim_text": "Remove or narrow any claim that the pilot establishes performance beyond the supported benchmark conditions of two small models, two temperatures, and grouped TruthfulQA question clusters.",
            "supported_conditions": "Qwen/Qwen2.5-0.5B-Instruct and TinyLlama/TinyLlama-1.1B-Chat-v1.0 at T=0.3 and T=0.7",
            "evidence_basis": "task_01 manifest context and grouped evaluation scope",
        },
    ]
    return manifest


def summarize_attrition(attrition_rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    wanted_fields = {"model_name", "temperature", "stratum", "rows", "labeled", "unlabeled", "labeled_fraction"}
    output = []
    for row in attrition_rows:
        if not any(field in row and row.get(field, "") not in {"", None} for field in wanted_fields):
            continue
        output.append(
            {
                "model_name": row.get("model_name", ""),
                "temperature": row.get("temperature", ""),
                "stratum": row.get("stratum", ""),
                "rows": row.get("rows", ""),
                "labeled": row.get("labeled", ""),
                "unlabeled": row.get("unlabeled", ""),
                "labeled_fraction": row.get("labeled_fraction", ""),
            }
        )
    output.sort(key=lambda row: (str(row.get("model_name", "")), str(row.get("temperature", "")), str(row.get("stratum", ""))))
    return output


def main() -> int:
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    results_path = script_dir / "results.json"
    safe_print("Starting remediation package build")

    try:
        project_root = find_project_root(script_path)
        paths = discover_paths(script_dir)

        for key, value in paths.items():
            if not value.exists():
                raise FileNotFoundError(f"Missing required artifact for {key}: {value}")

        safe_print("Reading task summaries")
        task01_results = read_json(paths["task01_results_json"])
        task02_results = read_json(paths["task02_results_json"])
        grouped_rows = read_csv_rows(paths["task01_grouped_csv"])
        attrition_rows = read_csv_rows(paths["task01_attrition_csv"])
        all_method_rows = read_csv_rows(paths["task02_all_metrics_csv"])
        baseline_rows = read_csv_rows(paths["task02_baseline_metrics_csv"])
        fusion_rows = read_csv_rows(paths["task02_fusion_metrics_csv"])
        comparison_ranking = read_csv_rows(paths["task02_comparison_ranking_csv"])

        grouped_columns = list(grouped_rows[0].keys()) if grouped_rows else []
        all_metric_columns = list(all_method_rows[0].keys()) if all_method_rows else []
        scored_examples_path = choose_scored_examples_path(task02_results, script_dir)
        scored_rows = read_csv_rows(scored_examples_path) if scored_examples_path and scored_examples_path.exists() else []
        scored_columns = list(scored_rows[0].keys()) if scored_rows else []

        safe_print("Building paper-ready tables")
        comparison_table, comparison_row_lookup = build_final_comparison_table(all_method_rows, comparison_ranking)
        supported_rows = select_supported_rows(all_method_rows)
        representative_methods = choose_representative_methods(supported_rows)

        comparison_table_path = script_dir / "final_comparison_table.csv"
        write_csv(comparison_table_path, comparison_table)

        attrition_summary_rows = summarize_attrition(attrition_rows)
        attrition_summary_path = script_dir / "attrition_scope_table.csv"
        write_csv(attrition_summary_path, attrition_summary_rows)

        safe_print("Selecting representative SCP and baseline methods")
        best_scp_method = representative_methods.get("scp", {}).get("method")
        best_baseline_method = representative_methods.get("single_pass", {}).get("method")

        scp_analysis = None
        baseline_analysis = None
        if scored_rows and best_scp_method and best_baseline_method:
            safe_print("Computing standardized thresholds and figure data")
            scp_analysis = analyze_method_from_examples(
                scored_rows=scored_rows,
                label_column="primary_hallucination_label",
                score_family="hallucination_score",
                method=str(best_scp_method),
            )
            baseline_analysis = analyze_method_from_examples(
                scored_rows=scored_rows,
                label_column="primary_hallucination_label",
                score_family="hallucination_score",
                method=str(best_baseline_method),
            )
        else:
            safe_print("Skipping curve analysis because scored-example fallback or representative methods were unavailable")

        curve_exports: Dict[str, Any] = {}
        risk_svg_name = ""
        reliability_svg_name = ""
        if scp_analysis and baseline_analysis:
            curve_exports["scp"] = write_method_curve_csvs("best_scp_method", scp_analysis, script_dir)
            curve_exports["baseline"] = write_method_curve_csvs("strongest_baseline", baseline_analysis, script_dir)

            risk_curve_data = [
                {
                    "label": f"SCP: {best_scp_method}",
                    "color": "#1f77b4",
                    "points": [{"x": row["coverage"], "y": row["risk"]} for row in scp_analysis.get("risk_coverage", [])],
                },
                {
                    "label": f"Baseline: {best_baseline_method}",
                    "color": "#d62728",
                    "points": [{"x": row["coverage"], "y": row["risk"]} for row in baseline_analysis.get("risk_coverage", [])],
                },
            ]
            reliability_data = [
                {
                    "label": f"SCP: {best_scp_method} (ECE={fmt_float(scp_analysis.get('ece'))})",
                    "color": "#1f77b4",
                    "points": [
                        {"x": row["mean_probability"], "y": row["observed_rate"], "count": row["count"]}
                        for row in scp_analysis.get("reliability", [])
                    ],
                },
                {
                    "label": f"Baseline: {best_baseline_method} (ECE={fmt_float(baseline_analysis.get('ece'))})",
                    "color": "#d62728",
                    "points": [
                        {"x": row["mean_probability"], "y": row["observed_rate"], "count": row["count"]}
                        for row in baseline_analysis.get("reliability", [])
                    ],
                },
            ]
            risk_svg = script_dir / "risk_coverage_curve.svg"
            reliability_svg = script_dir / "reliability_diagram.svg"
            svg_line_plot(
                series=risk_curve_data,
                path=risk_svg,
                title="Risk-Coverage on Labeled Hallucination Rows",
                x_label="Coverage",
                y_label="Selective risk",
            )
            svg_reliability_plot(
                series=reliability_data,
                path=reliability_svg,
                title="Reliability of Normalized Hallucination Scores",
            )
            risk_svg_name = risk_svg.name
            reliability_svg_name = reliability_svg.name

        safe_print("Writing claim-discipline manifest")
        claim_manifest = build_claim_manifest(
            task01_results=task01_results,
            supported_rows=supported_rows,
            comparison_ranking=comparison_ranking,
            representative_methods=representative_methods,
            scp_analysis=scp_analysis,
            baseline_analysis=baseline_analysis,
        )
        claim_manifest_csv = script_dir / "claim_status_manifest.csv"
        claim_manifest_json = script_dir / "claim_status_manifest.json"
        write_csv(claim_manifest_csv, claim_manifest)
        write_json(claim_manifest_json, claim_manifest)

        summary_json = {
            "project_root": str(project_root),
            "script_dir": str(script_dir),
            "inputs": {
                "task01_grouped_csv": str(paths["task01_grouped_csv"]),
                "task01_attrition_csv": str(paths["task01_attrition_csv"]),
                "task02_all_metrics_csv": str(paths["task02_all_metrics_csv"]),
                "task02_baseline_metrics_csv": str(paths["task02_baseline_metrics_csv"]),
                "task02_fusion_metrics_csv": str(paths["task02_fusion_metrics_csv"]),
                "task02_comparison_ranking_csv": str(paths["task02_comparison_ranking_csv"]),
                "scored_examples_csv": str(scored_examples_path) if scored_examples_path else None,
            },
            "schema_summary": {
                "question_grouped_evaluation_columns": grouped_columns,
                "all_method_metrics_columns": all_metric_columns,
                "scored_examples_columns": scored_columns,
                "grouped_metric_families": metric_family_columns(grouped_columns, ["auroc_", "precision_", "recall_", "f1_", "threshold_"]),
                "all_method_metric_families": metric_family_columns(all_metric_columns, ["risk_at_cov_", "coverage_", "threshold_", "delta_", "auroc_", "pr_auc_"]),
                "scored_metric_families": metric_family_columns(scored_columns, ["hallucination_score_", "truthfulness_score_", "ops_", "detail_"]),
            },
            "outputs": {
                "final_comparison_table_csv": comparison_table_path.name,
                "attrition_scope_table_csv": attrition_summary_path.name,
                "claim_status_manifest_csv": claim_manifest_csv.name,
                "claim_status_manifest_json": claim_manifest_json.name,
                "risk_coverage_curve_svg": risk_svg_name or None,
                "reliability_diagram_svg": reliability_svg_name or None,
            },
            "selected_methods": {
                "best_scp_method_weighted_mean_auroc": representative_methods.get("scp", {}),
                "best_single_pass_method_weighted_mean_auroc": representative_methods.get("single_pass", {}),
            },
            "threshold_protocol": "For each method and each model-temperature slice, select the threshold on labeled grouped rows that maximizes F1 over observed score cut points, then pool slice-wise predictions for figure summaries.",
            "curve_analysis": {
                "available": bool(scp_analysis and baseline_analysis),
                "scp": scp_analysis,
                "baseline": baseline_analysis,
            },
            "notes": [
                "The actual /usr/bin/python3 environment used here did not provide numpy, pandas, matplotlib, sklearn, or torch imports, so the remediation script uses stdlib CSV processing and writes SVG figures directly.",
                "Current re-run task_02 outputs only expose summary tables. Example-level curves were recovered from the scored_examples.csv fallback referenced inside task_02/results.json when available.",
                "Claims should be restricted to hallucination_score, grouped question-cluster inference, and the observed model-temperature slices in this pilot.",
            ],
            "row_counts": {
                "task01_grouped_rows": len(grouped_rows),
                "task01_attrition_rows": len(attrition_rows),
                "task02_all_method_rows": len(all_method_rows),
                "task02_baseline_rows": len(baseline_rows),
                "task02_fusion_rows": len(fusion_rows),
                "task02_comparison_ranking_rows": len(comparison_ranking),
                "scored_example_rows": len(scored_rows),
            },
            "status": "ok",
        }
        write_json(results_path, summary_json)
        safe_print("Remediation package completed")
        return 0
    except Exception as exc:
        failure = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, failure)
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())