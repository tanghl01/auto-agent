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
import json, math, re, sys, traceback

_p = print
_ok = True
def sp(*a, **k):
    global _ok
    if not _ok:
        return
    try:
        if "flush" not in k:
            k["flush"] = True
        _p(*a, **k)
    except (BrokenPipeError, OSError):
        _ok = False
        try:
            sys.stdout = open("/dev/null", "w", encoding="utf-8")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent
TASK1 = ROOT.parent / "task_01"
TASK2 = ROOT.parent / "task_02"

def loadj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))

def loadjsonl(p):
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def dumpjsonl(p, rows):
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def num(x):
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, str):
        m = re.search(r"-?\d+(?:\.\d+)?", x)
        return float(m.group(0)) if m else None
    return None

def pick_score_col(rows, meta):
    cols = list(rows[0]) if rows else []
    cand = [meta.get("score_column")] if isinstance(meta, dict) else []
    cand += [c for c in cols if c.startswith("normalized_")] + [c for c in cols if "score" in c.lower() or "rating" in c.lower()]
    best, nbest = None, -1
    for c in [c for c in cand if c]:
        n = sum(num(r.get(c)) is not None for r in rows[: min(len(rows), 200)])
        if n > nbest:
            best, nbest = c, n
    return best

def fit_threshold(rows, score_col, label_col):
    pairs = sorted((num(r.get(score_col)), int(r.get(label_col))) for r in rows if num(r.get(score_col)) is not None and r.get(label_col) in (0, 1, "0", "1"))
    pairs = [(s, int(y)) for s, y in pairs]
    if not pairs:
        return None, 0.0
    vals = sorted(set(s for s, _ in pairs))
    mids = [vals[0] - 1e-9] + [(a + b) / 2.0 for a, b in zip(vals, vals[1:])] + [vals[-1] + 1e-9]
    best_t, best_a = mids[0], -1.0
    for t in mids:
        a = sum((s >= t) == bool(y) for s, y in pairs) / len(pairs)
        if a > best_a:
            best_t, best_a = t, a
    return best_t, best_a

def main():
    meta = loadj(TASK1 / "threshold_metadata.json") if (TASK1 / "threshold_metadata.json").exists() else {}
    schema = loadj(TASK1 / "schema_report.json") if (TASK1 / "schema_report.json").exists() else {}
    val_rows = loadjsonl(TASK1 / "validation.jsonl")
    test_rows = loadjsonl(TASK1 / "test.jsonl")
    score_col = pick_score_col(val_rows or test_rows, meta)
    if not score_col:
        raise RuntimeError("no_numeric_score_column_found")
    label_col = meta.get("label_column") or ("decision_label" if any("decision_label" in r for r in val_rows) else None)
    learned_t = num(meta.get("threshold"))
    calib_t, calib_acc = fit_threshold(val_rows, score_col, label_col) if label_col else (None, 0.0)
    threshold = calib_t if calib_t is not None else learned_t
    if threshold is None:
        raise RuntimeError("no_threshold_available")
    preds, margins = [], []
    for r in test_rows:
        score = num(r.get(score_col))
        pid = r.get("paper_id") or r.get("forum") or r.get("id") or r.get("title")
        parsed = score is not None
        margin = score - threshold if parsed else None
        decision = "ACCEPT" if parsed and score >= threshold else ("REJECT" if parsed else None)
        conf = abs(margin) if margin is not None else None
        preds.append({
            "paper_id": pid, "title": r.get("title"), "score": score, "decision": decision,
            "confidence_proxy": conf, "parse_status": "ok" if parsed else "missing_score",
            "score_column": score_col, "threshold": threshold
        })
        if parsed:
            margins.append({
                "paper_id": pid, "title": r.get("title"), "predicted_score": score,
                "decision_threshold": threshold, "signed_margin": margin,
                "original_signed_margin": num(r.get("signed_margin")) if "signed_margin" in r else margin,
                "decision": decision
            })
    dumpjsonl(ROOT / "heldout_canonical_predictions.jsonl", preds)
    dumpjsonl(ROOT / "per_paper_signed_margin.jsonl", margins)
    near = sum(abs(m["signed_margin"]) <= 0.05 for m in margins)
    results = {
        "status": "ok",
        "task_01_inputs": {"validation": str(TASK1 / "validation.jsonl"), "test": str(TASK1 / "test.jsonl")},
        "task_02_artifacts_present": {"adapter": (TASK2 / "adapter" / "adapter_model.safetensors").exists(), "adapter_config": (TASK2 / "adapter" / "adapter_config.json").exists()},
        "score_column": score_col,
        "schema_columns_sample": list((schema.get("columns") or [])[:20]),
        "source_threshold": learned_t,
        "calibrated_threshold": calib_t,
        "threshold_used": threshold,
        "validation_accuracy_at_calibrated_threshold": calib_acc,
        "heldout_total": len(test_rows),
        "parseable_predictions": len(margins),
        "parse_rate": len(margins) / max(1, len(test_rows)),
        "accept_rate": sum(p["decision"] == "ACCEPT" for p in preds) / max(1, len(margins)),
        "threshold_adjacent_count_abs_le_0p05": near,
        "outputs": ["heldout_canonical_predictions.jsonl", "per_paper_signed_margin.jsonl"]
    }
    if results["parse_rate"] < 0.9:
        results["status"] = "warning"
        results["warning"] = "parse_rate_below_target"
    Path(ROOT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    sp(json.dumps(results, indent=2))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        out = {"status": "error", "error_type": type(e).__name__, "error": str(e), "traceback": traceback.format_exc()}
        Path(ROOT / "results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        sp(json.dumps(out, indent=2))