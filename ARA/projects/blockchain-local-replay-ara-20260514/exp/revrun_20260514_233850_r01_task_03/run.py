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
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


FONT_5X7 = {
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "00100", "00100"],
    ",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    ";": ["00000", "00100", "00100", "00000", "00100", "00100", "01000"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "/": ["00001", "00010", "00100", "01000", "10000", "00000", "00000"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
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
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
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


class Canvas:
    def __init__(self, width: int, height: int, bg: tuple[int, int, int] = (255, 255, 255)) -> None:
        self.width = width
        self.height = height
        self.pixels = [[list(bg) for _ in range(width)] for _ in range(height)]

    def set_pixel(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = [int(color[0]), int(color[1]), int(color[2])]

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        for yy in range(y0, y1):
            row = self.pixels[yy]
            for xx in range(x0, x1):
                row[xx] = [int(color[0]), int(color[1]), int(color[2])]

    def draw_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int], thickness: int = 1) -> None:
        for t in range(thickness):
            self.fill_rect(x + t, y + t, w - 2 * t, 1, color)
            self.fill_rect(x + t, y + h - 1 - t, w - 2 * t, 1, color)
            self.fill_rect(x + t, y + t, 1, h - 2 * t, color)
            self.fill_rect(x + w - 1 - t, y + t, 1, h - 2 * t, color)

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.fill_rect(x0 - thickness // 2, y0 - thickness // 2, thickness, thickness, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def draw_circle(self, cx: int, cy: int, r: int, color: tuple[int, int, int], fill: bool = True) -> None:
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                d = (x - cx) * (x - cx) + (y - cy) * (y - cy)
                if fill:
                    if d <= r * r:
                        self.set_pixel(x, y, color)
                elif r * r - r <= d <= r * r + r:
                    self.set_pixel(x, y, color)

    def draw_char(self, x: int, y: int, ch: str, color: tuple[int, int, int], scale: int = 1) -> int:
        pattern = FONT_5X7.get(ch.upper(), FONT_5X7[" "])
        for yy, row in enumerate(pattern):
            for xx, bit in enumerate(row):
                if bit == "1":
                    self.fill_rect(x + xx * scale, y + yy * scale, scale, scale, color)
        return 6 * scale

    def draw_text(self, x: int, y: int, text: str, color: tuple[int, int, int], scale: int = 1) -> None:
        cursor = x
        for ch in text:
            cursor += self.draw_char(cursor, y, ch, color, scale)

    def save_png(self, path: Path) -> None:
        raw = bytearray()
        for row in self.pixels:
            raw.append(0)
            for px in row:
                raw.extend(bytes(px))

        def chunk(tag: bytes, data: bytes) -> bytes:
            return (
                struct.pack("!I", len(data))
                + tag
                + data
                + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        png = bytearray()
        png.extend(b"\x89PNG\r\n\x1a\n")
        png.extend(chunk(b"IHDR", struct.pack("!IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)))
        png.extend(chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
        png.extend(chunk(b"IEND", b""))
        path.write_bytes(png)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def as_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def slug_to_short(slug: str) -> str:
    mapping = {
        "euler-finance": "Euler",
        "bonqdao-and-allianceblock": "BonqDAO",
        "lendf-me": "Lendf.Me",
    }
    return mapping.get(slug, slug.replace("-", " ").title())


def wrap_text(text: str, max_chars: int) -> list[str]:
    words = str(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = current + " " + word
        if len(candidate) <= max_chars:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def level_rank(value: str) -> int:
    if str(value).startswith("L1"):
        return 1
    if str(value).startswith("L2"):
        return 2
    if str(value).startswith("L3"):
        return 3
    return 0


def build_full_corpus_table(
    corpus_rows: list[dict[str, str]],
    failure_rows: list[dict[str, str]],
    inconsistency_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    failure_by_slug = {row["incident_slug"]: row for row in failure_rows}
    incident_issue_counts = Counter(
        row["incident_slug"] for row in inconsistency_rows if str(row.get("incident_slug", "")).strip()
    )
    artifact_issue_count = sum(
        1 for row in inconsistency_rows if str(row.get("scope", "")).strip().lower() == "artifact"
    )
    full_rows: list[dict[str, Any]] = []
    for row in corpus_rows:
        failure = failure_by_slug.get(row["incident_slug"], {})
        out = dict(row)
        out["claim_scope"] = failure.get("claim_scope", "")
        out["signature_label"] = failure.get("signature_label", "")
        out["status_group"] = failure.get("status_group", "")
        out["provider_sensitive"] = failure.get("provider_sensitive", "")
        out["execution_divergence"] = failure.get("execution_divergence", "")
        out["failure_signature"] = failure.get("failure_signature", "")
        out["primary_evidence_excerpt"] = failure.get("primary_evidence_excerpt", "")
        out["incident_inconsistency_count"] = incident_issue_counts.get(row["incident_slug"], 0)
        out["artifact_level_inconsistency_count"] = artifact_issue_count
        full_rows.append(out)
    full_rows.sort(key=lambda item: (item["chain"], item["incident"]))
    return full_rows


def build_claim_discipline_table(
    corpus_rows: list[dict[str, str]],
    contrast_rows: list[dict[str, str]],
    inconsistency_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    total_incidents = len(corpus_rows)
    verified_count = sum(1 for row in corpus_rows if as_bool(row.get("verified_flag", "")))
    no_test_count = sum(1 for row in corpus_rows if row.get("final_replay_status") == "no_test")
    failed_count = sum(1 for row in corpus_rows if row.get("final_replay_status") == "failed")
    provider_sensitive_count = sum(1 for row in contrast_rows if as_bool(row.get("provider_sensitive", "")))
    execution_divergence_count = sum(1 for row in contrast_rows if as_bool(row.get("execution_divergence", "")))
    artifact_issues = [row for row in inconsistency_rows if row.get("scope") == "artifact"]
    issue_types = Counter(row.get("issue_type", "") for row in inconsistency_rows)

    rows = [
        {
            "claim_family": "Confirmatory findings",
            "supported_incident_count": verified_count,
            "corpus_share": f"{verified_count}/{total_incidents}",
            "evidence_rule": "Only incidents with verified historical replay are framed as confirmatory.",
            "supported_language": "At least one historical incident is directly replay-confirmed end-to-end.",
            "excluded_language": "General claims that all replayable incidents reproduce identically are not supported.",
            "reviewer_concern_addressed": "Narrows the paper claim to directly verified replay evidence.",
        },
        {
            "claim_family": "Descriptive findings: provider-sensitive",
            "supported_incident_count": provider_sensitive_count,
            "corpus_share": f"{provider_sensitive_count}/{total_incidents}",
            "evidence_rule": "Provider-side archive-state failures remain descriptive because they depend on RPC history availability.",
            "supported_language": "Some executable cases fail due to provider archive-state gaps rather than disproven incident narratives.",
            "excluded_language": "These failures should not be claimed as replay invalidations or exploit non-existence.",
            "reviewer_concern_addressed": "Separates uncertainty caused by infrastructure availability from security conclusions.",
        },
        {
            "claim_family": "Descriptive findings: execution-divergence",
            "supported_incident_count": execution_divergence_count,
            "corpus_share": f"{execution_divergence_count}/{total_incidents}",
            "evidence_rule": "Execution-divergence replays are treated as descriptive until logic/assertion mismatches are resolved.",
            "supported_language": "Some cases are executable but diverge under current harness assumptions, limiting inference to descriptive failure signatures.",
            "excluded_language": "These cases do not justify confirmatory causal claims.",
            "reviewer_concern_addressed": "Shows where replay logic uncertainty constrains interpretation.",
        },
        {
            "claim_family": "Corpus accounting discipline",
            "supported_incident_count": total_incidents,
            "corpus_share": f"{total_incidents}/{total_incidents}",
            "evidence_rule": "All incident-level tables are anchored to the 12-incident audited corpus, not external denominator groups.",
            "supported_language": f"The repaired synthesis accounts for a fixed {total_incidents}-incident corpus with {len(artifact_issues)} artifact-level inconsistency flags documented separately.",
            "excluded_language": "Counts from 20-group counterfactual artifacts are not reused as corpus-level frequencies.",
            "reviewer_concern_addressed": "Repairs denominator mismatch and keeps cross-artifact uncertainty explicit.",
        },
        {
            "claim_family": "Coverage summary",
            "supported_incident_count": no_test_count + failed_count + verified_count,
            "corpus_share": f"{verified_count} verified / {failed_count} failed / {no_test_count} no-test",
            "evidence_rule": "Evidence levels are reported as observed replay outcomes plus explicit ceilings on stronger claims.",
            "supported_language": "The corpus contains one confirmatory replay, two executable-but-unverified cases, and nine narrative-only cases awaiting harness support.",
            "excluded_language": "Absence of replay harnesses is not interpreted as evidence against the incidents.",
            "reviewer_concern_addressed": "Makes missingness and evidentiary ceilings visible instead of collapsing them into a single failure category.",
        },
    ]

    if issue_types:
        rows.append(
            {
                "claim_family": "Inconsistency audit",
                "supported_incident_count": len(inconsistency_rows),
                "corpus_share": ", ".join(f"{k}={v}" for k, v in sorted(issue_types.items())),
                "evidence_rule": "Cross-artifact discrepancies remain in the record and motivate narrower claims.",
                "supported_language": "The synthesis preserves denominator and blocker mismatches as audit findings rather than smoothing them away.",
                "excluded_language": "No claim assumes previous blocker matrices were corpus-calibrated.",
                "reviewer_concern_addressed": "Demonstrates explicit uncertainty accounting.",
            }
        )
    return rows


def draw_evidence_ladder(path: Path, contrast_rows: list[dict[str, str]]) -> None:
    contrast_rows = sorted(contrast_rows, key=lambda row: row["incident"])
    canvas = Canvas(1200, 760, (250, 248, 243))
    ink = (40, 40, 40)
    grid = (210, 204, 196)
    accent_verified = (51, 120, 78)
    accent_provider = (56, 109, 154)
    accent_divergence = (180, 92, 65)
    muted = (185, 178, 170)

    canvas.draw_text(40, 24, "EVIDENCE PROGRESSION FOR THREE REVIEWER-CRITICAL CASES", ink, 3)
    canvas.draw_text(40, 58, "Observed replay status is separated from the strongest defensible claim.", (90, 90, 90), 2)

    ladder_top = 180
    step_h = 120
    step_w = 220
    base_y = ladder_top + 3 * step_h
    x_positions = [100, 490, 880]
    labels = [("L3", "REPLAYED / CONFIRMATORY"), ("L2", "EXECUTABLE / DESCRIPTIVE"), ("L1", "NARRATIVE ONLY")]
    for idx, (lvl, lab) in enumerate(labels):
        y = ladder_top + idx * step_h
        canvas.fill_rect(40, y, 50, step_h - 8, (236, 233, 227))
        canvas.draw_rect(40, y, 50, step_h - 8, grid, 2)
        canvas.draw_text(50, y + 24, lvl, ink, 3)
        canvas.draw_text(100, y + 42, lab, (100, 100, 100), 2)
        canvas.draw_line(92, y + step_h - 4, 1150, y + step_h - 4, grid, 1)

    for x, row in zip(x_positions, contrast_rows):
        observed = level_rank(row.get("final_evidence_level", ""))
        ceiling = level_rank(row.get("inferred_evidentiary_ceiling", ""))
        claim_scope = row.get("claim_scope", "")
        if claim_scope == "confirmatory":
            accent = accent_verified
        elif as_bool(row.get("provider_sensitive", "")):
            accent = accent_provider
        else:
            accent = accent_divergence

        canvas.draw_text(x - 20, 110, slug_to_short(row["incident_slug"]).upper(), ink, 3)
        canvas.draw_text(x - 40, 140, row.get("chain", "").upper(), (100, 100, 100), 2)

        for level in [3, 2, 1]:
            y = ladder_top + (3 - level) * step_h + 14
            fill = accent if level <= observed else (244, 241, 236)
            border = accent if level <= observed else muted
            canvas.fill_rect(x, y, step_w, step_h - 28, fill)
            canvas.draw_rect(x, y, step_w, step_h - 28, border, 3 if level == observed else 2)
            label = f"L{level}"
            desc = "CONFIRM" if level == 3 else ("EXECUTE" if level == 2 else "NARRATIVE")
            canvas.draw_text(x + 16, y + 18, label, (255, 255, 255) if level <= observed else ink, 3)
            canvas.draw_text(x + 16, y + 54, desc, (255, 255, 255) if level <= observed else (110, 110, 110), 2)

        ceiling_y = ladder_top + (3 - max(1, ceiling)) * step_h + 6
        canvas.draw_line(x + step_w + 18, ladder_top + 6, x + step_w + 18, base_y - 6, muted, 2)
        canvas.draw_line(x + step_w + 8, ceiling_y, x + step_w + 28, ceiling_y, accent, 4)
        canvas.draw_text(x + step_w + 38, ceiling_y - 10, "CLAIM CEILING", accent, 2)

        notes = []
        notes.append(f"STATUS {row.get('final_replay_status', '').upper()}")
        notes.append(f"SCOPE {claim_scope.replace('_', ' ').upper()}")
        locus = row.get("first_failure_locus", "").replace("_", " ").upper()
        if locus and locus != "NONE VERIFIED":
            notes.append(f"LOCUS {locus}")
        for idx, note in enumerate(notes):
            canvas.draw_text(x, 560 + idx * 26, note[:28], ink, 2)

    legend_y = 670
    for offset, (color, label) in enumerate(
        [
            (accent_verified, "CONFIRMATORY REPLAY"),
            (accent_provider, "PROVIDER-SENSITIVE FAILURE"),
            (accent_divergence, "EXECUTION DIVERGENCE"),
        ]
    ):
        lx = 80 + offset * 360
        canvas.fill_rect(lx, legend_y, 28, 18, color)
        canvas.draw_rect(lx, legend_y, 28, 18, color, 1)
        canvas.draw_text(lx + 40, legend_y + 2, label, ink, 2)

    canvas.save_png(path)


def draw_failure_locus_breakdown(path: Path, corpus_rows: list[dict[str, str]], failure_rows: list[dict[str, str]]) -> None:
    counts = Counter(row.get("first_failure_locus", "unknown") for row in corpus_rows)
    status_counts = Counter(row.get("status_group", "unknown") for row in failure_rows)
    provider_yes = sum(1 for row in failure_rows if as_bool(row.get("provider_sensitive", "")))
    divergence_yes = sum(1 for row in failure_rows if as_bool(row.get("execution_divergence", "")))

    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    canvas = Canvas(1200, 820, (253, 251, 247))
    ink = (40, 40, 40)
    grid = (219, 214, 205)
    palette = [
        (84, 130, 53),
        (78, 121, 167),
        (242, 142, 43),
        (225, 87, 89),
        (118, 183, 178),
        (89, 161, 79),
    ]

    canvas.draw_text(40, 24, "FAILURE LOCUS BREAKDOWN ACROSS THE 12-INCIDENT CORPUS", ink, 3)
    canvas.draw_text(40, 58, "Top panel: first blocker by incident. Bottom panel: why the two executable failures remain descriptive.", (90, 90, 90), 2)

    left = 280
    top = 130
    chart_w = 840
    row_h = 70
    max_count = max([count for _, count in ordered] + [1])
    for i in range(max_count + 1):
        x = left + int(chart_w * i / max_count)
        canvas.draw_line(x, top - 20, x, top + len(ordered) * row_h, grid, 1)
        canvas.draw_text(x - 5, top - 46, str(i), (100, 100, 100), 2)

    for idx, (label, count) in enumerate(ordered):
        y = top + idx * row_h
        color = palette[idx % len(palette)]
        canvas.draw_text(40, y + 18, label.replace("_", " ").upper()[:30], ink, 2)
        bar_w = int(chart_w * count / max_count)
        canvas.fill_rect(left, y + 10, bar_w, 34, color)
        canvas.draw_rect(left, y + 10, max(bar_w, 1), 34, color, 1)
        canvas.draw_text(left + bar_w + 12, y + 18, f"N {count}", ink, 2)

    panel_y = 520
    canvas.draw_text(40, panel_y - 24, "EXECUTABLE FAILURE CLASSIFICATION", ink, 3)
    panel_labels = [
        ("PROVIDER SENSITIVE", provider_yes, (56, 109, 154)),
        ("EXECUTION DIVERGENCE", divergence_yes, (180, 92, 65)),
        ("VERIFIED SUCCESS", status_counts.get("verified_success", 0), (51, 120, 78)),
    ]
    box_w = 320
    for idx, (label, count, color) in enumerate(panel_labels):
        x = 60 + idx * 360
        canvas.fill_rect(x, panel_y, box_w, 180, (247, 244, 238))
        canvas.draw_rect(x, panel_y, box_w, 180, grid, 2)
        canvas.draw_text(x + 18, panel_y + 20, label, ink, 2)
        canvas.draw_circle(x + 62, panel_y + 96, 28, color, True)
        canvas.draw_text(x + 120, panel_y + 78, f"N {count}", color, 4)
        if "PROVIDER" in label:
            note = "DESCRIPTIVE ONLY"
        elif "DIVERGENCE" in label:
            note = "HARNESS LIMITED"
        else:
            note = "CONFIRMATORY"
        canvas.draw_text(x + 120, panel_y + 118, note, ink, 2)

    canvas.save_png(path)


def summarize_artifacts(
    output_dir: Path,
    total_incidents: int,
    verified_count: int,
    provider_sensitive_count: int,
    execution_divergence_count: int,
    no_test_count: int,
    inconsistency_count: int,
) -> dict[str, Any]:
    return {
        "artifact_review_map": [
            {
                "artifact": str(output_dir / "table_full_corpus.csv"),
                "addresses_reviewer_concern": "Complete corpus accounting with per-incident status, ceilings, and failure loci.",
                "repaired_claim_language": f"The study corpus contains {total_incidents} incidents, each reported with observed replay status and an explicit evidentiary ceiling rather than an over-generalized binary success/failure label.",
            },
            {
                "artifact": str(output_dir / "table_claim_discipline.csv"),
                "addresses_reviewer_concern": "Separates confirmatory findings from descriptive/provider-sensitive findings and documents denominator discipline.",
                "repaired_claim_language": f"Only {verified_count} incident(s) support confirmatory replay claims; provider-sensitive ({provider_sensitive_count}) and execution-divergent ({execution_divergence_count}) cases remain descriptive.",
            },
            {
                "artifact": str(output_dir / "figure_evidence_ladder.png"),
                "addresses_reviewer_concern": "Visual evidence progression for the three critical cases, showing how claim scope changes with replay outcomes.",
                "repaired_claim_language": "The three-case figure demonstrates one fully confirmatory replay, one provider-bounded executable failure, and one execution-divergent harness-limited failure.",
            },
            {
                "artifact": str(output_dir / "figure_failure_locus_breakdown.png"),
                "addresses_reviewer_concern": "Separates missing harness coverage from executable failures and surfaces the dominant blocker loci across the corpus.",
                "repaired_claim_language": f"Most incidents remain narrative-only because {no_test_count} cases lack replay harness support, while executable failures are a minority and are partitioned by provider sensitivity versus divergence.",
            },
        ],
        "narrowed_claims": {
            "confirmatory": "Historical replay evidence directly confirms at least one incident end-to-end under the audited harness.",
            "descriptive_provider_sensitive": "Archive-state-dependent failures indicate infrastructure-side unavailability, not incident falsification.",
            "descriptive_execution_divergence": "Replay divergences document harness or semantic mismatch and support descriptive failure signatures only.",
            "corpus_accounting": f"All synthesis counts are tied to the {total_incidents}-incident corpus, while {inconsistency_count} cross-artifact inconsistency records remain explicitly disclosed.",
        },
    }


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    exp_root = script_dir.parent
    project_root = exp_root.parent

    input_paths = {
        "corpus_evidence": project_root / "exp/revrun_20260514_233850_r01_task_01/exp/remediation_task_01/corpus_evidence_table.csv",
        "corpus_inconsistency": project_root / "exp/revrun_20260514_233850_r01_task_01/exp/remediation_task_01/corpus_inconsistency_report.csv",
        "three_case": project_root / "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/three_case_contrast.csv",
        "failure_signature": project_root / "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/failure_signature_table.csv",
    }
    output_paths = {
        "table_full_corpus": script_dir / "table_full_corpus.csv",
        "table_claim_discipline": script_dir / "table_claim_discipline.csv",
        "figure_evidence_ladder": script_dir / "figure_evidence_ladder.png",
        "figure_failure_locus_breakdown": script_dir / "figure_failure_locus_breakdown.png",
        "results": script_dir / "results.json",
    }

    for name, path in input_paths.items():
        if not path.exists():
            raise FileNotFoundError(f"Required input missing: {name} -> {path}")

    safe_print("Loading input artifacts...")
    corpus_rows = read_csv_rows(input_paths["corpus_evidence"])
    inconsistency_rows = read_csv_rows(input_paths["corpus_inconsistency"])
    contrast_rows = read_csv_rows(input_paths["three_case"])
    failure_rows = read_csv_rows(input_paths["failure_signature"])

    safe_print("Inspecting schemas...")
    schema_summary = {name: list(rows[0].keys()) if rows else [] for name, rows in {
        "corpus_evidence": corpus_rows,
        "corpus_inconsistency": inconsistency_rows,
        "three_case": contrast_rows,
        "failure_signature": failure_rows,
    }.items()}

    safe_print("Building paper-ready tables...")
    full_corpus_rows = build_full_corpus_table(corpus_rows, failure_rows, inconsistency_rows)
    full_corpus_fields = list(full_corpus_rows[0].keys()) if full_corpus_rows else []
    write_csv_rows(output_paths["table_full_corpus"], full_corpus_rows, full_corpus_fields)

    claim_rows = build_claim_discipline_table(corpus_rows, contrast_rows, inconsistency_rows)
    claim_fields = list(claim_rows[0].keys()) if claim_rows else []
    write_csv_rows(output_paths["table_claim_discipline"], claim_rows, claim_fields)

    safe_print("Rendering compact figures...")
    draw_evidence_ladder(output_paths["figure_evidence_ladder"], contrast_rows)
    draw_failure_locus_breakdown(output_paths["figure_failure_locus_breakdown"], corpus_rows, failure_rows)

    total_incidents = len(corpus_rows)
    verified_count = sum(1 for row in corpus_rows if as_bool(row.get("verified_flag", "")))
    no_test_count = sum(1 for row in corpus_rows if row.get("final_replay_status") == "no_test")
    failed_count = sum(1 for row in corpus_rows if row.get("final_replay_status") == "failed")
    provider_sensitive_count = sum(1 for row in failure_rows if as_bool(row.get("provider_sensitive", "")))
    execution_divergence_count = sum(1 for row in failure_rows if as_bool(row.get("execution_divergence", "")))
    evidence_levels = Counter(row.get("final_evidence_level", "") for row in corpus_rows)
    failure_loci = Counter(row.get("first_failure_locus", "") for row in corpus_rows)
    claim_scopes = Counter(row.get("claim_scope", "") for row in failure_rows if row.get("claim_scope"))
    inconsistency_count = len(inconsistency_rows)

    artifact_summary = summarize_artifacts(
        script_dir,
        total_incidents,
        verified_count,
        provider_sensitive_count,
        execution_divergence_count,
        no_test_count,
        inconsistency_count,
    )

    results = {
        "status": "success",
        "script": str(Path(__file__).resolve()),
        "project_root": str(project_root),
        "input_paths": {k: str(v) for k, v in input_paths.items()},
        "output_paths": {k: str(v) for k, v in output_paths.items()},
        "schema_summary": schema_summary,
        "key_metrics": {
            "incident_count": total_incidents,
            "verified_count": verified_count,
            "failed_count": failed_count,
            "no_test_count": no_test_count,
            "provider_sensitive_count": provider_sensitive_count,
            "execution_divergence_count": execution_divergence_count,
            "inconsistency_record_count": inconsistency_count,
            "evidence_levels": dict(evidence_levels),
            "failure_loci": dict(failure_loci),
            "claim_scopes": dict(claim_scopes),
        },
        "artifact_summary": artifact_summary["artifact_review_map"],
        "narrowed_claims": artifact_summary["narrowed_claims"],
        "notes": [
            "The runtime environment lacked pandas/matplotlib, so the synthesis uses a standard-library CSV pipeline and custom PNG rendering.",
            "Artifact-level inconsistency records are preserved explicitly instead of being merged into incident-level counts.",
        ],
    }

    output_paths["results"].write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    safe_print("Wrote outputs:")
    for key, path in output_paths.items():
        safe_print(f"  - {key}: {path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        safe_print(traceback.format_exc())
        results_path = Path(__file__).resolve().parent / "results.json"
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            results_path.write_text(json.dumps(error_payload, indent=2, sort_keys=True), encoding="utf-8")
        except Exception:
            pass
        raise SystemExit(1)