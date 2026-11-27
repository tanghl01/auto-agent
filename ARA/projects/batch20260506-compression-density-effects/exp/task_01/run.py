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

import json, os, random, re, sys, time, inspect
from pathlib import Path
import pandas as pd
from datasets import load_dataset
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "benchmark_cache"
SCHEMA = CACHE / "schemas"
OUT = CACHE / "benchmark.jsonl"
SENT = CACHE / "sentence_bundles.jsonl"
RES = ROOT / "results.json"
random.seed(42)
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "120")
os.environ.setdefault("HF_DATASETS_CACHE", str(CACHE / "hf"))

def p(*a, **k):
    try: print(*a, **k); sys.stdout.flush()
    except BrokenPipeError: pass

def sent_split(t):
    t = re.sub(r"\s+", " ", (t or "").strip())
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()] or ([t] if t else [])

def first_nonempty(v):
    if isinstance(v, list):
        for x in v:
            if isinstance(x, str) and x.strip(): return x.strip()
    return v.strip() if isinstance(v, str) and v.strip() else ""

def load_stream(name, cfg, split):
    err = None
    for i in range(5):
        try: return load_dataset(name, cfg, split=split, streaming=True)
        except Exception as e:
            err = e; time.sleep(2 ** i)
    raise err

def get_schema(name, cfg, split):
    path = SCHEMA / f"{name}__{cfg}__{split}.json"
    if path.exists(): return json.loads(path.read_text())
    ds = load_dataset(name, cfg, split=split)
    ex = next(iter(ds))
    meta = {"dataset_name": name, "config_name": cfg, "split_name": split,
            "num_rows": getattr(ds, "num_rows", None),
            "features": {k: str(v) for k, v in ds.features.items()},
            "example_keys": sorted(ex)}
    path.write_text(json.dumps(meta, indent=2))
    return meta

def norm_trivia(ex, tok):
    ctx = []
    ep, sr = ex.get("entity_pages") or {}, ex.get("search_results") or {}
    for src in (ep.get("wiki_context") or []) + (sr.get("search_context") or []):
        if isinstance(src, str) and src.strip(): ctx.append(src.strip())
    ans = ex.get("answer") or {}
    gold = []
    for v in [ans.get("value"), ans.get("normalized_value"), *(ans.get("aliases") or []), *(ans.get("normalized_aliases") or [])]:
        if isinstance(v, str) and v.strip() and v not in gold: gold.append(v.strip())
    if not ex.get("question") or not gold or not ctx: return None
    sents = [sent_split(x) for x in ctx[:8]]
    ids = tok(ex["question"] + "\n\n" + "\n\n".join(ctx[:6]), add_special_tokens=True)["input_ids"]
    return {"id": ex.get("question_id") or f"trivia_{abs(hash(ex['question']))}", "dataset": "trivia_qa", "hop_type": "single_hop",
            "question": ex["question"].strip(), "gold_answers": gold, "context_paragraphs": ctx[:8], "sentence_splits": sents,
            "tokenizer": tok.name_or_path, "reader_input_ids": ids, "reader_num_tokens": len(ids)}

def norm_hotpot(ex, tok):
    ctx = []
    raw = ex.get("context") or []
    if isinstance(raw, dict):
        titles, sents = raw.get("title") or [], raw.get("sentences") or []
        raw = list(zip(titles, sents))
    for item in raw:
        title, body = "", ""
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            title, body = item[0], item[1]
        if isinstance(body, list): body = " ".join(x for x in body if isinstance(x, str))
        txt = ((title + ": ") if title else "") + (body or "")
        if txt.strip(): ctx.append(txt.strip())
    if not ex.get("question") or not ex.get("answer") or not ctx: return None
    sents = [sent_split(x) for x in ctx[:10]]
    ids = tok(ex["question"] + "\n\n" + "\n\n".join(ctx[:8]), add_special_tokens=True)["input_ids"]
    return {"id": ex.get("id") or f"hotpot_{abs(hash(ex['question']))}", "dataset": "hotpot_qa", "hop_type": "multi_hop",
            "question": ex["question"].strip(), "gold_answers": [str(ex["answer"]).strip()], "context_paragraphs": ctx[:10], "sentence_splits": sents,
            "tokenizer": tok.name_or_path, "reader_input_ids": ids, "reader_num_tokens": len(ids)}

def sample(name, cfg, split, target, norm, tok):
    out, attempts = [], 0
    while len(out) < target and attempts < 3:
        attempts += 1
        seen = set(x["id"] for x in out)
        try:
            for ex in load_stream(name, cfg, split):
                row = norm(ex, tok)
                if row and row["id"] not in seen:
                    seen.add(row["id"]); out.append(row)
                    if len(out) % 100 == 0: p(f"{name}/{split}: {len(out)}/{target}")
                    if len(out) >= target: break
        except Exception as e:
            p(f"{name}/{split} retry {attempts}: {e}"); time.sleep(2 ** attempts)
    return out

def main():
    CACHE.mkdir(exist_ok=True); SCHEMA.mkdir(parents=True, exist_ok=True)
    tok_name = os.environ.get("READER_TOKENIZER", "google/flan-t5-base")
    p(f"tokenizer={tok_name}")
    sig = str(inspect.signature(AutoTokenizer.from_pretrained))
    p(f"AutoTokenizer.from_pretrained{sig}")
    tok = AutoTokenizer.from_pretrained(tok_name, use_fast=True)
    schemas = [get_schema("trivia_qa", "rc", "train"), get_schema("hotpot_qa", "distractor", "train")]
    rows = sample("trivia_qa", "rc", "train", 900, norm_trivia, tok) + sample("hotpot_qa", "distractor", "train", 700, norm_hotpot, tok)
    pd.DataFrame(rows).to_json(OUT, orient="records", lines=True, force_ascii=False)
    with SENT.open("w") as f:
        for r in rows: f.write(json.dumps({"id": r["id"], "dataset": r["dataset"], "sentence_splits": r["sentence_splits"]}, ensure_ascii=False) + "\n")
    valid = sum(1 for r in rows if r.get("reader_num_tokens", 0) > 0)
    metrics = {"tokenizer": tok_name, "total_examples": len(rows), "by_dataset": pd.Series([r["dataset"] for r in rows]).value_counts().to_dict(),
               "tokenized_ok": valid, "tokenized_ok_rate": valid / max(len(rows), 1), "avg_tokens": float(pd.Series([r["reader_num_tokens"] for r in rows]).mean() if rows else 0),
               "schemas": [str((SCHEMA / f"{s['dataset_name']}__{s['config_name']}__{s['split_name']}.json").relative_to(ROOT)) for s in schemas],
               "artifacts": {"benchmark": str(OUT.relative_to(ROOT)), "sentence_bundles": str(SENT.relative_to(ROOT))},
               "success": 1400 <= len(rows) <= 1800 and valid / max(len(rows), 1) >= 0.99}
    RES.write_text(json.dumps(metrics, indent=2))
    p(json.dumps(metrics, indent=2))

if __name__ == "__main__":
    try: main()
    except Exception as e:
        RES.write_text(json.dumps({"success": False, "error": str(e)}, indent=2))
        p(f"ERROR: {e}")
        raise