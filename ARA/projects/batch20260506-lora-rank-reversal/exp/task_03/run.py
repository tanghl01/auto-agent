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

import os, sys, json, time, math, traceback
from pathlib import Path
import pandas as pd, torch
from datasets import load_from_disk
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments, DataCollatorWithPadding
from peft import LoraConfig, TaskType, get_peft_model

_p = print
_ok = True
def safe_print(*a, **k):
    global _ok
    if not _ok: return
    k.setdefault("flush", True)
    try: _p(*a, **k)
    except (BrokenPipeError, OSError):
        _ok = False
        try: sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception: pass

root = Path(__file__).resolve().parent
task1 = root.parent / "task_01"
out = root / "artifacts"
out.mkdir(exist_ok=True)
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
res = {"project_root": str(root), "runs": [], "errors": []}
specs = {"sst_2": ("sentence", 2), "ag_news": ("text", 4), "trec": ("text", 6)}
ranks = [2, 8, 16, 64]
base_min_steps = int(os.environ.get("BASE_MIN_STEPS", "8"))
max_minutes = float(os.environ.get("MAX_TRAIN_MINUTES", "29"))

def jdump(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2), encoding="utf-8")

def tok_fn(tok, key):
    return lambda b: tok(b[key], truncation=True, max_length=256)

def metric_fn(p):
    y = torch.tensor(p.label_ids)
    z = torch.tensor(p.predictions).argmax(-1)
    return {"accuracy": float((y == z).float().mean().item())}

try:
    man = pd.read_csv(task1 / "artifacts/budgets/condition_budget_table.csv")
    man = man[man["dataset_slug"].isin(specs) & man["rank"].isin(ranks) & man["pilot_grid_complete"] & man["feasible_slice"]]
    picks = []
    for ds in ["sst_2", "trec", "ag_news"]:
        sub = man[man["dataset_slug"] == ds].sort_values(["examples_per_class", "draw_id", "rank"])
        if len(sub): picks.append(sub[sub["examples_per_class"] == sub["examples_per_class"].max()].head(4))
    plan = pd.concat(picks, ignore_index=True) if picks else pd.DataFrame()
    safe_print("planned_runs", len(plan))
    try:
        tok = AutoTokenizer.from_pretrained("roberta-base", local_files_only=True)
    except Exception as e:
        raise RuntimeError("roberta-base is not available in local HuggingFace cache; offline run would hang otherwise") from e
    for _, r in plan.iterrows():
        ds, rank, epc, draw = r["dataset_slug"], int(r["rank"]), int(r["examples_per_class"]), int(r["draw_id"])
        run_id = f"{ds}_epc{epc:03d}_draw{draw:02d}_rank{rank}"
        run_dir = out / "runs" / run_id
        log_path = run_dir / "train_log.json"
        t0 = time.time()
        item = {"run_id": run_id, "dataset_slug": ds, "rank": rank, "examples_per_class": epc, "draw_id": draw}
        try:
            text_key, nlab = specs[ds]
            ds_root = task1 / "artifacts/datasets" / ds
            if not ds_root.exists(): raise FileNotFoundError(f"missing saved dataset for {ds}")
            dd = load_from_disk(str(ds_root))
            slice_meta = json.loads((task1 / r["slice_definition_path"]).read_text())
            train_ds = dd["train"].select(slice_meta["slice_indices"]).map(tok_fn(tok, text_key), batched=True)
            eval_split = "validation" if "validation" in dd else ("test" if "test" in dd else list(dd.keys())[-1])
            eval_ds = dd[eval_split].select(range(min(1024, len(dd[eval_split])))).map(tok_fn(tok, text_key), batched=True)
            ref = plan[(plan["dataset_slug"] == ds) & (plan["examples_per_class"] == epc) & (plan["draw_id"] == draw)]["max_steps"].min()
            scaled_steps = max(base_min_steps, int(math.ceil(base_min_steps * int(r["max_steps"]) / int(ref))))
            bs = min(int(r["batch_size"]), 8)
            gas = max(1, int(math.ceil(int(r["effective_batch_size"]) / bs)))
            model = AutoModelForSequenceClassification.from_pretrained("roberta-base", num_labels=nlab, local_files_only=True)
            model = get_peft_model(model, LoraConfig(r=rank, lora_alpha=max(8, rank * 2), lora_dropout=0.05, bias="none", task_type=TaskType.SEQ_CLS, target_modules=["query", "value"]))
            if torch.cuda.is_available():
                torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
            args = TrainingArguments(output_dir=str(run_dir / "ckpt"), per_device_train_batch_size=bs, per_device_eval_batch_size=16, gradient_accumulation_steps=gas, max_steps=scaled_steps, learning_rate=2e-4, warmup_ratio=0.06, logging_steps=max(1, scaled_steps // 4), save_strategy="no", eval_strategy="no", report_to="none", fp16=torch.cuda.is_available(), bf16=False, dataloader_num_workers=0, remove_unused_columns=True, seed=draw + rank, disable_tqdm=True, skip_memory_metrics=True)
            trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=eval_ds, tokenizer=tok, data_collator=DataCollatorWithPadding(tok), compute_metrics=metric_fn)
            safe_print("train", run_id, "steps", scaled_steps)
            train_metrics = trainer.train().metrics
            eval_metrics = trainer.evaluate()
            trainer.save_model(str(run_dir / "adapter"))
            elapsed = time.time() - t0
            mem = round(torch.cuda.max_memory_allocated() / 2**30, 3) if torch.cuda.is_available() else None
            item.update({"status": "ok", "step_budget_manifest": int(r["max_steps"]), "step_budget_scaled": scaled_steps, "effective_batch_size": bs * gas, "wall_time_sec": round(elapsed, 2), "max_memory_gb": mem, "train_metrics": train_metrics, "eval_metrics": eval_metrics})
            jdump(log_path, item)
            if elapsed > max_minutes * 60: item["warning"] = "run exceeded requested wall-clock budget"
        except Exception as e:
            item.update({"status": "error", "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc(limit=2)})
            jdump(log_path, item)
            res["errors"].append({"run_id": run_id, "error": item["error"]})
        res["runs"].append(item)
        jdump(root / "results.json", res)
except Exception as e:
    res["status"] = "error"
    res["fatal_error"] = f"{type(e).__name__}: {e}"
    res["traceback"] = traceback.format_exc(limit=4)

done = sum(x.get("status") == "ok" for x in res["runs"])
res["status"] = "ok" if done else res.get("status", "partial_ok" if res["runs"] else "error")
res["summary"] = {"planned_runs": len(res["runs"]), "completed_runs": done, "target_ranks": ranks, "datasets_attempted": sorted({x["dataset_slug"] for x in res["runs"]})}
jdump(root / "results.json", res)
safe_print("completed_runs", done)