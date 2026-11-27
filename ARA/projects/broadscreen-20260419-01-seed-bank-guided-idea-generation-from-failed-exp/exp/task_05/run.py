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

import inspect
import json
import math
import os
import random
import re
import sys
import time
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import importlib.metadata as importlib_metadata
except Exception:
    importlib_metadata = None  # type: ignore

try:
    import numpy as np
except Exception:
    np = None  # type: ignore

try:
    import torch
except Exception:
    torch = None  # type: ignore

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except Exception:
    TfidfVectorizer = None  # type: ignore
    cosine_similarity = None  # type: ignore


_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


ROOT = Path(__file__).resolve().parent
EXP_DIR = ROOT.parent
PROJECT_ROOT = ROOT

OUTPUT_MAIN = ROOT / "ideas_mech_filtered.jsonl"
OUTPUT_RULE = ROOT / "ideas_ablation_rule_filtered.jsonl"
OUTPUT_UNSTRUCTURED = ROOT / "ideas_ablation_unstructured_failures.jsonl"
OUTPUT_TRACES = ROOT / "retrieval_traces.jsonl"
OUTPUT_RESULTS = ROOT / "results.json"
OUTPUT_RESEARCH_SEED = ROOT / "research_seed.json"
OUTPUT_RESEARCH_SEEDS = ROOT / "research_seeds.json"

DEFAULT_SEED = 42
DEFAULT_NUM_IDEAS = 3
DEFAULT_TOP_LITERATURE = 5
DEFAULT_TOP_FAILURES = 4
MAX_NEW_TOKENS = 420
MAX_PROMPT_CHARS = 11000
MODEL_CANDIDATES = [
    "Qwen/Qwen2.5-0.5B-Instruct",
    "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
]

MECHANISM_KEYWORDS: Dict[str, List[str]] = {
    "distribution_shift": [
        "distribution shift",
        "domain shift",
        "out-of-distribution",
        "ood",
        "generalization",
        "sim2real",
        "transfer",
        "robustness",
    ],
    "data_quality": [
        "data quality",
        "dataset",
        "label noise",
        "contamination",
        "curation",
        "spurious",
        "imbalance",
        "annotation",
        "benchmark",
    ],
    "optimization_instability": [
        "optimization",
        "unstable",
        "collapse",
        "training instability",
        "diverge",
        "gradient",
        "mode collapse",
        "credit assignment",
    ],
    "memory_interference": [
        "forgetting",
        "interference",
        "continual",
        "catastrophic",
        "memory",
        "rehearsal",
    ],
    "reasoning_decomposition": [
        "reasoning",
        "chain of thought",
        "decomposition",
        "planning",
        "compositional",
        "multi-step",
    ],
    "retrieval_mismatch": [
        "retrieval",
        "reranking",
        "search",
        "memory retrieval",
        "knowledge access",
        "grounding",
        "context selection",
    ],
    "hallucination": [
        "hallucination",
        "faithfulness",
        "factuality",
        "ungrounded",
        "fabricate",
        "incorrect response",
    ],
    "calibration_uncertainty": [
        "calibration",
        "uncertainty",
        "confidence",
        "selective prediction",
        "risk coverage",
        "reliability",
    ],
    "privacy_constraint": [
        "privacy",
        "federated",
        "differential privacy",
        "secure",
        "confidential",
        "membership inference",
    ],
    "resource_efficiency": [
        "quantization",
        "pruning",
        "distillation",
        "latency",
        "memory budget",
        "efficiency",
        "compression",
    ],
    "multimodal_alignment": [
        "multimodal",
        "vision-language",
        "visual question answering",
        "image captioning",
        "cross-modal",
        "alignment",
        "speech",
        "text-to-speech",
    ],
    "reward_misspecification": [
        "reward",
        "preference",
        "rlhf",
        "offline reinforcement learning",
        "safe reinforcement learning",
        "imitation learning",
        "instruction tuning",
    ],
    "causal_structure": [
        "causal",
        "counterfactual",
        "invariant",
        "representation learning",
        "disentangle",
        "mechanism",
    ],
    "evaluation_mismatch": [
        "evaluation",
        "metric",
        "benchmark",
        "proxy",
        "leaderboard",
        "measurement",
    ],
}

TOPIC_MECHANISM_PRIOR: Dict[str, List[str]] = {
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
    "drug discovery machine learning": ["distribution_shift", "data_quality"],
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
    "privacy-preserving machine learning": ["privacy_constraint", "resource_efficiency"],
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


def detect_package_version(name: str) -> Optional[str]:
    if importlib_metadata is None:
        return None
    try:
        return importlib_metadata.version(name)
    except Exception:
        return None


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return " ".join(part for part in (clean_text(x) for x in value) if part)
    if isinstance(value, dict):
        return " ".join(f"{k}: {clean_text(v)}" for k, v in value.items() if clean_text(v))
    return str(value)


def shorten(text: str, limit: int) -> str:
    text = clean_text(text)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9][a-z0-9_+-]*", text.lower())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path} line {line_no}: {exc}") from exc
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def maybe_load_jsonl(path: Optional[Path]) -> List[Dict[str, Any]]:
    if path is None or not path.exists() or path.stat().st_size == 0:
        return []
    return load_jsonl(path)


def maybe_load_json(path: Optional[Path]) -> Any:
    if path is None or not path.exists() or path.stat().st_size == 0:
        return None
    return load_json(path)


def first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def find_candidate_checkpoint(root: Path) -> Optional[Path]:
    candidates = [
        root / "fine_tuned_classifier",
        root.parent / "task_03" / "fine_tuned_classifier",
        root.parent / "task_03" / "checkpoint",
        root.parent / "task_03" / "model",
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            config = candidate / "config.json"
            if config.exists():
                return candidate
    return None


def resolve_inputs() -> Dict[str, Optional[Path]]:
    return {
        "problems": first_existing([ROOT / "problems.jsonl", ROOT.parent / "task_01" / "problems.jsonl"]),
        "split_manifest": first_existing([ROOT / "split_manifest.json", ROOT.parent / "task_01" / "split_manifest.json"]),
        "failures_structured": first_existing([ROOT / "failures_structured.jsonl", ROOT.parent / "task_02" / "failures_structured.jsonl"]),
        "failures_raw": first_existing([ROOT / "failures_raw.jsonl", ROOT.parent / "task_01" / "failures_raw.jsonl"]),
        "retrieval_corpus_metadata": first_existing([ROOT / "retrieval_corpus_metadata.json", ROOT.parent / "task_02" / "retrieval_corpus_metadata.json"]),
        "predicted_mechanisms": first_existing([ROOT / "predicted_mechanisms.jsonl", ROOT.parent / "task_03" / "predicted_mechanisms.jsonl"]),
        "classifier_checkpoint": find_candidate_checkpoint(ROOT),
        "task04_results": first_existing([ROOT.parent / "task_04" / "results.json"]),
        "task04_prompt_logs": first_existing([ROOT.parent / "task_04" / "prompt_logs_baseline.jsonl"]),
    }


def schema_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    keys = sorted({key for row in rows for key in row})
    prefix_groups = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        cols = sorted([key for key in keys if key.startswith(prefix)])
        prefix_groups[prefix] = cols
    return {
        "count": len(rows),
        "keys": keys,
        "sample_keys": keys[:40],
        "metric_columns_by_prefix": prefix_groups,
    }


def problem_id_of(problem: Dict[str, Any], idx: int = 0) -> str:
    for key in ["problem_id", "id", "uid", "openalex_id"]:
        value = clean_text(problem.get(key))
        if value:
            return value
    return f"problem-{idx:05d}"


def problem_topic(problem: Dict[str, Any]) -> str:
    for key in ["topic", "broad_topic", "category", "area"]:
        value = clean_text(problem.get(key))
        if value:
            return value
    keywords = problem.get("keywords")
    if isinstance(keywords, list) and keywords:
        return clean_text(keywords[0])
    return "unknown"


def problem_text(problem: Dict[str, Any]) -> str:
    fields = ["title", "abstract", "topic", "keywords", "concepts"]
    return "\n".join(clean_text(problem.get(field)) for field in fields if clean_text(problem.get(field)))


def parse_split_manifest(payload: Any) -> Dict[str, List[str]]:
    if not isinstance(payload, dict):
        return {}
    splits = payload.get("splits")
    if not isinstance(splits, dict):
        return {}
    out: Dict[str, List[str]] = {}
    for split_name, ids in splits.items():
        if isinstance(ids, list):
            out[split_name] = [clean_text(x) for x in ids if clean_text(x)]
    return out


def select_test_problems(problems: Sequence[Dict[str, Any]], split_manifest: Any) -> List[Dict[str, Any]]:
    splits = parse_split_manifest(split_manifest)
    test_ids = set(splits.get("test", []))
    if not test_ids:
        return [dict(row) for row in problems]
    selected = [dict(row) for idx, row in enumerate(problems) if problem_id_of(row, idx) in test_ids]
    return selected or [dict(row) for row in problems]


def build_literature_corpus(
    problems: Sequence[Dict[str, Any]],
    retrieval_metadata: Any,
) -> List[Dict[str, Any]]:
    corpus: List[Dict[str, Any]] = []
    seen: set[str] = set()

    def add_item(item: Dict[str, Any], source: str) -> None:
        title = clean_text(item.get("title") or item.get("paper_title") or item.get("anchor_title"))
        abstract = clean_text(item.get("abstract") or item.get("snippet_context") or item.get("snippet") or item.get("summary"))
        if not title and not abstract:
            return
        doc_id = clean_text(item.get("doc_id") or item.get("paper_url") or item.get("source_url") or item.get("openalex_id") or title)
        key = f"{source}::{doc_id}"
        if key in seen:
            return
        seen.add(key)
        corpus.append(
            {
                "doc_id": doc_id,
                "title": title,
                "abstract": abstract,
                "topic": clean_text(item.get("topic") or item.get("topic_hint")),
                "problem_id": clean_text(item.get("problem_id") or item.get("paper_problem_id")),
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


def infer_failure_mechanisms(record: Dict[str, Any]) -> List[str]:
    explicit_candidates = [
        record.get("mechanism"),
        record.get("mechanism_label"),
        record.get("predicted_mechanism"),
        record.get("predicted_mechanisms"),
    ]
    explicit: List[str] = []
    for candidate in explicit_candidates:
        if isinstance(candidate, list):
            for item in candidate:
                value = clean_text(item)
                if value:
                    explicit.append(value)
        else:
            value = clean_text(candidate)
            if value:
                explicit.append(value)
    if explicit:
        deduped = []
        seen = set()
        for value in explicit:
            if value not in seen:
                deduped.append(value)
                seen.add(value)
        return deduped[:3]

    text = " ".join(
        clean_text(record.get(field))
        for field in [
            "topic_hint",
            "task_domain_tags",
            "snippet",
            "snippet_context",
            "title",
            "anchor_title",
            "paper_title",
            "summary",
        ]
    )
    topic = clean_text(record.get("topic") or record.get("topic_hint"))
    return predict_mechanisms_from_text(text, topic=topic, top_k=3)[0]


def make_failure_pool(
    failures_structured: Sequence[Dict[str, Any]],
    failures_raw: Sequence[Dict[str, Any]],
    problems: Sequence[Dict[str, Any]],
    split_manifest: Any,
) -> List[Dict[str, Any]]:
    pool: List[Dict[str, Any]] = []
    seen: set[str] = set()
    train_ids = set(parse_split_manifest(split_manifest).get("train", []))

    def add_item(item: Dict[str, Any], source: str) -> None:
        failure_id = clean_text(item.get("failure_id") or item.get("id") or item.get("paper_problem_id") or item.get("problem_id") or f"{source}-{len(pool)}")
        text = clean_text(
            item.get("snippet_context")
            or item.get("snippet")
            or item.get("summary")
            or item.get("failure_summary")
            or item.get("abstract")
            or item.get("title")
            or item.get("paper_title")
        )
        title = clean_text(item.get("anchor_title") or item.get("title") or item.get("paper_title") or "Failure case")
        if not text:
            return
        source_problem_id = clean_text(item.get("paper_problem_id") or item.get("problem_id"))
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
                "topic": clean_text(item.get("topic") or item.get("topic_hint")),
                "problem_id": source_problem_id,
                "source_url": clean_text(item.get("source_url") or item.get("paper_url")),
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
        text = clean_text(row.get("abstract") or row.get("title"))
        if not text:
            continue
        pool.append(
            {
                "failure_id": f"fallback-{pid}",
                "source": "problem_fallback",
                "title": clean_text(row.get("title") or "Problem-derived failure"),
                "summary": shorten(text, 1000),
                "topic": problem_topic(row),
                "problem_id": pid,
                "source_url": clean_text(row.get("paper_url") or row.get("source_url")),
                "quality_score": 0.0,
                "mechanisms": predict_mechanisms_from_text(text, topic=problem_topic(row), top_k=2)[0],
                "task_domain_tags": row.get("keywords"),
            }
        )
    return pool


def rank_corpus_tfidf(query: str, docs: Sequence[str]) -> List[float]:
    if not query.strip() or not docs:
        return [0.0 for _ in docs]
    if TfidfVectorizer is None or cosine_similarity is None:
        return rank_corpus_overlap(query, docs)
    vectorizer = TfidfVectorizer(stop_words="english", max_features=12000, ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([query] + list(docs))
    scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    return [float(x) for x in scores]


def rank_corpus_overlap(query: str, docs: Sequence[str]) -> List[float]:
    q_terms = Counter(tokenize(query))
    if not q_terms:
        return [0.0 for _ in docs]
    q_norm = math.sqrt(sum(v * v for v in q_terms.values())) or 1.0
    scores: List[float] = []
    for doc in docs:
        d_terms = Counter(tokenize(doc))
        d_norm = math.sqrt(sum(v * v for v in d_terms.values())) or 1.0
        dot = sum(q_terms.get(term, 0) * count for term, count in d_terms.items())
        scores.append(float(dot / (q_norm * d_norm)))
    return scores


def retrieve_literature(problem: Dict[str, Any], corpus: Sequence[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    pid = clean_text(problem.get("problem_id"))
    docs: List[Dict[str, Any]] = []
    texts: List[str] = []
    for doc in corpus:
        if pid and clean_text(doc.get("problem_id")) == pid:
            continue
        doc_text = " ".join([clean_text(doc.get("title")), clean_text(doc.get("abstract")), clean_text(doc.get("topic"))]).strip()
        if doc_text:
            docs.append(doc)
            texts.append(doc_text)
    scores = rank_corpus_tfidf(problem_text(problem), texts)
    ranked = sorted(zip(scores, docs), key=lambda x: x[0], reverse=True)
    results = []
    for score, doc in ranked[:top_k]:
        row = dict(doc)
        row["retrieval_score"] = float(score)
        results.append(row)
    return results


def score_topic_match(problem_topic_value: str, failure_topic_value: str) -> float:
    p = clean_text(problem_topic_value).lower()
    f = clean_text(failure_topic_value).lower()
    if not p or not f:
        return 0.0
    if p == f:
        return 1.0
    p_terms = set(tokenize(p))
    f_terms = set(tokenize(f))
    if not p_terms or not f_terms:
        return 0.0
    return float(len(p_terms & f_terms) / max(1, len(p_terms | f_terms)))


def predict_mechanisms_from_text(
    text: str,
    topic: str = "",
    top_k: int = 3,
    candidate_mechanisms: Optional[Sequence[str]] = None,
) -> Tuple[List[str], Dict[str, float]]:
    mechanisms = list(candidate_mechanisms) if candidate_mechanisms else list(MECHANISM_KEYWORDS)
    haystack = f"{topic}\n{text}".lower()
    topic_l = clean_text(topic).lower()
    score_map: Dict[str, float] = {}
    for mechanism in mechanisms:
        score = 0.0
        for keyword in MECHANISM_KEYWORDS.get(mechanism, []):
            if keyword in haystack:
                score += 1.0 + 0.03 * len(keyword)
        priors = TOPIC_MECHANISM_PRIOR.get(topic_l, [])
        if mechanism in priors:
            score += 2.5 - 0.25 * priors.index(mechanism)
        label_terms = mechanism.replace("_", " ")
        if label_terms in haystack:
            score += 1.5
        score_map[mechanism] = float(score)
    ranked = sorted(score_map.items(), key=lambda x: (-x[1], x[0]))
    chosen = [name for name, score in ranked if score > 0][:top_k]
    if not chosen:
        chosen = list(TOPIC_MECHANISM_PRIOR.get(topic_l, []))[:top_k]
    if not chosen:
        chosen = [name for name, _ in ranked[:top_k]]
    return chosen, score_map


@dataclass
class ClassifierBundle:
    mode: str
    checkpoint_path: Optional[str]
    model_name: Optional[str]
    tokenizer: Any = None
    model: Any = None
    id2label: Optional[Dict[int, str]] = None
    device: str = "cpu"


def load_classifier_bundle(checkpoint_dir: Optional[Path]) -> ClassifierBundle:
    if checkpoint_dir is None:
        return ClassifierBundle(mode="heuristic", checkpoint_path=None, model_name=None)
    try:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except Exception:
        return ClassifierBundle(mode="heuristic", checkpoint_path=str(checkpoint_dir), model_name=None)
    try:
        tokenizer = AutoTokenizer.from_pretrained(str(checkpoint_dir), trust_remote_code=True)
        sig = inspect.signature(AutoModelForSequenceClassification.from_pretrained)
        kwargs: Dict[str, Any] = {}
        if torch is not None and torch.cuda.is_available() and "torch_dtype" in sig.parameters:
            kwargs["torch_dtype"] = torch.float16
        model = AutoModelForSequenceClassification.from_pretrained(str(checkpoint_dir), trust_remote_code=True, **kwargs)
        device = "cuda" if torch is not None and torch.cuda.is_available() else "cpu"
        if torch is not None:
            model.to(device)
            model.eval()
        config = getattr(model, "config", None)
        id2label = None
        if config is not None and hasattr(config, "id2label"):
            raw_map = dict(getattr(config, "id2label"))
            id2label = {}
            for key, value in raw_map.items():
                try:
                    id2label[int(key)] = clean_text(value)
                except Exception:
                    try:
                        id2label[int(str(key))] = clean_text(value)
                    except Exception:
                        pass
        model_name = clean_text(getattr(config, "_name_or_path", "")) or checkpoint_dir.name
        return ClassifierBundle(
            mode="transformer",
            checkpoint_path=str(checkpoint_dir),
            model_name=model_name,
            tokenizer=tokenizer,
            model=model,
            id2label=id2label,
            device=device,
        )
    except Exception:
        return ClassifierBundle(mode="heuristic", checkpoint_path=str(checkpoint_dir), model_name=None)


def predict_mechanisms_classifier(
    classifier: ClassifierBundle,
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    top_k: int = 3,
) -> Tuple[List[str], Dict[str, float], str]:
    context_text = "\n".join(
        [
            problem_text(problem),
            "\n".join(shorten(clean_text(doc.get("title")), 180) + " " + shorten(clean_text(doc.get("abstract")), 240) for doc in literature[:3]),
        ]
    ).strip()
    topic = problem_topic(problem)
    if classifier.mode == "transformer" and classifier.model is not None and classifier.tokenizer is not None and classifier.id2label:
        try:
            if torch is None:
                raise RuntimeError("torch unavailable")
            inputs = classifier.tokenizer(
                context_text,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            )
            inputs = {k: v.to(classifier.device) for k, v in inputs.items()}
            with torch.no_grad():
                outputs = classifier.model(**inputs)
                logits = outputs.logits[0]
                probs = torch.softmax(logits, dim=-1).detach().cpu().tolist()
            scored = []
            score_map: Dict[str, float] = {}
            for idx, prob in enumerate(probs):
                label = clean_text(classifier.id2label.get(idx, f"label_{idx}"))
                if label:
                    score_map[label] = float(prob)
                    scored.append((float(prob), label))
            scored.sort(reverse=True)
            predicted = [label for _, label in scored[:top_k]]
            if predicted:
                return predicted, score_map, "classifier_checkpoint"
        except Exception:
            pass
    predicted, score_map = predict_mechanisms_from_text(context_text, topic=topic, top_k=top_k)
    return predicted, score_map, "heuristic_classifier_fallback"


def retrieve_failures_mechanism_filtered(
    problem: Dict[str, Any],
    failures: Sequence[Dict[str, Any]],
    predicted_mechanisms: Sequence[str],
    top_k: int,
) -> List[Dict[str, Any]]:
    query = problem_text(problem)
    docs = [f"{clean_text(row.get('title'))}\n{clean_text(row.get('summary'))}" for row in failures]
    embed_scores = rank_corpus_tfidf(query, docs)
    topic_value = problem_topic(problem)
    results: List[Dict[str, Any]] = []
    pid = clean_text(problem.get("problem_id"))
    for failure, embed_score in zip(failures, embed_scores):
        if pid and clean_text(failure.get("problem_id")) == pid:
            continue
        failure_mechs = [clean_text(x) for x in failure.get("mechanisms", []) if clean_text(x)]
        mech_overlap = len(set(predicted_mechanisms) & set(failure_mechs))
        topic_score = score_topic_match(topic_value, clean_text(failure.get("topic")))
        quality = float(failure.get("quality_score", 0.0) or 0.0)
        total = 1.6 * mech_overlap + 1.15 * float(embed_score) + 0.5 * topic_score + 0.05 * quality
        if mech_overlap <= 0 and embed_score < 0.05:
            continue
        row = dict(failure)
        row["retrieval_score"] = float(total)
        row["embedding_score"] = float(embed_score)
        row["mechanism_overlap"] = int(mech_overlap)
        row["topic_score"] = float(topic_score)
        results.append(row)
    results.sort(key=lambda x: (x["retrieval_score"], x["mechanism_overlap"], x["embedding_score"]), reverse=True)
    return results[:top_k]


def retrieve_failures_rule_filtered(
    problem: Dict[str, Any],
    failures: Sequence[Dict[str, Any]],
    top_k: int,
) -> Tuple[List[str], Dict[str, float], List[Dict[str, Any]]]:
    rule_mechanisms, rule_scores = predict_mechanisms_from_text(problem_text(problem), topic=problem_topic(problem), top_k=3)
    results = retrieve_failures_mechanism_filtered(problem, failures, rule_mechanisms, top_k)
    return rule_mechanisms, rule_scores, results


def retrieve_failures_unstructured(
    problem: Dict[str, Any],
    failures: Sequence[Dict[str, Any]],
    top_k: int,
) -> List[Dict[str, Any]]:
    query = problem_text(problem)
    docs = [f"{clean_text(row.get('title'))}\n{clean_text(row.get('summary'))}" for row in failures]
    scores = rank_corpus_tfidf(query, docs)
    topic_value = problem_topic(problem)
    pid = clean_text(problem.get("problem_id"))
    results: List[Dict[str, Any]] = []
    for failure, score in zip(failures, scores):
        if pid and clean_text(failure.get("problem_id")) == pid:
            continue
        topic_score = score_topic_match(topic_value, clean_text(failure.get("topic")))
        total = 1.25 * float(score) + 0.2 * topic_score + 0.03 * float(failure.get("quality_score", 0.0) or 0.0)
        row = dict(failure)
        row["retrieval_score"] = float(total)
        row["embedding_score"] = float(score)
        row["topic_score"] = float(topic_score)
        results.append(row)
    results.sort(key=lambda x: (x["retrieval_score"], x["embedding_score"]), reverse=True)
    return results[:top_k]


@dataclass
class GeneratorBundle:
    mode: str
    model_name: str
    backend: str
    device: str
    quantization: str
    tokenizer: Any = None
    model: Any = None


def load_generator_bundle(preferred_models: Sequence[str]) -> GeneratorBundle:
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception:
        return GeneratorBundle(mode="template", model_name="template_fallback", backend="none", device="cpu", quantization="none")

    has_cuda = torch is not None and torch.cuda.is_available()
    for model_name in preferred_models:
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True, local_files_only=True)
            if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                tokenizer.pad_token = tokenizer.eos_token
            kwargs: Dict[str, Any] = {"trust_remote_code": True, "local_files_only": True}
            sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
            quantization = "none"
            if has_cuda and "device_map" in sig.parameters:
                kwargs["device_map"] = "auto"
            if has_cuda and "torch_dtype" in sig.parameters and torch is not None:
                kwargs["torch_dtype"] = torch.float16
                quantization = "fp16"
            model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
            device = "cuda" if has_cuda else "cpu"
            if not has_cuda and torch is not None:
                model.to(device)
            model.eval()
            return GeneratorBundle(
                mode="transformer",
                model_name=model_name,
                backend="transformers",
                device=device,
                quantization=quantization,
                tokenizer=tokenizer,
                model=model,
            )
        except Exception:
            continue
    return GeneratorBundle(mode="template", model_name="template_fallback", backend="none", device="cpu", quantization="none")


def build_prompt(
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    failures: Sequence[Dict[str, Any]],
    condition_name: str,
    guidance_mechanisms: Sequence[str],
    num_ideas: int,
) -> str:
    lit_lines = []
    for idx, doc in enumerate(literature, start=1):
        lit_lines.append(
            f"[L{idx}] {shorten(clean_text(doc.get('title')), 160)} | {shorten(clean_text(doc.get('abstract')), 300)}"
        )
    failure_lines = []
    for idx, failure in enumerate(failures, start=1):
        failure_lines.append(
            f"[F{idx}] {shorten(clean_text(failure.get('title')), 160)} | Mechanisms: {', '.join(failure.get('mechanisms', [])) or 'unknown'} | "
            f"Failure: {shorten(clean_text(failure.get('summary')), 280)}"
        )
    salvage_lines = []
    for mechanism in guidance_mechanisms:
        salvage_lines.append(
            f"- For mechanism `{mechanism}`, propose a concrete intervention, an evaluation check, and a reason it should avoid the retrieved failure pattern."
        )
    prompt = "\n".join(
        [
            "You are generating research ideas for a held-out machine learning problem.",
            "Return only compact JSON with this schema:",
            '{"ideas":[{"title":"...","summary":"...","mechanism_target":"...","retrieval_rationale":"...","proposal":"...","evaluation":"...","salvage_direction":"..."}]}',
            f"Produce exactly {num_ideas} ideas.",
            f"Condition: {condition_name}",
            "",
            f"Problem topic: {problem_topic(problem)}",
            f"Problem title: {clean_text(problem.get('title'))}",
            f"Problem abstract: {shorten(clean_text(problem.get('abstract')), 1400)}",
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


def parse_generated_ideas(text: str) -> Optional[List[Dict[str, Any]]]:
    candidate = text.strip()
    if not candidate:
        return None
    payload = None
    try:
        payload = json.loads(candidate)
    except Exception:
        match = re.search(r"\{.*\}", candidate, flags=re.DOTALL)
        if match:
            try:
                payload = json.loads(match.group(0))
            except Exception:
                payload = None
    if not isinstance(payload, dict):
        return None
    ideas = payload.get("ideas")
    if not isinstance(ideas, list):
        return None
    out = []
    for idea in ideas:
        if isinstance(idea, dict):
            out.append({k: clean_text(v) if not isinstance(v, list) else [clean_text(x) for x in v] for k, v in idea.items()})
    return out or None


def generate_text(bundle: GeneratorBundle, prompt: str, seed: int) -> str:
    if bundle.mode != "transformer" or bundle.model is None or bundle.tokenizer is None or torch is None:
        return ""
    try:
        random.seed(seed)
        if np is not None:
            np.random.seed(seed)
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        tokenizer = bundle.tokenizer
        model = bundle.model
        messages = [{"role": "user", "content": prompt}]
        if hasattr(tokenizer, "apply_chat_template"):
            input_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        else:
            input_text = prompt
        inputs = tokenizer(input_text, return_tensors="pt", truncation=True, max_length=2048)
        inputs = {k: v.to(bundle.device) for k, v in inputs.items()}
        output_ids = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            do_sample=True,
            temperature=0.7,
            top_p=0.9,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.pad_token_id,
        )
        generated = output_ids[0][inputs["input_ids"].shape[1] :]
        return tokenizer.decode(generated, skip_special_tokens=True).strip()
    except Exception:
        return ""


def deterministic_idea_templates(
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    failures: Sequence[Dict[str, Any]],
    mechanisms: Sequence[str],
    num_ideas: int,
) -> List[Dict[str, Any]]:
    topic = problem_topic(problem)
    lit_titles = [clean_text(x.get("title")) for x in literature[:3] if clean_text(x.get("title"))]
    failure_titles = [clean_text(x.get("title")) for x in failures[:3] if clean_text(x.get("title"))]
    evidence_lit = "; ".join(lit_titles) if lit_titles else "retrieved literature"
    evidence_fail = "; ".join(failure_titles) if failure_titles else "retrieved failures"
    default_mechs = list(mechanisms) or list(TOPIC_MECHANISM_PRIOR.get(topic.lower(), [])) or ["evaluation_mismatch", "optimization_instability", "distribution_shift"]
    idea_bank = [
        {
            "prefix": "Mechanism-Gated Benchmarking",
            "proposal": "train a small mechanism router that allocates examples to specialized sub-policies and audit the routed errors with targeted stress tests",
            "evaluation": "compare routed versus monolithic baselines on held-out topic slices, calibration, and worst-group error",
        },
        {
            "prefix": "Salvage-Augmented Training",
            "proposal": "convert retrieved failures into structured hard negatives and counterfactual training edits, then fine-tune with a consistency regularizer",
            "evaluation": "measure failure recurrence, robustness under perturbations, and retained in-domain accuracy",
        },
        {
            "prefix": "Mechanism-Stratified Retrieval",
            "proposal": "retrieve evidence and demonstrations conditioned on predicted mechanism labels instead of global similarity alone",
            "evaluation": "report retrieval precision, downstream task quality, and mechanism consistency across test cases",
        },
        {
            "prefix": "Failure-Aware Self-Verification",
            "proposal": "add a verifier that checks outputs against the dominant failure mechanisms before committing a final prediction",
            "evaluation": "track abstention quality, corrected-error rate, and cost-adjusted utility",
        },
        {
            "prefix": "Cross-Topic Stress Transfer",
            "proposal": "transfer interventions from adjacent topics with the same mechanism and benchmark whether they generalize to this held-out problem",
            "evaluation": "measure subgroup gains, robustness transfer, and any reversal on nominal metrics",
        },
    ]
    ideas: List[Dict[str, Any]] = []
    for idx in range(num_ideas):
        bank = idea_bank[idx % len(idea_bank)]
        mechanism = default_mechs[idx % len(default_mechs)]
        ideas.append(
            {
                "title": f"{bank['prefix']} for {topic.title()} via {mechanism.replace('_', ' ')} controls",
                "summary": f"Use {mechanism.replace('_', ' ')} as the organizing failure mechanism for a new {topic} intervention.",
                "mechanism_target": mechanism,
                "retrieval_rationale": f"Motivated by literature such as {evidence_lit} and failure evidence including {evidence_fail}.",
                "proposal": bank["proposal"],
                "evaluation": bank["evaluation"],
                "salvage_direction": f"Explicitly target {mechanism.replace('_', ' ')} so the new method avoids repeating the retrieved failure patterns.",
            }
        )
    return ideas


def generate_ideas(
    generator: GeneratorBundle,
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    failures: Sequence[Dict[str, Any]],
    mechanisms: Sequence[str],
    condition_name: str,
    num_ideas: int,
    seed: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    prompt = build_prompt(problem, literature, failures, condition_name, mechanisms, num_ideas)
    raw_text = generate_text(generator, prompt, seed=seed) if generator.mode == "transformer" else ""
    parsed = parse_generated_ideas(raw_text)
    fallback_used = False
    if not parsed:
        parsed = deterministic_idea_templates(problem, literature, failures, mechanisms, num_ideas)
        fallback_used = True
    parsed = parsed[:num_ideas]
    while len(parsed) < num_ideas:
        parsed.extend(deterministic_idea_templates(problem, literature, failures, mechanisms, num_ideas - len(parsed)))
        fallback_used = True
        parsed = parsed[:num_ideas]
    meta = {
        "prompt_chars": len(prompt),
        "raw_generation_chars": len(raw_text),
        "fallback_used": fallback_used,
        "generator_mode": generator.mode,
    }
    return parsed, meta


def mean(values: Sequence[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def maybe_build_research_seed(metrics: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    conditions = metrics.get("conditions", {})
    mech_cov = float(conditions.get("mechanism_filtered", {}).get("coverage_rate", 0.0) or 0.0)
    un_cov = float(conditions.get("unstructured_failures", {}).get("coverage_rate", 0.0) or 0.0)
    mech_consistency = float(conditions.get("mechanism_filtered", {}).get("avg_mechanism_consistency", 0.0) or 0.0)
    un_consistency = float(conditions.get("unstructured_failures", {}).get("avg_mechanism_consistency", 0.0) or 0.0)
    if un_consistency - mech_consistency > 0.15 and un_cov >= mech_cov:
        return {
            "title": "Unstructured failure retrieval outperformed mechanism filtering on mechanism consistency",
            "summary": "The intended mechanism-filtered condition underperformed a simpler unstructured retrieval baseline, suggesting that current mechanism labels or routing heuristics may be noisier than direct semantic matching.",
            "seed_type": "contradiction",
            "trigger": {
                "mechanism_filtered_consistency": mech_consistency,
                "unstructured_consistency": un_consistency,
                "mechanism_filtered_coverage": mech_cov,
                "unstructured_coverage": un_cov,
            },
            "follow_up_questions": [
                "Are the mechanism labels too coarse relative to the true failure taxonomy?",
                "Would multi-label or hierarchical mechanisms recover the lost retrieval precision?",
                "Does mechanism filtering help only for certain topics while hurting others overall?",
            ],
            "tags": ["retrieval", "mechanisms", "ablation", "negative-result"],
            "confidence": 0.66,
            "evidence_paths": ["results.json", "retrieval_traces.jsonl"],
        }
    if mech_cov < 0.95:
        return {
            "title": "Mechanism-filtered retrieval coverage broke on the held-out benchmark",
            "summary": "The mechanism-filtered pipeline failed to produce sufficient retrieval support for a non-trivial fraction of test cases, indicating that the mechanism routing stage remains a bottleneck.",
            "seed_type": "broken_assumption",
            "trigger": {
                "mechanism_filtered_coverage": mech_cov,
                "expected_minimum_coverage": 0.95,
            },
            "follow_up_questions": [
                "Which topics most often receive empty or weak mechanism-filtered matches?",
                "Would softer routing or wider mechanism candidate sets restore coverage?",
                "How much of the failure is due to sparse artifacts versus poor mechanism inference?",
            ],
            "tags": ["coverage", "retrieval", "mechanism-routing"],
            "confidence": 0.78,
            "evidence_paths": ["results.json", "retrieval_traces.jsonl"],
        }
    return None


def main() -> int:
    start_time = time.time()
    status = "ok"
    error_message = None
    research_seed = None
    try:
        random.seed(DEFAULT_SEED)
        if np is not None:
            np.random.seed(DEFAULT_SEED)
        if torch is not None:
            torch.manual_seed(DEFAULT_SEED)
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(DEFAULT_SEED)

        inputs = resolve_inputs()
        if inputs["problems"] is None:
            raise FileNotFoundError("Could not locate problems.jsonl")
        if inputs["failures_raw"] is None and inputs["failures_structured"] is None:
            raise FileNotFoundError("Could not locate any failure artifacts")

        safe_print("Loading artifacts...")
        problems = load_jsonl(inputs["problems"])
        split_manifest = maybe_load_json(inputs["split_manifest"])
        failures_structured = maybe_load_jsonl(inputs["failures_structured"])
        failures_raw = maybe_load_jsonl(inputs["failures_raw"])
        retrieval_metadata = maybe_load_json(inputs["retrieval_corpus_metadata"])
        predicted_mechanisms_rows = maybe_load_jsonl(inputs["predicted_mechanisms"])

        problems_schema = schema_summary(problems[: min(len(problems), 50)])
        failures_schema = schema_summary((failures_structured or failures_raw)[: min(max(len(failures_structured), len(failures_raw)), 50)])
        predicted_schema = schema_summary(predicted_mechanisms_rows[: min(len(predicted_mechanisms_rows), 50)])

        test_problems = select_test_problems(problems, split_manifest)
        literature_corpus = build_literature_corpus(problems, retrieval_metadata)
        failure_pool = make_failure_pool(failures_structured, failures_raw, problems, split_manifest)

        task04_results = maybe_load_json(inputs["task04_results"])
        generator_defaults = task04_results.get("generator", {}) if isinstance(task04_results, dict) else {}
        preferred_model = clean_text(generator_defaults.get("model_name"))
        model_candidates = [preferred_model] if preferred_model else []
        for model_name in MODEL_CANDIDATES:
            if model_name and model_name not in model_candidates:
                model_candidates.append(model_name)

        safe_print(f"Loaded {len(problems)} problems, {len(test_problems)} test problems, {len(failure_pool)} failure candidates.")
        safe_print("Preparing classifier and generator...")
        classifier = load_classifier_bundle(inputs["classifier_checkpoint"])
        generator = load_generator_bundle(model_candidates)

        rows_main: List[Dict[str, Any]] = []
        rows_rule: List[Dict[str, Any]] = []
        rows_unstructured: List[Dict[str, Any]] = []
        trace_rows: List[Dict[str, Any]] = []

        condition_stats: Dict[str, Dict[str, List[float]]] = {
            "mechanism_filtered": defaultdict(list),
            "rule_filtered": defaultdict(list),
            "unstructured_failures": defaultdict(list),
        }
        condition_counts: Dict[str, int] = {key: 0 for key in condition_stats}
        fallback_generation_count = 0

        for idx, problem in enumerate(test_problems, start=1):
            pid = problem_id_of(problem, idx - 1)
            safe_print(f"[{idx}/{len(test_problems)}] {pid}")
            literature = retrieve_literature(problem, literature_corpus, DEFAULT_TOP_LITERATURE)
            predicted_mechanisms, classifier_scores, classifier_source = predict_mechanisms_classifier(classifier, problem, literature, top_k=3)
            mech_failures = retrieve_failures_mechanism_filtered(problem, failure_pool, predicted_mechanisms, DEFAULT_TOP_FAILURES)
            rule_mechanisms, rule_scores, rule_failures = retrieve_failures_rule_filtered(problem, failure_pool, DEFAULT_TOP_FAILURES)
            unstructured_failures = retrieve_failures_unstructured(problem, failure_pool, DEFAULT_TOP_FAILURES)

            cond_specs = [
                ("mechanism_filtered", predicted_mechanisms, mech_failures, rows_main, OUTPUT_MAIN),
                ("rule_filtered", rule_mechanisms, rule_failures, rows_rule, OUTPUT_RULE),
                ("unstructured_failures", predicted_mechanisms, unstructured_failures, rows_unstructured, OUTPUT_UNSTRUCTURED),
            ]

            generated_payloads: Dict[str, Dict[str, Any]] = {}
            for cond_name, cond_mechanisms, cond_failures, sink, _ in cond_specs:
                ideas, gen_meta = generate_ideas(
                    generator=generator,
                    problem=problem,
                    literature=literature,
                    failures=cond_failures,
                    mechanisms=cond_mechanisms,
                    condition_name=cond_name,
                    num_ideas=DEFAULT_NUM_IDEAS,
                    seed=DEFAULT_SEED + idx * 17 + len(sink),
                )
                if gen_meta["fallback_used"]:
                    fallback_generation_count += 1
                row = {
                    "problem_id": pid,
                    "topic": problem_topic(problem),
                    "condition": cond_name,
                    "predicted_mechanisms": list(cond_mechanisms),
                    "classifier_source": classifier_source,
                    "title": clean_text(problem.get("title")),
                    "abstract": clean_text(problem.get("abstract")),
                    "retrieved_failures": [
                        {
                            "failure_id": clean_text(x.get("failure_id")),
                            "title": clean_text(x.get("title")),
                            "topic": clean_text(x.get("topic")),
                            "mechanisms": x.get("mechanisms", []),
                            "retrieval_score": float(x.get("retrieval_score", 0.0) or 0.0),
                            "embedding_score": float(x.get("embedding_score", 0.0) or 0.0),
                            "mechanism_overlap": int(x.get("mechanism_overlap", 0) or 0),
                            "source_url": clean_text(x.get("source_url")),
                        }
                        for x in cond_failures
                    ],
                    "literature_context": [
                        {
                            "doc_id": clean_text(x.get("doc_id")),
                            "title": clean_text(x.get("title")),
                            "retrieval_score": float(x.get("retrieval_score", 0.0) or 0.0),
                        }
                        for x in literature
                    ],
                    "ideas": ideas,
                    "generation_meta": gen_meta,
                }
                sink.append(row)
                generated_payloads[cond_name] = row
                condition_counts[cond_name] += 1 if ideas else 0

                overlaps = [int(x.get("mechanism_overlap", 0) or 0) for x in cond_failures if isinstance(x.get("mechanism_overlap", 0), (int, float))]
                condition_stats[cond_name]["num_retrieved"].append(float(len(cond_failures)))
                condition_stats[cond_name]["avg_retrieval_score"].append(mean([float(x.get("retrieval_score", 0.0) or 0.0) for x in cond_failures]))
                condition_stats[cond_name]["avg_embedding_score"].append(mean([float(x.get("embedding_score", 0.0) or 0.0) for x in cond_failures]))
                condition_stats[cond_name]["avg_mechanism_consistency"].append(mean([1.0 if x > 0 else 0.0 for x in overlaps]) if overlaps else 0.0)
                condition_stats[cond_name]["coverage"].append(1.0 if ideas else 0.0)

            trace_rows.append(
                {
                    "problem_id": pid,
                    "topic": problem_topic(problem),
                    "title": clean_text(problem.get("title")),
                    "predicted_mechanisms_classifier": predicted_mechanisms,
                    "predicted_mechanisms_rule": rule_mechanisms,
                    "classifier_source": classifier_source,
                    "classifier_scores": classifier_scores,
                    "rule_scores": rule_scores,
                    "literature": generated_payloads["mechanism_filtered"]["literature_context"],
                    "retrievals": {
                        "mechanism_filtered": generated_payloads["mechanism_filtered"]["retrieved_failures"],
                        "rule_filtered": generated_payloads["rule_filtered"]["retrieved_failures"],
                        "unstructured_failures": generated_payloads["unstructured_failures"]["retrieved_failures"],
                    },
                }
            )

        write_jsonl(OUTPUT_MAIN, rows_main)
        write_jsonl(OUTPUT_RULE, rows_rule)
        write_jsonl(OUTPUT_UNSTRUCTURED, rows_unstructured)
        write_jsonl(OUTPUT_TRACES, trace_rows)

        results_conditions = {}
        for cond_name, stats in condition_stats.items():
            results_conditions[cond_name] = {
                "rows": len(rows_main if cond_name == "mechanism_filtered" else rows_rule if cond_name == "rule_filtered" else rows_unstructured),
                "coverage_count": condition_counts[cond_name],
                "coverage_rate": float(condition_counts[cond_name] / max(1, len(test_problems))),
                "avg_num_retrieved": mean(stats["num_retrieved"]),
                "avg_retrieval_score": mean(stats["avg_retrieval_score"]),
                "avg_embedding_score": mean(stats["avg_embedding_score"]),
                "avg_mechanism_consistency": mean(stats["avg_mechanism_consistency"]),
            }

        metrics = {
            "num_test_problems": len(test_problems),
            "num_failure_candidates": len(failure_pool),
            "ideas_per_problem_per_condition": DEFAULT_NUM_IDEAS,
            "total_ideas_generated": len(test_problems) * DEFAULT_NUM_IDEAS * 3,
            "fallback_generation_calls": fallback_generation_count,
            "generator_mode": generator.mode,
            "conditions": results_conditions,
            "success_criteria_met": all(
                float(results_conditions[name]["coverage_rate"]) >= 0.95 for name in results_conditions
            ),
        }

        research_seed = maybe_build_research_seed(metrics)

        results = {
            "status": status,
            "task": "mechanism-filtered generation and ablations",
            "project_root": str(PROJECT_ROOT),
            "resolved_paths": {k: str(v) if v else None for k, v in inputs.items()},
            "input_counts": {
                "problems_total": len(problems),
                "problems_test": len(test_problems),
                "failures_structured": len(failures_structured),
                "failures_raw": len(failures_raw),
                "failure_pool": len(failure_pool),
                "literature_corpus": len(literature_corpus),
                "predicted_mechanisms_rows": len(predicted_mechanisms_rows),
            },
            "schemas": {
                "problems": problems_schema,
                "failures": failures_schema,
                "predicted_mechanisms": predicted_schema,
            },
            "classifier": {
                "mode": classifier.mode,
                "checkpoint_path": classifier.checkpoint_path,
                "model_name": classifier.model_name,
            },
            "generator": {
                "model_name": generator.model_name,
                "backend": generator.backend,
                "mode": generator.mode,
                "device": generator.device,
                "quantization": generator.quantization,
                "preferred_from_task04": preferred_model or None,
                "generation_settings": {
                    "max_new_tokens": MAX_NEW_TOKENS,
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "num_ideas_per_problem": DEFAULT_NUM_IDEAS,
                },
            },
            "outputs": {
                "ideas_mech_filtered": OUTPUT_MAIN.name,
                "ideas_ablation_rule_filtered": OUTPUT_RULE.name,
                "ideas_ablation_unstructured_failures": OUTPUT_UNSTRUCTURED.name,
                "retrieval_traces": OUTPUT_TRACES.name,
            },
            "metrics": metrics,
            "package_versions": {
                "numpy": detect_package_version("numpy"),
                "pandas": detect_package_version("pandas"),
                "scikit-learn": detect_package_version("scikit-learn"),
                "torch": detect_package_version("torch"),
                "transformers": detect_package_version("transformers"),
                "datasets": detect_package_version("datasets"),
                "accelerate": detect_package_version("accelerate"),
                "peft": detect_package_version("peft"),
            },
            "elapsed_seconds": round(time.time() - start_time, 3),
        }
        if research_seed:
            results["research_seed"] = research_seed

        write_json(OUTPUT_RESULTS, results)
        if research_seed:
            write_json(OUTPUT_RESEARCH_SEED, research_seed)
            if OUTPUT_RESEARCH_SEEDS.exists():
                OUTPUT_RESEARCH_SEEDS.unlink()
        else:
            if OUTPUT_RESEARCH_SEED.exists():
                OUTPUT_RESEARCH_SEED.unlink()
            if OUTPUT_RESEARCH_SEEDS.exists():
                OUTPUT_RESEARCH_SEEDS.unlink()

        safe_print("Completed.")
        return 0
    except Exception as exc:
        status = "error"
        error_message = f"{type(exc).__name__}: {exc}"
        results = {
            "status": status,
            "project_root": str(PROJECT_ROOT),
            "error": error_message,
            "traceback": traceback.format_exc(),
            "elapsed_seconds": round(time.time() - start_time, 3),
        }
        write_json(OUTPUT_RESULTS, results)
        safe_print(error_message)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())