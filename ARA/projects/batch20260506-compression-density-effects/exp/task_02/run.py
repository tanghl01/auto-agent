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
import hashlib
import importlib.metadata as md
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

import numpy as np
import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoModelForSeq2SeqLM, AutoTokenizer


_PRINT_ENABLED = True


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
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            with contextlib.suppress(Exception):
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
        else:
            raise


def normalize_text(text: str) -> str:
    text = str(text or "").lower()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = " ".join(text.split())
    return text


def exact_match_score(prediction: str, gold_answers: Sequence[str]) -> float:
    pred = normalize_text(prediction)
    return float(any(pred == normalize_text(gold) for gold in gold_answers if str(gold).strip()))


def f1_score_tokens(prediction: str, gold_answers: Sequence[str]) -> float:
    pred_tokens = normalize_text(prediction).split()
    if not gold_answers:
        return 0.0
    if not pred_tokens:
        return float(any(not normalize_text(g).split() for g in gold_answers))
    best = 0.0
    pred_counts = {}
    for tok in pred_tokens:
        pred_counts[tok] = pred_counts.get(tok, 0) + 1
    for gold in gold_answers:
        gold_tokens = normalize_text(gold).split()
        if not gold_tokens and not pred_tokens:
            return 1.0
        gold_counts = {}
        for tok in gold_tokens:
            gold_counts[tok] = gold_counts.get(tok, 0) + 1
        overlap = 0
        for tok, cnt in pred_counts.items():
            overlap += min(cnt, gold_counts.get(tok, 0))
        if overlap == 0:
            score = 0.0
        else:
            precision = overlap / max(len(pred_tokens), 1)
            recall = overlap / max(len(gold_tokens), 1)
            score = 2 * precision * recall / max(precision + recall, 1e-12)
        best = max(best, score)
    return float(best)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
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


def discover_version(pkg_name: str) -> str:
    try:
        return md.version(pkg_name)
    except md.PackageNotFoundError:
        return "missing"


@dataclass
class ExampleVariant:
    example_id: str
    dataset: str
    question: str
    gold_answers: List[str]
    control: str
    nominal_ratio: float
    variant_id: str
    prompt_text: str
    context_text: str
    target_budget_tokens: int
    realized_context_tokens: int
    realized_ratio: float
    sentence_count: int
    paragraph_count: int


class ReaderRunner:
    def __init__(self, model_name: str, device: str) -> None:
        self.model_name = model_name
        self.device = device
        self.tokenizer = None
        self.model = None
        self.model_family = None
        self.load_error: Optional[str] = None

    def load(self) -> None:
        tokenizer_kwargs = {"use_fast": True}
        model_kwargs: Dict[str, Any] = {"local_files_only": False}
        tokenizer_sig = inspect.signature(AutoTokenizer.from_pretrained)
        if "local_files_only" in tokenizer_sig.parameters:
            tokenizer_kwargs["local_files_only"] = False
        safe_print(f"Loading tokenizer: {self.model_name}")
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, **tokenizer_kwargs)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token or self.tokenizer.unk_token
        self.tokenizer.padding_side = "left" if self.tokenizer.padding_side not in {"left", "right"} else self.tokenizer.padding_side
        safe_print(f"Loading model: {self.model_name}")
        last_error: Optional[Exception] = None
        for family, cls in (("seq2seq", AutoModelForSeq2SeqLM), ("causal", AutoModelForCausalLM)):
            try:
                self.model = cls.from_pretrained(self.model_name, **model_kwargs)
                self.model_family = family
                break
            except Exception as exc:
                last_error = exc
        if self.model is None:
            raise RuntimeError(f"Unable to load reader model {self.model_name}: {last_error}")
        self.model.eval()
        self.model.to(self.device)

    def format_prompt(self, question: str, context_text: str) -> str:
        if self.model_family == "seq2seq":
            return (
                "Answer the question using only the provided context. "
                "Respond with a short answer.\n\n"
                f"Question: {question}\n\n"
                f"Context:\n{context_text}\n\n"
                "Answer:"
            )
        return (
            "Answer the question using only the provided context. "
            "Respond with a short answer.\n\n"
            f"Question: {question}\n\n"
            f"Context:\n{context_text}\n\n"
            "Answer:"
        )

    def generate_batch(
        self,
        prompts: Sequence[str],
        max_new_tokens: int,
    ) -> Tuple[List[str], Dict[str, Any]]:
        if self.tokenizer is None or self.model is None:
            raise RuntimeError("Reader model not loaded")
        tokenized = self.tokenizer(
            list(prompts),
            padding=True,
            truncation=True,
            max_length=min(getattr(self.tokenizer, "model_max_length", 2048), 2048),
            return_tensors="pt",
        )
        tokenized = {key: value.to(self.device) for key, value in tokenized.items()}
        prompt_lengths = tokenized["attention_mask"].sum(dim=1).tolist()
        with torch.inference_mode():
            start = time.perf_counter()
            generated = self.model.generate(
                **tokenized,
                do_sample=False,
                num_beams=1,
                max_new_tokens=max_new_tokens,
                use_cache=True,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=self.tokenizer.eos_token_id,
            )
            elapsed = time.perf_counter() - start
        texts: List[str] = []
        for idx, output in enumerate(generated):
            if self.model_family == "causal":
                out_ids = output[int(prompt_lengths[idx]):]
            else:
                out_ids = output
            text = self.tokenizer.decode(out_ids, skip_special_tokens=True).strip()
            texts.append(text.splitlines()[0].strip() if text else "")
        metrics = {
            "latency_seconds_total": elapsed,
            "latency_seconds_per_example": elapsed / max(len(prompts), 1),
            "prompt_tokens_mean": float(np.mean(prompt_lengths) if prompt_lengths else 0.0),
        }
        return texts, metrics


def find_task01_dir(task_dir: Path) -> Path:
    candidate = task_dir.parent / "task_01"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Missing sibling task_01 directory next to {task_dir}")


def choose_model_name() -> str:
    env_name = os.environ.get("READER_MODEL_NAME")
    if env_name:
        return env_name
    return "google/flan-t5-base"


def sentence_token_ids(tokenizer: Any, sentence: str) -> List[int]:
    return tokenizer.encode(sentence, add_special_tokens=False)


def join_sentences(sentences: Sequence[str]) -> str:
    return " ".join(s.strip() for s in sentences if str(s).strip()).strip()


def derive_context_sentences(example: Dict[str, Any]) -> List[str]:
    sentence_groups = example.get("sentence_splits")
    if isinstance(sentence_groups, list) and sentence_groups:
        flat: List[str] = []
        for group in sentence_groups:
            if isinstance(group, list):
                flat.extend([str(s).strip() for s in group if str(s).strip()])
            elif isinstance(group, str) and group.strip():
                flat.append(group.strip())
        if flat:
            return flat
    paragraphs = example.get("context_paragraphs") or []
    return [str(p).strip() for p in paragraphs if str(p).strip()]


def build_variant(
    example: Dict[str, Any],
    tokenizer: Any,
    control: str,
    nominal_ratio: float,
    seed: int,
) -> ExampleVariant:
    question = str(example.get("question", "")).strip()
    gold_answers = [str(x).strip() for x in (example.get("gold_answers") or []) if str(x).strip()]
    sentences = derive_context_sentences(example)
    if not question:
        raise ValueError(f"Example {example.get('id')} missing question")
    if not gold_answers:
        raise ValueError(f"Example {example.get('id')} missing gold answers")
    if not sentences:
        raise ValueError(f"Example {example.get('id')} missing context sentences")
    sentence_ids = [sentence_token_ids(tokenizer, sentence) for sentence in sentences]
    total_context_tokens = sum(len(ids) for ids in sentence_ids)
    target_budget_tokens = max(1, int(math.floor(total_context_tokens * nominal_ratio)))
    retained_sentences: List[str] = []
    realized_context_tokens = 0
    if control == "no_compression":
        retained_sentences = list(sentences)
        realized_context_tokens = total_context_tokens
        target_budget_tokens = total_context_tokens
    elif control == "head_truncation":
        for sentence, ids in zip(sentences, sentence_ids):
            if realized_context_tokens >= target_budget_tokens:
                break
            remaining = target_budget_tokens - realized_context_tokens
            if len(ids) <= remaining:
                retained_sentences.append(sentence)
                realized_context_tokens += len(ids)
            else:
                partial_text = tokenizer.decode(ids[:remaining], skip_special_tokens=True).strip()
                if partial_text:
                    retained_sentences.append(partial_text)
                    realized_context_tokens += len(ids[:remaining])
                break
    elif control == "random_sentence_retention":
        indexed = list(enumerate(zip(sentences, sentence_ids)))
        rng = random.Random(seed)
        rng.shuffle(indexed)
        kept: List[Tuple[int, str, int]] = []
        budget_used = 0
        for original_idx, (sentence, ids) in indexed:
            if budget_used + len(ids) <= target_budget_tokens:
                kept.append((original_idx, sentence, len(ids)))
                budget_used += len(ids)
        if not kept:
            shortest_idx = int(np.argmin([len(ids) for ids in sentence_ids]))
            kept = [(shortest_idx, sentences[shortest_idx], len(sentence_ids[shortest_idx]))]
            budget_used = len(sentence_ids[shortest_idx])
        kept.sort(key=lambda item: item[0])
        retained_sentences = [item[1] for item in kept]
        realized_context_tokens = budget_used
    else:
        raise ValueError(f"Unsupported control: {control}")
    if not retained_sentences:
        retained_sentences = [sentences[0]]
        realized_context_tokens = len(sentence_ids[0])
    context_text = join_sentences(retained_sentences)
    realized_ratio = realized_context_tokens / max(total_context_tokens, 1)
    variant_id = hashlib.sha1(
        f"{example.get('id')}|{control}|{nominal_ratio:.4f}|{seed}".encode("utf-8")
    ).hexdigest()[:16]
    return ExampleVariant(
        example_id=str(example.get("id")),
        dataset=str(example.get("dataset", "unknown")),
        question=question,
        gold_answers=gold_answers,
        control=control,
        nominal_ratio=float(nominal_ratio),
        variant_id=variant_id,
        prompt_text="",
        context_text=context_text,
        target_budget_tokens=target_budget_tokens,
        realized_context_tokens=realized_context_tokens,
        realized_ratio=float(realized_ratio),
        sentence_count=len(retained_sentences),
        paragraph_count=len(example.get("context_paragraphs") or []),
    )


def summarize_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    if df.empty:
        return {"rows": 0}
    numeric_cols = [col for col in df.columns if pd.api.types.is_numeric_dtype(df[col])]
    summary: Dict[str, Any] = {"rows": int(len(df)), "numeric_columns": numeric_cols}
    for col in numeric_cols:
        summary[col] = {
            "mean": float(df[col].mean()),
            "min": float(df[col].min()),
            "max": float(df[col].max()),
        }
    return summary


def maybe_make_research_seed(summary_df: pd.DataFrame, delta_df: pd.DataFrame) -> Optional[Dict[str, Any]]:
    if summary_df.empty or delta_df.empty:
        return None
    controls = sorted(set(summary_df["control"].tolist()) - {"no_compression"})
    seeds: List[Dict[str, Any]] = []
    for control in controls:
        subset = summary_df[summary_df["control"] == control].copy()
        if subset.empty:
            continue
        best_control = subset.sort_values(["em_mean", "f1_mean"], ascending=False).iloc[0]
        base = summary_df[
            (summary_df["control"] == "no_compression") & (summary_df["dataset"] == best_control["dataset"])
        ]
        if base.empty:
            continue
        base_row = base.iloc[0]
        if (
            float(best_control["f1_mean"]) > float(base_row["f1_mean"]) + 0.05
            and float(best_control["em_mean"]) > float(base_row["em_mean"]) + 0.03
        ):
            seeds.append(
                {
                    "title": f"{control} beats uncompressed on {best_control['dataset']}",
                    "summary": (
                        f"{control} at ratio {best_control['nominal_ratio']:.2f} exceeded uncompressed "
                        f"performance on {best_control['dataset']} by non-trivial margins."
                    ),
                    "seed_type": "surprising_negative_result",
                    "trigger": {
                        "dataset": best_control["dataset"],
                        "control": control,
                        "nominal_ratio": float(best_control["nominal_ratio"]),
                        "f1_delta_vs_uncompressed": float(best_control["f1_mean"] - base_row["f1_mean"]),
                        "em_delta_vs_uncompressed": float(best_control["em_mean"] - base_row["em_mean"]),
                    },
                    "follow_up_questions": [
                        "Does the extra context in the uncompressed setting distract the reader?",
                        "Is this effect concentrated in long-context examples or one dataset family?",
                        "Does random retention remove noisy paragraphs more often than expected?",
                    ],
                    "tags": ["baseline", "compression", "reader", "qa"],
                    "confidence": 0.55,
                    "evidence_paths": ["aggregate_metrics.csv", "qa_score_deltas.jsonl"],
                }
            )
    if not seeds:
        return None
    return seeds[0] if len(seeds) == 1 else {"research_seeds": seeds}


def main() -> None:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    batch_dir = exp_dir.parent
    project_root = batch_dir

    benchmark_dir = find_task01_dir(task_dir) / "benchmark_cache"
    benchmark_path = benchmark_dir / "benchmark.jsonl"
    sentence_bundles_path = benchmark_dir / "sentence_bundles.jsonl"

    results_path = task_dir / "results.json"
    per_example_path = task_dir / "per_example_predictions.jsonl"
    aggregate_csv_path = task_dir / "aggregate_metrics.csv"
    delta_path = task_dir / "qa_score_deltas.jsonl"
    run_meta_path = task_dir / "run_metadata.json"
    research_seed_path = task_dir / "research_seed.json"

    seed = int(os.environ.get("SEED", "42"))
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    model_name = choose_model_name()
    nominal_ratios = [0.25, 0.4, 0.55, 0.7, 0.85]
    max_examples_env = os.environ.get("MAX_EXAMPLES")
    max_examples = int(max_examples_env) if max_examples_env else None
    batch_size = int(os.environ.get("BATCH_SIZE", "8"))
    max_new_tokens = int(os.environ.get("MAX_NEW_TOKENS", "24"))
    device = "cuda" if torch.cuda.is_available() else "cpu"

    status: Dict[str, Any] = {
        "status": "running",
        "task_type": "baseline",
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "inputs": {
            "benchmark_path": str(benchmark_path),
            "sentence_bundles_path": str(sentence_bundles_path),
            "model_name": model_name,
            "nominal_ratios": nominal_ratios,
            "seed": seed,
            "max_examples": max_examples,
        },
        "environment": {
            "python_version": sys.version,
            "torch_version": discover_version("torch"),
            "transformers_version": discover_version("transformers"),
            "pandas_version": discover_version("pandas"),
            "numpy_version": discover_version("numpy"),
            "cuda_available": bool(torch.cuda.is_available()),
            "device": device,
        },
    }

    try:
        if not benchmark_path.exists():
            raise FileNotFoundError(f"Missing benchmark cache: {benchmark_path}")
        if not sentence_bundles_path.exists():
            raise FileNotFoundError(f"Missing sentence bundle cache: {sentence_bundles_path}")

        safe_print("Loading cached benchmark examples")
        examples = load_jsonl(benchmark_path)
        if max_examples is not None:
            examples = examples[:max_examples]
        if not examples:
            raise ValueError("No benchmark examples found")

        artifact_schema = {
            "benchmark_columns": sorted(examples[0].keys()),
            "sentence_bundle_present": sentence_bundles_path.exists(),
        }
        status["artifact_schema"] = artifact_schema
        safe_print(f"Loaded {len(examples)} examples across columns: {artifact_schema['benchmark_columns']}")

        reader = ReaderRunner(model_name=model_name, device=device)
        reader.load()
        tokenizer = reader.tokenizer
        assert tokenizer is not None

        variants: List[ExampleVariant] = []
        safe_print("Building control variants")
        for example_index, example in enumerate(examples, start=1):
            if example_index % 100 == 0:
                safe_print(f"Prepared variants for {example_index}/{len(examples)} examples")
            variants.append(build_variant(example, tokenizer, "no_compression", 1.0, seed))
            for ratio in nominal_ratios:
                variants.append(build_variant(example, tokenizer, "head_truncation", ratio, seed))
                variants.append(build_variant(example, tokenizer, "random_sentence_retention", ratio, seed + example_index))

        prompt_texts: List[str] = []
        for variant in variants:
            variant.prompt_text = reader.format_prompt(variant.question, variant.context_text)
            prompt_texts.append(variant.prompt_text)

        safe_print(f"Running deterministic inference for {len(variants)} variants")
        records: List[Dict[str, Any]] = []
        valid_outputs = 0
        generation_failures = 0
        aggregate_latency = 0.0

        for start_idx in range(0, len(variants), batch_size):
            end_idx = min(start_idx + batch_size, len(variants))
            batch_variants = variants[start_idx:end_idx]
            batch_prompts = prompt_texts[start_idx:end_idx]
            if start_idx % max(batch_size * 100, batch_size) == 0:
                safe_print(f"Inference progress: {end_idx}/{len(variants)}")
            try:
                predictions, batch_metrics = reader.generate_batch(batch_prompts, max_new_tokens=max_new_tokens)
                aggregate_latency += float(batch_metrics["latency_seconds_total"])
            except Exception as exc:
                generation_failures += len(batch_variants)
                safe_print(f"Batch generation failed at {start_idx}:{end_idx}: {exc}")
                predictions = [""] * len(batch_variants)
                batch_metrics = {
                    "latency_seconds_total": 0.0,
                    "latency_seconds_per_example": 0.0,
                    "prompt_tokens_mean": 0.0,
                }
            for variant, prediction in zip(batch_variants, predictions):
                em = exact_match_score(prediction, variant.gold_answers)
                f1 = f1_score_tokens(prediction, variant.gold_answers)
                is_valid = bool(str(prediction).strip())
                if is_valid:
                    valid_outputs += 1
                records.append(
                    {
                        "example_id": variant.example_id,
                        "dataset": variant.dataset,
                        "question": variant.question,
                        "gold_answers": variant.gold_answers,
                        "control": variant.control,
                        "nominal_ratio": variant.nominal_ratio,
                        "variant_id": variant.variant_id,
                        "prediction": prediction,
                        "em": em,
                        "f1": f1,
                        "valid_output": is_valid,
                        "latency_seconds": float(batch_metrics["latency_seconds_per_example"]),
                        "target_budget_tokens": variant.target_budget_tokens,
                        "realized_context_tokens": variant.realized_context_tokens,
                        "realized_ratio": variant.realized_ratio,
                        "sentence_count": variant.sentence_count,
                        "paragraph_count": variant.paragraph_count,
                        "context_text": variant.context_text,
                    }
                )

        records_df = pd.DataFrame(records)
        if records_df.empty:
            raise RuntimeError("No prediction records were produced")

        with per_example_path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        safe_print("Computing aggregate metrics and deltas")
        summary_df = (
            records_df.groupby(["dataset", "control", "nominal_ratio"], dropna=False)
            .agg(
                n_examples=("example_id", "count"),
                valid_output_rate=("valid_output", "mean"),
                em_mean=("em", "mean"),
                f1_mean=("f1", "mean"),
                latency_seconds_mean=("latency_seconds", "mean"),
                realized_ratio_mean=("realized_ratio", "mean"),
                realized_context_tokens_mean=("realized_context_tokens", "mean"),
            )
            .reset_index()
            .sort_values(["dataset", "control", "nominal_ratio"])
        )
        summary_df.to_csv(aggregate_csv_path, index=False)

        base_df = records_df[records_df["control"] == "no_compression"][
            ["example_id", "dataset", "em", "f1", "prediction"]
        ].rename(
            columns={
                "em": "base_em",
                "f1": "base_f1",
                "prediction": "base_prediction",
            }
        )
        delta_df = records_df.merge(base_df, on=["example_id", "dataset"], how="left", suffixes=("", "_base"))
        delta_metric_cols = [col for col in delta_df.columns if col.startswith("delta_")]
        if not delta_metric_cols:
            delta_df["delta_em"] = delta_df["em"] - delta_df["base_em"]
            delta_df["delta_f1"] = delta_df["f1"] - delta_df["base_f1"]
        with delta_path.open("w", encoding="utf-8") as handle:
            for record in delta_df.to_dict(orient="records"):
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        research_seed = maybe_make_research_seed(summary_df, delta_df)
        if research_seed is not None:
            research_seed_path.write_text(json.dumps(research_seed, indent=2), encoding="utf-8")

        dataset_tables: Dict[str, List[Dict[str, Any]]] = {}
        for dataset_name, subset in summary_df.groupby("dataset"):
            dataset_tables[str(dataset_name)] = subset.to_dict(orient="records")

        valid_output_rate = valid_outputs / max(len(records), 1)
        uncompressed_summary = summary_df[summary_df["control"] == "no_compression"]
        success = (
            valid_output_rate >= 0.95
            and not uncompressed_summary.empty
            and float(uncompressed_summary["em_mean"].mean()) > 0.05
            and float(uncompressed_summary["f1_mean"].mean()) > 0.10
        )

        results = {
            "status": "completed",
            "success": bool(success),
            "task_type": "baseline",
            "task_dir": str(task_dir),
            "project_root": str(project_root),
            "inputs": status["inputs"],
            "artifact_schema": artifact_schema,
            "model_info": {
                "model_name": model_name,
                "model_family": reader.model_family,
                "tokenizer_name": getattr(tokenizer, "name_or_path", model_name),
                "tokenizer_model_max_length": int(getattr(tokenizer, "model_max_length", 0)),
            },
            "execution": {
                "n_examples": int(len(examples)),
                "n_variants": int(len(records)),
                "valid_output_rate": float(valid_output_rate),
                "generation_failures": int(generation_failures),
                "aggregate_latency_seconds": float(aggregate_latency),
                "mean_latency_seconds": float(records_df["latency_seconds"].mean()),
            },
            "summary": {
                "per_dataset_tables": dataset_tables,
                "summary_table_path": str(aggregate_csv_path.relative_to(task_dir)),
                "per_example_path": str(per_example_path.relative_to(task_dir)),
                "delta_path": str(delta_path.relative_to(task_dir)),
            },
            "quality_checks": {
                "uncompressed_em_mean": float(uncompressed_summary["em_mean"].mean()) if not uncompressed_summary.empty else 0.0,
                "uncompressed_f1_mean": float(uncompressed_summary["f1_mean"].mean()) if not uncompressed_summary.empty else 0.0,
                "meets_95pct_valid_output": bool(valid_output_rate >= 0.95),
            },
            "dataframe_summaries": {
                "records": summarize_dataframe(records_df),
                "aggregates": summarize_dataframe(summary_df),
            },
        }
        if research_seed is not None:
            if "research_seeds" in research_seed:
                results["research_seeds"] = research_seed["research_seeds"]
            else:
                results["research_seed"] = research_seed

        results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
        run_meta_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
        safe_print(json.dumps(results["execution"], indent=2))
    except Exception as exc:
        error_payload = {
            **status,
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        results_path.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        run_meta_path.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print(error_payload["error"])
        raise


if __name__ == "__main__":
    main()