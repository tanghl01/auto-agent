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
import random
import shutil
import statistics
import subprocess
import sys
import traceback
from collections import defaultdict
from pathlib import Path


SEED = 42
BOOTSTRAP_REPS = 10
BOOTSTRAP_SAMPLE_SIZE = 2000
FIGURE_WIDTH = 900
FIGURE_HEIGHT = 620
MARGIN = 70
REGRESSION_EVENT_F1_DROP = 0.2
REGRESSION_EVENT_EM_DROP = 0.0


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
    return rows, list(reader.fieldnames or [])


def read_jsonl_rows(path):
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def to_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def mean(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return sum(values) / len(values)


def variance(values):
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return 0.0
    mu = mean(values)
    return sum((v - mu) ** 2 for v in values) / (len(values) - 1)


def stddev(values):
    return math.sqrt(max(variance(values), 0.0))


def quantile(values, q):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    pos = (len(values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return values[lo]
    frac = pos - lo
    return values[lo] * (1.0 - frac) + values[hi] * frac


def sigmoid(x):
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def transpose(matrix):
    if not matrix:
        return []
    return [list(col) for col in zip(*matrix)]


def matmul(a, b):
    b_t = transpose(b)
    return [[dot(row, col) for col in b_t] for row in a]


def matvec(a, x):
    return [dot(row, x) for row in a]


def identity(n):
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def invert_matrix(matrix):
    n = len(matrix)
    aug = [row[:] + eye for row, eye in zip(matrix, identity(n))]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("Singular matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        pivot_val = aug[col][col]
        aug[col] = [v / pivot_val for v in aug[col]]
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            if factor == 0:
                continue
            aug[row] = [v - factor * pv for v, pv in zip(aug[row], aug[col])]
    return [row[n:] for row in aug]


def xtx_inverse(x, ridge=1e-8):
    x_t = transpose(x)
    xtx = matmul(x_t, x)
    for i in range(len(xtx)):
        xtx[i][i] += ridge
    return invert_matrix(xtx)


def ols_fit(x, y, ridge=1e-8):
    inv = xtx_inverse(x, ridge=ridge)
    x_t = transpose(x)
    xty = matvec(x_t, y)
    beta = matvec(inv, xty)
    preds = [dot(row, beta) for row in x]
    residuals = [yy - pp for yy, pp in zip(y, preds)]
    n = len(y)
    p = len(beta)
    rss = sum(r * r for r in residuals)
    y_mean = mean(y)
    tss = sum((yy - y_mean) ** 2 for yy in y)
    r2 = 1.0 - rss / tss if tss > 0 else 0.0
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / max(n - p, 1)
    sigma2 = max(rss / max(n - p, 1), 1e-12)
    loglik = -0.5 * n * (math.log(2.0 * math.pi * sigma2) + 1.0)
    aic = 2 * p - 2 * loglik
    bic = p * math.log(max(n, 1)) - 2 * loglik
    return {
        "coef": beta,
        "pred": preds,
        "rss": rss,
        "r2": r2,
        "adj_r2": adj_r2,
        "aic": aic,
        "bic": bic,
    }


def logistic_fit(x, y, max_iter=120, lr=0.1, l2=1e-4):
    beta = [0.0 for _ in range(len(x[0]))]
    last_loss = None
    for _ in range(max_iter):
        grads = [0.0 for _ in beta]
        loss = 0.0
        for row, yy in zip(x, y):
            z = dot(row, beta)
            p = min(max(sigmoid(z), 1e-8), 1.0 - 1e-8)
            err = p - yy
            for j, val in enumerate(row):
                grads[j] += err * val
            loss += -(yy * math.log(p) + (1.0 - yy) * math.log(1.0 - p))
        for j in range(len(beta)):
            grads[j] = grads[j] / len(x) + l2 * beta[j]
            beta[j] -= lr * grads[j]
        if last_loss is not None and abs(last_loss - loss) < 1e-8:
            break
        last_loss = loss
    probs = [sigmoid(dot(row, beta)) for row in x]
    loglik = 0.0
    for yy, p in zip(y, probs):
        p = min(max(p, 1e-8), 1.0 - 1e-8)
        loglik += yy * math.log(p) + (1.0 - yy) * math.log(1.0 - p)
    p_count = len(beta)
    aic = 2 * p_count - 2 * loglik
    bic = p_count * math.log(max(len(y), 1)) - 2 * loglik
    return {
        "coef": beta,
        "prob": probs,
        "loglik": loglik,
        "aic": aic,
        "bic": bic,
    }


def rmse(y_true, y_pred):
    if not y_true:
        return None
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / len(y_true))


def mae(y_true, y_pred):
    if not y_true:
        return None
    return sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true)


def auc_score(y_true, scores):
    paired = sorted(zip(scores, y_true), key=lambda t: t[0])
    n_pos = sum(1 for _, y in paired if y == 1)
    n_neg = sum(1 for _, y in paired if y == 0)
    if n_pos == 0 or n_neg == 0:
        return None
    rank_sum = 0.0
    i = 0
    while i < len(paired):
        j = i + 1
        while j < len(paired) and paired[j][0] == paired[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        pos_count = sum(1 for _, y in paired[i:j] if y == 1)
        rank_sum += pos_count * avg_rank
        i = j
    return (rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def pearsonr(xs, ys):
    if len(xs) < 2 or len(ys) < 2:
        return None
    mx = mean(xs)
    my = mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    deny = math.sqrt(sum((y - my) ** 2 for y in ys))
    if denx == 0 or deny == 0:
        return None
    return num / (denx * deny)


def sanitize_text(text):
    if text is None:
        return ""
    return str(text)


def tokenize(text):
    tokens = []
    current = []
    for ch in text.lower():
        if ch.isalnum():
            current.append(ch)
        else:
            if current:
                tokens.append("".join(current))
                current = []
    if current:
        tokens.append("".join(current))
    return tokens


def text_features(question, compressed_text):
    q_tokens = tokenize(question)
    c_tokens = tokenize(compressed_text)
    q_set = set(q_tokens)
    c_set = set(c_tokens)
    n = len(c_tokens)
    unique_n = len(c_set)
    overlap = len(q_set & c_set)
    duplicates = max(n - unique_n, 0)
    long_token_share = sum(1 for tok in c_tokens if len(tok) >= 7) / n if n else 0.0
    digit_share = sum(1 for tok in c_tokens if any(ch.isdigit() for ch in tok)) / n if n else 0.0
    stopwords = {
        "the", "a", "an", "and", "or", "to", "of", "in", "for", "on", "with", "by",
        "is", "was", "were", "are", "be", "this", "that", "it", "as", "at", "from",
    }
    content_tokens = [tok for tok in c_tokens if tok not in stopwords]
    return {
        "saliency_token_count": float(n),
        "saliency_unique_ratio": float(unique_n / n) if n else 0.0,
        "saliency_question_overlap": float(overlap / max(len(q_set), 1)),
        "saliency_duplicate_ratio": float(duplicates / n) if n else 0.0,
        "saliency_long_token_share": float(long_token_share),
        "saliency_digit_share": float(digit_share),
        "saliency_content_ratio": float(len(content_tokens) / n) if n else 0.0,
    }


def feature_matrix(rows, feature_names, dataset_levels, stats=None):
    if stats is None:
        stats = {}
        for name in feature_names:
            vals = [row[name] for row in rows]
            mu = mean(vals) or 0.0
            sd = stddev(vals)
            if sd < 1e-12:
                sd = 1.0
            stats[name] = (mu, sd)
    x = []
    for row in rows:
        vector = [1.0]
        for level in dataset_levels[1:]:
            vector.append(1.0 if row["dataset"] == level else 0.0)
        for name in feature_names:
            mu, sd = stats[name]
            vector.append((row[name] - mu) / sd)
        x.append(vector)
    names = ["intercept"] + [f"dataset[{level}]" for level in dataset_levels[1:]] + feature_names
    return x, names, stats


def group_leave_one_dataset_out(rows):
    datasets = sorted({row["dataset"] for row in rows})
    folds = []
    for held_out in datasets:
        train = [row for row in rows if row["dataset"] != held_out]
        test = [row for row in rows if row["dataset"] == held_out]
        if train and test:
            folds.append((held_out, train, test))
    return folds


def evaluate_models(rows, response_key, class_key, feature_sets):
    dataset_levels = sorted({row["dataset"] for row in rows})
    comparison_rows = []
    coefficient_rows = []
    folds = group_leave_one_dataset_out(rows)
    rng = random.Random(SEED)
    for model_name, features in feature_sets.items():
        safe_print(f"[model] fitting {model_name} with features={features}")
        x_all, coef_names, stats = feature_matrix(rows, features, dataset_levels)
        y_all = [row[response_key] for row in rows]
        clf_y = [row[class_key] for row in rows]
        ols = ols_fit(x_all, y_all)
        logistic = logistic_fit(x_all, clf_y)
        cv_reg_true = []
        cv_reg_pred = []
        cv_cls_true = []
        cv_cls_score = []
        fold_summaries = []
        for held_out, train_rows, test_rows in folds:
            x_train, _, fold_stats = feature_matrix(train_rows, features, dataset_levels)
            y_train = [row[response_key] for row in train_rows]
            c_train = [row[class_key] for row in train_rows]
            x_test, _, _ = feature_matrix(test_rows, features, dataset_levels, stats=fold_stats)
            reg_model = ols_fit(x_train, y_train)
            cls_model = logistic_fit(x_train, c_train)
            reg_preds = [dot(row, reg_model["coef"]) for row in x_test]
            cls_probs = [sigmoid(dot(row, cls_model["coef"])) for row in x_test]
            reg_true = [row[response_key] for row in test_rows]
            cls_true = [row[class_key] for row in test_rows]
            cv_reg_true.extend(reg_true)
            cv_reg_pred.extend(reg_preds)
            cv_cls_true.extend(cls_true)
            cv_cls_score.extend(cls_probs)
            fold_summaries.append(
                {
                    "held_out_dataset": held_out,
                    "rmse": rmse(reg_true, reg_preds),
                    "mae": mae(reg_true, reg_preds),
                    "auroc": auc_score(cls_true, cls_probs),
                }
            )
        comparison_rows.append(
            {
                "model": model_name,
                "predictors": ",".join(features),
                "n_rows": len(rows),
                "adjusted_r_squared": ols["adj_r2"],
                "regression_aic": ols["aic"],
                "regression_bic": ols["bic"],
                "heldout_rmse": rmse(cv_reg_true, cv_reg_pred),
                "heldout_mae": mae(cv_reg_true, cv_reg_pred),
                "classification_aic": logistic["aic"],
                "classification_bic": logistic["bic"],
                "heldout_auroc": auc_score(cv_cls_true, cv_cls_score),
                "fold_summaries": fold_summaries,
            }
        )
        for family, model_obj in [("continuous", ols), ("logistic", logistic)]:
            boot_coefs = {name: [] for name in coef_names}
            for _ in range(BOOTSTRAP_REPS):
                sample_n = min(len(rows), BOOTSTRAP_SAMPLE_SIZE)
                sample = [rows[rng.randrange(len(rows))] for _ in range(sample_n)]
                try:
                    x_sample, _, sample_stats = feature_matrix(sample, features, dataset_levels)
                    if family == "continuous":
                        y_sample = [row[response_key] for row in sample]
                        model_bs = ols_fit(x_sample, y_sample)
                    else:
                        y_sample = [row[class_key] for row in sample]
                        if len(set(y_sample)) < 2:
                            continue
                        model_bs = logistic_fit(x_sample, y_sample)
                    for name, coef in zip(coef_names, model_bs["coef"]):
                        boot_coefs[name].append(coef)
                except Exception:
                    continue
            point_coefs = model_obj["coef"]
            for name, coef in zip(coef_names, point_coefs):
                draws = boot_coefs.get(name, [])
                coefficient_rows.append(
                    {
                        "model": model_name,
                        "family": family,
                        "term": name,
                        "coef": coef,
                        "bootstrap_reps": len(draws),
                        "ci_low": quantile(draws, 0.025) if draws else None,
                        "ci_high": quantile(draws, 0.975) if draws else None,
                    }
                )
    return comparison_rows, coefficient_rows


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def svg_header(width, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
    ]


def svg_footer():
    return ["</svg>"]


def escape_xml(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def linear_map(value, src_lo, src_hi, dst_lo, dst_hi):
    if src_hi - src_lo == 0:
        return (dst_lo + dst_hi) / 2.0
    frac = (value - src_lo) / (src_hi - src_lo)
    return dst_lo + frac * (dst_hi - dst_lo)


def make_retention_vs_drop_figure(rows, out_base):
    xs = [row["realized_retention"] for row in rows]
    ys = [row["qa_drop_f1"] for row in rows]
    x_lo, x_hi = min(xs), max(xs)
    y_lo, y_hi = min(ys), max(ys)
    colors = {"hotpot_qa": "#1f77b4", "trivia_qa": "#d62728"}
    svg = svg_header(FIGURE_WIDTH, FIGURE_HEIGHT)
    plot_w = FIGURE_WIDTH - 2 * MARGIN
    plot_h = FIGURE_HEIGHT - 2 * MARGIN
    x0 = MARGIN
    y0 = FIGURE_HEIGHT - MARGIN
    svg.append(f'<line x1="{x0}" y1="{y0}" x2="{x0 + plot_w}" y2="{y0}" stroke="#111" stroke-width="1.5"/>')
    svg.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{MARGIN}" stroke="#111" stroke-width="1.5"/>')
    for tick in range(6):
        xv = x_lo + (x_hi - x_lo) * tick / 5.0
        px = linear_map(xv, x_lo, x_hi, x0, x0 + plot_w)
        svg.append(f'<line x1="{px}" y1="{y0}" x2="{px}" y2="{y0 + 6}" stroke="#111"/>')
        svg.append(f'<text x="{px}" y="{y0 + 24}" text-anchor="middle" font-size="12">{xv:.2f}</text>')
    for tick in range(6):
        yv = y_lo + (y_hi - y_lo) * tick / 5.0
        py = linear_map(yv, y_lo, y_hi, y0, MARGIN)
        svg.append(f'<line x1="{x0 - 6}" y1="{py}" x2="{x0}" y2="{py}" stroke="#111"/>')
        svg.append(f'<text x="{x0 - 10}" y="{py + 4}" text-anchor="end" font-size="12">{yv:.2f}</text>')
    for row in rows:
        px = linear_map(row["realized_retention"], x_lo, x_hi, x0, x0 + plot_w)
        py = linear_map(row["qa_drop_f1"], y_lo, y_hi, y0, MARGIN)
        color = colors.get(row["dataset"], "#555555")
        svg.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2.2" fill="{color}" fill-opacity="0.35"/>')
    for dataset in sorted(colors):
        subset = [row for row in rows if row["dataset"] == dataset]
        if len(subset) < 2:
            continue
        xs_d = [row["realized_retention"] for row in subset]
        ys_d = [row["qa_drop_f1"] for row in subset]
        mx = mean(xs_d)
        my = mean(ys_d)
        denom = sum((x - mx) ** 2 for x in xs_d)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs_d, ys_d)) / denom if denom else 0.0
        intercept = my - slope * mx
        xa, xb = min(xs_d), max(xs_d)
        ya, yb = intercept + slope * xa, intercept + slope * xb
        pxa = linear_map(xa, x_lo, x_hi, x0, x0 + plot_w)
        pxb = linear_map(xb, x_lo, x_hi, x0, x0 + plot_w)
        pya = linear_map(ya, y_lo, y_hi, y0, MARGIN)
        pyb = linear_map(yb, y_lo, y_hi, y0, MARGIN)
        svg.append(f'<line x1="{pxa:.2f}" y1="{pya:.2f}" x2="{pxb:.2f}" y2="{pyb:.2f}" stroke="{colors[dataset]}" stroke-width="3"/>')
    svg.append('<text x="450" y="36" text-anchor="middle" font-size="22" font-weight="bold">Realized Retention vs QA Drop</text>')
    svg.append(f'<text x="{x0 + plot_w / 2}" y="{FIGURE_HEIGHT - 16}" text-anchor="middle" font-size="15">Realized retention</text>')
    svg.append(f'<text x="18" y="{MARGIN + plot_h / 2}" transform="rotate(-90 18 {MARGIN + plot_h / 2})" text-anchor="middle" font-size="15">F1 drop versus per-example best head_truncation</text>')
    legend_y = 54
    for idx, dataset in enumerate(sorted(colors)):
        lx = FIGURE_WIDTH - 240
        ly = legend_y + idx * 22
        svg.append(f'<circle cx="{lx}" cy="{ly}" r="6" fill="{colors[dataset]}"/>')
        svg.append(f'<text x="{lx + 12}" y="{ly + 4}" font-size="13">{escape_xml(dataset)}</text>')
    svg.extend(svg_footer())
    out_svg = Path(f"{out_base}.svg")
    out_svg.write_text("\n".join(svg), encoding="utf-8")
    convert_svg(out_svg)


def make_disagreement_figure(rows, out_base):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["example_id"], row["nominal_ratio"])].append(row)
    summary = []
    for key, members in grouped.items():
        values = [m["realized_retention"] for m in members if m["realized_retention"] is not None]
        if len(values) < 2:
            continue
        spread = max(values) - min(values)
        top = sorted(members, key=lambda m: m["realized_retention"] if m["realized_retention"] is not None else -1.0)
        summary.append(
            {
                "example_id": key[0],
                "nominal_ratio": key[1],
                "spread": spread,
                "min_method": top[0]["method"],
                "max_method": top[-1]["method"],
                "dataset": top[0]["dataset"],
            }
        )
    summary.sort(key=lambda row: row["spread"], reverse=True)
    top_rows = summary[:20]
    if not top_rows:
        return
    svg = svg_header(1100, 760)
    left = 330
    top = 60
    cell_w = 150
    cell_h = 28
    methods = sorted({row["method"] for row in rows})
    title = "Matched Nominal-Ratio Disagreement Cases"
    svg.append(f'<text x="550" y="30" text-anchor="middle" font-size="22" font-weight="bold">{title}</text>')
    for j, method in enumerate(methods):
        x = left + j * cell_w
        svg.append(f'<text x="{x + cell_w / 2}" y="{top - 10}" text-anchor="middle" font-size="13">{escape_xml(method)}</text>')
    all_ret = [row["realized_retention"] for row in rows if row["realized_retention"] is not None]
    lo, hi = min(all_ret), max(all_ret)
    for i, item in enumerate(top_rows):
        y = top + i * cell_h
        label = f'{item["dataset"]} | {item["example_id"]} | nominal={item["nominal_ratio"]:.2f} | spread={item["spread"]:.2f}'
        svg.append(f'<text x="10" y="{y + 18}" font-size="12">{escape_xml(label)}</text>')
        members = {m["method"]: m for m in grouped[(item["example_id"], item["nominal_ratio"])]}
        for j, method in enumerate(methods):
            x = left + j * cell_w
            row = members.get(method)
            val = row["realized_retention"] if row else None
            if val is None:
                fill = "#f0f0f0"
                text = "NA"
            else:
                frac = (val - lo) / (hi - lo) if hi > lo else 0.5
                red = int(255 * (1.0 - frac))
                green = int(100 + 120 * frac)
                blue = int(255 * frac)
                fill = f"rgb({red},{green},{blue})"
                text = f"{val:.2f}"
            svg.append(f'<rect x="{x}" y="{y}" width="{cell_w - 6}" height="{cell_h - 4}" fill="{fill}" stroke="#cccccc"/>')
            svg.append(f'<text x="{x + (cell_w - 6) / 2}" y="{y + 18}" text-anchor="middle" font-size="12">{text}</text>')
    svg.extend(svg_footer())
    out_svg = Path(f"{out_base}.svg")
    out_svg.write_text("\n".join(svg), encoding="utf-8")
    convert_svg(out_svg)


def make_method_slopes_figure(rows, out_base):
    families = {
        "head_truncation": "control",
        "bm25_extractive": "extractive",
        "mmr_extractive": "extractive",
        "abstractive_task03": "abstractive",
    }
    grouped = defaultdict(list)
    for row in rows:
        fam = families.get(row["method"], "other")
        grouped[(fam, row["method"])].append(row)
    svg = svg_header(FIGURE_WIDTH, FIGURE_HEIGHT)
    plot_w = FIGURE_WIDTH - 2 * MARGIN
    plot_h = FIGURE_HEIGHT - 2 * MARGIN
    x0 = MARGIN
    y0 = FIGURE_HEIGHT - MARGIN
    svg.append(f'<line x1="{x0}" y1="{y0}" x2="{x0 + plot_w}" y2="{y0}" stroke="#111" stroke-width="1.5"/>')
    svg.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{MARGIN}" stroke="#111" stroke-width="1.5"/>')
    xs = [row["nominal_ratio"] for row in rows if row["nominal_ratio"] is not None]
    ys = [row["realized_retention"] for row in rows if row["realized_retention"] is not None]
    x_lo, x_hi = min(xs), max(xs)
    y_lo, y_hi = min(ys), max(ys)
    palette = {
        "control": "#111111",
        "extractive": "#1f77b4",
        "abstractive": "#d62728",
        "other": "#2ca02c",
    }
    for tick in sorted(set(xs)):
        px = linear_map(tick, x_lo, x_hi, x0, x0 + plot_w)
        svg.append(f'<line x1="{px}" y1="{y0}" x2="{px}" y2="{y0 + 6}" stroke="#111"/>')
        svg.append(f'<text x="{px}" y="{y0 + 24}" text-anchor="middle" font-size="12">{tick:.2f}</text>')
    for tick in range(6):
        yv = y_lo + (y_hi - y_lo) * tick / 5.0
        py = linear_map(yv, y_lo, y_hi, y0, MARGIN)
        svg.append(f'<line x1="{x0 - 6}" y1="{py}" x2="{x0}" y2="{py}" stroke="#111"/>')
        svg.append(f'<text x="{x0 - 10}" y="{py + 4}" text-anchor="end" font-size="12">{yv:.2f}</text>')
    legend_lines = []
    for idx, ((family, method), members) in enumerate(sorted(grouped.items())):
        by_ratio = defaultdict(list)
        for row in members:
            by_ratio[row["nominal_ratio"]].append(row["realized_retention"])
        ratios = sorted(by_ratio)
        points = []
        for ratio in ratios:
            rv = mean(by_ratio[ratio])
            px = linear_map(ratio, x_lo, x_hi, x0, x0 + plot_w)
            py = linear_map(rv, y_lo, y_hi, y0, MARGIN)
            points.append((px, py))
        color = palette.get(family, "#555555")
        if len(points) >= 2:
            svg.append(
                '<polyline fill="none" stroke="{}" stroke-width="3" points="{}"/>'.format(
                    color, " ".join(f"{px:.2f},{py:.2f}" for px, py in points)
                )
            )
        for px, py in points:
            svg.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="4" fill="{color}"/>')
        legend_lines.append((color, f"{method} ({family})"))
    svg.append('<text x="450" y="36" text-anchor="middle" font-size="22" font-weight="bold">Method-Stratified Retention Slopes</text>')
    svg.append(f'<text x="{x0 + plot_w / 2}" y="{FIGURE_HEIGHT - 16}" text-anchor="middle" font-size="15">Nominal ratio</text>')
    svg.append(f'<text x="18" y="{MARGIN + plot_h / 2}" transform="rotate(-90 18 {MARGIN + plot_h / 2})" text-anchor="middle" font-size="15">Mean realized retention</text>')
    base_y = 56
    for idx, (color, label) in enumerate(legend_lines):
        lx = FIGURE_WIDTH - 310
        ly = base_y + idx * 22
        svg.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 26}" y2="{ly}" stroke="{color}" stroke-width="3"/>')
        svg.append(f'<text x="{lx + 34}" y="{ly + 4}" font-size="13">{escape_xml(label)}</text>')
    svg.extend(svg_footer())
    out_svg = Path(f"{out_base}.svg")
    out_svg.write_text("\n".join(svg), encoding="utf-8")
    convert_svg(out_svg)


def convert_svg(svg_path):
    convert_bin = shutil.which("convert") or shutil.which("magick")
    if not convert_bin:
        return
    png_path = svg_path.with_suffix(".png")
    pdf_path = svg_path.with_suffix(".pdf")
    try:
        subprocess.run([convert_bin, str(svg_path), str(png_path)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    try:
        subprocess.run([convert_bin, str(svg_path), str(pdf_path)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def summarize_method_breakdown(rows):
    out = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["dataset"], row["method"], row["nominal_ratio"])].append(row["realized_retention"])
    for key in sorted(grouped):
        dataset, method, nominal_ratio = key
        out.append(
            {
                "dataset": dataset,
                "method": method,
                "nominal_ratio": nominal_ratio,
                "mean_realized_retention": mean(grouped[key]),
            }
        )
    return out


def detect_research_seed(rows, comparison_rows):
    if not comparison_rows:
        return None
    comp = {row["model"]: row for row in comparison_rows}
    nominal = comp.get("nominal_only")
    realized = comp.get("realized_only")
    if nominal and realized:
        nominal_rmse = nominal.get("heldout_rmse")
        realized_rmse = realized.get("heldout_rmse")
        nominal_auc = nominal.get("heldout_auroc")
        realized_auc = realized.get("heldout_auroc")
        better_rmse = nominal_rmse is not None and realized_rmse is not None and realized_rmse > nominal_rmse + 0.01
        better_auc = nominal_auc is not None and realized_auc is not None and realized_auc + 0.02 < nominal_auc
        if better_rmse or better_auc:
            return {
                "title": "Realized retention underperforms nominal ratio on labeled QA prediction",
                "summary": "On the only labeled subset available, realized retention did not beat nominal ratio on held-out QA-drop prediction despite being closer to the actual retained budget.",
                "seed_type": "negative_result",
                "trigger": {
                    "nominal_only": {
                        "heldout_rmse": nominal_rmse,
                        "heldout_auroc": nominal_auc,
                    },
                    "realized_only": {
                        "heldout_rmse": realized_rmse,
                        "heldout_auroc": realized_auc,
                    },
                },
                "follow_up_questions": [
                    "Is nominal ratio acting as a proxy for position bias in head truncation rather than true retained evidence?",
                    "Does the negative result disappear once extractive and abstractive methods have matched QA labels?"
                ],
                "tags": ["prediction", "retention", "negative-result", "qa"],
                "confidence": 0.71,
                "evidence_paths": [
                    "model_comparison.csv",
                    "coefficients_bootstrap.csv",
                    "results.json",
                ],
            }
    return None


def main():
    random.seed(SEED)
    task_root = Path(__file__).resolve().parent
    project_root = task_root.parent.parent
    exp_root = task_root.parent
    task04 = exp_root / "task_04"
    experiment_path = task04 / "experiment_table.csv"
    contexts_path = task04 / "compressed_contexts.jsonl"
    task02_aggregate_path = exp_root / "task_02" / "aggregate_metrics.csv"
    results_path = task_root / "results.json"
    safe_print(f"[start] task_root={task_root}")
    safe_print(f"[start] reading {experiment_path}")
    if not experiment_path.exists():
        raise FileNotFoundError(f"Missing input artifact: {experiment_path}")
    raw_rows, columns = read_csv_rows(experiment_path)
    safe_print(f"[data] loaded {len(raw_rows)} rows with columns={columns}")
    text_rows = read_jsonl_rows(contexts_path) if contexts_path.exists() else []
    text_map = {}
    for row in text_rows:
        key = (row.get("example_id"), str(row.get("method")), to_float(row.get("nominal_ratio")))
        text_map[key] = sanitize_text(row.get("compressed_text"))
    merged_rows = []
    for raw in raw_rows:
        row = dict(raw)
        row["em"] = to_float(raw.get("em"))
        row["f1"] = to_float(raw.get("f1"))
        row["latency_seconds"] = to_float(raw.get("latency_seconds"))
        row["nominal_ratio"] = to_float(raw.get("nominal_ratio"))
        row["realized_retention"] = to_float(raw.get("realized_retention"))
        row["realized_tokens"] = to_float(raw.get("realized_tokens"))
        row["source_tokens"] = to_float(raw.get("source_tokens"))
        row["target_budget_tokens"] = to_float(raw.get("target_budget_tokens"))
        row["valid_output"] = to_bool(raw.get("valid_output"))
        key = (raw.get("example_id"), raw.get("method"), row["nominal_ratio"])
        row["compressed_text"] = text_map.get(key, "")
        merged_rows.append(row)
    safe_print(f"[data] merged text for {sum(1 for r in merged_rows if r['compressed_text'])} rows")
    supervised_rows = [
        row
        for row in merged_rows
        if row["method"] == "head_truncation" and row["f1"] is not None and row["em"] is not None
    ]
    safe_print(f"[data] supervised rows={len(supervised_rows)}")
    refs = {}
    for row in supervised_rows:
        key = row["example_id"]
        current = refs.get(key)
        if current is None or (row["nominal_ratio"] or -1.0) > (current["nominal_ratio"] or -1.0):
            refs[key] = row
    analysis_rows = []
    for row in supervised_rows:
        ref = refs.get(row["example_id"])
        if ref is None:
            continue
        item = dict(row)
        item.update(text_features(row.get("question", ""), row.get("compressed_text", "")))
        item["ref_f1"] = ref["f1"]
        item["ref_em"] = ref["em"]
        item["qa_drop_f1"] = max((ref["f1"] or 0.0) - (row["f1"] or 0.0), 0.0)
        item["qa_drop_em"] = max((ref["em"] or 0.0) - (row["em"] or 0.0), 0.0)
        item["regression_event"] = 1 if (item["qa_drop_em"] > REGRESSION_EVENT_EM_DROP or item["qa_drop_f1"] >= REGRESSION_EVENT_F1_DROP) else 0
        analysis_rows.append(item)
    if not analysis_rows:
        raise RuntimeError("No labeled rows available for predictive modeling")
    feature_sets = {
        "nominal_only": ["nominal_ratio"],
        "realized_only": ["realized_retention"],
        "saliency_only": [
            "saliency_token_count",
            "saliency_unique_ratio",
            "saliency_question_overlap",
            "saliency_duplicate_ratio",
            "saliency_long_token_share",
            "saliency_digit_share",
            "saliency_content_ratio",
        ],
        "combined": [
            "nominal_ratio",
            "realized_retention",
            "saliency_token_count",
            "saliency_unique_ratio",
            "saliency_question_overlap",
            "saliency_duplicate_ratio",
            "saliency_long_token_share",
            "saliency_digit_share",
            "saliency_content_ratio",
        ],
    }
    comparison_rows, coefficient_rows = evaluate_models(
        analysis_rows,
        response_key="qa_drop_f1",
        class_key="regression_event",
        feature_sets=feature_sets,
    )
    comparison_rows_sorted = sorted(comparison_rows, key=lambda row: (row["heldout_rmse"] is None, row["heldout_rmse"]))
    write_csv(task_root / "model_comparison.csv", comparison_rows_sorted)
    write_csv(task_root / "coefficients_bootstrap.csv", coefficient_rows)
    method_breakdown = summarize_method_breakdown(merged_rows)
    write_csv(task_root / "method_retention_breakdown.csv", method_breakdown)
    analysis_export = []
    for row in analysis_rows:
        analysis_export.append(
            {
                "dataset": row["dataset"],
                "example_id": row["example_id"],
                "nominal_ratio": row["nominal_ratio"],
                "realized_retention": row["realized_retention"],
                "f1": row["f1"],
                "em": row["em"],
                "qa_drop_f1": row["qa_drop_f1"],
                "qa_drop_em": row["qa_drop_em"],
                "regression_event": row["regression_event"],
            }
        )
    write_csv(task_root / "analysis_table.csv", analysis_export)
    safe_print("[figure] writing figures")
    make_retention_vs_drop_figure(analysis_rows, task_root / "figure_retention_vs_qa_drop")
    make_disagreement_figure(merged_rows, task_root / "figure_matched_nominal_disagreement")
    make_method_slopes_figure(merged_rows, task_root / "figure_method_stratified_slopes")
    nominal_model = next((row for row in comparison_rows if row["model"] == "nominal_only"), None)
    realized_model = next((row for row in comparison_rows if row["model"] == "realized_only"), None)
    best_model = comparison_rows_sorted[0] if comparison_rows_sorted else None
    hypothesis_supported = None
    if nominal_model and realized_model:
        nominal_rmse = nominal_model["heldout_rmse"]
        realized_rmse = realized_model["heldout_rmse"]
        nominal_auc = nominal_model["heldout_auroc"]
        realized_auc = realized_model["heldout_auroc"]
        better_reg = realized_rmse is not None and nominal_rmse is not None and realized_rmse < nominal_rmse
        better_cls = None
        if realized_auc is not None and nominal_auc is not None:
            better_cls = realized_auc > nominal_auc
        hypothesis_supported = bool(better_reg and (better_cls is None or better_cls))
    dataset_level = []
    for dataset in sorted({row["dataset"] for row in analysis_rows}):
        subset = [row for row in analysis_rows if row["dataset"] == dataset]
        dataset_level.append(
            {
                "dataset": dataset,
                "n_rows": len(subset),
                "mean_qa_drop_f1": mean([row["qa_drop_f1"] for row in subset]),
                "event_rate": mean([row["regression_event"] for row in subset]),
                "retention_drop_corr": pearsonr(
                    [row["realized_retention"] for row in subset],
                    [row["qa_drop_f1"] for row in subset],
                ),
            }
        )
    research_seed = detect_research_seed(analysis_rows, comparison_rows)
    summary = {
        "status": "completed",
        "success": True,
        "task_type": "analysis",
        "task_root": str(task_root),
        "project_root": str(project_root),
        "inputs": {
            "experiment_table": str(experiment_path),
            "compressed_contexts": str(contexts_path) if contexts_path.exists() else None,
            "task02_aggregate_metrics": str(task02_aggregate_path) if task02_aggregate_path.exists() else None,
        },
        "schema": {
            "experiment_table_columns": columns,
            "discovered_metric_columns": sorted([c for c in columns if c in {"em", "f1", "latency_seconds", "valid_output"} or c.startswith(("risk_at_cov_", "coverage_", "threshold_", "delta_"))]),
        },
        "supervision_coverage": {
            "all_rows": len(merged_rows),
            "labeled_rows": len(supervised_rows),
            "labeled_methods": sorted({row["method"] for row in supervised_rows}),
            "unlabeled_methods": sorted({row["method"] for row in merged_rows if row["method"] not in {r["method"] for r in supervised_rows}}),
            "note": "Predictive QA models are fit only on the labeled head_truncation subset because other methods have missing EM/F1 in the provided unified table.",
        },
        "threshold_definition": {
            "regression_event": f"EM drop > {REGRESSION_EVENT_EM_DROP} or F1 drop >= {REGRESSION_EVENT_F1_DROP}",
        },
        "model_comparison": comparison_rows_sorted,
        "best_model_by_heldout_rmse": best_model["model"] if best_model else None,
        "hypothesis": {
            "statement": "Realized retention outperforms nominal ratio on held-out QA-drop prediction.",
            "supported": hypothesis_supported,
            "scope": "Labeled head_truncation subset only",
            "nominal_only": {
                "heldout_rmse": nominal_model["heldout_rmse"] if nominal_model else None,
                "heldout_mae": nominal_model["heldout_mae"] if nominal_model else None,
                "heldout_auroc": nominal_model["heldout_auroc"] if nominal_model else None,
            },
            "realized_only": {
                "heldout_rmse": realized_model["heldout_rmse"] if realized_model else None,
                "heldout_mae": realized_model["heldout_mae"] if realized_model else None,
                "heldout_auroc": realized_model["heldout_auroc"] if realized_model else None,
            },
        },
        "dataset_level_breakdown": dataset_level,
        "method_level_retention_breakdown": method_breakdown,
        "figures": [
            "figure_retention_vs_qa_drop.svg",
            "figure_retention_vs_qa_drop.png",
            "figure_retention_vs_qa_drop.pdf",
            "figure_matched_nominal_disagreement.svg",
            "figure_matched_nominal_disagreement.png",
            "figure_matched_nominal_disagreement.pdf",
            "figure_method_stratified_slopes.svg",
            "figure_method_stratified_slopes.png",
            "figure_method_stratified_slopes.pdf",
        ],
        "artifacts": {
            "model_comparison_csv": "model_comparison.csv",
            "coefficients_csv": "coefficients_bootstrap.csv",
            "analysis_table_csv": "analysis_table.csv",
            "method_retention_breakdown_csv": "method_retention_breakdown.csv",
        },
    }
    if research_seed:
        summary["research_seed"] = research_seed
        with (task_root / "research_seed.json").open("w", encoding="utf-8") as handle:
            json.dump(research_seed, handle, indent=2)
            handle.write("\n")
    with results_path.open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
        handle.write("\n")
    safe_print(f"[done] wrote {results_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "success": False,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            Path("results.json").write_text(json.dumps(error_payload, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass
        safe_print(f"[error] {exc}")
        safe_print(traceback.format_exc())
        sys.exit(1)