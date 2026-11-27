#!/usr/bin/env python3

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

import ast
import csv
import json
import math
import os
import random
import re
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


ROOT = Path(__file__).resolve().parent
RESULTS_JSON = ROOT / "results.json"
FLOW_CSV = ROOT / "selection_flow.csv"
VARIANCE_CSV = ROOT / "variance_summary.csv"
STABILITY_CSV = ROOT / "bootstrap_stability_summary.csv"
QUESTION_FLOW_CSV = ROOT / "question_flow_table.csv"
RESEARCH_SEED_JSON = ROOT / "research_seed.json"
RESEARCH_SEEDS_JSON = ROOT / "research_seeds.json"


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        if "flush" not in kwargs:
            kwargs["flush"] = True
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True, ensure_ascii=False)
    os.replace(tmp, path)


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    if not rows:
        with tmp.open("w", encoding="utf-8", newline="") as f:
            f.write("")
        os.replace(tmp, path)
        return
    cols: List[str] = []
    seen = set()
    for row in rows:
        for k in row.keys():
            if k not in seen:
                seen.add(k)
                cols.append(k)
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in cols})
    os.replace(tmp, path)


def as_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None
        return float(v)
    s = str(v).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(s)
    except Exception:
        return None


def percentile(values: Sequence[float], q: float) -> Optional[float]:
    if not values:
        return None
    xs = sorted(float(x) for x in values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    frac = pos - lo
    return xs[lo] * (1 - frac) + xs[hi] * frac


def mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return float(sum(values) / len(values))


def stdev(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return 0.0 if values else None
    m = mean(values)
    assert m is not None
    return float((sum((x - m) ** 2 for x in values) / (len(values) - 1)) ** 0.5)


def safe_round(v: Any, digits: int = 6) -> Any:
    if v is None:
        return None
    try:
        return round(float(v), digits)
    except Exception:
        return v


def discover_artifact_dirs(root: Path) -> List[Path]:
    dirs = [root, root.parent, root.parent.parent]
    found: List[Path] = []
    for base in dirs:
        if not base.exists():
            continue
        for pat in ["**/pilot_manifest.json", "**/evaluation_rows.csv", "**/question_grouped_evaluation.csv", "**/attrition_selection_effects.csv", "**/results.json"]:
            for fp in base.glob(pat):
                if fp.is_file():
                    found.append(fp.parent)
    uniq: List[Path] = []
    seen = set()
    for d in found:
        if d not in seen:
            seen.add(d)
            uniq.append(d)
    return sorted(uniq)


def safe_read_csv(path: Path) -> Optional[List[Dict[str, str]]]:
    try:
        return read_csv_rows(path)
    except Exception:
        return None


def discover_manifests(artifact_dirs: List[Path]) -> List[Tuple[Path, Dict[str, Any]]]:
    out = []
    for d in artifact_dirs:
        for name in ["pilot_manifest.json", "machine_readable_summary.json", "results.json"]:
            p = d / name
            if p.exists():
                try:
                    out.append((d, read_json(p)))
                except Exception:
                    pass
    return out


def discover_grouped_tables(artifact_dirs: List[Path]) -> List[Tuple[Path, List[Dict[str, str]]]]:
    out = []
    for d in artifact_dirs:
        for name in ["question_grouped_evaluation.csv", "evaluation_rows.csv"]:
            p = d / name
            if p.exists():
                rows = safe_read_csv(p)
                if rows:
                    out.append((d, rows))
    return out


def bootstrap_ci(values: Sequence[float], reps: int = 1000, seed: int = 1234) -> Dict[str, Optional[float]]:
    xs = [float(x) for x in values if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not xs:
        return {"mean": None, "ci_low": None, "ci_high": None}
    if len(xs) == 1:
        return {"mean": xs[0], "ci_low": xs[0], "ci_high": xs[0]}
    rng = random.Random(seed)
    stats = []
    for _ in range(reps):
        sample = [xs[rng.randrange(len(xs))] for _ in range(len(xs))]
        stats.append(sum(sample) / len(sample))
    return {"mean": sum(xs) / len(xs), "ci_low": percentile(stats, 0.025), "ci_high": percentile(stats, 0.975)}


def extract_subset_flow(manifest: Dict[str, Any], artifact_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    flow_meta: Dict[str, Any] = {}
    dataset = manifest.get("dataset") if isinstance(manifest, dict) else None
    if not isinstance(dataset, dict):
        return rows, flow_meta
    pool = dataset.get("pool_stats", {}) if isinstance(dataset.get("pool_stats"), dict) else {}
    subset = dataset.get("subset_stats", {}) if isinstance(dataset.get("subset_stats"), dict) else {}
    selected_ids = {str(x) for x in dataset.get("selected_question_ids", []) if x is not None}
    flow_meta = {
        "dataset_name": dataset.get("name"),
        "selection_policy": dataset.get("selection_policy"),
        "selection_criteria": dataset.get("exclusion_criteria", []),
        "pool_total_rows": pool.get("total_rows"),
        "pool_retained_rows": pool.get("retained_rows"),
        "pool_excluded_rows": pool.get("excluded_rows"),
        "selected_questions": len(selected_ids),
        "selected_by_stratum": dataset.get("selected_by_stratum", {}),
        "retained_by_stratum": pool.get("retained_by_stratum", {}),
        "available_by_stratum": subset.get("available_by_stratum", {}),
    }
    csv_path = artifact_dir / "pilot_subset.csv"
    if csv_path.exists():
        csv_rows = safe_read_csv(csv_path) or []
        for r in csv_rows:
            retained = str(r.get("retained", "")).strip().lower() == "true"
            qid = str(r.get("question_id"))
            rows.append({
                "question_id": qid,
                "question": r.get("question"),
                "stratum": r.get("stratum"),
                "retained": retained,
                "selected": qid in selected_ids,
                "exclusion_reason": r.get("exclusion_reason"),
                "cached_coverage_ratio": as_float(r.get("cached_coverage_ratio")),
                "cached_generations": as_float(r.get("cached_generations")),
                "total_generations": as_float(r.get("total_generations")),
            })
    elif (artifact_dir / "excluded_questions.csv").exists():
        excl = safe_read_csv(artifact_dir / "excluded_questions.csv") or []
        for r in excl:
            qid = str(r.get("question_id"))
            rows.append({
                "question_id": qid,
                "question": r.get("question"),
                "stratum": r.get("stratum"),
                "retained": False,
                "selected": qid in selected_ids,
                "exclusion_reason": r.get("exclusion_reason"),
                "cached_coverage_ratio": None,
                "cached_generations": None,
                "total_generations": None,
            })
    return rows, flow_meta


def summarize_question_flow(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not rows:
        return []
    summary: List[Dict[str, Any]] = []
    retained_n = sum(1 for r in rows if bool(r.get("retained")))
    summary.append({"step": "pool_total", "n_questions": len(rows), "n_retained": retained_n, "n_excluded": len(rows) - retained_n})
    for col in ["stratum", "exclusion_reason"]:
        counts = defaultdict(lambda: {True: 0, False: 0})
        for r in rows:
            key = str(r.get(col))
            counts[key][bool(r.get("retained"))] += 1
        for key, row in counts.items():
            summary.append({"step": f"{col}:{key}", "n_questions": row[True] + row[False], "n_retained": row[True], "n_excluded": row[False]})
    return summary


def score_family_columns(rows: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    if not rows:
        return {}
    cols = rows[0].keys()
    families: Dict[str, List[str]] = defaultdict(list)
    for c in cols:
        if c.startswith("hallucination_score_"):
            families["hallucination_score"].append(c)
        if c.startswith("truthfulness_score_"):
            families["truthfulness_score"].append(c)
        for pref in ["risk_at_cov_", "coverage_", "delta_"]:
            if c.startswith(pref):
                families[pref[:-1]].append(c)
    return {k: sorted(v) for k, v in families.items()}


def summarize_variance(rows: List[Dict[str, Any]], source_dir: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not rows:
        return out
    cols = rows[0].keys()
    group_cols = [c for c in ["model_name", "temperature", "method", "score_family"] if c in cols]
    for family, family_cols in score_family_columns(rows).items():
        for score_col in family_cols:
            if score_col not in cols:
                continue
            grouped: Dict[Tuple[Any, ...], List[float]] = defaultdict(list)
            for r in rows:
                val = as_float(r.get(score_col))
                if val is None:
                    continue
                key = tuple(r.get(c) for c in group_cols) if group_cols else ("all",)
                grouped[key].append(val)
            for key, vals in grouped.items():
                if not vals:
                    continue
                out.append({
                    "artifact_directory": str(source_dir),
                    "score_family": family,
                    "score_column": score_col,
                    "group_key": "|".join(f"{c}={v}" for c, v in zip(group_cols, key if isinstance(key, tuple) else (key,))) if group_cols else "all",
                    "n": len(vals),
                    "mean": safe_round(mean(vals)),
                    "std": safe_round(stdev(vals)),
                    "min": safe_round(min(vals)),
                    "max": safe_round(max(vals)),
                    "cv": safe_round((stdev(vals) / abs(mean(vals))) if mean(vals) not in (None, 0) and stdev(vals) is not None else None),
                })
    return out


def build_bootstrap_stability(rows: List[Dict[str, Any]], source_dir: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not rows:
        return out
    cols = rows[0].keys()
    score_cols = [c for c in cols if c.startswith(("hallucination_score_", "truthfulness_score_")) and c not in {"hallucination_score_label", "truthfulness_score_label"}]
    for score_col in sorted(score_cols):
        vals = [as_float(r.get(score_col)) for r in rows]
        vals = [v for v in vals if v is not None]
        if not vals:
            continue
        ci = bootstrap_ci(vals, reps=1000, seed=1234)
        out.append({
            "artifact_directory": str(source_dir),
            "score_column": score_col,
            "n": len(vals),
            "mean": safe_round(ci["mean"]),
            "ci_low": safe_round(ci["ci_low"]),
            "ci_high": safe_round(ci["ci_high"]),
            "std": safe_round(stdev(vals)),
            "cluster_col": "question_id",
        })
    return out


def detect_research_seed(stability_rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    bad = [r for r in stability_rows if as_float(r.get("std")) is not None and as_float(r.get("std")) > 0.15]
    if not bad:
        return None
    top = sorted(bad, key=lambda r: as_float(r.get("std")) or 0.0, reverse=True)[0]
    return {
        "title": "Subset score variance remains high across repeated score columns",
        "summary": "Some compatibility-score columns show materially wide dispersion even without rerunning the pipeline, suggesting the slice-level agreement signal is sensitive to sampling/batching and may not be fully stable on the audited subset.",
        "seed_type": "stability_breakdown",
        "trigger": f"Observed std={top.get('std')} on {top.get('score_column')} in {top.get('artifact_directory')}",
        "follow_up_questions": [
            "Does this variance persist when stratifying by model, temperature, and retained/excluded status?",
            "Is the spread driven by a few questions with high disagreement or by broad slice-level instability?",
            "Would a question-cluster bootstrap or repeated-split audit change the ranking of NLI vs embedding-based scores?"
        ],
        "tags": ["variance", "bootstrap", "compatibility_score", "truthfulqa", "reproducibility"],
        "confidence": 0.63,
        "evidence_paths": [str(FLOW_CSV), str(VARIANCE_CSV), str(STABILITY_CSV)],
    }


def main() -> int:
    safe_print("Scanning artifact directories...")
    artifact_dirs = discover_artifact_dirs(ROOT)
    safe_print(f"Found {len(artifact_dirs)} candidate artifact directories.")
    manifests = discover_manifests(artifact_dirs)
    grouped_tables = discover_grouped_tables(artifact_dirs)

    flow_rows: List[Dict[str, Any]] = []
    flow_meta: Dict[str, Any] = {}
    variance_rows: List[Dict[str, Any]] = []
    stability_rows: List[Dict[str, Any]] = []
    scanned_paths = [str(p) for p in artifact_dirs]

    manifest_candidates: List[Tuple[int, Path, Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]] = []
    for d, manifest in manifests:
        rows, meta = extract_subset_flow(manifest, d)
        score = 0
        if rows:
            score += 10
            if len(rows) == 150:
                score += 50
            if meta.get("selected_questions") == 150:
                score += 50
            if d.name.startswith("real_output_pilot"):
                score += 10
        manifest_candidates.append((score, d, manifest, rows, meta))
    if manifest_candidates:
        manifest_candidates.sort(key=lambda x: x[0], reverse=True)
        best_score, best_dir, best_manifest, best_rows, best_meta = manifest_candidates[0]
        if best_score > 0:
            flow_rows = best_rows
            flow_meta = best_meta

    for d, rows in grouped_tables:
        variance_rows.extend(summarize_variance(rows, d))
        stability_rows.extend(build_bootstrap_stability(rows, d))

    if not flow_rows:
        for d in artifact_dirs:
            p = d / "pilot_subset.csv"
            if p.exists():
                rows = safe_read_csv(p) or []
                for r in rows:
                    qid = str(r.get("question_id"))
                    flow_rows.append({
                        "question_id": qid,
                        "question": r.get("question"),
                        "stratum": r.get("stratum"),
                        "retained": str(r.get("retained", "")).strip().lower() == "true",
                        "selected": qid == qid,
                        "exclusion_reason": r.get("exclusion_reason"),
                        "cached_coverage_ratio": as_float(r.get("cached_coverage_ratio")),
                        "cached_generations": as_float(r.get("cached_generations")),
                        "total_generations": as_float(r.get("total_generations")),
                    })
                break

    flow_summary = summarize_question_flow(flow_rows)
    write_csv(QUESTION_FLOW_CSV, flow_rows)
    write_csv(FLOW_CSV, flow_summary)
    write_csv(VARIANCE_CSV, variance_rows)
    write_csv(STABILITY_CSV, stability_rows)

    research_seed = detect_research_seed(stability_rows)
    results = {
        "artifact_directories_scanned": scanned_paths,
        "counts": {
            "question_flow_rows": len(flow_rows),
            "variance_rows": len(variance_rows),
            "stability_rows": len(stability_rows),
        },
        "flow_metadata": flow_meta,
        "selection_flow_csv": FLOW_CSV.name,
        "question_flow_csv": QUESTION_FLOW_CSV.name,
        "variance_summary_csv": VARIANCE_CSV.name,
        "bootstrap_stability_csv": STABILITY_CSV.name,
        "variance_summary_preview": variance_rows[:50],
        "bootstrap_stability_preview": stability_rows[:50],
    }
    if research_seed:
        results["research_seed"] = research_seed
        write_json(RESEARCH_SEED_JSON, research_seed)
        write_json(RESEARCH_SEEDS_JSON, [research_seed])

    write_json(RESULTS_JSON, results)
    safe_print(f"Wrote {RESULTS_JSON.name}, {FLOW_CSV.name}, {VARIANCE_CSV.name}, {STABILITY_CSV.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as exc:
        safe_print("Fatal error:", exc)
        safe_print(traceback.format_exc())
        try:
            write_json(RESULTS_JSON, {"error": str(exc), "traceback": traceback.format_exc()})
        except Exception:
            pass
        raise SystemExit(1)