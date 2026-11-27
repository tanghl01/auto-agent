#!/usr/bin/env python3
"""Read-only inventory of the starting evidence for the seven-paper portfolio."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def json_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def missingness_inventory() -> dict:
    base = ROOT / "projects/umbrellascreen-20260419-02-reliability-failure-modes-in-tabular-uncertainty"
    manifest = json.loads(
        (base / "exp/task_01/datasets/manifest.json").read_text(encoding="utf-8")
    )
    datasets = manifest["datasets"]
    missing = [float(item["quality_stats"]["missing_fraction"]) for item in datasets]
    return {
        "dataset_count": len(datasets),
        "datasets_with_natural_missingness": sum(value > 0 for value in missing),
        "maximum_natural_missing_fraction": max(missing, default=0.0),
        "raw_dataset_payloads_in_project": len(
            list((base / "exp/task_01/datasets").glob("**/*.arff"))
        ),
        "gate": "blocked_requires_explicit_mask_generation_or_new_naturally_missing_data",
    }


def failure_inventory() -> dict:
    base = ROOT / "projects/broadscreen-20260419-01-seed-bank-guided-idea-generation-from-failed-exp"
    failures = json_rows(base / "exp/task_01/failures_raw.jsonl")
    problems = json_rows(base / "exp/task_01/problems.jsonl")
    topics = {row.get("topic") for row in problems if row.get("topic")}
    sources = {row.get("source_url") for row in failures if row.get("source_url")}
    source_types = Counter(row.get("source_type", "unknown") for row in failures)
    return {
        "failure_records": len(failures),
        "distinct_failure_sources": len(sources),
        "problem_records": len(problems),
        "distinct_problem_topics": len(topics),
        "failure_source_types": dict(sorted(source_types.items())),
        "required_failure_records": 500,
        "required_distinct_problems": 150,
        "gate": "blocked_corpus_below_scale_and_not_double_annotated",
    }


def defi_inventory() -> dict:
    base = ROOT / "projects/blockchain-incident-readiness-20260514"
    cases = csv_rows(base / "exp/task_01/canonical_cases.csv")
    distinct_hashes = {row.get("sha256") for row in cases if row.get("sha256")}
    unresolved = sum(row.get("linkage_status") != "resolved" for row in cases)
    return {
        "canonical_case_rows": len(cases),
        "distinct_saved_source_hashes": len(distinct_hashes),
        "unresolved_or_fallback_linkages": unresolved,
        "independent_replay_receipts": 0,
        "required_reconciled_incidents": 100,
        "required_replay_attempts": 20,
        "gate": "blocked_identity_table_not_fit_for_scoring",
    }


def triage_inventory() -> dict:
    base = ROOT / "projects/umbrellascreen-20260419-01-automated-research-pipeline-methodology-using-fa"
    rows = csv_rows(base / "exp/task_01/trace_dataset.csv")
    projects = {row.get("project") for row in rows if row.get("project")}
    return {
        "retrospective_trace_rows": len(rows),
        "retrospective_projects": len(projects),
        "qualifying_prospective_traces": 0,
        "required_prospective_projects_before_modeling": 100,
        "required_fresh_confirmatory_projects": 30,
        "gate": "blocked_prospective_collection_not_started",
    }


def prompt_inventory() -> dict:
    base = ROOT / "projects/prompt-compression-tradeoffs"
    rows = csv_rows(base / "exp/revrun_20260426_094028_r01_task_03/final_summary_table.csv")
    return {
        "existing_tasks": sorted({row["task"] for row in rows}),
        "existing_methods": sorted({row["method"] for row in rows}),
        "existing_budget_bins": sorted({row["budget_bin"] for row in rows}),
        "existing_model_family_count": 0,
        "gate": "pilot_ready_but_requires_two_version_pinned_model_families",
    }


def accepted_risk_inventory() -> dict:
    base = ROOT / "projects/conformal-ttc-risk-control-20260521"
    response_path = (
        base
        / "evidence/exp/revrun_20260526_independent_panel_60/artifacts/tasks/materialize_real_outputs/response_matrix.jsonl"
    )
    rows = json_rows(response_path)
    return {
        "response_rows": len(rows),
        "distinct_items": len({row.get("item_id") for row in rows}),
        "domains": sorted({row.get("domain") for row in rows if row.get("domain")}),
        "source_datasets": sorted(
            {row.get("source_dataset") for row in rows if row.get("source_dataset")}
        ),
        "new_prospective_items": 0,
        "gate": "blocked_new_open_model_panel_not_frozen",
    }


def finite_threshold_inventory() -> dict:
    base = ROOT / "projects/entropy-threshold-calibration-20260414"
    task_plan = json.loads((base / "exp/task_plan.json").read_text(encoding="utf-8"))
    return {
        "existing_task_plan_present": True,
        "existing_task_count": len(task_plan.get("tasks", [])),
        "exact_finite_population_theorem_present": False,
        "gate": "blocked_select_provable_novel_theorem_route",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = {
        "schema_version": "ara.seven-paper-starting-assets.v1",
        "audit_date": "2026-08-20",
        "mode": "read_only_inventory",
        "papers": {
            "20260414aiuncertainty0002": finite_threshold_inventory(),
            "20260419airesearch0001": failure_inventory(),
            "20260419airesearch0004": triage_inventory(),
            "20260419aiuncertainty0008": missingness_inventory(),
            "20260305aillm0002": prompt_inventory(),
            "20260514csblockchain0002": defi_inventory(),
            "20260524severification0001": accepted_risk_inventory(),
        },
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
