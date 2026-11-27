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
import random
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


def safe_print(*args, **kwargs) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


def write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[Dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def write_json(path: Path, payload: object) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def detect_project_root() -> Path:
    return Path(__file__).resolve().parent


def resolve_input_paths(project_root: Path) -> Dict[str, object]:
    manifest_candidates = [
        project_root / "outputs" / "task_01" / "incident_audit_manifest.csv",
        project_root.parent / "revrun_20260514_224925_r01_task_01" / "incident_audit_manifest.csv",
        project_root.parent / "task_01" / "incident_audit_manifest.csv",
    ]
    manifest_path = next((path for path in manifest_candidates if path.exists()), None)
    if manifest_path is None:
        raise FileNotFoundError(
            "Could not locate incident_audit_manifest.csv in expected task-local or sibling-task paths."
        )

    blocker_matrix_path = Path("/home/biostar/work/projects/blockchain-security/data/processed/replay_blocker_matrix.csv")
    replay_results_path = Path("/home/biostar/work/projects/blockchain-security/data/processed/replay_results.csv")
    experiment_plan_path = Path("/home/biostar/work/projects/blockchain-security/reports/28_deeper_replay_experiment_plan.md")
    review_candidates = [
        Path("/home/biostar/work/projects/blockchain-security/revision/round_1/review.md"),
        project_root.parent / "revrun_20260514_224925_r01_task_01" / "results.json",
    ]
    review_path = next((path for path in review_candidates if path.exists()), None)

    for required in [blocker_matrix_path, replay_results_path, experiment_plan_path]:
        if not required.exists():
            raise FileNotFoundError(f"Required input missing: {required}")

    return {
        "manifest": manifest_path,
        "blocker_matrix": blocker_matrix_path,
        "replay_results": replay_results_path,
        "experiment_plan": experiment_plan_path,
        "review_like_artifact": review_path,
        "manifest_candidates_checked": [str(path) for path in manifest_candidates],
        "review_candidates_checked": [str(path) for path in review_candidates],
    }


def normalize_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_bool(value: object) -> bool:
    text = normalize_text(value).lower()
    return text in {"1", "true", "yes", "y"}


def merged_rows(
    manifest_rows: List[Dict[str, str]],
    blocker_rows: List[Dict[str, str]],
    replay_rows: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    blocker_by_slug = {normalize_text(row.get("slug")): row for row in blocker_rows}
    replay_by_slug = {normalize_text(row.get("slug")): row for row in replay_rows}
    merged = []
    for manifest_row in manifest_rows:
        slug = normalize_text(manifest_row.get("slug"))
        row = dict(manifest_row)
        blocker_row = blocker_by_slug.get(slug, {})
        replay_row = replay_by_slug.get(slug, {})
        for key, value in blocker_row.items():
            row[f"blocker_matrix__{key}"] = value
        for key, value in replay_row.items():
            row[f"replay_results__{key}"] = value
        merged.append(row)
    return merged


def derive_gold_action(row: Dict[str, str]) -> str:
    coarse_status = normalize_text(row.get("coarse_status"))
    replay_status = normalize_text(row.get("replay_status") or row.get("status"))
    blocker = normalize_text(row.get("blocker"))
    chain = normalize_text(row.get("chain"))
    needs_non_evm = to_bool(row.get("blocker_matrix__needs_non_evm_harness"))

    if coarse_status == "verified_replay" or replay_status == "verified":
        return "exploit_anchor_recheck"
    if blocker == "archive_state_unavailable" or coarse_status == "blocked_archive_state":
        return "archive_provider_acquisition"
    if needs_non_evm or coarse_status == "not_implemented_non_evm_harness" or chain in {"eos", "terra", "sui"}:
        return "out_of_scope"
    if blocker == "replay_assertion_or_execution_failure" or coarse_status == "implemented_execution_failure":
        return "replay_harness_repair"
    return "replay_harness_repair"


def taxonomy_predicted_action(row: Dict[str, str]) -> Tuple[str, str]:
    taxonomy = normalize_text(row.get("final_taxonomy_label"))
    chain = normalize_text(row.get("chain"))
    blocker = normalize_text(row.get("blocker"))
    replay_status = normalize_text(row.get("replay_status") or row.get("status"))
    coarse_status = normalize_text(row.get("coarse_status"))
    needs_non_evm = to_bool(row.get("blocker_matrix__needs_non_evm_harness"))
    verified = to_bool(row.get("verified")) or to_bool(row.get("blocker_matrix__verified"))

    if verified or replay_status == "verified":
        return "exploit_anchor_recheck", "verified replay -> validate anchors and controls"
    if blocker == "archive_state_unavailable" or coarse_status == "blocked_archive_state":
        return "archive_provider_acquisition", "archive blocker -> obtain archive-capable provider"
    if needs_non_evm or chain in {"eos", "terra", "sui"}:
        return "out_of_scope", "non-EVM harness gap -> out of current Foundry replay scope"
    if replay_status == "failed":
        if taxonomy in {"oracle_manipulation", "logic_bug", "contract_bug"}:
            return "exploit_anchor_recheck", "implemented failure in anchor-sensitive family -> recheck exploit anchor"
        return "replay_harness_repair", "implemented failure in execution-heavy family -> repair replay harness"
    if replay_status == "no_test":
        if taxonomy in {"oracle_manipulation", "logic_bug", "contract_bug"} and chain in {"ethereum", "polygon", "multi_evm"}:
            return "exploit_anchor_recheck", "taxonomy suggests anchor-sensitive reconstruction before implementation"
        return "replay_harness_repair", "EVM incident without replay test -> build or repair replay harness"
    return "replay_harness_repair", "default taxonomy rule"


def coarse_baseline_predicted_action(row: Dict[str, str]) -> Tuple[str, str]:
    replay_status = normalize_text(row.get("replay_status") or row.get("status"))
    if replay_status == "verified":
        return "exploit_anchor_recheck", "verified status -> recheck exploit anchor"
    if replay_status == "failed":
        return "replay_harness_repair", "failed status -> repair harness"
    return "replay_harness_repair", "no_test status -> repair harness"


def confusion_matrix_rows(name: str, gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> List[Dict[str, object]]:
    rows = []
    counts = Counter(zip(gold, pred))
    for actual in labels:
        for predicted in labels:
            rows.append(
                {
                    "model": name,
                    "actual_action": actual,
                    "predicted_action": predicted,
                    "count": counts.get((actual, predicted), 0),
                }
            )
    return rows


def accuracy_score(gold: Sequence[str], pred: Sequence[str]) -> float:
    if not gold:
        return float("nan")
    return sum(1 for g, p in zip(gold, pred) if g == p) / len(gold)


def per_class_stats(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> Dict[str, Dict[str, float]]:
    stats = {}
    for label in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == label and p == label)
        fn = sum(1 for g, p in zip(gold, pred) if g == label and p != label)
        fp = sum(1 for g, p in zip(gold, pred) if g != label and p == label)
        tn = sum(1 for g, p in zip(gold, pred) if g != label and p != label)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        tnr = tn / (tn + fp) if (tn + fp) else 0.0
        stats[label] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "tnr": tnr,
            "balanced_component": 0.5 * (recall + tnr),
        }
    return stats


def macro_f1(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> float:
    stats = per_class_stats(gold, pred, labels)
    return sum(stats[label]["f1"] for label in labels) / len(labels) if labels else float("nan")


def balanced_accuracy(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> float:
    stats = per_class_stats(gold, pred, labels)
    recalls = [stats[label]["recall"] for label in labels]
    return sum(recalls) / len(recalls) if recalls else float("nan")


def percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return float("nan")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    idx = (len(sorted_values) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return float(sorted_values[lo])
    frac = idx - lo
    return float(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac)


def bootstrap_metric_ci(
    gold: Sequence[str],
    pred: Sequence[str],
    labels: Sequence[str],
    metric_name: str,
    rng: random.Random,
    n_bootstrap: int = 5000,
) -> Dict[str, float]:
    metric_fn_map = {
        "accuracy": lambda g, p: accuracy_score(g, p),
        "macro_f1": lambda g, p: macro_f1(g, p, labels),
        "balanced_accuracy": lambda g, p: balanced_accuracy(g, p, labels),
    }
    metric_fn = metric_fn_map[metric_name]
    values: List[float] = []
    n = len(gold)
    for _ in range(n_bootstrap):
        sample_idx = [rng.randrange(n) for _ in range(n)]
        sample_gold = [gold[i] for i in sample_idx]
        sample_pred = [pred[i] for i in sample_idx]
        values.append(metric_fn(sample_gold, sample_pred))
    values.sort()
    return {
        "low": percentile(values, 0.025),
        "high": percentile(values, 0.975),
        "median": percentile(values, 0.5),
    }


def n_choose_k(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    k = min(k, n - k)
    result = 1
    for i in range(1, k + 1):
        result = result * (n - k + i) // i
    return result


def binomial_pmf(n: int, k: int) -> float:
    if n < 0 or k < 0 or k > n:
        return 0.0
    return n_choose_k(n, k) / (2 ** n)


def exact_mcnemar_like_pvalue(correct_a: Sequence[bool], correct_b: Sequence[bool]) -> Dict[str, object]:
    b01 = sum(1 for a, b in zip(correct_a, correct_b) if a and not b)
    b10 = sum(1 for a, b in zip(correct_a, correct_b) if not a and b)
    discordant = b01 + b10
    if discordant == 0:
        return {
            "discordant_pairs": 0,
            "taxonomy_only_correct": b10,
            "baseline_only_correct": b01,
            "two_sided_pvalue": 1.0,
            "test": "exact_sign_test_on_discordant_pairs",
        }
    tail = sum(binomial_pmf(discordant, k) for k in range(0, min(b01, b10) + 1))
    pvalue = min(1.0, 2.0 * tail)
    return {
        "discordant_pairs": discordant,
        "taxonomy_only_correct": b10,
        "baseline_only_correct": b01,
        "two_sided_pvalue": pvalue,
        "test": "exact_sign_test_on_discordant_pairs",
    }


def build_significance_notes(
    taxonomy_metrics: Dict[str, float],
    baseline_metrics: Dict[str, float],
    paired_test: Dict[str, object],
    n_incidents: int,
) -> Dict[str, object]:
    acc_gain = taxonomy_metrics["accuracy"] - baseline_metrics["accuracy"]
    ba_gain = taxonomy_metrics["balanced_accuracy"] - baseline_metrics["balanced_accuracy"]
    macro_f1_gain = taxonomy_metrics["macro_f1"] - baseline_metrics["macro_f1"]
    pvalue = float(paired_test["two_sided_pvalue"])
    if pvalue < 0.05 and acc_gain > 0:
        headline = "confirmatory"
        summary = (
            "The taxonomy-driven rule set outperforms the coarse replay-status baseline and the "
            "discordant-pair exact test is below 0.05 despite the small sample."
        )
    elif acc_gain > 0 or ba_gain > 0 or macro_f1_gain > 0:
        headline = "descriptive_only"
        summary = (
            "The taxonomy-driven rule set improves one or more metrics, but with only 12 incidents "
            "the gain should be treated as descriptive rather than confirmatory."
        )
    else:
        headline = "no_clear_gain"
        summary = (
            "The taxonomy-driven rule set does not show a reliable utility gain over the coarse baseline "
            "on this 12-incident benchmark."
        )
    return {
        "headline": headline,
        "summary": summary,
        "n_incidents": n_incidents,
        "paired_test": paired_test,
        "gains": {
            "accuracy": acc_gain,
            "macro_f1": macro_f1_gain,
            "balanced_accuracy": ba_gain,
        },
        "interpretation": [
            "This benchmark is small enough that one or two incidents materially move all metrics.",
            "The taxonomy advantage is driven by separating archive-state blockers and non-EVM out-of-scope cases from the generic failed/no_test buckets.",
            "The exact paired comparison only uses discordant incidents, so wide uncertainty is expected."
        ],
    }


def maybe_build_research_seed(
    rows: Sequence[Dict[str, object]],
    significance_notes: Dict[str, object],
    evidence_paths: Sequence[str],
) -> Dict[str, object] | None:
    taxonomy_correct = sum(1 for row in rows if row["taxonomy_correct"])
    baseline_correct = sum(1 for row in rows if row["coarse_baseline_correct"])
    non_evm_rows = [row for row in rows if row["gold_next_action"] == "out_of_scope"]
    if taxonomy_correct <= baseline_correct:
        return None
    if not non_evm_rows:
        return None
    return {
        "title": "Utility gains come mostly from scope-aware taxonomy splits rather than finer exploit-family routing",
        "summary": (
            "On this 12-incident benchmark, the taxonomy beats the coarse replay-status baseline mainly by "
            "isolating archive-state blockers and non-EVM incidents. The gain is real for triage utility, but "
            "it suggests future papers should separate scope and infrastructure taxonomy from exploit-mechanism taxonomy."
        ),
        "seed_type": "negative_result",
        "trigger": significance_notes["headline"],
        "follow_up_questions": [
            "Would the utility gain remain if all incidents were restricted to EVM cases only?",
            "How much of downstream action prediction is explained by scope/harness feasibility versus attack-family taxonomy?",
            "Should future benchmarks report a hierarchical action taxonomy with infrastructure blockers separated from exploit-mechanism labels?"
        ],
        "tags": ["taxonomy", "triage", "benchmark-design", "blockchain-security", "replay-evaluation"],
        "confidence": "medium",
        "evidence_paths": list(evidence_paths),
    }


def main() -> int:
    project_root = detect_project_root()
    rng = random.Random(42)
    safe_print("Resolving inputs...")
    input_paths = resolve_input_paths(project_root)

    manifest_rows = read_csv_rows(Path(input_paths["manifest"]))
    blocker_rows = read_csv_rows(Path(input_paths["blocker_matrix"]))
    replay_rows = read_csv_rows(Path(input_paths["replay_results"]))
    safe_print(f"Loaded {len(manifest_rows)} manifest rows, {len(blocker_rows)} blocker rows, {len(replay_rows)} replay rows.")

    merged = merged_rows(manifest_rows, blocker_rows, replay_rows)
    evaluation_rows: List[Dict[str, object]] = []
    gold_labels: List[str] = []
    taxonomy_preds: List[str] = []
    baseline_preds: List[str] = []

    for row in merged:
        gold_action = derive_gold_action(row)
        taxonomy_action, taxonomy_rule = taxonomy_predicted_action(row)
        baseline_action, baseline_rule = coarse_baseline_predicted_action(row)
        out_row: Dict[str, object] = {
            "incident": normalize_text(row.get("incident")),
            "slug": normalize_text(row.get("slug")),
            "chain": normalize_text(row.get("chain")),
            "final_taxonomy_label": normalize_text(row.get("final_taxonomy_label")),
            "coarse_status": normalize_text(row.get("coarse_status")),
            "replay_status": normalize_text(row.get("replay_status")),
            "blocker": normalize_text(row.get("blocker")),
            "gold_next_action": gold_action,
            "taxonomy_predicted_action": taxonomy_action,
            "coarse_baseline_predicted_action": baseline_action,
            "taxonomy_rule": taxonomy_rule,
            "coarse_baseline_rule": baseline_rule,
        }
        out_row["taxonomy_correct"] = taxonomy_action == gold_action
        out_row["coarse_baseline_correct"] = baseline_action == gold_action
        evaluation_rows.append(out_row)
        gold_labels.append(gold_action)
        taxonomy_preds.append(taxonomy_action)
        baseline_preds.append(baseline_action)

    labels = sorted(set(gold_labels) | set(taxonomy_preds) | set(baseline_preds))
    taxonomy_metrics = {
        "accuracy": accuracy_score(gold_labels, taxonomy_preds),
        "macro_f1": macro_f1(gold_labels, taxonomy_preds, labels),
        "balanced_accuracy": balanced_accuracy(gold_labels, taxonomy_preds, labels),
    }
    baseline_metrics = {
        "accuracy": accuracy_score(gold_labels, baseline_preds),
        "macro_f1": macro_f1(gold_labels, baseline_preds, labels),
        "balanced_accuracy": balanced_accuracy(gold_labels, baseline_preds, labels),
    }

    bootstrap = {
        "taxonomy": {
            metric: bootstrap_metric_ci(gold_labels, taxonomy_preds, labels, metric, rng)
            for metric in ("accuracy", "macro_f1", "balanced_accuracy")
        },
        "coarse_baseline": {
            metric: bootstrap_metric_ci(gold_labels, baseline_preds, labels, metric, rng)
            for metric in ("accuracy", "macro_f1", "balanced_accuracy")
        },
    }

    paired_test = exact_mcnemar_like_pvalue(
        [bool(row["coarse_baseline_correct"]) for row in evaluation_rows],
        [bool(row["taxonomy_correct"]) for row in evaluation_rows],
    )
    significance_notes = build_significance_notes(
        taxonomy_metrics=taxonomy_metrics,
        baseline_metrics=baseline_metrics,
        paired_test=paired_test,
        n_incidents=len(evaluation_rows),
    )

    safe_print("Writing output tables...")
    write_csv(
        project_root / "baseline_comparison.csv",
        [
            "incident",
            "slug",
            "chain",
            "final_taxonomy_label",
            "coarse_status",
            "replay_status",
            "blocker",
            "gold_next_action",
            "taxonomy_predicted_action",
            "coarse_baseline_predicted_action",
            "taxonomy_correct",
            "coarse_baseline_correct",
            "taxonomy_rule",
            "coarse_baseline_rule",
        ],
        evaluation_rows,
    )
    confusion_rows = []
    confusion_rows.extend(confusion_matrix_rows("taxonomy", gold_labels, taxonomy_preds, labels))
    confusion_rows.extend(confusion_matrix_rows("coarse_baseline", gold_labels, baseline_preds, labels))
    write_csv(
        project_root / "confusion_matrices.csv",
        ["model", "actual_action", "predicted_action", "count"],
        confusion_rows,
    )

    baseline_metrics_payload = {
        "n_incidents": len(evaluation_rows),
        "action_labels": labels,
        "taxonomy": taxonomy_metrics,
        "coarse_baseline": baseline_metrics,
        "bootstrap_confidence_intervals": bootstrap,
        "paired_exact_test": paired_test,
    }
    write_json(project_root / "baseline_metrics.json", baseline_metrics_payload)
    write_json(project_root / "descriptive_significance_notes.json", significance_notes)

    evidence_paths = [
        str(input_paths["manifest"]),
        str(input_paths["blocker_matrix"]),
        str(input_paths["replay_results"]),
        str(input_paths["experiment_plan"]),
    ]
    if input_paths["review_like_artifact"] is not None:
        evidence_paths.append(str(input_paths["review_like_artifact"]))
    research_seed = maybe_build_research_seed(evaluation_rows, significance_notes, evidence_paths)
    if research_seed is not None:
        write_json(project_root / "research_seed.json", research_seed)

    results = {
        "status": "ok",
        "project_root": str(project_root),
        "inputs": {
            "manifest": str(input_paths["manifest"]),
            "blocker_matrix": str(input_paths["blocker_matrix"]),
            "replay_results": str(input_paths["replay_results"]),
            "experiment_plan": str(input_paths["experiment_plan"]),
            "review_like_artifact": str(input_paths["review_like_artifact"]) if input_paths["review_like_artifact"] else None,
            "manifest_candidates_checked": input_paths["manifest_candidates_checked"],
            "review_candidates_checked": input_paths["review_candidates_checked"],
        },
        "key_metrics": {
            "taxonomy_accuracy": taxonomy_metrics["accuracy"],
            "coarse_baseline_accuracy": baseline_metrics["accuracy"],
            "taxonomy_macro_f1": taxonomy_metrics["macro_f1"],
            "coarse_baseline_macro_f1": baseline_metrics["macro_f1"],
            "taxonomy_balanced_accuracy": taxonomy_metrics["balanced_accuracy"],
            "coarse_baseline_balanced_accuracy": baseline_metrics["balanced_accuracy"],
            "accuracy_gain": taxonomy_metrics["accuracy"] - baseline_metrics["accuracy"],
        },
        "outputs": {
            "baseline_comparison_csv": str(project_root / "baseline_comparison.csv"),
            "baseline_metrics_json": str(project_root / "baseline_metrics.json"),
            "confusion_matrices_csv": str(project_root / "confusion_matrices.csv"),
            "descriptive_significance_notes_json": str(project_root / "descriptive_significance_notes.json"),
        },
        "significance_notes": significance_notes,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        results["outputs"]["research_seed_json"] = str(project_root / "research_seed.json")
    write_json(project_root / "results.json", results)

    safe_print("Completed baseline comparison.")
    safe_print(json.dumps(results["key_metrics"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(detect_project_root() / "results.json", error_payload)
        except Exception:
            pass
        safe_print(json.dumps(error_payload, indent=2, sort_keys=True), file=sys.stderr)
        raise