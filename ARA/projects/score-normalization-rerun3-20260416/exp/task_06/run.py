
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
from collections import defaultdict
from pathlib import Path

import numpy as np


PRINT_BROKEN = False


def safe_print(*args, **kwargs):
    global PRINT_BROKEN
    if PRINT_BROKEN:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(value):
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return str(value)


def write_json(path, payload):
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True, default=json_default) + "\n", encoding="utf-8")


def write_csv(path, rows, fieldnames):
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def find_project_root(script_path):
    resolved = Path(script_path).resolve()
    for parent in [resolved.parent] + list(resolved.parents):
        if parent.name == "exp" and (parent / "task_04").exists():
            return parent.parent
        if (parent / "exp" / "task_04").exists():
            return parent
    raise FileNotFoundError("Could not locate project root from Path(__file__).resolve()")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_csv_rows(path):
    with Path(path).open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def as_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number):
        return None
    return number


def as_int(value):
    number = as_float(value)
    if number is None:
        return None
    return int(round(number))


def natural_metric_key(name):
    suffix = name.split("_")[-1]
    try:
        tail = float(suffix)
    except ValueError:
        tail = float("inf")
    family_order = 99
    if name == "aurc":
        family_order = 0
    elif name == "accuracy":
        family_order = 1
    elif name.startswith("risk_at_cov_"):
        family_order = 2
    elif name.startswith("coverage_at_target_"):
        family_order = 3
    elif name.startswith("coverage_at_risk_"):
        family_order = 4
    elif name.startswith("threshold_at_cov_"):
        family_order = 5
    elif name.startswith("threshold_at_risk_"):
        family_order = 6
    elif name.startswith("delta_"):
        family_order = 7
    return (family_order, tail, name)


def discover_metric_columns(fieldnames, sample_rows):
    excluded = {"dataset", "model", "family", "method", "fit_status", "eligible", "note"}
    metrics = []
    prefixes = (
        "risk_at_cov_",
        "coverage_at_target_",
        "coverage_at_risk_",
        "threshold_at_cov_",
        "threshold_at_risk_",
        "delta_",
    )
    for column in fieldnames:
        if column in excluded:
            continue
        if column in {"accuracy", "aurc"} or column.startswith(prefixes):
            metrics.append(column)
            continue
        numeric_hits = 0
        checked = 0
        for row in sample_rows[:25]:
            if column not in row:
                continue
            checked += 1
            if as_float(row.get(column)) is not None:
                numeric_hits += 1
        if checked and numeric_hits == checked and column not in {"n_test", "n_classes", "temperature"}:
            metrics.append(column)
    return sorted(dict.fromkeys(metrics), key=natural_metric_key)


def metric_higher_is_better(metric):
    lower_is_better_prefixes = ("aurc", "risk_at_cov_", "threshold_")
    if metric == "accuracy":
        return True
    return not metric.startswith(lower_is_better_prefixes) and metric != "aurc"


def normalize_method_name(name):
    text = (name or "").strip()
    mapping = {
        "margin": "raw_margin",
        "raw_margin": "raw_margin",
        "raw_max_probability": "raw_max_probability",
        "temperature_scaling": "temperature_scaling",
        "classwise_percentile": "classwise_percentile",
        "classwise_zscore": "classwise_zscore",
    }
    return mapping.get(text, text)


def method_category(name):
    lowered = name.lower()
    if lowered.startswith("classwise_"):
        return "classwise"
    if "temperature" in lowered or "calibr" in lowered:
        return "global_calibrated"
    if lowered.startswith("raw_") or lowered in {"margin", "max_probability"}:
        return "raw"
    return "other"


def bootstrap_ci(values, n_boot=4000, seed=0):
    clean = np.asarray([value for value in values if value is not None and math.isfinite(value)], dtype=float)
    if clean.size == 0:
        return None, None, None
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, clean.size, size=(n_boot, clean.size))
    means = clean[indices].mean(axis=1)
    return float(clean.mean()), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def sign_test_pvalue(deltas):
    positives = sum(1 for value in deltas if value > 0)
    negatives = sum(1 for value in deltas if value < 0)
    n = positives + negatives
    if n == 0:
        return 1.0
    tail = min(positives, negatives)
    cumulative = 0.0
    for k in range(tail + 1):
        cumulative += math.comb(n, k)
    pvalue = min(1.0, 2.0 * cumulative / (2 ** n))
    return float(pvalue)


def detect_task04_paths(project_root):
    task04_dir = project_root / "exp" / "task_04"
    metadata = read_json(task04_dir / "results.json")
    outputs = metadata.get("outputs", {})
    candidates = {}
    for key in ("selective_evaluation_tables", "coverage_risk_curves", "classwise_retention_tables"):
        path_value = outputs.get(key, {}).get("path")
        if path_value:
            raw_path = Path(path_value)
            candidates[key] = [raw_path]
            if raw_path.suffix == ".parquet":
                candidates[key].append(raw_path.with_suffix(".csv"))
        else:
            candidates[key] = []
        candidates[key].append(task04_dir / f"{key}.csv")
        candidates[key].append(task04_dir / f"{key}.parquet")
    backup_root = project_root / "exp" / "_partial_rerun_backups"
    if backup_root.exists():
        backup_dirs = sorted([path for path in backup_root.iterdir() if path.is_dir()], reverse=True)
        for backup_dir in backup_dirs:
            task_dir = backup_dir / "task_04"
            for key in candidates:
                candidates[key].append(task_dir / f"{key}.csv")
                candidates[key].append(task_dir / f"{key}.parquet")
    resolved = {}
    for key, paths in candidates.items():
        chosen = None
        for path in paths:
            if path.exists() and path.suffix == ".csv":
                chosen = path
                break
        if chosen is None:
            for path in paths:
                if path.exists():
                    chosen = path
                    break
        resolved[key] = chosen
    resolved["artifact_schema_summary"] = task04_dir / "artifact_schema_summary.csv"
    resolved["threshold_selection_results"] = task04_dir / "threshold_selection_results.json"
    resolved["results_json"] = task04_dir / "results.json"
    return resolved


def read_table_rows(path):
    if path is None:
        return [], []
    if path.suffix == ".csv":
        return read_csv_rows(path)
    raise RuntimeError(f"Unsupported table format without optional dependencies: {path}")


def aggregate_mean(records, group_keys, value_keys):
    grouped = {}
    counts = defaultdict(int)
    for record in records:
        key = tuple(record.get(name) for name in group_keys)
        counts[key] += 1
        bucket = grouped.setdefault(key, {name: record.get(name) for name in group_keys})
        for value_key in value_keys:
            value = as_float(record.get(value_key))
            if value is None:
                continue
            bucket[value_key] = bucket.get(value_key, 0.0) + value
            bucket[f"__count__{value_key}"] = bucket.get(f"__count__{value_key}", 0) + 1
    rows = []
    for key, bucket in grouped.items():
        row = {name: bucket.get(name) for name in group_keys}
        row["n_rows"] = counts[key]
        for value_key in value_keys:
            count = bucket.get(f"__count__{value_key}", 0)
            row[value_key] = (bucket.get(value_key, 0.0) / count) if count else None
        rows.append(row)
    return rows


def rank_methods(group_rows, metric):
    scored = []
    higher_is_better = metric_higher_is_better(metric)
    for row in group_rows:
        value = as_float(row.get(metric))
        if value is None:
            continue
        score = value if higher_is_better else -value
        scored.append((row["method"], value, score))
    if not scored:
        return []
    scored.sort(key=lambda item: (-item[2], item[0]))
    results = []
    current_rank = 1
    for index, item in enumerate(scored):
        if index > 0 and not math.isclose(item[2], scored[index - 1][2], rel_tol=1e-12, abs_tol=1e-12):
            current_rank = index + 1
        results.append({"method": item[0], "value": item[1], "rank": float(current_rank)})
    return results


def summarize_rankings(selective_rows, metrics):
    per_unit_rows = aggregate_mean(selective_rows, ["dataset", "model", "family", "method"], metrics)
    per_dataset_rows = aggregate_mean(per_unit_rows, ["dataset", "family", "method"], metrics)
    per_family_rows = aggregate_mean(per_unit_rows, ["family", "method"], metrics)
    overall_rows = aggregate_mean(per_unit_rows, ["method"], metrics)

    method_metric_ranks = defaultdict(list)
    family_metric_ranks = defaultdict(list)
    dataset_metric_ranks = []

    grouped_dataset_metric = defaultdict(list)
    for row in per_dataset_rows:
        for metric in metrics:
            grouped_dataset_metric[(row["dataset"], metric)].append(row)
    for (dataset, metric), rows in grouped_dataset_metric.items():
        ranked = rank_methods(rows, metric)
        for item in ranked:
            dataset_metric_ranks.append(
                {
                    "dataset": dataset,
                    "metric": metric,
                    "method": item["method"],
                    "rank": item["rank"],
                    "mean_value": item["value"],
                }
            )
            method_metric_ranks[(metric, item["method"])].append(item["rank"])

    grouped_family_metric = defaultdict(list)
    for row in per_family_rows:
        for metric in metrics:
            grouped_family_metric[(row["family"], metric)].append(row)
    family_rows = []
    for (family, metric), rows in grouped_family_metric.items():
        ranked = rank_methods(rows, metric)
        for item in ranked:
            family_rows.append(
                {
                    "family": family,
                    "metric": metric,
                    "method": item["method"],
                    "avg_rank_within_family": item["rank"],
                    "mean_value": item["value"],
                }
            )
            family_metric_ranks[(family, metric, item["method"])].append(item["rank"])

    ranking_rows = []
    for (metric, method), ranks in sorted(method_metric_ranks.items()):
        overall_value = None
        for row in overall_rows:
            if row["method"] == method:
                overall_value = as_float(row.get(metric))
                break
        ranking_rows.append(
            {
                "metric": metric,
                "method": method,
                "method_category": method_category(method),
                "avg_rank": float(np.mean(ranks)),
                "std_rank": float(np.std(ranks)) if len(ranks) > 1 else 0.0,
                "n_dataset_groups": len(ranks),
                "overall_mean_value": overall_value,
            }
        )
    ranking_rows.sort(key=lambda row: (natural_metric_key(row["metric"]), row["avg_rank"], row["method"]))
    return ranking_rows, family_rows, dataset_metric_ranks, per_unit_rows, per_dataset_rows


def build_pairwise_tests(per_unit_rows, metrics):
    unit_lookup = defaultdict(dict)
    methods = set()
    for row in per_unit_rows:
        key = (row["dataset"], row["model"], row["family"])
        method = normalize_method_name(row["method"])
        copied = dict(row)
        copied["method"] = method
        unit_lookup[key][method] = copied
        methods.add(method)
    methods = sorted(methods)

    comparisons = []
    for metric in metrics:
        higher_is_better = metric_higher_is_better(metric)
        for method_a in methods:
            for method_b in methods:
                if method_a >= method_b:
                    continue
                paired = []
                for key, method_map in unit_lookup.items():
                    row_a = method_map.get(method_a)
                    row_b = method_map.get(method_b)
                    if row_a is None or row_b is None:
                        continue
                    value_a = as_float(row_a.get(metric))
                    value_b = as_float(row_b.get(metric))
                    if value_a is None or value_b is None:
                        continue
                    delta = value_a - value_b if higher_is_better else value_b - value_a
                    paired.append(
                        {
                            "dataset": key[0],
                            "model": key[1],
                            "family": key[2],
                            "value_a": value_a,
                            "value_b": value_b,
                            "improvement": delta,
                        }
                    )
                if not paired:
                    continue
                deltas = [item["improvement"] for item in paired]
                mean_delta, ci_low, ci_high = bootstrap_ci(
                    deltas,
                    n_boot=min(4000, max(1000, len(deltas) * 50)),
                    seed=(abs(hash((metric, method_a, method_b))) % (2 ** 32)),
                )
                wins = sum(1 for value in deltas if value > 0)
                losses = sum(1 for value in deltas if value < 0)
                ties = sum(1 for value in deltas if math.isclose(value, 0.0, abs_tol=1e-15))
                comparisons.append(
                    {
                        "metric": metric,
                        "method_a": method_a,
                        "method_b": method_b,
                        "comparison_label": f"{method_a}_vs_{method_b}",
                        "higher_is_better": higher_is_better,
                        "n_pairs": len(deltas),
                        "mean_improvement_of_a": mean_delta,
                        "ci_low": ci_low,
                        "ci_high": ci_high,
                        "wins_for_a": wins,
                        "losses_for_a": losses,
                        "ties": ties,
                        "win_rate_for_a": float(wins / len(deltas)) if deltas else None,
                        "sign_test_pvalue": sign_test_pvalue(deltas),
                        "favored_method": method_a if (mean_delta is not None and mean_delta > 0) else method_b,
                    }
                )
    comparisons.sort(key=lambda row: (natural_metric_key(row["metric"]), row["method_a"], row["method_b"]))
    return comparisons


def make_summary_claims(pairwise_rows):
    relevant = [row for row in pairwise_rows if row["method_a"].startswith("classwise_") or row["method_b"].startswith("classwise_")]
    grouped = defaultdict(list)
    for row in relevant:
        grouped[row["metric"]].append(row)
    claims = {}
    for metric, rows in grouped.items():
        rows = sorted(rows, key=lambda row: (-(row["mean_improvement_of_a"] or -999.0), row["sign_test_pvalue"], row["comparison_label"]))
        top = rows[0]
        statements = []
        for row in rows:
            if row["method_a"].startswith("classwise_"):
                classwise_method = row["method_a"]
                comparator = row["method_b"]
                effect = row["mean_improvement_of_a"]
            else:
                classwise_method = row["method_b"]
                comparator = row["method_a"]
                effect = -(row["mean_improvement_of_a"] or 0.0)
            statements.append(
                {
                    "classwise_method": classwise_method,
                    "baseline_method": comparator,
                    "mean_advantage": effect,
                    "ci_low": row["ci_low"] if row["method_a"].startswith("classwise_") else (-row["ci_high"] if row["ci_high"] is not None else None),
                    "ci_high": row["ci_high"] if row["method_a"].startswith("classwise_") else (-row["ci_low"] if row["ci_low"] is not None else None),
                    "pvalue": row["sign_test_pvalue"],
                    "n_pairs": row["n_pairs"],
                }
            )
        claims[metric] = {
            "best_supported_comparison": statements[0],
            "all_classwise_comparisons": statements,
        }
    return claims


def svg_escape(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def save_svg(path, width, height, body):
    content = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Helvetica,Arial,sans-serif">\n'
        f'<rect width="{width}" height="{height}" fill="white"/>\n'
        f"{body}\n</svg>\n"
    )
    Path(path).write_text(content, encoding="utf-8")


def make_line_plot(path, series_by_method, title, x_label, y_label, width=1100, height=700):
    margin_left = 90
    margin_right = 30
    margin_top = 70
    margin_bottom = 80
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b"]
    all_x = []
    all_y = []
    for points in series_by_method.values():
        for x_value, y_value in points:
            all_x.append(x_value)
            all_y.append(y_value)
    if not all_x or not all_y:
        save_svg(path, width, height, f'<text x="40" y="60">No data for {svg_escape(title)}</text>')
        return
    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)
    if math.isclose(x_min, x_max):
        x_min, x_max = x_min - 1.0, x_max + 1.0
    if math.isclose(y_min, y_max):
        y_min, y_max = y_min - 1.0, y_max + 1.0
    y_pad = 0.05 * (y_max - y_min)
    y_min -= y_pad
    y_max += y_pad

    def sx(x_value):
        return margin_left + (x_value - x_min) / (x_max - x_min) * plot_width

    def sy(y_value):
        return margin_top + plot_height - (y_value - y_min) / (y_max - y_min) * plot_height

    lines = [
        f'<text x="{width / 2:.1f}" y="35" text-anchor="middle" font-size="24" font-weight="700">{svg_escape(title)}</text>',
        f'<line x1="{margin_left}" y1="{margin_top + plot_height}" x2="{margin_left + plot_width}" y2="{margin_top + plot_height}" stroke="#222" stroke-width="2"/>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_height}" stroke="#222" stroke-width="2"/>',
        f'<text x="{width / 2:.1f}" y="{height - 20}" text-anchor="middle" font-size="18">{svg_escape(x_label)}</text>',
        f'<text x="20" y="{height / 2:.1f}" transform="rotate(-90 20 {height / 2:.1f})" text-anchor="middle" font-size="18">{svg_escape(y_label)}</text>',
    ]
    for step in range(6):
        y_value = y_min + (y_max - y_min) * step / 5.0
        y_pos = sy(y_value)
        lines.append(f'<line x1="{margin_left}" y1="{y_pos:.2f}" x2="{margin_left + plot_width}" y2="{y_pos:.2f}" stroke="#e0e0e0" stroke-width="1"/>')
        lines.append(f'<text x="{margin_left - 10}" y="{y_pos + 5:.2f}" text-anchor="end" font-size="14">{y_value:.3f}</text>')
    for step in range(6):
        x_value = x_min + (x_max - x_min) * step / 5.0
        x_pos = sx(x_value)
        lines.append(f'<line x1="{x_pos:.2f}" y1="{margin_top}" x2="{x_pos:.2f}" y2="{margin_top + plot_height}" stroke="#f0f0f0" stroke-width="1"/>')
        lines.append(f'<text x="{x_pos:.2f}" y="{margin_top + plot_height + 25}" text-anchor="middle" font-size="14">{x_value:.2f}</text>')
    legend_y = margin_top + 10
    for index, (method, points) in enumerate(sorted(series_by_method.items())):
        color = colors[index % len(colors)]
        ordered = sorted(points)
        if not ordered:
            continue
        path_d = " ".join(
            [("M" if i == 0 else "L") + f" {sx(x_value):.2f} {sy(y_value):.2f}" for i, (x_value, y_value) in enumerate(ordered)]
        )
        lines.append(f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="3"/>')
        lx = margin_left + 10 + index * 170
        lines.append(f'<line x1="{lx}" y1="{legend_y}" x2="{lx + 30}" y2="{legend_y}" stroke="{color}" stroke-width="4"/>')
        lines.append(f'<text x="{lx + 38}" y="{legend_y + 5}" font-size="15">{svg_escape(method)}</text>')
    save_svg(path, width, height, "\n".join(lines))


def make_bar_plot(path, rows, title, value_key, label_key, width=1100, height=700, zero_line=True):
    margin_left = 250
    margin_right = 40
    margin_top = 80
    margin_bottom = 40
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    if not rows:
        save_svg(path, width, height, f'<text x="40" y="60">No data for {svg_escape(title)}</text>')
        return
    values = [as_float(row.get(value_key)) or 0.0 for row in rows]
    v_min = min(values)
    v_max = max(values)
    if zero_line:
        v_min = min(v_min, 0.0)
        v_max = max(v_max, 0.0)
    if math.isclose(v_min, v_max):
        v_min -= 1.0
        v_max += 1.0

    def sx(value):
        return margin_left + (value - v_min) / (v_max - v_min) * plot_width

    bar_h = plot_height / max(1, len(rows))
    lines = [
        f'<text x="{width / 2:.1f}" y="35" text-anchor="middle" font-size="24" font-weight="700">{svg_escape(title)}</text>',
    ]
    if zero_line:
        zx = sx(0.0)
        lines.append(f'<line x1="{zx:.2f}" y1="{margin_top}" x2="{zx:.2f}" y2="{margin_top + plot_height}" stroke="#222" stroke-width="2"/>')
    for index, row in enumerate(rows):
        value = as_float(row.get(value_key)) or 0.0
        y = margin_top + index * bar_h + 6
        bar_height = max(8.0, bar_h - 12)
        x0 = sx(0.0) if zero_line else margin_left
        x1 = sx(value)
        left = min(x0, x1)
        width_px = max(1.0, abs(x1 - x0))
        color = "#1f77b4" if value >= 0 else "#d62728"
        lines.append(f'<rect x="{left:.2f}" y="{y:.2f}" width="{width_px:.2f}" height="{bar_height:.2f}" fill="{color}" opacity="0.85"/>')
        lines.append(f'<text x="{margin_left - 10}" y="{y + bar_height / 2 + 5:.2f}" text-anchor="end" font-size="14">{svg_escape(row.get(label_key, ""))}</text>')
        text_anchor = "start" if value >= 0 else "end"
        text_x = x1 + 6 if value >= 0 else x1 - 6
        lines.append(f'<text x="{text_x:.2f}" y="{y + bar_height / 2 + 5:.2f}" text-anchor="{text_anchor}" font-size="13">{value:.4f}</text>')
    save_svg(path, width, height, "\n".join(lines))


def build_figures(figures_dir, curve_rows, retention_rows, pairwise_rows, ranking_rows):
    figures_dir.mkdir(parents=True, exist_ok=True)

    curve_by_method = defaultdict(list)
    dataset_counter = defaultdict(int)
    for row in curve_rows:
        method = normalize_method_name(row.get("method"))
        coverage = as_float(row.get("coverage"))
        risk = as_float(row.get("selective_risk"))
        if coverage is None or risk is None:
            continue
        curve_by_method[method].append((coverage, risk))
        dataset_counter[(method, round(coverage, 4))] += 1
    averaged_curves = {}
    for method, points in curve_by_method.items():
        grouped = defaultdict(list)
        for coverage, risk in points:
            grouped[round(coverage, 4)].append(risk)
        averaged_curves[method] = sorted((key, float(np.mean(values))) for key, values in grouped.items())
    make_line_plot(
        figures_dir / "risk_coverage_curves.svg",
        averaged_curves,
        "Risk-Coverage Curves",
        "Coverage",
        "Selective Risk",
    )

    top_pair_rows = []
    for row in pairwise_rows:
        if row["method_a"].startswith("classwise_") or row["method_b"].startswith("classwise_"):
            top_pair_rows.append(
                {
                    "label": f'{row["metric"]}: {row["comparison_label"]}',
                    "value": row["mean_improvement_of_a"] if row["method_a"].startswith("classwise_") else -(row["mean_improvement_of_a"] or 0.0),
                }
            )
    top_pair_rows = sorted(top_pair_rows, key=lambda row: abs(row["value"]), reverse=True)[:14]
    make_bar_plot(
        figures_dir / "win_loss_plot.svg",
        top_pair_rows,
        "Classwise Method Win-Loss Effects",
        "value",
        "label",
    )

    disparity_rows = []
    grouped_retention = defaultdict(list)
    for row in retention_rows:
        method = normalize_method_name(row.get("method"))
        gap = as_float(row.get("retention_gap"))
        if gap is None:
            continue
        grouped_retention[method].append(gap)
    for method, gaps in grouped_retention.items():
        disparity_rows.append({"label": method, "value": float(np.mean(gaps))})
    disparity_rows.sort(key=lambda row: row["value"], reverse=True)
    make_bar_plot(
        figures_dir / "retention_disparity_plot.svg",
        disparity_rows,
        "Mean Retention Disparity by Method",
        "value",
        "label",
        zero_line=False,
    )

    subgroup_metric = "aurc"
    subgroup_rows = [row for row in ranking_rows if row["metric"] == subgroup_metric][:12]
    subgroup_plot_rows = [{"label": row["method"], "value": -row["avg_rank"]} for row in subgroup_rows]
    make_bar_plot(
        figures_dir / "subgroup_analysis.svg",
        subgroup_plot_rows,
        "Subgroup Summary (AURC Average Rank)",
        "value",
        "label",
        zero_line=False,
    )


def summarize_ablation(ablation_rows):
    metric_columns = sorted(
        [column for column in ablation_rows[0].keys() if column.startswith("mean_delta_")] if ablation_rows else [],
        key=natural_metric_key,
    )
    pair_summary = {}
    for row in ablation_rows:
        pair_label = row.get("pair_label", "")
        pair_summary.setdefault(pair_label, {})
        for metric in metric_columns:
            pair_summary[pair_label][metric] = as_float(row.get(metric))
    return metric_columns, pair_summary


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    figures_dir = task_dir / "figures"
    results_path = task_dir / "results.json"
    try:
        safe_print("Resolving project paths...")
        project_root = find_project_root(script_path)
        task04_paths = detect_task04_paths(project_root)
        task05_dir = project_root / "exp" / "task_05"

        safe_print(f"Project root: {project_root}")
        safe_print(f"Using task_04 selective table: {task04_paths['selective_evaluation_tables']}")

        selective_rows, selective_columns = read_table_rows(task04_paths["selective_evaluation_tables"])
        curve_rows, curve_columns = read_table_rows(task04_paths["coverage_risk_curves"])
        retention_rows, retention_columns = read_table_rows(task04_paths["classwise_retention_tables"])
        schema_rows, schema_columns = read_csv_rows(task04_paths["artifact_schema_summary"])
        ablation_rows, ablation_columns = read_csv_rows(task05_dir / "ablation_summary.csv")

        if not selective_rows:
            raise RuntimeError("No selective evaluation rows were found")

        safe_print(f"Loaded {len(selective_rows)} selective rows, {len(curve_rows)} curve rows, {len(retention_rows)} retention rows")

        metrics = discover_metric_columns(selective_columns, selective_rows)
        if not metrics:
            raise RuntimeError("No numeric/selective metrics discovered from selective evaluation table")

        safe_print(f"Discovered {len(metrics)} metric columns")

        for row in selective_rows:
            row["method"] = normalize_method_name(row.get("method"))
            row["family"] = row.get("family") or "unknown"
        for row in curve_rows:
            row["method"] = normalize_method_name(row.get("method"))
            row["family"] = row.get("family") or "unknown"
        for row in retention_rows:
            row["method"] = normalize_method_name(row.get("method"))
            row["family"] = row.get("family") or "unknown"

        ranking_rows, family_rows, dataset_ranks, per_unit_rows, per_dataset_rows = summarize_rankings(selective_rows, metrics)
        pairwise_rows = build_pairwise_tests(per_unit_rows, metrics)
        ablation_metric_columns, ablation_pair_summary = summarize_ablation(ablation_rows)
        claims = make_summary_claims(pairwise_rows)

        method_rankings_rows = []
        for row in ranking_rows:
            method_rankings_rows.append(
                {
                    "scope": "overall",
                    "metric": row["metric"],
                    "group": "all",
                    "method": row["method"],
                    "method_category": row["method_category"],
                    "avg_rank": row["avg_rank"],
                    "std_rank": row["std_rank"],
                    "n_groups": row["n_dataset_groups"],
                    "mean_value": row["overall_mean_value"],
                }
            )
        for row in family_rows:
            method_rankings_rows.append(
                {
                    "scope": "family",
                    "metric": row["metric"],
                    "group": row["family"],
                    "method": row["method"],
                    "method_category": method_category(row["method"]),
                    "avg_rank": row["avg_rank_within_family"],
                    "std_rank": 0.0,
                    "n_groups": 1,
                    "mean_value": row["mean_value"],
                }
            )

        safe_print("Writing tables...")
        write_csv(
            task_dir / "paired_test_results.csv",
            pairwise_rows,
            [
                "metric",
                "method_a",
                "method_b",
                "comparison_label",
                "higher_is_better",
                "n_pairs",
                "mean_improvement_of_a",
                "ci_low",
                "ci_high",
                "wins_for_a",
                "losses_for_a",
                "ties",
                "win_rate_for_a",
                "sign_test_pvalue",
                "favored_method",
            ],
        )
        write_csv(
            task_dir / "method_rankings.csv",
            method_rankings_rows,
            [
                "scope",
                "metric",
                "group",
                "method",
                "method_category",
                "avg_rank",
                "std_rank",
                "n_groups",
                "mean_value",
            ],
        )

        safe_print("Generating figures...")
        build_figures(figures_dir, curve_rows, retention_rows, pairwise_rows, ranking_rows)

        task04_results = read_json(task04_paths["results_json"])
        task05_results = read_json(task05_dir / "results.json")

        family_summary = defaultdict(lambda: {"datasets": set(), "methods": set()})
        for row in per_dataset_rows:
            family = row.get("family", "unknown")
            family_summary[family]["datasets"].add(row.get("dataset"))
            family_summary[family]["methods"].add(row.get("method"))

        final_summary = {
            "status": "ok",
            "project_root": str(project_root),
            "task_dir": str(task_dir),
            "artifact_paths": {key: str(value) if value is not None else None for key, value in task04_paths.items()},
            "inputs": {
                "task04_results_json": str(task04_paths["results_json"]),
                "task05_results_json": str(task05_dir / "results.json"),
                "task05_ablation_summary": str(task05_dir / "ablation_summary.csv"),
            },
            "counts": {
                "selective_rows": len(selective_rows),
                "curve_rows": len(curve_rows),
                "retention_rows": len(retention_rows),
                "schema_rows": len(schema_rows),
                "ablation_rows": len(ablation_rows),
                "methods": len(sorted({row["method"] for row in selective_rows})),
                "datasets": len(sorted({row["dataset"] for row in selective_rows})),
                "models": len(sorted({row["model"] for row in selective_rows})),
                "metrics": len(metrics),
                "pairwise_tests": len(pairwise_rows),
            },
            "metrics_analyzed": metrics,
            "method_rankings_preview": ranking_rows[:25],
            "pairwise_claims": claims,
            "ablation_metric_columns": ablation_metric_columns,
            "ablation_pair_summary": ablation_pair_summary,
            "task04_relative_to_raw_summary": task04_results.get("relative_to_raw_summary", []),
            "task05_pair_level_summary": task05_results.get("pair_level_summary", {}),
            "family_coverage": {
                family: {
                    "n_datasets": len(data["datasets"]),
                    "n_methods": len(data["methods"]),
                }
                for family, data in sorted(family_summary.items())
            },
            "dataset_rankings_preview": dataset_ranks[:40],
            "figure_files": sorted(str(path.relative_to(task_dir)) for path in figures_dir.glob("*.svg")),
            "conclusion": {
                "question": "Does class-conditional normalization improve selective classification versus raw and globally calibrated baselines?",
                "answer_basis": "bootstrap paired improvements and average rank summaries",
                "summary": {
                    metric: payload["best_supported_comparison"] for metric, payload in claims.items()
                },
            },
        }

        write_json(task_dir / "final_results_summary.json", final_summary)
        write_json(
            results_path,
            {
                "status": "ok",
                "project_root": str(project_root),
                "task_dir": str(task_dir),
                "metrics_analyzed": metrics,
                "n_pairwise_tests": len(pairwise_rows),
                "n_ranking_rows": len(method_rankings_rows),
                "figures_dir": str(figures_dir),
                "outputs": {
                    "results_json": "results.json",
                    "final_results_summary_json": "final_results_summary.json",
                    "paired_test_results_csv": "paired_test_results.csv",
                    "method_rankings_csv": "method_rankings.csv",
                    "figures": sorted(path.name for path in figures_dir.glob("*.svg")),
                },
            },
        )
        safe_print("Completed successfully")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "task_dir": str(task_dir),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(results_path, error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())