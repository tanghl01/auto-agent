#!/usr/bin/env python3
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

import json
import math
import os
import site
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def _bootstrap_sys_path() -> None:
    candidate_dirs = []
    try:
        candidate_dirs.append(site.getusersitepackages())
    except Exception:
        pass
    home = Path.home()
    candidate_dirs.extend(
        [
            home / ".local" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
            home / ".codex" / "memories" / "ara-runtime-home" / ".local" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
        ]
    )
    for directory in candidate_dirs:
        if directory and str(directory) not in sys.path and Path(directory).exists():
            sys.path.insert(0, str(directory))


_bootstrap_sys_path()

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer


SEED = 42
KEY_COLS = ["prompt_id", "claim_id", "citation_slot"]
DEFAULT_SLOT_METRICS = [
    "strict_support_rate",
    "support_rate",
    "fabrication_rate",
    "coverage",
    "conditional_accuracy_given_emitted",
]
DISPLAY_NAMES = {
    "retrieval_only": "Retrieval-only",
    "evidence_aware": "Passage-aware verification",
    "rerank_enforced": "Rerank + support enforcement",
}
CORE_SOURCE_REGIMES = {"retrieval_only", "intrinsic_verify", "metadata_verify", "evidence_aware"}


_PRINT_ENABLED = True


def safe_print(*args, **kwargs) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value)
    return " ".join(text.replace("\n", " ").split()).strip()


def normalize_label(value: object) -> str:
    text = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "support": "supported",
        "supported": "supported",
        "partial": "partial",
        "partial_support": "partial",
        "partially_supported": "partial",
        "unsupported": "unsupported",
        "not_supported": "unsupported",
        "fabricated": "fabricated",
        "hallucinated": "fabricated",
        "abstained": "abstained",
        "abstain": "abstained",
        "missing_citation": "abstained",
    }
    return aliases.get(text, text or "abstained")


def normalize_support(value: object) -> str:
    text = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "strong": "strong",
        "supported": "strong",
        "partial": "partial",
        "partially_supported": "partial",
        "none": "none",
        "unsupported": "none",
        "invalid": "invalid",
        "fabricated": "invalid",
        "abstained": "none",
    }
    return aliases.get(text, "none")


def as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    text = normalize_text(value).lower()
    return text in {"1", "true", "t", "yes", "y"}


def safe_float(value: object, default: float = 0.0) -> float:
    try:
        result = float(value)
    except Exception:
        return default
    if not math.isfinite(result):
        return default
    return result


def first_non_null(series: pd.Series, default: object = "") -> object:
    for value in series.tolist():
        if pd.notna(value) and normalize_text(value) != "":
            return value
    return default


def cosine_from_sparse_rows(row_a, row_b) -> float:
    denom = float(np.sqrt(row_a.multiply(row_a).sum()) * np.sqrt(row_b.multiply(row_b).sum()))
    if denom <= 0.0:
        return 0.0
    return float(row_a.multiply(row_b).sum() / denom)


def discover_project_root() -> Path:
    task_dir = Path(__file__).resolve().parent
    if task_dir.parent.name == "exp":
        return task_dir.parent.parent
    for parent in task_dir.parents:
        if (parent / "exp").exists():
            return parent
    return task_dir.parent


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_json(path: Path, payload: object) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def load_manifest(task_dir: Path, project_root: Path) -> dict:
    manifest_path = task_dir / "input_manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    exp_root = Path(manifest.get("exp_root") or (project_root / "exp"))
    defaults = {
        "project_root": str(project_root),
        "exp_root": str(exp_root),
        "slot_results_csv": str(Path(manifest.get("slot_results_csv") or (exp_root / "rev01_task_02" / "all_methods_slot_results.csv"))),
        "prompts_jsonl": str(Path(manifest.get("prompts_jsonl") or (exp_root / "task_03" / "data" / "benchmark" / "prompts.jsonl"))),
        "reference_pools_jsonl": str(Path(manifest.get("reference_pools_jsonl") or (exp_root / "task_03" / "data" / "benchmark" / "reference_pools.jsonl"))),
        "task01_prompt_metrics_csv": str(exp_root / "revrun_20260418_165315_r01_task_01" / "prompt_metrics.csv"),
        "task01_main_results_csv": str(exp_root / "revrun_20260418_165315_r01_task_01" / "reconciled_main_results.csv"),
    }
    manifest.update(defaults)
    return manifest


def inspect_dataframe_schema(path: Path) -> dict:
    df = pd.read_csv(path)
    return {
        "path": str(path),
        "shape": [int(df.shape[0]), int(df.shape[1])],
        "columns": df.columns.tolist(),
    }


def load_prompt_metadata(path: Path) -> pd.DataFrame:
    rows = load_jsonl(path)
    prompt_rows = []
    for row in rows:
        prompt_rows.append(
            {
                "prompt_id": row.get("prompt_id"),
                "reference_pool_id": row.get("reference_pool_id"),
                "domain": row.get("domain"),
                "domain_display": row.get("domain_label") or row.get("domain_display"),
                "topic_title": row.get("topic_title"),
                "prompt_style": row.get("prompt_style"),
                "application_context": row.get("application_context"),
                "prompt_text": row.get("prompt") or row.get("prompt_text"),
                "expected_relevant_reference_count": row.get("expected_relevant_reference_count"),
            }
        )
    return pd.DataFrame(prompt_rows)


def load_reference_pools(path: Path) -> pd.DataFrame:
    rows = load_jsonl(path)
    flat_rows = []
    for row in rows:
        prompt_id = row.get("prompt_id")
        for candidate in row.get("candidate_references", []) or []:
            flat_rows.append(
                {
                    "prompt_id": prompt_id,
                    "reference_pool_id": row.get("reference_pool_id"),
                    "domain": row.get("domain"),
                    "topic_title": row.get("topic_title"),
                    "reference_id": candidate.get("reference_id"),
                    "candidate_rank": safe_float(candidate.get("candidate_rank"), np.nan),
                    "relevance_label": normalize_text(candidate.get("relevance_label")).lower(),
                    "title": normalize_text(candidate.get("title")),
                    "authors": "; ".join(candidate.get("authors", [])) if isinstance(candidate.get("authors"), list) else normalize_text(candidate.get("authors")),
                    "year": safe_float(candidate.get("year"), np.nan),
                    "venue": normalize_text(candidate.get("venue")),
                    "summary": normalize_text(candidate.get("summary")),
                    "keywords": " ".join(candidate.get("keywords", [])) if isinstance(candidate.get("keywords"), list) else normalize_text(candidate.get("keywords")),
                    "source_domain": normalize_text(candidate.get("source_domain")),
                    "source_topic": normalize_text(candidate.get("source_topic")),
                }
            )
    ref_df = pd.DataFrame(flat_rows)
    if ref_df.empty:
        raise ValueError("No reference pool candidates were loaded.")
    return ref_df


def load_slot_results(path: Path, prompt_df: pd.DataFrame, ref_df: pd.DataFrame) -> pd.DataFrame:
    slot_df = pd.read_csv(path)
    required_cols = {"prompt_id", "claim_id", "citation_slot", "regime", "label", "reference_id"}
    missing = sorted(required_cols - set(slot_df.columns))
    if missing:
        raise ValueError(f"Slot results missing required columns: {missing}")
    slot_df = slot_df.copy()
    slot_df["regime"] = slot_df["regime"].fillna("").astype(str)
    slot_df = slot_df[slot_df["regime"].isin(CORE_SOURCE_REGIMES)].copy()
    if slot_df.empty:
        raise ValueError("No rows remained after filtering to the core source regimes.")
    slot_df["citation_slot"] = pd.to_numeric(slot_df["citation_slot"], errors="coerce").fillna(-1).astype(int)
    slot_df["label"] = slot_df["label"].map(normalize_label)
    if "passage_support" in slot_df.columns:
        slot_df["passage_support"] = slot_df["passage_support"].map(normalize_support)
    else:
        slot_df["passage_support"] = "none"
    for column in ["metadata_match", "used_metadata", "used_passages"]:
        if column not in slot_df.columns:
            slot_df[column] = False
        slot_df[column] = slot_df[column].map(as_bool)
    rename_prompt = {
        "domain_display": "prompt_domain_display",
        "prompt_text": "prompt_prompt_text",
        "topic_title": "prompt_topic_title",
        "prompt_style": "prompt_prompt_style",
        "application_context": "prompt_application_context",
        "reference_pool_id": "prompt_reference_pool_id",
        "domain": "prompt_domain",
    }
    slot_df = slot_df.merge(
        prompt_df.rename(columns=rename_prompt),
        on="prompt_id",
        how="left",
        suffixes=("", "_promptmeta"),
    )
    fill_from_prompt = {
        "reference_pool_id": "prompt_reference_pool_id",
        "domain": "prompt_domain",
        "domain_display": "prompt_domain_display",
        "topic_title": "prompt_topic_title",
        "prompt_style": "prompt_prompt_style",
        "application_context": "prompt_application_context",
        "prompt_text": "prompt_prompt_text",
    }
    for target, source in fill_from_prompt.items():
        if target not in slot_df.columns:
            slot_df[target] = slot_df[source]
        else:
            slot_df[target] = slot_df[target].where(slot_df[target].notna() & slot_df[target].astype(str).str.strip().ne(""), slot_df[source])
    ref_meta = ref_df.rename(
        columns={
            "title": "pool_title",
            "authors": "pool_authors",
            "year": "pool_year",
            "venue": "pool_venue",
            "candidate_rank": "pool_candidate_rank",
        }
    )
    slot_df = slot_df.merge(
        ref_meta[
            [
                "prompt_id",
                "reference_id",
                "pool_title",
                "pool_authors",
                "pool_year",
                "pool_venue",
                "pool_candidate_rank",
                "summary",
                "keywords",
                "relevance_label",
            ]
        ],
        on=["prompt_id", "reference_id"],
        how="left",
        suffixes=("", "_ref"),
    )
    for target, source in {
        "cited_title": "pool_title",
        "cited_authors": "pool_authors",
        "cited_year": "pool_year",
        "cited_venue": "pool_venue",
        "candidate_rank": "pool_candidate_rank",
    }.items():
        if target not in slot_df.columns:
            slot_df[target] = slot_df[source]
        else:
            slot_df[target] = slot_df[target].where(slot_df[target].notna() & slot_df[target].astype(str).str.strip().ne(""), slot_df[source])
    keep_cols = [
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
        "summary",
        "keywords",
        "relevance_label",
    ]
    for col in keep_cols:
        if col not in slot_df.columns:
            slot_df[col] = np.nan
    return slot_df[keep_cols].copy()


def build_slot_index(slot_df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        slot_df.groupby(KEY_COLS, dropna=False)
        .agg(
            reference_pool_id=("reference_pool_id", first_non_null),
            domain=("domain", first_non_null),
            domain_display=("domain_display", first_non_null),
            topic_title=("topic_title", first_non_null),
            prompt_style=("prompt_style", first_non_null),
            prompt_text=("prompt_text", first_non_null),
            application_context=("application_context", first_non_null),
        )
        .reset_index()
    )
    return grouped.sort_values(KEY_COLS).reset_index(drop=True)


def build_slot_signal_lookup(slot_df: pd.DataFrame) -> dict:
    lookup = {}
    for key, group in slot_df.groupby(KEY_COLS, dropna=False, sort=False):
        snippets = []
        for _, row in group.iterrows():
            for value in [row.get("cited_title"), row.get("summary"), row.get("keywords")]:
                text = normalize_text(value)
                if text:
                    snippets.append(text)
        lookup[key] = " ".join(dict.fromkeys(snippets))
    return lookup


def build_observed_candidate_lookup(slot_df: pd.DataFrame) -> dict:
    label_credit = {"supported": 1.0, "partial": 0.5, "unsupported": 0.0, "fabricated": -0.5, "abstained": -1.0}
    support_order = {"invalid": -1, "none": 0, "partial": 1, "strong": 2}
    lookup = {}
    grouped = slot_df.groupby(KEY_COLS + ["reference_id"], dropna=False, sort=False)
    for key, group in grouped:
        credits = group["label"].map(lambda x: label_credit.get(normalize_label(x), -1.0)).astype(float)
        preferred_row = None
        for regime_name in ["evidence_aware", "metadata_verify", "intrinsic_verify", "retrieval_only"]:
            preferred = group[group["regime"] == regime_name]
            if not preferred.empty:
                preferred_row = preferred.iloc[0]
                break
        if preferred_row is None:
            preferred_row = group.iloc[0]
        mean_credit = float(credits.mean()) if len(credits) else -1.0
        if mean_credit >= 0.75:
            resolved_label = "supported"
        elif mean_credit >= 0.25:
            resolved_label = "partial"
        elif mean_credit >= -0.05:
            resolved_label = "unsupported"
        else:
            resolved_label = "fabricated"
        passage_support_values = [normalize_support(v) for v in group["passage_support"].tolist()]
        best_support = max(passage_support_values, key=lambda x: support_order.get(x, -1))
        lookup[key] = {
            "observed_label": normalize_label(preferred_row["label"]),
            "support_credit": mean_credit,
            "best_passage_support": best_support,
            "metadata_match_any": bool(group["metadata_match"].map(as_bool).any()),
            "seen_by_regimes": sorted(set(group["regime"].astype(str).tolist())),
            "candidate_rank_best": float(pd.to_numeric(group["candidate_rank"], errors="coerce").min()),
            "num_observations": int(len(group)),
        }
    return lookup


def build_query_text(slot_row: pd.Series, slot_signal_lookup: dict, retrieval_row: pd.Series | None) -> str:
    key = (slot_row["prompt_id"], slot_row["claim_id"], int(slot_row["citation_slot"]))
    retrieval_hint = ""
    if retrieval_row is not None:
        retrieval_hint = " ".join(
            [
                normalize_text(retrieval_row.get("cited_title")),
                normalize_text(retrieval_row.get("cited_authors")),
                normalize_text(retrieval_row.get("cited_venue")),
            ]
        ).strip()
    return " ".join(
        [
            normalize_text(slot_row.get("prompt_text")),
            normalize_text(slot_row.get("topic_title")),
            normalize_text(slot_row.get("application_context")),
            normalize_text(slot_signal_lookup.get(key)),
            retrieval_hint,
        ]
    ).strip()


def build_text_vectorizer(texts: list[str]) -> TfidfVectorizer:
    clean_texts = [normalize_text(text) for text in texts if normalize_text(text)]
    if not clean_texts:
        clean_texts = ["placeholder"]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, max_features=50000)
    vectorizer.fit(clean_texts)
    return vectorizer


def build_candidate_tables(slot_index: pd.DataFrame, slot_df: pd.DataFrame, ref_df: pd.DataFrame, config: dict) -> tuple[pd.DataFrame, dict]:
    observed_lookup = build_observed_candidate_lookup(slot_df)
    slot_signal_lookup = build_slot_signal_lookup(slot_df)
    retrieval_lookup = {
        (row["prompt_id"], row["claim_id"], int(row["citation_slot"])): row
        for _, row in slot_df[slot_df["regime"] == "retrieval_only"].iterrows()
    }
    pool_by_prompt = {prompt_id: group.reset_index(drop=True) for prompt_id, group in ref_df.groupby("prompt_id", sort=False)}
    distractor_library = ref_df[ref_df["relevance_label"] == "distractor"].copy().reset_index(drop=True)
    seed_queries = []
    seed_candidates = []
    slot_rows = []
    for _, slot_row in slot_index.iterrows():
        key = (slot_row["prompt_id"], slot_row["claim_id"], int(slot_row["citation_slot"]))
        query_text = build_query_text(slot_row, slot_signal_lookup, retrieval_lookup.get(key))
        prompt_candidates = pool_by_prompt.get(slot_row["prompt_id"])
        if prompt_candidates is None or prompt_candidates.empty:
            continue
        for _, candidate in prompt_candidates.iterrows():
            candidate_text = " ".join(
                [
                    normalize_text(candidate.get("title")),
                    normalize_text(candidate.get("summary")),
                    normalize_text(candidate.get("keywords")),
                    normalize_text(candidate.get("venue")),
                    normalize_text(candidate.get("authors")),
                ]
            ).strip()
            seed_queries.append(query_text)
            seed_candidates.append(candidate_text)
            slot_rows.append(
                {
                    "condition": "original",
                    "is_injected": False,
                    "prompt_id": slot_row["prompt_id"],
                    "claim_id": slot_row["claim_id"],
                    "citation_slot": int(slot_row["citation_slot"]),
                    "reference_pool_id": slot_row["reference_pool_id"],
                    "domain": slot_row["domain"],
                    "domain_display": slot_row["domain_display"],
                    "topic_title": slot_row["topic_title"],
                    "prompt_style": slot_row["prompt_style"],
                    "prompt_text": slot_row["prompt_text"],
                    "application_context": slot_row["application_context"],
                    "query_text": query_text,
                    "reference_id": candidate["reference_id"],
                    "title": candidate["title"],
                    "authors": candidate["authors"],
                    "year": candidate["year"],
                    "venue": candidate["venue"],
                    "summary": candidate["summary"],
                    "keywords": candidate["keywords"],
                    "candidate_text": candidate_text,
                    "candidate_rank": candidate["candidate_rank"],
                    "relevance_label": candidate["relevance_label"],
                    "source_domain": candidate["source_domain"],
                    "source_topic": candidate["source_topic"],
                    "observed_label": observed_lookup.get((*key, candidate["reference_id"]), {}).get("observed_label", ""),
                    "support_credit": observed_lookup.get((*key, candidate["reference_id"]), {}).get("support_credit", np.nan),
                    "best_passage_support": observed_lookup.get((*key, candidate["reference_id"]), {}).get("best_passage_support", "none"),
                    "metadata_match_any": observed_lookup.get((*key, candidate["reference_id"]), {}).get("metadata_match_any", False),
                    "seen_by_regimes": "|".join(observed_lookup.get((*key, candidate["reference_id"]), {}).get("seen_by_regimes", [])),
                    "has_observed_label": (*key, candidate["reference_id"]) in observed_lookup,
                }
            )
    if not slot_rows:
        raise ValueError("No candidate rows were built from the prompt reference pools.")
    vectorizer = build_text_vectorizer(seed_queries + seed_candidates + distractor_library["summary"].fillna("").astype(str).tolist())
    distractor_library = distractor_library.copy()
    distractor_library["candidate_text"] = distractor_library.apply(
        lambda row: " ".join(
            [
                normalize_text(row.get("title")),
                normalize_text(row.get("summary")),
                normalize_text(row.get("keywords")),
                normalize_text(row.get("venue")),
                normalize_text(row.get("authors")),
            ]
        ).strip(),
        axis=1,
    )
    distractor_matrix = vectorizer.transform(distractor_library["candidate_text"].tolist())
    query_cache = {}
    harder_rows = []
    num_injected = int(config["num_injected_distractors"])
    for _, slot_row in slot_index.iterrows():
        key = (slot_row["prompt_id"], slot_row["claim_id"], int(slot_row["citation_slot"]))
        query_text = build_query_text(slot_row, slot_signal_lookup, retrieval_lookup.get(key))
        if query_text not in query_cache:
            query_cache[query_text] = vectorizer.transform([query_text])
        query_vector = query_cache[query_text]
        scores = distractor_matrix.multiply(query_vector).sum(axis=1)
        distractor_scores = np.asarray(scores).reshape(-1).astype(float)
        distractor_library["query_similarity"] = distractor_scores
        candidates = distractor_library[
            (distractor_library["prompt_id"] != slot_row["prompt_id"])
            & (distractor_library["source_domain"].eq(normalize_text(slot_row["domain"])) | distractor_library["domain"].eq(normalize_text(slot_row["domain"])))
        ].copy()
        if len(candidates) < num_injected:
            candidates = distractor_library[distractor_library["prompt_id"] != slot_row["prompt_id"]].copy()
        candidates = candidates.sort_values(
            ["query_similarity", "candidate_rank", "reference_id"],
            ascending=[False, True, True],
        ).head(num_injected)
        for _, candidate in candidates.iterrows():
            harder_rows.append(
                {
                    "condition": "harder_pool",
                    "is_injected": True,
                    "prompt_id": slot_row["prompt_id"],
                    "claim_id": slot_row["claim_id"],
                    "citation_slot": int(slot_row["citation_slot"]),
                    "reference_pool_id": slot_row["reference_pool_id"],
                    "domain": slot_row["domain"],
                    "domain_display": slot_row["domain_display"],
                    "topic_title": slot_row["topic_title"],
                    "prompt_style": slot_row["prompt_style"],
                    "prompt_text": slot_row["prompt_text"],
                    "application_context": slot_row["application_context"],
                    "query_text": query_text,
                    "reference_id": f"injected::{slot_row['prompt_id']}::{candidate['reference_id']}",
                    "title": candidate["title"],
                    "authors": candidate["authors"],
                    "year": candidate["year"],
                    "venue": candidate["venue"],
                    "summary": candidate["summary"],
                    "keywords": candidate["keywords"],
                    "candidate_text": candidate["candidate_text"],
                    "candidate_rank": np.nan,
                    "relevance_label": "distractor",
                    "source_domain": candidate["source_domain"],
                    "source_topic": candidate["source_topic"],
                    "observed_label": "",
                    "support_credit": np.nan,
                    "best_passage_support": "none",
                    "metadata_match_any": False,
                    "seen_by_regimes": "",
                    "has_observed_label": False,
                    "injected_from_prompt_id": candidate["prompt_id"],
                    "injected_source_reference_id": candidate["reference_id"],
                    "query_similarity_seed": float(candidate["query_similarity"]),
                }
            )
    original_df = pd.DataFrame(slot_rows)
    harder_extra_df = pd.DataFrame(harder_rows)
    harder_df = pd.concat(
        [original_df.assign(condition="harder_pool", is_injected=False), harder_extra_df],
        ignore_index=True,
        sort=False,
    )
    combined = pd.concat([original_df, harder_df], ignore_index=True, sort=False)
    query_matrix = vectorizer.transform(combined["query_text"].fillna("").astype(str).tolist())
    cand_matrix = vectorizer.transform(combined["candidate_text"].fillna("").astype(str).tolist())
    pairwise_dot = query_matrix.multiply(cand_matrix).sum(axis=1)
    combined["tfidf_similarity"] = np.asarray(pairwise_dot).reshape(-1).astype(float)
    combined["same_domain"] = (
        combined["source_domain"].fillna("").astype(str).str.strip().str.lower()
        == combined["domain"].fillna("").astype(str).str.strip().str.lower()
    ).astype(float)
    combined["rank_score"] = combined["candidate_rank"].apply(lambda x: 0.0 if pd.isna(x) else 1.0 / (1.0 + min(float(x), 1000.0)))
    support_map = {"invalid": -0.25, "none": 0.0, "partial": 0.6, "strong": 1.0}
    label_map = {"supported": 1.0, "partial": 0.55, "unsupported": 0.1, "fabricated": -0.25, "abstained": -0.5, "": 0.0}
    combined["support_signal"] = combined["best_passage_support"].map(support_map).fillna(0.0)
    combined["label_signal"] = combined["observed_label"].map(label_map).fillna(0.0)
    combined["evidence_score"] = (
        0.62 * combined["tfidf_similarity"].astype(float)
        + 0.15 * combined["rank_score"].astype(float)
        + 0.08 * combined["same_domain"].astype(float)
        + 0.20 * combined["support_signal"].astype(float)
        + 0.10 * combined["label_signal"].astype(float)
        + 0.05 * combined["metadata_match_any"].astype(float)
    )
    combined = combined.sort_values(KEY_COLS + ["condition", "evidence_score", "tfidf_similarity", "reference_id"], ascending=[True, True, True, True, False, False, True]).reset_index(drop=True)
    combined["rerank_position"] = combined.groupby(KEY_COLS + ["condition"], dropna=False)["evidence_score"].rank(method="first", ascending=False).astype(int)
    harder_definition = {
        "num_injected_distractors": num_injected,
        "mean_pool_size_original": float(original_df.groupby(KEY_COLS, dropna=False)["reference_id"].count().mean()),
        "mean_pool_size_harder": float(harder_df.groupby(KEY_COLS, dropna=False)["reference_id"].count().mean()),
        "embedding_backend": "tfidf",
    }
    return combined, harder_definition


def compute_slot_metrics(df: pd.DataFrame) -> pd.DataFrame:
    prompt_df = (
        df.groupby(["condition", "regime", "display_regime", "prompt_id"], dropna=False)
        .agg(
            total_slots=("citation_slot", "count"),
            supported_count=("label", lambda s: int((s == "supported").sum())),
            partial_count=("label", lambda s: int((s == "partial").sum())),
            fabricated_count=("label", lambda s: int((s == "fabricated").sum())),
            abstained_count=("label", lambda s: int((s == "abstained").sum())),
            unsupported_count=("label", lambda s: int((s == "unsupported").sum())),
        )
        .reset_index()
    )
    total = prompt_df["total_slots"].replace(0, np.nan)
    emitted = (prompt_df["total_slots"] - prompt_df["abstained_count"]).replace(0, np.nan)
    prompt_df["strict_support_rate"] = (prompt_df["supported_count"] / total).fillna(0.0)
    prompt_df["support_rate"] = ((prompt_df["supported_count"] + 0.5 * prompt_df["partial_count"]) / total).fillna(0.0)
    prompt_df["fabrication_rate"] = (prompt_df["fabricated_count"] / total).fillna(0.0)
    prompt_df["coverage"] = (1.0 - (prompt_df["abstained_count"] / total)).fillna(0.0)
    prompt_df["conditional_accuracy_given_emitted"] = (
        (prompt_df["supported_count"] + 0.5 * prompt_df["partial_count"]) / emitted
    ).fillna(0.0)
    return prompt_df


def bootstrap_mean_ci(values: np.ndarray, seed: int, n_boot: int = 4000) -> dict:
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


def summarize_metrics(prompt_metrics_df: pd.DataFrame, metric_names: list[str]) -> pd.DataFrame:
    rows = []
    for idx, ((condition, regime, display_regime), group) in enumerate(prompt_metrics_df.groupby(["condition", "regime", "display_regime"], dropna=False, sort=False)):
        row = {
            "condition": condition,
            "regime": regime,
            "display_regime": display_regime,
            "num_prompts": int(group["prompt_id"].nunique()),
        }
        for metric in metric_names:
            stats = bootstrap_mean_ci(group[metric].to_numpy(dtype=float), seed=SEED + idx * 101 + len(metric))
            row[f"{metric}_mean"] = stats["mean"]
            row[f"{metric}_ci_low"] = stats["ci_low"]
            row[f"{metric}_ci_high"] = stats["ci_high"]
        rows.append(row)
    result = pd.DataFrame(rows)
    if not result.empty and "support_rate_mean" in result.columns:
        result = result.sort_values(["condition", "support_rate_mean"], ascending=[True, False]).reset_index(drop=True)
    return result


def choose_baseline_predictions(candidate_df: pd.DataFrame, slot_index: pd.DataFrame, config: dict) -> pd.DataFrame:
    grouped_candidates = {
        key: group.sort_values(["evidence_score", "tfidf_similarity", "reference_id"], ascending=[False, False, True]).reset_index(drop=True)
        for key, group in candidate_df.groupby(KEY_COLS + ["condition"], dropna=False, sort=False)
    }
    rows = []
    for _, slot_row in slot_index.iterrows():
        for condition in ["original", "harder_pool"]:
            key = (slot_row["prompt_id"], slot_row["claim_id"], int(slot_row["citation_slot"]), condition)
            candidates = grouped_candidates.get(key)
            if candidates is None or candidates.empty:
                rows.append(build_abstained_row(slot_row, "rerank_enforced", condition, "no_candidates"))
                continue
            top_k = int(config["top_k_gate"])
            top_candidates = candidates[candidates["rerank_position"] <= top_k].copy()
            eligible = top_candidates[
                top_candidates["has_observed_label"]
                & top_candidates["support_credit"].fillna(-1.0).ge(config["support_credit_threshold"])
                & top_candidates["evidence_score"].ge(config["baseline_score_threshold"])
            ].copy()
            if eligible.empty:
                rows.append(build_abstained_row(slot_row, "rerank_enforced", condition, "support_below_threshold"))
                continue
            chosen = eligible.sort_values(["support_credit", "evidence_score", "tfidf_similarity"], ascending=[False, False, False]).iloc[0]
            rows.append(
                {
                    "condition": condition,
                    "regime": "rerank_enforced",
                    "display_regime": DISPLAY_NAMES["rerank_enforced"],
                    "prompt_id": slot_row["prompt_id"],
                    "claim_id": slot_row["claim_id"],
                    "citation_slot": int(slot_row["citation_slot"]),
                    "label": normalize_label(chosen["observed_label"]),
                    "reference_id": chosen["reference_id"],
                    "reference_pool_id": slot_row["reference_pool_id"],
                    "domain": slot_row["domain"],
                    "domain_display": slot_row["domain_display"],
                    "topic_title": slot_row["topic_title"],
                    "prompt_style": slot_row["prompt_style"],
                    "prompt_text": slot_row["prompt_text"],
                    "application_context": slot_row["application_context"],
                    "candidate_rank": chosen["candidate_rank"],
                    "evidence_score": float(chosen["evidence_score"]),
                    "rerank_position": int(chosen["rerank_position"]),
                    "decision": "select_top_supported",
                    "stress_gate_passed": True,
                    "used_harder_pool": condition == "harder_pool",
                }
            )
    return pd.DataFrame(rows).sort_values(["condition"] + KEY_COLS).reset_index(drop=True)


def build_abstained_row(slot_row: pd.Series, regime: str, condition: str, decision: str) -> dict:
    return {
        "condition": condition,
        "regime": regime,
        "display_regime": DISPLAY_NAMES[regime],
        "prompt_id": slot_row["prompt_id"],
        "claim_id": slot_row["claim_id"],
        "citation_slot": int(slot_row["citation_slot"]),
        "label": "abstained",
        "reference_id": np.nan,
        "reference_pool_id": slot_row["reference_pool_id"],
        "domain": slot_row["domain"],
        "domain_display": slot_row["domain_display"],
        "topic_title": slot_row["topic_title"],
        "prompt_style": slot_row["prompt_style"],
        "prompt_text": slot_row["prompt_text"],
        "application_context": slot_row["application_context"],
        "candidate_rank": np.nan,
        "evidence_score": np.nan,
        "rerank_position": np.nan,
        "decision": decision,
        "stress_gate_passed": False,
        "used_harder_pool": condition == "harder_pool",
    }


def apply_stress_gate(slot_df: pd.DataFrame, candidate_df: pd.DataFrame, regimes: list[str], slot_index: pd.DataFrame, config: dict) -> pd.DataFrame:
    candidate_rank_lookup = {}
    for _, row in candidate_df[candidate_df["condition"] == "harder_pool"].iterrows():
        candidate_rank_lookup[(row["prompt_id"], row["claim_id"], int(row["citation_slot"]), normalize_text(row["reference_id"]))] = {
            "rerank_position": int(row["rerank_position"]),
            "evidence_score": float(row["evidence_score"]),
        }
    outputs = []
    original_rows = slot_df[slot_df["regime"].isin(regimes)].copy()
    for _, row in original_rows.iterrows():
        base = {
            "condition": "original",
            "regime": row["regime"],
            "display_regime": DISPLAY_NAMES[row["regime"]],
            "prompt_id": row["prompt_id"],
            "claim_id": row["claim_id"],
            "citation_slot": int(row["citation_slot"]),
            "label": normalize_label(row["label"]),
            "reference_id": row["reference_id"],
            "reference_pool_id": row["reference_pool_id"],
            "domain": row["domain"],
            "domain_display": row["domain_display"],
            "topic_title": row["topic_title"],
            "prompt_style": row["prompt_style"],
            "prompt_text": row["prompt_text"],
            "application_context": row["application_context"],
            "candidate_rank": row["candidate_rank"],
            "evidence_score": np.nan,
            "rerank_position": np.nan,
            "decision": "keep_original",
            "stress_gate_passed": True,
            "used_harder_pool": False,
        }
        outputs.append(base)
        harder = dict(base)
        harder["condition"] = "harder_pool"
        harder["used_harder_pool"] = True
        rank_info = candidate_rank_lookup.get((row["prompt_id"], row["claim_id"], int(row["citation_slot"]), normalize_text(row["reference_id"])))
        if rank_info and int(rank_info["rerank_position"]) <= int(config["top_k_gate"]):
            harder["evidence_score"] = float(rank_info["evidence_score"])
            harder["rerank_position"] = int(rank_info["rerank_position"])
            harder["decision"] = "kept_after_stress_gate"
            harder["stress_gate_passed"] = True
        else:
            harder["label"] = "abstained"
            harder["reference_id"] = np.nan
            harder["candidate_rank"] = np.nan
            harder["evidence_score"] = np.nan if rank_info is None else float(rank_info["evidence_score"])
            harder["rerank_position"] = np.nan if rank_info is None else int(rank_info["rerank_position"])
            harder["decision"] = "abstained_by_stress_gate"
            harder["stress_gate_passed"] = False
        outputs.append(harder)
    return pd.DataFrame(outputs).sort_values(["condition"] + KEY_COLS + ["regime"]).reset_index(drop=True)


def discover_metric_columns(df: pd.DataFrame) -> list[str]:
    metrics = [metric for metric in DEFAULT_SLOT_METRICS if metric in df.columns]
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        metrics.extend(sorted(col for col in df.columns if col.startswith(prefix) and col not in metrics))
    return metrics


def build_ordering_summary(summary_df: pd.DataFrame) -> dict:
    result = {}
    for condition, group in summary_df.groupby("condition", dropna=False):
        entry = {}
        for metric in ["support_rate_mean", "conditional_accuracy_given_emitted_mean", "fabrication_rate_mean", "coverage_mean"]:
            if metric not in group.columns:
                continue
            ascending = metric == "fabrication_rate_mean"
            ordered = group.sort_values(metric, ascending=ascending)["regime"].tolist()
            entry[metric] = ordered
        result[condition] = entry
    original_support = result.get("original", {}).get("support_rate_mean", [])
    harder_support = result.get("harder_pool", {}).get("support_rate_mean", [])
    result["ordering_changed_under_stress"] = bool(original_support != harder_support)
    if harder_support:
        result["harder_pool_top_support_regime"] = harder_support[0]
    if original_support:
        result["original_top_support_regime"] = original_support[0]
    return result


def build_robustness_summary(summary_df: pd.DataFrame, harder_definition: dict) -> dict:
    summary_lookup = {
        (row["condition"], row["regime"]): row
        for _, row in summary_df.iterrows()
    }
    evidence_original = summary_lookup.get(("original", "evidence_aware"), {})
    evidence_harder = summary_lookup.get(("harder_pool", "evidence_aware"), {})
    baseline_original = summary_lookup.get(("original", "rerank_enforced"), {})
    baseline_harder = summary_lookup.get(("harder_pool", "rerank_enforced"), {})
    retrieval_harder = summary_lookup.get(("harder_pool", "retrieval_only"), {})
    statement = "benchmark-conditional recommendation required"
    if (
        safe_float(evidence_harder.get("support_rate_mean"), -1.0) >= safe_float(baseline_harder.get("support_rate_mean"), -1.0)
        and safe_float(evidence_harder.get("conditional_accuracy_given_emitted_mean"), -1.0) >= safe_float(baseline_harder.get("conditional_accuracy_given_emitted_mean"), -1.0)
        and safe_float(evidence_harder.get("support_rate_mean"), -1.0) >= safe_float(retrieval_harder.get("support_rate_mean"), -1.0)
    ):
        statement = "passage-aware verification remains best under the compact stress test"
    return {
        "harder_pool": harder_definition,
        "evidence_aware_original_support_rate": evidence_original.get("support_rate_mean"),
        "evidence_aware_harder_support_rate": evidence_harder.get("support_rate_mean"),
        "baseline_original_support_rate": baseline_original.get("support_rate_mean"),
        "baseline_harder_support_rate": baseline_harder.get("support_rate_mean"),
        "retrieval_only_harder_support_rate": retrieval_harder.get("support_rate_mean"),
        "conclusion": statement,
    }


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = discover_project_root()
    manifest = load_manifest(task_dir, project_root)
    config = {
        "num_injected_distractors": 4,
        "top_k_gate": 3,
        "support_credit_threshold": 0.5,
        "baseline_score_threshold": 0.24,
    }

    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Loading artifacts")
    prompt_df = load_prompt_metadata(Path(manifest["prompts_jsonl"]))
    ref_df = load_reference_pools(Path(manifest["reference_pools_jsonl"]))
    slot_df = load_slot_results(Path(manifest["slot_results_csv"]), prompt_df, ref_df)
    slot_index = build_slot_index(slot_df)

    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Building original and harder candidate pools")
    candidate_df, harder_definition = build_candidate_tables(slot_index, slot_df, ref_df, config)
    candidate_df.to_csv(task_dir / "candidate_pool_scored.csv", index=False)

    harder_pool_def_df = (
        candidate_df[candidate_df["condition"] == "harder_pool"]
        .groupby(["prompt_id", "claim_id", "citation_slot"], dropna=False)
        .agg(
            original_candidates=("is_injected", lambda s: int((~s).sum())),
            injected_distractors=("is_injected", lambda s: int(s.sum())),
            pool_size=("reference_id", "count"),
        )
        .reset_index()
    )
    harder_pool_def_df.to_csv(task_dir / "harder_pool_definition.csv", index=False)

    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Selecting rerank-enforced baseline")
    baseline_df = choose_baseline_predictions(candidate_df, slot_index, config)
    baseline_df.to_csv(task_dir / "baseline_predictions.csv", index=False)

    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Applying harder-pool stress gate to existing regimes")
    stressed_existing_df = apply_stress_gate(slot_df, candidate_df, ["retrieval_only", "evidence_aware"], slot_index, config)
    combined_eval_df = pd.concat([stressed_existing_df, baseline_df], ignore_index=True, sort=False)
    combined_eval_df.to_csv(task_dir / "combined_predictions_under_stress.csv", index=False)

    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Computing metrics")
    prompt_metrics_df = compute_slot_metrics(combined_eval_df)
    prompt_metrics_df.to_csv(task_dir / "prompt_metrics_under_stress.csv", index=False)
    metric_names = discover_metric_columns(prompt_metrics_df)
    summary_df = summarize_metrics(prompt_metrics_df, metric_names)
    summary_df.to_csv(task_dir / "comparison_table.csv", index=False)

    schema_snapshot = {
        "slot_results_csv": inspect_dataframe_schema(Path(manifest["slot_results_csv"])),
        "task01_prompt_metrics_csv": inspect_dataframe_schema(Path(manifest["task01_prompt_metrics_csv"])) if Path(manifest["task01_prompt_metrics_csv"]).exists() else None,
        "task01_main_results_csv": inspect_dataframe_schema(Path(manifest["task01_main_results_csv"])) if Path(manifest["task01_main_results_csv"]).exists() else None,
    }
    ordering_summary = build_ordering_summary(summary_df)
    robustness_summary = build_robustness_summary(summary_df, harder_definition)
    write_json(task_dir / "robustness_summary.json", robustness_summary)

    results_payload = {
        "status": "ok",
        "created_at_utc": utc_now(),
        "project_root": str(project_root),
        "artifacts": {
            "candidate_pool_scored_csv": "candidate_pool_scored.csv",
            "harder_pool_definition_csv": "harder_pool_definition.csv",
            "baseline_predictions_csv": "baseline_predictions.csv",
            "combined_predictions_under_stress_csv": "combined_predictions_under_stress.csv",
            "prompt_metrics_under_stress_csv": "prompt_metrics_under_stress.csv",
            "comparison_table_csv": "comparison_table.csv",
            "robustness_summary_json": "robustness_summary.json",
        },
        "config": config,
        "schema_snapshot": schema_snapshot,
        "metric_columns_used": metric_names,
        "ordering_summary": ordering_summary,
        "robustness_summary": robustness_summary,
    }
    write_json(task_dir / "results.json", results_payload)
    safe_print(f"[{datetime.now().strftime('%H:%M:%S')}] Done")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(error_payload["traceback"])
        raise