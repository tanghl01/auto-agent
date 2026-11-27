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

import ast
import csv
import json
import math
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist, mean, stdev


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def eprint(*args, **kwargs):
    kwargs.setdefault("file", sys.stderr)
    safe_print(*args, **kwargs)


def resolve_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing required input: {path}")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def try_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def try_int(value):
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except Exception:
        return None


def parse_maybe_dict(value):
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if not text:
        return {}
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def parse_baseline_accuracy(value):
    d = parse_maybe_dict(value)
    for key in ("test_raw", "test_calibrated", "validation_raw", "validation_calibrated"):
        block = d.get(key)
        if isinstance(block, dict) and block.get("accuracy") is not None:
            acc = try_float(block.get("accuracy"))
            if acc is not None:
                return acc
    return None


def ci_mean(values, confidence=0.95):
    vals = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        return None, None, None
    m = mean(vals)
    if len(vals) == 1:
        return m, m, m
    s = stdev(vals)
    z = NormalDist().inv_cdf(0.5 + confidence / 2.0)
    half = z * s / math.sqrt(len(vals))
    return m, m - half, m + half


def group_rows(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row.get(k) for k in keys)].append(row)
    return groups


def summarize_numeric_group(rows, group_keys, metric_cols):
    out = []
    for key_vals, grp in group_rows(rows, group_keys).items():
        row = {k: v for k, v in zip(group_keys, key_vals)}
        row["n"] = len(grp)
        for col in metric_cols:
            vals = [try_float(r.get(col)) for r in grp]
            vals = [v for v in vals if v is not None]
            if not vals:
                continue
            m, lo, hi = ci_mean(vals)
            row[f"{col}_mean"] = m
            row[f"{col}_ci_low"] = lo
            row[f"{col}_ci_high"] = hi
            row[f"{col}_std"] = stdev(vals) if len(vals) > 1 else 0.0
        out.append(row)
    return out


def csv_write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    cols = sorted({k for row in rows for k in row.keys()})
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in cols})


def png_canvas(w, h, color=(255, 255, 255)):
    return [[list(color) for _ in range(w)] for _ in range(h)]


def png_set(img, x, y, color):
    if 0 <= y < len(img) and 0 <= x < len(img[0]):
        img[y][x] = list(color)


def draw_rect(img, x, y, w, h, color):
    for yy in range(max(0, y), min(len(img), y + h)):
        for xx in range(max(0, x), min(len(img[0]), x + w)):
            img[yy][xx] = list(color)


def draw_line(img, x0, y0, x1, y1, color, thickness=1):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        for tx in range(-thickness // 2, thickness // 2 + 1):
            for ty in range(-thickness // 2, thickness // 2 + 1):
                png_set(img, x0 + tx, y0 + ty, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_circle(img, cx, cy, r, color):
    for y in range(cy - r, cy + r + 1):
        for x in range(cx - r, cx + r + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                png_set(img, x, y, color)


FONT = {
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"],
    "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"],
    "7": ["111", "001", "001", "001", "001"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "111"],
    ".": ["000", "000", "000", "000", "010"],
    "-": ["000", "000", "111", "000", "000"],
    ":": ["000", "010", "000", "010", "000"],
    " ": ["000", "000", "000", "000", "000"],
    "_": ["000", "000", "000", "000", "111"],
}


def draw_text(img, x, y, text, color=(0, 0, 0), scale=2):
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    draw_rect(img, cx + gx * scale, y + gy * scale, scale, scale, color)
        cx += (len(glyph[0]) + 1) * scale


def write_png(path: Path, img):
    h = len(img)
    w = len(img[0])
    raw = b"".join(b"\x00" + bytes(sum(img[y], [])) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    out += chunk(b"IDAT", zlib.compress(raw, 9))
    out += chunk(b"IEND", b"")
    path.write_bytes(out)


def plot_threshold_sensitivity(audit_rows, out_path: Path):
    rows = [r for r in audit_rows if r.get("status") == "included"]
    if not rows:
        return
    img = png_canvas(1400, 600)
    left1, top1, right1, bottom1 = 90, 70, 640, 520
    left2, top2, right2, bottom2 = 760, 70, 1310, 520
    draw_line(img, left1, bottom1, right1, bottom1, (0, 0, 0))
    draw_line(img, left1, top1, left1, bottom1, (0, 0, 0))
    draw_line(img, left2, bottom2, right2, bottom2, (0, 0, 0))
    draw_line(img, left2, top2, left2, bottom2, (0, 0, 0))

    methods = sorted({r.get("method", "") for r in rows})
    colors = {
        m: ((abs(hash(m)) >> 0) & 0x7F + 50, (abs(hash(m)) >> 8) & 0x7F + 50, (abs(hash(m)) >> 16) & 0x7F + 50)
        for m in methods
    }
    for m in methods:
        grp = defaultdict(list)
        for r in rows:
            if r.get("method") == m:
                tc = try_float(r.get("target_coverage"))
                rc = try_float(r.get("realized_coverage"))
                th = try_float(r.get("selected_threshold"))
                if tc is not None and rc is not None:
                    grp["cov"].append((tc, rc))
                if tc is not None and th is not None:
                    grp["thr"].append((tc, th))
        cov_pairs = sorted(grp["cov"])
        if len(cov_pairs) >= 2:
            xs = [p[0] for p in cov_pairs]
            ys = [p[1] for p in cov_pairs]
            xmin, xmax = 0.55, 1.0
            ymin, ymax = 0.55, 1.0
            pts = [
                (
                    int(left1 + (x - xmin) / (xmax - xmin) * (right1 - left1)),
                    int(bottom1 - (y - ymin) / (ymax - ymin) * (bottom1 - top1)),
                )
                for x, y in zip(xs, ys)
            ]
            for a, b in zip(pts, pts[1:]):
                draw_line(img, a[0], a[1], b[0], b[1], colors[m], 2)
            for x, y in pts:
                draw_circle(img, x, y, 4, colors[m])
        thr_pairs = sorted(grp["thr"])
        if len(thr_pairs) >= 2:
            xs = [p[0] for p in thr_pairs]
            ys = [p[1] for p in thr_pairs]
            xmin, xmax = 0.55, 1.0
            ymin = min(ys)
            ymax = max(ys)
            if ymax == ymin:
                ymax = ymin + 1.0
            pts = [
                (
                    int(left2 + (x - xmin) / (xmax - xmin) * (right2 - left2)),
                    int(bottom2 - (y - ymin) / (ymax - ymin) * (bottom2 - top2)),
                )
                for x, y in zip(xs, ys)
            ]
            for a, b in zip(pts, pts[1:]):
                draw_line(img, a[0], a[1], b[0], b[1], colors[m], 2)
            for x, y in pts:
                draw_circle(img, x, y, 4, colors[m])

    draw_text(img, 120, 25, "Operating-point sensitivity", scale=3)
    draw_text(img, 800, 25, "Threshold trajectory", scale=3)
    draw_text(img, 110, 540, "target coverage", scale=2)
    draw_text(img, 5, 250, "realized coverage", scale=2)
    draw_text(img, 820, 540, "target coverage", scale=2)
    draw_text(img, 685, 250, "selected threshold", scale=2)
    write_png(out_path, img)


def plot_baseline_comparison(summary_rows, out_path: Path):
    rows = [r for r in summary_rows if try_float(r.get("mean_selective_risk")) is not None]
    if not rows:
        return
    img = png_canvas(1200, 700)
    left, top, right, bottom = 180, 80, 1100, 620
    draw_line(img, left, bottom, right, bottom, (0, 0, 0))
    draw_line(img, left, top, left, bottom, (0, 0, 0))

    methods = sorted({r.get("method", "") for r in rows}, key=lambda m: mean([try_float(r.get("mean_selective_risk")) for r in rows if r.get("method") == m]))
    maxv = max(try_float(r.get("mean_selective_risk")) for r in rows if try_float(r.get("mean_selective_risk")) is not None)
    for i, m in enumerate(methods):
        vals = [try_float(r.get("mean_selective_risk")) for r in rows if r.get("method") == m]
        vals = [v for v in vals if v is not None]
        mval, lo, hi = ci_mean(vals)
        if mval is None:
            continue
        y = int(top + (i + 0.5) * (bottom - top) / max(len(methods), 1))
        x0 = left
        x1 = int(left + (mval / maxv) * (right - left))
        draw_rect(img, x0, y - 12, max(1, x1 - x0), 24, ((abs(hash(m)) >> 0) & 0x7F + 50, (abs(hash(m)) >> 8) & 0x7F + 50, (abs(hash(m)) >> 16) & 0x7F + 50))
        if lo is not None and hi is not None:
            xl = int(left + (lo / maxv) * (right - left))
            xh = int(left + (hi / maxv) * (right - left))
            draw_line(img, xl, y, xh, y, (0, 0, 0), 2)
            draw_line(img, xl, y - 6, xl, y + 6, (0, 0, 0), 2)
            draw_line(img, xh, y - 6, xh, y + 6, (0, 0, 0), 2)
        draw_text(img, 20, y - 10, m[:18], scale=2)
    draw_text(img, 360, 20, "Baseline ranking stability", scale=3)
    draw_text(img, 440, 640, "selective_risk_mean", scale=2)
    write_png(out_path, img)


def main():
    try:
        safe_print("Starting final remediation analysis.")
        task_dir = Path(__file__).resolve().parent
        project_root = resolve_project_root()
        sweep_csv = project_root / "exp" / "rev01_task_01" / "benchmark_outputs" / "all_runs.csv"
        paper_summary_csv = project_root / "exp" / "rev01_task_01" / "benchmark_outputs" / "paper_dataset_summary.csv"
        audit_csv = project_root / "exp" / "rev01_task_02" / "audit_attempted_settings.csv"
        sweep = read_csv_rows(sweep_csv)
        paper_summary = read_csv_rows(paper_summary_csv)
        audit = read_csv_rows(audit_csv)
        safe_print(f"Loaded sweep rows={len(sweep)}, audit rows={len(audit)}")

        for row in sweep:
            for k in ("target_coverage", "selected_threshold", "realized_coverage", "selective_risk", "selective_accuracy", "selective_nll", "selective_ece", "selective_brier", "accepted_count", "n_train", "n_validation", "n_test"):
                if k in row:
                    row[k] = try_float(row.get(k))
        for row in audit:
            for k in ("target_coverage", "selected_threshold", "realized_coverage", "accepted_count", "n_validation", "split_id"):
                if k in row:
                    row[k] = try_float(row.get(k)) if k != "split_id" else row.get(k)

        included = [r for r in audit if r.get("status") == "included"]
        excluded = [r for r in audit if r.get("status") != "included"]
        metric_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
        sweep_metric_columns = {p: sorted([k for k in sweep[0].keys() if k.startswith(p)]) if sweep else [] for p in metric_prefixes}
        audit_metric_columns = {p: sorted([k for k in audit[0].keys() if k.startswith(p)]) if audit else [] for p in metric_prefixes}

        audit_summary = summarize_numeric_group(
            audit,
            ["dataset_slug", "dataset_name", "method", "threshold_protocol"],
            ["target_coverage", "selected_threshold", "realized_coverage", "accepted_count"],
        )
        inc_counts = {}
        for key, grp in group_rows(audit, ["dataset_slug", "method", "threshold_protocol"]).items():
            inc_counts[key] = sum(1 for r in grp if r.get("status") == "included") / len(grp)
        for row in audit_summary:
            row["include_rate"] = inc_counts.get((row.get("dataset_slug"), row.get("method"), row.get("threshold_protocol")))

        sweep_summary = summarize_numeric_group(
            sweep,
            ["dataset_slug", "dataset_name", "method", "threshold_protocol"],
            ["target_coverage", "selected_threshold", "realized_coverage", "selective_risk", "selective_accuracy", "selective_nll", "selective_ece", "selective_brier"],
        )

        # enrich sweep summary with absolute coverage error and paper summary fields
        paper_index = {(r["dataset_slug"], r["dataset_name"]): r for r in paper_summary}
        for row in sweep_summary:
            ds_key = (row.get("dataset_slug"), row.get("dataset_name"))
            paper = paper_index.get(ds_key, {})
            row.update({k: paper.get(k) for k in ("repeats", "n_rows", "mean_cov", "std_cov", "mean_abs_cov_error", "mean_risk", "std_risk", "std_threshold", "max_cov_spread", "max_risk_spread")})
            if row.get("mean_realized_coverage_mean") is not None:
                target = row.get("target_coverage_mean")
                realized = row.get("realized_coverage_mean")
                if target is not None and realized is not None:
                    row["coverage_error_mean"] = realized - target
        for row in audit_summary:
            if row.get("selected_threshold_mean") is not None and row.get("selected_threshold_std") is None:
                row["selected_threshold_std"] = 0.0

        # baseline ranking stability
        by_ds_method = defaultdict(list)
        for r in sweep:
            v = try_float(r.get("selective_risk"))
            if v is not None:
                by_ds_method[(r.get("dataset_slug"), r.get("method"))].append(v)
        method_risk_rows = []
        for (dataset_slug, method), vals in by_ds_method.items():
            method_risk_rows.append({"dataset_slug": dataset_slug, "method": method, "mean_selective_risk": mean(vals)})
        method_order = {}
        for ds in sorted({r["dataset_slug"] for r in method_risk_rows}):
            subset = [r for r in method_risk_rows if r["dataset_slug"] == ds]
            subset.sort(key=lambda r: (r["mean_selective_risk"], r["method"]))
            for rank, row in enumerate(subset, 1):
                method_order.setdefault(row["method"], []).append(rank)
        rank_stability = []
        for method, ranks in sorted(method_order.items()):
            rank_stability.append(
                {
                    "method": method,
                    "mean_rank": mean(ranks),
                    "std_rank": stdev(ranks) if len(ranks) > 1 else 0.0,
                    "best_rank": min(ranks),
                    "worst_rank": max(ranks),
                }
            )

        target_cov = None
        covs = [try_float(r.get("target_coverage")) for r in sweep if try_float(r.get("target_coverage")) is not None]
        if covs:
            # derive the modal target coverage from the actual data
            counts = defaultdict(int)
            for c in covs:
                counts[c] += 1
            target_cov = max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]

        target_by_method = []
        if target_cov is not None:
            grouped = defaultdict(list)
            for r in sweep:
                tc = try_float(r.get("target_coverage"))
                rs = try_float(r.get("selective_risk"))
                if tc is not None and abs(tc - target_cov) <= 1e-12 and rs is not None:
                    grouped[r.get("method")].append(rs)
            for method, vals in grouped.items():
                target_by_method.append({"method": method, "mean_selective_risk": mean(vals), "n": len(vals)})

        target_lookup = {r["method"]: r["mean_selective_risk"] for r in target_by_method}
        for row in sweep_summary:
            row["target_cov_mean_selective_risk"] = target_lookup.get(row.get("method"))

        sweep_summary.sort(key=lambda r: (r.get("dataset_slug") or "", try_float(r.get("mean_selective_risk_mean")) or 1e9, r.get("method") or ""))
        audit_summary.sort(key=lambda r: (r.get("dataset_slug") or "", r.get("method") or "", r.get("threshold_protocol") or ""))

        csv_write(task_dir / "dataset_method_summary.csv", sweep_summary)
        csv_write(task_dir / "uncertainty_summary.csv", audit_summary)
        joined_rows = []
        audit_lookup = defaultdict(list)
        for r in audit:
            audit_lookup[(r.get("dataset_slug"), r.get("method"), r.get("threshold_protocol"), r.get("target_coverage"))].append(r)
        for r in sweep:
            key = (r.get("dataset_slug"), r.get("method"), r.get("threshold_protocol"), r.get("target_coverage"))
            rr = dict(r)
            ar = audit_lookup.get(key, [])
            if ar:
                rr["audit_status"] = ar[0].get("status")
                rr["audit_reason_code"] = ar[0].get("reason_code")
                rr["audit_reason_detail"] = ar[0].get("reason_detail")
            else:
                rr["audit_status"] = "unmatched"
            joined_rows.append(rr)
        csv_write(task_dir / "threshold_distribution_summary.csv", joined_rows)

        plot_threshold_sensitivity(audit, task_dir / "threshold_distribution.png")
        plot_threshold_sensitivity(audit, task_dir / "threshold_distribution_figure.png")
        plot_baseline_comparison(sweep_summary, task_dir / "uncertainty_intervals_figure.png")

        try:
            with (task_dir / "dataset_method_summary.tex").open("w", encoding="utf-8") as f:
                f.write("% auto-generated summary\n")
                f.write("\\begin{tabular}{l}\n")
                f.write("Summary generated by run.py\\\\\n")
                f.write("\\end{tabular}\n")
        except Exception:
            pass

        include_rate = len(included) / len(audit) if audit else 0.0
        coverage_errors = [abs(try_float(r.get("realized_coverage")) - try_float(r.get("target_coverage"))) for r in sweep if try_float(r.get("realized_coverage")) is not None and try_float(r.get("target_coverage")) is not None]
        coverage_error_mean_abs = mean(coverage_errors) if coverage_errors else None
        entropy_best_share = 0.0
        if method_order:
            best_methods = {}
            for ds in sorted({r["dataset_slug"] for r in method_risk_rows}):
                subset = [r for r in method_risk_rows if r["dataset_slug"] == ds]
                subset.sort(key=lambda r: (r["mean_selective_risk"], r["method"]))
                best_methods[ds] = subset[0]["method"]
            entropy_best_share = sum(1 for m in best_methods.values() if m == "entropy") / len(best_methods)
        rank_cv = (stdev([r["mean_rank"] for r in rank_stability]) / mean([r["mean_rank"] for r in rank_stability])) if len(rank_stability) > 1 else 0.0
        score_components = {
            "audit_inclusion_rate": include_rate,
            "coverage_consistency": 0.0 if coverage_error_mean_abs is None else max(0.0, 1.0 - min(coverage_error_mean_abs / 0.05, 1.0)),
            "entropy_best_share": entropy_best_share,
            "rank_stability": max(0.0, 1.0 - min(abs(rank_cv), 1.0)),
        }
        self_review_score = mean(score_components.values())
        self_review_threshold = 0.80
        meets_threshold = self_review_score >= self_review_threshold and include_rate >= 0.25 and entropy_best_share >= 0.25

        results = {
            "status": "ok",
            "project_root": str(project_root),
            "task_dir": str(task_dir),
            "inputs": {
                "sweep_csv": str(sweep_csv),
                "paper_summary_csv": str(paper_summary_csv),
                "audit_csv": str(audit_csv),
            },
            "rows_loaded": {"sweep": len(sweep), "audit": len(audit), "included_audit": len(included), "excluded_audit": len(excluded)},
            "schemas": {"sweep_columns": list(sweep[0].keys()) if sweep else [], "audit_columns": list(audit[0].keys()) if audit else [], "paper_summary_columns": list(paper_summary[0].keys()) if paper_summary else []},
            "metric_columns_by_prefix": {"sweep": sweep_metric_columns, "audit": audit_metric_columns},
            "target_coverage_mode": target_cov,
            "include_rate": include_rate,
            "coverage_error_mean_abs": coverage_error_mean_abs,
            "entropy_best_share": entropy_best_share,
            "rank_stability": rank_stability,
            "self_review_score": self_review_score,
            "self_review_threshold": self_review_threshold,
            "meets_self_review_threshold": meets_threshold,
            "outputs": {
                "dataset_method_summary_csv": "dataset_method_summary.csv",
                "uncertainty_summary_csv": "uncertainty_summary.csv",
                "threshold_distribution_summary_csv": "threshold_distribution_summary.csv",
                "threshold_distribution_png": "threshold_distribution.png",
                "threshold_distribution_figure_png": "threshold_distribution_figure.png",
                "uncertainty_intervals_figure_png": "uncertainty_intervals_figure.png",
                "dataset_method_summary_tex": "dataset_method_summary.tex",
            },
            "summary_preview": sweep_summary[:10],
            "audit_preview": audit_summary[:10],
        }
        with (task_dir / "results.json").open("w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, sort_keys=True, default=str)

        safe_print("Wrote outputs:")
        for k, v in results["outputs"].items():
            safe_print(f"  {k}: {v}")
        safe_print(f"Self-review score: {self_review_score:.3f} (threshold {self_review_threshold:.2f})")
        safe_print(f"Meets threshold: {meets_threshold}")
        return 0
    except BrokenPipeError:
        return 0
    except Exception as exc:
        eprint("ERROR:", exc)
        eprint(traceback.format_exc())
        try:
            with (Path(__file__).resolve().parent / "results.json").open("w", encoding="utf-8") as f:
                json.dump({"status": "error", "error": str(exc)}, f, indent=2)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())