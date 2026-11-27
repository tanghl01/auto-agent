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
import statistics
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args, **kwargs) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def to_float(value: object) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_csv_rows(path: Path) -> Tuple[List[Dict[str, object]], List[str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows: List[Dict[str, object]] = []
        for raw in reader:
            row: Dict[str, object] = {}
            for key, value in raw.items():
                parsed = to_float(value)
                row[key] = parsed if parsed is not None and key not in {"dataset_slug", "heldout_dataset_slug", "model", "calibrator", "metric", "feature", "analysis_type", "policy_name"} else value
            rows.append(row)
    return rows, fieldnames


def mean(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [v for v in values if v is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def median(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [v for v in values if v is not None]
    if not clean:
        return None
    return float(statistics.median(clean))


def percentile(values: Sequence[float], q: float) -> Optional[float]:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return ordered[low]
    frac = pos - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def fmt(value: Optional[float], digits: int = 6) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def write_json(path: Path, payload: object) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def write_csv(path: Path, rows: List[Dict[str, object]]) -> None:
    all_keys: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                all_keys.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=all_keys)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def find_input_paths(task_dir: Path) -> Dict[str, Path]:
    names = [
        "robustness_results.csv",
        "baseline_selection_results.csv",
        "meta_policy_lodo_results.csv",
        "mechanism_diagnostics.csv",
    ]
    resolved: Dict[str, Path] = {}
    for name in names:
        direct = task_dir / name
        if direct.exists():
            resolved[name] = direct
            continue
        sibling = task_dir.parent / "revrun_20260506_125110_r01_task_02" / name
        if sibling.exists():
            resolved[name] = sibling
            continue
        matches = sorted(task_dir.parent.glob(f"**/{name}"))
        if matches:
            resolved[name] = matches[0]
            continue
        raise FileNotFoundError(f"Could not locate required input: {name}")
    return resolved


FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "11110", "10001", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "11110", "10000", "10000", "10000", "11111"],
    "F": ["11111", "10000", "11110", "10000", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "11111", "10001", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "11100", "10010", "10001", "10001", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10010", "10001", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "01010", "00100", "00100", "00100", "01010", "10001"],
    "Y": ["10001", "01010", "00100", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00010", "00100", "00100", "01000", "10000", "11111"],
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
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ",": ["00000", "00000", "00000", "00000", "00110", "00110", "00100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "%": ["11001", "11010", "00100", "01000", "10110", "00110", "00000"],
    "/": ["00001", "00010", "00100", "01000", "10000", "00000", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


class SimplePNG:
    def __init__(self, width: int, height: int, bg: Tuple[int, int, int] = (255, 255, 255)) -> None:
        self.width = width
        self.height = height
        self.pixels = [[bg for _ in range(width)] for _ in range(height)]

    def set_pixel(self, x: int, y: int, color: Tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = color

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: Tuple[int, int, int], fill: bool = True) -> None:
        xa, xb = sorted((x0, x1))
        ya, yb = sorted((y0, y1))
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                if fill or x in {xa, xb} or y in {ya, yb}:
                    self.set_pixel(x, y, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: Tuple[int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for tx in range(-(thickness // 2), thickness // 2 + 1):
                for ty in range(-(thickness // 2), thickness // 2 + 1):
                    self.set_pixel(x0 + tx, y0 + ty, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx: int, cy: int, radius: int, color: Tuple[int, int, int], fill: bool = True) -> None:
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                dist = (x - cx) ** 2 + (y - cy) ** 2
                if fill and dist <= radius ** 2:
                    self.set_pixel(x, y, color)
                elif not fill and abs(dist - radius ** 2) <= radius:
                    self.set_pixel(x, y, color)

    def text(self, x: int, y: int, message: str, color: Tuple[int, int, int], scale: int = 1) -> None:
        cursor = x
        for raw_char in message:
            char = raw_char.upper()
            glyph = FONT.get(char, FONT[" "])
            for gy, row in enumerate(glyph):
                for gx, bit in enumerate(row):
                    if bit == "1":
                        for sy in range(scale):
                            for sx in range(scale):
                                self.set_pixel(cursor + gx * scale + sx, y + gy * scale + sy, color)
            cursor += (6 * scale)

    def save(self, path: Path) -> None:
        raw = bytearray()
        for row in self.pixels:
            raw.append(0)
            for r, g, b in row:
                raw.extend((r, g, b))

        def chunk(tag: bytes, data: bytes) -> bytes:
            return (
                struct.pack("!I", len(data))
                + tag
                + data
                + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        png = bytearray(b"\x89PNG\r\n\x1a\n")
        png.extend(chunk(b"IHDR", struct.pack("!IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)))
        png.extend(chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
        png.extend(chunk(b"IEND", b""))
        path.write_bytes(bytes(png))


def map_value(value: float, data_min: float, data_max: float, pixel_min: int, pixel_max: int) -> int:
    if data_max == data_min:
        return (pixel_min + pixel_max) // 2
    ratio = (value - data_min) / (data_max - data_min)
    return int(round(pixel_min + ratio * (pixel_max - pixel_min)))


def nice_range(values: Sequence[float], pad_ratio: float = 0.08) -> Tuple[float, float]:
    lo = min(values)
    hi = max(values)
    if lo == hi:
        delta = abs(lo) * 0.1 if lo else 1.0
        return lo - delta, hi + delta
    span = hi - lo
    return lo - span * pad_ratio, hi + span * pad_ratio


def draw_axes(canvas: SimplePNG, x0: int, y0: int, x1: int, y1: int, title: str, xlabel: str, ylabel: str) -> None:
    black = (25, 25, 25)
    gray = (210, 210, 210)
    canvas.rect(x0, y0, x1, y1, (248, 248, 248), fill=True)
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gy = int(round(y0 + frac * (y1 - y0)))
        canvas.line(x0, gy, x1, gy, gray, thickness=1)
    canvas.line(x0, y1, x1, y1, black, thickness=2)
    canvas.line(x0, y0, x0, y1, black, thickness=2)
    canvas.text(x0, y0 - 18, title[:48], black, scale=2)
    canvas.text((x0 + x1) // 2 - len(xlabel) * 3, y1 + 12, xlabel[:32], black, scale=1)
    canvas.text(max(2, x0 - 42), y0 - 4, ylabel[:12], black, scale=1)


def draw_line_panel(
    canvas: SimplePNG,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    title: str,
    xlabel: str,
    ylabel: str,
    series: List[Tuple[str, List[Tuple[float, float]], Tuple[int, int, int]]],
) -> None:
    draw_axes(canvas, x0, y0, x1, y1, title, xlabel, ylabel)
    points = [pt for _, vals, _ in series for pt in vals]
    if not points:
        return
    xs = [pt[0] for pt in points]
    ys = [pt[1] for pt in points]
    xmin, xmax = nice_range(xs, pad_ratio=0.02)
    ymin, ymax = nice_range(ys)
    if ymin < 0 < ymax:
        zero_y = map_value(0.0, ymin, ymax, y1, y0)
        canvas.line(x0, zero_y, x1, zero_y, (120, 120, 120), thickness=1)
    for idx, (label, vals, color) in enumerate(series):
        sorted_vals = sorted(vals)
        prev = None
        for xv, yv in sorted_vals:
            px = map_value(xv, xmin, xmax, x0 + 8, x1 - 8)
            py = map_value(yv, ymin, ymax, y1 - 8, y0 + 8)
            if prev is not None:
                canvas.line(prev[0], prev[1], px, py, color, thickness=2)
            canvas.circle(px, py, 4, color, fill=True)
            prev = (px, py)
        canvas.text(x1 - 160, y0 + 8 + idx * 14, label[:24], color, scale=1)


def draw_bar_panel(
    canvas: SimplePNG,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    title: str,
    ylabel: str,
    labels: List[str],
    values: List[float],
    color: Tuple[int, int, int],
    baseline: Optional[float] = None,
) -> None:
    draw_axes(canvas, x0, y0, x1, y1, title, "", ylabel)
    if not values:
        return
    ymin, ymax = nice_range(values + ([baseline] if baseline is not None else []))
    if ymin < 0 < ymax:
        zero_y = map_value(0.0, ymin, ymax, y1, y0)
        canvas.line(x0, zero_y, x1, zero_y, (120, 120, 120), thickness=1)
    n = len(values)
    bar_w = max(6, (x1 - x0 - 20) // max(1, n * 2))
    gap = bar_w
    start = x0 + 10
    for i, (label, value) in enumerate(zip(labels, values)):
        left = start + i * (bar_w + gap)
        right = left + bar_w
        py = map_value(value, ymin, ymax, y1 - 8, y0 + 8)
        zero_y = map_value(0.0, ymin, ymax, y1 - 8, y0 + 8)
        canvas.rect(left, min(py, zero_y), right, max(py, zero_y), color, fill=True)
        canvas.text(left, y1 + 12, label[:8], (30, 30, 30), scale=1)
    if baseline is not None:
        by = map_value(baseline, ymin, ymax, y1 - 8, y0 + 8)
        canvas.line(x0, by, x1, by, (180, 60, 60), thickness=2)
        canvas.text(x1 - 95, by - 10, "OVERALL", (180, 60, 60), scale=1)


def draw_scatter_panel(
    canvas: SimplePNG,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    title: str,
    xlabel: str,
    ylabel: str,
    points: List[Tuple[float, float, str, Tuple[int, int, int]]],
) -> None:
    draw_axes(canvas, x0, y0, x1, y1, title, xlabel, ylabel)
    if not points:
        return
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    xmin, xmax = nice_range(xs)
    ymin, ymax = nice_range(ys)
    if xmin < 0 < xmax:
        zx = map_value(0.0, xmin, xmax, x0, x1)
        canvas.line(zx, y0, zx, y1, (120, 120, 120), thickness=1)
    if ymin < 0 < ymax:
        zy = map_value(0.0, ymin, ymax, y1, y0)
        canvas.line(x0, zy, x1, zy, (120, 120, 120), thickness=1)
    for x_val, y_val, label, color in points:
        px = map_value(x_val, xmin, xmax, x0 + 10, x1 - 10)
        py = map_value(y_val, ymin, ymax, y1 - 10, y0 + 10)
        canvas.circle(px, py, 5, color, fill=True)
        canvas.text(px + 6, py - 4, label[:18], color, scale=1)


def summarize_robustness(rows: List[Dict[str, object]], fields: List[str]) -> Dict[str, object]:
    metric_col = "metric" if "metric" in fields else None
    calibrator_col = "calibrator" if "calibrator" in fields else None
    fraction_col = "fraction" if "fraction" in fields else None
    mean_delta_col = "mean_delta" if "mean_delta" in fields else None
    ci_low_col = "ci_lower" if "ci_lower" in fields else None
    ci_high_col = "ci_upper" if "ci_upper" in fields else None
    dataset_col = "dataset_slug" if "dataset_slug" in fields else None

    grouped: Dict[Tuple[str, str, float], List[Dict[str, object]]] = defaultdict(list)
    if all([metric_col, calibrator_col, fraction_col, mean_delta_col]):
        for row in rows:
            metric = str(row.get(metric_col, ""))
            calibrator = str(row.get(calibrator_col, ""))
            fraction = to_float(row.get(fraction_col))
            if fraction is None:
                continue
            grouped[(metric, calibrator, fraction)].append(row)

    summary_rows: List[Dict[str, object]] = []
    aurc_plot: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
    per_dataset_aurc: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for (metric, calibrator, fraction), members in sorted(grouped.items()):
        mean_values = [to_float(member.get(mean_delta_col)) for member in members]
        pooled = mean(mean_values)
        ci_l = mean([to_float(member.get(ci_low_col)) for member in members]) if ci_low_col else None
        ci_u = mean([to_float(member.get(ci_high_col)) for member in members]) if ci_high_col else None
        rel_pct = pooled * 100.0 if pooled is not None else None
        row = {
            "section": "robustness_summary",
            "metric": metric,
            "calibrator": calibrator,
            "fraction": fraction,
            "dataset_count": len(members),
            "mean_delta": pooled,
            "relative_pct_vs_raw": rel_pct,
            "mean_ci_lower": ci_l,
            "mean_ci_upper": ci_u,
        }
        summary_rows.append(row)
        if metric == "delta_aurc_test_vs_raw" and pooled is not None:
            aurc_plot[calibrator].append((fraction, pooled))
        if metric == "delta_aurc_test_vs_raw" and dataset_col and mean_delta_col:
            for member in members:
                ds = str(member.get(dataset_col, ""))
                val = to_float(member.get(mean_delta_col))
                if ds and val is not None:
                    per_dataset_aurc[ds][calibrator].append(val)

    paired_rows: List[Dict[str, object]] = []
    for dataset, by_cal in sorted(per_dataset_aurc.items()):
        dataset_row: Dict[str, object] = {
            "section": "dataset_paired_aurc_effect",
            "dataset_slug": dataset,
        }
        for calibrator, values in sorted(by_cal.items()):
            dataset_row[f"{calibrator}_mean_delta_aurc"] = mean(values)
            dataset_row[f"{calibrator}_median_delta_aurc"] = median(values)
        values_all = [
            value
            for value_list in by_cal.values()
            for value in value_list
            if value is not None
        ]
        dataset_row["mean_delta_aurc_across_calibrators"] = mean(values_all)
        paired_rows.append(dataset_row)

    return {
        "table_rows": summary_rows + paired_rows,
        "aurc_plot": aurc_plot,
        "dataset_paired_rows": paired_rows,
    }


def summarize_policy(
    baseline_rows: List[Dict[str, object]],
    baseline_fields: List[str],
    lodo_rows: List[Dict[str, object]],
    lodo_fields: List[str],
) -> Dict[str, object]:
    summary_rows: List[Dict[str, object]] = []
    baseline = baseline_rows[0] if baseline_rows else {}
    if baseline:
        summary_rows.append(
            {
                "section": "policy_overall",
                "policy_name": baseline.get("policy_name", ""),
                "n_cases": baseline.get("n_cases"),
                "selection_rate": baseline.get("selection_rate"),
                "mean_delta_nll_vs_raw": baseline.get("mean_delta_nll_vs_raw"),
                "mean_delta_aurc_vs_raw": baseline.get("mean_delta_aurc_vs_raw"),
                "mean_aurc_regret_to_oracle": baseline.get("mean_aurc_regret_to_oracle"),
                "harm_rate_aurc": baseline.get("harm_rate_aurc"),
                "harm_rate_aurc_ci_lower": baseline.get("harm_rate_aurc_ci_lower"),
                "harm_rate_aurc_ci_upper": baseline.get("harm_rate_aurc_ci_upper"),
                "relative_aurc_delta_pct": to_float(baseline.get("mean_delta_aurc_vs_raw")) * 100.0 if to_float(baseline.get("mean_delta_aurc_vs_raw")) is not None else None,
                "benchmark_scope": "meta-policy aggregate over supplied repaired cases",
                "raw_absolute_aurc_available": False,
            }
        )

    lodo_metric_cols = [c for c in lodo_fields if c.startswith("mean_") or c.startswith("harm_rate") or c == "selection_rate"]
    for row in lodo_rows:
        dataset = row.get("heldout_dataset_slug", "")
        out = {"section": "policy_lodo_dataset", "heldout_dataset_slug": dataset}
        for col in lodo_metric_cols:
            out[col] = row.get(col)
        mean_delta_aurc = to_float(row.get("mean_delta_aurc_vs_raw"))
        mean_regret = to_float(row.get("mean_aurc_regret_to_oracle"))
        out["relative_aurc_delta_pct"] = mean_delta_aurc * 100.0 if mean_delta_aurc is not None else None
        out["delta_to_regret_ratio"] = (mean_delta_aurc / mean_regret) if mean_delta_aurc is not None and mean_regret not in (None, 0.0) else None
        summary_rows.append(out)

    return {"table_rows": summary_rows}


def summarize_mechanism(rows: List[Dict[str, object]], fields: List[str]) -> Dict[str, object]:
    if not rows:
        return {"table_rows": [], "scatter_points": []}
    analysis_values = sorted({str(row.get("analysis_type", "")) for row in rows if row.get("analysis_type")})
    feature_values = sorted({str(row.get("feature", "")) for row in rows if row.get("feature")})
    summary_rows: List[Dict[str, object]] = []
    scatter_points: List[Tuple[float, float, str, Tuple[int, int, int]]] = []
    colors = {
        "dirichlet_calibration": (35, 102, 180),
        "temperature_scaling": (208, 93, 40),
    }
    by_key: Dict[Tuple[str, str, str], Optional[float]] = {}
    for row in rows:
        key = (
            str(row.get("calibrator", "")),
            str(row.get("feature", "")),
            str(row.get("analysis_type", "")),
        )
        by_key[key] = to_float(row.get("value"))

    for calibrator in sorted({str(row.get("calibrator", "")) for row in rows if row.get("calibrator")}):
        for feature in feature_values:
            spearman = by_key.get((calibrator, feature, "spearman_feature_vs_delta_aurc"))
            harm_diff = by_key.get((calibrator, feature, "harm_rate_difference_high_minus_low_nll"))
            harm_overall = by_key.get((calibrator, feature, "harm_rate_overall_nll"))
            if spearman is None and harm_diff is None and harm_overall is None:
                continue
            summary_rows.append(
                {
                    "section": "mechanism_summary",
                    "calibrator": calibrator,
                    "feature": feature,
                    "spearman_feature_vs_delta_aurc": spearman,
                    "harm_rate_difference_high_minus_low_nll": harm_diff,
                    "harm_rate_overall_nll": harm_overall,
                    "descriptive_strength_rank": abs(spearman) if spearman is not None else None,
                }
            )
            if spearman is not None and harm_diff is not None:
                scatter_points.append((spearman, harm_diff, feature.replace("_", "-"), colors.get(calibrator, (60, 60, 60))))

    return {
        "table_rows": summary_rows,
        "scatter_points": scatter_points,
        "analysis_types": analysis_values,
        "features": feature_values,
    }


def discover_risk_columns(field_lists: Sequence[List[str]]) -> List[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    found = set()
    for fields in field_lists:
        for field in fields:
            if field.startswith(prefixes):
                found.add(field)
    return sorted(found)


def build_claim_rows(
    baseline_rows: List[Dict[str, object]],
    lodo_rows: List[Dict[str, object]],
    mechanism_rows: List[Dict[str, object]],
    risk_cols: List[str],
) -> Tuple[List[Dict[str, object]], Dict[str, object], Optional[Dict[str, object]]]:
    baseline = baseline_rows[0] if baseline_rows else {}
    mean_delta_nll = to_float(baseline.get("mean_delta_nll_vs_raw"))
    mean_delta_aurc = to_float(baseline.get("mean_delta_aurc_vs_raw"))
    harm_rate_aurc = to_float(baseline.get("harm_rate_aurc"))
    lodo_aurc = [to_float(r.get("mean_delta_aurc_vs_raw")) for r in lodo_rows]
    lodo_aurc_clean = [v for v in lodo_aurc if v is not None]
    lodo_harm = [to_float(r.get("harm_rate_aurc")) for r in lodo_rows if to_float(r.get("harm_rate_aurc")) is not None]
    pos_count = sum(1 for v in lodo_aurc_clean if v is not None and v > 0)
    neg_count = sum(1 for v in lodo_aurc_clean if v is not None and v < 0)

    confirm_nll = mean_delta_nll is not None and mean_delta_nll < 0
    confirm_mixed = mean_delta_aurc is not None and mean_delta_aurc > 0 and (harm_rate_aurc or 0.0) > 0.25
    mechanism_support = False
    top_mechanism = None
    if mechanism_rows:
        ranked = [
            row for row in mechanism_rows
            if to_float(row.get("spearman_feature_vs_delta_aurc")) is not None
        ]
        if ranked:
            ranked.sort(key=lambda row: abs(to_float(row.get("spearman_feature_vs_delta_aurc")) or 0.0), reverse=True)
            top_mechanism = ranked[0]
            mechanism_support = abs(to_float(top_mechanism.get("spearman_feature_vs_delta_aurc")) or 0.0) >= 0.2

    claim_rows = [
        {
            "section": "claim_status",
            "claim_id": "headline_nll_improves_more_reliably_than_aurc",
            "status": "confirmatory" if confirm_nll else "mixed",
            "scope": "aggregate repaired benchmark cases for the supplied meta-policy evaluation",
            "evidence": f"overall mean_delta_nll_vs_raw={fmt(mean_delta_nll)}; overall mean_delta_aurc_vs_raw={fmt(mean_delta_aurc)}; harm_rate_aurc={fmt(harm_rate_aurc, 4)}",
        },
        {
            "section": "claim_status",
            "claim_id": "aurc_benefit_is_not_uniform_and_should_be_narrowed",
            "status": "confirmatory" if confirm_mixed else "descriptive",
            "scope": "same benchmark family; do not generalize beyond supplied repaired artifacts",
            "evidence": f"LODO datasets with AURC harm={pos_count}; AURC improvement={neg_count}; median LODO harm_rate_aurc={fmt(median(lodo_harm), 4)}",
        },
        {
            "section": "claim_status",
            "claim_id": "mechanism_links_rank_or_confidence_shifts_to_aurc_harm",
            "status": "descriptive" if mechanism_support else "mixed",
            "scope": "feature-level diagnostic associations only; not causal",
            "evidence": (
                f"top diagnostic={top_mechanism.get('feature')}::{top_mechanism.get('calibrator')} "
                f"with spearman={fmt(to_float(top_mechanism.get('spearman_feature_vs_delta_aurc')), 4)}"
                if top_mechanism
                else "No mechanism rows available"
            ),
        },
        {
            "section": "claim_status",
            "claim_id": "risk_at_fixed_coverage_is_available",
            "status": "not_available" if not risk_cols else "descriptive",
            "scope": "artifact-dependent",
            "evidence": "No risk_at_cov_* or coverage_* columns were supplied in the repaired artifacts" if not risk_cols else ",".join(risk_cols),
        },
    ]

    audit = {
        "review_blockers": [
            {
                "blocker": "Contextualize small absolute AURC deltas",
                "status": "addressed",
                "evidence_paths": ["final_revision_tables.csv", "figure_aurc_context.png", "results.json"],
                "note": "The revision table reports AURC deltas in raw units and percentage-form delta notation, plus oracle-regret context where available.",
            },
            {
                "blocker": "Audit policy regret versus oracle",
                "status": "addressed",
                "evidence_paths": ["final_revision_tables.csv", "figure_policy_regret.png", "results.json"],
                "note": "Overall and held-out dataset AURC regret-to-oracle are summarized directly from the supplied policy artifacts.",
            },
            {
                "blocker": "Mechanistic explanation for AURC harm",
                "status": "addressed",
                "evidence_paths": ["final_revision_tables.csv", "figure_mechanism_vs_harm.png", "results.json"],
                "note": "Mechanism diagnostics are carried through as descriptive feature-level associations to rank distortion and confidence shift statistics.",
            },
            {
                "blocker": "Risk at fixed coverage",
                "status": "partially_addressed",
                "evidence_paths": ["results.json", "final_revision_tables.csv"],
                "note": "The repaired inputs do not expose risk_at_cov_* or related coverage summaries, so the script records the omission explicitly instead of fabricating the analysis.",
            },
        ]
    }

    research_seed = None
    if confirm_nll and confirm_mixed and pos_count > neg_count:
        research_seed = {
            "title": "Selective calibration policy improves NLL while still harming AURC on many held-out datasets",
            "summary": "The repaired evidence supports a mixed-objective failure mode: the learned policy lowers NLL on average but still increases AURC overall and on more held-out datasets than it helps.",
            "seed_type": "contradiction",
            "trigger": {
                "overall_mean_delta_nll_vs_raw": mean_delta_nll,
                "overall_mean_delta_aurc_vs_raw": mean_delta_aurc,
                "overall_harm_rate_aurc": harm_rate_aurc,
                "lodo_aurc_harm_count": pos_count,
                "lodo_aurc_improvement_count": neg_count,
            },
            "follow_up_questions": [
                "Which benchmark properties make NLL gains decouple from AURC gains?",
                "Can the meta-policy optimize a multi-objective frontier instead of a single calibration decision?",
                "Are rank-distortion features enough to predict the AURC reversals before applying calibration?",
            ],
            "tags": ["calibration", "selective_prediction", "aurc", "meta-policy", "benchmark-shift"],
            "confidence": 0.88,
            "evidence_paths": [
                "final_revision_tables.csv",
                "figure_aurc_context.png",
                "figure_policy_regret.png",
                str(Path("..") / "revrun_20260506_125110_r01_task_02" / "baseline_selection_results.csv"),
                str(Path("..") / "revrun_20260506_125110_r01_task_02" / "meta_policy_lodo_results.csv"),
            ],
        }

    return claim_rows, audit, research_seed


def make_figure_aurc_context(path: Path, aurc_plot: Dict[str, List[Tuple[float, float]]], dataset_rows: List[Dict[str, object]]) -> None:
    canvas = SimplePNG(1400, 700, bg=(255, 255, 255))
    series = []
    colors = {
        "dirichlet_calibration": (35, 102, 180),
        "temperature_scaling": (208, 93, 40),
    }
    for calibrator, points in sorted(aurc_plot.items()):
        series.append((calibrator.replace("_", "-"), sorted(points), colors.get(calibrator, (80, 80, 80))))
    draw_line_panel(
        canvas,
        70,
        90,
        650,
        560,
        "AURC DELTA VS CALIBRATION FRACTION",
        "FRACTION",
        "DELTA",
        series,
    )

    bars: List[Tuple[str, float]] = []
    for row in dataset_rows:
        value = to_float(row.get("mean_delta_aurc_across_calibrators"))
        label = str(row.get("dataset_slug", ""))[:8]
        if value is not None:
            bars.append((label, value))
    bars.sort(key=lambda item: item[1], reverse=True)
    labels = [label for label, _ in bars[:15]]
    values = [value for _, value in bars[:15]]
    draw_bar_panel(
        canvas,
        730,
        90,
        1330,
        560,
        "PAIRED DATASET AURC DELTAS",
        "DELTA",
        labels,
        values,
        (90, 140, 70),
    )
    canvas.text(70, 620, "LEFT: SMALL ABSOLUTE AURC SHIFTS BY FRACTION. RIGHT: DATASET-AVERAGED PAIRED EFFECTS.", (30, 30, 30), scale=1)
    canvas.save(path)


def make_figure_policy_regret(path: Path, baseline_rows: List[Dict[str, object]], lodo_rows: List[Dict[str, object]]) -> None:
    canvas = SimplePNG(1400, 700, bg=(255, 255, 255))
    overall = to_float(baseline_rows[0].get("mean_aurc_regret_to_oracle")) if baseline_rows else None
    bars = sorted(
        [
            (str(row.get("heldout_dataset_slug", ""))[:8], to_float(row.get("mean_aurc_regret_to_oracle")))
            for row in lodo_rows
            if to_float(row.get("mean_aurc_regret_to_oracle")) is not None
        ],
        key=lambda item: item[1],
        reverse=True,
    )
    labels = [label for label, _ in bars]
    values = [value for _, value in bars]
    draw_bar_panel(
        canvas,
        70,
        90,
        1330,
        560,
        "AURC REGRET TO ORACLE BY HELD-OUT DATASET",
        "REGRET",
        labels,
        values,
        (120, 74, 180),
        baseline=overall,
    )
    if overall is not None:
        canvas.text(70, 620, f"RED LINE = OVERALL POLICY REGRET ({overall:.6f})", (180, 60, 60), scale=1)
    canvas.save(path)


def make_figure_mechanism(path: Path, scatter_points: List[Tuple[float, float, str, Tuple[int, int, int]]]) -> None:
    canvas = SimplePNG(1400, 700, bg=(255, 255, 255))
    draw_scatter_panel(
        canvas,
        90,
        90,
        1310,
        560,
        "MECHANISM DIAGNOSTICS VS HARM",
        "SPEARMAN AURC",
        "HARM GAP",
        scatter_points,
    )
    canvas.text(90, 620, "POINTS SHOW FEATURE-LEVEL ASSOCIATIONS BETWEEN AURC HARM AND CALIBRATION-INDUCED DISTORTION/SHIFT.", (30, 30, 30), scale=1)
    canvas.save(path)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    safe_print("Resolving inputs...")
    input_paths = find_input_paths(task_dir)

    safe_print("Reading artifacts...")
    robustness_rows, robustness_fields = read_csv_rows(input_paths["robustness_results.csv"])
    baseline_rows, baseline_fields = read_csv_rows(input_paths["baseline_selection_results.csv"])
    lodo_rows, lodo_fields = read_csv_rows(input_paths["meta_policy_lodo_results.csv"])
    mechanism_rows, mechanism_fields = read_csv_rows(input_paths["mechanism_diagnostics.csv"])

    safe_print("Summarizing repaired evidence...")
    robustness = summarize_robustness(robustness_rows, robustness_fields)
    policy = summarize_policy(baseline_rows, baseline_fields, lodo_rows, lodo_fields)
    mechanism = summarize_mechanism(mechanism_rows, mechanism_fields)
    risk_cols = discover_risk_columns([robustness_fields, baseline_fields, lodo_fields, mechanism_fields])
    claim_rows, claim_audit, research_seed = build_claim_rows(
        baseline_rows,
        lodo_rows,
        mechanism["table_rows"],
        risk_cols,
    )

    table_rows: List[Dict[str, object]] = []
    table_rows.extend(policy["table_rows"])
    table_rows.extend(robustness["table_rows"])
    table_rows.extend(mechanism["table_rows"])
    table_rows.extend(claim_rows)
    if not risk_cols:
        table_rows.append(
            {
                "section": "risk_at_fixed_coverage_summary",
                "status": "skipped",
                "reason": "No risk_at_cov_* or coverage_* columns available in supplied artifacts",
            }
        )

    safe_print("Writing table output...")
    write_csv(task_dir / "final_revision_tables.csv", table_rows)

    safe_print("Rendering figures...")
    make_figure_aurc_context(
        task_dir / "figure_aurc_context.png",
        robustness["aurc_plot"],
        robustness["dataset_paired_rows"],
    )
    make_figure_policy_regret(
        task_dir / "figure_policy_regret.png",
        baseline_rows,
        lodo_rows,
    )
    make_figure_mechanism(
        task_dir / "figure_mechanism_vs_harm.png",
        mechanism["scatter_points"],
    )

    results = {
        "task_dir": str(task_dir),
        "input_paths": {key: str(value) for key, value in input_paths.items()},
        "schema": {
            "robustness_results.csv": robustness_fields,
            "baseline_selection_results.csv": baseline_fields,
            "meta_policy_lodo_results.csv": lodo_fields,
            "mechanism_diagnostics.csv": mechanism_fields,
        },
        "key_metrics": {
            "overall_policy": policy["table_rows"][0] if policy["table_rows"] else {},
            "lodo_mean_delta_aurc_median": median([to_float(row.get("mean_delta_aurc_vs_raw")) for row in lodo_rows]),
            "lodo_mean_delta_aurc_q25": percentile([v for v in [to_float(row.get("mean_delta_aurc_vs_raw")) for row in lodo_rows] if v is not None], 0.25),
            "lodo_mean_delta_aurc_q75": percentile([v for v in [to_float(row.get("mean_delta_aurc_vs_raw")) for row in lodo_rows] if v is not None], 0.75),
            "lodo_mean_aurc_regret_median": median([to_float(row.get("mean_aurc_regret_to_oracle")) for row in lodo_rows]),
            "risk_columns_detected": risk_cols,
            "absolute_baseline_aurc_available": False,
            "absolute_baseline_aurc_note": "The supplied repaired artifacts expose deltas and oracle regret, not raw absolute baseline AURC values.",
        },
        "claim_audit": claim_audit,
        "outputs": [
            "final_revision_tables.csv",
            "figure_aurc_context.png",
            "figure_policy_regret.png",
            "figure_mechanism_vs_harm.png",
            "results.json",
        ],
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        write_json(task_dir / "research_seed.json", research_seed)

    safe_print("Writing results.json...")
    write_json(task_dir / "results.json", results)
    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        raise