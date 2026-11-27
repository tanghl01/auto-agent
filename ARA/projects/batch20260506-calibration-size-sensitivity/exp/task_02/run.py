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

import ast, json, math, struct, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path

def sp(*a, **k):
    try: print(*a, **k)
    except BrokenPipeError: pass

def load_npy(b):
    if b.read(6) != b"\x93NUMPY": raise ValueError("bad npy")
    v = b.read(2); hlen = struct.unpack("<H" if v == b"\x01\x00" else "<I", b.read(2 if v == b"\x01\x00" else 4))[0]
    h = ast.literal_eval(b.read(hlen).decode("latin1")); shp = h["shape"]; n = 1
    for x in shp: n *= x
    dt = h["descr"]; raw = b.read(); m = {("i",1):"b",("u",1):"B",("i",2):"h",("u",2):"H",("i",4):"i",("u",4):"I",("i",8):"q",("u",8):"Q",("f",4):"f",("f",8):"d",("b",1):"?"}
    if dt[1] in "SU":
        sz = int(dt[2:]); out = [raw[i*sz:(i+1)*sz].decode("utf-8" if dt[1] == "U" else "latin1", "ignore").rstrip("\x00 ") for i in range(n)]
    else:
        fmt = ("<" if dt[0] in "<|" else ">") + m[(dt[1], int(dt[2:]))] * n; out = list(struct.unpack(fmt, raw[:struct.calcsize(fmt)]))
    if not shp: return out[0]
    if len(shp) == 1: return out
    step = n // shp[0]
    return [out[i*step:(i+1)*step] for i in range(shp[0])]

def load_npz(path, keep=("y_true", "probabilities")):
    keep = set(keep)
    with zipfile.ZipFile(path) as z:
        return {n[:-4]: load_npy(z.open(n)) for n in z.namelist() if n.endswith(".npy") and n[:-4] in keep}

def normalize_probs(p):
    fixed = bad = 0; out = []
    for r in p:
        if any(not math.isfinite(x) or x < -1e-9 for x in r): bad += 1; out.append(r); continue
        s = sum(r)
        if s <= 0: bad += 1; out.append(r); continue
        rr = [max(0.0, x) / s for x in r]
        fixed += abs(s - 1.0) > 1e-4 or any(x < 0 for x in r)
        out.append(rr)
    return out, fixed, bad

def metrics(y, p, bins=15):
    n = len(y); nll = br = acc = 0.0; rows = []
    for yi, pr in zip(y, p):
        pi = max(min(pr[int(yi)], 1 - 1e-15), 1e-15); nll -= math.log(pi)
        pred = max(range(len(pr)), key=pr.__getitem__); conf = pr[pred]; ok = 1.0 if pred == yi else 0.0
        acc += ok; br += sum((v - (1.0 if j == yi else 0.0)) ** 2 for j, v in enumerate(pr)); rows.append((conf, ok))
    rows.sort(reverse=True); ece = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        g = [x for x in rows if lo <= x[0] < hi or (b == bins - 1 and x[0] == 1.0)]
        if g: ece += abs(sum(x[0] for x in g) / len(g) - sum(x[1] for x in g) / len(g)) * len(g) / n
    err = 0.0; aurc = 0.0
    for i, (_, ok) in enumerate(rows, 1):
        err += 1.0 - ok; aurc += err / i
    return {"n_test": n, "accuracy": acc / n, "nll": nll / n, "brier": br / n, "ece": ece, "aurc": aurc / n}

def frac_tag(x):
    return f"frac_{int(round(x * 100)):02d}"

root = Path(__file__).resolve().parent
task1 = root.parent / "task_01" / "datasets"
manifest = json.loads((task1 / "manifest.json").read_text())
models = ["logistic_regression", "random_forest", "hist_gradient_boosting"]
pred_root = root / "artifacts" / "predictions"
split_root = root / "artifacts" / "split_cases"
cases, errors, expected, complete = [], [], 0, 0
for ds in manifest.get("datasets", []):
    slug = ds["dataset_slug"]; split_path = split_root / slug / "split_cases.json"
    if not split_path.exists():
        errors.append({"dataset_slug": slug, "error": "missing_split_cases"}); continue
    for sc in json.loads(split_path.read_text()):
        for model in models:
            expected += 1; frac = sc["fraction"]; res = sc["resample"]; base = pred_root / slug / model
            test_p = base / f"{frac_tag(frac)}_resample_{res}_test.npz"; cal_p = base / f"{frac_tag(frac)}_resample_{res}_calibration.npz"
            item = {"dataset_slug": slug, "model": model, "fraction": frac, "resample": res, "test_path": str(test_p.relative_to(root)), "calibration_path": str(cal_p.relative_to(root))}
            try:
                if not test_p.exists() or not cal_p.exists(): raise FileNotFoundError("missing_prediction_file")
                cal, test = load_npz(cal_p), load_npz(test_p)
                for name, art in [("calibration", cal), ("test", test)]:
                    if "probabilities" not in art or "y_true" not in art: raise KeyError(f"missing_keys_{name}")
                    art["probabilities"], item[f"{name}_renormalized_rows"], item[f"{name}_bad_probability_rows"] = normalize_probs(art["probabilities"])
                    item[f"{name}_rows"] = len(art["y_true"])
                item.update(metrics(test["y_true"], test["probabilities"]))
                item["status"] = "ok" if not item["test_bad_probability_rows"] and not item["calibration_bad_probability_rows"] else "error"
                complete += item["status"] == "ok"
            except Exception as e:
                item["status"] = "error"; item["error"] = f"{type(e).__name__}: {e}"; errors.append(item)
            cases.append(item); sp(f"{slug} {model} frac={frac} resample={res} {item['status']}")

coverage = complete / expected if expected else 0.0
summary = {"expected_cases": expected, "completed_cases": complete, "coverage": coverage, "success_threshold_met": coverage >= 0.95}
by_model = {}
for m in models:
    ok = [c for c in cases if c.get("model") == m and c.get("status") == "ok"]
    if ok:
        by_model[m] = {k: sum(c[k] for c in ok) / len(ok) for k in ["accuracy", "nll", "brier", "ece", "aurc"]}
result = {"generated_at": datetime.now(timezone.utc).isoformat(), "project_root": str(root), "artifact_mode": True, "notes": ["Used existing local prediction artifacts to avoid retraining timeouts.", "Raw feature matrices were not available locally under task_02/task_01 datasets."], "summary": summary, "by_model_mean_metrics": by_model, "per_case_test_metrics": cases, "errors": errors}
(root / "results.json").write_text(json.dumps(result, indent=2))
sp(json.dumps(summary, indent=2))
if coverage < 0.95: sys.exit(1)