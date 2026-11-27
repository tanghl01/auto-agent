#!/usr/bin/env python3
from __future__ import annotations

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

import csv
import json
import math
import os
import random
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


_PRINT_ENABLED = True


def safe_print(*args, **kwargs) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def repo_root() -> Path:
    return Path(__file__).resolve().parent


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def normalize_text(value: object) -> str:
    if value is None:
        return ""
    try:
        if isinstance(value, float) and math.isnan(value):
            return ""
    except Exception:
        pass
    return " ".join(str(value).replace("\n", " ").split()).strip()


def normalize_label(value: object) -> str:
    text = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "support": "supported",
        "supported": "supported",
        "partial": "partial",
        "partially_supported": "partial",
        "unsupported": "unsupported",
        "not_supported": "unsupported",
        "fabricated": "fabricated",
        "hallucinated": "fabricated",
        "abstained": "abstained",
        "abstain": "abstained",
        "missing": "abstained",
        "none": "abstained",
        "": "abstained",
    }
    return aliases.get(text, text)


def as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    text = normalize_text(value).lower()
    return text in {"1", "true", "t", "yes", "y"}


def safe_float(value: object, default: float = float("nan")) -> float:
    try:
        out = float(value)
    except Exception:
        return default
    return out if math.isfinite(out) else default


def read_csv_rows(path: Path) -> list[dict[str, object]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def json_dump(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def discover_files(root: Path) -> dict[str, Path]:
    wanted = {
        "task01_snapshot": None,
        "task01_manifest": None,
        "slot_results": None,
        "baseline_predictions": None,
        "combined_predictions": None,
        "candidate_pool_scored": None,
    }
    candidates = list(root.rglob("cleaned_evaluation_snapshot.json")) + list(root.rglob("artifact_manifest.json"))
    for p in candidates:
        name = p.name
        if name == "cleaned_evaluation_snapshot.json" and wanted["task01_snapshot"] is None:
            wanted["task01_snapshot"] = p
        elif name == "artifact_manifest.json" and wanted["task01_manifest"] is None:
            wanted["task01_manifest"] = p
    for p in root.rglob("*.csv"):
        stem = p.name
        if stem == "all_methods_slot_results.csv" and wanted["slot_results"] is None:
            wanted["slot_results"] = p
        elif stem == "baseline_predictions.csv" and wanted["baseline_predictions"] is None:
            wanted["baseline_predictions"] = p
        elif stem == "combined_predictions_under_stress.csv" and wanted["combined_predictions"] is None:
            wanted["combined_predictions"] = p
        elif stem == "candidate_pool_scored.csv" and wanted["candidate_pool_scored"] is None:
            wanted["candidate_pool_scored"] = p
    return {k: v for k, v in wanted.items() if v is not None}


def detect_columns(rows: list[dict[str, object]]) -> set[str]:
    cols: set[str] = set()
    for row in rows:
        cols.update(row.keys())
    return cols


def first_present(columns: set[str], names: list[str]) -> str | None:
    for name in names:
        if name in columns:
            return name
    return None


def prompt_aggregate(rows: list[dict[str, object]], label_col: str = "label") -> dict[str, dict[str, float]]:
    by_prompt: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        by_prompt[normalize_text(row.get("prompt_id"))].append(row)
    out: dict[str, dict[str, float]] = {}
    for prompt_id, items in by_prompt.items():
        total = len(items)
        labels = [normalize_label(item.get(label_col)) for item in items]
        counts = Counter(labels)
        supported = counts.get("supported", 0)
        partial = counts.get("partial", 0)
        unsupported = counts.get("unsupported", 0)
        fabricated = counts.get("fabricated", 0)
        abstained = counts.get("abstained", 0)
        emitted = total - abstained
        supported_or_partial = supported + partial
        unsupported_real = partial + unsupported
        strict_support = supported / total if total else float("nan")
        support_rate = supported_or_partial / total if total else float("nan")
        fabrication_rate = fabricated / total if total else float("nan")
        coverage = emitted / total if total else float("nan")
        conditional_accuracy = supported_or_partial / emitted if emitted else float("nan")
        out[prompt_id] = {
            "total_slots": float(total),
            "supported_count": float(supported),
            "partial_count": float(partial),
            "unsupported_count": float(unsupported),
            "unsupported_real_count": float(unsupported_real),
            "fabricated_count": float(fabricated),
            "abstained_count": float(abstained),
            "emitted_count": float(emitted),
            "strict_support_rate": strict_support,
            "support_rate": support_rate,
            "fabrication_rate": fabrication_rate,
            "coverage": coverage,
            "conditional_accuracy_given_emitted": conditional_accuracy,
        }
    return out


def summarize_prompt_table(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    by_group: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        by_group[(normalize_text(row.get("condition")), normalize_text(row.get("regime")))].append(row)
    summaries = []
    for (condition, regime), items in sorted(by_group.items()):
        prompt_stats = prompt_aggregate(items)
        metrics = {k: [] for k in ["strict_support_rate", "support_rate", "fabrication_rate", "coverage", "conditional_accuracy_given_emitted"]}
        counts = Counter()
        for ps in prompt_stats.values():
            for k in metrics:
                v = ps[k]
                if not math.isnan(v):
                    metrics[k].append(v)
            counts.update(
                {
                    "supported_count": int(ps["supported_count"]),
                    "partial_count": int(ps["partial_count"]),
                    "unsupported_count": int(ps["unsupported_count"]),
                    "fabricated_count": int(ps["fabricated_count"]),
                    "abstained_count": int(ps["abstained_count"]),
                    "emitted_count": int(ps["emitted_count"]),
                    "total_slots": int(ps["total_slots"]),
                }
            )
        summary = {
            "condition": condition,
            "regime": regime,
            "num_prompts": len(prompt_stats),
            "display_regime": items[0].get("display_regime", regime) if items else regime,
            "sample_unit": "prompt",
            "slot_count": counts["total_slots"],
            **counts,
        }
        for key, vals in metrics.items():
            arr = np.asarray(vals, dtype=float)
            summary[f"{key}_mean"] = float(np.mean(arr)) if len(arr) else float("nan")
            summary[f"{key}_sd"] = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        summaries.append(summary)
    return summaries


def bootstrap_diff(prompt_rows_a: list[dict[str, object]], prompt_rows_b: list[dict[str, object]], metric: str, n_boot: int = 4000, seed: int = 42) -> dict[str, object]:
    pa = prompt_aggregate(prompt_rows_a)
    pb = prompt_aggregate(prompt_rows_b)
    common = sorted(set(pa) & set(pb))
    if not common:
        return {"metric": metric, "n_pairs": 0}
    a = np.asarray([pa[k][metric] for k in common], dtype=float)
    b = np.asarray([pb[k][metric] for k in common], dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    a = a[mask]
    b = b[mask]
    n = len(a)
    if n == 0:
        return {"metric": metric, "n_pairs": 0}
    diff = a - b
    rng = np.random.default_rng(seed)
    boot = np.empty(n_boot, dtype=float)
    idx = np.arange(n)
    for i in range(n_boot):
        sample = rng.choice(idx, size=n, replace=True)
        boot[i] = float(np.mean(diff[sample]))
    ci_low, ci_high = np.quantile(boot, [0.025, 0.975]).tolist()
    p = float(2 * min(np.mean(boot <= 0), np.mean(boot >= 0)))
    return {
        "metric": metric,
        "n_pairs": n,
        "mean_diff": float(np.mean(diff)),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": min(1.0, p),
        "boot_mean": float(np.mean(boot)),
        "boot_sd": float(np.std(boot, ddof=1)) if n_boot > 1 else 0.0,
    }


def score_sweep(rows: list[dict[str, object]], score_cols: list[str]) -> list[dict[str, object]]:
    if not rows or not score_cols:
        return []
    label_values = [normalize_label(r.get("label")) for r in rows]
    y = np.array([1 if lab == "supported" else 0 for lab in label_values], dtype=float)
    y_fab = np.array([1 if lab == "fabricated" else 0 for lab in label_values], dtype=float)
    out = []
    thresholds = np.linspace(0.1, 0.9, 9)
    lambdas = np.linspace(0.0, 1.0, 6)
    col_arrays = {}
    for col in score_cols:
        vals = np.array([safe_float(r.get(col), np.nan) for r in rows], dtype=float)
        finite = np.isfinite(vals)
        if finite.any():
            lo, hi = np.nanpercentile(vals[finite], [5, 95])
            scale = hi - lo if hi > lo else 1.0
            col_arrays[col] = np.clip((vals - lo) / scale, 0.0, 1.0)
    if not col_arrays:
        return []
    cols = list(col_arrays)
    for lam in lambdas:
        base = np.zeros(len(rows), dtype=float)
        for i, col in enumerate(cols):
            weight = lam if i == 0 else (1 - lam) / max(1, len(cols) - 1)
            base = base + weight * col_arrays[col]
        for thr in thresholds:
            pred = (base >= thr).astype(float)
            supported_acc = float(np.mean(pred == y)) if len(y) else float("nan")
            fab_fpr = float(np.mean((pred == 1) & (y_fab == 0))) if len(y) else float("nan")
            out.append(
                {
                    "lambda": float(lam),
                    "threshold": float(thr),
                    "support_accuracy": supported_acc,
                    "fabrication_false_positive_rate": fab_fpr,
                    "coverage_proxy": float(np.mean(pred)),
                }
            )
    return out


def main() -> int:
    try:
        root = repo_root()
        proj = project_root()
        safe_print(f"Project root: {proj}")
        files = discover_files(proj)
        if "combined_predictions" not in files:
            raise FileNotFoundError("Could not find combined_predictions_under_stress.csv under the project root.")
        combined_path = files["combined_predictions"]
        baseline_path = files.get("baseline_predictions")
        candidate_path = files.get("candidate_pool_scored")
        task01_snapshot_path = files.get("task01_snapshot")

        combined_rows = read_csv_rows(combined_path)
        baseline_rows = read_csv_rows(baseline_path) if baseline_path else []
        candidate_rows = read_csv_rows(candidate_path) if candidate_path else []
        combined_cols = detect_columns(combined_rows)
        baseline_cols = detect_columns(baseline_rows) if baseline_rows else set()
        candidate_cols = detect_columns(candidate_rows) if candidate_rows else set()
        safe_print(f"Loaded {len(combined_rows)} combined rows from {combined_path.name}")
        if baseline_rows:
            safe_print(f"Loaded {len(baseline_rows)} baseline rows from {baseline_path.name}")

        label_col = first_present(combined_cols, ["label", "final_label", "verdict"]) or "label"
        if label_col not in combined_cols:
            raise KeyError("No usable label column found in combined predictions.")

        # Derive regime tables dynamically.
        prompt_table = summarize_prompt_table(combined_rows)

        # Keep row-level regime partitions for paired tests.
        by_regime: dict[str, list[dict[str, object]]] = defaultdict(list)
        by_condition: dict[str, list[dict[str, object]]] = defaultdict(list)
        for row in combined_rows:
            by_regime[normalize_text(row.get("regime"))].append(row)
            by_condition[normalize_text(row.get("condition"))].append(row)

        # Prefer the requested comparison set, but fall back cleanly if a regime is absent.
        preferred = ["evidence_aware", "rerank_enforced", "retrieval_only"]
        available = [r for r in preferred if r in by_regime]
        if len(available) < 2:
            available = sorted(by_regime)
        if len(available) < 2:
            raise ValueError("Need at least two regimes for pairwise evaluation.")

        pairwise = []
        metrics = ["strict_support_rate", "support_rate", "fabrication_rate", "coverage", "conditional_accuracy_given_emitted"]
        if "evidence_aware" in by_regime and "retrieval_only" in by_regime:
            for metric in metrics:
                pairwise.append({"comparison": "evidence_aware_vs_retrieval_only", **bootstrap_diff(by_regime["evidence_aware"], by_regime["retrieval_only"], metric)})
        if "evidence_aware" in by_regime and "rerank_enforced" in by_regime:
            for metric in metrics:
                pairwise.append({"comparison": "evidence_aware_vs_rerank_enforced", **bootstrap_diff(by_regime["evidence_aware"], by_regime["rerank_enforced"], metric)})
        if "rerank_enforced" in by_regime and "retrieval_only" in by_regime:
            for metric in metrics:
                pairwise.append({"comparison": "rerank_enforced_vs_retrieval_only", **bootstrap_diff(by_regime["rerank_enforced"], by_regime["retrieval_only"], metric)})

        # Confusion breakdowns by regime.
        confusion_rows = []
        for regime, items in sorted(by_regime.items()):
            counts = Counter(normalize_label(r.get(label_col)) for r in items)
            total = sum(counts.values()) or 1
            confusion_rows.append(
                {
                    "regime": regime,
                    "display_regime": items[0].get("display_regime", regime),
                    "supported": counts.get("supported", 0),
                    "unsupported_real": counts.get("partial", 0) + counts.get("unsupported", 0),
                    "fabricated": counts.get("fabricated", 0),
                    "abstained": counts.get("abstained", 0),
                    "supported_share": counts.get("supported", 0) / total,
                    "unsupported_real_share": (counts.get("partial", 0) + counts.get("unsupported", 0)) / total,
                    "fabricated_share": counts.get("fabricated", 0) / total,
                    "abstained_share": counts.get("abstained", 0) / total,
                }
            )

        # Sensitivity sweep from whichever score-like columns exist.
        score_cols = [c for c in ["evidence_score", "rank_score", "support_signal", "label_signal", "tfidf_similarity", "score", "score_margin"] if c in combined_cols or c in baseline_cols or c in candidate_cols]
        sensitivity_rows = score_sweep(combined_rows, [c for c in score_cols if c in combined_cols])

        # Prepare result tables.
        table_path = root / "per_regime_metrics.csv"
        pairwise_path = root / "pairwise_bootstrap_summary.csv"
        confusion_path = root / "confusion_breakdown.csv"
        sensitivity_path = root / "lambda_threshold_sensitivity.csv"
        write_csv(
            table_path,
            prompt_table,
            [
                "condition",
                "regime",
                "display_regime",
                "num_prompts",
                "sample_unit",
                "slot_count",
                "supported_count",
                "partial_count",
                "unsupported_count",
                "unsupported_real_count",
                "fabricated_count",
                "abstained_count",
                "emitted_count",
                "strict_support_rate_mean",
                "support_rate_mean",
                "fabrication_rate_mean",
                "coverage_mean",
                "conditional_accuracy_given_emitted_mean",
            ],
        )
        write_csv(
            pairwise_path,
            pairwise,
            ["comparison", "metric", "n_pairs", "mean_diff", "ci_low", "ci_high", "p_value", "boot_mean", "boot_sd"],
        )
        write_csv(
            confusion_path,
            confusion_rows,
            [
                "regime",
                "display_regime",
                "supported",
                "unsupported_real",
                "fabricated",
                "abstained",
                "supported_share",
                "unsupported_real_share",
                "fabricated_share",
                "abstained_share",
            ],
        )
        if sensitivity_rows:
            write_csv(
                sensitivity_path,
                sensitivity_rows,
                ["lambda", "threshold", "support_accuracy", "fabrication_false_positive_rate", "coverage_proxy"],
            )

        # Core results.
        results = {
            "status": "ok",
            "generated_at_utc": utc_now(),
            "project_root": str(proj),
            "task_directory": str(root),
            "input_files": {k: str(v) for k, v in files.items()},
            "n_combined_rows": len(combined_rows),
            "n_baseline_rows": len(baseline_rows),
            "available_combined_columns": sorted(combined_cols),
            "metric_columns_used": [m for m in metrics],
            "per_regime_metrics_csv": table_path.name,
            "pairwise_bootstrap_summary_csv": pairwise_path.name,
            "confusion_breakdown_csv": confusion_path.name,
            "lambda_threshold_sensitivity_csv": sensitivity_path.name if sensitivity_rows else None,
            "per_regime_metrics": prompt_table,
            "pairwise_bootstrap": pairwise,
            "confusion_breakdown": confusion_rows,
            "lambda_threshold_sensitivity": sensitivity_rows,
        }

        # If a genuinely negative surprise occurs, preserve it. Keep this conservative.
        research_seeds = []
        evo = next((r for r in prompt_table if r["regime"] == "evidence_aware"), None)
        ctrl = next((r for r in prompt_table if r["regime"] == "rerank_enforced"), None)
        if evo and ctrl and float(evo["support_rate_mean"]) + 1e-9 < float(ctrl["support_rate_mean"]) and float(evo["coverage_mean"]) <= float(ctrl["coverage_mean"]):
            research_seeds.append(
                {
                    "title": "Stronger control dominates evidence-aware verification on support",
                    "summary": "The stronger rerank-enforced control matches or exceeds evidence-aware verification on support while retaining comparable coverage, suggesting the evidence-aware stage may not add value under the current prompt set.",
                    "seed_type": "subgroup_reversal",
                    "trigger": "evidence_aware support-rate mean below rerank_enforced support-rate mean in the recomputed prompt-level table",
                    "follow_up_questions": [
                        "Does the advantage persist within each domain and prompt style?",
                        "Is the gap driven by abstention, prompt difficulty, or candidate-pool quality?",
                        "Do calibration/threshold changes remove the reversal?"
                    ],
                    "tags": ["baseline", "control", "reversal", "support"],
                    "confidence": 0.62,
                    "evidence_paths": [str(table_path), str(pairwise_path), str(confusion_path)],
                }
            )
        if research_seeds:
            results["research_seeds"] = research_seeds
            json_dump(root / "research_seeds.json", research_seeds)

        json_dump(root / "results.json", results)
        safe_print("Wrote results.json and supporting tables.")
        return 0
    except BrokenPipeError:
        return 0
    except Exception as exc:
        err = {
            "status": "error",
            "generated_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(limit=20),
        }
        try:
            json_dump(repo_root() / "results.json", err)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())