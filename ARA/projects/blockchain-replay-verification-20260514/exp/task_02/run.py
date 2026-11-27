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
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


def safe_print(*args, **kwargs) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def normalize_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def normalize_bool(value) -> bool:
    text = normalize_text(value).lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n", ""}:
        return False
    return False


def split_blockers(value: str) -> List[str]:
    text = normalize_text(value)
    if not text:
        return []
    return [part.strip() for part in text.split("|") if part.strip()]


def load_rows(csv_path: Path) -> List[Dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def coarse_status_label(row: Dict[str, str]) -> str:
    status = normalize_text(row.get("current_replay_status"))
    if status:
        return status
    impl = normalize_text(row.get("implementation_status"))
    if impl == "implemented_verified":
        return "verified"
    if impl == "implemented_failed":
        return "failed"
    if impl == "not_implemented":
        return "no_test"
    return "unknown"


def blocker_baseline_label(row: Dict[str, str]) -> str:
    primary = normalize_text(row.get("primary_blocker_label"))
    if primary:
        return primary

    status = coarse_status_label(row)
    blockers = split_blockers(row.get("blocker_labels", ""))
    if status == "verified":
        return "verified_no_blocker"
    if len(blockers) == 1:
        return blockers[0]
    if blockers:
        return "ambiguous_multi_blocker"
    return "unlabeled_blocker"


def detailed_next_action(row: Dict[str, str]) -> str:
    status = coarse_status_label(row)
    replay_scope = normalize_text(row.get("replay_scope"))
    blockers = set(split_blockers(row.get("blocker_labels", "")))
    primary = normalize_text(row.get("primary_blocker_label"))
    event_card_poc_status = normalize_text(row.get("event_card_poc_status")).lower()

    if status == "verified":
        return "preserve_verified_replay_and_extract_invariants"

    if status == "no_test":
        if replay_scope == "non_evm_out_of_scope":
            return "build_or_scope_non_evm_harness"
        if replay_scope == "multi_chain_or_complex_evm":
            return "design_multichain_replay_harness"
        return "implement_evm_replay_test"

    if status == "failed":
        if "rpc_database_error" in blockers:
            return "switch_or_upgrade_archive_rpc_provider"
        if "archive_state_unavailable" in blockers and primary == "archive_state_unavailable":
            return "secure_archive_state_access"
        if "replay_assertion_or_execution_failure" in blockers or primary == "replay_assertion_or_execution_failure":
            if "implemented in " in event_card_poc_status:
                return "debug_replay_assertions_or_execution"
            return "triage_test_logic_vs_infra_failure"
        if "archive_state_unavailable" in blockers:
            return "triage_archive_access_vs_test_logic"
        return "manual_failure_triage"

    return "manual_case_triage"


def baseline_action_mapping() -> Dict[str, Dict[str, str]]:
    return {
        "baseline_1_status": {
            "verified": "preserve_verified_replay_and_extract_invariants",
            "failed": "debug_failed_replay",
            "no_test": "implement_missing_replay_coverage",
            "unknown": "manual_case_triage",
        },
        "baseline_2_blocker": {
            "replay_test_not_implemented": "implement_missing_replay_coverage",
            "archive_state_unavailable": "secure_archive_state_access",
            "rpc_database_error": "switch_or_upgrade_archive_rpc_provider",
            "replay_assertion_or_execution_failure": "debug_replay_assertions_or_execution",
            "verified_no_blocker": "preserve_verified_replay_and_extract_invariants",
            "ambiguous_multi_blocker": "manual_failure_triage",
            "unlabeled_blocker": "manual_case_triage",
        },
    }


def granular_state_signature(row: Dict[str, str]) -> str:
    keys = [
        "implementation_status",
        "current_replay_status",
        "primary_blocker_label",
        "blocker_labels",
        "replay_scope",
        "chain",
        "has_replay_test",
        "needs_archive_rpc",
        "needs_replay_logic",
        "needs_non_evm_harness",
    ]
    payload = {key: normalize_text(row.get(key)) for key in keys if key in row}
    return json.dumps(payload, sort_keys=True)


def count_distinguishable_pairs(labels: List[str]) -> Tuple[int, int]:
    total_pairs = 0
    distinguishable = 0
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            total_pairs += 1
            if labels[i] != labels[j]:
                distinguishable += 1
    return distinguishable, total_pairs


def actionability_metrics(
    rows: List[Dict[str, str]],
    label_key: str,
    mapping: Dict[str, str],
) -> Dict[str, object]:
    baseline_actions = []
    detailed_actions = []
    matches = 0
    label_to_detailed_actions: Dict[str, Counter] = defaultdict(Counter)

    for row in rows:
        label = row[label_key]
        baseline_action = mapping.get(label, "manual_case_triage")
        detailed_action = row["detailed_next_action"]
        baseline_actions.append(baseline_action)
        detailed_actions.append(detailed_action)
        if baseline_action == detailed_action:
            matches += 1
        label_to_detailed_actions[label][detailed_action] += 1

    remediation_ambiguity = {
        label: {
            "distinct_detailed_actions": len(counter),
            "detailed_action_counts": dict(sorted(counter.items())),
        }
        for label, counter in sorted(label_to_detailed_actions.items())
    }

    return {
        "unique_actions_supported": len(set(baseline_actions)),
        "baseline_actions": sorted(set(baseline_actions)),
        "action_match_cases": matches,
        "actionability_proxy": matches / len(rows) if rows else 0.0,
        "remediation_ambiguity_by_label": remediation_ambiguity,
        "detailed_action_support": dict(sorted(Counter(detailed_actions).items())),
    }


def collapse_metrics(rows: List[Dict[str, str]], label_key: str) -> Dict[str, object]:
    label_to_signatures: Dict[str, Counter] = defaultdict(Counter)
    label_to_cases: Dict[str, List[str]] = defaultdict(list)

    for row in rows:
        label = row[label_key]
        signature = row["granular_state_signature"]
        case_name = normalize_text(row.get("canonical_name")) or normalize_text(row.get("case_id"))
        label_to_signatures[label][signature] += 1
        label_to_cases[label].append(case_name)

    materially_collapsed_labels = []
    total_extra_states = 0
    for label, counter in sorted(label_to_signatures.items()):
        unique_states = len(counter)
        if unique_states > 1:
            materially_collapsed_labels.append(
                {
                    "label": label,
                    "cases": label_to_cases[label],
                    "unique_underlying_states": unique_states,
                    "assigned_cases": len(label_to_cases[label]),
                }
            )
            total_extra_states += unique_states - 1

    return {
        "materially_collapsed_label_count": len(materially_collapsed_labels),
        "collapse_proxy": total_extra_states / len(rows) if rows else 0.0,
        "materially_collapsed_labels": materially_collapsed_labels,
    }


def write_baseline_labels(path: Path, rows: List[Dict[str, str]]) -> None:
    fieldnames = [
        "case_id",
        "canonical_name",
        "canonical_slug",
        "chain",
        "replay_scope",
        "current_replay_status",
        "primary_blocker_label",
        "blocker_labels",
        "baseline_1_status",
        "baseline_2_blocker",
        "baseline_1_action",
        "baseline_2_action",
        "detailed_next_action",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def build_confusion_notes(rows: List[Dict[str, str]], metrics: Dict[str, object]) -> str:
    label_counts_status = Counter(row["baseline_1_status"] for row in rows)
    label_counts_blocker = Counter(row["baseline_2_blocker"] for row in rows)
    lines = []
    lines.append("# Baseline Confusion Notes")
    lines.append("")
    lines.append("## Overview")
    lines.append(
        "The coarse status baseline cleanly covers all cases, but it compresses several operationally different remediation paths into the same label."
    )
    lines.append(
        "The blocker-field baseline exposes more implementation detail than status alone, but it still inherits contradictions and omits scope distinctions for not-yet-implemented cases."
    )
    lines.append("")
    lines.append("## Baseline 1: Coarse Replay Status")
    for label, count in sorted(label_counts_status.items()):
        lines.append(f"- `{label}`: {count} cases")
    lines.append(
        "- `no_test` collapses at least three materially different states: EVM cases that mainly need a replay test, non-EVM incidents that need a new harness, and Balancer V2 which requires a multi-chain or complex-EVM setup."
    )
    lines.append(
        "- `failed` collapses BonqDAO and Lendf.Me even though BonqDAO is dominated by Polygon archive access, while Lendf.Me presents a replay execution/assertion failure signature."
    )
    lines.append("")
    lines.append("## Baseline 2: Existing Blocker Field")
    for label, count in sorted(label_counts_blocker.items()):
        lines.append(f"- `{label}`: {count} cases")
    lines.append(
        "- `replay_test_not_implemented` absorbs nine cases, but those cases span standard EVM backlog, non-EVM out-of-scope work, and multi-chain harness design."
    )
    lines.append(
        "- The blocker baseline distinguishes BonqDAO (`archive_state_unavailable`) from Lendf.Me (`replay_assertion_or_execution_failure`), so it is more specific than the status baseline for implemented failures."
    )
    lines.append(
        "- The blocker baseline still misses secondary blockers such as BonqDAO's `rpc_database_error` because the primary blocker field only carries one headline label."
    )
    lines.append("")
    lines.append("## Named Collapse Cases")
    lines.append(
        "- Euler Finance: the case is `verified`, but `blocker_labels` still contains `archive_state_unavailable` while `primary_blocker_label` is blank. Any blocker-only baseline must either override the verified outcome or invent a special no-blocker label."
    )
    lines.append(
        "- BonqDAO & AllianceBlock: the coarse status baseline only says `failed`, masking that the immediate remediation is archive-grade Polygon state access rather than replay logic work."
    )
    lines.append(
        "- Lendf.Me: the primary blocker is `replay_assertion_or_execution_failure`, but the multi-label blocker field also carries `archive_state_unavailable`, so the blocker evidence itself is internally mixed."
    )
    lines.append("")
    lines.append("## Metric Highlights")
    status_metrics = metrics["baseline_1_status"]
    blocker_metrics = metrics["baseline_2_blocker"]
    lines.append(
        f"- Status specificity proxy: {status_metrics['specificity_proxy']:.4f} pairwise distinguishability; blocker specificity proxy: {blocker_metrics['specificity_proxy']:.4f}."
    )
    lines.append(
        f"- Status actionability proxy: {status_metrics['actionability_proxy']:.4f}; blocker actionability proxy: {blocker_metrics['actionability_proxy']:.4f}."
    )
    return "\n".join(lines) + "\n"


def derive_metrics(rows: List[Dict[str, str]]) -> Dict[str, object]:
    action_maps = baseline_action_mapping()
    metrics: Dict[str, object] = {}

    for baseline_key in ["baseline_1_status", "baseline_2_blocker"]:
        labels = [row[baseline_key] for row in rows]
        label_counts = Counter(labels)
        distinguishable_pairs, total_pairs = count_distinguishable_pairs(labels)
        base = {
            "coverage_cases": len([label for label in labels if normalize_text(label)]),
            "coverage_fraction": (
                len([label for label in labels if normalize_text(label)]) / len(rows) if rows else 0.0
            ),
            "distinct_labels": len(label_counts),
            "assigned_cases": len(rows),
            "label_counts": dict(sorted(label_counts.items())),
            "distinguishable_case_pairs": distinguishable_pairs,
            "total_case_pairs": total_pairs,
            "specificity_proxy": distinguishable_pairs / total_pairs if total_pairs else 0.0,
        }
        action_metrics = actionability_metrics(rows, baseline_key, action_maps[baseline_key])
        collapse = collapse_metrics(rows, baseline_key)
        base.update(action_metrics)
        base.update(collapse)
        metrics[baseline_key] = base
    return metrics


def derive_research_seeds(rows: List[Dict[str, str]]) -> List[Dict[str, object]]:
    seeds = []

    euler = next((row for row in rows if normalize_text(row.get("canonical_name")) == "Euler Finance"), None)
    if euler and coarse_status_label(euler) == "verified" and "archive_state_unavailable" in set(
        split_blockers(euler.get("blocker_labels", ""))
    ):
        seeds.append(
            {
                "title": "Verified replay with residual blocker provenance in Euler",
                "summary": "Euler is marked as a verified replay, but the blocker field lineage still carries archive-state unavailability. This suggests blocker provenance can lag final replay outcomes and may contaminate blocker-supervised baselines.",
                "seed_type": "data_contradiction",
                "trigger": "A verified case retained a blocker label that normally implies replay failure or missing infrastructure.",
                "follow_up_questions": [
                    "How often do blocker annotations persist after a replay becomes verified?",
                    "Should blocker provenance be time-scoped instead of case-scoped in the taxonomy?",
                    "Does this contradiction bias blocker-conditioned evaluation against mature replay implementations?",
                ],
                "tags": ["taxonomy", "label_noise", "replay-status", "blocker-provenance"],
                "confidence": "medium",
                "evidence_paths": [
                    "baseline_labels.csv",
                    "baseline_confusion_notes.md",
                    "../task_01/normalized_cases.csv",
                ],
            }
        )

    return seeds


def write_json(path: Path, payload: object) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    input_csv = project_dir.parent / "task_01" / "normalized_cases.csv"
    output_labels = project_dir / "baseline_labels.csv"
    output_metrics = project_dir / "baseline_metrics.json"
    output_notes = project_dir / "baseline_confusion_notes.md"
    output_results = project_dir / "results.json"
    output_seed = project_dir / "research_seed.json"

    safe_print(f"[baseline] project_dir={project_dir}")
    safe_print(f"[baseline] input_csv={input_csv}")

    if not input_csv.exists():
        raise FileNotFoundError(f"Required input not found: {input_csv}")

    rows = load_rows(input_csv)
    if not rows:
        raise ValueError(f"Input CSV is empty: {input_csv}")

    safe_print(f"[baseline] loaded_rows={len(rows)}")
    safe_print(f"[baseline] detected_columns={len(rows[0].keys())}")

    action_maps = baseline_action_mapping()
    for row in rows:
        row["baseline_1_status"] = coarse_status_label(row)
        row["baseline_2_blocker"] = blocker_baseline_label(row)
        row["baseline_1_action"] = action_maps["baseline_1_status"].get(
            row["baseline_1_status"], "manual_case_triage"
        )
        row["baseline_2_action"] = action_maps["baseline_2_blocker"].get(
            row["baseline_2_blocker"], "manual_case_triage"
        )
        row["detailed_next_action"] = detailed_next_action(row)
        row["granular_state_signature"] = granular_state_signature(row)

    safe_print("[baseline] writing baseline_labels.csv")
    write_baseline_labels(output_labels, rows)

    safe_print("[baseline] deriving metrics")
    metrics = derive_metrics(rows)
    write_json(output_metrics, metrics)

    safe_print("[baseline] writing confusion notes")
    confusion_notes = build_confusion_notes(rows, metrics)
    output_notes.write_text(confusion_notes, encoding="utf-8")

    research_seeds = derive_research_seeds(rows)
    if research_seeds:
        seed_payload: object = research_seeds[0] if len(research_seeds) == 1 else research_seeds
        safe_print("[baseline] writing research seed")
        write_json(output_seed, seed_payload)

    results = {
        "task": "coarse_label_baseline_construction",
        "status": "success",
        "input_path": str(input_csv.relative_to(project_dir.parent)),
        "output_paths": {
            "baseline_labels_csv": output_labels.name,
            "baseline_metrics_json": output_metrics.name,
            "baseline_confusion_notes_md": output_notes.name,
            "results_json": output_results.name,
        },
        "case_count": len(rows),
        "metrics": metrics,
    }
    if research_seeds:
        results["research_seed"] = research_seeds[0] if len(research_seeds) == 1 else research_seeds
        results["output_paths"]["research_seed_json"] = output_seed.name

    safe_print("[baseline] writing results.json")
    write_json(output_results, results)
    safe_print("[baseline] complete")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "task": "coarse_label_baseline_construction",
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            results_path = Path(__file__).resolve().parent / "results.json"
            write_json(results_path, error_payload)
        except Exception:
            pass
        safe_print(f"[baseline] error: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise