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
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def normal_ppf(p: float) -> float:
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    a = [
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    ]
    plow = 0.02425
    phigh = 1 - plow
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    if phigh < p:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    q = p - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
    ) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def binom_pmf(n: int, k: int, p: float) -> float:
    return math.comb(n, k) * (p**k) * ((1 - p) ** (n - k))


def binom_cdf(n: int, k: int, p: float) -> float:
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(binom_pmf(n, i, p) for i in range(k + 1))


def exact_binomial_ci(k: int, n: int, alpha: float = 0.05) -> dict[str, float]:
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must satisfy 0 <= k <= n")
    if k == 0:
        lower = 0.0
    else:
        target = 1 - alpha / 2
        lo, hi = 0.0, k / n
        for _ in range(200):
            mid = (lo + hi) / 2
            if binom_cdf(n, k - 1, mid) > target:
                lo = mid
            else:
                hi = mid
        lower = (lo + hi) / 2
    if k == n:
        upper = 1.0
    else:
        target = alpha / 2
        lo, hi = k / n, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if binom_cdf(n, k, mid) > target:
                lo = mid
            else:
                hi = mid
        upper = (lo + hi) / 2
    z = normal_ppf(1 - alpha / 2)
    phat = k / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    margin = (z / denom) * math.sqrt((phat * (1 - phat) / n) + (z * z / (4 * n * n)))
    return {
        "k": k,
        "n": n,
        "proportion": phat,
        "alpha": alpha,
        "method": "clopper_pearson_exact",
        "lower": lower,
        "upper": upper,
        "wilson_lower": max(0.0, center - margin),
        "wilson_upper": min(1.0, center + margin),
    }


def find_first_existing(candidates: list[Path]) -> Path:
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("No candidate paths exist:\n" + "\n".join(str(p) for p in candidates))


def resolve_inputs(script_path: Path) -> dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    project_dir = exp_dir.parent
    ancestor_dirs = [project_dir] + list(project_dir.parents)
    replay_root = find_first_existing(
        [
            ancestor / "blockchain-security" / "reports" / "replay_runs" / "20260513_152704"
            for ancestor in ancestor_dirs
        ]
    )
    evidence_csv = find_first_existing(
        [
            task_dir / "exp" / "remediation_task_01" / "corpus_evidence_table.csv",
            exp_dir / "revrun_20260514_233850_r01_task_01" / "exp" / "remediation_task_01" / "corpus_evidence_table.csv",
        ]
    )
    return {
        "task_dir": task_dir,
        "project_dir": project_dir,
        "evidence_csv": evidence_csv,
        "euler_log": replay_root / "euler-finance.replay.log",
        "bonq_log": replay_root / "bonqdao-allianceblock.replay.log",
        "lendfme_log": replay_root / "lendf-me.replay.log",
    }


def load_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def classify_log(log_path: Path, incident_slug: str) -> dict[str, Any]:
    text = log_path.read_text(encoding="utf-8", errors="replace")
    lower = text.lower()
    classification = {
        "incident_slug": incident_slug,
        "log_path": str(log_path),
        "signature_label": "unclassified_failure",
        "status_group": "failed",
        "provider_sensitive": False,
        "execution_divergence": False,
        "claim_scope": "descriptive_only",
        "test_outcome": "unknown",
        "primary_evidence_excerpt": "",
        "failure_signature": "",
    }
    if "[pass]" in lower and "0 failed" in lower:
        classification.update(
            {
                "signature_label": "historically_verified_replay",
                "status_group": "verified_success",
                "claim_scope": "confirmatory",
                "test_outcome": "pass",
                "primary_evidence_excerpt": "[PASS] replay test; suite result ok with 0 failed",
            }
        )
        return classification
    if "historical state" in lower and "is not available" in lower:
        classification.update(
            {
                "signature_label": "provider_archive_state_unavailable",
                "status_group": "provider_side_unavailability",
                "provider_sensitive": True,
                "claim_scope": "descriptive_only_provider_sensitive",
                "test_outcome": "fail",
                "failure_signature": "historical state is not available",
                "primary_evidence_excerpt": extract_first_matching_line(
                    text,
                    ["historical state", "is not available", "database error"],
                ),
            }
        )
        return classification
    if "safemath: subtraction overflow" in lower:
        classification.update(
            {
                "signature_label": "execution_divergence_safemath_overflow",
                "status_group": "execution_divergence",
                "execution_divergence": True,
                "claim_scope": "descriptive_only_execution_divergence",
                "test_outcome": "fail",
                "failure_signature": "SafeMath: subtraction overflow",
                "primary_evidence_excerpt": extract_first_matching_line(
                    text,
                    ["safemath: subtraction overflow"],
                ),
            }
        )
        return classification
    if "[fail:" in lower or "suite result: failed" in lower:
        classification.update(
            {
                "signature_label": "other_execution_failure",
                "status_group": "failed_other",
                "claim_scope": "descriptive_only",
                "test_outcome": "fail",
                "primary_evidence_excerpt": extract_first_matching_line(
                    text,
                    ["[FAIL:", "Suite result: FAILED"],
                ),
            }
        )
    return classification


def extract_first_matching_line(text: str, needles: list[str]) -> str:
    lower_needles = [n.lower() for n in needles]
    for line in text.splitlines():
        ll = line.lower()
        if all(n in ll for n in lower_needles):
            return line.strip()
    for line in text.splitlines():
        ll = line.lower()
        if any(n in ll for n in lower_needles):
            return line.strip()
    return ""


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def main() -> int:
    safe_print("Resolving input artifacts...")
    try:
        paths = resolve_inputs(Path(__file__))
    except Exception as exc:
        safe_print(f"Failed to resolve inputs: {exc}", file=sys.stderr)
        write_json(Path("results.json"), {"status": "error", "stage": "resolve_inputs", "error": str(exc)})
        return 1

    required = ["evidence_csv", "euler_log", "bonq_log", "lendfme_log"]
    missing = [key for key in required if not paths[key].exists()]
    if missing:
        message = {key: str(paths[key]) for key in missing}
        safe_print(f"Missing required inputs: {message}", file=sys.stderr)
        write_json(Path("results.json"), {"status": "error", "stage": "input_check", "missing": message})
        return 1

    safe_print("Loading evidence table...")
    try:
        columns, rows = load_csv_rows(paths["evidence_csv"])
    except Exception as exc:
        safe_print(f"Failed to load evidence table: {exc}", file=sys.stderr)
        write_json(Path("results.json"), {"status": "error", "stage": "load_evidence", "error": str(exc)})
        return 1

    safe_print(f"Detected evidence columns: {columns}")
    row_by_slug = {row.get("incident_slug", ""): row for row in rows}
    target_slugs = ["euler-finance", "bonqdao-and-allianceblock", "lendf-me"]
    missing_slugs = [slug for slug in target_slugs if slug not in row_by_slug]
    if missing_slugs:
        safe_print(f"Missing target incidents in evidence table: {missing_slugs}", file=sys.stderr)
        write_json(
            Path("results.json"),
            {"status": "error", "stage": "target_incidents", "missing_slugs": missing_slugs},
        )
        return 1

    safe_print("Parsing replay logs and classifying failure signatures...")
    log_classifications = {
        "euler-finance": classify_log(paths["euler_log"], "euler-finance"),
        "bonqdao-and-allianceblock": classify_log(paths["bonq_log"], "bonqdao-and-allianceblock"),
        "lendf-me": classify_log(paths["lendfme_log"], "lendf-me"),
    }

    contrast_rows: list[dict[str, Any]] = []
    for slug in target_slugs:
        evidence_row = row_by_slug[slug]
        log_row = log_classifications[slug]
        contrast_rows.append(
            {
                "incident": evidence_row.get("incident", ""),
                "incident_slug": slug,
                "chain": evidence_row.get("chain", ""),
                "attack_family": evidence_row.get("attack_family", ""),
                "replay_test": evidence_row.get("replay_test", ""),
                "fork_block": evidence_row.get("fork_block", ""),
                "final_replay_status": evidence_row.get("final_replay_status", ""),
                "verified_flag": to_bool(evidence_row.get("verified_flag", "")),
                "final_evidence_level": evidence_row.get("final_evidence_level", ""),
                "first_failure_locus": evidence_row.get("first_failure_locus", ""),
                "inferred_evidentiary_ceiling": evidence_row.get("inferred_evidentiary_ceiling", ""),
                "signature_label": log_row["signature_label"],
                "status_group": log_row["status_group"],
                "provider_sensitive": log_row["provider_sensitive"],
                "execution_divergence": log_row["execution_divergence"],
                "claim_scope": log_row["claim_scope"],
            }
        )

    implemented_rows = contrast_rows
    implemented_n = len(implemented_rows)
    verified_k = sum(1 for row in implemented_rows if row["status_group"] == "verified_success")
    provider_k = sum(1 for row in implemented_rows if row["status_group"] == "provider_side_unavailability")
    divergence_k = sum(1 for row in implemented_rows if row["status_group"] == "execution_divergence")
    nonverified_rows = [row for row in implemented_rows if row["status_group"] != "verified_success"]
    nonverified_n = len(nonverified_rows)
    provider_among_failures_k = sum(1 for row in nonverified_rows if row["status_group"] == "provider_side_unavailability")
    divergence_among_failures_k = sum(1 for row in nonverified_rows if row["status_group"] == "execution_divergence")

    uncertainty_summary = {
        "sample_definition": "three implemented replay cases with available harnesses in the contrast set",
        "implemented_cases_n": implemented_n,
        "metrics": {
            "verified_success_rate": exact_binomial_ci(verified_k, implemented_n),
            "provider_side_unavailability_rate": exact_binomial_ci(provider_k, implemented_n),
            "execution_divergence_rate": exact_binomial_ci(divergence_k, implemented_n),
            "provider_side_share_among_nonverified": exact_binomial_ci(provider_among_failures_k, nonverified_n),
            "execution_divergence_share_among_nonverified": exact_binomial_ci(divergence_among_failures_k, nonverified_n),
        },
    }

    failure_signature_rows = []
    for slug in target_slugs:
        base = row_by_slug[slug]
        classification = log_classifications[slug]
        failure_signature_rows.append(
            {
                "incident": base.get("incident", ""),
                "incident_slug": slug,
                "log_path": classification["log_path"],
                "final_replay_status": base.get("final_replay_status", ""),
                "signature_label": classification["signature_label"],
                "status_group": classification["status_group"],
                "provider_sensitive": classification["provider_sensitive"],
                "execution_divergence": classification["execution_divergence"],
                "claim_scope": classification["claim_scope"],
                "failure_signature": classification["failure_signature"],
                "primary_evidence_excerpt": classification["primary_evidence_excerpt"],
            }
        )

    claim_scope_notes = {
        "sample_scope": {
            "implemented_three_case_contrast": [row["incident_slug"] for row in implemented_rows],
            "confirmatory_evidence_incidents": [
                row["incident_slug"] for row in implemented_rows if row["claim_scope"] == "confirmatory"
            ],
            "provider_sensitive_incidents": [
                row["incident_slug"] for row in implemented_rows if row["provider_sensitive"]
            ],
            "execution_divergence_incidents": [
                row["incident_slug"] for row in implemented_rows if row["execution_divergence"]
            ],
        },
        "claim_constraints": [
            {
                "claim_id": "verified_replay_exists",
                "scope": "confirmatory",
                "supported_incidents": ["euler-finance"],
                "unsupported_incidents": ["bonqdao-and-allianceblock", "lendf-me"],
                "note": "Only Euler provides historically verified end-to-end replay evidence in the three-case set.",
            },
            {
                "claim_id": "provider_limited_nonverification",
                "scope": "descriptive_only_provider_sensitive",
                "supported_incidents": ["bonqdao-and-allianceblock"],
                "note": "BonqDAO nonverification is attributable to archive-state unavailability at the provider, so failure should not be overclaimed as replay impossibility.",
            },
            {
                "claim_id": "execution_divergence_nonverification",
                "scope": "descriptive_only_execution_divergence",
                "supported_incidents": ["lendf-me"],
                "note": "Lendf.Me failed inside local execution with a SafeMath subtraction overflow, which supports only a limited statement about harness or semantic divergence rather than historical invalidity.",
            },
        ],
        "recommended_topline": {
            "narrow_claim": "Within the three implemented cases, replay produced one historically verified success, one provider-sensitive archive-state failure, and one execution-divergence failure; therefore evidentiary gains are real but not uniformly confirmatory across providers and harnesses.",
            "avoid_overclaim": "Do not treat the two nonverified cases as equivalent negatives: BonqDAO is provider-sensitive, while Lendf.Me reflects execution divergence under the current harness.",
        },
    }

    output_dir = Path("exp/remediation_task_02")
    safe_print("Writing output artifacts...")
    write_csv(output_dir / "three_case_contrast.csv", contrast_rows)
    write_csv(output_dir / "failure_signature_table.csv", failure_signature_rows)
    write_json(output_dir / "uncertainty_summary.json", uncertainty_summary)
    write_json(output_dir / "claim_scope_notes.json", claim_scope_notes)

    counts_summary = {
        "implemented_cases": implemented_n,
        "verified_successes": verified_k,
        "provider_side_unavailability_failures": provider_k,
        "execution_divergence_failures": divergence_k,
        "nonverified_cases": nonverified_n,
    }

    research_seed = None
    if provider_k > 0 and divergence_k > 0 and verified_k > 0:
        research_seed = {
            "title": "Three-case replay outcomes split into distinct failure modes despite identical harness availability",
            "summary": "Among the three implemented cases, nonverification does not collapse into a single negative bucket: one case is provider-limited archive-state unavailability and another is execution divergence, while a third fully verifies.",
            "seed_type": "heterogeneous_failure_modes",
            "trigger": "The implemented contrast set separates one confirmatory success from two mechanistically different nonverifications.",
            "follow_up_questions": [
                "How often do archive-state provider failures disappear under alternative RPC providers or self-hosted archives?",
                "How often do execution-divergence signatures resolve after harness repairs or trace-guided semantic alignment?",
                "Does collapsing provider-sensitive and execution-divergence failures bias corpus-level conclusions about replay feasibility?",
            ],
            "tags": ["blockchain-security", "replay", "measurement", "provider-sensitivity", "execution-divergence"],
            "confidence": "medium",
            "evidence_paths": [
                str(output_dir / "three_case_contrast.csv"),
                str(output_dir / "failure_signature_table.csv"),
                str(output_dir / "uncertainty_summary.json"),
            ],
        }
        write_json(Path("research_seed.json"), research_seed)

    results = {
        "status": "ok",
        "inputs": {key: str(value) for key, value in paths.items() if key.endswith("_csv") or key.endswith("_log")},
        "evidence_schema": {"columns": columns, "row_count": len(rows)},
        "counts": counts_summary,
        "outputs": {
            "three_case_contrast_csv": str(output_dir / "three_case_contrast.csv"),
            "failure_signature_table_csv": str(output_dir / "failure_signature_table.csv"),
            "uncertainty_summary_json": str(output_dir / "uncertainty_summary.json"),
            "claim_scope_notes_json": str(output_dir / "claim_scope_notes.json"),
        },
        "research_seed": research_seed,
    }
    write_json(Path("results.json"), results)
    safe_print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())