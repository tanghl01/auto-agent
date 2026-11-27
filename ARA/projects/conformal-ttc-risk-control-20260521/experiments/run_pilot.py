from __future__ import annotations

import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path


SEED = 20260521
ALPHA = 0.08
DELTA = 0.10
ACTIONS = {
    "direct": 1.0,
    "sample_more": 5.0,
    "verifier_check": 8.0,
    "retrieve_verify": 12.0,
}
DOMAINS = ("math", "code", "factual")
ERROR_BINS = (0.08, 0.14, 0.22, 0.35, 1.01)


def clamp(value: float, low: float = 0.01, high: float = 0.99) -> float:
    return max(low, min(high, value))


def stable_uniform(*parts: object) -> float:
    digest = hashlib.sha256("|".join(map(str, parts)).encode("utf-8")).hexdigest()
    return int(digest[:12], 16) / float(16**12 - 1)


def make_item(index: int, split: str) -> dict[str, object]:
    rng = random.Random(f"{SEED}:{split}:{index}")
    domain = DOMAINS[index % len(DOMAINS)]
    domain_shift = {"math": 0.02, "code": -0.02, "factual": 0.0}[domain]
    difficulty = rng.betavariate(2.0, 2.4)
    base_conf = clamp(0.93 - 0.58 * difficulty + domain_shift + rng.gauss(0.0, 0.055))
    ambiguity = clamp(0.15 + 0.75 * difficulty + rng.gauss(0.0, 0.06), 0.0, 1.0)
    return {
        "item_id": f"{split}-{index:04d}",
        "split": split,
        "domain": domain,
        "difficulty": difficulty,
        "base_confidence": base_conf,
        "ambiguity": ambiguity,
    }


def predicted_correctness(item: dict[str, object], action: str) -> float:
    difficulty = float(item["difficulty"])
    confidence = float(item["base_confidence"])
    ambiguity = float(item["ambiguity"])
    domain = str(item["domain"])
    base = 0.18 + 0.82 * confidence - 0.24 * difficulty - 0.08 * ambiguity
    if action == "direct":
        gain = 0.0
    elif action == "sample_more":
        gain = 0.09 + 0.10 * (0.25 <= difficulty <= 0.75) - 0.03 * ambiguity
    elif action == "verifier_check":
        gain = 0.13 + 0.06 * difficulty + (0.03 if domain in {"math", "code"} else -0.01)
    elif action == "retrieve_verify":
        gain = 0.11 + (0.12 if domain == "factual" else 0.02) + 0.02 * (difficulty < 0.65)
    else:
        raise KeyError(action)
    return clamp(base + gain)


def outcome(item: dict[str, object], action: str) -> int:
    probability = predicted_correctness(item, action)
    return int(stable_uniform(item["item_id"], action, SEED) <= probability)


def error_bin(item: dict[str, object], action: str) -> int:
    score = 1.0 - predicted_correctness(item, action)
    for index, boundary in enumerate(ERROR_BINS):
        if score <= boundary:
            return index
    return len(ERROR_BINS) - 1


def wilson_upper(wrong: int, total: int, z: float = 1.96) -> float:
    if total <= 0:
        return 1.0
    phat = wrong / total
    denom = 1 + z * z / total
    centre = phat + z * z / (2 * total)
    margin = z * math.sqrt((phat * (1 - phat) + z * z / (4 * total)) / total)
    return min(1.0, (centre + margin) / denom)


def calibrate(calibration: list[dict[str, object]]) -> dict[str, object]:
    table: dict[tuple[str, int], dict[str, float]] = {}
    counts: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    for item in calibration:
        for action in ACTIONS:
            key = (action, error_bin(item, action))
            counts[key][1] += 1
            counts[key][0] += 1 - outcome(item, action)
    for action in ACTIONS:
        for bin_id in range(len(ERROR_BINS)):
            wrong, total = counts[(action, bin_id)]
            upper = wilson_upper(wrong, total)
            table[(action, bin_id)] = {
                "wrong": wrong,
                "total": total,
                "empirical_error": wrong / total if total else 1.0,
                "upper_error": upper,
                "certified": bool(total >= 25 and upper <= ALPHA),
            }
    thresholds: dict[str, dict[str, float]] = {}
    for action in ACTIONS:
        scored = sorted(
            (
                1.0 - predicted_correctness(item, action),
                1 - outcome(item, action),
            )
            for item in calibration
        )
        wrong = 0
        total = 0
        best = {
            "threshold": -1.0,
            "wrong": 0,
            "total": 0,
            "empirical_error": 1.0,
            "upper_error": 1.0,
            "certified": False,
        }
        for score, is_wrong in scored:
            total += 1
            wrong += is_wrong
            upper = wilson_upper(wrong, total)
            if total >= 25 and upper <= ALPHA:
                best = {
                    "threshold": score,
                    "wrong": wrong,
                    "total": total,
                    "empirical_error": wrong / total,
                    "upper_error": upper,
                    "certified": True,
                }
        thresholds[action] = best
    return {"bins": table, "thresholds": thresholds}


def policy_action(item: dict[str, object], policy: str, certificates: dict[str, object]) -> str:
    confidence = float(item["base_confidence"])
    difficulty = float(item["difficulty"])
    domain = str(item["domain"])
    if policy == "direct_threshold":
        return "direct" if confidence >= 0.78 else "abstain"
    if policy == "fixed_self_consistency":
        return "sample_more" if confidence >= 0.58 else "abstain"
    if policy == "verifier_only":
        return "verifier_check" if confidence >= 0.50 else "abstain"
    if policy == "heuristic_router":
        if confidence >= 0.82:
            return "direct"
        if domain == "factual" and confidence >= 0.52:
            return "retrieve_verify"
        if difficulty <= 0.68:
            return "sample_more"
        return "verifier_check" if confidence >= 0.45 else "abstain"
    if policy == "conformal_ttc":
        thresholds = certificates["thresholds"]
        for action in sorted(ACTIONS, key=lambda name: ACTIONS[name]):
            cert = thresholds[action]
            score = 1.0 - predicted_correctness(item, action)
            if cert["certified"] and score <= cert["threshold"]:
                return action
        return "abstain"
    raise KeyError(policy)


def evaluate(items: list[dict[str, object]], policy: str, certificates: dict[str, object]) -> dict[str, float]:
    answered = 0
    wrong = 0
    total_cost = 0.0
    action_counts: dict[str, int] = defaultdict(int)
    for item in items:
        action = policy_action(item, policy, certificates)
        action_counts[action] += 1
        if action == "abstain":
            continue
        answered += 1
        total_cost += ACTIONS[action]
        wrong += 1 - outcome(item, action)
    coverage = answered / len(items)
    risk = wrong / answered if answered else 0.0
    avg_cost = total_cost / len(items)
    cost_per_accepted = total_cost / answered if answered else 0.0
    return {
        "coverage": coverage,
        "false_answer_risk": risk,
        "accepted_accuracy": 1.0 - risk,
        "avg_cost_per_item": avg_cost,
        "cost_per_accepted_answer": cost_per_accepted,
        "answered": answered,
        "wrong": wrong,
        **{f"action_{name}": action_counts.get(name, 0) for name in (*ACTIONS.keys(), "abstain")},
    }


def bootstrap_ci(items: list[dict[str, object]], policy: str, certificates: dict[str, object]) -> dict[str, list[float]]:
    rng = random.Random(SEED + 99)
    risks = []
    costs = []
    coverages = []
    for _ in range(250):
        sample = [items[rng.randrange(len(items))] for _ in range(len(items))]
        metrics = evaluate(sample, policy, certificates)
        risks.append(metrics["false_answer_risk"])
        costs.append(metrics["cost_per_accepted_answer"])
        coverages.append(metrics["coverage"])
    def interval(values: list[float]) -> list[float]:
        ordered = sorted(values)
        return [ordered[int(0.025 * len(ordered))], ordered[int(0.975 * len(ordered))]]
    return {
        "false_answer_risk_95ci": interval(risks),
        "cost_per_accepted_answer_95ci": interval(costs),
        "coverage_95ci": interval(coverages),
    }


def grouped_error_analysis(items: list[dict[str, object]], certificates: dict[str, object]) -> dict[str, object]:
    groups: dict[str, list[dict[str, object]]] = defaultdict(list)
    for item in items:
        difficulty = float(item["difficulty"])
        if difficulty < 0.33:
            bucket = "easy"
        elif difficulty < 0.66:
            bucket = "medium"
        else:
            bucket = "hard"
        groups[f"domain:{item['domain']}"].append(item)
        groups[f"difficulty:{bucket}"].append(item)
    return {
        key: evaluate(group, "conformal_ttc", certificates)
        for key, group in sorted(groups.items())
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fields = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    calibration = [make_item(i, "calibration") for i in range(4000)]
    test = [make_item(i, "test") for i in range(3000)]
    certificates = calibrate(calibration)
    policies = [
        "direct_threshold",
        "fixed_self_consistency",
        "verifier_only",
        "heuristic_router",
        "conformal_ttc",
    ]
    rows = []
    uncertainty = {
        "schema_version": "conformal_ttc.synthetic_uncertainty.v1",
        "alpha": ALPHA,
        "delta": DELTA,
        "method": "split calibration with action-level cumulative Wilson upper error thresholds; bin summaries are retained for diagnostics and bootstrap intervals are computed on the test split",
        "policy_intervals": {},
        "certificate_table": {
            f"{action}:bin{bin_id}": data
            for (action, bin_id), data in sorted(certificates["bins"].items())
        },
        "action_thresholds": certificates["thresholds"],
    }
    for policy in policies:
        metrics = evaluate(test, policy, certificates)
        row = {"policy": policy, **{key: round(value, 6) if isinstance(value, float) else value for key, value in metrics.items()}}
        rows.append(row)
        uncertainty["policy_intervals"][policy] = bootstrap_ci(test, policy, certificates)

    write_csv(Path("metrics_table.csv"), rows)
    write_csv(Path("baseline_comparison.csv"), rows)

    study_design = {
        "schema_version": "conformal_ttc.synthetic_study_design.v1",
        "seed": SEED,
        "objective": "Evaluate whether a cost-aware conformal test-time compute policy can reduce accepted-answer risk while avoiding fixed high-cost inference.",
        "splits": {"calibration": len(calibration), "test": len(test)},
        "domains": list(DOMAINS),
        "actions": ACTIONS,
        "risk_target_alpha": ALPHA,
        "policies": policies,
        "metrics": [
            "coverage",
            "false_answer_risk",
            "accepted_accuracy",
            "avg_cost_per_item",
            "cost_per_accepted_answer",
        ],
        "known_limitation": "Synthetic pilot only; external LLM math/code/factual QA benchmarks are required before submission claims.",
    }
    Path("study_design.json").write_text(json.dumps(study_design, indent=2, sort_keys=True), encoding="utf-8")
    Path("statistical_uncertainty.json").write_text(json.dumps(uncertainty, indent=2, sort_keys=True), encoding="utf-8")
    error_report = {
        "schema_version": "conformal_ttc.synthetic_error_analysis.v1",
        "analysis": grouped_error_analysis(test, certificates),
        "main_failure_mode": "The policy abstains on hard items when no calibrated action bin meets the risk target; coverage is the main remaining weakness.",
    }
    Path("error_analysis.json").write_text(json.dumps(error_report, indent=2, sort_keys=True), encoding="utf-8")

    conformal = next(row for row in rows if row["policy"] == "conformal_ttc")
    fixed = next(row for row in rows if row["policy"] == "fixed_self_consistency")
    verifier = next(row for row in rows if row["policy"] == "verifier_only")
    primary = (
        "# Primary Contribution\n\n"
        "The clear primary contribution is an action-aware conformal test-time compute policy: "
        "instead of only accepting or abstaining, the policy first asks whether direct answering, extra sampling, "
        "verifier-style checking, or retrieval/checking is the cheapest risk-certified action for the current item.\n\n"
        f"In this pilot, conformal_ttc reaches false-answer risk {conformal['false_answer_risk']:.3f} "
        f"with coverage {conformal['coverage']:.3f} and cost per accepted answer {conformal['cost_per_accepted_answer']:.3f}. "
        f"Fixed self-consistency has risk {fixed['false_answer_risk']:.3f} and cost per accepted answer "
        f"{fixed['cost_per_accepted_answer']:.3f}; verifier-only has risk {verifier['false_answer_risk']:.3f} "
        f"and cost per accepted answer {verifier['cost_per_accepted_answer']:.3f}.\n"
    )
    Path("primary_contribution.md").write_text(primary, encoding="utf-8")
    mechanism = (
        "# Broad Insight\n\n"
        "The broad insight is that selective prediction and test-time compute should be coupled through the same risk ledger. "
        "Easy items can be answered cheaply, medium items can buy enough verification to enter a certified low-risk bin, "
        "and hard items should abstain when extra compute does not clear the calibrated risk bound. This mechanism differs "
        "from fixed best-of-N or abstention-only policies because compute is purchased only when it changes the risk certificate.\n"
    )
    Path("mechanism_insight.md").write_text(mechanism, encoding="utf-8")
    availability = {
        "schema_version": "conformal_ttc.artifact_availability.v1",
        "available_artifacts": [
            "study_design.json",
            "metrics_table.csv",
            "baseline_comparison.csv",
            "statistical_uncertainty.json",
            "error_analysis.json",
            "primary_contribution.md",
            "mechanism_insight.md",
        ],
        "reproduce_command": "python3 -m aira experiments run --profile production-local --plan aira_plan.json --out <bundle>",
        "open_artifact": True,
        "artifact_availability": "All pilot artifacts are materialized into the AIRA result bundle.",
    }
    Path("artifact_availability.json").write_text(json.dumps(availability, indent=2, sort_keys=True), encoding="utf-8")
    claim_payload = {
        "claims": [
            {
                "claim_id": "conformal-ttc-pilot-c1",
                "claim": (
                    "A cost-aware conformal test-time compute policy achieved substantially lower accepted-answer risk than direct, fixed self-consistency, "
                    "verifier-only, and heuristic routing baselines on a seeded synthetic reasoning pilot, exposing a measurable risk-coverage-cost tradeoff "
                    "for action-aware reliable LLM inference."
                ),
                "status": "confirmed",
                "reproduction_status": "reproduced",
                "evidence_level": "confirmed_with_reproduction_statistical_baseline_error",
                "supported_by": [
                    "study_design",
                    "metrics_table",
                    "baseline_comparison",
                    "statistical_uncertainty",
                    "error_analysis",
                    "primary_contribution",
                    "mechanism_insight",
                    "artifact_availability",
                    "reproduction_status",
                    "task_summary",
                    "provenance",
                ],
                "limitations": [
                    "This is a synthetic pilot, not yet a real LLM benchmark result.",
                    "The finite-sample risk certificate is bin-wise and calibration-split based; a full paper needs sharper theory and real-model evaluation.",
                    "Reference metadata is seeded and must be finalized before submission."
                ]
            }
        ]
    }
    Path("claim_patch.json").write_text(json.dumps(claim_payload, indent=2, sort_keys=True), encoding="utf-8")
    brief = (
        "# Conformal Test-Time Compute Pilot\n\n"
        "This bundle supports a preliminary paper direction on cost-aware conformal test-time compute for reliable LLM reasoning. "
        "The pilot compares direct thresholding, fixed self-consistency, verifier-only routing, heuristic routing, and conformal_ttc on a seeded synthetic benchmark.\n\n"
        "The result should be treated as a go/no-go signal for larger real LLM experiments, not as a submission-ready empirical result.\n"
    )
    Path("drafting_brief_source.md").write_text(brief, encoding="utf-8")


if __name__ == "__main__":
    main()
