#!/usr/bin/env python3
"""Run the version-pinned prompt-compression exploratory pilot."""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path

import torch
from datasets import DownloadConfig, load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer


HERE = Path(__file__).resolve().parents[1]


def load_config() -> dict:
    return json.loads((HERE / "pilot_config.json").read_text(encoding="utf-8"))


def normalize(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()


def qa_f1(prediction: str, answers: list[str]) -> float:
    predicted = Counter(normalize(prediction))
    best = 0.0
    for answer in answers:
        target = Counter(normalize(answer))
        overlap = sum((predicted & target).values())
        if overlap:
            precision = overlap / sum(predicted.values())
            recall = overlap / sum(target.values())
            best = max(best, 2 * precision * recall / (precision + recall))
    return best


def exact_match(prediction: str, answers: list[str]) -> float:
    predicted = " ".join(normalize(prediction))
    return float(any(predicted == " ".join(normalize(answer)) for answer in answers))


def rouge1(prediction: str, reference: str) -> float:
    return qa_f1(prediction, [reference])


def rouge_l(prediction: str, reference: str) -> float:
    left, right = normalize(prediction), normalize(reference)
    if not left or not right:
        return 0.0
    previous = [0] * (len(right) + 1)
    for left_token in left:
        current = [0]
        for index, right_token in enumerate(right, start=1):
            if left_token == right_token:
                current.append(previous[index - 1] + 1)
            else:
                current.append(max(current[-1], previous[index]))
        previous = current
    length = previous[-1]
    return 2 * length / (len(left) + len(right)) if length else 0.0


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [part.strip() for part in parts if part.strip()] or [text]


def token_ids(tokenizer, text: str) -> list[int]:
    return tokenizer(text, add_special_tokens=False)["input_ids"]


def clip_tokens(tokenizer, text: str, budget: int) -> str:
    ids = token_ids(tokenizer, text)
    return tokenizer.decode(ids[: max(1, budget)], skip_special_tokens=True).strip()


def query_aware_extractive(tokenizer, text: str, query: str, budget: int) -> str:
    units = sentences(text)
    query_terms = set(normalize(query))
    ranked = sorted(
        range(len(units)),
        key=lambda index: (
            len(query_terms & set(normalize(units[index]))),
            len(set(normalize(units[index]))),
            -index,
        ),
        reverse=True,
    )
    selected: list[int] = []
    for index in ranked:
        candidate = " ".join(units[i] for i in sorted(selected + [index]))
        if len(token_ids(tokenizer, candidate)) <= budget or not selected:
            selected.append(index)
        if len(token_ids(tokenizer, candidate)) >= budget:
            break
    combined = " ".join(units[index] for index in sorted(selected))
    return clip_tokens(tokenizer, combined, budget)


def compress(tokenizer, text: str, query: str, method: str, retained: float) -> dict:
    original_tokens = len(token_ids(tokenizer, text))
    budget = max(16, int(round(original_tokens * retained)))
    if method == "uncompressed":
        compressed = text
    elif method == "head_truncation":
        compressed = clip_tokens(tokenizer, text, budget)
    elif method == "query_aware_extractive":
        compressed = query_aware_extractive(tokenizer, text, query, budget)
    else:
        raise ValueError(f"unsupported compression method: {method}")
    compressed_tokens = len(token_ids(tokenizer, compressed))
    return {
        "text": compressed,
        "original_tokens": original_tokens,
        "compressed_tokens": compressed_tokens,
        "realized_retained_fraction": compressed_tokens / max(1, original_tokens),
    }


def load_examples(task: dict, seed: int, limit: int) -> list[dict]:
    dataset = load_dataset(
        task["dataset"],
        task["configuration"],
        split=task["split"],
        download_config=DownloadConfig(local_files_only=True),
    )
    if dataset._fingerprint != task["dataset_fingerprint"]:
        raise RuntimeError(
            f"dataset fingerprint mismatch for {task['dataset']}: "
            f"expected {task['dataset_fingerprint']}, found {dataset._fingerprint}"
        )
    dataset = dataset.shuffle(seed=seed)
    examples = []
    for row in dataset.select(range(min(limit, len(dataset)))):
        if task["task"] == "context_qa":
            examples.append(
                {
                    "id": row["id"],
                    "task": task["task"],
                    "source": row["context"],
                    "query": row["question"],
                    "answers": row["answers"]["text"],
                }
            )
        else:
            examples.append(
                {
                    "id": row["id"],
                    "task": task["task"],
                    "source": row["document"],
                    "query": "",
                    "answers": [row["summary"]],
                }
            )
    return examples


def render_prompt(tokenizer, example: dict, source: str) -> str:
    if example["task"] == "context_qa":
        user = f"Context:\n{source}\n\nQuestion: {example['query']}\n\nShort answer:"
        system = "Answer only from the supplied context using a short phrase."
    else:
        user = f"Document:\n{source}\n\nOne-sentence summary:"
        system = "Write one faithful and concise sentence."
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if getattr(tokenizer, "chat_template", None):
        return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return f"System: {system}\nUser: {user}\nAssistant:"


def generate(model, tokenizer, prompt: str, maximum_new_tokens: int) -> dict:
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=3072)
    encoded = {key: value.to(model.device) for key, value in encoded.items()}
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
    started = time.perf_counter()
    with torch.inference_mode():
        output = model.generate(
            **encoded,
            max_new_tokens=maximum_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
            use_cache=True,
        )
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    input_length = encoded["input_ids"].shape[1]
    completion = tokenizer.decode(output[0][input_length:], skip_special_tokens=True).strip()
    return {
        "prediction": completion.splitlines()[0].strip(),
        "answer_input_tokens": int(input_length),
        "answer_output_tokens": int(output.shape[1] - input_length),
        "latency_seconds": elapsed,
        "peak_gpu_memory_bytes": int(torch.cuda.max_memory_allocated())
        if torch.cuda.is_available()
        else 0,
    }


def conditions(config: dict) -> list[tuple[str, float]]:
    output = [("uncompressed", 1.0)]
    for method in config["compression_methods"]:
        if method == "uncompressed":
            continue
        for retained in config["retained_token_fractions"]:
            if retained < 1.0:
                output.append((method, retained))
    return output


def run(args: argparse.Namespace) -> dict:
    config = load_config()
    evidence_mode = (
        "exploratory_pilot"
        if args.model_limit is None and args.max_examples is None
        else "pipeline_smoke_not_scientific_evidence"
    )
    models = config["models"][: args.model_limit or None]
    task_examples = {
        task["task"]: load_examples(
            task, config["seed"], min(task["pilot_examples"], args.max_examples or 10**9)
        )
        for task in config["tasks"]
    }
    if args.preflight:
        return {
            "status": "preflight_pass",
            "models": [row["model_id"] for row in models],
            "examples": {key: len(value) for key, value in task_examples.items()},
            "conditions": conditions(config),
        }

    partial_path = args.output.with_suffix(".partial.jsonl") if args.output else None
    records = []
    if partial_path and partial_path.is_file():
        records = [
            json.loads(line)
            for line in partial_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if any(row.get("evidence_mode") != evidence_mode for row in records):
            raise RuntimeError(f"checkpoint evidence-mode mismatch: {partial_path}")
    completed = {
        (
            row["model_id"],
            row["task"],
            row["example_id"],
            row["method"],
            row["target_retained_fraction"],
        )
        for row in records
    }
    if partial_path:
        partial_path.parent.mkdir(parents=True, exist_ok=True)
    for model_spec in models:
        print(f"[load] {model_spec['model_id']}@{model_spec['revision']}", flush=True)
        tokenizer = AutoTokenizer.from_pretrained(
            model_spec["model_id"],
            revision=model_spec["revision"],
            local_files_only=True,
        )
        if tokenizer.pad_token_id is None:
            tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
        model = AutoModelForCausalLM.from_pretrained(
            model_spec["model_id"],
            revision=model_spec["revision"],
            local_files_only=True,
            dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto" if torch.cuda.is_available() else None,
        )
        if not torch.cuda.is_available():
            model.to("cpu")
        model.eval()
        for task_name, examples in task_examples.items():
            maximum = (
                config["generation"]["maximum_qa_new_tokens"]
                if task_name == "context_qa"
                else config["generation"]["maximum_summary_new_tokens"]
            )
            for example in examples:
                for method, retained in conditions(config):
                    record_key = (
                        model_spec["model_id"],
                        task_name,
                        example["id"],
                        method,
                        retained,
                    )
                    if record_key in completed:
                        continue
                    compression = compress(
                        tokenizer, example["source"], example["query"], method, retained
                    )
                    generated = generate(
                        model,
                        tokenizer,
                        render_prompt(tokenizer, example, compression["text"]),
                        maximum,
                    )
                    if task_name == "context_qa":
                        metrics = {
                            "exact_match": exact_match(
                                generated["prediction"], example["answers"]
                            ),
                            "token_f1": qa_f1(
                                generated["prediction"], example["answers"]
                            ),
                        }
                    else:
                        metrics = {
                            "rouge1": rouge1(
                                generated["prediction"], example["answers"][0]
                            ),
                            "rouge_l": rouge_l(
                                generated["prediction"], example["answers"][0]
                            ),
                        }
                    record = {
                            "model_id": model_spec["model_id"],
                            "model_revision": model_spec["revision"],
                            "task": task_name,
                            "example_id": example["id"],
                            "method": method,
                            "target_retained_fraction": retained,
                            **{key: value for key, value in compression.items() if key != "text"},
                            **generated,
                            **metrics,
                            "failed_or_retried_generations": 0,
                            "evidence_mode": evidence_mode,
                        }
                    records.append(record)
                    completed.add(record_key)
                    if partial_path:
                        with partial_path.open("a", encoding="utf-8") as handle:
                            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                    if len(records) % 25 == 0:
                        print(f"[progress] records={len(records)}", flush=True)
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    return {
        "status": "ok",
        "evidence_mode": evidence_mode,
        "config": config,
        "record_count": len(records),
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--model-limit", type=int)
    parser.add_argument("--max-examples", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered if args.preflight else json.dumps({
        "status": result["status"],
        "record_count": result.get("record_count", 0),
        "output": str(args.output) if args.output else None,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
