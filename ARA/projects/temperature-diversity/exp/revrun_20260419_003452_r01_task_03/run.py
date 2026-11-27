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


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def to_float(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def to_int(value):
    number = to_float(value)
    if number is None:
        return None
    return int(number)


def is_truthy(value):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "t"}


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def latex_escape(value):
    text = "" if value is None else str(value)
    replacements = {
        "\\": "\\textbackslash{}",
        "&": "\\&",
        "%": "\\%",
        "$": "\\$",
        "#": "\\#",
        "_": "\\_",
        "{": "\\{",
        "}": "\\}",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def write_latex_table(path, columns, rows, caption, label):
    align = "l" * len(columns)
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{{latex_escape(caption)}}}",
        f"\\label{{{latex_escape(label)}}}",
        f"\\begin{{tabular}}{{{align}}}",
        "\\hline",
        " & ".join(latex_escape(col) for col in columns) + " \\\\",
        "\\hline",
    ]
    for row in rows:
        lines.append(" & ".join(latex_escape(row.get(col, "")) for col in columns) + " \\\\")
    lines.extend(["\\hline", "\\end{tabular}", "\\end{table}", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def rgba(r, g, b, a=255):
    return (int(r), int(g), int(b), int(a))


WHITE = rgba(255, 255, 255)
BLACK = rgba(15, 23, 42)
GRAY = rgba(148, 163, 184)
LIGHT_GRAY = rgba(226, 232, 240)
RED = rgba(220, 38, 38)
GREEN = rgba(22, 163, 74)
BLUE = rgba(37, 99, 235)
ORANGE = rgba(234, 88, 12)
TEAL = rgba(13, 148, 136)
PURPLE = rgba(124, 58, 237)


class Canvas:
    def __init__(self, width, height, bg=WHITE):
        self.width = int(width)
        self.height = int(height)
        self.pixels = [list(bg) for _ in range(self.width * self.height)]

    def _set(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y * self.width + x] = [color[0], color[1], color[2], color[3]]

    def rect(self, x0, y0, x1, y1, color, fill=True):
        xa, xb = sorted((int(round(x0)), int(round(x1))))
        ya, yb = sorted((int(round(y0)), int(round(y1))))
        xa = max(0, xa)
        xb = min(self.width - 1, xb)
        ya = max(0, ya)
        yb = min(self.height - 1, yb)
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                if fill or y in (ya, yb) or x in (xa, xb):
                    self._set(x, y, color)

    def line(self, x0, y0, x1, y1, color, thickness=1):
        x0 = float(x0)
        y0 = float(y0)
        x1 = float(x1)
        y1 = float(y1)
        steps = int(max(abs(x1 - x0), abs(y1 - y0), 1))
        radius = max(0, thickness // 2)
        for step in range(steps + 1):
            t = step / steps if steps else 0.0
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    self._set(x + dx, y + dy, color)

    def polyline(self, points, color, thickness=1):
        for idx in range(len(points) - 1):
            self.line(points[idx][0], points[idx][1], points[idx + 1][0], points[idx + 1][1], color, thickness)

    def circle(self, cx, cy, radius, color, fill=True):
        cx = int(round(cx))
        cy = int(round(cy))
        radius = int(round(radius))
        rr = radius * radius
        inner = max(0, (radius - 1) * (radius - 1))
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                d = (x - cx) * (x - cx) + (y - cy) * (y - cy)
                if d <= rr and (fill or d >= inner):
                    self._set(x, y, color)

    def save_png(self, path):
        raw = bytearray()
        for y in range(self.height):
            raw.append(0)
            for x in range(self.width):
                raw.extend(self.pixels[y * self.width + x])

        def chunk(tag, data):
            return (
                struct.pack("!I", len(data))
                + tag
                + data
                + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        ihdr = struct.pack("!IIBBBBB", self.width, self.height, 8, 6, 0, 0, 0)
        payload = b"".join(
            [
                b"\x89PNG\r\n\x1a\n",
                chunk(b"IHDR", ihdr),
                chunk(b"IDAT", zlib.compress(bytes(raw), level=9)),
                chunk(b"IEND", b""),
            ]
        )
        path.write_bytes(payload)


def pdf_escape(text):
    return str(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class SimplePDF:
    def __init__(self, width=792, height=612):
        self.width = width
        self.height = height
        self.ops = []

    def line(self, x0, y0, x1, y1, color=(0, 0, 0), width=1):
        r, g, b = [c / 255.0 for c in color]
        self.ops.append(f"{width} w {r:.4f} {g:.4f} {b:.4f} RG {x0:.2f} {y0:.2f} m {x1:.2f} {y1:.2f} l S")

    def rect(self, x, y, w, h, color=(0, 0, 0), fill=False, width=1):
        r, g, b = [c / 255.0 for c in color]
        paint = "B" if fill else "S"
        self.ops.append(
            f"{width} w {r:.4f} {g:.4f} {b:.4f} RG {r:.4f} {g:.4f} {b:.4f} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re {paint}"
        )

    def polyline(self, points, color=(0, 0, 0), width=1):
        if len(points) < 2:
            return
        r, g, b = [c / 255.0 for c in color]
        parts = [f"{width} w {r:.4f} {g:.4f} {b:.4f} RG {points[0][0]:.2f} {points[0][1]:.2f} m"]
        for x, y in points[1:]:
            parts.append(f"{x:.2f} {y:.2f} l")
        parts.append("S")
        self.ops.append(" ".join(parts))

    def circle(self, x, y, radius, color=(0, 0, 0), fill=True):
        c = 0.5522847498 * radius
        r, g, b = [channel / 255.0 for channel in color]
        paint = "f" if fill else "S"
        self.ops.append(
            " ".join(
                [
                    f"{r:.4f} {g:.4f} {b:.4f} RG {r:.4f} {g:.4f} {b:.4f} rg",
                    f"{x + radius:.2f} {y:.2f} m",
                    f"{x + radius:.2f} {y + c:.2f} {x + c:.2f} {y + radius:.2f} {x:.2f} {y + radius:.2f} c",
                    f"{x - c:.2f} {y + radius:.2f} {x - radius:.2f} {y + c:.2f} {x - radius:.2f} {y:.2f} c",
                    f"{x - radius:.2f} {y - c:.2f} {x - c:.2f} {y - radius:.2f} {x:.2f} {y - radius:.2f} c",
                    f"{x + c:.2f} {y - radius:.2f} {x + radius:.2f} {y - c:.2f} {x + radius:.2f} {y:.2f} c",
                    paint,
                ]
            )
        )

    def text(self, x, y, text, size=10, color=(0, 0, 0)):
        r, g, b = [c / 255.0 for c in color]
        self.ops.append(
            f"BT /F1 {size} Tf {r:.4f} {g:.4f} {b:.4f} rg 1 0 0 1 {x:.2f} {y:.2f} Tm ({pdf_escape(text)}) Tj ET"
        )

    def save(self, path):
        content = "\n".join(self.ops).encode("latin-1", errors="replace")
        objects = []
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width} {self.height}] "
            f"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ).encode("latin-1")
        objects.append(page)
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        stream = b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream"
        objects.append(stream)
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(f"{idx} 0 obj\n".encode("ascii"))
            pdf.extend(obj)
            pdf.extend(b"\nendobj\n")
        xref = len(pdf)
        pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        pdf.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
        pdf.extend(
            (
                f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
            ).encode("ascii")
        )
        path.write_bytes(bytes(pdf))


def discover_metric_columns(columns, prefixes):
    matches = []
    for prefix in prefixes:
        matches.extend([col for col in columns if col.startswith(prefix)])
    return sorted(set(matches))


def unique_preserve(values):
    seen = set()
    output = []
    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)
    return output


def summarize_schema(columns):
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_", "quality_", "diversity_", "utility_"]:
        found = [col for col in columns if col.startswith(prefix)]
        if found:
            families[prefix] = sorted(found)
    return families


def normalize_status(value):
    text = str(value).strip().lower()
    if text in {"supported", "support", "agree", "agreement"}:
        return "supported"
    if text in {"descriptive_only", "descriptive-only", "descriptive"}:
        return "descriptive_only"
    if text in {"removed", "remove", "unsupported"}:
        return "removed"
    return text or "descriptive_only"


def format_num(value, digits=3):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return f"{value:.{digits}f}"


def metric_display_name(metric):
    return metric.replace("_", " ")


def choose_primary_quality_metric(columns):
    candidates = [
        "quality_reference_token_f1",
        "quality_token_f1",
        "quality_length_score",
        "quality_prompt_term_recall",
        "quality_json_valid",
        "quality_required_key_fraction",
        "quality_abs_error",
    ]
    for candidate in candidates:
        if candidate in columns:
            return candidate
    quality_columns = sorted(col for col in columns if col.startswith("quality_"))
    return quality_columns[0] if quality_columns else None


def choose_primary_diversity_metric(columns):
    candidates = [
        "diversity_cosine_distance",
        "diversity_lexical_entropy",
        "diversity_jaccard",
        "diversity_distinct_2",
        "diversity_distinct_1",
    ]
    for candidate in candidates:
        if candidate in columns:
            return candidate
    diversity_columns = sorted(col for col in columns if col.startswith("diversity_"))
    return diversity_columns[0] if diversity_columns else None


def ensure_numeric(rows, keys):
    for row in rows:
        for key in keys:
            if key in row:
                row[key] = to_float(row.get(key))


def group_by(rows, keys):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row.get(key) for key in keys)].append(row)
    return grouped


def mean(values):
    vals = [value for value in values if value is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def median(values):
    vals = [value for value in values if value is not None]
    if not vals:
        return None
    return statistics.median(vals)


def rank_task_utilities(family_rows):
    by_task = defaultdict(list)
    for row in family_rows:
        task = row.get("task_type")
        utility = to_float(row.get("U"))
        if task and utility is not None:
            by_task[task].append(utility)
    ranking = sorted(
        ((task, mean(values)) for task, values in by_task.items()),
        key=lambda item: (item[1] is None, -(item[1] or -999)),
    )
    return [task for task, _ in ranking]


def evaluate_curve_claims(core_rows, family_rows):
    task_best = {}
    task_zero = {}
    diversity_gain = {}
    temperatures = defaultdict(list)
    for row in core_rows:
        task = row.get("task_type")
        temp = to_float(row.get("temperature"))
        if not task or temp is None:
            continue
        temperatures[task].append(temp)
        util = to_float(row.get("utility_mean"))
        qual = to_float(row.get("quality_mean"))
        div = to_float(row.get("diversity_mean"))
        if temp == 0.0:
            task_zero[task] = {"utility_mean": util, "quality_mean": qual, "diversity_mean": div}
        current_best = task_best.get(task)
        if util is not None and (current_best is None or util > current_best["utility_mean"]):
            task_best[task] = {"temperature": temp, "utility_mean": util, "quality_mean": qual, "diversity_mean": div}

    for row in family_rows:
        task = row.get("task_type")
        temp = to_float(row.get("temperature"))
        d_val = to_float(row.get("D"))
        if task and temp is not None and d_val is not None:
            diversity_gain.setdefault(task, []).append((temp, d_val))

    claims = []
    for task, best in sorted(task_best.items()):
        zero = task_zero.get(task, {})
        status = "supported" if best["temperature"] > 0 and zero.get("utility_mean") is not None and best["utility_mean"] > zero["utility_mean"] else "descriptive_only"
        claims.append(
            {
                "claim_id": f"utility_peak_{task}",
                "claim_text": f"{task} utility peaks above deterministic decoding.",
                "section": "main_result",
                "status": status,
                "evidence_type": "simulator_curve",
                "reviewer_blocker": "temperature_curve_main",
                "evidence_ref": "core_curve_intervals.csv",
                "details": f"best_temp={format_num(best['temperature'], 1)}; best_utility={format_num(best['utility_mean'])}; utility_at_temp0={format_num(zero.get('utility_mean'))}",
            }
        )
    for task, values in sorted(diversity_gain.items()):
        values = sorted(values)
        base = next((d for t, d in values if t == 0.0), None)
        max_div = max((d for _, d in values), default=None)
        status = "supported" if base is not None and max_div is not None and max_div > base else "descriptive_only"
        claims.append(
            {
                "claim_id": f"diversity_increase_{task}",
                "claim_text": f"{task} diversity increases with temperature relative to greedy decoding.",
                "section": "main_result",
                "status": status,
                "evidence_type": "simulator_curve",
                "reviewer_blocker": "temperature_curve_main",
                "evidence_ref": "recomputed_family_summary.csv",
                "details": f"diversity_at_temp0={format_num(base)}; max_diversity={format_num(max_div)}",
            }
        )
    ranking = rank_task_utilities(family_rows)
    if ranking:
        claims.append(
            {
                "claim_id": "task_ranking_robust",
                "claim_text": "Task-family utility ranking is benchmark-conditional rather than universally positive.",
                "section": "discussion",
                "status": "supported",
                "evidence_type": "simulator_summary",
                "reviewer_blocker": "conditional_conclusion",
                "evidence_ref": "recomputed_family_summary.csv",
                "details": "mean_utility_order=" + ">".join(ranking),
            }
        )
    return claims


def evaluate_interaction_claims(interaction_rows):
    claims = []
    for row in interaction_rows:
        task = row.get("task_type")
        metric = row.get("metric")
        estimate = to_float(row.get("estimate"))
        material = is_truthy(row.get("material_shift"))
        if not task or not metric:
            continue
        if material:
            status = "supported"
        elif estimate is None:
            status = "descriptive_only"
        else:
            status = "removed" if metric == "utility" else "descriptive_only"
        claims.append(
            {
                "claim_id": f"complexity_interaction_{task}_{metric}",
                "claim_text": f"Prompt complexity materially changes the {metric} temperature slope for {task}.",
                "section": "interaction_result",
                "status": status,
                "evidence_type": "interaction_table",
                "reviewer_blocker": "complexity_interaction",
                "evidence_ref": "complexity_interaction_table.csv",
                "details": f"estimate={format_num(estimate)}; ci=[{format_num(to_float(row.get('ci_low')))}, {format_num(to_float(row.get('ci_high')))}]; material_shift={material}",
            }
        )
    return claims


def evaluate_sensitivity_claims(sensitivity_rows):
    ranking_preserved = [is_truthy(row.get("ranking_preserved")) for row in sensitivity_rows]
    best_temp_preserved = [is_truthy(row.get("best_temp_preserved")) for row in sensitivity_rows]
    rank_rate = sum(ranking_preserved) / len(ranking_preserved) if ranking_preserved else None
    temp_rate = sum(best_temp_preserved) / len(best_temp_preserved) if best_temp_preserved else None
    status = "supported" if rank_rate is not None and rank_rate >= 0.75 else "descriptive_only"
    temp_status = "supported" if temp_rate is not None and temp_rate >= 0.75 else "descriptive_only"
    return [
        {
            "claim_id": "sensitivity_ranking_robustness",
            "claim_text": "Main task-family ranking is robust across alternative simulator parameterizations.",
            "section": "robustness",
            "status": status,
            "evidence_type": "sensitivity_table",
            "reviewer_blocker": "robustness",
            "evidence_ref": "sensitivity_results.csv",
            "details": f"ranking_preserved_rate={format_num(rank_rate)}; n_variants={len(sensitivity_rows)}",
        },
        {
            "claim_id": "sensitivity_best_temp_robustness",
            "claim_text": "Best-temperature recommendations remain stable across parameterizations.",
            "section": "robustness",
            "status": temp_status,
            "evidence_type": "sensitivity_table",
            "reviewer_blocker": "robustness",
            "evidence_ref": "sensitivity_results.csv",
            "details": f"best_temp_preserved_rate={format_num(temp_rate)}; n_variants={len(sensitivity_rows)}",
        },
    ]


def evaluate_real_model_claims(directional_rows):
    by_claim = defaultdict(list)
    for row in directional_rows:
        by_claim[(row.get("family"), row.get("claim"))].append(row)
    claims = []
    for (family, claim), rows in sorted(by_claim.items()):
        agreements = [normalize_status(row.get("agreement")) for row in rows]
        if agreements and all(item == "supported" for item in agreements):
            status = "supported"
        elif agreements and any(item == "descriptive_only" for item in agreements):
            status = "descriptive_only"
        else:
            status = agreements[0] if agreements else "descriptive_only"
        metrics = ",".join(unique_preserve(row.get("metric") for row in rows if row.get("metric")))
        claims.append(
            {
                "claim_id": f"real_model_{family}_{claim}",
                "claim_text": f"Real-model {family} benchmark supports simulator claim {claim}.",
                "section": "sanity_check",
                "status": status,
                "evidence_type": "real_vs_simulator",
                "reviewer_blocker": "real_model_sanity_check",
                "evidence_ref": "directional_summary.csv",
                "details": f"metrics={metrics}; agreements={','.join(agreements)}",
            }
        )
    return claims


def build_sensitivity_table(rows):
    utility_rankings = unique_preserve(row.get("utility_ranking") for row in rows if row.get("utility_ranking"))
    ranking_rate = mean([1.0 if is_truthy(row.get("ranking_preserved")) else 0.0 for row in rows])
    best_rate = mean([1.0 if is_truthy(row.get("best_temp_preserved")) else 0.0 for row in rows])
    creative = [to_float(row.get("creative_best_temp")) for row in rows]
    json_temps = [to_float(row.get("json_best_temp")) for row in rows]
    math_temps = [to_float(row.get("math_best_temp")) for row in rows]
    return [
        {
            "summary": "variants_evaluated",
            "value": str(len(rows)),
            "notes": "Alternative noise, logistic, utility, and quality aggregation settings.",
        },
        {
            "summary": "ranking_preserved_rate",
            "value": format_num(ranking_rate),
            "notes": "Fraction of variants preserving the baseline task-family utility order.",
        },
        {
            "summary": "best_temp_preserved_rate",
            "value": format_num(best_rate),
            "notes": "Fraction of variants preserving all family best-temperature picks.",
        },
        {
            "summary": "creative_best_temp_median",
            "value": format_num(median(creative), 1),
            "notes": "Median best temperature for creative tasks across variants.",
        },
        {
            "summary": "json_best_temp_median",
            "value": format_num(median(json_temps), 1),
            "notes": "Median best temperature for JSON tasks across variants.",
        },
        {
            "summary": "math_best_temp_median",
            "value": format_num(median(math_temps), 1),
            "notes": "Median best temperature for math tasks across variants.",
        },
        {
            "summary": "observed_rankings",
            "value": " | ".join(utility_rankings[:5]),
            "notes": "Distinct utility rankings observed across variants.",
        },
    ]


def build_real_model_table(benchmark_rows, directional_rows):
    benchmark_columns = benchmark_rows["columns"]
    quality_metric = choose_primary_quality_metric(benchmark_columns)
    diversity_metric = choose_primary_diversity_metric(benchmark_columns)
    grouped = group_by(benchmark_rows["rows"], ["family", "decoding"])
    directional_lookup = group_by(directional_rows, ["family", "decoding"])
    output = []
    for key in sorted(grouped):
        family, decoding = key
        rows = grouped[key]
        temps = sorted(unique_preserve(to_float(row.get("temperature")) for row in rows if to_float(row.get("temperature")) is not None))
        quality_pairs = sorted(
            (to_float(row.get("temperature")), to_float(row.get(quality_metric))) for row in rows if quality_metric and to_float(row.get(quality_metric)) is not None
        )
        diversity_pairs = sorted(
            (to_float(row.get("temperature")), to_float(row.get(diversity_metric))) for row in rows if diversity_metric and to_float(row.get(diversity_metric)) is not None
        )
        best_quality_temp = max(quality_pairs, key=lambda item: item[1])[0] if quality_pairs else None
        best_div_temp = max(diversity_pairs, key=lambda item: item[1])[0] if diversity_pairs else None
        dir_rows = directional_lookup.get((family, decoding), [])
        agreements = unique_preserve(normalize_status(row.get("agreement")) for row in dir_rows)
        output.append(
            {
                "family": family,
                "decoding": decoding,
                "temperature_grid": ", ".join(format_num(temp, 1) for temp in temps),
                "quality_metric": quality_metric or "",
                "best_quality_temp": format_num(best_quality_temp, 1),
                "diversity_metric": diversity_metric or "",
                "best_diversity_temp": format_num(best_div_temp, 1),
                "claim_status": ", ".join(agreements) if agreements else "descriptive_only",
            }
        )
    return output


def panel_bounds(index, cols, rows, width, height, margin):
    inner_w = width - 2 * margin
    inner_h = height - 2 * margin
    panel_w = inner_w / cols
    panel_h = inner_h / rows
    col = index % cols
    row = index // cols
    x0 = margin + col * panel_w
    y0 = margin + row * panel_h
    return x0, y0, panel_w, panel_h


def draw_axes(canvas, x0, y0, w, h):
    canvas.line(x0, y0 + h, x0 + w, y0 + h, BLACK, 2)
    canvas.line(x0, y0, x0, y0 + h, BLACK, 2)


def map_x(value, xmin, xmax, x0, w):
    if xmax == xmin:
        return x0 + w / 2.0
    return x0 + (value - xmin) / (xmax - xmin) * w


def map_y(value, ymin, ymax, y0, h):
    if ymax == ymin:
        return y0 + h / 2.0
    return y0 + h - (value - ymin) / (ymax - ymin) * h


def draw_temperature_curve_figure(core_rows, out_png, out_pdf):
    task_names = sorted(unique_preserve(row.get("task_type") for row in core_rows if row.get("task_type")))
    metrics = [
        ("quality", BLUE),
        ("diversity", ORANGE),
        ("utility", GREEN),
    ]
    width, height = 1600, 900
    margin = 60
    canvas = Canvas(width, height)
    pdf = SimplePDF(width=width, height=height)
    canvas.rect(0, 0, width - 1, height - 1, WHITE, fill=True)
    cols = max(1, len(task_names))
    rows = 1
    for task_index, task in enumerate(task_names):
        panel_x, panel_y, panel_w, panel_h = panel_bounds(task_index, cols, rows, width, height, margin)
        panel_x += 30
        panel_y += 50
        panel_w -= 60
        panel_h -= 120
        draw_axes(canvas, panel_x, panel_y, panel_w, panel_h)
        pdf.line(panel_x, height - (panel_y + panel_h), panel_x + panel_w, height - (panel_y + panel_h), BLACK[:3], 1)
        pdf.line(panel_x, height - panel_y, panel_x, height - (panel_y + panel_h), BLACK[:3], 1)
        pdf.text(panel_x, height - 30, f"Task: {task}", 14, BLACK[:3])
        task_rows = [row for row in core_rows if row.get("task_type") == task]
        x_values = [to_float(row.get("temperature")) for row in task_rows if to_float(row.get("temperature")) is not None]
        metric_values = []
        for metric, _ in metrics:
            for suffix in ["_mean", "_ci_low", "_ci_high"]:
                key = metric + suffix
                metric_values.extend(to_float(row.get(key)) for row in task_rows if to_float(row.get(key)) is not None)
        if not x_values or not metric_values:
            continue
        xmin, xmax = min(x_values), max(x_values)
        ymin, ymax = min(metric_values), max(metric_values)
        pad = max(0.05, (ymax - ymin) * 0.15)
        ymin -= pad
        ymax += pad
        for tick in range(6):
            t = tick / 5.0
            value = xmin + (xmax - xmin) * t
            x = map_x(value, xmin, xmax, panel_x, panel_w)
            canvas.line(x, panel_y + panel_h, x, panel_y + panel_h + 6, BLACK, 1)
            pdf.line(x, height - (panel_y + panel_h), x, height - (panel_y + panel_h + 6), BLACK[:3], 1)
        for tick in range(5):
            t = tick / 4.0
            value = ymin + (ymax - ymin) * t
            y = map_y(value, ymin, ymax, panel_y, panel_h)
            canvas.line(panel_x - 6, y, panel_x, y, BLACK, 1)
            canvas.line(panel_x, y, panel_x + panel_w, y, LIGHT_GRAY, 1)
            pdf.line(panel_x - 6, height - y, panel_x, height - y, BLACK[:3], 1)
            pdf.line(panel_x, height - y, panel_x + panel_w, height - y, LIGHT_GRAY[:3], 1)
        legend_x = panel_x
        legend_y = panel_y - 25
        for metric_index, (metric, color) in enumerate(metrics):
            m_rows = [row for row in task_rows if to_float(row.get(metric + "_mean")) is not None]
            if not m_rows:
                continue
            m_rows = sorted(m_rows, key=lambda row: to_float(row.get("temperature")))
            points = []
            for row in m_rows:
                x = map_x(to_float(row.get("temperature")), xmin, xmax, panel_x, panel_w)
                mean_val = to_float(row.get(metric + "_mean"))
                low_val = to_float(row.get(metric + "_ci_low"))
                high_val = to_float(row.get(metric + "_ci_high"))
                y = map_y(mean_val, ymin, ymax, panel_y, panel_h)
                points.append((x, y))
                if low_val is not None and high_val is not None:
                    y_low = map_y(low_val, ymin, ymax, panel_y, panel_h)
                    y_high = map_y(high_val, ymin, ymax, panel_y, panel_h)
                    canvas.line(x, y_low, x, y_high, color, 2)
                    canvas.line(x - 4, y_low, x + 4, y_low, color, 2)
                    canvas.line(x - 4, y_high, x + 4, y_high, color, 2)
                    pdf.line(x, height - y_low, x, height - y_high, color[:3], 1)
                canvas.circle(x, y, 4, color, fill=True)
                pdf.circle(x, height - y, 2.5, color[:3], fill=True)
            canvas.polyline(points, color, 3)
            pdf.polyline([(x, height - y) for x, y in points], color[:3], 1.5)
            lx = legend_x + metric_index * 120
            canvas.line(lx, legend_y, lx + 24, legend_y, color, 3)
            canvas.circle(lx + 12, legend_y, 4, color, fill=True)
            pdf.line(lx, height - legend_y, lx + 24, height - legend_y, color[:3], 1.5)
            pdf.text(lx + 30, height - legend_y - 4, metric.title(), 10, BLACK[:3])
    canvas.save_png(out_png)
    pdf.save(out_pdf)


def draw_complexity_figure(interaction_rows, out_png, out_pdf):
    rows = [row for row in interaction_rows if row.get("task_type") and row.get("metric")]
    task_names = sorted(unique_preserve(row.get("task_type") for row in rows))
    metric_order = ["quality", "diversity", "utility"]
    metrics = [metric for metric in metric_order if any(row.get("metric") == metric for row in rows)]
    width = 1400
    height = 900
    margin = 80
    canvas = Canvas(width, height)
    pdf = SimplePDF(width=width, height=height)
    plot_x = 240
    plot_y = 80
    plot_w = width - 340
    plot_h = height - 160
    draw_axes(canvas, plot_x, plot_y, plot_w, plot_h)
    pdf.line(plot_x, height - (plot_y + plot_h), plot_x + plot_w, height - (plot_y + plot_h), BLACK[:3], 1)
    pdf.line(plot_x, height - plot_y, plot_x, height - (plot_y + plot_h), BLACK[:3], 1)
    canvas.line(plot_x, plot_y + plot_h / 2, plot_x + plot_w, plot_y + plot_h / 2, LIGHT_GRAY, 1)
    pdf.line(plot_x, height - (plot_y + plot_h / 2), plot_x + plot_w, height - (plot_y + plot_h / 2), LIGHT_GRAY[:3], 1)
    vals = []
    for row in rows:
        vals.extend(
            [
                to_float(row.get("estimate")),
                to_float(row.get("ci_low")),
                to_float(row.get("ci_high")),
            ]
        )
    vals = [value for value in vals if value is not None]
    ymin = min(vals) if vals else -1.0
    ymax = max(vals) if vals else 1.0
    pad = max(0.01, (ymax - ymin) * 0.15)
    ymin -= pad
    ymax += pad
    total = max(1, len(task_names) * max(1, len(metrics)))
    idx = 0
    palette = {"quality": BLUE, "diversity": ORANGE, "utility": GREEN}
    for task in task_names:
        for metric in metrics:
            row = next((item for item in rows if item.get("task_type") == task and item.get("metric") == metric), None)
            if row is None:
                continue
            x = plot_x + (idx + 0.5) * plot_w / total
            estimate = to_float(row.get("estimate"))
            ci_low = to_float(row.get("ci_low"))
            ci_high = to_float(row.get("ci_high"))
            color = palette.get(metric, PURPLE)
            if estimate is not None:
                y = map_y(estimate, ymin, ymax, plot_y, plot_h)
                low_y = map_y(ci_low if ci_low is not None else estimate, ymin, ymax, plot_y, plot_h)
                high_y = map_y(ci_high if ci_high is not None else estimate, ymin, ymax, plot_y, plot_h)
                canvas.line(x, low_y, x, high_y, color, 3)
                canvas.line(x - 8, low_y, x + 8, low_y, color, 2)
                canvas.line(x - 8, high_y, x + 8, high_y, color, 2)
                canvas.circle(x, y, 6 if is_truthy(row.get("material_shift")) else 4, color, fill=True)
                pdf.line(x, height - low_y, x, height - high_y, color[:3], 1.5)
                pdf.circle(x, height - y, 4 if is_truthy(row.get("material_shift")) else 3, color[:3], fill=True)
            pdf.text(x - 18, 24, metric[:4], 8, BLACK[:3])
            pdf.text(x - 18, 12, task[:8], 8, BLACK[:3])
            idx += 1
    canvas.save_png(out_png)
    pdf.save(out_pdf)


def draw_table_pdf(rows, columns, out_pdf, title):
    width = 792
    height = 612
    pdf = SimplePDF(width=width, height=height)
    pdf.text(36, height - 32, title, 14, BLACK[:3])
    top = height - 70
    left = 36
    right = width - 36
    col_w = (right - left) / max(1, len(columns))
    row_h = 24
    for idx, col in enumerate(columns):
        x = left + idx * col_w
        pdf.rect(x, top, col_w, row_h, LIGHT_GRAY[:3], fill=False)
        pdf.text(x + 4, top + 7, col[:24], 9, BLACK[:3])
    for row_idx, row in enumerate(rows[:18]):
        y = top - (row_idx + 1) * row_h
        for col_idx, col in enumerate(columns):
            x = left + col_idx * col_w
            pdf.rect(x, y, col_w, row_h, LIGHT_GRAY[:3], fill=False)
            pdf.text(x + 4, y + 7, str(row.get(col, ""))[:24], 8, BLACK[:3])
    pdf.save(out_pdf)


def build_claim_audit(core_rows, family_rows, interaction_rows, sensitivity_rows, directional_rows):
    claims = []
    claims.extend(evaluate_curve_claims(core_rows, family_rows))
    claims.extend(evaluate_interaction_claims(interaction_rows))
    claims.extend(evaluate_sensitivity_claims(sensitivity_rows))
    claims.extend(evaluate_real_model_claims(directional_rows))
    return claims


def save_claim_audit(rows, out_csv, out_json):
    fieldnames = [
        "claim_id",
        "claim_text",
        "section",
        "status",
        "evidence_type",
        "reviewer_blocker",
        "evidence_ref",
        "details",
    ]
    write_csv(out_csv, rows, fieldnames)
    out_json.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    task01_dir = task_dir.parent / "revrun_20260419_003452_r01_task_01"
    task02_dir = task_dir.parent / "revrun_20260419_003452_r01_task_02"
    results = {
        "script": str(script_path),
        "task_dir": str(task_dir),
        "inputs": {},
        "outputs": {},
        "schema_summary": {},
        "status_counts": {},
    }

    required_files = {
        "core_curve_intervals": task01_dir / "core_curve_intervals.csv",
        "complexity_interaction_table": task01_dir / "complexity_interaction_table.csv",
        "recomputed_family_summary": task01_dir / "recomputed_family_summary.csv",
        "sensitivity_results": task01_dir / "sensitivity_results.csv",
        "benchmark_table": task02_dir / "benchmark_table.csv",
        "directional_summary": task02_dir / "directional_summary.csv",
    }

    for key, path in required_files.items():
        results["inputs"][key] = {"path": str(path), "exists": path.exists()}
        if not path.exists():
            raise FileNotFoundError(f"Missing required artifact: {path}")

    safe_print("Reading upstream CSV artifacts...")
    core_rows, core_columns = read_csv_rows(required_files["core_curve_intervals"])
    interaction_rows, interaction_columns = read_csv_rows(required_files["complexity_interaction_table"])
    family_rows, family_columns = read_csv_rows(required_files["recomputed_family_summary"])
    sensitivity_rows, sensitivity_columns = read_csv_rows(required_files["sensitivity_results"])
    benchmark_table_rows, benchmark_columns = read_csv_rows(required_files["benchmark_table"])
    directional_rows, directional_columns = read_csv_rows(required_files["directional_summary"])

    results["schema_summary"] = {
        "core_curve_intervals": summarize_schema(core_columns),
        "complexity_interaction_table": summarize_schema(interaction_columns),
        "recomputed_family_summary": summarize_schema(family_columns),
        "sensitivity_results": summarize_schema(sensitivity_columns),
        "benchmark_table": summarize_schema(benchmark_columns),
        "directional_summary": summarize_schema(directional_columns),
    }

    curve_png = task_dir / "figure_temperature_curves.png"
    curve_pdf = task_dir / "figure_temperature_curves.pdf"
    interaction_png = task_dir / "figure_complexity_interactions.png"
    interaction_pdf = task_dir / "figure_complexity_interactions.pdf"
    sensitivity_csv = task_dir / "table_sensitivity_robustness.csv"
    sensitivity_tex = task_dir / "table_sensitivity_robustness.tex"
    sensitivity_pdf = task_dir / "table_sensitivity_robustness.pdf"
    sanity_csv = task_dir / "table_real_model_sanity_check.csv"
    sanity_tex = task_dir / "table_real_model_sanity_check.tex"
    sanity_pdf = task_dir / "table_real_model_sanity_check.pdf"
    claim_csv = task_dir / "claim_audit.csv"
    claim_json = task_dir / "claim_audit.json"

    safe_print("Building publication outputs...")
    draw_temperature_curve_figure(core_rows, curve_png, curve_pdf)
    draw_complexity_figure(interaction_rows, interaction_png, interaction_pdf)

    sensitivity_table = build_sensitivity_table(sensitivity_rows)
    sensitivity_fields = ["summary", "value", "notes"]
    write_csv(sensitivity_csv, sensitivity_table, sensitivity_fields)
    write_latex_table(
        sensitivity_tex,
        sensitivity_fields,
        sensitivity_table,
        caption="Sensitivity robustness summary across alternative simulator parameterizations.",
        label="tab:sensitivity_robustness",
    )
    draw_table_pdf(sensitivity_table, sensitivity_fields, sensitivity_pdf, "Sensitivity Robustness Summary")

    benchmark_bundle = {"rows": benchmark_table_rows, "columns": benchmark_columns}
    sanity_table = build_real_model_table(benchmark_bundle, directional_rows)
    sanity_fields = [
        "family",
        "decoding",
        "temperature_grid",
        "quality_metric",
        "best_quality_temp",
        "diversity_metric",
        "best_diversity_temp",
        "claim_status",
    ]
    write_csv(sanity_csv, sanity_table, sanity_fields)
    write_latex_table(
        sanity_tex,
        sanity_fields,
        sanity_table,
        caption="Compact real-model sanity-check table comparing temperature trends and benchmark-conditional status.",
        label="tab:real_model_sanity_check",
    )
    draw_table_pdf(sanity_table, sanity_fields, sanity_pdf, "Real-Model Sanity Check")

    claim_audit = build_claim_audit(core_rows, family_rows, interaction_rows, sensitivity_rows, directional_rows)
    save_claim_audit(claim_audit, claim_csv, claim_json)

    status_counts = defaultdict(int)
    for row in claim_audit:
        status_counts[row["status"]] += 1
    results["status_counts"] = dict(status_counts)

    results["outputs"] = {
        "temperature_curve_png": str(curve_png),
        "temperature_curve_pdf": str(curve_pdf),
        "complexity_interaction_png": str(interaction_png),
        "complexity_interaction_pdf": str(interaction_pdf),
        "sensitivity_table_csv": str(sensitivity_csv),
        "sensitivity_table_tex": str(sensitivity_tex),
        "sensitivity_table_pdf": str(sensitivity_pdf),
        "sanity_check_csv": str(sanity_csv),
        "sanity_check_tex": str(sanity_tex),
        "sanity_check_pdf": str(sanity_pdf),
        "claim_audit_csv": str(claim_csv),
        "claim_audit_json": str(claim_json),
    }
    results["derived_metrics"] = {
        "core_curve_task_types": sorted(unique_preserve(row.get("task_type") for row in core_rows if row.get("task_type"))),
        "benchmark_quality_metric": choose_primary_quality_metric(benchmark_columns),
        "benchmark_diversity_metric": choose_primary_diversity_metric(benchmark_columns),
        "benchmark_metric_families": {
            "quality": discover_metric_columns(benchmark_columns, ["quality_"]),
            "diversity": discover_metric_columns(benchmark_columns, ["diversity_"]),
            "format": discover_metric_columns(benchmark_columns, ["format_"]),
        },
    }

    (task_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    safe_print("Done.")
    safe_print(json.dumps(results["status_counts"], indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        safe_print(traceback.format_exc())
        failure = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "script": str(Path(__file__).resolve()),
        }
        try:
            Path(__file__).resolve().parent.joinpath("results.json").write_text(json.dumps(failure, indent=2), encoding="utf-8")
        except Exception:
            pass
        sys.exit(1)