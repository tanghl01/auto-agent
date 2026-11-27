
import os as __ara_os
import sys as __ara_sys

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


import json, re, sys, time, traceback
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

def safe_print(*a, **k):
    try:
        print(*a, **k, flush=True)
    except (BrokenPipeError, OSError):
        pass

ROOT = next((p for p in Path(__file__).resolve().parents if (p / "projects" / "prompt-compression-tradeoffs").exists()), Path(__file__).resolve().parent)
ART = ROOT / "projects" / "prompt-compression-tradeoffs" / "exp" / "rev01_task_02" / "prompt_manifest.jsonl"
OUT = Path(".")
TOK = MOD = None

def norm(s): return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())
def toks(s): return TOK(s, add_special_tokens=False)["input_ids"]
def tlen(s): return len(toks(s))
def dec(ids): return TOK.decode(ids, skip_special_tokens=True).strip()
def clip_tokens(s, n): return dec(toks(s)[:max(1, n)])
def sents(s): return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", s) if x.strip()]
def common(a, b): return len(set(norm(a).split()) & set(norm(b).split()))
def em(pred, refs): p = norm(pred); return float(any(p == norm(r) for r in refs if r))
def f1(pred, refs):
    p = norm(pred).split(); best = 0.0
    for r in refs:
        g = norm(r).split(); c = sum((Counter(p) & Counter(g)).values())
        best = max(best, 0.0 if not c else 2 * c / (len(p) + len(g)))
    return best
def rouge1(pred, ref): return f1(pred, [ref])
def rougel(pred, ref):
    a, b = norm(pred).split(), norm(ref).split()
    dp = [0] * (len(b) + 1)
    for x in a:
        prev = 0
        for j, y in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev + 1 if x == y else max(dp[j], dp[j - 1])
            prev = cur
    l = dp[-1]
    return 0.0 if not l else 2 * l / (len(a) + len(b))

def gen(system, user, max_new=48):
    prompt = TOK.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}], tokenize=False, add_generation_prompt=True) if hasattr(TOK, "apply_chat_template") else f"System: {system}\nUser: {user}\nAssistant:"
    x = TOK(prompt, return_tensors="pt", truncation=True, max_length=min(3072, getattr(TOK, "model_max_length", 3072))).to(MOD.device)
    n = x["input_ids"].shape[1]; t0 = time.time()
    y = MOD.generate(**x, max_new_tokens=max_new, do_sample=False, pad_token_id=TOK.pad_token_id, eos_token_id=TOK.eos_token_id, use_cache=True)
    return dec(y[0][n:]), n, int(y.shape[1] - n), time.time() - t0

def select_first(text, budget):
    out = []
    for s in sents(text):
        if tlen(" ".join(out + [s])) > budget and out: break
        out.append(s)
        if tlen(" ".join(out)) >= budget: break
    return clip_tokens(" ".join(out) or text, budget)

def score_extract(text, budget, query=""):
    xs = sents(text) or [text]
    ranked = sorted(range(len(xs)), key=lambda i: (2 * common(xs[i], query), common(xs[i], text[:400]), -i), reverse=True)
    keep = []
    for i in ranked:
        cand = " ".join(keep + [xs[i]])
        if tlen(cand) <= int(budget * 1.1) or not keep: keep.append(xs[i])
        if tlen(" ".join(keep)) >= budget: break
    return clip_tokens(" ".join(sorted(keep, key=lambda z: xs.index(z))) or text, budget)

def extractive(text, budget, query=""):
    xs = sents(text) or [text]
    ranked = sorted(range(len(xs)), key=lambda i: (3 * common(xs[i], query), len(set(norm(xs[i]).split())), -i), reverse=True)
    out = []
    for i in ranked:
        cand = " ".join(out + [xs[i]])
        if tlen(cand) <= int(budget * 1.15) or not out: out.append(xs[i])
        if tlen(" ".join(out)) >= budget: break
    return clip_tokens(" ".join(sorted(out, key=lambda z: xs.index(z))) or text, budget)

def abstractive(text, budget, query=""):
    x, *_ = gen("Compress text faithfully and keep key facts.", f"Target about {budget} tokens.\nQuestion: {query}\n\nText:\n{text}\n\nCompressed text only:", min(128, budget + 24))
    return clip_tokens(x or text, budget)

def compress(method, text, ratio, query=""):
    orig = max(1, tlen(text)); budget = orig if method == "uncompressed" else max(16, int(orig * ratio))
    if method == "uncompressed": comp = text
    elif method == "truncation": comp = clip_tokens(text, budget)
    elif method == "select_first": comp = select_first(text, budget)
    elif method == "score_baseline": comp = score_extract(text, budget, query)
    elif method == "extractive": comp = extractive(text, budget, query)
    elif method == "abstractive": comp = abstractive(text, budget, query)
    elif method == "hybrid": comp = abstractive(extractive(text, max(budget, int(budget * 1.6)), query), budget, query)
    else: raise ValueError(method)
    kept = max(1, tlen(comp))
    return comp, kept, orig, kept / orig

def parse_manifest():
    rows = []
    for line in ART.read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if x["task_type"] == "qa":
            m = re.match(r"Context:\n(.*?)\n\nQuestion:\s*(.*?)\n\n", x["prompt_text"], re.S)
            if m: rows.append({"task": "qa", "id": x["example_id"], "source": m.group(1).strip(), "query": m.group(2).strip(), "refs": [x["reference_text"]]})
        elif x["task_type"] == "summarization":
            m = re.match(r"Document:\n(.*?)\n\nWrite a concise summary\.", x["prompt_text"], re.S)
            if m: rows.append({"task": "summarization", "id": x["example_id"], "source": m.group(1).strip(), "query": "", "refs": [x["reference_text"]]})
    return rows

def main():
    global TOK, MOD
    if not ART.exists(): raise FileNotFoundError(f"missing artifact manifest: {ART}")
    examples = parse_manifest()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    name = "Qwen/Qwen2.5-0.5B-Instruct"
    safe_print(f"[load] {name} on {dev}")
    TOK = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
    if TOK.pad_token_id is None: TOK.pad_token = TOK.eos_token or TOK.unk_token
    MOD = AutoModelForCausalLM.from_pretrained(name, torch_dtype=torch.float16 if dev == "cuda" else torch.float32, device_map="auto" if dev == "cuda" else None, trust_remote_code=True)
    if dev != "cuda": MOD.to(dev)
    MOD.eval()
    methods, ratios, recs, by_key = ["uncompressed", "truncation", "select_first", "score_baseline", "extractive", "abstractive", "hybrid"], [0.35, 0.55], [], defaultdict(list)
    total = len(examples) * (1 + (len(methods) - 1) * len(ratios)); i = 0
    for ex in examples:
        for m in methods:
            for r in ([1.0] if m == "uncompressed" else ratios):
                i += 1; safe_print(f"[run] {i}/{total} {ex['task']} {m}@{r:.2f} {ex['id']}")
                try:
                    comp, kept, orig, rr = compress(m, ex["source"], r, ex["query"])
                    if ex["task"] == "qa":
                        raw, ain, aout, lat = gen("Answer from context only. If missing, say unanswerable.", f"Context:\n{comp}\n\nQuestion: {ex['query']}\n\nShort answer only.", 24)
                        pred = re.split(r"[\n\r]", raw.strip())[0][:200].strip(" -:*")
                        rec = {"em": em(pred, ex["refs"]), "f1": f1(pred, ex["refs"])}
                    else:
                        pred, ain, aout, lat = gen("Write a faithful one-sentence summary.", f"Document:\n{comp}\n\nSummary:", 48)
                        pred = re.split(r"[\n\r]", pred.strip())[0][:400]
                        rec = {"rouge1": rouge1(pred, ex["refs"][0]), "rougel": rougel(pred, ex["refs"][0])}
                    rec.update({"task": ex["task"], "example_id": ex["id"], "method": m, "target_ratio": r, "realized_ratio": rr, "orig_tokens": orig, "kept_tokens": kept, "budget_bin": pd.cut([rr], [0, .25, .5, .75, 1.01], labels=["<=0.25", "0.25-0.5", "0.5-0.75", "0.75-1.0"])[0], "prediction": pred, "reference": ex["refs"][0], "answer_input_tokens": ain, "answer_output_tokens": aout, "latency_sec": lat})
                except Exception as e:
                    rec = {"task": ex["task"], "example_id": ex["id"], "method": m, "target_ratio": r, "error": str(e), "traceback": traceback.format_exc(limit=2)}
                recs.append(rec); by_key[f"{m}@{r:.2f}"].append(rec)
    for k, xs in by_key.items():
        Path(f"predictions_{k.replace('@','_').replace('.','p')}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in xs), encoding="utf-8")
    df = pd.DataFrame([x for x in recs if "error" not in x]); df.to_json("per_example_logs.jsonl", orient="records", lines=True, force_ascii=False)
    out = {"status": "ok", "project_root": str(ROOT), "artifact_manifest": str(ART), "model": name, "device": dev, "families_run": sorted(df.task.unique().tolist()), "families_skipped": ["code", "dialogue"], "n_examples": int(df.example_id.nunique()), "n_runs": int(len(df)), "per_method_files": sorted(str(p.name) for p in OUT.glob("predictions_*.jsonl")), "metrics_by_task_bin": {}, "errors": [x for x in recs if "error" in x][:20]}
    for (task, b, m), g in df.groupby(["task", "budget_bin", "method"], dropna=False):
        z = {"n": int(len(g)), "mean_realized_ratio": float(g.realized_ratio.mean()), "mean_kept_tokens": float(g.kept_tokens.mean())}
        if task == "qa": z.update({"exact_match": float(g.em.mean()), "f1": float(g.f1.mean())})
        else: z.update({"rouge1": float(g.rouge1.mean()), "rougel": float(g.rougel.mean())})
        out["metrics_by_task_bin"][f"{task}|{b}|{m}"] = z
    Path("results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    safe_print("[done] wrote results.json and per-example files")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        Path("results.json").write_text(json.dumps({"status": "error", "error": str(e), "traceback": traceback.format_exc()}, indent=2), encoding="utf-8")
        safe_print(f"[error] {e}")
        sys.exit(1)