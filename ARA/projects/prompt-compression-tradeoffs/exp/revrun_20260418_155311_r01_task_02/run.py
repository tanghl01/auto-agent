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
import importlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import re
import statistics
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_OK = True


def safe_print(*args, **kwargs):
    global PRINT_OK
    if not PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def ensure_json(path: Path, payload: dict):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def find_project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here.parent] + list(here.parents):
        if parent.name == "prompt-compression-tradeoffs":
            return parent
        if (parent / "revision_round_1_task_plan.json").exists():
            return parent
    return here.parent


PROJECT_ROOT = find_project_root()
CURRENT_DIR = Path(__file__).resolve().parent
TASK_PARENT = CURRENT_DIR.parent


def discover_artifact_file(filename: str) -> Optional[Path]:
    candidates = [
        CURRENT_DIR / filename,
        TASK_PARENT / "rev01_task_02" / filename,
        TASK_PARENT / "rev01_task_01" / filename,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    for candidate in sorted(TASK_PARENT.glob(f"*/{filename}")):
        if candidate.exists():
            return candidate
    return None


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def iter_jsonl(path: Path) -> Iterable[dict]:
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} of {path}: {exc}") from exc


def infer_model_name() -> str:
    default_model = "Qwen/Qwen2.5-0.5B-Instruct"
    result_paths = [
        TASK_PARENT / "rev01_task_01" / "results.json",
        TASK_PARENT / "rev01_task_02" / "results.json",
    ]
    for path in result_paths:
        if not path.exists():
            continue
        try:
            payload = load_json(path)
        except Exception:
            continue
        model = payload.get("model")
        if isinstance(model, str) and model.strip():
            return model.strip()
    return default_model


def package_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def signature_kwargs(callable_obj) -> Optional[set]:
    try:
        return set(inspect.signature(callable_obj).parameters)
    except Exception:
        return None


TOKENIZER = None
MODEL = None
TORCH = None
TRANSFORMERS = None


def load_runtime_modules() -> dict:
    runtime = {
        "python": sys.version.split()[0],
        "packages": {name: package_version(name) for name in ["torch", "transformers", "datasets", "numpy", "pandas"]},
    }
    return runtime


def load_model_stack(model_name: str):
    global TOKENIZER, MODEL, TORCH, TRANSFORMERS
    TORCH = importlib.import_module("torch")
    TRANSFORMERS = importlib.import_module("transformers")
    auto_tokenizer = getattr(TRANSFORMERS, "AutoTokenizer")
    auto_model = getattr(TRANSFORMERS, "AutoModelForCausalLM")

    tokenizer_kwargs = {}
    model_kwargs = {}

    tokenizer_sig = signature_kwargs(auto_tokenizer.from_pretrained)
    if tokenizer_sig and "trust_remote_code" in tokenizer_sig:
        tokenizer_kwargs["trust_remote_code"] = True

    device = "cuda" if TORCH.cuda.is_available() else "cpu"
    torch_dtype = None
    if device == "cuda":
        if hasattr(TORCH, "float16"):
            torch_dtype = TORCH.float16

    model_sig = signature_kwargs(auto_model.from_pretrained)
    if model_sig:
        if "trust_remote_code" in model_sig:
            model_kwargs["trust_remote_code"] = True
        if torch_dtype is not None and "torch_dtype" in model_sig:
            model_kwargs["torch_dtype"] = torch_dtype
        if device == "cuda" and "device_map" in model_sig:
            model_kwargs["device_map"] = "auto"

    safe_print(f"[load] tokenizer={model_name}")
    TOKENIZER = auto_tokenizer.from_pretrained(model_name, **tokenizer_kwargs)
    if TOKENIZER.pad_token_id is None:
        if getattr(TOKENIZER, "eos_token", None) is not None:
            TOKENIZER.pad_token = TOKENIZER.eos_token
        elif getattr(TOKENIZER, "unk_token", None) is not None:
            TOKENIZER.pad_token = TOKENIZER.unk_token

    safe_print(f"[load] model={model_name} device={device}")
    MODEL = auto_model.from_pretrained(model_name, **model_kwargs)
    if device != "cuda":
        MODEL.to(device)
    MODEL.eval()
    return device


def token_ids(text: str) -> List[int]:
    encoded = TOKENIZER(text, add_special_tokens=False)
    return list(encoded["input_ids"])


def token_count(text: str) -> int:
    return len(token_ids(text))


def decode_tokens(ids: Sequence[int]) -> str:
    return TOKENIZER.decode(list(ids), skip_special_tokens=True).strip()


def clip_to_budget(text: str, budget_tokens: int) -> str:
    if budget_tokens <= 0:
        return ""
    ids = token_ids(text)
    if len(ids) <= budget_tokens:
        return text.strip()
    clipped = decode_tokens(ids[:budget_tokens]).strip()
    return clipped if clipped else decode_tokens(ids[: max(1, budget_tokens)])


def normalize_text(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def split_sentences(text: str) -> List[str]:
    chunks = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    sentences = [chunk.strip() for chunk in chunks if chunk.strip()]
    return sentences if sentences else ([text.strip()] if text.strip() else [])


def lexical_counter(text: str) -> Counter:
    return Counter(normalize_text(text).split())


def exact_match(prediction: str, references: Sequence[str]) -> float:
    norm_prediction = normalize_text(prediction)
    if not norm_prediction:
        return 0.0
    for reference in references:
        if norm_prediction == normalize_text(reference):
            return 1.0
    return 0.0


def f1_score(prediction: str, references: Sequence[str]) -> float:
    pred_tokens = normalize_text(prediction).split()
    if not pred_tokens:
        return 0.0
    best = 0.0
    pred_counts = Counter(pred_tokens)
    for reference in references:
        ref_tokens = normalize_text(reference).split()
        if not ref_tokens:
            continue
        overlap = sum((pred_counts & Counter(ref_tokens)).values())
        if overlap == 0:
            continue
        precision = overlap / max(1, len(pred_tokens))
        recall = overlap / max(1, len(ref_tokens))
        score = (2.0 * precision * recall) / max(1e-12, precision + recall)
        if score > best:
            best = score
    return best


def rouge_n_f1(prediction: str, reference: str, n: int = 1) -> float:
    pred_tokens = normalize_text(prediction).split()
    ref_tokens = normalize_text(reference).split()
    if len(pred_tokens) < n or len(ref_tokens) < n:
        return 0.0

    def ngrams(tokens: List[str], size: int) -> Counter:
        return Counter(tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1))

    pred_counts = ngrams(pred_tokens, n)
    ref_counts = ngrams(ref_tokens, n)
    overlap = sum((pred_counts & ref_counts).values())
    if overlap == 0:
        return 0.0
    precision = overlap / max(1, sum(pred_counts.values()))
    recall = overlap / max(1, sum(ref_counts.values()))
    return (2.0 * precision * recall) / max(1e-12, precision + recall)


def rouge_l_f1(prediction: str, reference: str) -> float:
    pred_tokens = normalize_text(prediction).split()
    ref_tokens = normalize_text(reference).split()
    if not pred_tokens or not ref_tokens:
        return 0.0
    dp = [0] * (len(ref_tokens) + 1)
    for pred_token in pred_tokens:
        prev = 0
        for index, ref_token in enumerate(ref_tokens, start=1):
            current = dp[index]
            if pred_token == ref_token:
                dp[index] = prev + 1
            else:
                dp[index] = max(dp[index], dp[index - 1])
            prev = current
    lcs = dp[-1]
    precision = lcs / max(1, len(pred_tokens))
    recall = lcs / max(1, len(ref_tokens))
    return (2.0 * precision * recall) / max(1e-12, precision + recall)


def build_chat_prompt(system_text: str, user_text: str) -> str:
    if hasattr(TOKENIZER, "apply_chat_template"):
        try:
            return TOKENIZER.apply_chat_template(
                [{"role": "system", "content": system_text}, {"role": "user", "content": user_text}],
                tokenize=False,
                add_generation_prompt=True,
            )
        except Exception:
            pass
    return f"System: {system_text}\nUser: {user_text}\nAssistant:"


def generate_text(system_text: str, user_text: str, max_new_tokens: int) -> Tuple[str, int, int, float]:
    prompt = build_chat_prompt(system_text, user_text)
    encoded = TOKENIZER(prompt, return_tensors="pt", truncation=True)
    device = next(MODEL.parameters()).device
    encoded = {key: value.to(device) for key, value in encoded.items()}
    prompt_tokens = int(encoded["input_ids"].shape[1])

    generate_sig = signature_kwargs(MODEL.generate)
    kwargs = {
        "max_new_tokens": max_new_tokens,
        "do_sample": False,
    }
    if generate_sig:
        if "pad_token_id" in generate_sig:
            kwargs["pad_token_id"] = TOKENIZER.pad_token_id
        if "eos_token_id" in generate_sig:
            kwargs["eos_token_id"] = TOKENIZER.eos_token_id
        if "use_cache" in generate_sig:
            kwargs["use_cache"] = True

    start = time.time()
    with TORCH.no_grad():
        outputs = MODEL.generate(**encoded, **kwargs)
    latency = time.time() - start
    completion_tokens = int(outputs.shape[1] - prompt_tokens)
    text = decode_tokens(outputs[0][prompt_tokens:])
    return text, prompt_tokens, completion_tokens, latency


def parse_prompt_record(record: dict) -> Optional[dict]:
    available_keys = set(record)
    prompt_text = record.get("prompt_text")
    reference_text = record.get("reference_text")
    task_type = record.get("task_type")
    if not isinstance(prompt_text, str) or not isinstance(reference_text, str) or not isinstance(task_type, str):
        return None

    example = {
        "available_keys": sorted(available_keys),
        "example_id": str(record.get("example_id", record.get("prompt_id", "unknown"))),
        "prompt_id": str(record.get("prompt_id", "")),
        "benchmark_key": str(record.get("benchmark_key", "")),
        "dataset_name": str(record.get("dataset_name", "")),
        "dataset_split": str(record.get("dataset_split", "")),
        "task_type": task_type,
        "reference_text": reference_text,
        "prompt_text": prompt_text,
    }

    if task_type == "qa":
        match = re.search(
            r"Context:\s*\n(?P<context>.*?)\n\nQuestion:\s*(?P<question>.*?)\n\n",
            prompt_text,
            flags=re.DOTALL,
        )
        if not match:
            return None
        example["source_text"] = match.group("context").strip()
        example["query_text"] = match.group("question").strip()
    elif task_type == "summarization":
        match = re.search(r"Document:\s*\n(?P<document>.*?)(?:\n\n|\Z)", prompt_text, flags=re.DOTALL)
        if not match:
            return None
        example["source_text"] = match.group("document").strip()
        example["query_text"] = ""
    else:
        return None
    return example


def load_examples(manifest_path: Path) -> Tuple[List[dict], dict]:
    records = list(iter_jsonl(manifest_path))
    manifest_keys = sorted({key for record in records for key in record})
    parsed = []
    skipped = defaultdict(int)
    for record in records:
        example = parse_prompt_record(record)
        if example is None:
            skipped[str(record.get("task_type", "unknown"))] += 1
            continue
        parsed.append(example)
    parsed.sort(key=lambda item: (item["task_type"], item["example_id"]))
    return parsed, {"manifest_keys": manifest_keys, "skipped_by_task": dict(skipped), "row_count": len(records)}


def choose_compact_slice(examples: Sequence[dict], max_per_task: int = 8) -> List[dict]:
    by_task = defaultdict(list)
    for example in examples:
        by_task[example["task_type"]].append(example)

    selected = []
    for task_type, items in sorted(by_task.items()):
        items = sorted(items, key=lambda item: (token_count(item["source_text"]), item["example_id"]))
        if len(items) <= max_per_task:
            chosen = items
        else:
            chosen = []
            last_index = len(items) - 1
            for step in range(max_per_task):
                position = round(step * last_index / max(1, max_per_task - 1))
                chosen.append(items[position])
            deduped = []
            seen_ids = set()
            for item in chosen:
                if item["example_id"] not in seen_ids:
                    deduped.append(item)
                    seen_ids.add(item["example_id"])
            fill_index = 0
            while len(deduped) < max_per_task and fill_index < len(items):
                item = items[fill_index]
                if item["example_id"] not in seen_ids:
                    deduped.append(item)
                    seen_ids.add(item["example_id"])
                fill_index += 1
            chosen = deduped[:max_per_task]
        selected.extend(chosen)
    return selected


def sentence_scores(text: str, query_text: str) -> List[dict]:
    sentences = split_sentences(text)
    if not sentences:
        return []
    global_counts = Counter()
    sentence_counters = []
    for sentence in sentences:
        counts = lexical_counter(sentence)
        sentence_counters.append(counts)
        global_counts.update(counts)
    query_counts = lexical_counter(query_text)
    num_sentences = len(sentences)
    scored = []
    for index, sentence in enumerate(sentences):
        counts = sentence_counters[index]
        unique_tokens = list(counts)
        idf_mass = 0.0
        for token in unique_tokens:
            df = global_counts[token]
            idf_mass += math.log(1.0 + (num_sentences / max(1.0, df)))
        overlap = sum((counts & query_counts).values())
        position_bias = 1.0 / (1.0 + index)
        length_penalty = math.sqrt(max(1, token_count(sentence)))
        score_control_value = (3.0 * overlap) + (0.35 * idf_mass) + (0.15 * position_bias)
        llmlingua_style_value = (4.0 * overlap) + (0.65 * idf_mass) + (0.20 * position_bias) + (0.10 * length_penalty)
        scored.append(
            {
                "index": index,
                "sentence": sentence,
                "token_count": max(1, token_count(sentence)),
                "score_control": score_control_value,
                "saliency_budgeted": llmlingua_style_value,
            }
        )
    return scored


def compress_by_ranked_sentences(text: str, query_text: str, budget_tokens: int, score_key: str) -> str:
    scored = sentence_scores(text, query_text)
    if not scored:
        return clip_to_budget(text, budget_tokens)
    ranked = sorted(scored, key=lambda item: (item[score_key], -item["index"]), reverse=True)
    kept = []
    used_tokens = 0
    for item in ranked:
        sentence_tokens = item["token_count"]
        if used_tokens == 0 or used_tokens + sentence_tokens <= budget_tokens:
            kept.append(item)
            used_tokens += sentence_tokens
        if used_tokens >= budget_tokens:
            break
    if not kept:
        kept = [ranked[0]]
    ordered = " ".join(entry["sentence"] for entry in sorted(kept, key=lambda item: item["index"]))
    return clip_to_budget(ordered, budget_tokens)


def compress_select_first(text: str, budget_tokens: int) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return clip_to_budget(text, budget_tokens)
    pieces = []
    for sentence in sentences:
        candidate = " ".join(pieces + [sentence]).strip()
        if pieces and token_count(candidate) > budget_tokens:
            break
        pieces.append(sentence)
        if token_count(candidate) >= budget_tokens:
            break
    return clip_to_budget(" ".join(pieces).strip(), budget_tokens)


def compress_extractive(text: str, query_text: str, budget_tokens: int) -> str:
    return compress_by_ranked_sentences(text, query_text, budget_tokens, "saliency_budgeted")


def compress_score_control(text: str, query_text: str, budget_tokens: int) -> str:
    return compress_by_ranked_sentences(text, query_text, budget_tokens, "score_control")


def compress_saliency_budgeted(text: str, query_text: str, budget_tokens: int) -> str:
    sentences = sentence_scores(text, query_text)
    if not sentences:
        return clip_to_budget(text, budget_tokens)
    sentence_rank = sorted(sentences, key=lambda item: (item["saliency_budgeted"], -item["index"]), reverse=True)
    kept_text = []
    used_tokens = 0
    for item in sentence_rank:
        words = item["sentence"].split()
        if not words:
            continue
        target_words = len(words)
        if used_tokens + item["token_count"] > budget_tokens:
            remaining = max(1, budget_tokens - used_tokens)
            proportion = max(0.20, min(1.0, remaining / max(1, item["token_count"])))
            target_words = max(1, round(len(words) * proportion))
        query_terms = set(normalize_text(query_text).split())
        word_scores = []
        for word_index, word in enumerate(words):
            normalized = normalize_text(word)
            is_query = 1.0 if normalized in query_terms and normalized else 0.0
            rarity = 1.0 / (1.0 + word_index)
            score = (3.0 * is_query) + rarity
            word_scores.append((score, word_index, word))
        selected_positions = {position for _, position, _ in sorted(word_scores, key=lambda item: (item[0], -item[1]), reverse=True)[:target_words]}
        reduced_words = [word for idx, word in enumerate(words) if idx in selected_positions]
        if not reduced_words:
            reduced_words = words[:1]
        reduced_sentence = " ".join(reduced_words)
        kept_text.append((item["index"], reduced_sentence))
        used_tokens = token_count(" ".join(piece for _, piece in kept_text))
        if used_tokens >= budget_tokens:
            break
    ordered_text = " ".join(text for _, text in sorted(kept_text, key=lambda item: item[0]))
    return clip_to_budget(ordered_text, budget_tokens)


def compress_abstractive(text: str, query_text: str, budget_tokens: int) -> Tuple[str, int, int, float]:
    max_new_tokens = max(24, min(128, budget_tokens + 16))
    user_text = f"Target about {budget_tokens} tokens.\n"
    if query_text:
        user_text += f"Preserve information needed to answer: {query_text}\n\n"
    user_text += f"Text:\n{text}\n\nCompressed text only."
    compressed, in_tokens, out_tokens, latency = generate_text(
        "Compress the text faithfully. Keep important facts and avoid adding new facts.",
        user_text,
        max_new_tokens=max_new_tokens,
    )
    final_text = clip_to_budget(compressed if compressed else text, budget_tokens)
    return final_text, in_tokens, out_tokens, latency


def compress_hybrid(text: str, query_text: str, budget_tokens: int) -> Tuple[str, int, int, float]:
    preliminary_budget = max(budget_tokens, int(round(budget_tokens * 1.5)))
    extractive = compress_extractive(text, query_text, preliminary_budget)
    return compress_abstractive(extractive, query_text, budget_tokens)


def apply_compressor(method: str, source_text: str, query_text: str, target_ratio: float) -> dict:
    source_tokens = max(1, token_count(source_text))
    if method == "uncompressed":
        budget_tokens = source_tokens
    else:
        budget_tokens = max(16, int(round(source_tokens * target_ratio)))
    if budget_tokens > source_tokens:
        budget_tokens = source_tokens

    compress_input_tokens = 0
    compress_output_tokens = 0
    compress_latency = 0.0
    if method == "uncompressed":
        compressed = source_text
    elif method == "extractive":
        compressed = compress_extractive(source_text, query_text, budget_tokens)
    elif method == "abstractive":
        compressed, compress_input_tokens, compress_output_tokens, compress_latency = compress_abstractive(source_text, query_text, budget_tokens)
    elif method == "hybrid":
        compressed, compress_input_tokens, compress_output_tokens, compress_latency = compress_hybrid(source_text, query_text, budget_tokens)
    elif method == "saliency_budgeted":
        compressed = compress_saliency_budgeted(source_text, query_text, budget_tokens)
    elif method == "score_control":
        compressed = compress_score_control(source_text, query_text, budget_tokens)
    else:
        raise ValueError(f"Unknown method: {method}")

    compressed = clip_to_budget(compressed, budget_tokens)
    compressed_tokens = max(1, token_count(compressed))
    realized_ratio = compressed_tokens / max(1, source_tokens)
    return {
        "compressed_text": compressed,
        "source_tokens": source_tokens,
        "target_budget_tokens": budget_tokens,
        "compressed_source_tokens": compressed_tokens,
        "realized_retention_ratio": realized_ratio,
        "compress_in_tokens": compress_input_tokens,
        "compress_out_tokens": compress_output_tokens,
        "compress_latency_sec": compress_latency,
    }


def answer_task(example: dict, compressed_text: str) -> dict:
    task_type = example["task_type"]
    if task_type == "qa":
        system_text = "Answer the question using only the provided context. If the answer is missing, say unanswerable."
        user_text = f"Context:\n{compressed_text}\n\nQuestion: {example['query_text']}\n\nAnswer with a short phrase only."
        prediction, in_tokens, out_tokens, latency = generate_text(system_text, user_text, max_new_tokens=24)
        prediction = prediction.splitlines()[0].strip(" -*:\t")[:200]
        references = [example["reference_text"]]
        metrics = {
            "exact_match": exact_match(prediction, references),
            "qa_f1": f1_score(prediction, references),
            "rouge1": None,
            "rougeL": None,
            "primary_score": f1_score(prediction, references),
        }
    elif task_type == "summarization":
        system_text = "Write a faithful concise summary of the document."
        user_text = f"Document:\n{compressed_text}\n\nWrite a concise summary."
        prediction, in_tokens, out_tokens, latency = generate_text(system_text, user_text, max_new_tokens=64)
        prediction = prediction.splitlines()[0].strip()[:400]
        reference = example["reference_text"]
        rouge1 = rouge_n_f1(prediction, reference, n=1)
        rouge_l = rouge_l_f1(prediction, reference)
        metrics = {
            "exact_match": None,
            "qa_f1": None,
            "rouge1": rouge1,
            "rougeL": rouge_l,
            "primary_score": (rouge1 + rouge_l) / 2.0,
        }
    else:
        raise ValueError(f"Unsupported task type: {task_type}")
    return {
        "prediction": prediction,
        "answer_in_tokens": in_tokens,
        "answer_out_tokens": out_tokens,
        "answer_latency_sec": latency,
        **metrics,
    }


def float_mean(values: Iterable[Optional[float]]) -> Optional[float]:
    cleaned = [float(value) for value in values if value is not None]
    if not cleaned:
        return None
    return sum(cleaned) / len(cleaned)


def summarize_results(records: Sequence[dict]) -> List[dict]:
    uncompressed_scores = {}
    for record in records:
        if record["method"] == "uncompressed":
            uncompressed_scores[(record["task_type"], record["example_id"])] = record.get("primary_score")

    grouped = defaultdict(list)
    for record in records:
        key = (record["task_type"], record["method"], record["target_ratio"])
        grouped[key].append(record)

    summary_rows = []
    for key in sorted(grouped):
        task_type, method, target_ratio = key
        rows = grouped[key]
        retained_performance = []
        for row in rows:
            baseline = uncompressed_scores.get((row["task_type"], row["example_id"]))
            score = row.get("primary_score")
            if baseline is not None and baseline > 0 and score is not None:
                retained_performance.append(score / baseline)
        summary_rows.append(
            {
                "task_type": task_type,
                "method": method,
                "target_ratio": target_ratio,
                "n_examples": len(rows),
                "mean_primary_score": float_mean(row.get("primary_score") for row in rows),
                "mean_exact_match": float_mean(row.get("exact_match") for row in rows),
                "mean_qa_f1": float_mean(row.get("qa_f1") for row in rows),
                "mean_rouge1": float_mean(row.get("rouge1") for row in rows),
                "mean_rougeL": float_mean(row.get("rougeL") for row in rows),
                "mean_realized_input_tokens": float_mean(row.get("total_input_tokens") for row in rows),
                "mean_realized_output_tokens": float_mean(row.get("total_output_tokens") for row in rows),
                "mean_total_token_cost": float_mean(row.get("total_token_cost") for row in rows),
                "mean_realized_retention_ratio": float_mean(row.get("realized_retention_ratio") for row in rows),
                "mean_retained_performance_ratio": float_mean(retained_performance),
            }
        )
    return summary_rows


def write_csv(path: Path, rows: Sequence[dict]):
    rows = list(rows)
    if not rows:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return
    fieldnames = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_jsonl(path: Path, rows: Sequence[dict]):
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def dynamic_metric_columns_from_summary(rows: Sequence[dict]) -> dict:
    if not rows:
        return {"metric_columns": [], "metric_families": {}}
    keys = list(rows[0].keys())
    metric_columns = [
        key
        for key in keys
        if key.startswith("mean_") or key.endswith("_ratio") or key in {"target_ratio", "n_examples"}
    ]
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matches = sorted(key for key in keys if key.startswith(prefix))
        if matches:
            families[prefix] = matches
    return {"metric_columns": metric_columns, "metric_families": families}


def main():
    runtime = load_runtime_modules()
    manifest_path = discover_artifact_file("prompt_manifest.jsonl")
    if manifest_path is None:
        raise FileNotFoundError("Could not locate prompt_manifest.jsonl in the released artifact directories.")

    safe_print(f"[inspect] manifest={manifest_path}")
    examples, inspection = load_examples(manifest_path)
    if not examples:
        raise ValueError("No parseable QA or summarization examples were found in the released prompt manifest.")

    model_name = infer_model_name()
    device = load_model_stack(model_name)

    selected_examples = choose_compact_slice(examples, max_per_task=8)
    safe_print(f"[slice] selected={len(selected_examples)} examples")

    methods = ["uncompressed", "extractive", "abstractive", "hybrid", "saliency_budgeted", "score_control"]
    target_ratios = [1.0, 0.35, 0.55]
    budgeted_methods = [method for method in methods if method != "uncompressed"]

    spec = {
        "task": "compact_strong_baseline_matched_budget_evaluation",
        "project_root": str(PROJECT_ROOT),
        "artifact_manifest": str(manifest_path),
        "model_name": model_name,
        "device": device,
        "compact_slice": {
            "max_examples_per_task": 8,
            "selected_task_types": sorted({example["task_type"] for example in selected_examples}),
            "selected_example_ids": [example["example_id"] for example in selected_examples],
            "selection_rule": "Evenly spaced by source token length within each supported task family.",
        },
        "budget_enforcement": {
            "target_ratios": [0.35, 0.55],
            "realized_budget_definition": "Compressed source token count divided by original source token count, clipped not to exceed original length.",
            "matched_budget_rule": "Every compressor receives the same target source-token budget per example for each target ratio.",
        },
        "methods": {
            "extractive": {
                "type": "paper_baseline",
                "chunking_unit": "sentence",
                "model_usage": "no generative compression model; same answer model downstream",
                "hyperparameters": {"ranking_key": "saliency_budgeted sentence score", "min_budget_tokens": 16},
            },
            "abstractive": {
                "type": "paper_baseline",
                "chunking_unit": "full source text",
                "model_usage": "same local causal LM for compression and task inference",
                "hyperparameters": {"compression_max_new_tokens": "min(128, budget+16) with floor 24"},
            },
            "hybrid": {
                "type": "paper_baseline",
                "chunking_unit": "sentence then abstractive rewrite",
                "model_usage": "same local causal LM for compression and task inference",
                "hyperparameters": {"preliminary_budget_multiplier": 1.5},
            },
            "saliency_budgeted": {
                "type": "modern_public_lightweight_baseline",
                "description": "LLMLingua-style lightweight saliency compressor reimplemented with sentence saliency ranking plus token-aware within-sentence pruning under a hard realized budget.",
                "chunking_unit": "sentence with within-sentence word pruning",
                "model_usage": "no generative compression model; same local causal LM only for downstream task inference",
                "hyperparameters": {
                    "sentence_score": "4*query_overlap + 0.65*idf_mass + 0.20*position_bias + 0.10*sqrt(sentence_tokens)",
                    "word_score": "3*query_term_match + inverse_position",
                    "min_budget_tokens": 16,
                },
            },
            "score_control": {
                "type": "explicit_non_generative_control",
                "description": "Deterministic score-based sentence selector with full lexical scoring details.",
                "chunking_unit": "sentence",
                "model_usage": "no generative compression model; same local causal LM only for downstream task inference",
                "hyperparameters": {
                    "sentence_score": "3*query_overlap + 0.35*idf_mass + 0.15*position_bias",
                    "selection": "greedy by descending score under token budget, then restore source order",
                    "min_budget_tokens": 16,
                },
            },
            "uncompressed": {
                "type": "reference_control",
                "chunking_unit": "none",
                "model_usage": "same local causal LM only for downstream task inference",
                "hyperparameters": {},
            },
        },
        "artifact_schema_inspection": inspection,
        "runtime": runtime,
    }
    ensure_json(CURRENT_DIR / "baseline_spec.json", spec)

    records = []
    total_runs = len(selected_examples) * (1 + len(budgeted_methods) * 2)
    run_index = 0
    for example in selected_examples:
        for method in methods:
            ratios = [1.0] if method == "uncompressed" else [0.35, 0.55]
            for target_ratio in ratios:
                run_index += 1
                safe_print(
                    f"[run] {run_index}/{total_runs} task={example['task_type']} example={example['example_id']} method={method} ratio={target_ratio:.2f}"
                )
                try:
                    compressed = apply_compressor(method, example["source_text"], example["query_text"], target_ratio)
                    answer = answer_task(example, compressed["compressed_text"])
                    record = {
                        "example_id": example["example_id"],
                        "prompt_id": example["prompt_id"],
                        "benchmark_key": example["benchmark_key"],
                        "dataset_name": example["dataset_name"],
                        "dataset_split": example["dataset_split"],
                        "task_type": example["task_type"],
                        "method": method,
                        "target_ratio": target_ratio,
                        "prompt_text": example["prompt_text"],
                        "query_text": example["query_text"],
                        "reference_text": example["reference_text"],
                        "source_text_preview": example["source_text"][:240],
                        "compressed_source_preview": compressed["compressed_text"][:240],
                        "source_tokens": compressed["source_tokens"],
                        "target_budget_tokens": compressed["target_budget_tokens"],
                        "compressed_source_tokens": compressed["compressed_source_tokens"],
                        "realized_retention_ratio": compressed["realized_retention_ratio"],
                        "compress_in_tokens": compressed["compress_in_tokens"],
                        "compress_out_tokens": compressed["compress_out_tokens"],
                        "compress_latency_sec": compressed["compress_latency_sec"],
                        "prediction": answer["prediction"],
                        "answer_in_tokens": answer["answer_in_tokens"],
                        "answer_out_tokens": answer["answer_out_tokens"],
                        "answer_latency_sec": answer["answer_latency_sec"],
                        "total_input_tokens": compressed["compress_in_tokens"] + answer["answer_in_tokens"],
                        "total_output_tokens": compressed["compress_out_tokens"] + answer["answer_out_tokens"],
                        "total_token_cost": compressed["compress_in_tokens"]
                        + compressed["compress_out_tokens"]
                        + answer["answer_in_tokens"]
                        + answer["answer_out_tokens"],
                        "exact_match": answer["exact_match"],
                        "qa_f1": answer["qa_f1"],
                        "rouge1": answer["rouge1"],
                        "rougeL": answer["rougeL"],
                        "primary_score": answer["primary_score"],
                    }
                except Exception as exc:
                    record = {
                        "example_id": example["example_id"],
                        "task_type": example["task_type"],
                        "method": method,
                        "target_ratio": target_ratio,
                        "error": str(exc),
                        "traceback": traceback.format_exc(limit=2),
                    }
                records.append(record)

    write_jsonl(CURRENT_DIR / "baseline_eval_results.jsonl", records)
    successful_records = [record for record in records if "error" not in record]
    summary_rows = summarize_results(successful_records)
    write_csv(CURRENT_DIR / "baseline_summary.csv", summary_rows)

    dynamic_summary = dynamic_metric_columns_from_summary(summary_rows)
    results = {
        "status": "ok" if successful_records else "error",
        "project_root": str(PROJECT_ROOT),
        "artifact_manifest": str(manifest_path),
        "model_name": model_name,
        "device": device,
        "runtime": runtime,
        "artifact_schema_inspection": inspection,
        "selected_examples": len(selected_examples),
        "task_types": sorted({example["task_type"] for example in selected_examples}),
        "methods": methods,
        "budgeted_methods": budgeted_methods,
        "target_ratios": [0.35, 0.55],
        "run_count": len(records),
        "successful_run_count": len(successful_records),
        "error_count": len(records) - len(successful_records),
        "summary_metric_columns": dynamic_summary["metric_columns"],
        "summary_metric_families": dynamic_summary["metric_families"],
        "files": {
            "baseline_eval_results_jsonl": "baseline_eval_results.jsonl",
            "baseline_summary_csv": "baseline_summary.csv",
            "baseline_spec_json": "baseline_spec.json",
            "results_json": "results.json",
        },
    }
    if successful_records:
        results["aggregate"] = {
            "mean_primary_score": float_mean(record.get("primary_score") for record in successful_records),
            "mean_total_token_cost": float_mean(record.get("total_token_cost") for record in successful_records),
            "mean_realized_retention_ratio": float_mean(record.get("realized_retention_ratio") for record in successful_records),
        }
    if len(successful_records) != len(records):
        results["errors_preview"] = [record for record in records if "error" in record][:10]
    ensure_json(CURRENT_DIR / "results.json", results)
    safe_print("[done] wrote baseline_eval_results.jsonl baseline_summary.csv baseline_spec.json results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        ensure_json(CURRENT_DIR / "results.json", payload)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        sys.exit(1)