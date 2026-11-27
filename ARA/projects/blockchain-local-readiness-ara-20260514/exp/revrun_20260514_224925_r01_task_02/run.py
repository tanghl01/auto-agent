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
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean


LABELS = ["not-implemented", "attempted-unreplayable", "verified"]
LABEL_TO_INT = {label: idx for idx, label in enumerate(LABELS)}
DEFAULT_VERIFIED_THRESHOLD = 0.80
DEFAULT_ATTEMPTED_THRESHOLD = 0.45
BOOTSTRAP_ITERATIONS = 2000
PERMUTATION_ITERATIONS = 2000
RNG_SEED = 42


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, rows: list[dict[str, object]]) -> None:
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_scalar(value) for key, value in row.items()})


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def normalize_scalar(value: object) -> object:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, 6)
    return value


def as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y", "t"}


def as_float(value: object) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def nonempty(value: object) -> bool:
    return bool(str(value or "").strip())


def slugify_attack_family(value: object) -> str:
    text = str(value or "").strip().lower().replace("_", "-").replace(" ", "-")
    while "--" in text:
        text = text.replace("--", "-")
    return text


def canonical_outcome(status: str) -> str:
    text = (status or "").strip().lower()
    if text == "verified":
        return "verified"
    if text == "failed":
        return "attempted-unreplayable"
    return "not-implemented"


def blocker_category(row: dict[str, object]) -> str:
    blocker = str(row.get("blocker") or "").strip().lower()
    if blocker == "archive_state_unavailable":
        return "historical_state"
    if blocker == "replay_test_not_implemented":
        return "replay_implementation_gap"
    if blocker == "replay_assertion_or_execution_failure":
        return "replay_logic"
    return "none"


def infer_feature_map(row: dict[str, object]) -> dict[str, int]:
    chain = str(row.get("chain_normalized") or row.get("replay_chain") or row.get("chain") or "").strip().lower()
    has_chain_specificity = int(bool(chain) and chain not in {"multi-evm", "multi_evm"})
    protocol_slug = str(
        row.get("incident_slug")
        or row.get("slug")
        or row.get("replay_slug")
        or row.get("canonical_protocol_slug")
        or ""
    ).strip()
    stable_case_id = str(row.get("stable_case_id") or "").strip()
    fork_block = as_float(row.get("fork_block") or row.get("fork_block_numeric"))
    has_replay_test = int(
        nonempty(row.get("test_path"))
        or nonempty(row.get("replay_test"))
        or as_bool(row.get("has_replay_test"))
    )
    rpc_binding = int(nonempty(row.get("rpc_env")) and (as_bool(row.get("rpc_configured")) or has_replay_test == 1))
    metadata_ready = int(str(row.get("metadata_status") or "").strip().lower() == "passed" or as_bool(row.get("metadata_passed")))
    contract_context = int(
        (nonempty(row.get("test_path")) and nonempty(row.get("replay_test")))
        or nonempty(row.get("command"))
        or nonempty(row.get("log_path"))
    )
    needs_archive = as_bool(row.get("needs_archive_rpc")) or str(row.get("blocker") or "").strip().lower() == "archive_state_unavailable"
    category = str(row.get("blocker_category") or blocker_category(row))
    needs_logic_gap = as_bool(row.get("needs_replay_logic")) or category == "replay_implementation_gap"
    needs_non_evm = as_bool(row.get("needs_non_evm_harness"))
    return {
        "chain_specificity": has_chain_specificity,
        "protocol_linkage": int(bool(protocol_slug) and bool(stable_case_id)),
        "tx_or_fork_anchor": int(fork_block is not None and fork_block > 0),
        "replay_scaffold": has_replay_test,
        "rpc_binding": rpc_binding,
        "metadata_ready": metadata_ready,
        "contract_context": contract_context,
        "no_archive_blocker": int(not needs_archive),
        "no_logic_gap": int(not needs_logic_gap),
        "evm_harness_fit": int(not needs_non_evm),
    }


def stable_case_id_for_row(row: dict[str, object]) -> str:
    slug = str(row.get("incident_slug") or row.get("slug") or row.get("replay_slug") or "").strip()
    chain = str(row.get("chain_normalized") or row.get("chain") or row.get("replay_chain") or "unknown").strip().lower()
    return f"{slug}--{chain}"


def resolve_input_paths(task_dir: Path) -> dict[str, Path]:
    project_root = task_dir.parents[2]
    replay_project_root = project_root.parent / "blockchain-security-pilot"
    candidates = {
        "linkage_manifest": [
            task_dir / "outputs/task_01/linkage_manifest.csv",
            task_dir.parent / "revrun_20260514_224925_r01_task_01" / "linkage_manifest.csv",
        ],
        "replay_results": [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
            replay_project_root / "exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
            project_root / "exp/task_01/cleaned_replay_results.csv",
        ],
        "replay_blocker_matrix": [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
            replay_project_root / "exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
            project_root / "exp/task_01/cleaned_blocker_matrix.csv",
        ],
        "counterfactual_table": [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv",
            replay_project_root / "exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv",
            project_root / "exp/task_01/cleaned_counterfactual_groups.csv",
        ],
        "prior_scores": [
            project_root / "exp/task_03/per_case_replay_readiness_scores.csv",
        ],
        "prior_rubric": [
            project_root / "exp/task_03/replay_readiness_rubric_spec.csv",
        ],
    }
    resolved: dict[str, Path] = {}
    missing: dict[str, list[str]] = {}
    for key, options in candidates.items():
        found = None
        for option in options:
            if option.exists():
                found = option
                break
        if found is None:
            missing[key] = [str(option) for option in options]
        else:
            resolved[key] = found
    if missing:
        raise FileNotFoundError(json.dumps(missing, indent=2, sort_keys=True))
    return resolved


def build_analysis_rows(paths: dict[str, Path]) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    linkage_rows = read_csv_rows(paths["linkage_manifest"])
    replay_rows = read_csv_rows(paths["replay_results"])
    blocker_rows = read_csv_rows(paths["replay_blocker_matrix"])
    counterfactual_rows = read_csv_rows(paths["counterfactual_table"])
    prior_scores_rows = read_csv_rows(paths["prior_scores"]) if paths.get("prior_scores") else []

    by_slug: dict[str, dict[str, object]] = {}
    for row in linkage_rows:
        slug = str(row.get("replay_slug") or row.get("slug") or "").strip()
        by_slug[slug] = dict(row)
        by_slug[slug]["slug"] = slug
        by_slug[slug]["incident_name"] = row.get("replay_incident") or row.get("incident") or slug
        by_slug[slug]["chain_normalized"] = row.get("replay_chain") or row.get("chain") or ""
        by_slug[slug]["attack_family_normalized"] = slugify_attack_family(row.get("replay_attack_family") or row.get("attack_family"))
    for row in replay_rows:
        slug = str(row.get("slug") or row.get("replay_slug") or "").strip()
        target = by_slug.setdefault(slug, {})
        target.update(row)
        target["slug"] = slug
        target.setdefault("incident_name", row.get("incident") or slug)
        target["chain_normalized"] = target.get("chain_normalized") or row.get("chain") or ""
        target["attack_family_normalized"] = target.get("attack_family_normalized") or slugify_attack_family(row.get("attack_family"))
    for row in blocker_rows:
        slug = str(row.get("slug") or row.get("replay_slug") or "").strip()
        target = by_slug.setdefault(slug, {})
        target.update(row)
        target["slug"] = slug
        if not target.get("chain_normalized"):
            target["chain_normalized"] = row.get("chain") or ""

    prior_by_id = {row.get("stable_case_id", ""): row for row in prior_scores_rows}

    analysis_rows: list[dict[str, object]] = []
    for slug, row in sorted(by_slug.items()):
        merged = dict(row)
        merged["stable_case_id"] = stable_case_id_for_row(merged)
        merged["true_outcome"] = canonical_outcome(str(merged.get("status") or merged.get("replay_status") or ""))
        merged["true_outcome_int"] = LABEL_TO_INT[merged["true_outcome"]]
        merged["blocker_category"] = blocker_category(merged)
        feature_map = infer_feature_map(merged)
        merged.update(feature_map)
        merged["artifact_count"] = sum(feature_map.values())
        merged["required_field_count"] = sum(feature_map[name] for name in [
            "protocol_linkage",
            "tx_or_fork_anchor",
            "replay_scaffold",
            "rpc_binding",
            "metadata_ready",
            "contract_context",
        ])
        prior = prior_by_id.get(merged["stable_case_id"], {})
        merged["equal_score"] = as_float(prior.get("equal_score"))
        merged["necessity_score"] = as_float(prior.get("necessity_score"))
        analysis_rows.append(merged)

    attack_family_rows = build_attack_family_rows(analysis_rows)
    return analysis_rows, counterfactual_rows, attack_family_rows


def build_attack_family_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    family_counts: dict[str, Counter[str]] = defaultdict(Counter)
    family_values: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        family = str(row.get("attack_family_normalized") or "unknown")
        outcome = str(row["true_outcome"])
        family_counts[family][outcome] += 1
        family_values[family].append(LABEL_TO_INT[outcome])
    summary_rows: list[dict[str, object]] = []
    for family, counts in sorted(family_counts.items()):
        mode_label = sorted(counts.items(), key=lambda item: (-item[1], -LABEL_TO_INT[item[0]], item[0]))[0][0]
        avg_value = mean(family_values[family])
        summary_rows.append(
            {
                "attack_family": family,
                "case_count": sum(counts.values()),
                "mode_outcome": mode_label,
                "mode_outcome_int": LABEL_TO_INT[mode_label],
                "mean_outcome_int": avg_value,
                "count_not_implemented": counts["not-implemented"],
                "count_attempted_unreplayable": counts["attempted-unreplayable"],
                "count_verified": counts["verified"],
            }
        )
    return summary_rows


def safe_ratio(num: float, den: float) -> float:
    if den == 0:
        return 0.0
    return num / den


def score_from_weights(features: dict[str, int], weights: dict[str, float]) -> float:
    denom = sum(max(weight, 0.0) for weight in weights.values())
    if denom <= 0:
        return 0.0
    total = 0.0
    for key, weight in weights.items():
        total += float(features.get(key, 0)) * float(weight)
    return 100.0 * total / denom


def build_comparator_predictions(rows: list[dict[str, object]]) -> dict[str, list[float]]:
    equal_weights = {
        "chain_specificity": 1.0,
        "protocol_linkage": 1.0,
        "tx_or_fork_anchor": 1.0,
        "replay_scaffold": 1.0,
        "rpc_binding": 1.0,
        "metadata_ready": 1.0,
        "contract_context": 1.0,
        "no_archive_blocker": 1.0,
        "no_logic_gap": 1.0,
        "evm_harness_fit": 1.0,
    }
    necessity_weights = {
        "chain_specificity": 1.0,
        "protocol_linkage": 1.0,
        "tx_or_fork_anchor": 2.0,
        "replay_scaffold": 3.0,
        "rpc_binding": 2.0,
        "metadata_ready": 2.0,
        "contract_context": 1.0,
        "no_archive_blocker": 2.0,
        "no_logic_gap": 3.0,
        "evm_harness_fit": 2.0,
    }
    family_lookup_mode: dict[str, int] = {}
    family_lookup_mean: dict[str, float] = {}
    for family_row in build_attack_family_rows(rows):
        family = str(family_row["attack_family"])
        family_lookup_mode[family] = int(family_row["mode_outcome_int"])
        family_lookup_mean[family] = float(family_row["mean_outcome_int"])

    predictions: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        features = {name: int(row.get(name, 0)) for name in equal_weights}
        equal_score = row.get("equal_score")
        necessity_score = row.get("necessity_score")
        if equal_score is None:
            equal_score = score_from_weights(features, equal_weights)
        if necessity_score is None:
            necessity_score = score_from_weights(features, necessity_weights)
        family = str(row.get("attack_family_normalized") or "unknown")
        artifact_count = float(row.get("artifact_count") or 0.0)
        required_field_count = float(row.get("required_field_count") or 0.0)
        predictions["original_equal_score"].append(float(equal_score))
        predictions["original_necessity_score"].append(float(necessity_score))
        predictions["artifact_count_score"].append(100.0 * artifact_count / max(len(equal_weights), 1))
        predictions["required_field_count_score"].append(100.0 * required_field_count / 6.0)
        predictions["attack_family_mode_score"].append(50.0 * family_lookup_mode.get(family, 0))
        predictions["attack_family_mean_score"].append(50.0 * family_lookup_mean.get(family, 0.0))
        predictions["equal_weight_heuristic_score"].append(score_from_weights(features, equal_weights))
    return dict(predictions)


def classify_score(score: float, attempted_threshold: float, verified_threshold: float) -> str:
    if score >= verified_threshold:
        return "verified"
    if score >= attempted_threshold:
        return "attempted-unreplayable"
    return "not-implemented"


def confusion_matrix(y_true: list[str], y_pred: list[str]) -> dict[str, dict[str, int]]:
    matrix = {truth: {pred: 0 for pred in LABELS} for truth in LABELS}
    for truth, pred in zip(y_true, y_pred):
        matrix[truth][pred] += 1
    return matrix


def macro_f1(y_true: list[str], y_pred: list[str]) -> float:
    scores: list[float] = []
    for label in LABELS:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        precision = safe_ratio(tp, tp + fp)
        recall = safe_ratio(tp, tp + fn)
        if precision + recall == 0:
            scores.append(0.0)
        else:
            scores.append(2.0 * precision * recall / (precision + recall))
    return mean(scores)


def balanced_accuracy(y_true: list[str], y_pred: list[str]) -> float:
    recalls: list[float] = []
    for label in LABELS:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        recalls.append(safe_ratio(tp, tp + fn))
    return mean(recalls)


def pairwise_separation(scores: list[float], y_true: list[str]) -> dict[str, float]:
    compared = 0
    concordant = 0.0
    strict_concordant = 0
    ties = 0
    by_pair: dict[str, list[float]] = defaultdict(list)
    for idx in range(len(scores)):
        for jdx in range(idx + 1, len(scores)):
            a = y_true[idx]
            b = y_true[jdx]
            if a == b:
                continue
            compared += 1
            ord_delta = LABEL_TO_INT[a] - LABEL_TO_INT[b]
            score_delta = scores[idx] - scores[jdx]
            pair_key = f"{a}_vs_{b}"
            if score_delta == 0:
                concordant += 0.5
                ties += 1
                by_pair[pair_key].append(0.5)
            elif (ord_delta > 0 and score_delta > 0) or (ord_delta < 0 and score_delta < 0):
                concordant += 1.0
                strict_concordant += 1
                by_pair[pair_key].append(1.0)
            else:
                by_pair[pair_key].append(0.0)
    summary = {
        "pairwise_separation": safe_ratio(concordant, compared),
        "pairwise_strict_separation": safe_ratio(strict_concordant, max(compared - ties, 0)),
        "pairwise_compared": compared,
        "pairwise_ties": ties,
    }
    for key, values in sorted(by_pair.items()):
        summary[f"pair_sep_{key}"] = mean(values) if values else 0.0
    return summary


def rankdata(values: list[float]) -> list[float]:
    pairs = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    pos = 0
    while pos < len(pairs):
        end = pos + 1
        while end < len(pairs) and pairs[end][1] == pairs[pos][1]:
            end += 1
        avg_rank = (pos + 1 + end) / 2.0
        for idx in range(pos, end):
            ranks[pairs[idx][0]] = avg_rank
        pos = end
    return ranks


def pearson_corr(x: list[float], y: list[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        return 0.0
    x_mean = mean(x)
    y_mean = mean(y)
    num = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y))
    den_x = math.sqrt(sum((a - x_mean) ** 2 for a in x))
    den_y = math.sqrt(sum((b - y_mean) ** 2 for b in y))
    den = den_x * den_y
    if den == 0:
        return 0.0
    return num / den


def spearman_corr(x: list[float], y: list[float]) -> float:
    return pearson_corr(rankdata(x), rankdata(y))


def ordinal_concordance(scores: list[float], outcome_ints: list[int]) -> float:
    compared = 0
    concordant = 0.0
    for idx in range(len(scores)):
        for jdx in range(idx + 1, len(scores)):
            if outcome_ints[idx] == outcome_ints[jdx]:
                continue
            compared += 1
            sign_truth = outcome_ints[idx] - outcome_ints[jdx]
            sign_score = scores[idx] - scores[jdx]
            if sign_score == 0:
                concordant += 0.5
            elif (sign_truth > 0 and sign_score > 0) or (sign_truth < 0 and sign_score < 0):
                concordant += 1.0
    return safe_ratio(concordant, compared)


def evaluate_metric_family(
    rows: list[dict[str, object]],
    model_name: str,
    scores: list[float],
    attempted_threshold: float,
    verified_threshold: float,
) -> dict[str, object]:
    y_true = [str(row["true_outcome"]) for row in rows]
    y_pred = [classify_score(score, attempted_threshold, verified_threshold) for score in scores]
    outcome_ints = [int(row["true_outcome_int"]) for row in rows]
    score_mean_by_outcome: dict[str, list[float]] = defaultdict(list)
    for row, score in zip(rows, scores):
        score_mean_by_outcome[str(row["true_outcome"])].append(score)
    result: dict[str, object] = {
        "model": model_name,
        "n_cases": len(rows),
        "attempted_threshold": attempted_threshold,
        "verified_threshold": verified_threshold,
        "macro_f1": macro_f1(y_true, y_pred),
        "balanced_accuracy": balanced_accuracy(y_true, y_pred),
        "spearman_outcome": spearman_corr(scores, [float(value) for value in outcome_ints]),
        "ordinal_concordance": ordinal_concordance(scores, outcome_ints),
        "mean_score": mean(scores) if scores else 0.0,
        "pred_verified": sum(1 for item in y_pred if item == "verified"),
        "pred_attempted_unreplayable": sum(1 for item in y_pred if item == "attempted-unreplayable"),
        "pred_not_implemented": sum(1 for item in y_pred if item == "not-implemented"),
    }
    result.update(pairwise_separation(scores, y_true))
    matrix = confusion_matrix(y_true, y_pred)
    for truth in LABELS:
        for pred in LABELS:
            result[f"cm_{truth}_to_{pred}"] = matrix[truth][pred]
    for label in LABELS:
        label_scores = score_mean_by_outcome.get(label, [])
        result[f"mean_score_{label}"] = mean(label_scores) if label_scores else None
    return result


def build_weight_variants() -> list[tuple[str, dict[str, float]]]:
    base_equal = {
        "chain_specificity": 1.0,
        "protocol_linkage": 1.0,
        "tx_or_fork_anchor": 1.0,
        "replay_scaffold": 1.0,
        "rpc_binding": 1.0,
        "metadata_ready": 1.0,
        "contract_context": 1.0,
        "no_archive_blocker": 1.0,
        "no_logic_gap": 1.0,
        "evm_harness_fit": 1.0,
    }
    base_necessity = {
        "chain_specificity": 1.0,
        "protocol_linkage": 1.0,
        "tx_or_fork_anchor": 2.0,
        "replay_scaffold": 3.0,
        "rpc_binding": 2.0,
        "metadata_ready": 2.0,
        "contract_context": 1.0,
        "no_archive_blocker": 2.0,
        "no_logic_gap": 3.0,
        "evm_harness_fit": 2.0,
    }
    anchor_heavy = dict(base_necessity)
    anchor_heavy["tx_or_fork_anchor"] = 3.0
    anchor_heavy["metadata_ready"] = 1.0
    scaffold_heavy = dict(base_necessity)
    scaffold_heavy["replay_scaffold"] = 4.0
    scaffold_heavy["contract_context"] = 2.0
    blocker_light = dict(base_necessity)
    blocker_light["no_archive_blocker"] = 1.0
    blocker_light["no_logic_gap"] = 2.0
    portability_heavy = dict(base_necessity)
    portability_heavy["evm_harness_fit"] = 3.0
    portability_heavy["chain_specificity"] = 2.0
    return [
        ("equal_weight", base_equal),
        ("necessity_weight", base_necessity),
        ("anchor_heavy", anchor_heavy),
        ("scaffold_heavy", scaffold_heavy),
        ("blocker_light", blocker_light),
        ("portability_heavy", portability_heavy),
    ]


def bootstrap_metric(rows: list[dict[str, object]], score_lookup: dict[str, float], rng: random.Random) -> list[float]:
    values: list[float] = []
    if not rows:
        return values
    for _ in range(BOOTSTRAP_ITERATIONS):
        sample = [rows[rng.randrange(len(rows))] for _ in range(len(rows))]
        scores = [score_lookup[str(row["stable_case_id"])] for row in sample]
        metrics = evaluate_metric_family(
            sample,
            "bootstrap_original_equal_score",
            scores,
            DEFAULT_ATTEMPTED_THRESHOLD,
            DEFAULT_VERIFIED_THRESHOLD,
        )
        values.append(float(metrics["ordinal_concordance"]))
    return values


def permutation_test(rows: list[dict[str, object]], scores: list[float], rng: random.Random) -> dict[str, float]:
    observed = ordinal_concordance(scores, [int(row["true_outcome_int"]) for row in rows])
    permuted: list[float] = []
    labels = [int(row["true_outcome_int"]) for row in rows]
    for _ in range(PERMUTATION_ITERATIONS):
        shuffled = list(labels)
        rng.shuffle(shuffled)
        permuted.append(ordinal_concordance(scores, shuffled))
    greater_equal = sum(1 for value in permuted if value >= observed)
    return {
        "observed_ordinal_concordance": observed,
        "permutation_mean": mean(permuted) if permuted else 0.0,
        "permutation_pvalue_ge_observed": safe_ratio(greater_equal + 1, len(permuted) + 1),
    }


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return ordered[low]
    weight = pos - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def maybe_make_research_seed(
    baseline_rows: list[dict[str, object]],
    loo_rows: list[dict[str, object]],
    sensitivity_rows: list[dict[str, object]],
) -> list[dict[str, object]]:
    seeds: list[dict[str, object]] = []
    lookup = {row["model"]: row for row in baseline_rows}
    main = lookup.get("original_equal_score")
    attack_mode = lookup.get("attack_family_mode_score")
    artifact = lookup.get("artifact_count_score")
    if main and attack_mode and float(attack_mode["ordinal_concordance"]) >= float(main["ordinal_concordance"]):
        seeds.append(
            {
                "title": "Attack-family prior rivals artifact-based replay readiness",
                "summary": "A coarse attack-family baseline matches or exceeds the original readiness score on ordinal concordance, suggesting dataset structure may be driven by family-specific implementation conventions rather than artifact completeness alone.",
                "seed_type": "baseline-contradiction",
                "trigger": {
                    "original_equal_score_ordinal_concordance": main["ordinal_concordance"],
                    "attack_family_mode_ordinal_concordance": attack_mode["ordinal_concordance"],
                    "artifact_count_ordinal_concordance": artifact["ordinal_concordance"] if artifact else None,
                },
                "follow_up_questions": [
                    "Does this persist after adding more replayed incidents per attack family?",
                    "Are some replay artifacts family-specific proxies rather than causal prerequisites?",
                ],
                "tags": ["blockchain-security", "baseline", "ordinal-ranking", "small-sample"],
                "confidence": "medium",
                "evidence_paths": [
                    "baseline_comparison.csv",
                    "uncertainty_summary.json",
                ],
            }
        )
    if loo_rows:
        loo_scores = [float(row["ordinal_concordance"]) for row in loo_rows]
        if max(loo_scores) - min(loo_scores) >= 0.20:
            seeds.append(
                {
                    "title": "Single-case leverage materially changes ordinal readiness evidence",
                    "summary": "Leave-one-out exclusion causes a large swing in ordinal concordance, indicating the 12-case result is highly sensitive to individual cases and should not be treated as stable without additional examples.",
                    "seed_type": "instability",
                    "trigger": {
                        "loo_min_ordinal_concordance": min(loo_scores),
                        "loo_max_ordinal_concordance": max(loo_scores),
                        "loo_range": max(loo_scores) - min(loo_scores),
                    },
                    "follow_up_questions": [
                        "Which artifact combination creates the most leverage on the score?",
                        "Would adding more verified-but-fragile cases reduce this instability?",
                    ],
                    "tags": ["sensitivity", "small-sample", "replay-readiness"],
                    "confidence": "high",
                    "evidence_paths": [
                        "uncertainty_summary.json",
                        "robustness_metrics.csv",
                    ],
                }
            )
    if sensitivity_rows:
        verified_predictions = {row["model_variant"]: row["pred_verified"] for row in sensitivity_rows if row["threshold_verified"] == 0.8}
        if len(set(verified_predictions.values())) > 2:
            seeds.append(
                {
                    "title": "Reasonable weighting changes verified bucket occupancy",
                    "summary": "Under threshold 0.80, alternative weight vectors assign materially different numbers of cases to the verified bucket, implying the current score is ranking-stable only conditionally on a narrow weighting choice.",
                    "seed_type": "bucket-instability",
                    "trigger": verified_predictions,
                    "follow_up_questions": [
                        "Can verified readiness be anchored to necessary conditions instead of aggregated score mass?",
                        "Should the verified label be modeled separately from attempted status due to extreme class imbalance?",
                    ],
                    "tags": ["thresholds", "weights", "bucketing", "verified-case"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "weight_threshold_sensitivity.csv",
                    ],
                }
            )
    return seeds


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    generated_at = datetime.now(timezone.utc).isoformat()
    rng = random.Random(RNG_SEED)
    try:
        safe_print("Resolving inputs...")
        paths = resolve_input_paths(task_dir)
        safe_print("Building analysis dataframe...")
        rows, counterfactual_rows, attack_family_rows = build_analysis_rows(paths)
        outcome_counts = Counter(str(row["true_outcome"]) for row in rows)
        score_sets = build_comparator_predictions(rows)

        safe_print("Evaluating primary and baseline models...")
        robustness_rows: list[dict[str, object]] = []
        for model_name, scores in score_sets.items():
            robustness_rows.append(
                evaluate_metric_family(
                    rows,
                    model_name,
                    scores,
                    DEFAULT_ATTEMPTED_THRESHOLD,
                    DEFAULT_VERIFIED_THRESHOLD,
                )
            )
        write_csv_rows(task_dir / "robustness_metrics.csv", robustness_rows)
        write_csv_rows(task_dir / "baseline_comparison.csv", robustness_rows)

        safe_print("Running threshold and weight sensitivity...")
        sensitivity_rows: list[dict[str, object]] = []
        threshold_grid = [0.70, 0.75, 0.80, 0.85, 0.90]
        for variant_name, weights in build_weight_variants():
            scores = [
                score_from_weights({key: int(row.get(key, 0)) for key in weights}, weights)
                for row in rows
            ]
            for verified_threshold in threshold_grid:
                attempted_threshold = round(max(0.25, verified_threshold - 0.35), 2)
                metrics = evaluate_metric_family(
                    rows,
                    variant_name,
                    scores,
                    attempted_threshold,
                    verified_threshold,
                )
                metrics["model_variant"] = variant_name
                metrics["threshold_attempted"] = attempted_threshold
                metrics["threshold_verified"] = verified_threshold
                metrics["weight_spec_json"] = json.dumps(weights, sort_keys=True)
                sensitivity_rows.append(metrics)
        write_csv_rows(task_dir / "weight_threshold_sensitivity.csv", sensitivity_rows)

        safe_print("Running uncertainty analyses...")
        original_scores = score_sets["original_equal_score"]
        score_lookup = {
            str(row["stable_case_id"]): score
            for row, score in zip(rows, original_scores)
        }
        leave_one_out_rows: list[dict[str, object]] = []
        for idx, held_out in enumerate(rows):
            subset = rows[:idx] + rows[idx + 1 :]
            subset_scores = [score_lookup[str(row["stable_case_id"])] for row in subset]
            metrics = evaluate_metric_family(
                subset,
                "original_equal_score_leave_one_out",
                subset_scores,
                DEFAULT_ATTEMPTED_THRESHOLD,
                DEFAULT_VERIFIED_THRESHOLD,
            )
            metrics["held_out_case"] = held_out["stable_case_id"]
            metrics["held_out_outcome"] = held_out["true_outcome"]
            leave_one_out_rows.append(metrics)

        verified_only_ids = [str(row["stable_case_id"]) for row in rows if str(row["true_outcome"]) == "verified"]
        drop_verified_rows = [row for row in rows if str(row["true_outcome"]) != "verified"]
        drop_verified_scores = [score_lookup[str(row["stable_case_id"])] for row in drop_verified_rows]
        drop_verified_metrics = evaluate_metric_family(
            drop_verified_rows,
            "original_equal_score_drop_verified",
            drop_verified_scores,
            DEFAULT_ATTEMPTED_THRESHOLD,
            DEFAULT_VERIFIED_THRESHOLD,
        )

        bootstrap_values = bootstrap_metric(rows, score_lookup, rng)
        permutation_summary = permutation_test(rows, original_scores, rng)

        uncertainty_summary = {
            "generated_at": generated_at,
            "sample_size": len(rows),
            "outcome_counts": dict(outcome_counts),
            "verified_case_ids": verified_only_ids,
            "leave_one_out": {
                "iterations": len(leave_one_out_rows),
                "ordinal_concordance_min": min(float(row["ordinal_concordance"]) for row in leave_one_out_rows),
                "ordinal_concordance_max": max(float(row["ordinal_concordance"]) for row in leave_one_out_rows),
                "macro_f1_min": min(float(row["macro_f1"]) for row in leave_one_out_rows),
                "macro_f1_max": max(float(row["macro_f1"]) for row in leave_one_out_rows),
                "rows": leave_one_out_rows,
            },
            "bootstrap": {
                "iterations": len(bootstrap_values),
                "metric": "ordinal_concordance",
                "mean": mean(bootstrap_values) if bootstrap_values else None,
                "p05": percentile(bootstrap_values, 0.05),
                "p50": percentile(bootstrap_values, 0.50),
                "p95": percentile(bootstrap_values, 0.95),
            },
            "permutation": permutation_summary,
            "drop_the_verified_case": drop_verified_metrics,
            "counterfactual_blocker_table": counterfactual_rows,
            "attack_family_summary": attack_family_rows,
        }
        write_json(task_dir / "uncertainty_summary.json", uncertainty_summary)

        research_seeds = maybe_make_research_seed(robustness_rows, leave_one_out_rows, sensitivity_rows)
        if research_seeds:
            if len(research_seeds) == 1:
                write_json(task_dir / "research_seed.json", research_seeds[0])
            else:
                write_json(task_dir / "research_seeds.json", research_seeds)

        best_model = max(
            robustness_rows,
            key=lambda row: (
                float(row["ordinal_concordance"]),
                float(row["macro_f1"]),
                float(row["balanced_accuracy"]),
            ),
        )
        results = {
            "status": "success",
            "generated_at": generated_at,
            "task_dir": str(task_dir),
            "resolved_inputs": {key: str(path) for key, path in paths.items()},
            "case_count": len(rows),
            "outcome_counts": dict(outcome_counts),
            "default_thresholds": {
                "attempted_threshold": DEFAULT_ATTEMPTED_THRESHOLD,
                "verified_threshold": DEFAULT_VERIFIED_THRESHOLD,
            },
            "best_baseline_model": best_model["model"],
            "primary_original_equal_metrics": next(row for row in robustness_rows if row["model"] == "original_equal_score"),
            "primary_original_necessity_metrics": next(row for row in robustness_rows if row["model"] == "original_necessity_score"),
            "uncertainty_summary_path": "uncertainty_summary.json",
            "outputs": {
                "robustness_metrics_csv": "robustness_metrics.csv",
                "baseline_comparison_csv": "baseline_comparison.csv",
                "weight_threshold_sensitivity_csv": "weight_threshold_sensitivity.csv",
                "uncertainty_summary_json": "uncertainty_summary.json",
            },
        }
        if research_seeds:
            results["research_seeds"] = research_seeds
        write_json(task_dir / "results.json", results)
        safe_print(json.dumps({"status": "success", "case_count": len(rows), "best_model": best_model["model"]}, sort_keys=True))
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": generated_at,
            "task_dir": str(task_dir),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(task_dir / "results.json", error_payload)
        safe_print(json.dumps({"status": "error", "error_type": type(exc).__name__, "error_message": str(exc)}, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())