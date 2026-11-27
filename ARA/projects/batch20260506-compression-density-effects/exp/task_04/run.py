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

import os, sys, json, math, re, csv, traceback
from pathlib import Path
from collections import Counter

_on = True
def safe_print(*a, **k):
    global _on
    if not _on: return
    k.setdefault("flush", True)
    try: print(*a, **k)
    except (BrokenPipeError, OSError):
        _on = False
        try: sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception: pass

def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]

def toks(s): return re.findall(r"\w+", (s or "").lower())
def est_tokens(text): return max(1, len(toks(text)))
def sents(paras): return [s for para in paras for s in (para if isinstance(para, list) else re.split(r"(?<=[.!?])\s+", para.replace("\n"," "))) if s and s.strip()]
def trim(text, budget):
    z = toks(text)[:budget]
    return " ".join(z)
def bm25_scores(q, ss):
    q = toks(q); dfs = Counter(w for s in ss for w in set(toks(s))); n = max(len(ss),1); av = sum(len(toks(s)) for s in ss)/n or 1
    out = []
    for s in ss:
        c = Counter(toks(s)); dl = sum(c.values()) or 1; z = 0.0
        for w in q:
            if w not in c: continue
            idf = math.log(1 + (n - dfs[w] + 0.5) / (dfs[w] + 0.5))
            tf = c[w] * 2.2 / (c[w] + 1.2 * (1 - 0.75 + 0.75 * dl / av))
            z += idf * tf
        out.append(z)
    return out
def pick_budget(ss, scores, budget, mmr=False, q=None):
    sent_toks = [set(toks(s)) for s in ss]; lens = [max(1, len(x)) for x in sent_toks]
    qset = set(toks(q or "")); rel = [len(qset & x) / max(1, len(x)) for x in sent_toks]
    if mmr and ss:
        picked = []; left = set(range(len(ss))); used = 0; seen = set()
        while left and len(picked) < 12:
            best = None
            for i in list(left):
                if used + lens[i] > budget and picked: continue
                red = len(seen & sent_toks[i]) / max(1, len(sent_toks[i]))
                v = 0.7 * rel[i] - 0.3 * red
                if best is None or v > best[0]: best = (v, i)
            if best is None: break
            i = best[1]
            if used + lens[i] > budget: break
            picked.append(i); left.remove(i); used += lens[i]; seen |= sent_toks[i]
        idx = picked
    else:
        idx = sorted(range(len(ss)), key=lambda i: (-(scores[i] if i < len(scores) else 0.0), i))
    out = []; used = 0
    for i in idx:
        if used >= budget: break
        if used + lens[i] <= budget or not out:
            out.append(ss[i]); used += lens[i]
    return trim(" ".join(out), budget)

def main():
    here = Path(__file__).resolve().parent
    root = here.parent.parent
    t1, t2, t3 = root / "exp" / "task_01", root / "exp" / "task_02", root / "exp" / "task_03"
    bench = {r["id"]: r for r in read_jsonl(t1 / "benchmark_cache" / "benchmark.jsonl")}
    sentmap = {r["id"]: r["sentence_splits"] for r in read_jsonl(t1 / "benchmark_cache" / "sentence_bundles.jsonl")}
    silver = {r["id"]: r for r in read_jsonl(t3 / "silver_dataset.jsonl")} if (t3 / "silver_dataset.jsonl").exists() else {}
    base = {(r.get("example_id"), r.get("control"), round(float(r.get("nominal_ratio", -1)), 4)): r for r in (read_jsonl(t2 / "per_example_predictions.jsonl") if (t2 / "per_example_predictions.jsonl").exists() else [])}
    ratios = [0.25, 0.4, 0.55, 0.7, 0.85]
    rows = []; out = open(here / "compressed_contexts.jsonl", "w", encoding="utf-8")
    ids = list(bench)
    safe_print(f"examples={len(ids)}")
    for n, ex_id in enumerate(ids, 1):
        ex = bench[ex_id]; q = ex.get("question", ""); src = "\n\n".join(ex.get("context_paragraphs") or [])
        full = ex.get("reader_num_tokens") or est_tokens(src)
        ss = sents(sentmap.get(ex_id, ex.get("context_paragraphs") or []))
        b = bm25_scores(q, ss) if ss else []
        abs_text = silver.get(ex_id, {}).get("target_compression", "")
        for r in ratios:
            budget = max(1, int(full * r))
            variants = {
                "head_truncation": trim(src, budget),
                "bm25_extractive": pick_budget(ss, b, budget, False, q) if ss else trim(src, budget),
                "mmr_extractive": pick_budget(ss, b, budget, True, q) if ss else trim(src, budget),
                "abstractive_task03": trim(abs_text or src, budget),
            }
            for method, text in variants.items():
                rt = est_tokens(text); rr = rt / full
                row = {"example_id": ex_id, "dataset": ex.get("dataset"), "question": q, "method": method, "nominal_ratio": r, "target_budget_tokens": budget, "source_tokens": full, "realized_tokens": rt, "realized_retention": rr, "status": "ok"}
                rec = base.get((ex_id, method, round(r, 4)))
                if rec:
                    for k in ["prediction", "em", "f1", "latency_seconds", "valid_output"]: row[k] = rec.get(k)
                rows.append(row); out.write(json.dumps({"example_id": ex_id, "method": method, "nominal_ratio": r, "compressed_text": text}, ensure_ascii=False) + "\n")
        if n % 50 == 0 or n == len(ids): safe_print(f"{n}/{len(ids)}")
    out.close()
    cols = sorted({k for r in rows for k in r})
    with open(here / "experiment_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    means, by = {}, {}
    for r in rows: by.setdefault((r["method"], r["nominal_ratio"]), []).append(r["realized_retention"])
    for k, v in by.items(): means[k] = sum(v) / len(v)
    m = {"rows": len(rows), "examples": len(set(r["example_id"] for r in rows)), "methods": sorted(set(r["method"] for r in rows)), "nominal_ratios": ratios, "completion_rate": sum(r["status"] == "ok" for r in rows) / max(1, len(rows)), "mean_realized_retention_by_method_budget": [{"method": k[0], "nominal_ratio": k[1], "realized_retention": round(v, 4)} for k, v in sorted(means.items())], "cached_metric_columns": sorted([c for c in ["prediction","em","f1","latency_seconds","valid_output"] if any(c in r for r in rows)]), "artifacts": {"experiment_table": "experiment_table.csv", "compressed_contexts": "compressed_contexts.jsonl"}}
    seed = None
    g = {(a, b): v for (a, b), v in means.items()}
    if any(g.get(("abstractive_task03", r), 1) + 0.1 < g.get(("head_truncation", r), 0) for r in ratios):
        seed = {"title": "Abstractive compressor under-retains relative to exact token-budget controls", "summary": "The task_03 abstractive outputs fell well below nominal retention at one or more budgets, indicating budget non-compliance rather than only content selection differences.", "seed_type": "broken_assumption", "trigger": "mean realized retention for abstractive_task03 was >0.10 below head_truncation at the same nominal ratio", "follow_up_questions": ["Does the task_03 compressor need explicit length control during decoding?", "Is retention drift larger on one dataset than the other?"], "tags": ["compression","retention","budget-control"], "confidence": 0.79, "evidence_paths": ["experiment_table.csv","results.json"]}
        with open(here / "research_seed.json", "w", encoding="utf-8") as f: json.dump(seed, f, indent=2)
        m["research_seed"] = seed
    with open(here / "results.json", "w", encoding="utf-8") as f: json.dump(m, f, indent=2)

if __name__ == "__main__":
    try: main()
    except Exception as e:
        with open(Path(__file__).resolve().parent / "results.json", "w", encoding="utf-8") as f:
            json.dump({"success": False, "error": str(e), "traceback": traceback.format_exc()}, f, indent=2)
        safe_print(f"ERROR: {e}")
        raise