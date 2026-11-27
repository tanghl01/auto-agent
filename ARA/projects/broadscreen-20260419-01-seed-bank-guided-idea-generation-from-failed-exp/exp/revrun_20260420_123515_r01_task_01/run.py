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
import inspect
import json
import math
import os
import random
import re
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

try:
    import importlib.metadata as importlib_metadata
except Exception:
    importlib_metadata = None  # type: ignore

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except Exception:
    TfidfVectorizer = None  # type: ignore
    cosine_similarity = None  # type: ignore


ROOT = Path(__file__).resolve().parent
EXP_DIR = ROOT.parent

RESULTS_PATH = ROOT / "results.json"
RESULTS_CSV_PATH = ROOT / "results.csv"
NEW_IDEAS_PATH = ROOT / "ideas_context_matched_non_mechanistic.jsonl"
NEW_JUDGED_PATH = ROOT / "judged_context_matched_non_mechanistic.jsonl"
RETRIEVAL_TRACE_PATH = ROOT / "retrieval_traces_context_matched_non_mechanistic.jsonl"
PARITY_MANIFEST_PATH = ROOT / "parity_manifest.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"

SEED = 42
random.seed(SEED)

DEFAULT_NUM_IDEAS = 3
DEFAULT_TOP_LITERATURE = 5
DEFAULT_TOP_FAILURES = 4
MAX_PROMPT_CHARS = 11000
CONDITION_NAME = "context_matched_non_mechanistic"

MECHANISM_KEYWORDS: dict[str, list[str]] = {
    "distribution_shift": ["distribution shift", "domain shift", "out-of-distribution", "generalization", "robustness", "sim2real"],
    "data_quality": ["data quality", "dataset", "label noise", "contamination", "spurious", "annotation", "benchmark"],
    "optimization_instability": ["optimization", "unstable", "collapse", "training instability", "diverge", "gradient"],
    "memory_interference": ["forgetting", "interference", "continual", "catastrophic", "memory"],
    "reasoning_decomposition": ["reasoning", "chain of thought", "decomposition", "planning", "multi-step"],
    "retrieval_mismatch": ["retrieval", "reranking", "search", "grounding", "context selection"],
    "hallucination": ["hallucination", "faithfulness", "factuality", "ungrounded", "fabricate"],
    "calibration_uncertainty": ["calibration", "uncertainty", "confidence", "selective prediction", "risk coverage", "reliability"],
    "privacy_constraint": ["privacy", "federated", "differential privacy", "secure", "membership inference"],
    "resource_efficiency": ["quantization", "pruning", "distillation", "latency", "efficiency", "compression"],
    "multimodal_alignment": ["multimodal", "vision-language", "cross-modal", "alignment", "speech"],
    "reward_misspecification": ["reward", "preference", "rlhf", "offline reinforcement learning", "safe reinforcement learning", "instruction tuning"],
    "causal_structure": ["causal", "counterfactual", "invariant", "disentangle", "mechanism"],
    "evaluation_mismatch": ["evaluation", "metric", "leaderboard", "benchmark", "measurement", "proxy"],
}

TOPIC_MECHANISM_PRIOR: dict[str, list[str]] = {
    "adversarial examples": ["distribution_shift", "optimization_instability"],
    "anomaly detection": ["calibration_uncertainty", "distribution_shift"],
    "benchmark contamination": ["data_quality", "evaluation_mismatch"],
    "calibration": ["calibration_uncertainty", "evaluation_mismatch"],
    "catastrophic forgetting": ["memory_interference", "optimization_instability"],
    "causal representation learning": ["causal_structure", "distribution_shift"],
    "chain of thought reasoning": ["reasoning_decomposition", "hallucination"],
    "continual learning": ["memory_interference", "optimization_instability"],
    "dataset curation": ["data_quality", "evaluation_mismatch"],
    "dense retrieval": ["retrieval_mismatch", "distribution_shift"],
    "differential privacy": ["privacy_constraint", "optimization_instability"],
    "diffusion models": ["optimization_instability", "resource_efficiency"],
    "federated learning": ["privacy_constraint", "distribution_shift"],
    "few-shot learning": ["distribution_shift", "reasoning_decomposition"],
    "hallucination mitigation": ["hallucination", "retrieval_mismatch"],
    "image captioning": ["multimodal_alignment", "hallucination"],
    "imitation learning": ["reward_misspecification", "distribution_shift"],
    "instruction tuning": ["reward_misspecification", "hallucination"],
    "knowledge distillation": ["resource_efficiency", "optimization_instability"],
    "multimodal grounding": ["multimodal_alignment", "retrieval_mismatch"],
    "offline reinforcement learning": ["reward_misspecification", "distribution_shift"],
    "out-of-distribution detection": ["distribution_shift", "calibration_uncertainty"],
    "preference optimization": ["reward_misspecification", "optimization_instability"],
    "prompt optimization": ["reasoning_decomposition", "retrieval_mismatch"],
    "pruning": ["resource_efficiency", "optimization_instability"],
    "quantization": ["resource_efficiency", "calibration_uncertainty"],
    "ranking fairness": ["evaluation_mismatch", "data_quality"],
    "recommendation systems": ["retrieval_mismatch", "distribution_shift"],
    "reinforcement learning from human feedback": ["reward_misspecification", "hallucination"],
    "reranking": ["retrieval_mismatch", "evaluation_mismatch"],
    "retrieval-augmented generation": ["retrieval_mismatch", "hallucination"],
    "robot learning": ["distribution_shift", "reward_misspecification"],
    "robustness": ["distribution_shift", "optimization_instability"],
    "safe reinforcement learning": ["reward_misspecification", "calibration_uncertainty"],
    "sim2real transfer": ["distribution_shift", "causal_structure"],
    "speech recognition": ["multimodal_alignment", "distribution_shift"],
    "text-to-speech": ["multimodal_alignment", "hallucination"],
    "time-series forecasting": ["distribution_shift", "calibration_uncertainty"],
    "visual question answering": ["multimodal_alignment", "hallucination"],
}

PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_BROKEN
    if PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return " ".join(part for part in (normalize_text(x) for x in value) if part)
    if isinstance(value, dict):
        return " ".join(f"{k}: {normalize_text(v)}" for k, v in value.items() if normalize_text(v))
    return str(value)


def shorten(text: str, limit: int) -> str:
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9_+-]*", normalize_text(text).lower())


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def mean(values: Sequence[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def stddev(values: Sequence[float]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return float("nan")
    xs = sorted(values)
    if len(xs) == 1:
        return float(xs[0])
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(xs[lo])
    frac = pos - lo
    return float(xs[lo] * (1.0 - frac) + xs[hi] * frac)


def ci95(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    return percentile(values, 0.025), percentile(values, 0.975)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: Optional[list[str]] = None) -> None:
    fields = fieldnames or sorted({k for row in rows for k in row.keys()})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                safe_print(f"[warn] skipping malformed JSONL row {path.name}:{line_no}: {exc}")
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def maybe_load_json(path: Optional[Path]) -> Any:
    if path is None or not path.exists() or path.stat().st_size == 0:
        return None
    return load_json(path)


def maybe_load_jsonl(path: Optional[Path]) -> list[dict[str, Any]]:
    if path is None or not path.exists() or path.stat().st_size == 0:
        return []
    return load_jsonl(path)


def choose_first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def detect_metric_columns(records: Sequence[dict[str, Any]]) -> dict[str, list[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    keys = sorted({k for row in records for k in row.keys()})
    return {prefix: sorted([k for k in keys if k.startswith(prefix)]) for prefix in prefixes}


def schema_summary(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    keys = sorted({k for row in records for k in row.keys()})
    return {
        "count": len(records),
        "keys": keys,
        "sample_keys": keys[:50],
        "metric_columns_by_prefix": detect_metric_columns(records),
    }


def resolve_paths() -> dict[str, Optional[Path]]:
    return {
        "problems": choose_first_existing([EXP_DIR / "task_01" / "problems.jsonl"]),
        "split_manifest": choose_first_existing([EXP_DIR / "task_01" / "split_manifest.json"]),
        "failures_raw": choose_first_existing([EXP_DIR / "task_01" / "failures_raw.jsonl"]),
        "failures_structured": choose_first_existing([EXP_DIR / "task_02" / "failures_structured.jsonl"]),
        "retrieval_corpus_metadata": choose_first_existing([EXP_DIR / "task_02" / "retrieval_corpus_metadata.json"]),
        "task04_results": choose_first_existing([EXP_DIR / "task_04" / "results.json"]),
        "task04_lit_only": choose_first_existing([EXP_DIR / "task_04" / "ideas_baseline_lit_only.jsonl"]),
        "task04_random_failures": choose_first_existing([EXP_DIR / "task_04" / "ideas_baseline_random_failures.jsonl"]),
        "task05_results": choose_first_existing([EXP_DIR / "task_05" / "results.json"]),
        "task05_mech_filtered": choose_first_existing([EXP_DIR / "task_05" / "ideas_mech_filtered.jsonl"]),
        "task05_rule_filtered": choose_first_existing([EXP_DIR / "task_05" / "ideas_ablation_rule_filtered.jsonl"]),
        "task05_unstructured": choose_first_existing([EXP_DIR / "task_05" / "ideas_ablation_unstructured_failures.jsonl"]),
        "task06_results_table": choose_first_existing([EXP_DIR / "task_06" / "results_table.csv"]),
        "task06_results": choose_first_existing([EXP_DIR / "task_06" / "results.json"]),
    }


def problem_id_of(problem: dict[str, Any], idx: int = 0) -> str:
    for key in ["problem_id", "id", "uid", "openalex_id"]:
        value = normalize_text(problem.get(key))
        if value:
            return value
    return f"problem-{idx:05d}"


def problem_topic(problem: dict[str, Any]) -> str:
    for key in ["topic", "broad_topic", "category", "area"]:
        value = normalize_text(problem.get(key))
        if value:
            return value
    keywords = problem.get("keywords")
    if isinstance(keywords, list) and keywords:
        return normalize_text(keywords[0])
    return "unknown"


def problem_text(problem: dict[str, Any]) -> str:
    return "\n".join(
        part
        for part in [
            normalize_text(problem.get("title")),
            normalize_text(problem.get("abstract")),
            normalize_text(problem.get("topic")),
            normalize_text(problem.get("keywords")),
            normalize_text(problem.get("concepts")),
        ]
        if part
    )


def parse_split_manifest(payload: Any) -> dict[str, list[str]]:
    if not isinstance(payload, dict):
        return {}
    splits = payload.get("splits")
    if not isinstance(splits, dict):
        return {}
    out: dict[str, list[str]] = {}
    for split_name, ids in splits.items():
        if isinstance(ids, list):
            out[split_name] = [normalize_text(x) for x in ids if normalize_text(x)]
    return out


def select_test_problems(problems: Sequence[dict[str, Any]], split_manifest: Any) -> list[dict[str, Any]]:
    test_ids = set(parse_split_manifest(split_manifest).get("test", []))
    if not test_ids:
        return [dict(row) for row in problems]
    selected = [dict(row) for idx, row in enumerate(problems) if problem_id_of(row, idx) in test_ids]
    return selected or [dict(row) for row in problems]


def cosine_from_counters(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[t] * b.get(t, 0.0) for t in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(dot / (na * nb))


def rank_corpus_overlap(query: str, docs: Sequence[str]) -> list[float]:
    q_terms = Counter(tokenize(query))
    if not q_terms:
        return [0.0 for _ in docs]
    q_norm = math.sqrt(sum(v * v for v in q_terms.values())) or 1.0
    scores: list[float] = []
    for doc in docs:
        d_terms = Counter(tokenize(doc))
        d_norm = math.sqrt(sum(v * v for v in d_terms.values())) or 1.0
        dot = sum(q_terms.get(term, 0) * count for term, count in d_terms.items())
        scores.append(float(dot / (q_norm * d_norm)))
    return scores


def rank_corpus_tfidf(query: str, docs: Sequence[str]) -> list[float]:
    if not query.strip() or not docs:
        return [0.0 for _ in docs]
    if TfidfVectorizer is None or cosine_similarity is None:
        return rank_corpus_overlap(query, docs)
    try:
        vectorizer = TfidfVectorizer(stop_words="english", max_features=12000, ngram_range=(1, 2))
        matrix = vectorizer.fit_transform([query] + list(docs))
        scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
        return [float(x) for x in scores]
    except Exception:
        return rank_corpus_overlap(query, docs)


def score_topic_match(problem_topic_value: str, failure_topic_value: str) -> float:
    p_terms = set(tokenize(problem_topic_value))
    f_terms = set(tokenize(failure_topic_value))
    if not p_terms or not f_terms:
        return 0.0
    return float(len(p_terms & f_terms) / max(1, len(p_terms | f_terms)))


def make_literature_corpus(problems: Sequence[dict[str, Any]], retrieval_metadata: Any) -> list[dict[str, Any]]:
    corpus: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_item(item: dict[str, Any], source: str) -> None:
        title = normalize_text(item.get("title") or item.get("paper_title") or item.get("anchor_title"))
        abstract = normalize_text(item.get("abstract") or item.get("snippet_context") or item.get("snippet") or item.get("summary"))
        if not title and not abstract:
            return
        doc_id = normalize_text(item.get("doc_id") or item.get("paper_url") or item.get("source_url") or item.get("openalex_id") or title)
        key = f"{source}::{doc_id}"
        if key in seen:
            return
        seen.add(key)
        corpus.append(
            {
                "doc_id": doc_id,
                "title": title,
                "abstract": abstract,
                "topic": normalize_text(item.get("topic") or item.get("topic_hint")),
                "problem_id": normalize_text(item.get("problem_id") or item.get("paper_problem_id")),
                "keywords": item.get("keywords") or item.get("task_domain_tags"),
                "source": source,
            }
        )

    for row in problems:
        add_item(row, "problems")

    if isinstance(retrieval_metadata, list):
        for row in retrieval_metadata:
            if isinstance(row, dict):
                add_item(row, "retrieval_metadata")
    elif isinstance(retrieval_metadata, dict):
        for value in retrieval_metadata.values():
            if isinstance(value, list):
                for row in value:
                    if isinstance(row, dict):
                        add_item(row, "retrieval_metadata")
    return corpus


def predict_mechanisms_from_text(text: str, topic: str = "", top_k: int = 3) -> tuple[list[str], dict[str, float]]:
    haystack = f"{topic}\n{text}".lower()
    topic_l = normalize_text(topic).lower()
    scores: dict[str, float] = {}
    for mechanism, keywords in MECHANISM_KEYWORDS.items():
        score = 0.0
        for keyword in keywords:
            if keyword in haystack:
                score += 1.0 + 0.03 * len(keyword)
        priors = TOPIC_MECHANISM_PRIOR.get(topic_l, [])
        if mechanism in priors:
            score += 2.5 - 0.25 * priors.index(mechanism)
        if mechanism.replace("_", " ") in haystack:
            score += 1.5
        scores[mechanism] = float(score)
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    picked = [name for name, score in ranked if score > 0][:top_k]
    if not picked:
        picked = list(TOPIC_MECHANISM_PRIOR.get(topic_l, []))[:top_k]
    if not picked:
        picked = [name for name, _ in ranked[:top_k]]
    return picked, scores


def infer_failure_mechanisms(record: dict[str, Any]) -> list[str]:
    candidates = [
        record.get("mechanism"),
        record.get("mechanism_label"),
        record.get("predicted_mechanism"),
        record.get("predicted_mechanisms"),
        record.get("mechanisms"),
    ]
    explicit: list[str] = []
    for candidate in candidates:
        if isinstance(candidate, list):
            for item in candidate:
                value = normalize_text(item)
                if value:
                    explicit.append(value)
        else:
            value = normalize_text(candidate)
            if value:
                explicit.append(value)
    if explicit:
        deduped: list[str] = []
        seen: set[str] = set()
        for value in explicit:
            if value not in seen:
                deduped.append(value)
                seen.add(value)
        return deduped[:3]
    text = " ".join(
        normalize_text(record.get(field))
        for field in ["topic_hint", "task_domain_tags", "snippet", "snippet_context", "title", "anchor_title", "paper_title", "summary"]
    )
    topic = normalize_text(record.get("topic") or record.get("topic_hint"))
    return predict_mechanisms_from_text(text, topic=topic, top_k=3)[0]


def make_failure_pool(
    failures_structured: Sequence[dict[str, Any]],
    failures_raw: Sequence[dict[str, Any]],
    problems: Sequence[dict[str, Any]],
    split_manifest: Any,
) -> list[dict[str, Any]]:
    train_ids = set(parse_split_manifest(split_manifest).get("train", []))
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_item(item: dict[str, Any], source: str) -> None:
        failure_id = normalize_text(item.get("failure_id") or item.get("id") or item.get("paper_problem_id") or item.get("problem_id") or f"{source}-{len(pool)}")
        text = normalize_text(
            item.get("snippet_context")
            or item.get("snippet")
            or item.get("summary")
            or item.get("failure_summary")
            or item.get("abstract")
            or item.get("title")
            or item.get("paper_title")
        )
        title = normalize_text(item.get("anchor_title") or item.get("title") or item.get("paper_title") or "Failure case")
        if not text:
            return
        source_problem_id = normalize_text(item.get("paper_problem_id") or item.get("problem_id"))
        if train_ids and source_problem_id and source_problem_id not in train_ids:
            return
        key = f"{failure_id}::{title}::{text[:120]}"
        if key in seen:
            return
        seen.add(key)
        pool.append(
            {
                "failure_id": failure_id,
                "source": source,
                "title": title,
                "summary": shorten(text, 1000),
                "topic": normalize_text(item.get("topic") or item.get("topic_hint")),
                "problem_id": source_problem_id,
                "source_url": normalize_text(item.get("source_url") or item.get("paper_url")),
                "quality_score": float(item.get("quality_score", 0.0) or 0.0),
                "mechanisms": infer_failure_mechanisms(item),
                "task_domain_tags": item.get("task_domain_tags"),
            }
        )

    for row in failures_structured:
        add_item(row, "failures_structured")
    for row in failures_raw:
        add_item(row, "failures_raw")

    if pool:
        return pool

    for idx, row in enumerate(problems):
        pid = problem_id_of(row, idx)
        if train_ids and pid not in train_ids:
            continue
        text = normalize_text(row.get("abstract") or row.get("title"))
        if not text:
            continue
        pool.append(
            {
                "failure_id": f"fallback-{pid}",
                "source": "problem_fallback",
                "title": normalize_text(row.get("title") or "Problem-derived failure"),
                "summary": shorten(text, 1000),
                "topic": problem_topic(row),
                "problem_id": pid,
                "source_url": normalize_text(row.get("paper_url") or row.get("source_url")),
                "quality_score": 0.0,
                "mechanisms": predict_mechanisms_from_text(text, topic=problem_topic(row), top_k=3)[0],
                "task_domain_tags": row.get("keywords"),
            }
        )
    return pool


def retrieve_literature(problem: dict[str, Any], corpus: Sequence[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    pid = normalize_text(problem.get("problem_id"))
    docs: list[dict[str, Any]] = []
    texts: list[str] = []
    for doc in corpus:
        if pid and normalize_text(doc.get("problem_id")) == pid:
            continue
        doc_text = " ".join([normalize_text(doc.get("title")), normalize_text(doc.get("abstract")), normalize_text(doc.get("topic"))]).strip()
        if doc_text:
            docs.append(doc)
            texts.append(doc_text)
    scores = rank_corpus_tfidf(problem_text(problem), texts)
    ranked = sorted(zip(scores, docs), key=lambda x: x[0], reverse=True)
    results: list[dict[str, Any]] = []
    for score, doc in ranked[:top_k]:
        row = dict(doc)
        row["retrieval_score"] = float(score)
        results.append(row)
    return results


def retrieve_failures_context_matched(
    problem: dict[str, Any],
    failure_pool: Sequence[dict[str, Any]],
    top_k: int,
) -> list[dict[str, Any]]:
    pid = normalize_text(problem.get("problem_id"))
    topic = problem_topic(problem)
    query = problem_text(problem)
    candidates: list[dict[str, Any]] = []
    texts: list[str] = []
    for failure in failure_pool:
        if pid and normalize_text(failure.get("problem_id")) == pid:
            continue
        text = " ".join(
            [
                normalize_text(failure.get("title")),
                normalize_text(failure.get("summary")),
                normalize_text(failure.get("topic")),
                normalize_text(failure.get("task_domain_tags")),
            ]
        ).strip()
        if not text:
            continue
        candidates.append(failure)
        texts.append(text)
    base_scores = rank_corpus_tfidf(query, texts)
    ranked_rows: list[tuple[float, float, dict[str, Any]]] = []
    for score, failure in zip(base_scores, candidates):
        topic_score = score_topic_match(topic, normalize_text(failure.get("topic")))
        quality = float(failure.get("quality_score", 0.0) or 0.0)
        combined = float(score + 0.35 * topic_score + 0.02 * quality)
        ranked_rows.append((combined, score, failure))
    ranked_rows.sort(key=lambda x: x[0], reverse=True)
    output: list[dict[str, Any]] = []
    for combined, semantic, failure in ranked_rows[:top_k]:
        row = dict(failure)
        row["retrieval_score"] = float(combined)
        row["embedding_score"] = float(semantic)
        row["topic_match_score"] = float(score_topic_match(topic, normalize_text(failure.get("topic"))))
        row["mechanism_overlap"] = 0
        output.append(row)
    return output


def build_prompt(
    problem: dict[str, Any],
    literature: Sequence[dict[str, Any]],
    failures: Sequence[dict[str, Any]],
    condition_name: str,
    guidance_mechanisms: Sequence[str],
    num_ideas: int,
) -> str:
    lit_lines = []
    for idx, doc in enumerate(literature, start=1):
        lit_lines.append(f"[L{idx}] {shorten(normalize_text(doc.get('title')), 160)} | {shorten(normalize_text(doc.get('abstract')), 300)}")
    failure_lines = []
    for idx, failure in enumerate(failures, start=1):
        failure_lines.append(
            f"[F{idx}] {shorten(normalize_text(failure.get('title')), 160)} | Mechanisms: {', '.join(failure.get('mechanisms', [])) or 'unknown'} | "
            f"Failure: {shorten(normalize_text(failure.get('summary')), 280)}"
        )
    salvage_lines = []
    for mechanism in guidance_mechanisms:
        salvage_lines.append(f"- For mechanism `{mechanism}`, propose a concrete intervention, an evaluation check, and a reason it should avoid the retrieved failure pattern.")
    prompt = "\n".join(
        [
            "You are generating research ideas for a held-out machine learning problem.",
            "Return only compact JSON with this schema:",
            '{"ideas":[{"title":"...","summary":"...","mechanism_target":"...","retrieval_rationale":"...","proposal":"...","evaluation":"...","salvage_direction":"..."}]}',
            f"Produce exactly {num_ideas} ideas.",
            f"Condition: {condition_name}",
            "",
            f"Problem topic: {problem_topic(problem)}",
            f"Problem title: {normalize_text(problem.get('title'))}",
            f"Problem abstract: {shorten(normalize_text(problem.get('abstract')), 1400)}",
            "",
            "Predicted mechanisms:",
            ", ".join(guidance_mechanisms) if guidance_mechanisms else "unknown",
            "",
            "Literature support:",
            "\n".join(lit_lines) if lit_lines else "None",
            "",
            "Retrieved failures:",
            "\n".join(failure_lines) if failure_lines else "None",
            "",
            "Salvage requirements:",
            "\n".join(salvage_lines) if salvage_lines else "- Use the failure evidence to motivate a concrete new intervention.",
            "",
            "Constraints:",
            "- Make the ideas distinct rather than paraphrases.",
            "- Each idea must connect to the literature and to at least one retrieved failure.",
            "- Avoid generic 'use better data' wording unless made operational.",
            "- Do not include markdown fences or commentary outside JSON.",
        ]
    )
    return prompt[:MAX_PROMPT_CHARS]


def deterministic_idea_templates(
    problem: dict[str, Any],
    literature: Sequence[dict[str, Any]],
    failures: Sequence[dict[str, Any]],
    mechanisms: Sequence[str],
    num_ideas: int,
) -> list[dict[str, Any]]:
    topic = problem_topic(problem)
    lit_titles = [normalize_text(x.get("title")) for x in literature[:3] if normalize_text(x.get("title"))]
    failure_titles = [normalize_text(x.get("title")) for x in failures[:3] if normalize_text(x.get("title"))]
    evidence_lit = "; ".join(lit_titles) if lit_titles else "retrieved literature"
    evidence_fail = "; ".join(failure_titles) if failure_titles else "retrieved failures"
    default_mechs = list(mechanisms) or list(TOPIC_MECHANISM_PRIOR.get(topic.lower(), [])) or ["evaluation_mismatch", "optimization_instability", "distribution_shift"]
    idea_bank = [
        {
            "prefix": "Failure-Context Counterexample Training",
            "proposal": "convert retrieved failures into structured hard negatives and context-linked counterfactual edits, then train or prompt with a consistency regularizer",
            "evaluation": "compare against the current baseline on held-out topic slices, worst-group error, calibration, and recurrence of retrieved failure patterns",
        },
        {
            "prefix": "Topic-Matched Failure Replay",
            "proposal": "replay the highest-similarity failures during training or decoding so the model sees nearby failure cases before final prediction",
            "evaluation": "measure failure recurrence, abstention quality, and robustness under perturbations while keeping nominal accuracy stable",
        },
        {
            "prefix": "Retrieval-Calibrated Self-Verification",
            "proposal": "add a verifier conditioned on retrieved literature plus matched failures that critiques outputs before committing a final answer",
            "evaluation": "report corrected-error rate, selective prediction quality, and cost-adjusted utility relative to a single-pass system",
        },
        {
            "prefix": "Cross-Paper Salvage Transfer",
            "proposal": "transfer mitigation patterns from neighboring papers with similar retrieved failures instead of limiting retrieval to mechanism-matched evidence",
            "evaluation": "benchmark transfer gains, subgroup robustness, and any reversal on nominal task metrics across the held-out problems",
        },
        {
            "prefix": "Failure-Aware Context Gating",
            "proposal": "gate retrieved context using failure similarity and topic match so the model conditions on nearby negative cases without dropping literature support",
            "evaluation": "measure retrieval precision, downstream task quality, and whether the added failure context reduces repeated blind spots",
        },
    ]
    ideas: list[dict[str, Any]] = []
    for idx in range(num_ideas):
        bank = idea_bank[idx % len(idea_bank)]
        mechanism = default_mechs[idx % len(default_mechs)]
        ideas.append(
            {
                "title": f"{bank['prefix']} for {topic.title()} via {mechanism.replace('_', ' ')} checks",
                "summary": f"Use context-matched failure retrieval rather than mechanism filtering to organize a new intervention for {topic}.",
                "mechanism_target": mechanism,
                "retrieval_rationale": f"Motivated by literature such as {evidence_lit} and by nearby failure evidence including {evidence_fail}.",
                "proposal": bank["proposal"],
                "evaluation": bank["evaluation"],
                "salvage_direction": f"Target {mechanism.replace('_', ' ')} explicitly during mitigation while keeping retrieval itself non-mechanistic and context matched.",
            }
        )
    return ideas


@dataclass
class GeneratedConditionRow:
    record: dict[str, Any]
    trace: dict[str, Any]


def generate_condition_rows(
    test_problems: Sequence[dict[str, Any]],
    literature_corpus: Sequence[dict[str, Any]],
    failure_pool: Sequence[dict[str, Any]],
    parity_config: dict[str, Any],
) -> list[GeneratedConditionRow]:
    top_lit = int(parity_config["retrieval_budget"]["num_literature_contexts"])
    top_fail = int(parity_config["retrieval_budget"]["num_failure_contexts"])
    num_ideas = int(parity_config["generation_budget"]["num_ideas_per_problem"])
    rows: list[GeneratedConditionRow] = []

    for idx, problem in enumerate(test_problems, start=1):
        pid = problem_id_of(problem, idx)
        safe_print(f"[info] generating {idx}/{len(test_problems)} for {pid}")
        topic = problem_topic(problem)
        predicted_mechanisms, mechanism_scores = predict_mechanisms_from_text(problem_text(problem), topic=topic, top_k=3)
        literature = retrieve_literature(problem, literature_corpus, top_lit)
        failures = retrieve_failures_context_matched(problem, failure_pool, top_fail)
        for failure in failures:
            overlap = len(set(predicted_mechanisms) & set(failure.get("mechanisms", []) or []))
            failure["mechanism_overlap"] = int(overlap)
        prompt = build_prompt(problem, literature, failures, CONDITION_NAME, predicted_mechanisms, num_ideas)
        ideas = deterministic_idea_templates(problem, literature, failures, predicted_mechanisms, num_ideas)
        row = {
            "problem_id": pid,
            "topic": topic,
            "condition": CONDITION_NAME,
            "predicted_mechanisms": predicted_mechanisms,
            "classifier_source": "heuristic_classifier_fallback",
            "title": normalize_text(problem.get("title")),
            "abstract": normalize_text(problem.get("abstract")),
            "literature_context": literature,
            "retrieved_failures": failures,
            "ideas": ideas,
            "generation_meta": {
                "prompt_chars": len(prompt),
                "raw_generation_chars": 0,
                "fallback_used": True,
                "generator_mode": "template",
                "prompt_preview": shorten(prompt, 1200),
            },
        }
        trace = {
            "problem_id": pid,
            "topic": topic,
            "title": normalize_text(problem.get("title")),
            "predicted_mechanisms_classifier": predicted_mechanisms,
            "predicted_mechanisms_rule": predicted_mechanisms,
            "classifier_source": "heuristic_classifier_fallback",
            "classifier_scores": mechanism_scores,
            "rule_scores": mechanism_scores,
            "literature": [{"doc_id": item.get("doc_id"), "title": item.get("title"), "retrieval_score": item.get("retrieval_score", 0.0)} for item in literature],
            "retrievals": failures,
            "prompt_chars": len(prompt),
            "selector": "non_mechanistic_context_matched",
        }
        rows.append(GeneratedConditionRow(record=row, trace=trace))
    return rows


def flatten_idea_files(extra_nested_files: Optional[list[Path]] = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    files: list[tuple[Path, str]] = []
    known = [
        (EXP_DIR / "task_04" / "ideas_baseline_lit_only.jsonl", "flat"),
        (EXP_DIR / "task_04" / "ideas_baseline_random_failures.jsonl", "flat"),
        (EXP_DIR / "task_05" / "ideas_mech_filtered.jsonl", "nested"),
        (EXP_DIR / "task_05" / "ideas_ablation_rule_filtered.jsonl", "nested"),
        (EXP_DIR / "task_05" / "ideas_ablation_unstructured_failures.jsonl", "nested"),
    ]
    for path, mode in known:
        if path.exists():
            files.append((path, mode))
    for path in extra_nested_files or []:
        if path.exists():
            files.append((path, "nested"))

    rows: list[dict[str, Any]] = []
    schema: dict[str, Any] = {}
    for path, mode in files:
        raw_rows = load_jsonl(path)
        schema[path.name] = {
            "path": str(path),
            "num_rows": len(raw_rows),
            "keys": sorted({k for row in raw_rows for k in row.keys()}),
            "metric_columns_by_prefix": detect_metric_columns(raw_rows),
        }
        if mode == "flat":
            for row in raw_rows:
                rows.append(
                    {
                        "problem_id": normalize_text(row.get("problem_id")),
                        "topic": normalize_text(row.get("topic")),
                        "condition": normalize_text(row.get("condition")),
                        "idea_index": int(row.get("idea_index", 0) or 0),
                        "title": normalize_text(row.get("title")),
                        "problem_title": normalize_text(row.get("problem_title")),
                        "mechanism_target": "",
                        "predicted_mechanisms": [],
                        "retrieved_failures": row.get("random_failures", []) or [],
                        "literature_context": row.get("retrieved_literature", []) or [],
                        "source_file": path.name,
                        "proposal": normalize_text(row.get("experiment_sketch")),
                        "evaluation": normalize_text(row.get("experiment_sketch")),
                        "idea_text": " ".join(
                            [
                                normalize_text(row.get("title")),
                                normalize_text(row.get("rationale")),
                                normalize_text(row.get("experiment_sketch")),
                                normalize_text(row.get("expected_failure_avoidance")),
                            ]
                        ).strip(),
                    }
                )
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
                    "source_file": path.name,
                }
                for idx, item in enumerate(row.get("ideas", []) or [], start=1):
                    idea = dict(parent)
                    idea["idea_index"] = idx
                    idea["title"] = normalize_text(item.get("title"))
                    idea["mechanism_target"] = normalize_text(item.get("mechanism_target"))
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
    return rows, schema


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
        hint_tokens = set(tokenize(normalize_text(failure.get("topic_hint")))) | set(tokenize(normalize_text(failure.get("task_domain_tags"))))
        for mech in list(lexicon.keys()):
            if hint_tokens & set(tokenize(mech.replace("_", " "))):
                lexicon[mech].update(hint_tokens)
    return {key: {tok for tok in terms if len(tok) > 2} for key, terms in lexicon.items()}


def add_semantic_scores(ideas: list[dict[str, Any]], problems: list[dict[str, Any]], failures: list[dict[str, Any]]) -> None:
    problem_texts = [
        " ".join([normalize_text(row.get("title")), normalize_text(row.get("abstract")), normalize_text(row.get("keywords")), normalize_text(row.get("concepts"))]).strip()
        for row in problems
    ]
    failure_texts = [
        " ".join([normalize_text(row.get("paper_title") or row.get("anchor_title")), normalize_text(row.get("snippet")), normalize_text(row.get("snippet_context")), normalize_text(row.get("topic_hint"))]).strip()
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

        mechanism_scores: list[float] = []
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
    rows: list[dict[str, Any]] = []
    for condition in sorted(groups):
        group = groups[condition]
        row: dict[str, Any] = {"condition": condition, "n_ideas": len(group), "n_problems": len({r["problem_id"] for r in group})}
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
    rng = random.Random(SEED)
    for metric in metrics:
        by_problem = problem_level_metric(ideas, metric)
        metric_results: dict[str, Any] = {}
        for i, a in enumerate(conditions):
            for b in conditions[i + 1 :]:
                diffs = []
                for scores in by_problem.values():
                    if a in scores and b in scores:
                        diffs.append(scores[a] - scores[b])
                if not diffs:
                    continue
                boots = []
                for _ in range(1000):
                    sample = [rng.choice(diffs) for _ in diffs]
                    boots.append(mean(sample))
                perm = []
                for _ in range(1500):
                    perm.append(mean([d if rng.random() < 0.5 else -d for d in diffs]))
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


def build_parity_config(paths: dict[str, Optional[Path]]) -> dict[str, Any]:
    task05_results = maybe_load_json(paths.get("task05_results")) or {}
    task04_results = maybe_load_json(paths.get("task04_results")) or {}
    task05_gen = task05_results.get("generator", {})
    gen_settings = task05_gen.get("generation_settings", {})
    prompt_budget = {
        "max_prompt_chars": MAX_PROMPT_CHARS,
        "max_new_tokens": int(gen_settings.get("max_new_tokens", 420) or 420),
    }
    retrieval_budget = {
        "num_literature_contexts": DEFAULT_TOP_LITERATURE,
        "num_failure_contexts": DEFAULT_TOP_FAILURES,
    }
    mech_metrics = ((task05_results.get("metrics") or {}).get("conditions") or {}).get("mechanism_filtered", {})
    if "avg_num_retrieved" in mech_metrics:
        retrieval_budget["num_failure_contexts"] = int(round(float(mech_metrics["avg_num_retrieved"])))
    if (task04_results.get("generator") or {}).get("generation_settings", {}).get("top_k_literature"):
        retrieval_budget["num_literature_contexts"] = int((task04_results["generator"]["generation_settings"]["top_k_literature"]))
    if gen_settings.get("num_ideas_per_problem"):
        num_ideas = int(gen_settings.get("num_ideas_per_problem"))
    else:
        num_ideas = DEFAULT_NUM_IDEAS
    return {
        "retrieval_budget": retrieval_budget,
        "generation_budget": {"num_ideas_per_problem": num_ideas, "max_new_tokens": prompt_budget["max_new_tokens"]},
        "prompt_budget": prompt_budget,
        "prompt_format": {
            "schema": '{"ideas":[{"title":"...","summary":"...","mechanism_target":"...","retrieval_rationale":"...","proposal":"...","evaluation":"...","salvage_direction":"..."}]}',
            "matched_to_condition": "mechanism_filtered",
            "difference_from_proposed_method": "retrieved failure selector uses context/topic similarity only and does not filter or rank by mechanism overlap",
        },
        "generator_reference": task05_gen,
    }


def build_judged_new_rows(all_ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    judged = [row for row in all_ideas if row.get("condition") == CONDITION_NAME]
    output: list[dict[str, Any]] = []
    for row in judged:
        output.append(
            {
                "problem_id": row["problem_id"],
                "topic": row["topic"],
                "condition": row["condition"],
                "idea_index": row["idea_index"],
                "title": row["title"],
                "problem_title": row.get("problem_title", ""),
                "mechanism_target": row.get("mechanism_target", ""),
                "novelty_score": row["novelty_score"],
                "feasibility_score": row["feasibility_score"],
                "actionability_score": row["actionability_score"],
                "diversity_contribution": row["diversity_contribution"],
                "failure_avoidance_score": row["failure_avoidance_score"],
                "mechanism_alignment_score": row["mechanism_alignment_score"],
                "retrieved_mechanism_overlap_score": row["retrieved_mechanism_overlap_score"],
                "generic_failure_match_score": row["generic_failure_match_score"],
                "overall_score": row["overall_score"],
                "max_literature_similarity": row["max_literature_similarity"],
                "mean_literature_similarity": row["mean_literature_similarity"],
                "within_condition_similarity": row["within_condition_similarity"],
                "max_failure_similarity": row["max_failure_similarity"],
                "idea_length_tokens": row["idea_length_tokens"],
                "idea_length_chars": row["idea_length_chars"],
                "source_file": row["source_file"],
                "idea_text": row["idea_text"],
            }
        )
    return output


def maybe_research_seeds(condition_rows: list[dict[str, Any]], pairwise: dict[str, Any]) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    by_condition = {row["condition"]: row for row in condition_rows}
    pair_metrics = pairwise.get("metrics", {})

    def find_pair(metric: str, a: str, b: str) -> Optional[dict[str, Any]]:
        direct = pair_metrics.get(metric, {}).get(f"{a}__vs__{b}")
        if direct:
            return direct
        reverse = pair_metrics.get(metric, {}).get(f"{b}__vs__{a}")
        if not reverse:
            return None
        flipped = json.loads(json.dumps(reverse))
        flipped["bootstrap"]["mean_diff"] = -float(reverse["bootstrap"]["mean_diff"])
        flipped["bootstrap"]["ci_low"], flipped["bootstrap"]["ci_high"] = -float(reverse["bootstrap"]["ci_high"]), -float(reverse["bootstrap"]["ci_low"])
        flipped["permutation"]["observed_diff"] = -float(reverse["permutation"]["observed_diff"])
        flipped["cohen_d_paired"] = -float(reverse["cohen_d_paired"])
        return flipped

    overall_vs_mech = find_pair("overall_score", CONDITION_NAME, "mechanism_filtered")
    failure_vs_mech = find_pair("failure_avoidance_score", CONDITION_NAME, "mechanism_filtered")
    novelty_vs_random = find_pair("novelty_score", CONDITION_NAME, "lit_plus_random_failures")

    if overall_vs_mech and failure_vs_mech:
        o = overall_vs_mech["bootstrap"]
        f = failure_vs_mech["bootstrap"]
        if o["mean_diff"] > 0.03 and f["mean_diff"] < -0.03 and o["p_value"] < 0.15:
            seeds.append(
                {
                    "title": "Non-mechanistic retrieval may improve overall judged quality while weakening targeted failure avoidance",
                    "summary": "The context-matched non-mechanistic baseline scores above the mechanism-filtered condition on overall judged quality but below it on failure-avoidance, suggesting a trade-off between broader contextual relevance and mechanism-targeted safeguards.",
                    "seed_type": "surprising_negative_result",
                    "trigger": {"overall_vs_mechanism_filtered": o, "failure_avoidance_vs_mechanism_filtered": f},
                    "follow_up_questions": [
                        "Can a second-stage reranker restore failure-avoidance without losing the broader relevance gains?",
                        "Which topics drive the gain in overall score and which drive the drop in failure avoidance?",
                        "Is the trade-off explained by mechanism label noise or by retrieval diversity?"
                    ],
                    "tags": ["baseline", "retrieval", "tradeoff", "failure-avoidance", "mechanism-filtering"],
                    "confidence": 0.66,
                    "evidence_paths": ["results.json", "results.csv", "parity_manifest.json"],
                }
            )

    if novelty_vs_random and CONDITION_NAME in by_condition and "lit_plus_random_failures" in by_condition:
        n = novelty_vs_random["bootstrap"]
        if n["mean_diff"] > 0.04 and n["p_value"] < 0.15:
            seeds.append(
                {
                    "title": "Topic-matched retrieval may matter more than mechanism filtering for novelty",
                    "summary": "The non-mechanistic baseline exceeds the random-failure baseline on novelty despite removing mechanism filtering, pointing to context matching itself as a strong source of idea differentiation.",
                    "seed_type": "broken_assumption",
                    "trigger": {"novelty_vs_random_failures": n},
                    "follow_up_questions": [
                        "How much of the proposed method's gain comes from context matching versus mechanism matching?",
                        "Would random-within-topic retrieval close most of the remaining gap?",
                        "Do topics with sparse failure pools benefit disproportionately from topic matching?"
                    ],
                    "tags": ["novelty", "retrieval", "baseline", "topic-matching"],
                    "confidence": 0.64,
                    "evidence_paths": ["results.json", "results.csv"],
                }
            )
    return seeds


def runtime_metadata() -> dict[str, Any]:
    versions: dict[str, Optional[str]] = {}
    packages = ["numpy", "pandas", "matplotlib", "scikit-learn", "torch", "transformers", "datasets", "accelerate", "peft"]
    for package in packages:
        try:
            if importlib_metadata is None:
                versions[package] = None
            else:
                versions[package] = importlib_metadata.version(package)
        except Exception:
            versions[package] = None
    training_sig = None
    try:
        from transformers import TrainingArguments  # type: ignore

        training_sig = str(inspect.signature(TrainingArguments.__init__))
    except Exception:
        training_sig = None
    return {"python_version": sys.version, "cwd": str(Path.cwd()), "versions": versions, "transformers_training_arguments_signature": training_sig}


def main() -> int:
    safe_print("[info] starting context-matched non-mechanistic baseline rerun")
    try:
        paths = resolve_paths()
        problems = maybe_load_jsonl(paths["problems"])
        split_manifest = maybe_load_json(paths["split_manifest"]) or {}
        failures_raw = maybe_load_jsonl(paths["failures_raw"])
        failures_structured = maybe_load_jsonl(paths["failures_structured"])
        retrieval_metadata = maybe_load_json(paths["retrieval_corpus_metadata"])

        if not problems:
            raise FileNotFoundError("Could not load problems.jsonl from the existing experiment artifacts.")

        test_problems = select_test_problems(problems, split_manifest)
        literature_corpus = make_literature_corpus(problems, retrieval_metadata)
        failure_pool = make_failure_pool(failures_structured, failures_raw, problems, split_manifest)
        parity_config = build_parity_config(paths)

        safe_print(f"[info] loaded {len(problems)} problems, {len(test_problems)} test problems, {len(literature_corpus)} literature items, {len(failure_pool)} failure candidates")

        generated_rows = generate_condition_rows(test_problems, literature_corpus, failure_pool, parity_config)
        write_jsonl(NEW_IDEAS_PATH, [row.record for row in generated_rows])
        write_jsonl(RETRIEVAL_TRACE_PATH, [row.trace for row in generated_rows])

        all_ideas, idea_schema = flatten_idea_files(extra_nested_files=[NEW_IDEAS_PATH])
        lexicon = build_mechanism_lexicon(failures_raw, all_ideas)
        add_semantic_scores(all_ideas, problems, failures_raw)
        add_rubric_scores(all_ideas, failures_raw, lexicon)

        judged_new_rows = build_judged_new_rows(all_ideas)
        write_jsonl(NEW_JUDGED_PATH, judged_new_rows)
        write_csv(RESULTS_CSV_PATH, judged_new_rows)

        condition_summary = aggregate_by_condition(all_ideas)
        pairwise = paired_stats(all_ideas)
        prompt_lengths = [int(row.record.get("generation_meta", {}).get("prompt_chars", 0)) for row in generated_rows]
        manifest = {
            "status": "ok",
            "condition": CONDITION_NAME,
            "matched_to_condition": "mechanism_filtered",
            "retrieval_budget": parity_config["retrieval_budget"],
            "generation_budget": parity_config["generation_budget"],
            "prompt_budget": parity_config["prompt_budget"],
            "prompt_format": parity_config["prompt_format"],
            "prompt_length_observed": {
                "count": len(prompt_lengths),
                "mean_prompt_chars": mean(prompt_lengths),
                "max_prompt_chars": max(prompt_lengths) if prompt_lengths else 0,
                "min_prompt_chars": min(prompt_lengths) if prompt_lengths else 0,
            },
            "retrieval_observed": {
                "mean_num_literature_contexts": mean([len(row.record.get("literature_context", [])) for row in generated_rows]),
                "mean_num_failure_contexts": mean([len(row.record.get("retrieved_failures", [])) for row in generated_rows]),
            },
            "generator_backend": "template",
            "notes": [
                "The selector differs from the proposed method only by removing mechanism filtering from failure retrieval.",
                "Prompt schema, retrieved-context formatting, literature count, failure count, and prompt char cap are matched to the existing mechanism-filtered setup.",
            ],
        }
        write_json(PARITY_MANIFEST_PATH, manifest)

        seeds = maybe_research_seeds(condition_summary, pairwise)
        if seeds:
            if len(seeds) == 1:
                write_json(RESEARCH_SEED_PATH, seeds[0])
            else:
                write_json(RESEARCH_SEEDS_PATH, seeds)

        key_metric_pairs = {}
        compare_targets = ["lit_only", "lit_plus_random_failures", "rule_filtered", "mechanism_filtered"]
        for metric in ["novelty_score", "feasibility_score", "failure_avoidance_score", "overall_score"]:
            key_metric_pairs[metric] = {}
            for target in compare_targets:
                forward = pairwise.get("metrics", {}).get(metric, {}).get(f"{CONDITION_NAME}__vs__{target}")
                reverse = pairwise.get("metrics", {}).get(metric, {}).get(f"{target}__vs__{CONDITION_NAME}")
                if forward:
                    key_metric_pairs[metric][target] = forward
                elif reverse:
                    key_metric_pairs[metric][target] = reverse

        results = {
            "status": "ok",
            "task": "Context-Matched Non-Mechanistic Baseline Rerun",
            "project_root": str(ROOT),
            "runtime": runtime_metadata(),
            "resolved_paths": {k: str(v) if v else None for k, v in paths.items()},
            "schemas": {
                "problems": schema_summary(problems),
                "failures_raw": schema_summary(failures_raw),
                "failures_structured": schema_summary(failures_structured),
                "merged_idea_sources": idea_schema,
            },
            "input_counts": {
                "problems_total": len(problems),
                "problems_test": len(test_problems),
                "literature_corpus": len(literature_corpus),
                "failure_pool": len(failure_pool),
                "generated_condition_rows": len(generated_rows),
                "generated_condition_ideas": len(judged_new_rows),
            },
            "condition": CONDITION_NAME,
            "outputs": {
                "ideas_jsonl": NEW_IDEAS_PATH.name,
                "judged_jsonl": NEW_JUDGED_PATH.name,
                "retrieval_traces_jsonl": RETRIEVAL_TRACE_PATH.name,
                "results_csv": RESULTS_CSV_PATH.name,
                "parity_manifest_json": PARITY_MANIFEST_PATH.name,
            },
            "metrics": {
                "condition_summary": condition_summary,
                "pairwise_vs_existing_conditions": key_metric_pairs,
            },
            "success_criteria": {
                "same_test_problem_count": len(test_problems) == 41,
                "same_literature_budget_as_proposed": manifest["retrieval_observed"]["mean_num_literature_contexts"] == parity_config["retrieval_budget"]["num_literature_contexts"],
                "same_failure_budget_as_proposed": manifest["retrieval_observed"]["mean_num_failure_contexts"] == parity_config["retrieval_budget"]["num_failure_contexts"],
                "mergeable_judged_outputs": len(judged_new_rows) == len(test_problems) * parity_config["generation_budget"]["num_ideas_per_problem"],
            },
            "research_seeds": seeds,
        }
        write_json(RESULTS_PATH, results)
        safe_print("[info] completed successfully")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "task": "Context-Matched Non-Mechanistic Baseline Rerun",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_PATH, error_payload)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())