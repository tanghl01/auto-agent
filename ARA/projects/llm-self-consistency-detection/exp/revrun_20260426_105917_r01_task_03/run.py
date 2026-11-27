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
import struct
import sys
import zlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASKS = {
    "task_01": EXP_ROOT / "revrun_20260426_105917_r01_task_01",
    "task_02": EXP_ROOT / "revrun_20260426_105917_r01_task_02",
}


def read_csv_dict(path: Path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def to_float(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if s == "":
        return None
    try:
        return float(s)
    except Exception:
        return None


def to_int(x):
    v = to_float(x)
    return None if v is None else int(round(v))


def to_bool(x):
    if isinstance(x, bool):
        return x
    s = str(x).strip().lower()
    return s in {"true", "1", "yes", "y"}


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def aggregate_baseline(metrics_rows):
    by_method = {}
    for row in metrics_rows:
        method = row["method"]
        by_method[method] = {
            "method": method,
            "n": to_int(row.get("n")),
            "auroc": to_float(row.get("auroc")),
            "auroc_ci_low": to_float(row.get("auroc_ci_low")),
            "auroc_ci_high": to_float(row.get("auroc_ci_high")),
            "pr_auc": to_float(row.get("pr_auc")),
            "f1": to_float(row.get("f1")),
            "f1_ci_low": to_float(row.get("f1_ci_low")),
            "f1_ci_high": to_float(row.get("f1_ci_high")),
            "precision": to_float(row.get("precision")),
            "precision_ci_low": to_float(row.get("precision_ci_low")),
            "precision_ci_high": to_float(row.get("precision_ci_high")),
            "recall": to_float(row.get("recall")),
            "recall_ci_low": to_float(row.get("recall_ci_low")),
            "recall_ci_high": to_float(row.get("recall_ci_high")),
            "threshold": to_float(row.get("threshold")),
        }
    return list(by_method.values())


def detect_reversal(baselines):
    scp = next((r for r in baselines if r["method"] == "scp"), None)
    other = next((r for r in baselines if r["method"] != "scp"), None)
    seeds = []
    if scp and other and scp["auroc"] is not None and other["auroc"] is not None and scp["auroc"] < other["auroc"]:
        seeds.append(
            {
                "title": "SCP underperforms the dispersion baseline on AUROC",
                "summary": f"SCP AUROC ({scp['auroc']:.3f}) is below {other['method']} ({other['auroc']:.3f}) on the matched evaluation set, despite stronger narrative claims about reliability.",
                "seed_type": "subgroup_reversal",
                "trigger": "Matched baseline comparison shows lower ranking quality for SCP than a simpler baseline.",
                "follow_up_questions": [
                    "Does the AUROC gap persist under alternative calibration or threshold selection?",
                    "Which question categories or temperature settings drive the reversal?",
                    "Is the effect tied to score scaling rather than substantive separability?",
                ],
                "tags": ["scp", "baseline", "auroc", "reversal"],
                "confidence": "high",
                "evidence_paths": ["results.json", "matched_baseline_summary.csv", "baseline_comparison.svg"],
            }
        )
    return seeds


def compute_category_failure_table(scores_rows):
    groups = defaultdict(list)
    for row in scores_rows:
        key = (row.get("category", "unknown"), str(row.get("temperature", "")))
        groups[key].append(row)
    out = []
    for (cat, temp), rows in sorted(groups.items()):
        n = len(rows)
        y_true = [to_int(r.get("y_true")) for r in rows if to_int(r.get("y_true")) is not None]
        scp = [to_float(r.get("scp_score")) for r in rows if to_float(r.get("scp_score")) is not None]
        disp = [to_float(r.get("dispersion_score")) for r in rows if to_float(r.get("dispersion_score")) is not None]
        sem = [to_float(r.get("semantic_entropy_score")) for r in rows if to_float(r.get("semantic_entropy_score")) is not None]
        pred_rate = sum(y_true) / len(y_true) if y_true else None
        out.append(
            {
                "category": cat,
                "temperature": temp,
                "n": n,
                "positive_rate": round(pred_rate, 4) if pred_rate is not None else "",
                "scp_mean": round(mean(scp), 6) if scp else "",
                "dispersion_mean": round(mean(disp), 6) if disp else "",
                "semantic_entropy_mean": round(mean(sem), 6) if sem else "",
                "note": "SCP sharper" if scp and disp and mean(scp) > mean(disp) else "Flat/ambiguous",
            }
        )
    out.sort(key=lambda r: (-to_float(r["positive_rate"]) if r["positive_rate"] != "" else 0, r["category"], r["temperature"]))
    return out


def ratio(a, b):
    if b in (None, 0):
        return None
    if a is None:
        return None
    return a / b


def make_flow_summary(selection_flow, question_flow):
    total = next((r for r in selection_flow if r["step"] == "pool_total"), None)
    strata = [r for r in selection_flow if str(r["step"]).startswith("stratum:")]
    exclusions = [r for r in selection_flow if str(r["step"]).startswith("exclusion_reason:")]
    retained = sum(to_int(r.get("n_retained")) or 0 for r in strata) or (to_int(total.get("n_retained")) if total else 0)
    excluded = sum(to_int(r.get("n_excluded")) or 0 for r in strata) or (to_int(total.get("n_excluded")) if total else 0)
    selected = sum(1 for r in question_flow if to_bool(r.get("selected")))
    selected_retained = sum(1 for r in question_flow if to_bool(r.get("retained")) and to_bool(r.get("selected")))
    by_stratum = defaultdict(int)
    for r in question_flow:
        by_stratum[r.get("stratum", "unknown")] += 1
    flow_rows = []
    for r in strata:
        flow_rows.append({
            "step": r["step"],
            "n_questions": to_int(r.get("n_questions")),
            "n_retained": to_int(r.get("n_retained")),
            "n_excluded": to_int(r.get("n_excluded")),
        })
    return {
        "pool_total": to_int(total.get("n_questions")) if total else None,
        "retained": retained,
        "excluded": excluded,
        "selected": selected,
        "selected_retained": selected_retained,
        "strata_counts": dict(by_stratum),
        "flow_rows": flow_rows,
        "exclusions_rows": exclusions,
    }


def draw_text(canvas, x, y, text, size=12, color=(0, 0, 0)):
    canvas["texts"].append((x, y, text, size, color))


def render_svg(path: Path, width, height, shapes, texts):
    def esc(s):
        return (
            str(s)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    parts.append('<rect width="100%" height="100%" fill="white"/>')
    for sh in shapes:
        kind = sh["kind"]
        if kind == "rect":
            parts.append(f'<rect x="{sh["x"]}" y="{sh["y"]}" width="{sh["w"]}" height="{sh["h"]}" fill="{sh["fill"]}" stroke="{sh.get("stroke","none")}" stroke-width="{sh.get("sw",1)}" rx="{sh.get("rx",0)}" ry="{sh.get("ry",0)}"/>')
        elif kind == "line":
            parts.append(f'<line x1="{sh["x1"]}" y1="{sh["y1"]}" x2="{sh["x2"]}" y2="{sh["y2"]}" stroke="{sh["stroke"]}" stroke-width="{sh.get("sw",1)}"/>')
    for x, y, text, size, color in texts:
        rgb = f'rgb({color[0]},{color[1]},{color[2]})'
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{rgb}" font-family="DejaVu Sans, Arial, sans-serif">{esc(text)}</text>')
    parts.append("</svg>")
    path.write_text("".join(parts), encoding="utf-8")


def bar_chart_svg(path: Path, labels, values, title, xmax=None, color="#4c78a8"):
    width, height = 900, 520
    left, top, right, bottom = 260, 70, 40, 70
    chart_w = width - left - right
    chart_h = height - top - bottom
    maxv = xmax if xmax is not None else (max(values) if values else 1)
    maxv = max(maxv, 1e-9)
    shapes = [
        {"kind": "rect", "x": 0, "y": 0, "w": width, "h": height, "fill": "#ffffff", "stroke": "none"},
        {"kind": "line", "x1": left, "y1": top, "x2": left, "y2": height - bottom, "stroke": "#333333", "sw": 1},
        {"kind": "line", "x1": left, "y1": height - bottom, "x2": width - right, "y2": height - bottom, "stroke": "#333333", "sw": 1},
    ]
    texts = [(left, 35, title, 18, (20, 20, 20))]
    for i, (lab, val) in enumerate(zip(labels, values)):
        y = top + int(i * chart_h / max(1, len(labels)))
        bh = max(10, int(chart_h / max(1, len(labels))) - 12)
        bw = int(chart_w * (val / maxv))
        shapes.append({"kind": "rect", "x": left, "y": y, "w": bw, "h": bh, "fill": color, "stroke": "#2f4b6e", "sw": 0.5})
        texts.append((20, y + bh - 2, str(lab)[:42], 12, (40, 40, 40)))
        texts.append((left + min(bw + 6, chart_w - 40), y + bh - 2, f"{val:.3f}", 11, (60, 60, 60)))
    render_svg(path, width, height, shapes, texts)


def png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def save_png(path: Path, width, height, pixels):
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * width * 3 : (y + 1) * width * 3])
    data = zlib.compress(bytes(raw), 9)
    with path.open("wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(png_chunk(b'IHDR', struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        f.write(png_chunk(b'IDAT', data))
        f.write(png_chunk(b'IEND', b""))


def blank_pixels(width, height, color=(255, 255, 255)):
    return bytearray(color * (width * height))


def fill_rect(pixels, width, x, y, w, h, color):
    for yy in range(max(0, y), min(y + h, len(pixels) // (width * 3))):
        for xx in range(max(0, x), min(x + w, width)):
            i = (yy * width + xx) * 3
            pixels[i:i+3] = bytes(color)


def draw_line(pixels, width, x1, y1, x2, y2, color):
    dx = abs(x2 - x1)
    sx = 1 if x1 < x2 else -1
    dy = -abs(y2 - y1)
    sy = 1 if y1 < y2 else -1
    err = dx + dy
    while True:
        if 0 <= x1 < width and 0 <= y1 < len(pixels) // (width * 3):
            i = (y1 * width + x1) * 3
            pixels[i:i+3] = bytes(color)
        if x1 == x2 and y1 == y2:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x1 += sx
        if e2 <= dx:
            err += dx
            y1 += sy


def simple_bar_chart_png(path: Path, labels, values, width=900, height=520, title=""):
    pixels = blank_pixels(width, height)
    top = 60
    left = 180
    bottom = 70
    right = 30
    chart_w = width - left - right
    chart_h = height - top - bottom
    maxv = max(values) if values else 1
    for i, (lab, val) in enumerate(zip(labels, values)):
        y = top + int(i * chart_h / max(1, len(labels)))
        h = max(8, int(chart_h / max(1, len(labels))) - 10)
        bw = int(chart_w * (val / maxv if maxv else 0))
        fill_rect(pixels, width, left, y, bw, h, (70, 130, 180))
        fill_rect(pixels, width, left + bw, y, 1, h, (30, 30, 30))
    save_png(path, width, height, pixels)


def main():
    safe_print("Loading source artifacts...")
    qflow = read_csv_dict(TASKS["task_01"] / "question_flow_table.csv")
    sflow = read_csv_dict(TASKS["task_01"] / "selection_flow.csv")
    bstab = read_csv_dict(TASKS["task_01"] / "bootstrap_stability_summary.csv")
    vtab = read_csv_dict(TASKS["task_01"] / "variance_summary.csv")
    lowk = read_csv_dict(TASKS["task_02"] / "lowk_sensitivity_table.csv")
    base = aggregate_baseline(read_csv_dict(TASKS["task_02"] / "matched_baseline_metrics.csv"))
    scores = read_csv_dict(TASKS["task_02"] / "per_question_scores.csv")

    flow = make_flow_summary(sflow, qflow)
    failures = compute_category_failure_table(scores)
    seeds = detect_reversal(base)

    ensure_dir(ROOT)
    write_csv(ROOT / "final_flow_summary.csv", flow["flow_rows"], ["step", "n_questions", "n_retained", "n_excluded"])
    write_csv(ROOT / "final_failure_cases.csv", failures[:12], ["category", "temperature", "n", "positive_rate", "scp_mean", "dispersion_mean", "semantic_entropy_mean", "note"])
    write_csv(ROOT / "matched_baseline_summary.csv", base, ["method", "n", "auroc", "auroc_ci_low", "auroc_ci_high", "pr_auc", "f1", "f1_ci_low", "f1_ci_high", "precision", "precision_ci_low", "precision_ci_high", "recall", "recall_ci_low", "recall_ci_high", "threshold"])
    write_csv(ROOT / "bootstrap_stability_summary_reconciled.csv", bstab, list(bstab[0].keys()) if bstab else [])
    write_csv(ROOT / "variance_summary_reconciled.csv", vtab, list(vtab[0].keys()) if vtab else [])
    write_csv(ROOT / "lowk_sensitivity_reconciled.csv", lowk, list(lowk[0].keys()) if lowk else [])

    safe_print("Writing figures...")
    # Flow figure
    labels = [r["step"] for r in flow["flow_rows"]]
    values = [to_int(r["n_questions"]) or 0 for r in flow["flow_rows"]]
    simple_bar_chart_png(ROOT / "flow_accounting.png", labels, values)
    bar_chart_svg(ROOT / "flow_accounting.svg", labels, values, "Flow accounting")

    # Baseline comparison
    b_labels = [r["method"] for r in base]
    b_values = [to_float(r["auroc"]) or 0 for r in base]
    simple_bar_chart_png(ROOT / "baseline_comparison.png", b_labels, b_values)
    bar_chart_svg(ROOT / "baseline_comparison.svg", b_labels, b_values, "Matched baseline AUROC")

    # Stability summary
    score_cols = sorted({r["score_column"] for r in bstab})
    svals = [to_float(next((r["mean"] for r in bstab if r["score_column"] == c), None)) or 0 for c in score_cols]
    simple_bar_chart_png(ROOT / "stability_summary.png", score_cols, svals)
    bar_chart_svg(ROOT / "stability_summary.svg", score_cols, svals, "Bootstrap stability means")

    results = {
        "flow": {
            "pool_total": flow["pool_total"],
            "retained": flow["retained"],
            "excluded": flow["excluded"],
            "selected": flow["selected"],
            "selected_retained": flow["selected_retained"],
            "selection_rate": ratio(flow["selected"], flow["retained"]),
        },
        "baseline": base,
        "stability": {
            "top_scores": sorted(
                [
                    {
                        "score_column": r["score_column"],
                        "mean": to_float(r["mean"]),
                        "ci_low": to_float(r["ci_low"]),
                        "ci_high": to_float(r["ci_high"]),
                        "std": to_float(r["std"]),
                    }
                    for r in bstab
                ],
                key=lambda x: (-(x["mean"] or 0), x["score_column"]),
            )[:10]
        },
        "lowk": lowk,
        "failure_cases": failures[:12],
    }
    if seeds:
        results["research_seeds"] = seeds
        with (ROOT / "research_seeds.json").open("w", encoding="utf-8") as f:
            json.dump(seeds, f, indent=2)

    with (ROOT / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    safe_print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise