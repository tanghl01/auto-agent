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
import pickle
import re
import sys
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.:#=+\-]+")


def safe_print(*args: Any, **kwargs: Any) -> None:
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


def make_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): make_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [make_jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(make_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(make_jsonable(row), sort_keys=True) + "\n")
            count += 1
    return count


def infer_paths(script_path: Path) -> Dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task01_dir": exp_dir / "task_01",
        "task02_dir": exp_dir / "task_02",
    }


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                rows.append(json.loads(text))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
    return rows


def load_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def normalize_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "" or stripped.lower() in {"nan", "none", "null"}:
            return None
    return value


def parse_metadata(value: Any) -> Dict[str, Any]:
    value = normalize_value(value)
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def discover_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    metric_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    result: Dict[str, List[str]] = {}
    for prefix in metric_prefixes:
        matches = sorted([col for col in columns if col.startswith(prefix)])
        if matches:
            result[prefix] = matches
    return result


def build_failure_text(record: Dict[str, Any]) -> str:
    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        metadata = parse_metadata(record.get("metadata_json"))
    metadata_bits = []
    for key in sorted(metadata):
        value = normalize_value(metadata[key])
        if value is None or str(value).strip() == "":
            continue
        metadata_bits.append(f"{key}={value}")
    parts = [
        f"record_id={record.get('record_id', '')}",
        f"dataset={record.get('source_dataset', '')}",
        f"domain={record.get('domain', '')}",
        f"task_type={record.get('task_type', '')}",
        f"entity={record.get('entity_text', '')}",
        f"outcome={record.get('outcome_summary', record.get('outcome', ''))}",
        f"failure_mode={record.get('failure_mode_hint', record.get('failure_mode', ''))}",
        f"target_name={record.get('target_name', '')}",
        f"target_value={record.get('target_value', '')}",
        f"threshold_rule={record.get('threshold_rule', '')}",
        f"threshold_value={record.get('threshold_value', '')}",
    ]
    if metadata_bits:
        parts.append("metadata=" + ", ".join(metadata_bits))
    return " ; ".join(str(part) for part in parts if str(part).strip())


def build_query_text(record: Dict[str, Any]) -> str:
    metadata = parse_metadata(record.get("metadata_json"))
    metadata_bits = []
    for key in sorted(metadata):
        value = normalize_value(metadata[key])
        if value is None or str(value).strip() == "":
            continue
        metadata_bits.append(f"{key}={value}")
    parts = [
        f"dataset={record.get('source_dataset', '')}",
        f"domain={record.get('domain', '')}",
        f"task_type={record.get('task_type', '')}",
        f"entity={record.get('entity_text', '')}",
        f"target_name={record.get('target_name', '')}",
        f"target_value={record.get('target_value', '')}",
        f"outcome_label={record.get('outcome_label', '')}",
        f"threshold_rule={record.get('threshold_rule', '')}",
        f"threshold_value={record.get('threshold_value', '')}",
    ]
    if metadata_bits:
        parts.append("metadata=" + ", ".join(metadata_bits))
    return " ; ".join(str(part) for part in parts if str(part).strip())


def build_query_summary(record: Dict[str, Any]) -> Dict[str, Any]:
    metadata = parse_metadata(record.get("metadata_json"))
    return {
        "record_id": record.get("record_id"),
        "source_dataset": record.get("source_dataset"),
        "domain": record.get("domain"),
        "task_type": record.get("task_type"),
        "entity_text": record.get("entity_text"),
        "target_name": record.get("target_name"),
        "target_value": normalize_value(record.get("target_value")),
        "outcome_label": record.get("outcome_label"),
        "threshold_rule": record.get("threshold_rule"),
        "threshold_value": normalize_value(record.get("threshold_value")),
        "metadata": metadata,
    }


class RetrievalIndex:
    def __init__(self, texts: Sequence[str], rows: Sequence[Dict[str, Any]]):
        self.texts = list(texts)
        self.rows = list(rows)
        self.idf: Dict[str, float] = {}
        self.doc_vectors: List[Dict[str, float]] = []
        self.doc_norms: List[float] = []

    @staticmethod
    def tokenize(text: str) -> List[str]:
        return [token.lower() for token in TOKEN_PATTERN.findall(text)]

    @staticmethod
    def vector_norm(vector: Dict[str, float]) -> float:
        return math.sqrt(sum(value * value for value in vector.values()))

    def fit(self) -> None:
        tokenized_docs: List[List[str]] = []
        doc_freq = Counter()
        for text in self.texts:
            tokens = self.tokenize(text)
            tokenized_docs.append(tokens)
            doc_freq.update(set(tokens))
        total_docs = max(len(tokenized_docs), 1)
        self.idf = {
            token: math.log((1.0 + total_docs) / (1.0 + freq)) + 1.0
            for token, freq in doc_freq.items()
        }
        self.doc_vectors = []
        self.doc_norms = []
        for tokens in tokenized_docs:
            term_counts = Counter(tokens)
            total_terms = max(sum(term_counts.values()), 1)
            vector = {
                token: (count / total_terms) * self.idf.get(token, 0.0)
                for token, count in term_counts.items()
            }
            norm = self.vector_norm(vector)
            if norm > 0:
                vector = {token: value / norm for token, value in vector.items()}
            self.doc_vectors.append(vector)
            self.doc_norms.append(norm)

    def search(self, query_text: str, top_k: int, exclude_record_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if not self.doc_vectors:
            raise RuntimeError("RetrievalIndex.fit() must be called before search().")
        query_counts = Counter(self.tokenize(query_text))
        query_total = max(sum(query_counts.values()), 1)
        query_vector = {
            token: (count / query_total) * self.idf.get(token, 0.0)
            for token, count in query_counts.items()
            if token in self.idf
        }
        query_norm = self.vector_norm(query_vector)
        if query_norm > 0:
            query_vector = {token: value / query_norm for token, value in query_vector.items()}

        scored_indices: List[Tuple[float, int]] = []
        for idx, doc_vector in enumerate(self.doc_vectors):
            score = 0.0
            if query_vector and doc_vector:
                for token, q_value in query_vector.items():
                    score += q_value * doc_vector.get(token, 0.0)
            scored_indices.append((score, idx))
        ranked = sorted(scored_indices, key=lambda item: (-item[0], item[1]))
        results: List[Dict[str, Any]] = []
        for score, idx in ranked:
            row = self.rows[idx]
            if exclude_record_id and row.get("record_id") == exclude_record_id:
                continue
            results.append(
                {
                    "rank": len(results) + 1,
                    "score": score,
                    "record_id": row.get("record_id"),
                    "memory_id": row.get("memory_id"),
                    "source_dataset": row.get("source_dataset"),
                    "domain": row.get("domain"),
                    "task_type": row.get("task_type"),
                    "failure_mode_hint": row.get("failure_mode_hint"),
                    "entity_text": row.get("entity_text"),
                    "outcome_summary": row.get("outcome_summary"),
                    "text": self.texts[idx],
                }
            )
            if len(results) >= top_k:
                break
        return results


class LocalGenerator:
    def __init__(self, device: str) -> None:
        self.device = device
        self.generator = None
        self.model_name = None
        self.backend = "template"
        self.load_error = None

    def try_load(self) -> None:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
        except Exception as exc:
            self.load_error = f"transformers import failed: {exc}"
            return
        candidates = [
            "sshleifer/tiny-gpt2",
            "distilgpt2",
            "gpt2",
            "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
            "Qwen/Qwen2.5-0.5B-Instruct",
        ]
        for model_name in candidates:
            try:
                tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
                model = AutoModelForCausalLM.from_pretrained(model_name, local_files_only=True)
                if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                    tokenizer.pad_token_id = tokenizer.eos_token_id
                device_arg = 0 if self.device == "cuda" and torch.cuda.is_available() else -1
                self.generator = pipeline(
                    "text-generation",
                    model=model,
                    tokenizer=tokenizer,
                    device=device_arg,
                )
                self.model_name = model_name
                self.backend = "transformers_local"
                return
            except Exception as exc:
                self.load_error = f"{model_name}: {exc}"
        self.backend = "template"

    def generate(self, prompt: str, query: Dict[str, Any], retrieved: Sequence[Dict[str, Any]], n_hypotheses: int) -> Dict[str, Any]:
        if self.generator is not None:
            try:
                outputs = self.generator(
                    prompt,
                    max_new_tokens=220,
                    do_sample=True,
                    temperature=0.7,
                    top_p=0.9,
                    num_return_sequences=1,
                    pad_token_id=self.generator.tokenizer.pad_token_id,
                    eos_token_id=self.generator.tokenizer.eos_token_id,
                    return_full_text=False,
                )
                text = outputs[0]["generated_text"].strip() if outputs else ""
                parsed = parse_hypotheses_from_text(text, n_hypotheses=n_hypotheses)
                if parsed:
                    return {
                        "backend": self.backend,
                        "model_name": self.model_name,
                        "raw_response": text,
                        "hypotheses": parsed,
                    }
            except Exception as exc:
                self.load_error = f"generation_failed: {exc}"
        template_text, hypotheses = generate_template_hypotheses(query, retrieved, n_hypotheses)
        return {
            "backend": "template",
            "model_name": None,
            "raw_response": template_text,
            "hypotheses": hypotheses,
        }


def parse_hypotheses_from_text(text: str, n_hypotheses: int) -> List[Dict[str, Any]]:
    lines = [line.strip(" -*\t") for line in text.splitlines()]
    candidates = [line for line in lines if len(line) > 20]
    hypotheses: List[Dict[str, Any]] = []
    for idx, line in enumerate(candidates[:n_hypotheses], start=1):
        hypotheses.append(
            {
                "hypothesis_id": idx,
                "statement": line,
                "rationale": "Generated by local text model from retrieved failure context.",
            }
        )
    return hypotheses


def summarize_retrieval_patterns(retrieved: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    mode_counter = Counter()
    metadata_keys = Counter()
    datasets = Counter()
    for item in retrieved:
        if item.get("failure_mode_hint"):
            mode_counter[str(item["failure_mode_hint"])] += 1
        if item.get("source_dataset"):
            datasets[str(item["source_dataset"])] += 1
        text = str(item.get("text", ""))
        if "Molecular Weight" in text:
            metadata_keys["Molecular Weight"] += 1
        if "Number of Rings" in text:
            metadata_keys["Number of Rings"] += 1
    return {
        "dominant_failure_modes": [name for name, _ in mode_counter.most_common(3)],
        "datasets": [name for name, _ in datasets.most_common(2)],
        "frequent_metadata_keys": [name for name, _ in metadata_keys.most_common(3)],
    }


def build_prompt(query: Dict[str, Any], retrieved: Sequence[Dict[str, Any]], n_hypotheses: int) -> str:
    query_json = json.dumps(make_jsonable(query), sort_keys=True)
    retrieval_json = json.dumps(make_jsonable(list(retrieved)), sort_keys=True)
    return (
        "You are generating follow-up experimental hypotheses from prior failed experiments.\n"
        f"Return {n_hypotheses} concise candidate hypotheses as plain text bullet lines.\n"
        "Each hypothesis should propose a specific follow-up direction that could explain or rescue the observed outcome.\n"
        f"Query task:\n{query_json}\n\n"
        f"Retrieved failures:\n{retrieval_json}\n"
    )


def coerce_float(value: Any) -> Optional[float]:
    value = normalize_value(value)
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def generate_template_hypotheses(
    query: Dict[str, Any], retrieved: Sequence[Dict[str, Any]], n_hypotheses: int
) -> Tuple[str, List[Dict[str, Any]]]:
    patterns = summarize_retrieval_patterns(retrieved)
    metadata = query.get("metadata") if isinstance(query.get("metadata"), dict) else {}
    mw = coerce_float(metadata.get("Molecular Weight"))
    rings = coerce_float(metadata.get("Number of Rings"))
    threshold = coerce_float(query.get("threshold_value"))
    target = coerce_float(query.get("target_value"))
    gap = None
    if threshold is not None and target is not None:
        gap = target - threshold
    domain = str(query.get("domain") or "unknown")
    task_type = str(query.get("task_type") or "unknown")
    target_name = str(query.get("target_name") or "target")
    entity = str(query.get("entity_text") or "entity")
    failure_modes = patterns["dominant_failure_modes"] or ["failure"]

    proposals: List[Tuple[str, str]] = []

    if mw is not None and mw >= 300:
        proposals.append(
            (
                f"For {entity}, test lower-molecular-weight analogs or formulation changes to improve {target_name}.",
                f"Retrieved failures are enriched for high-weight items, suggesting mass-related transport or solvation limits in this {domain} {task_type} setting.",
            )
        )
    if rings is not None and rings >= 3:
        proposals.append(
            (
                f"For {entity}, reduce ring complexity or add flexible/polar substituents and re-measure {target_name}.",
                f"Retrieved failures repeatedly involve multi-ring structures, which can worsen the observed failure mode by reducing flexibility or effective solvation.",
            )
        )
    if gap is not None and gap < 0:
        proposals.append(
            (
                f"For {entity}, run a threshold-focused rescue study near the decision boundary with small condition changes and replicate measurements.",
                f"The current query is close to the failure threshold ({gap:.3f} below in signed difference), so a modest intervention may flip the outcome.",
            )
        )
    if "severe_underperformance" in failure_modes:
        proposals.append(
            (
                f"For {entity}, prioritize mechanism-changing interventions rather than small tuning changes before the next {target_name} assay.",
                "The nearest failures include severe misses, which implies that incremental adjustments may be insufficient.",
            )
        )
    proposals.append(
        (
            f"For {entity}, compare its nearest failed neighbors by metadata and test the simplest shared modification in a small follow-up panel.",
            "The retrieval set provides an empirical neighborhood of similar failures that can be used to design a targeted follow-up screen.",
        )
    )

    unique: List[Tuple[str, str]] = []
    seen = set()
    for statement, rationale in proposals:
        if statement not in seen:
            unique.append((statement, rationale))
            seen.add(statement)
        if len(unique) >= n_hypotheses:
            break

    hypotheses = [
        {"hypothesis_id": idx + 1, "statement": statement, "rationale": rationale}
        for idx, (statement, rationale) in enumerate(unique)
    ]
    raw_response = "\n".join(f"- {item['statement']}" for item in hypotheses)
    return raw_response, hypotheses


def maybe_load_upstream_index(task02_dir: Path) -> Dict[str, Any]:
    path = task02_dir / "memory_index.pkl"
    if not path.exists():
        return {"available": False}
    try:
        with path.open("rb") as handle:
            obj = pickle.load(handle)
        return {
            "available": True,
            "path": str(path),
            "type": type(obj).__name__,
            "keys": sorted(obj.keys()) if isinstance(obj, dict) else None,
        }
    except Exception as exc:
        return {"available": False, "error": str(exc), "path": str(path)}


def maybe_create_research_seed(query_rows: Sequence[Dict[str, Any]], retrieval_rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    low_signal = 0
    exact_dataset = 0
    for row in retrieval_rows:
        top = row.get("top_retrieved") or []
        if top:
            if float(top[0].get("score", 0.0)) < 0.05:
                low_signal += 1
            query_ds = row.get("query", {}).get("source_dataset")
            if query_ds and top[0].get("source_dataset") == query_ds:
                exact_dataset += 1
    total = len(retrieval_rows)
    if total == 0:
        return None
    low_ratio = low_signal / total
    same_dataset_ratio = exact_dataset / total
    if low_ratio >= 0.8:
        return {
            "title": "Lexical retrieval is weak for most baseline hypothesis queries",
            "summary": "The cosine TF-IDF baseline returned very low top-1 similarity for most test queries, suggesting that raw failure text may be too sparse or repetitive for useful nearest-neighbor retrieval.",
            "seed_type": "broken_assumption",
            "trigger": {
                "low_top1_similarity_ratio": low_ratio,
                "query_count": total,
            },
            "follow_up_questions": [
                "Would structured fields or learned embeddings recover stronger nearest neighbors?",
                "Is the weakness caused by entity-string sparsity, templated text, or train/test drift?",
            ],
            "tags": ["retrieval", "baseline", "failure-memory", "negative-result"],
            "confidence": 0.76,
            "evidence_paths": [
                "baseline_retrieved_failures.jsonl",
                "results.json",
            ],
        }
    if same_dataset_ratio >= 0.98 and len({str(q.get("source_dataset")) for q in query_rows}) == 1:
        return {
            "title": "Single-dataset baseline may overestimate retrieval usefulness",
            "summary": "Nearly all baseline queries retrieved failures from the same dataset, so apparent retrieval quality may mostly reflect within-dataset lexical homogeneity rather than transferable failure memory.",
            "seed_type": "broken_assumption",
            "trigger": {
                "same_dataset_top1_ratio": same_dataset_ratio,
                "query_count": total,
            },
            "follow_up_questions": [
                "Does the baseline degrade sharply on cross-dataset or cross-domain queries?",
                "Would structured abstractions reduce dataset-specific retrieval bias?",
            ],
            "tags": ["retrieval-bias", "dataset-homogeneity", "baseline", "negative-result"],
            "confidence": 0.64,
            "evidence_paths": [
                "baseline_retrieved_failures.jsonl",
                "results.json",
            ],
        }
    return None


def main() -> int:
    script_path = Path(__file__).resolve()
    paths = infer_paths(script_path)
    task_dir = paths["task_dir"]
    task01_dir = paths["task01_dir"]
    task02_dir = paths["task02_dir"]

    results_path = task_dir / "results.json"
    retrieval_path = task_dir / "baseline_retrieved_failures.jsonl"
    hypotheses_path = task_dir / "baseline_hypotheses.jsonl"
    traces_path = task_dir / "baseline_generation_prompts_and_responses.jsonl"
    local_index_path = task_dir / "baseline_retrieval_index.pkl"

    metrics: Dict[str, Any] = {
        "status": "started",
        "paths": {
            "task_dir": str(task_dir),
            "task01_dir": str(task01_dir),
            "task02_dir": str(task02_dir),
        },
    }

    try:
        safe_print("Loading inputs...")
        raw_failure_log_path = task02_dir / "raw_failure_log.jsonl"
        test_split_path = task01_dir / "splits" / "test.csv"
        if not raw_failure_log_path.exists():
            raise FileNotFoundError(f"Missing required input: {raw_failure_log_path}")
        if not test_split_path.exists():
            raise FileNotFoundError(f"Missing required input: {test_split_path}")

        raw_failures = load_jsonl(raw_failure_log_path)
        test_rows = load_csv_rows(test_split_path)
        if not raw_failures:
            raise ValueError("Raw failure log is empty.")
        if not test_rows:
            raise ValueError("Test split is empty.")

        failure_columns = sorted({key for row in raw_failures for key in row.keys()})
        test_columns = [str(col) for col in test_rows[0].keys()]
        metrics["input_schema"] = {
            "raw_failure_log_columns": failure_columns,
            "raw_failure_log_metric_columns": discover_metric_columns(failure_columns),
            "test_query_columns": test_columns,
            "test_query_metric_columns": discover_metric_columns(test_columns),
        }

        safe_print(f"Loaded {len(raw_failures)} raw failures and {len(test_rows)} test queries.")
        safe_print("Building retrieval index...")

        failure_texts = [build_failure_text(row) for row in raw_failures]
        retrieval_index = RetrievalIndex(failure_texts, raw_failures)
        retrieval_index.fit()
        with local_index_path.open("wb") as handle:
            pickle.dump({"texts": failure_texts, "count": len(failure_texts)}, handle)

        device = "cpu"
        try:
            import torch

            if torch.cuda.is_available():
                device = "cuda"
        except Exception:
            pass

        generator = LocalGenerator(device=device)
        generator.try_load()
        safe_print(f"Generator backend: {generator.backend}" + (f" ({generator.model_name})" if generator.model_name else ""))

        retrieval_rows: List[Dict[str, Any]] = []
        hypothesis_rows: List[Dict[str, Any]] = []
        trace_rows: List[Dict[str, Any]] = []

        top_k = 5
        n_hypotheses = 2
        for idx, row in enumerate(test_rows, start=1):
            if idx == 1 or idx % 10 == 0 or idx == len(test_rows):
                safe_print(f"Processing query {idx}/{len(test_rows)}...")
            query = build_query_summary(row)
            query_text = build_query_text(row)
            retrieved = retrieval_index.search(query_text, top_k=top_k, exclude_record_id=str(row.get("record_id")))
            prompt = build_prompt(query, retrieved, n_hypotheses=n_hypotheses)
            generation = generator.generate(prompt, query, retrieved, n_hypotheses=n_hypotheses)

            retrieval_rows.append(
                {
                    "query": query,
                    "query_text": query_text,
                    "top_retrieved": retrieved,
                }
            )

            trace_rows.append(
                {
                    "query_record_id": query.get("record_id"),
                    "prompt": prompt,
                    "response": generation["raw_response"],
                    "generator_backend": generation["backend"],
                    "generator_model_name": generation["model_name"],
                }
            )

            for hypothesis in generation["hypotheses"]:
                hypothesis_rows.append(
                    {
                        "query_record_id": query.get("record_id"),
                        "source_dataset": query.get("source_dataset"),
                        "domain": query.get("domain"),
                        "task_type": query.get("task_type"),
                        "generator_backend": generation["backend"],
                        "generator_model_name": generation["model_name"],
                        "retrieved_record_ids": [item.get("record_id") for item in retrieved],
                        "retrieved_scores": [item.get("score") for item in retrieved],
                        **hypothesis,
                    }
                )

        write_jsonl(retrieval_path, retrieval_rows)
        write_jsonl(hypotheses_path, hypothesis_rows)
        write_jsonl(traces_path, trace_rows)

        top1_scores = [float(row["top_retrieved"][0]["score"]) for row in retrieval_rows if row.get("top_retrieved")]
        avg_top1 = sum(top1_scores) / len(top1_scores) if top1_scores else None
        avg_hypotheses = len(hypothesis_rows) / len(test_rows) if test_rows else 0.0
        unique_retrieved = len({item["record_id"] for row in retrieval_rows for item in row.get("top_retrieved", []) if item.get("record_id")})

        research_seed = maybe_create_research_seed(test_rows, retrieval_rows)
        if research_seed:
            write_json(task_dir / "research_seed.json", research_seed)

        metrics.update(
            {
                "status": "ok",
                "inputs": {
                    "raw_failure_log": str(raw_failure_log_path),
                    "test_query_tasks": str(test_split_path),
                    "baseline_retrieval_embeddings": str(local_index_path),
                    "upstream_retrieval_index": maybe_load_upstream_index(task02_dir),
                },
                "retrieval": {
                    "top_k": top_k,
                    "query_count": len(test_rows),
                    "candidate_failure_count": len(raw_failures),
                    "average_top1_similarity": avg_top1,
                    "unique_retrieved_failures_in_topk": unique_retrieved,
                },
                "generation": {
                    "backend": generator.backend,
                    "model_name": generator.model_name,
                    "load_error": generator.load_error,
                    "hypotheses_per_query_average": avg_hypotheses,
                    "query_coverage": len({row["query_record_id"] for row in hypothesis_rows}) / len(test_rows),
                    "total_hypotheses": len(hypothesis_rows),
                },
                "outputs": {
                    "baseline_retrieved_failures": str(retrieval_path),
                    "baseline_hypotheses_jsonl": str(hypotheses_path),
                    "baseline_generation_prompts_and_responses": str(traces_path),
                    "baseline_retrieval_index": str(local_index_path),
                },
            }
        )
        if research_seed:
            metrics["research_seed"] = research_seed

        write_json(results_path, metrics)
        safe_print("Baseline retrieval and generation completed.")
        return 0
    except Exception as exc:
        metrics.update(
            {
                "status": "error",
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        write_json(results_path, metrics)
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())