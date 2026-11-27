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
import random
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from statistics import mean, median


SEED = 42
BOOTSTRAP_REPS = 300
CALIBRATION_BINS = 10
TARGET_FLIP_FRACTION = 0.80


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def is_missing(value):
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def maybe_float(value):
    if is_missing(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def maybe_int(value):
    if is_missing(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, default=json_default) + "\n", encoding="utf-8")


def write_csv(path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def load_csv_rows(path):
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
    return rows, list(reader.fieldnames or [])


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path):
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def detect_metric_columns(columns):
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    groups = {}
    for prefix in prefixes:
        matches = sorted(col for col in columns if col.startswith(prefix))
        if matches:
            groups[prefix] = matches
    return groups


def summarize_schema(name, columns):
    return {
        "name": name,
        "column_count": len(columns),
        "columns": columns,
        "metric_column_groups": detect_metric_columns(columns),
    }


def ranks_average_ties(values):
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i + 1
        while j < len(indexed) and indexed[j][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[indexed[k][0]] = avg_rank
        i = j
    return ranks


def auc_roc(labels, scores):
    pos = sum(1 for x in labels if x == 1)
    neg = sum(1 for x in labels if x == 0)
    if pos == 0 or neg == 0:
        return None
    ranks = ranks_average_ties(scores)
    rank_sum_pos = sum(rank for rank, label in zip(ranks, labels) if label == 1)
    return (rank_sum_pos - pos * (pos + 1) / 2.0) / (pos * neg)


def average_precision(labels, scores):
    pos = sum(labels)
    if pos == 0:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    tp = 0
    fp = 0
    prev_recall = 0.0
    ap = 0.0
    for idx in order:
        if labels[idx] == 1:
            tp += 1
            recall = tp / pos
            precision = tp / (tp + fp)
            ap += precision * (recall - prev_recall)
            prev_recall = recall
        else:
            fp += 1
    return ap


def brier_score(labels, probs):
    if not labels:
        return None
    return sum((prob - label) ** 2 for label, prob in zip(labels, probs)) / len(labels)


def calibration_bins(labels, probs, n_bins=10):
    bins = []
    n = len(labels)
    if n == 0:
        return bins
    for b in range(n_bins):
        left = b / n_bins
        right = (b + 1) / n_bins
        if b == n_bins - 1:
            members = [i for i, p in enumerate(probs) if left <= p <= right]
        else:
            members = [i for i, p in enumerate(probs) if left <= p < right]
        if not members:
            continue
        mean_pred = sum(probs[i] for i in members) / len(members)
        frac_pos = sum(labels[i] for i in members) / len(members)
        bins.append(
            {
                "bin_left": left,
                "bin_right": right,
                "count": len(members),
                "mean_predicted_probability": mean_pred,
                "observed_flip_rate": frac_pos,
            }
        )
    return bins


def expected_calibration_error(labels, probs, n_bins=10):
    bins = calibration_bins(labels, probs, n_bins=n_bins)
    total = len(labels)
    if total == 0:
        return None
    return sum(abs(row["mean_predicted_probability"] - row["observed_flip_rate"]) * row["count"] / total for row in bins)


def bootstrap_ci(rows, metric_fn, rng, reps=BOOTSTRAP_REPS, alpha=0.05):
    if not rows:
        return None
    estimates = []
    n = len(rows)
    for _ in range(reps):
        sample = [rows[rng.randrange(n)] for _ in range(n)]
        value = metric_fn(sample)
        if value is not None and not math.isnan(value):
            estimates.append(value)
    if not estimates:
        return None
    estimates.sort()
    lo_idx = max(0, int((alpha / 2.0) * len(estimates)) - 1)
    hi_idx = min(len(estimates) - 1, int((1.0 - alpha / 2.0) * len(estimates)) - 1)
    return {
        "lower": estimates[lo_idx],
        "upper": estimates[hi_idx],
        "reps": len(estimates),
    }


def make_model_metrics(rows, rng):
    labels = [row["flip"] for row in rows]
    probs = [row["predicted_probability"] for row in rows]

    def metric_from_sample(sample, key):
        s_labels = [row["flip"] for row in sample]
        s_probs = [row["predicted_probability"] for row in sample]
        if key == "flip_rate":
            return sum(s_labels) / len(s_labels) if s_labels else None
        if key == "auroc":
            return auc_roc(s_labels, s_probs)
        if key == "auprc":
            return average_precision(s_labels, s_probs)
        if key == "brier_score":
            return brier_score(s_labels, s_probs)
        if key == "ece":
            return expected_calibration_error(s_labels, s_probs, n_bins=CALIBRATION_BINS)
        return None

    metrics = {
        "n_rows": len(rows),
        "n_flips": sum(labels),
        "flip_rate": sum(labels) / len(labels) if labels else None,
        "auroc": auc_roc(labels, probs),
        "auprc": average_precision(labels, probs),
        "brier_score": brier_score(labels, probs),
        "ece": expected_calibration_error(labels, probs, n_bins=CALIBRATION_BINS),
        "mean_predicted_probability": sum(probs) / len(probs) if probs else None,
    }
    metrics["bootstrap_ci"] = {
        key: bootstrap_ci(rows, lambda sample, k=key: metric_from_sample(sample, k), rng)
        for key in ["flip_rate", "auroc", "auprc", "brier_score", "ece"]
    }
    metrics["calibration_bins"] = calibration_bins(labels, probs, n_bins=CALIBRATION_BINS)
    return metrics


def paper_level_margin_map(task03_margin_rows):
    paper_map = {}
    for row in task03_margin_rows:
        paper_id = row.get("paper_id")
        signed_margin = maybe_float(row.get("signed_margin"))
        threshold = maybe_float(row.get("decision_threshold"))
        predicted_score = maybe_float(row.get("predicted_score"))
        if paper_id and signed_margin is not None:
            paper_map[paper_id] = {
                "signed_margin": signed_margin,
                "abs_margin": abs(signed_margin),
                "decision_threshold": threshold,
                "predicted_score": predicted_score,
                "decision": row.get("decision"),
            }
    return paper_map


def compute_band_curve(rows, margin_key="abs_margin", flip_key="flip", target_flip_fraction=TARGET_FLIP_FRACTION):
    filtered = [row for row in rows if row.get(margin_key) is not None and row.get(flip_key) is not None]
    filtered.sort(key=lambda row: row[margin_key])
    total_rows = len(filtered)
    total_flips = sum(int(row[flip_key]) for row in filtered)
    curve = []
    flips_so_far = 0
    for idx, row in enumerate(filtered, start=1):
        flips_so_far += int(row[flip_key])
        curve.append(
            {
                "band_width": row[margin_key],
                "rows_in_band": idx,
                "coverage": idx / total_rows if total_rows else None,
                "captured_flips": flips_so_far,
                "captured_flip_fraction": flips_so_far / total_flips if total_flips else 0.0,
                "flip_rate_within_band": flips_so_far / idx if idx else None,
            }
        )
    critical = None
    for point in curve:
        if point["captured_flip_fraction"] >= target_flip_fraction:
            critical = {
                "band_width": point["band_width"],
                "rows_in_band": point["rows_in_band"],
                "coverage": point["coverage"],
                "captured_flip_fraction": point["captured_flip_fraction"],
                "flip_rate_within_band": point["flip_rate_within_band"],
            }
            break
    if critical is None and curve:
        point = curve[-1]
        critical = {
            "band_width": point["band_width"],
            "rows_in_band": point["rows_in_band"],
            "coverage": point["coverage"],
            "captured_flip_fraction": point["captured_flip_fraction"],
            "flip_rate_within_band": point["flip_rate_within_band"],
        }
    return {
        "curve": curve,
        "critical_band": critical,
        "total_rows": total_rows,
        "total_flips": total_flips,
        "target_flip_fraction": target_flip_fraction,
    }


def family_summary(replay_rows, model_rows_by_model):
    families = sorted({row["perturbation_family"] for row in replay_rows if row.get("perturbation_family")})
    observed = defaultdict(list)
    for row in replay_rows:
        observed[row["perturbation_family"]].append(row)
    rows = []
    for family in families:
        fam_rows = observed[family]
        obs_flip = mean(int(row["flip"]) for row in fam_rows)
        obs_abs_delta = mean(abs(row["score_delta"]) for row in fam_rows if row["score_delta"] is not None)
        for model, pred_rows in model_rows_by_model.items():
            pred_fam = [row for row in pred_rows if row.get("template_family") == family]
            if not pred_fam:
                continue
            rows.append(
                {
                    "family": family,
                    "model": model,
                    "n_rows": len(pred_fam),
                    "observed_flip_rate": obs_flip,
                    "observed_mean_abs_score_delta": obs_abs_delta,
                    "predicted_flip_rate": mean(row["predicted_probability"] for row in pred_fam),
                    "predicted_vs_observed_gap": mean(row["predicted_probability"] for row in pred_fam) - obs_flip,
                }
            )
    return rows


def pearson_correlation(xs, ys):
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def threshold_sensitivity(replay_rows, base_threshold):
    canonical_scores = [row["canonical_score"] for row in replay_rows if row.get("canonical_score") is not None]
    perturbed_scores = [row["perturbed_score"] for row in replay_rows if row.get("perturbed_score") is not None]
    if not canonical_scores or not perturbed_scores:
        return [], []
    lo = max(0.0, min(canonical_scores + perturbed_scores + [base_threshold]) - 0.05)
    hi = min(1.0, max(canonical_scores + perturbed_scores + [base_threshold]) + 0.05)
    grid = []
    for step in range(17):
        if hi <= lo:
            thr = base_threshold
        else:
            thr = lo + (hi - lo) * step / 16.0
        band_rows = []
        for row in replay_rows:
            c = row.get("canonical_score")
            p = row.get("perturbed_score")
            if c is None or p is None:
                continue
            flip = 1 if ((c >= thr) != (p >= thr)) else 0
            band_rows.append({"abs_margin": abs(c - thr), "flip": flip})
        band = compute_band_curve(band_rows, target_flip_fraction=TARGET_FLIP_FRACTION)
        crit = band["critical_band"] or {}
        grid.append(
            {
                "threshold": thr,
                "delta_from_task03_threshold": thr - base_threshold,
                "flip_rate": (sum(row["flip"] for row in band_rows) / len(band_rows)) if band_rows else None,
                "critical_band_width": crit.get("band_width"),
                "critical_band_coverage": crit.get("coverage"),
                "captured_flip_fraction": crit.get("captured_flip_fraction"),
                "rows_in_band": crit.get("rows_in_band"),
                "total_flips": band["total_flips"],
            }
        )
    base_candidates = sorted(grid, key=lambda row: abs(row["threshold"] - base_threshold))
    return grid, base_candidates[:1]


def venue_map_from_task01(task01_jsonl_path, target_paper_ids):
    venue_map = {}
    with task01_jsonl_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            paper_id = row.get("paper_id")
            if paper_id in target_paper_ids and paper_id not in venue_map:
                venue_map[paper_id] = {
                    "venue": row.get("venue"),
                    "year": row.get("year"),
                    "source": row.get("source"),
                }
            if len(venue_map) == len(target_paper_ids):
                break
    return venue_map


def venue_sensitivity(replay_rows, venue_map):
    if not venue_map:
        return {"available": False, "reason": "No venue metadata resolved for replay papers."}
    grouped = defaultdict(list)
    for row in replay_rows:
        venue_info = venue_map.get(row["paper_id"])
        if venue_info and venue_info.get("venue"):
            grouped[venue_info["venue"]].append(row)
    if len(grouped) < 2:
        return {"available": False, "reason": "Fewer than two venue groups available after join."}
    out = []
    for venue, rows in sorted(grouped.items()):
        band = compute_band_curve(rows, margin_key="abs_margin", flip_key="flip", target_flip_fraction=TARGET_FLIP_FRACTION)
        crit = band["critical_band"] or {}
        out.append(
            {
                "venue": venue,
                "n_rows": len(rows),
                "flip_rate": mean(int(row["flip"]) for row in rows) if rows else None,
                "critical_band_width": crit.get("band_width"),
                "critical_band_coverage": crit.get("coverage"),
                "captured_flip_fraction": crit.get("captured_flip_fraction"),
            }
        )
    widths = [row["critical_band_width"] for row in out if row["critical_band_width"] is not None]
    return {
        "available": True,
        "rows": out,
        "width_range": (max(widths) - min(widths)) if len(widths) >= 2 else None,
    }


def quantile(sorted_values, q):
    if not sorted_values:
        return None
    if q <= 0:
        return sorted_values[0]
    if q >= 1:
        return sorted_values[-1]
    pos = q * (len(sorted_values) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


def far_from_threshold_summary(replay_rows, critical_band_width):
    abs_margins = sorted(row["abs_margin"] for row in replay_rows if row.get("abs_margin") is not None)
    p90 = quantile(abs_margins, 0.90)
    p75 = quantile(abs_margins, 0.75)
    far_cut = max(value for value in [critical_band_width * 3 if critical_band_width is not None else None, p75, p90] if value is not None)
    near_rows = [row for row in replay_rows if row.get("abs_margin") is not None and critical_band_width is not None and row["abs_margin"] <= critical_band_width]
    far_rows = [row for row in replay_rows if row.get("abs_margin") is not None and row["abs_margin"] >= far_cut]
    return {
        "critical_band_width": critical_band_width,
        "far_margin_cut": far_cut,
        "near_rows": len(near_rows),
        "far_rows": len(far_rows),
        "near_flip_rate": mean(int(row["flip"]) for row in near_rows) if near_rows else None,
        "far_flip_rate": mean(int(row["flip"]) for row in far_rows) if far_rows else None,
    }


def select_best_model(model_metrics):
    ranked = []
    for model, metrics in model_metrics.items():
        auroc = metrics.get("auroc")
        auprc = metrics.get("auprc")
        ranked.append((-(auroc if auroc is not None else -1.0), -(auprc if auprc is not None else -1.0), model))
    ranked.sort()
    return ranked[0][2] if ranked else None


def svg_header(width, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
    ]


def svg_footer():
    return ["</svg>"]


def svg_escape(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def line_plot_svg(path, series, title, x_label, y_label, width=900, height=560):
    margin_left = 80
    margin_right = 30
    margin_top = 60
    margin_bottom = 70
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    all_x = [x for item in series for x, _ in item["points"]]
    all_y = [y for item in series for _, y in item["points"]]
    if not all_x or not all_y:
        path.write_text("", encoding="utf-8")
        return
    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)
    if x_max == x_min:
        x_max = x_min + 1.0
    if y_max == y_min:
        y_max = y_min + 1.0

    def px(x):
        return margin_left + (x - x_min) / (x_max - x_min) * plot_w

    def py(y):
        return margin_top + plot_h - (y - y_min) / (y_max - y_min) * plot_h

    colors = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b"]
    parts = svg_header(width, height)
    parts.append(f'<text x="{width / 2}" y="32" text-anchor="middle" font-size="22" font-family="Arial">{svg_escape(title)}</text>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="#333"/>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="#333"/>')

    for tick in range(6):
        tx = x_min + (x_max - x_min) * tick / 5.0
        x = px(tx)
        parts.append(f'<line x1="{x}" y1="{margin_top + plot_h}" x2="{x}" y2="{margin_top + plot_h + 6}" stroke="#333"/>')
        parts.append(f'<text x="{x}" y="{margin_top + plot_h + 24}" text-anchor="middle" font-size="12" font-family="Arial">{tx:.3f}</text>')
    for tick in range(6):
        ty = y_min + (y_max - y_min) * tick / 5.0
        y = py(ty)
        parts.append(f'<line x1="{margin_left - 6}" y1="{y}" x2="{margin_left}" y2="{y}" stroke="#333"/>')
        parts.append(f'<text x="{margin_left - 10}" y="{y + 4}" text-anchor="end" font-size="12" font-family="Arial">{ty:.3f}</text>')
        parts.append(f'<line x1="{margin_left}" y1="{y}" x2="{margin_left + plot_w}" y2="{y}" stroke="#eee"/>')

    for idx, item in enumerate(series):
        color = colors[idx % len(colors)]
        poly = " ".join(f"{px(x):.2f},{py(y):.2f}" for x, y in item["points"])
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{poly}"/>')

    legend_x = margin_left + 10
    legend_y = 44
    for idx, item in enumerate(series):
        color = colors[idx % len(colors)]
        ly = legend_y + idx * 18
        parts.append(f'<line x1="{legend_x}" y1="{ly}" x2="{legend_x + 18}" y2="{ly}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{legend_x + 24}" y="{ly + 4}" font-size="12" font-family="Arial">{svg_escape(item["label"])}</text>')

    parts.append(f'<text x="{width / 2}" y="{height - 18}" text-anchor="middle" font-size="14" font-family="Arial">{svg_escape(x_label)}</text>')
    parts.append(
        f'<text x="20" y="{height / 2}" text-anchor="middle" font-size="14" font-family="Arial" transform="rotate(-90 20,{height / 2})">{svg_escape(y_label)}</text>'
    )
    parts.extend(svg_footer())
    path.write_text("\n".join(parts), encoding="utf-8")


def bar_plot_svg(path, rows, title, x_key, y_keys, width=960, height=560):
    margin_left = 90
    margin_right = 40
    margin_top = 60
    margin_bottom = 110
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    categories = [row[x_key] for row in rows]
    all_y = [row[key] for row in rows for key in y_keys if row.get(key) is not None]
    y_max = max(all_y) if all_y else 1.0
    if y_max == 0:
        y_max = 1.0

    def py(y):
        return margin_top + plot_h - (y / y_max) * plot_h

    colors = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e"]
    parts = svg_header(width, height)
    parts.append(f'<text x="{width / 2}" y="32" text-anchor="middle" font-size="22" font-family="Arial">{svg_escape(title)}</text>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="#333"/>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="#333"/>')

    for tick in range(6):
        ty = y_max * tick / 5.0
        y = py(ty)
        parts.append(f'<line x1="{margin_left - 6}" y1="{y}" x2="{margin_left}" y2="{y}" stroke="#333"/>')
        parts.append(f'<text x="{margin_left - 10}" y="{y + 4}" text-anchor="end" font-size="12" font-family="Arial">{ty:.3f}</text>')
        parts.append(f'<line x1="{margin_left}" y1="{y}" x2="{margin_left + plot_w}" y2="{y}" stroke="#eee"/>')

    group_w = plot_w / max(1, len(categories))
    bar_w = group_w / (len(y_keys) + 1)
    for i, row in enumerate(rows):
        base_x = margin_left + i * group_w
        for j, key in enumerate(y_keys):
            value = row.get(key)
            if value is None:
                continue
            x = base_x + j * bar_w + bar_w * 0.2
            y = py(value)
            h = margin_top + plot_h - y
            parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_w * 0.7:.2f}" height="{h:.2f}" fill="{colors[j % len(colors)]}"/>')
        label_x = base_x + group_w / 2.0
        parts.append(f'<text x="{label_x:.2f}" y="{margin_top + plot_h + 18}" transform="rotate(30 {label_x:.2f},{margin_top + plot_h + 18})" font-size="12" font-family="Arial">{svg_escape(row[x_key])}</text>')

    legend_x = margin_left + 10
    legend_y = 44
    for j, key in enumerate(y_keys):
        color = colors[j % len(colors)]
        parts.append(f'<rect x="{legend_x + j * 180}" y="{legend_y - 10}" width="14" height="14" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + j * 180 + 20}" y="{legend_y + 1}" font-size="12" font-family="Arial">{svg_escape(key)}</text>')
    parts.extend(svg_footer())
    path.write_text("\n".join(parts), encoding="utf-8")


def write_margin_bins_plot(path, rows, model_order):
    points_by_model = []
    for model in model_order:
        model_rows = [row for row in rows if row["model"] == model and row.get("abs_margin") is not None]
        model_rows.sort(key=lambda row: row["abs_margin"])
        if not model_rows:
            continue
        xs = [row["abs_margin"] for row in model_rows]
        bin_edges = []
        for q in range(11):
            bin_edges.append(quantile(xs, q / 10.0))
        points = []
        for left, right in zip(bin_edges[:-1], bin_edges[1:]):
            if left is None or right is None:
                continue
            members = [row for row in model_rows if left <= row["abs_margin"] <= right]
            if not members:
                continue
            points.append((sum(row["abs_margin"] for row in members) / len(members), sum(row["flip"] for row in members) / len(members)))
        if points:
            points_by_model.append({"label": model, "points": points})
    line_plot_svg(path, points_by_model, "Flip Probability vs Absolute Margin", "Absolute canonical margin", "Observed flip rate")


def write_cumulative_curve_plot(path, band_curve):
    points = [(row["band_width"], row["captured_flip_fraction"]) for row in band_curve if row.get("band_width") is not None]
    line_plot_svg(path, [{"label": "Observed flips", "points": points}], "Cumulative Share of Flips Captured by Margin Band", "Band half-width around threshold", "Captured flip fraction")


def write_calibration_plot(path, model_metrics, chosen_models):
    series = []
    for model in chosen_models:
        bins = model_metrics.get(model, {}).get("calibration_bins", [])
        points = [(row["mean_predicted_probability"], row["observed_flip_rate"]) for row in bins]
        if points:
            series.append({"label": model, "points": points})
    series.append({"label": "ideal", "points": [(0.0, 0.0), (1.0, 1.0)]})
    line_plot_svg(path, series, "Calibration Curve", "Predicted flip probability", "Observed flip rate")


def enrich_prediction_rows(cv_rows, margin_map, venue_map):
    out = []
    for row in cv_rows:
        paper_id = row.get("paper_id")
        enriched = {
            "fold": maybe_int(row.get("fold")),
            "model": row.get("model"),
            "paper_id": paper_id,
            "template_id": row.get("template_id"),
            "template_family": row.get("template_family"),
            "flip": maybe_int(row.get("flip")),
            "predicted_probability": clamp(maybe_float(row.get("predicted_probability")) or 0.0),
            "abs_margin": maybe_float(row.get("abs_margin")),
            "signed_margin": maybe_float(row.get("signed_margin")),
            "perturbation_magnitude": maybe_float(row.get("perturbation_magnitude")),
            "canonical_score": maybe_float(row.get("canonical_score")),
        }
        margin_info = margin_map.get(paper_id, {})
        if enriched["abs_margin"] is None and margin_info.get("abs_margin") is not None:
            enriched["abs_margin"] = margin_info["abs_margin"]
        if enriched["signed_margin"] is None and margin_info.get("signed_margin") is not None:
            enriched["signed_margin"] = margin_info["signed_margin"]
        venue_info = venue_map.get(paper_id, {})
        enriched["venue"] = venue_info.get("venue")
        enriched["year"] = venue_info.get("year")
        out.append(enriched)
    return out


def enrich_replay_rows(replay_rows, margin_map, base_threshold, venue_map):
    out = []
    for row in replay_rows:
        paper_id = row.get("paper_id")
        margin_info = margin_map.get(paper_id, {})
        canonical_margin = maybe_float(row.get("canonical_margin"))
        if canonical_margin is None:
            canonical_margin = margin_info.get("signed_margin")
        canonical_score = margin_info.get("predicted_score")
        if canonical_score is None and canonical_margin is not None and base_threshold is not None:
            canonical_score = canonical_margin + base_threshold
        flip_label = row.get("flip_label")
        flip = None
        if isinstance(flip_label, str):
            flip = 1 if flip_label.strip().lower() == "flip" else 0
        venue_info = venue_map.get(paper_id, {})
        out.append(
            {
                "paper_id": paper_id,
                "perturbation_id": row.get("perturbation_id"),
                "perturbation_family": row.get("perturbation_family"),
                "perturbation_magnitude": maybe_float(row.get("perturbation_magnitude")),
                "canonical_margin": canonical_margin,
                "abs_margin": abs(canonical_margin) if canonical_margin is not None else None,
                "canonical_score": canonical_score,
                "perturbed_score": maybe_float(row.get("perturbed_score")),
                "perturbed_decision": row.get("perturbed_decision"),
                "score_delta": maybe_float(row.get("score_delta")),
                "flip": flip,
                "venue": venue_info.get("venue"),
                "year": venue_info.get("year"),
            }
        )
    return out


def find_research_seeds(replay_rows, venue_sens, existing_seeds):
    seeds = list(existing_seeds)
    family_rates = defaultdict(list)
    for row in replay_rows:
        if row.get("flip") is not None:
            family_rates[row["perturbation_family"]].append(row["flip"])
    family_mean = {k: mean(v) for k, v in family_rates.items() if v}
    if family_mean:
        highest = max(family_mean, key=family_mean.get)
        lowest = min(family_mean, key=family_mean.get)
        if family_mean[highest] >= 2.0 * max(family_mean[lowest], 1e-9) and family_mean[highest] - family_mean[lowest] >= 0.05:
            title = "Perturbation-family asymmetry in decision instability"
            if not any(seed.get("title") == title for seed in seeds):
                seeds.append(
                    {
                        "title": title,
                        "summary": f"Flip rates differ sharply by perturbation family, with {highest} substantially less stable than {lowest}.",
                        "seed_type": "broken_assumption",
                        "trigger": {"flip_rates_by_family": family_mean},
                        "follow_up_questions": [
                            "Do family-specific perturbations expose different latent rubric sensitivities?",
                            "Does the asymmetry persist when using regenerated review text rather than replayed scores?",
                        ],
                        "tags": ["instability", "perturbation-family", "boundary-effects"],
                        "confidence": 0.68,
                        "evidence_paths": ["../task_04/replay_results.csv", "family_summary.csv"],
                    }
                )
    if venue_sens.get("available") and venue_sens.get("width_range") is not None and venue_sens["width_range"] >= 0.02:
        title = "Venue-specific instability band widths differ materially"
        if not any(seed.get("title") == title for seed in seeds):
            seeds.append(
                {
                    "title": title,
                    "summary": "Estimated critical instability band widths vary across venues, suggesting a single threshold-local risk rule may mask venue calibration effects.",
                    "seed_type": "subgroup_reversal",
                    "trigger": venue_sens,
                    "follow_up_questions": [
                        "Would venue-specific thresholds reduce the apparent instability concentration near the boundary?",
                        "Are venue differences driven by score scale calibration or by different perturbation sensitivities?",
                    ],
                    "tags": ["venue-effects", "calibration", "boundary-instability"],
                    "confidence": 0.55,
                    "evidence_paths": ["venue_sensitivity.csv", "../task_01/normalized_all.jsonl"],
                }
            )
    return seeds


def main():
    rng = random.Random(SEED)
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    task01_dir = exp_dir / "task_01"
    task03_dir = exp_dir / "task_03"
    task04_dir = exp_dir / "task_04"
    task05_dir = exp_dir / "task_05"

    required = {
        "cv_predictions": task05_dir / "cv_predictions.csv",
        "replay_results": task04_dir / "replay_results.csv",
        "canonical_predictions": task03_dir / "heldout_canonical_predictions.jsonl",
        "paper_signed_margins": task03_dir / "per_paper_signed_margin.jsonl",
    }
    missing = {name: str(path) for name, path in required.items() if not path.exists()}
    if missing:
        raise FileNotFoundError(f"Missing required artifacts: {missing}")

    safe_print("[1/6] Loading artifacts")
    cv_raw_rows, cv_columns = load_csv_rows(required["cv_predictions"])
    replay_raw_rows, replay_columns = load_csv_rows(required["replay_results"])
    canonical_rows = load_jsonl(required["canonical_predictions"])
    margin_rows = load_jsonl(required["paper_signed_margins"])
    manifest_rows, manifest_columns = load_csv_rows(task04_dir / "perturbation_manifest.csv") if (task04_dir / "perturbation_manifest.csv").exists() else ([], [])

    base_threshold = None
    threshold_candidates = [maybe_float(row.get("decision_threshold")) for row in margin_rows]
    threshold_candidates = [value for value in threshold_candidates if value is not None]
    if threshold_candidates:
        base_threshold = threshold_candidates[0]
    if base_threshold is None:
        metadata_path = task01_dir / "threshold_metadata.json"
        if metadata_path.exists():
            base_threshold = maybe_float(load_json(metadata_path).get("threshold"))
    if base_threshold is None:
        raise RuntimeError("Could not resolve decision threshold from task_03 or task_01 artifacts.")

    safe_print("[2/6] Resolving paper-level metadata and venues")
    margin_map = paper_level_margin_map(margin_rows)
    paper_ids = {row.get("paper_id") for row in canonical_rows if row.get("paper_id")}
    venue_map = {}
    task01_all = task01_dir / "normalized_all.jsonl"
    if task01_all.exists():
        venue_map = venue_map_from_task01(task01_all, paper_ids)

    cv_rows = enrich_prediction_rows(cv_raw_rows, margin_map, venue_map)
    replay_rows = enrich_replay_rows(replay_raw_rows, margin_map, base_threshold, venue_map)
    replay_rows = [row for row in replay_rows if row.get("flip") is not None and row.get("abs_margin") is not None]

    safe_print("[3/6] Computing metrics and robustness checks")
    model_rows_by_model = defaultdict(list)
    for row in cv_rows:
        if row.get("model") and row.get("flip") is not None:
            model_rows_by_model[row["model"]].append(row)
    model_metrics = {model: make_model_metrics(rows, rng) for model, rows in sorted(model_rows_by_model.items())}
    best_model = select_best_model(model_metrics)

    overall_band = compute_band_curve(replay_rows, margin_key="abs_margin", flip_key="flip", target_flip_fraction=TARGET_FLIP_FRACTION)
    critical_band = overall_band["critical_band"] or {}
    far_summary = far_from_threshold_summary(replay_rows, critical_band.get("band_width"))
    threshold_curve, threshold_base_point = threshold_sensitivity(replay_rows, base_threshold)
    venue_sens = venue_sensitivity(replay_rows, venue_map)

    family_rows = family_summary(replay_rows, model_rows_by_model)
    family_by_model = defaultdict(list)
    for row in family_rows:
        family_by_model[row["model"]].append(row)
    family_consistency = {}
    for model, rows in family_by_model.items():
        xs = [row["predicted_flip_rate"] for row in rows]
        ys = [row["observed_flip_rate"] for row in rows]
        family_consistency[model] = {
            "pearson_predicted_vs_observed_by_family": pearson_correlation(xs, ys),
            "mean_absolute_gap_by_family": mean(abs(row["predicted_vs_observed_gap"]) for row in rows) if rows else None,
        }

    safe_print("[4/6] Writing tables")
    model_table_rows = []
    for model, metrics in model_metrics.items():
        model_table_rows.append(
            {
                "model": model,
                "n_rows": metrics["n_rows"],
                "n_flips": metrics["n_flips"],
                "flip_rate": metrics["flip_rate"],
                "auroc": metrics["auroc"],
                "auprc": metrics["auprc"],
                "brier_score": metrics["brier_score"],
                "ece": metrics["ece"],
                "mean_predicted_probability": metrics["mean_predicted_probability"],
            }
        )
    model_table_rows.sort(key=lambda row: (row["auroc"] is None, -(row["auroc"] or -1.0), -(row["auprc"] or -1.0)))
    write_csv(task_dir / "summary_table.csv", model_table_rows, list(model_table_rows[0].keys()) if model_table_rows else ["model"])
    write_csv(task_dir / "family_summary.csv", family_rows, list(family_rows[0].keys()) if family_rows else ["family", "model"])
    write_csv(task_dir / "critical_band_curve.csv", overall_band["curve"], list(overall_band["curve"][0].keys()) if overall_band["curve"] else ["band_width"])
    write_csv(task_dir / "threshold_sensitivity.csv", threshold_curve, list(threshold_curve[0].keys()) if threshold_curve else ["threshold"])
    if venue_sens.get("available"):
        write_csv(task_dir / "venue_sensitivity.csv", venue_sens["rows"], list(venue_sens["rows"][0].keys()))

    safe_print("[5/6] Generating figures")
    write_margin_bins_plot(task_dir / "figure_flip_probability_vs_margin.svg", cv_rows, [row["model"] for row in model_table_rows])
    write_cumulative_curve_plot(task_dir / "figure_cumulative_flips_captured.svg", overall_band["curve"])
    calibration_models = []
    for candidate in [best_model, "linear_score_only"]:
        if candidate and candidate in model_metrics and candidate not in calibration_models:
            calibration_models.append(candidate)
    write_calibration_plot(task_dir / "figure_calibration_curve.svg", model_metrics, calibration_models)
    if best_model and best_model in family_by_model:
        family_plot_rows = []
        for row in family_by_model[best_model]:
            family_plot_rows.append(
                {
                    "family": row["family"],
                    "observed_flip_rate": row["observed_flip_rate"],
                    "predicted_flip_rate": row["predicted_flip_rate"],
                }
            )
        bar_plot_svg(task_dir / "figure_family_comparison.svg", family_plot_rows, f"Perturbation Family Comparison ({best_model})", "family", ["observed_flip_rate", "predicted_flip_rate"])

    safe_print("[6/6] Writing results summary")
    existing_seeds = []
    previous_seed_path = task04_dir / "research_seeds.json"
    if previous_seed_path.exists():
        try:
            loaded = load_json(previous_seed_path)
            if isinstance(loaded, list):
                existing_seeds = loaded
        except Exception:
            existing_seeds = []
    research_seeds = find_research_seeds(replay_rows, venue_sens, existing_seeds)
    if research_seeds:
        write_json(task_dir / "research_seeds.json", research_seeds)

    results = {
        "status": "ok",
        "seed": SEED,
        "project_paths": {
            "task_dir": str(task_dir),
            "exp_dir": str(exp_dir),
        },
        "artifact_schemas": {
            "cv_predictions": summarize_schema("cv_predictions", cv_columns),
            "replay_results": summarize_schema("replay_results", replay_columns),
            "perturbation_manifest": summarize_schema("perturbation_manifest", manifest_columns),
            "canonical_predictions_keys": sorted(canonical_rows[0].keys()) if canonical_rows else [],
            "paper_signed_margin_keys": sorted(margin_rows[0].keys()) if margin_rows else [],
        },
        "data_summary": {
            "n_prediction_rows": len(cv_rows),
            "n_replay_rows": len(replay_rows),
            "n_canonical_papers": len(canonical_rows),
            "n_models": len(model_metrics),
            "base_threshold": base_threshold,
            "best_model_by_auroc_then_auprc": best_model,
        },
        "model_metrics": model_metrics,
        "flip_concentration": {
            "overall_flip_rate": mean(int(row["flip"]) for row in replay_rows) if replay_rows else None,
            "concentration_in_band": critical_band.get("captured_flip_fraction"),
            "critical_band_width_estimate": critical_band.get("band_width"),
            "critical_band_coverage": critical_band.get("coverage"),
            "rows_in_band": critical_band.get("rows_in_band"),
            "curve_path": "critical_band_curve.csv",
            "bootstrap_ci_band_width": bootstrap_ci(
                replay_rows,
                lambda sample: (compute_band_curve(sample, target_flip_fraction=TARGET_FLIP_FRACTION)["critical_band"] or {}).get("band_width"),
                rng,
            ),
        },
        "far_from_threshold_sanity_check": far_summary,
        "family_consistency": family_consistency,
        "threshold_sensitivity": {
            "grid_rows": threshold_curve,
            "base_point": threshold_base_point[0] if threshold_base_point else None,
        },
        "venue_split_sensitivity": venue_sens,
        "output_files": {
            "results_json": "results.json",
            "summary_table_csv": "summary_table.csv",
            "family_summary_csv": "family_summary.csv",
            "critical_band_curve_csv": "critical_band_curve.csv",
            "threshold_sensitivity_csv": "threshold_sensitivity.csv",
            "figure_flip_probability_vs_margin_svg": "figure_flip_probability_vs_margin.svg",
            "figure_cumulative_flips_captured_svg": "figure_cumulative_flips_captured.svg",
            "figure_calibration_curve_svg": "figure_calibration_curve.svg",
            "figure_family_comparison_svg": "figure_family_comparison.svg" if (task_dir / "figure_family_comparison.svg").exists() else None,
            "venue_sensitivity_csv": "venue_sensitivity.csv" if (task_dir / "venue_sensitivity.csv").exists() else None,
            "research_seeds_json": "research_seeds.json" if research_seeds else None,
        },
        "research_seeds": research_seeds if research_seeds else None,
    }
    write_json(task_dir / "results.json", results)
    safe_print("Analysis complete. Wrote results.json and derived figures/tables.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        sys.exit(1)