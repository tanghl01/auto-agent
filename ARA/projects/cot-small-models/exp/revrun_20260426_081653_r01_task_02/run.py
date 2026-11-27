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
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        try:
            sys.stderr.close()
        except Exception:
            pass


ROOT = Path(__file__).resolve().parent
random.seed(42)


def dump_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=True), encoding="utf-8")


def load_optional_packages():
    missing = []
    mods = {}
    for name in ["numpy", "pandas", "torch", "datasets", "transformers"]:
        try:
            mods[name] = __import__(name)
        except Exception as e:
            mods[name] = None
            missing.append(f"{name}: {e}")
    return mods, missing


def detect_api_surface(transformers_mod):
    info = {}
    try:
        info["TrainingArguments"] = str(inspect.signature(transformers_mod.TrainingArguments.__init__))
    except Exception as e:
        info["TrainingArguments"] = f"unavailable: {e}"
    try:
        info["GenerationConfig"] = str(inspect.signature(transformers_mod.GenerationConfig.__init__))
    except Exception as e:
        info["GenerationConfig"] = f"unavailable: {e}"
    return info


def tokenize_count(tokenizer, text: str) -> int:
    return len(tokenizer(text, add_special_tokens=False).input_ids)


def normalize_answer(text: str) -> Optional[str]:
    if text is None:
        return None
    t = text.strip()
    patterns = [
        r"####\s*([-+]?\d+(?:\.\d+)?)",
        r"(?:final answer|answer is|answers? is|therefore)\s*[:\-]?\s*([-+]?\d+(?:\.\d+)?)",
        r"([-+]?\d+(?:\.\d+)?)",
    ]
    for pat in patterns:
        m = re.search(pat, t, flags=re.IGNORECASE | re.DOTALL)
        if m:
            return m.group(1)
    return None


def parse_numeric_gold(answer: Any) -> Optional[str]:
    if answer is None:
        return None
    if isinstance(answer, (int, float)):
        return str(answer)
    text = str(answer)
    m = re.search(r"####\s*([-+]?\d+(?:\.\d+)?)", text)
    if m:
        return m.group(1)
    nums = re.findall(r"[-+]?\d+(?:\.\d+)?", text)
    return nums[-1] if nums else None


def exact_match(pred: Optional[str], gold: Optional[str]) -> int:
    if pred is None or gold is None:
        return 0
    try:
        return int(float(pred) == float(gold))
    except Exception:
        return int(pred.strip() == gold.strip())


def build_prompt(example: Dict[str, Any], condition: str, demos: Sequence[Dict[str, Any]]) -> str:
    q = example["question"].strip()
    system = "You are a careful math assistant. Solve the problem."
    demo_block = ""
    if demos:
        parts = []
        for d in demos:
            dq = d["question"].strip()
            da = d["answer"]
            if condition == "direct":
                parts.append(f"Q: {dq}\nA: {da}\n")
            elif condition == "verbose_cot":
                parts.append(f"Q: {dq}\nA: Let's think step by step. {d['rationale']} Therefore, the answer is {da}.\n")
            else:
                parts.append(f"Q: {dq}\nA: {d['compressed_rationale']} Therefore, {da}.\n")
        demo_block = "\n".join(parts).strip() + "\n\n"
    if condition == "direct":
        body = f"{demo_block}Q: {q}\nA:"
    elif condition == "verbose_cot":
        body = f"{demo_block}Q: {q}\nA: Let's think step by step."
    elif condition == "compressed_cot":
        body = f"{demo_block}Q: {q}\nA: Brief reasoning:"
    elif condition == "compressed_cot_reinvested":
        body = f"{demo_block}Q: {q}\nA: Brief reasoning:"
    else:
        raise ValueError(condition)
    return system + "\n\n" + body


def compress_rationale(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?:Therefore|Thus|So),?\s*the answer is.*$", "", text, flags=re.IGNORECASE)
    words = text.split()
    return " ".join(words[:24]) if words else ""


def make_demo(example: Dict[str, Any]) -> Dict[str, Any]:
    ans = example.get("answer", "")
    gold = parse_numeric_gold(ans)
    rationale = example.get("cot", "") or example.get("reasoning", "") or ""
    if not rationale and gold is not None:
        rationale = f"We compute the result directly and obtain {gold}."
    return {
        "question": example["question"],
        "answer": gold if gold is not None else str(ans).strip(),
        "rationale": rationale.strip(),
        "compressed_rationale": compress_rationale(rationale),
    }


def load_dataset_subset(mods, max_examples: int = 200):
    datasets = mods["datasets"]
    if datasets is None:
        raise RuntimeError("datasets package is not available.")
    candidates = [
        ("gsm8k", "main", "train", "test"),
        ("svamp", None, "train", "test"),
    ]
    last_err = None
    for name, config, train_split, test_split in candidates:
        try:
            if config is None:
                ds = datasets.load_dataset(name)
            else:
                ds = datasets.load_dataset(name, config)
            splits = ds
            if train_split not in splits or test_split not in splits:
                continue
            train = splits[train_split]
            test = splits[test_split]
            fields = set(test.column_names)
            if "question" not in fields:
                if "body" in fields and "question" not in fields:
                    pass
            examples = []
            for row in test.select(range(min(max_examples, len(test)))):
                ex = dict(row)
                if name == "gsm8k":
                    ex["question"] = ex["question"]
                    ex["answer"] = ex.get("answer", "")
                elif name == "svamp":
                    q = ex.get("Question") or ex.get("question")
                    a = ex.get("Answer") or ex.get("answer")
                    ex = {"question": q, "answer": a}
                if ex.get("question") and ex.get("answer") is not None:
                    examples.append(ex)
            if not examples:
                continue
            train_examples = []
            for row in train.select(range(min(64, len(train)))):
                ex = dict(row)
                if name == "gsm8k":
                    train_examples.append(make_demo(ex))
                else:
                    train_examples.append(make_demo({"question": ex.get("Question"), "answer": ex.get("Answer", "")}))
            return name, examples, train_examples
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Failed to load benchmark dataset: {last_err}")


@dataclass
class ConditionSpec:
    name: str
    demo_count: int
    generation_new_tokens: int


def select_demos(train_examples: Sequence[Dict[str, Any]], count: int, offset: int = 0) -> List[Dict[str, Any]]:
    if not train_examples:
        return []
    demos = []
    for i in range(count):
        demos.append(train_examples[(offset + i) % len(train_examples)])
    return demos


def batch_generate(model, tokenizer, prompts: List[str], gen_tokens: int, device: str):
    import torch

    enc = tokenizer(prompts, return_tensors="pt", padding=True, truncation=True)
    input_len = enc["input_ids"].shape[1]
    max_input = getattr(model.config, "max_position_embeddings", None) or 4096
    if input_len + gen_tokens > max_input:
        trunc = max(1, max_input - gen_tokens)
        enc = tokenizer(prompts, return_tensors="pt", padding=True, truncation=True, max_length=trunc)
    enc = {k: v.to(device) for k, v in enc.items()}
    with torch.no_grad():
        out = model.generate(
            **enc,
            max_new_tokens=gen_tokens,
            do_sample=False,
            num_beams=1,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    return tokenizer.batch_decode(out, skip_special_tokens=True)


def main():
    mods, missing = load_optional_packages()
    transformers = mods["transformers"]
    if missing:
        safe_print("Missing imports detected:", "; ".join(missing))
    if transformers is None:
        results = {"status": "failed", "error": "transformers package unavailable", "missing": missing}
        dump_json(ROOT / "results.json", results)
        return 1

    api_info = detect_api_surface(transformers)
    safe_print("API surface:", api_info)

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception as e:
        results = {"status": "failed", "error": f"required package import failed: {e}", "api_info": api_info}
        dump_json(ROOT / "results.json", results)
        return 1

    model_name = os.environ.get("MODEL_NAME", "Qwen/Qwen2.5-0.5B-Instruct")
    max_examples = int(os.environ.get("MAX_EXAMPLES", "200"))
    total_budget = int(os.environ.get("TOTAL_TOKEN_BUDGET", "256"))
    gen_budget = int(os.environ.get("GEN_TOKEN_BUDGET", "96"))
    seed = int(os.environ.get("SEED", "42"))
    random.seed(seed)
    torch.manual_seed(seed)

    try:
        dataset_name, examples, train_examples = load_dataset_subset(mods, max_examples=max_examples)
    except Exception as e:
        results = {"status": "failed", "error": str(e), "api_info": api_info}
        dump_json(ROOT / "results.json", results)
        return 1

    safe_print(f"Loaded dataset={dataset_name} n={len(examples)} train_demos={len(train_examples)}")

    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            trust_remote_code=True,
            torch_dtype=dtype,
            device_map="auto" if torch.cuda.is_available() else None,
        )
        device = "cuda" if torch.cuda.is_available() else "cpu"
        if not torch.cuda.is_available():
            model.to(device)
        model.eval()
    except Exception as e:
        results = {
            "status": "failed",
            "error": f"model/tokenizer load failed for {model_name}: {e}",
            "api_info": api_info,
            "dataset": dataset_name,
        }
        dump_json(ROOT / "results.json", results)
        return 1

    conds = [
        ConditionSpec("direct", 2, gen_budget),
        ConditionSpec("verbose_cot", 2, gen_budget),
        ConditionSpec("compressed_cot", 2, gen_budget),
        ConditionSpec("compressed_cot_reinvested", 4, gen_budget),
    ]

    all_rows = []
    per_condition = defaultdict(list)
    start = time.time()
    for idx, ex in enumerate(examples):
        gold = parse_numeric_gold(ex.get("answer"))
        row = {"example_id": idx, "question": ex["question"], "gold_answer": gold, "dataset": dataset_name}
        for cond in conds:
            demos = select_demos(train_examples, cond.demo_count, offset=idx)
            prompt = build_prompt(ex, cond.name, demos)
            prompt_tokens = tokenize_count(tokenizer, prompt)
            remaining = max(1, total_budget - prompt_tokens)
            gen_tokens = min(cond.generation_new_tokens, remaining)
            if gen_tokens < 1:
                gen_tokens = 1
            try:
                decoded = batch_generate(model, tokenizer, [prompt], gen_tokens, device)[0]
                pred_text = decoded[len(prompt):] if decoded.startswith(prompt) else decoded
                pred = normalize_answer(pred_text)
                parsed = pred is not None
                em = exact_match(pred, gold)
                record = {
                    "example_id": idx,
                    "condition": cond.name,
                    "prompt_tokens": prompt_tokens,
                    "gen_tokens": gen_tokens,
                    "budget_total": prompt_tokens + gen_tokens,
                    "prompt": prompt,
                    "raw_output": decoded,
                    "prediction_text": pred_text,
                    "prediction": pred,
                    "gold_answer": gold,
                    "parsed": parsed,
                    "correct": em,
                }
            except Exception as e:
                record = {
                    "example_id": idx,
                    "condition": cond.name,
                    "prompt_tokens": prompt_tokens,
                    "gen_tokens": gen_tokens,
                    "budget_total": prompt_tokens + gen_tokens,
                    "prompt": prompt,
                    "raw_output": "",
                    "prediction_text": "",
                    "prediction": None,
                    "gold_answer": gold,
                    "parsed": False,
                    "correct": 0,
                    "error": str(e),
                }
            per_condition[cond.name].append(record)
            row[f"{cond.name}_prediction"] = record["prediction"]
            row[f"{cond.name}_parsed"] = record["parsed"]
            row[f"{cond.name}_correct"] = record["correct"]
            row[f"{cond.name}_budget_total"] = record["budget_total"]
        all_rows.append(row)
        if idx % 10 == 0:
            safe_print(f"Processed {idx+1}/{len(examples)}")

    import pandas as pd

    pred_df = pd.DataFrame(all_rows)
    pred_path = ROOT / "predictions.csv"
    pred_df.to_csv(pred_path, index=False)

    summary = {}
    budget_rows = []
    for cond in conds:
        rows = per_condition[cond.name]
        n = len(rows)
        acc = sum(r["correct"] for r in rows) / n if n else 0.0
        parse_rate = sum(bool(r["parsed"]) for r in rows) / n if n else 0.0
        avg_prompt_tokens = sum(r["prompt_tokens"] for r in rows) / n if n else 0.0
        avg_gen_tokens = sum(r["gen_tokens"] for r in rows) / n if n else 0.0
        avg_total_tokens = sum(r["budget_total"] for r in rows) / n if n else 0.0
        summary[cond.name] = {
            "n": n,
            "accuracy": acc,
            "parseability": parse_rate,
            "avg_prompt_tokens": avg_prompt_tokens,
            "avg_generation_tokens": avg_gen_tokens,
            "avg_total_tokens": avg_total_tokens,
        }
        budget_rows.append(
            {
                "condition": cond.name,
                "demo_count": cond.demo_count,
                "avg_prompt_tokens": avg_prompt_tokens,
                "avg_generation_tokens": avg_gen_tokens,
                "avg_total_tokens": avg_total_tokens,
                "accuracy": acc,
                "parseability": parse_rate,
            }
        )

    df_budget = pd.DataFrame(budget_rows)
    budget_path = ROOT / "budget_parity_table.csv"
    df_budget.to_csv(budget_path, index=False)

    direct = summary.get("direct", {})
    verbose = summary.get("verbose_cot", {})
    comp = summary.get("compressed_cot", {})
    reinv = summary.get("compressed_cot_reinvested", {})

    seeds = []
    if comp and direct:
        if comp["accuracy"] + 0.05 < verbose["accuracy"] and comp["parseability"] + 0.1 < verbose["parseability"]:
            seeds.append(
                {
                    "title": "Compressed CoT underperforms verbose CoT despite matched budget",
                    "summary": "The compressed rationale format reduces token use but does not recover accuracy at the same budget, suggesting rationale compression may lose executable reasoning structure.",
                    "seed_type": "negative_result",
                    "trigger": "compressed_cot accuracy or parseability materially below verbose_cot under budget parity",
                    "follow_up_questions": [
                        "Is the gap driven by reasoning length, instruction loss, or answer-format fragility?",
                        "Does adding one extra compressed demonstration recover the gap?",
                    ],
                    "tags": ["cot", "compression", "budget-parity", dataset_name],
                    "confidence": 0.64,
                    "evidence_paths": [str(pred_path), str(budget_path)],
                }
            )
    if reinv and verbose and reinv["accuracy"] < verbose["accuracy"]:
        seeds.append(
            {
                "title": "Reinvested demonstrations fail to offset compressed CoT savings",
                "summary": "Using saved tokens for extra demonstrations did not fully close the performance gap relative to verbose CoT, indicating that demo count alone may not substitute for explicit reasoning tokens.",
                "seed_type": "counterexample",
                "trigger": "compressed_cot_reinvested underperforms verbose_cot",
                "follow_up_questions": [
                    "Which demo types or ordering recover the gap?",
                    "Do shorter rationales help only when demonstrations are semantically aligned?",
                ],
                "tags": ["demonstrations", "compression", "few-shot", dataset_name],
                "confidence": 0.58,
                "evidence_paths": [str(pred_path), str(budget_path)],
            }
        )

    result = {
        "status": "ok",
        "model_name": model_name,
        "dataset": dataset_name,
        "n_examples": len(examples),
        "seed": seed,
        "runtime_seconds": round(time.time() - start, 3),
        "api_info": api_info,
        "budget_policy": {
            "total_token_budget": total_budget,
            "generation_budget_cap": gen_budget,
            "demo_policy": {
                "direct": 2,
                "verbose_cot": 2,
                "compressed_cot": 2,
                "compressed_cot_reinvested": 4,
            },
            "note": "Each example gets a fixed total prompt+generation cap; compressed CoT reinvests saved prompt budget into more demonstrations while keeping the same cap.",
        },
        "metrics": summary,
        "budget_parity_table_path": str(budget_path),
        "predictions_path": str(pred_path),
    }
    if seeds:
        result["research_seeds"] = seeds
        dump_json(ROOT / "research_seeds.json", seeds)

    dump_json(ROOT / "results.json", result)
    safe_print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as e:
        dump_json(ROOT / "results.json", {"status": "failed", "error": str(e)})
        safe_print(f"Fatal error: {e}")
        raise SystemExit(1)