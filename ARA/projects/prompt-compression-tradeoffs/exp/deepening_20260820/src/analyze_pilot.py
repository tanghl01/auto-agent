#!/usr/bin/env python3
"""Validate and aggregate the frozen 2x2 prompt-compression pilot."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


EXPECTED_RECORDS = 2 * 2 * 32 * 7


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def paired_interval(differences: list[float], seed: int, replicates: int = 5000) -> dict:
    rng = random.Random(seed)
    boot = [
        mean([differences[rng.randrange(len(differences))] for _ in differences])
        for _ in range(replicates)
    ]
    return {
        "mean": mean(differences),
        "ci_low": percentile(boot, 0.025),
        "ci_high": percentile(boot, 0.975),
        "replicates": replicates,
    }


def aggregate(rows: list[dict]) -> list[dict]:
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[
            (
                row["model_id"],
                row["task"],
                row["method"],
                row["target_retained_fraction"],
            )
        ].append(row)
    output = []
    for (model, task, method, retained), members in sorted(grouped.items()):
        quality_key = "token_f1" if task == "context_qa" else "rouge_l"
        output.append(
            {
                "model_id": model,
                "task": task,
                "method": method,
                "target_retained_fraction": retained,
                "n": len(members),
                "quality_metric": quality_key,
                "mean_quality": mean([row[quality_key] for row in members]),
                "mean_answer_input_tokens": mean(
                    [row["answer_input_tokens"] for row in members]
                ),
                "mean_total_answer_tokens": mean(
                    [row["answer_input_tokens"] + row["answer_output_tokens"] for row in members]
                ),
                "mean_latency_seconds": mean([row["latency_seconds"] for row in members]),
                "mean_realized_retained_fraction": mean(
                    [row["realized_retained_fraction"] for row in members]
                ),
                "maximum_peak_gpu_memory_bytes": max(
                    row["peak_gpu_memory_bytes"] for row in members
                ),
            }
        )
    return output


def pareto_front(rows: list[dict]) -> list[dict]:
    front = []
    for candidate in rows:
        dominated = any(
            other["mean_total_answer_tokens"] <= candidate["mean_total_answer_tokens"]
            and other["mean_quality"] >= candidate["mean_quality"]
            and (
                other["mean_total_answer_tokens"] < candidate["mean_total_answer_tokens"]
                or other["mean_quality"] > candidate["mean_quality"]
            )
            for other in rows
            if other is not candidate
        )
        if not dominated:
            front.append(
                {
                    "method": candidate["method"],
                    "target_retained_fraction": candidate["target_retained_fraction"],
                    "mean_quality": candidate["mean_quality"],
                    "mean_total_answer_tokens": candidate["mean_total_answer_tokens"],
                }
            )
    return sorted(front, key=lambda row: row["mean_total_answer_tokens"])


def analyze(payload: dict) -> dict:
    rows = payload["records"]
    keys = {
        (
            row["model_id"],
            row["task"],
            row["example_id"],
            row["method"],
            row["target_retained_fraction"],
        )
        for row in rows
    }
    errors = []
    if payload.get("status") != "ok":
        errors.append("run status is not ok")
    if payload.get("evidence_mode") != "exploratory_pilot":
        errors.append("run is not labeled exploratory_pilot")
    if len(rows) != EXPECTED_RECORDS:
        errors.append(f"expected {EXPECTED_RECORDS} records, found {len(rows)}")
    if len(keys) != len(rows):
        errors.append("duplicate condition keys")
    if sum(row["failed_or_retried_generations"] for row in rows):
        errors.append("failed or retried generations are present")

    summaries = aggregate(rows)
    cells = sorted({(row["model_id"], row["task"]) for row in rows})
    cell_results = []
    rank_reversal_cells = 0
    for model, task in cells:
        raw = [row for row in rows if row["model_id"] == model and row["task"] == task]
        summary = [
            row for row in summaries if row["model_id"] == model and row["task"] == task
        ]
        quality_key = "token_f1" if task == "context_qa" else "rouge_l"
        baseline = {
            row["example_id"]: row[quality_key]
            for row in raw
            if row["method"] == "uncompressed"
        }
        comparisons = []
        for condition in summary:
            if condition["method"] == "uncompressed":
                continue
            members = [
                row
                for row in raw
                if row["method"] == condition["method"]
                and row["target_retained_fraction"]
                == condition["target_retained_fraction"]
            ]
            differences = [
                row[quality_key] - baseline[row["example_id"]] for row in members
            ]
            comparisons.append(
                {
                    "method": condition["method"],
                    "target_retained_fraction": condition["target_retained_fraction"],
                    "quality_delta_vs_uncompressed": paired_interval(
                        differences,
                        seed=20260820
                        + len(comparisons)
                        + sum(ord(character) for character in model + task),
                    ),
                }
            )

        reversals = []
        for retained in (0.75, 0.5, 0.25):
            matched = [
                row
                for row in summary
                if row["target_retained_fraction"] == retained
                and row["method"] != "uncompressed"
            ]
            token_winner = min(matched, key=lambda row: row["mean_total_answer_tokens"])
            quality_winner = max(matched, key=lambda row: row["mean_quality"])
            reversed_ranking = token_winner["method"] != quality_winner["method"]
            rank_reversal_cells += int(reversed_ranking)
            reversals.append(
                {
                    "target_retained_fraction": retained,
                    "token_only_winner": token_winner["method"],
                    "quality_winner": quality_winner["method"],
                    "rank_reversal": reversed_ranking,
                }
            )
        cell_results.append(
            {
                "model_id": model,
                "task": task,
                "quality_metric": quality_key,
                "pareto_front": pareto_front(summary),
                "paired_comparisons": comparisons,
                "within_budget_rankings": reversals,
            }
        )

    return {
        "schema_version": "ara.prompt-compression-pilot-analysis.v1",
        "status": "invalid" if errors else "valid",
        "evidence_mode": "exploratory_pilot",
        "errors": errors,
        "record_count": len(rows),
        "condition_summaries": summaries,
        "cell_results": cell_results,
        "go_no_go": {
            "rank_reversal_cells": rank_reversal_cells,
            "go_to_larger_exploratory_matrix": not errors and rank_reversal_cells > 0,
            "reason": "At least one fixed model-task-budget cell has different token-only and quality winners. This is an exploratory interaction signal, not confirmatory evidence.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = analyze(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": result["status"],
                "record_count": result["record_count"],
                "go_no_go": result["go_no_go"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
