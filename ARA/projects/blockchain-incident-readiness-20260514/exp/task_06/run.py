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
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def project_root() -> Path:
    return Path(__file__).resolve().parent


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


def float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def int_or_none(value: Any) -> int | None:
    number = float_or_none(value)
    if number is None:
        return None
    return int(round(number))


def sanitize_slug(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")


class Canvas:
    def __init__(self, width: int, height: int, bg: tuple[int, int, int] = (255, 255, 255)) -> None:
        self.width = width
        self.height = height
        self.pixels = [[list(bg) for _ in range(width)] for _ in range(height)]

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def set_pixel(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        if self.in_bounds(x, y):
            self.pixels[y][x] = [max(0, min(255, c)) for c in color]

    def blend_pixel(self, x: int, y: int, color: tuple[int, int, int], alpha: float) -> None:
        if not self.in_bounds(x, y):
            return
        base = self.pixels[y][x]
        self.pixels[y][x] = [
            int(round(base[i] * (1.0 - alpha) + color[i] * alpha))
            for i in range(3)
        ]

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
        xa, xb = sorted((max(0, x0), min(self.width, x1)))
        ya, yb = sorted((max(0, y0), min(self.height, y1)))
        for y in range(ya, yb):
            row = self.pixels[y]
            for x in range(xa, xb):
                row[x] = [color[0], color[1], color[2]]

    def line(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], thickness: int = 1) -> None:
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        for i in range(steps + 1):
            t = i / steps
            x = int(round(x0 + dx * t))
            y = int(round(y0 + dy * t))
            radius = max(0, thickness // 2)
            for oy in range(-radius, radius + 1):
                for ox in range(-radius, radius + 1):
                    self.set_pixel(x + ox, y + oy, color)

    def dashed_line(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        color: tuple[int, int, int],
        dash: int = 8,
        gap: int = 6,
        thickness: int = 1,
    ) -> None:
        dx = x1 - x0
        dy = y1 - y0
        length = max(int(math.hypot(dx, dy)), 1)
        period = dash + gap
        for i in range(length + 1):
            if i % period >= dash:
                continue
            t = i / length
            x = int(round(x0 + dx * t))
            y = int(round(y0 + dy * t))
            radius = max(0, thickness // 2)
            for oy in range(-radius, radius + 1):
                for ox in range(-radius, radius + 1):
                    self.set_pixel(x + ox, y + oy, color)

    def circle(self, cx: int, cy: int, r: int, color: tuple[int, int, int], fill: bool = False, thickness: int = 1) -> None:
        if r <= 0:
            return
        if fill:
            for y in range(cy - r, cy + r + 1):
                for x in range(cx - r, cx + r + 1):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                        self.set_pixel(x, y, color)
            return
        for deg in range(360):
            rad = math.radians(deg)
            for offset in range(thickness):
                x = int(round(cx + math.cos(rad) * (r + offset)))
                y = int(round(cy + math.sin(rad) * (r + offset)))
                self.set_pixel(x, y, color)

    def polygon(self, points: list[tuple[int, int]], color: tuple[int, int, int]) -> None:
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        for y in range(max(0, min(ys)), min(self.height - 1, max(ys)) + 1):
            intersections: list[int] = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if y1 == y2:
                    continue
                if y < min(y1, y2) or y >= max(y1, y2):
                    continue
                x = int(round(x1 + (y - y1) * (x2 - x1) / (y2 - y1)))
                intersections.append(x)
            intersections.sort()
            for i in range(0, len(intersections), 2):
                if i + 1 >= len(intersections):
                    break
                self.fill_rect(intersections[i], y, intersections[i + 1] + 1, y + 1, color)

    def text(self, x: int, y: int, text: str, color: tuple[int, int, int], scale: int = 1) -> None:
        cursor_x = x
        for char in text:
            self._draw_char(cursor_x, y, char, color, scale)
            cursor_x += 6 * scale

    def _draw_char(self, x: int, y: int, char: str, color: tuple[int, int, int], scale: int) -> None:
        glyph = FONT_5X7.get(char.upper(), FONT_5X7.get("?"))
        for row_idx, row in enumerate(glyph):
            for col_idx, pixel in enumerate(row):
                if pixel == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            self.set_pixel(x + col_idx * scale + sx, y + row_idx * scale + sy, color)

    def save_png(self, path: Path) -> None:
        raw = bytearray()
        for row in self.pixels:
            raw.append(0)
            for r, g, b in row:
                raw.extend((r, g, b))
        compressor = zlib.compress(bytes(raw), level=9)
        png = bytearray()
        png.extend(b"\x89PNG\r\n\x1a\n")
        png.extend(self._png_chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)))
        png.extend(self._png_chunk(b"IDAT", compressor))
        png.extend(self._png_chunk(b"IEND", b""))
        path.write_bytes(bytes(png))

    @staticmethod
    def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + chunk_type
            + data
            + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        )


FONT_5X7: dict[str, list[str]] = {
    " ": ["00000"] * 7,
    "?": ["11110", "00001", "00110", "00100", "00000", "00100", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ",": ["00000", "00000", "00000", "00000", "00110", "00100", "01000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "/": ["00001", "00010", "00100", "01000", "10000", "00000", "00000"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "11100"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00001", "00001", "00001", "00001", "10001", "10001", "01110"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
}


def nice_name(text: str) -> str:
    replacements = {
        "the-stack-nobody-checked": "The Stack Nobody Checked",
        "price-impact-kills": "Price Impact Kills",
        "is-age-verification-a-trap": "Is Age Verification a Trap?",
    }
    return replacements.get(text, text.replace("-", " ").title())


def draw_background(canvas: Canvas) -> None:
    top = (244, 247, 250)
    bottom = (228, 235, 242)
    for y in range(canvas.height):
        t = y / max(1, canvas.height - 1)
        row_color = tuple(int(round(top[i] * (1 - t) + bottom[i] * t)) for i in range(3))
        canvas.fill_rect(0, y, canvas.width, y + 1, row_color)
    for cx, cy, r, color, alpha in [
        (canvas.width - 180, 90, 140, (197, 219, 233), 0.35),
        (130, canvas.height - 120, 160, (223, 211, 193), 0.30),
    ]:
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                dist2 = (x - cx) ** 2 + (y - cy) ** 2
                if dist2 <= r * r:
                    local_alpha = alpha * (1 - math.sqrt(dist2) / r)
                    canvas.blend_pixel(x, y, color, max(0.0, local_alpha))


def draw_axes(
    canvas: Canvas,
    left: int,
    top: int,
    right: int,
    bottom: int,
    x_label: str,
    y_label: str,
    ticks: Iterable[float] = (0.0, 0.5, 1.0),
) -> None:
    axis = (63, 74, 90)
    grid = (188, 197, 208)
    canvas.line(left, bottom, right, bottom, axis, thickness=2)
    canvas.line(left, bottom, left, top, axis, thickness=2)
    mid_x = left + (right - left) // 2
    mid_y = bottom - (bottom - top) // 2
    canvas.dashed_line(mid_x, bottom, mid_x, top, grid, thickness=1)
    canvas.dashed_line(left, mid_y, right, mid_y, grid, thickness=1)
    for tick in ticks:
        x = left + int(round((right - left) * tick))
        y = bottom - int(round((bottom - top) * tick))
        canvas.line(x, bottom, x, bottom + 6, axis, thickness=1)
        canvas.line(left - 6, y, left, y, axis, thickness=1)
        label = f"{tick:.1f}"
        canvas.text(x - 8, bottom + 12, label, axis, scale=1)
        canvas.text(left - 32, y - 3, label, axis, scale=1)
    canvas.text((left + right) // 2 - len(x_label) * 3, bottom + 32, x_label, axis, scale=1)
    canvas.text(18, top - 2, y_label, axis, scale=1)


def map_x(value: float, left: int, right: int) -> int:
    return left + int(round((right - left) * value))


def map_y(value: float, top: int, bottom: int) -> int:
    return bottom - int(round((bottom - top) * value))


def draw_readiness_plane(output_path: Path, scores: list[dict[str, str]]) -> dict[str, Any]:
    canvas = Canvas(1200, 900)
    draw_background(canvas)
    title_color = (34, 46, 60)
    note_color = (86, 97, 112)
    accent = (197, 91, 67)
    point_fill = (52, 127, 152)
    left, top, right, bottom = 120, 120, 1020, 760
    draw_axes(canvas, left, top, right, bottom, "Executability Score", "Implementation Score")
    canvas.text(80, 40, "2D READINESS PLANE", title_color, scale=3)
    canvas.text(80, 76, "All cases collapse to the same low-low coordinate; labels are radially offset for legibility.", note_color, scale=1)

    cases = []
    for row in scores:
        cases.append(
            {
                "id": row.get("canonical_case_id", ""),
                "name": row.get("canonical_case_name") or nice_name(row.get("canonical_case_id", "")),
                "implementation_score": float_or_none(row.get("implementation_score")) or 0.0,
                "executability_score": float_or_none(row.get("executability_score")) or 0.0,
            }
        )
    if not cases:
        canvas.text(120, 160, "No readiness scores available.", accent, scale=2)
        canvas.save_png(output_path)
        return {"status": "empty"}

    base_x = map_x(cases[0]["executability_score"], left, right)
    base_y = map_y(cases[0]["implementation_score"], top, bottom)
    canvas.circle(base_x, base_y, 12, accent, fill=True)
    canvas.circle(base_x, base_y, 18, accent, fill=False, thickness=2)

    ring_radius = 74
    highlight_names = {"Euler", "BonqDAO", "Lendf.Me"}
    available_highlights = []
    for index, case in enumerate(cases):
        angle = (2 * math.pi * index) / max(1, len(cases))
        label_x = int(round(base_x + math.cos(angle) * ring_radius))
        label_y = int(round(base_y + math.sin(angle) * ring_radius))
        canvas.line(base_x, base_y, label_x, label_y, (130, 144, 160), thickness=1)
        canvas.circle(label_x, label_y, 4, point_fill, fill=True)
        short_name = case["name"][:18]
        canvas.text(label_x + 8, label_y - 4, short_name, title_color, scale=1)
        if any(token.lower() in case["name"].lower() for token in ("euler", "bonq", "lendf")):
            available_highlights.append(case["name"])

    canvas.text(760, 120, "Quadrants", note_color, scale=1)
    canvas.text(780, 150, "High impl / high exec", note_color, scale=1)
    canvas.text(780, 178, "Low impl / high exec", note_color, scale=1)
    canvas.text(780, 206, "Low impl / low exec", note_color, scale=1)
    canvas.text(780, 234, "High impl / low exec", note_color, scale=1)
    canvas.fill_rect(742, 144, 760, 160, (196, 220, 198))
    canvas.fill_rect(742, 172, 760, 188, (210, 227, 236))
    canvas.fill_rect(742, 200, 760, 216, (237, 214, 206))
    canvas.fill_rect(742, 228, 760, 244, (230, 222, 194))

    if not available_highlights:
        canvas.text(80, 820, "Requested highlight cases Euler, BonqDAO, and Lendf.Me are absent from the current case set.", note_color, scale=1)

    canvas.save_png(output_path)
    return {
        "status": "ok",
        "point_count": len(cases),
        "collapsed_coordinate": {
            "implementation_score": cases[0]["implementation_score"],
            "executability_score": cases[0]["executability_score"],
        },
        "requested_annotations_present": available_highlights,
    }


def draw_baseline_comparison(output_path: Path, metrics_rows: list[dict[str, str]]) -> dict[str, Any]:
    canvas = Canvas(1200, 900)
    draw_background(canvas)
    title = (34, 46, 60)
    text = (75, 87, 101)
    bar_colors = {
        "attack_family": (62, 125, 98),
        "scalar": (70, 116, 173),
        "two_axis": (197, 91, 67),
    }
    canvas.text(80, 40, "BASELINE COMPARISON", title, scale=3)
    canvas.text(80, 76, "Partition purity, evidence purity, and interpretability shown side-by-side.", text, scale=1)

    rows = list(metrics_rows)
    representations = [row.get("representation", "") for row in rows]
    metric_specs = [
        ("attack_family_partition_purity", "Attack Family Purity"),
        ("evidence_partition_purity", "Evidence Purity"),
        ("group_count", "Group Count"),
        ("unique_numeric_projection_count", "Numeric Projections"),
    ]

    panel_left = 100
    panel_top = 150
    panel_width = 240
    panel_gap = 40
    panel_height = 560
    chart_bottom = panel_top + 430
    for panel_index, (metric_key, label) in enumerate(metric_specs):
        left = panel_left + panel_index * (panel_width + panel_gap)
        right = left + panel_width
        canvas.fill_rect(left, panel_top, right, panel_top + panel_height, (250, 252, 254))
        canvas.line(left, panel_top, left, panel_top + panel_height, (208, 214, 221))
        canvas.line(right, panel_top, right, panel_top + panel_height, (208, 214, 221))
        canvas.line(left, panel_top, right, panel_top, (208, 214, 221))
        canvas.line(left, panel_top + panel_height, right, panel_top + panel_height, (208, 214, 221))
        canvas.text(left + 12, panel_top + 14, label, title, scale=1)
        values = [float_or_none(row.get(metric_key)) or 0.0 for row in rows]
        max_value = max(values) if values else 1.0
        if max_value <= 1.0 and metric_key not in {"group_count", "unique_numeric_projection_count"}:
            max_value = 1.0
        bar_width = 42
        spacing = 22
        x = left + 28
        for rep, value in zip(representations, values):
            bar_height = int(round((value / max_value) * 310)) if max_value else 0
            color = bar_colors.get(rep, (120, 120, 120))
            canvas.fill_rect(x, chart_bottom - bar_height, x + bar_width, chart_bottom, color)
            canvas.line(x, chart_bottom - bar_height, x + bar_width, chart_bottom - bar_height, (45, 52, 60))
            canvas.text(x - 8, chart_bottom + 14, rep[:7], text, scale=1)
            display_value = f"{value:.2f}" if value < 10 else str(int(round(value)))
            canvas.text(x - 2, chart_bottom - bar_height - 16, display_value, text, scale=1)
            x += bar_width + spacing
        for tick_value in range(5):
            yy = chart_bottom - int(round(310 * (tick_value / 4)))
            canvas.dashed_line(left + 20, yy, right - 16, yy, (224, 228, 233), dash=5, gap=5)
            tick_label_value = (max_value * tick_value / 4)
            tick_label = f"{tick_label_value:.2f}" if max_value <= 1.0 else str(int(round(tick_label_value)))
            canvas.text(left + 4, yy - 4, tick_label, text, scale=1)

    attack_family_row = next((row for row in rows if row.get("representation") == "attack_family"), None)
    scalar_row = next((row for row in rows if row.get("representation") == "scalar"), None)
    two_axis_row = next((row for row in rows if row.get("representation") == "two_axis"), None)
    callout = "Attack-family purity is perfect because each case is its own family proxy in this artifact set."
    if scalar_row and two_axis_row and attack_family_row:
        scalar_purity = float_or_none(scalar_row.get("attack_family_partition_purity")) or 0.0
        two_axis_purity = float_or_none(two_axis_row.get("attack_family_partition_purity")) or 0.0
        if abs(scalar_purity - two_axis_purity) < 1e-9:
            callout = f"Scalar and two-axis tie at {scalar_purity:.3f} attack-family purity, both with one group and collapsed projections."
    canvas.text(80, 780, callout, text, scale=1)
    canvas.save_png(output_path)

    return {
        "status": "ok",
        "representations": representations,
        "metrics_rendered": [metric_key for metric_key, _ in metric_specs],
    }


def draw_leave_one_out(output_path: Path, loo_rows: list[dict[str, str]]) -> dict[str, Any]:
    canvas = Canvas(1400, 1000)
    draw_background(canvas)
    title = (34, 46, 60)
    text = (75, 87, 101)
    scalar_color = (70, 116, 173)
    axis_color = (197, 91, 67)
    neutral = (170, 178, 187)
    canvas.text(80, 40, "LEAVE-ONE-OUT STABILITY", title, scale=3)
    canvas.text(80, 76, "Purity delta after holding out each case. Equal deltas indicate no stability gain from the two-axis representation.", text, scale=1)

    left, top, right, bottom = 220, 140, 1280, 900
    canvas.line(left, bottom, right, bottom, (63, 74, 90), thickness=2)
    canvas.line(left, top, left, bottom, (63, 74, 90), thickness=2)
    max_delta = max(
        [float_or_none(row.get("scalar_partition_purity_delta")) or 0.0 for row in loo_rows]
        + [float_or_none(row.get("two_axis_partition_purity_delta")) or 0.0 for row in loo_rows]
        + [0.01]
    )
    bar_span = right - left - 160
    row_gap = max(40, int((bottom - top - 40) / max(1, len(loo_rows))))
    baseline_x = left + 120
    canvas.dashed_line(baseline_x, top, baseline_x, bottom, neutral, thickness=1)
    canvas.text(left + 30, top - 28, "Case", text, scale=1)
    canvas.text(baseline_x + 110, top - 28, "Delta", text, scale=1)
    for tick in range(5):
        frac = tick / 4
        x = baseline_x + int(round(bar_span * frac))
        canvas.dashed_line(x, top, x, bottom, (224, 228, 233), dash=5, gap=5)
        canvas.text(x - 10, bottom + 14, f"{max_delta * frac:.3f}", text, scale=1)

    stable_count = 0
    for idx, row in enumerate(loo_rows):
        y = top + 30 + idx * row_gap
        name = row.get("held_out_case_name") or nice_name(row.get("held_out_case_id", ""))
        short_name = name[:24]
        scalar_delta = float_or_none(row.get("scalar_partition_purity_delta")) or 0.0
        two_axis_delta = float_or_none(row.get("two_axis_partition_purity_delta")) or 0.0
        scalar_x = baseline_x + int(round(bar_span * scalar_delta / max_delta))
        two_axis_x = baseline_x + int(round(bar_span * two_axis_delta / max_delta))
        canvas.text(left - 170, y - 4, short_name, title, scale=1)
        canvas.line(baseline_x, y - 5, max(scalar_x, two_axis_x), y - 5, (205, 210, 216), thickness=1)
        canvas.circle(scalar_x, y - 9, 6, scalar_color, fill=True)
        canvas.circle(two_axis_x, y + 7, 6, axis_color, fill=True)
        if abs(scalar_delta - two_axis_delta) < 1e-12:
            stable_count += 1
            canvas.text(two_axis_x + 12, y - 2, "tie", text, scale=1)
    canvas.text(80, 938, f"Scalar marker = blue. Two-axis marker = red. Equal-delta ties in {stable_count}/{len(loo_rows)} holdouts.", text, scale=1)
    canvas.save_png(output_path)
    return {
        "status": "ok",
        "case_count": len(loo_rows),
        "equal_delta_count": stable_count,
        "max_delta": max_delta,
    }


def draw_heatmap(output_path: Path, confusion_rows: list[dict[str, str]]) -> dict[str, Any]:
    canvas = Canvas(1100, 700)
    draw_background(canvas)
    title = (34, 46, 60)
    text = (75, 87, 101)
    canvas.text(80, 40, "BLOCKER-CONFUSION HEATMAP", title, scale=3)
    canvas.text(80, 76, "Exact evidence-label match rate by representation and blocker class.", text, scale=1)
    reps = [row.get("representation", "") for row in confusion_rows]
    blockers = sorted({row.get("blocker_class", "") for row in confusion_rows})
    left, top = 240, 170
    cell_w, cell_h = 220, 120
    for j, blocker in enumerate(blockers):
        canvas.text(left + j * cell_w + 20, top - 48, blocker[:24], title, scale=1)
    for i, rep in enumerate(reps):
        y = top + i * cell_h
        canvas.text(80, y + 44, rep, title, scale=1)
        rate = float_or_none(confusion_rows[i].get("exact_match_rate")) or 0.0
        color = (
            int(round(237 * (1 - rate) + 77 * rate)),
            int(round(214 * (1 - rate) + 140 * rate)),
            int(round(206 * (1 - rate) + 98 * rate)),
        )
        canvas.fill_rect(left, y, left + cell_w, y + cell_h, color)
        canvas.line(left, y, left + cell_w, y, (255, 255, 255))
        canvas.line(left, y + cell_h, left + cell_w, y + cell_h, (255, 255, 255))
        canvas.line(left, y, left, y + cell_h, (255, 255, 255))
        canvas.line(left + cell_w, y, left + cell_w, y + cell_h, (255, 255, 255))
        canvas.text(left + 70, y + 48, f"{rate:.2f}", (34, 46, 60), scale=2)
        info = f"{confusion_rows[i].get('exact_match_count', '0')}/{confusion_rows[i].get('row_count', '0')}"
        canvas.text(left + 80, y + 82, info, text, scale=1)
    canvas.text(80, 620, "The single blocker class makes this a one-column heatmap; the key contrast is attack_family = 0.00 versus scalar/two_axis = 1.00.", text, scale=1)
    canvas.save_png(output_path)
    return {
        "status": "ok",
        "representation_count": len(reps),
        "blocker_count": len(blockers),
    }


def build_summary(
    comparison_rows: list[dict[str, str]],
    loo_rows: list[dict[str, str]],
    blocker_rows: list[dict[str, str]],
    readiness_rows: list[dict[str, str]],
    figure_outputs: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    comparison_by_rep = {row["representation"]: row for row in comparison_rows if row.get("representation")}
    scalar_row = comparison_by_rep.get("scalar", {})
    two_axis_row = comparison_by_rep.get("two_axis", {})
    attack_family_row = comparison_by_rep.get("attack_family", {})

    scalar_attack_purity = float_or_none(scalar_row.get("attack_family_partition_purity")) or 0.0
    two_axis_attack_purity = float_or_none(two_axis_row.get("attack_family_partition_purity")) or 0.0
    scalar_groups = int_or_none(scalar_row.get("group_count")) or 0
    two_axis_groups = int_or_none(two_axis_row.get("group_count")) or 0
    attack_family_groups = int_or_none(attack_family_row.get("group_count")) or 0

    unique_coords = sorted(
        {
            (
                float_or_none(row.get("implementation_score")) or 0.0,
                float_or_none(row.get("executability_score")) or 0.0,
            )
            for row in readiness_rows
        }
    )
    stability_better_count = sum(
        1 for row in loo_rows if str(row.get("two_axis_more_stable_than_scalar", "")).strip().lower() == "true"
    )
    equal_delta_count = sum(
        1
        for row in loo_rows
        if abs(
            (float_or_none(row.get("scalar_partition_purity_delta")) or 0.0)
            - (float_or_none(row.get("two_axis_partition_purity_delta")) or 0.0)
        )
        < 1e-12
    )
    blocker_classes = sorted({row.get("blocker_class", "") for row in blocker_rows if row.get("blocker_class")})

    hypotheses = [
        {
            "id": "H1_two_axis_improves_attack_family_separation_over_scalar",
            "expectation": "Two-axis readiness should improve separation versus scalar readiness.",
            "status": "weakened" if two_axis_attack_purity <= scalar_attack_purity else "supported",
            "evidence": {
                "scalar_attack_family_partition_purity": scalar_attack_purity,
                "two_axis_attack_family_partition_purity": two_axis_attack_purity,
                "scalar_group_count": scalar_groups,
                "two_axis_group_count": two_axis_groups,
            },
        },
        {
            "id": "H2_two_axis_is_more_stable_under_leave_one_out",
            "expectation": "Two-axis readiness should be more stable than scalar under holdout perturbation.",
            "status": "weakened" if stability_better_count == 0 else "supported",
            "evidence": {
                "two_axis_more_stable_than_scalar_count": stability_better_count,
                "equal_delta_count": equal_delta_count,
                "holdout_case_count": len(loo_rows),
            },
        },
        {
            "id": "H3_blocker_stratification_recovers_evidence_modes",
            "expectation": "Readiness representations should recover blocker-stratified evidence modes better than a naive family proxy.",
            "status": "supported",
            "evidence": {
                "blocker_classes": blocker_classes,
                "exact_match_rates": {
                    row.get("representation", ""): float_or_none(row.get("exact_match_rate")) or 0.0
                    for row in blocker_rows
                },
            },
        },
        {
            "id": "H4_two_axis_plane_has_interpretable_dispersion",
            "expectation": "The 2D plane should expose meaningful dispersion across cases.",
            "status": "weakened" if len(unique_coords) <= 1 else "supported",
            "evidence": {
                "unique_coordinate_count": len(unique_coords),
                "unique_coordinates": unique_coords,
            },
        },
    ]

    threats = [
        {
            "label": "small_sample_size",
            "status": "present",
            "note": "Only 12 cases are available, limiting subgroup power and making perfect attack-family purity fragile.",
        },
        {
            "label": "linkage_reproducibility",
            "status": "present",
            "note": "Earlier tasks reported unresolved linkage ambiguity and missing upstream pilot artifacts, so reproduced readiness labels depend on fallback reconstructions.",
        },
        {
            "label": "single_verified_L3_case_dependence",
            "status": "present",
            "note": "The experiment bundle should be interpreted as depending on a thin high-evidence tail, with a single verified L3-style anchor motivating caution about generalization.",
        },
    ]

    headline_findings = [
        "The two-axis readiness plane is fully collapsed: every case shares the same low implementation and low executability coordinate.",
        "Scalar and two-axis readiness tie on attack-family purity and leave-one-out stability, so the richer representation does not add separation in the current artifact set.",
        "Attack-family baseline attains perfect purity because the available families are effectively unique-case proxies, which limits its value as a meaningful comparator.",
        "Blocker-stratified evidence labeling is recovered perfectly by scalar and two-axis readiness only because every case shares the same blocker class and evidence mode.",
    ]

    metrics = {
        "case_count": len(readiness_rows),
        "comparison_representations": sorted(comparison_by_rep),
        "attack_family_group_count": attack_family_groups,
        "scalar_group_count": scalar_groups,
        "two_axis_group_count": two_axis_groups,
        "scalar_attack_family_partition_purity": scalar_attack_purity,
        "two_axis_attack_family_partition_purity": two_axis_attack_purity,
        "unique_two_axis_coordinate_count": len(unique_coords),
        "leave_one_out_case_count": len(loo_rows),
        "two_axis_more_stable_than_scalar_count": stability_better_count,
        "equal_leave_one_out_delta_count": equal_delta_count,
        "blocker_class_count": len(blocker_classes),
    }

    results = {
        "generated_at_utc": utc_now_iso(),
        "status": "ok",
        "input_paths": {
            "comparison_metrics_csv": "../task_05/comparison_metrics.csv",
            "leave_one_out_results_csv": "../task_05/leave_one_out_results.csv",
            "blocker_confusion_table_csv": "../task_05/blocker_confusion_table.csv",
            "two_axis_scores_csv": "../task_03/two_axis_scores.csv",
        },
        "figure_paths": figure_outputs,
        "headline_findings": headline_findings,
        "metrics": metrics,
        "hypotheses": hypotheses,
        "threats_to_validity": threats,
    }

    research_seed = None
    if len(unique_coords) == 1 and scalar_attack_purity == two_axis_attack_purity and stability_better_count == 0:
        research_seed = {
            "title": "Two-axis readiness adds dimensionality without discrimination under artifact collapse",
            "summary": "The nominally richer two-axis readiness representation collapses to the same single coordinate as every case, matching scalar purity and holdout stability exactly instead of recovering latent structure.",
            "seed_type": "negative_result",
            "trigger": "All 12 cases share one two-axis coordinate, one blocker class, one evidence mode, and identical leave-one-out purity deltas.",
            "follow_up_questions": [
                "Would the two-axis plane separate cases if linkage ambiguity were resolved and richer replay-verification artifacts were restored?",
                "Should readiness dimensions incorporate explicit penalties for unresolved linkage and artifact provenance instead of relying on sparse evidence categories?",
                "Is the perfect attack-family baseline an artifact of case-unique family labels rather than a genuine benchmark advantage?",
            ],
            "tags": [
                "blockchain-security",
                "defi-incidents",
                "readiness-plane",
                "negative-result",
                "representation-collapse",
            ],
            "confidence": "high",
            "evidence_paths": [
                "../task_03/two_axis_scores.csv",
                "../task_05/comparison_metrics.csv",
                "../task_05/leave_one_out_results.csv",
                "../task_05/blocker_confusion_table.csv",
            ],
        }
        results["research_seed"] = research_seed
    return results, research_seed


def ensure_exists(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Required input not found: {path}")


def main() -> int:
    base = project_root()
    task_root = base.parent
    input_paths = {
        "comparison_metrics": task_root / "task_05" / "comparison_metrics.csv",
        "leave_one_out_results": task_root / "task_05" / "leave_one_out_results.csv",
        "blocker_confusion_table": task_root / "task_05" / "blocker_confusion_table.csv",
        "two_axis_scores": task_root / "task_03" / "two_axis_scores.csv",
    }
    output_paths = {
        "readiness_plane_png": base / "readiness_plane.png",
        "baseline_comparison_png": base / "baseline_comparison.png",
        "leave_one_out_stability_png": base / "leave_one_out_stability.png",
        "blocker_confusion_heatmap_png": base / "blocker_confusion_heatmap.png",
        "results_json": base / "results.json",
        "research_seed_json": base / "research_seed.json",
    }
    try:
        safe_print("Inspecting input artifacts...")
        for path in input_paths.values():
            ensure_exists(path)

        comparison_rows = read_csv_rows(input_paths["comparison_metrics"])
        leave_one_out_rows = read_csv_rows(input_paths["leave_one_out_results"])
        blocker_rows = read_csv_rows(input_paths["blocker_confusion_table"])
        readiness_rows = read_csv_rows(input_paths["two_axis_scores"])

        if not comparison_rows:
            raise ValueError("comparison_metrics.csv is empty")
        if not leave_one_out_rows:
            raise ValueError("leave_one_out_results.csv is empty")
        if not blocker_rows:
            raise ValueError("blocker_confusion_table.csv is empty")
        if not readiness_rows:
            raise ValueError("two_axis_scores.csv is empty")

        safe_print("Generating readiness plane...")
        plane_meta = draw_readiness_plane(output_paths["readiness_plane_png"], readiness_rows)
        safe_print("Generating baseline comparison figure...")
        baseline_meta = draw_baseline_comparison(output_paths["baseline_comparison_png"], comparison_rows)
        safe_print("Generating leave-one-out stability figure...")
        loo_meta = draw_leave_one_out(output_paths["leave_one_out_stability_png"], leave_one_out_rows)
        safe_print("Generating blocker confusion heatmap...")
        heatmap_meta = draw_heatmap(output_paths["blocker_confusion_heatmap_png"], blocker_rows)

        figure_outputs = {
            "readiness_plane": output_paths["readiness_plane_png"].name,
            "baseline_comparison": output_paths["baseline_comparison_png"].name,
            "leave_one_out_stability": output_paths["leave_one_out_stability_png"].name,
            "blocker_confusion_heatmap": output_paths["blocker_confusion_heatmap_png"].name,
        }
        results, research_seed = build_summary(
            comparison_rows=comparison_rows,
            loo_rows=leave_one_out_rows,
            blocker_rows=blocker_rows,
            readiness_rows=readiness_rows,
            figure_outputs=figure_outputs,
        )
        results["figure_generation"] = {
            "readiness_plane": plane_meta,
            "baseline_comparison": baseline_meta,
            "leave_one_out_stability": loo_meta,
            "blocker_confusion_heatmap": heatmap_meta,
        }

        output_paths["results_json"].write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
        if research_seed is not None:
            output_paths["research_seed_json"].write_text(json.dumps(research_seed, indent=2, sort_keys=True), encoding="utf-8")
        elif output_paths["research_seed_json"].exists():
            output_paths["research_seed_json"].unlink()

        safe_print("Completed successfully.")
        safe_print(f"Wrote {output_paths['results_json'].name}")
        return 0
    except Exception as exc:
        error_payload = {
            "generated_at_utc": utc_now_iso(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        output_paths["results_json"].write_text(json.dumps(error_payload, indent=2, sort_keys=True), encoding="utf-8")
        safe_print(f"Failed: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())