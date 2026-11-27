#!/usr/bin/env python3
"""Domain-level paired uncertainty audit for the locked JSS TTC panel.

The script reads stored item-level policy/baseline decision ledgers and writes
CSV/JSON summaries. It does not issue model or verifier calls.
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[1]
IN_DIR = ROOT / "evidence" / "exp" / "revrun_20260523_fresh_panel_mechanism_audit"
OUT_DIR = ROOT / "evidence" / "exp" / "revrun_20260526_domain_uncertainty_audit"

BASELINE_FILES = {
    "fresh_matched_verifier_threshold": IN_DIR / "mechanism_unit_overlap_vs_fresh_matched_verifier_threshold.csv",
    "fresh_verifier_topk_matched_count": IN_DIR / "mechanism_unit_overlap_vs_fresh_verifier_topk_matched_count.csv",
    "fresh_verifier_cost_aware_topk_p0p025": IN_DIR / "mechanism_unit_overlap_vs_fresh_verifier_cost_aware_topk_p0p025.csv",
}


def as_bool(value: str) -> bool:
    return value.strip().lower() == "true"


def accepted_error(row: dict[str, str], prefix: str) -> int:
    accepted = as_bool(row[f"{prefix}_accepted"])
    correct_value = row[f"{prefix}_correct"].strip()
    if not accepted:
        return 0
    return 0 if correct_value.lower() == "true" else 1


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    idx = (len(ordered) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(ordered) - 1)
    frac = idx - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def ci(values: list[float]) -> tuple[float, float, float]:
    return percentile(values, 0.025), median(values), percentile(values, 0.975)


def bootstrap_error_delta(rows: list[dict[str, str]], draws: int = 5000, seed: int = 20260526) -> tuple[float, float, float]:
    if not rows:
        return float("nan"), float("nan"), float("nan")
    rng = random.Random(seed)
    n = len(rows)
    deltas: list[float] = []
    for _ in range(draws):
        policy_errors = 0
        baseline_errors = 0
        for _ in range(n):
            row = rows[rng.randrange(n)]
            policy_errors += accepted_error(row, "policy")
            baseline_errors += accepted_error(row, "baseline")
        deltas.append((policy_errors - baseline_errors) / n)
    return ci(deltas)


def summarize_rows(baseline: str, rows: list[dict[str, str]], group: str) -> dict[str, object]:
    n = len(rows)
    policy_accepts = sum(as_bool(r["policy_accepted"]) for r in rows)
    baseline_accepts = sum(as_bool(r["baseline_accepted"]) for r in rows)
    policy_errors = sum(accepted_error(r, "policy") for r in rows)
    baseline_errors = sum(accepted_error(r, "baseline") for r in rows)
    lo, med, hi = bootstrap_error_delta(rows)
    return {
        "baseline": baseline,
        "group": group,
        "n_items": n,
        "policy_accepts": policy_accepts,
        "policy_errors": policy_errors,
        "policy_risk": None if policy_accepts == 0 else policy_errors / policy_accepts,
        "baseline_accepts": baseline_accepts,
        "baseline_errors": baseline_errors,
        "baseline_risk": None if baseline_accepts == 0 else baseline_errors / baseline_accepts,
        "accepted_error_delta_per_item": (policy_errors - baseline_errors) / n if n else None,
        "accepted_error_delta_ci95": [lo, hi],
        "accepted_error_delta_median": med,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summaries: list[dict[str, object]] = []
    for baseline, path in BASELINE_FILES.items():
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        summaries.append(summarize_rows(baseline, rows, "overall"))
        for domain in sorted({r["domain"] for r in rows}):
            domain_rows = [r for r in rows if r["domain"] == domain]
            summaries.append(summarize_rows(baseline, domain_rows, domain))

    csv_path = OUT_DIR / "domain_paired_uncertainty.csv"
    with csv_path.open("w", newline="") as handle:
        fieldnames = list(summaries[0].keys())
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summaries)

    summary = {
        "schema_version": "ara.ttc.domain_uncertainty_audit.v1",
        "source_ledgers": {name: str(path.relative_to(ROOT)) for name, path in BASELINE_FILES.items()},
        "bootstrap_draws": 5000,
        "unit": "fresh-panel item within stored 540-item panel",
        "outputs": [str(csv_path.relative_to(ROOT))],
        "interpretation": [
            "Negative accepted-error deltas mean fewer accepted errors for the locked policy than for the baseline.",
            "Domain rows quantify where the accepted-error reduction occurs; they do not create a new independent panel.",
            "Rows with zero policy accepts, especially math, are abstention evidence rather than risk estimates.",
        ],
        "rows": summaries,
    }
    json_path = OUT_DIR / "domain_paired_uncertainty_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"csv": str(csv_path), "json": str(json_path), "rows": len(summaries)}, indent=2))


if __name__ == "__main__":
    main()
