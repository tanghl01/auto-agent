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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ORIG_PRINT = print
PRINT_ENABLED = True


def print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_exists(path: Path, label: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Missing required {label}: {path}")
    return path


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]
        return list(reader.fieldnames or []), rows


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: stringify(row.get(name)) for name in fieldnames})


def make_json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): make_json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [make_json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [make_json_safe(v) for v in value]
    return value


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(make_json_safe(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        text = f"{value:.6f}"
        text = text.rstrip("0").rstrip(".")
        return text if text else "0"
    return str(value)


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def parse_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def first_non_empty(*values: Any, default: str = "") -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return default


def sanitize_for_json_key(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text).strip("_").lower()


def find_ancestor_with_exp(start: Path) -> Path:
    for candidate in [start] + list(start.parents):
        if candidate.name.startswith("blockchain-local-replay-") and (candidate / "exp").exists():
            return candidate
    raise RuntimeError("Could not derive project root from __file__.")


def locate_report_path(project_root: Path) -> Path:
    candidates = [
        project_root.parent.parent / "blockchain-security/reports/27_replay_verification_results.md",
        project_root.parent / "blockchain-security/reports/27_replay_verification_results.md",
        Path("/home/biostar/work/projects/blockchain-security/reports/27_replay_verification_results.md"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "Could not locate 27_replay_verification_results.md in expected blockchain-security report locations."
    )


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def list_matching_columns(columns: list[str], prefixes: list[str]) -> list[str]:
    matches = [col for col in columns if any(col.startswith(prefix) for prefix in prefixes)]
    return sorted(matches)


def build_report_case_matrix(report_text: str) -> dict[str, dict[str, str]]:
    lines = report_text.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if line.strip().startswith("| Incident | Chain | Family |"):
            start = idx + 2
            break
    if start is None:
        return {}
    cases: dict[str, dict[str, str]] = {}
    for line in lines[start:]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            break
        parts = [part.strip() for part in stripped.strip("|").split("|")]
        if len(parts) < 7:
            continue
        incident = parts[0]
        cases[incident] = {
            "incident": incident,
            "chain": parts[1],
            "family": parts[2],
            "fork_block": parts[3],
            "test": parts[4].strip("`"),
            "status": parts[5].strip("`"),
            "blocker": parts[6].strip("`"),
        }
    return cases


def normalize_level_label(protocol_label: str) -> str:
    mapping = {
        "unsupported": "L1_metadata_only",
        "L2_harness_only": "L2_harness_only",
        "L3_replay_verified": "L3_replay_verified",
    }
    return mapping.get(protocol_label, protocol_label)


def evidence_level_from_row(row: dict[str, str]) -> tuple[str, str]:
    highest_protocol = first_non_empty(row.get("highest_supported_protocol"))
    if highest_protocol == "L3_replay_verified":
        return "L3", "verified_replay_evidence"
    if highest_protocol == "L2_harness_only":
        return "L2", "executed_but_not_verified"
    return "L1", "metadata_only_inventory"


def claim_scope_from_level(level: str) -> str:
    if level == "L3":
        return "confirmatory"
    if level == "L2":
        return "descriptive_implementation_only"
    return "descriptive_inventory_only"


def concise_evidence_limit(level: str, blocker: str, stop_reason_category: str) -> str:
    blocker_or_reason = first_non_empty(stop_reason_category, blocker, default="none")
    if level == "L3":
        return "Verified replay; eligible for confirmatory causal wording."
    if blocker_or_reason == "archive_state_unavailable":
        return "Archive history unavailable; implementation exists but replay confirmation is blocked by provider/state access."
    if blocker_or_reason in {"execution_divergence", "replay_assertion_or_execution_failure"}:
        return "Replay diverged before expected exploit effect; implementation evidence only."
    if blocker_or_reason == "replay_test_not_implemented":
        return "No replay harness implemented; metadata-only inventory evidence."
    return "Below replay verification; keep claims descriptive and evidence-bound."


def draw_png_fallback(
    path: Path,
    levels: list[str],
    counts: list[int],
    dropoffs: list[int],
    width: int = 1200,
    height: int = 720,
) -> None:
    background = (248, 247, 241, 255)
    axis = (40, 48, 63, 255)
    bar_colors = [
        (51, 107, 135, 255),
        (99, 143, 111, 255),
        (184, 96, 74, 255),
    ]
    accent = (189, 124, 46, 255)

    img = [[list(background) for _ in range(width)] for _ in range(height)]

    def set_px(x: int, y: int, color: tuple[int, int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            img[y][x] = list(color)

    def fill_rect(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int]) -> None:
        xa, xb = sorted((max(0, x0), min(width, x1)))
        ya, yb = sorted((max(0, y0), min(height, y1)))
        for y in range(ya, yb):
            row = img[y]
            for x in range(xa, xb):
                row[x] = list(color)

    def draw_line(x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            for oy in range(-(thickness // 2), thickness // 2 + 1):
                for ox in range(-(thickness // 2), thickness // 2 + 1):
                    set_px(x + ox, y + oy, color)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    digit_map = {
        "0": ("111", "101", "101", "101", "111"),
        "1": ("010", "110", "010", "010", "111"),
        "2": ("111", "001", "111", "100", "111"),
        "3": ("111", "001", "111", "001", "111"),
        "4": ("101", "101", "111", "001", "001"),
        "5": ("111", "100", "111", "001", "111"),
        "6": ("111", "100", "111", "101", "111"),
        "7": ("111", "001", "001", "001", "001"),
        "8": ("111", "101", "111", "101", "111"),
        "9": ("111", "101", "111", "001", "111"),
        "-": ("000", "000", "111", "000", "000"),
        "L": ("100", "100", "100", "100", "111"),
    }

    def draw_text(text: str, x: int, y: int, color: tuple[int, int, int, int], scale: int = 6, spacing: int = 2) -> None:
        cursor = x
        for char in text:
            pattern = digit_map.get(char.upper())
            if pattern is None:
                cursor += scale * 4
                continue
            for row_idx, row_bits in enumerate(pattern):
                for col_idx, bit in enumerate(row_bits):
                    if bit == "1":
                        fill_rect(
                            cursor + col_idx * scale,
                            y + row_idx * scale,
                            cursor + (col_idx + 1) * scale,
                            y + (row_idx + 1) * scale,
                            color,
                        )
            cursor += scale * 3 + spacing

    margin_left = 120
    margin_right = 90
    margin_top = 90
    margin_bottom = 120
    chart_height = height - margin_top - margin_bottom
    chart_width = width - margin_left - margin_right
    max_count = max(max(counts), 1)
    baseline_y = height - margin_bottom

    draw_line(margin_left, margin_top - 10, margin_left, baseline_y, axis, thickness=4)
    draw_line(margin_left, baseline_y, width - margin_right + 10, baseline_y, axis, thickness=4)

    bar_width = chart_width // (len(counts) * 2)
    gap = (chart_width - len(counts) * bar_width) // (len(counts) + 1)
    centers: list[tuple[int, int]] = []

    for idx, count in enumerate(counts):
        x0 = margin_left + gap + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((count / max_count) * (chart_height - 40))
        y0 = baseline_y - bar_h
        fill_rect(x0, y0, x1, baseline_y, bar_colors[idx % len(bar_colors)])
        fill_rect(x0, y0 - 8, x1, y0, axis)
        centers.append(((x0 + x1) // 2, y0))
        draw_text(levels[idx], x0 + max(4, bar_width // 4 - 10), baseline_y + 20, axis, scale=5)
        draw_text(str(count), x0 + max(4, bar_width // 4 - 6), max(12, y0 - 42), axis, scale=6)

    for idx, drop in enumerate(dropoffs):
        x_start, y_start = centers[idx]
        x_end, y_end = centers[idx + 1]
        mid_y = min(y_start, y_end) - 60
        draw_line(x_start, y_start - 20, x_start, mid_y, accent, thickness=4)
        draw_line(x_start, mid_y, x_end, mid_y, accent, thickness=4)
        draw_line(x_end, mid_y, x_end, y_end - 20, accent, thickness=4)
        draw_line(x_end - 12, y_end - 34, x_end, y_end - 20, accent, thickness=4)
        draw_line(x_end + 12, y_end - 34, x_end, y_end - 20, accent, thickness=4)
        label = f"-{drop}"
        draw_text(label, (x_start + x_end) // 2 - 20, mid_y - 36, accent, scale=5)

    raw = bytearray()
    for row in img:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = bytearray()
    png.extend(b"\x89PNG\r\n\x1a\n")
    png.extend(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
    png.extend(chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
    png.extend(chunk(b"IEND", b""))
    path.write_bytes(bytes(png))


def render_figure(path: Path, levels: list[str], counts: list[int], dropoffs: list[int]) -> str:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(9.5, 5.2), constrained_layout=True)
        colors = ["#336b87", "#638f6f", "#b8604a"]
        x = list(range(len(levels)))
        bars = ax.bar(x, counts, color=colors, width=0.58)
        ax.set_xticks(x, levels)
        ax.set_ylabel("Supported case count")
        ax.set_title("Evidence Ladder: Supported Cases And Replay Drop-Offs")
        ax.set_ylim(0, max(counts) + 1.2)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", linestyle="--", alpha=0.25)

        for bar, count in zip(bars, counts):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + 0.08,
                str(count),
                ha="center",
                va="bottom",
                fontsize=10,
                fontweight="bold",
            )

        for idx, drop in enumerate(dropoffs):
            x0 = x[idx]
            x1 = x[idx + 1]
            y = max(counts[idx], counts[idx + 1]) + 0.55
            ax.annotate(
                "",
                xy=(x1, counts[idx + 1] + 0.18),
                xytext=(x0, counts[idx] + 0.18),
                arrowprops=dict(arrowstyle="->", lw=1.8, color="#bd7c2e"),
            )
            ax.text((x0 + x1) / 2.0, y, f"-{drop}", ha="center", va="bottom", color="#bd7c2e", fontsize=10)

        fig.savefig(path, dpi=180)
        plt.close(fig)
        return "matplotlib"
    except Exception:
        draw_png_fallback(path, levels, counts, dropoffs)
        return "png_fallback"


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = find_ancestor_with_exp(task_dir)
    exp_root = require_exists(project_root / "exp", "exp directory")
    task01_dir = require_exists(exp_root / "revrun_20260514_122352_r01_task_01", "task_01 remediation directory")
    task02_dir = require_exists(exp_root / "revrun_20260514_122352_r01_task_02", "task_02 remediation directory")
    report_path = locate_report_path(project_root)

    outputs = {
        "table_corpus_audit_csv": task_dir / "table_corpus_audit.csv",
        "figure_evidence_ladder_png": task_dir / "figure_evidence_ladder.png",
        "table_three_case_contrast_csv": task_dir / "table_three_case_contrast.csv",
        "revision_summary_json": task_dir / "revision_summary.json",
        "results_json": task_dir / "results.json",
        "research_seed_json": task_dir / "research_seed.json",
    }

    safe_print("Loading inputs...")
    per_fields, per_rows = read_csv_rows(require_exists(task01_dir / "per_incident_evidence_table.csv", "per_incident table"))
    transition_fields, transition_rows = read_csv_rows(
        require_exists(task02_dir / "evidence_ladder_transition_table.csv", "transition table")
    )
    contrast_fields, contrast_rows = read_csv_rows(require_exists(task01_dir / "three_case_contrast_table.csv", "contrast table"))
    drift_fields, drift_rows = read_csv_rows(require_exists(task01_dir / "infrastructure_drift_note.csv", "drift note"))
    blocker_fields, blocker_rows = read_csv_rows(require_exists(task02_dir / "blocker_ceiling_summary.csv", "blocker summary"))
    baseline_metrics = load_json(require_exists(task02_dir / "evidence_ladder_baseline_metrics.json", "baseline metrics"))
    guardrails = load_json(require_exists(task02_dir / "descriptive_claim_guardrails.json", "claim guardrails"))
    report_text = require_exists(report_path, "report 27").read_text(encoding="utf-8")
    report_cases = build_report_case_matrix(report_text)

    schema_snapshot = {
        "per_incident_evidence_table_csv": per_fields,
        "evidence_ladder_transition_table_csv": transition_fields,
        "three_case_contrast_table_csv": contrast_fields,
        "infrastructure_drift_note_csv": drift_fields,
        "blocker_ceiling_summary_csv": blocker_fields,
        "baseline_metric_prefix_columns": {
            "risk_at_cov": list_matching_columns(transition_fields + per_fields, ["risk_at_cov_"]),
            "coverage": list_matching_columns(transition_fields + per_fields, ["coverage_"]),
            "threshold": list_matching_columns(transition_fields + per_fields, ["threshold_"]),
            "delta": list_matching_columns(transition_fields + per_fields, ["delta_"]),
        },
    }

    per_by_slug = {row.get("slug", ""): row for row in per_rows}
    transition_by_slug = {row.get("slug", ""): row for row in transition_rows}
    contrast_by_slug = {row.get("slug", ""): row for row in contrast_rows}
    drift_by_incident = {row.get("incident", ""): row for row in drift_rows}

    safe_print("Assembling 12-case paper table...")
    table_rows: list[dict[str, Any]] = []
    corpus_distribution_counts = {"L1": 0, "L2": 0, "L3": 0}
    supported_ladder_counts = {"L1": 0, "L2": 0, "L3": 0}
    claim_scope_counts = {"confirmatory": 0, "descriptive_implementation_only": 0, "descriptive_inventory_only": 0}
    implemented_incidents: list[str] = []
    verified_incidents: list[str] = []
    stable_verified_evidence: list[str] = []
    infrastructure_limited_cases: list[str] = []
    divergence_limited_cases: list[str] = []
    missing_harness_cases: list[str] = []
    downward_reclassified_cases: list[str] = []

    for transition_row in sorted(transition_rows, key=lambda row: row.get("incident_name", "")):
        slug = transition_row.get("slug", "")
        incident = transition_row.get("incident_name", "")
        per_row = per_by_slug.get(slug, {})
        contrast_row = contrast_by_slug.get(slug, {})
        drift_row = drift_by_incident.get(incident, {})
        report_case = report_cases.get(incident, {})
        evidence_level, evidence_label = evidence_level_from_row(transition_row)
        corpus_distribution_counts[evidence_level] += 1
        claim_scope = claim_scope_from_level(evidence_level)
        claim_scope_counts[claim_scope] += 1
        if transition_row.get("metadata_only_status") == "supported":
            supported_ladder_counts["L1"] += 1
        if transition_row.get("harness_only_status") == "supported":
            supported_ladder_counts["L2"] += 1
        if transition_row.get("replay_backed_status") == "supported":
            supported_ladder_counts["L3"] += 1

        highest_protocol = first_non_empty(transition_row.get("highest_supported_protocol"))
        next_blocker = first_non_empty(
            transition_row.get("next_level_blocker"),
            per_row.get("blocker"),
            per_row.get("report_blocker"),
            default="none",
        )
        stop_reason_category = first_non_empty(
            per_row.get("first_stop_reason_category"),
            contrast_row.get("current_stop_reason_category"),
            default="none",
        )
        if parse_bool(transition_row.get("reclassified_downward_by_replay")):
            downward_reclassified_cases.append(incident)
        if evidence_level in {"L2", "L3"}:
            implemented_incidents.append(incident)
        if evidence_level == "L3":
            verified_incidents.append(incident)
            stable_verified_evidence.append(incident)
        elif next_blocker == "archive_state_unavailable" or stop_reason_category == "archive_state_unavailable":
            infrastructure_limited_cases.append(incident)
        elif next_blocker == "replay_assertion_or_execution_failure" or stop_reason_category == "execution_divergence":
            divergence_limited_cases.append(incident)
        elif next_blocker == "replay_test_not_implemented":
            missing_harness_cases.append(incident)

        log_excerpt = first_non_empty(per_row.get("log_excerpt"), contrast_row.get("log_excerpt"))
        if len(log_excerpt) > 180:
            log_excerpt = log_excerpt[:177] + "..."
        report_status_match = (
            report_case.get("status", "").strip() == first_non_empty(per_row.get("status"), transition_row.get("source_status")).strip()
            if report_case
            else False
        )
        report_blocker_match = (
            report_case.get("blocker", "").strip() == first_non_empty(per_row.get("blocker"), transition_row.get("source_blocker")).strip()
            if report_case
            else False
        )

        table_rows.append(
            {
                "case_id": transition_row.get("case_id", ""),
                "incident": incident,
                "slug": slug,
                "chain": first_non_empty(transition_row.get("chain"), per_row.get("chain"), report_case.get("chain")),
                "attack_family": first_non_empty(
                    transition_row.get("attack_family"),
                    per_row.get("attack_family"),
                    report_case.get("family"),
                ),
                "loss_usd": per_row.get("loss_usd", ""),
                "fork_block": first_non_empty(per_row.get("fork_block"), report_case.get("fork_block")),
                "replay_test": first_non_empty(per_row.get("replay_test"), report_case.get("test")),
                "status": first_non_empty(per_row.get("status"), transition_row.get("source_status"), report_case.get("status")),
                "verified": first_non_empty(per_row.get("verified"), transition_row.get("verified")),
                "evidence_level": evidence_level,
                "evidence_label": evidence_label,
                "highest_supported_protocol": highest_protocol,
                "metadata_only_status": transition_row.get("metadata_only_status", ""),
                "harness_only_status": transition_row.get("harness_only_status", ""),
                "replay_backed_status": transition_row.get("replay_backed_status", ""),
                "reclassified_downward_by_replay": transition_row.get("reclassified_downward_by_replay", ""),
                "next_level_blocker": next_blocker,
                "next_level_blocker_class": transition_row.get("next_level_blocker_class", ""),
                "first_stop_reason_category": stop_reason_category,
                "first_stop_reason": first_non_empty(
                    per_row.get("first_stop_reason"),
                    contrast_row.get("current_stop_reason"),
                    default="not_applicable",
                ),
                "claim_scope": claim_scope,
                "evidence_limit_statement": concise_evidence_limit(evidence_level, next_blocker, stop_reason_category),
                "contrast_interpretation": contrast_row.get("contrast_interpretation", ""),
                "provider_or_historical_state_shift": contrast_row.get("provider_or_historical_state_shift", ""),
                "prior_local_failure_category": first_non_empty(
                    per_row.get("prior_local_failure_category"),
                    contrast_row.get("prior_local_failure_category"),
                    drift_row.get("prior_local_failure_category"),
                ),
                "current_assigned_evidentiary_ceiling": drift_row.get("current_assigned_evidentiary_ceiling", ""),
                "report_status_match": report_status_match,
                "report_blocker_match": report_blocker_match,
                "report_label_wording_consistent": report_status_match and report_blocker_match,
                "log_excerpt": log_excerpt,
            }
        )

    denominator = len(table_rows)
    if denominator != 12:
        raise RuntimeError(f"Expected 12 cases in final table, found {denominator}.")

    expected_levels = baseline_metrics.get("metrics", {}).get("levels", {})
    baseline_l1 = parse_int(expected_levels.get("L1_metadata_only", {}).get("supported_count")) or 0
    baseline_l2 = parse_int(expected_levels.get("L2_harness_only", {}).get("supported_count")) or 0
    baseline_l3 = parse_int(expected_levels.get("L3_archive_backed_replay", {}).get("supported_count")) or 0
    derived_counts = [supported_ladder_counts["L1"], supported_ladder_counts["L2"], supported_ladder_counts["L3"]]
    expected_counts = [baseline_l1, baseline_l2, baseline_l3]
    if derived_counts != expected_counts:
        raise RuntimeError(f"Figure/table count mismatch. Derived {derived_counts}, baseline {expected_counts}.")

    safe_print("Writing paper tables...")
    table_fieldnames = [
        "case_id",
        "incident",
        "slug",
        "chain",
        "attack_family",
        "loss_usd",
        "fork_block",
        "replay_test",
        "status",
        "verified",
        "evidence_level",
        "evidence_label",
        "highest_supported_protocol",
        "metadata_only_status",
        "harness_only_status",
        "replay_backed_status",
        "reclassified_downward_by_replay",
        "next_level_blocker",
        "next_level_blocker_class",
        "first_stop_reason_category",
        "first_stop_reason",
        "claim_scope",
        "evidence_limit_statement",
        "contrast_interpretation",
        "provider_or_historical_state_shift",
        "prior_local_failure_category",
        "current_assigned_evidentiary_ceiling",
        "report_status_match",
        "report_blocker_match",
        "report_label_wording_consistent",
        "log_excerpt",
    ]
    write_csv_rows(outputs["table_corpus_audit_csv"], table_rows, table_fieldnames)

    wanted_incidents = {"Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"}
    contrast_output_rows: list[dict[str, Any]] = []
    for row in table_rows:
        if row["incident"] in wanted_incidents:
            contrast_output_rows.append(
                {
                    "incident": row["incident"],
                    "chain": row["chain"],
                    "evidence_level": row["evidence_level"],
                    "status": row["status"],
                    "next_level_blocker": row["next_level_blocker"],
                    "next_level_blocker_class": row["next_level_blocker_class"],
                    "first_stop_reason_category": row["first_stop_reason_category"],
                    "claim_scope": row["claim_scope"],
                    "contrast_interpretation": row["contrast_interpretation"],
                    "evidence_limit_statement": row["evidence_limit_statement"],
                    "log_excerpt": row["log_excerpt"],
                }
            )
    contrast_output_rows.sort(key=lambda row: ["Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"].index(row["incident"]))
    write_csv_rows(
        outputs["table_three_case_contrast_csv"],
        contrast_output_rows,
        [
            "incident",
            "chain",
            "evidence_level",
            "status",
            "next_level_blocker",
            "next_level_blocker_class",
            "first_stop_reason_category",
            "claim_scope",
            "contrast_interpretation",
            "evidence_limit_statement",
            "log_excerpt",
        ],
    )

    safe_print("Rendering evidence figure...")
    figure_backend = render_figure(
        outputs["figure_evidence_ladder_png"],
        ["L1", "L2", "L3"],
        derived_counts,
        [derived_counts[0] - derived_counts[1], derived_counts[1] - derived_counts[2]],
    )

    confirmatory_claim = None
    for claim in guardrails.get("confirmatory_claims", []):
        if claim.get("claim_id") == "l3_replay_supported_incidents":
            confirmatory_claim = claim
            break

    descriptive_claim = None
    for claim in guardrails.get("descriptive_claims", []):
        if claim.get("claim_id") == "baseline_gap_summary":
            descriptive_claim = claim
            break

    blocker_summary = {}
    for row in blocker_rows:
        blocker_summary[row.get("blocker", "unknown")] = {
            "blocker_class": row.get("blocker_class", ""),
            "incident_count": parse_int(row.get("incident_count")) or 0,
            "incident_proportion": parse_float(row.get("incident_proportion")) or 0.0,
            "incident_names": row.get("incident_names", ""),
            "counterfactual_note": row.get("counterfactual_note", ""),
        }

    revision_summary = {
        "generated_at": utc_now(),
        "inputs": {
            "per_incident_evidence_table_csv": str(task01_dir / "per_incident_evidence_table.csv"),
            "three_case_contrast_table_csv": str(task01_dir / "three_case_contrast_table.csv"),
            "infrastructure_drift_note_csv": str(task01_dir / "infrastructure_drift_note.csv"),
            "evidence_ladder_transition_table_csv": str(task02_dir / "evidence_ladder_transition_table.csv"),
            "blocker_ceiling_summary_csv": str(task02_dir / "blocker_ceiling_summary.csv"),
            "baseline_metrics_json": str(task02_dir / "evidence_ladder_baseline_metrics.json"),
            "descriptive_claim_guardrails_json": str(task02_dir / "descriptive_claim_guardrails.json"),
            "report_27_md": str(report_path),
        },
        "outputs": {key: str(path) for key, path in outputs.items() if key != "research_seed_json"},
        "key_metrics": {
            "denominator_incidents": denominator,
            "implemented_incident_count": len(implemented_incidents),
            "verified_replay_count": len(verified_incidents),
            "corpus_distribution_counts": corpus_distribution_counts,
            "supported_ladder_counts": supported_ladder_counts,
            "claim_scope_counts": claim_scope_counts,
            "downward_reclassified_count": len(downward_reclassified_cases),
            "stable_verified_count": len(stable_verified_evidence),
            "infrastructure_limited_count": len(infrastructure_limited_cases),
            "divergence_limited_count": len(divergence_limited_cases),
            "missing_harness_count": len(missing_harness_cases),
        },
        "figure_validation": {
            "baseline_expected_counts": {"L1": baseline_l1, "L2": baseline_l2, "L3": baseline_l3},
            "derived_supported_counts_from_transition_table": supported_ladder_counts,
            "matches_baseline_metrics_json": True,
            "figure_backend": figure_backend,
        },
        "evidentiary_limits": {
            "stable_verified_evidence": stable_verified_evidence,
            "infrastructure_limited_cases": infrastructure_limited_cases,
            "divergence_limited_cases": divergence_limited_cases,
            "missing_harness_cases": missing_harness_cases,
            "downward_reclassified_cases": downward_reclassified_cases,
        },
        "narrowed_claim_text_anchors": {
            "confirmatory_anchor": {
                "claim_id": confirmatory_claim.get("claim_id") if confirmatory_claim else "l3_replay_supported_incidents",
                "text": (
                    confirmatory_claim.get("statement")
                    if confirmatory_claim
                    else "Only archive-backed replay verified incidents should support confirmatory causal claims."
                ),
                "supported_incidents": stable_verified_evidence,
            },
            "descriptive_anchor": {
                "claim_id": descriptive_claim.get("claim_id") if descriptive_claim else "baseline_gap_summary",
                "text": (
                    descriptive_claim.get("statement")
                    if descriptive_claim
                    else "Stopping at metadata-only or harness-only evidence would materially overstate supported incidents relative to replay-backed evidence."
                ),
                "supported_counts": {"L1": baseline_l1, "L2": baseline_l2, "L3": baseline_l3},
            },
        },
        "blocker_summary": blocker_summary,
        "schema_snapshot": schema_snapshot,
    }
    write_json(outputs["revision_summary_json"], revision_summary)

    research_seed = None
    for row in drift_rows:
        note = row.get("note", "")
        incident = row.get("incident", "")
        current_ceiling = row.get("current_assigned_evidentiary_ceiling", "")
        if "rose from config-blocked to verified replay evidence" in note.lower() or (
            incident == "Euler Finance" and current_ceiling == "L3"
        ):
            research_seed = {
                "title": "Replay infrastructure assumptions can invert within one study pipeline",
                "summary": (
                    "Euler Finance is presently replay-verified, even though prior local planning artifacts treated the case as "
                    "configuration-blocked. That inversion matters because infrastructure assumptions alone can change whether an "
                    "incident supports confirmatory replay claims."
                ),
                "seed_type": "contradiction",
                "trigger": note or "A previously assumed configuration ceiling no longer matches the observed replay outcome.",
                "follow_up_questions": [
                    "How frequently do provider or archive-state assumptions drift between planning and replay execution windows?",
                    "Should replay studies version RPC-provider audits alongside incident evidence tables?",
                    "Can evidence ladders be made reproducible only when provider-state availability is archived as a first-class artifact?",
                ],
                "tags": ["blockchain-security", "defi-replay", "infrastructure-drift", "evidence-ladder"],
                "confidence": 0.9,
                "evidence_paths": [
                    str(task01_dir / "infrastructure_drift_note.csv"),
                    str(task01_dir / "per_incident_evidence_table.csv"),
                    str(report_path),
                ],
            }
            write_json(outputs["research_seed_json"], research_seed)
            break

    results = {
        "status": "ok",
        "generated_at": utc_now(),
        "task": "paper_ready_synthesis_tables_and_figures",
        "inputs": revision_summary["inputs"],
        "outputs": {key: str(path) for key, path in outputs.items() if path.exists()},
        "metrics": revision_summary["key_metrics"],
        "figure_validation": revision_summary["figure_validation"],
        "evidentiary_limits": revision_summary["evidentiary_limits"],
        "schema_snapshot": schema_snapshot,
        "research_seed": research_seed,
    }
    write_json(outputs["results_json"], results)
    safe_print("Completed synthesis package.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        raise