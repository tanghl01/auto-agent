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
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"true", "1", "yes", "y"}


def to_int(value: Any) -> int | None:
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def to_float(value: Any) -> float | None:
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def format_pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return ""
    return f"{100.0 * value:.{digits}f}%"


def format_ci(low: float | None, high: float | None, digits: int = 1) -> str:
    if low is None or high is None:
        return ""
    return f"[{100.0 * low:.{digits}f}%, {100.0 * high:.{digits}f}%]"


def csv_read(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def csv_write(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def json_write(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def discover_input_paths(base_dir: Path) -> dict[str, Path]:
    direct_candidates = {
        "incident_audit_manifest": base_dir / "outputs" / "task_01" / "incident_audit_manifest.csv",
        "consistency_metric_audit": base_dir / "outputs" / "task_01" / "consistency_metric_audit.csv",
        "uncertainty_summary": base_dir / "outputs" / "task_01" / "uncertainty_summary.csv",
        "baseline_comparison": base_dir / "outputs" / "task_02" / "baseline_comparison.csv",
    }
    if all(path.exists() for path in direct_candidates.values()):
        return direct_candidates

    sibling_root = base_dir.parent
    sibling_candidates = {
        "incident_audit_manifest": sibling_root / "revrun_20260514_224925_r01_task_01" / "incident_audit_manifest.csv",
        "consistency_metric_audit": sibling_root / "revrun_20260514_224925_r01_task_01" / "consistency_metric_audit.csv",
        "uncertainty_summary": sibling_root / "revrun_20260514_224925_r01_task_01" / "uncertainty_summary.csv",
        "baseline_comparison": sibling_root / "revrun_20260514_224925_r01_task_02" / "baseline_comparison.csv",
    }
    if all(path.exists() for path in sibling_candidates.values()):
        return sibling_candidates

    discovered: dict[str, Path] = {}
    wanted = {
        "incident_audit_manifest.csv": "incident_audit_manifest",
        "consistency_metric_audit.csv": "consistency_metric_audit",
        "uncertainty_summary.csv": "uncertainty_summary",
        "baseline_comparison.csv": "baseline_comparison",
    }
    for path in sibling_root.rglob("*.csv"):
        key = wanted.get(path.name)
        if key and key not in discovered:
            discovered[key] = path

    if set(discovered) != set(sibling_candidates):
        missing = sorted(set(sibling_candidates) - set(discovered))
        raise FileNotFoundError(f"Missing required inputs: {missing}")
    return discovered


def summarize_evidence_sources(row: dict[str, str]) -> str:
    sources = [part.strip() for part in row.get("evidence_source", "").split("|") if part.strip()]
    if not sources:
        return ""
    return ", ".join(sources)


def replay_evidence_note(row: dict[str, str]) -> str:
    status = row.get("replay_status", "")
    blocker = row.get("blocker", "")
    if to_bool(row.get("verified", "")):
        return "Verified replay"
    if blocker:
        return f"Blocked: {blocker}"
    if status:
        return f"Replay status: {status}"
    return "No replay confirmation"


def build_incident_taxonomy_table(
    manifest_rows: list[dict[str, str]],
    consistency_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    consistency_by_incident = {row.get("incident", ""): row for row in consistency_rows}
    table_rows: list[dict[str, Any]] = []
    for row in sorted(manifest_rows, key=lambda item: (item.get("date", ""), item.get("incident", ""))):
        consistency = consistency_by_incident.get(row.get("incident", ""), {})
        table_rows.append(
            {
                "incident": row.get("incident", ""),
                "date": row.get("date", ""),
                "chain": row.get("chain", ""),
                "taxonomy_label": row.get("final_taxonomy_label", ""),
                "raw_attack_method": consistency.get("raw_attack_method", row.get("attack_family_original", "")),
                "strict_consistent": consistency.get("strict_consistent", ""),
                "lenient_consistent": consistency.get("lenient_consistent", ""),
                "ambiguous_prior_language": consistency.get("ambiguous_case", ""),
                "replay_evidence": replay_evidence_note(row),
                "coarse_status": row.get("coarse_status", ""),
                "replay_status": row.get("replay_status", ""),
                "verified": row.get("verified", ""),
                "blocker": row.get("blocker", ""),
                "archive_failure_reconciled": row.get("archive_state_failure_reconciled", ""),
                "evidence_sources": summarize_evidence_sources(row),
                "event_card_path": row.get("event_card_path", ""),
                "test_path": row.get("test_path", ""),
                "log_path": row.get("log_path", ""),
            }
        )
    return table_rows


def build_uncertainty_table(
    uncertainty_rows: list[dict[str, str]],
    manifest_rows: list[dict[str, str]],
    consistency_rows: list[dict[str, str]],
    baseline_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    metric_lookup: dict[str, dict[str, Any]] = {}
    table_rows: list[dict[str, Any]] = []

    metric_family = {
        "implemented_replay_logic_rate": "accounting",
        "verified_replay_rate": "accounting",
        "failed_attempt_rate": "accounting",
        "archive_blocked_rate": "accounting",
        "execution_failure_rate": "accounting",
        "missing_test_rate": "accounting",
        "non_evm_harness_rate": "accounting",
        "strict_prior_report_consistency_rate": "uncertainty",
        "lenient_prior_report_consistency_rate": "uncertainty",
        "ambiguous_prior_report_language_rate": "uncertainty",
        "implemented_case_verification_rate": "uncertainty",
        "implemented_case_archive_blocked_rate": "uncertainty",
        "implemented_case_execution_failure_rate": "uncertainty",
        "paper_replay_conversion_rate_claim": "claim_anchor",
    }

    for row in uncertainty_rows:
        numerator = to_int(row.get("numerator", ""))
        denominator = to_int(row.get("denominator", ""))
        point_estimate = to_float(row.get("point_estimate", ""))
        ci_low = to_float(row.get("ci95_low", ""))
        ci_high = to_float(row.get("ci95_high", ""))
        metric_name = row.get("metric_name", "")
        enriched = {
            "metric_name": metric_name,
            "family": metric_family.get(metric_name, "other"),
            "estimate_n_over_n": f"{numerator}/{denominator}" if numerator is not None and denominator is not None else "",
            "point_estimate_pct": format_pct(point_estimate),
            "ci95_pct": format_ci(ci_low, ci_high),
            "ci_method": row.get("ci_method", ""),
            "source": row.get("source", ""),
            "note": row.get("note", ""),
            "numerator": numerator,
            "denominator": denominator,
            "point_estimate": point_estimate,
            "ci95_low": ci_low,
            "ci95_high": ci_high,
        }
        table_rows.append(enriched)
        metric_lookup[metric_name] = enriched

    total_incidents = len(manifest_rows)
    taxonomy_correct = sum(1 for row in baseline_rows if to_bool(row.get("taxonomy_correct", "")))
    coarse_correct = sum(1 for row in baseline_rows if to_bool(row.get("coarse_baseline_correct", "")))
    ambiguity_count = sum(1 for row in consistency_rows if to_bool(row.get("ambiguous_case", "")))
    verified_count = sum(1 for row in manifest_rows if to_bool(row.get("verified", "")))

    table_rows.extend(
        [
            {
                "metric_name": "taxonomy_action_accuracy",
                "family": "utility",
                "estimate_n_over_n": f"{taxonomy_correct}/{total_incidents}",
                "point_estimate_pct": format_pct(taxonomy_correct / total_incidents if total_incidents else None),
                "ci95_pct": "",
                "ci_method": "not_computed",
                "source": "baseline_comparison.csv",
                "note": "Exact-match next-action accuracy for taxonomy-guided routing",
                "numerator": taxonomy_correct,
                "denominator": total_incidents,
                "point_estimate": taxonomy_correct / total_incidents if total_incidents else None,
                "ci95_low": None,
                "ci95_high": None,
            },
            {
                "metric_name": "coarse_baseline_action_accuracy",
                "family": "utility",
                "estimate_n_over_n": f"{coarse_correct}/{total_incidents}",
                "point_estimate_pct": format_pct(coarse_correct / total_incidents if total_incidents else None),
                "ci95_pct": "",
                "ci_method": "not_computed",
                "source": "baseline_comparison.csv",
                "note": "Exact-match next-action accuracy for the coarse status baseline",
                "numerator": coarse_correct,
                "denominator": total_incidents,
                "point_estimate": coarse_correct / total_incidents if total_incidents else None,
                "ci95_low": None,
                "ci95_high": None,
            },
            {
                "metric_name": "taxonomy_minus_baseline_accuracy_delta",
                "family": "utility",
                "estimate_n_over_n": "",
                "point_estimate_pct": format_pct((taxonomy_correct - coarse_correct) / total_incidents if total_incidents else None),
                "ci95_pct": "",
                "ci_method": "not_computed",
                "source": "baseline_comparison.csv",
                "note": "Absolute accuracy difference using the same 12 incidents",
                "numerator": taxonomy_correct - coarse_correct,
                "denominator": total_incidents,
                "point_estimate": (taxonomy_correct - coarse_correct) / total_incidents if total_incidents else None,
                "ci95_low": None,
                "ci95_high": None,
            },
            {
                "metric_name": "descriptive_verified_incident_count",
                "family": "descriptive",
                "estimate_n_over_n": f"{verified_count}/{total_incidents}",
                "point_estimate_pct": format_pct(verified_count / total_incidents if total_incidents else None),
                "ci95_pct": "",
                "ci_method": "not_computed",
                "source": "incident_audit_manifest.csv",
                "note": "Descriptive count of incidents with a verified replay in the current evidence pack",
                "numerator": verified_count,
                "denominator": total_incidents,
                "point_estimate": verified_count / total_incidents if total_incidents else None,
                "ci95_low": None,
                "ci95_high": None,
            },
            {
                "metric_name": "descriptive_ambiguous_language_count",
                "family": "descriptive",
                "estimate_n_over_n": f"{ambiguity_count}/{total_incidents}",
                "point_estimate_pct": format_pct(ambiguity_count / total_incidents if total_incidents else None),
                "ci95_pct": "",
                "ci_method": "not_computed",
                "source": "consistency_metric_audit.csv",
                "note": "Descriptive count of incidents where prior-report wording maps to multiple plausible mechanisms",
                "numerator": ambiguity_count,
                "denominator": total_incidents,
                "point_estimate": ambiguity_count / total_incidents if total_incidents else None,
                "ci95_low": None,
                "ci95_high": None,
            },
        ]
    )

    for row in table_rows:
        metric_lookup[row["metric_name"]] = row

    return table_rows, metric_lookup


def build_claim_discipline(
    metric_lookup: dict[str, dict[str, Any]],
    baseline_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[str]]:
    total = len(baseline_rows)
    taxonomy_correct = sum(1 for row in baseline_rows if to_bool(row.get("taxonomy_correct", "")))
    baseline_correct = sum(1 for row in baseline_rows if to_bool(row.get("coarse_baseline_correct", "")))
    improved_incidents = [
        row.get("incident", "")
        for row in baseline_rows
        if to_bool(row.get("taxonomy_correct", "")) and not to_bool(row.get("coarse_baseline_correct", ""))
    ]
    degraded_incidents = [
        row.get("incident", "")
        for row in baseline_rows
        if not to_bool(row.get("taxonomy_correct", "")) and to_bool(row.get("coarse_baseline_correct", ""))
    ]

    claims = [
        {
            "claim_id": "C1",
            "classification": "confirmatory",
            "claim": "The repaired evidence pack documents current replay accounting with explicit uncertainty intervals.",
            "supporting_metrics": [
                "implemented_replay_logic_rate",
                "verified_replay_rate",
                "missing_test_rate",
                "archive_blocked_rate",
                "execution_failure_rate",
            ],
            "guardrail": "Use the reported denominators and confidence intervals; do not generalize beyond the 12 shortlisted incidents.",
        },
        {
            "claim_id": "C2",
            "classification": "confirmatory",
            "claim": "Taxonomy-guided routing shows measurable utility over the coarse baseline on the audited 12-incident set.",
            "supporting_metrics": [
                "taxonomy_action_accuracy",
                "coarse_baseline_action_accuracy",
                "taxonomy_minus_baseline_accuracy_delta",
            ],
            "guardrail": "Frame as an observed within-sample improvement of one additional correct action recommendation, not as a universal superiority claim.",
        },
        {
            "claim_id": "D1",
            "classification": "descriptive",
            "claim": "Prior-report attack wording is often ambiguous even when lenient normalization can recover the final taxonomy label.",
            "supporting_metrics": [
                "strict_prior_report_consistency_rate",
                "lenient_prior_report_consistency_rate",
                "ambiguous_prior_report_language_rate",
            ],
            "guardrail": "Describe the language ambiguity as a property of this evidence set; avoid causal claims about reporting quality in the broader ecosystem.",
        },
        {
            "claim_id": "D2",
            "classification": "descriptive",
            "claim": "Most unresolved replay blockers in the current set are missing tests rather than archive failures or execution bugs.",
            "supporting_metrics": [
                "missing_test_rate",
                "archive_blocked_rate",
                "execution_failure_rate",
                "non_evm_harness_rate",
            ],
            "guardrail": "Keep the statement tied to current coverage and tooling scope, especially the present EVM harness boundary.",
        },
    ]

    summary_lines = [
        "Claim discipline summary",
        "",
        f"Confirmatory utility result: taxonomy accuracy was {taxonomy_correct}/{total} versus {baseline_correct}/{total} for the coarse baseline.",
        f"Utility edge was concentrated in: {', '.join(improved_incidents) if improved_incidents else 'none'}.",
        f"Cases where taxonomy underperformed the baseline: {', '.join(degraded_incidents) if degraded_incidents else 'none'}.",
        "Use confidence intervals from uncertainty_summary.csv for replay-accounting claims and avoid inferring out-of-sample performance from n=12.",
        "Treat ambiguity and blocker distributions as descriptive evidence about the audited set, not as population-level rates for DeFi incidents.",
    ]
    return claims, summary_lines


def build_utility_breakdown(baseline_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    by_action: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "taxonomy_correct": 0, "baseline_correct": 0})
    for row in baseline_rows:
        action = row.get("gold_next_action", "") or "unknown"
        bucket = by_action[action]
        bucket["n"] += 1
        bucket["taxonomy_correct"] += int(to_bool(row.get("taxonomy_correct", "")))
        bucket["baseline_correct"] += int(to_bool(row.get("coarse_baseline_correct", "")))

    records: list[dict[str, Any]] = []
    for action, counts in sorted(by_action.items()):
        n = counts["n"]
        taxonomy_rate = counts["taxonomy_correct"] / n if n else 0.0
        baseline_rate = counts["baseline_correct"] / n if n else 0.0
        records.append(
            {
                "group": action,
                "n": n,
                "taxonomy_rate": taxonomy_rate,
                "baseline_rate": baseline_rate,
                "delta": taxonomy_rate - baseline_rate,
            }
        )

    total_n = len(baseline_rows)
    taxonomy_total = sum(1 for row in baseline_rows if to_bool(row.get("taxonomy_correct", "")))
    baseline_total = sum(1 for row in baseline_rows if to_bool(row.get("coarse_baseline_correct", "")))
    records.insert(
        0,
        {
            "group": "overall",
            "n": total_n,
            "taxonomy_rate": taxonomy_total / total_n if total_n else 0.0,
            "baseline_rate": baseline_total / total_n if total_n else 0.0,
            "delta": (taxonomy_total - baseline_total) / total_n if total_n else 0.0,
        },
    )
    return records


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def save_simple_bar_figure(path: Path, title: str, records: list[dict[str, Any]]) -> None:
    width = 1100
    height = 720
    margin_left = 140
    margin_right = 60
    margin_top = 110
    margin_bottom = 170
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    white = (255, 255, 255, 255)
    black = (30, 34, 39, 255)
    grey = (130, 138, 145, 255)
    light_grey = (230, 234, 238, 255)
    blue = (67, 115, 201, 255)
    orange = (227, 139, 55, 255)
    green = (53, 150, 102, 255)
    red = (196, 74, 74, 255)

    image = bytearray(white * width * height)

    def set_pixel(x: int, y: int, color: tuple[int, int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            offset = (y * width + x) * 4
            image[offset : offset + 4] = bytes(color)

    def fill_rect(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int]) -> None:
        xa, xb = sorted((max(0, x0), min(width, x1)))
        ya, yb = sorted((max(0, y0), min(height, y1)))
        for y in range(ya, yb):
            row_start = (y * width + xa) * 4
            row_end = (y * width + xb) * 4
            image[row_start:row_end] = bytes(color) * (xb - xa)

    def draw_line(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for tx in range(-(thickness // 2), thickness // 2 + 1):
                for ty in range(-(thickness // 2), thickness // 2 + 1):
                    set_pixel(x0 + tx, y0 + ty, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    glyphs = {
        " ": ["000", "000", "000", "000", "000"],
        "-": ["000", "000", "111", "000", "000"],
        ".": ["000", "000", "000", "000", "010"],
        "/": ["001", "001", "010", "100", "100"],
        ":": ["000", "010", "000", "010", "000"],
        "=": ["000", "111", "000", "111", "000"],
        "%": ["101", "001", "010", "100", "101"],
        "0": ["111", "101", "101", "101", "111"],
        "1": ["010", "110", "010", "010", "111"],
        "2": ["111", "001", "111", "100", "111"],
        "3": ["111", "001", "111", "001", "111"],
        "4": ["101", "101", "111", "001", "001"],
        "5": ["111", "100", "111", "001", "111"],
        "6": ["111", "100", "111", "101", "111"],
        "7": ["111", "001", "010", "010", "010"],
        "8": ["111", "101", "111", "101", "111"],
        "9": ["111", "101", "111", "001", "111"],
    }

    def draw_char(x: int, y: int, char: str, color: tuple[int, int, int, int], scale: int = 4) -> int:
        pattern = glyphs.get(char.upper())
        if pattern is None:
            return 4 * scale
        for row_idx, row in enumerate(pattern):
            for col_idx, bit in enumerate(row):
                if bit == "1":
                    fill_rect(
                        x + col_idx * scale,
                        y + row_idx * scale,
                        x + (col_idx + 1) * scale,
                        y + (row_idx + 1) * scale,
                        color,
                    )
        return 4 * scale

    def draw_text(x: int, y: int, text: str, color: tuple[int, int, int, int], scale: int = 4) -> None:
        cursor = x
        for char in text:
            cursor += draw_char(cursor, y, char, color, scale=scale)

    fill_rect(0, 0, width, height, white)
    fill_rect(margin_left, margin_top, margin_left + plot_w, margin_top + plot_h, (248, 249, 251, 255))

    for step in range(6):
        value = step / 5
        y = margin_top + int((1.0 - value) * plot_h)
        draw_line(margin_left, y, margin_left + plot_w, y, light_grey, thickness=1)
        draw_text(30, y - 8, f"{int(value * 100)}%", grey, scale=3)

    draw_line(margin_left, margin_top, margin_left, margin_top + plot_h, black, thickness=3)
    draw_line(margin_left, margin_top + plot_h, margin_left + plot_w, margin_top + plot_h, black, thickness=3)

    n_groups = len(records)
    gap = 22
    cluster_w = max(60, (plot_w - gap * (n_groups + 1)) // max(1, n_groups))
    bar_w = max(18, (cluster_w - 18) // 2)

    for idx, record in enumerate(records):
        cluster_x = margin_left + gap + idx * (cluster_w + gap)
        tax_h = int(record["taxonomy_rate"] * plot_h)
        base_h = int(record["baseline_rate"] * plot_h)
        tax_x0 = cluster_x + 6
        base_x0 = tax_x0 + bar_w + 6
        fill_rect(tax_x0, margin_top + plot_h - tax_h, tax_x0 + bar_w, margin_top + plot_h, blue)
        fill_rect(base_x0, margin_top + plot_h - base_h, base_x0 + bar_w, margin_top + plot_h, orange)
        delta_color = green if record["delta"] >= 0 else red
        delta_h = int(abs(record["delta"]) * plot_h)
        delta_x = cluster_x + cluster_w - 12
        baseline_y = margin_top + plot_h - tax_h
        if record["delta"] >= 0:
            fill_rect(delta_x, baseline_y - delta_h, delta_x + 8, baseline_y, delta_color)
        else:
            fill_rect(delta_x, baseline_y, delta_x + 8, baseline_y + delta_h, delta_color)
        draw_text(cluster_x, margin_top + plot_h + 24, record["group"][:10], black, scale=3)
        draw_text(cluster_x, margin_top + plot_h + 46, f"n={record['n']}", grey, scale=3)
        draw_text(cluster_x, margin_top + plot_h + 68, format_pct(record["delta"], 0), delta_color, scale=3)

    draw_text(35, 25, title[:28], black, scale=5)
    draw_text(35, 58, "taxonomy blue coarse orange", grey, scale=3)
    draw_text(35, 82, "delta bars show taxonomy minus baseline", grey, scale=3)

    raw = bytearray()
    for y in range(height):
        raw.append(0)
        start = y * width * 4
        raw.extend(image[start : start + width * 4])

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png.extend(_png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
    png.extend(_png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
    png.extend(_png_chunk(b"IEND", b""))
    path.write_bytes(bytes(png))


def maybe_build_research_seed(
    baseline_rows: list[dict[str, str]],
    metric_lookup: dict[str, dict[str, Any]],
    input_paths: dict[str, Path],
) -> dict[str, Any] | None:
    total = len(baseline_rows)
    taxonomy_correct = sum(1 for row in baseline_rows if to_bool(row.get("taxonomy_correct", "")))
    baseline_correct = sum(1 for row in baseline_rows if to_bool(row.get("coarse_baseline_correct", "")))
    improved_incidents = [
        row.get("incident", "")
        for row in baseline_rows
        if to_bool(row.get("taxonomy_correct", "")) and not to_bool(row.get("coarse_baseline_correct", ""))
    ]
    if total and taxonomy_correct - baseline_correct == 1 and len(improved_incidents) == 1:
        return {
            "title": "Taxonomy utility appears real but highly concentrated",
            "summary": "The taxonomy improves next-action accuracy by only one incident overall, with the gain concentrated in a single archive-blocked oracle-manipulation case. This suggests most current routing benefit may come from identifying blocker type rather than from broad family-level differentiation.",
            "seed_type": "negative_result",
            "trigger": "taxonomy accuracy 9/12 versus coarse baseline 8/12, with only one taxonomy-only success",
            "follow_up_questions": [
                "Would the utility gap disappear under a blocker-aware baseline that distinguishes archive failures from harness failures?",
                "Is taxonomy providing value only for selected mechanism and blocker combinations such as oracle manipulation with archive-state dependency?",
                "Would a larger incident set preserve or dilute the observed one-case edge?",
            ],
            "tags": ["taxonomy_utility", "baseline_design", "negative_result", "incident_routing"],
            "confidence": "medium",
            "evidence_paths": [
                str(input_paths["baseline_comparison"]),
                str(input_paths["uncertainty_summary"]),
            ],
        }
    return None


def main() -> int:
    try:
        task_dir = Path(__file__).resolve().parent
        safe_print("Resolving inputs...")
        input_paths = discover_input_paths(task_dir)
        for key, path in input_paths.items():
            safe_print(f"  {key}: {path}")

        manifest_rows = csv_read(input_paths["incident_audit_manifest"])
        consistency_rows = csv_read(input_paths["consistency_metric_audit"])
        uncertainty_rows = csv_read(input_paths["uncertainty_summary"])
        baseline_rows = csv_read(input_paths["baseline_comparison"])

        safe_print("Loaded rows:")
        safe_print(f"  incident manifest: {len(manifest_rows)}")
        safe_print(f"  consistency audit: {len(consistency_rows)}")
        safe_print(f"  uncertainty summary: {len(uncertainty_rows)}")
        safe_print(f"  baseline comparison: {len(baseline_rows)}")

        incident_table = build_incident_taxonomy_table(manifest_rows, consistency_rows)
        uncertainty_table, metric_lookup = build_uncertainty_table(
            uncertainty_rows, manifest_rows, consistency_rows, baseline_rows
        )
        claim_rows, claim_summary_lines = build_claim_discipline(metric_lookup, baseline_rows)
        utility_breakdown = build_utility_breakdown(baseline_rows)

        safe_print("Writing tables...")
        csv_write(
            task_dir / "table_incident_taxonomy_evidence.csv",
            incident_table,
            [
                "incident",
                "date",
                "chain",
                "taxonomy_label",
                "raw_attack_method",
                "strict_consistent",
                "lenient_consistent",
                "ambiguous_prior_language",
                "replay_evidence",
                "coarse_status",
                "replay_status",
                "verified",
                "blocker",
                "archive_failure_reconciled",
                "evidence_sources",
                "event_card_path",
                "test_path",
                "log_path",
            ],
        )
        csv_write(
            task_dir / "table_uncertainty_and_accounting.csv",
            uncertainty_table,
            [
                "metric_name",
                "family",
                "estimate_n_over_n",
                "point_estimate_pct",
                "ci95_pct",
                "ci_method",
                "source",
                "note",
            ],
        )
        csv_write(
            task_dir / "claim_discipline_summary.csv",
            claim_rows,
            ["claim_id", "classification", "claim", "supporting_metrics", "guardrail"],
        )
        (task_dir / "claim_discipline_summary.txt").write_text(
            "\n".join(claim_summary_lines) + "\n", encoding="utf-8"
        )

        safe_print("Rendering figure...")
        save_simple_bar_figure(
            task_dir / "figure_taxonomy_vs_baseline.png",
            "Taxonomy utility vs baseline",
            utility_breakdown,
        )

        total = len(baseline_rows)
        taxonomy_correct = sum(1 for row in baseline_rows if to_bool(row.get("taxonomy_correct", "")))
        baseline_correct = sum(1 for row in baseline_rows if to_bool(row.get("coarse_baseline_correct", "")))
        improved_incidents = [
            row.get("incident", "")
            for row in baseline_rows
            if to_bool(row.get("taxonomy_correct", "")) and not to_bool(row.get("coarse_baseline_correct", ""))
        ]
        degraded_incidents = [
            row.get("incident", "")
            for row in baseline_rows
            if not to_bool(row.get("taxonomy_correct", "")) and to_bool(row.get("coarse_baseline_correct", ""))
        ]
        taxonomy_counter = Counter(row.get("final_taxonomy_label", "") for row in baseline_rows)
        blocker_counter = Counter(row.get("blocker", "") or "none" for row in manifest_rows)

        results = {
            "task": "paper_ready_synthesis_tables_and_figures",
            "status": "ok",
            "project_root": str(task_dir.resolve()),
            "inputs": {key: str(path) for key, path in input_paths.items()},
            "outputs": {
                "table_incident_taxonomy_evidence": "table_incident_taxonomy_evidence.csv",
                "table_uncertainty_and_accounting": "table_uncertainty_and_accounting.csv",
                "figure_taxonomy_vs_baseline": "figure_taxonomy_vs_baseline.png",
                "claim_discipline_summary_csv": "claim_discipline_summary.csv",
                "claim_discipline_summary_txt": "claim_discipline_summary.txt",
                "results_summary_json": "results_summary.json",
                "results_json": "results.json",
            },
            "key_numbers": {
                "n_incidents": total,
                "taxonomy_action_accuracy_n": taxonomy_correct,
                "taxonomy_action_accuracy_rate": taxonomy_correct / total if total else None,
                "coarse_baseline_action_accuracy_n": baseline_correct,
                "coarse_baseline_action_accuracy_rate": baseline_correct / total if total else None,
                "taxonomy_minus_baseline_accuracy_delta": (taxonomy_correct - baseline_correct) / total if total else None,
                "taxonomy_only_successes": improved_incidents,
                "baseline_only_successes": degraded_incidents,
                "verified_replay_rate": metric_lookup.get("verified_replay_rate", {}).get("point_estimate"),
                "verified_replay_ci95": {
                    "low": metric_lookup.get("verified_replay_rate", {}).get("ci95_low"),
                    "high": metric_lookup.get("verified_replay_rate", {}).get("ci95_high"),
                },
                "implemented_replay_logic_rate": metric_lookup.get("implemented_replay_logic_rate", {}).get("point_estimate"),
                "implemented_replay_logic_ci95": {
                    "low": metric_lookup.get("implemented_replay_logic_rate", {}).get("ci95_low"),
                    "high": metric_lookup.get("implemented_replay_logic_rate", {}).get("ci95_high"),
                },
                "missing_test_rate": metric_lookup.get("missing_test_rate", {}).get("point_estimate"),
                "archive_blocked_rate": metric_lookup.get("archive_blocked_rate", {}).get("point_estimate"),
                "execution_failure_rate": metric_lookup.get("execution_failure_rate", {}).get("point_estimate"),
                "strict_prior_report_consistency_rate": metric_lookup.get("strict_prior_report_consistency_rate", {}).get("point_estimate"),
                "lenient_prior_report_consistency_rate": metric_lookup.get("lenient_prior_report_consistency_rate", {}).get("point_estimate"),
                "ambiguous_prior_report_language_rate": metric_lookup.get("ambiguous_prior_report_language_rate", {}).get("point_estimate"),
            },
            "taxonomy_distribution": dict(sorted(taxonomy_counter.items())),
            "blocker_distribution": dict(sorted(blocker_counter.items())),
            "utility_breakdown": utility_breakdown,
            "claim_discipline": claim_rows,
        }

        research_seed = maybe_build_research_seed(baseline_rows, metric_lookup, input_paths)
        if research_seed is not None:
            results["research_seed"] = research_seed
            json_write(task_dir / "research_seed.json", research_seed)

        json_write(task_dir / "results_summary.json", results)
        json_write(task_dir / "results.json", results)

        safe_print("Done.")
        return 0
    except Exception as exc:
        error_payload = {
            "task": "paper_ready_synthesis_tables_and_figures",
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            json_write(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())