#!/usr/bin/env python3
import csv
import json
import math
import os
import re
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


PRIMARY_METHODS = [
    "retrieval_only",
    "intrinsic_verify",
    "metadata_verify",
    "evidence_aware",
]

DISPLAY_NAMES = {
    "retrieval_only": "Retrieval-only",
    "intrinsic_verify": "Intrinsic self-verification",
    "metadata_verify": "Metadata-aware verification",
    "evidence_aware": "Passage-aware verification",
}

DOMAIN_DISPLAY = {
    "biomedical_nlp": "Biomedical NLP",
    "machine_learning": "Machine Learning",
    "software_engineering": "Software Engineering",
}

LABEL_ORDER = ["supported", "partial", "unsupported", "fabricated", "abstained"]
BOOTSTRAP_SAMPLES = 4000
BOOTSTRAP_SEED = 7
MATCH_TOLERANCE = 5e-4


def log(message):
    print(message, flush=True)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def safe_float(value, default=None):
    try:
        if value is None:
            return default
        if isinstance(value, str) and not value.strip():
            return default
        result = float(value)
        if math.isnan(result):
            return default
        return result
    except Exception:
        return default


def safe_int(value, default=0):
    try:
        if value is None:
            return default
        if isinstance(value, str) and not value.strip():
            return default
        return int(float(value))
    except Exception:
        return default


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def slugify(text):
    text = normalize_text(text).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def coerce_bool(value):
    if isinstance(value, bool):
        return value
    text = normalize_text(value).lower()
    if text in {"1", "true", "t", "yes", "y"}:
        return True
    if text in {"0", "false", "f", "no", "n", ""}:
        return False
    return False


def ensure_column(df, column, default):
    if column not in df.columns:
        df[column] = default
    else:
        df[column] = df[column].where(~df[column].isna(), default)
    return df[column]


def normalize_regime(value):
    key = slugify(value)
    aliases = {
        "retrieval_only": "retrieval_only",
        "retrieval_only_generation": "retrieval_only",
        "retrieval_only_writer": "retrieval_only",
        "intrinsic": "intrinsic_verify",
        "intrinsic_verify": "intrinsic_verify",
        "intrinsic_verification": "intrinsic_verify",
        "intrinsic_self_verification": "intrinsic_verify",
        "metadata_aware": "metadata_verify",
        "metadata_aware_verification": "metadata_verify",
        "metadata_only_verify": "metadata_verify",
        "metadata_verify": "metadata_verify",
        "passage_aware": "evidence_aware",
        "passage_aware_verification": "evidence_aware",
        "evidence_aware": "evidence_aware",
        "evidence_aware_verification": "evidence_aware",
        "passage_plus_metadata": "evidence_aware",
    }
    return aliases.get(key, key)


def normalize_label(value):
    key = slugify(value)
    aliases = {
        "supported": "supported",
        "support": "supported",
        "full_support": "supported",
        "fully_supported": "supported",
        "partial": "partial",
        "partial_support": "partial",
        "partially_supported": "partial",
        "synthesis_required": "partial",
        "unsupported": "unsupported",
        "not_supported": "unsupported",
        "real_but_unsupported": "unsupported",
        "fabricated": "fabricated",
        "hallucinated": "fabricated",
        "fake": "fabricated",
        "invalid": "fabricated",
        "wrong_paper": "fabricated",
        "metadata_error": "fabricated",
        "abstain": "abstained",
        "abstained": "abstained",
        "missing": "abstained",
        "missing_citation": "abstained",
        "no_citation": "abstained",
        "withheld": "abstained",
    }
    return aliases.get(key, key)


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path):
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_no} of {path}: {exc}") from exc
    return rows


def to_serializable_records(df):
    if df is None or df.empty:
        return []
    return df.replace({np.nan: None}).to_dict(orient="records")


def extract_run_ids(path_text):
    if not path_text:
        return []
    found = re.findall(r"(rev\d+_task_\d+|task_\d+)", str(path_text))
    seen = []
    for item in found:
        if item not in seen:
            seen.append(item)
    return seen


def candidate_roots(start_dir):
    start_dir = Path(start_dir).resolve()
    roots = [start_dir]
    roots.extend(list(start_dir.parents[:6]))
    unique = []
    seen = set()
    for root in roots:
        key = str(root)
        if key not in seen and root.exists():
            seen.add(key)
            unique.append(root)
    return unique


def collect_matching_files(start_dir, names=None, suffixes=None, required_substrings=None, max_results=500):
    names = set(names or [])
    suffixes = set(suffixes or [])
    required_substrings = [s.replace("\\", "/") for s in (required_substrings or [])]
    matches = []
    for root in candidate_roots(start_dir):
        try:
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                if names and path.name not in names:
                    continue
                if suffixes and path.suffix.lower() not in suffixes:
                    continue
                path_str = str(path).replace("\\", "/")
                if required_substrings and not all(s in path_str for s in required_substrings):
                    continue
                matches.append(path.resolve())
                if len(matches) >= max_results:
                    break
        except Exception:
            continue
        if len(matches) >= max_results:
            break
    unique = []
    seen = set()
    for path in sorted(matches, key=lambda p: (len(str(p)), str(p))):
        key = str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def pick_best_path(paths, preferred_patterns=None):
    preferred_patterns = preferred_patterns or []
    if not paths:
        return None
    scored = []
    for path in paths:
        score = 0
        path_str = str(path).replace("\\", "/")
        for i, pattern in enumerate(preferred_patterns):
            if pattern in path_str:
                score -= (1000 - i)
        scored.append((score, len(path_str), path_str, path))
    scored.sort()
    return scored[0][3]


def discover_inputs(cwd):
    discovered = {
        "cwd": str(cwd),
        "slot_candidates": [],
        "prompt_summary_candidates": [],
        "prompts_jsonl": None,
        "reference_pools_jsonl": None,
        "comparison_files": [],
        "tex_files": [],
        "paper_blueprint_md": None,
        "annotation_candidates": [],
    }

    slot_candidates = []
    slot_candidates.extend(
        collect_matching_files(
            cwd,
            names={"all_methods_slot_results.csv"},
            required_substrings=["citation-self-verification"],
        )
    )
    slot_candidates.extend(
        collect_matching_files(
            cwd,
            names={"slot_results.csv"},
            required_substrings=["citation-self-verification"],
        )
    )
    slot_candidates.extend(
        collect_matching_files(
            cwd,
            suffixes={".csv"},
            required_substrings=["citation-self-verification", "per_regime"],
        )
    )
    slot_candidates = [
        p
        for p in slot_candidates
        if p.name.endswith("_slots.csv") or p.name in {"all_methods_slot_results.csv", "slot_results.csv"}
    ]
    discovered["slot_candidates"] = [str(p) for p in slot_candidates]

    prompt_summary_candidates = []
    prompt_summary_candidates.extend(
        collect_matching_files(
            cwd,
            names={"all_methods_prompt_summary.csv", "prompt_summary.csv"},
            required_substrings=["citation-self-verification"],
        )
    )
    discovered["prompt_summary_candidates"] = [str(p) for p in prompt_summary_candidates]

    prompts_files = collect_matching_files(
        cwd,
        names={"prompts.jsonl"},
        required_substrings=["citation-self-verification", "data", "benchmark"],
    )
    discovered["prompts_jsonl"] = str(pick_best_path(prompts_files, ["task_03", "task_02"])) if prompts_files else None

    ref_pool_files = collect_matching_files(
        cwd,
        names={"reference_pools.jsonl"},
        required_substrings=["citation-self-verification", "data", "benchmark"],
    )
    discovered["reference_pools_jsonl"] = str(pick_best_path(ref_pool_files, ["task_03", "task_02"])) if ref_pool_files else None

    comparison_files = []
    comparison_files.extend(
        collect_matching_files(
            cwd,
            names={
                "main_results_table.json",
                "main_results_table.csv",
                "final_metrics.json",
                "final_metrics.csv",
                "comparison_table.json",
                "anchor_condition_summary.json",
                "condition_summary.json",
            },
            required_substrings=["citation-self-verification"],
        )
    )
    discovered["comparison_files"] = [str(p) for p in comparison_files]

    tex_files = collect_matching_files(
        cwd,
        suffixes={".tex"},
        required_substrings=["citation-self-verification", "writing"],
        max_results=300,
    )
    discovered["tex_files"] = [str(p) for p in tex_files if p.name in {"experiments.tex", "discussion.tex", "main.tex"}]

    blueprint = collect_matching_files(
        cwd,
        names={"PAPER_BLUEPRINT.md"},
        required_substrings=["citation-self-verification"],
    )
    discovered["paper_blueprint_md"] = str(blueprint[0]) if blueprint else None

    annotation_candidates = []
    annotation_candidates.extend(prompt_summary_candidates)
    annotation_candidates.extend(
        collect_matching_files(
            cwd,
            suffixes={".csv", ".json", ".jsonl"},
            required_substrings=["citation-self-verification"],
            max_results=400,
        )
    )
    filtered_annotation_candidates = []
    for path in annotation_candidates:
        name = path.name.lower()
        if any(token in name for token in ["useful", "usefulness", "annotation", "adjudication", "human", "eval"]):
            filtered_annotation_candidates.append(path)
    discovered["annotation_candidates"] = [str(p) for p in filtered_annotation_candidates[:200]]

    return discovered


def load_slot_results(discovered):
    candidates = [Path(p) for p in discovered.get("slot_candidates", [])]
    if not candidates:
        raise FileNotFoundError("No slot-level result CSV files were found.")

    priority = [
        "all_methods_slot_results.csv",
        "/runs/slots/slot_results.csv",
        "/per_regime/evidence_aware_slots.csv",
        "/per_regime/intrinsic_verify_slots.csv",
        "/per_regime/metadata_verify_slots.csv",
        "/per_regime/retrieval_only_slots.csv",
    ]
    aggregate_candidates = [p for p in candidates if p.name in {"all_methods_slot_results.csv", "slot_results.csv"}]
    selected = pick_best_path(aggregate_candidates, priority)

    frames = []
    source_mode = None

    if selected is not None:
        source_mode = "single_aggregate_file"
        log(f"Loading slot results from {selected}")
        df = pd.read_csv(selected)
        df["__artifact_path__"] = str(selected)
        frames.append(df)
    else:
        source_mode = "combined_per_regime_files"
        per_regime = [p for p in candidates if p.name.endswith("_slots.csv")]
        if not per_regime:
            raise FileNotFoundError("No usable slot-level CSV file was found.")
        for path in sorted(per_regime):
            log(f"Loading per-regime slot results from {path}")
            df = pd.read_csv(path)
            df["__artifact_path__"] = str(path)
            frames.append(df)

    raw = pd.concat(frames, ignore_index=True)
    if raw.empty:
        raise ValueError("Slot-level result table is empty.")

    if "final_label" in raw.columns:
        raw["label"] = raw["final_label"].where(raw["final_label"].notna() & (raw["final_label"].astype(str).str.strip() != ""), raw.get("label"))
    if "label" not in raw.columns:
        raise ValueError("Slot-level result files do not contain a label or final_label column.")
    if "regime" not in raw.columns or "prompt_id" not in raw.columns:
        raise ValueError("Slot-level result files must contain prompt_id and regime columns.")

    raw = raw.copy()
    raw["prompt_id"] = raw["prompt_id"].astype(str)
    ensure_column(raw, "claim_id", "")
    ensure_column(raw, "citation_slot", -1)
    ensure_column(raw, "reference_id", "")
    ensure_column(raw, "source_file", raw["__artifact_path__"])
    ensure_column(raw, "domain", "unknown")
    ensure_column(raw, "topic_title", "")
    ensure_column(raw, "prompt_style", "")
    ensure_column(raw, "reference_pool_id", "")
    ensure_column(raw, "prompt_text", "")
    ensure_column(raw, "application_context", "")
    ensure_column(raw, "fabrication_subtype", "")
    ensure_column(raw, "label_source", "unknown")
    ensure_column(raw, "used_metadata", False)
    ensure_column(raw, "used_passages", False)

    raw["citation_slot"] = pd.to_numeric(raw["citation_slot"], errors="coerce").fillna(-1).astype(int)
    raw["regime"] = raw["regime"].map(normalize_regime)
    raw["label"] = raw["label"].map(normalize_label)
    raw["domain"] = raw["domain"].map(lambda x: slugify(x) if normalize_text(x) else "unknown")
    raw["source_file"] = raw["source_file"].astype(str)
    raw["reference_id"] = raw["reference_id"].fillna("").astype(str)
    raw["claim_id"] = raw["claim_id"].fillna("").astype(str)
    raw["used_metadata"] = raw["used_metadata"].map(coerce_bool)
    raw["used_passages"] = raw["used_passages"].map(coerce_bool)
    raw["domain_display"] = raw["domain"].map(lambda x: DOMAIN_DISPLAY.get(x, x.replace("_", " ").title()))

    raw = raw[raw["regime"].isin(PRIMARY_METHODS)].copy()
    raw = raw[raw["label"].isin(LABEL_ORDER)].copy()
    if raw.empty:
        raise ValueError("No rows remained after filtering to the four primary methods and canonical labels.")

    dedupe_cols = ["prompt_id", "claim_id", "citation_slot", "regime"]
    raw["__non_null_count__"] = raw.notna().sum(axis=1)
    raw = raw.sort_values(dedupe_cols + ["__non_null_count__"], ascending=[True, True, True, True, False])
    raw = raw.drop_duplicates(subset=dedupe_cols, keep="first").drop(columns=["__non_null_count__"])

    metadata = {
        "slot_source_mode": source_mode,
        "selected_aggregate_file": str(selected) if selected else None,
        "loaded_files": [str(p) for p in (aggregate_candidates if selected else [Path(f["__artifact_path__"].iloc[0]) for f in frames])],
        "row_count": int(len(raw)),
        "methods_present": sorted(raw["regime"].dropna().unique().tolist()),
        "prompts_present": int(raw["prompt_id"].nunique()),
    }
    return raw.reset_index(drop=True), metadata


def load_prompt_metadata(path_str):
    if not path_str:
        return pd.DataFrame()
    path = Path(path_str)
    if not path.is_file():
        return pd.DataFrame()

    log(f"Loading prompt metadata from {path}")
    rows = read_jsonl(path)
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    if "prompt_id" not in df.columns:
        return pd.DataFrame()

    df = df.copy()
    df["prompt_id"] = df["prompt_id"].astype(str)
    ensure_column(df, "domain", "unknown")
    ensure_column(df, "domain_label", "")
    ensure_column(df, "topic_title", "")
    ensure_column(df, "prompt_style", "")
    ensure_column(df, "reference_pool_id", "")
    ensure_column(df, "prompt", "")
    ensure_column(df, "application_context", "")
    ensure_column(df, "expected_relevant_reference_count", np.nan)
    df["domain"] = df["domain"].map(lambda x: slugify(x) if normalize_text(x) else "unknown")
    return df[
        [
            "prompt_id",
            "domain",
            "domain_label",
            "topic_title",
            "prompt_style",
            "reference_pool_id",
            "prompt",
            "application_context",
            "expected_relevant_reference_count",
        ]
    ].drop_duplicates(subset=["prompt_id"])


def merge_prompt_metadata(slot_df, prompt_meta):
    if prompt_meta is None or prompt_meta.empty:
        return slot_df.copy()

    merged = slot_df.merge(prompt_meta, on="prompt_id", how="left", suffixes=("", "_prompt"))
    fill_pairs = [
        ("domain", "domain_prompt"),
        ("topic_title", "topic_title_prompt"),
        ("prompt_style", "prompt_style_prompt"),
        ("reference_pool_id", "reference_pool_id_prompt"),
        ("prompt_text", "prompt"),
        ("application_context", "application_context_prompt"),
    ]
    for left_col, right_col in fill_pairs:
        if right_col in merged.columns:
            merged[left_col] = merged[left_col].replace("", np.nan).fillna(merged[right_col])
    if "domain_label" in merged.columns:
        merged["domain_display"] = merged["domain_label"].replace("", np.nan).fillna(
            merged["domain"].map(lambda x: DOMAIN_DISPLAY.get(x, x.replace("_", " ").title()))
        )
    keep_cols = [c for c in merged.columns if not c.endswith("_prompt")]
    return merged[keep_cols]


def add_metric_components(slot_df):
    df = slot_df.copy()
    df["strict_support_credit"] = (df["label"] == "supported").astype(float)
    df["support_credit"] = np.where(df["label"] == "supported", 1.0, np.where(df["label"] == "partial", 0.5, 0.0))
    df["supported_flag"] = (df["label"] == "supported").astype(int)
    df["partial_flag"] = (df["label"] == "partial").astype(int)
    df["unsupported_flag"] = (df["label"] == "unsupported").astype(int)
    df["fabricated_flag"] = (df["label"] == "fabricated").astype(int)
    df["abstained_flag"] = (df["label"] == "abstained").astype(int)
    df["emitted_flag"] = (df["label"] != "abstained").astype(int)
    return df


def compute_revision_flags(slot_df):
    df = slot_df.copy()
    key_cols = ["prompt_id", "claim_id", "citation_slot"]
    baseline = df[df["regime"] == "retrieval_only"][key_cols + ["label", "reference_id"]].copy()
    baseline = baseline.rename(columns={"label": "baseline_label", "reference_id": "baseline_reference_id"})
    merged = df.merge(baseline, on=key_cols, how="left")
    current_ref = merged["reference_id"].fillna("").astype(str)
    baseline_ref = merged["baseline_reference_id"].fillna("").astype(str)
    current_label = merged["label"].fillna("").astype(str)
    baseline_label = merged["baseline_label"].fillna("").astype(str)

    merged["baseline_available"] = baseline_label != ""
    merged["revision_reference_changed"] = merged["baseline_available"] & (current_ref != baseline_ref)
    merged["revision_label_changed"] = merged["baseline_available"] & (current_label != baseline_label)
    merged["revised_vs_retrieval"] = merged["baseline_available"] & (
        merged["revision_reference_changed"] | merged["revision_label_changed"]
    )
    merged.loc[merged["regime"] == "retrieval_only", ["revision_reference_changed", "revision_label_changed", "revised_vs_retrieval"]] = False
    return merged


def build_prompt_table(slot_df):
    group_cols = [
        "prompt_id",
        "regime",
        "domain",
        "domain_display",
        "topic_title",
        "prompt_style",
        "reference_pool_id",
        "prompt_text",
        "application_context",
    ]
    count_df = (
        slot_df.groupby(group_cols + ["label"], dropna=False)
        .size()
        .rename("count")
        .reset_index()
    )
    pivot = count_df.pivot_table(
        index=group_cols,
        columns="label",
        values="count",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    for label in LABEL_ORDER:
        if label not in pivot.columns:
            pivot[label] = 0

    pivot["total_slots"] = pivot[LABEL_ORDER].sum(axis=1).astype(int)
    emitted = (pivot["total_slots"] - pivot["abstained"]).replace(0, np.nan)

    pivot["supported_count"] = pivot["supported"].astype(int)
    pivot["partial_count"] = pivot["partial"].astype(int)
    pivot["unsupported_count"] = pivot["unsupported"].astype(int)
    pivot["fabricated_count"] = pivot["fabricated"].astype(int)
    pivot["abstained_count"] = pivot["abstained"].astype(int)

    total = pivot["total_slots"].replace(0, np.nan)
    pivot["strict_support_rate"] = (pivot["supported"] / total).fillna(0.0)
    pivot["support_rate"] = ((pivot["supported"] + 0.5 * pivot["partial"]) / total).fillna(0.0)
    pivot["fabricated_citation_rate"] = (pivot["fabricated"] / total).fillna(0.0)
    pivot["abstention_rate"] = (pivot["abstained"] / total).fillna(0.0)
    pivot["coverage"] = 1.0 - pivot["abstention_rate"]
    pivot["correctness_given_emitted"] = ((pivot["supported"] + 0.5 * pivot["partial"]) / emitted).fillna(0.0)
    pivot["usefulness"] = pivot["coverage"] * pivot["correctness_given_emitted"]
    pivot["usefulness_proxy"] = pivot["usefulness"]

    revision = (
        slot_df.groupby(group_cols, dropna=False)
        .agg(
            comparable_slots=("baseline_available", "sum"),
            revised_slots=("revised_vs_retrieval", "sum"),
            revised_reference_slots=("revision_reference_changed", "sum"),
            revised_label_slots=("revision_label_changed", "sum"),
        )
        .reset_index()
    )
    prompt_df = pivot.merge(revision, on=group_cols, how="left")
    comparable = prompt_df["comparable_slots"].replace(0, np.nan)
    prompt_df["revision_rate"] = (prompt_df["revised_slots"] / comparable).fillna(0.0)
    prompt_df["revision_reference_rate"] = (prompt_df["revised_reference_slots"] / comparable).fillna(0.0)
    prompt_df["revision_label_rate"] = (prompt_df["revised_label_slots"] / comparable).fillna(0.0)
    prompt_df.loc[prompt_df["regime"] == "retrieval_only", ["revision_rate", "revision_reference_rate", "revision_label_rate"]] = 0.0

    desired = [
        "prompt_id",
        "regime",
        "domain",
        "domain_display",
        "topic_title",
        "prompt_style",
        "reference_pool_id",
        "prompt_text",
        "application_context",
        "total_slots",
        "supported_count",
        "partial_count",
        "unsupported_count",
        "fabricated_count",
        "abstained_count",
        "strict_support_rate",
        "support_rate",
        "fabricated_citation_rate",
        "abstention_rate",
        "coverage",
        "correctness_given_emitted",
        "usefulness",
        "usefulness_proxy",
        "revision_rate",
        "revision_reference_rate",
        "revision_label_rate",
        "comparable_slots",
        "revised_slots",
        "revised_reference_slots",
        "revised_label_slots",
    ]
    return prompt_df[desired].sort_values(["regime", "prompt_id"]).reset_index(drop=True)


def maybe_load_paragraph_usefulness(discovered, prompt_df):
    candidates = [Path(p) for p in discovered.get("annotation_candidates", [])]
    if not candidates or prompt_df.empty:
        prompt_df = prompt_df.copy()
        prompt_df["paragraph_usefulness"] = np.nan
        return prompt_df, {"source": None, "matched_rows": 0, "note": "No annotation candidates found."}

    candidate_columns = [
        "paragraph_usefulness",
        "usefulness",
        "usefulness_score",
        "paragraph_usefulness_score",
        "human_usefulness",
        "useful_score",
    ]

    for path in candidates:
        try:
            if path.suffix.lower() == ".csv":
                sample = pd.read_csv(path, nrows=5)
            elif path.suffix.lower() == ".jsonl":
                rows = read_jsonl(path)
                sample = pd.DataFrame(rows[:5]) if rows else pd.DataFrame()
            elif path.suffix.lower() == ".json":
                data = read_json(path)
                if isinstance(data, list):
                    sample = pd.DataFrame(data[:5])
                elif isinstance(data, dict) and "rows" in data and isinstance(data["rows"], list):
                    sample = pd.DataFrame(data["rows"][:5])
                else:
                    sample = pd.DataFrame()
            else:
                continue
        except Exception:
            continue

        if sample.empty or "prompt_id" not in sample.columns:
            continue

        chosen_col = None
        for col in sample.columns:
            if slugify(col) in {slugify(c) for c in candidate_columns}:
                chosen_col = col
                break
        if chosen_col is None:
            continue

        try:
            if path.suffix.lower() == ".csv":
                full = pd.read_csv(path)
            elif path.suffix.lower() == ".jsonl":
                full = pd.DataFrame(read_jsonl(path))
            else:
                data = read_json(path)
                if isinstance(data, list):
                    full = pd.DataFrame(data)
                elif isinstance(data, dict) and "rows" in data and isinstance(data["rows"], list):
                    full = pd.DataFrame(data["rows"])
                else:
                    continue
        except Exception:
            continue

        if full.empty or "prompt_id" not in full.columns:
            continue

        join_cols = ["prompt_id"]
        if "regime" in full.columns and full["regime"].notna().any():
            join_cols.append("regime")
            full["regime"] = full["regime"].map(normalize_regime)

        annotation_df = full[join_cols + [chosen_col]].copy()
        annotation_df["prompt_id"] = annotation_df["prompt_id"].astype(str)
        annotation_df["paragraph_usefulness"] = pd.to_numeric(annotation_df[chosen_col], errors="coerce")
        annotation_df = annotation_df.dropna(subset=["paragraph_usefulness"])
        if annotation_df.empty:
            continue

        merged = prompt_df.merge(annotation_df[join_cols + ["paragraph_usefulness"]], on=join_cols, how="left")
        matched_rows = int(merged["paragraph_usefulness"].notna().sum())
        if matched_rows > 0:
            return merged, {
                "source": str(path),
                "source_column": chosen_col,
                "matched_rows": matched_rows,
                "note": "Loaded paragraph usefulness annotation.",
            }

    prompt_df = prompt_df.copy()
    prompt_df["paragraph_usefulness"] = np.nan
    return prompt_df, {"source": None, "matched_rows": 0, "note": "No usable paragraph usefulness annotation found."}


def bootstrap_mean_ci(values, n_boot=BOOTSTRAP_SAMPLES, seed=BOOTSTRAP_SEED):
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return {"mean": None, "ci_low": None, "ci_high": None}
    if arr.size == 1:
        val = float(arr[0])
        return {"mean": val, "ci_low": val, "ci_high": val}
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, arr.size, size=(n_boot, arr.size))
    samples = arr[indices]
    means = samples.mean(axis=1)
    return {
        "mean": float(arr.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
    }


def summarize_prompt_metrics(slot_df, prompt_df, group_cols):
    metric_names = [
        "support_rate",
        "strict_support_rate",
        "fabricated_citation_rate",
        "abstention_rate",
        "coverage",
        "correctness_given_emitted",
        "usefulness",
        "revision_rate",
    ]
    if "paragraph_usefulness" in prompt_df.columns:
        metric_names.append("paragraph_usefulness")

    rows = []
    slot_grouped = slot_df.groupby(group_cols, dropna=False)
    prompt_grouped = prompt_df.groupby(group_cols, dropna=False)

    for key, prompt_subset in prompt_grouped:
        if not isinstance(key, tuple):
            key = (key,)
        row = dict(zip(group_cols, key))
        slot_subset = slot_grouped.get_group(key)

        row["display_regime"] = DISPLAY_NAMES.get(row.get("regime", ""), row.get("regime", ""))
        if "domain" in row:
            row["display_domain"] = DOMAIN_DISPLAY.get(row["domain"], row["domain"].replace("_", " ").title())

        row["num_prompts"] = int(prompt_subset["prompt_id"].nunique())
        row["slot_count"] = int(len(slot_subset))
        row["supported_count"] = int((slot_subset["label"] == "supported").sum())
        row["partial_count"] = int((slot_subset["label"] == "partial").sum())
        row["unsupported_count"] = int((slot_subset["label"] == "unsupported").sum())
        row["fabricated_count"] = int((slot_subset["label"] == "fabricated").sum())
        row["abstained_count"] = int((slot_subset["label"] == "abstained").sum())

        for metric in metric_names:
            ci = bootstrap_mean_ci(prompt_subset[metric].to_numpy(dtype=float))
            row[f"{metric}_mean"] = ci["mean"]
            row[f"{metric}_ci_low"] = ci["ci_low"]
            row[f"{metric}_ci_high"] = ci["ci_high"]
        rows.append(row)

    if not rows:
        return pd.DataFrame()

    summary = pd.DataFrame(rows)
    return summary.sort_values(group_cols).reset_index(drop=True)


def build_metric_definitions():
    return {
        "resampling_unit": "prompt",
        "primary_methods": PRIMARY_METHODS,
        "citation_level_label_set": LABEL_ORDER,
        "metrics": {
            "strict_support_rate": {
                "formula": "supported_count / total_slots",
                "level": "per prompt, then mean across prompts",
                "notes": "Only fully supported citations receive credit.",
            },
            "support_rate": {
                "formula": "(supported_count + 0.5 * partial_count) / total_slots",
                "level": "per prompt, then mean across prompts",
                "notes": "Partial support receives half credit.",
            },
            "fabricated_citation_rate": {
                "formula": "fabricated_count / total_slots",
                "level": "per prompt, then mean across prompts",
                "notes": "Counts fabricated or invalid citations.",
            },
            "abstention_rate": {
                "formula": "abstained_count / total_slots",
                "level": "per prompt, then mean across prompts",
                "notes": "Tracks withheld or missing citations separately from correctness.",
            },
            "coverage": {
                "formula": "1 - abstention_rate",
                "level": "per prompt, then mean across prompts",
                "notes": "Fraction of citation slots where a citation was emitted.",
            },
            "correctness_given_emitted": {
                "formula": "(supported_count + 0.5 * partial_count) / (total_slots - abstained_count)",
                "level": "per prompt, then mean across prompts",
                "notes": "Defined as 0 when no citation is emitted.",
            },
            "usefulness": {
                "formula": "coverage * correctness_given_emitted",
                "level": "per prompt, then mean across prompts",
                "notes": "Under the released schema this equals support_rate exactly.",
            },
            "revision_rate": {
                "formula": "changed_slots_vs_retrieval_only / comparable_slots_vs_retrieval_only",
                "level": "per prompt, then mean across prompts",
                "notes": "A slot is revised if its adjudicated label or cited reference differs from retrieval-only for the same prompt_id, claim_id, citation_slot.",
            },
            "paragraph_usefulness": {
                "formula": "external annotation score where available",
                "level": "per prompt, then mean across prompts",
                "notes": "Optional. Left null when no external usefulness annotation is discoverable.",
            },
        },
    }


def canonical_metric_lookup(summary_df):
    lookup = {}
    if summary_df is None or summary_df.empty:
        return lookup
    metrics = [
        "support_rate",
        "strict_support_rate",
        "fabricated_citation_rate",
        "abstention_rate",
        "coverage",
        "correctness_given_emitted",
        "usefulness",
        "revision_rate",
        "paragraph_usefulness",
    ]
    for row in summary_df.to_dict(orient="records"):
        regime = row["regime"]
        for metric in metrics:
            key = f"{metric}_mean"
            if key in row:
                lookup[(regime, metric)] = safe_float(row.get(key))
    return lookup


def extract_metric_rows_from_table(path):
    path = Path(path)
    rows = []

    field_aliases = {
        "support_rate_mean": "support_rate",
        "mean_support_rate": "support_rate",
        "support_rate": "support_rate",
        "strict_support_rate_mean": "strict_support_rate",
        "mean_strict_support_rate": "strict_support_rate",
        "strict_support_rate": "strict_support_rate",
        "fabricated_citation_rate_mean": "fabricated_citation_rate",
        "mean_fabricated_citation_rate": "fabricated_citation_rate",
        "mean_fabricated_rate": "fabricated_citation_rate",
        "fabricated_citation_rate": "fabricated_citation_rate",
        "fabrication_rate": "fabricated_citation_rate",
        "abstention_rate_mean": "abstention_rate",
        "mean_abstention_rate": "abstention_rate",
        "abstention_rate": "abstention_rate",
        "coverage_mean": "coverage",
        "mean_coverage": "coverage",
        "coverage": "coverage",
        "correctness_given_emitted_mean": "correctness_given_emitted",
        "mean_correctness_given_emitted": "correctness_given_emitted",
        "correctness_given_emitted": "correctness_given_emitted",
        "usefulness_mean": "usefulness",
        "mean_usefulness": "usefulness",
        "mean_usefulness_proxy": "usefulness",
        "usefulness": "usefulness",
        "usefulness_proxy": "usefulness",
        "revision_rate_mean": "revision_rate",
        "mean_revision_rate": "revision_rate",
        "revision_rate": "revision_rate",
        "paragraph_usefulness_mean": "paragraph_usefulness",
        "mean_paragraph_usefulness": "paragraph_usefulness",
        "paragraph_usefulness": "paragraph_usefulness",
    }

    source_type = "comparison_artifact"
    lower_name = path.name.lower()
    if "anchor" in lower_name or "condition_summary" in lower_name:
        source_type = "legacy_anchor_artifact"
    elif "main_results_table" in lower_name or "final_metrics" in lower_name:
        source_type = "manuscript_export_table"

    try:
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path)
            records = df.to_dict(orient="records")
        elif path.suffix.lower() == ".json":
            data = read_json(path)
            if isinstance(data, list):
                records = data
            elif isinstance(data, dict):
                if all(isinstance(v, dict) for v in data.values()):
                    records = []
                    for regime_key, payload in data.items():
                        payload = dict(payload)
                        payload["regime"] = regime_key
                        records.append(payload)
                elif "rows" in data and isinstance(data["rows"], list):
                    records = data["rows"]
                else:
                    records = [data]
            else:
                records = []
        else:
            return pd.DataFrame()
    except Exception:
        return pd.DataFrame()

    for item in records:
        if not isinstance(item, dict):
            continue
        regime = normalize_regime(item.get("regime"))
        if regime not in PRIMARY_METHODS:
            continue
        for field, metric in field_aliases.items():
            if field not in item:
                continue
            value = safe_float(item.get(field))
            if value is None:
                continue
            rows.append(
                {
                    "source_type": source_type,
                    "source_name": path.name,
                    "source_path": str(path),
                    "regime": regime,
                    "metric": metric,
                    "reported_value": value,
                }
            )

    return pd.DataFrame(rows).drop_duplicates(subset=["source_path", "regime", "metric", "reported_value"])


def extract_blueprint_metrics(path_str):
    if not path_str:
        return pd.DataFrame()
    path = Path(path_str)
    if not path.is_file():
        return pd.DataFrame()

    text = path.read_text(encoding="utf-8", errors="ignore")
    patterns = [
        (
            "fabricated_citation_rate",
            re.compile(
                r"fabricated citations to (?P<evidence>0\.\d+), compared with (?P<retrieval>0\.\d+) for retrieval-only generation, (?P<intrinsic>0\.\d+) for intrinsic self-verification, and (?P<metadata>0\.\d+) for metadata-aware verification",
                re.IGNORECASE,
            ),
            {
                "evidence": "evidence_aware",
                "retrieval": "retrieval_only",
                "intrinsic": "intrinsic_verify",
                "metadata": "metadata_verify",
            },
        ),
        (
            "support_rate",
            re.compile(
                r"raising claim support rate from (?P<retrieval>0\.\d+) to (?P<evidence>0\.\d+)",
                re.IGNORECASE,
            ),
            {"retrieval": "retrieval_only", "evidence": "evidence_aware"},
        ),
        (
            "coverage",
            re.compile(
                r"coverage remains high at (?P<evidence>0\.\d+) .*? close to the (?P<retrieval>0\.\d+) coverage",
                re.IGNORECASE,
            ),
            {"evidence": "evidence_aware", "retrieval": "retrieval_only"},
        ),
        (
            "abstention_rate",
            re.compile(r"abstention .*? at (?P<evidence>0\.\d+)", re.IGNORECASE),
            {"evidence": "evidence_aware"},
        ),
    ]

    rows = []
    seen = set()
    for metric, pattern, mapping in patterns:
        for match in pattern.finditer(text):
            for group_name, regime in mapping.items():
                value = safe_float(match.group(group_name))
                key = (regime, metric, value)
                if value is None or key in seen:
                    continue
                seen.add(key)
                rows.append(
                    {
                        "source_type": "manuscript_blueprint_text",
                        "source_name": path.name,
                        "source_path": str(path),
                        "regime": regime,
                        "metric": metric,
                        "reported_value": value,
                    }
                )
    return pd.DataFrame(rows)


def build_discrepancy_report(recomputed_summary_df, discovered):
    external_frames = []
    for path in discovered.get("comparison_files", []):
        frame = extract_metric_rows_from_table(path)
        if frame is not None and not frame.empty:
            external_frames.append(frame)
    blueprint_frame = extract_blueprint_metrics(discovered.get("paper_blueprint_md"))
    if blueprint_frame is not None and not blueprint_frame.empty:
        external_frames.append(blueprint_frame)

    if not external_frames:
        return pd.DataFrame()

    report = pd.concat(external_frames, ignore_index=True)
    lookup = canonical_metric_lookup(recomputed_summary_df)
    report["recomputed_value"] = report.apply(lambda r: lookup.get((r["regime"], r["metric"])), axis=1)
    report["absolute_difference"] = report.apply(
        lambda r: abs(r["reported_value"] - r["recomputed_value"])
        if r["recomputed_value"] is not None and pd.notna(r["recomputed_value"])
        else np.nan,
        axis=1,
    )
    report["matched_within_tolerance"] = report["absolute_difference"].apply(
        lambda x: bool(pd.notna(x) and x <= MATCH_TOLERANCE)
    )

    explanations = []
    for row in report.to_dict(orient="records"):
        if row["matched_within_tolerance"]:
            explanations.append("Matches canonical recomputation.")
        elif row["source_type"] == "legacy_anchor_artifact":
            explanations.append("Legacy artifact uses a different pre-adjudication or non-canonical metric definition.")
        elif row["source_type"] == "manuscript_export_table":
            explanations.append("Manuscript export table value differs from the canonical slot-based recomputation.")
        else:
            explanations.append("Text-reported headline number differs from the canonical slot-based recomputation.")
    report["explanation"] = explanations
    report = report.sort_values(
        ["matched_within_tolerance", "source_type", "regime", "metric", "source_path"],
        ascending=[True, True, True, True, True],
    ).reset_index(drop=True)
    return report


def render_discrepancy_text(report_df):
    if report_df is None or report_df.empty:
        return "No manuscript comparison sources were found.\n"

    lines = []
    total = int(len(report_df))
    matched = int(report_df["matched_within_tolerance"].sum())
    mismatched = total - matched
    lines.append("Canonical Metric Audit")
    lines.append("")
    lines.append(f"Compared values: {total}")
    lines.append(f"Matched within tolerance: {matched}")
    lines.append(f"Mismatched: {mismatched}")
    lines.append("")

    divergent = report_df[~report_df["matched_within_tolerance"]]
    if divergent.empty:
        lines.append("All discovered comparison values matched.")
        return "\n".join(lines) + "\n"

    lines.append("Mismatches")
    lines.append("")
    for row in divergent.to_dict(orient="records"):
        reported = row["reported_value"]
        recomputed = row["recomputed_value"]
        diff = row["absolute_difference"]
        lines.append(
            f"- {row['source_type']} | {row['source_name']} | {row['regime']} | {row['metric']} | "
            f"reported={reported:.6f} | recomputed={recomputed:.6f} | abs_diff={diff:.6f}"
        )
        lines.append(f"  source: {row['source_path']}")
        lines.append(f"  explanation: {row['explanation']}")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_provenance_manifest(slot_df, prompt_df, method_summary_df, discovered, slot_metadata, usefulness_info):
    prompt_sources = {}
    for row in slot_df[["prompt_id", "regime", "source_file", "__artifact_path__"]].drop_duplicates().to_dict(orient="records"):
        key = (row["prompt_id"], row["regime"])
        prompt_sources.setdefault(key, set()).add(row.get("source_file") or row.get("__artifact_path__") or "")

    metric_records = []
    metrics = [
        "support_rate",
        "strict_support_rate",
        "fabricated_citation_rate",
        "abstention_rate",
        "coverage",
        "correctness_given_emitted",
        "usefulness",
        "revision_rate",
    ]
    if "paragraph_usefulness_mean" in method_summary_df.columns:
        metrics.append("paragraph_usefulness")

    for row in method_summary_df.to_dict(orient="records"):
        regime = row["regime"]
        subset = prompt_df[prompt_df["regime"] == regime]
        source_artifacts = sorted(
            {
                str(p)
                for p in subset.merge(
                    slot_df[["prompt_id", "regime", "source_file", "__artifact_path__"]].drop_duplicates(),
                    on=["prompt_id", "regime"],
                    how="left",
                )["source_file"].dropna().astype(str).tolist()
            }
        )
        if not source_artifacts:
            source_artifacts = sorted(set(slot_df.loc[slot_df["regime"] == regime, "__artifact_path__"].astype(str).tolist()))
        run_ids = []
        for path in source_artifacts:
            for run_id in extract_run_ids(path):
                if run_id not in run_ids:
                    run_ids.append(run_id)

        for metric in metrics:
            metric_records.append(
                {
                    "regime": regime,
                    "display_regime": DISPLAY_NAMES.get(regime, regime),
                    "metric": metric,
                    "value": safe_float(row.get(f"{metric}_mean")),
                    "ci_low": safe_float(row.get(f"{metric}_ci_low")),
                    "ci_high": safe_float(row.get(f"{metric}_ci_high")),
                    "aggregation_unit": "prompt",
                    "num_prompts": int(row.get("num_prompts", 0)),
                    "slot_count": int(row.get("slot_count", 0)),
                    "source_artifacts": source_artifacts,
                    "source_run_ids": run_ids,
                    "slot_artifact_mode": slot_metadata.get("slot_source_mode"),
                    "metric_definition_file": "canonical_metric_definitions.json",
                    "per_prompt_source_file": "canonical_prompt_evaluation.csv",
                    "per_example_source_file": "canonical_per_example_evaluation.csv",
                }
            )

    prompt_records = []
    for row in prompt_df.to_dict(orient="records"):
        key = (row["prompt_id"], row["regime"])
        source_artifacts = sorted(list(prompt_sources.get(key, set())))
        run_ids = []
        for path in source_artifacts:
            for run_id in extract_run_ids(path):
                if run_id not in run_ids:
                    run_ids.append(run_id)
        prompt_records.append(
            {
                "prompt_id": row["prompt_id"],
                "regime": row["regime"],
                "domain": row["domain"],
                "source_artifacts": source_artifacts,
                "source_run_ids": run_ids,
                "total_slots": int(row["total_slots"]),
                "support_rate": safe_float(row["support_rate"]),
                "fabricated_citation_rate": safe_float(row["fabricated_citation_rate"]),
                "coverage": safe_float(row["coverage"]),
                "abstention_rate": safe_float(row["abstention_rate"]),
                "revision_rate": safe_float(row["revision_rate"]),
                "paragraph_usefulness": safe_float(row.get("paragraph_usefulness")),
            }
        )

    manifest = {
        "created_at_utc": utc_now(),
        "working_directory": str(Path(".").resolve()),
        "discovered_inputs": discovered,
        "slot_loading": slot_metadata,
        "paragraph_usefulness": usefulness_info,
        "metric_records": metric_records,
        "prompt_records": prompt_records,
    }
    return manifest


def save_outputs(slot_df, prompt_df, method_summary_df, domain_summary_df, metric_definitions, provenance_manifest, discrepancy_df):
    slot_export = slot_df.copy()
    for column in ["baseline_label", "baseline_reference_id"]:
        if column in slot_export.columns:
            slot_export = slot_export.drop(columns=[column])

    slot_export = slot_export.sort_values(["regime", "prompt_id", "citation_slot", "claim_id"]).reset_index(drop=True)
    prompt_export = prompt_df.sort_values(["regime", "prompt_id"]).reset_index(drop=True)
    method_export = method_summary_df.sort_values(["regime"]).reset_index(drop=True)
    domain_export = domain_summary_df.sort_values(["regime", "domain"]).reset_index(drop=True) if not domain_summary_df.empty else domain_summary_df

    slot_export.to_csv("canonical_per_example_evaluation.csv", index=False)
    prompt_export.to_csv("canonical_prompt_evaluation.csv", index=False)
    method_export.to_csv("reconciled_method_metrics.csv", index=False)
    if domain_export is not None and not domain_export.empty:
        domain_export.to_csv("reconciled_domain_metrics.csv", index=False)

    write_jsonl("canonical_per_example_evaluation.jsonl", to_serializable_records(slot_export))
    write_json("canonical_prompt_evaluation.json", to_serializable_records(prompt_export))
    write_json("reconciled_method_metrics.json", to_serializable_records(method_export))
    if domain_export is not None and not domain_export.empty:
        write_json("reconciled_domain_metrics.json", to_serializable_records(domain_export))

    write_json("canonical_metric_definitions.json", metric_definitions)
    write_json("provenance_manifest.json", provenance_manifest)

    if discrepancy_df is None or discrepancy_df.empty:
        empty_df = pd.DataFrame(
            columns=[
                "source_type",
                "source_name",
                "source_path",
                "regime",
                "metric",
                "reported_value",
                "recomputed_value",
                "absolute_difference",
                "matched_within_tolerance",
                "explanation",
            ]
        )
        empty_df.to_csv("discrepancy_report.csv", index=False)
        write_json("discrepancy_report.json", [])
        Path("discrepancy_report.txt").write_text("No manuscript comparison sources were found.\n", encoding="utf-8")
    else:
        discrepancy_df.to_csv("discrepancy_report.csv", index=False)
        write_json("discrepancy_report.json", to_serializable_records(discrepancy_df))
        Path("discrepancy_report.txt").write_text(render_discrepancy_text(discrepancy_df), encoding="utf-8")


def build_results_json(slot_df, prompt_df, method_summary_df, discovered, slot_metadata, usefulness_info, discrepancy_df):
    discrepancy_summary = {
        "compared_values": int(len(discrepancy_df)) if discrepancy_df is not None else 0,
        "matched_values": int(discrepancy_df["matched_within_tolerance"].sum()) if discrepancy_df is not None and not discrepancy_df.empty else 0,
        "mismatched_values": int((~discrepancy_df["matched_within_tolerance"]).sum()) if discrepancy_df is not None and not discrepancy_df.empty else 0,
    }

    outputs = {
        "per_example_csv": "canonical_per_example_evaluation.csv",
        "per_example_jsonl": "canonical_per_example_evaluation.jsonl",
        "prompt_csv": "canonical_prompt_evaluation.csv",
        "prompt_json": "canonical_prompt_evaluation.json",
        "method_csv": "reconciled_method_metrics.csv",
        "method_json": "reconciled_method_metrics.json",
        "domain_csv": "reconciled_domain_metrics.csv",
        "domain_json": "reconciled_domain_metrics.json",
        "metric_definitions": "canonical_metric_definitions.json",
        "provenance_manifest": "provenance_manifest.json",
        "discrepancy_csv": "discrepancy_report.csv",
        "discrepancy_json": "discrepancy_report.json",
        "discrepancy_txt": "discrepancy_report.txt",
        "results_json": "results.json",
    }

    payload = {
        "status": "ok",
        "created_at_utc": utc_now(),
        "working_directory": str(Path(".").resolve()),
        "inputs": {
            "discovered": discovered,
            "slot_loading": slot_metadata,
            "paragraph_usefulness": usefulness_info,
        },
        "dataset": {
            "num_prompts": int(prompt_df["prompt_id"].nunique()),
            "num_slot_rows": int(len(slot_df)),
            "methods_present": sorted(slot_df["regime"].dropna().unique().tolist()),
            "domains_present": sorted(slot_df["domain"].dropna().unique().tolist()),
        },
        "primary_method_metrics": to_serializable_records(method_summary_df),
        "discrepancy_summary": discrepancy_summary,
        "outputs": outputs,
    }
    return payload


def main():
    cwd = Path(".").resolve()
    log(f"Working directory: {cwd}")
    log("Discovering input artifacts")
    discovered = discover_inputs(cwd)

    metric_definitions = build_metric_definitions()

    log("Loading canonical slot-level artifacts")
    slot_df, slot_metadata = load_slot_results(discovered)

    log("Loading prompt metadata")
    prompt_meta = load_prompt_metadata(discovered.get("prompts_jsonl"))
    slot_df = merge_prompt_metadata(slot_df, prompt_meta)

    log("Computing per-example metric components and revision flags")
    slot_df = add_metric_components(slot_df)
    slot_df = compute_revision_flags(slot_df)

    log("Building prompt-level evaluation table")
    prompt_df = build_prompt_table(slot_df)

    log("Checking for paragraph usefulness annotations")
    prompt_df, usefulness_info = maybe_load_paragraph_usefulness(discovered, prompt_df)

    log("Summarizing metrics by method")
    method_summary_df = summarize_prompt_metrics(slot_df, prompt_df, ["regime"])
    if not method_summary_df.empty:
        method_summary_df["display_regime"] = method_summary_df["regime"].map(lambda x: DISPLAY_NAMES.get(x, x))
        ordered_cols = ["regime", "display_regime"] + [c for c in method_summary_df.columns if c not in {"regime", "display_regime"}]
        method_summary_df = method_summary_df[ordered_cols]

    log("Summarizing metrics by method and domain")
    domain_summary_df = summarize_prompt_metrics(slot_df, prompt_df, ["regime", "domain"])

    log("Building discrepancy report")
    discrepancy_df = build_discrepancy_report(method_summary_df, discovered)

    log("Building provenance manifest")
    provenance_manifest = build_provenance_manifest(
        slot_df=slot_df,
        prompt_df=prompt_df,
        method_summary_df=method_summary_df,
        discovered=discovered,
        slot_metadata=slot_metadata,
        usefulness_info=usefulness_info,
    )

    log("Writing output files")
    save_outputs(
        slot_df=slot_df,
        prompt_df=prompt_df,
        method_summary_df=method_summary_df,
        domain_summary_df=domain_summary_df,
        metric_definitions=metric_definitions,
        provenance_manifest=provenance_manifest,
        discrepancy_df=discrepancy_df,
    )

    results_payload = build_results_json(
        slot_df=slot_df,
        prompt_df=prompt_df,
        method_summary_df=method_summary_df,
        discovered=discovered,
        slot_metadata=slot_metadata,
        usefulness_info=usefulness_info,
        discrepancy_df=discrepancy_df,
    )
    write_json("results.json", results_payload)

    log("Done")
    if not method_summary_df.empty:
        for row in method_summary_df.to_dict(orient="records"):
            support = safe_float(row.get("support_rate_mean"))
            fabricated = safe_float(row.get("fabricated_citation_rate_mean"))
            coverage = safe_float(row.get("coverage_mean"))
            abstention = safe_float(row.get("abstention_rate_mean"))
            revision = safe_float(row.get("revision_rate_mean"))
            log(
                f"{row['display_regime']}: support={support:.4f}, fabricated={fabricated:.4f}, "
                f"coverage={coverage:.4f}, abstention={abstention:.4f}, revision={revision:.4f}"
            )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at_utc": utc_now(),
            "working_directory": str(Path(".").resolve()),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json("results.json", error_payload)
        except Exception:
            pass
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        traceback.print_exc()
        sys.exit(1)