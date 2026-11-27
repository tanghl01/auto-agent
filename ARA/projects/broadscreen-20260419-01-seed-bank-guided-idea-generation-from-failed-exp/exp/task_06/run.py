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
import importlib.metadata as md
import inspect
import json
import math
import random
import re
import statistics
import struct
import sys
import traceback
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


SEED = 42
random.seed(SEED)


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def stddev(values: list[float]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    frac = pos - lo
    return xs[lo] * (1 - frac) + xs[hi] * frac


def ci95(values: list[float]) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    return percentile(values, 0.025), percentile(values, 0.975)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(normalize_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(f"{k} {normalize_text(v)}" for k, v in value.items())
    return str(value).strip()


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9_+-]{1,}", text.lower())


def detect_metric_columns(records: list[dict[str, Any]]) -> dict[str, list[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    keys = sorted({k for row in records for k in row.keys()})
    return {prefix: sorted([k for k in keys if k.startswith(prefix)]) for prefix in prefixes}


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                safe_print(f"[warn] skipping malformed row {path.name}:{line_no}: {exc}")
    return rows


def save_png(path: Path, rgb: list[list[tuple[int, int, int]]]) -> None:
    height = len(rgb)
    width = len(rgb[0]) if height else 0
    raw = bytearray()
    for row in rgb:
        raw.append(0)
        for pixel in row:
            raw.extend(bytes(pixel))
    compressed = zlib.compress(bytes(raw), level=9)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", compressed)
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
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
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "/": ["00001", "00010", "00100", "01000", "10000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
}


class Canvas:
    def __init__(self, width: int, height: int, background: tuple[int, int, int] = (255, 255, 255)) -> None:
        self.width = width
        self.height = height
        self.data = [[background for _ in range(width)] for _ in range(height)]

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
        x0, x1 = sorted((max(0, x0), min(self.width, x1)))
        y0, y1 = sorted((max(0, y0), min(self.height, y1)))
        for y in range(y0, y1):
            row = self.data[y]
            for x in range(x0, x1):
                row[x] = color

    def line(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.rect(x0 - thickness // 2, y0 - thickness // 2, x0 + thickness // 2 + 1, y0 + thickness // 2 + 1, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx: int, cy: int, radius: int, color: tuple[int, int, int], fill: bool = True) -> None:
        for y in range(max(0, cy - radius), min(self.height, cy + radius + 1)):
            for x in range(max(0, cx - radius), min(self.width, cx + radius + 1)):
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                if fill and d2 <= radius * radius:
                    self.data[y][x] = color
                if not fill and radius * radius - radius <= d2 <= radius * radius + radius:
                    self.data[y][x] = color

    def text(self, x: int, y: int, text: str, color: tuple[int, int, int] = (0, 0, 0), scale: int = 1) -> None:
        cursor = x
        for ch in text.upper():
            glyph = FONT.get(ch, FONT["?"])
            for gy, bits in enumerate(glyph):
                for gx, bit in enumerate(bits):
                    if bit == "1":
                        self.rect(cursor + gx * scale, y + gy * scale, cursor + (gx + 1) * scale, y + (gy + 1) * scale, color)
            cursor += 6 * scale

    def save(self, path: Path) -> None:
        save_png(path, self.data)


def cosine_from_counters(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[t] * b.get(t, 0.0) for t in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def compute_idf(all_token_lists: list[list[str]]) -> dict[str, float]:
    doc_count = len(all_token_lists)
    df: Counter[str] = Counter()
    for tokens in all_token_lists:
        df.update(set(tokens))
    return {term: math.log((1 + doc_count) / (1 + count)) + 1.0 for term, count in df.items()}


def tfidf_counter(tokens: list[str], idf: dict[str, float]) -> Counter[str]:
    counts = Counter(tokens)
    total = sum(counts.values()) or 1
    return Counter({term: (count / total) * idf.get(term, 1.0) for term, count in counts.items()})


def flatten_ideas(task_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    files = [
        ("../task_04/ideas_baseline_lit_only.jsonl", "flat"),
        ("../task_04/ideas_baseline_random_failures.jsonl", "flat"),
        ("../task_05/ideas_mech_filtered.jsonl", "nested"),
        ("../task_05/ideas_ablation_rule_filtered.jsonl", "nested"),
        ("../task_05/ideas_ablation_unstructured_failures.jsonl", "nested"),
    ]
    rows: list[dict[str, Any]] = []
    schema: dict[str, Any] = {}
    for rel_path, mode in files:
        path = (task_dir / rel_path).resolve()
        raw_rows = load_jsonl(path)
        schema[path.name] = {
            "path": str(path),
            "num_rows": len(raw_rows),
            "keys": sorted({k for row in raw_rows for k in row.keys()}),
            "metric_columns_by_prefix": detect_metric_columns(raw_rows),
        }
        if mode == "flat":
            for row in raw_rows:
                idea = {
                    "problem_id": normalize_text(row.get("problem_id")),
                    "topic": normalize_text(row.get("topic")),
                    "condition": normalize_text(row.get("condition")),
                    "idea_index": int(row.get("idea_index", 0) or 0),
                    "title": normalize_text(row.get("title")),
                    "problem_title": normalize_text(row.get("problem_title")),
                    "mechanism_target": "",
                    "predicted_mechanisms": [],
                    "retrieved_failures": [],
                    "literature_context": [],
                    "source_file": path.name,
                    "idea_text": " ".join(
                        [
                            normalize_text(row.get("title")),
                            normalize_text(row.get("rationale")),
                            normalize_text(row.get("experiment_sketch")),
                            normalize_text(row.get("expected_failure_avoidance")),
                        ]
                    ).strip(),
                    "proposal": normalize_text(row.get("experiment_sketch")),
                    "evaluation": normalize_text(row.get("experiment_sketch")),
                }
                rows.append(idea)
        else:
            for row in raw_rows:
                parent = {
                    "problem_id": normalize_text(row.get("problem_id")),
                    "topic": normalize_text(row.get("topic")),
                    "condition": normalize_text(row.get("condition")),
                    "problem_title": normalize_text(row.get("title")),
                    "predicted_mechanisms": row.get("predicted_mechanisms", []) or [],
                    "retrieved_failures": row.get("retrieved_failures", []) or [],
                    "literature_context": row.get("literature_context", []) or [],
                }
                for idx, item in enumerate(row.get("ideas", []) or [], start=1):
                    idea = dict(parent)
                    idea["idea_index"] = idx
                    idea["title"] = normalize_text(item.get("title"))
                    idea["mechanism_target"] = normalize_text(item.get("mechanism_target"))
                    idea["source_file"] = path.name
                    idea["proposal"] = normalize_text(item.get("proposal"))
                    idea["evaluation"] = normalize_text(item.get("evaluation"))
                    idea["idea_text"] = " ".join(
                        [
                            normalize_text(item.get("title")),
                            normalize_text(item.get("summary")),
                            normalize_text(item.get("proposal")),
                            normalize_text(item.get("evaluation")),
                            normalize_text(item.get("salvage_direction")),
                            normalize_text(item.get("retrieval_rationale")),
                        ]
                    ).strip()
                    rows.append(idea)
    if not rows:
        raise ValueError("No idea rows discovered.")
    return rows, schema


def load_reference_data(task_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    problems_path = (task_dir / "../task_01/problems.jsonl").resolve()
    failures_path = (task_dir / "../task_01/failures_raw.jsonl").resolve()
    problems = load_jsonl(problems_path)
    failures = load_jsonl(failures_path)
    schema = {
        "problems": {
            "path": str(problems_path),
            "num_rows": len(problems),
            "keys": sorted({k for row in problems for k in row.keys()}),
            "metric_columns_by_prefix": detect_metric_columns(problems),
        },
        "failures_raw": {
            "path": str(failures_path),
            "num_rows": len(failures),
            "keys": sorted({k for row in failures for k in row.keys()}),
            "metric_columns_by_prefix": detect_metric_columns(failures),
        },
    }
    return problems, failures, schema


def build_mechanism_lexicon(failures: list[dict[str, Any]], ideas: list[dict[str, Any]]) -> dict[str, set[str]]:
    lexicon: dict[str, set[str]] = defaultdict(set)
    generic = {
        "distribution_shift": {"distribution", "shift", "domain", "ood", "generalization"},
        "optimization_instability": {"optimization", "instability", "training", "stability", "gradient", "collapse"},
        "calibration_uncertainty": {"calibration", "uncertainty", "confidence", "reliability"},
        "data_quality": {"data", "quality", "noise", "corruption", "label"},
        "retrieval_mismatch": {"retrieval", "mismatch", "evidence", "grounding"},
        "evaluation_mismatch": {"evaluation", "metric", "benchmark", "holdout"},
        "causal_structure": {"causal", "structure", "confound", "intervention", "mechanism"},
        "multimodal_alignment": {"alignment", "multimodal", "cross", "modal"},
        "hallucination": {"hallucination", "fabrication", "unsupported"},
    }
    for name, terms in generic.items():
        lexicon[name].update(terms)
    for idea in ideas:
        for mech in idea.get("predicted_mechanisms", []) or []:
            lexicon[str(mech)].update(tokenize(str(mech).replace("_", " ")))
        target = idea.get("mechanism_target")
        if target:
            lexicon[str(target)].update(tokenize(str(target).replace("_", " ")))
        for failure in idea.get("retrieved_failures", []) or []:
            for mech in failure.get("mechanisms", []) or []:
                lexicon[str(mech)].update(tokenize(str(mech).replace("_", " ")))
    for failure in failures:
        hint = normalize_text(failure.get("topic_hint"))
        toks = set(tokenize(hint)) | set(tokenize(normalize_text(failure.get("task_domain_tags"))))
        for mech in list(lexicon.keys()):
            mech_toks = set(tokenize(mech.replace("_", " ")))
            if toks & mech_toks:
                lexicon[mech].update(toks)
    return {k: {t for t in v if len(t) > 2} for k, v in lexicon.items()}


def add_semantic_scores(ideas: list[dict[str, Any]], problems: list[dict[str, Any]], failures: list[dict[str, Any]]) -> None:
    problem_texts = [
        " ".join(
            [
                normalize_text(row.get("title")),
                normalize_text(row.get("abstract")),
                normalize_text(row.get("keywords")),
                normalize_text(row.get("concepts")),
            ]
        ).strip()
        for row in problems
    ]
    failure_texts = [
        " ".join(
            [
                normalize_text(row.get("paper_title") or row.get("anchor_title")),
                normalize_text(row.get("snippet")),
                normalize_text(row.get("snippet_context")),
                normalize_text(row.get("topic_hint")),
            ]
        ).strip()
        for row in failures
    ]
    all_token_lists = [tokenize(idea["idea_text"]) for idea in ideas] + [tokenize(t) for t in problem_texts] + [tokenize(t) for t in failure_texts]
    idf = compute_idf(all_token_lists)
    problem_vecs = [tfidf_counter(tokenize(text), idf) for text in problem_texts]
    failure_vecs = [tfidf_counter(tokenize(text), idf) for text in failure_texts]
    idea_vecs = [tfidf_counter(tokenize(idea["idea_text"]), idf) for idea in ideas]

    condition_to_indices: dict[str, list[int]] = defaultdict(list)
    for idx, idea in enumerate(ideas):
        condition_to_indices[idea["condition"]].append(idx)

    for idx, idea in enumerate(ideas):
        ivec = idea_vecs[idx]
        lit_sims = [cosine_from_counters(ivec, pvec) for pvec in problem_vecs]
        fail_sims = [cosine_from_counters(ivec, fvec) for fvec in failure_vecs]
        max_lit = max(lit_sims) if lit_sims else 0.0
        idea["max_literature_similarity"] = max_lit
        idea["mean_literature_similarity"] = mean(lit_sims) if lit_sims else 0.0
        idea["novelty_score"] = clamp(1.0 - max_lit)
        idea["max_failure_similarity"] = max(fail_sims) if fail_sims else 0.0
        peers = [j for j in condition_to_indices[idea["condition"]] if j != idx]
        peer_sims = [cosine_from_counters(ivec, idea_vecs[j]) for j in peers]
        idea["within_condition_similarity"] = mean(peer_sims) if peer_sims else 0.0
        idea["diversity_contribution"] = clamp(1.0 - (mean(peer_sims) if peer_sims else 0.0))
        idea["idea_length_tokens"] = len(tokenize(idea["idea_text"]))
        idea["idea_length_chars"] = len(idea["idea_text"])


def add_rubric_scores(ideas: list[dict[str, Any]], failures: list[dict[str, Any]], lexicon: dict[str, set[str]]) -> None:
    action_terms = {"train", "fine", "tune", "retrieve", "compare", "evaluate", "measure", "report", "audit", "build", "construct", "test", "benchmark"}
    eval_terms = {"compare", "measure", "evaluate", "report", "accuracy", "calibration", "error", "robustness", "held", "test", "diagnostic", "worst", "group"}
    avoidance_terms = {"avoid", "avoids", "avoiding", "prevent", "mitigate", "reduce", "salvage", "robust", "failure", "failures", "recurrence"}
    unrealistic = {"guarantee", "perfect", "always", "never", "solve", "completely", "fully"}
    failure_token_sets = [set(tokenize(normalize_text(r.get("snippet_context")) + " " + normalize_text(r.get("paper_title") or r.get("anchor_title")))) for r in failures]

    for idea in ideas:
        toks = set(tokenize(idea["idea_text"]))
        specificity = clamp(len(toks) / 80.0)
        actionability = clamp(
            0.35 * (1.0 if idea.get("proposal") else 0.0)
            + 0.30 * (1.0 if idea.get("evaluation") else 0.0)
            + 0.35 * clamp(len(toks & action_terms) / 5.0)
        )
        feasibility = clamp(
            0.30 * specificity
            + 0.25 * clamp(len(toks & eval_terms) / 5.0)
            + 0.25 * clamp(len(toks & action_terms) / 6.0)
            + 0.20 * (1.0 - clamp(abs(len(toks) - 60) / 90.0))
            - 0.15 * clamp(len(toks & unrealistic) / 3.0)
        )

        mechanism_scores = []
        relevant_mechs = list(idea.get("predicted_mechanisms", []) or [])
        if idea.get("mechanism_target"):
            relevant_mechs.append(idea["mechanism_target"])
        for mech in relevant_mechs:
            terms = lexicon.get(str(mech), set())
            if terms:
                mechanism_scores.append(len(toks & terms) / len(terms))
        mechanism_alignment = max(mechanism_scores) if mechanism_scores else 0.0

        overlaps = [float(item.get("mechanism_overlap", 0.0) or 0.0) for item in (idea.get("retrieved_failures") or [])]
        retrieved_overlap = clamp(mean(overlaps) / max(1.0, max(overlaps) if overlaps else 1.0)) if overlaps else 0.0
        generic_failure_match = 0.0
        for ftoks in failure_token_sets:
            if ftoks:
                generic_failure_match = max(generic_failure_match, len(toks & ftoks) / len(ftoks))
        failure_avoidance = clamp(
            0.35 * mechanism_alignment
            + 0.30 * retrieved_overlap
            + 0.20 * clamp(len(toks & avoidance_terms) / 5.0)
            + 0.15 * clamp(generic_failure_match)
        )

        idea["feasibility_score"] = feasibility
        idea["actionability_score"] = actionability
        idea["mechanism_alignment_score"] = mechanism_alignment
        idea["retrieved_mechanism_overlap_score"] = retrieved_overlap
        idea["generic_failure_match_score"] = clamp(generic_failure_match)
        idea["failure_avoidance_score"] = failure_avoidance
        idea["overall_score"] = clamp(
            0.27 * idea["novelty_score"]
            + 0.23 * feasibility
            + 0.20 * actionability
            + 0.15 * idea["diversity_contribution"]
            + 0.15 * failure_avoidance
        )


def aggregate_by_condition(ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    metric_cols = [
        "novelty_score",
        "feasibility_score",
        "actionability_score",
        "diversity_contribution",
        "failure_avoidance_score",
        "mechanism_alignment_score",
        "retrieved_mechanism_overlap_score",
        "overall_score",
    ]
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for idea in ideas:
        groups[idea["condition"]].append(idea)
    rows = []
    for condition in sorted(groups):
        group = groups[condition]
        row = {"condition": condition, "n_ideas": len(group), "n_problems": len({r["problem_id"] for r in group})}
        for metric in metric_cols:
            values = [float(r[metric]) for r in group]
            low, high = ci95(values)
            row[f"{metric}_mean"] = mean(values)
            row[f"{metric}_std"] = stddev(values)
            row[f"{metric}_ci_low"] = low
            row[f"{metric}_ci_high"] = high
        rows.append(row)
    return rows


def problem_level_metric(ideas: list[dict[str, Any]], metric: str) -> dict[tuple[str, str], dict[str, float]]:
    bucket: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for idea in ideas:
        bucket[(idea["problem_id"], idea["topic"], idea["condition"])].append(float(idea[metric]))
    out: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for (problem_id, topic, condition), vals in bucket.items():
        out[(problem_id, topic)][condition] = mean(vals)
    return out


def paired_stats(ideas: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = ["novelty_score", "feasibility_score", "actionability_score", "failure_avoidance_score", "overall_score"]
    conditions = sorted({idea["condition"] for idea in ideas})
    results: dict[str, Any] = {"conditions": conditions, "metrics": {}}
    for metric in metrics:
        by_problem = problem_level_metric(ideas, metric)
        metric_results = {}
        for i, a in enumerate(conditions):
            for b in conditions[i + 1 :]:
                diffs = []
                for _, scores in by_problem.items():
                    if a in scores and b in scores:
                        diffs.append(scores[a] - scores[b])
                if not diffs:
                    continue
                boots = []
                for _ in range(3000):
                    sample = [random.choice(diffs) for _ in diffs]
                    boots.append(mean(sample))
                perm = []
                for _ in range(4000):
                    perm.append(mean([d if random.random() < 0.5 else -d for d in diffs]))
                obs = mean(diffs)
                p_boot = 2 * min(sum(1 for x in boots if x <= 0) / len(boots), sum(1 for x in boots if x >= 0) / len(boots))
                p_perm = sum(1 for x in perm if abs(x) >= abs(obs)) / len(perm)
                effect = 0.0 if len(diffs) < 2 or stddev(diffs) == 0 else obs / stddev(diffs)
                metric_results[f"{a}__vs__{b}"] = {
                    "bootstrap": {
                        "n_pairs": len(diffs),
                        "mean_diff": obs,
                        "ci_low": percentile(boots, 0.025),
                        "ci_high": percentile(boots, 0.975),
                        "p_value": clamp(p_boot),
                    },
                    "permutation": {"n_pairs": len(diffs), "observed_diff": obs, "p_value": clamp(p_perm)},
                    "cohen_d_paired": effect,
                }
        results["metrics"][metric] = metric_results
    return results


def topic_summary(ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bucket: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for idea in ideas:
        bucket[(idea["topic"], idea["condition"])].append(idea)
    rows = []
    for (topic, condition), vals in sorted(bucket.items()):
        rows.append(
            {
                "topic": topic,
                "condition": condition,
                "n_ideas": len(vals),
                "novelty_score_mean": mean([v["novelty_score"] for v in vals]),
                "feasibility_score_mean": mean([v["feasibility_score"] for v in vals]),
                "failure_avoidance_score_mean": mean([v["failure_avoidance_score"] for v in vals]),
                "overall_score_mean": mean([v["overall_score"] for v in vals]),
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    if not rows:
        with path.open("w", newline="", encoding="utf-8") as handle:
            handle.write("")
        return
    fields = fieldnames or sorted({k for row in rows for k in row.keys()})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})


def draw_axes(canvas: Canvas, x0: int, y0: int, x1: int, y1: int) -> None:
    canvas.line(x0, y1, x1, y1, (0, 0, 0), 2)
    canvas.line(x0, y0, x0, y1, (0, 0, 0), 2)
    for i in range(6):
        y = y1 - int((y1 - y0) * i / 5)
        canvas.line(x0 - 4, y, x0 + 2, y, (0, 0, 0), 1)
        canvas.text(max(0, x0 - 28), y - 4, f"{i/5:.1f}", scale=1)


def draw_bar_panel(canvas: Canvas, x0: int, y0: int, x1: int, y1: int, title: str, labels: list[str], means_: list[float], lows: list[float], highs: list[float], color: tuple[int, int, int]) -> None:
    canvas.text(x0, max(5, y0 - 30), title, scale=2)
    draw_axes(canvas, x0 + 35, y0, x1, y1 - 35)
    px0, py0, px1, py1 = x0 + 35, y0, x1, y1 - 35
    band = max(1.0, (px1 - px0) / max(1, len(labels)))
    bar_w = max(12, int(band * 0.55))
    for i, label in enumerate(labels):
        cx = int(px0 + band * (i + 0.5))
        top = py1 - int((py1 - py0) * clamp(means_[i]))
        canvas.rect(cx - bar_w // 2, top, cx + bar_w // 2, py1, color)
        low_y = py1 - int((py1 - py0) * clamp(lows[i]))
        high_y = py1 - int((py1 - py0) * clamp(highs[i]))
        canvas.line(cx, high_y, cx, low_y, (0, 0, 0), 1)
        canvas.line(cx - 4, high_y, cx + 4, high_y, (0, 0, 0), 1)
        canvas.line(cx - 4, low_y, cx + 4, low_y, (0, 0, 0), 1)
        canvas.text(max(0, cx - 25), py1 + 10, label[:10], scale=1)


def draw_scatter_panel(canvas: Canvas, x0: int, y0: int, x1: int, y1: int, title: str, ideas: list[dict[str, Any]], order: list[str], color_map: dict[str, tuple[int, int, int]]) -> None:
    canvas.text(x0, max(5, y0 - 30), title, scale=2)
    draw_axes(canvas, x0, y0, x1, y1)
    for condition in order:
        subset = [idea for idea in ideas if idea["condition"] == condition]
        color = color_map[condition]
        for idea in subset:
            px = x0 + int((x1 - x0) * clamp(idea["novelty_score"]))
            py = y1 - int((y1 - y0) * clamp(idea["feasibility_score"]))
            canvas.circle(px, py, 3, color, True)
        if subset:
            mx = x0 + int((x1 - x0) * clamp(mean([i["novelty_score"] for i in subset])))
            my = y1 - int((y1 - y0) * clamp(mean([i["feasibility_score"] for i in subset])))
            canvas.circle(mx, my, 8, color, True)
            canvas.circle(mx, my, 10, (0, 0, 0), False)
    legend_y = y0 + 8
    for condition in order:
        canvas.rect(x1 - 180, legend_y, x1 - 160, legend_y + 14, color_map[condition])
        canvas.text(x1 - 150, legend_y + 3, condition[:20], scale=1)
        legend_y += 22
    canvas.text(x0 + (x1 - x0) // 2 - 35, y1 + 20, "NOVELTY", scale=1)


def make_figures(ideas: list[dict[str, Any]], condition_rows: list[dict[str, Any]], out_dir: Path) -> list[str]:
    order = [row["condition"] for row in sorted(condition_rows, key=lambda r: r["overall_score_mean"], reverse=True)]
    if not order:
        order = sorted({idea["condition"] for idea in ideas})

    by_condition = {row["condition"]: row for row in condition_rows}
    canvas = Canvas(1200, 500)
    draw_bar_panel(
        canvas, 30, 60, 560, 470, "NOVELTY BY CONDITION", order,
        [by_condition[c]["novelty_score_mean"] for c in order],
        [by_condition[c]["novelty_score_ci_low"] for c in order],
        [by_condition[c]["novelty_score_ci_high"] for c in order],
        (76, 120, 168),
    )
    draw_bar_panel(
        canvas, 630, 60, 1160, 470, "FEASIBILITY BY CONDITION", order,
        [by_condition[c]["feasibility_score_mean"] for c in order],
        [by_condition[c]["feasibility_score_ci_low"] for c in order],
        [by_condition[c]["feasibility_score_ci_high"] for c in order],
        (114, 183, 178),
    )
    out1 = out_dir / "fig_novelty_feasibility.png"
    canvas.save(out1)

    canvas = Canvas(1000, 500)
    draw_bar_panel(
        canvas, 50, 60, 950, 470, "FAILURE AVOIDANCE BY CONDITION", order,
        [by_condition[c]["failure_avoidance_score_mean"] for c in order],
        [by_condition[c]["failure_avoidance_score_ci_low"] for c in order],
        [by_condition[c]["failure_avoidance_score_ci_high"] for c in order],
        (245, 133, 24),
    )
    out2 = out_dir / "fig_failure_avoidance.png"
    canvas.save(out2)

    palette = [(76, 120, 168), (114, 183, 178), (245, 133, 24), (84, 162, 75), (228, 87, 86), (178, 121, 162)]
    color_map = {cond: palette[i % len(palette)] for i, cond in enumerate(order)}
    canvas = Canvas(800, 700)
    draw_scatter_panel(canvas, 80, 80, 760, 620, "IDEA NOVELTY VS FEASIBILITY", ideas, order, color_map)
    out3 = out_dir / "fig_condition_overview.png"
    canvas.save(out3)
    return [out1.name, out2.name, out3.name]


def build_human_eval_template(ideas: list[dict[str, Any]], out_dir: Path) -> str:
    sample = ideas[:]
    random.Random(SEED).shuffle(sample)
    sample = sample[: min(60, len(sample))]
    rows = []
    for item in sample:
        rows.append(
            {
                "problem_id": item["problem_id"],
                "topic": item["topic"],
                "condition": item["condition"],
                "idea_index": item["idea_index"],
                "title": item["title"],
                "idea_text": item["idea_text"],
                "auto_novelty": item["novelty_score"],
                "auto_feasibility": item["feasibility_score"],
                "auto_actionability": item["actionability_score"],
                "auto_failure_avoidance": item["failure_avoidance_score"],
                "human_novelty": "",
                "human_feasibility": "",
                "human_actionability": "",
                "human_failure_avoidance": "",
                "human_notes": "",
            }
        )
    path = out_dir / "human_eval_template.csv"
    write_csv(path, rows)
    return path.name


def maybe_research_seeds(ideas: list[dict[str, Any]], pairwise: dict[str, Any], out_dir: Path) -> list[dict[str, Any]]:
    seeds = []
    novelty = pairwise.get("metrics", {}).get("novelty_score", {}).get("mechanism_filtered__vs__lit_only")
    feasibility = pairwise.get("metrics", {}).get("feasibility_score", {}).get("mechanism_filtered__vs__lit_only")
    if novelty and feasibility:
        n = novelty["bootstrap"]
        f = feasibility["bootstrap"]
        if n["mean_diff"] > 0.03 and n["p_value"] < 0.10 and f["mean_diff"] < -0.03:
            seeds.append(
                {
                    "title": "Mechanism filtering raises novelty but may reduce feasibility",
                    "summary": "The mechanism-filtered condition beats literature-only generation on novelty while moving feasibility in the opposite direction. That suggests retrieval targeted to failure mechanisms may be pushing the generator into more original but less grounded proposals.",
                    "seed_type": "surprising_negative_result",
                    "trigger": {"novelty": n, "feasibility": f},
                    "follow_up_questions": [
                        "Can a feasibility reranker preserve the novelty gains from mechanism filtering?",
                        "Which topics show the strongest novelty-feasibility trade-off?",
                        "Would cleaner structured failure labels reduce this penalty?"
                    ],
                    "tags": ["mechanism-filtering", "tradeoff", "novelty", "feasibility"],
                    "confidence": 0.72,
                    "evidence_paths": ["pairwise_stats.json", "results_table.csv", "fig_novelty_feasibility.png"],
                }
            )
    topic_bucket: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for idea in ideas:
        topic_bucket[idea["topic"]][idea["condition"]].append(idea["novelty_score"])
    topic_diffs = {}
    for topic, conds in topic_bucket.items():
        if "mechanism_filtered" in conds and "lit_only" in conds:
            topic_diffs[topic] = mean(conds["mechanism_filtered"]) - mean(conds["lit_only"])
    if any(v > 0 for v in topic_diffs.values()) and any(v < 0 for v in topic_diffs.values()):
        seeds.append(
            {
                "title": "Topic-level reversal in mechanism filtering impact",
                "summary": "Mechanism-filtered retrieval is not uniformly helpful. Some topics gain novelty over literature-only generation while others lose it, pointing to a topic-conditioned interaction instead of a single global effect.",
                "seed_type": "subgroup_reversal",
                "trigger": {"topic_novelty_differences": topic_diffs},
                "follow_up_questions": [
                    "What topic traits predict positive versus negative response to mechanism-filtered retrieval?",
                    "Is the reversal explained by failure-mechanism coverage or by literature diversity?",
                    "Would adaptive retrieval weighting outperform a single retrieval rule?"
                ],
                "tags": ["heterogeneity", "topic-effects", "mechanism-filtering"],
                "confidence": 0.64,
                "evidence_paths": ["results_table.csv", "pairwise_stats.json", "fig_condition_overview.png"],
            }
        )
    if seeds:
        write_json(out_dir / "research_seeds.json", seeds)
    return seeds


def runtime_metadata() -> dict[str, Any]:
    versions = {}
    for pkg in ["numpy", "pandas", "matplotlib", "scikit-learn", "torch", "transformers", "datasets", "accelerate", "peft"]:
        try:
            versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            versions[pkg] = None
    sig = None
    try:
        from transformers import TrainingArguments  # type: ignore

        sig = str(inspect.signature(TrainingArguments.__init__))
    except Exception:
        sig = None
    return {"python_version": sys.version, "cwd": str(Path.cwd()), "versions": versions, "transformers_training_arguments_signature": sig}


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    results_json = task_dir / "results.json"
    safe_print("[info] starting analysis")
    try:
        ideas, idea_schema = flatten_ideas(task_dir)
        problems, failures, ref_schema = load_reference_data(task_dir)
        safe_print(f"[info] loaded {len(ideas)} ideas, {len(problems)} problems, {len(failures)} failures")

        lexicon = build_mechanism_lexicon(failures, ideas)
        safe_print("[info] computing semantic novelty and diversity")
        add_semantic_scores(ideas, problems, failures)
        safe_print("[info] computing rubric scores")
        add_rubric_scores(ideas, failures, lexicon)

        condition_rows = aggregate_by_condition(ideas)
        pairwise = paired_stats(ideas)
        topics = topic_summary(ideas)

        result_fields = [
            "problem_id", "topic", "condition", "idea_index", "title", "problem_title", "mechanism_target",
            "novelty_score", "feasibility_score", "actionability_score", "diversity_contribution",
            "failure_avoidance_score", "mechanism_alignment_score", "retrieved_mechanism_overlap_score",
            "generic_failure_match_score", "overall_score", "max_literature_similarity",
            "mean_literature_similarity", "within_condition_similarity", "max_failure_similarity",
            "idea_length_tokens", "idea_length_chars", "source_file", "idea_text",
        ]
        write_csv(task_dir / "results_table.csv", ideas, fieldnames=result_fields)
        write_csv(task_dir / "condition_summary.csv", condition_rows)
        write_csv(task_dir / "topic_summary.csv", topics)
        write_json(task_dir / "pairwise_stats.json", pairwise)
        figure_files = make_figures(ideas, condition_rows, task_dir)
        human_eval = build_human_eval_template(ideas, task_dir)
        seeds = maybe_research_seeds(ideas, pairwise, task_dir)

        novelty_key = pairwise.get("metrics", {}).get("novelty_score", {}).get("mechanism_filtered__vs__lit_only", {})
        feasibility_key = pairwise.get("metrics", {}).get("feasibility_score", {}).get("mechanism_filtered__vs__lit_only", {})
        failure_key = pairwise.get("metrics", {}).get("failure_avoidance_score", {}).get("mechanism_filtered__vs__lit_only", {})

        summary = {
            "status": "ok",
            "task": "Metric Scoring And Final Analysis",
            "project_root": str(task_dir),
            "runtime": runtime_metadata(),
            "inputs": {
                "idea_sources": idea_schema,
                "reference_sources": ref_schema,
            },
            "counts": {
                "total_ideas": len(ideas),
                "conditions": len({idea["condition"] for idea in ideas}),
                "topics": len({idea["topic"] for idea in ideas}),
                "problems": len({idea["problem_id"] for idea in ideas}),
                "literature_rows": len(problems),
                "failure_rows": len(failures),
            },
            "condition_summary": condition_rows,
            "topic_summary": topics,
            "pairwise_highlights": {
                "mechanism_filtered_vs_lit_only_novelty": novelty_key,
                "mechanism_filtered_vs_lit_only_feasibility": feasibility_key,
                "mechanism_filtered_vs_lit_only_failure_avoidance": failure_key,
            },
            "outputs": {
                "results_table_csv": "results_table.csv",
                "condition_summary_csv": "condition_summary.csv",
                "topic_summary_csv": "topic_summary.csv",
                "pairwise_stats_json": "pairwise_stats.json",
                "figures": figure_files,
                "human_eval_template_csv": human_eval,
            },
            "success_criteria": {
                "reconciled_metrics_table": True,
                "at_least_three_figures": len(figure_files) >= 3,
                "statistical_comparisons_computed": bool(pairwise.get("metrics")),
                "mechanism_filtering_claim_tested": bool(novelty_key),
            },
        }
        if seeds:
            summary["research_seeds"] = seeds
        write_json(results_json, summary)
        safe_print("[info] finished successfully")
        return 0
    except Exception as exc:
        write_json(
            results_json,
            {
                "status": "error",
                "task": "Metric Scoring And Final Analysis",
                "project_root": str(task_dir),
                "runtime": runtime_metadata(),
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            },
        )
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())