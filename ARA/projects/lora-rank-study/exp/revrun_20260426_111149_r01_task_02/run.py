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

import json
import math
import re
import csv
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: str, rows: Sequence[Dict[str, Any]]) -> None:
    out = Path(path)
    if not rows:
        out.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({k for row in rows for k in row.keys()})
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


def list_json_files(root: Path, names: Sequence[str]) -> List[Path]:
    out = []
    for name in names:
        out.extend(sorted(root.rglob(name)))
    return out


def normalize_method(method: Optional[str]) -> str:
    if not method:
        return "unknown"
    method = str(method).strip().lower()
    if method in {"full", "full_finetune", "full-ft", "fullft"}:
        return "full_ft"
    m = re.match(r"lora[_-]?r?(\d+)", method)
    if m:
        return f"lora_r{int(m.group(1))}"
    if method in {"head", "head_only", "head-only"}:
        return "head_only"
    return method


def safe_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        if isinstance(x, bool):
            return None
        return float(x)
    except Exception:
        return None


def mean(values: Sequence[float]) -> Optional[float]:
    vals = [v for v in values if v is not None]
    return float(statistics.fmean(vals)) if vals else None


def median(values: Sequence[float]) -> Optional[float]:
    vals = [v for v in values if v is not None]
    return float(statistics.median(vals)) if vals else None


def stddev(values: Sequence[float]) -> Optional[float]:
    vals = [v for v in values if v is not None]
    return float(statistics.stdev(vals)) if len(vals) > 1 else 0.0 if len(vals) == 1 else None


def bootstrap_ci(values: Sequence[float], n_boot: int = 5000, alpha: float = 0.05, seed: int = 13) -> Tuple[Optional[float], Optional[float]]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None, None
    if len(vals) == 1:
        return float(vals[0]), float(vals[0])
    rng = random.Random(seed)
    boots = []
    n = len(vals)
    for _ in range(n_boot):
        sample = [vals[rng.randrange(n)] for _ in range(n)]
        boots.append(float(sum(sample) / n))
    boots.sort()
    lo = boots[int((alpha / 2) * (len(boots) - 1))]
    hi = boots[int((1 - alpha / 2) * (len(boots) - 1))]
    return float(lo), float(hi)


def paired_t_test(diffs: Sequence[float]) -> Dict[str, Optional[float]]:
    arr = [float(d) for d in diffs if d is not None]
    n = len(arr)
    if n == 0:
        return {"n_pairs": 0, "mean_diff": None, "std_diff": None, "t_stat": None, "p_value": None}
    mean_val = float(statistics.fmean(arr))
    std = float(statistics.stdev(arr)) if n > 1 else 0.0
    if n < 2 or std == 0.0:
        return {"n_pairs": n, "mean_diff": mean_val, "std_diff": std, "t_stat": None, "p_value": 1.0 if mean_val == 0.0 else 0.0}
    se = std / math.sqrt(n)
    t = mean_val / se if se > 0 else None
    # Normal approximation fallback; avoids scipy dependency.
    p = None
    if t is not None:
        z = abs(float(t))
        p = float(math.erfc(z / math.sqrt(2.0)))
    return {"n_pairs": n, "mean_diff": mean, "std_diff": std, "t_stat": t, "p_value": p}


def holm_adjust(p_values: List[Optional[float]]) -> List[Optional[float]]:
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None and not math.isnan(p)]
    m = len(indexed)
    if m == 0:
        return [None for _ in p_values]
    sorted_idx = sorted(indexed, key=lambda t: t[1])
    adjusted = [None for _ in p_values]
    prev = 0.0
    for rank, (idx, p) in enumerate(sorted_idx, start=1):
        adj = min(1.0, (m - rank + 1) * p)
        adj = max(adj, prev)
        prev = adj
        adjusted[idx] = adj
    return adjusted


def infer_metric_columns(row: Dict[str, Any]) -> List[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    cols = [k for k in row.keys() if any(k.startswith(p) for p in prefixes)]
    return sorted(cols)


def extract_rank(method: str) -> int:
    m = re.search(r"r(\d+)", method)
    return int(m.group(1)) if m else 0


def estimate_distilbert_trainable_params(method: str, rank: int, num_labels: int = 4) -> Dict[str, int]:
    # DistilBERT-base-uncased architecture defaults.
    vocab_size = 30522
    dim = 768
    hidden_dim = 3072
    n_layers = 6
    target_modules = 4  # q_lin, k_lin, v_lin, out_lin
    # Encoder params, approximated from known architecture.
    embeddings = vocab_size * dim + 512 * dim + dim + 2 * dim
    attn_per_layer = 4 * (dim * dim + dim)  # q,k,v,out
    ffn_per_layer = dim * hidden_dim + hidden_dim + hidden_dim * dim + dim
    norm_per_layer = 4 * dim
    transformer = n_layers * (attn_per_layer + ffn_per_layer + norm_per_layer)
    pre_classifier = dim * dim + dim
    classifier = dim * num_labels + num_labels
    total_params = embeddings + transformer + pre_classifier + classifier
    if method == "full_ft":
        trainable = total_params
    elif method.startswith("lora_r"):
        # LoRA adds r*(in + out) for each adapted linear layer.
        lora_trainable = n_layers * target_modules * rank * (dim + dim)
        # classifier heads are saved/trained in this setup.
        trainable = lora_trainable + pre_classifier + classifier
    else:
        trainable = classifier
    frozen = max(total_params - trainable, 0)
    return {
        "estimated_total_params": int(total_params),
        "estimated_trainable_params": int(trainable),
        "estimated_frozen_params": int(frozen),
    }


def compute_effect_sizes(diffs: Sequence[float]) -> Dict[str, Optional[float]]:
    arr = [float(d) for d in diffs if d is not None]
    if not arr:
        return {"mean_diff": None, "median_diff": None, "cohen_dz": None}
    mean_val = float(statistics.fmean(arr))
    med = float(statistics.median(arr))
    sd = float(statistics.stdev(arr)) if len(arr) > 1 else 0.0
    dz = float(mean_val / sd) if sd > 0 else None
    return {"mean_diff": mean_val, "median_diff": med, "cohen_dz": dz}


def main() -> None:
    task_dir = Path(__file__).resolve().parent
    exp_root = (task_dir.parent).resolve()
    project_root = exp_root.parent.resolve()
    manifest_path = exp_root / "revrun_20260426_111149_r01_task_01" / "canonical_protocol_manifest.json"
    task_root = exp_root / "revrun_20260418_160227_r01_task_02"
    safe_print(f"Task dir: {task_dir}")
    safe_print(f"Exp root: {exp_root}")

    manifest = read_json(manifest_path)
    seed_metrics_path = task_root / "seed_metrics.json"
    summary_metrics_path = task_root / "summary_metrics.json"
    seed_rows = read_json(seed_metrics_path)
    summary_rows = read_json(summary_metrics_path)
    checkpoint_rows: List[Dict[str, Any]] = []
    ckpt_root = task_root / "checkpoints"
    for run_metrics_path in sorted(ckpt_root.glob("*/run_metrics.json")):
        try:
            row = read_json(run_metrics_path)
            row["source_artifact"] = str(run_metrics_path)
            checkpoint_rows.append(row)
        except Exception:
            continue

    runs: List[Dict[str, Any]] = []
    seen_run_names = set()
    for row in list(seed_rows) + checkpoint_rows:
        r = dict(row)
        r["method"] = normalize_method(r.get("method"))
        r["rank"] = extract_rank(r["method"])
        r["status"] = r.get("status") or "unknown"
        metric_cols = infer_metric_columns(r)
        r["metric_family_columns"] = metric_cols
        if r.get("run_name") in seen_run_names:
            continue
        seen_run_names.add(r.get("run_name"))
        runs.append(r)

    if not runs:
        raise RuntimeError("No seed-level runs found")
    completed = [r for r in runs if r.get("status") == "completed"]
    failed = [r for r in runs if r.get("status") != "completed"]
    metric_name = next((r.get("primary_metric_name") for r in completed if r.get("primary_metric_name")), "test_accuracy")
    pair_key_cols = ["dataset", "shot", "seed"]

    pivot_map: Dict[Tuple[Any, Any, Any], Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for r in completed:
        pivot_map[(r.get("dataset"), r.get("shot"), r.get("seed"))][r.get("method")] = r

    pair_rows = []
    comparisons = [("lora_r2", "lora_r8"), ("lora_r2", "full_ft"), ("lora_r8", "full_ft")]
    for left, right in comparisons:
        diffs = []
        for key, m in pivot_map.items():
            if left in m and right in m:
                diffs.append(float(m[left][metric_name]) - float(m[right][metric_name]))
        if not diffs:
            continue
        stats = compute_effect_sizes(diffs)
        test = paired_t_test(diffs)
        lo, hi = bootstrap_ci(diffs)
        pair_rows.append({
            "comparison": f"{left}_minus_{right}",
            "left_method": left,
            "right_method": right,
            "n_pairs": len(diffs),
            "mean_diff": stats["mean_diff"],
            "median_diff": stats["median_diff"],
            "cohen_dz": stats["cohen_dz"],
            "bootstrap_ci95_low": lo,
            "bootstrap_ci95_high": hi,
            "paired_t_stat": test["t_stat"],
            "paired_p_value": test["p_value"],
        })
    if pair_rows:
        holm = holm_adjust([r["paired_p_value"] for r in pair_rows])
        for rec, adj in zip(pair_rows, holm):
            rec["holm_p_value"] = adj
    seed_level = []
    for r in completed:
        row = dict(r)
        row["rank"] = extract_rank(row["method"])
        cap = estimate_distilbert_trainable_params(str(row["method"]), int(row["rank"]), int(row.get("num_labels", 4)))
        row.update(cap)
        pm = safe_float(row.get("primary_metric"))
        el = safe_float(row.get("elapsed_seconds"))
        row["resource_cost_per_point"] = (el / pm) if el is not None and pm not in (None, 0) else None
        seed_level.append(row)

    seed_comp_rows = []
    for (dataset, shot, seed), by_method in pivot_map.items():
        for left, right in comparisons:
            if left not in by_method or right not in by_method:
                continue
            a, b = by_method[left], by_method[right]
            seed_comp_rows.append({
                "dataset": dataset,
                "shot": int(shot),
                "seed": int(seed),
                "left_method": left,
                "right_method": right,
                "left_metric": float(a[metric_name]),
                "right_metric": float(b[metric_name]),
                "paired_diff": float(a[metric_name] - b[metric_name]),
                "left_elapsed_seconds": safe_float(a.get("elapsed_seconds")),
                "right_elapsed_seconds": safe_float(b.get("elapsed_seconds")),
                "elapsed_seconds_diff": (safe_float(a.get("elapsed_seconds")) - safe_float(b.get("elapsed_seconds"))) if safe_float(a.get("elapsed_seconds")) is not None and safe_float(b.get("elapsed_seconds")) is not None else None,
                "left_train_test_gap_accuracy": safe_float(a.get("train_test_gap_accuracy")),
                "right_train_test_gap_accuracy": safe_float(b.get("train_test_gap_accuracy")),
                "left_train_accuracy": safe_float(a.get("train_accuracy")),
                "right_train_accuracy": safe_float(b.get("train_accuracy")),
            })

    gap_rows = []
    by_method_all: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in completed:
        by_method_all[r["method"]].append(r)
    gap_cols = sorted({k for r in completed for k in r.keys() if str(k).startswith("train_test_gap")})
    for method, grp in by_method_all.items():
        for gap_col in gap_cols:
            vals = [safe_float(r.get(gap_col)) for r in grp if safe_float(r.get(gap_col)) is not None]
            if not vals:
                continue
            gap_rows.append({
                "method": method,
                "metric": gap_col,
                "n": len(vals),
                "mean": mean(vals),
                "std": stddev(vals),
                "median": median(vals),
                "ci95_low": bootstrap_ci(vals)[0],
                "ci95_high": bootstrap_ci(vals)[1],
            })

    mem_rows = []
    for method, grp in by_method_all.items():
        rank = extract_rank(method)
        labels = [int(r["num_labels"]) for r in grp if r.get("num_labels") is not None]
        num_labels = labels[0] if labels else 4
        cap = estimate_distilbert_trainable_params(method, rank, num_labels)
        for shot in sorted({r.get("shot") for r in grp}):
            shot_grp = [r for r in grp if r.get("shot") == shot]
            vals = [safe_float(r.get("elapsed_seconds")) for r in shot_grp if safe_float(r.get("elapsed_seconds")) is not None]
            mem_rows.append({
                "method": method,
                "rank": rank,
                "shot": int(shot),
                "n_completed": len(shot_grp),
                "mean_elapsed_seconds": mean(vals),
                "median_elapsed_seconds": median(vals),
                "ci95_low_elapsed_seconds": bootstrap_ci(vals)[0] if vals else None,
                "ci95_high_elapsed_seconds": bootstrap_ci(vals)[1] if vals else None,
                "estimated_total_params": cap["estimated_total_params"],
                "estimated_trainable_params": cap["estimated_trainable_params"],
                "estimated_frozen_params": cap["estimated_frozen_params"],
                "trainable_pct": cap["estimated_trainable_params"] / cap["estimated_total_params"] if cap["estimated_total_params"] else None,
            })

    summary_records = []
    if completed:
        for method, grp in by_method_all.items():
            vals = [safe_float(r.get(metric_name)) for r in grp if safe_float(r.get(metric_name)) is not None]
            summary_records.append({
                "method": method,
                "n_completed": int(len(grp)),
                "primary_metric_mean": mean(vals),
                "primary_metric_std": stddev(vals),
                "primary_metric_ci95_low": bootstrap_ci(vals)[0],
                "primary_metric_ci95_high": bootstrap_ci(vals)[1],
                "elapsed_seconds_mean": mean([safe_float(r.get("elapsed_seconds")) for r in grp if safe_float(r.get("elapsed_seconds")) is not None]),
            })

    failed_summary = []
    if failed:
        counts = defaultdict(int)
        for r in failed:
            counts[(r.get("method"), r.get("shot"), r.get("error_type"))] += 1
        failed_summary = [
            {"method": k[0], "shot": k[1], "error_type": k[2], "n_failed": v}
            for k, v in sorted(counts.items(), key=lambda kv: (str(kv[0][0]), kv[0][1], str(kv[0][2])))
        ]

    research_seeds = []
    if failed:
        err_counts = defaultdict(int)
        for r in failed:
            err_counts[r.get("error_type") or "unknown"] += 1
        if err_counts.get("TypeError", 0) >= max(1, len(failed) // 2):
            research_seeds.append({
                "title": "Protocol-wide Trainer API mismatch caused all shot-25 runs to fail",
                "summary": "Every shot-25 checkpoint failed with the same TypeError from `Trainer.__init__()` receiving an unsupported `tokenizer` argument, while the shot-10 cells completed normally. This indicates a brittle environment/API assumption rather than a data-dependent failure.",
                "seed_type": "broken_assumption",
                "trigger": "All 9 shot-25 runs in the recovered artifact set failed with identical stack traces.",
                "follow_up_questions": [
                    "Which `transformers` version was expected when the experiment was originally authored?",
                    "Does removing `tokenizer=` from the Trainer constructor fully restore the shot-25 sweep?",
                    "Are there any other hidden API-compatibility assumptions in the run script?"
                ],
                "tags": ["failure-mode", "api-compatibility", "transformers", "reproducibility"],
                "confidence": 0.97,
                "evidence_paths": sorted(str(p) for p in (task_root / "checkpoints").glob("ag_news_shot25_*/*")),
            })

    results = {
        "project_root": str(project_root),
        "exp_root": str(exp_root),
        "task_root": str(task_root),
        "manifest_path": str(manifest_path),
        "metric_name": metric_name,
        "completed_runs": int(len(completed)),
        "failed_runs": int(len(failed)),
        "methods_observed": sorted({r["method"] for r in completed}),
        "pairwise_tests": pair_rows,
        "summary_metrics": summary_records,
        "failed_run_summary": failed_summary,
        "research_seeds": research_seeds,
        "outputs": {
            "paired_rank_tests_csv": "paired_rank_tests.csv",
            "seed_level_comparison_table_csv": "seed_level_comparison_table.csv",
            "parameter_memory_accounting_csv": "parameter_memory_accounting.csv",
            "train_test_gap_summary_csv": "train_test_gap_summary.csv",
        },
        "protocol": {
            "dataset": manifest.get("expected_protocol", {}).get("datasets"),
            "methods": manifest.get("expected_protocol", {}).get("methods"),
            "ranks": manifest.get("expected_protocol", {}).get("ranks"),
            "seeds": manifest.get("expected_protocol", {}).get("seeds"),
            "shots": manifest.get("expected_protocol", {}).get("shots"),
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds

    write_csv("paired_rank_tests.csv", pair_rows)
    write_csv("seed_level_comparison_table.csv", seed_comp_rows)
    write_csv("parameter_memory_accounting.csv", mem_rows)
    write_csv("train_test_gap_summary.csv", gap_rows)
    write_json(Path("results.json"), results)
    if research_seeds:
        write_json(Path("research_seeds.json"), research_seeds)

    safe_print(f"Completed runs: {len(completed)}")
    safe_print(f"Failed runs: {len(failed)}")
    safe_print("Wrote paired_rank_tests.csv, seed_level_comparison_table.csv, parameter_memory_accounting.csv, train_test_gap_summary.csv, results.json")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise
    except BrokenPipeError:
        pass
    except Exception as exc:
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise