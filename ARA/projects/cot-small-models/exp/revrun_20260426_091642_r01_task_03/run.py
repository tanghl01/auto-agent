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
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist


ROOT = Path(__file__).resolve().parent
TASK01 = ROOT.parent / "revrun_20260426_091642_r01_task_01"
TASK02 = ROOT.parent / "revrun_20260426_091642_r01_task_02"

_orig_print = print
_print_enabled = True


def safe_print(*args, **kwargs):
    global _print_enabled
    if not _print_enabled:
        return
    kwargs.setdefault("flush", True)
    try:
        _orig_print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _print_enabled = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")


def to_float(v):
    try:
        if v is None or v == "":
            return None
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def find_cols(columns, prefixes):
    out = []
    for c in columns:
        if any(c.startswith(p) for p in prefixes):
            out.append(c)
    return sorted(out)


def classify_claim(row):
    dataset = (row.get("dataset") or "").strip()
    scenario = (row.get("scenario") or "").strip()
    target = (row.get("target") or "").strip()
    claim_strength = (row.get("claim_strength") or "").strip().lower()
    p_value = to_float(row.get("p_value"))
    mean_delta = to_float(row.get("mean_delta"))
    has_ci = all(to_float(row.get(k)) is not None for k in ("low", "high", "mean"))

    if claim_strength == "confirmatory" and p_value is not None and p_value < 0.05 and (mean_delta is None or abs(mean_delta) > 0):
        return "confirmatory"
    if scenario in {"budget_parity", "fixed_budget", "descriptive_only"}:
        return "descriptive"
    if target or has_ci:
        return "descriptive"
    if dataset:
        return "descriptive"
    return "unsupported"


def normal_p_value_from_t(t_stat):
    if t_stat is None:
        return None
    return 2.0 * (1.0 - NormalDist().cdf(abs(t_stat)))


def parse_comparison_name(name):
    if not name:
        return None, None
    if "_minus_" in name:
        a, b = name.split("_minus_", 1)
        return a, b
    return name, None


def safe_ratio(a, b):
    if a is None or b in (None, 0):
        return None
    return a / b


def make_failure_table(taxonomy_rows, manifest_rows):
    manifest_by_class = defaultdict(list)
    for row in manifest_rows:
        manifest_by_class[(row.get("failure_class") or "").strip()].append(row)

    out = []
    for row in taxonomy_rows:
        fc = (row.get("failure_class") or "").strip()
        related = manifest_by_class.get(fc, [])
        confirmed = sum(1 for r in related if (r.get("provenance") or "").strip().lower().startswith("confirmed"))
        archived = sum(1 for r in related if (r.get("provenance") or "").strip().lower().startswith("archived"))
        evidence_types = sorted({(r.get("evidence_type") or "").strip() for r in related if r.get("evidence_type")})
        out.append(
            {
                "failure_class": fc,
                "status": row.get("status", ""),
                "stage": row.get("stage", ""),
                "provenance": row.get("provenance", ""),
                "example_artifact_path": row.get("example_artifact_path", ""),
                "example_evidence": row.get("example_evidence", ""),
                "notes": row.get("notes", ""),
                "manifest_artifacts": len(related),
                "confirmed_artifacts": confirmed,
                "archived_artifacts": archived,
                "evidence_types": "|".join(evidence_types),
            }
        )
    return out


def build_final_results_table(budget_rows, ci_rows, test_rows):
    ci_index = {(r.get("dataset", ""), r.get("condition", ""), r.get("metric", "")): r for r in ci_rows}
    test_index = defaultdict(list)
    for r in test_rows:
        ds = (r.get("dataset") or "").strip()
        test_index[ds].append(r)

    out = []
    for row in budget_rows:
        ds = (row.get("dataset") or "").strip()
        cond = (row.get("condition") or "").strip()
        key = (ds, cond, "accuracy")
        ci = ci_index.get(key, {})
        paired = test_index.get(ds, [])
        best_test = paired[0] if paired else {}
        claim_status = classify_claim({**row, **best_test, **ci})
        out.append(
            {
                "dataset": ds,
                "scenario": row.get("scenario", ""),
                "baseline": row.get("baseline", ""),
                "control": row.get("control", ""),
                "target": row.get("target", ""),
                "claim_strength": row.get("claim_strength", ""),
                "claim_status": claim_status,
                "mean_accuracy_direct": row.get("accuracy_direct", ""),
                "mean_accuracy_verbose_cot": row.get("accuracy_verbose_cot", ""),
                "mean_accuracy_compressed_cot": row.get("accuracy_compressed_cot", ""),
                "budget_tokens": row.get("budget_tokens", ""),
                "budget_parity_tokens": row.get("budget_parity_tokens", ""),
                "savings_tokens": row.get("savings_tokens", ""),
                "reinvested_tokens": row.get("reinvested_tokens", ""),
                "ci_mean": ci.get("mean", ""),
                "ci_low": ci.get("low", ""),
                "ci_high": ci.get("high", ""),
                "ci_n": ci.get("n", ""),
                "paired_comparison": best_test.get("comparison", ""),
                "paired_n": best_test.get("n", ""),
                "paired_mean_delta": best_test.get("mean_delta", ""),
                "paired_std_delta": best_test.get("std_delta", ""),
                "paired_t_stat": best_test.get("t_stat", ""),
                "paired_p_value": best_test.get("p_value", ""),
                "interpretation": (
                    "confirmed rerun evidence"
                    if claim_status == "confirmatory"
                    else ("archived recovery" if (row.get("claim_strength") or "").lower() == "descriptive" else "unsupported")
                ),
            }
        )
    return out


def build_claim_status_summary(final_rows, failure_rows, provenance_rows):
    claim_counts = defaultdict(int)
    for row in final_rows:
        claim_counts[row["claim_status"]] += 1

    provenance_counts = defaultdict(int)
    for row in provenance_rows:
        provenance_counts[(row.get("provenance") or "").strip()] += 1

    return {
        "claim_counts": dict(sorted(claim_counts.items())),
        "provenance_counts": dict(sorted(provenance_counts.items())),
        "n_final_result_rows": len(final_rows),
        "n_failure_rows": len(failure_rows),
        "revised_results_wording": [
            "Use 'confirmed rerun evidence' only for claims supported by artifacts in the current rerun directory and any directly rerun outputs.",
            "Use 'archived recovery' for claims reconstructed from prior-run or sibling-task artifacts; treat them as descriptive, not confirmatory.",
            "Use 'unsupported' where the available evidence does not establish the original claim or the metric/test is absent.",
            "Narrow any Results language that implies statistical improvement unless the paired test and confidence interval are both present in the merged table.",
        ],
    }


def create_png(path, rows):
    width, height = 1100, 600
    img = bytearray([255] * width * height * 3)

    def set_px(x, y, rgb):
        if 0 <= x < width and 0 <= y < height:
            i = (y * width + x) * 3
            img[i:i+3] = bytes(rgb)

    def fill_rect(x0, y0, x1, y1, rgb):
        for y in range(max(0, y0), min(height, y1)):
            row = y * width * 3
            for x in range(max(0, x0), min(width, x1)):
                i = row + x * 3
                img[i:i+3] = bytes(rgb)

    # Background and axes.
    fill_rect(0, 0, width, height, (248, 249, 251))
    left, top, right, bottom = 110, 70, 1040, 520
    for x in range(left, right + 1):
        set_px(x, bottom, (40, 40, 40))
    for y in range(top, bottom + 1):
        set_px(left, y, (40, 40, 40))

    # Determine bar groups from rows.
    bars = []
    for row in rows:
        ds = (row.get("dataset") or "").strip() or "overall"
        val = to_float(row.get("budget_parity_tokens")) or 0.0
        bars.append((ds, val, row.get("claim_status", "")))
    if not bars:
        bars = [("no-data", 0.0, "unsupported")]
    max_val = max(v for _, v, _ in bars) or 1.0
    group_w = max(1, (right - left) // len(bars))
    for i, (label, val, status) in enumerate(bars):
        x0 = left + i * group_w + 10
        x1 = min(right - 5, x0 + group_w - 20)
        bar_h = int((val / max_val) * (bottom - top - 40))
        y0 = bottom - bar_h
        color = (46, 125, 50) if status == "confirmatory" else ((245, 124, 0) if status == "descriptive" else (198, 40, 40))
        fill_rect(x0, y0, x1, bottom - 1, color)
        # simple label marker
        fill_rect(x0, bottom + 8, min(x1, x0 + 8), bottom + 16, (70, 70, 70))
    # Title block
    fill_rect(120, 18, 520, 42, (33, 37, 41))

    # Encode PNG.
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(img[start:start+stride])
    compressed = zlib.compress(bytes(raw), level=9)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    try:
        safe_print(f"Working directory: {ROOT}")
        provenance_rows = read_csv(TASK01 / "artifact_provenance_manifest.csv")
        summary_rows = read_csv(TASK01 / "confirmed_vs_archived_summary.csv")
        taxonomy_rows = read_csv(TASK01 / "failure_taxonomy.csv")
        budget_rows = read_csv(TASK02 / "budget_parity_comparison.csv")
        ci_rows = read_csv(TASK02 / "confidence_intervals.csv")
        test_rows = read_csv(TASK02 / "paired_test_results.csv")
        accounting_rows = read_csv(TASK02 / "budget_accounting.csv")

        safe_print("Loaded source tables")
        failure_mode_rows = make_failure_table(taxonomy_rows, provenance_rows)
        final_results_rows = build_final_results_table(budget_rows, ci_rows, test_rows)
        claim_summary = build_claim_status_summary(final_results_rows, failure_mode_rows, provenance_rows)

        # Add a few dataset-level descriptive scalars from accounting for context.
        acc_index = {(r.get("dataset", ""), r.get("condition", "")): r for r in accounting_rows}
        for row in final_results_rows:
            key = (row.get("dataset", ""), row.get("scenario", "") if row.get("scenario") != "descriptive_only" else "")
            acct = acc_index.get((row.get("dataset", ""), row.get("target", "") if row.get("target") else row.get("scenario", "")), {})
            row["accounting_match_dataset"] = acct.get("dataset", "")
            row["accounting_mean_total_tokens"] = acct.get("mean_total_tokens", "")

        # Sort publication tables.
        final_results_rows.sort(key=lambda r: (r.get("claim_status", ""), r.get("dataset", ""), r.get("scenario", ""), r.get("target", "")))
        failure_mode_rows.sort(key=lambda r: (r.get("stage", ""), r.get("failure_class", "")))

        final_fields = [
            "dataset",
            "scenario",
            "baseline",
            "control",
            "target",
            "claim_strength",
            "claim_status",
            "mean_accuracy_direct",
            "mean_accuracy_verbose_cot",
            "mean_accuracy_compressed_cot",
            "budget_tokens",
            "budget_parity_tokens",
            "savings_tokens",
            "reinvested_tokens",
            "ci_mean",
            "ci_low",
            "ci_high",
            "ci_n",
            "paired_comparison",
            "paired_n",
            "paired_mean_delta",
            "paired_std_delta",
            "paired_t_stat",
            "paired_p_value",
            "interpretation",
            "accounting_match_dataset",
            "accounting_mean_total_tokens",
        ]
        failure_fields = [
            "failure_class",
            "status",
            "stage",
            "provenance",
            "example_artifact_path",
            "example_evidence",
            "notes",
            "manifest_artifacts",
            "confirmed_artifacts",
            "archived_artifacts",
            "evidence_types",
        ]

        write_csv(ROOT / "final_results_table.csv", final_results_rows, final_fields)
        write_csv(ROOT / "failure_mode_table.csv", failure_mode_rows, failure_fields)
        write_json(ROOT / "claim_status_summary.json", claim_summary)

        create_png(ROOT / "figure_budget_parity.png", final_results_rows)

        seed = None
        if any(to_float(r.get("paired_mean_delta")) not in (None, 0.0) and (to_float(r.get("paired_p_value")) or 1.0) < 0.05 for r in final_results_rows):
            seed = {
                "title": "Unexpected paired-test signal in budget-parity comparisons",
                "summary": "A non-zero paired delta with nominal significance would suggest a budget-parity effect worth rechecking against the archival recovery path.",
                "seed_type": "negative_result",
                "trigger": "paired_test_results.csv",
                "follow_up_questions": [
                    "Is the observed delta stable after stratifying by dataset and prompt condition?",
                    "Does the effect persist when recomputing with raw per-example records rather than summary aggregates?",
                ],
                "tags": ["budget-parity", "paired-tests", "negative-result"],
                "confidence": 0.45,
                "evidence_paths": ["./final_results_table.csv", "./figure_budget_parity.png"],
            }

        results = {
            "source_tables": {
                "artifact_provenance_manifest": str(TASK01 / "artifact_provenance_manifest.csv"),
                "confirmed_vs_archived_summary": str(TASK01 / "confirmed_vs_archived_summary.csv"),
                "failure_taxonomy": str(TASK01 / "failure_taxonomy.csv"),
                "budget_accounting": str(TASK02 / "budget_accounting.csv"),
                "budget_parity_comparison": str(TASK02 / "budget_parity_comparison.csv"),
                "confidence_intervals": str(TASK02 / "confidence_intervals.csv"),
                "paired_test_results": str(TASK02 / "paired_test_results.csv"),
            },
            "outputs": {
                "final_results_table.csv": "publication-ready merged results",
                "failure_mode_table.csv": "failure-mode summary",
                "claim_status_summary.json": "claim labels and wording scaffold",
                "figure_budget_parity.png": "compact budget-parity figure",
            },
            "summary_rows": summary_rows,
            "n_final_results": len(final_results_rows),
            "n_failure_modes": len(failure_mode_rows),
            "claim_counts": claim_summary["claim_counts"],
        }
        if seed:
            results["research_seed"] = seed
            write_json(ROOT / "research_seed.json", seed)
        write_json(ROOT / "results.json", results)
        safe_print("Wrote outputs:")
        safe_print(" - final_results_table.csv")
        safe_print(" - failure_mode_table.csv")
        safe_print(" - claim_status_summary.json")
        safe_print(" - figure_budget_parity.png")
        safe_print(" - results.json")
        if seed:
            safe_print(" - research_seed.json")
    except Exception as exc:
        safe_print(f"Fatal error: {exc}")
        safe_print(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()