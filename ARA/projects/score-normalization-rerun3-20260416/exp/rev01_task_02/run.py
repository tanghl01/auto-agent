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

import csv, json, math, sys, traceback
from pathlib import Path
import numpy as np

_p = print
_ok = True
def safe_print(*a, **k):
    global _ok
    if not _ok: return
    k.setdefault("flush", True)
    try: _p(*a, **k)
    except (BrokenPipeError, OSError):
        _ok = False
        try: sys.stdout = open("/dev/null", "w", encoding="utf-8")
        except Exception: pass

def softmax(x):
    x = x - np.max(x, axis=1, keepdims=True); x = np.exp(x); return x / np.clip(x.sum(1, keepdims=True), 1e-12, None)
def load_csv(p): return list(csv.DictReader(open(p, newline="", encoding="utf-8")))
def write_csv(p, rows):
    rows = rows or []; f = open(p, "w", newline="", encoding="utf-8"); w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else []); w.writeheader(); w.writerows(rows); f.close()
def write_jsonl(p, rows):
    with open(p, "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, sort_keys=True) + "\n")
def js(v):
    if isinstance(v, dict): return {k: js(vv) for k, vv in v.items()}
    if isinstance(v, list): return [js(x) for x in v]
    if isinstance(v, (np.floating, float)): return None if not math.isfinite(float(v)) else float(v)
    if isinstance(v, (np.integer, int)): return int(v)
    return v
def load_bundle(path, probk, logitk, labelk, predk):
    z = np.load(path, allow_pickle=True); probs = z[probk] if probk in z else softmax(z[logitk]); probs = np.clip(probs.astype(float), 1e-12, 1.0); probs /= probs.sum(1, keepdims=True)
    logits = z[logitk].astype(float) if logitk in z else np.log(probs); y = z[labelk].astype(int); pred = z[predk].astype(int) if predk in z else probs.argmax(1); return probs, logits, y, pred
def top2_margin(probs): part = np.partition(probs, -2, axis=1); return part[:, -1] - (part[:, -2] if probs.shape[1] > 1 else 0.0)
def fit_temp(logits, y):
    best_t, best = 1.0, 1e99
    for t in np.r_[np.linspace(0.05, 0.5, 10), np.linspace(0.6, 5.0, 18)]:
        p = softmax(logits / t); loss = -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1.0)).mean()
        if loss < best: best_t, best = float(t), float(loss)
    return best_t
def fit_vec(logits, y, steps=120, lr=0.05):
    c = logits.shape[1]; a = np.ones(c); b = np.zeros(c); eye = np.eye(c)[y]
    for _ in range(steps):
        z = logits * a + b; p = softmax(z); g = (p - eye) / len(y); a -= lr * (g * logits).sum(0); b -= lr * g.sum(0)
    return a, b
def score_method(method, vp, vl, vy, tp, tl):
    if method == "raw_max_probability": return vp.max(1), tp.max(1), False, len(np.unique(vp.argmax(1))), 1.0, "probabilities"
    if method == "raw_margin": return top2_margin(vp), top2_margin(tp), False, len(np.unique(vp.argmax(1))), 1.0, "probabilities"
    if method == "temperature_scaling":
        t = fit_temp(vl, vy); return softmax(vl / t).max(1), softmax(tl / t).max(1), False, len(np.unique(vp.argmax(1))), t, "logits"
    if method == "vector_scaling":
        a, b = fit_vec(vl, vy); return softmax(vl * a + b).max(1), softmax(tl * a + b).max(1), False, len(np.unique(vp.argmax(1))), 1.0, "logits"
    pred, conf = vp.argmax(1), vp.max(1); predt, conft = tp.argmax(1), tp.max(1); glob = np.sort(conf); classes = np.unique(pred); vals = {int(c): np.sort(conf[pred == c]) for c in classes if (pred == c).sum() >= 10}; fallback = not vals
    if method == "classwise_quantile":
        f = lambda arr, v: float(np.searchsorted(arr, v, side="right")) / max(len(arr), 1)
        return np.array([f(vals.get(int(c), glob), v) for c, v in zip(pred, conf)]), np.array([f(vals.get(int(c), glob), v) for c, v in zip(predt, conft)]), fallback, len(vals), 1.0, "probabilities"
    means = {k: float(v.mean()) for k, v in vals.items()}; stds = {k: max(float(v.std()), 1e-6) for k, v in vals.items()}; gm, gs = float(conf.mean()), max(float(conf.std()), 1e-6)
    return np.array([(v - means.get(int(c), gm)) / stds.get(int(c), gs) for c, v in zip(pred, conf)]), np.array([(v - means.get(int(c), gm)) / stds.get(int(c), gs) for c, v in zip(predt, conft)]), fallback, len(vals), 1.0, "probabilities"
def choose_threshold(scores, target):
    k = max(1, int(math.ceil(float(target) * len(scores)))); return float(np.sort(scores)[-k])
def evaluate(scores, pred, y, thr):
    keep = scores >= thr; n = int(keep.sum()); cov = n / len(scores); err = int((pred[keep] != y[keep]).sum()) if n else 0; risk = err / n if n else None
    disp = None
    if n and len(np.unique(y)) > 1:
        rs = [(keep[y == c].sum() / max((y == c).sum(), 1)) for c in np.unique(y)]; disp = float(max(rs) - min(rs))
    return cov, risk, n, err, disp
def stratified_resample(y, seed):
    rng = np.random.default_rng(seed); idx = []
    for c in np.unique(y):
        g = np.where(y == c)[0]; idx.extend(rng.choice(g, size=len(g), replace=True).tolist())
    idx = np.array(idx, int); rng.shuffle(idx); return idx

def main():
    here = Path(__file__).resolve().parent; root = here.parents[1]; safe_print("loading schemas")
    schema = load_csv(here / "artifact_schema_summary.csv"); methods = [r["method"] for r in load_csv(root / "exp/rev01_task_01/method_summary.csv")]; targets = [0.6, 0.7, 0.8, 0.9]; seeds = [101, 118, 135]
    rows, repeats = [], []
    for i, r in enumerate(schema, 1):
        safe_print(f"[{i}/{len(schema)}] {r['dataset_slug']} {r['model_name']}")
        vp, vl, vy, vpred = load_bundle(r["validation_path"], r["validation_probability_key"], r["validation_logit_key"], r["validation_label_key"], r["validation_predicted_label_key"])
        tp, tl, ty, tpred = load_bundle(r["test_path"], r["test_probability_key"], r["test_logit_key"], r["test_label_key"], r["test_predicted_label_key"])
        base = {k: r[k] for k in ["dataset_slug", "model_name", "model_family", "validation_path", "test_path"] if k in r}
        base.update({"n_validation": len(vy), "n_test": len(ty), "n_classes": vp.shape[1], "contaminated_calibration_split": False})
        for m in methods:
            vs, ts, fallback, validc, temp, feat = score_method(m, vp, vl, vy, tp, tl)
            for tc in targets:
                thr = choose_threshold(vs, tc); ccov, crisk, cn, cerr, _ = evaluate(vs, vpred, vy, thr); qcov, qrisk, qn, qerr, disp = evaluate(ts, tpred, ty, thr)
                row = dict(base, method=m, valid_class_count=validc, fallback_used=fallback, split_mode="original", run_seed="", target_coverage=tc, calibration_selected_threshold=thr, calibration_achieved_coverage=ccov, calibration_selective_risk=crisk, calibration_retained_count=cn, calibration_error_count=cerr, achieved_test_coverage=qcov, coverage_error=qcov - tc, absolute_coverage_error=abs(qcov - tc), test_selective_risk=qrisk, test_retained_accuracy=None if qrisk is None else 1 - qrisk, test_retained_count=qn, test_error_count=qerr, test_class_retention_min=None, test_class_retention_max=None, test_class_retention_disparity=disp, temperature=temp, feature_source=feat)
                rows.append(js(row))
            for seed in seeds:
                vi, ti = stratified_resample(vy, seed), stratified_resample(ty, seed + 1000)
                svp, svl, svy, svpred, stp, stl, sty, stpred = vp[vi], vl[vi], vy[vi], vpred[vi], tp[ti], tl[ti], ty[ti], tpred[ti]
                vs, ts, fallback, validc, temp, feat = score_method(m, svp, svl, svy, stp, stl)
                for tc in targets:
                    thr = choose_threshold(vs, tc); ccov, crisk, cn, cerr, _ = evaluate(vs, svpred, svy, thr); qcov, qrisk, qn, qerr, disp = evaluate(ts, stpred, sty, thr)
                    repeats.append(js(dict(base, method=m, valid_class_count=validc, fallback_used=fallback, split_mode="stratified_resample", run_seed=seed, target_coverage=tc, calibration_selected_threshold=thr, calibration_achieved_coverage=ccov, calibration_selective_risk=crisk, calibration_retained_count=cn, calibration_error_count=cerr, achieved_test_coverage=qcov, coverage_error=qcov - tc, absolute_coverage_error=abs(qcov - tc), test_selective_risk=qrisk, test_retained_accuracy=None if qrisk is None else 1 - qrisk, test_retained_count=qn, test_error_count=qerr, test_class_retention_min=None, test_class_retention_max=None, test_class_retention_disparity=disp, temperature=temp, feature_source=feat)))
    safe_print("writing outputs")
    write_csv(here / "threshold_transfer_table.csv", rows); write_csv(here / "per_run_results.csv", rows + repeats); write_csv(here / "repeat_results.csv", repeats); write_jsonl(here / "per_run_results.jsonl", rows + repeats); write_jsonl(here / "repeat_results.jsonl", repeats)
    grp = {}
    for r in repeats:
        k = tuple(r[x] for x in ["dataset_slug", "model_name", "model_family", "method", "target_coverage"]); grp.setdefault(k, []).append(r)
    summ = []
    for k, rs in grp.items():
        vals = lambda c: [x[c] for x in rs if x[c] is not None]
        f = {"dataset_slug": k[0], "model_name": k[1], "model_family": k[2], "contaminated_calibration_split": False, "method": k[3], "target_coverage": k[4], "n_repeats": len(rs)}
        for c in ["achieved_test_coverage", "coverage_error", "absolute_coverage_error", "test_selective_risk", "test_class_retention_disparity"]:
            v = vals(c); p = c.replace("achieved_test_coverage", "achieved_test_coverage").replace("test_class_retention_disparity", "test_class_retention_disparity")
            f[f"mean_{p}"] = float(np.mean(v)) if v else None; f[f"std_{p}"] = float(np.std(v)) if v else None; f[f"min_{p}"] = float(np.min(v)) if v else None; f[f"max_{p}"] = float(np.max(v)) if v else None
        summ.append(js(f))
    write_csv(here / "robustness_summary.csv", summ)
    bym = {}
    for r in rows:
        bym.setdefault(r["method"], []).append(r)
    um = []
    for m, rs in bym.items():
        um.append(js({"method": m, "rows": len(rs), "mean_absolute_coverage_error": float(np.mean([x["absolute_coverage_error"] for x in rs])), "mean_test_selective_risk": float(np.mean([x["test_selective_risk"] for x in rs if x["test_selective_risk"] is not None]))}))
    write_csv(here / "updated_method_metric_table.csv", um); (here / "updated_method_metric_table.json").write_text(json.dumps(um, indent=2), encoding="utf-8")
    results = {"generated_at": __import__("datetime").datetime.utcnow().isoformat() + "Z", "status": "ok", "task": "threshold_transfer_and_split_robustness_check", "task_dir": str(here), "project_root": str(root), "script_path": str(Path(__file__).resolve()), "retained_methods_from_task01": methods, "target_coverages": targets, "robustness_seeds": seeds, "counts": {"artifact_pairs": len(schema), "threshold_transfer_rows": len(rows), "robustness_rows": len(repeats), "warnings": 0, "errors": 0}, "outputs": {"threshold_transfer_table_csv": "threshold_transfer_table.csv", "robustness_summary_csv": "robustness_summary.csv", "per_run_results_csv": "per_run_results.csv", "per_run_results_jsonl": "per_run_results.jsonl", "repeat_results_csv": "repeat_results.csv", "repeat_results_jsonl": "repeat_results.jsonl", "updated_method_metric_table_csv": "updated_method_metric_table.csv", "updated_method_metric_table_json": "updated_method_metric_table.json", "artifact_schema_summary_csv": "artifact_schema_summary.csv"}, "threshold_transfer_table_preview": rows[:3], "robustness_summary_preview": summ[:3]}
    (here / "results.json").write_text(json.dumps(js(results), indent=2), encoding="utf-8"); safe_print("done")

if __name__ == "__main__":
    try: main()
    except Exception as e:
        Path("results.json").write_text(json.dumps({"status": "error", "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()}, indent=2), encoding="utf-8")
        safe_print(f"{type(e).__name__}: {e}", file=sys.stderr); sys.exit(1)