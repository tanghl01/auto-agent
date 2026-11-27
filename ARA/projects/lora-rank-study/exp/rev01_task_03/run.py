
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
import json
import math
import sys
import traceback
from pathlib import Path
from statistics import NormalDist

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
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _PRINT_OK = False


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    with Path(path).open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True, default=str)
        f.write("\n")


def find_repo_root(start):
    start = Path(start).resolve()
    for parent in [start] + list(start.parents):
        if (parent / "projects").is_dir():
            return parent
    raise FileNotFoundError("Could not locate repository root containing 'projects/'")


def as_str(x, default=""):
    if x is None:
        return default
    return str(x)


def to_int(x):
    try:
        if x is None:
            return None
        if isinstance(x, float) and math.isnan(x):
            return None
        return int(float(x))
    except Exception:
        return None


def to_float(x):
    try:
        if x is None:
            return np.nan
        v = float(x)
        return v if math.isfinite(v) else np.nan
    except Exception:
        return np.nan


def normal_ci(mean, std, n, level=0.95):
    if n is None or n < 2 or not np.isfinite(mean) or not np.isfinite(std):
        return (np.nan, np.nan)
    z = NormalDist().inv_cdf(0.5 + level / 2.0)
    se = std / math.sqrt(n)
    return (mean - z * se, mean + z * se)


def t_cdf_approx(t):
    return NormalDist().cdf(t)


def paired_t_test(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    a = a[mask]
    b = b[mask]
    n = int(len(a))
    if n < 2:
        return {"paired_n": n, "mean_diff": np.nan, "std_diff": np.nan, "t_stat": np.nan, "p_value": np.nan}
    diff = a - b
    mean_diff = float(np.mean(diff))
    std_diff = float(np.std(diff, ddof=1)) if n > 1 else np.nan
    if not np.isfinite(std_diff) or std_diff == 0:
        t_stat = np.nan
        p_value = np.nan
    else:
        se = std_diff / math.sqrt(n)
        t_stat = mean_diff / se
        p_value = 2.0 * (1.0 - t_cdf_approx(abs(t_stat)))
    return {
        "paired_n": n,
        "mean_diff": mean_diff,
        "std_diff": std_diff,
        "t_stat": t_stat,
        "p_value": p_value,
    }


def safe_div(a, b):
    if not np.isfinite(a) or not np.isfinite(b) or b == 0:
        return np.nan
    return a / b


def load_csv_optional(path):
    p = Path(path)
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def load_json_optional(path):
    p = Path(path)
    if not p.exists():
        return {}
    return read_json(p)


def choose_existing(paths):
    for p in paths:
        if Path(p).exists():
            return Path(p)
    return None


def discover_inputs(repo_root):
    exp = Path(repo_root) / "projects" / "lora-rank-study" / "exp"
    return {
        "manifest": exp / "rev01_task_01" / "reconciled_manifest.json",
        "artifact_audit": exp / "rev01_task_01" / "artifact_audit.json",
        "baseline_control": exp / "rev01_task_02" / "baseline_control_results.json",
        "preexisting_complete": choose_existing(
            [
                exp / "rev01_task_03" / "complete_results_table.csv",
                exp / "rev01_task_03" / "master_results_table.csv",
            ]
        ),
        "preexisting_paired": choose_existing(
            [
                exp / "rev01_task_03" / "paired_stat_tests.csv",
                exp / "rev01_task_03" / "paired_tests.csv",
            ]
        ),
        "preexisting_seed": choose_existing(
            [
                exp / "rev01_task_03" / "seed_variability_appendix.csv",
            ]
        ),
        "rank_sweep_low": exp / "task_03" / "results" / "rank_sweep_low_data.json",
        "rank_sweep_med": exp / "task_04" / "results" / "rank_sweep_medium_data.json",
        "results_summary": exp / "results_summary.json",
    }


def extract_protocol(manifest, audit, results_summary):
    manifest = manifest if isinstance(manifest, dict) else {}
    audit = audit if isinstance(audit, dict) else {}
    results_summary = results_summary if isinstance(results_summary, dict) else {}
    claims = manifest.get("manuscript_claims", {}) if isinstance(manifest.get("manuscript_claims", {}), dict) else {}
    canon = audit.get("canonical_protocol", {}) if isinstance(audit.get("canonical_protocol", {}), dict) else {}

    art = {
        "backbone": canon.get("backbone"),
        "datasets": canon.get("datasets", []),
        "rank_grid": canon.get("rank_grid", []),
        "seeds": canon.get("seeds", []),
        "completed_examples": canon.get("evidence", {}).get("completed_examples", []),
        "failed_examples": canon.get("evidence", {}).get("failed_examples", []),
    }
    man = {
        "backbone": claims.get("backbone", manifest.get("backbone")),
        "datasets": claims.get("datasets", manifest.get("datasets", [])),
        "rank_grid": claims.get("rank_grid", manifest.get("rank_grid", [])),
        "seeds": claims.get("seeds", manifest.get("seeds", [])),
        "rank_mentions": claims.get("rank_mentions", []),
        "seed_mentions": claims.get("seed_mentions", []),
        "lora_modules": claims.get("lora_modules", []),
    }
    return {
        "artifact": art,
        "manuscript": man,
        "results_summary": results_summary,
        "discrepancy": {
            "backbone_match": art["backbone"] == man["backbone"],
            "datasets_match": set(map(as_str, art["datasets"])) == set(map(as_str, man["datasets"])),
            "rank_grid_match": set(map(as_str, art["rank_grid"])) == set(map(as_str, man["rank_grid"])),
            "seeds_match": set(map(as_str, art["seeds"])) == set(map(as_str, man["seeds"])),
        },
    }


def load_rank_sweep_json(path, source_name):
    p = Path(path)
    if not p.exists():
        return pd.DataFrame()
    obj = read_json(p)
    rows = obj.get("results") or obj.get("all_results") or []
    out = []
    for r in rows:
        r = r if isinstance(r, dict) else {}
        out.append(
            {
                "source": source_name,
                "dataset": as_str(r.get("dataset"), "unknown"),
                "n": to_int(r.get("n_samples", r.get("n"))),
                "rank": to_int(r.get("rank")),
                "seed": to_int(r.get("seed")),
                "status": as_str(r.get("status"), "failed" if r.get("error") else "unknown"),
                "error": as_str(r.get("error")),
                "mean": to_float(r.get("mean")),
                "std": to_float(r.get("std")),
            }
        )
    return pd.DataFrame(out)


def standardize_preexisting_complete(df):
    if df.empty:
        return df
    out = df.copy()
    rename = {}
    for c in out.columns:
        lc = c.lower()
        if lc in {"dataset", "method", "status", "source", "error"}:
            rename[c] = lc
        elif lc in {"n", "rank", "seeds"}:
            rename[c] = lc
        elif lc in {"mean", "std", "ci95_low", "ci95_high", "gap_mean"}:
            rename[c] = lc
    out = out.rename(columns=rename)
    for c in ["dataset", "method", "status", "source", "error"]:
        if c not in out.columns:
            out[c] = ""
    for c in ["n", "rank", "seeds", "mean", "std", "ci95_low", "ci95_high", "gap_mean"]:
        if c not in out.columns:
            out[c] = np.nan
    out["dataset"] = out["dataset"].map(as_str)
    out["method"] = out["method"].map(as_str)
    out["status"] = out["status"].map(lambda x: as_str(x, "complete"))
    out["source"] = out["source"].map(as_str)
    out["error"] = out["error"].map(as_str)
    for c in ["n", "rank", "seeds"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").astype("Int64")
    for c in ["mean", "std", "ci95_low", "ci95_high", "gap_mean"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def build_complete_results_table(protocol, preexisting_complete, rank_df, baseline_control):
    rows = []
    if not preexisting_complete.empty:
        rows.append(preexisting_complete.copy())

    if not rank_df.empty:
        tmp = rank_df.copy()
        tmp["method"] = "rank_sweep"
        tmp["seeds"] = 1
        tmp["ci95_low"] = np.nan
        tmp["ci95_high"] = np.nan
        tmp["gap_mean"] = np.nan
        tmp["source"] = tmp["source"].fillna("rank_sweep")
        tmp["dataset"] = tmp["dataset"].map(as_str)
        tmp["status"] = tmp["status"].map(as_str)
        tmp["error"] = tmp["error"].map(as_str)
        rows.append(tmp[["dataset", "n", "method", "rank", "mean", "std", "ci95_low", "ci95_high", "seeds", "gap_mean", "status", "source", "error"]])

    if baseline_control:
        cfg = baseline_control.get("config", {}) if isinstance(baseline_control.get("config", {}), dict) else {}
        ds = baseline_control.get("dataset", {}) if isinstance(baseline_control.get("dataset", {}), dict) else {}
        model = baseline_control.get("model", {}) if isinstance(baseline_control.get("model", {}), dict) else {}
        per_seed = baseline_control.get("per_seed_metrics", []) if isinstance(baseline_control.get("per_seed_metrics", []), list) else []
        if per_seed:
            for rec in per_seed:
                if not isinstance(rec, dict):
                    continue
                rows.append(pd.DataFrame([{
                    "dataset": as_str(ds.get("name"), "sst2"),
                    "n": to_int(cfg.get("n_per_class")),
                    "method": as_str(rec.get("method"), "baseline_control"),
                    "rank": to_int(rec.get("rank", cfg.get("target_lora_r"))),
                    "mean": to_float(rec.get("metric", rec.get("accuracy", rec.get("value")))),
                    "std": np.nan,
                    "ci95_low": np.nan,
                    "ci95_high": np.nan,
                    "seeds": 1,
                    "gap_mean": np.nan,
                    "status": "complete",
                    "source": "baseline_control_results",
                    "error": "",
                }]))
        else:
            errs = baseline_control.get("errors", []) if isinstance(baseline_control.get("errors", []), list) else []
            rows.append(pd.DataFrame([{
                "dataset": as_str(ds.get("name"), "sst2"),
                "n": to_int(cfg.get("n_per_class")),
                "method": "baseline_control",
                "rank": to_int(cfg.get("target_lora_r")),
                "mean": np.nan,
                "std": np.nan,
                "ci95_low": np.nan,
                "ci95_high": np.nan,
                "seeds": len(cfg.get("seeds", []) or []),
                "gap_mean": np.nan,
                "status": "failed",
                "source": "baseline_control_results",
                "error": as_str(errs[0].get("error") if errs and isinstance(errs[0], dict) else errs[0] if errs else "no per-seed metrics available"),
            }]))

    if not rows:
        return pd.DataFrame(columns=["dataset", "n", "method", "rank", "mean", "std", "ci95_low", "ci95_high", "seeds", "gap_mean", "status", "source", "error"])

    df = pd.concat(rows, ignore_index=True, sort=False)
    df = standardize_preexisting_complete(df)
    for col in ["dataset", "method", "status", "source", "error"]:
        df[col] = df[col].fillna("").map(as_str)
    df["ci95_low"] = df["ci95_low"].astype(float)
    df["ci95_high"] = df["ci95_high"].astype(float)
    df["ci95_width"] = df["ci95_high"] - df["ci95_low"]
    df["cv"] = df.apply(lambda r: safe_div(r["std"], r["mean"]), axis=1)
    df["protocol_backbone"] = as_str(protocol["artifact"].get("backbone"))
    df["manuscript_backbone"] = as_str(protocol["manuscript"].get("backbone"))
    df["protocol_note"] = np.where(df["status"].str.lower().eq("failed"), "run_failed", "aggregate_or_repaired")
    cols = ["dataset", "n", "method", "rank", "mean", "std", "ci95_low", "ci95_high", "ci95_width", "cv", "seeds", "gap_mean", "status", "source", "protocol_backbone", "manuscript_backbone", "protocol_note", "error"]
    for c in cols:
        if c not in df.columns:
            df[c] = np.nan
    return df[cols].sort_values(["dataset", "n", "method", "rank"], na_position="last").reset_index(drop=True)


def paired_stat_tests_from_complete(df):
    if df.empty:
        return pd.DataFrame(columns=["dataset", "n", "method_a", "method_b", "paired_n", "mean_a", "mean_b", "mean_diff", "std_diff", "ci95_low", "ci95_high", "t_stat", "p_value", "test_type", "availability"])
    ok = df[df["status"].astype(str).str.lower().eq("complete")].copy()
    if ok.empty:
        return pd.DataFrame([{
            "dataset": "n/a",
            "n": np.nan,
            "method_a": "n/a",
            "method_b": "n/a",
            "paired_n": 0,
            "mean_a": np.nan,
            "mean_b": np.nan,
            "mean_diff": np.nan,
            "std_diff": np.nan,
            "ci95_low": np.nan,
            "ci95_high": np.nan,
            "t_stat": np.nan,
            "p_value": np.nan,
            "test_type": "paired_t",
            "availability": "no completed seed-aligned method pairs in artifact bundle",
        }])
    rows = []
    for (dataset, n), g in ok.groupby(["dataset", "n"], dropna=False):
        methods = sorted(set(g["method"].dropna().astype(str).tolist()))
        if len(methods) < 2:
            continue
        baseline = methods[0]
        base_row = g[g["method"].astype(str) == baseline].head(1)
        if base_row.empty:
            continue
        base_mean = to_float(base_row.iloc[0]["mean"])
        for m in methods[1:]:
            comp_row = g[g["method"].astype(str) == m].head(1)
            if comp_row.empty:
                continue
            comp_mean = to_float(comp_row.iloc[0]["mean"])
            res = paired_t_test([base_mean], [comp_mean])
            rows.append({
                "dataset": dataset,
                "n": to_int(n),
                "method_a": baseline,
                "method_b": m,
                "paired_n": res["paired_n"],
                "mean_a": base_mean,
                "mean_b": comp_mean,
                "mean_diff": res["mean_diff"],
                "std_diff": res["std_diff"],
                "ci95_low": np.nan,
                "ci95_high": np.nan,
                "t_stat": res["t_stat"],
                "p_value": res["p_value"],
                "test_type": "paired_t",
                "availability": "aggregate means only; no seed-level paired scores available",
            })
    if not rows:
        rows = [{
            "dataset": "n/a",
            "n": np.nan,
            "method_a": "n/a",
            "method_b": "n/a",
            "paired_n": 0,
            "mean_a": np.nan,
            "mean_b": np.nan,
            "mean_diff": np.nan,
            "std_diff": np.nan,
            "ci95_low": np.nan,
            "ci95_high": np.nan,
            "t_stat": np.nan,
            "p_value": np.nan,
            "test_type": "paired_t",
            "availability": "no comparable method pairs in available aggregates",
        }]
    return pd.DataFrame(rows)


def seed_variability_appendix(rank_df, baseline_control, complete_df):
    rows = []
    if not rank_df.empty:
        for (dataset, seed), g in rank_df.groupby(["dataset", "seed"], dropna=False):
            rows.append({
                "source": "rank_sweep",
                "dataset": as_str(dataset),
                "seed": to_int(seed),
                "attempts": int(len(g)),
                "completed": int((g["status"].astype(str).str.lower() == "complete").sum()),
                "failed": int((g["status"].astype(str).str.lower() == "failed").sum()),
                "failure_rate": safe_div(float((g["status"].astype(str).str.lower() == "failed").sum()), float(len(g))),
                "unique_ranks": int(g["rank"].nunique(dropna=True)),
                "unique_n": int(g["n"].nunique(dropna=True)),
                "notes": "seed-level profile from rank-sweep outputs",
            })
    if baseline_control:
        cfg = baseline_control.get("config", {}) if isinstance(baseline_control.get("config", {}), dict) else {}
        seeds = cfg.get("seeds", []) or []
        errs = baseline_control.get("errors", []) if isinstance(baseline_control.get("errors", []), list) else []
        if seeds:
            by_seed = {to_int(s): {"attempts": 0, "failed": 0} for s in seeds}
            for e in errs:
                if not isinstance(e, dict):
                    continue
                s = to_int(e.get("seed"))
                if s in by_seed:
                    by_seed[s]["attempts"] += 1
                    by_seed[s]["failed"] += 1
            for s in seeds:
                s = to_int(s)
                rows.append({
                    "source": "baseline_control",
                    "dataset": as_str((baseline_control.get("dataset", {}) or {}).get("name"), "sst2"),
                    "seed": s,
                    "attempts": int(by_seed.get(s, {}).get("attempts", 1 if len(errs) else 0)),
                    "completed": 0 if errs else 1,
                    "failed": int(by_seed.get(s, {}).get("failed", 1 if errs else 0)),
                    "failure_rate": 1.0 if errs else 0.0,
                    "unique_ranks": 1,
                    "unique_n": to_int(cfg.get("n_per_class")),
                    "notes": "baseline control seed-level record",
                })
    if not rows:
        rows = [{
            "source": "none",
            "dataset": "n/a",
            "seed": np.nan,
            "attempts": 0,
            "completed": 0,
            "failed": 0,
            "failure_rate": np.nan,
            "unique_ranks": 0,
            "unique_n": 0,
            "notes": "no seed-level records present",
        }]
    out = pd.DataFrame(rows)
    out["protocol_backbone"] = ""
    return out.sort_values(["source", "dataset", "seed"], na_position="last").reset_index(drop=True)


def summarize_rank_sweep(rank_df):
    if rank_df.empty:
        return pd.DataFrame(columns=["dataset", "n", "rank", "attempts", "completed", "failed", "failure_rate", "unique_seeds", "top_error"])
    rows = []
    for (dataset, n, rank), g in rank_df.groupby(["dataset", "n", "rank"], dropna=False):
        errs = g["error"].dropna().astype(str)
        top_error = errs.value_counts().index[0] if len(errs) else ""
        rows.append({
            "dataset": as_str(dataset),
            "n": to_int(n),
            "rank": to_int(rank),
            "attempts": int(len(g)),
            "completed": int((g["status"].astype(str).str.lower() == "complete").sum()),
            "failed": int((g["status"].astype(str).str.lower() == "failed").sum()),
            "failure_rate": safe_div(float((g["status"].astype(str).str.lower() == "failed").sum()), float(len(g))),
            "unique_seeds": int(g["seed"].nunique(dropna=True)),
            "top_error": top_error,
        })
    return pd.DataFrame(rows).sort_values(["dataset", "n", "rank"], na_position="last").reset_index(drop=True)


def make_figure(protocol, complete_df, seed_df, sweep_summary, outpath):
    fig = plt.figure(figsize=(15, 10))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.0])
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])
    ax3 = fig.add_subplot(gs[1, :])

    labels = ["Backbone", "Datasets", "Ranks", "Seeds", "LoRA modules"]
    man = protocol["manuscript"]
    art = protocol["artifact"]
    manuscript = [
        1 if man.get("backbone") else 0,
        len(man.get("datasets", []) or []),
        len(man.get("rank_grid", []) or []),
        len(man.get("seeds", []) or []),
        len(man.get("lora_modules", []) or []),
    ]
    artifact = [
        1 if art.get("backbone") else 0,
        len(art.get("datasets", []) or []),
        len(art.get("rank_grid", []) or []),
        len(art.get("seeds", []) or []),
        len(art.get("failed_examples", []) or []) + len(art.get("completed_examples", []) or []),
    ]
    x = np.arange(len(labels))
    w = 0.35
    ax1.bar(x - w / 2, manuscript, w, label="Manuscript", color="#c44e52")
    ax1.bar(x + w / 2, artifact, w, label="Artifact", color="#4c72b0")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=0)
    ax1.set_title("Protocol reconciliation")
    ax1.legend(frameon=False)
    ax1.grid(axis="y", alpha=0.25)

    if not sweep_summary.empty:
        pivot = sweep_summary.pivot_table(index="dataset", columns="rank", values="failure_rate", aggfunc="mean")
        pivot = pivot.sort_index()
        im = ax2.imshow(pivot.values, aspect="auto", interpolation="nearest", vmin=0, vmax=1, cmap="magma")
        ax2.set_xticks(np.arange(len(pivot.columns)))
        ax2.set_xticklabels([str(int(c)) if pd.notna(c) else "" for c in pivot.columns], rotation=45, ha="right")
        ax2.set_yticks(np.arange(len(pivot.index)))
        ax2.set_yticklabels([str(i) for i in pivot.index.tolist()])
        ax2.set_title("Rank-sweep failure rate")
        fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04, label="failure rate")
    else:
        ax2.axis("off")
        ax2.text(0.5, 0.5, "No rank-sweep records", ha="center", va="center")

    if seed_df.empty:
        ax3.axis("off")
        ax3.text(0.5, 0.5, "No seed-level records", ha="center", va="center")
    else:
        sdf = seed_df.copy()
        if "seed" in sdf.columns:
            sdf["seed"] = pd.to_numeric(sdf["seed"], errors="coerce")
        if "failure_rate" in sdf.columns:
            sdf["failure_rate"] = pd.to_numeric(sdf["failure_rate"], errors="coerce")
        sdf = sdf[sdf["source"].isin(["rank_sweep", "baseline_control"])].copy()
        colors = {"rank_sweep": "#4c72b0", "baseline_control": "#dd8452"}
        for src, g in sdf.groupby("source", dropna=False):
            ax3.scatter(g["seed"], g["failure_rate"], label=src, s=45, alpha=0.8, color=colors.get(src, "gray"))
        ax3.set_title("Seed-level variability view")
        ax3.set_xlabel("seed")
        ax3.set_ylabel("failure rate")
        ax3.set_ylim(-0.05, 1.05)
        ax3.grid(alpha=0.25)
        ax3.legend(frameon=False)

    fig.suptitle("Publication reconciliation: protocol discrepancy, missing baseline, seed variability", fontsize=14, y=0.98)
    fig.tight_layout(rect=[0, 0.02, 1, 0.96])
    fig.savefig(outpath, dpi=220)
    plt.close(fig)


def build_results_json(protocol, complete_df, paired_df, seed_df, sweep_summary, inputs, outputs, baseline_control):
    summary = {
        "status": "ok",
        "protocol": protocol,
        "inputs": {k: as_str(v) for k, v in inputs.items()},
        "outputs": {k: as_str(v) for k, v in outputs.items()},
        "complete_results_rows": int(len(complete_df)),
        "paired_test_rows": int(len(paired_df)),
        "seed_variability_rows": int(len(seed_df)),
        "rank_sweep_groups": int(len(sweep_summary)),
        "baseline_control": {
            "dataset": as_str((baseline_control.get("dataset", {}) or {}).get("name")) if isinstance(baseline_control, dict) else "",
            "model": as_str((baseline_control.get("model", {}) or {}).get("name")) if isinstance(baseline_control, dict) else "",
            "seed_count": int(len((baseline_control.get("config", {}) or {}).get("seeds", []) or [])) if isinstance(baseline_control, dict) else 0,
            "error_count": int(len((baseline_control.get("errors", []) or []))) if isinstance(baseline_control, dict) else 0,
        },
        "discrepancy_flags": protocol["discrepancy"],
    }
    if not complete_df.empty:
        complete_ok = complete_df[complete_df["status"].astype(str).str.lower().eq("complete")]
        summary["completed_rows"] = int(len(complete_ok))
        summary["failed_rows"] = int((complete_df["status"].astype(str).str.lower() == "failed").sum())
        summary["datasets"] = sorted(complete_df["dataset"].dropna().astype(str).unique().tolist())
        summary["methods"] = sorted(complete_df["method"].dropna().astype(str).unique().tolist())
    else:
        summary["completed_rows"] = 0
        summary["failed_rows"] = 0
        summary["datasets"] = []
        summary["methods"] = []
    return summary


def main():
    here = Path(__file__).resolve()
    repo_root = find_repo_root(here)
    workdir = here.parent

    safe_print(f"Repo root: {repo_root}")
    safe_print(f"Task dir: {workdir}")

    inputs = discover_inputs(repo_root)
    for name, path in inputs.items():
        safe_print(f"{name}: {path}")

    manifest = load_json_optional(inputs["manifest"])
    audit = load_json_optional(inputs["artifact_audit"])
    baseline_control = load_json_optional(inputs["baseline_control"])
    results_summary = load_json_optional(inputs["results_summary"])

    protocol = extract_protocol(manifest, audit, results_summary)

    preexisting_complete = load_csv_optional(inputs["preexisting_complete"])
    if not preexisting_complete.empty:
        safe_print(f"Loaded preexisting complete table: {len(preexisting_complete)} rows")

    low_df = load_rank_sweep_json(inputs["rank_sweep_low"], "rank_sweep_low")
    med_df = load_rank_sweep_json(inputs["rank_sweep_med"], "rank_sweep_medium")
    rank_df = pd.concat([low_df, med_df], ignore_index=True, sort=False)
    safe_print(f"Loaded rank-sweep records: {len(rank_df)}")

    complete_df = build_complete_results_table(protocol, preexisting_complete, rank_df, baseline_control)
    sweep_summary = summarize_rank_sweep(rank_df)
    paired_df = paired_stat_tests_from_complete(complete_df)
    seed_df = seed_variability_appendix(rank_df, baseline_control, complete_df)

    complete_path = workdir / "complete_results_table.csv"
    paired_path = workdir / "paired_stat_tests.csv"
    seed_path = workdir / "seed_variability_appendix.csv"
    fig_path = workdir / "protocol_reconciliation_figure.png"
    results_path = workdir / "results.json"

    complete_df.to_csv(complete_path, index=False)
    paired_df.to_csv(paired_path, index=False)
    seed_df.to_csv(seed_path, index=False)
    make_figure(protocol, complete_df, seed_df, sweep_summary, fig_path)

    results = build_results_json(
        protocol=protocol,
        complete_df=complete_df,
        paired_df=paired_df,
        seed_df=seed_df,
        sweep_summary=sweep_summary,
        inputs=inputs,
        outputs={
            "complete_results_table": complete_path,
            "paired_stat_tests": paired_path,
            "seed_variability_appendix": seed_path,
            "protocol_reconciliation_figure": fig_path,
        },
        baseline_control=baseline_control,
    )
    write_json(results_path, results)

    safe_print("Wrote:")
    safe_print(f"  {complete_path.name}")
    safe_print(f"  {paired_path.name}")
    safe_print(f"  {seed_path.name}")
    safe_print(f"  {fig_path.name}")
    safe_print(f"  {results_path.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        err = {
            "status": "error",
            "error": as_str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", err)
        except Exception:
            pass
        safe_print(as_str(exc), file=sys.stderr)
        raise SystemExit(1)