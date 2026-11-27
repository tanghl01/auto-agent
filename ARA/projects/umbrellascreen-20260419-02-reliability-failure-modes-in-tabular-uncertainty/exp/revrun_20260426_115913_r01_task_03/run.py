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
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


ORIG_PRINT = print
PRINT_ENABLED = True
BOOTSTRAP_SAMPLES = 1000


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        ORIG_PRINT(*args, **kwargs)
    except (BrokenPipeError, OSError) as exc:
        if isinstance(exc, BrokenPipeError) or getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (set, tuple)):
        return list(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def to_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if value is None or value == "":
            return default
        x = float(value)
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except Exception:
        return default


def to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def to_bool(value: Any, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y"}


def discover_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_inputs(project_root: Path, cwd: Path) -> Dict[str, Optional[Path]]:
    candidates = {
        "artifact_inventory": [
            cwd / "artifact_inventory.csv",
            project_root / "exp" / "revrun_20260426_115913_r01_task_01" / "artifact_inventory.csv",
        ],
        "missingness_stats": [
            cwd / "missingness_stats_by_dataset_split.csv",
            project_root / "exp" / "revrun_20260426_115913_r01_task_01" / "missingness_stats_by_dataset_split.csv",
        ],
        "calibration_metrics": [
            cwd / "baseline_comparison_by_dataset.csv",
            project_root / "exp" / "task_03" / "calibration_metrics.json",
        ],
        "calibration_size_sensitivity": [
            cwd / "calibration_size_sensitivity.csv",
            project_root / "exp" / "task_03" / "calibration_size_sensitivity.csv",
        ],
        "summary_tables": [
            project_root / "exp" / "task_04" / "summary_tables.csv",
        ],
    }
    out: Dict[str, Optional[Path]] = {}
    for key, paths in candidates.items():
        found = next((p for p in paths if p.exists()), None)
        out[key] = found
    return out


def summarize_numeric(values: Sequence[float]) -> Dict[str, Optional[float]]:
    arr = [v for v in values if v is not None and not math.isnan(v)]
    if not arr:
        return {"n": 0, "mean": None, "median": None, "std": None, "min": None, "max": None}
    return {
        "n": len(arr),
        "mean": float(statistics.fmean(arr)),
        "median": float(statistics.median(arr)),
        "std": float(statistics.pstdev(arr)) if len(arr) > 1 else 0.0,
        "min": float(min(arr)),
        "max": float(max(arr)),
    }


def paired_bootstrap_ci(a: Sequence[float], b: Sequence[float], stat_fn, seed: int = 0, n_samples: int = BOOTSTRAP_SAMPLES) -> Dict[str, Optional[float]]:
    a_arr = [float(x) for x in a]
    b_arr = [float(x) for x in b]
    n = min(len(a_arr), len(b_arr))
    if n == 0:
        return {"estimate": None, "ci_low": None, "ci_high": None}
    a_arr = a_arr[:n]
    b_arr = b_arr[:n]
    rng = random.Random(seed)
    stats = []
    for _ in range(n_samples):
        sample = [rng.randrange(n) for _ in range(n)]
        stats.append(float(stat_fn([a_arr[i] for i in sample], [b_arr[i] for i in sample])))
    stats.sort()
    lo_idx = max(0, int(0.025 * (len(stats) - 1)))
    hi_idx = min(len(stats) - 1, int(0.975 * (len(stats) - 1)))
    return {
        "estimate": float(stat_fn(a_arr, b_arr)),
        "ci_low": float(stats[lo_idx]),
        "ci_high": float(stats[hi_idx]),
    }


def collect_method_rows(calibration_metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    raw = calibration_metrics.get("raw_baseline", {})
    for split_key in ("overall_calibration_metrics", "overall_test_metrics"):
        metrics = raw.get(split_key, {})
        rows.append(
            {
                "dataset_slug": "__overall__",
                "dataset_name": "__overall__",
                "split_name": "calibration" if "calibration" in split_key else "test",
                "method": "raw_baseline",
                "method_family": "baseline",
                "missingness_severity": "global",
                "regime_name": "observed",
                **{k: to_float(v, None) for k, v in metrics.items()},
            }
        )
    for dataset_slug, per_dataset in raw.get("per_dataset_metrics", {}).items():
        for split_name in ("calibration", "test"):
            metrics = per_dataset.get(split_name, {})
            row = {
                "dataset_slug": dataset_slug,
                "dataset_name": "",
                "split_name": split_name,
                "method": "raw_baseline",
                "method_family": "baseline",
                "missingness_severity": "global",
                "regime_name": "observed",
            }
            row.update({k: to_float(v, None) for k, v in metrics.items()})
            rows.append(row)
    for method, payload in calibration_metrics.get("methods", {}).items():
        family = "missingness_conditional" if method.startswith("conditional_") else "global"
        severity = {
            "conditional_score_only": "score_only",
            "conditional_score_plus_missing_fraction": "missing_fraction",
            "conditional_score_plus_all_missingness": "all_missingness",
        }.get(method, "global")
        for dataset_slug, per_dataset in payload.get("per_dataset_metrics", {}).items():
            for split_name in ("calibration", "test"):
                metrics = per_dataset.get(split_name, {})
                row = {
                    "dataset_slug": dataset_slug,
                    "dataset_name": "",
                    "split_name": split_name,
                    "method": method,
                    "method_family": family,
                    "missingness_severity": severity,
                    "regime_name": "observed",
                }
                row.update({k: to_float(v, None) for k, v in metrics.items()})
                rows.append(row)
    return rows


def parse_table_rows(path: Path) -> List[Dict[str, Any]]:
    rows = read_csv(path)
    out = []
    for row in rows:
        parsed = dict(row)
        for key in list(parsed.keys()):
            if key in {"dataset_slug", "dataset_name", "regime_name", "split_name", "method", "method_family", "missingness_severity", "table_name", "artifact_path"}:
                continue
            parsed[key] = to_float(parsed[key], parsed[key])
        out.append(parsed)
    return out


def build_missingness_table(missingness_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keyed: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in missingness_rows:
        keyed[(row.get("dataset_slug", ""), row.get("split_name", ""))].append(row)
    out = []
    for (dataset_slug, split_name), group in sorted(keyed.items()):
        fractions = [to_float(r.get("fraction_missing"), None) for r in group]
        entropies = [to_float(r.get("mask_pattern_entropy"), None) for r in group]
        unique_masks = [to_int(r.get("unique_masks"), None) for r in group]
        out.append(
            {
                "dataset_slug": dataset_slug,
                "split_name": split_name,
                "n_records": len(group),
                "fraction_missing_mean": summarize_numeric([v for v in fractions if v is not None])["mean"],
                "fraction_missing_max": summarize_numeric([v for v in fractions if v is not None])["max"],
                "unique_masks_min": summarize_numeric([float(v) for v in unique_masks if v is not None])["min"],
                "mask_pattern_entropy_mean": summarize_numeric([v for v in entropies if v is not None])["mean"],
                "degenerate_missingness": any(to_bool(r.get("degenerate_missingness"), False) for r in group),
                "collapse_conditional_calibration": any(to_bool(r.get("collapse_conditional_calibration"), False) for r in group),
                "requires_synthetic_masking_control": any(to_bool(r.get("requires_synthetic_masking_control"), False) for r in group),
                "source": ";".join(sorted({str(r.get("source", "")) for r in group if r.get("source")})),
            }
        )
    return out


def infer_confirmatory(row: Dict[str, Any], missingness_lookup: Dict[Tuple[str, str], Dict[str, Any]]) -> str:
    miss = missingness_lookup.get((row.get("dataset_slug", ""), row.get("split_name", "")), {})
    if row.get("method_family") == "missingness_conditional" and (miss.get("degenerate_missingness") or miss.get("collapse_conditional_calibration")):
        return "descriptive"
    if to_float(row.get("n_examples"), 0.0) is not None and to_float(row.get("n_examples"), 0.0) < 50:
        return "descriptive"
    return "confirmatory"


def build_per_dataset_results(rows: List[Dict[str, Any]], missingness_lookup: Dict[Tuple[str, str], Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for row in rows:
        key = (row.get("dataset_slug", ""), row.get("split_name", ""), row.get("method", ""))
        if key not in grouped:
            grouped[key] = dict(row)
    out = []
    for key in sorted(grouped):
        row = dict(grouped[key])
        row["evidence_mode"] = infer_confirmatory(row, missingness_lookup)
        out.append(row)
    return out


def compute_method_comparison(rows: List[Dict[str, Any]], metric: str = "nll") -> Dict[str, Any]:
    grouped: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        grouped[(row.get("dataset_slug", ""), row.get("split_name", ""))][row.get("method", "")] = row
    comparisons = []
    for (dataset_slug, split_name), methods in grouped.items():
        if "raw_baseline" not in methods or methods["raw_baseline"].get(metric) is None:
            continue
        base = methods["raw_baseline"][metric]
        for method, row in methods.items():
            if method == "raw_baseline" or row.get(metric) is None:
                continue
            comparisons.append(
                {
                    "dataset_slug": dataset_slug,
                    "split_name": split_name,
                    "method": method,
                    "delta_metric": float(row[metric] - base),
                    "baseline_metric": float(base),
                    "method_metric": float(row[metric]),
                }
            )
    return {"comparisons": comparisons, "summary": summarize_numeric([c["delta_metric"] for c in comparisons])}


def select_available_columns(rows: List[Dict[str, Any]], prefix: str) -> List[str]:
    return sorted({k for row in rows for k in row if k.startswith(prefix)})


def escape_xml(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def method_color(method: str) -> str:
    return {
        "raw_baseline": "#777777",
        "temperature_scaling": "#4c78a8",
        "isotonic_regression": "#f58518",
        "beta_calibration": "#54a24b",
        "conditional_score_only": "#e45756",
        "conditional_score_plus_missing_fraction": "#72b7b2",
        "conditional_score_plus_all_missingness": "#b279a2",
    }.get(method, "#4c78a8")


def svg_header(width: int, height: int, title: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        '<rect width="100%" height="100%" fill="white"/>\n'
        f'<text x="{width/2:.1f}" y="34" text-anchor="middle" font-size="22" font-family="sans-serif">{escape_xml(title)}</text>\n'
    )


def svg_axes(width: int, height: int, margin: int) -> str:
    return (
        f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#222" stroke-width="2" />\n'
        f'<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#222" stroke-width="2" />\n'
    )


def svg_labels(width: int, height: int, xlab: str, ylab: str) -> str:
    s = ""
    if xlab:
        s += f'<text x="{width/2:.1f}" y="{height-20}" text-anchor="middle" font-size="18" font-family="sans-serif">{escape_xml(xlab)}</text>\n'
    if ylab:
        s += f'<text x="26" y="{height/2:.1f}" text-anchor="middle" font-size="18" font-family="sans-serif" transform="rotate(-90 26 {height/2:.1f})">{escape_xml(ylab)}</text>\n'
    return s


def svg_footer() -> str:
    return "</svg>\n"


def make_missingness_plot(rows: List[Dict[str, Any]], out_path: Path) -> None:
    if not rows:
        out_path.write_text("", encoding="utf-8")
        return
    top = sorted(rows, key=lambda r: (r.get("fraction_missing_mean") or 0.0, r.get("dataset_slug", "")), reverse=True)[:20]
    labels = [f"{r['dataset_slug']}|{r['split_name']}" for r in top]
    values = [r.get("fraction_missing_mean") or 0.0 for r in top]
    width, height = 1100, 700
    margin = 110
    plot_w = width - 2 * margin
    plot_h = height - 2 * margin
    row_h = plot_h / max(1, len(labels))
    svg = svg_header(width, height, "Missingness statistics by dataset split")
    svg += svg_axes(width, height, margin)
    max_v = max(values) if values else 1.0
    for i, (label, value) in enumerate(zip(labels[::-1], values[::-1])):
        y = margin + i * row_h
        bar_h = max(10.0, row_h * 0.65)
        bar_w = 0.0 if max_v <= 0 else (value / max_v) * plot_w
        svg += f'<text x="{margin-12}" y="{y + bar_h*0.72:.2f}" text-anchor="end" font-size="16" font-family="sans-serif">{escape_xml(label)}</text>\n'
        svg += f'<rect x="{margin}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" fill="#4c78a8" />\n'
        svg += f'<text x="{margin + bar_w + 8:.2f}" y="{y + bar_h*0.72:.2f}" font-size="14" font-family="sans-serif">{value:.3f}</text>\n'
    svg += svg_labels(width, height, "Fraction missing", "")
    svg += svg_footer()
    out_path.write_text(svg, encoding="utf-8")


def make_delta_plot(comparisons: List[Dict[str, Any]], out_path: Path, metric_name: str) -> None:
    if not comparisons:
        out_path.write_text("", encoding="utf-8")
        return
    methods = sorted({c["method"] for c in comparisons})
    width, height = 1000, 560
    margin = 90
    plot_w = width - 2 * margin
    plot_h = height - 2 * margin
    vals_all = [c["delta_metric"] for c in comparisons]
    lo, hi = min(vals_all), max(vals_all)
    if lo == hi:
        lo -= 1.0
        hi += 1.0

    def sy(v: float) -> float:
        return height - margin - ((v - lo) / (hi - lo)) * plot_h

    svg = svg_header(width, height, f"Per-dataset {metric_name} deltas")
    svg += svg_axes(width, height, margin)
    svg += f'<line x1="{margin}" y1="{sy(0.0):.2f}" x2="{width-margin}" y2="{sy(0.0):.2f}" stroke="#000" stroke-width="2" />\n'
    for i, method in enumerate(methods):
        vals = sorted(c["delta_metric"] for c in comparisons if c["method"] == method)
        if not vals:
            continue
        x = margin + (i + 0.5) * (plot_w / len(methods))
        q1 = vals[int(0.25 * (len(vals) - 1))]
        med = vals[int(0.50 * (len(vals) - 1))]
        q3 = vals[int(0.75 * (len(vals) - 1))]
        mn, mx = vals[0], vals[-1]
        svg += f'<line x1="{x:.2f}" y1="{sy(mn):.2f}" x2="{x:.2f}" y2="{sy(mx):.2f}" stroke="#333" stroke-width="2" />\n'
        svg += f'<rect x="{x-18:.2f}" y="{sy(q3):.2f}" width="36" height="{max(2.0, sy(q1)-sy(q3)):.2f}" fill="{method_color(method)}" fill-opacity="0.35" stroke="{method_color(method)}" />\n'
        svg += f'<line x1="{x-18:.2f}" y1="{sy(med):.2f}" x2="{x+18:.2f}" y2="{sy(med):.2f}" stroke="{method_color(method)}" stroke-width="3" />\n'
        svg += f'<text x="{x:.2f}" y="{height-margin+30}" text-anchor="middle" font-size="13" font-family="sans-serif" transform="rotate(25 {x:.2f},{height-margin+30})">{escape_xml(method)}</text>\n'
    svg += svg_labels(width, height, f"Delta {metric_name} vs raw baseline", "")
    svg += svg_footer()
    out_path.write_text(svg, encoding="utf-8")


def make_reliability_plot(rows: List[Dict[str, Any]], out_path: Path) -> None:
    cov_cols = [c for c in select_available_columns(rows, "realized_coverage_")]
    risk_cols = [c for c in select_available_columns(rows, "risk_at_cov_")]
    if not cov_cols or not risk_cols:
        out_path.write_text("", encoding="utf-8")
        return
    width, height = 900, 620
    margin = 80
    plot_w = width - 2 * margin
    plot_h = height - 2 * margin
    svg = svg_header(width, height, "Risk-coverage curves")
    svg += svg_axes(width, height, margin)
    for method in sorted({r.get("method", "") for r in rows}):
        if method == "raw_baseline":
            continue
        subset = [r for r in rows if r.get("method") == method and r.get("dataset_slug") != "__overall__" and r.get("split_name") == "test"]
        if not subset:
            continue
        x, y = [], []
        for cov_col, risk_col in zip(sorted(cov_cols), sorted(risk_cols)):
            xv = [to_float(r.get(cov_col), None) for r in subset]
            yv = [to_float(r.get(risk_col), None) for r in subset]
            xv = [v for v in xv if v is not None]
            yv = [v for v in yv if v is not None]
            if xv and yv:
                x.append(float(statistics.fmean(xv)))
                y.append(float(statistics.fmean(yv)))
        if x and y:
            pts = []
            for xv, yv in zip(x, y):
                sx = margin + xv * plot_w
                sy = height - margin - yv * plot_h
                pts.append(f"{sx:.2f},{sy:.2f}")
            svg += f'<polyline fill="none" stroke="{method_color(method)}" stroke-width="3" points="{" ".join(pts)}" />\n'
    svg += f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{margin}" stroke="#000" stroke-dasharray="8,6" stroke-width="2" />\n'
    svg += svg_labels(width, height, "Realized coverage", "Risk")
    svg += svg_footer()
    out_path.write_text(svg, encoding="utf-8")


def maybe_make_research_seed(missingness_rows: List[Dict[str, Any]], comparisons: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    degenerate = [r for r in missingness_rows if to_bool(r.get("degenerate_missingness"), False)]
    cond = [c for c in comparisons if c["method"].startswith("conditional_") and c["delta_metric"] > 0]
    if not degenerate or not cond:
        return None
    top = max(cond, key=lambda c: c["delta_metric"])
    return {
        "title": "Conditional calibration can degrade on degenerate missingness splits",
        "summary": "A missingness-conditioned method underperformed the raw baseline on at least one dataset split flagged as degenerate, suggesting the conditional signal may collapse into noise when mask diversity is absent.",
        "seed_type": "negative_subgroup_reversal",
        "trigger": {
            "dataset_slug": top["dataset_slug"],
            "split_name": top["split_name"],
            "method": top["method"],
            "delta_metric": top["delta_metric"],
        },
        "follow_up_questions": [
            "Does the reversal persist when the conditional features are removed or regularized?",
            "Can a mask-diversity threshold predict when conditional calibration is safe to deploy?",
            "Is the effect stronger for calibration than test splits?",
        ],
        "tags": ["missingness", "calibration", "subgroup reversal", "degenerate masks"],
        "confidence": "medium",
        "evidence_paths": ["table_missingness_statistics.csv", "table_per_dataset_results.csv", "results.json"],
    }


def main() -> int:
    root = discover_project_root()
    safe_print(f"project_root={root}")
    inputs = resolve_inputs(root, Path.cwd())
    artifact_rows = read_csv(inputs["artifact_inventory"]) if inputs["artifact_inventory"] else []
    missingness_rows = read_csv(inputs["missingness_stats"]) if inputs["missingness_stats"] else []
    calibration_metrics = None
    if inputs["calibration_metrics"] and inputs["calibration_metrics"].suffix == ".json":
        calibration_metrics = load_json(inputs["calibration_metrics"])
    else:
        fallback = root / "exp" / "task_03" / "calibration_metrics.json"
        if fallback.exists():
            calibration_metrics = load_json(fallback)
    if calibration_metrics is None:
        raise FileNotFoundError("Could not locate calibration_metrics.json")

    summary_rows_full: List[Dict[str, Any]] = []
    if inputs["summary_tables"] and inputs["summary_tables"].exists():
        summary_rows_full = parse_table_rows(inputs["summary_tables"])
    method_rows = collect_method_rows(calibration_metrics)
    if summary_rows_full:
        method_rows.extend(summary_rows_full)
    missingness_table = build_missingness_table(missingness_rows)
    missingness_lookup = {(r["dataset_slug"], r["split_name"]): r for r in missingness_table}
    per_dataset_rows = build_per_dataset_results(method_rows, missingness_lookup)
    comparison = compute_method_comparison(per_dataset_rows, "nll")
    research_seed = maybe_make_research_seed(missingness_table, comparison["comparisons"])

    per_dataset_out = [dict(r, confirmatory_status=r.get("evidence_mode", "descriptive")) for r in per_dataset_rows]
    summary_rows = [
        {
            "dataset_slug": r.get("dataset_slug"),
            "split_name": r.get("split_name"),
            "method": r.get("method"),
            "nll": r.get("nll"),
            "brier": r.get("brier"),
            "ece_15": r.get("ece_15"),
            "accuracy": r.get("accuracy"),
            "confirmatory_status": r.get("confirmatory_status"),
        }
        for r in per_dataset_out
    ]

    write_csv(Path("table_missingness_statistics.csv"), missingness_table, list(missingness_table[0].keys()) if missingness_table else ["dataset_slug", "split_name"])
    write_csv(Path("table_per_dataset_results.csv"), per_dataset_out, sorted({k for row in per_dataset_out for k in row}))
    write_csv(Path("final_results_summary.csv"), summary_rows, list(summary_rows[0].keys()) if summary_rows else ["dataset_slug"])

    results = {
        "status": "success",
        "project_root": str(root),
        "inputs": {k: str(v) if v else None for k, v in inputs.items()},
        "artifact_inventory_rows": len(artifact_rows),
        "missingness_rows": len(missingness_rows),
        "per_dataset_rows": len(per_dataset_rows),
        "missingness_table_rows": len(missingness_table),
        "comparison_summary": comparison["summary"],
        "available_metric_prefixes": {
            "realized_coverage": sorted({k for row in per_dataset_rows for k in row if k.startswith("realized_coverage_")}),
            "risk_at_cov": sorted({k for row in per_dataset_rows for k in row if k.startswith("risk_at_cov_")}),
            "threshold_at_cov": sorted({k for row in per_dataset_rows for k in row if k.startswith("threshold_at_cov_")}),
        },
        "confirmatory_notes": {
            "confirmatory": "Global observed-regime comparisons are treated as confirmatory when missingness is non-degenerate.",
            "descriptive": "Conditional methods on degenerate missingness splits are treated as descriptive only.",
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        write_json(Path("research_seed.json"), research_seed)

    write_json(Path("results.json"), results)
    write_json(Path("final_results_summary.json"), results)

    make_missingness_plot(missingness_table, Path("missingness_statistics.svg"))
    make_delta_plot(comparison["comparisons"], Path("per_dataset_nll_deltas.svg"), "NLL")
    make_reliability_plot(per_dataset_rows, Path("risk_coverage_curves.svg"))

    safe_print("wrote outputs:", "results.json", "final_results_summary.csv", "final_results_summary.json", "table_missingness_statistics.csv", "table_per_dataset_results.csv")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        safe_print("ERROR:", exc)
        traceback.print_exc()
        raise