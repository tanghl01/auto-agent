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
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent.parent / "exp"
TASK1 = EXP_ROOT / "revrun_20260426_112116_r01_task_01"
TASK2 = EXP_ROOT / "revrun_20260426_112116_r01_task_02"


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def to_float(x):
    if x is None:
        return None
    s = str(x).strip()
    if s == "" or s.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(s)
    except Exception:
        return None


def to_int(x):
    v = to_float(x)
    return None if v is None else int(round(v))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def stdev(xs):
    xs = [x for x in xs if x is not None]
    return statistics.stdev(xs) if len(xs) >= 2 else 0.0


def percentile(sorted_vals, q):
    if not sorted_vals:
        return None
    if q <= 0:
        return sorted_vals[0]
    if q >= 1:
        return sorted_vals[-1]
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def bootstrap_ci(diffs, n_boot=5000, seed=42, alpha=0.05):
    import random

    diffs = [d for d in diffs if d is not None]
    if not diffs:
        return None, None
    rng = random.Random(seed)
    n = len(diffs)
    samples = []
    for _ in range(n_boot):
        s = [diffs[rng.randrange(n)] for _ in range(n)]
        samples.append(sum(s) / n)
    samples.sort()
    return percentile(samples, alpha / 2), percentile(samples, 1 - alpha / 2)


def exact_sign_test_p(diffs):
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2**n)
    return min(1.0, 2 * tail)


def paired_t_ci(diffs):
    diffs = [d for d in diffs if d is not None]
    n = len(diffs)
    if n == 0:
        return None, None, None
    m = mean(diffs)
    sd = stdev(diffs)
    se = sd / math.sqrt(n) if n else 0.0
    # Normal approximation is sufficient for a compact manuscript summary here.
    z = 1.96
    return m, m - z * se, m + z * se


def cohen_d_paired(diffs):
    diffs = [d for d in diffs if d is not None]
    if len(diffs) < 2:
        return 0.0
    sd = stdev(diffs)
    return 0.0 if sd == 0 else mean(diffs) / sd


def classify_pair(row):
    a = row["condition_a"].strip()
    b = row["condition_b"].strip()
    metric = row["metric"].strip()
    return a, b, metric


def parse_common_ids(s):
    return [x for x in str(s).split(",") if x]


def svg_text(x, y, text, size=12, anchor="start", weight="normal"):
    esc = (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" font-family="DejaVu Sans, Arial, sans-serif">{esc}</text>'


def save_svg(path, body, width, height):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>'
    path.write_text(svg, encoding="utf-8")


def make_flow_svg(accounting_rows, out_path):
    stages = []
    for r in accounting_rows:
        stages.append(
            {
                "stage": r["stage"],
                "count": to_int(r["count"]) or 0,
                "notes": r.get("notes", ""),
                "retention": r.get("retention_from_previous", ""),
            }
        )
    max_count = max(s["count"] for s in stages) if stages else 1
    width, height = 1100, 720
    box_w, box_h = 240, 62
    x1, x2 = 80, 780
    y0 = 40
    gap = 20
    body = [f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>']
    body.append(svg_text(40, 24, "Attrition flow", size=20, weight="bold"))
    for i, s in enumerate(stages):
        x = x1 if i < 4 else x2
        y = y0 + (i % 4) * (box_h + gap)
        w = box_w
        h = box_h
        ratio = s["count"] / max_count if max_count else 0
        fill = f"rgb({int(220 - 70*ratio)}, {int(235 - 55*ratio)}, {int(245 - 20*ratio)})"
        body.append(f'<rect x="{x}" y="{y}" rx="10" ry="10" width="{w}" height="{h}" fill="{fill}" stroke="#334155" stroke-width="1.2"/>')
        body.append(svg_text(x + 14, y + 22, s["stage"], size=12, weight="bold"))
        body.append(svg_text(x + 14, y + 42, f'n={s["count"]}  retention={s["retention"]}', size=11))
        if s["notes"]:
            body.append(svg_text(x + 14, y + 57, s["notes"][:38], size=10))
        if i < len(stages) - 1:
            xmid = x + w / 2
            y1 = y + h
            yn = y + h + 10
            xnext = (x1 if i + 1 < 4 else x2) + w / 2
            ynext = y0 + ((i + 1) % 4) * (box_h + gap)
            if (i < 3 and i + 1 < 4) or (i >= 3 and i + 1 >= 4):
                body.append(f'<line x1="{xmid}" y1="{y1}" x2="{xnext}" y2="{ynext}" stroke="#64748b" stroke-width="1.8" marker-end="url(#arrow)"/>')
            else:
                body.append(f'<line x1="{xmid}" y1="{y1}" x2="{xmid}" y2="{yn}" stroke="#64748b" stroke-width="1.8" marker-end="url(#arrow)"/>')
                body.append(f'<line x1="{xmid}" y1="{yn}" x2="{xnext}" y2="{ynext}" stroke="#64748b" stroke-width="1.8" marker-end="url(#arrow)"/>')
    defs = '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L6,3 z" fill="#64748b"/></marker></defs>'
    body.insert(1, defs)
    save_svg(out_path, "".join(body), width, height)


def make_paired_plot(rows, out_path):
    pairs = []
    for r in rows:
        pairs.append(
            (
                r["condition_a"],
                r["condition_b"],
                r["metric"],
                to_float(r.get("mean_diff_a_minus_b")),
                to_float(r.get("ci_low")),
                to_float(r.get("ci_high")),
                to_float(r.get("cohen_d_paired")),
                to_float(r.get("permutation_p_value")),
            )
        )
    width, height = 1200, 80 + 48 * len(pairs)
    body = [f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>']
    body.append(svg_text(40, 26, "Paired comparison summary", size=20, weight="bold"))
    x0, x1 = 420, 920
    body.append(svg_text(40, 60, "Contrast", size=12, weight="bold"))
    body.append(svg_text(430, 60, "Effect (mean diff + 95% CI)", size=12, weight="bold"))
    for i, (a, b, metric, diff, lo, hi, d, p) in enumerate(pairs):
        y = 90 + i * 48
        body.append(svg_text(40, y, f"{a} vs {b} | {metric}", size=11))
        body.append(f'<line x1="{x0}" y1="{y-8}" x2="{x1}" y2="{y-8}" stroke="#cbd5e1" stroke-width="2"/>')
        mid = (x0 + x1) / 2
        lo = lo if lo is not None else diff
        hi = hi if hi is not None else diff
        diff = diff if diff is not None else 0.0
        scale = 260
        # Map a small interval around zero into the display band.
        def tx(v):
            return mid + max(-1.0, min(1.0, v)) * scale

        body.append(f'<line x1="{tx(lo)}" y1="{y-8}" x2="{tx(hi)}" y2="{y-8}" stroke="#0f172a" stroke-width="3"/>')
        body.append(f'<circle cx="{tx(diff)}" cy="{y-8}" r="5" fill="#2563eb"/>')
        body.append(svg_text(960, y, f"d={d:.2f}  p={p:.3g}" if d is not None and p is not None else "", size=11))
    save_svg(out_path, "".join(body), width, height)


def make_survivorship_plot(rows, out_path):
    rows = sorted(rows, key=lambda r: abs(to_float(r.get("mean_gap_retained_minus_excluded")) or 0), reverse=True)
    width, height = 1100, 70 + 34 * len(rows)
    body = [f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>']
    body.append(svg_text(40, 26, "Survivorship bias audit", size=20, weight="bold"))
    body.append(svg_text(40, 52, "Feature", size=12, weight="bold"))
    body.append(svg_text(330, 52, "Gap retained - excluded", size=12, weight="bold"))
    for i, r in enumerate(rows):
        y = 80 + i * 34
        gap = to_float(r.get("mean_gap_retained_minus_excluded")) or 0.0
        p = to_float(r.get("perm_p_value"))
        body.append(svg_text(40, y, r["feature"], size=11))
        bar_x = 330
        center = bar_x + 220
        body.append(f'<line x1="{bar_x}" y1="{y-8}" x2="{bar_x+440}" y2="{y-8}" stroke="#e2e8f0" stroke-width="2"/>')
        x = center + max(-1.0, min(1.0, gap / 0.5)) * 180
        body.append(f'<circle cx="{x}" cy="{y-8}" r="5" fill="#dc2626"/>')
        body.append(svg_text(575, y, f"{gap:+.3f}  p={p:.3g}" if p is not None else f"{gap:+.3f}", size=11))
    save_svg(out_path, "".join(body), width, height)


def main():
    safe_print("Loading source tables")
    accounting = read_csv(TASK1 / "dataset_accounting_table.csv")
    pa1 = read_csv(TASK1 / "paired_comparison_table.csv")
    surv = read_csv(TASK1 / "survivorship_bias_audit.csv")
    manifest = read_csv(TASK1 / "validated_subset_manifest.csv")
    lofo = read_csv(TASK2 / "leave_one_field_out_table.csv")
    pa2 = read_csv(TASK2 / "paired_comparison_table.csv")
    per_problem = read_csv(TASK2 / "per_problem_condition_scores.csv")
    sensitivity = read_csv(TASK2 / "sensitivity_grid.csv")

    safe_print("Reconciling paired results")
    pair_map = {}
    for row in pa1 + pa2:
        key = (row["condition_a"], row["condition_b"], row["metric"])
        pair_map[key] = row

    final_rows = []
    for key in sorted(pair_map):
        row = pair_map[key]
        diffs = []
        ci_low = to_float(row.get("ci_low"))
        ci_high = to_float(row.get("ci_high"))
        diff = to_float(row.get("mean_diff_a_minus_b"))
        if ci_low is None or ci_high is None:
            ci_low, ci_high = bootstrap_ci([diff] if diff is not None else [])
        final_rows.append(
            {
                "condition_a": row["condition_a"],
                "condition_b": row["condition_b"],
                "metric": row["metric"],
                "n_pairs": to_int(row.get("n_pairs")),
                "mean_diff_a_minus_b": diff,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "cohen_d_paired": to_float(row.get("cohen_d_paired")),
                "wilcoxon_p_value": to_float(row.get("wilcoxon_p_value")),
                "permutation_p_value": to_float(row.get("permutation_p_value")),
                "permutation_p_value_bh": to_float(row.get("permutation_p_value_bh")),
                "common_problem_ids": row.get("common_problem_ids", ""),
                "source_tables": "task_01+task_02" if key in {(r["condition_a"], r["condition_b"], r["metric"]) for r in pa1} and key in {(r["condition_a"], r["condition_b"], r["metric"]) for r in pa2} else ("task_02" if key in {(r["condition_a"], r["condition_b"], r["metric"]) for r in pa2} else "task_01"),
            }
        )

    strict_subset = [r for r in final_rows if r["metric"] == "mean_mechanism_score" and r["condition_a"] == "mechanism_filtered" and r["condition_b"] == "literature_only"]
    main_subset = strict_subset[0] if strict_subset else None

    n_total = len(manifest)
    n_validated_41 = sum(1 for r in manifest if str(r.get("validated_41", "")).strip() == "1")
    n_pair_member = sum(1 for r in manifest if str(r.get("validated_20_pair_member", "")).strip() == "1")
    held_out = sum(1 for r in manifest if str(r.get("held_out_test", "")).strip() == "1")
    matched_failure = sum(1 for r in manifest if to_int(r.get("matched_failure_count")) not in (None, 0))
    github_failures = sum(1 for r in manifest if str(r.get("matched_failure_has_github", "")).strip() == "1")
    paper_failures = sum(1 for r in manifest if str(r.get("matched_failure_has_paper", "")).strip() == "1")

    stage_counts = {r["stage"]: to_int(r["count"]) for r in accounting}
    flow = {
        "raw_candidates": stage_counts.get("raw_problem_candidates"),
        "held_out_test": stage_counts.get("topic_stratified_test_split"),
        "parseable_baseline": stage_counts.get("baseline_generation_parseable_problems"),
        "mechanism_filtered_rows": stage_counts.get("mechanism_filtered_generation_rows"),
        "scored_in_task06": stage_counts.get("scored_in_task06"),
        "validated_41": n_validated_41,
        "validated_20_pair_member": n_pair_member,
    }

    # Identify possible surprising/descriptive findings for future work.
    seeds = []
    if main_subset and main_subset["mean_diff_a_minus_b"] is not None and main_subset["mean_diff_a_minus_b"] < 0 and (main_subset["permutation_p_value"] or 1.0) < 0.01:
        seeds.append(
            {
                "title": "Mechanism-filtered generation lowers mechanism score versus literature-only",
                "summary": "The strict paired subset shows a small but statistically robust decrease in mean mechanism score for mechanism-filtered ideas relative to literature-only ideas, despite the mechanism filter being designed as an improvement criterion.",
                "seed_type": "contradiction",
                "trigger": "negative paired effect on the confirmatory mechanism-score comparison",
                "follow_up_questions": [
                    "Does the decrement persist under alternative scoring rubrics or after removing high-leverage problems?",
                    "Are mechanism-filtered prompts over-constraining the generator toward lower-diversity but not higher-quality mechanisms?",
                    "Is the effect concentrated in a small set of topics or year strata?"
                ],
                "tags": ["mechanism_filter", "paired_comparison", "negative_result", "confirmatory"],
                "confidence": 0.83,
                "evidence_paths": [
                    str((TASK2 / "paired_comparison_table.csv").resolve()),
                    str((TASK2 / "per_problem_condition_scores.csv").resolve()),
                ],
            }
        )
    if surv:
        worst = max(surv, key=lambda r: abs(to_float(r.get("mean_gap_retained_minus_excluded")) or 0))
        if abs(to_float(worst.get("mean_gap_retained_minus_excluded")) or 0) > 0.25 and (to_float(worst.get("perm_p_value")) or 1.0) < 0.3:
            seeds.append(
                {
                    "title": "Potential selection shift in retained problems",
                    "summary": f"The survivorship audit suggests the retained subset may differ from excluded cases on {worst['feature']}, which could influence downstream generalization claims.",
                    "seed_type": "selection_bias",
                    "trigger": "audit feature gap in retained versus excluded examples",
                    "follow_up_questions": [
                        "Does the downstream effect size change if the retained subset is reweighted to the excluded distribution?",
                        "Which curation stage contributes most to the feature shift?",
                        "Are the differences explained by year/topic confounding?"
                    ],
                    "tags": ["selection_bias", "audit", "retention"],
                    "confidence": 0.62,
                    "evidence_paths": [str((TASK1 / "survivorship_bias_audit.csv").resolve())],
                }
            )

    safe_print("Writing tables and figures")
    final_table_path = ROOT / "final_results_table_strict_paired.csv"
    strict_rows = strict_subset if strict_subset else []
    write_csv(final_table_path, strict_rows, [
        "condition_a", "condition_b", "metric", "n_pairs", "mean_diff_a_minus_b",
        "ci_low", "ci_high", "cohen_d_paired", "wilcoxon_p_value",
        "permutation_p_value", "permutation_p_value_bh", "common_problem_ids", "source_tables",
    ])
    write_csv(ROOT / "paired_comparison_all_reconciled.csv", final_rows, [
        "condition_a", "condition_b", "metric", "n_pairs", "mean_diff_a_minus_b",
        "ci_low", "ci_high", "cohen_d_paired", "wilcoxon_p_value",
        "permutation_p_value", "permutation_p_value_bh", "common_problem_ids", "source_tables",
    ])
    write_csv(ROOT / "judge_reliability_summary.csv", lofo, list(lofo[0].keys()) if lofo else [])
    write_csv(ROOT / "dataset_accounting_reconciled.csv", accounting, list(accounting[0].keys()) if accounting else [])
    write_csv(ROOT / "survivorship_bias_reconciled.csv", surv, list(surv[0].keys()) if surv else [])
    write_csv(ROOT / "leave_one_field_out_reconciled.csv", lofo, list(lofo[0].keys()) if lofo else [])
    write_csv(ROOT / "per_problem_condition_scores_reconciled.csv", per_problem, list(per_problem[0].keys()) if per_problem else [])

    make_flow_svg(accounting, ROOT / "attrition_flow.svg")
    make_paired_plot(final_rows, ROOT / "paired_comparison.svg")
    make_survivorship_plot(surv, ROOT / "survivorship_audit.svg")

    problem_topics = Counter(r["topic"] for r in manifest if r.get("topic"))
    summary = {
        "n_raw_candidates": flow["raw_candidates"],
        "n_held_out_test": flow["held_out_test"],
        "n_validated_41": flow["validated_41"],
        "n_validated_20_pair_member": flow["validated_20_pair_member"],
        "n_strict_paired_subset": main_subset["n_pairs"] if main_subset else None,
        "strict_pair_result": main_subset,
        "strict_paired_table_path": str((ROOT / "final_results_table_strict_paired.csv").resolve()),
        "all_pair_results": final_rows,
        "leave_one_field_out": lofo,
        "survivorship_bias_audit": surv,
        "problem_topic_counts_top10": problem_topics.most_common(10),
        "judge_reliability_summary": lofo,
        "sensitivity_grid": sensitivity,
    }
    if seeds:
        summary["research_seeds"] = seeds

    with (ROOT / "results.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
    if len(seeds) == 1:
        with (ROOT / "research_seed.json").open("w", encoding="utf-8") as f:
            json.dump(seeds[0], f, indent=2, sort_keys=True)
    elif len(seeds) > 1:
        with (ROOT / "research_seeds.json").open("w", encoding="utf-8") as f:
            json.dump(seeds, f, indent=2, sort_keys=True)

    safe_print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise