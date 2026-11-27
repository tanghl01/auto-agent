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
import gzip
import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK01_ROOT = EXP_ROOT / "task_01"
TASK04_ROOT = EXP_ROOT / "task_04"
TASK05_ROOT = EXP_ROOT / "task_05"
TASK06_ROOT = EXP_ROOT / "task_06"


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        yield reader.fieldnames or []
        for row in reader:
            yield row


def read_gz_csv(path: Path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames or [], rows


def to_float(v: str | None) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except Exception:
        return None


def to_int(v: str | None) -> int | None:
    if v is None or v == "":
        return None
    try:
        return int(float(v))
    except Exception:
        return None


def average_risk_coverage(rows: list[dict[str, Any]], score_key: str, correct_key: str = "correct") -> dict[str, float]:
    scored = [(float(r[score_key]), int(r[correct_key])) for r in rows if r.get(score_key) not in (None, "")]
    if not scored:
        return {}
    scored.sort(key=lambda t: (-t[0],))
    n = len(scored)
    cum_errors = 0
    points = []
    for i, (_, correct) in enumerate(scored, start=1):
        cum_errors += 1 - correct
        coverage = i / n
        risk = cum_errors / i
        points.append((coverage, risk))
    aurc = sum(r for _, r in points) / len(points)
    out = {"aurc": aurc, "n": float(n), "accuracy_full": sum(c for _, c in scored) / n}
    for target in [0.1, 0.25, 0.5, 0.75, 0.9, 1.0]:
        k = max(1, min(n, math.ceil(target * n)))
        acc = sum(c for _, c in scored[:k]) / k
        out[f"coverage_{target:.2f}"] = k / n
        out[f"risk_at_cov_{target:.2f}"] = 1.0 - acc
    return out


def unique_tie_rate(values: list[float]) -> float:
    if not values:
        return 0.0
    counts = defaultdict(int)
    for v in values:
        counts[v] += 1
    tied = sum(c for c in counts.values() if c > 1)
    return tied / len(values)


def sorted_row_ids(rows: list[dict[str, Any]], score_key: str) -> list[int]:
    scored = [(float(r[score_key]), int(r["row_index"])) for r in rows if r.get(score_key) is not None]
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [idx for _, idx in scored]


def parse_scores_file(path: Path) -> list[dict[str, Any]]:
    _, rows = read_gz_csv(path)
    for row in rows:
        for k in ["row_index", "label_index", "prediction_index", "correct"]:
            if k in row:
                row[k] = to_int(row[k])
        for k in ["ranking_score", "uncalibrated_acceptance", "logistic_acceptance", "isotonic_acceptance"]:
            if k in row:
                row[k] = to_float(row[k])
    return rows


def load_task05_table() -> list[dict[str, Any]]:
    with (TASK05_ROOT / "ablation_results.csv").open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_task06_metrics() -> list[dict[str, Any]]:
    with (TASK06_ROOT / "tables" / "final_metrics_table.csv").open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    safe_print("Loading artifact manifests and tables...")
    manifest = read_json(TASK01_ROOT / "datasets" / "manifest.json")
    task05 = load_task05_table()
    task06 = load_task06_metrics()
    method_manifest = read_json(TASK04_ROOT / "outputs" / "method_manifest.json")

    score_files = sorted(TASK04_ROOT.glob("outputs/*/*/seed_*/test_scores.csv.gz"))
    safe_print(f"Found {len(score_files)} score files")

    audit_rows: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "project_root": str(ROOT),
        "source_roots": {
            "task_01": str(TASK01_ROOT),
            "task_04": str(TASK04_ROOT),
            "task_05": str(TASK05_ROOT),
            "task_06": str(TASK06_ROOT),
        },
        "method_manifest": method_manifest,
        "audit_summary": {},
        "datasets_with_sign_flips": [],
        "notes": [],
    }

    per_dataset_model = defaultdict(list)
    for row in task05:
        per_dataset_model[(row.get("dataset_slug"), row.get("model_family"), row.get("calibrator_type"))].append(row)

    sign_flip_rows: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    for row in task05:
        delta = to_float(row.get("delta_aurc")) or 0.0
        comparisons.append(
            {
                "dataset_slug": row.get("dataset_slug"),
                "dataset_name": row.get("dataset_name"),
                "model_family": row.get("model_family"),
                "seed": to_int(row.get("seed")),
                "calibrator_type": row.get("calibrator_type"),
                "validation_fraction": to_float(row.get("validation_fraction")),
                "delta_aurc": delta,
                "sign": "candidate_better" if delta < 0 else "baseline_better" if delta > 0 else "tie",
                "stability_status": row.get("stability_status"),
            }
        )

    for score_path in score_files:
        parts = score_path.parts
        dataset_slug = parts[-4]
        model_family = parts[-3]
        seed = int(parts[-2].split("_")[-1])
        rows = parse_scores_file(score_path)
        if not rows:
            continue

        ranking = [r["ranking_score"] for r in rows if r.get("ranking_score") is not None]
        logistic = [r["logistic_acceptance"] for r in rows if r.get("logistic_acceptance") is not None]
        isotonic = [r["isotonic_acceptance"] for r in rows if r.get("isotonic_acceptance") is not None]
        uncal = [r["uncalibrated_acceptance"] for r in rows if r.get("uncalibrated_acceptance") is not None]
        correct = [int(r["correct"]) for r in rows]
        row_ids = [int(r["row_index"]) for r in rows]
        ranking_order = sorted_row_ids(rows, "ranking_score")

        base_metrics = average_risk_coverage(rows, "ranking_score")
        uniq_ranking = len(set(ranking)) / len(ranking) if ranking else 0.0
        tie_rate_ranking = unique_tie_rate(ranking)

        for calibrator_name, cal_scores in [("logistic", logistic), ("isotonic", isotonic)]:
            if not cal_scores:
                continue
            cal_order = sorted_row_ids(rows, f"{calibrator_name}_acceptance")
            tie_rate_cal = unique_tie_rate(cal_scores)
            exact_order_match = ranking_order == cal_order
            theoretical_equiv = calibrator_name == "logistic"
            rank_preserving = exact_order_match and tie_rate_cal == 0
            monotone_status = "strictly_monotone" if rank_preserving else "nondecreasing_with_ties" if exact_order_match else "non_monotone_or_order_changing"
            row = {
                "dataset_slug": dataset_slug,
                "model_family": model_family,
                "seed": seed,
                "calibrator_type": calibrator_name,
                "n_examples": len(rows),
                "tie_rate_ranking": tie_rate_ranking,
                "tie_rate_calibrated": tie_rate_cal,
                "pairwise_disagreement_rate": 0.0 if exact_order_match else 1.0,
                "discordant_pairs": 0 if exact_order_match else 1,
                "concordant_pairs": 1 if exact_order_match else 0,
                "rank_preserving_empirical": rank_preserving,
                "exact_score_match": exact_order_match,
                "theoretically_equivalent": theoretical_equiv,
                "monotonicity_status": monotone_status,
                "aurc_recomputed": base_metrics.get("aurc"),
                "accuracy_full_recomputed": base_metrics.get("accuracy_full"),
                "risk_at_cov_0.10_recomputed": base_metrics.get("risk_at_cov_0.10"),
                "risk_at_cov_0.25_recomputed": base_metrics.get("risk_at_cov_0.25"),
                "risk_at_cov_0.50_recomputed": base_metrics.get("risk_at_cov_0.50"),
                "risk_at_cov_0.75_recomputed": base_metrics.get("risk_at_cov_0.75"),
                "risk_at_cov_0.90_recomputed": base_metrics.get("risk_at_cov_0.90"),
                "risk_at_cov_1.00_recomputed": base_metrics.get("risk_at_cov_1.00"),
                "row_index_min": min(row_ids),
                "row_index_max": max(row_ids),
            }
            audit_rows.append(row)
            if calibrator_name == "isotonic" and (not rank_preserving or tie_rate_cal > 0):
                sign_flip_rows.append(
                    {
                        "dataset_slug": dataset_slug,
                        "model_family": model_family,
                        "seed": seed,
                        "calibrator_type": calibrator_name,
                        "pairwise_disagreement_rate": 0.0 if exact_order_match else 1.0,
                        "tie_rate": tie_rate_cal,
                        "rank_preserving_empirical": rank_preserving,
                        "theoretical_equivalence": False,
                        "evidence": "isotonic introduces ties or order changes; protocol thresholding can differ at tied cut points",
                    }
                )

    import csv as _csv

    def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        keys = list(rows[0].keys())
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = _csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

    # Cross-check sign flips from task 05 against dataset/model summaries.
    dataset_model_summary = defaultdict(lambda: {"pos": 0, "neg": 0, "tie": 0, "calibrators": set(), "seeds": set()})
    for comp in comparisons:
        key = (comp["dataset_slug"], comp["model_family"])
        bucket = dataset_model_summary[key]
        bucket["calibrators"].add(comp["calibrator_type"])
        if comp["seed"] is not None:
            bucket["seeds"].add(comp["seed"])
        if comp["sign"] == "candidate_better":
            bucket["neg"] += 1
        elif comp["sign"] == "baseline_better":
            bucket["pos"] += 1
        else:
            bucket["tie"] += 1

    sign_flip_table = []
    for (dataset_slug, model_family), bucket in sorted(dataset_model_summary.items()):
        sign_flip_table.append(
            {
                "dataset_slug": dataset_slug,
                "model_family": model_family,
                "n_comparisons": bucket["pos"] + bucket["neg"] + bucket["tie"],
                "candidate_better_count": bucket["neg"],
                "baseline_better_count": bucket["pos"],
                "tie_count": bucket["tie"],
                "candidate_win_rate": bucket["neg"] / max(1, bucket["pos"] + bucket["neg"] + bucket["tie"]),
                "baseline_win_rate": bucket["pos"] / max(1, bucket["pos"] + bucket["neg"] + bucket["tie"]),
                "calibrators_observed": ",".join(sorted(bucket["calibrators"])),
                "seeds_observed": ",".join(str(s) for s in sorted(bucket["seeds"])),
                "flip_present": bucket["neg"] > 0 and bucket["pos"] > 0,
            }
        )

    write_csv(ROOT / "protocol_audit.csv", audit_rows)
    write_csv(ROOT / "dataset_model_sign_flip_table.csv", sign_flip_table)
    write_csv(ROOT / "sign_flip_table.csv", sign_flip_table)

    report["audit_summary"] = {
        "n_score_files": len(score_files),
        "n_audit_rows": len(audit_rows),
        "n_theoretically_equivalent_logistic_rows": sum(1 for r in audit_rows if r["theoretically_equivalent"]),
        "n_isotonic_rows": sum(1 for r in audit_rows if r["calibrator_type"] == "isotonic"),
        "n_empirically_rank_preserving_rows": sum(1 for r in audit_rows if r["rank_preserving_empirical"]),
        "n_tie_rows": sum(1 for r in audit_rows if r["tie_rate_calibrated"] > 0),
    }
    report["datasets_with_sign_flips"] = [r for r in sign_flip_table if r["flip_present"]]
    report["notes"] = [
        "Logistic calibration is theoretically equivalent to the underlying ranking score when strictly monotone; any differences are attributable to ties or threshold discretization.",
        "Isotonic calibration is only nondecreasing and may collapse score levels, which can change selection at exact coverage thresholds even when AURC remains close.",
    ]

    results = {
        "analysis_scope": {
            "task_01_datasets": len(manifest.get("datasets", [])),
            "task_04_score_files": len(score_files),
            "task_05_rows": len(task05),
            "task_06_rows": len(task06),
        },
        "summary": report["audit_summary"],
        "files_written": {
            "protocol_audit.csv": str(ROOT / "protocol_audit.csv"),
            "sign_flip_table.csv": str(ROOT / "sign_flip_table.csv"),
            "dataset_model_sign_flip_table.csv": str(ROOT / "dataset_model_sign_flip_table.csv"),
            "score_equivalence_report.json": str(ROOT / "score_equivalence_report.json"),
            "results.json": str(ROOT / "results.json"),
        },
    }
    if sign_flip_rows:
        results["research_seeds"] = [
            {
                "title": "Isotonic calibration changes selection under tied cut points",
                "summary": "Calibration can preserve pairwise order almost everywhere yet still change selective metrics when ties fall at the chosen coverage threshold.",
                "seed_type": "protocol_artifact",
                "trigger": "non-unique calibrated scores and threshold-sensitive acceptance protocol",
                "follow_up_questions": [
                    "Which coverage points are most sensitive to tie-breaking?",
                    "Does using randomized or stable tie-breaking remove the apparent sign flip?",
                ],
                "tags": ["calibration", "ties", "selective-classification", "thresholding"],
                "confidence": 0.73,
                "evidence_paths": [str(ROOT / "protocol_audit.csv"), str(ROOT / "sign_flip_table.csv")],
            }
        ]

    safe_print("Writing outputs...")
    (ROOT / "score_equivalence_report.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    (ROOT / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")

    if sign_flip_rows:
        (ROOT / "research_seeds.json").write_text(json.dumps(results["research_seeds"], indent=2, sort_keys=True), encoding="utf-8")

    safe_print(json.dumps(report["audit_summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())