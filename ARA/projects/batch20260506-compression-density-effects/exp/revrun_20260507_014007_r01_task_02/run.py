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

import contextlib
import csv
import importlib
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
from pathlib import Path


_PRINT_ENABLED = True


def safe_print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            with contextlib.suppress(Exception):
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
        else:
            raise


def load_jsonl(path):
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
    return rows


def load_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path, obj):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)


def write_jsonl(path, rows):
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def try_import(module_name):
    try:
        return importlib.import_module(module_name)
    except Exception:
        return None


def discover_version(pkg_name):
    try:
        md = importlib.import_module("importlib.metadata")
        return md.version(pkg_name)
    except Exception:
        return "unavailable"


def normalize_text(text):
    text = str(text or "").lower()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


def exact_match_score(prediction, gold_answers):
    pred = normalize_text(prediction)
    return float(any(pred == normalize_text(gold) for gold in gold_answers if str(gold).strip()))


def f1_score_tokens(prediction, gold_answers):
    pred_tokens = normalize_text(prediction).split()
    if not gold_answers:
        return 0.0
    if not pred_tokens:
        return float(any(not normalize_text(gold).split() for gold in gold_answers))
    pred_counts = Counter(pred_tokens)
    best = 0.0
    for gold in gold_answers:
        gold_tokens = normalize_text(gold).split()
        gold_counts = Counter(gold_tokens)
        overlap = sum(min(pred_counts[token], gold_counts.get(token, 0)) for token in pred_counts)
        if overlap <= 0:
            score = 0.0
        else:
            precision = overlap / max(len(pred_tokens), 1)
            recall = overlap / max(len(gold_tokens), 1)
            score = 2.0 * precision * recall / max(precision + recall, 1e-12)
        best = max(best, score)
    return float(best)


def tokenize_words(text):
    return re.findall(r"\w+", str(text or "").lower())


def estimate_token_count(text):
    return max(1, len(tokenize_words(text)))


def split_sentences(paragraphs, sentence_splits=None):
    flat = []
    if isinstance(sentence_splits, list) and sentence_splits:
        for item in sentence_splits:
            if isinstance(item, list):
                flat.extend(str(x).strip() for x in item if str(x).strip())
            elif isinstance(item, str) and item.strip():
                flat.append(item.strip())
        if flat:
            return flat
    for paragraph in paragraphs or []:
        if isinstance(paragraph, list):
            flat.extend(str(x).strip() for x in paragraph if str(x).strip())
        else:
            flat.extend(
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+|\n+", str(paragraph))
                if str(s).strip()
            )
    return flat


def bm25_scores(question, sentences):
    query_tokens = tokenize_words(question)
    if not sentences:
        return []
    tokenized = [tokenize_words(sentence) for sentence in sentences]
    document_freq = Counter(token for sent in tokenized for token in set(sent))
    avg_len = sum(len(sent) for sent in tokenized) / max(len(tokenized), 1)
    scores = []
    for sent in tokenized:
        counts = Counter(sent)
        sent_len = max(len(sent), 1)
        score = 0.0
        for token in query_tokens:
            if token not in counts:
                continue
            df = document_freq.get(token, 0)
            idf = math.log(1.0 + (len(tokenized) - df + 0.5) / (df + 0.5))
            tf_num = counts[token] * (1.2 + 1.0)
            tf_den = counts[token] + 1.2 * (1.0 - 0.75 + 0.75 * sent_len / max(avg_len, 1e-12))
            score += idf * (tf_num / max(tf_den, 1e-12))
        scores.append(score)
    return scores


def truncate_to_budget(text, budget_tokens):
    words = tokenize_words(text)
    return " ".join(words[: max(1, int(budget_tokens))]).strip()


def build_bm25_context(example, sentence_splits, nominal_ratio):
    paragraphs = example.get("context_paragraphs") or []
    sentences = split_sentences(paragraphs, sentence_splits)
    if not sentences:
        text = "\n\n".join(str(p) for p in paragraphs if str(p).strip())
        total = estimate_token_count(text)
        budget = max(1, int(math.floor(total * nominal_ratio)))
        trimmed = truncate_to_budget(text, budget)
        return {
            "compressed_text": trimmed,
            "target_budget_tokens": budget,
            "source_tokens": total,
            "realized_tokens": estimate_token_count(trimmed),
            "realized_retention": estimate_token_count(trimmed) / max(total, 1),
        }
    sentence_token_lengths = [estimate_token_count(sentence) for sentence in sentences]
    total_tokens = sum(sentence_token_lengths)
    budget = max(1, int(math.floor(total_tokens * nominal_ratio)))
    scores = bm25_scores(example.get("question", ""), sentences)
    ranked = sorted(range(len(sentences)), key=lambda i: (-scores[i], i))
    chosen = []
    used = 0
    for idx in ranked:
        sent_len = sentence_token_lengths[idx]
        if used + sent_len <= budget or not chosen:
            chosen.append((idx, sentences[idx]))
            used += sent_len
        if used >= budget:
            break
    chosen.sort(key=lambda item: item[0])
    compressed = " ".join(sentence for _, sentence in chosen).strip()
    compressed = truncate_to_budget(compressed, budget)
    realized = estimate_token_count(compressed)
    return {
        "compressed_text": compressed,
        "target_budget_tokens": budget,
        "source_tokens": total_tokens,
        "realized_tokens": realized,
        "realized_retention": realized / max(total_tokens, 1),
    }


def token_overlap_recall(source_text, compressed_text):
    source_tokens = tokenize_words(source_text)
    compressed_tokens = tokenize_words(compressed_text)
    if not source_tokens or not compressed_tokens:
        return 0.0
    source_counts = Counter(source_tokens)
    compressed_counts = Counter(compressed_tokens)
    overlap = sum(min(count, compressed_counts.get(token, 0)) for token, count in source_counts.items())
    return overlap / max(len(source_tokens), 1)


def find_project_root(script_path):
    script_path = script_path.resolve()
    for parent in [script_path.parent] + list(script_path.parents):
        if (parent / "exp").exists() and (parent / "idea").exists():
            return parent
    raise FileNotFoundError(f"Unable to locate project root from {script_path}")


def find_existing_path(paths):
    for path in paths:
        if path.exists():
            return path
    return None


class ReaderRunner:
    def __init__(self, model_name, device):
        self.model_name = model_name
        self.device = device
        self.tokenizer = None
        self.model = None
        self.model_family = None
        self.load_error = None

    def available(self):
        return self.tokenizer is not None and self.model is not None

    def load(self):
        torch = try_import("torch")
        transformers = try_import("transformers")
        if torch is None or transformers is None:
            self.load_error = "torch_or_transformers_unavailable"
            return
        tokenizer_cls = getattr(transformers, "AutoTokenizer", None)
        seq2seq_cls = getattr(transformers, "AutoModelForSeq2SeqLM", None)
        causal_cls = getattr(transformers, "AutoModelForCausalLM", None)
        if tokenizer_cls is None or seq2seq_cls is None or causal_cls is None:
            self.load_error = "required_transformers_classes_missing"
            return
        tokenizer_kwargs = {"use_fast": True}
        tokenizer_sig = inspect.signature(tokenizer_cls.from_pretrained)
        if "local_files_only" in tokenizer_sig.parameters:
            tokenizer_kwargs["local_files_only"] = True
        model_kwargs = {}
        model_sig = inspect.signature(seq2seq_cls.from_pretrained)
        if "local_files_only" in model_sig.parameters:
            model_kwargs["local_files_only"] = True
        try:
            self.tokenizer = tokenizer_cls.from_pretrained(self.model_name, **tokenizer_kwargs)
            if getattr(self.tokenizer, "pad_token", None) is None:
                self.tokenizer.pad_token = self.tokenizer.eos_token or self.tokenizer.unk_token
            last_error = None
            for family, cls in (("seq2seq", seq2seq_cls), ("causal", causal_cls)):
                try:
                    self.model = cls.from_pretrained(self.model_name, **model_kwargs)
                    self.model_family = family
                    break
                except Exception as exc:
                    last_error = exc
            if self.model is None:
                raise RuntimeError(str(last_error))
            self.model.eval()
            self.model.to(self.device)
        except Exception as exc:
            self.load_error = f"{type(exc).__name__}: {exc}"
            self.tokenizer = None
            self.model = None
            self.model_family = None

    def format_prompt(self, question, context_text):
        return (
            "Answer the question using only the provided context. "
            "Respond with a short answer.\n\n"
            f"Question: {question}\n\n"
            f"Context:\n{context_text}\n\n"
            "Answer:"
        )

    def generate_batch(self, prompts, max_new_tokens):
        torch = try_import("torch")
        if torch is None or not self.available():
            raise RuntimeError("reader_not_loaded")
        max_length = min(getattr(self.tokenizer, "model_max_length", 2048), 2048)
        encoded = self.tokenizer(
            list(prompts),
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )
        encoded = {key: value.to(self.device) for key, value in encoded.items()}
        prompt_lengths = encoded["attention_mask"].sum(dim=1).tolist()
        start = time.perf_counter()
        with torch.inference_mode():
            outputs = self.model.generate(
                **encoded,
                do_sample=False,
                num_beams=1,
                max_new_tokens=max_new_tokens,
                use_cache=True,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=self.tokenizer.eos_token_id,
            )
        elapsed = time.perf_counter() - start
        texts = []
        for idx, output in enumerate(outputs):
            if self.model_family == "causal":
                output = output[int(prompt_lengths[idx]) :]
            decoded = self.tokenizer.decode(output, skip_special_tokens=True).strip()
            texts.append(decoded.splitlines()[0].strip() if decoded else "")
        return texts, elapsed


def mean(values):
    values = [value for value in values if value is not None]
    if not values:
        return None
    return sum(values) / len(values)


def round_or_none(value, digits=6):
    if value is None:
        return None
    return round(float(value), digits)


def parse_float(value):
    if value in (None, "", "None"):
        return None
    try:
        return float(value)
    except Exception:
        return None


def parse_bool(value):
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def choose_first_present(row, candidates):
    for candidate in candidates:
        if candidate in row and row.get(candidate) not in (None, "", "None"):
            return row.get(candidate)
    return None


def select_dataset_slice(examples, preferred_dataset=None, max_examples=400):
    by_dataset = defaultdict(list)
    for example in examples:
        by_dataset[str(example.get("dataset", "unknown"))].append(example)
    if preferred_dataset and preferred_dataset in by_dataset:
        dataset_name = preferred_dataset
    else:
        dataset_name = max(by_dataset, key=lambda name: (len(by_dataset[name]), name))
    dataset_examples = by_dataset[dataset_name]
    dataset_examples = sorted(dataset_examples, key=lambda item: str(item.get("id")))
    return dataset_name, dataset_examples[: min(len(dataset_examples), max_examples)]


def maybe_make_research_seed(control_rows, baseline_method):
    if not control_rows:
        return None
    by_method_budget = defaultdict(list)
    for row in control_rows:
        by_method_budget[(row["method"], row["requested_budget_ratio"])].append(row)
    seeds = []
    for requested_budget in sorted({row["requested_budget_ratio"] for row in control_rows}):
        baseline_rows = by_method_budget.get((baseline_method, requested_budget), [])
        head_rows = by_method_budget.get(("head_truncation", requested_budget), [])
        if not baseline_rows or not head_rows:
            continue
        baseline_budget_error = mean([row["budget_error_abs"] for row in baseline_rows])
        head_budget_error = mean([row["budget_error_abs"] for row in head_rows])
        baseline_qa_delta = mean([row["qa_delta_f1"] for row in baseline_rows if row["qa_delta_f1"] is not None])
        head_qa_delta = mean([row["qa_delta_f1"] for row in head_rows if row["qa_delta_f1"] is not None])
        if (
            baseline_budget_error is not None
            and head_budget_error is not None
            and baseline_qa_delta is not None
            and head_qa_delta is not None
            and abs(baseline_qa_delta - head_qa_delta) <= 0.02
            and abs(baseline_budget_error - head_budget_error) >= 0.08
        ):
            worse = baseline_method if baseline_budget_error > head_budget_error else "head_truncation"
            better = "head_truncation" if worse == baseline_method else baseline_method
            seeds.append(
                {
                    "title": "Flat QA can mask budget-control failure",
                    "summary": (
                        f"At nominal ratio {requested_budget:.2f}, {worse} and {better} have similar "
                        "mean F1 deltas, but materially different budget-control errors."
                    ),
                    "seed_type": "broken_assumption",
                    "trigger": {
                        "requested_budget_ratio": requested_budget,
                        "worse_budget_method": worse,
                        "worse_budget_error_abs": round_or_none(
                            baseline_budget_error if worse == baseline_method else head_budget_error, 4
                        ),
                        "better_budget_method": better,
                        "better_budget_error_abs": round_or_none(
                            head_budget_error if better == "head_truncation" else baseline_budget_error, 4
                        ),
                    },
                    "follow_up_questions": [
                        "How often does a reader appear robust only because realized budgets collapsed together?",
                        "Should future sweeps report achieved-retention bins instead of only nominal budgets?",
                    ],
                    "tags": ["budget-control", "qa-robustness", "baseline"],
                    "confidence": 0.7,
                    "evidence_paths": ["control_table.csv", "method_budget_summary.csv", "results.json"],
                }
            )
    if not seeds:
        return None
    return seeds[0] if len(seeds) == 1 else seeds


def main():
    task_dir = Path(__file__).resolve().parent
    project_root = find_project_root(Path(__file__).resolve())
    exp_dir = project_root / "exp"

    task01_dir = find_existing_path([task_dir.parent / "task_01", exp_dir / "task_01"])
    task02_dir = find_existing_path([task_dir.parent / "task_02", exp_dir / "task_02"])
    task04_dir = find_existing_path([task_dir.parent / "task_04", exp_dir / "task_04"])
    task05_dir = find_existing_path([task_dir.parent / "task_05", exp_dir / "task_05"])

    if task01_dir is None or task02_dir is None:
        raise FileNotFoundError("Expected cached sibling tasks `task_01` and `task_02` were not found.")

    benchmark_path = task01_dir / "benchmark_cache" / "benchmark.jsonl"
    sentence_bundles_path = task01_dir / "benchmark_cache" / "sentence_bundles.jsonl"
    baseline_cache_path = task04_dir / "compressed_contexts.jsonl" if task04_dir else None
    baseline_table_path = task04_dir / "experiment_table.csv" if task04_dir else None
    internal_aggregate_path = task02_dir / "aggregate_metrics.csv"
    per_example_predictions_path = task02_dir / "per_example_predictions.jsonl"
    task05_retention_path = task05_dir / "method_retention_breakdown.csv" if task05_dir else None

    safe_print("Loading benchmark cache and prior artifacts")
    benchmark_rows = load_jsonl(benchmark_path)
    sentence_bundle_rows = load_jsonl(sentence_bundles_path)
    sentence_bundles = {str(row.get("id") or row.get("example_id")): row.get("sentence_splits") for row in sentence_bundle_rows}
    benchmark_by_id = {str(row.get("id")): row for row in benchmark_rows}

    dataset_name, slice_examples = select_dataset_slice(
        benchmark_rows,
        preferred_dataset=os.environ.get("DATASET_NAME", "trivia_qa"),
        max_examples=int(os.environ.get("MAX_EXAMPLES", "400")),
    )
    example_ids = {str(example.get("id")) for example in slice_examples}
    requested_budgets = [
        float(part.strip())
        for part in os.environ.get("BUDGETS", "0.25,0.55").split(",")
        if part.strip()
    ]
    requested_budgets = sorted({round(budget, 4) for budget in requested_budgets})
    baseline_method = os.environ.get("BASELINE_METHOD", "bm25_extractive")
    reader_model_name = os.environ.get("READER_MODEL_NAME", "google/flan-t5-base")
    max_new_tokens = int(os.environ.get("MAX_NEW_TOKENS", "24"))
    batch_size = int(os.environ.get("BATCH_SIZE", "8"))
    seed = int(os.environ.get("SEED", "42"))
    random.seed(seed)

    available_artifacts = {
        "benchmark_columns": sorted(benchmark_rows[0].keys()) if benchmark_rows else [],
        "sentence_bundle_columns": sorted(sentence_bundle_rows[0].keys()) if sentence_bundle_rows else [],
        "task04_present": bool(task04_dir and baseline_cache_path and baseline_cache_path.exists()),
        "task05_present": bool(task05_dir and task05_retention_path and task05_retention_path.exists()),
    }

    task04_context_rows = load_jsonl(baseline_cache_path) if baseline_cache_path and baseline_cache_path.exists() else []
    task04_context_map = {
        (str(row.get("example_id")), str(row.get("method")), round(float(row.get("nominal_ratio")), 4)): row
        for row in task04_context_rows
        if row.get("example_id") is not None and row.get("method") is not None and row.get("nominal_ratio") is not None
    }
    task04_table_rows, task04_columns = load_csv(baseline_table_path) if baseline_table_path and baseline_table_path.exists() else ([], [])
    task04_table_map = {
        (str(row.get("example_id")), str(row.get("method")), round(float(row.get("nominal_ratio")), 4)): row
        for row in task04_table_rows
        if row.get("example_id") and row.get("method") and row.get("nominal_ratio")
    }
    task02_prediction_rows = load_jsonl(per_example_predictions_path)
    task02_prediction_map = {
        (str(row.get("example_id")), str(row.get("control")), round(float(row.get("nominal_ratio")), 4)): row
        for row in task02_prediction_rows
        if row.get("example_id") is not None and row.get("control") is not None and row.get("nominal_ratio") is not None
    }
    task02_aggregate_rows, task02_aggregate_columns = load_csv(internal_aggregate_path)
    task05_retention_rows, task05_retention_columns = load_csv(task05_retention_path) if task05_retention_path and task05_retention_path.exists() else ([], [])

    safe_print(
        f"Selected dataset slice: {dataset_name} "
        f"({len(slice_examples)} examples), budgets={requested_budgets}, baseline={baseline_method}"
    )

    baseline_rows = []
    model_eval_candidates = []
    no_compression_reference = {}
    for example in slice_examples:
        example_id = str(example.get("id"))
        no_comp = task02_prediction_map.get((example_id, "no_compression", 1.0))
        if no_comp:
            no_compression_reference[example_id] = no_comp
        source_text = "\n\n".join(str(par) for par in (example.get("context_paragraphs") or []) if str(par).strip())
        for budget in requested_budgets:
            key = (example_id, baseline_method, budget)
            cached_context = task04_context_map.get(key)
            cached_table_row = task04_table_map.get(key)
            if cached_context:
                compressed_text = str(cached_context.get("compressed_text", "") or "")
            else:
                built = build_bm25_context(example, sentence_bundles.get(example_id), budget)
                compressed_text = built["compressed_text"]
                cached_context = {
                    "example_id": example_id,
                    "method": baseline_method,
                    "nominal_ratio": budget,
                    **built,
                }
            target_budget_tokens = parse_float(
                (cached_table_row or {}).get("target_budget_tokens", cached_context.get("target_budget_tokens"))
            )
            source_tokens = parse_float(
                (cached_table_row or {}).get("source_tokens", cached_context.get("source_tokens"))
            )
            realized_tokens = parse_float(
                (cached_table_row or {}).get("realized_tokens", cached_context.get("realized_tokens"))
            )
            realized_ratio = parse_float(
                (cached_table_row or {}).get("realized_retention", cached_context.get("realized_retention"))
            )
            if source_tokens is None:
                source_tokens = estimate_token_count(source_text)
            if target_budget_tokens is None:
                target_budget_tokens = max(1, int(math.floor(source_tokens * budget)))
            if realized_tokens is None:
                realized_tokens = estimate_token_count(compressed_text)
            if realized_ratio is None:
                realized_ratio = realized_tokens / max(source_tokens, 1)
            prediction = (cached_table_row or {}).get("prediction")
            em_value = parse_float((cached_table_row or {}).get("em"))
            f1_value = parse_float((cached_table_row or {}).get("f1"))
            latency_seconds = parse_float((cached_table_row or {}).get("latency_seconds"))
            valid_output = parse_bool((cached_table_row or {}).get("valid_output"))
            overlap_recall = token_overlap_recall(source_text, compressed_text)
            base_row = no_compression_reference.get(example_id)
            base_em = parse_float(base_row.get("em")) if base_row else None
            base_f1 = parse_float(base_row.get("f1")) if base_row else None
            qa_delta_em = em_value - base_em if em_value is not None and base_em is not None else None
            qa_delta_f1 = f1_value - base_f1 if f1_value is not None and base_f1 is not None else None
            row = {
                "example_id": example_id,
                "dataset": dataset_name,
                "method": baseline_method,
                "requested_budget_ratio": budget,
                "target_budget_tokens": int(target_budget_tokens),
                "source_tokens": int(source_tokens),
                "achieved_reader_visible_length_ratio": realized_ratio,
                "achieved_tokens": int(realized_tokens),
                "budget_error_abs": abs(realized_ratio - budget),
                "overlap_recall_vs_source": overlap_recall,
                "prediction": prediction if prediction not in ("", None) else None,
                "em": em_value,
                "f1": f1_value,
                "base_no_compression_em": base_em,
                "base_no_compression_f1": base_f1,
                "qa_score_delta_em": qa_delta_em,
                "qa_score_delta_f1": qa_delta_f1,
                "runtime_seconds": latency_seconds,
                "valid_output": valid_output,
                "compressed_text": compressed_text,
                "question": example.get("question"),
                "gold_answers": example.get("gold_answers") or [],
            }
            baseline_rows.append(row)
            if row["f1"] is None:
                model_eval_candidates.append(row)

    reader_evaluation = {
        "attempted": False,
        "completed_examples": 0,
        "skipped_reason": None,
        "load_error": None,
    }
    if model_eval_candidates and os.environ.get("SKIP_MODEL_EVAL", "").strip().lower() not in {"1", "true", "yes"}:
        torch = try_import("torch")
        device = "cuda" if torch is not None and getattr(torch, "cuda", None) and torch.cuda.is_available() else "cpu"
        reader = ReaderRunner(reader_model_name, device)
        safe_print("Cached BM25 QA is missing; attempting local reader evaluation for the selected slice")
        reader.load()
        reader_evaluation["attempted"] = True
        reader_evaluation["load_error"] = reader.load_error
        if reader.available():
            for start in range(0, len(model_eval_candidates), batch_size):
                batch = model_eval_candidates[start : start + batch_size]
                prompts = [reader.format_prompt(row["question"], row["compressed_text"]) for row in batch]
                try:
                    predictions, elapsed = reader.generate_batch(prompts, max_new_tokens=max_new_tokens)
                except Exception as exc:
                    reader_evaluation["skipped_reason"] = f"generation_failed: {type(exc).__name__}: {exc}"
                    break
                per_example_latency = elapsed / max(len(batch), 1)
                for row, prediction in zip(batch, predictions):
                    row["prediction"] = prediction
                    row["em"] = exact_match_score(prediction, row["gold_answers"])
                    row["f1"] = f1_score_tokens(prediction, row["gold_answers"])
                    row["runtime_seconds"] = per_example_latency
                    row["valid_output"] = bool(prediction or prediction == "")
                    if row["base_no_compression_em"] is not None:
                        row["qa_score_delta_em"] = row["em"] - row["base_no_compression_em"]
                    if row["base_no_compression_f1"] is not None:
                        row["qa_score_delta_f1"] = row["f1"] - row["base_no_compression_f1"]
                    reader_evaluation["completed_examples"] += 1
            if reader_evaluation["skipped_reason"] is None and reader_evaluation["completed_examples"] == 0:
                reader_evaluation["skipped_reason"] = "reader_loaded_but_no_predictions_completed"
        else:
            reader_evaluation["skipped_reason"] = "reader_unavailable"
    elif model_eval_candidates:
        reader_evaluation["skipped_reason"] = "SKIP_MODEL_EVAL set"

    per_example_baseline_rows = []
    for row in baseline_rows:
        per_example_baseline_rows.append(
            {
                "example_id": row["example_id"],
                "dataset": row["dataset"],
                "method": row["method"],
                "requested_budget_ratio": row["requested_budget_ratio"],
                "achieved_reader_visible_length_ratio": round_or_none(row["achieved_reader_visible_length_ratio"], 6),
                "budget_error_abs": round_or_none(row["budget_error_abs"], 6),
                "target_budget_tokens": row["target_budget_tokens"],
                "achieved_tokens": row["achieved_tokens"],
                "overlap_recall_vs_source": round_or_none(row["overlap_recall_vs_source"], 6),
                "em": round_or_none(row["em"], 6),
                "f1": round_or_none(row["f1"], 6),
                "qa_score_delta_em": round_or_none(row["qa_score_delta_em"], 6),
                "qa_score_delta_f1": round_or_none(row["qa_score_delta_f1"], 6),
                "runtime_seconds": round_or_none(row["runtime_seconds"], 6),
                "valid_output": row["valid_output"],
                "prediction": row["prediction"],
            }
        )

    internal_rows = []
    for row in task02_prediction_rows:
        example_id = str(row.get("example_id"))
        method = str(row.get("control"))
        budget = round(float(row.get("nominal_ratio")), 4)
        if example_id not in example_ids or budget not in requested_budgets:
            continue
        internal_rows.append(
            {
                "example_id": example_id,
                "dataset": str(row.get("dataset", dataset_name)),
                "method": method,
                "requested_budget_ratio": budget,
                "achieved_reader_visible_length_ratio": parse_float(row.get("realized_ratio")),
                "budget_error_abs": abs(parse_float(row.get("realized_ratio")) - budget),
                "em": parse_float(row.get("em")),
                "f1": parse_float(row.get("f1")),
                "runtime_seconds": parse_float(row.get("latency_seconds")),
                "target_budget_tokens": parse_float(row.get("target_budget_tokens")),
                "achieved_tokens": parse_float(row.get("realized_context_tokens")),
                "valid_output": parse_bool(row.get("valid_output")),
                "base_no_compression_em": parse_float(
                    no_compression_reference.get(example_id, {}).get("em")
                ),
                "base_no_compression_f1": parse_float(
                    no_compression_reference.get(example_id, {}).get("f1")
                ),
            }
        )
    for row in internal_rows:
        row["qa_delta_em"] = (
            row["em"] - row["base_no_compression_em"]
            if row["em"] is not None and row["base_no_compression_em"] is not None
            else None
        )
        row["qa_delta_f1"] = (
            row["f1"] - row["base_no_compression_f1"]
            if row["f1"] is not None and row["base_no_compression_f1"] is not None
            else None
        )

    method_budget_summary = []
    summary_groups = defaultdict(list)
    for row in baseline_rows:
        summary_groups[(row["method"], row["requested_budget_ratio"])].append(row)
    for row in internal_rows:
        summary_groups[(row["method"], row["requested_budget_ratio"])].append(row)

    task05_retention_map = {}
    for row in task05_retention_rows:
        try:
            key = (str(row.get("dataset")), str(row.get("method")), round(float(row.get("nominal_ratio")), 4))
            task05_retention_map[key] = parse_float(
                choose_first_present(row, ["mean_realized_retention", "realized_retention", "retention"])
            )
        except Exception:
            continue

    for (method, budget), rows in sorted(summary_groups.items(), key=lambda item: (item[0][0], item[0][1])):
        achieved_mean = mean([r["achieved_reader_visible_length_ratio"] for r in rows])
        budget_error_mean = mean([r["budget_error_abs"] for r in rows])
        f1_mean = mean([r.get("f1") for r in rows if r.get("f1") is not None])
        qa_delta_f1_mean = mean([r.get("qa_score_delta_f1", r.get("qa_delta_f1")) for r in rows if r.get("qa_score_delta_f1", r.get("qa_delta_f1")) is not None])
        runtime_mean = mean([r.get("runtime_seconds") for r in rows if r.get("runtime_seconds") is not None])
        comparison_row = {
            "dataset": dataset_name,
            "method": method,
            "requested_budget_ratio": budget,
            "n_examples": len(rows),
            "mean_achieved_ratio": round_or_none(achieved_mean, 6),
            "mean_budget_error_abs": round_or_none(budget_error_mean, 6),
            "mean_overlap_recall_vs_source": round_or_none(
                mean([r.get("overlap_recall_vs_source") for r in rows if r.get("overlap_recall_vs_source") is not None]),
                6,
            ),
            "mean_f1": round_or_none(f1_mean, 6),
            "mean_qa_score_delta_f1": round_or_none(qa_delta_f1_mean, 6),
            "mean_runtime_seconds": round_or_none(runtime_mean, 6),
            "qa_metrics_available": any(
                (r.get("f1") is not None) or (r.get("qa_score_delta_f1") is not None) or (r.get("qa_delta_f1") is not None)
                for r in rows
            ),
            "cached_retention_from_task05": round_or_none(
                task05_retention_map.get((dataset_name, method, budget)),
                6,
            ),
        }
        method_budget_summary.append(comparison_row)

    control_table = []
    for row in baseline_rows:
        control_table.append(
            {
                "dataset": row["dataset"],
                "example_id": row["example_id"],
                "method": row["method"],
                "requested_budget_ratio": row["requested_budget_ratio"],
                "achieved_ratio": round_or_none(row["achieved_reader_visible_length_ratio"], 6),
                "budget_error_abs": round_or_none(row["budget_error_abs"], 6),
                "qa_delta_f1": round_or_none(row["qa_score_delta_f1"], 6),
                "qa_delta_em": round_or_none(row["qa_score_delta_em"], 6),
                "downstream_quality_available": row["f1"] is not None,
            }
        )
    for row in internal_rows:
        control_table.append(
            {
                "dataset": row["dataset"],
                "example_id": row["example_id"],
                "method": row["method"],
                "requested_budget_ratio": row["requested_budget_ratio"],
                "achieved_ratio": round_or_none(row["achieved_reader_visible_length_ratio"], 6),
                "budget_error_abs": round_or_none(row["budget_error_abs"], 6),
                "qa_delta_f1": round_or_none(row["qa_delta_f1"], 6),
                "qa_delta_em": round_or_none(row["qa_delta_em"], 6),
                "downstream_quality_available": row["f1"] is not None,
            }
        )

    baseline_out_path = task_dir / "baseline_per_example_results.jsonl"
    method_summary_path = task_dir / "method_budget_summary.csv"
    control_table_path = task_dir / "control_table.csv"

    write_jsonl(baseline_out_path, per_example_baseline_rows)
    write_csv(method_summary_path, method_budget_summary, list(method_budget_summary[0].keys()) if method_budget_summary else [])
    write_csv(control_table_path, control_table, list(control_table[0].keys()) if control_table else [])

    research_seed = maybe_make_research_seed(control_table, baseline_method)
    if research_seed:
        if isinstance(research_seed, list):
            write_json(task_dir / "research_seeds.json", research_seed)
        else:
            write_json(task_dir / "research_seed.json", research_seed)

    results = {
        "status": "completed",
        "success": True,
        "task_type": "baseline",
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "baseline_method": baseline_method,
        "dataset_slice": {
            "dataset": dataset_name,
            "n_examples": len(slice_examples),
            "example_id_sample": sorted(list(example_ids))[:10],
        },
        "requested_budgets": requested_budgets,
        "artifacts": {
            "baseline_per_example_results": baseline_out_path.name,
            "method_budget_summary": method_summary_path.name,
            "control_table": control_table_path.name,
        },
        "available_artifact_schema": {
            "benchmark_columns": available_artifacts["benchmark_columns"],
            "sentence_bundle_columns": available_artifacts["sentence_bundle_columns"],
            "task04_experiment_columns": task04_columns,
            "task02_aggregate_columns": task02_aggregate_columns,
            "task05_retention_columns": task05_retention_columns,
        },
        "recovery_sources": {
            "task04_present": available_artifacts["task04_present"],
            "task05_present": available_artifacts["task05_present"],
            "task04_context_rows": len(task04_context_rows),
            "task04_table_rows": len(task04_table_rows),
            "task02_prediction_rows": len(task02_prediction_rows),
        },
        "reader_evaluation": reader_evaluation,
        "baseline_summary": method_budget_summary,
        "qa_coverage": {
            "baseline_with_qa": sum(row["f1"] is not None for row in baseline_rows),
            "baseline_total": len(baseline_rows),
            "internal_with_qa": sum(row["f1"] is not None for row in internal_rows),
            "internal_total": len(internal_rows),
        },
        "notes": [],
    }
    if any(row["f1"] is None for row in baseline_rows):
        results["notes"].append(
            "Some baseline QA fields remain null because no cached QA existed and local reader evaluation was unavailable or incomplete."
        )
    if research_seed:
        if isinstance(research_seed, list):
            results["research_seeds"] = research_seed
        else:
            results["research_seed"] = research_seed

    write_json(task_dir / "results.json", results)
    safe_print(f"Wrote {baseline_out_path.name}, {method_summary_path.name}, {control_table_path.name}, results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "success": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(error_payload["error"])
        raise