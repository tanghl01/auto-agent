#!/usr/bin/env python3
import argparse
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
from sklearn.feature_extraction.text import TfidfVectorizer


SEED = 42
KEY_COLS = ["prompt_id", "claim_id", "citation_slot"]
LABEL_ORDER = ["supported", "partial", "unsupported", "fabricated", "abstained"]
SUPPORT_ORDER = {"invalid": -1, "none": 0, "partial": 1, "strong": 2}
DEFAULT_CONFIG = {
    "seed": SEED,
    "bootstrap_samples": 5000,
    "seed_sweep": [11, 17, 23, 29, 37],
    "seed_sample_frac": 0.8,
    "baseline_regime": "evidence_control_baseline",
    "original_methods": [
        "retrieval_only",
        "intrinsic_verify",
        "metadata_verify",
        "evidence_aware",
    ],
    "selected_methods": [
        "retrieval_only",
        "intrinsic_verify",
        "metadata_verify",
        "evidence_aware",
        "evidence_control_baseline",
    ],
    "display_names": {
        "retrieval_only": "Retrieval-only",
        "intrinsic_verify": "Intrinsic self-verification",
        "metadata_verify": "Metadata-aware verification",
        "evidence_aware": "Evidence-aware verification",
        "evidence_control_baseline": "Evidence-control baseline",
    },
    "metrics": [
        "support_rate",
        "strict_support_rate",
        "fabricated_citation_rate",
        "abstention_rate",
        "coverage",
        "correctness_given_emitted",
    ],
    "keep_threshold": 0.58,
    "replace_threshold": 0.67,
    "abstain_threshold": 0.43,
    "strong_label_threshold": 0.78,
    "partial_label_threshold": 0.58,
    "fabricated_threshold": 0.22,
}


def log(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}", flush=True)


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def write_csv(path, df):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def safe_float(value, default=0.0):
    try:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return default
        return float(value)
    except Exception:
        return default


def first_non_null(values, default=np.nan):
    for value in values:
        if pd.notna(value) and str(value).strip() != "":
            return value
    return default


def as_bool(value):
    if isinstance(value, bool):
        return value
    if pd.isna(value):
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "t"}


def normalize_text(text):
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_label(value):
    if pd.isna(value):
        return "unknown"
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "support": "supported",
        "supported": "supported",
        "partially_supported": "partial",
        "partial_support": "partial",
        "partial": "partial",
        "not_supported": "unsupported",
        "unsupported": "unsupported",
        "hallucinated": "fabricated",
        "fake": "fabricated",
        "fabricated": "fabricated",
        "abstain": "abstained",
        "abstained": "abstained",
        "missing": "abstained",
        "missing_citation": "abstained",
        "no_citation": "abstained",
    }
    return aliases.get(text, text)


def normalize_regime_name(value):
    if pd.isna(value):
        return ""
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "intrinsic": "intrinsic_verify",
        "metadata_aware": "metadata_verify",
        "evidence_aware": "evidence_aware",
        "retrieval": "retrieval_only",
    }
    return aliases.get(text, text)


def normalize_support(value):
    if pd.isna(value):
        return "none"
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if text in {"strong", "supported"}:
        return "strong"
    if text in {"partial", "partially_supported"}:
        return "partial"
    if text in {"none", "unsupported"}:
        return "none"
    if text in {"invalid", "fabricated", "hallucinated"}:
        return "invalid"
    if text in {"abstained", "abstain"}:
        return "none"
    return "none"


def tokenize(text):
    stopwords = {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in",
        "into", "is", "it", "of", "on", "or", "that", "the", "their", "this", "to",
        "what", "while", "with", "write", "compose", "paper", "related", "work",
        "discussion", "paragraph", "prompt", "cite", "most", "relevant", "prior",
        "methods", "datasets", "evaluation", "findings", "domain", "topic", "context",
    }
    return [tok for tok in normalize_text(text).split() if tok and tok not in stopwords]


def jaccard_overlap(text_a, text_b):
    a = set(tokenize(text_a))
    b = set(tokenize(text_b))
    if not a or not b:
        return 0.0
    return float(len(a & b) / len(a | b))


def author_overlap_with_query(authors, query_text):
    author_tokens = set()
    for raw in str(authors).split(";"):
        parts = [p for p in tokenize(raw) if len(p) > 1]
        if parts:
            author_tokens.update(parts)
            author_tokens.add(parts[-1])
    query_tokens = set(tokenize(query_text))
    if not author_tokens or not query_tokens:
        return 0.0
    return float(len(author_tokens & query_tokens) / len(author_tokens))


def candidate_roots(start):
    current = Path(start).resolve()
    roots = [current]
    roots.extend(list(current.parents))
    deduped = []
    for root in roots:
        if root not in deduped:
            deduped.append(root)
    return deduped


def find_nearest(patterns, start_dir):
    for root in candidate_roots(start_dir):
        for pattern in patterns:
            matches = sorted(root.glob(pattern))
            if matches:
                return matches[0]
    return None


def discover_inputs(cwd):
    slot_path = find_nearest(
        [
            "**/exp/rev01_task_01/runs/slots/slot_results.csv",
            "**/exp/rev01_task_02/runs/metrics/all_methods_slot_results.csv",
        ],
        cwd,
    )
    prompt_summary_path = find_nearest(
        [
            "**/exp/rev01_task_01/runs/metrics/prompt_summary.csv",
            "**/exp/rev01_task_02/runs/metrics/all_methods_prompt_summary.csv",
        ],
        cwd,
    )
    prompts_jsonl = find_nearest(
        [
            "**/exp/task_03/data/benchmark/prompts.jsonl",
            "**/exp/task_02/data/benchmark/prompts.jsonl",
        ],
        cwd,
    )
    reference_pools_jsonl = find_nearest(
        [
            "**/exp/task_03/data/benchmark/reference_pools.jsonl",
            "**/exp/task_02/data/benchmark/reference_pools.jsonl",
        ],
        cwd,
    )
    canonical_prompt_table = find_nearest(
        ["**/exp/rev01_task_01/canonical_per_example_prompt_table.csv"],
        cwd,
    )
    canonical_slot_table = find_nearest(
        ["**/exp/rev01_task_01/canonical_per_example_slot_table.csv"],
        cwd,
    )
    return {
        "slot_results_csv": str(slot_path.resolve()) if slot_path else None,
        "prompt_summary_csv": str(prompt_summary_path.resolve()) if prompt_summary_path else None,
        "prompts_jsonl": str(prompts_jsonl.resolve()) if prompts_jsonl else None,
        "reference_pools_jsonl": str(reference_pools_jsonl.resolve()) if reference_pools_jsonl else None,
        "canonical_prompt_table_csv": str(canonical_prompt_table.resolve()) if canonical_prompt_table else None,
        "canonical_slot_table_csv": str(canonical_slot_table.resolve()) if canonical_slot_table else None,
    }


def load_jsonl(path):
    rows = []
    if not path:
        return rows
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def load_prompt_metadata(path):
    rows = load_jsonl(path)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    rename_map = {
        "prompt": "prompt_text",
        "domain_label": "domain_display",
    }
    for src, dst in rename_map.items():
        if src in df.columns and dst not in df.columns:
            df[dst] = df[src]
    keep = [
        "prompt_id",
        "reference_pool_id",
        "domain",
        "domain_display",
        "topic_title",
        "prompt_style",
        "application_context",
        "prompt_text",
        "expected_relevant_reference_count",
    ]
    for column in keep:
        if column not in df.columns:
            df[column] = np.nan
    return df[keep].copy()


def load_reference_pools(path):
    rows = load_jsonl(path)
    if not rows:
        return pd.DataFrame(), {}
    flat_rows = []
    pool_lookup = {}
    for row in rows:
        prompt_id = row.get("prompt_id")
        reference_pool_id = row.get("reference_pool_id")
        candidates = row.get("candidate_references", []) or []
        pool_lookup[prompt_id] = {
            "reference_pool_id": reference_pool_id,
            "domain": row.get("domain"),
            "topic_title": row.get("topic_title"),
            "candidates": candidates,
        }
        for cand in candidates:
            flat_rows.append(
                {
                    "prompt_id": prompt_id,
                    "reference_pool_id": reference_pool_id,
                    "reference_id": cand.get("reference_id"),
                    "candidate_rank": safe_float(cand.get("candidate_rank"), np.nan),
                    "title": cand.get("title"),
                    "authors": "; ".join(cand.get("authors", [])) if isinstance(cand.get("authors"), list) else cand.get("authors"),
                    "year": safe_float(cand.get("year"), np.nan),
                    "venue": cand.get("venue"),
                    "summary": cand.get("summary"),
                    "keywords": " ".join(cand.get("keywords", [])) if isinstance(cand.get("keywords"), list) else cand.get("keywords"),
                    "source_domain": cand.get("source_domain"),
                    "source_topic": cand.get("source_topic"),
                }
            )
    df = pd.DataFrame(flat_rows)
    return df, pool_lookup


def load_slot_results(path, prompt_meta_df, ref_pool_df):
    if not path:
        raise FileNotFoundError("Could not discover slot results CSV.")
    df = pd.read_csv(path)
    df = df.copy()
    if "regime" not in df.columns:
        raise ValueError("slot results file is missing 'regime'")
    df["regime"] = df["regime"].map(normalize_regime_name)
    df["label"] = df.get("label", pd.Series(["unknown"] * len(df))).map(normalize_label)
    df["citation_slot"] = pd.to_numeric(df.get("citation_slot"), errors="coerce").fillna(-1).astype(int)
    df["candidate_rank"] = pd.to_numeric(df.get("candidate_rank"), errors="coerce")
    df["cited_year"] = pd.to_numeric(df.get("cited_year"), errors="coerce")
    df["metadata_match"] = df.get("metadata_match", False).map(as_bool)
    df["used_metadata"] = df.get("used_metadata", False).map(as_bool)
    df["used_passages"] = df.get("used_passages", False).map(as_bool)
    df["passage_support"] = df.get("passage_support", "none").map(normalize_support)

    prompt_defaults = {
        "domain": "",
        "topic_title": "",
        "prompt_style": "",
        "reference_pool_id": "",
        "prompt_text": "",
        "application_context": "",
    }
    for column, default in prompt_defaults.items():
        if column not in df.columns:
            df[column] = default

    if not prompt_meta_df.empty:
        merged = df.merge(
            prompt_meta_df[
                [
                    "prompt_id",
                    "reference_pool_id",
                    "domain",
                    "domain_display",
                    "topic_title",
                    "prompt_style",
                    "application_context",
                    "prompt_text",
                ]
            ].rename(
                columns={
                    "reference_pool_id": "meta_reference_pool_id",
                    "domain": "meta_domain",
                    "domain_display": "meta_domain_display",
                    "topic_title": "meta_topic_title",
                    "prompt_style": "meta_prompt_style",
                    "application_context": "meta_application_context",
                    "prompt_text": "meta_prompt_text",
                }
            ),
            on="prompt_id",
            how="left",
        )
        for dst, src in {
            "reference_pool_id": "meta_reference_pool_id",
            "domain": "meta_domain",
            "topic_title": "meta_topic_title",
            "prompt_style": "meta_prompt_style",
            "application_context": "meta_application_context",
            "prompt_text": "meta_prompt_text",
        }.items():
            merged[dst] = merged[dst].where(merged[dst].astype(str).str.strip() != "", merged[src])
        if "domain_display" not in merged.columns:
            merged["domain_display"] = merged["meta_domain_display"]
        elif "meta_domain_display" in merged.columns:
            merged["domain_display"] = merged["domain_display"].where(
                merged["domain_display"].astype(str).str.strip() != "",
                merged["meta_domain_display"],
            )
        df = merged

    if not ref_pool_df.empty:
        ref_meta = ref_pool_df.rename(
            columns={
                "title": "pool_title",
                "authors": "pool_authors",
                "year": "pool_year",
                "venue": "pool_venue",
            }
        )
        df = df.merge(
            ref_meta[
                [
                    "prompt_id",
                    "reference_id",
                    "candidate_rank",
                    "pool_title",
                    "pool_authors",
                    "pool_year",
                    "pool_venue",
                    "summary",
                    "keywords",
                    "source_domain",
                    "source_topic",
                ]
            ].rename(columns={"candidate_rank": "pool_candidate_rank"}),
            on=["prompt_id", "reference_id"],
            how="left",
        )
        for dst, src in {
            "cited_title": "pool_title",
            "cited_authors": "pool_authors",
            "cited_year": "pool_year",
            "cited_venue": "pool_venue",
        }.items():
            if dst not in df.columns:
                df[dst] = df[src]
            else:
                df[dst] = df[dst].where(df[dst].astype(str).str.strip() != "", df[src])
        df["candidate_rank"] = df["candidate_rank"].where(df["candidate_rank"].notna(), df["pool_candidate_rank"])

    required = {
        "prompt_id",
        "claim_id",
        "citation_slot",
        "regime",
        "label",
        "reference_id",
        "prompt_text",
        "topic_title",
        "application_context",
        "cited_title",
        "cited_authors",
        "cited_year",
        "cited_venue",
        "candidate_rank",
    }
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"slot results missing required columns: {missing}")

    keep = [
        "prompt_id",
        "claim_id",
        "citation_slot",
        "regime",
        "label",
        "reference_pool_id",
        "domain",
        "domain_display",
        "topic_title",
        "prompt_style",
        "prompt_text",
        "application_context",
        "reference_id",
        "cited_title",
        "cited_authors",
        "cited_year",
        "cited_venue",
        "candidate_rank",
        "metadata_match",
        "passage_support",
        "used_metadata",
        "used_passages",
    ]
    for column in keep:
        if column not in df.columns:
            df[column] = np.nan
    return df[keep].copy()


def compute_prompt_summary_from_slots(slot_df):
    if slot_df.empty:
        return pd.DataFrame()
    meta = (
        slot_df.groupby(["prompt_id", "regime"], dropna=False)
        .agg(
            domain=("domain", first_non_null),
            topic_title=("topic_title", first_non_null),
            prompt_style=("prompt_style", first_non_null),
            reference_pool_id=("reference_pool_id", first_non_null),
            total_slots=("citation_slot", "count"),
            supported_count=("label", lambda s: int((s == "supported").sum())),
            partial_count=("label", lambda s: int((s == "partial").sum())),
            unsupported_count=("label", lambda s: int((s == "unsupported").sum())),
            fabricated_count=("label", lambda s: int((s == "fabricated").sum())),
            abstained_count=("label", lambda s: int((s == "abstained").sum())),
        )
        .reset_index()
    )
    total = meta["total_slots"].replace(0, np.nan)
    emitted = (meta["total_slots"] - meta["abstained_count"]).replace(0, np.nan)
    meta["strict_support_rate"] = (meta["supported_count"] / total).fillna(0.0)
    meta["support_rate"] = ((meta["supported_count"] + 0.5 * meta["partial_count"]) / total).fillna(0.0)
    meta["fabricated_citation_rate"] = (meta["fabricated_count"] / total).fillna(0.0)
    meta["abstention_rate"] = (meta["abstained_count"] / total).fillna(0.0)
    meta["coverage"] = 1.0 - meta["abstention_rate"]
    meta["correctness_given_emitted"] = (
        (meta["supported_count"] + 0.5 * meta["partial_count"]) / emitted
    ).fillna(0.0)
    return meta.sort_values(["regime", "prompt_id"]).reset_index(drop=True)


def bootstrap_mean_ci(values, n_boot, seed):
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return {"mean": None, "ci_low": None, "ci_high": None}
    rng = np.random.default_rng(seed)
    draws = rng.choice(arr, size=(n_boot, arr.size), replace=True)
    means = draws.mean(axis=1)
    return {
        "mean": float(arr.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
    }


def format_ci(stats, decimals=1):
    if stats["mean"] is None:
        return "NA"
    return (
        f"{100.0 * stats['mean']:.{decimals}f} "
        f"[{100.0 * stats['ci_low']:.{decimals}f}, {100.0 * stats['ci_high']:.{decimals}f}]"
    )


def build_slot_index(slot_df):
    grouped = (
        slot_df.groupby(KEY_COLS, dropna=False)
        .agg(
            domain=("domain", first_non_null),
            domain_display=("domain_display", first_non_null),
            topic_title=("topic_title", first_non_null),
            prompt_style=("prompt_style", first_non_null),
            reference_pool_id=("reference_pool_id", first_non_null),
            prompt_text=("prompt_text", first_non_null),
            application_context=("application_context", first_non_null),
        )
        .reset_index()
    )
    return grouped.sort_values(KEY_COLS).reset_index(drop=True)


def build_slot_signal_lookup(slot_df):
    signal = {}
    grouped = slot_df.groupby(KEY_COLS, dropna=False, sort=False)
    for key, group in grouped:
        refs = []
        for _, row in group.iterrows():
            parts = [
                str(row.get("cited_title", "") or ""),
                str(row.get("cited_authors", "") or ""),
                str(row.get("cited_venue", "") or ""),
                str(row.get("cited_year", "") or ""),
            ]
            text = " ".join(p for p in parts if p and p != "nan").strip()
            if text:
                refs.append(text)
        signal[key] = " ".join(dict.fromkeys(refs))
    return signal


def build_observed_candidate_lookup(slot_df):
    observed = {}
    grouped = slot_df[slot_df["reference_id"].notna()].groupby(KEY_COLS + ["reference_id"], dropna=False, sort=False)
    for key, group in grouped:
        prompt_id, claim_id, citation_slot, reference_id = key
        support_values = [normalize_support(v) for v in group["passage_support"].tolist()]
        best_support = max(support_values, key=lambda x: SUPPORT_ORDER.get(x, -1))
        metadata_match_any = bool(any(as_bool(v) for v in group["metadata_match"].tolist()))
        candidate_rank = pd.to_numeric(group["candidate_rank"], errors="coerce")
        observed[key] = {
            "support_best": best_support,
            "metadata_match_any": metadata_match_any,
            "candidate_rank_best": float(candidate_rank.min()) if candidate_rank.notna().any() else np.nan,
        }
    return observed


def build_retrieval_only_lookup(slot_df):
    subset = slot_df[slot_df["regime"] == "retrieval_only"].copy()
    lookup = {}
    for _, row in subset.iterrows():
        key = (row["prompt_id"], row["claim_id"], int(row["citation_slot"]))
        lookup[key] = row
    return lookup


def fit_tfidf_vectorizer(texts):
    texts = [str(t) for t in texts if str(t).strip() != ""]
    if not texts:
        texts = ["placeholder"]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
    vectorizer.fit(texts)
    return vectorizer


def build_candidate_pool(slot_index, slot_df, ref_pool_df):
    if ref_pool_df.empty:
        raise ValueError("Reference pool metadata is required to build the evidence-control baseline.")
    slot_signal_lookup = build_slot_signal_lookup(slot_df)
    observed_lookup = build_observed_candidate_lookup(slot_df)
    retrieval_lookup = build_retrieval_only_lookup(slot_df)

    all_query_texts = []
    all_candidate_texts = []
    rows = []

    pool_by_prompt = {
        prompt_id: group.reset_index(drop=True)
        for prompt_id, group in ref_pool_df.groupby("prompt_id", sort=False)
    }

    for _, slot in slot_index.iterrows():
        prompt_id = slot["prompt_id"]
        key = (slot["prompt_id"], slot["claim_id"], int(slot["citation_slot"]))
        slot_signal_text = slot_signal_lookup.get(key, "")
        retrieval_row = retrieval_lookup.get(key)
        retrieval_reference_id = retrieval_row["reference_id"] if retrieval_row is not None else np.nan
        retrieval_hint = ""
        if retrieval_row is not None:
            retrieval_hint = " ".join(
                [
                    str(retrieval_row.get("cited_title", "") or ""),
                    str(retrieval_row.get("cited_authors", "") or ""),
                    str(retrieval_row.get("cited_venue", "") or ""),
                    str(retrieval_row.get("cited_year", "") or ""),
                ]
            ).strip()

        query_text = " ".join(
            [
                str(slot.get("prompt_text", "") or ""),
                str(slot.get("topic_title", "") or ""),
                str(slot.get("application_context", "") or ""),
                slot_signal_text,
                retrieval_hint,
            ]
        ).strip()

        candidates = pool_by_prompt.get(prompt_id)
        if candidates is None or candidates.empty:
            continue

        for _, cand in candidates.iterrows():
            observed = observed_lookup.get((prompt_id, slot["claim_id"], int(slot["citation_slot"]), cand["reference_id"]), {})
            support_best = observed.get("support_best", "none")
            metadata_match_any = observed.get("metadata_match_any", False)
            candidate_rank_best = observed.get("candidate_rank_best", cand.get("candidate_rank", np.nan))
            candidate_text = " ".join(
                [
                    str(cand.get("title", "") or ""),
                    str(cand.get("summary", "") or ""),
                    str(cand.get("keywords", "") or ""),
                    str(cand.get("venue", "") or ""),
                    str(cand.get("authors", "") or ""),
                    str(cand.get("year", "") or ""),
                ]
            ).strip()
            all_query_texts.append(query_text)
            all_candidate_texts.append(candidate_text)
            rows.append(
                {
                    "prompt_id": slot["prompt_id"],
                    "claim_id": slot["claim_id"],
                    "citation_slot": int(slot["citation_slot"]),
                    "reference_pool_id": slot.get("reference_pool_id", ""),
                    "domain": slot.get("domain", ""),
                    "domain_display": slot.get("domain_display", ""),
                    "topic_title": slot.get("topic_title", ""),
                    "prompt_style": slot.get("prompt_style", ""),
                    "prompt_text": slot.get("prompt_text", ""),
                    "application_context": slot.get("application_context", ""),
                    "slot_signal_text": slot_signal_text,
                    "query_text": query_text,
                    "reference_id": cand.get("reference_id"),
                    "cited_title": cand.get("title"),
                    "cited_authors": cand.get("authors"),
                    "cited_year": safe_float(cand.get("year"), np.nan),
                    "cited_venue": cand.get("venue"),
                    "candidate_rank": safe_float(cand.get("candidate_rank"), np.nan),
                    "candidate_rank_best": candidate_rank_best,
                    "summary": cand.get("summary"),
                    "keywords": cand.get("keywords"),
                    "candidate_text": candidate_text,
                    "observed_support_best": support_best,
                    "metadata_match_any": metadata_match_any,
                    "is_retrieval_only_reference": bool(
                        pd.notna(retrieval_reference_id) and str(retrieval_reference_id) == str(cand.get("reference_id"))
                    ),
                }
            )

    if not rows:
        raise ValueError("Failed to construct any candidate rows from slot index and reference pools.")
    candidate_df = pd.DataFrame(rows)

    vectorizer = fit_tfidf_vectorizer(all_query_texts + all_candidate_texts)
    query_matrix = vectorizer.transform(candidate_df["query_text"].fillna("").astype(str).tolist())
    candidate_matrix = vectorizer.transform(candidate_df["candidate_text"].fillna("").astype(str).tolist())
    tfidf_similarity = query_matrix.multiply(candidate_matrix).sum(axis=1)
    candidate_df["tfidf_similarity"] = np.asarray(tfidf_similarity).reshape(-1).astype(float)

    candidate_df["title_query_overlap"] = [
        jaccard_overlap(a, b) for a, b in zip(candidate_df["cited_title"], candidate_df["query_text"])
    ]
    candidate_df["summary_query_overlap"] = [
        jaccard_overlap(a, b) for a, b in zip(candidate_df["summary"], candidate_df["query_text"])
    ]
    candidate_df["keyword_query_overlap"] = [
        jaccard_overlap(a, b) for a, b in zip(candidate_df["keywords"], candidate_df["query_text"])
    ]
    candidate_df["author_query_overlap"] = [
        author_overlap_with_query(a, b) for a, b in zip(candidate_df["cited_authors"], candidate_df["query_text"])
    ]
    candidate_df["rank_score"] = candidate_df["candidate_rank_best"].apply(
        lambda x: 0.0 if pd.isna(x) else 1.0 / (1.0 + min(float(x), 1000.0))
    )
    candidate_df["metadata_complete"] = (
        candidate_df["cited_title"].fillna("").astype(str).str.strip().ne("")
        & candidate_df["cited_authors"].fillna("").astype(str).str.strip().ne("")
        & candidate_df["cited_venue"].fillna("").astype(str).str.strip().ne("")
        & candidate_df["cited_year"].notna()
    )
    candidate_df["support_numeric"] = candidate_df["observed_support_best"].map(
        {"invalid": -0.50, "none": 0.05, "partial": 0.55, "strong": 1.00}
    ).fillna(0.0)

    candidate_df["estimated_support"] = (
        0.45 * candidate_df["tfidf_similarity"].astype(float)
        + 0.20 * candidate_df["summary_query_overlap"].astype(float)
        + 0.15 * candidate_df["title_query_overlap"].astype(float)
        + 0.10 * candidate_df["keyword_query_overlap"].astype(float)
        + 0.10 * candidate_df["rank_score"].astype(float)
    )
    candidate_df["evidence_score"] = (
        1.10 * candidate_df["support_numeric"].astype(float)
        + 0.75 * candidate_df["estimated_support"].astype(float)
        + 0.35 * candidate_df["metadata_complete"].astype(float)
        + 0.20 * candidate_df["author_query_overlap"].astype(float)
        + 0.15 * candidate_df["is_retrieval_only_reference"].astype(float)
    )
    candidate_df = candidate_df.sort_values(
        KEY_COLS + ["evidence_score", "tfidf_similarity", "reference_id"],
        ascending=[True, True, True, False, False, True],
    ).reset_index(drop=True)
    return candidate_df


def infer_label_from_candidate(candidate_row, config):
    support_best = normalize_support(candidate_row.get("observed_support_best", "none"))
    evidence_score = safe_float(candidate_row.get("evidence_score"), 0.0)
    estimated_support = safe_float(candidate_row.get("estimated_support"), 0.0)
    metadata_complete = as_bool(candidate_row.get("metadata_complete", False))

    if support_best == "strong" or evidence_score >= config["strong_label_threshold"]:
        return "supported"
    if support_best == "partial" or evidence_score >= config["partial_label_threshold"] or estimated_support >= 0.55:
        return "partial"
    if metadata_complete and evidence_score >= config["fabricated_threshold"]:
        return "unsupported"
    return "fabricated"


def empty_prediction(slot_row, regime, reason):
    return {
        "prompt_id": slot_row["prompt_id"],
        "claim_id": slot_row["claim_id"],
        "citation_slot": int(slot_row["citation_slot"]),
        "regime": regime,
        "label": "abstained",
        "reference_pool_id": slot_row.get("reference_pool_id", ""),
        "domain": slot_row.get("domain", ""),
        "domain_display": slot_row.get("domain_display", ""),
        "topic_title": slot_row.get("topic_title", ""),
        "prompt_style": slot_row.get("prompt_style", ""),
        "prompt_text": slot_row.get("prompt_text", ""),
        "application_context": slot_row.get("application_context", ""),
        "reference_id": np.nan,
        "cited_title": np.nan,
        "cited_authors": np.nan,
        "cited_year": np.nan,
        "cited_venue": np.nan,
        "candidate_rank": np.nan,
        "metadata_match": False,
        "passage_support": "abstained",
        "used_metadata": True,
        "used_passages": True,
        "score": np.nan,
        "score_margin": np.nan,
        "decision": reason,
        "label_source": "predicted_evidence_control_baseline",
    }


def build_evidence_control_baseline(slot_index, slot_df, candidate_pool_df, config):
    regime = config["baseline_regime"]
    retrieval_lookup = build_retrieval_only_lookup(slot_df)
    grouped_candidates = {
        key: group.reset_index(drop=True)
        for key, group in candidate_pool_df.groupby(KEY_COLS, sort=False)
    }
    rows = []
    for _, slot in slot_index.iterrows():
        key = (slot["prompt_id"], slot["claim_id"], int(slot["citation_slot"]))
        candidates = grouped_candidates.get(key)
        if candidates is None or candidates.empty:
            rows.append(empty_prediction(slot, regime, "no_candidates"))
            continue

        ranked = candidates.sort_values(
            ["evidence_score", "tfidf_similarity", "reference_id"],
            ascending=[False, False, True],
        ).reset_index(drop=True)
        best = ranked.iloc[0]
        best_score = safe_float(best["evidence_score"], 0.0)

        retrieval_row = retrieval_lookup.get(key)
        keep_candidate = None
        keep_score = -1.0
        if retrieval_row is not None and pd.notna(retrieval_row.get("reference_id")):
            match = ranked[ranked["reference_id"].astype(str) == str(retrieval_row["reference_id"])]
            if not match.empty:
                keep_candidate = match.iloc[0]
                keep_score = safe_float(keep_candidate["evidence_score"], 0.0)

        score_margin = (
            safe_float(ranked.iloc[0]["evidence_score"], 0.0) - safe_float(ranked.iloc[1]["evidence_score"], 0.0)
            if len(ranked) > 1
            else np.nan
        )

        chosen = None
        decision = "abstain"
        chosen_score = np.nan
        if keep_candidate is not None and keep_score >= config["keep_threshold"] and (best_score - keep_score) <= 0.12:
            chosen = keep_candidate
            chosen_score = keep_score
            decision = "keep"
        elif best_score >= config["replace_threshold"]:
            chosen = best
            chosen_score = best_score
            decision = "replace"
        elif keep_candidate is not None and keep_score >= config["abstain_threshold"]:
            chosen = keep_candidate
            chosen_score = keep_score
            decision = "keep_low_margin"
        else:
            rows.append(empty_prediction(slot, regime, "score_below_threshold"))
            continue

        label = infer_label_from_candidate(chosen, config)
        if chosen_score < config["abstain_threshold"] and label != "supported":
            rows.append(empty_prediction(slot, regime, "low_score_abstain"))
            continue

        rows.append(
            {
                "prompt_id": slot["prompt_id"],
                "claim_id": slot["claim_id"],
                "citation_slot": int(slot["citation_slot"]),
                "regime": regime,
                "label": label,
                "reference_pool_id": slot.get("reference_pool_id", ""),
                "domain": slot.get("domain", ""),
                "domain_display": slot.get("domain_display", ""),
                "topic_title": slot.get("topic_title", ""),
                "prompt_style": slot.get("prompt_style", ""),
                "prompt_text": slot.get("prompt_text", ""),
                "application_context": slot.get("application_context", ""),
                "reference_id": chosen["reference_id"],
                "cited_title": chosen["cited_title"],
                "cited_authors": chosen["cited_authors"],
                "cited_year": chosen["cited_year"],
                "cited_venue": chosen["cited_venue"],
                "candidate_rank": chosen["candidate_rank_best"],
                "metadata_match": bool(chosen["metadata_complete"]),
                "passage_support": chosen["observed_support_best"],
                "used_metadata": True,
                "used_passages": True,
                "score": chosen_score,
                "score_margin": score_margin,
                "decision": decision,
                "label_source": "predicted_evidence_control_baseline",
            }
        )
    baseline_df = pd.DataFrame(rows).sort_values(KEY_COLS).reset_index(drop=True)
    return baseline_df


def build_main_results(prompt_df, slot_df, config):
    rows = []
    for idx, regime in enumerate(config["selected_methods"]):
        subset = prompt_df[prompt_df["regime"] == regime].copy()
        slot_subset = slot_df[slot_df["regime"] == regime].copy()
        if subset.empty:
            continue
        row = {
            "regime": regime,
            "display_regime": config["display_names"].get(regime, regime),
            "num_prompts": int(subset["prompt_id"].nunique()),
            "slot_count": int(len(slot_subset)),
            "supported_count": int((slot_subset["label"] == "supported").sum()),
            "partial_count": int((slot_subset["label"] == "partial").sum()),
            "unsupported_count": int((slot_subset["label"] == "unsupported").sum()),
            "fabricated_count": int((slot_subset["label"] == "fabricated").sum()),
            "abstained_count": int((slot_subset["label"] == "abstained").sum()),
        }
        for metric in config["metrics"]:
            stats = bootstrap_mean_ci(
                subset[metric].to_numpy(dtype=float),
                n_boot=int(config["bootstrap_samples"]),
                seed=int(config["seed"]) + idx * 100 + len(metric),
            )
            row[f"{metric}_mean"] = stats["mean"]
            row[f"{metric}_ci_low"] = stats["ci_low"]
            row[f"{metric}_ci_high"] = stats["ci_high"]
            row[f"{metric}_summary"] = format_ci(stats)
        rows.append(row)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("support_rate_mean", ascending=False).reset_index(drop=True)


def build_per_domain_variance(prompt_df, config):
    rows = []
    for regime in config["selected_methods"]:
        regime_df = prompt_df[prompt_df["regime"] == regime].copy()
        if regime_df.empty:
            continue
        for domain, group in regime_df.groupby("domain", dropna=False):
            row = {
                "regime": regime,
                "display_regime": config["display_names"].get(regime, regime),
                "domain": domain,
                "num_prompts": int(group["prompt_id"].nunique()),
            }
            for metric in config["metrics"]:
                values = group[metric].astype(float).to_numpy()
                row[f"{metric}_mean"] = float(np.mean(values)) if len(values) else np.nan
                row[f"{metric}_std"] = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
                row[f"{metric}_var"] = float(np.var(values, ddof=1)) if len(values) > 1 else 0.0
                row[f"{metric}_min"] = float(np.min(values)) if len(values) else np.nan
                row[f"{metric}_max"] = float(np.max(values)) if len(values) else np.nan
            rows.append(row)
    return pd.DataFrame(rows).sort_values(["domain", "support_rate_mean"], ascending=[True, False]).reset_index(drop=True)


def build_per_prompt_variance(prompt_df, config):
    rows = []
    regime_metric_variance = {}
    for regime, group in prompt_df.groupby("regime", sort=False):
        regime_metric_variance[regime] = {}
        for metric in config["metrics"]:
            values = group[metric].astype(float).to_numpy()
            regime_metric_variance[regime][metric] = float(np.var(values, ddof=1)) if len(values) > 1 else 0.0

    for _, row in prompt_df.iterrows():
        out = {
            "prompt_id": row["prompt_id"],
            "regime": row["regime"],
            "display_regime": config["display_names"].get(row["regime"], row["regime"]),
            "domain": row.get("domain", ""),
            "topic_title": row.get("topic_title", ""),
            "prompt_style": row.get("prompt_style", ""),
        }
        for metric in config["metrics"]:
            out[metric] = safe_float(row.get(metric), np.nan)
            out[f"regime_prompt_variance_{metric}"] = regime_metric_variance.get(row["regime"], {}).get(metric, np.nan)
        rows.append(out)
    return pd.DataFrame(rows).sort_values(["regime", "prompt_id"]).reset_index(drop=True)


def stratified_prompt_subsample(prompt_df, frac, seed):
    rng = np.random.default_rng(seed)
    selected = []
    group_cols = ["regime", "domain", "prompt_style"]
    for _, group in prompt_df.groupby(group_cols, dropna=False, sort=False):
        prompt_ids = group["prompt_id"].dropna().unique().tolist()
        if not prompt_ids:
            continue
        n = max(1, int(math.ceil(len(prompt_ids) * frac)))
        n = min(n, len(prompt_ids))
        chosen = rng.choice(np.array(prompt_ids, dtype=object), size=n, replace=False).tolist()
        selected.extend(chosen)
    return sorted(set(selected))


def build_seed_robustness(prompt_df, config):
    rows = []
    seeds = config["seed_sweep"]
    frac = float(config["seed_sample_frac"])
    for seed in seeds:
        selected_prompt_ids = stratified_prompt_subsample(prompt_df, frac=frac, seed=seed)
        sampled = prompt_df[prompt_df["prompt_id"].isin(selected_prompt_ids)].copy()
        for regime in config["selected_methods"]:
            subset = sampled[sampled["regime"] == regime].copy()
            if subset.empty:
                continue
            row = {
                "seed": int(seed),
                "regime": regime,
                "display_regime": config["display_names"].get(regime, regime),
                "num_prompts": int(subset["prompt_id"].nunique()),
                "sampling_fraction": frac,
            }
            for metric in config["metrics"]:
                row[metric] = float(subset[metric].astype(float).mean())
            rows.append(row)
    seed_runs_df = pd.DataFrame(rows).sort_values(["regime", "seed"]).reset_index(drop=True)

    summary_rows = []
    for regime, group in seed_runs_df.groupby("regime", sort=False):
        row = {
            "regime": regime,
            "display_regime": config["display_names"].get(regime, regime),
            "num_seeds": int(group["seed"].nunique()),
        }
        for metric in config["metrics"]:
            values = group[metric].astype(float).to_numpy()
            row[f"{metric}_mean"] = float(np.mean(values)) if len(values) else np.nan
            row[f"{metric}_std"] = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
            row[f"{metric}_min"] = float(np.min(values)) if len(values) else np.nan
            row[f"{metric}_max"] = float(np.max(values)) if len(values) else np.nan
        summary_rows.append(row)
    seed_summary_df = pd.DataFrame(summary_rows).sort_values("support_rate_mean", ascending=False).reset_index(drop=True)
    return seed_runs_df, seed_summary_df


def summarize_results_json(config, discovered_inputs, main_results_df, seed_summary_df, domain_var_df):
    methods = []
    for _, row in main_results_df.iterrows():
        method = {
            "regime": row["regime"],
            "display_regime": row["display_regime"],
            "num_prompts": int(row["num_prompts"]),
            "slot_count": int(row["slot_count"]),
        }
        for metric in config["metrics"]:
            method[metric] = {
                "mean": row.get(f"{metric}_mean"),
                "ci_low": row.get(f"{metric}_ci_low"),
                "ci_high": row.get(f"{metric}_ci_high"),
                "summary": row.get(f"{metric}_summary"),
            }
        seed_match = seed_summary_df[seed_summary_df["regime"] == row["regime"]]
        if not seed_match.empty:
            seed_row = seed_match.iloc[0]
            method["seed_robustness"] = {
                metric: {
                    "mean": seed_row.get(f"{metric}_mean"),
                    "std": seed_row.get(f"{metric}_std"),
                    "min": seed_row.get(f"{metric}_min"),
                    "max": seed_row.get(f"{metric}_max"),
                }
                for metric in config["metrics"]
            }
        methods.append(method)

    domain_summary = []
    for _, row in domain_var_df.iterrows():
        entry = {
            "domain": row["domain"],
            "regime": row["regime"],
            "display_regime": row["display_regime"],
            "num_prompts": int(row["num_prompts"]),
        }
        for metric in config["metrics"]:
            entry[metric] = {
                "mean": row.get(f"{metric}_mean"),
                "std": row.get(f"{metric}_std"),
                "var": row.get(f"{metric}_var"),
            }
        domain_summary.append(entry)

    return {
        "status": "ok",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": config,
        "inputs": discovered_inputs,
        "methods": methods,
        "per_domain_variance": domain_summary,
        "robustness_mode": "stratified_prompt_subsample",
    }


def parse_args():
    parser = argparse.ArgumentParser(description="Compact evidence-control baseline and robustness sweep.")
    parser.add_argument("--bootstrap-samples", type=int, default=DEFAULT_CONFIG["bootstrap_samples"])
    parser.add_argument("--keep-threshold", type=float, default=DEFAULT_CONFIG["keep_threshold"])
    parser.add_argument("--replace-threshold", type=float, default=DEFAULT_CONFIG["replace_threshold"])
    parser.add_argument("--abstain-threshold", type=float, default=DEFAULT_CONFIG["abstain_threshold"])
    parser.add_argument("--seed", type=int, default=DEFAULT_CONFIG["seed"])
    return parser.parse_args()


def main():
    args = parse_args()
    config = dict(DEFAULT_CONFIG)
    config["bootstrap_samples"] = int(args.bootstrap_samples)
    config["keep_threshold"] = float(args.keep_threshold)
    config["replace_threshold"] = float(args.replace_threshold)
    config["abstain_threshold"] = float(args.abstain_threshold)
    config["seed"] = int(args.seed)

    cwd = Path(os.getcwd())
    log("Discovering inputs")
    discovered = discover_inputs(cwd)
    write_json("input_manifest.json", discovered)

    log("Loading prompt metadata and reference pools")
    prompt_meta_df = load_prompt_metadata(discovered["prompts_jsonl"])
    ref_pool_df, _ = load_reference_pools(discovered["reference_pools_jsonl"])
    if prompt_meta_df.empty:
        log("Prompt metadata not found; proceeding with slot-level prompt fields only")
    if ref_pool_df.empty:
        raise FileNotFoundError("Reference pool metadata could not be loaded.")

    log("Loading existing slot results")
    slot_df = load_slot_results(discovered["slot_results_csv"], prompt_meta_df, ref_pool_df)
    slot_df = slot_df[slot_df["regime"].isin(config["original_methods"])].copy()
    if slot_df.empty:
        raise ValueError("No original-method rows were found in the discovered slot results.")

    log("Building baseline candidate pool")
    slot_index = build_slot_index(slot_df)
    candidate_pool_df = build_candidate_pool(slot_index, slot_df, ref_pool_df)
    write_csv("candidate_pool_scored.csv", candidate_pool_df)

    log("Running evidence-control baseline")
    baseline_df = build_evidence_control_baseline(slot_index, slot_df, candidate_pool_df, config)
    write_csv("baseline_predictions.csv", baseline_df)

    log("Combining original methods with the new baseline")
    combined_slot_df = pd.concat([slot_df, baseline_df], ignore_index=True)
    combined_prompt_df = compute_prompt_summary_from_slots(combined_slot_df)
    combined_prompt_df = combined_prompt_df[combined_prompt_df["regime"].isin(config["selected_methods"])].copy()

    log("Computing bootstrap confidence intervals")
    main_results_df = build_main_results(combined_prompt_df, combined_slot_df, config)
    write_csv("comparison_table.csv", main_results_df)

    log("Computing per-domain and per-prompt variance tables")
    domain_var_df = build_per_domain_variance(combined_prompt_df, config)
    prompt_var_df = build_per_prompt_variance(combined_prompt_df, config)
    write_csv("per_domain_variance.csv", domain_var_df)
    write_csv("per_prompt_variance.csv", prompt_var_df)

    log("Running prompt/seed robustness sweep")
    seed_runs_df, seed_summary_df = build_seed_robustness(combined_prompt_df, config)
    write_csv("seed_robustness_runs.csv", seed_runs_df)
    write_csv("seed_robustness_summary.csv", seed_summary_df)

    log("Writing combined slot and prompt outputs")
    write_csv("all_methods_slot_results.csv", combined_slot_df.sort_values(["regime", "prompt_id", "claim_id", "citation_slot"]))
    write_csv("all_methods_prompt_summary.csv", combined_prompt_df.sort_values(["regime", "prompt_id"]))

    results_payload = summarize_results_json(config, discovered, main_results_df, seed_summary_df, domain_var_df)
    write_json("results.json", results_payload)
    log("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json("results.json", error_payload)
        except Exception:
            pass
        print(traceback.format_exc(), file=sys.stderr)
        sys.exit(1)