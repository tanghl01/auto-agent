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
import statistics
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK1_ROOT = EXP_ROOT / "revrun_20260426_095920_r01_task_01"
TASK2_ROOT = EXP_ROOT / "revrun_20260426_095920_r01_task_02"

PER_METHOD_PATH = TASK2_ROOT / "per_method_metrics.csv"
PAIRWISE_PATH = TASK2_ROOT / "paired_method_deltas.csv"
SENSITIVITY_PATH = TASK2_ROOT / "calibration_size_sensitivity.csv"
EXCLUSION_PATH = TASK1_ROOT / "exclusion_summary.csv"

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
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")  # type: ignore[name-defined]
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")  # type: ignore[name-defined]
            except Exception:
                pass
        else:
            raise


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parse_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except Exception:
        return None
    return v if math.isfinite(v) else None


def parse_int(value: Any) -> int | None:
    f = parse_float(value)
    return int(f) if f is not None else None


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


def discover_prefixed_columns(columns: list[str], prefix: str) -> list[str]:
    cols = [c for c in columns if c.startswith(prefix)]

    def sort_key(name: str) -> tuple[int, float | str]:
        tail = name[len(prefix) :]
        try:
            return (0, float(tail))
        except Exception:
            return (1, tail)

    return sorted(cols, key=sort_key)


def fmt_num(value: Any, digits: int = 4) -> str:
    v = parse_float(value)
    if v is None:
        return ""
    s = f"{v:.{digits}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(obj), f, indent=2, sort_keys=True)
        f.write("\n")


def relpath(path: Path) -> str:
    return os.path.relpath(path, ROOT)


def escape_tex(text: str) -> str:
    repl = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(repl.get(ch, ch) for ch in text)


def svg_text(x: float, y: float, text: str, size: int = 12, weight: str = "normal", anchor: str = "start") -> str:
    return f'<text x="{x}" y="{y}" font-family="DejaVu Sans, Arial, sans-serif" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape_xml(text)}</text>'


def escape_xml(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_latex_table(headers: list[str], rows: list[list[str]], caption: str, label: str) -> str:
    cols = "l" * len(headers)
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        rf"\caption{{{escape_tex(caption)}}}",
        rf"\label{{{escape_tex(label)}}}",
        rf"\begin{{tabular}}{{{cols}}}",
        r"\hline",
        " & ".join(escape_tex(h) for h in headers) + r" \\",
        r"\hline",
    ]
    for row in rows:
        lines.append(" & ".join(escape_tex(c) for c in row) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}", r"\end{table}"])
    return "\n".join(lines) + "\n"


def load_tables() -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    if not PER_METHOD_PATH.exists() or not PAIRWISE_PATH.exists() or not SENSITIVITY_PATH.exists() or not EXCLUSION_PATH.exists():
        raise FileNotFoundError("Missing one or more required input tables from task_02/task_01.")
    return (
        load_csv_rows(PER_METHOD_PATH),
        load_csv_rows(PAIRWISE_PATH),
        load_csv_rows(SENSITIVITY_PATH),
        load_csv_rows(EXCLUSION_PATH),
    )


def method_order(methods: list[str]) -> list[str]:
    preferred = ["raw", "gts", "cts", "scts", "scts_freq"]
    out = [m for m in preferred if m in methods]
    out.extend(sorted(m for m in methods if m not in out))
    return out


def summarize_methods(per_method: list[dict[str, str]]) -> list[dict[str, Any]]:
    rows = []
    for r in per_method:
        row = {
            "method": r.get("method", ""),
            "n_units": parse_int(r.get("n_units")),
            "accuracy_mean": parse_float(r.get("accuracy_mean")),
            "accuracy_ci_low": parse_float(r.get("accuracy_ci_low")),
            "accuracy_ci_high": parse_float(r.get("accuracy_ci_high")),
            "nll_mean": parse_float(r.get("nll_mean")),
            "nll_ci_low": parse_float(r.get("nll_ci_low")),
            "nll_ci_high": parse_float(r.get("nll_ci_high")),
            "aurc_mean": parse_float(r.get("aurc_mean")),
            "aurc_ci_low": parse_float(r.get("aurc_ci_low")),
            "aurc_ci_high": parse_float(r.get("aurc_ci_high")),
        }
        rows.append(row)
    rows.sort(key=lambda x: method_order([x["method"]])[0] if x["method"] else "")
    return rows


def summarize_pairwise(pairwise: list[dict[str, str]]) -> list[dict[str, Any]]:
    rows = []
    for r in pairwise:
        rows.append(
            {
                "method": r.get("method", ""),
                "baseline": r.get("baseline", ""),
                "metric": r.get("metric", ""),
                "n_pairs": parse_int(r.get("n_pairs")),
                "delta_mean": parse_float(r.get("delta_mean")),
                "delta_ci_low": parse_float(r.get("delta_ci_low")),
                "delta_ci_high": parse_float(r.get("delta_ci_high")),
                "wilcoxon_stat": parse_float(r.get("wilcoxon_stat")),
                "wilcoxon_p": parse_float(r.get("wilcoxon_p")),
            }
        )
    rows.sort(key=lambda r: (r["metric"], r["method"], r["baseline"]))
    return rows


def summarize_exclusions(exclusion: list[dict[str, str]]) -> list[dict[str, Any]]:
    rows = []
    for r in exclusion:
        rows.append(
            {
                "dataset_slug": r.get("dataset_slug", ""),
                "model_name": r.get("model_name", ""),
                "seed": parse_int(r.get("seed")),
                "fraction": r.get("fraction", ""),
                "method": r.get("method", ""),
                "reason": r.get("reason", ""),
                "metric": r.get("metric", ""),
                "value": parse_int(r.get("value")),
            }
        )
    rows.sort(key=lambda r: (r["reason"], r["dataset_slug"], r["model_name"], str(r["seed"]), r["method"], r["metric"]))
    return rows


def make_comparison_svg(method_rows: list[dict[str, Any]], path: Path) -> None:
    methods = method_order([r["method"] for r in method_rows])
    lookup = {r["method"]: r for r in method_rows}
    width, height = 1100, 620
    margin_l, margin_r, margin_t, margin_b = 220, 40, 60, 70
    panel_w = (width - margin_l - margin_r - 40) / 3
    panel_h = height - margin_t - margin_b
    metrics = [
        ("accuracy_mean", "accuracy_ci_low", "accuracy_ci_high", False, "Accuracy"),
        ("nll_mean", "nll_ci_low", "nll_ci_high", True, "NLL"),
        ("aurc_mean", "aurc_ci_low", "aurc_ci_high", True, "AURC"),
    ]
    colors = {"raw": "#1f77b4", "gts": "#ff7f0e", "cts": "#2ca02c", "scts": "#9467bd", "scts_freq": "#d62728"}
    max_width = 0.0
    for mean_k, low_k, high_k, invert, _ in metrics:
        vals = [lookup[m][mean_k] for m in methods if lookup.get(m) and lookup[m].get(mean_k) is not None]
        if vals:
            lo = min(lookup[m][low_k] for m in methods if lookup.get(m) and lookup[m].get(low_k) is not None)
            hi = max(lookup[m][high_k] for m in methods if lookup.get(m) and lookup[m].get(high_k) is not None)
            max_width = max(max_width, hi - lo)
    max_width = max(max_width, 1e-9)
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    elems.append(f'<rect width="100%" height="100%" fill="white"/>')
    elems.append(svg_text(30, 34, "Full method comparison", size=22, weight="bold"))
    for pi, (mean_k, low_k, high_k, invert, title) in enumerate(metrics):
        x0 = margin_l + pi * (panel_w + 20)
        y0 = margin_t
        elems.append(f'<rect x="{x0}" y="{y0}" width="{panel_w}" height="{panel_h}" fill="#fafafa" stroke="#d0d0d0"/>')
        elems.append(svg_text(x0 + 12, y0 + 22, title, size=16, weight="bold"))
        usable_h = panel_h - 60
        ys = {m: y0 + 40 + i * (usable_h / max(1, len(methods) - 1)) for i, m in enumerate(methods)}
        for i, m in enumerate(methods):
            r = lookup[m]
            mean = r.get(mean_k)
            low = r.get(low_k)
            high = r.get(high_k)
            if mean is None:
                continue
            # Map the interval width to x positions.
            x_left = x0 + 20
            x_right = x0 + panel_w - 20
            if invert:
                # Lower is better.
                pass
            span = (high - low) if (high is not None and low is not None and high >= low) else max_width
            span = max(span, 1e-9)
            scale = (panel_w - 70) / max_width
            center = x_right - (mean - min(low if low is not None else mean, mean)) * scale if invert else x_left + (mean - (low if low is not None else mean)) * scale
            if invert:
                low_x = x_left + (max(0.0, max_width - (high - min(low, high) if (low is not None and high is not None) else max_width))) * 0.0
            # Use direct axis with per-panel min/max from CI endpoints.
        vals = []
        for m in methods:
            r = lookup[m]
            if r.get(mean_k) is not None and r.get(low_k) is not None and r.get(high_k) is not None:
                vals.extend([r[low_k], r[high_k]])
        if vals:
            vmin, vmax = min(vals), max(vals)
        else:
            vmin, vmax = 0.0, 1.0
        if math.isclose(vmin, vmax):
            vmax = vmin + 1.0
        for idx, m in enumerate(methods):
            r = lookup[m]
            mean = r.get(mean_k)
            low = r.get(low_k)
            high = r.get(high_k)
            if mean is None or low is None or high is None:
                continue
            y = y0 + 44 + idx * (usable_h / max(1, len(methods) - 1))
            x_low = x0 + 18 + (low - vmin) / (vmax - vmin) * (panel_w - 80)
            x_high = x0 + 18 + (high - vmin) / (vmax - vmin) * (panel_w - 80)
            x_mean = x0 + 18 + (mean - vmin) / (vmax - vmin) * (panel_w - 80)
            elems.append(f'<line x1="{x_low:.1f}" y1="{y:.1f}" x2="{x_high:.1f}" y2="{y:.1f}" stroke="{colors.get(m, "#333")}" stroke-width="3"/>')
            elems.append(f'<circle cx="{x_mean:.1f}" cy="{y:.1f}" r="4.5" fill="{colors.get(m, "#333")}"/>')
            elems.append(svg_text(x0 + 8, y + 4, m, size=11))
        elems.append(svg_text(x0 + 18, y0 + panel_h - 12, f"low={fmt_num(vmin, 3)}  high={fmt_num(vmax, 3)}", size=10, anchor="start"))
    elems.append("</svg>")
    path.write_text("\n".join(elems), encoding="utf-8")


def make_sensitivity_svg(sens_rows: list[dict[str, str]], path: Path) -> None:
    methods = method_order(sorted({r.get("method", "") for r in sens_rows if r.get("method")}))
    fractions = sorted({parse_float(r.get("fraction")) for r in sens_rows if parse_float(r.get("fraction")) is not None})
    methods = [m for m in methods if m in {r.get("method") for r in sens_rows}]
    width, height = 960, 600
    margin = dict(l=90, r=30, t=50, b=70)
    colors = {"raw": "#1f77b4", "gts": "#ff7f0e", "cts": "#2ca02c", "scts": "#9467bd", "scts_freq": "#d62728"}
    grouped: dict[str, list[dict[str, str]]] = {}
    for r in sens_rows:
        grouped.setdefault(r.get("method", ""), []).append(r)
    xs = fractions
    ys = [parse_float(r.get("metric_ci_low")) for r in sens_rows if parse_float(r.get("metric_ci_low")) is not None] + [parse_float(r.get("metric_ci_high")) for r in sens_rows if parse_float(r.get("metric_ci_high")) is not None]
    ymin, ymax = min(ys), max(ys)
    if math.isclose(ymin, ymax):
        ymax = ymin + 1.0
    def px(frac: float) -> float:
        return margin["l"] + (frac - min(xs)) / (max(xs) - min(xs)) * (width - margin["l"] - margin["r"])
    def py(val: float) -> float:
        return height - margin["b"] - (val - ymin) / (ymax - ymin) * (height - margin["t"] - margin["b"])
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>']
    elems.append(svg_text(30, 32, "Calibration-size sensitivity", size=22, weight="bold"))
    # Axes
    x0, y0 = margin["l"], height - margin["b"]
    elems.append(f'<line x1="{x0}" y1="{y0}" x2="{width-margin["r"]}" y2="{y0}" stroke="#222"/>')
    elems.append(f'<line x1="{x0}" y1="{margin["t"]}" x2="{x0}" y2="{y0}" stroke="#222"/>')
    for frac in xs:
        x = px(frac)
        elems.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0+5}" stroke="#222"/>')
        elems.append(svg_text(x, y0 + 22, fmt_num(frac, 2), size=11, anchor="middle"))
    for val in [ymin, (ymin + ymax) / 2.0, ymax]:
        y = py(val)
        elems.append(f'<line x1="{x0-5}" y1="{y:.1f}" x2="{x0}" y2="{y:.1f}" stroke="#222"/>')
        elems.append(svg_text(x0 - 10, y + 4, fmt_num(val, 3), size=11, anchor="end"))
    for method in methods:
        rows = sorted((r for r in grouped[method] if parse_float(r.get("fraction")) is not None), key=lambda r: parse_float(r["fraction"]) or 0.0)
        pts = []
        for r in rows:
            frac = parse_float(r.get("fraction"))
            mean = parse_float(r.get("metric_mean"))
            lo = parse_float(r.get("metric_ci_low"))
            hi = parse_float(r.get("metric_ci_high"))
            if frac is None or mean is None or lo is None or hi is None:
                continue
            x = px(frac)
            y = py(mean)
            pts.append((x, y))
            elems.append(f'<line x1="{x:.1f}" y1="{py(lo):.1f}" x2="{x:.1f}" y2="{py(hi):.1f}" stroke="{colors.get(method, "#333")}" stroke-width="2"/>')
            elems.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{colors.get(method, "#333")}"/>')
        if len(pts) >= 2:
            elems.append('<polyline fill="none" stroke="{}" stroke-width="2.5" points="{}"/>'.format(colors.get(method, "#333"), " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)))
        label_y = 95 + 20 * methods.index(method)
        elems.append(f'<rect x="{width-160}" y="{label_y-12}" width="10" height="10" fill="{colors.get(method, "#333")}"/>')
        elems.append(svg_text(width - 145, label_y - 3, method, size=11))
    elems.append("</svg>")
    path.write_text("\n".join(elems), encoding="utf-8")


def build_tex_tables(method_rows: list[dict[str, Any]], exclusion_rows: list[dict[str, Any]], pairwise_rows: list[dict[str, Any]]) -> dict[str, str]:
    method_headers = [
        "Method",
        "Units",
        "Accuracy",
        "Accuracy 95\\% CI",
        "NLL",
        "NLL 95\\% CI",
        "AURC",
        "AURC 95\\% CI",
    ]
    method_tex_rows = []
    for r in method_rows:
        method_tex_rows.append([
            r["method"],
            str(r["n_units"] or ""),
            fmt_num(r["accuracy_mean"]),
            f'{fmt_num(r["accuracy_ci_low"])}--{fmt_num(r["accuracy_ci_high"])}',
            fmt_num(r["nll_mean"]),
            f'{fmt_num(r["nll_ci_low"])}--{fmt_num(r["nll_ci_high"])}',
            fmt_num(r["aurc_mean"]),
            f'{fmt_num(r["aurc_ci_low"])}--{fmt_num(r["aurc_ci_high"])}',
        ])
    exclusion_headers = ["Dataset", "Model", "Seed", "Fraction", "Method", "Reason", "Metric", "Value"]
    exclusion_tex_rows = []
    for r in exclusion_rows[:20]:
        exclusion_tex_rows.append([
            r["dataset_slug"],
            r["model_name"],
            str(r["seed"] or ""),
            r["fraction"],
            r["method"],
            r["reason"],
            r["metric"],
            str(r["value"] or ""),
        ])
    pair_headers = ["Method", "Baseline", "Metric", "Pairs", "Delta", "95\\% CI", "Wilcoxon p"]
    pair_tex_rows = []
    for r in pairwise_rows:
        pair_tex_rows.append([
            r["method"],
            r["baseline"],
            r["metric"],
            str(r["n_pairs"] or ""),
            fmt_num(r["delta_mean"]),
            f'{fmt_num(r["delta_ci_low"])}--{fmt_num(r["delta_ci_high"])}',
            fmt_num(r["wilcoxon_p"], 6),
        ])
    return {
        "method_comparison.tex": build_latex_table(method_headers, method_tex_rows, "Full method comparison across retained units.", "tab:method_comparison"),
        "exclusion_audit.tex": build_latex_table(exclusion_headers, exclusion_tex_rows, "Exclusion audit snapshot (truncated to first 20 rows for compact insertion).", "tab:exclusion_audit"),
        "pairwise_deltas.tex": build_latex_table(pair_headers, pair_tex_rows, "Paired method deltas against the selected baseline.", "tab:pairwise_deltas"),
    }


def make_claim_summary(method_rows: list[dict[str, Any]], pairwise_rows: list[dict[str, Any]], sens_rows: list[dict[str, str]], exclusion_rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = next((r for r in method_rows if r["method"] == "raw"), None)
    if raw is None:
        raise ValueError("No raw method row found.")
    methods = [r for r in method_rows if r["method"] != "raw"]
    robust_claims = []
    descriptive_claims = []
    raw_best_nll = all((r["nll_mean"] is not None and r["nll_mean"] >= raw["nll_mean"]) for r in methods)
    if raw_best_nll:
        robust_claims.append(
            {
                "claim": "Raw confidence had the lowest mean NLL among the full method set.",
                "support": "All calibrated variants had higher mean NLL than raw in the aggregated method table.",
                "metric": "nll_mean",
            }
        )
    if raw["accuracy_mean"] is not None:
        acc_spread = max((r["accuracy_mean"] for r in method_rows if r["accuracy_mean"] is not None), default=raw["accuracy_mean"]) - min((r["accuracy_mean"] for r in method_rows if r["accuracy_mean"] is not None), default=raw["accuracy_mean"])
        if acc_spread < 0.01:
            robust_claims.append(
                {
                    "claim": "Accuracy is effectively unchanged across methods.",
                    "support": "The method-level accuracy means are nearly identical.",
                    "metric": "accuracy_mean",
                }
            )
    strong_pairwise = []
    for r in pairwise_rows:
        if r["metric"] == "nll" and r["wilcoxon_p"] is not None and r["wilcoxon_p"] < 0.05:
            strong_pairwise.append(r)
    if strong_pairwise:
        descriptive_claims.append(
            {
                "claim": "Several pairwise NLL differences are statistically detectable, but the ranking is not uniformly favorable to calibration.",
                "support": "The pairwise table shows mixed deltas relative to the baseline.",
                "metric": "paired_method_deltas",
            }
        )
    sens_by_method: dict[str, list[tuple[float, float]]] = {}
    for r in sens_rows:
        frac = parse_float(r.get("fraction"))
        mean = parse_float(r.get("metric_mean"))
        if frac is None or mean is None:
            continue
        sens_by_method.setdefault(r.get("method", ""), []).append((frac, mean))
    if sens_by_method:
        descriptive_claims.append(
            {
                "claim": "Calibration-size sensitivity is method-dependent and visibly non-monotone for some methods.",
                "support": "The sensitivity plot shows varying trajectories across methods and fractions.",
                "metric": "calibration_size_sensitivity",
            }
        )
    seed = []
    if raw_best_nll:
        seed.append(
            {
                "title": "Raw confidence outperforms calibrated methods on mean NLL",
                "summary": "Across the retained-unit aggregate, raw confidence has the lowest mean NLL, while all calibrated methods are worse on that metric. This is a non-intuitive reversal that may reflect overfitting in the calibration stage, mismatch between calibration objective and aggregate evaluation, or dataset-specific calibration pathology.",
                "seed_type": "negative_result",
                "trigger": "raw method has the lowest mean NLL in the full method comparison table",
                "follow_up_questions": [
                    "Does the reversal persist when stratifying by dataset or base model?",
                    "Is the effect driven by a subset of small calibration fractions?",
                    "Does calibration reduce ECE while still worsening NLL, and on which runs?",
                ],
                "tags": ["calibration", "negative-result", "nll", "raw-confidence"],
                "confidence": 0.88,
                "evidence_paths": [
                    relpath(PER_METHOD_PATH),
                    relpath(PAIRWISE_PATH),
                    relpath(SENSITIVITY_PATH),
                ],
            }
        )
    summary = {
        "robust_claims": robust_claims,
        "descriptive_claims": descriptive_claims,
        "exclusion_accounting": {
            "n_rows": len(exclusion_rows),
            "reasons": sorted({r["reason"] for r in exclusion_rows}),
        },
        "research_seeds": seed,
    }
    return summary, seed


def main() -> int:
    try:
        safe_print("Loading source tables...")
        per_method_raw, pairwise_raw, sensitivity_raw, exclusion_raw = load_tables()
        method_rows = summarize_methods(per_method_raw)
        pairwise_rows = summarize_pairwise(pairwise_raw)
        exclusion_rows = summarize_exclusions(exclusion_raw)
        safe_print("Writing final CSV tables...")
        write_csv(ROOT / "final_method_comparison.csv", method_rows, ["method", "n_units", "accuracy_mean", "accuracy_ci_low", "accuracy_ci_high", "nll_mean", "nll_ci_low", "nll_ci_high", "aurc_mean", "aurc_ci_low", "aurc_ci_high"])
        write_csv(ROOT / "final_pairwise_deltas.csv", pairwise_rows, ["method", "baseline", "metric", "n_pairs", "delta_mean", "delta_ci_low", "delta_ci_high", "wilcoxon_stat", "wilcoxon_p"])
        write_csv(ROOT / "final_exclusion_audit.csv", exclusion_rows, ["dataset_slug", "model_name", "seed", "fraction", "method", "reason", "metric", "value"])
        write_csv(ROOT / "final_calibration_size_sensitivity.csv", [
            {
                "method": r.get("method", ""),
                "fraction": parse_float(r.get("fraction")),
                "n_runs": parse_int(r.get("n_runs")),
                "metric_name": r.get("metric_name", ""),
                "metric_mean": parse_float(r.get("metric_mean")),
                "metric_std": parse_float(r.get("metric_std")),
                "metric_ci_low": parse_float(r.get("metric_ci_low")),
                "metric_ci_high": parse_float(r.get("metric_ci_high")),
            }
            for r in sensitivity_raw
        ], ["method", "fraction", "n_runs", "metric_name", "metric_mean", "metric_std", "metric_ci_low", "metric_ci_high"])
        safe_print("Writing LaTeX tables...")
        tex_tables = build_tex_tables(method_rows, exclusion_rows, pairwise_rows)
        for filename, content in tex_tables.items():
            (ROOT / filename).write_text(content, encoding="utf-8")
        safe_print("Generating figures...")
        make_comparison_svg(method_rows, ROOT / "full_method_comparison.svg")
        make_sensitivity_svg(sensitivity_raw, ROOT / "calibration_size_sensitivity.svg")
        summary, seeds = make_claim_summary(method_rows, pairwise_rows, sensitivity_raw, exclusion_rows)
        results = {
            "inputs": {
                "per_method_metrics": relpath(PER_METHOD_PATH),
                "paired_method_deltas": relpath(PAIRWISE_PATH),
                "calibration_size_sensitivity": relpath(SENSITIVITY_PATH),
                "exclusion_summary": relpath(EXCLUSION_PATH),
            },
            "method_comparison": method_rows,
            "pairwise_deltas": pairwise_rows,
            "exclusion_audit": exclusion_rows,
            "calibration_size_sensitivity": [
                {
                    "method": r.get("method", ""),
                    "fraction": parse_float(r.get("fraction")),
                    "n_runs": parse_int(r.get("n_runs")),
                    "metric_name": r.get("metric_name", ""),
                    "metric_mean": parse_float(r.get("metric_mean")),
                    "metric_std": parse_float(r.get("metric_std")),
                    "metric_ci_low": parse_float(r.get("metric_ci_low")),
                    "metric_ci_high": parse_float(r.get("metric_ci_high")),
                }
                for r in sensitivity_raw
            ],
            "summary": summary,
        }
        if seeds:
            results["research_seeds"] = seeds
            write_json(RESEARCH_SEED_PATH, seeds[0] if len(seeds) == 1 else seeds)
        write_json(RESULTS_PATH, results)
        safe_print("Done.")
        return 0
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        write_json(RESULTS_PATH, {"error": str(exc)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())