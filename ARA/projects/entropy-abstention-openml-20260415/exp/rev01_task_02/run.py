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
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        return int(obj)
    if isinstance(obj, float):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def safe_float(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return float("nan")


def safe_int(value: Any) -> int:
    try:
        return int(float(value))
    except Exception as exc:
        raise ValueError(f"Could not parse integer from {value!r}") from exc


def script_root() -> Path:
    return Path(__file__).resolve().parent


def repo_root() -> Path:
    return script_root().parent.parent


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


def mean(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return float(sum(vals) / len(vals)) if vals else float("nan")


def pearson(x: Sequence[float], y: Sequence[float]) -> float:
    xs = [float(v) for v in x]
    ys = [float(v) for v in y]
    if len(xs) < 2:
        return float("nan")
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    denx = math.sqrt(sum((a - mx) ** 2 for a in xs))
    deny = math.sqrt(sum((b - my) ** 2 for b in ys))
    if denx == 0 or deny == 0:
        return float("nan")
    return float(num / (denx * deny))


def rankdata(values: Sequence[float]) -> List[float]:
    items = sorted((float(v), i) for i, v in enumerate(values))
    ranks = [0.0] * len(items)
    i = 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1][0] == items[i][0]:
            j += 1
        rank = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[items[k][1]] = rank
        i = j + 1
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) < 2:
        return float("nan")
    return pearson(rankdata(x), rankdata(y))


def trapz(x: Sequence[float], y: Sequence[float]) -> float:
    if len(x) < 2:
        return float("nan")
    total = 0.0
    for i in range(1, len(x)):
        total += (float(x[i]) - float(x[i - 1])) * (float(y[i]) + float(y[i - 1])) / 2.0
    return float(total)


def row_max(probs: List[List[float]]) -> List[float]:
    return [max(row) for row in probs]


def argmax_row(probs: List[List[float]]) -> List[int]:
    out = []
    for row in probs:
        best_i = 0
        best_v = row[0]
        for i, v in enumerate(row[1:], start=1):
            if v > best_v:
                best_i = i
                best_v = v
        out.append(best_i)
    return out


def normalize_rows(probs: List[List[float]]) -> List[List[float]]:
    out = []
    for row in probs:
        s = sum(row)
        if not math.isfinite(s) or s <= 0:
            raise ValueError("Invalid probability row")
        out.append([float(v) / s for v in row])
    return out


def entropy_rows(probs: List[List[float]]) -> List[float]:
    out = []
    for row in probs:
        val = 0.0
        for p in row:
            p = min(max(float(p), 1e-15), 1.0)
            val -= p * math.log(p)
        out.append(val)
    return out


def top2_margin_rows(probs: List[List[float]]) -> List[float]:
    out = []
    for row in probs:
        top1 = -1.0
        top2 = -1.0
        for v in row:
            v = float(v)
            if v >= top1:
                top2 = top1
                top1 = v
            elif v > top2:
                top2 = v
        out.append(top1 - top2 if top2 >= 0 else 0.0)
    return out


def brier_score(probs: List[List[float]], y_true: Sequence[int]) -> float:
    if not probs:
        return float("nan")
    total = 0.0
    for row, y in zip(probs, y_true):
        s = 0.0
        for i, p in enumerate(row):
            target = 1.0 if i == y else 0.0
            s += (float(p) - target) ** 2
        total += s
    return float(total / len(probs))


def ece_score(probs: List[List[float]], y_true: Sequence[int], n_bins: int = 10) -> float:
    if not probs:
        return float("nan")
    conf = row_max(probs)
    pred = argmax_row(probs)
    correct = [1.0 if p == y else 0.0 for p, y in zip(pred, y_true)]
    bins = [i / n_bins for i in range(n_bins + 1)]
    total = 0.0
    n = len(probs)
    for i in range(n_bins):
        if i < n_bins - 1:
            idx = [j for j, c in enumerate(conf) if bins[i] <= c < bins[i + 1]]
        else:
            idx = [j for j, c in enumerate(conf) if bins[i] <= c <= bins[i + 1]]
        if not idx:
            continue
        bin_acc = sum(correct[j] for j in idx) / len(idx)
        bin_conf = sum(conf[j] for j in idx) / len(idx)
        total += (len(idx) / n) * abs(bin_conf - bin_acc)
    return float(total)


def confidence_metrics(y_true: Sequence[int], probs: List[List[float]]) -> Dict[str, float]:
    pred = argmax_row(probs)
    conf = row_max(probs)
    correct = [1.0 if p == y else 0.0 for p, y in zip(pred, y_true)]
    return {
        "accuracy": mean(correct),
        "ece": ece_score(probs, y_true),
        "brier": brier_score(probs, y_true),
        "mean_max_probability": mean(conf),
        "mean_entropy": mean(entropy_rows(probs)),
    }


def monotonic_temperature_transform(probs: List[List[float]], temperature: float) -> List[List[float]]:
    out = []
    for row in probs:
        logs = [math.log(min(max(float(p), 1e-15), 1.0)) / temperature for p in row]
        m = max(logs)
        exps = [math.exp(v - m) for v in logs]
        s = sum(exps)
        out.append([v / s for v in exps])
    return out


def monotonic_power_transform(probs: List[List[float]], power: float) -> List[List[float]]:
    out = []
    for row in probs:
        vals = [min(max(float(p), 1e-15), 1.0) ** power for p in row]
        s = sum(vals)
        out.append([v / s for v in vals])
    return out


def load_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_prediction_file(path: Path) -> Tuple[Dict[str, List[Any]], List[str]]:
    rows = load_csv_rows(path)
    if not rows:
        raise ValueError(f"Empty prediction file: {path}")
    columns = list(rows[0].keys())
    prob_cols = [c for c in columns if c.startswith("prob_")]
    if not prob_cols:
        raise KeyError(f"{path} has no prob_* columns")
    data: Dict[str, List[Any]] = {c: [] for c in columns}
    for row in rows:
        for col in columns:
            data[col].append(row[col])
    return data, prob_cols


def to_probs(data: Dict[str, List[Any]], prob_cols: List[str]) -> List[List[float]]:
    probs = [[safe_float(data[c][i]) for c in prob_cols] for i in range(len(data[prob_cols[0]]))]
    return normalize_rows(probs)


def reference_score_from_schema(rows: List[Dict[str, str]]) -> str:
    candidates = ["max_probability", "confidence", "top1_probability", "top2_margin", "entropy"]
    if not rows:
        return "none"
    cols = rows[0].keys()
    for c in candidates:
        if c in cols:
            return c
    return "derived_max_probability"


def load_score_schema(path: Path) -> Dict[str, List[str]]:
    rows = load_csv_rows(path)
    if not rows:
        return {}
    cols = list(rows[0].keys())
    families = {
        "risk_at_cov": sorted([c for c in cols if c.startswith("risk_at_cov_")], key=lambda x: safe_float(x.rsplit("_", 1)[-1])),
        "coverage": sorted([c for c in cols if c.startswith("coverage_")], key=lambda x: safe_float(x.rsplit("_", 1)[-1])),
        "threshold": sorted([c for c in cols if c.startswith("threshold_")], key=lambda x: x),
        "delta": sorted([c for c in cols if c.startswith("delta_")], key=lambda x: x),
    }
    return families


@dataclass
class ExampleArtifact:
    dataset_slug: str
    model_name: str
    pred_path: Path
    score_path: Optional[Path]


def find_artifacts() -> List[ExampleArtifact]:
    base = repo_root() / "exp" / "task_02" / "outputs"
    if not base.exists():
        return []
    artifacts: List[ExampleArtifact] = []
    for pred_path in sorted(base.glob("*/*/predictions/test_predictions.csv")):
        parts = pred_path.parts
        dataset_slug = parts[-4]
        model_name = parts[-3]
        score_path = pred_path.parent / "test_scores.csv"
        artifacts.append(ExampleArtifact(dataset_slug, model_name, pred_path, score_path if score_path.exists() else None))
    return artifacts


def selective_metrics_from_order(
    y_true: Sequence[int],
    probs: List[List[float]],
    order: Sequence[int],
    coverage_grid: Sequence[float],
) -> Dict[str, Any]:
    pred = argmax_row(probs)
    correct = [1.0 if p == y else 0.0 for p, y in zip(pred, y_true)]
    n = len(y_true)
    cov_vals: List[float] = []
    risk_vals: List[float] = []
    acc_vals: List[float] = []
    out: Dict[str, Any] = {}
    for cov in coverage_grid:
        k = min(max(int(math.ceil(float(cov) * n)), 1), n)
        accepted = list(order[:k])
        acc = mean([correct[i] for i in accepted]) if accepted else float("nan")
        risk = float(1.0 - acc) if accepted else float("nan")
        actual_cov = len(accepted) / n if n else float("nan")
        cov_vals.append(actual_cov)
        risk_vals.append(risk)
        acc_vals.append(acc)
        key = f"{cov:.2f}"
        out[f"coverage_{key}"] = actual_cov
        out[f"risk_at_cov_{key}"] = risk
        out[f"accuracy_at_cov_{key}"] = acc
    out["aurc"] = trapz(cov_vals, risk_vals)
    out["coverage_error"] = mean([abs(a - mean(correct)) for a in acc_vals])
    out["risk_at_full_coverage"] = 1.0 - mean(correct)
    out["accuracy"] = mean(correct)
    return out


def build_variants(raw_probs: List[List[float]]) -> List[Tuple[str, List[List[float]]]]:
    variants: List[Tuple[str, List[List[float]]]] = [("raw", raw_probs)]
    for t in [0.5, 0.75, 1.25, 1.5, 2.0, 3.0]:
        variants.append((f"temperature_{t:g}", monotonic_temperature_transform(raw_probs, t)))
    for p in [0.5, 0.75, 1.25, 1.5, 2.0, 3.0]:
        variants.append((f"power_{p:g}", monotonic_power_transform(raw_probs, p)))
    return variants


def summarize_variant(
    dataset_slug: str,
    model_name: str,
    variant_name: str,
    y_true: Sequence[int],
    raw_probs: List[List[float]],
    variant_probs: List[List[float]],
    coverage_grid: Sequence[float],
) -> Dict[str, Any]:
    raw_conf = row_max(raw_probs)
    var_conf = row_max(variant_probs)
    raw_order = sorted(range(len(raw_conf)), key=lambda i: (-raw_conf[i], i))
    var_order = sorted(range(len(var_conf)), key=lambda i: (-var_conf[i], i))
    raw_metrics = confidence_metrics(y_true, raw_probs)
    var_metrics = confidence_metrics(y_true, variant_probs)
    fixed_raw = selective_metrics_from_order(y_true, raw_probs, raw_order, coverage_grid)
    fixed_var = selective_metrics_from_order(y_true, variant_probs, raw_order, coverage_grid)
    reranked_var = selective_metrics_from_order(y_true, variant_probs, var_order, coverage_grid)
    pred_raw = argmax_row(raw_probs)
    pred_var = argmax_row(variant_probs)
    row = {
        "dataset_slug": dataset_slug,
        "model_name": model_name,
        "variant": variant_name,
        "n_examples": len(y_true),
        "raw_accuracy": mean([1.0 if p == y else 0.0 for p, y in zip(pred_raw, y_true)]),
        "variant_accuracy": mean([1.0 if p == y else 0.0 for p, y in zip(pred_var, y_true)]),
        "spearman_raw_vs_variant_confidence": spearman(raw_conf, var_conf),
        "spearman_raw_vs_variant_top2_margin": spearman(top2_margin_rows(raw_probs), top2_margin_rows(variant_probs)),
        "ece_raw": raw_metrics["ece"],
        "ece_variant": var_metrics["ece"],
        "brier_raw": raw_metrics["brier"],
        "brier_variant": var_metrics["brier"],
        "mean_max_probability_raw": raw_metrics["mean_max_probability"],
        "mean_max_probability_variant": var_metrics["mean_max_probability"],
        "mean_entropy_raw": raw_metrics["mean_entropy"],
        "mean_entropy_variant": var_metrics["mean_entropy"],
        "accuracy_fixed_raw_order": fixed_raw["accuracy"],
        "accuracy_fixed_variant_order": fixed_var["accuracy"],
        "accuracy_reranked_variant_order": reranked_var["accuracy"],
        "aurc_fixed_raw_order": fixed_raw["aurc"],
        "aurc_fixed_variant_order": fixed_var["aurc"],
        "aurc_reranked_variant_order": reranked_var["aurc"],
        "coverage_error_fixed_raw_order": fixed_raw["coverage_error"],
        "coverage_error_fixed_variant_order": fixed_var["coverage_error"],
        "coverage_error_reranked_variant_order": reranked_var["coverage_error"],
        "delta_ece": var_metrics["ece"] - raw_metrics["ece"],
        "delta_brier": var_metrics["brier"] - raw_metrics["brier"],
        "delta_accuracy": mean([1.0 if p == y else 0.0 for p, y in zip(pred_var, y_true)])
        - mean([1.0 if p == y else 0.0 for p, y in zip(pred_raw, y_true)]),
        "delta_aurc_fixed_order": fixed_var["aurc"] - fixed_raw["aurc"],
        "delta_aurc_reranked_order": reranked_var["aurc"] - fixed_raw["aurc"],
        "delta_coverage_error_fixed_order": fixed_var["coverage_error"] - fixed_raw["coverage_error"],
        "delta_coverage_error_reranked_order": reranked_var["coverage_error"] - fixed_raw["coverage_error"],
    }
    for cov in coverage_grid:
        key = f"{cov:.2f}"
        row[f"risk_at_cov_raw_{key}"] = fixed_raw[f"risk_at_cov_{key}"]
        row[f"risk_at_cov_variant_{key}"] = fixed_var[f"risk_at_cov_{key}"]
        row[f"delta_risk_at_cov_{key}"] = fixed_var[f"risk_at_cov_{key}"] - fixed_raw[f"risk_at_cov_{key}"]
        row[f"delta_risk_at_cov_reranked_{key}"] = reranked_var[f"risk_at_cov_{key}"] - fixed_raw[f"risk_at_cov_{key}"]
    return row


def choose_threshold_summary(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[float, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(float(row["spearman_threshold"]), []).append(row)
    out = []
    for thr in sorted(grouped):
        g = grouped[thr]
        out.append(
            {
                "spearman_threshold": thr,
                "n_variants": len(g),
                "calibration_only_share": mean([1.0 if r["is_calibration_only"] else 0.0 for r in g]),
                "mean_delta_ece": mean([r["delta_ece"] for r in g]),
                "mean_delta_aurc_fixed_order": mean([r["delta_aurc_fixed_order"] for r in g]),
                "mean_abs_delta_risk_fixed_order": mean([abs(r["delta_aurc_fixed_order"]) for r in g]),
                "mean_spearman": mean([r["spearman_raw_vs_variant_confidence"] for r in g]),
            }
        )
    return out


def svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def make_svg_plot(variant_rows: List[Dict[str, Any]], threshold_rows: List[Dict[str, Any]], out_path: Path) -> None:
    width, height = 1100, 420
    left_margin, top_margin = 70, 40
    plot_w, plot_h = 440, 300
    gap = 80

    def scale_x(v: float, xmin: float, xmax: float, x0: float) -> float:
        if xmax == xmin:
            return x0 + plot_w / 2
        return x0 + (v - xmin) / (xmax - xmin) * plot_w

    def scale_y(v: float, ymin: float, ymax: float, y0: float) -> float:
        if ymax == ymin:
            return y0 + plot_h / 2
        return y0 + plot_h - (v - ymin) / (ymax - ymin) * plot_h

    xs = [float(r["spearman_raw_vs_variant_confidence"]) for r in variant_rows if math.isfinite(float(r["spearman_raw_vs_variant_confidence"]))]
    ys = [float(r["delta_ece"]) for r in variant_rows if math.isfinite(float(r["delta_ece"]))]
    xmin, xmax = (min(xs), max(xs)) if xs else (0.0, 1.0)
    ymin, ymax = (min(ys), max(ys)) if ys else (-1.0, 1.0)
    if xmin == xmax:
        xmin, xmax = xmin - 1e-6, xmax + 1e-6
    if ymin == ymax:
        ymin, ymax = ymin - 1e-6, ymax + 1e-6
    tx = [float(r["spearman_threshold"]) for r in threshold_rows]
    ty = [float(r["calibration_only_share"]) for r in threshold_rows]
    tminx, tmaxx = (min(tx), max(tx)) if tx else (0.0, 1.0)
    tminy, tmaxy = 0.0, 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="white"/>',
        f'<text x="{left_margin}" y="24" font-family="sans-serif" font-size="16" font-weight="bold">Fixed-ranking calibration transforms</text>',
    ]
    x0 = left_margin
    y0 = top_margin + 20
    x1 = x0 + plot_w
    y1 = y0 + plot_h
    x2 = x1 + gap
    # axes
    for x, y in [(x0, y0), (x2, y0)]:
        parts.append(f'<rect x="{x}" y="{y}" width="{plot_w}" height="{plot_h}" fill="none" stroke="#333" stroke-width="1"/>')
    parts.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#333" stroke-width="1"/>')
    parts.append(f'<line x1="{x2}" y1="{y1}" x2="{x2 + plot_w}" y2="{y1}" stroke="#333" stroke-width="1"/>')
    # scatter points
    for r in variant_rows:
        sp = safe_float(r["spearman_raw_vs_variant_confidence"])
        de = safe_float(r["delta_ece"])
        if not (math.isfinite(sp) and math.isfinite(de)):
            continue
        cx = scale_x(sp, xmin, xmax, x0)
        cy = scale_y(de, ymin, ymax, y0)
        radius = max(2.0, min(7.0, abs(safe_float(r["delta_aurc_fixed_order"])) * 15.0 + 2.0))
        parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="#1f77b4" fill-opacity="0.7"/>')
    parts.append(f'<line x1="{scale_x(1.0, xmin, xmax, x0):.2f}" y1="{y0}" x2="{scale_x(1.0, xmin, xmax, x0):.2f}" y2="{y1}" stroke="#444" stroke-width="1" stroke-dasharray="5,4"/>')
    parts.append(f'<line x1="{x0}" y1="{scale_y(0.0, ymin, ymax, y0):.2f}" x2="{x1}" y2="{scale_y(0.0, ymin, ymax, y0):.2f}" stroke="#444" stroke-width="1"/>')
    parts.append(f'<text x="{x0}" y="{height - 18}" font-family="sans-serif" font-size="12">Spearman(raw confidence, transformed confidence)</text>')
    parts.append(f'<text x="{x0 - 55}" y="{y0 + 10}" font-family="sans-serif" font-size="12" transform="rotate(-90 {x0 - 55},{y0 + 10})">Delta ECE</text>')
    # threshold line chart
    px0 = x2
    parts.append(f'<polyline fill="none" stroke="#d62728" stroke-width="2" points="{" ".join(f"{scale_x(t, tminx, tmaxx, px0):.2f},{scale_y(safe_float(v), tminy, tmaxy, y0):.2f}" for t, v in zip(tx, ty))}"/>')
    for t, v in zip(tx, ty):
        parts.append(f'<circle cx="{scale_x(t, tminx, tmaxx, px0):.2f}" cy="{scale_y(safe_float(v), tminy, tmaxy, y0):.2f}" r="3.5" fill="#d62728"/>')
    parts.append(f'<text x="{px0}" y="{height - 18}" font-family="sans-serif" font-size="12">Spearman threshold</text>')
    parts.append(f'<text x="{px0 - 55}" y="{y0 + 10}" font-family="sans-serif" font-size="12" transform="rotate(-90 {px0 - 55},{y0 + 10})">Calibration-only share</text>')
    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def main() -> None:
    out_dir = script_root()
    results_path = out_dir / "results.json"
    try:
        safe_print("Locating benchmark artifacts")
        artifacts = find_artifacts()
        if not artifacts:
            raise FileNotFoundError("No task_02 prediction artifacts found under exp/task_02/outputs")

        coverage_grid = [round(i / 10.0, 2) for i in range(1, 11)]
        variant_rows: List[Dict[str, Any]] = []
        per_dataset_rows: List[Dict[str, Any]] = []
        schema_rows: List[Dict[str, Any]] = []

        for art in artifacts:
            safe_print(f"Processing {art.dataset_slug}/{art.model_name}")
            pred_data, prob_cols = load_prediction_file(art.pred_path)
            raw_probs = to_probs(pred_data, prob_cols)
            y_true = [safe_int(v) for v in pred_data["true_label_index"]]
            variants = build_variants(raw_probs)
            dataset_variant_rows: List[Dict[str, Any]] = []
            for variant_name, variant_probs in variants:
                row = summarize_variant(
                    art.dataset_slug,
                    art.model_name,
                    variant_name,
                    y_true,
                    raw_probs,
                    variant_probs,
                    coverage_grid,
                )
                variant_rows.append(row)
                dataset_variant_rows.append(row)

            dframe = dataset_variant_rows
            raw_row = next(r for r in dframe if r["variant"] == "raw")
            per_dataset_rows.append(
                {
                    "dataset_slug": art.dataset_slug,
                    "model_name": art.model_name,
                    "n_variants": len(dframe),
                    "raw_accuracy": raw_row["raw_accuracy"],
                    "best_delta_ece": min(r["delta_ece"] for r in dframe),
                    "best_delta_aurc_fixed_order": min(r["delta_aurc_fixed_order"] for r in dframe),
                    "max_spearman": max(r["spearman_raw_vs_variant_confidence"] for r in dframe if math.isfinite(r["spearman_raw_vs_variant_confidence"])),
                    "min_spearman": min(r["spearman_raw_vs_variant_confidence"] for r in dframe if math.isfinite(r["spearman_raw_vs_variant_confidence"])),
                    "calibration_only_count_at_0p95": sum(1 for r in dframe if math.isfinite(r["spearman_raw_vs_variant_confidence"]) and r["spearman_raw_vs_variant_confidence"] >= 0.95),
                    "calibration_only_count_at_1p0": sum(1 for r in dframe if math.isfinite(r["spearman_raw_vs_variant_confidence"]) and r["spearman_raw_vs_variant_confidence"] >= 1.0),
                }
            )

            if art.score_path is not None:
                score_rows = load_csv_rows(art.score_path)
                if score_rows:
                    schema = load_score_schema(art.score_path)
                    score_cols = []
                    for fam_cols in schema.values():
                        score_cols.extend(fam_cols)
                    schema_rows.append(
                        {
                            "dataset_slug": art.dataset_slug,
                            "model_name": art.model_name,
                            "reference_score_column": reference_score_from_schema(score_rows),
                            "score_columns": "|".join(score_cols),
                        }
                    )

        variant_rows.sort(key=lambda r: (r["delta_ece"], r["delta_aurc_fixed_order"], r["dataset_slug"], r["model_name"], r["variant"]))
        threshold_levels = [round(i / 20.0, 2) for i in range(21)]
        sweep_rows: List[Dict[str, Any]] = []
        fixed_subset = [r for r in variant_rows if r["variant"] != "raw"]
        for thr in threshold_levels:
            for row in fixed_subset:
                spearman_val = row["spearman_raw_vs_variant_confidence"]
                is_cal = math.isfinite(spearman_val) and spearman_val >= thr
                sweep_rows.append(
                    {
                        "dataset_slug": row["dataset_slug"],
                        "model_name": row["model_name"],
                        "variant": row["variant"],
                        "spearman_threshold": thr,
                        "spearman_raw_vs_variant_confidence": spearman_val,
                        "is_calibration_only": bool(is_cal or abs(spearman_val - thr) <= 1e-12),
                        "delta_ece": row["delta_ece"],
                        "delta_aurc_fixed_order": row["delta_aurc_fixed_order"],
                        "delta_coverage_error_fixed_order": row["delta_coverage_error_fixed_order"],
                    }
                )
        threshold_summary = choose_threshold_summary(sweep_rows)
        calibration_only_share_095 = mean([1.0 if (math.isfinite(r["spearman_raw_vs_variant_confidence"]) and r["spearman_raw_vs_variant_confidence"] >= 0.95) else 0.0 for r in fixed_subset])
        calibration_only_share_100 = mean([1.0 if (math.isfinite(r["spearman_raw_vs_variant_confidence"]) and r["spearman_raw_vs_variant_confidence"] >= 1.0 - 1e-12) else 0.0 for r in fixed_subset])
        unchanged_selective_share = mean([1.0 if abs(r["delta_aurc_fixed_order"]) < 1e-12 else 0.0 for r in fixed_subset])

        write_csv(out_dir / "fixed_ranking_variant_summary.csv", variant_rows)
        write_csv(out_dir / "threshold_sensitivity.csv", threshold_summary)
        write_csv(out_dir / "per_dataset_summary.csv", per_dataset_rows)
        if schema_rows:
            write_csv(out_dir / "score_schema_scan.csv", schema_rows)
        make_svg_plot(variant_rows, threshold_summary, out_dir / "fixed_ranking_sensitivity.svg")

        result = {
            "status": "success",
            "project_root": str(repo_root()),
            "task_dir": str(out_dir),
            "artifact_count": len(artifacts),
            "variant_count": len(variant_rows),
            "datasets": sorted({r["dataset_slug"] for r in variant_rows}),
            "models": sorted({r["model_name"] for r in variant_rows}),
            "selective_ablation": {
                "fixed_ranking_share_with_no_selective_change": unchanged_selective_share,
                "share_with_spearman_ge_0p95": calibration_only_share_095,
                "share_with_spearman_ge_1p0": calibration_only_share_100,
                "fixed_ranking_mean_delta_ece": mean([r["delta_ece"] for r in fixed_subset]),
                "fixed_ranking_mean_delta_aurc": mean([r["delta_aurc_fixed_order"] for r in fixed_subset]),
            },
            "threshold_sensitivity": {
                "threshold_grid": threshold_levels,
                "summary": threshold_summary,
            },
            "metric_schema": {
                "risk_at_cov_columns": [c for c in (variant_rows[0].keys() if variant_rows else []) if c.startswith("risk_at_cov_")],
                "has_risk_at_cov_family": any(c.startswith("risk_at_cov_") for c in (variant_rows[0].keys() if variant_rows else [])),
            },
            "artifacts": {
                "fixed_ranking_variant_summary.csv": str(out_dir / "fixed_ranking_variant_summary.csv"),
                "threshold_sensitivity.csv": str(out_dir / "threshold_sensitivity.csv"),
                "per_dataset_summary.csv": str(out_dir / "per_dataset_summary.csv"),
                "score_schema_scan.csv": str(out_dir / "score_schema_scan.csv") if schema_rows else None,
                "fixed_ranking_sensitivity.svg": str(out_dir / "fixed_ranking_sensitivity.svg"),
            },
        }
        write_json(results_path, result)
        safe_print(f"Wrote {results_path}")
    except Exception as exc:
        payload = {"status": "error", "error": str(exc), "traceback": traceback.format_exc()}
        try:
            write_json(results_path, payload)
        except Exception:
            pass
        safe_print(json.dumps(payload, default=json_default))
        sys.exit(1)


if __name__ == "__main__":
    main()