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
import traceback
import zlib
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows: list[dict[str, Any]] = []
        for row in reader:
            rows.append({key: coerce_scalar(value) for key, value in row.items()})
        return fieldnames, rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: normalize_csv_value(row.get(name)) for name in fieldnames})


def normalize_csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        return f"{value:.12g}"
    return value


def coerce_scalar(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped == "":
        return None
    lowered = stripped.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    try:
        if any(token in stripped for token in (".", "e", "E")):
            return float(stripped)
        return int(stripped)
    except ValueError:
        return stripped


def find_metric(obj: Any, preferred_keys: Iterable[str]) -> Any:
    if isinstance(obj, dict):
        for key in preferred_keys:
            if key in obj:
                return obj[key]
        for value in obj.values():
            found = find_metric(value, preferred_keys)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = find_metric(item, preferred_keys)
            if found is not None:
                return found
    return None


def choose_best_baseline(metrics: list[dict[str, Any]], preferred: str = "pair_f1") -> dict[str, Any]:
    numeric_rows = [row for row in metrics if isinstance(row.get(preferred), (int, float))]
    if numeric_rows:
        return max(numeric_rows, key=lambda row: float(row.get(preferred, float("-inf"))))
    return metrics[0] if metrics else {}


def safe_rate(numerator: float | int | None, denominator: float | int | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return float(numerator) / float(denominator)


def safe_delta(a: float | int | None, b: float | int | None) -> float | None:
    if a is None or b is None:
        return None
    return float(a) - float(b)


def rounded(value: Any, digits: int = 6) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, digits)
    return value


def clean_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): clean_for_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_for_json(v) for v in value]
    return rounded(value)


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type)
    crc = zlib.crc32(data, crc)
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc & 0xFFFFFFFF)


def save_png(path: Path, width: int, height: int, pixels: list[list[tuple[int, int, int]]]) -> None:
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b in row:
            raw.extend((max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b)))))
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
    png.extend(png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
    png.extend(png_chunk(b"IEND", b""))
    path.write_bytes(png)


class Canvas:
    def __init__(self, width: int, height: int, background: tuple[int, int, int]) -> None:
        self.width = width
        self.height = height
        self.pixels = [[background for _ in range(width)] for _ in range(height)]

    def set_pixel(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = color

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
        xa, xb = sorted((max(0, x0), min(self.width - 1, x1)))
        ya, yb = sorted((max(0, y0), min(self.height - 1, y1)))
        for y in range(ya, yb + 1):
            row = self.pixels[y]
            for x in range(xa, xb + 1):
                row[x] = color

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.fill_rect(x0 - thickness // 2, y0 - thickness // 2, x0 + thickness // 2, y0 + thickness // 2, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def draw_circle(self, cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
        r2 = radius * radius
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r2:
                    self.set_pixel(x, y, color)

    def save(self, path: Path) -> None:
        save_png(path, self.width, self.height, self.pixels)


FONT = {
    " ": ["000", "000", "000", "000", "000"],
    ".": ["000", "000", "000", "000", "010"],
    "-": ["000", "000", "111", "000", "000"],
    "_": ["000", "000", "000", "000", "111"],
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
    "%": ["101", "001", "010", "100", "101"],
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["111", "010", "010", "010", "111"],
    "J": ["001", "001", "001", "101", "010"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["101", "111", "111", "101", "101"],
    "N": ["101", "111", "111", "111", "101"],
    "O": ["111", "101", "101", "101", "111"],
    "P": ["111", "101", "111", "100", "100"],
    "Q": ["111", "101", "101", "111", "001"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"],
    "W": ["101", "101", "111", "111", "101"],
    "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"],
    "Z": ["111", "001", "010", "100", "111"],
}


def draw_text(canvas: Canvas, x: int, y: int, text: str, color: tuple[int, int, int]) -> None:
    cursor = x
    for char in text.upper():
        glyph = FONT.get(char, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    canvas.set_pixel(cursor + gx, y + gy, color)
        cursor += 4


def format_pct(value: float | None) -> str:
    if value is None:
        return "NA"
    return f"{value * 100:.1f}%"


def draw_bar_chart(path: Path, title: str, items: list[dict[str, Any]]) -> None:
    width, height = 1040, 620
    canvas = Canvas(width, height, (250, 248, 243))
    plot_left, plot_right, plot_top, plot_bottom = 110, 990, 90, 540
    axis_color = (60, 65, 74)
    bar_color = (44, 123, 182)
    accent_color = (228, 87, 46)
    grid_color = (221, 217, 209)
    label_color = (40, 44, 52)
    canvas.draw_line(plot_left, plot_bottom, plot_right, plot_bottom, axis_color, 2)
    canvas.draw_line(plot_left, plot_top, plot_left, plot_bottom, axis_color, 2)
    for tick in range(6):
        value = tick / 5
        y = plot_bottom - int((plot_bottom - plot_top) * value)
        canvas.draw_line(plot_left, y, plot_right, y, grid_color, 1)
        draw_text(canvas, 20, y - 3, f"{int(value * 100)}%", label_color)
    draw_text(canvas, 24, 22, title[:60], label_color)
    if not items:
        draw_text(canvas, 420, 300, "NO DATA", accent_color)
        canvas.save(path)
        return
    count = len(items)
    slot = max(1, (plot_right - plot_left) // max(count, 1))
    bar_width = max(18, min(90, slot - 18))
    for idx, item in enumerate(items):
        center = plot_left + slot * idx + slot // 2
        x0 = center - bar_width // 2
        x1 = center + bar_width // 2
        reduction = float(item.get("reduction_rate") or 0.0)
        retention = float(item.get("retention_rate") or 0.0)
        y_reduction = plot_bottom - int((plot_bottom - plot_top) * max(0.0, min(1.0, reduction)))
        y_retention = plot_bottom - int((plot_bottom - plot_top) * max(0.0, min(1.0, retention)))
        canvas.fill_rect(x0, y_reduction, x1, plot_bottom - 1, bar_color)
        canvas.fill_rect(x0 + bar_width // 3, y_retention, x0 + 2 * bar_width // 3, plot_bottom - 1, accent_color)
        label = str(item.get("label", ""))[:18]
        draw_text(canvas, max(plot_left, center - 28), plot_bottom + 12, label.replace(" ", "_"), label_color)
        draw_text(canvas, x0, max(plot_top, y_reduction - 10), format_pct(reduction), label_color)
    draw_text(canvas, 760, 24, "BLUE=REDUCTION", bar_color)
    draw_text(canvas, 760, 40, "ORANGE=RETENTION", accent_color)
    canvas.save(path)


def draw_scatter_chart(path: Path, title: str, items: list[dict[str, Any]]) -> None:
    width, height = 1040, 620
    canvas = Canvas(width, height, (248, 249, 245))
    plot_left, plot_right, plot_top, plot_bottom = 110, 960, 80, 520
    axis_color = (60, 65, 74)
    grid_color = (219, 223, 216)
    point_color = (37, 99, 235)
    label_color = (40, 44, 52)
    ref_color = (208, 53, 61)
    canvas.draw_line(plot_left, plot_bottom, plot_right, plot_bottom, axis_color, 2)
    canvas.draw_line(plot_left, plot_top, plot_left, plot_bottom, axis_color, 2)
    for tick in range(6):
        value = tick / 5
        x = plot_left + int((plot_right - plot_left) * value)
        y = plot_bottom - int((plot_bottom - plot_top) * value)
        canvas.draw_line(x, plot_top, x, plot_bottom, grid_color, 1)
        canvas.draw_line(plot_left, y, plot_right, y, grid_color, 1)
        draw_text(canvas, x - 6, plot_bottom + 10, f"{int(value * 100)}%", label_color)
        draw_text(canvas, 20, y - 3, f"{int(value * 100)}%", label_color)
    canvas.draw_line(plot_left, plot_bottom, plot_right, plot_top, ref_color, 1)
    draw_text(canvas, 24, 22, title[:60], label_color)
    draw_text(canvas, 760, 24, "X=REDUCTION", label_color)
    draw_text(canvas, 760, 40, "Y=RETENTION", label_color)
    if not items:
        draw_text(canvas, 420, 300, "NO DATA", ref_color)
        canvas.save(path)
        return
    for item in items:
        reduction = item.get("reduction_rate")
        retention = item.get("retention_rate")
        if not isinstance(reduction, (int, float)) or not isinstance(retention, (int, float)):
            continue
        x = plot_left + int((plot_right - plot_left) * max(0.0, min(1.0, float(reduction))))
        y = plot_bottom - int((plot_bottom - plot_top) * max(0.0, min(1.0, float(retention))))
        canvas.draw_circle(x, y, 5, point_color)
        draw_text(canvas, min(plot_right - 60, x + 8), max(plot_top + 2, y - 4), str(item.get("label", ""))[:16].replace(" ", "_"), label_color)
    canvas.save(path)


def build_stage_rows(evidence_summary: dict[str, Any], anchor_retention: dict[str, Any]) -> list[dict[str, Any]]:
    raw_alerts = evidence_summary.get("raw_alert_count")
    grouped_alerts = evidence_summary.get("group_count")
    report_backed_groups = evidence_summary.get("report_backed_group_count")
    retained_findings = anchor_retention.get("retained_total_findings", anchor_retention.get("group_assignment_retained_count"))
    return [
        {
            "label": "raw_to_grouped",
            "baseline_count": raw_alerts,
            "result_count": grouped_alerts,
            "reduction_rate": safe_delta(1.0, safe_rate(grouped_alerts, raw_alerts)),
            "retention_rate": safe_rate(grouped_alerts, raw_alerts),
        },
        {
            "label": "raw_to_retained_findings",
            "baseline_count": raw_alerts,
            "result_count": retained_findings,
            "reduction_rate": safe_delta(1.0, safe_rate(retained_findings, raw_alerts)),
            "retention_rate": safe_rate(retained_findings, raw_alerts),
        },
        {
            "label": "raw_to_report_backed_groups",
            "baseline_count": raw_alerts,
            "result_count": report_backed_groups,
            "reduction_rate": safe_delta(1.0, safe_rate(report_backed_groups, raw_alerts)),
            "retention_rate": safe_rate(report_backed_groups, raw_alerts),
        },
    ]


def main() -> int:
    safe_print("Loading task artifacts...")
    baseline_path = TASK_DIR.parent / "task_02" / "baseline_metrics.json"
    grouping_path = TASK_DIR.parent / "task_03" / "evidence_grouping_metrics.json"
    rule_summary_path = TASK_DIR.parent / "task_04" / "rule_family_summary.json"
    anchor_path = TASK_DIR.parent / "task_04" / "anchor_retention_prelim.json"
    evidence_csv_path = TASK_DIR.parent / "task_05" / "evidence_channel_contribution_table.csv"
    rule_csv_path = TASK_DIR.parent / "task_05" / "rule_contribution_table.csv"

    baseline_metrics = read_json(baseline_path)
    grouping_metrics = read_json(grouping_path)
    rule_family_summary = read_json(rule_summary_path)
    anchor_retention = read_json(anchor_path)
    evidence_columns, evidence_rows = read_csv_rows(evidence_csv_path)
    rule_columns, rule_rows = read_csv_rows(rule_csv_path)

    baseline_list = baseline_metrics.get("metrics", []) if isinstance(baseline_metrics, dict) else []
    evaluation_metrics = grouping_metrics.get("evaluation_metrics", []) if isinstance(grouping_metrics, dict) else []
    evidence_summary = grouping_metrics.get("evidence_summary", {}) if isinstance(grouping_metrics, dict) else {}
    comparison = grouping_metrics.get("comparison", {}) if isinstance(grouping_metrics, dict) else {}

    best_baseline = choose_best_baseline(baseline_list, preferred="pair_f1")
    local_strongest = comparison.get("local_strongest_structural_baseline") or choose_best_baseline(
        [row for row in evaluation_metrics if row.get("heuristic") != "evidence_aware"],
        preferred="pair_f1",
    )
    evidence_aware = next((row for row in evaluation_metrics if row.get("heuristic") == "evidence_aware"), {})

    raw_alert_count = evidence_summary.get("raw_alert_count", anchor_retention.get("input_total_findings"))
    grouped_count = evidence_summary.get("group_count")
    report_backed_group_count = evidence_summary.get("report_backed_group_count")
    retained_total_findings = anchor_retention.get("retained_total_findings", anchor_retention.get("group_assignment_retained_count"))
    removed_total_findings = anchor_retention.get("removed_total_findings", rule_family_summary.get("totals", {}).get("removed_findings"))
    report_backed_retained_count = anchor_retention.get("report_backed_retained_count")
    report_backed_removed_count = anchor_retention.get("report_backed_removed_count")
    report_backed_total_findings = None
    if isinstance(report_backed_retained_count, (int, float)) and isinstance(report_backed_removed_count, (int, float)):
        report_backed_total_findings = report_backed_retained_count + report_backed_removed_count

    stage_rows = build_stage_rows(evidence_summary, anchor_retention)
    stage_lookup = {row["label"]: row for row in stage_rows}

    rule_rows_sorted = sorted(rule_rows, key=lambda row: (-(float(row.get("delta_reduction_from_combined") or 0.0)), str(row.get("rule_family", ""))))
    evidence_rows_sorted = sorted(evidence_rows, key=lambda row: str(row.get("evidence_channel", "")))

    primary_metrics = comparison.get("primary_metric_columns", [])
    verified_metrics = {
        "raw_alert_count": raw_alert_count,
        "evidence_group_count": grouped_count,
        "report_backed_group_count": report_backed_group_count,
        "retained_total_findings": retained_total_findings,
        "removed_total_findings": removed_total_findings,
        "raw_to_grouped_reduction_rate": stage_lookup.get("raw_to_grouped", {}).get("reduction_rate"),
        "raw_to_report_backed_group_reduction_rate": stage_lookup.get("raw_to_report_backed_groups", {}).get("reduction_rate"),
        "raw_to_retained_findings_reduction_rate": stage_lookup.get("raw_to_retained_findings", {}).get("reduction_rate"),
        "group_assignment_retention_rate": anchor_retention.get("group_assignment_retention_rate"),
        "report_backed_findings_retention_rate": safe_rate(report_backed_retained_count, report_backed_total_findings),
        "anchor_retention_ok": anchor_retention.get("anchor_retention_ok"),
        "evidence_pair_f1": evidence_aware.get("pair_f1"),
        "evidence_adjusted_rand_index": evidence_aware.get("adjusted_rand_index"),
        "evidence_exact_group_recovery_rate": evidence_aware.get("exact_group_recovery_rate"),
        "evidence_split_reference_group_rate": evidence_aware.get("split_reference_group_rate"),
        "local_best_pair_f1": local_strongest.get("pair_f1"),
        "local_best_adjusted_rand_index": local_strongest.get("adjusted_rand_index"),
        "delta_pair_f1_vs_local_best": safe_delta(evidence_aware.get("pair_f1"), local_strongest.get("pair_f1")),
        "delta_adjusted_rand_index_vs_local_best": safe_delta(evidence_aware.get("adjusted_rand_index"), local_strongest.get("adjusted_rand_index")),
        "delta_exact_group_recovery_rate_vs_local_best": safe_delta(
            evidence_aware.get("exact_group_recovery_rate"), local_strongest.get("exact_group_recovery_rate")
        ),
        "delta_split_reference_group_rate_vs_local_best": safe_delta(
            evidence_aware.get("split_reference_group_rate"), local_strongest.get("split_reference_group_rate")
        ),
        "provided_baseline_pair_f1": best_baseline.get("pair_f1"),
        "provided_baseline_adjusted_rand_index": best_baseline.get("adjusted_rand_index"),
    }

    weaker_evidence = {
        "provided_baseline_subset_size": best_baseline.get("n_rows"),
        "grouping_subset_size": grouping_metrics.get("benchmark_summary", {}).get("subset_size"),
        "evidence_channel_metric_columns": evidence_columns,
        "rule_metric_columns": rule_columns,
        "rule_counts": evidence_summary.get("rule_counts"),
        "removed_count_by_rule_family": rule_family_summary.get("removed_count_by_rule_family"),
        "removed_count_by_protocol_and_rule_family": rule_family_summary.get("removed_count_by_protocol_and_rule_family"),
        "report_backed_removed_count": report_backed_removed_count,
        "comparison_primary_metric_columns": primary_metrics,
        "evidence_channel_rows_with_missing_structural_metrics": sum(
            1 for row in evidence_rows_sorted if row.get("combined_pair_f1") is None or row.get("loo_pair_f1") is None
        ),
    }

    provenance_rows = []
    for row in evidence_rows_sorted:
        provenance_rows.append(
            {
                "evidence_channel": row.get("evidence_channel"),
                "retention_rate": row.get("loo_retention_rate"),
                "delta_retention_from_combined": row.get("delta_retention_from_combined"),
                "combined_pair_f1": row.get("combined_pair_f1"),
                "loo_pair_f1": row.get("loo_pair_f1"),
                "delta_pair_f1_from_combined": row.get("delta_pair_f1_from_combined"),
                "lost_anchors": row.get("lost_anchors"),
                "lost_provenance": row.get("lost_provenance"),
                "status": "partial_observation" if row.get("combined_pair_f1") is None else "verified",
            }
        )

    final_metrics = {
        "project_root": str(PROJECT_ROOT),
        "task_dir": str(TASK_DIR),
        "artifacts": {
            "baseline_metrics": str(baseline_path.relative_to(PROJECT_ROOT)),
            "evidence_grouping_metrics": str(grouping_path.relative_to(PROJECT_ROOT)),
            "rule_family_summary": str(rule_summary_path.relative_to(PROJECT_ROOT)),
            "anchor_retention_prelim": str(anchor_path.relative_to(PROJECT_ROOT)),
            "evidence_channel_contribution_table": str(evidence_csv_path.relative_to(PROJECT_ROOT)),
            "rule_contribution_table": str(rule_csv_path.relative_to(PROJECT_ROOT)),
        },
        "verified_metrics": verified_metrics,
        "weaker_or_partial_metrics": weaker_evidence,
        "stage_reduction_summary": stage_rows,
        "grouping_fidelity": {
            "reference_definition": grouping_metrics.get("benchmark_summary", {}).get("reference_definition"),
            "reference_group_count": grouping_metrics.get("benchmark_summary", {}).get("reference_group_count"),
            "benchmark_summary": grouping_metrics.get("benchmark_summary"),
            "local_best_structural_baseline": local_strongest,
            "provided_subset_best_baseline": best_baseline,
            "evidence_aware": evidence_aware,
        },
        "rule_impact": {
            "rule_families_configured": rule_family_summary.get("rule_families_configured"),
            "table": rule_rows_sorted,
            "summary_totals": rule_family_summary.get("totals"),
        },
        "provenance_diagnostics": provenance_rows,
    }

    tables: list[dict[str, Any]] = []
    for row in stage_rows:
        tables.append(
            {
                "section": "reduction_stage",
                "name": row["label"],
                "metric": "reduction_rate",
                "value": row.get("reduction_rate"),
                "status": "verified",
                "source": "task_03/task_04",
            }
        )
        tables.append(
            {
                "section": "reduction_stage",
                "name": row["label"],
                "metric": "retention_rate",
                "value": row.get("retention_rate"),
                "status": "verified",
                "source": "task_03/task_04",
            }
        )
    for metric in ("pair_f1", "adjusted_rand_index", "exact_group_recovery_rate", "split_reference_group_rate"):
        tables.append(
            {
                "section": "grouping_fidelity",
                "name": "evidence_aware",
                "metric": metric,
                "value": evidence_aware.get(metric),
                "status": "verified",
                "source": "task_03",
            }
        )
        tables.append(
            {
                "section": "grouping_fidelity",
                "name": f"local_best_{local_strongest.get('heuristic', 'baseline')}",
                "metric": metric,
                "value": local_strongest.get(metric),
                "status": "verified",
                "source": "task_03",
            }
        )
    for row in rule_rows_sorted:
        rule_family = row.get("rule_family")
        for metric in (
            "combined_reduction_rate",
            "loo_reduction_rate",
            "combined_retention_rate",
            "loo_retention_rate",
            "delta_reduction_from_combined",
            "delta_retention_from_combined",
        ):
            if metric in row:
                tables.append(
                    {
                        "section": "rule_impact",
                        "name": rule_family,
                        "metric": metric,
                        "value": row.get(metric),
                        "status": "verified" if row.get(metric) is not None else "partial_observation",
                        "source": "task_05",
                    }
                )
    for row in provenance_rows:
        for metric in ("retention_rate", "delta_retention_from_combined", "combined_pair_f1", "loo_pair_f1", "delta_pair_f1_from_combined"):
            tables.append(
                {
                    "section": "provenance_diagnostics",
                    "name": row.get("evidence_channel"),
                    "metric": metric,
                    "value": row.get(metric),
                    "status": row.get("status"),
                    "source": "task_05",
                }
            )

    safe_print("Writing tables and metrics...")
    write_json(TASK_DIR / "final_metrics.json", clean_for_json(final_metrics))
    write_csv(TASK_DIR / "final_tables.csv", ["section", "name", "metric", "value", "status", "source"], tables)

    reduction_chart_items = [
        {"label": "grouped", "reduction_rate": stage_lookup.get("raw_to_grouped", {}).get("reduction_rate"), "retention_rate": stage_lookup.get("raw_to_grouped", {}).get("retention_rate")},
        {"label": "retained", "reduction_rate": stage_lookup.get("raw_to_retained_findings", {}).get("reduction_rate"), "retention_rate": stage_lookup.get("raw_to_retained_findings", {}).get("retention_rate")},
        {"label": "report_backed", "reduction_rate": stage_lookup.get("raw_to_report_backed_groups", {}).get("reduction_rate"), "retention_rate": stage_lookup.get("raw_to_report_backed_groups", {}).get("retention_rate")},
    ]
    scatter_items = [
        {
            "label": str(row.get("rule_family", ""))[:16],
            "reduction_rate": row.get("combined_reduction_rate"),
            "retention_rate": row.get("loo_retention_rate"),
        }
        for row in rule_rows_sorted
    ]

    safe_print("Rendering figures...")
    draw_bar_chart(TASK_DIR / "figure_reduction_by_category.png", "Reduction And Retention By Final Stage", reduction_chart_items)
    draw_scatter_chart(TASK_DIR / "figure_retention_vs_reduction.png", "Rule Family Retention Vs Reduction", scatter_items)

    contradictions: list[dict[str, Any]] = []
    if all(row.get("combined_pair_f1") is None for row in evidence_rows_sorted) and evidence_rows_sorted:
        contradictions.append(
            {
                "title": "Evidence-channel ablation lacks structural fidelity measurements",
                "summary": "The evidence channel leave-one-out table reports retention changes but does not contain pair-F1 or ARI values, limiting claim strength for provenance robustness.",
                "seed_type": "measurement_gap",
                "trigger": "All evidence_channel_contribution_table structural metric fields are blank while retention deltas are populated.",
                "follow_up_questions": [
                    "Can task_05 recompute evidence-channel leave-one-out structural metrics against the same reference grouping benchmark?",
                    "Do some provenance channels preserve anchor retention while materially degrading pairwise fidelity once measured?"
                ],
                "tags": ["provenance", "ablation", "measurement-gap", "grouping-fidelity"],
                "confidence": "high",
                "evidence_paths": [
                    str(evidence_csv_path.relative_to(PROJECT_ROOT)),
                    str(grouping_path.relative_to(PROJECT_ROOT)),
                ],
            }
        )

    results = {
        "status": "success",
        "project_root": str(PROJECT_ROOT),
        "task_dir": str(TASK_DIR),
        "key_metrics": clean_for_json(verified_metrics),
        "outputs": {
            "final_metrics_json": "final_metrics.json",
            "final_tables_csv": "final_tables.csv",
            "figure_reduction_by_category_png": "figure_reduction_by_category.png",
            "figure_retention_vs_reduction_png": "figure_retention_vs_reduction.png",
        },
        "notes": [
            "Figures were rendered with a deterministic stdlib PNG backend.",
            "Provenance robustness structural metrics are partial because the task_05 evidence-channel CSV omits those values.",
        ],
    }
    if contradictions:
        results["research_seeds"] = contradictions
        write_json(TASK_DIR / "research_seeds.json", clean_for_json(contradictions))
    write_json(TASK_DIR / "results.json", clean_for_json(results))

    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # pragma: no cover
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(TASK_DIR / "results.json", error_payload)
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise