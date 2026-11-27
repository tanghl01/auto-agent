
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


import json, os, sys, time, random, traceback
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from accelerate import Accelerator
from peft import LoraConfig, TaskType, get_peft_model
from sklearn.datasets import fetch_openml
from sklearn.preprocessing import LabelEncoder
from transformers import AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding, Trainer, TrainingArguments

BROKEN = False

def safe_print(*a, **k):
    global BROKEN
    if BROKEN: return
    k.setdefault("flush", True)
    try: print(*a, **k)
    except (BrokenPipeError, OSError):
        BROKEN = True
        try: sys.stdout = open(os.devnull, "w")
        except Exception: pass

def dump(p, x): p.write_text(json.dumps(x, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
def take(ix, n): return ix if len(ix) <= n else random.sample(list(ix), n)
def row_text(df, cols): return df[cols].astype(object).fillna("NA").apply(lambda r: "; ".join(f"{c}={str(v)[:24]}" for c, v in r.items()), axis=1).tolist()

def probs_to_csv(path, idx, y, p, enc):
    cols = [f"prob_{i}_{str(c).replace(' ','_')}" for i, c in enumerate(enc.classes_)]
    pred = p.argmax(1)
    df = pd.DataFrame({"row_index": idx, "true_label_index": y, "true_label": enc.inverse_transform(y), "pred_label_index": pred, "pred_label": enc.inverse_transform(pred)})
    for i, c in enumerate(cols): df[c] = p[:, i]
    df.to_csv(path, index=False)

def main():
    random.seed(42); np.random.seed(42); torch.manual_seed(42)
    here = Path(__file__).resolve().parent
    task01 = here.parent / "task_01" / "datasets"
    manifest = json.loads((task01 / "manifest.json").read_text())
    acc = Accelerator()
    model_name = os.environ.get("HF_MODEL_NAME", "distilbert-base-uncased")
    out = {"model_name": model_name, "device": str(acc.device), "cuda": torch.cuda.is_available(), "datasets": [], "errors": []}
    picked = [d["dataset_slug"] for d in manifest["datasets"] if d["n_features_used"] <= 20 and d["n_rows"] <= 10000 and 3 <= d["n_classes"] <= 10][:4]
    tok = AutoTokenizer.from_pretrained(model_name)
    if tok.pad_token is None: tok.pad_token = tok.eos_token or tok.unk_token
    for slug in picked:
        t0 = time.time()
        try:
            meta = json.loads((task01 / slug / "metadata.json").read_text())
            schema = json.loads((task01 / slug / "feature_schema.json").read_text())
            splits = json.loads((task01 / slug / "splits.json").read_text())
            safe_print(f"[{slug}] loading")
            bunch = fetch_openml(data_id=meta["data_id"], as_frame=True)
            X = bunch.data if isinstance(bunch.data, pd.DataFrame) else pd.DataFrame(bunch.data)
            y = pd.Series(bunch.target, name=meta["target_name"]).astype(str)
            cols = (schema["numeric_columns"] + schema["categorical_columns"])[:20]
            enc = LabelEncoder().fit(y.iloc[splits["train"]].astype(str))
            tr, ca, te = take(splits["train"], 4000), take(splits["calibration"], 1000), take(splits["test"], 1000)
            data = {}
            for name, ix in [("train", tr), ("calibration", ca), ("test", te)]:
                data[name] = {"text": row_text(X.iloc[ix], cols), "labels": enc.transform(y.iloc[ix].astype(str)), "idx": ix}
            model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=len(enc.classes_), ignore_mismatched_sizes=True)
            model.config.pad_token_id = tok.pad_token_id
            model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_CLS, r=8, lora_alpha=16, lora_dropout=0.1, target_modules=["q_lin", "k_lin", "v_lin"]))
            def ds(name):
                z = data[name]
                d = {"text": z["text"], "labels": z["labels"]}
                from datasets import Dataset
                d = Dataset.from_dict(d).map(lambda b: tok(b["text"], truncation=True, max_length=256), batched=True, remove_columns=["text"])
                d.set_format("torch")
                return d
            train_ds, eval_ds = ds("train"), ds("calibration")
            args = TrainingArguments(output_dir=str(here / "outputs" / slug / "trainer_tmp"), remove_unused_columns=False, evaluation_strategy="epoch", save_strategy="no", logging_strategy="steps", logging_steps=10, max_steps=80, per_device_train_batch_size=16, per_device_eval_batch_size=32, learning_rate=2e-4, warmup_ratio=0.1, weight_decay=0.01, fp16=torch.cuda.is_available(), report_to=[])
            trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=eval_ds, tokenizer=tok, data_collator=DataCollatorWithPadding(tok))
            safe_print(f"[{slug}] training")
            trainer.train()
            ds_out = here / "outputs" / slug
            (ds_out / "checkpoints" / "adapter").mkdir(parents=True, exist_ok=True)
            model.save_pretrained(ds_out / "checkpoints" / "adapter"); tok.save_pretrained(ds_out / "checkpoints" / "adapter")
            metrics = {"dataset_slug": slug, "n_classes": int(len(enc.classes_)), "n_features": int(len(cols)), "train_rows": len(tr), "calibration_rows": len(ca), "test_rows": len(te)}
            for split in ["calibration", "test"]:
                pred_ds = ds(split)
                logits = trainer.predict(pred_ds).predictions
                probs = torch.softmax(torch.tensor(logits), dim=1).cpu().numpy()
                probs_to_csv(ds_out / f"{split}_predictions.csv", data[split]["idx"], np.array(data[split]["labels"]), probs, enc)
                acc1 = float((probs.argmax(1) == np.array(data[split]["labels"])).mean())
                metrics[f"{split}_accuracy"] = acc1
            metrics["runtime_seconds"] = round(time.time() - t0, 2)
            if torch.cuda.is_available(): metrics["max_memory_gb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 3, 3)
            out["datasets"].append(metrics)
            dump(ds_out / "training_summary.json", metrics)
            safe_print(f"[{slug}] done in {metrics['runtime_seconds']}s")
            if time.time() - t0 > 1800: safe_print(f"[{slug}] exceeded 30 min budget")
        except Exception as e:
            err = {"dataset_slug": slug, "error": str(e), "traceback": traceback.format_exc(limit=3)}
            out["errors"].append(err)
            safe_print(f"[{slug}] failed: {e}")
    out["completed"] = len(out["datasets"]); out["failed"] = len(out["errors"])
    dump(here / "results.json", out)
    safe_print(json.dumps({"completed": out["completed"], "failed": out["failed"]}))

if __name__ == "__main__":
    try: main()
    except Exception as e:
        dump(Path(__file__).resolve().parent / "results.json", {"completed": 0, "failed": 1, "errors": [{"error": str(e), "traceback": traceback.format_exc(limit=5)}]})
        safe_print(f"fatal: {e}")