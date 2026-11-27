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
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parents[1]
TASK_01 = PROJECT_ROOT / "exp" / "revrun_20260426_114622_r01_task_01"
TASK_02 = PROJECT_ROOT / "exp" / "task_02"
TASK_03 = PROJECT_ROOT / "exp" / "task_03"
TASK_05 = PROJECT_ROOT / "exp" / "task_05"
TASK_06 = PROJECT_ROOT / "exp" / "task_06"
TASK_08 = PROJECT_ROOT / "exp" / "task_08"

LABELS = ["continue", "minimal_repair", "stop"]


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def json_load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def to_float(x: Any, default: float = float("nan")) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except Exception:
        return default


def pick_existing(paths: list[Path]) -> Path | None:
    for p in paths:
        if p.exists():
            return p
    return None


def discover_artifact_dir() -> Path:
    candidates = [TASK_01, PROJECT_ROOT / "exp" / "revrun_20260426_114622_r01_task_01", ROOT.parent / "revrun_20260426_114622_r01_task_01"]
    for c in candidates:
        if (c / "audit_traces.csv").exists():
            return c
    matches = list(PROJECT_ROOT.rglob("audit_traces.csv"))
    if matches:
        return matches[0].parent
    raise FileNotFoundError("Could not locate audit_traces.csv")


def load_schema_artifacts() -> tuple[list[dict[str, str]], dict[str, Any], dict[str, Any]]:
    artifact_dir = discover_artifact_dir()
    audit_rows = read_csv_rows(artifact_dir / "audit_traces.csv")
    leakage = json_load(artifact_dir / "feature_leakage_map.json")
    label_protocol = json_load(artifact_dir / "label_protocol.json")
    return audit_rows, leakage, label_protocol


def normalize_label(x: str) -> str:
    x = (x or "").strip()
    if x not in LABELS:
        return x
    return x


def project_macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    if not y_true:
        return float("nan")
    labels = sorted(set(LABELS) | set(y_true) | set(y_pred))
    scores = []
    for label in labels:
        tp = sum(1 for a, b in zip(y_true, y_pred) if a == label and b == label)
        fp = sum(1 for a, b in zip(y_true, y_pred) if a != label and b == label)
        fn = sum(1 for a, b in zip(y_true, y_pred) if a == label and b != label)
        denom = 2 * tp + fp + fn
        scores.append(0.0 if denom == 0 else (2 * tp) / denom)
    return float(sum(scores) / len(scores))


def utility_score(y_true: list[str], y_pred: list[str], miss_cost: float, save_reward: float = 1.0, repair_cost: float | None = None, stop_cost: float | None = None) -> float:
    if repair_cost is None:
        repair_cost = miss_cost / 2.0
    if stop_cost is None:
        stop_cost = 1.0
    total = 0.0
    for gold, pred in zip(y_true, y_pred):
        if gold == "stop":
            if pred == "stop":
                total += save_reward
            else:
                total -= miss_cost
        elif gold == "minimal_repair":
            if pred == "minimal_repair":
                total += 0.0
            elif pred == "continue":
                total -= repair_cost
            else:
                total -= stop_cost
        elif gold == "continue":
            if pred == "continue":
                total += 0.0
            elif pred == "minimal_repair":
                total -= repair_cost
            else:
                total -= stop_cost
        else:
            total += 0.0
    return total


def bootstrap_ci(values: list[float], n_boot: int = 2000, seed: int = 13, alpha: float = 0.05) -> dict[str, float]:
    arr = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not arr:
        return {"mean": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "std": float("nan")}
    rng = random.Random(seed)
    boot = []
    n = len(arr)
    for _ in range(n_boot):
        sample = [arr[rng.randrange(n)] for _ in range(n)]
        boot.append(float(sum(sample) / len(sample)))
    boot_arr = sorted(boot)
    arr_mean = float(sum(arr) / len(arr))
    arr_std = float(pstdev(arr)) if len(arr) > 1 else 0.0
    return {
        "mean": arr_mean,
        "ci_low": float(boot_arr[int((alpha / 2.0) * (len(boot_arr) - 1))]),
        "ci_high": float(boot_arr[int((1.0 - alpha / 2.0) * (len(boot_arr) - 1))]),
        "std": arr_std,
    }


def summarize_by_project(rows: list[dict[str, str]], label_col: str = "gold", pred_col: str = "pred") -> dict[str, Any]:
    by_project: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_project[row["project"]].append(row)
    project_rows = []
    for project, pr_rows in sorted(by_project.items()):
        y_true = [normalize_label(r[label_col]) for r in pr_rows]
        y_pred = [normalize_label(r[pred_col]) for r in pr_rows]
        acc = sum(a == b for a, b in zip(y_true, y_pred)) / max(1, len(y_true))
        macro = project_macro_f1(y_true, y_pred)
        project_rows.append({"project": project, "n": len(y_true), "accuracy": acc, "macro_f1": macro})
    return {"projects": project_rows, "by_project": by_project}


def resolve_prediction_artifacts() -> list[dict[str, Any]]:
    artifacts: list[dict[str, Any]] = []

    task02 = TASK_02 / "baseline_predictions.csv"
    if task02.exists():
        rows = read_csv_rows(task02)
        for baseline_col in [c for c in rows[0].keys() if c.startswith("baseline_")]:
            for row in rows:
                artifacts.append({
                    "source": "task_02",
                    "regime": "baseline_heuristic",
                    "variant": baseline_col.replace("baseline_", ""),
                    "model": baseline_col.replace("baseline_", ""),
                    "feature_set": "unknown",
                    "project": row["project"],
                    "review_path": row["review_path"],
                    "gold": row["triage_label"],
                    "pred": row[baseline_col],
                    "safe_feature": baseline_col in {"baseline_continue_all", "baseline_score_threshold", "baseline_blocker_rule"},
                    "leakage_class": "heuristic",
                })

    task03 = TASK_03 / "model_predictions.csv"
    if task03.exists():
        rows = read_csv_rows(task03)
        for row in rows:
            artifacts.append({
                "source": "task_03",
                "regime": "learned_model",
                "variant": row["model"],
                "model": row["model"],
                "feature_set": row.get("feature_set", ""),
                "project": row["project"],
                "review_path": row["review_path"],
                "gold": row["gold"],
                "pred": row["pred"],
                "safe_feature": row.get("feature_set") in {"score_only", "progress_only", "score_progress"},
                "leakage_class": "posthoc" if row.get("feature_set") == "overall" else "safe_or_mixed",
            })

    task05 = TASK_05 / "all_policy_predictions.csv"
    if task05.exists():
        rows = read_csv_rows(task05)
        for row in rows:
            artifacts.append({
                "source": "task_05",
                "regime": "policy",
                "variant": row["policy"],
                "model": row["policy"],
                "feature_set": row["policy"],
                "project": row["project"],
                "review_path": row["review_path"],
                "gold": row["gold"],
                "pred": row["pred"],
                "safe_feature": row["policy"] in {"continue_all", "score_threshold", "blocker_rule", "score_only_logreg", "score_progress_logreg", "majority_train"},
                "leakage_class": "mixed",
            })

    task06 = TASK_06 / "leakage_ablation_predictions.csv"
    if task06.exists():
        rows = read_csv_rows(task06)
        for row in rows:
            artifacts.append({
                "source": "task_06",
                "regime": row["regime"],
                "variant": row["model"],
                "model": row["model"],
                "feature_set": row["regime"],
                "project": row["project"],
                "review_path": row["review_path"],
                "gold": row["gold"],
                "pred": row["pred"],
                "safe_feature": row["regime"] == "safe",
                "leakage_class": row["regime"],
            })

    task08 = TASK_08 / "progression_ablation_predictions.csv"
    if task08.exists():
        rows = read_csv_rows(task08)
        for row in rows:
            feature_set = row["feature_set"]
            artifacts.append({
                "source": "task_08",
                "regime": "feature_ablation",
                "variant": feature_set,
                "model": feature_set,
                "feature_set": feature_set,
                "project": row["project"],
                "review_path": row["review_path"],
                "gold": row["gold"],
                "pred": row["pred"],
                "safe_feature": feature_set in {"score_only", "progress_only", "score_progress"},
                "leakage_class": "safe" if feature_set in {"score_only", "progress_only", "score_progress"} else "leaky",
            })

    return artifacts


def assemble_rows(artifacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dedup: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in artifacts:
        key = (row["source"], row["variant"], row["project"], row["review_path"])
        dedup[key] = row
    return list(dedup.values())


def compute_fold_results(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["source"], row["variant"])].append(row)
    for (source, variant), group in sorted(grouped.items()):
        by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in group:
            by_project[row["project"]].append(row)
        for project, pr_rows in sorted(by_project.items()):
            y_true = [normalize_label(r["gold"]) for r in pr_rows]
            y_pred = [normalize_label(r["pred"]) for r in pr_rows]
            results.append({
                "source": source,
                "variant": variant,
                "project": project,
                "n": len(pr_rows),
                "accuracy": sum(a == b for a, b in zip(y_true, y_pred)) / max(1, len(pr_rows)),
                "macro_f1": project_macro_f1(y_true, y_pred),
            })
    return results


def summarize_baselines(rows: list[dict[str, Any]], fold_results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    by_variant: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_variant[(row["source"], row["variant"])].append(row)
    fold_by_variant: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in fold_results:
        fold_by_variant[(row["source"], row["variant"])].append(row)

    summaries = []
    summary_map: dict[str, dict[str, Any]] = {}
    utility_schemes = [("miss1_save1", 1.0), ("miss2_save1", 2.0), ("miss3_save1", 3.0)]
    for (source, variant), group in sorted(by_variant.items()):
        y_true = [normalize_label(r["gold"]) for r in group]
        y_pred = [normalize_label(r["pred"]) for r in group]
        project_metrics = summarize_by_project(group)["projects"]
        macro_values = [r["macro_f1"] for r in project_metrics]
        acc_values = [r["accuracy"] for r in project_metrics]
        summary = {
            "source": source,
            "variant": variant,
            "n_rows": len(group),
            "n_projects": len(project_metrics),
            "macro_f1_mean": float(mean(macro_values)) if macro_values else float("nan"),
            "macro_f1_std": float(pstdev(macro_values)) if len(macro_values) > 1 else 0.0,
            "accuracy_mean": float(mean(acc_values)) if acc_values else float("nan"),
            "safe_feature": int(all(r["safe_feature"] for r in group)),
            "leakage_class": group[0].get("leakage_class", ""),
        }
        for utility_name, miss_cost in utility_schemes:
            utilities = []
            for project in sorted({r["project"] for r in group}):
                pr_rows = [r for r in group if r["project"] == project]
                utilities.append(utility_score([normalize_label(r["gold"]) for r in pr_rows], [normalize_label(r["pred"]) for r in pr_rows], miss_cost=miss_cost))
            ci = bootstrap_ci(utilities)
            summary[f"utility_{utility_name}_mean"] = ci["mean"]
            summary[f"utility_{utility_name}_ci_low"] = ci["ci_low"]
            summary[f"utility_{utility_name}_ci_high"] = ci["ci_high"]
        summaries.append(summary)
        summary_map[f"{source}::{variant}"] = summary
    return summaries, summary_map


def build_utility_grid(rows: list[dict[str, Any]], fold_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grid = []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["source"], row["variant"])].append(row)
    cost_schemes = [
        ("miss1_save1", 1.0, 1.0),
        ("miss2_save1", 2.0, 1.0),
        ("miss3_save1", 3.0, 1.0),
    ]
    for (source, variant), group in sorted(grouped.items()):
        projects = sorted({r["project"] for r in group})
        for scheme_name, miss_cost, save_reward in cost_schemes:
            per_project = []
            for project in projects:
                pr_rows = [r for r in group if r["project"] == project]
                y_true = [normalize_label(r["gold"]) for r in pr_rows]
                y_pred = [normalize_label(r["pred"]) for r in pr_rows]
                per_project.append(utility_score(y_true, y_pred, miss_cost=miss_cost, save_reward=save_reward))
            ci = bootstrap_ci(per_project)
            grid.append({
                "source": source,
                "variant": variant,
                "cost_scheme": scheme_name,
                "miss_cost": miss_cost,
                "save_reward": save_reward,
                "utility_mean": ci["mean"],
                "utility_ci_low": ci["ci_low"],
                "utility_ci_high": ci["ci_high"],
                "utility_std": ci["std"],
            })
    return grid


def detect_surprising_results(summary_rows: list[dict[str, Any]], utility_grid: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seeds = []
    by_source_variant = {(r["source"], r["variant"]): r for r in summary_rows}
    safe_best = max((r for r in summary_rows if r["safe_feature"]), key=lambda x: x.get("macro_f1_mean", float("-inf")), default=None)
    leaky_best = max((r for r in summary_rows if not r["safe_feature"]), key=lambda x: x.get("macro_f1_mean", float("-inf")), default=None)
    if safe_best and leaky_best and safe_best["macro_f1_mean"] > leaky_best["macro_f1_mean"] + 0.05:
        seeds.append({
            "title": "Safe-feature policy outperforms leaky variants on macro-F1",
            "summary": f"The best safe-feature result ({safe_best['source']}::{safe_best['variant']}) exceeds the best leaky/post-hoc result by more than 0.05 macro-F1.",
            "seed_type": "counterintuitive_robustness",
            "trigger": "safe_feature_beats_leaky",
            "follow_up_questions": [
                "Is the apparent leakage lift actually coming from a distribution shift across projects rather than from future information?",
                "Do the leaky features overfit the project mix and fail on held-out projects?",
            ],
            "tags": ["leakage", "robustness", "lopo"],
            "confidence": 0.61,
            "evidence_paths": ["baseline_audit_results.csv", "fold_level_results.csv", "utility_sensitivity_grid.csv"],
        })
    best_by_cost = defaultdict(list)
    for row in utility_grid:
        best_by_cost[row["cost_scheme"]].append(row)
    for scheme, rows in best_by_cost.items():
        if not rows:
            continue
        ranked = sorted(rows, key=lambda r: r["utility_mean"], reverse=True)
        top = ranked[0]
        if any(r["variant"] in {"majority_train", "continue_all"} for r in ranked[:2]):
            seeds.append({
                "title": f"Trivial baseline remains competitive under {scheme}",
                "summary": f"A trivial policy remains near the top under {scheme}, which suggests the utility objective may be dominated by class imbalance or reward calibration.",
                "seed_type": "objective_misalignment",
                "trigger": "trivial_baseline_competitive",
                "follow_up_questions": [
                    "Would a calibrated expected-utility threshold using project-level prevalence change the ranking?",
                    "Should utility penalize false stops more strongly than false continues?",
                ],
                "tags": ["utility", "baseline", "imbalance"],
                "confidence": 0.57,
                "evidence_paths": ["utility_sensitivity_grid.csv", "baseline_audit_results.csv"],
            })
            break
    return seeds


def main() -> int:
    safe_print("Loading artifacts")
    audit_rows, leakage_map, label_protocol = load_schema_artifacts()
    artifacts = assemble_rows(resolve_prediction_artifacts())
    if not artifacts:
        raise FileNotFoundError("No prediction artifacts found under exp/task_* directories")
    safe_print(f"Loaded {len(artifacts)} prediction rows across {len({r['project'] for r in artifacts})} projects")

    fold_results = compute_fold_results(artifacts)
    summary_rows, summary_map = summarize_baselines(artifacts, fold_results)
    utility_grid = build_utility_grid(artifacts, fold_results)
    seeds = detect_surprising_results(summary_rows, utility_grid)

    baseline_path = ROOT / "baseline_audit_results.csv"
    fold_path = ROOT / "fold_level_results.csv"
    utility_path = ROOT / "utility_sensitivity_grid.csv"
    interval_path = ROOT / "bootstrap_interval_summary.json"
    results_path = ROOT / "results.json"

    write_csv(baseline_path, summary_rows, [
        "source", "variant", "n_rows", "n_projects", "macro_f1_mean", "macro_f1_std", "accuracy_mean", "safe_feature", "leakage_class",
        "utility_miss1_save1_mean", "utility_miss1_save1_ci_low", "utility_miss1_save1_ci_high",
        "utility_miss2_save1_mean", "utility_miss2_save1_ci_low", "utility_miss2_save1_ci_high",
        "utility_miss3_save1_mean", "utility_miss3_save1_ci_low", "utility_miss3_save1_ci_high",
    ])
    write_csv(fold_path, fold_results, ["source", "variant", "project", "n", "accuracy", "macro_f1"])
    write_csv(utility_path, utility_grid, ["source", "variant", "cost_scheme", "miss_cost", "save_reward", "utility_mean", "utility_ci_low", "utility_ci_high", "utility_std"])

    interval_summary = {
        "n_projects": len({r["project"] for r in artifacts}),
        "n_rows": len(artifacts),
        "leakage_map_counts": leakage_map.get("counts", {}),
        "label_names": list(label_protocol.get("labels", {}).keys()) if isinstance(label_protocol.get("labels"), dict) else LABELS,
        "baseline_summaries": summary_rows,
        "utility_grid_summary": utility_grid,
        "safe_feature_variants": sorted({f"{r['source']}::{r['variant']}" for r in artifacts if r.get("safe_feature")}),
        "leaky_or_posthoc_variants": sorted({f"{r['source']}::{r['variant']}" for r in artifacts if not r.get("safe_feature")}),
    }
    interval_path.write_text(json.dumps(interval_summary, indent=2, sort_keys=True), encoding="utf-8")

    best_by_macro = max(summary_rows, key=lambda r: r.get("macro_f1_mean", float("-inf")))
    best_by_utility = max(utility_grid, key=lambda r: r.get("utility_mean", float("-inf")))
    results = {
        "best_macro_f1": best_by_macro.get("macro_f1_mean"),
        "best_macro_f1_variant": f"{best_by_macro['source']}::{best_by_macro['variant']}",
        "best_utility": best_by_utility.get("utility_mean"),
        "best_utility_variant": f"{best_by_utility['source']}::{best_by_utility['variant']}::{best_by_utility['cost_scheme']}",
        "n_artifact_rows": len(artifacts),
        "n_projects": len({r["project"] for r in artifacts}),
        "safe_feature_variants": sorted({f"{r['source']}::{r['variant']}" for r in artifacts if r.get("safe_feature")}),
        "leaky_or_posthoc_variants": sorted({f"{r['source']}::{r['variant']}" for r in artifacts if not r.get("safe_feature")}),
    }
    if seeds:
        results["research_seeds"] = seeds
        seed_path = ROOT / ("research_seeds.json" if len(seeds) > 1 else "research_seed.json")
        seed_path.write_text(json.dumps(seeds if len(seeds) > 1 else seeds[0], indent=2, sort_keys=True), encoding="utf-8")

    results_path.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    safe_print(f"Wrote {baseline_path.name}, {fold_path.name}, {utility_path.name}, {interval_path.name}, results.json")
    if seeds:
        safe_print(f"Captured {len(seeds)} research seed(s)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        try:
            sys.stdout.close()
        finally:
            raise SystemExit(0)
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise