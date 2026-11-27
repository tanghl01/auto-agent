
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
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd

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
    if isinstance(x, (np.floating, float)): return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.ndarray,)): return x.tolist()
    if isinstance(x, Path): return str(x)
    raise TypeError(type(x).__name__)

def find_task_dir():
    here = Path(__file__).resolve().parent
    for p in [here] + list(here.parents):
        if (p / "condition_results").exists():
            return p
        q = p / "projects" / "entropy-threshold-calibration-20260414" / "exp" / "task_05"
        if (q / "condition_results").exists():
            return q
    raise FileNotFoundError("Could not locate task_05 from Path(__file__).resolve().")

def parse_file(path_str):
    path = Path(path_str)
    rows = []
    bad = 0
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    r["_source_file"] = path.name
                    rows.append(r)
                except Exception:
                    bad += 1
    except Exception as e:
        return {"rows": [], "bad_lines": bad + 1, "error": f"{path.name}: {e}"}
    return {"rows": rows, "bad_lines": bad, "error": None}

def summarize(df, keys):
    num = ["threshold", "selective_risk", "selective_accuracy", "coverage", "acceptance_rate", "abstention_rate"]
    cols = [c for c in num if c in df.columns]
    agg = df.groupby(keys, dropna=False).agg(
        runs=("status", "size"),
        violations=("constraint_violation", "sum"),
        degenerate=("degenerate_threshold", "sum"),
        **{f"{c}_mean": (c, "mean") for c in cols},
        **{f"{c}_std": (c, "std") for c in cols},
    ).reset_index()
    agg["violation_rate"] = agg["violations"] / agg["runs"]
    agg["degenerate_rate"] = agg["degenerate"] / agg["runs"]
    return agg

def main():
    task_dir = find_task_dir()
    out = Path(".")
    cond_dir = task_dir / "condition_results"
    files = sorted(cond_dir.glob("*.jsonl"))
    if not files:
        raise FileNotFoundError(f"No condition_results jsonl files in {cond_dir}")
    safe_print(f"Reading {len(files)} cached condition shards from {cond_dir}")
    chunks, errors, bad_lines = [], [], 0
    with ProcessPoolExecutor(max_workers=3) as ex:
        for i, res in enumerate(ex.map(parse_file, map(str, files), chunksize=32), 1):
            if i % 100 == 0 or i == len(files):
                safe_print(f"Parsed {i}/{len(files)} shards")
            chunks.extend(res["rows"])
            bad_lines += res["bad_lines"]
            if res["error"]:
                errors.append(res["error"])
    if not chunks:
        raise RuntimeError("No valid records found in cached shards")
    df = pd.DataFrame(chunks)
    if "status" not in df.columns: df["status"] = "ok"
    df = df[df["status"].fillna("ok") == "ok"].copy()
    if df.empty:
        raise RuntimeError("All cached records were non-ok")
    for c in ["constraint_violation", "degenerate_threshold"]:
        if c not in df.columns: df[c] = False
        df[c] = df[c].fillna(False).astype(bool)
    for c in ["threshold", "selective_risk", "selective_accuracy", "coverage", "acceptance_rate", "abstention_rate"]:
        if c in df.columns: df[c] = pd.to_numeric(df[c], errors="coerce")
    run_cols = [c for c in df.columns if not c.startswith("_source")]
    with (out / "all_runs.jsonl").open("w", encoding="utf-8") as f:
        for r in df[run_cols].to_dict("records"):
            f.write(json.dumps(r, default=jdefault, sort_keys=True) + "\n")
    group_cols = [c for c in ["dataset", "dataset_kind", "difficulty_name", "model_family", "calibration_method", "estimator", "val_size", "requested_prevalence", "label_noise", "target_risk"] if c in df.columns]
    agg = summarize(df, group_cols)
    vio_cols = [c for c in ["dataset", "difficulty_name", "model_family", "calibration_method", "estimator", "val_size", "requested_prevalence", "label_noise", "target_risk"] if c in df.columns]
    vio = df.groupby(vio_cols, dropna=False).agg(
        runs=("status", "size"),
        violations=("constraint_violation", "sum"),
        degenerate=("degenerate_threshold", "sum"),
    ).reset_index()
    vio["violation_rate"] = vio["violations"] / vio["runs"]
    vio["degenerate_rate"] = vio["degenerate"] / vio["runs"]
    interaction_cols = [c for c in ["val_size", "requested_prevalence", "calibration_method"] if c in df.columns]
    inter = summarize(df, interaction_cols + [c for c in ["estimator"] if c in df.columns]) if interaction_cols else pd.DataFrame()
    agg.to_csv(out / "aggregated_multi_run_results.csv", index=False)
    vio.to_csv(out / "constraint_violation_frequencies.csv", index=False)
    if not inter.empty:
        inter.to_csv(out / "interaction_summary.csv", index=False)
    stability = {}
    for c in ["threshold", "selective_risk", "coverage", "selective_accuracy"]:
        if c in df.columns:
            stability[f"{c}_std_mean"] = float(agg[f"{c}_std"].fillna(0).mean()) if f"{c}_std" in agg else None
    results = {
        "success": True,
        "task_dir": str(task_dir),
        "cached_condition_files": len(files),
        "parsed_ok_rows": int(len(df)),
        "bad_lines": int(bad_lines),
        "parse_errors": errors[:20],
        "artifacts": {
            "all_runs_jsonl": "all_runs.jsonl",
            "aggregated_multi_run_results_csv": "aggregated_multi_run_results.csv",
            "constraint_violation_frequencies_csv": "constraint_violation_frequencies.csv",
            "interaction_summary_csv": "interaction_summary.csv" if not inter.empty else None,
            "results_json": "results.json",
        },
        "summary": {
            "datasets": sorted(df["dataset"].dropna().astype(str).unique().tolist()) if "dataset" in df.columns else [],
            "estimators": sorted(df["estimator"].dropna().astype(str).unique().tolist()) if "estimator" in df.columns else [],
            "model_families": sorted(df["model_family"].dropna().astype(str).unique().tolist()) if "model_family" in df.columns else [],
            "calibration_methods": sorted(df["calibration_method"].dropna().astype(str).unique().tolist()) if "calibration_method" in df.columns else [],
            "overall_violation_rate": float(df["constraint_violation"].mean()),
            "overall_degenerate_rate": float(df["degenerate_threshold"].mean()),
            "stability": stability,
            "top_violation_regimes": vio.sort_values(["violation_rate", "runs"], ascending=[False, False]).head(10).to_dict("records"),
        },
    }
    (out / "results.json").write_text(json.dumps(results, indent=2, default=jdefault), encoding="utf-8")
    safe_print(json.dumps({"success": True, "rows": len(df), "files": len(files), "bad_lines": bad_lines}, default=jdefault))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        Path("results.json").write_text(json.dumps({"success": False, "error": str(e), "traceback": traceback.format_exc()}, indent=2), encoding="utf-8")
        safe_print(f"FAILED: {e}")
        sys.exit(1)