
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


#!/usr/bin/env python3
import json, math, os, sys, traceback
from pathlib import Path
import numpy as np, pandas as pd, matplotlib.pyplot as plt

PRINT_OK = True
def safe_print(*a, **k):
    global PRINT_OK
    if not PRINT_OK: return
    k.setdefault("flush", True)
    try: print(*a, **k)
    except (BrokenPipeError, OSError):
        PRINT_OK = False
        try: sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception: pass

def root_from_script():
    p = Path(__file__).resolve()
    for x in [p.parent] + list(p.parents):
        if x.name == "auto-research-agent": return x
    return p.parent

def wilcoxon_signed_rank(vals):
    d = np.asarray([float(v) for v in vals if pd.notna(v) and abs(float(v)) > 1e-12], float)
    n = len(d)
    if n == 0: return {"n": 0, "w_plus": None, "z": None, "p_value": None, "median": None}
    a, order, ranks, r, i = np.abs(d), np.argsort(np.abs(d)), np.zeros(n), 1.0, 0
    while i < n:
        j = i
        while j + 1 < n and a[order[j + 1]] == a[order[i]]: j += 1
        ranks[order[i:j + 1]] = (r + r + j - i) / 2.0
        r, i = r + j - i + 1, j + 1
    w = float(ranks[d > 0].sum()); mu = n * (n + 1) / 4.0
    sig = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0) or 1.0
    z = (abs(w - mu) - 0.5) / sig
    return {"n": n, "w_plus": w, "z": float(z), "p_value": float(math.erfc(abs(z) / math.sqrt(2))), "median": float(np.median(d))}

def rel_points(conf, corr, bins=10):
    edges = np.linspace(0, 1, bins + 1); out = []
    for i in range(bins):
        m = (conf >= edges[i]) & (conf < edges[i + 1] if i < bins - 1 else conf <= edges[i + 1])
        if m.any(): out.append((float(conf[m].mean()), float(corr[m].mean()), int(m.sum())))
    return np.array(out, float) if out else np.zeros((0, 3), float)

def load_raw_preds(base):
    conf, corr = [], []
    for p in sorted((base / "exp/task_02/outputs").glob("*/*/predictions/test_predictions.csv")):
        df = pd.read_csv(p)
        pc = [c for c in df.columns if c.startswith("prob_")]
        if not pc: continue
        probs = df[pc].to_numpy(float); conf.append(probs.max(1)); corr.append((probs.argmax(1) == df["true_label_index"].to_numpy(int)).astype(float))
    return np.concatenate(conf) if conf else np.array([]), np.concatenate(corr) if corr else np.array([])

def load_cal_preds(base, method):
    conf, corr = [], []
    for p in sorted((base / "exp/task_04/outputs/calibrated_probabilities").glob(f"*/*/{method}_test.npz")):
        z = np.load(p, allow_pickle=True); probs = np.asarray(z["probabilities"], float); y = np.asarray(z["y_true"], int)
        conf.append(probs.max(1)); corr.append((probs.argmax(1) == y).astype(float))
    return np.concatenate(conf) if conf else np.array([]), np.concatenate(corr) if corr else np.array([])

def savefig(path):
    plt.tight_layout(); plt.savefig(path, dpi=180, bbox_inches="tight"); plt.close()

def main():
    here = Path(__file__).resolve().parent
    root = root_from_script()
    projects = sorted((root / "projects").glob("entropy-abstention-openml-*"))
    if not projects: raise FileNotFoundError("entropy-abstention-openml project not found")
    base = projects[-1]
    safe_print("Using", base)
    paired = pd.read_csv(base / "exp/task_05/outputs/tables/paired_entropy_metrics.csv")
    sel = pd.read_csv(base / "exp/task_04/outputs/tables/selective_metrics.csv")
    cal = pd.read_csv(base / "exp/task_04/outputs/tables/calibration_metrics.csv")
    prior = json.loads((base / "exp/task_05/results.json").read_text())
    paired = paired.copy()
    s = sel[(sel["score_name"] == "entropy") & (sel["split"] == "test")].copy()
    cov_cols = sorted(
        [c for c in s.columns if c.startswith("risk_at_cov_")],
        key=lambda name: float(name.rsplit("_", 1)[-1]),
    )
    if not cov_cols:
        raise KeyError("No risk_at_cov_* columns found in selective_metrics.csv")
    preferred_risk_col = "risk_at_cov_0.90"
    risk_col = preferred_risk_col if preferred_risk_col in cov_cols else min(
        cov_cols,
        key=lambda name: abs(float(name.rsplit("_", 1)[-1]) - 0.90),
    )
    raw = (
        s[s["probability_variant"] == "raw"][["dataset_slug", "model_name", "task_name", risk_col]]
        .drop_duplicates()
        .rename(columns={risk_col: f"{risk_col}_raw"})
    )
    comp = (
        s[s["probability_variant"] == "calibrated"][["dataset_slug", "model_name", "task_name", "calibration_method", risk_col]]
        .drop_duplicates()
        .rename(columns={risk_col: f"{risk_col}_cal"})
    )
    paired = paired.merge(comp, on=["dataset_slug", "model_name", "task_name", "calibration_method"], how="left")
    paired = paired.merge(raw, on=["dataset_slug", "model_name", "task_name"], how="left")
    risk_delta_col = "delta_risk_target_cov"
    paired[risk_delta_col] = paired[f"{risk_col}_cal"] - paired[f"{risk_col}_raw"]
    stats = []
    for m, g in paired.groupby("calibration_method"):
        stats.append({
            "calibration_method": m,
            "selected_risk_column": risk_col,
            "mean_delta_aurc": float(g["delta_aurc"].mean()),
            "mean_delta_ece": float(g["delta_ece"].mean()),
            "share_selective_improved": float(g["selective_improved"].mean()),
            **{f"aurc_{k}": v for k, v in wilcoxon_signed_rank(g["delta_aurc"]).items()},
            **{f"risk_target_{k}": v for k, v in wilcoxon_signed_rank(g[risk_delta_col]).items()},
        })
    stats = pd.DataFrame(stats).sort_values("mean_delta_aurc").reset_index(drop=True)
    best = str(stats.iloc[0]["calibration_method"])
    fam = paired.groupby(["calibration_method", "model_family"], as_index=False).agg(n_pairs=("dataset_slug", "size"), mean_delta_aurc=("delta_aurc", "mean"), mean_delta_ece=("delta_ece", "mean"), share_selective_improved=("selective_improved", "mean"))
    summary = paired.groupby("calibration_method", as_index=False).agg(n_pairs=("dataset_slug", "size"), mean_delta_aurc=("delta_aurc", "mean"), median_delta_aurc=("delta_aurc", "median"), mean_delta_risk_target_cov=(risk_delta_col, "mean"), mean_delta_ece=("delta_ece", "mean"), mean_delta_error_auroc=("delta_error_auroc", "mean"), mean_delta_error_auprc=("delta_error_auprc", "mean"), share_calibration_only_signature=("calibration_only_signature", "mean"), share_ranking_driven_signature=("ranking_driven_signature", "mean"))
    summary.to_csv(here / "final_summary.csv", index=False)
    stats.to_csv(here / "paired_statistics.csv", index=False)
    fam.to_csv(here / "model_family_summary.csv", index=False)
    cov_values = [float(name.rsplit("_", 1)[-1]) for name in cov_cols]
    plt.figure(figsize=(6, 4))
    raw_curve = s[s["probability_variant"] == "raw"][["dataset_slug", "model_name", "task_name"] + cov_cols].drop_duplicates()
    plt.plot(cov_values, [raw_curve[col].mean() for col in cov_cols], "k--", lw=2, label="raw")
    for m, g in s[s["probability_variant"] == "calibrated"].groupby("calibration_method"):
        avail = [col for col in cov_cols if col in g.columns]
        if not avail:
            continue
        plt.plot([float(col.rsplit("_", 1)[-1]) for col in avail], [g[col].mean() for col in avail], marker="o", label=m)
    plt.xlabel("Coverage"); plt.ylabel("Selective risk"); plt.title("Risk-Coverage (entropy)"); plt.legend(frameon=False)
    savefig(here / "risk_coverage_curves.png")
    rc, rr = load_raw_preds(base); cc, cr = load_cal_preds(base, best); rp, cp = rel_points(rc, rr), rel_points(cc, cr)
    plt.figure(figsize=(5, 5)); plt.plot([0, 1], [0, 1], "k:", lw=1)
    if len(rp): plt.plot(rp[:, 0], rp[:, 1], marker="o", label="raw")
    if len(cp): plt.plot(cp[:, 0], cp[:, 1], marker="o", label=f"{best}")
    plt.xlabel("Confidence"); plt.ylabel("Accuracy"); plt.title("Reliability Diagram"); plt.legend(frameon=False)
    savefig(here / "reliability_diagram.png")
    colors = {"temperature": "#1f77b4", "isotonic_ovr": "#d62728", "vector_scaling": "#2ca02c"}
    plt.figure(figsize=(6, 4))
    for m, g in paired.groupby("calibration_method"):
        plt.scatter(g["delta_ece"], g["delta_aurc"], s=18, alpha=0.7, label=m, c=colors.get(m))
    plt.axhline(0, color="k", lw=1); plt.axvline(0, color="k", lw=1)
    plt.xlabel("Delta ECE (calibrated - raw)"); plt.ylabel("Delta AURC (calibrated - raw)"); plt.title("Paired Improvements")
    plt.legend(frameon=False); savefig(here / "paired_improvement_plot.png")
    result = {
        "project_dir": str(base), "best_method_by_mean_delta_aurc": best, "dataset_count": int(paired["dataset_slug"].nunique()), "model_count": int(paired["model_name"].nunique()),
        "paired_statistics": stats.replace({np.nan: None}).to_dict("records"), "summary_table": summary.replace({np.nan: None}).to_dict("records"),
        "model_family_summary": fam.replace({np.nan: None}).to_dict("records"), "operational_signature": prior.get("operational_signature", {}),
        "hypothesis_assessment": {"calibration_dominant_driver": bool(prior.get("operational_signature", {}).get("calibration_only_share_of_selective_improvements", 0) >= 0.5), "calibration_only_share_of_selective_improvements": prior.get("operational_signature", {}).get("calibration_only_share_of_selective_improvements"), "best_method_paired_aurc_p": None if stats.empty else stats.iloc[0]["aurc_p_value"], "selected_risk_column": risk_col},
        "artifacts": {k: str(here / k) for k in ["final_summary.csv", "paired_statistics.csv", "model_family_summary.csv", "risk_coverage_curves.png", "reliability_diagram.png", "paired_improvement_plot.png"]},
    }
    (here / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    safe_print(json.dumps({"status": "ok", "best_method": best, "results": str(here / "results.json")}))

if __name__ == "__main__":
    try: main()
    except Exception as e:
        payload = {"status": "error", "error": str(e), "traceback": traceback.format_exc()}
        Path("results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        safe_print(json.dumps(payload))
        sys.exit(1)