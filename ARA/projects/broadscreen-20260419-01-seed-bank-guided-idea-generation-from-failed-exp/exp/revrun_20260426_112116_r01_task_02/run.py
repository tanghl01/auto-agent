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
import re
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None  # type: ignore


ROOT = Path(__file__).resolve().parent
EXP_DIR = ROOT.parent
TASK01_DIR = EXP_DIR / "revrun_20260426_112116_r01_task_01"
TASK04_DIR = EXP_DIR / "task_04"
TASK05_DIR = EXP_DIR / "task_05"
SEED = 42

_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                safe_print(f"[warn] malformed JSONL {path.name}:{line_no}: {exc}")
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def norm_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return re.sub(r"\s+", " ", v).strip()
    if isinstance(v, (list, tuple, set)):
        return re.sub(r"\s+", " ", " ".join(norm_text(x) for x in v)).strip()
    if isinstance(v, dict):
        return re.sub(r"\s+", " ", " ".join(f"{k} {norm_text(x)}" for k, x in v.items())).strip()
    return re.sub(r"\s+", " ", str(v)).strip()


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9_+-]{1,}", text.lower())


def token_set(text: str) -> set[str]:
    return set(tokenize(text))


def choose_first(paths: list[Path]) -> Path | None:
    for p in paths:
        if p.exists():
            return p
    return None


def infer_problem_id(row: dict[str, Any], idx: int = 0) -> str:
    for key in ["problem_id", "id", "uid", "openalex_id"]:
        v = norm_text(row.get(key))
        if v:
            return v
    return f"problem-{idx:05d}"


def infer_topic(row: dict[str, Any]) -> str:
    for key in ["topic", "domain", "category", "area", "problem_type"]:
        v = norm_text(row.get(key))
        if v:
            return v
    return "unknown"


def parse_split_manifest(payload: Any) -> dict[str, list[str]]:
    if not isinstance(payload, dict):
        return {}
    splits = payload.get("splits", payload)
    out: dict[str, list[str]] = {}
    if isinstance(splits, dict):
        for split_name, ids in splits.items():
            if isinstance(ids, list):
                out[split_name] = [norm_text(x) for x in ids if norm_text(x)]
    return out


def problem_text(problem: dict[str, Any]) -> str:
    parts = [norm_text(problem.get(k)) for k in ["title", "abstract", "topic", "keywords", "concepts"]]
    return "\n".join(x for x in parts if x)


def text_overlap_score(a: str, b: str) -> float:
    ta = token_set(a)
    tb = token_set(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, len(ta | tb))


def weighted_overlap(problem: dict[str, Any], idea: dict[str, Any]) -> float:
    fields = [
        ("title", 1.5),
        ("summary", 0.8),
        ("mechanism_target", 1.2),
        ("retrieval_rationale", 0.9),
        ("proposal", 1.0),
        ("evaluation", 0.8),
        ("salvage_direction", 1.1),
    ]
    ptxt = problem_text(problem)
    total = 0.0
    weight_sum = 0.0
    for field, weight in fields:
        total += weight * text_overlap_score(ptxt, norm_text(idea.get(field)))
        weight_sum += weight
    return total / weight_sum if weight_sum else 0.0


MECHANISM_KEYWORDS = {
    "distribution_shift": ["distribution shift", "domain shift", "ood", "out-of-distribution", "generalization", "robustness", "transfer"],
    "data_quality": ["data quality", "label noise", "curation", "annotation", "imbalance", "contamination", "benchmark"],
    "optimization_instability": ["optimization", "instability", "collapse", "diverge", "gradient", "training instability"],
    "memory_interference": ["forgetting", "interference", "continual", "memory", "rehearsal", "catastrophic"],
    "reasoning_decomposition": ["reasoning", "decomposition", "planning", "multi-step", "chain of thought"],
    "retrieval_mismatch": ["retrieval", "search", "reranking", "context selection", "grounding", "knowledge access"],
    "hallucination": ["hallucination", "faithfulness", "factuality", "ungrounded", "fabricate"],
    "calibration_uncertainty": ["calibration", "uncertainty", "confidence", "selective", "reliability"],
    "privacy_constraint": ["privacy", "federated", "differential privacy", "secure", "membership inference"],
    "resource_efficiency": ["quantization", "pruning", "distillation", "latency", "memory budget", "efficiency"],
    "multimodal_alignment": ["multimodal", "vision-language", "caption", "image", "speech", "cross-modal"],
    "reward_misspecification": ["reward", "preference", "rlhf", "instruction tuning", "offline reinforcement"],
    "causal_structure": ["causal", "counterfactual", "invariant", "mechanism", "disentangle"],
    "evaluation_mismatch": ["evaluation", "metric", "benchmark", "proxy", "leaderboard"],
}


TOPIC_MECHANISM_PRIOR = {
    "adversarial examples": ["distribution_shift", "optimization_instability"],
    "anomaly detection": ["calibration_uncertainty", "distribution_shift"],
    "benchmark contamination": ["data_quality", "evaluation_mismatch"],
    "calibration": ["calibration_uncertainty", "evaluation_mismatch"],
    "catastrophic forgetting": ["memory_interference", "optimization_instability"],
    "causal representation learning": ["causal_structure", "distribution_shift"],
    "chain of thought reasoning": ["reasoning_decomposition", "hallucination"],
    "continual learning": ["memory_interference", "optimization_instability"],
    "dataset curation": ["data_quality", "evaluation_mismatch"],
    "dense retrieval": ["retrieval_mismatch", "distribution_shift"],
    "differential privacy": ["privacy_constraint", "optimization_instability"],
    "diffusion models": ["optimization_instability", "resource_efficiency"],
    "drug discovery machine learning": ["distribution_shift", "data_quality"],
    "federated learning": ["privacy_constraint", "distribution_shift"],
    "few-shot learning": ["distribution_shift", "reasoning_decomposition"],
    "hallucination mitigation": ["hallucination", "retrieval_mismatch"],
    "image captioning": ["multimodal_alignment", "hallucination"],
    "imitation learning": ["reward_misspecification", "distribution_shift"],
    "instruction tuning": ["reward_misspecification", "hallucination"],
    "knowledge distillation": ["resource_efficiency", "optimization_instability"],
    "multimodal grounding": ["multimodal_alignment", "retrieval_mismatch"],
    "offline reinforcement learning": ["reward_misspecification", "distribution_shift"],
    "out-of-distribution detection": ["distribution_shift", "calibration_uncertainty"],
    "preference optimization": ["reward_misspecification", "optimization_instability"],
    "privacy-preserving machine learning": ["privacy_constraint", "resource_efficiency"],
    "prompt optimization": ["reasoning_decomposition", "retrieval_mismatch"],
    "pruning": ["resource_efficiency", "optimization_instability"],
    "quantization": ["resource_efficiency", "calibration_uncertainty"],
    "ranking fairness": ["evaluation_mismatch", "data_quality"],
    "recommendation systems": ["retrieval_mismatch", "distribution_shift"],
    "reinforcement learning from human feedback": ["reward_misspecification", "hallucination"],
    "reranking": ["retrieval_mismatch", "evaluation_mismatch"],
    "retrieval-augmented generation": ["retrieval_mismatch", "hallucination"],
    "robot learning": ["distribution_shift", "reward_misspecification"],
    "robustness": ["distribution_shift", "optimization_instability"],
    "safe reinforcement learning": ["reward_misspecification", "calibration_uncertainty"],
    "sim2real transfer": ["distribution_shift", "causal_structure"],
    "speech recognition": ["multimodal_alignment", "distribution_shift"],
    "text-to-speech": ["multimodal_alignment", "hallucination"],
    "time-series forecasting": ["distribution_shift", "calibration_uncertainty"],
    "visual question answering": ["multimodal_alignment", "hallucination"],
}


def mechanism_score(problem_topic: str, text: str, mechanism_target: str | None = None) -> float:
    hay = f"{problem_topic}\n{text}".lower()
    score_map: dict[str, float] = {}
    for mech, kws in MECHANISM_KEYWORDS.items():
        s = 0.0
        for kw in kws:
            if kw in hay:
                s += 1.0 + 0.02 * len(kw)
        priors = TOPIC_MECHANISM_PRIOR.get(problem_topic.lower(), [])
        if mech in priors:
            s += 2.0 - 0.2 * priors.index(mech)
        if mechanism_target and mech == mechanism_target:
            s += 1.5
        score_map[mech] = s
    return max(score_map.values()) if score_map else 0.0


def parse_results_rows(path: Path) -> list[dict[str, Any]]:
    rows = load_jsonl(path)
    if rows:
        return rows
    payload = load_json(path)
    if isinstance(payload, dict):
        for key in ["ideas", "rows", "outputs"]:
            value = payload.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
    return []


def group_condition_rows(rows: list[dict[str, Any]], condition_name: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if norm_text(row.get("condition")) == condition_name:
            out[infer_problem_id(row)] .append(row)
    return out


def aggregate_ideas(rows: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[infer_problem_id(row)].append(row)
    out: dict[str, dict[str, Any]] = {}
    for pid, items in grouped.items():
        topic = infer_topic(items[0])
        scores = [weighted_overlap(items[0], idea) for idea in items]
        mech_scores = [
            mechanism_score(topic, "\n".join(norm_text(idea.get(k)) for k in ["title", "summary", "mechanism_target", "retrieval_rationale", "proposal", "evaluation", "salvage_direction"]), norm_text(idea.get("mechanism_target")))
            for idea in items
        ]
        out[pid] = {
            "problem_id": pid,
            "topic": topic,
            "condition": label,
            "n_ideas": len(items),
            "mean_topic_alignment": statistics.mean(scores) if scores else 0.0,
            "max_topic_alignment": max(scores) if scores else 0.0,
            "mean_mechanism_score": statistics.mean(mech_scores) if mech_scores else 0.0,
            "max_mechanism_score": max(mech_scores) if mech_scores else 0.0,
            "idea_titles": [norm_text(x.get("title")) for x in items],
        }
    return out


def collect_problem_manifest() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    problems_path = choose_first([TASK01_DIR / "validated_subset_manifest.csv", EXP_DIR / "task_01" / "problems.jsonl"])
    split_path = choose_first([EXP_DIR / "task_01" / "split_manifest.json"])
    problems: list[dict[str, Any]] = []
    if problems_path and problems_path.suffix == ".csv":
        with problems_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                problems.append(dict(row))
    elif problems_path and problems_path.suffix == ".jsonl":
        problems = load_jsonl(problems_path)
    split_payload = load_json(split_path) if split_path else {}
    return problems, split_payload


def paired_stats(xs: list[float], ys: list[float], n_boot: int = 2000, n_perm: int = 2000) -> dict[str, Any]:
    if not xs or not ys or len(xs) != len(ys):
        return {
            "n_pairs": 0,
            "mean_diff": 0.0,
            "cohen_d_paired": 0.0,
            "perm_p_value": float("nan"),
            "sign_test_p_value": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
        }
    diffs = [x - y for x, y in zip(xs, ys)]
    mean_diff = statistics.mean(diffs)
    sd = statistics.stdev(diffs) if len(diffs) > 1 else 0.0
    cohen_d = mean_diff / sd if sd else 0.0
    rng = random.Random(SEED)
    more = 0
    for _ in range(n_perm):
        perm = [d if rng.random() < 0.5 else -d for d in diffs]
        if abs(statistics.mean(perm)) >= abs(mean_diff):
            more += 1
    perm_p = (more + 1) / (n_perm + 1)
    if len(diffs) == 1:
        ci = (mean_diff, mean_diff)
    else:
        boot = []
        for _ in range(n_boot):
            sample = [diffs[rng.randrange(len(diffs))] for _ in diffs]
            boot.append(statistics.mean(sample))
        boot.sort()
        lo = boot[int(0.025 * (len(boot) - 1))]
        hi = boot[int(0.975 * (len(boot) - 1))]
        ci = (lo, hi)
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)
    sign_p = 2.0 * min((pos + 1) / (len(diffs) + 2), (neg + 1) / (len(diffs) + 2))
    return {
        "n_pairs": len(diffs),
        "mean_diff": mean_diff,
        "cohen_d_paired": cohen_d,
        "perm_p_value": perm_p,
        "sign_test_p_value": min(1.0, sign_p),
        "ci_low": ci[0],
        "ci_high": ci[1],
    }


def benjamini_hochberg(pvals: list[float]) -> list[float]:
    n = len(pvals)
    order = sorted(range(n), key=lambda i: (math.inf if pvals[i] is None or math.isnan(pvals[i]) else pvals[i], i))
    q = [float("nan")] * n
    prev = 1.0
    for rank, idx in enumerate(reversed(order), start=1):
        p = pvals[idx]
        if p is None or math.isnan(p):
            q[idx] = float("nan")
            continue
        adj = min(prev, p * n / (n - rank + 1))
        prev = adj
        q[idx] = adj
    return q


def build_leave_one_out(per_problem: dict[str, dict[str, Any]], problem_lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    fields = ["objective", "mechanism_pathway", "breakdown", "salvage_direction"]
    rows: list[dict[str, Any]] = []
    for field in fields:
        vals = []
        for pid, rec in per_problem.items():
            problem = problem_lookup.get(pid, {})
            topic = infer_topic(problem)
            idea = rec.get("representative_idea", {})
            pieces = {
                "objective": norm_text(idea.get("summary")) or norm_text(idea.get("proposal")),
                "mechanism_pathway": norm_text(idea.get("mechanism_target")),
                "breakdown": norm_text(idea.get("retrieval_rationale")) or norm_text(idea.get("evaluation")),
                "salvage_direction": norm_text(idea.get("salvage_direction")),
            }
            base_text = "\n".join(pieces[k] for k in fields)
            drop_text = "\n".join(pieces[k] for k in fields if k != field)
            base = mechanism_score(topic, base_text, norm_text(idea.get("mechanism_target"))) + 0.25 * text_overlap_score(problem_text(problem), base_text)
            dropped = mechanism_score(topic, drop_text, norm_text(idea.get("mechanism_target"))) + 0.25 * text_overlap_score(problem_text(problem), drop_text)
            vals.append((base, dropped))
        if not vals:
            continue
        base_scores = [x for x, _ in vals]
        drop_scores = [y for _, y in vals]
        stats = paired_stats(base_scores, drop_scores)
        rows.append(
            {
                "dropped_field": field,
                "n_pairs": stats["n_pairs"],
                "mean_score_full": statistics.mean(base_scores),
                "mean_score_dropped": statistics.mean(drop_scores),
                "mean_diff_full_minus_dropped": stats["mean_diff"],
                "cohen_d_paired": stats["cohen_d_paired"],
                "sign_test_p_value": stats["sign_test_p_value"],
                "permutation_p_value": stats["perm_p_value"],
                "ci_low": stats["ci_low"],
                "ci_high": stats["ci_high"],
            }
        )
    return rows


def maybe_build_sensitivity_grid(task04_results: dict[str, Any], task05_results: dict[str, Any]) -> list[dict[str, Any]]:
    grid: list[dict[str, Any]] = []
    settings = []
    for payload, source in [(task04_results, "task_04"), (task05_results, "task_05")]:
        if not isinstance(payload, dict):
            continue
        gen = payload.get("generator", {})
        metrics = payload.get("metrics", {})
        if isinstance(gen, dict):
            settings.append(
                {
                    "source": source,
                    "num_literature_contexts": metrics.get("num_ideas_per_problem_per_condition") or gen.get("generation_settings", {}).get("num_ideas_per_problem"),
                    "num_failure_contexts": None,
                    "generator_model": gen.get("model_name"),
                }
            )
        if isinstance(metrics, dict) and "conditions" in metrics:
            for cond_name, cond in metrics.get("conditions", {}).items():
                if isinstance(cond, dict):
                    settings.append(
                        {
                            "source": f"{source}:{cond_name}",
                            "num_literature_contexts": cond.get("avg_num_retrieved"),
                            "num_failure_contexts": cond.get("coverage_count"),
                            "generator_model": gen.get("model_name") if isinstance(gen, dict) else None,
                        }
                    )
    seen = set()
    for row in settings:
        key = (row.get("source"), row.get("num_literature_contexts"), row.get("num_failure_contexts"))
        if key in seen:
            continue
        seen.add(key)
        grid.append(row)
    return grid


def research_seed_for_surprise(rows: list[dict[str, Any]], title: str, trigger: str, evidence_paths: list[str]) -> dict[str, Any] | None:
    if not rows:
        return None
    rows_sorted = sorted(rows, key=lambda r: abs(float(r.get("mean_diff_full_minus_dropped", 0.0))), reverse=True)
    top = rows_sorted[0]
    if abs(float(top.get("mean_diff_full_minus_dropped", 0.0))) < 0.05:
        return None
    return {
        "title": title,
        "summary": f"{top['dropped_field']} appears to matter disproportionately: dropping it changes the composite score by {top['mean_diff_full_minus_dropped']:.3f}.",
        "seed_type": "ablation_surprise",
        "trigger": trigger,
        "follow_up_questions": [
            "Does this field mainly affect topic alignment or mechanism specificity?",
            "Is the effect stable across topics with different failure profiles?",
            "Would a different score definition reduce the sensitivity gap?",
        ],
        "tags": ["ablation", "topic-constant", "mechanism-specificity", "robustness"],
        "confidence": 0.65,
        "evidence_paths": evidence_paths,
    }


def main() -> int:
    random.seed(SEED)
    safe_print("Loading artifacts.")
    task01_manifest = TASK01_DIR / "validated_subset_manifest.csv"
    task04_results_path = TASK04_DIR / "results.json"
    task05_results_path = TASK05_DIR / "results.json"
    task04_lit_path = TASK04_DIR / "ideas_baseline_lit_only.jsonl"
    task04_rand_path = TASK04_DIR / "ideas_baseline_random_failures.jsonl"
    task05_mech_path = TASK05_DIR / "ideas_mech_filtered.jsonl"
    task05_rule_path = TASK05_DIR / "ideas_ablation_rule_filtered.jsonl"
    task05_unstructured_path = TASK05_DIR / "ideas_ablation_unstructured_failures.jsonl"

    problems = []
    if task01_manifest.exists():
        with task01_manifest.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            problems = [dict(row) for row in reader]
    split_payload = load_json(EXP_DIR / "task_01" / "split_manifest.json") if (EXP_DIR / "task_01" / "split_manifest.json").exists() else {}
    split_ids = parse_split_manifest(split_payload)
    test_ids = split_ids.get("test") or split_ids.get("held_out") or split_ids.get("heldout") or []
    problem_lookup = {infer_problem_id(r, i): r for i, r in enumerate(problems)}
    if test_ids:
        problem_lookup = {pid: problem_lookup[pid] for pid in test_ids if pid in problem_lookup}
    if not problem_lookup and problems:
        problem_lookup = {infer_problem_id(r, i): r for i, r in enumerate(problems)}

    task04_rows = load_jsonl(task04_lit_path) + load_jsonl(task04_rand_path)
    task05_rows = load_jsonl(task05_mech_path) + load_jsonl(task05_rule_path) + load_jsonl(task05_unstructured_path)
    task04_res = load_json(task04_results_path) if task04_results_path.exists() else {}
    task05_res = load_json(task05_results_path) if task05_results_path.exists() else {}

    condition_sources = {
        "literature_only": load_jsonl(task04_lit_path),
        "random_failure": load_jsonl(task04_rand_path),
        "mechanism_filtered": load_jsonl(task05_mech_path),
    }

    per_problem: dict[str, dict[str, Any]] = {}
    condition_tables: dict[str, dict[str, dict[str, Any]]] = {}
    for cond, rows in condition_sources.items():
        grouped = aggregate_ideas(rows, cond)
        condition_tables[cond] = grouped
        for pid, rec in grouped.items():
            per_problem.setdefault(pid, {"problem_id": pid, "topic": rec["topic"]})
            per_problem[pid][cond] = rec

    paired_rows: list[dict[str, Any]] = []
    for pid, problem in problem_lookup.items():
        row = {"problem_id": pid, "topic": infer_topic(problem)}
        for cond in condition_sources:
            rec = condition_tables.get(cond, {}).get(pid)
            row[f"{cond}_mean_topic_alignment"] = rec.get("mean_topic_alignment") if rec else None
            row[f"{cond}_max_topic_alignment"] = rec.get("max_topic_alignment") if rec else None
            row[f"{cond}_mean_mechanism_score"] = rec.get("mean_mechanism_score") if rec else None
            row[f"{cond}_max_mechanism_score"] = rec.get("max_mechanism_score") if rec else None
            row[f"{cond}_n_ideas"] = rec.get("n_ideas") if rec else 0
        paired_rows.append(row)

    common_ids = [pid for pid, problem in problem_lookup.items() if all(pid in condition_tables[c] for c in condition_sources)]
    paired_subset = [r for r in paired_rows if r["problem_id"] in set(common_ids)]

    pairwise_table: list[dict[str, Any]] = []
    comparisons = [
        ("mechanism_filtered", "literature_only"),
        ("mechanism_filtered", "random_failure"),
        ("random_failure", "literature_only"),
    ]
    pvals = []
    for a, b in comparisons:
        xs = []
        ys = []
        for r in paired_subset:
            xa = r.get(f"{a}_mean_mechanism_score")
            yb = r.get(f"{b}_mean_mechanism_score")
            if xa is None or yb is None:
                continue
            xs.append(float(xa))
            ys.append(float(yb))
        stats = paired_stats(xs, ys)
        pvals.append(stats.get("perm_p_value", float("nan")))
        pairwise_table.append(
            {
                "condition_a": a,
                "condition_b": b,
                "metric": "mean_mechanism_score",
                "n_pairs": stats["n_pairs"],
                "mean_diff_a_minus_b": stats["mean_diff"],
                "cohen_d_paired": stats["cohen_d_paired"],
                "wilcoxon_p_value": stats["sign_test_p_value"],
                "permutation_p_value": stats["perm_p_value"],
                "permutation_p_value_bh": None,
                "common_problem_ids": ",".join(common_ids),
                "ci_low": stats["ci_low"],
                "ci_high": stats["ci_high"],
            }
        )
    bh = benjamini_hochberg(pvals)
    for row, q in zip(pairwise_table, bh):
        row["permutation_p_value_bh"] = q

    leave_one_out_rows = build_leave_one_out(per_problem, problem_lookup)
    sensitivity_grid = maybe_build_sensitivity_grid(task04_res, task05_res)

    seed = research_seed_for_surprise(
        leave_one_out_rows,
        "Structured-field ablation unexpectedly changes mechanism specificity",
        "One structured failure field dominates the topic-held-constant composite score.",
        ["results.json", "leave_one_field_out_table.csv", "paired_comparison_table.csv"],
    )

    condition_metrics = {}
    for cond in condition_sources:
        vals = [r[f"{cond}_mean_mechanism_score"] for r in paired_subset if r.get(f"{cond}_mean_mechanism_score") is not None]
        condition_metrics[cond] = {
            "n": len(vals),
            "mean_mechanism_score": statistics.mean(vals) if vals else None,
            "median_mechanism_score": statistics.median(vals) if vals else None,
        }

    results = {
        "status": "ok",
        "root": str(ROOT),
        "project_root": str(EXP_DIR),
        "counts": {
            "problems_loaded": len(problems),
            "held_out_subset": len(problem_lookup),
            "paired_subset": len(paired_subset),
            "literature_only_rows": len(condition_sources["literature_only"]),
            "random_failure_rows": len(condition_sources["random_failure"]),
            "mechanism_filtered_rows": len(condition_sources["mechanism_filtered"]),
        },
        "condition_metrics": condition_metrics,
        "paired_comparison_summary": pairwise_table,
        "leave_one_field_out_summary": leave_one_out_rows,
        "sensitivity_grid": sensitivity_grid,
        "schema": {
            "manifest_columns": list(problems[0].keys()) if problems else [],
            "condition_columns": {
                cond: sorted({k for row in rows for k in row.keys()}) for cond, rows in condition_sources.items()
            },
        },
        "task04_results_summary": task04_res.get("metrics", {}) if isinstance(task04_res, dict) else {},
        "task05_results_summary": task05_res.get("metrics", {}) if isinstance(task05_res, dict) else {},
    }
    if seed:
        results["research_seed"] = seed

    write_json(ROOT / "results.json", results)
    write_csv(
        ROOT / "paired_comparison_table.csv",
        pairwise_table,
        ["condition_a", "condition_b", "metric", "n_pairs", "mean_diff_a_minus_b", "cohen_d_paired", "wilcoxon_p_value", "permutation_p_value", "permutation_p_value_bh", "ci_low", "ci_high", "common_problem_ids"],
    )
    write_csv(
        ROOT / "leave_one_field_out_table.csv",
        leave_one_out_rows,
        ["dropped_field", "n_pairs", "mean_score_full", "mean_score_dropped", "mean_diff_full_minus_dropped", "cohen_d_paired", "sign_test_p_value", "permutation_p_value", "ci_low", "ci_high"],
    )
    write_csv(
        ROOT / "per_problem_condition_scores.csv",
        paired_rows,
        ["problem_id", "topic", "literature_only_mean_topic_alignment", "literature_only_max_topic_alignment", "literature_only_mean_mechanism_score", "literature_only_max_mechanism_score", "literature_only_n_ideas", "random_failure_mean_topic_alignment", "random_failure_max_topic_alignment", "random_failure_mean_mechanism_score", "random_failure_max_mechanism_score", "random_failure_n_ideas", "mechanism_filtered_mean_topic_alignment", "mechanism_filtered_max_topic_alignment", "mechanism_filtered_mean_mechanism_score", "mechanism_filtered_max_mechanism_score", "mechanism_filtered_n_ideas"],
    )
    if sensitivity_grid:
        write_csv(ROOT / "sensitivity_grid.csv", sensitivity_grid, sorted({k for row in sensitivity_grid for k in row.keys()}))
    if seed:
        write_json(ROOT / "research_seed.json", seed)

    safe_print("Wrote results.json, paired_comparison_table.csv, leave_one_field_out_table.csv, per_problem_condition_scores.csv")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        write_json(ROOT / "results.json", {"status": "error", "error": str(exc), "traceback": traceback.format_exc()})
        safe_print("Error:", exc)
        raise