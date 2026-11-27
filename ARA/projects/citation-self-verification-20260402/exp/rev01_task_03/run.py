#!/usr/bin/env python3
import json
import math
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DISPLAY_NAMES = {
    "retrieval_only": "Retrieval-only",
    "intrinsic_verify": "Intrinsic self-verification",
    "metadata_verify": "Metadata-aware verification",
    "evidence_aware": "Evidence-aware verification",
    "evidence_control_baseline": "Evidence-control baseline",
    "evidence_ranking_baseline": "Evidence-control baseline",
}

METHOD_ORDER = [
    "retrieval_only",
    "intrinsic_verify",
    "metadata_verify",
    "evidence_aware",
    "evidence_control_baseline",
]

LABEL_SCORE = {
    "fabricated": 0,
    "unsupported": 1,
    "abstained": 2,
    "partial": 3,
    "supported": 4,
}

METRICS = [
    "support_rate",
    "strict_support_rate",
    "fabricated_citation_rate",
    "abstention_rate",
    "coverage",
    "correctness_given_emitted",
]

BOOTSTRAP_SAMPLES = 3000
SEED = 13


def log(message):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def safe_float(value, default=np.nan):
    try:
        if value is None:
            return default
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return default
        value = float(value)
        if math.isnan(value):
            return default
        return value
    except Exception:
        return default


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def normalize_regime(value):
    key = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "retrieval": "retrieval_only",
        "intrinsic": "intrinsic_verify",
        "intrinsic_verification": "intrinsic_verify",
        "metadata_aware": "metadata_verify",
        "metadata_aware_verification": "metadata_verify",
        "evidence_aware": "evidence_aware",
        "evidence_aware_verification": "evidence_aware",
        "passage_aware": "evidence_aware",
        "passage_aware_verification": "evidence_aware",
        "evidence_ranking_baseline": "evidence_control_baseline",
    }
    return aliases.get(key, key)


def normalize_label(value):
    key = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "supported": "supported",
        "support": "supported",
        "strong": "supported",
        "partial": "partial",
        "partially_supported": "partial",
        "partial_support": "partial",
        "unsupported": "unsupported",
        "none": "unsupported",
        "fabricated": "fabricated",
        "fake": "fabricated",
        "hallucinated": "fabricated",
        "invalid": "fabricated",
        "abstained": "abstained",
        "abstain": "abstained",
        "missing": "abstained",
        "no_citation": "abstained",
    }
    return aliases.get(key, key if key else "unknown")


def display_name(regime):
    return DISPLAY_NAMES.get(regime, normalize_text(regime).replace("_", " ").title())


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read_jsonl(path):
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def read_csv(path):
    return pd.read_csv(path)


def candidate_roots(start_dir):
    start_dir = Path(start_dir).resolve()
    roots = [start_dir]
    roots.extend(start_dir.parents)
    seen = set()
    out = []
    for root in roots:
        key = str(root)
        if key not in seen and root.exists():
            seen.add(key)
            out.append(root)
    return out


def find_nearest(patterns, start_dir):
    for root in candidate_roots(start_dir):
        for pattern in patterns:
            matches = sorted(root.glob(pattern))
            if matches:
                return matches[0].resolve()
    return None


def discover_inputs(cwd):
    inputs = {
        "task1_method_metrics_csv": find_nearest(["**/exp/rev01_task_01/reconciled_method_metrics.csv"], cwd),
        "task1_domain_metrics_csv": find_nearest(["**/exp/rev01_task_01/reconciled_domain_metrics.csv"], cwd),
        "task1_slot_table_csv": find_nearest(["**/exp/rev01_task_01/canonical_per_example_slot_table.csv"], cwd),
        "task1_prompt_table_csv": find_nearest(["**/exp/rev01_task_01/canonical_per_example_prompt_table.csv"], cwd),
        "task1_provenance_json": find_nearest(["**/exp/rev01_task_01/provenance_manifest.json"], cwd),
        "task2_comparison_csv": find_nearest(["**/exp/rev01_task_02/comparison_table.csv"], cwd),
        "task2_seed_robustness_csv": find_nearest(["**/exp/rev01_task_02/seed_robustness_summary.csv"], cwd),
        "task2_domain_variance_csv": find_nearest(["**/exp/rev01_task_02/per_domain_variance.csv"], cwd),
        "task2_prompt_variance_csv": find_nearest(["**/exp/rev01_task_02/per_prompt_variance.csv"], cwd),
        "task2_slot_results_csv": find_nearest(["**/exp/rev01_task_02/all_methods_slot_results.csv"], cwd),
        "task2_prompt_summary_csv": find_nearest(["**/exp/rev01_task_02/all_methods_prompt_summary.csv"], cwd),
        "task2_baseline_predictions_csv": find_nearest(["**/exp/rev01_task_02/baseline_predictions.csv"], cwd),
        "task2_candidate_pool_scored_csv": find_nearest(["**/exp/rev01_task_02/candidate_pool_scored.csv"], cwd),
        "task2_results_json": find_nearest(["**/exp/rev01_task_02/results.json"], cwd),
        "prompts_jsonl": find_nearest(
            ["**/exp/task_03/data/benchmark/prompts.jsonl", "**/exp/task_02/data/benchmark/prompts.jsonl"], cwd
        ),
        "reference_pools_jsonl": find_nearest(
            ["**/exp/task_03/data/benchmark/reference_pools.jsonl", "**/exp/task_02/data/benchmark/reference_pools.jsonl"],
            cwd,
        ),
    }
    return {key: (str(value) if value else None) for key, value in inputs.items()}


def ensure_required(inputs, keys):
    missing = [key for key in keys if not inputs.get(key)]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {', '.join(missing)}")


def percent(value):
    value = safe_float(value, default=np.nan)
    return np.nan if pd.isna(value) else 100.0 * value


def format_pct(value, digits=1):
    value = safe_float(value, default=np.nan)
    if pd.isna(value):
        return "NA"
    return f"{100.0 * value:.{digits}f}"


def format_ci(mean, low, high, digits=1):
    values = [safe_float(mean), safe_float(low), safe_float(high)]
    if any(pd.isna(v) for v in values):
        return "NA"
    return f"{format_pct(values[0], digits)} [{format_pct(values[1], digits)}, {format_pct(values[2], digits)}]"


def bootstrap_mean_ci(values, samples=BOOTSTRAP_SAMPLES, seed=SEED):
    values = np.asarray([safe_float(v) for v in values], dtype=float)
    values = values[~np.isnan(values)]
    if len(values) == 0:
        return np.nan, np.nan, np.nan
    mean = float(values.mean())
    if len(values) == 1:
        return mean, mean, mean
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(values), size=(samples, len(values)))
    sample_means = values[idx].mean(axis=1)
    low, high = np.percentile(sample_means, [2.5, 97.5])
    return mean, float(low), float(high)


def serializable_records(df):
    if df is None or df.empty:
        return []
    safe_df = df.copy()
    safe_df = safe_df.replace({np.nan: None})
    return safe_df.to_dict(orient="records")


def method_sort_key(regime):
    return METHOD_ORDER.index(regime) if regime in METHOD_ORDER else 999


def normalize_join_key_value(value, column_name):
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    name = normalize_text(column_name).lower()
    if name == "citation_slot":
        numeric = safe_float(value, default=np.nan)
        if not pd.isna(numeric):
            if float(numeric).is_integer():
                return str(int(numeric))
            return f"{numeric:.6f}".rstrip("0").rstrip(".")
        return normalize_text(value)
    return normalize_text(value)


def standardize_join_columns(df, columns):
    df = df.copy()
    for column in columns:
        if column in df.columns:
            df[column] = df[column].map(lambda x, c=column: normalize_join_key_value(x, c))
    return df


def coerce_numeric_columns(df, columns):
    df = df.copy()
    for column in columns:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def prepare_method_table(comparison_df, robustness_df):
    df = comparison_df.copy()
    df["regime"] = df["regime"].map(normalize_regime)
    df["display_regime"] = df["regime"].map(display_name)

    robustness = robustness_df.copy()
    robustness["regime"] = robustness["regime"].map(normalize_regime)
    robustness["display_regime"] = robustness["regime"].map(display_name)

    merged = df.merge(
        robustness,
        on=["regime", "display_regime"],
        how="left",
        suffixes=("", "_robust"),
    )

    baseline_rows = merged.loc[merged["regime"] == "retrieval_only"]
    baseline = baseline_rows.iloc[0] if not baseline_rows.empty else None
    baseline_support = safe_float(baseline["support_rate_mean"], 0.0) if baseline is not None else 0.0
    baseline_fabrication = safe_float(baseline["fabricated_citation_rate_mean"], 0.0) if baseline is not None else 0.0
    baseline_coverage = safe_float(baseline["coverage_mean"], 0.0) if baseline is not None else 0.0
    baseline_abstention = safe_float(baseline["abstention_rate_mean"], 0.0) if baseline is not None else 0.0

    merged["delta_support_vs_retrieval_pp"] = 100.0 * (merged["support_rate_mean"] - baseline_support)
    merged["delta_fabrication_vs_retrieval_pp"] = 100.0 * (
        merged["fabricated_citation_rate_mean"] - baseline_fabrication
    )
    merged["delta_coverage_vs_retrieval_pp"] = 100.0 * (merged["coverage_mean"] - baseline_coverage)
    merged["delta_abstention_vs_retrieval_pp"] = 100.0 * (merged["abstention_rate_mean"] - baseline_abstention)
    merged["relative_fabrication_reduction_pct"] = merged["fabricated_citation_rate_mean"].apply(
        lambda x: np.nan if baseline_fabrication <= 0 else 100.0 * (1.0 - safe_float(x, 0.0) / baseline_fabrication)
    )
    merged["method_rank_support"] = merged["support_rate_mean"].rank(method="dense", ascending=False).astype(int)
    merged["method_rank_fabrication"] = merged["fabricated_citation_rate_mean"].rank(method="dense", ascending=True).astype(
        int
    )
    merged["order"] = merged["regime"].map(method_sort_key)
    merged = merged.sort_values(["order", "regime"]).drop(columns=["order"]).reset_index(drop=True)
    return merged


def compute_group_summary(prompt_df, group_cols):
    if prompt_df is None or prompt_df.empty:
        return pd.DataFrame()
    missing = [col for col in group_cols if col not in prompt_df.columns]
    if missing:
        return pd.DataFrame()

    rows = []
    for keys, group in prompt_df.groupby(group_cols, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {col: key for col, key in zip(group_cols, keys)}
        if "regime" in row:
            row["regime"] = normalize_regime(row["regime"])
            row["display_regime"] = display_name(row["regime"])
        row["num_prompts"] = int(group["prompt_id"].nunique()) if "prompt_id" in group.columns else int(len(group))
        for metric in METRICS:
            if metric not in group.columns:
                continue
            values = pd.to_numeric(group[metric], errors="coerce").to_numpy()
            mean, low, high = bootstrap_mean_ci(values)
            row[f"{metric}_mean"] = mean
            row[f"{metric}_ci_low"] = low
            row[f"{metric}_ci_high"] = high
            row[f"{metric}_summary"] = format_ci(mean, low, high)
            row[f"{metric}_std"] = float(np.nanstd(values, ddof=1)) if np.sum(~np.isnan(values)) > 1 else 0.0
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    if "regime" in df.columns:
        df["order"] = df["regime"].map(method_sort_key)
        sort_cols = ["order"] + [col for col in group_cols if col != "regime"]
        df = df.sort_values(sort_cols).drop(columns=["order"]).reset_index(drop=True)
    return df


def prepare_prompt_tables(prompt_summary_df, prompts_meta):
    prompt_df = prompt_summary_df.copy()
    if "regime" in prompt_df.columns:
        prompt_df["regime"] = prompt_df["regime"].map(normalize_regime)
    prompt_df = coerce_numeric_columns(prompt_df, METRICS)

    if prompts_meta is not None and not prompts_meta.empty and "prompt_id" in prompt_df.columns and "prompt_id" in prompts_meta.columns:
        extra_cols = [c for c in ["prompt_id", "domain_label", "focus_area", "prompt", "application_context"] if c in prompts_meta.columns]
        if extra_cols:
            prompt_df = prompt_df.merge(prompts_meta[extra_cols].drop_duplicates("prompt_id"), on="prompt_id", how="left")
    return prompt_df


def build_reference_lookup(reference_pools_rows):
    pool_rows = []
    ref_rows = []
    for row in reference_pools_rows:
        pool_rows.append(
            {
                "prompt_id": row.get("prompt_id"),
                "reference_pool_id": row.get("reference_pool_id"),
                "domain": row.get("domain"),
                "topic_title": row.get("topic_title"),
            }
        )
        for candidate in row.get("candidate_references", []):
            ref_rows.append(
                {
                    "prompt_id": row.get("prompt_id"),
                    "reference_pool_id": row.get("reference_pool_id"),
                    "reference_id": candidate.get("reference_id"),
                    "candidate_rank": candidate.get("candidate_rank"),
                    "summary": candidate.get("summary"),
                    "keywords": "; ".join(candidate.get("keywords", [])),
                    "title": candidate.get("title"),
                    "authors": "; ".join(candidate.get("authors", [])),
                    "year": candidate.get("year"),
                    "venue": candidate.get("venue"),
                    "relevance_label": candidate.get("relevance_label"),
                    "source_domain": candidate.get("source_domain"),
                    "source_topic": candidate.get("source_topic"),
                }
            )
    return pd.DataFrame(pool_rows), pd.DataFrame(ref_rows)


def citation_string(title, authors, year, venue, reference_id=None):
    parts = []
    if normalize_text(title):
        parts.append(normalize_text(title))
    if normalize_text(authors):
        parts.append(normalize_text(authors))
    if normalize_text(year):
        parts.append(normalize_text(year))
    if normalize_text(venue):
        parts.append(normalize_text(venue))
    if normalize_text(reference_id):
        parts.append(f"[{normalize_text(reference_id)}]")
    return " | ".join(parts) if parts else "No citation emitted"


def synthesize_claim(row):
    claim_id = normalize_text(row.get("claim_id"))
    topic_title = normalize_text(row.get("topic_title"))
    prompt_style = normalize_text(row.get("prompt_style")).replace("_", " ")
    application_context = normalize_text(row.get("application_context"))
    cited_title = normalize_text(row.get("cited_title"))

    slot_num = None
    if claim_id and "_claim_" in claim_id:
        try:
            slot_num = int(claim_id.split("_claim_")[-1])
        except Exception:
            slot_num = None

    fragments = []
    fragments.append(f"Claim {slot_num}" if slot_num is not None else "Generated claim")
    if topic_title:
        fragments.append(f"about {topic_title}")
    if prompt_style:
        fragments.append(f"in a {prompt_style} prompt")
    if application_context:
        fragments.append(f"for {application_context}")
    if cited_title:
        fragments.append(f'originally linked to "{cited_title}"')

    text = " ".join(fragments).strip()
    if not text.endswith("."):
        text += "."
    return text


def make_evidence_snippet(reference_row, fallback_summary=""):
    summary = ""
    if isinstance(reference_row, dict):
        summary = normalize_text(reference_row.get("summary"))
    if not summary:
        summary = normalize_text(fallback_summary)
    if not summary:
        return "No supporting evidence snippet was found in the retrieved pool."
    if len(summary) > 220:
        return summary[:217].rstrip() + "..."
    return summary


def prepare_example_base(slot_df, candidate_pool_df, ref_lookup_df):
    base = slot_df.copy()
    if "regime" in base.columns:
        base["regime"] = base["regime"].map(normalize_regime)
    if "label" in base.columns:
        base["label"] = base["label"].map(normalize_label)

    merge_cols = [c for c in ["prompt_id", "claim_id", "citation_slot", "reference_id"] if c in base.columns]
    base = standardize_join_columns(base, merge_cols)

    if candidate_pool_df is not None and not candidate_pool_df.empty:
        cand = candidate_pool_df.copy()
        cand = standardize_join_columns(cand, merge_cols)
        sort_cols = [c for c in ["evidence_score", "estimated_support", "candidate_rank_best", "candidate_rank"] if c in cand.columns]
        ascending = [False, False, True, True][: len(sort_cols)]
        if sort_cols:
            cand = cand.sort_values(sort_cols, ascending=ascending, na_position="last")
        keep_cols = merge_cols + [
            c
            for c in [
                "slot_signal_text",
                "summary",
                "evidence_score",
                "estimated_support",
                "query_text",
                "candidate_text",
                "observed_support_best",
            ]
            if c in cand.columns
        ]
        cand = cand[keep_cols].drop_duplicates(subset=merge_cols, keep="first")
        base = base.merge(cand, on=merge_cols, how="left", suffixes=("", "_cand"))

    if ref_lookup_df is not None and not ref_lookup_df.empty:
        ref_subset = ref_lookup_df.copy().rename(
            columns={
                "title": "pool_title",
                "authors": "pool_authors",
                "year": "pool_year",
                "venue": "pool_venue",
                "summary": "pool_summary",
                "relevance_label": "pool_relevance_label_lookup",
            }
        )
        ref_merge_cols = [c for c in ["prompt_id", "reference_id"] if c in ref_subset.columns]
        ref_subset = standardize_join_columns(ref_subset, ref_merge_cols)
        keep_cols = [
            c
            for c in [
                "prompt_id",
                "reference_pool_id",
                "reference_id",
                "candidate_rank",
                "pool_title",
                "pool_authors",
                "pool_year",
                "pool_venue",
                "pool_summary",
                "pool_relevance_label_lookup",
            ]
            if c in ref_subset.columns
        ]
        ref_subset = ref_subset[keep_cols].drop_duplicates(subset=[c for c in ["prompt_id", "reference_id"] if c in keep_cols])
        base = base.merge(ref_subset, on=["prompt_id", "reference_id"], how="left", suffixes=("", "_pool"))

    return base


def select_qualitative_examples(slot_df, ref_lookup_df, max_examples=6):
    if slot_df is None or slot_df.empty:
        return pd.DataFrame()

    key_cols = [c for c in ["prompt_id", "claim_id", "citation_slot"] if c in slot_df.columns]
    if len(key_cols) != 3:
        return pd.DataFrame()

    ref_map = {}
    if ref_lookup_df is not None and not ref_lookup_df.empty:
        ref_df = standardize_join_columns(ref_lookup_df, ["prompt_id", "reference_id"])
        for _, row in ref_df.iterrows():
            ref_map[(normalize_text(row.get("prompt_id")), normalize_text(row.get("reference_id")))] = row.to_dict()

    rows = []
    for _, group in slot_df.groupby(key_cols, dropna=False):
        by_regime = {}
        for _, row in group.iterrows():
            regime = normalize_regime(row.get("regime"))
            if regime not in by_regime:
                by_regime[regime] = row.to_dict()

        retrieval = by_regime.get("retrieval_only")
        if retrieval is None:
            continue

        candidate_methods = [
            method
            for method in ["evidence_control_baseline", "evidence_aware", "metadata_verify", "intrinsic_verify"]
            if method in by_regime
        ]
        ranked_candidates = sorted(
            candidate_methods,
            key=lambda method: (
                LABEL_SCORE.get(normalize_label(by_regime[method].get("label")), -1),
                1 if normalize_text(by_regime[method].get("reference_id")) != normalize_text(retrieval.get("reference_id")) else 0,
            ),
            reverse=True,
        )
        final_method = ranked_candidates[0] if ranked_candidates else "retrieval_only"
        final_row = by_regime[final_method]

        retrieval_label = normalize_label(retrieval.get("label"))
        final_label = normalize_label(final_row.get("label"))
        improvement = LABEL_SCORE.get(final_label, -1) - LABEL_SCORE.get(retrieval_label, -1)

        reference_changed = normalize_text(final_row.get("reference_id")) != normalize_text(retrieval.get("reference_id"))
        original_ref = ref_map.get((normalize_text(retrieval.get("prompt_id")), normalize_text(retrieval.get("reference_id"))), {})
        final_ref = ref_map.get((normalize_text(final_row.get("prompt_id")), normalize_text(final_row.get("reference_id"))), {})

        claim_text = ""
        for field in ["claim_text", "sentence_text", "generated_claim", "slot_signal_text", "candidate_text"]:
            if field in group.columns:
                claim_text = normalize_text(final_row.get(field)) or normalize_text(retrieval.get(field))
                if claim_text:
                    break
        if not claim_text:
            claim_text = synthesize_claim(final_row)

        case_type = None
        if retrieval_label in {"fabricated", "unsupported"} and final_label in {"supported", "partial", "abstained"} and improvement >= 1:
            case_type = "successful_correction"
        elif final_label in {"fabricated", "unsupported"}:
            case_type = "remaining_failure"
        elif retrieval_label == "fabricated" and final_label == "partial":
            case_type = "successful_correction"

        if case_type is None:
            continue

        score = 0.0
        score += 10.0 * max(improvement, 0)
        score += 3.0 if retrieval_label == "fabricated" else 0.0
        score += 2.0 if final_label == "supported" else 0.0
        score += 1.5 if reference_changed else 0.0
        score += 1.0 if normalize_text(final_row.get("domain")) else 0.0
        if case_type == "remaining_failure":
            score += 2.0 if final_method == "evidence_aware" else 0.0

        evidence_snippet = make_evidence_snippet(final_ref, fallback_summary=final_row.get("pool_summary") or final_row.get("summary"))
        original_evidence_snippet = make_evidence_snippet(
            original_ref, fallback_summary=retrieval.get("pool_summary") or retrieval.get("summary")
        )
        final_action = "abstention" if final_label == "abstained" else f"{display_name(final_method)} citation"

        citation_slot_value = normalize_text(final_row.get("citation_slot"))
        citation_slot_numeric = safe_float(citation_slot_value, default=np.nan)
        rows.append(
            {
                "case_type": case_type,
                "score": score,
                "selected_final_regime": final_method,
                "selected_final_regime_display": display_name(final_method),
                "prompt_id": normalize_text(final_row.get("prompt_id")),
                "claim_id": normalize_text(final_row.get("claim_id")),
                "citation_slot": int(citation_slot_numeric) if not pd.isna(citation_slot_numeric) else citation_slot_value,
                "domain": normalize_text(final_row.get("domain")),
                "topic_title": normalize_text(final_row.get("topic_title")),
                "prompt_style": normalize_text(final_row.get("prompt_style")),
                "claim": claim_text,
                "original_label": retrieval_label,
                "final_label": final_label,
                "improvement_points": improvement,
                "reference_changed": reference_changed,
                "prompt_text": normalize_text(final_row.get("prompt_text")) or normalize_text(retrieval.get("prompt_text")),
                "original_citation": citation_string(
                    retrieval.get("cited_title"),
                    retrieval.get("cited_authors"),
                    retrieval.get("cited_year"),
                    retrieval.get("cited_venue"),
                    retrieval.get("reference_id"),
                ),
                "original_evidence_snippet": original_evidence_snippet,
                "final_action": final_action,
                "revised_citation_or_abstention": (
                    "Abstained"
                    if final_label == "abstained"
                    else citation_string(
                        final_row.get("cited_title"),
                        final_row.get("cited_authors"),
                        final_row.get("cited_year"),
                        final_row.get("cited_venue"),
                        final_row.get("reference_id"),
                    )
                ),
                "evidence_snippet": evidence_snippet,
                "note": (
                    f"Retrieval-only was {retrieval_label}; {display_name(final_method)} ended at {final_label}."
                    if case_type == "successful_correction"
                    else f"{display_name(final_method)} still ended at {final_label} after remediation."
                ),
            }
        )

    if not rows:
        return pd.DataFrame()

    candidates = pd.DataFrame(rows)
    selected = []
    selected_keys = set()
    domain_counts = {}

    def add_rows(frame, per_domain_cap=2):
        nonlocal selected, selected_keys, domain_counts
        if frame.empty:
            return
        for _, row in frame.sort_values(["score", "prompt_id"], ascending=[False, True]).iterrows():
            key = (row["prompt_id"], row["claim_id"], normalize_text(row["citation_slot"]))
            if key in selected_keys:
                continue
            domain = normalize_text(row["domain"])
            if domain and domain_counts.get(domain, 0) >= per_domain_cap:
                continue
            selected.append(row.to_dict())
            selected_keys.add(key)
            if domain:
                domain_counts[domain] = domain_counts.get(domain, 0) + 1
            if len(selected) >= max_examples:
                return

    add_rows(candidates[candidates["case_type"] == "successful_correction"], per_domain_cap=2)
    add_rows(candidates[candidates["case_type"] == "remaining_failure"], per_domain_cap=2)

    if len(selected) < min(max_examples, len(candidates)):
        for _, row in candidates.sort_values(["score"], ascending=False).iterrows():
            key = (row["prompt_id"], row["claim_id"], normalize_text(row["citation_slot"]))
            if key in selected_keys:
                continue
            selected.append(row.to_dict())
            selected_keys.add(key)
            if len(selected) >= max_examples:
                break

    out = pd.DataFrame(selected)
    if out.empty:
        return out

    out.insert(0, "case_id", [f"case_{idx + 1:02d}" for idx in range(len(out))])
    case_order = {"successful_correction": 0, "remaining_failure": 1}
    out["case_order"] = out["case_type"].map(case_order).fillna(9).astype(int)
    out = out.sort_values(["case_order", "domain", "score"], ascending=[True, True, False]).drop(columns=["case_order"])
    return out.reset_index(drop=True)


def make_main_table_for_paper(method_table):
    if method_table.empty:
        return pd.DataFrame()
    cols = [
        "regime",
        "display_regime",
        "num_prompts",
        "slot_count",
        "support_rate_mean",
        "support_rate_ci_low",
        "support_rate_ci_high",
        "strict_support_rate_mean",
        "strict_support_rate_ci_low",
        "strict_support_rate_ci_high",
        "fabricated_citation_rate_mean",
        "fabricated_citation_rate_ci_low",
        "fabricated_citation_rate_ci_high",
        "abstention_rate_mean",
        "abstention_rate_ci_low",
        "abstention_rate_ci_high",
        "coverage_mean",
        "coverage_ci_low",
        "coverage_ci_high",
        "correctness_given_emitted_mean",
        "correctness_given_emitted_ci_low",
        "correctness_given_emitted_ci_high",
        "delta_support_vs_retrieval_pp",
        "delta_fabrication_vs_retrieval_pp",
        "relative_fabrication_reduction_pct",
    ]
    available = [col for col in cols if col in method_table.columns]
    table = method_table[available].copy()
    for metric in METRICS:
        mean_col = f"{metric}_mean"
        low_col = f"{metric}_ci_low"
        high_col = f"{metric}_ci_high"
        if all(col in table.columns for col in [mean_col, low_col, high_col]):
            table[f"{metric}_report"] = table.apply(lambda r: format_ci(r[mean_col], r[low_col], r[high_col]), axis=1)
    return table


def make_uncertainty_table(method_table):
    if method_table.empty:
        return pd.DataFrame()
    rows = []
    for _, row in method_table.iterrows():
        rows.append(
            {
                "regime": row.get("regime"),
                "display_regime": row.get("display_regime"),
                "support_rate_ci": format_ci(row.get("support_rate_mean"), row.get("support_rate_ci_low"), row.get("support_rate_ci_high")),
                "support_rate_seed_std_pp": 100.0 * safe_float(row.get("support_rate_std"), 0.0),
                "fabricated_citation_rate_ci": format_ci(
                    row.get("fabricated_citation_rate_mean"),
                    row.get("fabricated_citation_rate_ci_low"),
                    row.get("fabricated_citation_rate_ci_high"),
                ),
                "fabricated_citation_rate_seed_std_pp": 100.0 * safe_float(row.get("fabricated_citation_rate_std"), 0.0),
                "coverage_ci": format_ci(row.get("coverage_mean"), row.get("coverage_ci_low"), row.get("coverage_ci_high")),
                "coverage_seed_std_pp": 100.0 * safe_float(row.get("coverage_std"), 0.0),
                "abstention_rate_ci": format_ci(
                    row.get("abstention_rate_mean"),
                    row.get("abstention_rate_ci_low"),
                    row.get("abstention_rate_ci_high"),
                ),
                "abstention_rate_seed_std_pp": 100.0 * safe_float(row.get("abstention_rate_std"), 0.0),
            }
        )
    return pd.DataFrame(rows)


def plot_grouped_metric(ax, df, metric, title, ylabel="Percent", lower_is_better=False):
    if df.empty:
        ax.set_title(title)
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.axis("off")
        return

    x = np.arange(len(df))
    y = 100.0 * pd.to_numeric(df[f"{metric}_mean"], errors="coerce").fillna(0).to_numpy()
    low = 100.0 * (pd.to_numeric(df[f"{metric}_mean"], errors="coerce") - pd.to_numeric(df[f"{metric}_ci_low"], errors="coerce")).fillna(0).to_numpy()
    high = 100.0 * (pd.to_numeric(df[f"{metric}_ci_high"], errors="coerce") - pd.to_numeric(df[f"{metric}_mean"], errors="coerce")).fillna(0).to_numpy()
    color = "#d95f02" if lower_is_better else "#1b9e77"
    ax.bar(x, y, color=color, alpha=0.85, edgecolor="black", linewidth=0.6)
    ax.errorbar(x, y, yerr=np.vstack([low, high]), fmt="none", ecolor="black", elinewidth=1.0, capsize=4)
    ax.set_xticks(x)
    ax.set_xticklabels(df["display_regime"], rotation=25, ha="right")
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.25)


def save_overall_comparison_figure(method_table, out_path):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
    plot_grouped_metric(axes[0, 0], method_table, "support_rate", "Support Rate")
    plot_grouped_metric(axes[0, 1], method_table, "fabricated_citation_rate", "Fabricated Citation Rate", lower_is_better=True)
    plot_grouped_metric(axes[1, 0], method_table, "coverage", "Coverage")
    plot_grouped_metric(axes[1, 1], method_table, "abstention_rate", "Abstention Rate", lower_is_better=True)
    fig.suptitle("Overall Method Comparison", fontsize=14)
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def save_ci_figure(method_table, out_path):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
    ordered = method_table.copy()

    for ax, metric, title in [
        (axes[0], "support_rate", "Support Rate with 95% CIs"),
        (axes[1], "fabricated_citation_rate", "Fabricated Citation Rate with 95% CIs"),
    ]:
        if ordered.empty:
            ax.set_title(title)
            ax.text(0.5, 0.5, "No data", ha="center", va="center")
            ax.axis("off")
            continue
        y = np.arange(len(ordered))
        mean = 100.0 * pd.to_numeric(ordered[f"{metric}_mean"], errors="coerce").fillna(0).to_numpy()
        low = 100.0 * pd.to_numeric(ordered[f"{metric}_ci_low"], errors="coerce").fillna(0).to_numpy()
        high = 100.0 * pd.to_numeric(ordered[f"{metric}_ci_high"], errors="coerce").fillna(0).to_numpy()
        ax.hlines(y, low, high, color="black", linewidth=2.0)
        ax.scatter(mean, y, color="#377eb8", s=60, zorder=3)
        ax.set_yticks(y)
        ax.set_yticklabels(ordered["display_regime"])
        ax.set_title(title)
        ax.set_xlabel("Percent")
        ax.grid(axis="x", alpha=0.25)
        ax.invert_yaxis()

    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def save_domain_breakdown_figure(domain_table, out_path):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), constrained_layout=True)

    if domain_table.empty or "domain" not in domain_table.columns:
        for ax, title in zip(axes, ["Per-Domain Support Rate", "Per-Domain Fabricated Citation Rate"]):
            ax.set_title(title)
            ax.text(0.5, 0.5, "No data", ha="center", va="center")
            ax.axis("off")
        fig.savefig(out_path, dpi=220, bbox_inches="tight")
        plt.close(fig)
        return

    domains = list(domain_table["domain"].dropna().drop_duplicates())
    methods = [m for m in METHOD_ORDER if m in set(domain_table["regime"])]
    width = 0.14
    x = np.arange(len(domains))

    for idx, method in enumerate(methods):
        subset = domain_table[domain_table["regime"] == method].set_index("domain").reindex(domains)
        offset = (idx - (len(methods) - 1) / 2.0) * width
        axes[0].bar(
            x + offset,
            100.0 * pd.to_numeric(subset["support_rate_mean"], errors="coerce").fillna(0).to_numpy(),
            width=width,
            label=display_name(method),
            edgecolor="black",
            linewidth=0.4,
        )
        axes[1].bar(
            x + offset,
            100.0 * pd.to_numeric(subset["fabricated_citation_rate_mean"], errors="coerce").fillna(0).to_numpy(),
            width=width,
            label=display_name(method),
            edgecolor="black",
            linewidth=0.4,
        )

    axes[0].set_title("Per-Domain Support Rate")
    axes[1].set_title("Per-Domain Fabricated Citation Rate")
    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels([normalize_text(d).replace("_", " ").title() for d in domains], rotation=20, ha="right")
        ax.set_ylabel("Percent")
        ax.grid(axis="y", alpha=0.25)
    if methods:
        axes[1].legend(loc="upper right", fontsize=8)
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def save_prompt_style_figure(style_table, out_path):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), constrained_layout=True)

    if style_table.empty or "prompt_style" not in style_table.columns:
        for ax, title in zip(axes, ["Per-Prompt-Style Support Rate", "Per-Prompt-Style Fabricated Citation Rate"]):
            ax.set_title(title)
            ax.text(0.5, 0.5, "No data", ha="center", va="center")
            ax.axis("off")
        fig.savefig(out_path, dpi=220, bbox_inches="tight")
        plt.close(fig)
        return

    styles = list(style_table["prompt_style"].dropna().drop_duplicates())
    methods = [m for m in METHOD_ORDER if m in set(style_table["regime"])]
    width = 0.14
    x = np.arange(len(styles))

    for idx, method in enumerate(methods):
        subset = style_table[style_table["regime"] == method].set_index("prompt_style").reindex(styles)
        offset = (idx - (len(methods) - 1) / 2.0) * width
        axes[0].bar(
            x + offset,
            100.0 * pd.to_numeric(subset["support_rate_mean"], errors="coerce").fillna(0).to_numpy(),
            width=width,
            label=display_name(method),
            edgecolor="black",
            linewidth=0.4,
        )
        axes[1].bar(
            x + offset,
            100.0 * pd.to_numeric(subset["fabricated_citation_rate_mean"], errors="coerce").fillna(0).to_numpy(),
            width=width,
            label=display_name(method),
            edgecolor="black",
            linewidth=0.4,
        )

    axes[0].set_title("Per-Prompt-Style Support Rate")
    axes[1].set_title("Per-Prompt-Style Fabricated Citation Rate")
    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels([normalize_text(s).replace("_", " ").title() for s in styles], rotation=25, ha="right")
        ax.set_ylabel("Percent")
        ax.grid(axis="y", alpha=0.25)
    if methods:
        axes[1].legend(loc="upper right", fontsize=8)
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def build_manuscript_summary(method_table, domain_table, style_table, examples_df):
    if method_table.empty:
        return "Manuscript-facing results summary\n\nNo method table was produced.\n"

    by_regime = {row["regime"]: row for _, row in method_table.iterrows()}
    retrieval = by_regime.get("retrieval_only")
    evidence = by_regime.get("evidence_aware")
    baseline = by_regime.get("evidence_control_baseline")

    lines = ["Manuscript-facing results summary", ""]
    if retrieval is not None:
        lines.append(
            f"The final comparison covers {int(retrieval['num_prompts'])} prompts and {int(retrieval['slot_count'])} citation slots."
        )
        lines.append("")

    if evidence is not None and retrieval is not None:
        lines.append(
            "Evidence-aware verification vs retrieval-only: "
            f"support rate {format_ci(evidence['support_rate_mean'], evidence['support_rate_ci_low'], evidence['support_rate_ci_high'])} "
            f"vs {format_ci(retrieval['support_rate_mean'], retrieval['support_rate_ci_low'], retrieval['support_rate_ci_high'])}; "
            f"fabricated citation rate {format_ci(evidence['fabricated_citation_rate_mean'], evidence['fabricated_citation_rate_ci_low'], evidence['fabricated_citation_rate_ci_high'])} "
            f"vs {format_ci(retrieval['fabricated_citation_rate_mean'], retrieval['fabricated_citation_rate_ci_low'], retrieval['fabricated_citation_rate_ci_high'])}; "
            f"coverage {format_ci(evidence['coverage_mean'], evidence['coverage_ci_low'], evidence['coverage_ci_high'])} "
            f"vs {format_ci(retrieval['coverage_mean'], retrieval['coverage_ci_low'], retrieval['coverage_ci_high'])}; "
            f"abstention rate {format_ci(evidence['abstention_rate_mean'], evidence['abstention_rate_ci_low'], evidence['abstention_rate_ci_high'])} "
            f"vs {format_ci(retrieval['abstention_rate_mean'], retrieval['abstention_rate_ci_low'], retrieval['abstention_rate_ci_high'])}."
        )
        lines.append(
            f"This corresponds to a {safe_float(evidence['delta_support_vs_retrieval_pp'], 0.0):.1f} point support gain and a "
            f"{-safe_float(evidence['delta_fabrication_vs_retrieval_pp'], 0.0):.1f} point fabrication reduction relative to retrieval-only."
        )
        lines.append("")

    if baseline is not None:
        lines.append(
            "Stronger evidence-control baseline: "
            f"support rate {format_ci(baseline['support_rate_mean'], baseline['support_rate_ci_low'], baseline['support_rate_ci_high'])}, "
            f"fabricated citation rate {format_ci(baseline['fabricated_citation_rate_mean'], baseline['fabricated_citation_rate_ci_low'], baseline['fabricated_citation_rate_ci_high'])}, "
            f"coverage {format_ci(baseline['coverage_mean'], baseline['coverage_ci_low'], baseline['coverage_ci_high'])}, "
            f"abstention rate {format_ci(baseline['abstention_rate_mean'], baseline['abstention_rate_ci_low'], baseline['abstention_rate_ci_high'])}."
        )
        if evidence is not None:
            support_gap = 100.0 * (safe_float(baseline["support_rate_mean"], 0.0) - safe_float(evidence["support_rate_mean"], 0.0))
            fabrication_gap = 100.0 * (
                safe_float(baseline["fabricated_citation_rate_mean"], 0.0)
                - safe_float(evidence["fabricated_citation_rate_mean"], 0.0)
            )
            lines.append(
                f"Relative to evidence-aware verification, the control baseline is {support_gap:.1f} points higher on support "
                f"and {fabrication_gap:.1f} points lower on fabricated citation rate."
            )
        lines.append("")

    if evidence is not None and not domain_table.empty:
        evidence_domains = domain_table[domain_table["regime"] == "evidence_aware"].copy()
        if not evidence_domains.empty:
            best_support = evidence_domains.sort_values("support_rate_mean", ascending=False).iloc[0]
            worst_support = evidence_domains.sort_values("support_rate_mean", ascending=True).iloc[0]
            highest_fab = evidence_domains.sort_values("fabricated_citation_rate_mean", ascending=False).iloc[0]
            lines.append(
                "Evidence-aware per-domain breakdown: "
                f"best support in {normalize_text(best_support['domain']).replace('_', ' ').title()} "
                f"({format_pct(best_support['support_rate_mean'])}%), "
                f"lowest support in {normalize_text(worst_support['domain']).replace('_', ' ').title()} "
                f"({format_pct(worst_support['support_rate_mean'])}%), "
                f"highest fabrication in {normalize_text(highest_fab['domain']).replace('_', ' ').title()} "
                f"({format_pct(highest_fab['fabricated_citation_rate_mean'])}%)."
            )
            lines.append("")

    if evidence is not None and not style_table.empty:
        evidence_styles = style_table[style_table["regime"] == "evidence_aware"].copy()
        if not evidence_styles.empty:
            best_style = evidence_styles.sort_values("support_rate_mean", ascending=False).iloc[0]
            worst_style = evidence_styles.sort_values("support_rate_mean", ascending=True).iloc[0]
            lines.append(
                "Evidence-aware prompt-style variation: "
                f"best support for {normalize_text(best_style['prompt_style']).replace('_', ' ')} "
                f"({format_pct(best_style['support_rate_mean'])}%), "
                f"lowest support for {normalize_text(worst_style['prompt_style']).replace('_', ' ')} "
                f"({format_pct(worst_style['support_rate_mean'])}%)."
            )
            lines.append("")

    if examples_df is not None and not examples_df.empty:
        n_success = int((examples_df["case_type"] == "successful_correction").sum())
        n_failure = int((examples_df["case_type"] == "remaining_failure").sum())
        lines.append(f"The qualitative bundle includes {len(examples_df)} cases: {n_success} successful corrections and {n_failure} remaining failures.")

    return "\n".join(lines).rstrip() + "\n"


def save_dataframe(df, csv_name, json_name):
    df.to_csv(csv_name, index=False)
    write_json(json_name, serializable_records(df))


def main():
    cwd = Path.cwd()
    out_dir = cwd
    log(f"Running paper-ready remediation analysis from {cwd}")

    inputs = discover_inputs(cwd)
    ensure_required(
        inputs,
        [
            "task2_comparison_csv",
            "task2_seed_robustness_csv",
            "task2_slot_results_csv",
            "task2_prompt_summary_csv",
            "prompts_jsonl",
            "reference_pools_jsonl",
        ],
    )

    log("Loading task_01/task_02 summary artifacts")
    comparison_df = read_csv(inputs["task2_comparison_csv"])
    robustness_df = read_csv(inputs["task2_seed_robustness_csv"])
    prompt_summary_df = read_csv(inputs["task2_prompt_summary_csv"])
    slot_df = read_csv(inputs["task2_slot_results_csv"])
    prompt_rows = read_jsonl(inputs["prompts_jsonl"])
    reference_pool_rows = read_jsonl(inputs["reference_pools_jsonl"])
    prompts_meta = pd.DataFrame(prompt_rows)
    _, ref_lookup_df = build_reference_lookup(reference_pool_rows)

    candidate_pool_df = None
    if inputs.get("task2_candidate_pool_scored_csv"):
        log("Loading candidate-pool scoring table")
        candidate_pool_df = read_csv(inputs["task2_candidate_pool_scored_csv"])

    log("Preparing publication-ready tables")
    method_table = prepare_method_table(comparison_df, robustness_df)
    prompt_df = prepare_prompt_tables(prompt_summary_df, prompts_meta)
    domain_table = compute_group_summary(prompt_df, ["regime", "domain"])
    style_table = compute_group_summary(prompt_df, ["regime", "prompt_style"])
    uncertainty_table = make_uncertainty_table(method_table)
    main_paper_table = make_main_table_for_paper(method_table)

    prompt_variance_df = pd.DataFrame()
    if inputs.get("task2_prompt_variance_csv"):
        prompt_variance_df = read_csv(inputs["task2_prompt_variance_csv"])
        if "regime" in prompt_variance_df.columns:
            prompt_variance_df["regime"] = prompt_variance_df["regime"].map(normalize_regime)
            prompt_variance_df["display_regime"] = prompt_variance_df["regime"].map(display_name)
        sort_cols = [
            col
            for col in [
                "regime_prompt_variance_support_rate",
                "regime_prompt_variance_fabricated_citation_rate",
            ]
            if col in prompt_variance_df.columns
        ]
        if sort_cols:
            prompt_variance_df = prompt_variance_df.sort_values(sort_cols, ascending=[False] * len(sort_cols)).reset_index(drop=True)

    log("Preparing example base with normalized merge keys")
    example_base = prepare_example_base(slot_df, candidate_pool_df, ref_lookup_df)

    log("Selecting representative qualitative examples")
    examples_df = select_qualitative_examples(example_base, ref_lookup_df, max_examples=6)

    log("Writing CSV and JSON outputs")
    save_dataframe(main_paper_table, out_dir / "paper_main_comparison_table.csv", out_dir / "paper_main_comparison_table.json")
    save_dataframe(uncertainty_table, out_dir / "paper_uncertainty_table.csv", out_dir / "paper_uncertainty_table.json")
    save_dataframe(domain_table, out_dir / "paper_domain_breakdown.csv", out_dir / "paper_domain_breakdown.json")
    save_dataframe(style_table, out_dir / "paper_prompt_style_breakdown.csv", out_dir / "paper_prompt_style_breakdown.json")
    save_dataframe(prompt_variance_df, out_dir / "paper_per_prompt_variance.csv", out_dir / "paper_per_prompt_variance.json")
    save_dataframe(examples_df, out_dir / "qualitative_examples.csv", out_dir / "qualitative_examples.json")

    log("Drawing figures")
    save_overall_comparison_figure(method_table, out_dir / "figure_overall_comparison.png")
    save_ci_figure(method_table, out_dir / "figure_confidence_intervals.png")
    save_domain_breakdown_figure(domain_table, out_dir / "figure_per_domain_breakdown.png")
    save_prompt_style_figure(style_table, out_dir / "figure_per_prompt_style_breakdown.png")

    log("Writing manuscript-facing text summary")
    manuscript_summary = build_manuscript_summary(method_table, domain_table, style_table, examples_df)
    write_text(out_dir / "manuscript_results_summary.txt", manuscript_summary)

    results_payload = {
        "status": "ok",
        "created_at_utc": utc_now(),
        "working_directory": str(cwd),
        "inputs": inputs,
        "dataset": {
            "num_prompts": int(prompt_df["prompt_id"].nunique()) if not prompt_df.empty and "prompt_id" in prompt_df.columns else 0,
            "num_methods": int(method_table["regime"].nunique()) if not method_table.empty and "regime" in method_table.columns else 0,
            "num_slot_rows": int(len(slot_df)),
            "num_qualitative_examples": int(len(examples_df)),
        },
        "headline": {
            "best_support_regime": (
                method_table.sort_values("support_rate_mean", ascending=False).iloc[0]["regime"] if not method_table.empty else None
            ),
            "lowest_fabrication_regime": (
                method_table.sort_values("fabricated_citation_rate_mean", ascending=True).iloc[0]["regime"]
                if not method_table.empty
                else None
            ),
            "method_summaries": serializable_records(
                method_table[
                    [
                        col
                        for col in [
                            "regime",
                            "display_regime",
                            "support_rate_mean",
                            "support_rate_ci_low",
                            "support_rate_ci_high",
                            "fabricated_citation_rate_mean",
                            "fabricated_citation_rate_ci_low",
                            "fabricated_citation_rate_ci_high",
                            "coverage_mean",
                            "coverage_ci_low",
                            "coverage_ci_high",
                            "abstention_rate_mean",
                            "abstention_rate_ci_low",
                            "abstention_rate_ci_high",
                            "delta_support_vs_retrieval_pp",
                            "delta_fabrication_vs_retrieval_pp",
                            "relative_fabrication_reduction_pct",
                        ]
                        if col in method_table.columns
                    ]
                ]
            ),
        },
        "outputs": {
            "paper_main_comparison_table_csv": "paper_main_comparison_table.csv",
            "paper_main_comparison_table_json": "paper_main_comparison_table.json",
            "paper_uncertainty_table_csv": "paper_uncertainty_table.csv",
            "paper_uncertainty_table_json": "paper_uncertainty_table.json",
            "paper_domain_breakdown_csv": "paper_domain_breakdown.csv",
            "paper_domain_breakdown_json": "paper_domain_breakdown.json",
            "paper_prompt_style_breakdown_csv": "paper_prompt_style_breakdown.csv",
            "paper_prompt_style_breakdown_json": "paper_prompt_style_breakdown.json",
            "paper_per_prompt_variance_csv": "paper_per_prompt_variance.csv",
            "paper_per_prompt_variance_json": "paper_per_prompt_variance.json",
            "qualitative_examples_csv": "qualitative_examples.csv",
            "qualitative_examples_json": "qualitative_examples.json",
            "figure_overall_comparison_png": "figure_overall_comparison.png",
            "figure_confidence_intervals_png": "figure_confidence_intervals.png",
            "figure_per_domain_breakdown_png": "figure_per_domain_breakdown.png",
            "figure_per_prompt_style_breakdown_png": "figure_per_prompt_style_breakdown.png",
            "manuscript_results_summary_txt": "manuscript_results_summary.txt",
        },
    }

    write_json(out_dir / "results.json", results_payload)
    log("Analysis complete")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path.cwd() / "results.json", error_payload)
        except Exception:
            pass
        print(error_payload["traceback"], file=sys.stderr)
        sys.exit(1)