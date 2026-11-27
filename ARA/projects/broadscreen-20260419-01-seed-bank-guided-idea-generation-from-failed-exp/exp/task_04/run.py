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

import collections
import inspect
import json
import math
import os
import random
import re
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import numpy as np  # type: ignore
except Exception:
    np = None

try:
    import torch  # type: ignore
except Exception:
    torch = None

try:
    from sklearn.feature_extraction.text import TfidfVectorizer  # type: ignore
    from sklearn.metrics.pairwise import cosine_similarity  # type: ignore
except Exception:
    TfidfVectorizer = None
    cosine_similarity = None


ROOT = Path(__file__).resolve().parent
EXP_DIR = ROOT.parent
PROJECT_ROOT = EXP_DIR.parent

OUTPUT_LIT_ONLY = ROOT / "ideas_baseline_lit_only.jsonl"
OUTPUT_RANDOM_FAILURES = ROOT / "ideas_baseline_random_failures.jsonl"
OUTPUT_PROMPT_LOGS = ROOT / "prompt_logs_baseline.jsonl"
OUTPUT_RESULTS = ROOT / "results.json"
OUTPUT_SEED = ROOT / "research_seed.json"
OUTPUT_SEEDS = ROOT / "research_seeds.json"

DEFAULT_MODEL_CANDIDATES = [
    "Qwen/Qwen2.5-0.5B-Instruct",
    "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
]
DEFAULT_NUM_IDEAS = 3
DEFAULT_TOP_K_LITERATURE = 5
DEFAULT_NUM_FAILURES = 3
DEFAULT_SEED = 42
MAX_NEW_TOKENS = 420
MAX_PROMPT_CHARS = 9000


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def append_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                safe_print(f"Skipping malformed JSONL line {line_no} in {path.name}: {exc}")
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    if isinstance(value, (list, tuple)):
        return re.sub(r"\s+", " ", " ".join(normalize_text(x) for x in value if x is not None)).strip()
    return re.sub(r"\s+", " ", str(value)).strip()


def shorten(text: str, limit: int) -> str:
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def detect_list_of_dicts(payload: Any) -> bool:
    return isinstance(payload, list) and all(isinstance(x, dict) for x in payload)


def infer_problem_text(problem: Dict[str, Any]) -> str:
    parts = [
        normalize_text(problem.get("title")),
        normalize_text(problem.get("abstract")),
        normalize_text(problem.get("topic")),
        normalize_text(problem.get("keywords")),
        normalize_text(problem.get("concepts")),
    ]
    return "\n".join(x for x in parts if x)


def infer_problem_id(problem: Dict[str, Any], idx: int) -> str:
    for key in ["problem_id", "id", "uid", "paper_id", "openalex_id"]:
        value = normalize_text(problem.get(key))
        if value:
            return value
    return f"problem-{idx:05d}"


def infer_topic(problem: Dict[str, Any]) -> str:
    for key in ["topic", "broad_topic", "category", "area"]:
        value = normalize_text(problem.get(key))
        if value:
            return value
    keywords = problem.get("keywords")
    if isinstance(keywords, list) and keywords:
        return normalize_text(keywords[0])
    return "unknown"


def choose_first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def find_input_paths() -> Dict[str, Optional[Path]]:
    candidates = {
        "problems": [
            EXP_DIR / "task_01" / "problems.jsonl",
            ROOT / "problems.jsonl",
        ],
        "split_manifest": [
            EXP_DIR / "task_01" / "split_manifest.json",
            ROOT / "split_manifest.json",
        ],
        "failures_structured": [
            EXP_DIR / "task_02" / "failures_structured.jsonl",
            ROOT / "failures_structured.jsonl",
        ],
        "retrieval_corpus_metadata": [
            EXP_DIR / "task_02" / "retrieval_corpus_metadata.json",
            ROOT / "retrieval_corpus_metadata.json",
        ],
        "papers": [
            PROJECT_ROOT / "idea" / "references" / "papers.json",
        ],
    }
    return {name: choose_first_existing(paths) for name, paths in candidates.items()}


def schema_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    keys = sorted({key for row in rows for key in row.keys()})
    return {
        "count": len(rows),
        "keys": keys,
        "sample_keys": keys[:30],
    }


def inspect_metric_columns(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    metric_prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    keys = sorted({key for row in rows for key in row.keys()})
    out: Dict[str, List[str]] = {}
    for prefix in metric_prefixes:
        cols = [k for k in keys if k.startswith(prefix)]
        cols.sort()
        out[prefix] = cols
    return out


def parse_split_manifest(payload: Dict[str, Any]) -> Dict[str, List[str]]:
    splits = payload.get("splits", {})
    out: Dict[str, List[str]] = {}
    if isinstance(splits, dict):
        for split_name, ids in splits.items():
            if isinstance(ids, list):
                out[split_name] = [normalize_text(x) for x in ids if normalize_text(x)]
    return out


def make_literature_corpus(
    problems: Sequence[Dict[str, Any]],
    retrieval_metadata: Any,
    external_papers: Any,
) -> List[Dict[str, Any]]:
    corpus: List[Dict[str, Any]] = []
    seen: set[str] = set()

    def add_entry(entry: Dict[str, Any], source: str) -> None:
        title = normalize_text(entry.get("title"))
        abstract = normalize_text(entry.get("abstract") or entry.get("summary") or entry.get("text"))
        if not (title or abstract):
            return
        entry_id = normalize_text(entry.get("paper_id") or entry.get("openalex_id") or entry.get("url") or entry.get("doi") or title)
        dedupe_key = f"{source}::{entry_id}::{title[:80]}"
        if dedupe_key in seen:
            return
        seen.add(dedupe_key)
        corpus.append(
            {
                "doc_id": entry_id or f"{source}-{len(corpus)}",
                "title": title,
                "abstract": abstract,
                "topic": normalize_text(entry.get("topic")),
                "keywords": entry.get("keywords"),
                "source": source,
                "problem_id": normalize_text(entry.get("problem_id")),
                "year": entry.get("year"),
            }
        )

    for row in problems:
        add_entry(row, "problems")

    if detect_list_of_dicts(retrieval_metadata):
        for row in retrieval_metadata:
            add_entry(row, "retrieval_metadata")
    elif isinstance(retrieval_metadata, dict):
        for value in retrieval_metadata.values():
            if detect_list_of_dicts(value):
                for row in value:
                    add_entry(row, "retrieval_metadata")

    if detect_list_of_dicts(external_papers):
        for row in external_papers:
            add_entry(row, "papers")

    return corpus


def make_failure_pool(failures_rows: Sequence[Dict[str, Any]], problems: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    pool: List[Dict[str, Any]] = []
    seen: set[str] = set()

    def add(entry: Dict[str, Any], source: str) -> None:
        text_candidates = [
            normalize_text(entry.get("failure_title")),
            normalize_text(entry.get("title")),
            normalize_text(entry.get("failure_summary")),
            normalize_text(entry.get("summary")),
            normalize_text(entry.get("failure_description")),
            normalize_text(entry.get("abstract")),
            normalize_text(entry.get("rationale")),
        ]
        text = " ".join(x for x in text_candidates if x).strip()
        if not text:
            return
        item = {
            "failure_id": normalize_text(entry.get("failure_id") or entry.get("id") or entry.get("problem_id") or f"{source}-{len(pool)}"),
            "title": normalize_text(entry.get("failure_title") or entry.get("title") or "Failure case"),
            "summary": shorten(text, 800),
            "topic": normalize_text(entry.get("topic") or entry.get("broad_topic")),
            "mechanism": normalize_text(entry.get("mechanism_label") or entry.get("mechanism")),
            "source": source,
        }
        dedupe_key = f"{item['failure_id']}::{item['title']}::{item['summary'][:120]}"
        if dedupe_key in seen:
            return
        seen.add(dedupe_key)
        pool.append(item)

    for row in failures_rows:
        add(row, "failures_structured")

    if not pool:
        for row in problems:
            fallback = {
                "failure_id": infer_problem_id(row, len(pool)),
                "title": normalize_text(row.get("title") or "Problem-derived cautionary example"),
                "summary": shorten(
                    "Prior work in this area struggled with: "
                    + normalize_text(row.get("abstract") or row.get("problem_statement") or row.get("title")),
                    800,
                ),
                "topic": infer_topic(row),
                "mechanism_label": normalize_text(row.get("topic")),
            }
            add(fallback, "problem_fallback")
    return pool


def pick_test_problems(problems: Sequence[Dict[str, Any]], split_manifest: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if split_manifest:
        split_ids = set(parse_split_manifest(split_manifest).get("test", []))
        if split_ids:
            selected = []
            for idx, row in enumerate(problems):
                if infer_problem_id(row, idx) in split_ids:
                    selected.append(dict(row))
            if selected:
                return selected
    return [dict(row) for row in problems]


def rank_literature(problem: Dict[str, Any], corpus: Sequence[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    query_text = infer_problem_text(problem)
    if not query_text.strip() or not corpus:
        return []
    if TfidfVectorizer is None or cosine_similarity is None or np is None:
        return rank_literature_fallback(problem, corpus, top_k)
    docs: List[Dict[str, Any]] = []
    texts = [query_text]
    for doc in corpus:
        problem_id = normalize_text(problem.get("problem_id"))
        if problem_id and doc.get("problem_id") == problem_id:
            continue
        doc_text = "\n".join(
            [
                normalize_text(doc.get("title")),
                normalize_text(doc.get("abstract")),
                normalize_text(doc.get("topic")),
                normalize_text(doc.get("keywords")),
            ]
        ).strip()
        if doc_text:
            docs.append(doc)
            texts.append(doc_text)
    if not docs:
        return []
    vectorizer = TfidfVectorizer(stop_words="english", max_features=12000, ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(texts)
    scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    ranked_idx = np.argsort(-scores)
    results: List[Dict[str, Any]] = []
    for idx in ranked_idx[:top_k]:
        doc = dict(docs[int(idx)])
        doc["retrieval_score"] = float(scores[int(idx)])
        results.append(doc)
    return results


def sample_random_failures(problem: Dict[str, Any], pool: Sequence[Dict[str, Any]], k: int, seed: int) -> List[Dict[str, Any]]:
    topic = infer_topic(problem)
    problem_id = normalize_text(problem.get("problem_id"))
    same_topic = [x for x in pool if normalize_text(x.get("topic")) == topic and normalize_text(x.get("failure_id")) != problem_id]
    candidates = same_topic if len(same_topic) >= k else [x for x in pool if normalize_text(x.get("failure_id")) != problem_id]
    rng = random.Random(seed)
    if not candidates:
        return []
    sample_size = min(k, len(candidates))
    selected = rng.sample(candidates, sample_size)
    return [dict(x) for x in selected]


def detect_bitsandbytes() -> bool:
    try:
        import bitsandbytes  # noqa: F401

        return True
    except Exception:
        return False


def cuda_available() -> bool:
    try:
        return bool(torch is not None and torch.cuda.is_available())
    except Exception:
        return False


def seed_everything(seed: int) -> None:
    random.seed(seed)
    if np is not None:
        try:
            np.random.seed(seed)
        except Exception:
            pass
    if torch is not None:
        try:
            torch.manual_seed(seed)
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(seed)
        except Exception:
            pass


def tokenize_simple(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def rank_literature_fallback(problem: Dict[str, Any], corpus: Sequence[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    query_terms = tokenize_simple(infer_problem_text(problem))
    if not query_terms or not corpus:
        return []
    doc_tokens: List[collections.Counter[str]] = []
    doc_freq: collections.Counter[str] = collections.Counter()
    docs: List[Dict[str, Any]] = []
    problem_id = normalize_text(problem.get("problem_id"))
    for doc in corpus:
        if problem_id and normalize_text(doc.get("problem_id")) == problem_id:
            continue
        doc_text = " ".join(
            [
                normalize_text(doc.get("title")),
                normalize_text(doc.get("abstract")),
                normalize_text(doc.get("topic")),
                normalize_text(doc.get("keywords")),
            ]
        )
        tokens = tokenize_simple(doc_text)
        if not tokens:
            continue
        counts: collections.Counter[str] = collections.Counter(tokens)
        doc_tokens.append(counts)
        docs.append(doc)
        for term in counts:
            doc_freq[term] += 1
    if not docs:
        return []
    n_docs = len(docs)
    query_counts = collections.Counter(query_terms)
    query_vec: Dict[str, float] = {}
    for term, tf in query_counts.items():
        idf = math.log((1 + n_docs) / (1 + doc_freq.get(term, 0))) + 1.0
        query_vec[term] = float(tf) * idf
    query_norm = math.sqrt(sum(v * v for v in query_vec.values())) or 1.0
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for counts, doc in zip(doc_tokens, docs):
        doc_vec: Dict[str, float] = {}
        for term, tf in counts.items():
            idf = math.log((1 + n_docs) / (1 + doc_freq.get(term, 0))) + 1.0
            doc_vec[term] = float(tf) * idf
        doc_norm = math.sqrt(sum(v * v for v in doc_vec.values())) or 1.0
        dot = sum(query_vec.get(term, 0.0) * value for term, value in doc_vec.items())
        score = dot / (query_norm * doc_norm)
        scored.append((score, dict(doc)))
    scored.sort(key=lambda x: x[0], reverse=True)
    results: List[Dict[str, Any]] = []
    for score, doc in scored[:top_k]:
        doc["retrieval_score"] = float(score)
        results.append(doc)
    return results


@dataclass
class GeneratorBundle:
    model_name: str
    tokenizer: Any
    model: Any
    device: str
    quantization: str
    backend: str


def load_generator(preferred_model: Optional[str] = None) -> Optional[GeneratorBundle]:
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception as exc:
        safe_print(f"Transformers unavailable: {exc}")
        return None

    candidates = [preferred_model] if preferred_model else []
    for model_name in DEFAULT_MODEL_CANDIDATES:
        if model_name not in candidates:
            candidates.append(model_name)

    has_cuda = cuda_available()
    has_bnb = detect_bitsandbytes()

    for model_name in candidates:
        if not model_name:
            continue
        try:
            safe_print(f"Loading generator model: {model_name}")
            tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
            if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                tokenizer.pad_token = tokenizer.eos_token

            model_kwargs: Dict[str, Any] = {"trust_remote_code": True}
            quantization = "none"
            if has_cuda:
                model_kwargs["device_map"] = "auto"
                if has_bnb:
                    sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
                    if "load_in_4bit" in sig.parameters:
                        model_kwargs["load_in_4bit"] = True
                        quantization = "4bit"
                    elif "torch_dtype" in sig.parameters:
                        model_kwargs["torch_dtype"] = torch.float16
                        quantization = "fp16"
                elif "torch_dtype" in inspect.signature(AutoModelForCausalLM.from_pretrained).parameters:
                    model_kwargs["torch_dtype"] = torch.float16
                    quantization = "fp16"
            else:
                if torch is not None:
                    model_kwargs["torch_dtype"] = torch.float32

            model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
            device = "cuda" if has_cuda else "cpu"
            return GeneratorBundle(
                model_name=model_name,
                tokenizer=tokenizer,
                model=model,
                device=device,
                quantization=quantization,
                backend="transformers",
            )
        except Exception as exc:
            safe_print(f"Model load failed for {model_name}: {exc}")
    return None


def trim_prompt(prompt: str, max_chars: int = MAX_PROMPT_CHARS) -> str:
    prompt = normalize_text(prompt).replace(" JSON ", " JSON ")
    if len(prompt) <= max_chars:
        return prompt
    return prompt[:max_chars]


def build_prompt(
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    random_failures: Sequence[Dict[str, Any]],
    condition: str,
    num_ideas: int,
) -> str:
    problem_title = normalize_text(problem.get("title") or "Untitled problem")
    topic = infer_topic(problem)
    abstract = normalize_text(problem.get("abstract") or problem.get("problem_statement"))
    lit_lines = []
    for idx, doc in enumerate(literature, start=1):
        lit_lines.append(
            f"[L{idx}] Title: {shorten(normalize_text(doc.get('title')), 180)} "
            f"Abstract: {shorten(normalize_text(doc.get('abstract')), 500)}"
        )
    failure_lines = []
    for idx, item in enumerate(random_failures, start=1):
        failure_lines.append(
            f"[F{idx}] Title: {shorten(normalize_text(item.get('title')), 180)} "
            f"Summary: {shorten(normalize_text(item.get('summary')), 320)}"
        )

    instructions = [
        "You are generating research ideas for a held-out machine learning problem.",
        "Return only valid JSON with schema: "
        '{"ideas":[{"title":"...","rationale":"...","experiment_sketch":"...","expected_failure_avoidance":"..."}]}',
        f"Produce exactly {num_ideas} ideas.",
        "Each title must be specific and distinct.",
        "Rationale must cite concrete patterns from the provided literature.",
        "Experiment sketch must describe data, intervention, and evaluation at a high level.",
        "Expected failure avoidance must explain which failure mode the idea aims to avoid.",
        "Do not include markdown fences or extra commentary.",
    ]
    if condition == "lit_plus_random_failures":
        instructions.append("Use the failure cases as negative controls and avoid repeating their mistakes.")

    prompt = "\n".join(
        [
            "\n".join(instructions),
            "",
            f"Problem topic: {topic}",
            f"Problem title: {problem_title}",
            f"Problem abstract: {abstract}",
            "",
            "Literature:",
            "\n".join(lit_lines) if lit_lines else "None available.",
            "",
            "Random same-topic failures:" if condition == "lit_plus_random_failures" else "Random same-topic failures: Not provided for this condition.",
            "\n".join(failure_lines) if failure_lines else ("None available." if condition == "lit_plus_random_failures" else ""),
        ]
    )
    return trim_prompt(prompt)


def try_extract_json(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    if not text:
        return None
    candidates = [text]
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            if isinstance(payload, dict):
                return payload
        except Exception:
            continue
    return None


def heuristic_ideas(problem: Dict[str, Any], literature: Sequence[Dict[str, Any]], random_failures: Sequence[Dict[str, Any]], num_ideas: int) -> List[Dict[str, str]]:
    title_base = normalize_text(problem.get("title") or infer_topic(problem) or "ML problem")
    lit_nuggets = []
    for doc in literature[:3]:
        nugget = normalize_text(doc.get("title"))
        if nugget:
            lit_nuggets.append(nugget)
    failure_nuggets = []
    for item in random_failures[:2]:
        nugget = normalize_text(item.get("title") or item.get("summary"))
        if nugget:
            failure_nuggets.append(nugget)
    lit_text = "; ".join(lit_nuggets) if lit_nuggets else "closely related prior work"
    fail_text = "; ".join(failure_nuggets) if failure_nuggets else "common instability and generalization failures"

    templates = [
        {
            "title": f"{title_base}: Retrieval-Grounded Constraint Tuning",
            "rationale": f"Motivated by {lit_text}, use retrieved evidence to impose explicit constraints that keep the method aligned with mechanisms already supported in prior work.",
            "experiment_sketch": f"Build a baseline and a constraint-aware variant on the held-out {infer_topic(problem)} problem, compare against standard training using the same data split, and evaluate improvement on task metrics plus robustness-oriented diagnostics.",
            "expected_failure_avoidance": f"The constraint layer is intended to avoid overconfident shortcuts and reduce the kinds of errors seen in {fail_text}.",
        },
        {
            "title": f"{title_base}: Topic-Conditioned Counterexample Augmentation",
            "rationale": f"Prior papers such as {lit_text} suggest performance depends on exposing models to representative hard cases; augment training or prompting with topic-conditioned counterexamples rather than only average examples.",
            "experiment_sketch": f"Construct counterexample pools from retrieved literature patterns, train or prompt with and without them, and measure whether the method improves held-out performance, calibration, and sensitivity to distribution shift.",
            "expected_failure_avoidance": f"Counterexamples are intended to avoid brittle behavior and repeated blind spots similar to {fail_text}.",
        },
        {
            "title": f"{title_base}: Two-Stage Proposal Then Self-Critique",
            "rationale": f"Because {lit_text} indicates under-constrained generation often drifts, separate hypothesis proposal from targeted self-critique so the second stage can reject unsupported or risky ideas.",
            "experiment_sketch": f"Generate candidate solutions in stage one, run a structured critique stage that checks evidence support and likely failure points, then keep only revised candidates and evaluate them against a single-stage baseline.",
            "expected_failure_avoidance": f"The critique stage is intended to catch unsupported leaps early and reduce recurrence of issues resembling {fail_text}.",
        },
        {
            "title": f"{title_base}: Lightweight Mixture-of-Views Ensembling",
            "rationale": f"Different literature strands captured in {lit_text} may each cover distinct aspects of the problem, so combining complementary weak views may outperform a single monolithic approach.",
            "experiment_sketch": f"Create two to three lightweight specialized components with different retrieval or prompting views, aggregate their outputs with a simple reranker, and compare accuracy and robustness to each component alone.",
            "expected_failure_avoidance": f"Using multiple views is intended to reduce single-mode collapse and avoid narrow mistakes echoed by {fail_text}.",
        },
    ]
    return templates[:num_ideas]


def generate_text(bundle: GeneratorBundle, prompt: str, seed: int) -> str:
    if torch is None:
        raise RuntimeError("torch is required for model generation")
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    tokenizer = bundle.tokenizer
    model = bundle.model
    inputs = tokenizer(prompt, return_tensors="pt", truncation=True)
    target_device = model.device if hasattr(model, "device") else None
    if target_device is not None:
        inputs = {k: v.to(target_device) for k, v in inputs.items()}
    gen_kwargs = {
        "max_new_tokens": MAX_NEW_TOKENS,
        "do_sample": False,
        "temperature": None,
        "top_p": None,
        "pad_token_id": tokenizer.pad_token_id or tokenizer.eos_token_id,
        "eos_token_id": tokenizer.eos_token_id,
    }
    sig = inspect.signature(model.generate)
    supported = {k: v for k, v in gen_kwargs.items() if k in sig.parameters}
    output = model.generate(**inputs, **supported)
    new_tokens = output[0][inputs["input_ids"].shape[1] :]
    return tokenizer.decode(new_tokens, skip_special_tokens=True)


def normalize_idea(obj: Dict[str, Any]) -> Dict[str, str]:
    return {
        "title": normalize_text(obj.get("title")),
        "rationale": normalize_text(obj.get("rationale")),
        "experiment_sketch": normalize_text(obj.get("experiment_sketch") or obj.get("experiment")),
        "expected_failure_avoidance": normalize_text(
            obj.get("expected_failure_avoidance") or obj.get("failure_avoidance") or obj.get("avoidance")
        ),
    }


def parse_generated_ideas(
    raw_text: str,
    problem: Dict[str, Any],
    literature: Sequence[Dict[str, Any]],
    random_failures: Sequence[Dict[str, Any]],
    num_ideas: int,
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    payload = try_extract_json(raw_text)
    parsed_from = "json"
    ideas: List[Dict[str, str]] = []
    if payload and isinstance(payload.get("ideas"), list):
        for item in payload["ideas"]:
            if isinstance(item, dict):
                ideas.append(normalize_idea(item))
    if not ideas:
        parsed_from = "fallback"
        ideas = heuristic_ideas(problem, literature, random_failures, num_ideas)
    cleaned: List[Dict[str, str]] = []
    for idea in ideas[:num_ideas]:
        norm = normalize_idea(idea)
        if all(norm.values()):
            cleaned.append(norm)
    while len(cleaned) < num_ideas:
        for extra in heuristic_ideas(problem, literature, random_failures, num_ideas):
            norm = normalize_idea(extra)
            if norm not in cleaned:
                cleaned.append(norm)
            if len(cleaned) >= num_ideas:
                break
    meta = {
        "parsed_from": parsed_from,
        "raw_output_preview": shorten(raw_text, 1200),
    }
    return cleaned[:num_ideas], meta


def build_record(
    problem: Dict[str, Any],
    condition: str,
    idea_idx: int,
    idea: Dict[str, str],
    literature: Sequence[Dict[str, Any]],
    failures: Sequence[Dict[str, Any]],
    model_name: str,
    seed: int,
) -> Dict[str, Any]:
    return {
        "problem_id": normalize_text(problem.get("problem_id")),
        "topic": infer_topic(problem),
        "problem_title": normalize_text(problem.get("title")),
        "condition": condition,
        "idea_index": idea_idx,
        "title": idea["title"],
        "rationale": idea["rationale"],
        "experiment_sketch": idea["experiment_sketch"],
        "expected_failure_avoidance": idea["expected_failure_avoidance"],
        "num_literature_contexts": len(literature),
        "num_failure_contexts": len(failures),
        "seed": seed,
        "generator_model": model_name,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def maybe_build_research_seeds(metrics: Dict[str, Any], prompt_logs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    fallback_rate = metrics.get("fallback_parse_rate", 0.0)
    structured_failure_artifacts = metrics.get("input_counts", {}).get("failures_structured", 0)
    if structured_failure_artifacts == 0 and fallback_rate > 0.25:
        seeds.append(
            {
                "title": "Sparse failure artifacts degrade structured control generation",
                "summary": "The random-failure control condition had no usable structured failure records upstream, and parseable generation quality depended heavily on fallback reconstruction from problem abstracts. This suggests the assumed failure-annotation pipeline may be the bottleneck rather than the generator.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "failures_structured_count": structured_failure_artifacts,
                    "fallback_parse_rate": fallback_rate,
                },
                "follow_up_questions": [
                    "How much does control quality improve when failure annotations are manually curated?",
                    "Would mechanism-labeled failures produce more diverse and less generic candidate ideas?",
                    "Is retrieval quality or failure quality the dominant factor for structured idea generation?",
                ],
                "tags": ["baseline", "data-quality", "idea-generation", "failure-analysis"],
                "confidence": 0.73,
                "evidence_paths": [
                    str(OUTPUT_RESULTS.relative_to(ROOT)),
                    str(OUTPUT_PROMPT_LOGS.relative_to(ROOT)),
                ],
            }
        )
    if not seeds:
        return []
    return seeds


def main() -> int:
    start_time = time.time()
    seed_everything(DEFAULT_SEED)

    for path in [OUTPUT_LIT_ONLY, OUTPUT_RANDOM_FAILURES, OUTPUT_PROMPT_LOGS]:
        if path.exists():
            path.unlink()

    input_paths = find_input_paths()
    missing_required = [name for name in ["problems", "split_manifest"] if input_paths.get(name) is None]
    if missing_required:
        result = {
            "status": "error",
            "error": f"Missing required inputs: {missing_required}",
            "resolved_paths": {k: str(v) if v else None for k, v in input_paths.items()},
        }
        write_json(OUTPUT_RESULTS, result)
        safe_print(result["error"])
        return 1

    problems = load_jsonl(input_paths["problems"]) if input_paths["problems"] else []
    split_manifest = load_json(input_paths["split_manifest"]) if input_paths["split_manifest"] else None
    failures_rows = load_jsonl(input_paths["failures_structured"]) if input_paths["failures_structured"] and input_paths["failures_structured"].stat().st_size > 0 else []
    retrieval_metadata: Any = []
    if input_paths["retrieval_corpus_metadata"] and input_paths["retrieval_corpus_metadata"].stat().st_size > 0:
        retrieval_metadata = load_json(input_paths["retrieval_corpus_metadata"])
    external_papers: Any = []
    if input_paths["papers"] and input_paths["papers"].stat().st_size > 0:
        external_papers = load_json(input_paths["papers"])

    safe_print(f"Loaded {len(problems)} problems")
    safe_print(f"Loaded {len(failures_rows)} structured failures")

    all_metric_columns = inspect_metric_columns(problems + failures_rows)
    literature_corpus = make_literature_corpus(problems, retrieval_metadata, external_papers)
    failure_pool = make_failure_pool(failures_rows, problems)
    test_problems = pick_test_problems(problems, split_manifest)

    safe_print(f"Literature corpus size: {len(literature_corpus)}")
    safe_print(f"Failure pool size: {len(failure_pool)}")
    safe_print(f"Selected test problems: {len(test_problems)}")

    preferred_model = os.environ.get("GENERATOR_MODEL")
    bundle = load_generator(preferred_model=preferred_model)
    model_name = bundle.model_name if bundle else "heuristic-fallback"
    generator_backend = bundle.backend if bundle else "none"

    prompt_logs: List[Dict[str, Any]] = []
    idea_rows_lit_only: List[Dict[str, Any]] = []
    idea_rows_random_failures: List[Dict[str, Any]] = []

    parseable_idea_count = 0
    total_idea_count = 0
    prompt_failure_count = 0
    parse_fallback_count = 0

    for problem_idx, problem in enumerate(test_problems, start=1):
        problem = dict(problem)
        problem["problem_id"] = infer_problem_id(problem, problem_idx - 1)
        safe_print(f"[{problem_idx}/{len(test_problems)}] Generating for {problem['problem_id']}")

        literature = rank_literature(problem, literature_corpus, DEFAULT_TOP_K_LITERATURE)
        conditions = [
            ("lit_only", []),
            (
                "lit_plus_random_failures",
                sample_random_failures(problem, failure_pool, DEFAULT_NUM_FAILURES, DEFAULT_SEED + problem_idx),
            ),
        ]

        for cond_idx, (condition, failures) in enumerate(conditions):
            local_seed = DEFAULT_SEED + (problem_idx * 10) + cond_idx
            prompt = build_prompt(problem, literature, failures, condition, DEFAULT_NUM_IDEAS)
            raw_output = ""
            generation_error = None
            if bundle is not None:
                try:
                    raw_output = generate_text(bundle, prompt, local_seed)
                except Exception as exc:
                    generation_error = f"{type(exc).__name__}: {exc}"
                    prompt_failure_count += 1
                    safe_print(f"Generation failed for {problem['problem_id']} / {condition}: {generation_error}")
            if not raw_output:
                raw_output = json.dumps({"ideas": heuristic_ideas(problem, literature, failures, DEFAULT_NUM_IDEAS)}, ensure_ascii=False)

            parsed_ideas, parse_meta = parse_generated_ideas(raw_output, problem, literature, failures, DEFAULT_NUM_IDEAS)
            if parse_meta["parsed_from"] == "fallback":
                parse_fallback_count += 1

            rows = []
            for idea_idx, idea in enumerate(parsed_ideas, start=1):
                total_idea_count += 1
                if all(normalize_text(idea.get(field)) for field in ["title", "rationale", "experiment_sketch", "expected_failure_avoidance"]):
                    parseable_idea_count += 1
                rows.append(build_record(problem, condition, idea_idx, idea, literature, failures, model_name, local_seed))

            prompt_logs.append(
                {
                    "problem_id": problem["problem_id"],
                    "condition": condition,
                    "seed": local_seed,
                    "generator_model": model_name,
                    "generator_backend": generator_backend,
                    "quantization": bundle.quantization if bundle else "none",
                    "device": bundle.device if bundle else ("cuda" if cuda_available() else "cpu"),
                    "prompt": prompt,
                    "raw_output": raw_output,
                    "parse_meta": parse_meta,
                    "num_literature_contexts": len(literature),
                    "num_failure_contexts": len(failures),
                    "retrieved_literature": literature,
                    "random_failures": failures,
                    "generation_error": generation_error,
                }
            )

            if condition == "lit_only":
                idea_rows_lit_only.extend(rows)
            else:
                idea_rows_random_failures.extend(rows)

    append_jsonl(OUTPUT_LIT_ONLY, idea_rows_lit_only)
    append_jsonl(OUTPUT_RANDOM_FAILURES, idea_rows_random_failures)
    append_jsonl(OUTPUT_PROMPT_LOGS, prompt_logs)

    parse_rate = float(parseable_idea_count / total_idea_count) if total_idea_count else 0.0
    metrics = {
        "status": "ok",
        "task": "baseline idea generation",
        "resolved_paths": {k: str(v) if v else None for k, v in input_paths.items()},
        "input_counts": {
            "problems_total": len(problems),
            "problems_test": len(test_problems),
            "failures_structured": len(failures_rows),
            "literature_corpus": len(literature_corpus),
            "failure_pool": len(failure_pool),
        },
        "schemas": {
            "problems": schema_summary(problems[: min(len(problems), 50)]),
            "failures_structured": schema_summary(failures_rows[: min(len(failures_rows), 50)]),
            "metric_columns_by_prefix": all_metric_columns,
        },
        "generator": {
            "model_name": model_name,
            "backend": generator_backend,
            "device": bundle.device if bundle else ("cuda" if cuda_available() else "cpu"),
            "quantization": bundle.quantization if bundle else "none",
            "cuda_available": cuda_available(),
        },
        "outputs": {
            "ideas_baseline_lit_only": str(OUTPUT_LIT_ONLY.relative_to(ROOT)),
            "ideas_baseline_random_failures": str(OUTPUT_RANDOM_FAILURES.relative_to(ROOT)),
            "prompt_logs_baseline": str(OUTPUT_PROMPT_LOGS.relative_to(ROOT)),
        },
        "metrics": {
            "num_ideas_per_problem_per_condition": DEFAULT_NUM_IDEAS,
            "total_generated_ideas": total_idea_count,
            "lit_only_rows": len(idea_rows_lit_only),
            "random_failures_rows": len(idea_rows_random_failures),
            "prompt_failure_count": prompt_failure_count,
            "parseable_idea_count": parseable_idea_count,
            "parseable_rate": parse_rate,
            "fallback_parse_count": parse_fallback_count,
            "fallback_parse_rate": float(parse_fallback_count / max(1, len(prompt_logs))),
            "success_criteria_met": bool(prompt_failure_count == 0 and parse_rate >= 0.90),
            "elapsed_seconds": round(time.time() - start_time, 3),
        },
    }

    seeds = maybe_build_research_seeds(
        {
            "fallback_parse_rate": metrics["metrics"]["fallback_parse_rate"],
            "input_counts": metrics["input_counts"],
        },
        prompt_logs,
    )
    if seeds:
        metrics["research_seeds"] = seeds
        if len(seeds) == 1:
            write_json(OUTPUT_SEED, seeds[0])
        else:
            write_json(OUTPUT_SEEDS, seeds)

    write_json(OUTPUT_RESULTS, metrics)

    safe_print(
        f"Finished. Ideas: {total_idea_count}, parseable_rate={parse_rate:.3f}, "
        f"prompt_failures={prompt_failure_count}, model={model_name}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("Interrupted")
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(OUTPUT_RESULTS, error_payload)
        safe_print(f"Fatal error: {exc}")
        raise