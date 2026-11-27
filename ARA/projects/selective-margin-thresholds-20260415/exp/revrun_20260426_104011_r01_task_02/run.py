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
from collections import defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent.parent
EXP_ROOT = PROJECT_ROOT / "exp"

TASK01_OUT = EXP_ROOT / "task_01" / "outputs"
TASK02_OUT = EXP_ROOT / "task_02" / "outputs"
TASK04_OUT = EXP_ROOT / "task_04" / "outputs"

RESULTS_JSON = ROOT / "results.json"
CONTROL_CSV = ROOT / "tree_control_selective_metrics.csv"
COMPARISON_CSV = ROOT / "head_to_head_table.csv"

TARGET_COVERAGES = [0.60, 0.70, 0.80, 0.90, 0.95]
TARGET_RISKS = [0.01, 0.02, 0.05, 0.10, 0.15]


def read_csv_dicts(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv_dicts(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def dump_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def as_float(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def as_int(x):
    if x is None:
        return None
    try:
        return int(float(x))
    except Exception:
        return None


def find_project_root(start):
    cur = start
    for _ in range(8):
        if (cur / "exp").is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return start.parent


def load_manifest():
    for candidate in [TASK01_OUT / "manifest.csv", EXP_ROOT / "task_01" / "outputs" / "manifest.csv"]:
        if candidate.exists():
            rows = read_csv_dicts(candidate)
            return rows, candidate
    return [], None


def load_score_rows():
    rows = []
    for path in TASK02_OUT.glob("scores/*/*/*_validation_scores.csv"):
        try:
            for row in read_csv_dicts(path):
                row["_source_path"] = str(path)
                rows.append(row)
        except Exception:
            continue
    return rows


def load_prediction_rows():
    rows = []
    for path in TASK02_OUT.glob("predictions/*/*/*_validation_predictions.csv"):
        try:
            for row in read_csv_dicts(path):
                row["_source_path"] = str(path)
                rows.append(row)
        except Exception:
            continue
    return rows


def load_control_thresholds():
    thresholds = {}
    for path in TASK02_OUT.glob("thresholds/*/hist_gradient_boosting/*_thresholds.json"):
        obj = read_json(path, {})
        if not isinstance(obj, dict):
            continue
        dataset = path.parts[-3]
        thresholds[dataset] = obj
    return thresholds


def load_task04_tables():
    metrics = read_csv_dicts(TASK04_OUT / "tables" / "metrics_table.csv") if (TASK04_OUT / "tables" / "metrics_table.csv").exists() else []
    thresholds = read_csv_dicts(TASK04_OUT / "tables" / "threshold_table.csv") if (TASK04_OUT / "tables" / "threshold_table.csv").exists() else []
    calibration = read_csv_dicts(TASK04_OUT / "tables" / "calibration_table.csv") if (TASK04_OUT / "tables" / "calibration_table.csv").exists() else []
    return metrics, thresholds, calibration


def score_column_name(cols):
    preferred = ["max_probability", "margin"]
    for name in preferred:
        if name in cols:
            return name
    for c in cols:
        if c.startswith("score__"):
            return c[len("score__") :]
    return None


def metric_from_rows(rows, key_field, target_field="target_index", correct_field="correct"):
    total = len(rows)
    if total == 0:
        return None
    accepted = 0
    incorrect = 0
    for row in rows:
        if as_int(row.get(key_field)) == 1:
            accepted += 1
            incorrect += 1 - int(as_int(row.get(correct_field)) or 0)
    coverage = accepted / total
    risk = incorrect / accepted if accepted else None
    return {"coverage": coverage, "selective_risk": risk, "accepted_count": accepted}


def threshold_for_target(values, labels, target_coverage):
    pairs = sorted(zip(values, labels), key=lambda x: x[0], reverse=True)
    n = len(pairs)
    if n == 0:
        return None
    k = max(1, int(math.ceil(target_coverage * n)))
    k = min(k, n)
    return pairs[k - 1][0]


def build_selective_summary(pred_rows, score_key):
    values = [as_float(r.get(score_key)) for r in pred_rows]
    labels = [int(as_int(r.get("correct")) or 0) for r in pred_rows]
    cleaned = [(v, y) for v, y in zip(values, labels) if v is not None]
    if not cleaned:
        return None
    vals = [v for v, _ in cleaned]
    ys = [y for _, y in cleaned]
    total = len(vals)
    order = sorted(range(total), key=lambda i: vals[i], reverse=True)
    aurc = 0.0
    prev_cov = 0.0
    prev_risk = 0.0
    cum_err = 0
    out = {"targets": {}, "coverage_at_fixed_risk": {}, "aurc": None}
    curve_cov = []
    curve_risk = []
    for rank, idx in enumerate(order, start=1):
        cum_err += 1 - ys[idx]
        cov = rank / total
        risk = cum_err / rank
        curve_cov.append(cov)
        curve_risk.append(risk)
        aurc += (cov - prev_cov) * ((prev_risk + risk) / 2)
        prev_cov = cov
        prev_risk = risk
    out["aurc"] = aurc
    out["curve"] = {"coverage": curve_cov, "selective_risk": curve_risk, "aurc": aurc}
    for tc in TARGET_COVERAGES:
        thr = threshold_for_target(vals, ys, tc)
        accepted = [i for i, v in enumerate(vals) if v >= thr]
        acc = len(accepted)
        errs = sum(1 - ys[i] for i in accepted)
        out["targets"][f"{tc:.2f}"] = {
            "target_coverage": tc,
            "threshold": thr,
            "coverage": acc / total,
            "accepted_count": acc,
            "selective_risk": errs / acc if acc else None,
        }
    for tr in TARGET_RISKS:
        sorted_idx = order
        acc = 0
        errs = 0
        thr = None
        for rank, idx in enumerate(sorted_idx, start=1):
            acc += 1
            errs += 1 - ys[idx]
            if acc and errs / acc <= tr:
                thr = vals[idx]
        if thr is None:
            thr = vals[sorted_idx[0]]
            acc = 1
            errs = 1 - ys[sorted_idx[0]]
        out["coverage_at_fixed_risk"][f"{tr:.4f}"] = {
            "target_risk": tr,
            "threshold": thr,
            "coverage": acc / total,
            "accepted_count": acc,
            "achieved_risk": errs / acc if acc else None,
        }
    return out


def parse_model_profile(metrics_path, model_name):
    obj = read_json(metrics_path, {})
    profile = {"model_name": model_name}
    if isinstance(obj, dict):
        for k in ["train_seconds", "feature_count_after_preprocessing", "class_count"]:
            if k in obj:
                profile[k] = obj[k]
    profile["model_type"] = model_name
    profile["parameter_count_proxy"] = None
    return profile


def main():
    safe_print("Scanning archived artifacts")
    manifest_rows, _ = load_manifest()
    score_rows = load_score_rows()
    pred_rows = load_prediction_rows()
    task04_metrics, task04_thresholds, task04_calibration = load_task04_tables()
    control_thresholds = load_control_thresholds()

    selected_datasets = sorted({p.parent.parent.name for p in TASK02_OUT.glob("scores/*/hist_gradient_boosting/*_validation_scores.csv")})

    control_rows = []
    compare_rows = []
    surprises = []

    for ds in selected_datasets:
        val_pred_path = TASK02_OUT / "predictions" / ds / "hist_gradient_boosting" / "seed_42_validation_predictions.csv"
        test_pred_path = TASK02_OUT / "predictions" / ds / "hist_gradient_boosting" / "seed_42_test_predictions.csv"
        val_score_path = TASK02_OUT / "scores" / ds / "hist_gradient_boosting" / "seed_42_validation_scores.csv"
        test_score_path = TASK02_OUT / "scores" / ds / "hist_gradient_boosting" / "seed_42_test_scores.csv"
        metrics_path = TASK02_OUT / "metrics" / ds / "hist_gradient_boosting" / "seed_42_metrics.json"
        if not val_score_path.exists() or not test_score_path.exists():
            safe_print(f"Skipping {ds}: missing score files")
            continue
        val_scores = read_csv_dicts(val_score_path)
        test_scores = read_csv_dicts(test_score_path)
        if not val_scores or not test_scores:
            continue
        score_key = score_column_name(val_scores[0].keys())
        if score_key is None:
            safe_print(f"Skipping {ds}: no usable score column")
            continue
        summary = build_selective_summary(val_scores, score_key)
        if summary is None:
            continue
        test_total = len(test_scores)
        test_selected = []
        for target_cov, info in summary["targets"].items():
            thr = info["threshold"]
            accepted = [r for r in test_scores if as_float(r.get(score_key)) is not None and as_float(r.get(score_key)) >= thr]
            acc = len(accepted)
            errs = sum(1 - (as_int(r.get("correct")) or 0) for r in accepted)
            row = {
                "dataset_slug": ds,
                "baseline": "hist_gradient_boosting",
                "target_coverage": float(target_cov),
                "threshold": thr,
                "acceptance_rate": acc / test_total if test_total else None,
                "accepted_count": acc,
                "selective_accuracy": 1 - (errs / acc if acc else 0.0) if acc else None,
                "selective_risk": errs / acc if acc else None,
                "overall_accuracy": sum(int(as_int(r.get("correct")) or 0) for r in test_scores) / test_total if test_total else None,
                "overall_nll": None,
                "overall_ece": None,
                "overall_brier": None,
                "aurc": summary["aurc"],
                "score_name": score_key,
            }
            control_rows.append(row)
            test_selected.append(row)
        profile = parse_model_profile(metrics_path, "hist_gradient_boosting")
        for k, v in profile.items():
            if k != "model_name":
                control_rows[-1][k] = v
    for ds in selected_datasets:
        compare_rows.append({
            "dataset_slug": ds,
            "margin_selective_risk_0p90": next((as_float(r.get("sr_cov_0.90")) for r in task04_metrics if r.get("model_name") == ds and r.get("score_name") == "calibrated_margin" and r.get("split") == "test"), None),
            "pmax_selective_risk_0p90": next((as_float(r.get("sr_cov_0.90")) for r in task04_metrics if r.get("model_name") == ds and r.get("score_name") == "max_probability" and r.get("split") == "test"), None),
            "tree_selective_risk_0p90": next((r.get("selective_risk") for r in control_rows if r.get("dataset_slug") == ds and abs(float(r.get("target_coverage", 0)) - 0.9) < 1e-9), None),
        })

    control_fieldnames = sorted({k for r in control_rows for k in r.keys()})
    write_csv_dicts(CONTROL_CSV, control_rows, control_fieldnames)
    compare_fieldnames = sorted({k for r in compare_rows for k in r.keys()})
    write_csv_dicts(COMPARISON_CSV, compare_rows, compare_fieldnames)

    tree_090 = [r for r in control_rows if float(r.get("target_coverage", 0)) == 0.9]
    avg_tree_risk = sum(r["selective_risk"] for r in tree_090 if r.get("selective_risk") is not None) / max(1, len(tree_090))
    avg_margin_risk = None
    avg_pmax_risk = None
    if task04_metrics:
        m90 = [r for r in task04_metrics if r.get("score_name") == "calibrated_margin" and r.get("split") == "test" and as_float(r.get("sr_cov_0.90")) is not None]
        p90 = [r for r in task04_metrics if r.get("score_name") == "max_probability" and r.get("split") == "test" and as_float(r.get("sr_cov_0.90")) is not None]
        if m90:
            avg_margin_risk = sum(as_float(r.get("sr_cov_0.90")) for r in m90 if as_float(r.get("sr_cov_0.90")) is not None) / len(m90)
        if p90:
            avg_pmax_risk = sum(as_float(r.get("sr_cov_0.90")) for r in p90 if as_float(r.get("sr_cov_0.90")) is not None) / len(p90)

    if avg_margin_risk is not None and avg_tree_risk is not None and avg_tree_risk > avg_margin_risk + 0.02:
        surprises.append({
            "title": "Tree control underperforms calibrated margin at matched 0.90 coverage",
            "summary": f"Average selective risk at 0.90 coverage is higher for hist_gradient_boosting ({avg_tree_risk:.4f}) than calibrated margin ({avg_margin_risk:.4f}).",
            "seed_type": "negative_result",
            "trigger": "head_to_head selective comparison at 0.90 coverage",
            "follow_up_questions": [
                "Is the tree control being compared on the same validation-derived thresholding rule as the margin baseline?",
                "Does the gap persist on the fixed-risk operating points?",
            ],
            "tags": ["selective-classification", "tree-control", "calibration", "baseline-gap"],
            "confidence": 0.72,
            "evidence_paths": [str(CONTROL_CSV), str(TASK04_OUT / "tables" / "metrics_table.csv")],
        })

    results = {
        "status": "ok",
        "n_datasets": len(selected_datasets),
        "control_baseline": "hist_gradient_boosting",
        "source_artifacts": {
            "task_01_manifest": str(TASK01_OUT / "manifest.csv"),
            "task_02_scores_root": str(TASK02_OUT / "scores"),
            "task_02_predictions_root": str(TASK02_OUT / "predictions"),
            "task_04_tables_root": str(TASK04_OUT / "tables"),
        },
        "outputs": {
            "control_csv": str(CONTROL_CSV),
            "comparison_csv": str(COMPARISON_CSV),
        },
        "summary": {
            "avg_selective_risk_at_0p90": avg_tree_risk,
            "avg_margin_selective_risk_at_0p90": avg_margin_risk,
            "avg_pmax_selective_risk_at_0p90": avg_pmax_risk,
        },
        "research_seed": surprises[0] if len(surprises) == 1 else None,
        "research_seeds": surprises if len(surprises) > 1 else None,
    }
    if results["research_seed"] is None:
        results.pop("research_seed")
    if results["research_seeds"] is None:
        results.pop("research_seeds")
    dump_json(RESULTS_JSON, results)
    if surprises:
        dump_json(ROOT / ("research_seed.json" if len(surprises) == 1 else "research_seeds.json"), surprises[0] if len(surprises) == 1 else surprises)
    safe_print(f"Wrote {RESULTS_JSON}")
    safe_print(f"Wrote {CONTROL_CSV}")
    safe_print(f"Wrote {COMPARISON_CSV}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise