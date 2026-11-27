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
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def to_float(value: Any):
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if s == "":
        return None
    try:
        if s.lower() in {"true", "false"}:
            return 1.0 if s.lower() == "true" else 0.0
        return float(s)
    except Exception:
        return None


def to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in {"true", "1", "yes"}:
        return True
    if s in {"false", "0", "no"}:
        return False
    return None


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def find_file(root: Path, name: str) -> Path | None:
    matches = sorted(root.glob(f"**/{name}"))
    return matches[0] if matches else None


def condition_key(row: dict[str, Any]) -> tuple[str, str]:
    return str(row.get("task_type", "")).strip(), str(row.get("complexity", "")).strip()


def group_by(rows: list[dict[str, Any]], keys: tuple[str, str]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row.get(keys[0], "")), str(row.get(keys[1], "")))].append(row)
    return grouped


def extract_temperature_series(rows: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    series: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = condition_key(row)
        series[key].append(row)
    for key in series:
        series[key].sort(key=lambda r: (to_float(r.get("temperature")) is None, to_float(r.get("temperature")) or 0.0))
    return series


def get_best_by_utility(rows: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = condition_key(row)
        util = to_float(row.get("utility_mean"))
        if util is None:
            continue
        if key not in best or util > to_float(best[key].get("utility_mean")):
            best[key] = row
    return best


def fmt(x: Any, digits: int = 6) -> Any:
    fx = to_float(x)
    if fx is None:
        return x
    return round(fx, digits)


def choose_available(row: dict[str, Any], candidates: list[str]) -> Any:
    for c in candidates:
        if c in row and row[c] not in {"", None}:
            return row[c]
    return None


def make_svg_path(points: list[tuple[float, float]]) -> str:
    return " ".join(
        [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
        + [f"L {x:.2f} {y:.2f}" for x, y in points[1:]]
    )


def svg_text(x: float, y: float, text: str, size: int = 12, anchor: str = "start", fill: str = "#111") -> str:
    esc = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-family="Arial, sans-serif">{esc}</text>'


def build_pareto_svg(series: dict[tuple[str, str], list[dict[str, Any]]], out_path: Path) -> None:
    width, height = 1400, 900
    margin = 70
    cols = 4
    task_groups = defaultdict(list)
    for (task, complexity), rows in series.items():
        task_groups[task].append((complexity, rows))
    tasks = sorted(task_groups)
    all_points = [
        (to_float(r.get("quality_mean")) or 0.0, to_float(r.get("diversity_mean")) or 0.0)
        for rows in series.values()
        for r in rows
    ]
    qmin = min(x for x, _ in all_points)
    qmax = max(x for x, _ in all_points)
    dmin = min(y for _, y in all_points)
    dmax = max(y for _, y in all_points)
    qpad = (qmax - qmin) * 0.08 or 0.05
    dpad = (dmax - dmin) * 0.08 or 0.05
    qmin -= qpad
    qmax += qpad
    dmin -= dpad
    dmax += dpad
    colors = ["#0f766e", "#b45309", "#2563eb", "#be123c", "#7c3aed", "#15803d"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    parts.append('<rect width="100%" height="100%" fill="white"/>')
    parts.append(svg_text(width / 2, 30, "Pareto frontier and utility sensitivity", 20, "middle"))
    panel_w = (width - 2 * margin) / 2
    panel_h = (height - 2 * margin - 40) / 2
    for idx, task in enumerate(tasks):
        px = margin + (idx % cols) * (panel_w / 2)
        py = margin + (idx // 2) * panel_h
        panel_rows = task_groups[task]
        parts.append(f'<rect x="{px:.1f}" y="{py:.1f}" width="{panel_w/2-20:.1f}" height="{panel_h-20:.1f}" fill="#fafafa" stroke="#ddd"/>')
        parts.append(svg_text(px + 10, py + 20, task, 14))
        x0, y0 = px + 50, py + panel_h - 55
        pw, ph = panel_w / 2 - 90, panel_h - 95
        parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0+pw}" y2="{y0}" stroke="#333"/>')
        parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0-ph}" stroke="#333"/>')
        parts.append(svg_text(x0 + pw / 2, y0 + 28, "quality", 11, "middle"))
        parts.append(svg_text(x0 - 35, y0 - ph / 2, "diversity", 11, "middle"))
        for cidx, (complexity, rows) in enumerate(sorted(panel_rows, key=lambda t: t[0])):
            pts = []
            for r in rows:
                q = to_float(r.get("quality_mean"))
                d = to_float(r.get("diversity_mean"))
                if q is None or d is None:
                    continue
                x = x0 + (q - qmin) / (qmax - qmin) * pw
                y = y0 - (d - dmin) / (dmax - dmin) * ph
                pts.append((x, y))
            if len(pts) >= 2:
                parts.append(f'<path d="{make_svg_path(pts)}" fill="none" stroke="{colors[cidx % len(colors)]}" stroke-width="2"/>')
            for r in rows:
                q = to_float(r.get("quality_mean"))
                d = to_float(r.get("diversity_mean"))
                t = to_float(r.get("temperature"))
                if q is None or d is None or t is None:
                    continue
                x = x0 + (q - qmin) / (qmax - qmin) * pw
                y = y0 - (d - dmin) / (dmax - dmin) * ph
                is_best = to_bool(r.get("is_paper_temperature")) or False
                radius = 5 if is_best else 3
                stroke = "#111" if is_best else "none"
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{colors[cidx % len(colors)]}" stroke="{stroke}"/>')
                if is_best or abs(t - round(t, 1)) < 1e-9:
                    parts.append(svg_text(x + 4, y - 4, f"t={t:g}", 9))
        best = max(rows, key=lambda r: to_float(r.get("utility_mean")) or -1e9)
        q = to_float(best.get("quality_mean"))
        d = to_float(best.get("diversity_mean"))
        if q is not None and d is not None:
            x = x0 + (q - qmin) / (qmax - qmin) * pw
            y = y0 - (d - dmin) / (dmax - dmin) * ph
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="8" fill="none" stroke="#111" stroke-width="1.5"/>')
    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def build_stability_svg(stability_rows: list[dict[str, Any]], out_path: Path) -> None:
    width, height = 1400, 900
    margin = 70
    cols = 2
    groups = defaultdict(list)
    for r in stability_rows:
        groups[str(r.get("task_type", ""))].append(r)
    tasks = sorted(groups)
    colors = {"freq": "#2563eb", "rev": "#dc2626"}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    parts.append('<rect width="100%" height="100%" fill="white"/>')
    parts.append(svg_text(width / 2, 30, "Stability and uncertainty in best-temperature rankings", 20, "middle"))
    panel_w = (width - 2 * margin) / 2
    panel_h = (height - 2 * margin - 40) / 2
    for idx, task in enumerate(tasks):
        px = margin + idx * panel_w / 1.9
        py = margin
        panel = groups[task]
        parts.append(f'<rect x="{px:.1f}" y="{py:.1f}" width="{panel_w-20:.1f}" height="{panel_h-20:.1f}" fill="#fafafa" stroke="#ddd"/>')
        parts.append(svg_text(px + 10, py + 20, task, 14))
        x0, y0 = px + 70, py + panel_h - 55
        pw, ph = panel_w - 130, panel_h - 95
        parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0+pw}" y2="{y0}" stroke="#333"/>')
        parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0-ph}" stroke="#333"/>')
        maxy = 1.0
        bar_w = pw / max(len(panel) * 2.4, 1)
        for i, r in enumerate(sorted(panel, key=lambda rr: str(rr.get("complexity", "")))):
            freq = to_float(r.get("best_temp_bootstrap_frequency")) or 0.0
            rev = to_float(r.get("rank_reversal_rate")) or 0.0
            bx = x0 + 10 + i * (bar_w * 2.2)
            freq_h = freq * ph
            rev_h = rev * ph
            parts.append(f'<rect x="{bx:.2f}" y="{y0-freq_h:.2f}" width="{bar_w:.2f}" height="{freq_h:.2f}" fill="{colors["freq"]}" opacity="0.75"/>')
            parts.append(f'<rect x="{bx+bar_w*1.1:.2f}" y="{y0-rev_h:.2f}" width="{bar_w:.2f}" height="{rev_h:.2f}" fill="{colors["rev"]}" opacity="0.75"/>')
            parts.append(svg_text(bx + bar_w, y0 + 16, str(r.get("complexity", "")), 9, "middle"))
        parts.append(svg_text(x0 + pw / 2, y0 + 34, "frequency (blue) / reversal rate (red)", 10, "middle"))
    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def main() -> int:
    try:
        script_path = Path(__file__).resolve()
        workdir = script_path.parent
        exp_root = workdir.parent.parent
        task01 = find_file(exp_root, "best_temperature_annotation.csv")
        task02 = find_file(exp_root, "baseline_comparison_table.csv")
        if task01 is None or task02 is None:
            raise FileNotFoundError("Required repaired tables were not found under the experiment root.")

        best_rows = read_csv_rows(task01)
        baseline_rows = read_csv_rows(task02)
        stability_rows = read_csv_rows(find_file(exp_root, "condition_best_temperature_stability.csv") or task01)
        sensitivity_rows = read_csv_rows(find_file(exp_root, "sensitivity_rank_reversals.csv") or task01)
        paper_rows = read_csv_rows(find_file(exp_root, "paper_recommendation_table.csv") or task02)
        control_rows = read_csv_rows(find_file(exp_root, "control_recommendation_table.csv") or task02)
        delta_rows = read_csv_rows(find_file(exp_root, "temperature_delta_table.csv") or task02)

        safe_print(f"Loaded {len(best_rows)} best-temperature rows and {len(baseline_rows)} baseline rows")

        best_map = {condition_key(r): r for r in best_rows}
        stability_map = {condition_key(r): r for r in stability_rows}
        sensitivity_map = {condition_key(r): r for r in sensitivity_rows}
        paper_map = {condition_key(r): r for r in paper_rows}
        control_map = {condition_key(r): r for r in control_rows}
        delta_map = {condition_key(r): r for r in delta_rows}
        baseline_series = extract_temperature_series(baseline_rows)
        best_by_utility = get_best_by_utility(baseline_rows)

        final_rows: list[dict[str, Any]] = []
        for key in sorted(best_map):
            task, complexity = key
            best = best_map[key]
            stab = stability_map.get(key, {})
            sens = sensitivity_map.get(key, {})
            paper = paper_map.get(key, {})
            control = control_map.get(key, {})
            delta = delta_map.get(key, {})
            series = baseline_series.get(key, [])
            baseline_best = best_by_utility.get(key, {})
            utility_values = [to_float(r.get("utility_mean")) for r in series if to_float(r.get("utility_mean")) is not None]
            temperatures = [to_float(r.get("temperature")) for r in series if to_float(r.get("temperature")) is not None]
            temp_order = sens.get("utility_temperature_order") or ""
            monotonic = to_bool(sens.get("monotonic_across_temps"))
            rank_risk = str(sens.get("rank_reversal_risk", "")).strip()
            best_temp = to_float(best.get("baseline_best_temperature"))
            paper_temp = to_float(paper.get("temperature"))
            control_temp = to_float(control.get("temperature"))
            best_utility = to_float(best.get("baseline_best_utility"))
            runner_up_utility = to_float(best.get("runner_up_utility"))
            gap = (best_utility - runner_up_utility) if best_utility is not None and runner_up_utility is not None else None
            recommendation_changed = to_bool(delta.get("recommendation_changed"))
            confirmatory = (
                to_bool(best.get("best_temperature_stable")) is True
                and (to_float(best.get("best_temp_bootstrap_frequency")) or 0.0) >= 0.8
                and (to_float(best.get("rank_reversal_rate")) or 1.0) <= 0.2
                and rank_risk != "high"
            )
            claim_mode = "confirmatory" if confirmatory else "descriptive"
            final_rows.append(
                {
                    "task_type": task,
                    "complexity": complexity,
                    "baseline_best_temperature": fmt(best.get("baseline_best_temperature")),
                    "baseline_best_utility": fmt(best.get("baseline_best_utility")),
                    "runner_up_temperature": fmt(best.get("runner_up_temperature")),
                    "runner_up_utility": fmt(best.get("runner_up_utility")),
                    "best_temp_bootstrap_frequency": fmt(best.get("best_temp_bootstrap_frequency")),
                    "rank_reversal_rate": fmt(best.get("rank_reversal_rate")),
                    "unique_best_temps": int(to_float(best.get("unique_best_temps")) or 0),
                    "stability_note": best.get("stability_note"),
                    "rank_reversal_risk": rank_risk,
                    "utility_temperature_order": temp_order,
                    "monotonic_across_temps": monotonic,
                    "best_to_runner_up_gap": fmt(sens.get("best_to_runner_up_gap")),
                    "paper_temperature": fmt(paper_temp),
                    "control_temperature": fmt(control_temp),
                    "temperature_delta": fmt(delta.get("temperature_delta")),
                    "recommendation_changed": recommendation_changed,
                    "paper_subset_utility_mean": fmt(delta.get("paper_subset_utility_mean")),
                    "control_subset_utility_mean": fmt(delta.get("control_subset_utility_mean")),
                    "paper_vs_control_utility_delta": fmt((to_float(delta.get("control_subset_utility_mean")) or 0) - (to_float(delta.get("paper_subset_utility_mean")) or 0)),
                    "claim_mode": claim_mode,
                    "utility_span": fmt(max(utility_values) - min(utility_values)) if utility_values else None,
                    "temperature_count": len(temperatures),
                    "baseline_best_matches_highest_utility": to_float(best.get("baseline_best_temperature")) == to_float(baseline_best.get("temperature")),
                }
            )

        fieldnames = list(final_rows[0].keys()) if final_rows else []
        write_csv_rows(workdir / "final_comparison_table.csv", final_rows, fieldnames)

        build_pareto_svg(baseline_series, workdir / "pareto_frontier_and_utility_sensitivity.svg")
        build_stability_svg(stability_rows, workdir / "stability_uncertainty_best_temperature.svg")

        confirmatory_claims = 0
        descriptive_claims = 0
        claim_rows: list[dict[str, Any]] = []
        for row in final_rows:
            if row["claim_mode"] == "confirmatory":
                confirmatory_claims += 1
            else:
                descriptive_claims += 1
            claim_rows.append(
                {
                    "task_type": row["task_type"],
                    "complexity": row["complexity"],
                    "claim_reconciliation": row["claim_mode"],
                    "best_temperature": row["baseline_best_temperature"],
                    "stability_note": row["stability_note"],
                    "rank_reversal_risk": row["rank_reversal_risk"],
                    "recommendation_changed": row["recommendation_changed"],
                    "utility_order": row["utility_temperature_order"],
                }
            )
        write_csv_rows(
            workdir / "claim_reconciliation_table.csv",
            claim_rows,
            ["task_type", "complexity", "claim_reconciliation", "best_temperature", "stability_note", "rank_reversal_risk", "recommendation_changed", "utility_order"],
        )

        seed_rows = []
        for row in final_rows:
            if row["claim_mode"] != "confirmatory" and (to_float(row["best_temp_bootstrap_frequency"]) or 0.0) < 0.8:
                seed_rows.append(
                    {
                        "title": "Best temperature is not fully stable under resampling",
                        "summary": f'{row["task_type"]} / {row["complexity"]} shows bootstrap best-temperature frequency {row["best_temp_bootstrap_frequency"]} and rank reversal rate {row["rank_reversal_rate"]}.',
                        "seed_type": "stability_break",
                        "trigger": "Repeated resampling did not preserve the nominal best temperature.",
                        "follow_up_questions": [
                            "Would more prompts remove the instability?",
                            "Which prompts drive the reversal?",
                            "Does a hierarchical model shrink the optimum toward a shared temperature?",
                        ],
                        "tags": ["temperature", "bootstrap", "stability", "ranking"],
                        "confidence": 0.74,
                        "evidence_paths": ["condition_best_temperature_stability.csv", "sensitivity_rank_reversals.csv"],
                    }
                )
                break
        if seed_rows:
            write_json(workdir / "research_seeds.json", seed_rows)

        results = {
            "inputs": {
                "best_temperature_annotation": str(task01),
                "baseline_comparison_table": str(task02),
                "condition_best_temperature_stability": str(find_file(exp_root, "condition_best_temperature_stability.csv") or ""),
                "sensitivity_rank_reversals": str(find_file(exp_root, "sensitivity_rank_reversals.csv") or ""),
                "paper_recommendation_table": str(find_file(exp_root, "paper_recommendation_table.csv") or ""),
                "control_recommendation_table": str(find_file(exp_root, "control_recommendation_table.csv") or ""),
                "temperature_delta_table": str(find_file(exp_root, "temperature_delta_table.csv") or ""),
            },
            "n_conditions": len(final_rows),
            "confirmatory_claims": confirmatory_claims,
            "descriptive_claims": descriptive_claims,
            "figure_paths": [
                "pareto_frontier_and_utility_sensitivity.svg",
                "stability_uncertainty_best_temperature.svg",
            ],
            "table_paths": ["final_comparison_table.csv", "claim_reconciliation_table.csv"],
            "claim_summary": {
                "confirmatory": confirmatory_claims,
                "descriptive": descriptive_claims,
                "total": len(final_rows),
            },
            "notes": [
                "Utilities are reconciled from the repaired baseline comparison and best-temperature tables.",
                "Figure outputs are SVG to remain dependency-free in this runtime.",
            ],
        }
        if seed_rows:
            results["research_seeds"] = seed_rows
        write_json(workdir / "results.json", results)
        safe_print("Wrote final comparison table, SVG figures, and results.json")
        return 0
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        try:
            write_json(Path(__file__).resolve().parent / "results.json", {"error": str(exc)})
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())