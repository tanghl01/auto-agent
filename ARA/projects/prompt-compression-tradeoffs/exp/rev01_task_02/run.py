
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


import json, sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

_PRINT_OK = True
def safe_print(*args, **kwargs):
    global _PRINT_OK
    if not _PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _PRINT_OK = False
        try:
            sys.stdout = open("/dev/null", "w", encoding="utf-8")
        except Exception:
            pass

def find_repo_root(p):
    for x in [p, *p.parents]:
        if (x / "projects").exists():
            return x
    return p

def boot_mean(x, n=1000, seed=0):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return (np.nan, np.nan, np.nan)
    if len(x) == 1:
        return (float(x[0]), float(x[0]), float(x[0]))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    means = x[idx].mean(1)
    return (float(x.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))

def boot_delta(a, b, n=1000, seed=0):
    d = np.asarray(b, float) - np.asarray(a, float)
    d = d[np.isfinite(d)]
    if len(d) == 0:
        return (np.nan, np.nan, np.nan)
    if len(d) == 1:
        return (float(d[0]), float(d[0]), float(d[0]))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), size=(n, len(d)))
    means = d[idx].mean(1)
    return (float(d.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))

def main():
    here = Path(__file__).resolve().parent
    repo = find_repo_root(here)
    out = Path(".").resolve()
    task1 = next((p for p in sorted(here.parent.glob("*task_01")) if (p / "per_example_logs.jsonl").exists()), None)
    if task1 is None:
        raise FileNotFoundError("Could not find sibling task_01 with per_example_logs.jsonl")
    safe_print(f"Reading {task1/'per_example_logs.jsonl'}")
    df = pd.read_json(task1 / "per_example_logs.jsonl", lines=True)
    if df.empty:
        raise ValueError("task_01 per-example file is empty")
    for c in ["f1", "em", "rouge1", "rougel", "realized_ratio", "kept_tokens", "orig_tokens"]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["score"] = np.where(df["task"].eq("qa"), df.get("f1", df.get("em")), df[["rouge1", "rougel"]].mean(1, skipna=True))
    if "budget_bin" not in df:
        bins = [-1, 0.25, 0.5, 0.75, 1.01]
        labs = ["<=0.25", "0.25-0.5", "0.5-0.75", "0.75-1.0"]
        df["budget_bin"] = pd.cut(df["realized_ratio"], bins=bins, labels=labs)
    df = df[df["score"].notna()].copy()
    grp = ["task", "method", "budget_bin"]
    rows = []
    for i, (k, g) in enumerate(df.groupby(grp, dropna=False)):
        m, lo, hi = boot_mean(g["score"].to_numpy(), seed=i)
        rows.append({
            "task": k[0], "method": k[1], "budget_bin": str(k[2]), "n": int(len(g)),
            "mean_score": m, "ci_low": lo, "ci_high": hi,
            "mean_realized_ratio": float(g["realized_ratio"].mean()),
            "mean_kept_tokens": float(g["kept_tokens"].mean()) if "kept_tokens" in g else np.nan,
        })
    summary = pd.DataFrame(rows).sort_values(["task", "mean_realized_ratio", "method"])
    summary.to_csv(out / "summary_table.csv", index=False)
    paper = summary.copy()
    paper["mean_ci"] = paper.apply(lambda r: f"{r.mean_score:.3f} [{r.ci_low:.3f}, {r.ci_high:.3f}]", axis=1)
    paper[["task", "method", "budget_bin", "mean_realized_ratio", "mean_ci", "n"]].to_csv(out / "paper_table.csv", index=False)
    pairs = []
    base = df[["task", "budget_bin", "example_id", "method", "score", "realized_ratio"]].dropna()
    for i, (tb, g) in enumerate(base.groupby(["task", "budget_bin"], dropna=False)):
        ms = sorted(g["method"].unique())
        for a_i, a in enumerate(ms):
            ga = g[g["method"].eq(a)][["example_id", "score"]].rename(columns={"score": "a"})
            for b in ms[a_i + 1:]:
                gb = g[g["method"].eq(b)][["example_id", "score"]].rename(columns={"score": "b"})
                m = ga.merge(gb, on="example_id")
                d, lo, hi = boot_delta(m["a"], m["b"], seed=1000 + i + a_i)
                pairs.append({"task": tb[0], "budget_bin": str(tb[1]), "method_a": a, "method_b": b, "n": int(len(m)),
                              "delta_b_minus_a": d, "ci_low": lo, "ci_high": hi})
    pd.DataFrame(pairs).sort_values(["task", "budget_bin", "method_a", "method_b"]).to_csv(out / "matched_budget_paired_deltas.csv", index=False)
    if "seed" in df and df["seed"].nunique(dropna=True) > 1:
        s = df.groupby(["task", "method", "seed"], dropna=False)["score"].mean().reset_index()
        stab = s.groupby(["task", "method"])["score"].agg(["mean", "std", "min", "max", "count"]).reset_index().rename(columns={"count": "n_seeds"})
        stab["supported"] = True
        stab["note"] = ""
    else:
        stab = df.groupby(["task", "method"], dropna=False)["score"].mean().reset_index().rename(columns={"score": "mean"})
        stab["std"] = np.nan; stab["min"] = np.nan; stab["max"] = np.nan; stab["n_seeds"] = 1
        stab["supported"] = False; stab["note"] = "No explicit multi-seed field in released task_01 per-example logs"
    stab.to_csv(out / "seed_stability.csv", index=False)
    model = "unknown"
    meta = task1 / "results.json"
    if meta.exists():
        try:
            model = json.loads(meta.read_text()).get("model", "unknown")
        except Exception:
            pass
    supported = set(df["task"].dropna().astype(str))
    scope = pd.DataFrame([
        {"claim_family": "qa", "supported": "qa" in supported, "evidence": "task_01 per_example_logs.jsonl"},
        {"claim_family": "summarization", "supported": "summarization" in supported, "evidence": "task_01 per_example_logs.jsonl"},
        {"claim_family": "code_generation", "supported": False, "evidence": "not in released auditable task_01 outputs"},
        {"claim_family": "multi_turn_dialogue", "supported": False, "evidence": "not in released auditable task_01 outputs"},
        {"claim_family": "anova_style_claims", "supported": False, "evidence": "not recomputed from released data; omitted"},
        {"claim_family": "cross_model_generalization", "supported": False, "evidence": f"artifact limited to model family: {model}"},
    ])
    scope.to_csv(out / "scope_audit.csv", index=False)
    for task, g in summary.groupby("task"):
        plt.figure(figsize=(6, 4))
        for m, gm in g.groupby("method"):
            gm = gm.sort_values("mean_realized_ratio")
            plt.plot(gm["mean_realized_ratio"], gm["mean_score"], marker="o", label=m)
        plt.xlabel("Realized retained ratio"); plt.ylabel("Mean score"); plt.title(task); plt.legend(fontsize=7)
        plt.tight_layout(); plt.savefig(out / f"figure_{task}_performance_vs_budget.png", dpi=160); plt.close()
    plt.figure(figsize=(6, 4))
    for task, g in summary.groupby("task"):
        plt.scatter(g["mean_realized_ratio"], g["mean_score"], s=30, label=task)
    plt.xlabel("Realized retained ratio"); plt.ylabel("Mean score"); plt.legend(); plt.tight_layout()
    plt.savefig(out / "figure_cost_performance_frontier.png", dpi=160); plt.close()
    results = {
        "status": "ok", "repo_root": str(repo), "task_01_dir": str(task1), "model_scope": model,
        "n_rows": int(len(df)), "tasks": sorted(supported), "files": [
            "summary_table.csv", "paper_table.csv", "matched_budget_paired_deltas.csv",
            "seed_stability.csv", "scope_audit.csv", "figure_cost_performance_frontier.png"
        ] + [f"figure_{t}_performance_vs_budget.png" for t in sorted(supported)],
    }
    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    safe_print("Done")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        err = {"status": "error", "error_type": type(e).__name__, "error": str(e)}
        Path("results.json").write_text(json.dumps(err, indent=2), encoding="utf-8")
        safe_print(f"ERROR: {e}")
        sys.exit(1)