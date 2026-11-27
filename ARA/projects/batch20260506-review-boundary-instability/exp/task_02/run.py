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

import json, os, re, sys, time, traceback, inspect
from pathlib import Path

def sp(*a, **k):
    try: print(*a, **k)
    except BrokenPipeError: pass

ROOT = Path(__file__).resolve().parent
TASK1 = ROOT.parent / "task_01"

def load_jsonl(path, limit=None):
    rows = []
    with open(path) as f:
        for i, line in enumerate(f):
            if line.strip():
                rows.append(json.loads(line))
                if limit and i + 1 >= limit: break
    return rows

def pick(d, keys, default=""):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""): return v
    return default

def clean(x): return re.sub(r"\s+", " ", str(x or "")).strip()
def split_items(x): return [s.strip(" -") for s in re.split(r"[;\n•]+", clean(x)) if s.strip()][:3] or ["Not specified."]
def conf(x):
    x = clean(x).upper()
    return "HIGH" if "HIGH" in x else ("LOW" if "LOW" in x else "MEDIUM")

def build_prompt(rubric, ex):
    paper = clean(pick(ex, ["paper_text", "full_text", "abstract"]))[:3200]
    return f'You are a careful conference self-reviewer. Return only valid JSON.\nRUBRIC:\n{json.dumps(rubric, ensure_ascii=False)}\nPAPER:\n{paper}\nJSON:'

def build_target(ex):
    obj = {
        "overall_score": round(float(ex.get("normalized_overall_score", 0.5)), 3),
        "decision": "ACCEPT" if str(ex.get("decision_label", "")).upper().startswith("A") else "REJECT",
        "summary": clean(pick(ex, ["aspect_summary_of_the_paper", "abstract", "title"]))[:300],
        "strengths": split_items(pick(ex, ["aspect_strength_and_weaknesses", "aspect_main_review", "aspect_review"])),
        "weaknesses": split_items(pick(ex, ["aspect_strength_and_weaknesses", "aspect_main_review", "aspect_review"])),
        "confidence": conf(ex.get("aspect_confidence", "")),
    }
    return json.dumps(obj, ensure_ascii=False)

def main():
    t0 = time.time()
    try:
        import torch
        from datasets import Dataset
        from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments, DataCollatorForLanguageModeling
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        try:
            from transformers import BitsAndBytesConfig
        except Exception:
            BitsAndBytesConfig = None
    except Exception as e:
        (ROOT / "results.json").write_text(json.dumps({"status":"error","error":"missing_dependency","detail":str(e)}, indent=2))
        return
    rubric = json.loads((ROOT / "rubric_template.json").read_text())
    train_rows = load_jsonl(TASK1 / "train.jsonl", 3000)
    val_rows = load_jsonl(TASK1 / "validation.jsonl", 300)
    template = {"model_candidates":["Qwen/Qwen2.5-0.5B-Instruct","TinyLlama/TinyLlama-1.1B-Chat-v1.0","distilgpt2"],"train_examples":len(train_rows),"val_examples":len(val_rows)}
    (ROOT / "prompt_template_used.json").write_text(json.dumps(template, indent=2))
    model = tok = None
    errs = []
    for name in template["model_candidates"]:
        try:
            qcfg = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16) if BitsAndBytesConfig else None
            kw = {"device_map":"auto"}
            if qcfg: kw["quantization_config"] = qcfg
            tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
            if tok.pad_token is None: tok.pad_token = tok.eos_token
            model = AutoModelForCausalLM.from_pretrained(name, trust_remote_code=True, **kw)
            if qcfg: model = prepare_model_for_kbit_training(model)
            break
        except Exception as e:
            errs.append(f"{name}: {e}")
    if model is None: raise RuntimeError("model_load_failed: " + " | ".join(errs))
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM", target_modules=["q_proj","v_proj","k_proj","o_proj","gate_proj","up_proj","down_proj","c_attn","c_proj"]))
    max_len = 768
    def encode(ex):
        text = build_prompt(rubric, ex) + build_target(ex) + (tok.eos_token or "")
        z = tok(text, truncation=True, max_length=max_len)
        z["labels"] = z["input_ids"][:]
        return z
    train_ds = Dataset.from_list([encode(x) for x in train_rows])
    val_ds = Dataset.from_list([encode(x) for x in val_rows[:64]])
    fp16 = torch.cuda.is_available()
    args = TrainingArguments(output_dir=str(ROOT / "checkpoints"), per_device_train_batch_size=1, gradient_accumulation_steps=8, per_device_eval_batch_size=1, learning_rate=2e-4, max_steps=120, warmup_steps=10, logging_steps=10, save_steps=120, eval_strategy="steps", eval_steps=60, save_total_limit=1, report_to="none", remove_unused_columns=False, fp16=fp16, bf16=False, gradient_checkpointing=True, do_train=True, do_eval=True)
    trainer_kw = {"model":model,"args":args,"train_dataset":train_ds,"eval_dataset":val_ds,"data_collator":DataCollatorForLanguageModeling(tok, mlm=False)}
    if "processing_class" in inspect.signature(Trainer.__init__).parameters: trainer_kw["processing_class"] = tok
    trainer = Trainer(**trainer_kw)
    sp("training", {"train":len(train_ds),"val":len(val_ds),"model":getattr(model.config,"_name_or_path","unknown")})
    trainer.train()
    model.save_pretrained(ROOT / "adapter")
    tok.save_pretrained(ROOT / "tokenizer")
    y_true = [1 if str(x.get("decision_label","")).upper().startswith("A") else 0 for x in val_rows]
    maj = 1 if sum(y_true) >= len(y_true) - sum(y_true) else 0
    tp = pp = ok = 0
    for ex, yt in zip(val_rows[:120], y_true[:120]):
        inp = tok(build_prompt(rubric, ex), return_tensors="pt", truncation=True, max_length=max_len).to(model.device)
        out = model.generate(**inp, max_new_tokens=160, do_sample=False, pad_token_id=tok.pad_token_id)
        txt = tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True)
        m = re.search(r"\{.*\}", txt, re.S)
        if not m: continue
        try:
            obj = json.loads(m.group(0)); ok += 1
            pred = 1 if str(obj.get("decision","")).upper().startswith("A") else 0
            tp += int(pred == yt); pp += 1
        except Exception:
            pass
    metrics = {
        "status":"ok","train_examples":len(train_rows),"val_examples":len(val_rows),"parse_rate":ok / max(1, min(120, len(val_rows))),
        "val_accuracy":tp / max(1, pp),"majority_baseline_accuracy":max(sum(y_true), len(y_true) - sum(y_true)) / max(1, len(y_true)),
        "beats_majority_baseline": (tp / max(1, pp)) > (max(sum(y_true), len(y_true) - sum(y_true)) / max(1, len(y_true))),
        "runtime_sec": round(time.time() - t0, 2)
    }
    if metrics["parse_rate"] < 0.95 and abs((tp / max(1, pp)) - metrics["majority_baseline_accuracy"]) < 0.02:
        seed = {"title":"Rubric-conditioned LoRA reviewer under-parses or collapses to majority decision","summary":"Compact causal LM often emits non-parseable JSON or near-majority decisions under short-step fine-tuning.","seed_type":"broken_assumption","trigger":metrics,"follow_up_questions":["Would stricter response templates or constrained decoding fix parseability?","Does a smaller train subset with shorter prompts improve decision fidelity?"],"tags":["lora","json-generation","reviewer"],"confidence":0.78,"evidence_paths":["results.json","prompt_template_used.json"]}
        metrics["research_seed"] = seed
        (ROOT / "research_seed.json").write_text(json.dumps(seed, indent=2))
    (ROOT / "results.json").write_text(json.dumps(metrics, indent=2))
    sp(json.dumps(metrics, indent=2))

if __name__ == "__main__":
    try: main()
    except Exception as e:
        Path("results.json").write_text(json.dumps({"status":"error","error_type":type(e).__name__,"error":str(e),"traceback":traceback.format_exc()}, indent=2))
        sp(type(e).__name__, e)