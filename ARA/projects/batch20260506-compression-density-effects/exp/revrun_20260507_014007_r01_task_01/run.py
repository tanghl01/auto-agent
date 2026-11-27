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

from pathlib import Path
import csv, json, math, random, statistics, sys, traceback, re

def sp(*a, **k):
    try: print(*a, **k)
    except BrokenPipeError: pass

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
OUT_CSV, OUT_JSONL, OUT_RES = ROOT / "audit_table.csv", ROOT / "audit_table.jsonl", ROOT / "results.json"
RAW_JSONL = ROOT / "_raw_audit_table.jsonl"
tok = lambda s: re.findall(r"\w+", (s or "").lower())

def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line: yield json.loads(line)

def read_csv(p):
    with open(p, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)

def overlap(a, b):
    a, b = tok(a), set(tok(b))
    return (sum(t in b for t in a) / len(a)) if a else None

def fnum(x):
    try: return float(x)
    except: return None

def gauss(a, b):
    n = len(b); m = [r[:] + [b[i]] for i, r in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i])); m[i], m[p] = m[p], m[i]
        if abs(m[i][i]) < 1e-12: return [0.0] * n
        d = m[i][i]; m[i] = [x / d for x in m[i]]
        for r in range(n):
            if r != i:
                d = m[r][i]; m[r] = [m[r][c] - d * m[i][c] for c in range(n + 1)]
    return [m[i][-1] for i in range(n)]

def fit_lr(xs, ys):
    p = len(xs[0]) + 1; xtx = [[0.0] * p for _ in range(p)]; xty = [0.0] * p
    for x, y in zip(xs, ys):
        v = [1.0] + x
        for i in range(p):
            xty[i] += v[i] * y
            for j in range(p): xtx[i][j] += v[i] * v[j]
    return gauss(xtx, xty)

def pred_lr(beta, x): return beta[0] + sum(beta[i + 1] * x[i] for i in range(len(x)))

def r2(y, p):
    if len(y) < 2: return None
    ym = sum(y) / len(y); den = sum((v - ym) ** 2 for v in y)
    return None if den <= 0 else 1 - sum((a - b) ** 2 for a, b in zip(y, p)) / den

def rmse(y, p): return (sum((a - b) ** 2 for a, b in zip(y, p)) / len(y)) ** 0.5 if y else None
def auroc(y, s):
    pos = [sv for yv, sv in zip(y, s) if yv > 0.5]; neg = [sv for yv, sv in zip(y, s) if yv <= 0.5]
    if not pos or not neg: return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))
def auprc(y, s):
    pairs = sorted(zip(s, y), reverse=True); pos = sum(y)
    if pos <= 0: return None
    tp = fp = 0; prev_r = area = 0.0
    for _, yy in pairs:
        tp += yy > 0.5; fp += yy <= 0.5
        prec, rec = tp / (tp + fp), tp / pos
        area += prec * max(0.0, rec - prev_r); prev_r = rec
    return area

def grouped_folds(groups, k=5):
    uniq = sorted(set(groups), key=lambda g: str(g)); random.Random(0).shuffle(uniq)
    bins = [set() for _ in range(min(k, len(uniq)) or 1)]
    for i, g in enumerate(uniq): bins[i % len(bins)].add(g)
    return bins

def ci(vals):
    vals = sorted(v for v in vals if v is not None)
    return None if not vals else [vals[max(0, int(.025 * (len(vals) - 1)))], vals[min(len(vals) - 1, int(.975 * (len(vals) - 1)))]]

def bootstrap(rows, scoref, n=200):
    if len(rows) < 4: return None
    rnd = random.Random(0); gs = list({r["group_id"] for r in rows}); vals = []
    for _ in range(n):
        keep = set(rnd.choice(gs) for _ in gs); sample = [r for r in rows if r["group_id"] in keep]
        vals.append(scoref(sample))
    return ci(vals)

def score_model(rows, feats, target, cls=False):
    rows = [r for r in rows if r.get(target) is not None and all(r.get(f) is not None for f in feats)]
    if len(rows) < 8 or len({r["group_id"] for r in rows}) < 2: return None
    preds = []
    for hold in grouped_folds([r["group_id"] for r in rows]):
        tr = [r for r in rows if r["group_id"] not in hold]; te = [r for r in rows if r["group_id"] in hold]
        if not tr or not te: continue
        beta = fit_lr([[r[f] for f in feats] for r in tr], [r[target] for r in tr])
        preds += [(r[target], pred_lr(beta, [r[f] for f in feats])) for r in te]
    if not preds: return None
    y, s = [a for a, _ in preds], [b for _, b in preds]
    out = {"n": len(rows), "groups": len({r["group_id"] for r in rows}), "features": feats}
    out["rmse"] = rmse(y, s)
    if cls: out.update({"auroc": auroc(y, s), "auprc": auprc(y, s)})
    else: out["cv_r2"] = r2(y, s)
    return out

def main():
    paths = [PARENT / "task_05" / "analysis_table.csv", OUT_JSONL, OUT_CSV, PARENT / "task_02" / "qa_score_deltas.jsonl", PARENT / "task_02" / "per_example_predictions.jsonl", PARENT / "task_04" / "compressed_contexts.jsonl"]
    rows = []
    if paths[0].exists():
        for r in read_csv(paths[0]):
            rows.append({"example_id": r.get("example_id"), "dataset": r.get("dataset"), "question": r.get("question"), "group_id": r.get("example_id"), "grouped_split_label": r.get("dataset"), "compressor": r.get("compressor") or r.get("method") or "unknown", "nominal_ratio": r.get("nominal_ratio"), "realized_reader_visible_length_ratio": r.get("realized_reader_visible_length_ratio") or r.get("realized_retention"), "source_overlap_preservation": r.get("source_overlap_preservation"), "regression_event": r.get("regression_event"), "qa_delta_f1": r.get("qa_delta_f1") or r.get("qa_drop_f1"), "qa_delta_em": r.get("qa_delta_em") or r.get("qa_drop_em"), "qa_f1": r.get("qa_f1") or r.get("f1"), "qa_em": r.get("qa_em") or r.get("em"), "native_saliency_score": r.get("native_saliency_score")})
    elif RAW_JSONL.exists():
        rows = list(read_jsonl(RAW_JSONL))
    elif OUT_JSONL.exists():
        rows = list(read_jsonl(OUT_JSONL))
    elif OUT_CSV.exists() and OUT_CSV.stat().st_size < 100_000_000:
        rows = list(read_csv(OUT_CSV))
    else:
        by = {}
        for p in paths[3:5]:
            if p.exists():
                for r in read_jsonl(p): by[(r.get("example_id"), r.get("control"), r.get("nominal_ratio"))] = r
        comp = {}
        p = paths[5]
        if p.exists():
            for r in read_jsonl(p): comp[(r.get("example_id"), r.get("method"), r.get("nominal_ratio"))] = r
        for k, r in by.items():
            c = comp.get(k, {})
            rows.append({"example_id": r.get("example_id"), "dataset": r.get("dataset"), "question": r.get("question"), "group_id": r.get("example_id"), "grouped_split_label": r.get("dataset"), "compressor": r.get("control"), "nominal_ratio": r.get("nominal_ratio"), "requested_budget_tokens": r.get("target_budget_tokens"), "realized_reader_visible_tokens": r.get("realized_context_tokens"), "realized_reader_visible_length_ratio": r.get("realized_ratio"), "source_overlap_preservation": overlap(c.get("compressed_text"), r.get("context_text")), "regression_event": float((fnum(r.get("delta_f1")) or 0) < 0), "qa_delta_f1": fnum(r.get("delta_f1")), "qa_delta_em": fnum(r.get("delta_em")), "qa_f1": fnum(r.get("f1")), "qa_em": fnum(r.get("em")), "compressed_text": c.get("compressed_text"), "original_context": r.get("context_text")})
    clean = []
    for r in rows:
        rr = dict(r)
        rr["group_id"] = rr.get("group_id") or rr.get("example_id") or rr.get("question")
        rr["compressor"] = rr.get("compressor") or rr.get("control") or rr.get("method")
        rr["realized_reader_visible_length_ratio"] = fnum(rr.get("realized_reader_visible_length_ratio") or rr.get("realized_ratio"))
        rr["nominal_ratio"] = fnum(rr.get("nominal_ratio")); rr["requested_budget_tokens"] = fnum(rr.get("requested_budget_tokens") or rr.get("target_budget_tokens"))
        rr["realized_reader_visible_tokens"] = fnum(rr.get("realized_reader_visible_tokens") or rr.get("realized_context_tokens") or rr.get("reader_num_tokens"))
        rr["qa_delta_f1"] = fnum(rr.get("qa_delta_f1") or rr.get("delta_f1")); rr["qa_delta_em"] = fnum(rr.get("qa_delta_em") or rr.get("delta_em"))
        rr["qa_f1"] = fnum(rr.get("qa_f1") or rr.get("f1")); rr["qa_em"] = fnum(rr.get("qa_em") or rr.get("em"))
        rr["regression_event"] = fnum(rr.get("regression_event"))
        if rr["regression_event"] is None and rr["qa_delta_f1"] is not None: rr["regression_event"] = float(rr["qa_delta_f1"] < 0)
        if rr.get("source_overlap_preservation") in ("", None): rr["source_overlap_preservation"] = overlap(rr.get("compressed_text"), rr.get("original_context") or rr.get("context_text"))
        rr["source_overlap_preservation"] = fnum(rr.get("source_overlap_preservation"))
        rr["native_saliency_score"] = fnum(rr.get("native_saliency_score"))
        clean.append(rr)
    fields = sorted({k for r in clean for k in r})
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(clean)
    with open(OUT_JSONL, "w", encoding="utf-8") as f:
        for r in clean: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    feats = [["realized_reader_visible_length_ratio"], ["source_overlap_preservation"], ["realized_reader_visible_length_ratio", "source_overlap_preservation"]]
    if sum(r.get("native_saliency_score") is not None for r in clean): feats.append(["realized_reader_visible_length_ratio", "source_overlap_preservation", "native_saliency_score"])
    cont = [score_model(clean, fs, "qa_delta_f1", False) for fs in feats]
    ev = [score_model(clean, fs, "regression_event", True) for fs in feats]
    cont = [m for m in cont if m]; ev = [m for m in ev if m]
    bestc = max(cont, key=lambda m: (-1e9 if m.get("cv_r2") is None else m["cv_r2"])) if cont else None
    beste = max(ev, key=lambda m: (-1e9 if m.get("auroc") is None else m["auroc"])) if ev else None
    res = {"project_root": str(ROOT), "rows": len(clean), "groups": len({r["group_id"] for r in clean}), "grouped_split_strategy": "deterministic_5fold_by_group_id", "audit_columns": fields, "continuous_models": cont, "event_models": ev, "best_continuous": bestc, "best_event": beste}
    if bestc: res["best_continuous"]["cv_r2_ci"] = bootstrap(clean, lambda s: (score_model(s, bestc["features"], "qa_delta_f1", False) or {}).get("cv_r2"))
    if beste:
        res["best_event"]["auroc_ci"] = bootstrap(clean, lambda s: (score_model(s, beste["features"], "regression_event", True) or {}).get("auroc"))
        res["best_event"]["auprc_ci"] = bootstrap(clean, lambda s: (score_model(s, beste["features"], "regression_event", True) or {}).get("auprc"))
        res["best_event"]["rmse_ci"] = bootstrap(clean, lambda s: (score_model(s, beste["features"], "regression_event", True) or {}).get("rmse"))
    if bestc and bestc.get("cv_r2", -1) < 0 and beste and beste.get("auroc", 0) < 0.55:
        seed = {"title": "Artifact-derived predictors fail under grouped held-out evaluation", "summary": "Length ratio and source-overlap features do not generalize once examples are grouped by original question/example.", "seed_type": "negative_result", "trigger": {"best_cv_r2": bestc.get("cv_r2"), "best_auroc": beste.get("auroc")}, "follow_up_questions": ["Do method-specific effects dominate instance-level features?", "Are saliency summaries only useful within-dataset or within-compressor?"], "tags": ["leakage", "compression", "predictive-failure"], "confidence": 0.73, "evidence_paths": [str(OUT_CSV), str(OUT_RES)]}
        with open(ROOT / "research_seed.json", "w", encoding="utf-8") as f: json.dump(seed, f, indent=2)
        res["research_seed"] = seed
    with open(OUT_RES, "w", encoding="utf-8") as f: json.dump(res, f, indent=2)
    sp(json.dumps({"rows": res["rows"], "groups": res["groups"], "best_continuous": bestc, "best_event": beste}, indent=2))

if __name__ == "__main__":
    try: main()
    except Exception as e:
        err = {"error": str(e), "traceback": traceback.format_exc()}
        with open(OUT_RES, "w", encoding="utf-8") as f: json.dump(err, f, indent=2)
        sp(json.dumps(err, indent=2)); sys.exit(1)