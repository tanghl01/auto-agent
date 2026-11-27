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
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist


ROOT = Path(__file__).resolve().parent
TS = datetime.now(timezone.utc).isoformat()


def safe_print(*args, **kwargs):
    try:
        if "flush" not in kwargs:
            kwargs["flush"] = True
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=True)


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def latex_escape(text):
    if text is None:
        return ""
    s = str(text)
    return (
        s.replace("\\", r"\textbackslash{}")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("$", r"\$")
        .replace("#", r"\#")
        .replace("_", r"\_")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("~", r"\textasciitilde{}")
        .replace("^", r"\textasciicircum{}")
    )


def locate(path_str):
    p = (ROOT / path_str).resolve()
    return p if p.exists() else None


def locate_any(paths):
    for rel in paths:
        p = locate(rel)
        if p is not None:
            return p
    return None


def ci_proportion(k, n, alpha=0.05):
    if n <= 0:
        return None, None
    p = k / n
    z = NormalDist().inv_cdf(1 - alpha / 2)
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) / n + z * z / (4 * n * n)) / denom)
    return max(0.0, center - half), min(1.0, center + half)


def format_pct(x):
    if x is None:
        return ""
    return f"{100 * x:.1f}%"


def discover_csv_schema(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames or [], rows


def infer_budget_parity_sources():
    candidates = [
        "../revrun_20260426_081653_r01_task_02",
        "../revrun_20260419_003452_r01_task_02",
        "../task_02",
    ]
    scored = []
    for base_rel in candidates:
        base = (ROOT / base_rel).resolve()
        if not base.exists():
            continue
        found = {}
        for rel in [
            "results.json",
            "outputs/comparison_table.csv",
            "outputs/comparison_table.json",
            "outputs/condition_metrics.csv",
            "outputs/condition_metrics.json",
            "outputs/per_example_adherence.csv",
            "outputs/per_example_adherence.json",
        ]:
            p = base / rel
            if p.exists():
                found[rel] = p
        if found:
            scored.append((len(found), str(base), base, found))
    if not scored:
        return None, {}
    scored.sort(reverse=True)
    return scored[0][2], scored[0][3]


def load_failure_inputs():
    failure_path = locate("../revrun_20260426_081653_r01_task_01/failure_report.json")
    if failure_path is None:
        failure_path = locate("../revrun_20260426_081653_r01_task_01/results.json")
    if failure_path is None:
        raise FileNotFoundError("Could not find task_01 failure report or results.json")
    failure = read_json(failure_path)
    if "results" in failure and isinstance(failure["results"], dict):
        failure = failure["results"]
    audit_path = locate("../revrun_20260426_081653_r01_task_01/audit_log.csv")
    audit_rows = []
    if audit_path and audit_path.exists():
        _, audit_rows = discover_csv_schema(audit_path)
    seeds_path = locate("../revrun_20260426_081653_r01_task_01/research_seeds.json")
    seeds = read_json(seeds_path) if seeds_path and seeds_path.exists() else []
    return failure_path, failure, audit_path, audit_rows, seeds


def make_validation_ladder_svg(path, stages):
    width, height = 900, 340
    left, top = 80, 50
    stage_h = 36
    gap = 20
    max_w = 700
    colors = {"pass": "#2e7d32", "fail": "#c62828", "warn": "#ef6c00", "skip": "#546e7a"}
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="80" y="28" font-family="Arial, sans-serif" font-size="20" font-weight="700">Validation ladder / failure boundary</text>',
        '<text x="80" y="44" font-family="Arial, sans-serif" font-size="12" fill="#444">Top-to-bottom progression of the reproduced run and where it stopped</text>',
    ]
    y = top
    for idx, stage in enumerate(stages):
        stage_label = stage["label"]
        status = stage["status"]
        detail = stage.get("detail", "")
        bar_w = int(max_w * stage.get("width_frac", 1.0))
        fill = colors.get(status, "#455a64")
        lines.append(f'<text x="80" y="{y+22}" font-family="Arial, sans-serif" font-size="13" font-weight="700">{idx+1}. {stage_label}</text>')
        lines.append(f'<rect x="260" y="{y}" rx="8" ry="8" width="{bar_w}" height="{stage_h}" fill="{fill}" opacity="0.92"/>')
        lines.append(f'<text x="274" y="{y+23}" font-family="Arial, sans-serif" font-size="13" fill="white">{detail}</text>')
        y += stage_h + gap
    lines.append(f'<text x="80" y="{height-18}" font-family="Arial, sans-serif" font-size="11" fill="#666">Schema failure reproduced at dataset loading before model evaluation; downstream metrics are therefore unavailable.</text>')
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def make_table_tex(rows, columns, caption, label):
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        rf"\caption{{{latex_escape(caption)}}}",
        rf"\label{{{latex_escape(label)}}}",
        r"\begin{tabular}{" + "l" * len(columns) + r"}",
        r"\hline",
        " & ".join(latex_escape(c) for c in columns) + r" \\",
        r"\hline",
    ]
    for row in rows:
        lines.append(" & ".join(latex_escape(row.get(c, "")) for c in columns) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}", r"\end{table}"])
    return "\n".join(lines)


def summarize_claims(failure, budget):
    confirmatory = []
    descriptive = []
    if failure.get("failure_reproduced") is True:
        confirmatory.append("The rerun confirms a loader-level schema failure during dataset initialization.")
    else:
        descriptive.append("The rerun did not reproduce the expected failure.")
    if failure.get("error_type"):
        confirmatory.append(f"Observed error type: {failure.get('error_type')}.")
    if failure.get("taxonomy"):
        confirmatory.append(f"Failure taxonomy: {failure.get('taxonomy')}.")
    if budget.get("available"):
        descriptive.append(f"Budget-parity comparison artifacts were found: {', '.join(budget.get('artifacts', []))}.")
    else:
        descriptive.append("No usable budget-parity comparison artifacts were present in the workspace; this branch is reported descriptively rather than inferentially.")
    return confirmatory, descriptive


def main():
    safe_print("Loading remediation inputs")
    failure_path, failure, audit_path, audit_rows, seeds = load_failure_inputs()
    budget_base, budget_sources = infer_budget_parity_sources()

    safe_print(f"Failure source: {failure_path}")
    safe_print(f"Budget source: {budget_base if budget_base else 'not found'}")

    taxonomy_counts = Counter()
    if audit_rows:
        for row in audit_rows:
            taxonomy_counts[row.get("taxonomy") or "unknown"] += 1
    else:
        taxonomy_counts[failure.get("taxonomy") or "unknown"] += 1

    total = sum(taxonomy_counts.values())
    top_taxonomy = taxonomy_counts.most_common(1)[0][0] if taxonomy_counts else None
    failure_rate = 1.0 if failure.get("failure_reproduced") else 0.0
    ci_low, ci_high = ci_proportion(int(failure_rate * 1), 1)

    budget = {
        "available": bool(budget_sources),
        "source_root": str(budget_base) if budget_base else None,
        "artifacts": sorted(budget_sources.keys()),
    }

    summary_rows = []
    summary_rows.append(
        {
            "claim_class": "confirmatory",
            "claim": "Dataset loading reproduces a schema failure before model evaluation.",
            "evidence": failure.get("error_message", ""),
            "status": "supported" if failure.get("failure_reproduced") else "not supported",
        }
    )
    summary_rows.append(
        {
            "claim_class": "descriptive",
            "claim": "Budget-parity comparison artifacts were not recoverable in the current snapshot." if not budget["available"] else "Budget-parity comparison artifacts were found in an earlier task_02 run.",
            "evidence": "No task_02 output files found for comparison_table/condition_metrics/per_example_adherence." if not budget["available"] else ", ".join(budget["artifacts"]),
            "status": "descriptive only",
        }
    )
    if budget["available"]:
        summary_rows.append(
            {
                "claim_class": "descriptive",
                "claim": "Budget-parity outputs exist, but only the recovered artifact set is reported here.",
                "evidence": ", ".join(budget["artifacts"]),
                "status": "descriptive only",
            }
        )

    error_rows = []
    if audit_rows:
        for row in audit_rows:
            error_rows.append(
                {
                    "timestamp_utc": row.get("timestamp_utc", ""),
                    "stage": row.get("stage", ""),
                    "model_name": row.get("model_name", ""),
                    "dataset_name": row.get("dataset_name", ""),
                    "taxonomy": row.get("taxonomy", ""),
                    "error_type": row.get("error_type", ""),
                    "error_message": row.get("error_message", ""),
                    "artifact_path": row.get("artifact_path", ""),
                }
            )
    else:
        error_rows.append(
            {
                "timestamp_utc": failure.get("timestamp_utc", ""),
                "stage": "dataset_load",
                "model_name": failure.get("representative_model", ""),
                "dataset_name": failure.get("benchmark_subset", ""),
                "taxonomy": failure.get("taxonomy", ""),
                "error_type": failure.get("error_type", ""),
                "error_message": failure.get("error_message", ""),
                "artifact_path": "",
            }
        )

    validation_stages = [
        {"label": "Benchmark subset selected", "status": "pass", "detail": failure.get("benchmark_subset", "unknown"), "width_frac": 0.90},
        {"label": "Dataset loader invoked", "status": "fail", "detail": failure.get("stage", "dataset_load"), "width_frac": 0.72},
        {"label": "Schema check", "status": "fail", "detail": failure.get("taxonomy", "schema failure"), "width_frac": 0.58},
        {"label": "Model evaluation", "status": "skip", "detail": "not reached", "width_frac": 0.42},
        {"label": "Budget-parity comparison", "status": "warn", "detail": "artifacts unavailable", "width_frac": 0.48 if budget["available"] else 0.32},
    ]

    figs = ROOT / "figures"
    figs.mkdir(exist_ok=True)
    make_validation_ladder_svg(figs / "validation_ladder.svg", validation_stages)

    results = {
        "timestamp_utc": TS,
        "sources": {
            "failure_report": str(failure_path),
            "audit_log": str(audit_path) if audit_path else None,
            "budget_parity_base": str(budget_base) if budget_base else None,
            "budget_parity_artifacts": budget["artifacts"],
        },
        "failure": {
            "reproduced": bool(failure.get("failure_reproduced")),
            "taxonomy": failure.get("taxonomy"),
            "error_type": failure.get("error_type"),
            "error_message": failure.get("error_message"),
            "benchmark_subset": failure.get("benchmark_subset"),
            "representative_model": failure.get("representative_model"),
        },
        "taxonomy_counts": dict(taxonomy_counts),
        "validation_boundary": {
            "reached_stage": failure.get("stage", "dataset_load"),
            "downstream_metrics_available": False,
        },
        "budget_parity": budget,
        "ci": {
            "failure_rate": failure_rate,
            "failure_rate_ci95": [ci_low, ci_high] if ci_low is not None else None,
        },
        "claim_summary": {
            "confirmatory": summarize_claims(failure, budget)[0],
            "descriptive": summarize_claims(failure, budget)[1],
        },
    }

    if seeds:
        results["research_seeds"] = seeds

    write_json(ROOT / "results.json", results)
    write_json(ROOT / "research_seeds.json", seeds if seeds else [])
    write_csv(ROOT / "error_taxonomy_table.csv", error_rows, ["timestamp_utc", "stage", "model_name", "dataset_name", "taxonomy", "error_type", "error_message", "artifact_path"])
    write_csv(ROOT / "main_result_table.csv", summary_rows, ["claim_class", "claim", "evidence", "status"])
    (ROOT / "main_result_table.txt").write_text(
        "\n".join(["\t".join(r[c] for c in ["claim_class", "claim", "evidence", "status"]) for r in summary_rows]),
        encoding="utf-8",
    )
    (ROOT / "main_result_table.tex").write_text(
        make_table_tex(summary_rows, ["claim_class", "claim", "evidence", "status"], "Main result table with confirmatory versus descriptive claims separated.", "tab:main_results"),
        encoding="utf-8",
    )
    (ROOT / "claim_summary.txt").write_text(
        "\n".join([
            "Confirmatory claims:",
            *["- " + c for c in results["claim_summary"]["confirmatory"]],
            "",
            "Descriptive claims:",
            *["- " + c for c in results["claim_summary"]["descriptive"]],
        ]),
        encoding="utf-8",
    )
    safe_print("Wrote results.json, tables, and validation_ladder.svg")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        safe_print(traceback.format_exc())
        raise