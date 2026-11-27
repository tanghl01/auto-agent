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
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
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


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text


def normalize_slug_label(value: Any) -> str:
    text = clean_text(value).lower().replace("_", "-").replace(" ", "-")
    while "--" in text:
        text = text.replace("--", "-")
    return text.strip("-")


def normalize_outcome(value: Any) -> str:
    text = normalize_slug_label(value)
    outcome_map = {
        "blocked_archive_state": "blocked-archive-state",
        "failed_replay_logic": "failed-replay-logic",
        "not_implemented": "not-implemented",
    }
    return outcome_map.get(text, text or "unknown-outcome")


def normalize_attack_family(value: Any) -> str:
    text = normalize_slug_label(value)
    if not text:
        return ""
    synonym_map = {
        "flashloan": "flash-loan",
        "flash-loan-governance-attack": "flash-loan-governance",
        "contract_bug": "contract-bug",
        "logic_bug": "logic-bug",
        "oracle_manipulation": "oracle-manipulation",
    }
    text = synonym_map.get(text, text)

    # Explicit deterministic sparsity-collapse rules.
    collapse_map = {
        "logic-bug": "contract-bug",
    }
    return collapse_map.get(text, text)


def coerce_float(value: Any) -> float | None:
    text = clean_text(value).replace(",", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def load_csv_rows(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = []
        for row in reader:
            rows.append({key: clean_text(value) for key, value in row.items()})
    return rows, fieldnames


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def relative_to_task(path: Path, task_dir: Path) -> str:
    try:
        return str(path.resolve().relative_to(task_dir.resolve().parent))
    except Exception:
        return str(path)


def derive_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "incident_csv": exp_dir / "task_01" / "cleaned_incident_table.csv",
        "replay_csv": exp_dir / "task_01" / "cleaned_replay_results.csv",
        "per_case_csv": task_dir / "baseline_per_case_table.csv",
        "family_summary_csv": task_dir / "family_purity_summary.csv",
        "contingency_csv": task_dir / "family_vs_outcome_contingency.csv",
        "results_json": task_dir / "results.json",
        "research_seed_json": task_dir / "research_seed.json",
        "research_seeds_json": task_dir / "research_seeds.json",
    }


def index_incidents(
    incident_rows: list[dict[str, str]],
) -> tuple[dict[str, list[dict[str, str]]], dict[tuple[str, str], list[dict[str, str]]]]:
    by_case_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_slug_chain: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in incident_rows:
        stable_case_id = clean_text(row.get("stable_case_id"))
        if stable_case_id:
            by_case_id[stable_case_id].append(row)
        slug = clean_text(row.get("matched_replay_slug") or row.get("incident_slug") or row.get("protocol_slug"))
        chain = normalize_slug_label(row.get("chain_normalized"))
        if slug:
            by_slug_chain[(slug, chain)].append(row)
    return by_case_id, by_slug_chain


def pick_incident_match(
    replay_row: dict[str, str],
    incident_by_case_id: dict[str, list[dict[str, str]]],
    incident_by_slug_chain: dict[tuple[str, str], list[dict[str, str]]],
) -> tuple[dict[str, str] | None, str, bool]:
    stable_case_id = clean_text(replay_row.get("stable_case_id"))
    if stable_case_id and stable_case_id in incident_by_case_id:
        matches = incident_by_case_id[stable_case_id]
        return matches[0], "stable_case_id", len(matches) > 1

    slug = clean_text(replay_row.get("incident_slug") or replay_row.get("slug"))
    chain = normalize_slug_label(replay_row.get("chain_normalized") or replay_row.get("chain"))
    fallback_key = (slug, chain)
    if slug and fallback_key in incident_by_slug_chain:
        matches = incident_by_slug_chain[fallback_key]
        return matches[0], "incident_slug+chain_normalized", len(matches) > 1

    fallback_key = (slug, "")
    if slug and fallback_key in incident_by_slug_chain:
        matches = incident_by_slug_chain[fallback_key]
        return matches[0], "incident_slug", len(matches) > 1

    return None, "unmatched", False


def resolve_family(
    replay_row: dict[str, str],
    incident_row: dict[str, str] | None,
) -> tuple[str, str, str, str, bool]:
    replay_family_raw = clean_text(
        replay_row.get("attack_family_normalized") or replay_row.get("attack_family")
    )
    incident_family_raw = clean_text(
        (incident_row or {}).get("attack_family_normalized")
        or (incident_row or {}).get("attack_family")
    )
    replay_family = normalize_attack_family(replay_family_raw)
    incident_family = normalize_attack_family(incident_family_raw)

    if replay_family:
        selected = replay_family
        source = "replay_attack_family"
    elif incident_family:
        selected = incident_family
        source = "incident_attack_family"
    else:
        selected = "unknown"
        source = "unknown"

    disagreement = bool(replay_family and incident_family and replay_family != incident_family)
    return selected, source, replay_family, incident_family, disagreement


def family_summary_rows(
    contingency: dict[str, Counter[str]],
    family_sources: dict[str, Counter[str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    total_cases = 0
    dominant_sum = 0
    pure_count = 0
    mixed_count = 0
    weighted_gini_total = 0.0

    ordered_families = sorted(contingency)
    for family in ordered_families:
        counts = contingency[family]
        case_count = sum(counts.values())
        total_cases += case_count
        nonzero_outcomes = {outcome: count for outcome, count in counts.items() if count > 0}
        dominant_outcome, dominant_count = sorted(
            nonzero_outcomes.items(), key=lambda item: (-item[1], item[0])
        )[0]
        purity = dominant_count / case_count if case_count else 0.0
        ambiguity_count = len(nonzero_outcomes)
        is_mixed = ambiguity_count > 1
        if is_mixed:
            mixed_count += 1
        else:
            pure_count += 1
        dominant_sum += dominant_count

        squared_sum = 0.0
        for count in nonzero_outcomes.values():
            p = count / case_count
            squared_sum += p * p
        gini_impurity = 1.0 - squared_sum
        weighted_gini_total += gini_impurity * case_count

        source_counter = family_sources.get(family, Counter())
        top_source = ""
        top_source_count = 0
        if source_counter:
            top_source, top_source_count = sorted(
                source_counter.items(), key=lambda item: (-item[1], item[0])
            )[0]

        rows.append(
            {
                "attack_family": family,
                "case_count": case_count,
                "dominant_outcome": dominant_outcome,
                "dominant_outcome_count": dominant_count,
                "purity": round(purity, 6),
                "ambiguity_count": ambiguity_count,
                "mixed_outcome_group": str(is_mixed),
                "gini_impurity": round(gini_impurity, 6),
                "family_source_mode": top_source,
                "family_source_mode_count": top_source_count,
            }
        )

    macro_purity = (
        sum(float(row["purity"]) for row in rows) / len(rows) if rows else 0.0
    )
    partition_purity = dominant_sum / total_cases if total_cases else 0.0
    weighted_gini_impurity = weighted_gini_total / total_cases if total_cases else 0.0

    metrics = {
        "family_group_count": len(rows),
        "pure_family_group_count": pure_count,
        "mixed_family_group_count": mixed_count,
        "partition_purity": partition_purity,
        "macro_family_purity": macro_purity,
        "weighted_gini_impurity": weighted_gini_impurity,
    }
    return rows, metrics


def build_research_seeds(results: dict[str, Any]) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    partition_metrics = results.get("partition_metrics", {})
    disagreement_count = results.get("taxonomy_disagreement", {}).get("case_count", 0)
    mixed_count = partition_metrics.get("mixed_family_group_count", 0)
    partition_purity = partition_metrics.get("partition_purity", 0.0)
    if mixed_count > 0 or disagreement_count > 0 or partition_purity < 0.8:
        seeds.append(
            {
                "title": "Attack-family labels provide weak separation of replay outcomes",
                "summary": (
                    "The realized replay corpus contains mixed-outcome family groups, and several "
                    "cases disagree between replay-side and incident-side family labels even after "
                    "deterministic normalization."
                ),
                "seed_type": "broken_assumption",
                "trigger": {
                    "partition_purity": partition_purity,
                    "mixed_family_group_count": mixed_count,
                    "taxonomy_disagreement_case_count": disagreement_count,
                    "disagreement_case_ids": results.get("taxonomy_disagreement", {}).get(
                        "stable_case_ids", []
                    ),
                },
                "follow_up_questions": [
                    "Do replay outcomes align more strongly with blocker categories or chain support than with exploit family alone?",
                    "Should a separate taxonomy distinguish exploit mechanism from engineering replay prerequisites?",
                ],
                "tags": [
                    "blockchain-security",
                    "defi-incidents",
                    "taxonomy",
                    "replay-evaluation",
                    "baseline",
                ],
                "confidence": "medium",
                "evidence_paths": [
                    "baseline_per_case_table.csv",
                    "family_purity_summary.csv",
                    "family_vs_outcome_contingency.csv",
                    "results.json",
                ],
            }
        )
    return seeds


def main() -> int:
    paths = derive_paths()
    safe_print("Loading task inputs...")

    missing = [str(path) for key, path in paths.items() if key.endswith("_csv") and "task_01" in str(path) and not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required input files: {missing}")

    incident_rows, incident_columns = load_csv_rows(paths["incident_csv"])
    replay_rows, replay_columns = load_csv_rows(paths["replay_csv"])
    safe_print(f"Loaded {len(incident_rows)} normalized incidents and {len(replay_rows)} replay rows.")

    incident_by_case_id, incident_by_slug_chain = index_incidents(incident_rows)

    per_case_rows: list[dict[str, Any]] = []
    contingency: dict[str, Counter[str]] = defaultdict(Counter)
    family_sources: dict[str, Counter[str]] = defaultdict(Counter)
    outcome_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    family_source_counts: Counter[str] = Counter()
    match_method_counts: Counter[str] = Counter()
    disagreement_case_ids: list[str] = []
    unmatched_case_ids: list[str] = []
    ambiguous_incident_cases = 0

    safe_print("Resolving incident joins and attack-family assignments...")
    for replay_row in replay_rows:
        incident_row, match_method, is_ambiguous = pick_incident_match(
            replay_row,
            incident_by_case_id,
            incident_by_slug_chain,
        )
        match_method_counts[match_method] += 1
        if is_ambiguous:
            ambiguous_incident_cases += 1

        if incident_row is None:
            unmatched_case_ids.append(clean_text(replay_row.get("stable_case_id")))

        selected_family, family_source, replay_family, incident_family, disagreement = resolve_family(
            replay_row,
            incident_row,
        )
        if disagreement:
            disagreement_case_ids.append(clean_text(replay_row.get("stable_case_id")))

        normalized_outcome = normalize_outcome(replay_row.get("normalized_outcome") or replay_row.get("status"))
        family_counts[selected_family] += 1
        family_source_counts[family_source] += 1
        family_sources[selected_family][family_source] += 1
        outcome_counts[normalized_outcome] += 1
        contingency[selected_family][normalized_outcome] += 1

        per_case_rows.append(
            {
                "stable_case_id": clean_text(replay_row.get("stable_case_id")),
                "incident_name": clean_text(replay_row.get("incident_name") or replay_row.get("incident")),
                "incident_slug": clean_text(replay_row.get("incident_slug") or replay_row.get("slug")),
                "chain_normalized": clean_text(replay_row.get("chain_normalized") or replay_row.get("chain")),
                "normalized_outcome": normalized_outcome,
                "selected_attack_family": selected_family,
                "family_source": family_source,
                "replay_attack_family_normalized": replay_family,
                "incident_attack_family_normalized": incident_family,
                "family_disagreement": str(disagreement),
                "incident_match_method": match_method,
                "incident_matched": str(incident_row is not None),
                "replay_status": clean_text(replay_row.get("status")),
                "blocker_category": clean_text(replay_row.get("blocker_category")),
                "verified_bool": clean_text(replay_row.get("verified_bool")),
                "loss_usd_numeric": clean_text(replay_row.get("loss_usd_numeric")),
                "fork_block_numeric": clean_text(replay_row.get("fork_block_numeric")),
            }
        )

    per_case_rows.sort(key=lambda row: row["stable_case_id"])

    all_outcomes = sorted(outcome_counts)
    contingency_rows: list[dict[str, Any]] = []
    for family in sorted(contingency):
        row: dict[str, Any] = {"attack_family": family}
        total = 0
        for outcome in all_outcomes:
            count = contingency[family].get(outcome, 0)
            row[outcome] = count
            total += count
        row["total_cases"] = total
        contingency_rows.append(row)

    family_rows, partition_metrics = family_summary_rows(contingency, family_sources)

    write_csv(
        paths["per_case_csv"],
        per_case_rows,
        [
            "stable_case_id",
            "incident_name",
            "incident_slug",
            "chain_normalized",
            "normalized_outcome",
            "selected_attack_family",
            "family_source",
            "replay_attack_family_normalized",
            "incident_attack_family_normalized",
            "family_disagreement",
            "incident_match_method",
            "incident_matched",
            "replay_status",
            "blocker_category",
            "verified_bool",
            "loss_usd_numeric",
            "fork_block_numeric",
        ],
    )
    write_csv(
        paths["family_summary_csv"],
        family_rows,
        [
            "attack_family",
            "case_count",
            "dominant_outcome",
            "dominant_outcome_count",
            "purity",
            "ambiguity_count",
            "mixed_outcome_group",
            "gini_impurity",
            "family_source_mode",
            "family_source_mode_count",
        ],
    )
    write_csv(
        paths["contingency_csv"],
        contingency_rows,
        ["attack_family", *all_outcomes, "total_cases"],
    )

    matched_cases = len(replay_rows) - len(unmatched_case_ids)
    known_family_cases = sum(1 for row in per_case_rows if row["selected_attack_family"] != "unknown")
    unknown_family_cases = len(per_case_rows) - known_family_cases

    results: dict[str, Any] = {
        "status": "success",
        "generated_at": now_iso(),
        "task_dir": str(paths["task_dir"]),
        "inputs": {
            "cleaned_incident_table": relative_to_task(paths["incident_csv"], paths["task_dir"]),
            "cleaned_replay_results": relative_to_task(paths["replay_csv"], paths["task_dir"]),
        },
        "input_schema": {
            "incident_columns": incident_columns,
            "replay_columns": replay_columns,
        },
        "case_counts": {
            "realized_replay_cases": len(replay_rows),
            "known_family_cases": known_family_cases,
            "unknown_family_cases": unknown_family_cases,
        },
        "coverage": {
            "family_assignment_rate": known_family_cases / len(per_case_rows) if per_case_rows else 0.0,
            "unknown_family_rate": unknown_family_cases / len(per_case_rows) if per_case_rows else 0.0,
        },
        "join_coverage": {
            "incident_matched_cases": matched_cases,
            "incident_match_rate": matched_cases / len(replay_rows) if replay_rows else 0.0,
            "ambiguous_incident_assignment_cases": ambiguous_incident_cases,
            "unmatched_case_ids": unmatched_case_ids,
            "match_method_counts": dict(sorted(match_method_counts.items())),
        },
        "taxonomy_disagreement": {
            "case_count": len(disagreement_case_ids),
            "case_rate": len(disagreement_case_ids) / len(replay_rows) if replay_rows else 0.0,
            "stable_case_ids": disagreement_case_ids,
        },
        "family_counts": dict(sorted(family_counts.items())),
        "family_source_counts": dict(sorted(family_source_counts.items())),
        "outcome_counts": dict(sorted(outcome_counts.items())),
        "contingency_family_vs_outcome": {
            family: {outcome: contingency[family].get(outcome, 0) for outcome in all_outcomes}
            for family in sorted(contingency)
        },
        "partition_metrics": partition_metrics,
        "outputs": {
            "per_case_baseline_table": paths["per_case_csv"].name,
            "family_purity_summary_table": paths["family_summary_csv"].name,
            "family_vs_outcome_contingency": paths["contingency_csv"].name,
            "results_json": paths["results_json"].name,
        },
    }

    research_seeds = build_research_seeds(results)
    if research_seeds:
        results["research_seeds"] = research_seeds
        with paths["research_seeds_json"].open("w", encoding="utf-8") as handle:
            json.dump(research_seeds, handle, indent=2, sort_keys=True)
            handle.write("\n")
        if paths["research_seed_json"].exists():
            paths["research_seed_json"].unlink()
    else:
        if paths["research_seed_json"].exists():
            paths["research_seed_json"].unlink()
        if paths["research_seeds_json"].exists():
            paths["research_seeds_json"].unlink()

    with paths["results_json"].open("w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, sort_keys=True)
        handle.write("\n")

    safe_print("Wrote baseline outputs:")
    safe_print(f"  - {paths['per_case_csv'].name}")
    safe_print(f"  - {paths['family_summary_csv'].name}")
    safe_print(f"  - {paths['contingency_csv'].name}")
    safe_print(f"  - {paths['results_json'].name}")
    if research_seeds:
        safe_print(f"  - {paths['research_seeds_json'].name}")
    safe_print("Completed successfully.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": now_iso(),
            "task_dir": str(Path(__file__).resolve().parent),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
        try:
            results_path = Path(__file__).resolve().parent / "results.json"
            with results_path.open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2, sort_keys=True)
                handle.write("\n")
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise SystemExit(1)