from __future__ import annotations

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
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
CURRENT_SOURCE_ROOT = EXP_ROOT / "revrun_20260426_095920_r01_task_01"
PRED_SOURCE_ROOT = EXP_ROOT / "revrun_20260420_122434_r01_task_01"
PRED_ROOT = PRED_SOURCE_ROOT / "recalibrated_predictions"
MANIFEST_PATH = CURRENT_SOURCE_ROOT / "retained_unit_manifest.csv"
INVENTORY_PATH = CURRENT_SOURCE_ROOT / "artifact_inventory.csv"
EXCLUSION_PATH = CURRENT_SOURCE_ROOT / "exclusion_summary.csv"
RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
        else:
            raise


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def to_jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, tuple):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def parse_float(x: str | None) -> float | None:
    if x is None or x == "":
        return None
    try:
        return float(x)
    except Exception:
        return None


def quantile(values: list[float], q: float) -> float | None:
    vals = sorted(v for v in values if math.isfinite(v))
    if not vals:
        return None
    if q <= 0:
        return vals[0]
    if q >= 1:
        return vals[-1]
    pos = (len(vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] * (hi - pos) + vals[hi] * (pos - lo)


def mean(values: list[float]) -> float | None:
    vals = [v for v in values if math.isfinite(v)]
    return statistics.fmean(vals) if vals else None


def std(values: list[float]) -> float | None:
    vals = [v for v in values if math.isfinite(v)]
    if len(vals) < 2:
        return 0.0 if vals else None
    return statistics.stdev(vals)


def bootstrap_ci(values: list[float], n_boot: int = 5000, seed: int = 7) -> tuple[float | None, float | None]:
    vals = [v for v in values if math.isfinite(v)]
    if not vals:
        return None, None
    if len(vals) == 1:
        return vals[0], vals[0]
    rng = random.Random(seed)
    draws = []
    n = len(vals)
    for _ in range(n_boot):
        sample = [vals[rng.randrange(n)] for _ in range(n)]
        draws.append(statistics.fmean(sample))
    return quantile(draws, 0.025), quantile(draws, 0.975)


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def wilcoxon_signed_rank(x: list[float], y: list[float]) -> tuple[float | None, float | None, int]:
    diffs = [a - b for a, b in zip(x, y) if math.isfinite(a) and math.isfinite(b) and abs(a - b) > 1e-12]
    n = len(diffs)
    if n == 0:
        return None, None, 0
    abs_sorted = sorted((abs(d), d) for d in diffs)
    ranks = []
    i = 0
    rank = 1
    while i < n:
        j = i
        while j < n and abs_sorted[j][0] == abs_sorted[i][0]:
            j += 1
        avg_rank = (rank + rank + (j - i) - 1) / 2.0
        for k in range(i, j):
            ranks.append((abs_sorted[k][1], avg_rank))
        rank += j - i
        i = j
    w_plus = sum(r for d, r in ranks if d > 0)
    w_minus = sum(r for d, r in ranks if d < 0)
    w = min(w_plus, w_minus)
    mean_w = n * (n + 1) / 4.0
    var_w = n * (n + 1) * (2 * n + 1) / 24.0
    if var_w <= 0:
        return w, 1.0, n
    z = (w - mean_w + 0.5) / math.sqrt(var_w)
    p = 2.0 * min(normal_cdf(z), 1.0 - normal_cdf(z))
    return w, max(0.0, min(1.0, p)), n


def load_manifest() -> list[dict[str, str]]:
    return read_csv_rows(MANIFEST_PATH)


def load_prediction_csv(path: Path) -> dict[str, Any] | None:
    rows = read_csv_rows(path)
    if not rows:
        return None
    header = list(rows[0].keys())
    prob_cols = [c for c in header if c.startswith("prob_")]
    data = []
    y_true: list[int] = []
    y_pred: list[int] = []
    conf: list[float] = []
    for r in rows:
        yt = parse_float(r.get("y_true"))
        yp = parse_float(r.get("prediction"))
        cf = parse_float(r.get("confidence"))
        if yt is None or yp is None or cf is None:
            continue
        y_true.append(int(yt))
        y_pred.append(int(yp))
        conf.append(float(cf))
        probs = [parse_float(r.get(c)) or 0.0 for c in prob_cols]
        data.append(probs)
    return {"y_true": y_true, "y_pred": y_pred, "confidence": conf, "probs": data, "prob_cols": prob_cols, "header": header}


def log_loss(y_true: list[int], probs: list[list[float]]) -> float | None:
    if not y_true or not probs or len(y_true) != len(probs):
        return None
    eps = 1e-15
    losses = []
    for yt, pr in zip(y_true, probs):
        if yt < 0 or yt >= len(pr):
            continue
        p = max(eps, min(1.0 - eps, float(pr[yt])))
        losses.append(-math.log(p))
    return mean(losses)


def accuracy(y_true: list[int], y_pred: list[int]) -> float | None:
    if not y_true:
        return None
    return sum(int(a == b) for a, b in zip(y_true, y_pred)) / len(y_true)


def aurc(y_true: list[int], confidence: list[float], y_pred: list[int]) -> float | None:
    if not y_true:
        return None
    paired = sorted(zip(confidence, y_true, y_pred), key=lambda t: t[0], reverse=True)
    errors = 0
    risks = []
    for i, (_, yt, yp) in enumerate(paired, start=1):
        errors += int(yt != yp)
        risks.append(errors / i)
    return mean(risks)


def ece(y_true: list[int], confidence: list[float], y_pred: list[int], n_bins: int = 10) -> float | None:
    if not y_true:
        return None
    bins = [[] for _ in range(n_bins)]
    for yt, cf, yp in zip(y_true, confidence, y_pred):
        idx = min(n_bins - 1, max(0, int(cf * n_bins)))
        bins[idx].append((yt, cf, yp))
    total = len(y_true)
    score = 0.0
    for b in bins:
        if not b:
            continue
        acc = sum(int(yt == yp) for yt, _, yp in b) / len(b)
        conf = sum(cf for _, cf, _ in b) / len(b)
        score += abs(acc - conf) * (len(b) / total)
    return score


def select_metric(metrics: dict[str, float | None], preferred_prefixes: list[str]) -> tuple[str | None, float | None]:
    for pref in preferred_prefixes:
        for k in metrics:
            if k.startswith(pref) and metrics[k] is not None:
                return k, metrics[k]
    for k, v in metrics.items():
        if v is not None:
            return k, v
    return None, None


def method_label_from_file(stem: str) -> str:
    return {
        "raw_confidence": "raw",
        "global_temperature_scaling": "gts",
        "classwise_temperature_scaling": "cts",
        "shrinkage_classwise_scaling": "scts",
        "frequency_aware_shrinkage": "scts_freq",
        "vector_scaling": "vector_scaling",
    }.get(stem, stem)


def svg_sensitivity_plot(rows: list[dict[str, Any]], out_path: Path) -> None:
    if not rows:
        out_path.write_text("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='400'></svg>", encoding="utf-8")
        return
    width, height = 900, 500
    left, right, top, bottom = 80, 30, 40, 60
    plot_w, plot_h = width - left - right, height - top - bottom
    xs = sorted({float(r["fraction"]) for r in rows if r.get("fraction") is not None})
    methods = sorted({r["method"] for r in rows})
    ys = [float(r["metric_value"]) for r in rows if r.get("metric_value") is not None]
    if not xs or not ys:
        out_path.write_text("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='400'></svg>", encoding="utf-8")
        return
    y_min, y_max = min(ys), max(ys)
    if y_min == y_max:
        y_min -= 1.0
        y_max += 1.0
    colors = ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"]
    def x_map(v: float) -> float:
        return left + (v - min(xs)) / (max(xs) - min(xs) or 1.0) * plot_w
    def y_map(v: float) -> float:
        return top + (y_max - v) / (y_max - y_min) * plot_h
    lines = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>",
             "<rect width='100%' height='100%' fill='white'/>",
             f"<text x='{left}' y='24' font-family='sans-serif' font-size='18'>Calibration-size sensitivity</text>",
             f"<line x1='{left}' y1='{top+plot_h}' x2='{left+plot_w}' y2='{top+plot_h}' stroke='black'/>",
             f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top+plot_h}' stroke='black'/>"]
    for i, fx in enumerate(xs):
        x = x_map(fx)
        lines.append(f"<line x1='{x:.2f}' y1='{top+plot_h}' x2='{x:.2f}' y2='{top+plot_h+5}' stroke='black'/>")
        lines.append(f"<text x='{x:.2f}' y='{top+plot_h+20}' text-anchor='middle' font-family='sans-serif' font-size='12'>{fx:g}</text>")
    for i in range(6):
        val = y_min + (y_max - y_min) * i / 5.0
        y = y_map(val)
        lines.append(f"<line x1='{left-5}' y1='{y:.2f}' x2='{left}' y2='{y:.2f}' stroke='black'/>")
        lines.append(f"<text x='{left-8}' y='{y+4:.2f}' text-anchor='end' font-family='sans-serif' font-size='12'>{val:.3f}</text>")
    for idx, method in enumerate(methods):
        pts = sorted((float(r["fraction"]), float(r["metric_value"])) for r in rows if r["method"] == method and r.get("metric_value") is not None)
        if not pts:
            continue
        color = colors[idx % len(colors)]
        path = " ".join(f"{x_map(x):.2f},{y_map(y):.2f}" for x, y in pts)
        lines.append(f"<polyline fill='none' stroke='{color}' stroke-width='2' points='{path}'/>")
        for x, y in pts:
            lines.append(f"<circle cx='{x_map(x):.2f}' cy='{y_map(y):.2f}' r='3' fill='{color}'/>")
        lines.append(f"<text x='{left+plot_w+8}' y='{top+16+idx*16}' font-family='sans-serif' font-size='12' fill='{color}'>{method}</text>")
    lines.append("</svg>")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    safe_print("Loading manifest and prediction artifacts...")
    if not MANIFEST_PATH.exists():
        safe_print(f"Missing manifest: {MANIFEST_PATH}")
        return 1

    manifest = load_manifest()
    rows_out: list[dict[str, Any]] = []
    pairwise_rows: list[dict[str, Any]] = []
    sensitivity_rows: list[dict[str, Any]] = []
    per_unit: list[dict[str, Any]] = []
    available_units: list[dict[str, Any]] = []

    for r in manifest:
        run_name = r.get("run_name", "")
        if not run_name:
            continue
        run_dir = PRED_ROOT / run_name
        if not run_dir.exists():
            continue
        method_files = sorted(run_dir.glob("*.csv"))
        if not method_files:
            continue
        unit_metrics: dict[str, dict[str, float | None]] = {}
        unit_data: dict[str, dict[str, Any]] = {}
        for p in method_files:
            method = method_label_from_file(p.stem.split("__")[0] if "__" in p.stem else p.stem)
            parsed = load_prediction_csv(p)
            if parsed is None:
                continue
            y_true = parsed["y_true"]
            y_pred = parsed["y_pred"]
            conf = parsed["confidence"]
            probs = parsed["probs"]
            metrics = {
                "accuracy": accuracy(y_true, y_pred),
                "nll": log_loss(y_true, probs),
                "aurc": aurc(y_true, conf, y_pred),
                "ece": ece(y_true, conf, y_pred),
                "n": float(len(y_true)),
            }
            unit_metrics[method] = metrics
            unit_data[method] = parsed
        if "raw" not in unit_metrics or "gts" not in unit_metrics:
            continue
        available_units.append({"run_name": run_name, "dataset_slug": r.get("dataset_slug"), "model_name": r.get("model_name"), "seed": r.get("seed"), "methods": sorted(unit_metrics)})
        for method, metrics in unit_metrics.items():
            per_unit.append({
                "run_name": run_name,
                "dataset_slug": r.get("dataset_slug"),
                "model_name": r.get("model_name"),
                "seed": r.get("seed"),
                "method": method,
                **metrics,
            })
        # sensitivity: subsample calibration examples and score calibration NLL for fixed method outputs
        calib_counts = []
        for method, parsed in unit_data.items():
            if method not in {"raw", "gts", "cts", "scts", "scts_freq", "vector_scaling"}:
                continue
            n = len(parsed["y_true"])
            if n < 5:
                continue
            idxs = list(range(n))
            rng = random.Random(hash((run_name, method)) & 0xFFFFFFFF)
            for frac in [0.1, 0.25, 0.5, 1.0]:
                k = max(1, int(round(n * frac)))
                sample = [idxs[i] for i in rng.sample(idxs, k)]
                sample_y = [parsed["y_true"][i] for i in sample]
                sample_probs = [parsed["probs"][i] for i in sample]
                sensitivity_rows.append({
                    "run_name": run_name,
                    "method": method,
                    "fraction": frac,
                    "n_cal": k,
                    "metric_name": "calibration_nll",
                    "metric_value": log_loss(sample_y, sample_probs),
                })
                calib_counts.append(k)
        if calib_counts:
            pass

    if not per_unit:
        safe_print("No comparable prediction artifacts found.")
        RESULTS_PATH.write_text(json.dumps({"status": "no_data"}, indent=2), encoding="utf-8")
        return 0

    # summarize methods
    method_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in per_unit:
        method_groups[row["method"]].append(row)
    method_summary = []
    for method, rows in sorted(method_groups.items()):
        vals_nll = [float(r["nll"]) for r in rows if r.get("nll") is not None]
        vals_aurc = [float(r["aurc"]) for r in rows if r.get("aurc") is not None]
        vals_acc = [float(r["accuracy"]) for r in rows if r.get("accuracy") is not None]
        nll_ci = bootstrap_ci(vals_nll)
        aurc_ci = bootstrap_ci(vals_aurc)
        acc_ci = bootstrap_ci(vals_acc)
        method_summary.append({
            "method": method,
            "n_units": len(rows),
            "accuracy_mean": mean(vals_acc),
            "accuracy_std": std(vals_acc),
            "accuracy_ci_low": acc_ci[0],
            "accuracy_ci_high": acc_ci[1],
            "nll_mean": mean(vals_nll),
            "nll_std": std(vals_nll),
            "nll_ci_low": nll_ci[0],
            "nll_ci_high": nll_ci[1],
            "aurc_mean": mean(vals_aurc),
            "aurc_std": std(vals_aurc),
            "aurc_ci_low": aurc_ci[0],
            "aurc_ci_high": aurc_ci[1],
        })

    # paired comparisons vs raw and gts
    base_by_run = {}
    for row in per_unit:
        base_by_run.setdefault((row["run_name"], row["method"]), row)
    compare_methods = sorted({r["method"] for r in per_unit if r["method"] not in {"raw", "gts"}})
    for method in compare_methods:
        m_rows = [r for r in per_unit if r["method"] == method]
        raw_pairs = []
        gts_pairs = []
        for r in m_rows:
            raw = base_by_run.get((r["run_name"], "raw"))
            gts = base_by_run.get((r["run_name"], "gts"))
            if raw:
                raw_pairs.append((r, raw))
            if gts:
                gts_pairs.append((r, gts))
        for base_name, pairs in [("raw", raw_pairs), ("gts", gts_pairs)]:
            for metric in ["nll", "aurc", "accuracy"]:
                a = [float(x[0][metric]) for x in pairs if x[0].get(metric) is not None and x[1].get(metric) is not None]
                b = [float(x[1][metric]) for x in pairs if x[0].get(metric) is not None and x[1].get(metric) is not None]
                if not a:
                    continue
                diffs = [x - y for x, y in zip(a, b)]
                w, p, n = wilcoxon_signed_rank(a, b)
                pairwise_rows.append({
                    "method": method,
                    "baseline": base_name,
                    "metric": metric,
                    "n_pairs": n,
                    "delta_mean": mean(diffs),
                    "delta_ci_low": bootstrap_ci(diffs)[0],
                    "delta_ci_high": bootstrap_ci(diffs)[1],
                    "wilcoxon_stat": w,
                    "wilcoxon_p": p,
                })

    # sensitivity summary
    sens_summary = []
    sens_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in sensitivity_rows:
        sens_groups[(r["method"], r["fraction"])].append(r)
    for (method, frac), rows in sorted(sens_groups.items(), key=lambda t: (t[0][0], t[0][1])):
        vals = [float(r["metric_value"]) for r in rows if r.get("metric_value") is not None]
        sens_summary.append({
            "method": method,
            "fraction": frac,
            "n_runs": len(rows),
            "metric_name": "calibration_nll",
            "metric_mean": mean(vals),
            "metric_std": std(vals),
            "metric_ci_low": bootstrap_ci(vals)[0],
            "metric_ci_high": bootstrap_ci(vals)[1],
        })

    # notes / seed
    notes = []
    seed = []
    if any(r["delta_mean"] is not None and r["delta_mean"] > 0 for r in pairwise_rows if r["baseline"] == "gts" and r["metric"] in {"nll", "aurc"}):
        seed.append({
            "title": "Some calibrated methods are not consistently better than GTS on retained units",
            "summary": "Paired deltas against GTS are not uniformly negative across retained units, so the main comparison should be treated as descriptive unless supported by the paired uncertainty intervals.",
            "seed_type": "contradiction_or_reversal",
            "trigger": "positive paired deltas against gts on at least one core metric",
            "follow_up_questions": [
                "Does the reversal concentrate in a dataset family or model family?",
                "Does it persist after restricting to the largest calibration fractions?"
            ],
            "tags": ["calibration", "paired-test", "robustness"],
            "confidence": 0.74,
            "evidence_paths": ["paired_method_deltas.csv", "per_unit_method_metrics.csv"],
        })
    notes.append("Confirmatory only where paired CIs exclude zero and Wilcoxon p-values are small; otherwise interpret as descriptive.")
    if sensitivity_rows:
        notes.append("Calibration-size sensitivity is based on subsampled calibration examples scored with stored predictions, not refit calibration models.")

    # write outputs
    write_csv(ROOT / "per_unit_method_metrics.csv", per_unit, ["run_name", "dataset_slug", "model_name", "seed", "method", "accuracy", "nll", "aurc", "ece", "n"])
    write_csv(ROOT / "per_method_metrics.csv", method_summary, ["method", "n_units", "accuracy_mean", "accuracy_std", "accuracy_ci_low", "accuracy_ci_high", "nll_mean", "nll_std", "nll_ci_low", "nll_ci_high", "aurc_mean", "aurc_std", "aurc_ci_low", "aurc_ci_high"])
    write_csv(ROOT / "paired_method_deltas.csv", pairwise_rows, ["method", "baseline", "metric", "n_pairs", "delta_mean", "delta_ci_low", "delta_ci_high", "wilcoxon_stat", "wilcoxon_p"])
    write_csv(ROOT / "calibration_size_sensitivity.csv", sens_summary, ["method", "fraction", "n_runs", "metric_name", "metric_mean", "metric_std", "metric_ci_low", "metric_ci_high"])
    svg_sensitivity_plot(sens_summary, ROOT / "calibration_size_sensitivity.svg")

    results = {
        "n_units": len(available_units),
        "n_per_unit_rows": len(per_unit),
        "method_summary": method_summary,
        "paired_comparisons": pairwise_rows,
        "calibration_size_sensitivity": sens_summary,
        "notes": notes,
    }
    if seed:
        results["research_seeds"] = seed
        with RESEARCH_SEED_PATH.open("w", encoding="utf-8") as f:
            json.dump(to_jsonable(seed[0] if len(seed) == 1 else seed), f, indent=2, sort_keys=True)
    with RESULTS_PATH.open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(results), f, indent=2, sort_keys=True)
    safe_print(f"Wrote {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())