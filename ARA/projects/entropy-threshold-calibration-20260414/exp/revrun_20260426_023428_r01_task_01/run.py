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

import csv
import gzip
import json
import math
import os
import random
import statistics
import sys
import traceback
from pathlib import Path


PRINT_ENABLED = True


def safe_print(*args, **kwargs):
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
EXP_DIR = SCRIPT_PATH.parent.parent
PROJECT_DIR = EXP_DIR.parent

RESULTS_JSON = TASK_DIR / "results.json"
MATCHED_CSV = TASK_DIR / "matched_achieved_coverage_risk.csv"
DISPERSION_CSV = TASK_DIR / "coverage_dispersion_audit.csv"
VARIANCE_CSV = TASK_DIR / "test_resampling_variance_decomposition.csv"
UNCERTAINTY_FIG = TASK_DIR / "uncertainty_bands.svg"
CALIBRATION_FIG = TASK_DIR / "coverage_variability_calibration.svg"
RESEARCH_SEED_JSON = TASK_DIR / "research_seed.json"

TARGET_COVERAGES = [0.80, 0.90]
SUBSET_SIZES = [50, 250]
REPEATS = 250
BOOTSTRAP_REPEATS = 120
METHOD_SPECS = [
    {"method_key": "naive_quantile", "method_label": "Naive", "family": "naive", "delta": None},
    {"method_key": "wilson_lcb_80", "method_label": "Wilson-LCB 80%", "family": "wilson", "delta": 0.20},
    {"method_key": "exact_cp_lcb_80", "method_label": "Exact/Beta-LCB 80%", "family": "exact", "delta": 0.20},
    {"method_key": "dkw_lcb_80", "method_label": "DKW-LCB 80%", "family": "dkw", "delta": 0.20},
]
DESIRED_SETTINGS = [
    ("adult_income", "gradient_boosted_trees"),
    ("adult_income", "logistic_regression"),
    ("default_credit_card_clients", "random_forest"),
    ("default_credit_card_clients", "logistic_regression"),
]
CALIBRATION_PREFERENCE = ["temperature", "isotonic", "platt", "none", "raw"]
MAX_SELECTED_SETTINGS = 4


def to_jsonable(value):
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [to_jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def write_json(path, payload):
    path.write_text(json.dumps(to_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path, rows):
    rows = list(rows)
    fieldnames = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: to_jsonable(row.get(key)) for key in fieldnames})


def discover_metric_columns(columns, prefixes):
    matched = []
    for prefix in prefixes:
        for column in columns:
            if column.startswith(prefix) and column not in matched:
                matched.append(column)
    return sorted(matched)


def normal_quantile(prob):
    if prob <= 0.0:
        return -1e9
    if prob >= 1.0:
        return 1e9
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
    phigh = 1.0 - plow
    if prob < plow:
        q = math.sqrt(-2.0 * math.log(prob))
        return (
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    if prob > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - prob))
        return -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    q = prob - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
    ) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def log_comb(n, k):
    if k < 0 or k > n:
        return float("-inf")
    return math.lgamma(n + 1.0) - math.lgamma(k + 1.0) - math.lgamma(n - k + 1.0)


def binom_cdf(k, n, p):
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0 if k < n else 1.0
    total = 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    for i in range(0, k + 1):
        total += math.exp(log_comb(n, i) + i * log_p + (n - i) * log_q)
    return min(1.0, max(0.0, total))


def beta_ppf_via_binomial(prob, a, b, steps=80):
    if a <= 0 or b <= 0:
        return 0.0
    if prob <= 0.0:
        return 0.0
    if prob >= 1.0:
        return 1.0
    n = int(a + b - 1)
    k = int(a - 1)
    lo = 0.0
    hi = 1.0
    for _ in range(steps):
        mid = 0.5 * (lo + hi)
        cdf = 1.0 - binom_cdf(k, n, mid)
        if cdf >= prob:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def mean(values):
    return sum(values) / float(len(values)) if values else float("nan")


def variance(values, ddof=1):
    if not values or len(values) <= ddof:
        return 0.0
    mu = mean(values)
    return sum((v - mu) ** 2 for v in values) / float(len(values) - ddof)


def stddev(values, ddof=1):
    return math.sqrt(max(0.0, variance(values, ddof=ddof)))


def quantile(values, q):
    if not values:
        return float("nan")
    ordered = sorted(values)
    if q <= 0.0:
        return ordered[0]
    if q >= 1.0:
        return ordered[-1]
    pos = (len(ordered) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordered[lo]
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def percentile_band(values):
    return {
        "mean": mean(values),
        "q05": quantile(values, 0.05),
        "q25": quantile(values, 0.25),
        "q50": quantile(values, 0.50),
        "q75": quantile(values, 0.75),
        "q95": quantile(values, 0.95),
        "sd": stddev(values),
    }


def parse_probability_row(row):
    prob = None
    cls = row.get("class_label")
    if cls is not None and "probability" in row:
        try:
            if int(float(cls)) == 1:
                prob = float(row["probability"])
                return prob
        except Exception:
            pass
    for key in ("prob_pos", "raw_prob_pos", "probability_pos", "positive_probability", "score_pos"):
        if key in row and row[key] not in ("", None):
            return float(row[key])
    if "probability" in row:
        return float(row["probability"])
    return None


def open_csv_auto(path):
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def load_prediction_pairs(path):
    grouped = {}
    with open_csv_auto(path) as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        for row in reader:
            row_index = row.get("row_index")
            if row_index in (None, ""):
                continue
            prob_pos = parse_probability_row(row)
            if prob_pos is None:
                continue
            y_true = int(float(row["y_true"]))
            score = None
            for key in ("entropy_bits", "score", "uncertainty", "entropy"):
                if key in row and row[key] not in ("", None):
                    score = float(row[key])
                    break
            if score is None:
                p = min(max(prob_pos, 1e-12), 1.0 - 1e-12)
                score = -(p * math.log(p) + (1.0 - p) * math.log(1.0 - p))
            entry = grouped.setdefault(
                row_index,
                {
                    "row_index": int(float(row_index)),
                    "y_true": y_true,
                    "prob_pos": prob_pos,
                    "score": score,
                },
            )
            cls = row.get("class_label")
            if entry["prob_pos"] is None or cls in ("1", 1, 1.0, "1.0"):
                entry["prob_pos"] = prob_pos
                entry["score"] = score
    records = []
    for item in grouped.values():
        prob_pos = min(max(float(item["prob_pos"]), 1e-12), 1.0 - 1e-12)
        pred = 1 if prob_pos >= 0.5 else 0
        records.append(
            {
                "row_index": item["row_index"],
                "y_true": int(item["y_true"]),
                "prob_pos": prob_pos,
                "score": float(item["score"]),
                "error": 1 if pred != int(item["y_true"]) else 0,
            }
        )
    records.sort(key=lambda x: (x["score"], x["row_index"]))
    return records, columns


def load_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def list_prediction_candidates():
    root = EXP_DIR / "task_02" / "outputs" / "predictions"
    candidates = []
    if root.exists():
        for validation_path in root.glob("*/*/*/*/validation_predictions.csv.gz"):
            calibration = validation_path.parent.name
            model_dir = validation_path.parent.parent
            split_dir = model_dir.parent
            dataset_dir = split_dir.parent
            test_path = validation_path.parent / "test_predictions.csv.gz"
            if test_path.exists():
                candidates.append(
                    {
                        "dataset": dataset_dir.name,
                        "split_id": split_dir.name,
                        "model_family": model_dir.name,
                        "calibration_method": calibration,
                        "validation_path": validation_path,
                        "test_path": test_path,
                    }
                )
    for dataset_dir in root.glob("*/*/*"):
        raw_validation = dataset_dir / "raw_validation_predictions.csv.gz"
        raw_test = dataset_dir / "raw_test_predictions.csv.gz"
        if raw_validation.exists() and raw_test.exists():
            model_dir = dataset_dir
            split_dir = model_dir.parent
            dataset_root = split_dir.parent
            candidates.append(
                {
                    "dataset": dataset_root.name,
                    "split_id": split_dir.name,
                    "model_family": model_dir.name,
                    "calibration_method": "raw",
                    "validation_path": raw_validation,
                    "test_path": raw_test,
                }
            )
    return candidates


def choose_representative_settings():
    manifest_rows, _ = load_csv_rows(EXP_DIR / "task_02" / "outputs" / "metrics" / "split_manifest.csv")
    manifest_by_key = {}
    for row in manifest_rows:
        manifest_by_key[(row.get("dataset"), row.get("split_id"))] = row

    candidates = list_prediction_candidates()
    grouped = {}
    for item in candidates:
        grouped.setdefault((item["dataset"], item["model_family"]), []).append(item)

    chosen = []
    for dataset, model_family in DESIRED_SETTINGS:
        options = grouped.get((dataset, model_family), [])
        if not options:
            continue
        def option_key(item):
            calibration_rank = CALIBRATION_PREFERENCE.index(item["calibration_method"]) if item["calibration_method"] in CALIBRATION_PREFERENCE else len(CALIBRATION_PREFERENCE)
            manifest = manifest_by_key.get((item["dataset"], item["split_id"]), {})
            val_size = int(float(manifest.get("validation_size", 0) or 0))
            test_size = int(float(manifest.get("test_size", 0) or 0))
            prevalence_distance = abs(float(manifest.get("requested_prevalence", 0.2) or 0.2) - 0.2)
            return (calibration_rank, -val_size, -test_size, prevalence_distance, item["split_id"])
        best = sorted(options, key=option_key)[0]
        manifest = manifest_by_key.get((best["dataset"], best["split_id"]), {})
        best = dict(best)
        best["manifest"] = manifest
        chosen.append(best)
        if len(chosen) >= MAX_SELECTED_SETTINGS:
            break
    return chosen


def choose_rank_naive(m, target_coverage):
    return max(1, min(m, int(round(target_coverage * m))))


def wilson_lower_bound(rank, m, delta):
    phat = rank / float(m)
    z = normal_quantile(1.0 - delta)
    denom = 1.0 + (z * z) / float(m)
    center = phat + (z * z) / (2.0 * m)
    radius = z * math.sqrt((phat * (1.0 - phat) / m) + ((z * z) / (4.0 * m * m)))
    return max(0.0, (center - radius) / denom)


def exact_lower_bound(rank, m, delta):
    return beta_ppf_via_binomial(delta, rank, m + 1 - rank)


def choose_rank_lcb(m, target_coverage, delta, family):
    for rank in range(1, m + 1):
        if family == "wilson":
            lower = wilson_lower_bound(rank, m, delta)
        else:
            lower = exact_lower_bound(rank, m, delta)
        if lower >= target_coverage:
            return rank
    return m


def choose_rank_dkw(m, target_coverage, delta):
    epsilon = math.sqrt(math.log(1.0 / delta) / (2.0 * m))
    rank = int(math.ceil((target_coverage + epsilon) * m))
    return max(1, min(m, rank))


def choose_rank(m, target_coverage, method_spec):
    family = method_spec["family"]
    if family == "naive":
        return choose_rank_naive(m, target_coverage)
    if family == "wilson":
        return choose_rank_lcb(m, target_coverage, method_spec["delta"], "wilson")
    if family == "exact":
        return choose_rank_lcb(m, target_coverage, method_spec["delta"], "exact")
    if family == "dkw":
        return choose_rank_dkw(m, target_coverage, method_spec["delta"])
    raise ValueError(f"Unsupported family: {family}")


def threshold_from_subset(subset_records, rank):
    ordered = sorted(subset_records, key=lambda x: (x["score"], x["row_index"]))
    return ordered[rank - 1]["score"], ordered


def evaluate_threshold(test_records, threshold):
    retained = [row for row in test_records if row["score"] <= threshold]
    coverage = len(retained) / float(len(test_records)) if test_records else 0.0
    if retained:
        risk = sum(row["error"] for row in retained) / float(len(retained))
    else:
        risk = 1.0
    return coverage, risk, len(retained)


def bootstrap_test_risk(test_records, threshold, rng, repeats):
    n = len(test_records)
    if n == 0:
        return {"mean": 1.0, "var": 0.0, "sd": 0.0}
    risks = []
    for _ in range(repeats):
        retained_errors = []
        retained_count = 0
        for _j in range(n):
            row = test_records[rng.randrange(n)]
            if row["score"] <= threshold:
                retained_count += 1
                retained_errors.append(row["error"])
        if retained_count == 0:
            risks.append(1.0)
        else:
            risks.append(sum(retained_errors) / float(retained_count))
    return {"mean": mean(risks), "var": variance(risks, ddof=1), "sd": stddev(risks, ddof=1)}


def beta_order_stat_summary(rank, m):
    alpha = float(rank)
    beta_param = float(m + 1 - rank)
    mu = alpha / float(m + 1)
    var = (alpha * beta_param) / (((m + 1) ** 2) * (m + 2))
    return {"mean": mu, "var": var, "sd": math.sqrt(max(0.0, var))}


def finite_population_summary(rank, m, n_population):
    base = beta_order_stat_summary(rank, m)
    if n_population <= 1 or m >= n_population:
        fpc = 0.0
    else:
        fpc = max(0.0, (n_population - m) / float(n_population - 1))
    fpc_var = base["var"] * fpc
    return {"mean": base["mean"], "var": fpc_var, "sd": math.sqrt(max(0.0, fpc_var)), "fpc_factor": fpc}


def serfling_radius(n_population, m, delta):
    if m <= 0 or n_population <= 1:
        return 0.0
    factor = max(0.0, 1.0 - (m - 1.0) / n_population)
    return math.sqrt(max(0.0, factor * math.log(1.0 / max(delta, 1e-12)) / (2.0 * m)))


def build_empirical_curve(test_records):
    ordered = sorted(test_records, key=lambda x: (x["score"], x["row_index"]))
    curve = []
    retained_errors = 0
    n = len(ordered)
    for i, row in enumerate(ordered, start=1):
        retained_errors += row["error"]
        curve.append(
            {
                "coverage": i / float(n),
                "risk": retained_errors / float(i),
                "threshold": row["score"],
                "accepted_count": i,
            }
        )
    return curve


def interpolate_curve(curve, target_coverage):
    if not curve:
        return {"coverage": 0.0, "risk": 1.0, "threshold": None}
    best = min(curve, key=lambda row: abs(row["coverage"] - target_coverage))
    return dict(best)


def sample_without_replacement(records, subset_size, rng):
    if subset_size >= len(records):
        return list(records)
    return rng.sample(records, subset_size)


def run_setting_audit(setting, rng):
    safe_print(f"[load] {setting['dataset']} {setting['split_id']} {setting['model_family']} {setting['calibration_method']}")
    validation_records, validation_columns = load_prediction_pairs(setting["validation_path"])
    test_records, test_columns = load_prediction_pairs(setting["test_path"])
    available_metric_columns = {
        "validation_metric_columns": discover_metric_columns(validation_columns, ["risk_at_cov_", "coverage_", "threshold_", "delta_"]),
        "test_metric_columns": discover_metric_columns(test_columns, ["risk_at_cov_", "coverage_", "threshold_", "delta_"]),
    }
    validation_size = len(validation_records)
    test_size = len(test_records)
    curve = build_empirical_curve(test_records)
    matched_rows = []
    raw_runs = []
    for subset_size in SUBSET_SIZES:
        if subset_size > validation_size:
            continue
        for target_coverage in TARGET_COVERAGES:
            safe_print(f"[resample] subset={subset_size} target={target_coverage:.2f}")
            for repeat_id in range(REPEATS):
                subset = sample_without_replacement(validation_records, subset_size, rng)
                for method_spec in METHOD_SPECS:
                    rank = choose_rank(subset_size, target_coverage, method_spec)
                    threshold, _ordered_subset = threshold_from_subset(subset, rank)
                    realized_coverage, selective_risk, accepted_count = evaluate_threshold(test_records, threshold)
                    matched_point = interpolate_curve(curve, realized_coverage)
                    bootstrap = bootstrap_test_risk(test_records, threshold, rng, BOOTSTRAP_REPEATS)
                    raw_runs.append(
                        {
                            "dataset": setting["dataset"],
                            "split_id": setting["split_id"],
                            "model_family": setting["model_family"],
                            "calibration_method": setting["calibration_method"],
                            "subset_size": subset_size,
                            "target_coverage": target_coverage,
                            "repeat_id": repeat_id,
                            "method_key": method_spec["method_key"],
                            "method_label": method_spec["method_label"],
                            "selected_rank": rank,
                            "selected_threshold": threshold,
                            "realized_coverage": realized_coverage,
                            "selective_risk": selective_risk,
                            "accepted_count": accepted_count,
                            "matched_curve_coverage": matched_point["coverage"],
                            "matched_curve_risk": matched_point["risk"],
                            "risk_minus_matched_curve": selective_risk - matched_point["risk"],
                            "bootstrap_risk_mean": bootstrap["mean"],
                            "bootstrap_risk_var": bootstrap["var"],
                        }
                    )
    grouped = {}
    for row in raw_runs:
        grouped.setdefault(
            (
                row["dataset"],
                row["split_id"],
                row["model_family"],
                row["calibration_method"],
                row["subset_size"],
                row["target_coverage"],
                row["method_key"],
            ),
            [],
        ).append(row)
    for key, rows in grouped.items():
        coverages = [row["realized_coverage"] for row in rows]
        risks = [row["selective_risk"] for row in rows]
        deltas = [row["risk_minus_matched_curve"] for row in rows]
        exemplar = rows[0]
        matched_rows.append(
            {
                "dataset": exemplar["dataset"],
                "split_id": exemplar["split_id"],
                "model_family": exemplar["model_family"],
                "calibration_method": exemplar["calibration_method"],
                "subset_size": exemplar["subset_size"],
                "target_coverage": exemplar["target_coverage"],
                "method_key": exemplar["method_key"],
                "method_label": exemplar["method_label"],
                "repeats": len(rows),
                **{f"coverage_{k}": v for k, v in percentile_band(coverages).items()},
                **{f"risk_{k}": v for k, v in percentile_band(risks).items()},
                **{f"risk_minus_matched_curve_{k}": v for k, v in percentile_band(deltas).items()},
            }
        )
    return {
        "setting": setting,
        "validation_size": validation_size,
        "test_size": test_size,
        "available_metric_columns": available_metric_columns,
        "validation_records": validation_records,
        "test_records": test_records,
        "raw_runs": raw_runs,
        "matched_rows": matched_rows,
    }


def build_dispersion_rows(setting_results):
    rows = []
    for result in setting_results:
        setting = result["setting"]
        validation_size = result["validation_size"]
        grouped = {}
        for row in result["raw_runs"]:
            grouped.setdefault((row["subset_size"], row["target_coverage"], row["method_key"]), []).append(row)
        for (subset_size, target_coverage, method_key), group_rows in grouped.items():
            coverages = [row["realized_coverage"] for row in group_rows]
            exemplar = group_rows[0]
            rank = exemplar["selected_rank"]
            beta_pred = beta_order_stat_summary(rank, subset_size)
            fpc_pred = finite_population_summary(rank, subset_size, validation_size)
            delta = next((spec["delta"] for spec in METHOD_SPECS if spec["method_key"] == method_key), 0.20) or 0.20
            rows.append(
                {
                    "dataset": setting["dataset"],
                    "split_id": setting["split_id"],
                    "model_family": setting["model_family"],
                    "calibration_method": setting["calibration_method"],
                    "subset_size": subset_size,
                    "target_coverage": target_coverage,
                    "method_key": exemplar["method_key"],
                    "method_label": exemplar["method_label"],
                    "validation_size": validation_size,
                    "repeats": len(group_rows),
                    "selected_rank": rank,
                    "observed_coverage_mean": mean(coverages),
                    "observed_coverage_sd": stddev(coverages),
                    "observed_coverage_var": variance(coverages),
                    "iid_beta_mean": beta_pred["mean"],
                    "iid_beta_sd": beta_pred["sd"],
                    "iid_beta_var": beta_pred["var"],
                    "finite_population_mean": fpc_pred["mean"],
                    "finite_population_sd": fpc_pred["sd"],
                    "finite_population_var": fpc_pred["var"],
                    "fpc_factor": fpc_pred["fpc_factor"],
                    "sd_ratio_observed_to_iid_beta": (stddev(coverages) / beta_pred["sd"]) if beta_pred["sd"] > 0 else None,
                    "sd_ratio_observed_to_fpc": (stddev(coverages) / fpc_pred["sd"]) if fpc_pred["sd"] > 0 else None,
                    "serfling_radius": serfling_radius(validation_size, subset_size, delta),
                    "coverage_band_q05": quantile(coverages, 0.05),
                    "coverage_band_q95": quantile(coverages, 0.95),
                }
            )
    return rows


def build_variance_rows(setting_results):
    rows = []
    for result in setting_results:
        grouped = {}
        for row in result["raw_runs"]:
            grouped.setdefault((row["subset_size"], row["target_coverage"], row["method_key"]), []).append(row)
        for (_subset_size, _target_coverage, _method_key), group_rows in grouped.items():
            risks = [row["selective_risk"] for row in group_rows]
            cond_means = [row["bootstrap_risk_mean"] for row in group_rows]
            cond_vars = [row["bootstrap_risk_var"] for row in group_rows]
            exemplar = group_rows[0]
            total_var = variance(risks)
            threshold_var = variance(cond_means)
            test_var = mean(cond_vars)
            rows.append(
                {
                    "dataset": exemplar["dataset"],
                    "split_id": exemplar["split_id"],
                    "model_family": exemplar["model_family"],
                    "calibration_method": exemplar["calibration_method"],
                    "subset_size": exemplar["subset_size"],
                    "target_coverage": exemplar["target_coverage"],
                    "method_key": exemplar["method_key"],
                    "method_label": exemplar["method_label"],
                    "repeats": len(group_rows),
                    "total_selective_risk_var": total_var,
                    "threshold_selection_var_component": threshold_var,
                    "test_resampling_var_component": test_var,
                    "residual_var_component": max(0.0, total_var - threshold_var - test_var),
                    "threshold_selection_sd_component": math.sqrt(max(0.0, threshold_var)),
                    "test_resampling_sd_component": math.sqrt(max(0.0, test_var)),
                    "total_selective_risk_sd": math.sqrt(max(0.0, total_var)),
                    "share_threshold_selection": (threshold_var / total_var) if total_var > 0 else None,
                    "share_test_resampling": (test_var / total_var) if total_var > 0 else None,
                }
            )
    return rows


def create_svg_line_chart(path, title, x_values, series, x_label, y_label):
    width = 980
    height = 540
    margin_left = 80
    margin_right = 20
    margin_top = 60
    margin_bottom = 60
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    all_y = []
    for item in series:
        all_y.extend(item.get("y_values", []))
        all_y.extend(item.get("lo_values", []))
        all_y.extend(item.get("hi_values", []))
    y_min = min(all_y) if all_y else 0.0
    y_max = max(all_y) if all_y else 1.0
    if y_max <= y_min:
        y_max = y_min + 1.0

    def x_to_svg(x):
        if len(x_values) == 1:
            frac = 0.5
        else:
            frac = (x - min(x_values)) / float(max(x_values) - min(x_values))
        return margin_left + frac * plot_width

    def y_to_svg(y):
        frac = (y - y_min) / float(y_max - y_min)
        return margin_top + (1.0 - frac) * plot_height

    colors = ["#0f766e", "#b45309", "#1d4ed8", "#7c3aed", "#be123c", "#4d7c0f"]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>',
        f'<text x="{width/2:.1f}" y="30" text-anchor="middle" font-size="20" font-family="Arial">{title}</text>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{height-margin_bottom}" stroke="black"/>',
        f'<line x1="{margin_left}" y1="{height-margin_bottom}" x2="{width-margin_right}" y2="{height-margin_bottom}" stroke="black"/>',
        f'<text x="{width/2:.1f}" y="{height-15}" text-anchor="middle" font-size="14" font-family="Arial">{x_label}</text>',
        f'<text x="20" y="{height/2:.1f}" transform="rotate(-90,20,{height/2:.1f})" text-anchor="middle" font-size="14" font-family="Arial">{y_label}</text>',
    ]
    for idx, x in enumerate(x_values):
        xs = x_to_svg(x)
        lines.append(f'<line x1="{xs:.2f}" y1="{height-margin_bottom}" x2="{xs:.2f}" y2="{height-margin_bottom+6}" stroke="black"/>')
        lines.append(f'<text x="{xs:.2f}" y="{height-margin_bottom+22}" text-anchor="middle" font-size="12" font-family="Arial">{x}</text>')
    for j in range(5):
        frac = j / 4.0
        y = y_min + frac * (y_max - y_min)
        ys = y_to_svg(y)
        lines.append(f'<line x1="{margin_left-5}" y1="{ys:.2f}" x2="{margin_left}" y2="{ys:.2f}" stroke="black"/>')
        lines.append(f'<text x="{margin_left-10}" y="{ys+4:.2f}" text-anchor="end" font-size="12" font-family="Arial">{y:.3f}</text>')
        lines.append(f'<line x1="{margin_left}" y1="{ys:.2f}" x2="{width-margin_right}" y2="{ys:.2f}" stroke="#dddddd"/>')
    for idx, item in enumerate(series):
        color = colors[idx % len(colors)]
        if item.get("lo_values") and item.get("hi_values"):
            band_points = []
            for x, y in zip(x_values, item["lo_values"]):
                band_points.append(f"{x_to_svg(x):.2f},{y_to_svg(y):.2f}")
            for x, y in reversed(list(zip(x_values, item["hi_values"]))):
                band_points.append(f"{x_to_svg(x):.2f},{y_to_svg(y):.2f}")
            lines.append(f'<polygon points="{" ".join(band_points)}" fill="{color}" opacity="0.15"/>')
        points = " ".join(f"{x_to_svg(x):.2f},{y_to_svg(y):.2f}" for x, y in zip(x_values, item["y_values"]))
        lines.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        for x, y in zip(x_values, item["y_values"]):
            lines.append(f'<circle cx="{x_to_svg(x):.2f}" cy="{y_to_svg(y):.2f}" r="3.5" fill="{color}"/>')
    legend_y = margin_top + 8
    legend_x = width - 240
    for idx, item in enumerate(series):
        color = colors[idx % len(colors)]
        ly = legend_y + idx * 20
        lines.append(f'<line x1="{legend_x}" y1="{ly}" x2="{legend_x+18}" y2="{ly}" stroke="{color}" stroke-width="3"/>')
        lines.append(f'<text x="{legend_x+24}" y="{ly+4}" font-size="12" font-family="Arial">{item["label"]}</text>')
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def create_svg_scatter(path, title, rows):
    width = 980
    height = 540
    margin_left = 70
    margin_right = 20
    margin_top = 60
    margin_bottom = 60
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    xs = [row["finite_population_sd"] for row in rows if row["finite_population_sd"] is not None]
    ys = [row["observed_coverage_sd"] for row in rows if row["observed_coverage_sd"] is not None]
    x_min = 0.0
    y_min = 0.0
    x_max = max(xs) if xs else 1.0
    y_max = max(ys) if ys else 1.0
    lim = max(x_max, y_max, 1e-6)
    x_max = lim * 1.05
    y_max = lim * 1.05

    def x_to_svg(x):
        return margin_left + (x - x_min) / float(max(x_max - x_min, 1e-9)) * plot_width

    def y_to_svg(y):
        return margin_top + (1.0 - (y - y_min) / float(max(y_max - y_min, 1e-9))) * plot_height

    colors = {
        "Naive": "#0f766e",
        "Wilson-LCB 80%": "#b45309",
        "Exact/Beta-LCB 80%": "#1d4ed8",
        "DKW-LCB 80%": "#7c3aed",
    }
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>',
        f'<text x="{width/2:.1f}" y="30" text-anchor="middle" font-size="20" font-family="Arial">{title}</text>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{height-margin_bottom}" stroke="black"/>',
        f'<line x1="{margin_left}" y1="{height-margin_bottom}" x2="{width-margin_right}" y2="{height-margin_bottom}" stroke="black"/>',
        f'<text x="{width/2:.1f}" y="{height-15}" text-anchor="middle" font-size="14" font-family="Arial">Predicted coverage SD with finite-population correction</text>',
        f'<text x="20" y="{height/2:.1f}" transform="rotate(-90,20,{height/2:.1f})" text-anchor="middle" font-size="14" font-family="Arial">Observed coverage SD across resamples</text>',
    ]
    lines.append(
        f'<line x1="{x_to_svg(0):.2f}" y1="{y_to_svg(0):.2f}" x2="{x_to_svg(lim):.2f}" y2="{y_to_svg(lim):.2f}" stroke="#999999" stroke-dasharray="6,4"/>'
    )
    for row in rows:
        color = colors.get(row["method_label"], "#444444")
        cx = x_to_svg(row["finite_population_sd"])
        cy = y_to_svg(row["observed_coverage_sd"])
        lines.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="4.5" fill="{color}" opacity="0.85"/>')
    legend_x = width - 230
    legend_y = margin_top + 10
    for idx, (label, color) in enumerate(colors.items()):
        ly = legend_y + idx * 20
        lines.append(f'<circle cx="{legend_x}" cy="{ly}" r="5" fill="{color}"/>')
        lines.append(f'<text x="{legend_x+12}" y="{ly+4}" font-size="12" font-family="Arial">{label}</text>')
    lines.append("</svg>")
    path.write_text("\n".join(lines), encoding="utf-8")


def maybe_build_research_seed(dispersion_rows, variance_rows):
    candidates = []
    for row in dispersion_rows:
        ratio = row.get("sd_ratio_observed_to_fpc")
        if ratio is not None and ratio > 1.5 and row.get("observed_coverage_sd", 0.0) > 0.01:
            candidates.append(
                {
                    "title": "Observed coverage variation materially exceeds finite-population approximation",
                    "summary": (
                        f"{row['dataset']} / {row['model_family']} / {row['method_label']} at subset size {row['subset_size']} "
                        f"shows observed coverage SD {row['observed_coverage_sd']:.4f} versus finite-population prediction "
                        f"{row['finite_population_sd']:.4f} (ratio {ratio:.2f})."
                    ),
                    "seed_type": "broken_assumption",
                    "trigger": "coverage_dispersion_exceeds_finite_population_prediction",
                    "follow_up_questions": [
                        "Are score ties or calibration discretization creating extra threshold jitter?",
                        "Does dependence from prevalence-matched subsampling break the simple finite-population correction?",
                        "Would exact hypergeometric order-statistic calculations close the gap?"
                    ],
                    "tags": ["coverage", "finite-population", "threshold-selection", "audit"],
                    "confidence": "medium",
                    "evidence_paths": [str(DISPERSION_CSV)],
                }
            )
            break
    for row in variance_rows:
        share = row.get("share_test_resampling")
        if share is not None and share > 0.5:
            candidates.append(
                {
                    "title": "Test evaluation noise dominates selective-risk variation for at least one rule",
                    "summary": (
                        f"{row['dataset']} / {row['model_family']} / {row['method_label']} at subset size {row['subset_size']} "
                        f"has bootstrap test-noise share {share:.2%} of total selective-risk variance."
                    ),
                    "seed_type": "negative_result",
                    "trigger": "test_noise_dominates_threshold_noise",
                    "follow_up_questions": [
                        "How much would a larger held-out test set tighten risk comparisons?",
                        "Do paired threshold comparisons remain significant after conditioning on identical test draws?"
                    ],
                    "tags": ["selective-risk", "bootstrap", "evaluation-noise", "variance-decomposition"],
                    "confidence": "medium",
                    "evidence_paths": [str(VARIANCE_CSV)],
                }
            )
            break
    return candidates


def main():
    rng = random.Random(20260426)
    summary = {
        "script_path": str(SCRIPT_PATH),
        "task_dir": str(TASK_DIR),
        "project_dir": str(PROJECT_DIR),
        "status": "started",
        "inputs": {},
        "outputs": {},
        "notes": [],
    }

    primary_path = EXP_DIR / "rev05_task_02" / "outputs" / "primary_setting_audit.csv"
    baseline_summary_path = EXP_DIR / "rev04_task_01" / "outputs" / "tables" / "baseline_summary.csv"
    operating_runs_path = EXP_DIR / "rev05_task_01" / "outputs" / "operating_point_runs.csv"
    for required in [primary_path, baseline_summary_path, operating_runs_path]:
        if not required.exists():
            raise FileNotFoundError(f"Required artifact missing: {required}")

    summary["inputs"]["primary_setting_audit_csv"] = str(primary_path)
    summary["inputs"]["baseline_summary_csv"] = str(baseline_summary_path)
    summary["inputs"]["operating_point_runs_csv"] = str(operating_runs_path)

    selected_settings = choose_representative_settings()
    if not selected_settings:
        raise RuntimeError("No representative saved prediction settings were discovered under task_02/outputs/predictions.")
    summary["selected_settings"] = [
        {
            "dataset": item["dataset"],
            "split_id": item["split_id"],
            "model_family": item["model_family"],
            "calibration_method": item["calibration_method"],
            "validation_path": str(item["validation_path"]),
            "test_path": str(item["test_path"]),
            "manifest": item.get("manifest", {}),
        }
        for item in selected_settings
    ]

    setting_results = []
    for setting in selected_settings:
        setting_results.append(run_setting_audit(setting, rng))

    matched_rows = []
    for result in setting_results:
        matched_rows.extend(result["matched_rows"])
    dispersion_rows = build_dispersion_rows(setting_results)
    variance_rows = build_variance_rows(setting_results)

    write_csv(MATCHED_CSV, matched_rows)
    write_csv(DISPERSION_CSV, dispersion_rows)
    write_csv(VARIANCE_CSV, variance_rows)

    uncertainty_series = []
    for method_spec in METHOD_SPECS:
        rows = [row for row in matched_rows if row["method_key"] == method_spec["method_key"] and abs(row["target_coverage"] - 0.90) < 1e-9]
        rows = sorted(rows, key=lambda row: row["subset_size"])
        if not rows:
            continue
        uncertainty_series.append(
            {
                "label": method_spec["method_label"],
                "y_values": [row["risk_mean"] for row in rows],
                "lo_values": [row["risk_q05"] for row in rows],
                "hi_values": [row["risk_q95"] for row in rows],
            }
        )
    create_svg_line_chart(
        UNCERTAINTY_FIG,
        "Selective-risk uncertainty bands at target coverage 0.90",
        SUBSET_SIZES,
        uncertainty_series,
        "Validation subset size",
        "Selective risk",
    )
    create_svg_scatter(CALIBRATION_FIG, "Predicted vs observed coverage variability", dispersion_rows)

    research_seeds = maybe_build_research_seed(dispersion_rows, variance_rows)
    if len(research_seeds) == 1:
        write_json(RESEARCH_SEED_JSON, research_seeds[0])
        summary["outputs"]["research_seed_json"] = str(RESEARCH_SEED_JSON)
    elif len(research_seeds) > 1:
        seeds_path = TASK_DIR / "research_seeds.json"
        write_json(seeds_path, research_seeds)
        summary["outputs"]["research_seeds_json"] = str(seeds_path)

    summary["status"] = "completed"
    summary["outputs"].update(
        {
            "matched_achieved_coverage_risk_csv": str(MATCHED_CSV),
            "coverage_dispersion_audit_csv": str(DISPERSION_CSV),
            "test_resampling_variance_decomposition_csv": str(VARIANCE_CSV),
            "uncertainty_bands_figure": str(UNCERTAINTY_FIG),
            "coverage_variability_calibration_figure": str(CALIBRATION_FIG),
        }
    )
    summary["counts"] = {
        "n_selected_settings": len(selected_settings),
        "n_matched_rows": len(matched_rows),
        "n_dispersion_rows": len(dispersion_rows),
        "n_variance_rows": len(variance_rows),
    }
    if matched_rows:
        naive_risks = [row["risk_mean"] for row in matched_rows if row["method_key"] == "naive_quantile"]
        dkw_risks = [row["risk_mean"] for row in matched_rows if row["method_key"] == "dkw_lcb_80"]
        summary["headline_metrics"] = {
            "mean_naive_risk_across_selected_conditions": mean(naive_risks) if naive_risks else None,
            "mean_dkw_risk_across_selected_conditions": mean(dkw_risks) if dkw_risks else None,
            "mean_observed_to_fpc_sd_ratio": mean([row["sd_ratio_observed_to_fpc"] for row in dispersion_rows if row.get("sd_ratio_observed_to_fpc") is not None]),
            "mean_test_noise_share": mean([row["share_test_resampling"] for row in variance_rows if row.get("share_test_resampling") is not None]),
        }
    if research_seeds:
        summary["research_seeds"] = research_seeds

    write_json(RESULTS_JSON, summary)
    safe_print(json.dumps({"status": "completed", "matched_rows": len(matched_rows), "dispersion_rows": len(dispersion_rows), "variance_rows": len(variance_rows)}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "script_path": str(SCRIPT_PATH),
        }
        write_json(RESULTS_JSON, payload)
        safe_print(f"FAILED: {exc}")
        sys.exit(1)