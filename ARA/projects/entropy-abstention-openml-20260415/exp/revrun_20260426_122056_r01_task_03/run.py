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
import random
import struct
import sys
import zlib
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev
from typing import Any


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
TASK02 = ROOT.parent / "revrun_20260426_122056_r01_task_02"
TASK01 = ROOT.parent / "revrun_20260426_122056_r01_task_01"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def to_float(v: Any) -> float:
    try:
        return float(v)
    except Exception:
        return float("nan")


def finite(xs: list[float]) -> list[float]:
    return [x for x in xs if math.isfinite(x)]


def bootstrap_ci(values: list[float], n_boot: int = 3000, seed: int = 7) -> tuple[float, float]:
    vals = finite(values)
    if not vals:
        return (float("nan"), float("nan"))
    if len(vals) == 1:
        return (vals[0], vals[0])
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        samp = [vals[rng.randrange(len(vals))] for _ in range(len(vals))]
        means.append(sum(samp) / len(samp))
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(0.975 * (len(means) - 1))]
    return lo, hi


def group_by(rows: list[dict[str, Any]], keys: list[str]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    out: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        out[tuple(row.get(k) for k in keys)].append(row)
    return out


def method_family(name: str) -> str:
    return name.split(":", 1)[0]


def method_variant(name: str) -> str:
    return name.split(":", 1)[1] if ":" in name else name


def parse_cov(col: str) -> float | None:
    for prefix in ("entropy_risk_at_cov_", "max_probability_risk_at_cov_", "entropy_coverage_at_cov_", "max_probability_coverage_at_cov_"):
        if col.startswith(prefix):
            try:
                return float(col[len(prefix) :])
            except ValueError:
                return None
    return None


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def save_png(path: Path, pixels: list[list[tuple[int, int, int]]]) -> None:
    h = len(pixels)
    w = len(pixels[0]) if h else 0
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b in row:
            raw.extend(bytes((r, g, b)))
    data = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + png_chunk(b"IEND", b"")
    path.write_bytes(data)


def make_canvas(w: int, h: int, bg=(255, 255, 255)) -> list[list[tuple[int, int, int]]]:
    return [[bg for _ in range(w)] for _ in range(h)]


def put_pixel(img, x: int, y: int, color):
    if 0 <= y < len(img) and 0 <= x < len(img[0]):
        img[y][x] = color


FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "11110", "10001", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "11110", "10000", "10000", "10000", "11111"],
    "F": ["11111", "10000", "11110", "10000", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    "H": ["10001", "10001", "11111", "10001", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "K": ["10001", "10010", "11100", "10010", "10001", "10001", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10001", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10010", "10001", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "01010", "00100", "00100", "00100", "01010", "10001"],
    "Y": ["10001", "01010", "00100", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00010", "00100", "01000", "10000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "00100", "00100"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "/": ["00001", "00010", "00100", "01000", "10000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "@": ["01110", "10001", "10111", "10101", "10111", "10000", "01110"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "%": ["11001", "11010", "00100", "01000", "10110", "10011", "00000"],
}


def draw_text(img, x: int, y: int, text: str, color=(0, 0, 0), scale: int = 2) -> None:
    cx = x
    for ch in text.upper():
        glyph = FONT.get(ch, FONT[" "])
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            put_pixel(img, cx + rx * scale + dx, y + ry * scale + dy, color)
        cx += 6 * scale


def draw_line(img, x0: int, y0: int, x1: int, y1: int, color=(0, 0, 0), thickness: int = 1) -> None:
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        for tx in range(-thickness, thickness + 1):
            for ty in range(-thickness, thickness + 1):
                put_pixel(img, x0 + tx, y0 + ty, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_rect(img, x: int, y: int, w: int, h: int, color=(0, 0, 0), fill=None) -> None:
    if fill is not None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                put_pixel(img, xx, yy, fill)
    draw_line(img, x, y, x + w, y, color)
    draw_line(img, x + w, y, x + w, y + h, color)
    draw_line(img, x + w, y + h, x, y + h, color)
    draw_line(img, x, y + h, x, y, color)


def plot_line_chart_png(path: Path, title: str, xlabel: str, ylabel: str, series: list[dict[str, Any]]) -> None:
    w, h = 1200, 800
    img = make_canvas(w, h)
    draw_text(img, 40, 30, title, scale=3)
    left, top, right, bottom = 110, 110, 60, 120
    plot_w = w - left - right
    plot_h = h - top - bottom
    draw_rect(img, left, top, plot_w, plot_h)
    xs = [x for s in series for x in s["x"]]
    ys = [y for s in series for y in s["y"]]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if xmax == xmin:
        xmax += 1.0
    if ymax == ymin:
        ymax += 1.0
    colors = [(76, 120, 168), (230, 85, 13), (54, 162, 96), (171, 52, 122)]
    for idx, s in enumerate(series):
        pts = []
        for xv, yv in zip(s["x"], s["y"]):
            px = left + int((xv - xmin) / (xmax - xmin) * plot_w)
            py = top + plot_h - int((yv - ymin) / (ymax - ymin) * plot_h)
            pts.append((px, py))
        if not pts:
            continue
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            draw_line(img, x0, y0, x1, y1, colors[idx % len(colors)], thickness=2)
        draw_text(img, left + 20, top + 20 + idx * 24, s["label"], colors[idx % len(colors)], scale=2)
    draw_text(img, w // 2 - 120, h - 45, xlabel, scale=3)
    draw_text(img, 20, h // 2 - 100, ylabel, scale=3)
    save_png(path, img)


def plot_bar_chart_png(path: Path, title: str, xlabel: str, ylabel: str, labels: list[str], values: list[float]) -> None:
    w, h = 1000, 700
    img = make_canvas(w, h)
    draw_text(img, 40, 30, title, scale=3)
    left, top, right, bottom = 90, 110, 60, 120
    plot_w = w - left - right
    plot_h = h - top - bottom
    draw_rect(img, left, top, plot_w, plot_h)
    vmax = max(values) if values else 1.0
    if vmax <= 0:
        vmax = 1.0
    bar_w = max(10, plot_w // max(1, len(values) * 2))
    for i, (lab, val) in enumerate(zip(labels, values)):
        x = left + 20 + i * (bar_w + 16)
        bh = int((val / vmax) * (plot_h - 20))
        y = top + plot_h - bh
        draw_rect(img, x, y, bar_w, bh, color=(76, 120, 168), fill=(76, 120, 168))
        draw_text(img, x, top + plot_h + 12, str(lab)[:8], scale=2)
    draw_text(img, w // 2 - 100, h - 45, xlabel, scale=3)
    draw_text(img, 20, h // 2 - 80, ylabel, scale=3)
    save_png(path, img)


def write_simple_pdf(path: Path, title: str, xlabel: str, ylabel: str, series: list[dict[str, Any]]) -> None:
    width, height = 612, 396
    left, bottom, plot_w, plot_h = 80, 70, 480, 250
    parts = [
        f"BT /F1 16 Tf 36 370 Td ({title}) Tj ET",
        f"BT /F1 10 Tf 280 20 Td ({xlabel}) Tj ET",
        f"BT /F1 10 Tf 20 200 Td ({ylabel}) Tj ET",
        f"{left} {bottom} {plot_w} {plot_h} re S",
    ]
    xs = [x for s in series for x in s["x"]]
    ys = [y for s in series for y in s["y"]]
    if not xs or not ys:
        stream = "\n".join(parts).encode()
    else:
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        if xmax == xmin:
            xmax += 1.0
        if ymax == ymin:
            ymax += 1.0
        colors = ["0.3 0.47 0.66 RG", "0.9 0.33 0.05 RG", "0.21 0.63 0.37 RG", "0.67 0.2 0.48 RG"]
        for idx, s in enumerate(series):
            pts = []
            for xv, yv in zip(s["x"], s["y"]):
                px = left + (xv - xmin) / (xmax - xmin) * plot_w
                py = bottom + (yv - ymin) / (ymax - ymin) * plot_h
                pts.append((px, py))
            if not pts:
                continue
            parts.append(colors[idx % len(colors)])
            parts.append("2 w")
            cmd = [f"{pts[0][0]:.2f} {pts[0][1]:.2f} m"]
            cmd.extend(f"{px:.2f} {py:.2f} l" for px, py in pts[1:])
            cmd.append("S")
            parts.append(" ".join(cmd))
        stream = "\n".join(parts).encode()
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj",
        f"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj".encode(),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
        b"5 0 obj << /Length %d >> stream\n" % len(stream) + stream + b"\nendstream endobj",
    ]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj + b"\n")
    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode())
    pdf.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF".encode())
    path.write_bytes(pdf)


def choose_common_metric(cols: list[str], prefixes: list[str], preferred_suffix: str = "0.90") -> str | None:
    for prefix in prefixes:
        exact = f"{prefix}{preferred_suffix}"
        if exact in cols:
            return exact
    for prefix in prefixes:
        pref = [c for c in cols if c.startswith(prefix)]
        pref.sort()
        if pref:
            return pref[-1]
    return None


def main() -> int:
    safe_print("Loading inputs")
    per_run = read_csv(TASK02 / "per_run_metrics.csv")
    cal = read_csv(TASK02 / "calibration_size_sensitivity.csv")
    ksum = read_csv(TASK02 / "k_stratified_summary.csv")
    inventory = read_csv(TASK01 / "inventory.csv")
    usable_runs = read_json(TASK01 / "usable_runs.json")
    task01_results = read_json(TASK01 / "results.json")

    inv_index = {
        (r["dataset_slug"], r["dataset_name"], r["split_name"]): r
        for r in inventory
    }
    merged = []
    for row in per_run:
        inv = inv_index.get((row["dataset_slug"], row["dataset_name"], row["split_name"]), {})
        out = dict(row)
        out.update({f"inv_{k}": v for k, v in inv.items()})
        out["family"] = method_family(row["method_name"])
        out["variant"] = method_variant(row["method_name"])
        merged.append(out)

    cols = list(per_run[0].keys()) if per_run else []
    metric_ece = "ece" if "ece" in cols else None
    metric_nll = "nll" if "nll" in cols else None
    metric_risk90 = choose_common_metric(cols, ["entropy_risk_at_cov_", "max_probability_risk_at_cov_"], "0.90")

    by_family = group_by(merged, ["family"])
    summary_rows = []
    for (family,), fam_rows in by_family.items():
        by_dataset = group_by(fam_rows, ["dataset_slug", "dataset_name"])
        raw_map: dict[tuple[str, str], dict[str, dict[str, float]]] = defaultdict(dict)
        for row in fam_rows:
            key = (row["dataset_slug"], row["dataset_name"])
            raw_map[key][row["variant"]] = row
        if metric_ece:
            for variant in ("temperature", "vector_scaling"):
                deltas = []
                for key, vmap in raw_map.items():
                    if "raw" in vmap and variant in vmap:
                        a = to_float(vmap["raw"].get(metric_ece))
                        b = to_float(vmap[variant].get(metric_ece))
                        if math.isfinite(a) and math.isfinite(b):
                            deltas.append(b - a)
                if deltas:
                    lo, hi = bootstrap_ci(deltas)
                    summary_rows.append({
                        "analysis_type": "confirmatory" if variant == "temperature" else "descriptive",
                        "comparison": f"{family}:{variant} vs raw",
                        "metric": "ece",
                        "n_datasets": len(deltas),
                        "mean_delta": mean(deltas),
                        "ci_low": lo,
                        "ci_high": hi,
                        "direction": "lower_is_better",
                        "confirmatory_marker": variant == "temperature",
                    })
        if metric_risk90:
            for variant in ("temperature", "vector_scaling"):
                deltas = []
                for key, vmap in raw_map.items():
                    if "raw" in vmap and variant in vmap:
                        a = to_float(vmap["raw"].get(metric_risk90))
                        b = to_float(vmap[variant].get(metric_risk90))
                        if math.isfinite(a) and math.isfinite(b):
                            deltas.append(b - a)
                if deltas:
                    lo, hi = bootstrap_ci(deltas)
                    summary_rows.append({
                        "analysis_type": "confirmatory" if variant == "temperature" else "descriptive",
                        "comparison": f"{family} risk@0.90: {variant} vs raw",
                        "metric": metric_risk90,
                        "n_datasets": len(deltas),
                        "mean_delta": mean(deltas),
                        "ci_low": lo,
                        "ci_high": hi,
                        "direction": "lower_is_better",
                        "confirmatory_marker": variant == "temperature",
                    })

    if not summary_rows:
        summary_rows = [{
            "analysis_type": "confirmatory",
            "comparison": "no paired summaries",
            "metric": "",
            "n_datasets": 0,
            "mean_delta": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "direction": "",
            "confirmatory_marker": True,
        }]

    summary_path = ROOT / "final_summary_table.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    k_map = {r["dataset_slug"]: r.get("k_classes", "") for r in ksum}
    appendix_rows = []
    by_dataset = group_by(merged, ["dataset_slug", "dataset_name"])
    for (slug, name), rows in by_dataset.items():
        row = {
            "dataset_slug": slug,
            "dataset_name": name,
            "k_classes": k_map.get(slug, ""),
            "n_rows": len(rows),
        }
        if metric_ece:
            vals = [to_float(r.get(metric_ece)) for r in rows]
            row["ece_mean"] = mean(finite(vals)) if finite(vals) else ""
        if metric_nll:
            vals = [to_float(r.get(metric_nll)) for r in rows]
            row["nll_mean"] = mean(finite(vals)) if finite(vals) else ""
        if "risk_at_90" in cols:
            vals = [to_float(r.get("risk_at_90")) for r in rows]
            row["risk_at_90_mean"] = mean(finite(vals)) if finite(vals) else ""
        appendix_rows.append(row)
    appendix_rows.sort(key=lambda r: (str(r["k_classes"]), r["dataset_slug"]))
    appendix_path = ROOT / "appendix_dataset_stratified.csv"
    with appendix_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(appendix_rows[0].keys()))
        writer.writeheader()
        writer.writerows(appendix_rows)

    cal_numeric = [c for c in cal[0].keys() if c not in {"dataset_name", "dataset_slug", "calibration_size", "coverage_at_fixed_risk", "k_classes", "method_name", "n_samples", "nll", "risk_at_90", "split_name"}]
    cal_group = group_by(cal, ["calibration_size"])
    cal_summary = []
    for (cal_size,), rows in cal_group.items():
        out = {"calibration_size": to_float(cal_size)}
        for c in cal_numeric:
            vals = [to_float(r.get(c)) for r in rows]
            vals = finite(vals)
            if vals:
                out[c] = mean(vals)
        cal_summary.append(out)
    cal_summary.sort(key=lambda r: r["calibration_size"])

    cal_summary_path = ROOT / "calibration_size_summary.csv"
    with cal_summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(cal_summary[0].keys()))
        writer.writeheader()
        writer.writerows(cal_summary)

    risk_curve_rows = []
    for prefix in ("entropy", "max_probability"):
        for variant in ("raw", "temperature", "vector_scaling"):
            method = f"{prefix}"
            # risk-coverage columns do not encode the classifier family; aggregate across all datasets/models.
            rows = [r for r in merged if r["variant"] == variant]
            if not rows:
                continue
            risk_cols = [c for c in cols if c.startswith(f"{prefix}_risk_at_cov_")]
            risk_cols.sort(key=lambda c: parse_cov(c) or 0.0)
            for c in risk_cols:
                cov = parse_cov(c)
                vals = finite([to_float(r.get(c)) for r in rows])
                if vals and cov is not None:
                    risk_curve_rows.append({
                        "prefix": prefix,
                        "variant": variant,
                        "coverage": cov,
                        "risk_mean": mean(vals),
                        "risk_ci_low": bootstrap_ci(vals)[0],
                        "risk_ci_high": bootstrap_ci(vals)[1],
                    })
    risk_curve_rows.sort(key=lambda r: (r["prefix"], r["variant"], r["coverage"]))
    risk_curve_path = ROOT / "risk_coverage_summary.csv"
    if risk_curve_rows:
        with risk_curve_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(risk_curve_rows[0].keys()))
            writer.writeheader()
            writer.writerows(risk_curve_rows)

    safe_print("Rendering figures")
    fig_list: list[str] = []
    if cal_summary:
        keys = [k for k in cal_summary[0].keys() if k != "calibration_size"]
        series = []
        for k in keys[:4]:
            series.append({"label": k, "x": [r["calibration_size"] for r in cal_summary], "y": [to_float(r.get(k)) for r in cal_summary]})
        plot_line_chart_png(ROOT / "calibration_size_sensitivity.png", "Calibration-size sensitivity", "Calibration size", "Mean metric", series)
        write_simple_pdf(ROOT / "calibration_size_sensitivity.pdf", "Calibration-size sensitivity", "Calibration size", "Mean metric", series)
        fig_list += ["calibration_size_sensitivity.png", "calibration_size_sensitivity.pdf"]
    if ksum:
        k_counts = defaultdict(int)
        for r in ksum:
            k_counts[str(r.get("k_classes", ""))] += 1
        labels = sorted(k_counts)
        values = [float(k_counts[k]) for k in labels]
        plot_bar_chart_png(ROOT / "k_sensitivity.png", "K-sensitivity", "k classes", "Dataset count", labels, values)
        write_simple_pdf(ROOT / "k_sensitivity.pdf", "K-sensitivity", "k classes", "Dataset count", [{"label": "count", "x": list(range(len(values))), "y": values}])
        fig_list += ["k_sensitivity.png", "k_sensitivity.pdf"]
    if risk_curve_rows:
        series = []
        by_sr = group_by(risk_curve_rows, ["prefix", "variant"])
        for (prefix, variant), rows in by_sr.items():
            rows.sort(key=lambda r: r["coverage"])
            series.append({"label": f"{prefix}:{variant}", "x": [r["coverage"] for r in rows], "y": [r["risk_mean"] for r in rows]})
        plot_line_chart_png(ROOT / "risk_coverage_comparison.png", "Risk-coverage comparisons", "Coverage", "Risk", series)
        write_simple_pdf(ROOT / "risk_coverage_comparison.pdf", "Risk-coverage comparisons", "Coverage", "Risk", series)
        fig_list += ["risk_coverage_comparison.png", "risk_coverage_comparison.pdf"]

    seeds = []
    confirmatory = [r for r in summary_rows if r["analysis_type"] == "confirmatory"]
    for r in confirmatory:
        if math.isfinite(to_float(r["mean_delta"])) and (to_float(r["ci_low"]) > 0 or to_float(r["ci_high"]) < 0) and to_float(r["mean_delta"]) > 0:
            seeds.append({
                "title": "Confirmatory calibration effect reverses in aggregate",
                "summary": "The repaired confirmatory comparison is not directionally supported in aggregate, so the claim should be narrowed and stratified.",
                "seed_type": "subgroup_reversal",
                "trigger": r["comparison"],
                "follow_up_questions": ["Which datasets drive the reversal?", "Does the effect depend on k_classes?", "Is the effect stable across model families?"],
                "tags": ["calibration", "paired-analysis", "revision-risk"],
                "confidence": 0.74,
                "evidence_paths": [str(TASK02 / "per_run_metrics.csv"), str(TASK01 / "inventory.csv")],
            })
            break

    results = {
        "status": "ok",
        "project_root": str(ROOT),
        "task01_usable_runs": len(usable_runs) if isinstance(usable_runs, list) else int(task01_results.get("usable_runs", 0)),
        "n_datasets": len(by_dataset),
        "n_models": len(by_family),
        "summary_rows": len(summary_rows),
        "appendix_rows": len(appendix_rows),
        "figures": fig_list,
        "metric_columns": {"ece": metric_ece, "nll": metric_nll, "risk_at_0.90": metric_risk90},
    }
    if seeds:
        results["research_seeds"] = seeds
        (ROOT / "research_seeds.json").write_text(json.dumps(seeds, indent=2, sort_keys=True), encoding="utf-8")
    (ROOT / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    safe_print("Done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())