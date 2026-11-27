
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


#!/usr/bin/env python3
import json, os, sys, traceback
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.isotonic import IsotonicRegression

PRINT_OK = True
def safe_print(*a, **k):
    global PRINT_OK
    if not PRINT_OK:
        return
    k.setdefault("flush", True)
    try:
        print(*a, **k)
    except (BrokenPipeError, OSError):
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass

def jdefault(x):
    if isinstance(x, (np.integer,)): return int(x)
    if isinstance(x, (np.floating,)): return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.ndarray,)): return x.tolist()
    if isinstance(x, Path): return str(x)
    raise TypeError(type(x).__name__)

def find_exp_root():
    here = Path(__file__).resolve().parent
    for p in [here] + list(here.parents):
        if (p / "task_01").exists() and (p / "task_02").exists() and (p / "task_03").exists():
            return p
        q = p / "projects" / "entropy-threshold-calibration-20260414" / "exp"
        if (q / "task_01").exists() and (q / "task_02").exists() and (q / "task_03").exists():
            return q
    raise FileNotFoundError("Could not locate exp root from __file__")

def load_pred(path):
    cols = {"row_index","y_true","entropy_bits","class_label","probability","raw_prob_pos"}
    df = pd.read_csv(path, usecols=lambda c: c in cols)
    df = df[df["class_label"] == 1].copy()
    p = df["raw_prob_pos"].to_numpy(float) if "raw_prob_pos" in df else df["probability"].to_numpy(float)
    y = df["y_true"].to_numpy(int)
    s = df["entropy_bits"].to_numpy(float)
    e = ((p >= 0.5).astype(int) != y).astype(float)
    return s, e

def load_oracle(task01, dataset, split_id, split):
    ip = task01 / "data" / dataset / "splits" / split_id / "indices.npz"
    bp = task01 / "data" / dataset / "base.npz"
    if not (ip.exists() and bp.exists()):
        return None
    idx = np.load(ip)[split]
    base = np.load(bp)
    if "posterior" not in base.files:
        return None
    q = base["posterior"][idx].astype(float)
    return np.where(q >= 0.5, 1.0 - q, q)

def curves(score, err, rng, boots=4):
    o = np.argsort(score, kind="mergesort")
    x, y = score[o], err[o]
    n = np.arange(1, len(y) + 1, dtype=float)
    cov = n / len(y)
    out = {"naive": (np.cumsum(y) / n)}
    try:
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip").fit(x, y).predict(x)
        out["curve_smoothed"] = np.cumsum(iso) / n
    except Exception:
        out["curve_smoothed"] = out["naive"].copy()
    acc = np.zeros_like(y, float)
    for _ in range(max(1, boots)):
        b = rng.integers(0, len(y), len(y))
        try:
            pred = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip").fit(score[b], err[b]).predict(x)
        except Exception:
            pred = np.full(len(y), err[b].mean() if len(b) else y.mean())
        acc += pred
    out["bootstrap_smoothed"] = np.cumsum(acc / max(1, boots)) / n
    out["bayesian_smoothed"] = (np.cumsum(y) + 1.0) / (n + 2.0)
    return x, cov, out

def choose(x, cov, risk, kind, val):
    if kind == "coverage":
        i = int(np.argmin(np.abs(cov - val)))
    elif kind == "risk":
        ok = np.where(risk <= val)[0]
        i = int(ok[-1]) if len(ok) else 0
    else:
        i = int(np.argmax(cov * (1.0 - risk) - val * (1.0 - cov)))
    return float(x[i])

def eval_thr(score, err, thr, cost=None, oracle=None):
    m = score <= thr
    c = float(m.mean())
    r = float(err[m].mean()) if m.any() else 1.0
    u = float(c * (1.0 - r) - (0.0 if cost is None else cost) * (1.0 - c))
    o = float(oracle[m].mean()) if (oracle is not None and m.any()) else None
    return c, r, u, o

def pairs(exp):
    root = exp / "task_02" / "outputs" / "predictions"
    for v in sorted(root.glob("*/*/*/*/validation_predictions.csv.gz")):
        t = v.with_name("test_predictions.csv.gz")
        if t.exists():
            ds, sid, model, cal = v.relative_to(root).parts[:4]
            yield ds, sid, f"{model}__{cal}", v, t
    for a, b, k in [("raw_validation_predictions.csv.gz","raw_test_predictions.csv.gz","distilbert__raw"),
                    ("temperature_validation_predictions.csv.gz","temperature_test_predictions.csv.gz","distilbert__temperature")]:
        v, t = exp / "task_03" / a, exp / "task_03" / b
        if v.exists() and t.exists():
            yield "rotten_tomatoes", "task03_single_split", k, v, t

def main():
    exp = find_exp_root()
    task01, out = exp / "task_01", Path(".")
    targets = [("coverage", x) for x in (0.5, 0.7, 0.85, 0.95)] + [("risk", x) for x in (0.05, 0.1, 0.15, 0.2)] + [("utility", x) for x in (0.01, 0.03, 0.05, 0.1)]
    rng, rows, orows, errs = np.random.default_rng(7), [], [], []
    all_pairs = list(pairs(exp))
    safe_print(f"Benchmarking {len(all_pairs)} validation/test pairs")
    for i, (ds, sid, model, vp, tp) in enumerate(all_pairs, 1):
        safe_print(f"[{i}/{len(all_pairs)}] {ds} {sid} {model}")
        try:
            vs, ve = load_pred(vp); ts, te = load_pred(tp)
            vo, to = load_oracle(task01, ds, sid, "validation"), load_oracle(task01, ds, sid, "test")
            x, cov, ests = curves(vs, ve, rng, boots=4)
            if vo is not None:
                _, _, oests = curves(vs, vo, rng, boots=1)
            for est, risk in ests.items():
                for kind, val in targets:
                    thr = choose(x, cov, risk, kind, val)
                    c, r, u, ro = eval_thr(ts, te, thr, val if kind == "utility" else None, to)
                    rows.append({"dataset": ds, "split_id": sid, "model": model, "estimator": est, "target_type": kind, "target_value": val, "threshold": thr, "test_coverage": c, "test_selective_risk": r, "test_utility": u, "test_oracle_risk": ro})
            if vo is not None:
                for kind, val in targets:
                    thr = choose(x, cov, oests["naive"], kind, val)
                    c, r, u, ro = eval_thr(ts, te, thr, val if kind == "utility" else None, to)
                    orows.append({"dataset": ds, "split_id": sid, "model": model, "oracle_estimator": "oracle", "target_type": kind, "target_value": val, "threshold": thr, "test_coverage": c, "test_selective_risk": r, "test_utility": u, "test_oracle_risk": ro})
        except Exception as e:
            errs.append({"dataset": ds, "split_id": sid, "model": model, "error": str(e), "traceback": traceback.format_exc(limit=3)})
    pd.DataFrame(rows).to_csv(out / "threshold_benchmark.csv", index=False)
    pd.DataFrame(orows).to_csv(out / "oracle_thresholds.csv", index=False)
    summary = {}
    if rows:
        df = pd.DataFrame(rows)
        summary["mean_test_metrics_by_estimator_target"] = df.groupby(["estimator","target_type"])[["test_coverage","test_selective_risk","test_utility"]].mean().reset_index().to_dict("records")
    results = {"success": len(rows) > 0, "exp_root": str(exp), "n_pairs": len(all_pairs), "n_threshold_rows": len(rows), "n_oracle_rows": len(orows), "n_errors": len(errs), "artifacts": {"threshold_benchmark_csv": "threshold_benchmark.csv", "oracle_thresholds_csv": "oracle_thresholds.csv", "results_json": "results.json"}, "summary": summary, "errors": errs[:20]}
    (out / "results.json").write_text(json.dumps(results, indent=2, default=jdefault), encoding="utf-8")
    safe_print(json.dumps({"success": results["success"], "rows": len(rows), "oracle_rows": len(orows), "errors": len(errs)}, default=jdefault))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        Path("results.json").write_text(json.dumps({"success": False, "error": str(e), "traceback": traceback.format_exc()}, indent=2), encoding="utf-8")
        safe_print(f"FAILED: {e}")
        sys.exit(1)