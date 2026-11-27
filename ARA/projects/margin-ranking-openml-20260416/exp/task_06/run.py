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
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns

    HAVE_PLOTTING = True
except Exception:
    matplotlib = None
    plt = None
    sns = None
    HAVE_PLOTTING = False

try:
    from scipy import stats as scipy_stats  # type: ignore
except Exception:
    scipy_stats = None


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent.parent
TASK_01_DIR = ROOT.parent / "task_01"
TASK_04_DIR = ROOT.parent / "task_04"
TASK_05_DIR = ROOT.parent / "task_05"

RESULTS_JSON = ROOT / "results.json"
RESEARCH_SEED_JSON = ROOT / "research_seed.json"
RESEARCH_SEEDS_JSON = ROOT / "research_seeds.json"
TABLE_DIR = ROOT / "tables"
FIG_DIR = ROOT / "figures"

PRIMARY_BASELINE = "temperature_scaled_max_softmax"
PRIMARY_CANDIDATE = "raw_top2_margin"
CALIBRATOR_COLUMNS = {"logistic": "logistic_acceptance", "isotonic": "isotonic_acceptance"}
BOOTSTRAP_ROUNDS = 500
RNG = np.random.default_rng(42)


@dataclass
class ComparisonResult:
    group_name: str
    n_datasets: int
    mean_delta_aurc: float | None
    median_delta_aurc: float | None
    wins: int
    losses: int
    ties: int
    sign_test_pvalue: float | None
    wilcoxon_pvalue: float | None
    effect_direction: str


def ensure_dirs() -> None:
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def rel_to_root(path: Path) -> str:
    return os.path.relpath(path, ROOT)


def clean_float(value: Any) -> float:
    if value is None:
        return float("nan")
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


def to_native(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_native(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_native(v) for v in value]
    if isinstance(value, tuple):
        return [to_native(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if np.isnan(value):
            return None
        return float(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def svg_escape(text: Any) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def discover_metric_columns(columns: list[str], prefix: str) -> list[str]:
    matched = [col for col in columns if col.startswith(prefix)]

    def metric_key(name: str) -> tuple[int, float, str]:
        suffix = name[len(prefix) :]
        try:
            return (0, float(suffix), name)
        except Exception:
            return (1, float("inf"), name)

    return sorted(matched, key=metric_key)


def parse_rate_from_column(name: str, marker: str) -> float | None:
    idx = name.find(marker)
    if idx < 0:
        return None
    try:
        return float(name[idx + len(marker) :])
    except Exception:
        return None


def exact_sign_test_pvalue(deltas: np.ndarray) -> float | None:
    filtered = deltas[np.isfinite(deltas)]
    filtered = filtered[filtered != 0.0]
    n = int(filtered.size)
    if n == 0:
        return None
    k = int(min(np.sum(filtered > 0), np.sum(filtered < 0)))
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2**n)
    return min(1.0, 2.0 * tail)


def wilcoxon_pvalue(deltas: np.ndarray) -> float | None:
    filtered = deltas[np.isfinite(deltas)]
    filtered = filtered[filtered != 0.0]
    if filtered.size == 0 or scipy_stats is None:
        return None
    try:
        result = scipy_stats.wilcoxon(filtered, alternative="two-sided", zero_method="wilcox")
        return float(result.pvalue)
    except Exception:
        return None


def compute_selective_metrics(correct: np.ndarray, acceptance: np.ndarray) -> dict[str, Any]:
    correct = np.asarray(correct, dtype=float)
    acceptance = np.asarray(acceptance, dtype=float)
    mask = np.isfinite(correct) & np.isfinite(acceptance)
    correct = correct[mask]
    acceptance = acceptance[mask]
    n = correct.size
    if n == 0:
        return {
            "n_examples": 0,
            "full_accuracy": float("nan"),
            "full_risk": float("nan"),
            "aurc": float("nan"),
            "norm_aurc": float("nan"),
            "coverage_grid": np.array([]),
            "risk_curve": np.array([]),
            "threshold_curve": np.array([]),
            "risk_at_coverage": {},
            "coverage_at_risk": {},
            "spearman_acceptance_correct": float("nan"),
            "acceptance_mean": float("nan"),
        }

    order = np.argsort(-acceptance, kind="mergesort")
    acc_sorted = acceptance[order]
    corr_sorted = correct[order]
    errors = 1.0 - corr_sorted
    coverage = np.arange(1, n + 1, dtype=float) / float(n)
    cum_errors = np.cumsum(errors)
    risk = cum_errors / np.arange(1, n + 1, dtype=float)
    aurc = float(np.mean(risk))
    full_accuracy = float(np.mean(correct))
    full_risk = 1.0 - full_accuracy
    norm_aurc = float(aurc / full_risk) if full_risk > 0 else float("nan")

    risk_at_coverage: dict[str, float | None] = {}
    for target in (0.10, 0.25, 0.50, 0.75, 0.90, 1.00):
        idx = int(np.searchsorted(coverage, target, side="left"))
        if idx >= n:
            risk_at_coverage[f"{target:.2f}"] = None
        else:
            risk_at_coverage[f"{target:.2f}"] = float(risk[idx])

    coverage_at_risk: dict[str, float | None] = {}
    for target in (0.01, 0.02, 0.05, 0.10):
        feasible = np.where(risk <= target)[0]
        if feasible.size == 0:
            coverage_at_risk[f"{target:.2f}"] = 0.0
        else:
            coverage_at_risk[f"{target:.2f}"] = float(coverage[feasible.max()])

    if np.unique(acceptance).size <= 1 or np.unique(correct).size <= 1:
        spearman = float("nan")
    else:
        if scipy_stats is not None:
            try:
                spearman = float(scipy_stats.spearmanr(acceptance, correct).statistic)
            except Exception:
                spearman = float(pd.Series(acceptance).rank().corr(pd.Series(correct).rank()))
        else:
            spearman = float(pd.Series(acceptance).rank().corr(pd.Series(correct).rank()))

    return {
        "n_examples": int(n),
        "full_accuracy": full_accuracy,
        "full_risk": full_risk,
        "aurc": aurc,
        "norm_aurc": norm_aurc,
        "coverage_grid": coverage,
        "risk_curve": risk,
        "threshold_curve": acc_sorted,
        "risk_at_coverage": risk_at_coverage,
        "coverage_at_risk": coverage_at_risk,
        "spearman_acceptance_correct": spearman,
        "acceptance_mean": float(np.mean(acceptance)),
    }


def bootstrap_primary_pair(group: pd.DataFrame, calibrator: str) -> dict[str, Any]:
    acceptance_col = CALIBRATOR_COLUMNS[calibrator]
    pivot = (
        group.pivot_table(
            index="row_index",
            columns="method_id",
            values=["correct", acceptance_col],
            aggfunc="first",
        )
        .sort_index()
        .dropna()
    )
    if pivot.empty:
        return {}

    required = {
        ("correct", PRIMARY_BASELINE),
        ("correct", PRIMARY_CANDIDATE),
        (acceptance_col, PRIMARY_BASELINE),
        (acceptance_col, PRIMARY_CANDIDATE),
    }
    if not required.issubset(set(pivot.columns)):
        return {}

    correct_base = pivot[("correct", PRIMARY_BASELINE)].to_numpy(dtype=float)
    correct_cand = pivot[("correct", PRIMARY_CANDIDATE)].to_numpy(dtype=float)
    acc_base = pivot[(acceptance_col, PRIMARY_BASELINE)].to_numpy(dtype=float)
    acc_cand = pivot[(acceptance_col, PRIMARY_CANDIDATE)].to_numpy(dtype=float)
    n = correct_base.size
    if n == 0:
        return {}

    delta_aurc = []
    delta_norm_aurc = []
    delta_risk_cov_90 = []
    for _ in range(BOOTSTRAP_ROUNDS):
        idx = RNG.integers(0, n, size=n)
        m_base = compute_selective_metrics(correct_base[idx], acc_base[idx])
        m_cand = compute_selective_metrics(correct_cand[idx], acc_cand[idx])
        delta_aurc.append(m_cand["aurc"] - m_base["aurc"])
        delta_norm_aurc.append(m_cand["norm_aurc"] - m_base["norm_aurc"])
        a = m_cand["risk_at_coverage"].get("0.90")
        b = m_base["risk_at_coverage"].get("0.90")
        if a is not None and b is not None:
            delta_risk_cov_90.append(a - b)

    def ci(values: list[float]) -> dict[str, float | None]:
        arr = np.asarray(values, dtype=float)
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            return {"mean": None, "ci_low": None, "ci_high": None}
        return {
            "mean": float(np.mean(arr)),
            "ci_low": float(np.quantile(arr, 0.025)),
            "ci_high": float(np.quantile(arr, 0.975)),
        }

    return {
        "delta_aurc": ci(delta_aurc),
        "delta_norm_aurc": ci(delta_norm_aurc),
        "delta_risk_at_cov_0.90": ci(delta_risk_cov_90),
        "n_examples": int(n),
        "bootstrap_rounds": BOOTSTRAP_ROUNDS,
    }


def load_dataset_metadata() -> pd.DataFrame:
    payload = load_json(TASK_01_DIR / "results.json")
    rows = []
    for item in payload.get("datasets", []):
        split_sizes = item.get("split_sizes", {}) or {}
        row = {
            "dataset_slug": item.get("dataset_slug"),
            "task_id": item.get("task_id"),
            "data_id": item.get("data_id"),
            "n_rows": item.get("n_rows"),
            "n_classes_meta": item.get("n_classes"),
            "train_size": split_sizes.get("train"),
            "calibration_size": split_sizes.get("calibration"),
            "test_size_meta": split_sizes.get("test"),
        }
        rows.append(row)
    meta = pd.DataFrame(rows)
    if meta.empty:
        return meta
    meta["class_count_bin"] = pd.cut(
        meta["n_classes_meta"].astype(float),
        bins=[0, 5, 10, 20, float("inf")],
        labels=["<=5", "6-10", "11-20", ">20"],
        include_lowest=True,
    ).astype(str)
    meta["sample_size_bin"] = pd.cut(
        meta["n_rows"].astype(float),
        bins=[0, 5000, 10000, 20000, float("inf")],
        labels=["<=5k", "5k-10k", "10k-20k", ">20k"],
        include_lowest=True,
    ).astype(str)
    return meta


def load_task05_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ablation = pd.read_csv(TASK_05_DIR / "ablation_results.csv")
    class_conditional = pd.read_csv(TASK_05_DIR / "class_conditional_results.csv")
    stability = pd.read_csv(TASK_05_DIR / "dataset_stability_summary.csv")
    return ablation, class_conditional, stability


def load_per_example_rows(task04_results: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    run_results = task04_results.get("run_results", [])
    for run in run_results:
        if run.get("status") != "success":
            continue
        rel_path = run.get("artifacts", {}).get("test_scores")
        if not rel_path:
            continue
        path = TASK_04_DIR / rel_path
        if not path.exists():
            continue
        with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []
            required_cols = {"dataset_slug", "model_family", "seed", "row_index", "method_id", "correct"}
            if not required_cols.issubset(set(fieldnames)):
                continue
            for record in reader:
                out: dict[str, Any] = {
                    "dataset_slug": record.get("dataset_slug"),
                    "model_family": record.get("model_family"),
                    "seed": pd.to_numeric(record.get("seed"), errors="coerce"),
                    "row_index": pd.to_numeric(record.get("row_index"), errors="coerce"),
                    "method_id": record.get("method_id"),
                    "method_group": record.get("method_group"),
                    "correct": clean_float(record.get("correct")),
                    "ranking_score": clean_float(record.get("ranking_score")),
                    "uncalibrated_acceptance": clean_float(record.get("uncalibrated_acceptance")),
                }
                for cal_name, cal_col in CALIBRATOR_COLUMNS.items():
                    if cal_col in fieldnames:
                        out[cal_col] = clean_float(record.get(cal_col))
                    else:
                        out[cal_col] = float("nan")
                rows.append(out)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["seed"] = df["seed"].astype("Int64")
        df["row_index"] = df["row_index"].astype("Int64")
    return df


def build_metric_rows(per_example: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    metrics_rows: list[dict[str, Any]] = []
    curve_rows: list[dict[str, Any]] = []
    bootstrap_summary: dict[str, Any] = {}

    group_cols = ["dataset_slug", "model_family", "seed", "method_id"]
    for group_key, group in per_example.groupby(group_cols, dropna=False):
        dataset_slug, model_family, seed, method_id = group_key
        candidate_columns = ["uncalibrated_acceptance"] + list(CALIBRATOR_COLUMNS.values())
        for acceptance_col in candidate_columns:
            if acceptance_col not in group.columns:
                continue
            acceptance = pd.to_numeric(group[acceptance_col], errors="coerce").to_numpy(dtype=float)
            if not np.isfinite(acceptance).any():
                continue
            correct = pd.to_numeric(group["correct"], errors="coerce").to_numpy(dtype=float)
            metric = compute_selective_metrics(correct, acceptance)
            cal_type = acceptance_col.replace("_acceptance", "")
            row = {
                "dataset_slug": dataset_slug,
                "model_family": model_family,
                "seed": int(seed) if pd.notna(seed) else None,
                "method_id": method_id,
                "acceptance_type": cal_type,
                "n_examples": metric["n_examples"],
                "accuracy_full": metric["full_accuracy"],
                "risk_full": metric["full_risk"],
                "aurc": metric["aurc"],
                "norm_aurc": metric["norm_aurc"],
                "acceptance_mean": metric["acceptance_mean"],
                "spearman_acceptance_correct": metric["spearman_acceptance_correct"],
            }
            for cov_key, risk_value in metric["risk_at_coverage"].items():
                row[f"risk_at_cov_{cov_key}"] = risk_value
            for risk_key, cov_value in metric["coverage_at_risk"].items():
                row[f"coverage_at_risk_{risk_key}"] = cov_value
            metrics_rows.append(row)

            coverage_grid = metric["coverage_grid"]
            risk_curve = metric["risk_curve"]
            if coverage_grid.size:
                grid = np.linspace(0.05, 1.0, 20)
                interp_risk = np.interp(grid, coverage_grid, risk_curve)
                for cov, risk in zip(grid, interp_risk):
                    curve_rows.append(
                        {
                            "dataset_slug": dataset_slug,
                            "model_family": model_family,
                            "seed": int(seed) if pd.notna(seed) else None,
                            "method_id": method_id,
                            "acceptance_type": cal_type,
                            "coverage": float(cov),
                            "risk": float(risk),
                        }
                    )

    pair_group_cols = ["dataset_slug", "model_family", "seed"]
    for group_key, group in per_example.groupby(pair_group_cols, dropna=False):
        dataset_slug, model_family, seed = group_key
        bootstrap_summary.setdefault(str(dataset_slug), {}).setdefault(str(model_family), {})
        for calibrator in CALIBRATOR_COLUMNS:
            stats = bootstrap_primary_pair(group, calibrator)
            if stats:
                bootstrap_summary[str(dataset_slug)][str(model_family)][f"seed_{seed}_{calibrator}"] = stats

    return pd.DataFrame(metrics_rows), pd.DataFrame(curve_rows), bootstrap_summary


def merge_primary_tables(
    per_method_metrics: pd.DataFrame,
    ablation: pd.DataFrame,
    class_conditional: pd.DataFrame,
    dataset_meta: pd.DataFrame,
    stability: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    metric_cols = per_method_metrics.columns.tolist()
    fixed_risk_cols = discover_metric_columns(metric_cols, "risk_at_cov_")
    fixed_cov_cols = discover_metric_columns(metric_cols, "coverage_at_risk_")

    baseline = per_method_metrics[
        (per_method_metrics["method_id"] == PRIMARY_BASELINE)
        & (per_method_metrics["acceptance_type"].isin(CALIBRATOR_COLUMNS.keys()))
    ].copy()
    candidate = per_method_metrics[
        (per_method_metrics["method_id"] == PRIMARY_CANDIDATE)
        & (per_method_metrics["acceptance_type"].isin(CALIBRATOR_COLUMNS.keys()))
    ].copy()

    rename_base = {col: f"baseline_{col}" for col in ["n_examples", "accuracy_full", "risk_full", "aurc", "norm_aurc", "acceptance_mean", "spearman_acceptance_correct"] + fixed_risk_cols + fixed_cov_cols}
    rename_cand = {col: f"candidate_{col}" for col in ["n_examples", "accuracy_full", "risk_full", "aurc", "norm_aurc", "acceptance_mean", "spearman_acceptance_correct"] + fixed_risk_cols + fixed_cov_cols}
    baseline = baseline.rename(columns=rename_base)
    candidate = candidate.rename(columns=rename_cand)

    join_cols = ["dataset_slug", "model_family", "seed", "acceptance_type"]
    primary = baseline.merge(candidate, on=join_cols, how="inner", suffixes=("_baseline_dup", "_candidate_dup"))
    if primary.empty:
        return primary, primary

    primary = primary.rename(columns={"acceptance_type": "calibrator_type"})

    for col in ["aurc", "norm_aurc", "accuracy_full", "risk_full", "acceptance_mean", "spearman_acceptance_correct"]:
        bcol = f"baseline_{col}"
        ccol = f"candidate_{col}"
        if bcol in primary.columns and ccol in primary.columns:
            primary[f"delta_{col}"] = primary[ccol] - primary[bcol]

    for col in fixed_risk_cols:
        short = col.replace("risk_at_cov_", "")
        bcol = f"baseline_{col}"
        ccol = f"candidate_{col}"
        if bcol in primary.columns and ccol in primary.columns:
            primary[f"delta_risk_at_cov_{short}"] = primary[ccol] - primary[bcol]

    for col in fixed_cov_cols:
        short = col.replace("coverage_at_risk_", "")
        bcol = f"baseline_{col}"
        ccol = f"candidate_{col}"
        if bcol in primary.columns and ccol in primary.columns:
            primary[f"delta_coverage_at_risk_{short}"] = primary[ccol] - primary[bcol]

    meta_cols = ["dataset_slug", "task_id", "data_id", "n_rows", "n_classes_meta", "train_size", "calibration_size", "test_size_meta", "class_count_bin", "sample_size_bin"]
    if not dataset_meta.empty:
        primary = primary.merge(dataset_meta[meta_cols], on="dataset_slug", how="left")

    ab_keep = [
        "dataset_slug",
        "dataset_name",
        "model_family",
        "seed",
        "calibrator_type",
        "validation_fraction",
        "validation_subset_size_baseline",
        "validation_subset_size_top2",
        "validation_size_full",
        "test_size",
        "n_classes",
        "validation_label_imbalance_ratio",
        "baseline_fit_fitted",
        "top2_fit_fitted",
        "baseline_auroc",
        "top2_margin_auroc",
        "baseline_brier",
        "top2_margin_brier",
        "baseline_log_loss",
        "top2_margin_log_loss",
    ]
    ab_present = [col for col in ab_keep if col in ablation.columns]
    primary = primary.merge(
        ablation[ab_present],
        on=["dataset_slug", "model_family", "seed", "calibrator_type"],
        how="left",
        suffixes=("", "_ablation"),
    )

    class_keep = [
        "dataset_slug",
        "dataset_name",
        "model_family",
        "seed",
        "calibrator_type",
        "classes_requested",
        "classes_fitted",
        "global_fallback_used",
        "class_conditional_top2_margin_aurc",
        "class_conditional_top2_margin_auroc",
        "class_conditional_top2_margin_brier",
        "class_conditional_top2_margin_log_loss",
    ]
    class_present = [col for col in class_keep if col in class_conditional.columns]
    primary = primary.merge(
        class_conditional[class_present],
        on=["dataset_slug", "model_family", "seed", "calibrator_type"],
        how="left",
        suffixes=("", "_class"),
    )

    stab_present = [col for col in stability.columns if col in {"dataset_slug", "stability_status", "mean_delta_aurc_overall", "failure_mode_small_validation", "failure_mode_imbalance_risk"}]
    if stab_present:
        primary = primary.merge(stability[stab_present], on="dataset_slug", how="left")

    if "validation_label_imbalance_ratio" in primary.columns:
        primary["imbalance_bin"] = pd.cut(
            pd.to_numeric(primary["validation_label_imbalance_ratio"], errors="coerce"),
            bins=[0, 1.5, 3.0, 10.0, float("inf")],
            labels=["<=1.5", "1.5-3", "3-10", ">10"],
            include_lowest=True,
        ).astype(str)

    dataset_level = (
        primary.groupby(["dataset_slug", "calibrator_type"], dropna=False)
        .agg(
            dataset_name=("dataset_name", "first"),
            model_families=("model_family", lambda x: ",".join(sorted(set(map(str, x))))),
            n_cells=("delta_aurc", "size"),
            mean_delta_aurc=("delta_aurc", "mean"),
            median_delta_aurc=("delta_aurc", "median"),
            mean_delta_norm_aurc=("delta_norm_aurc", "mean"),
            mean_delta_accuracy_full=("delta_accuracy_full", "mean"),
            mean_n_classes=("n_classes", "mean"),
            mean_n_rows=("n_rows", "mean"),
            mean_validation_imbalance=("validation_label_imbalance_ratio", "mean"),
            class_count_bin=("class_count_bin", "first"),
            sample_size_bin=("sample_size_bin", "first"),
            imbalance_bin=("imbalance_bin", "first"),
            stability_status=("stability_status", "first"),
        )
        .reset_index()
    )
    return primary, dataset_level


def build_group_comparisons(dataset_level: pd.DataFrame) -> pd.DataFrame:
    rows: list[ComparisonResult] = []

    def summarize(name: str, frame: pd.DataFrame) -> None:
        deltas = pd.to_numeric(frame["mean_delta_aurc"], errors="coerce").to_numpy(dtype=float)
        deltas = deltas[np.isfinite(deltas)]
        if deltas.size == 0:
            rows.append(
                ComparisonResult(
                    group_name=name,
                    n_datasets=0,
                    mean_delta_aurc=None,
                    median_delta_aurc=None,
                    wins=0,
                    losses=0,
                    ties=0,
                    sign_test_pvalue=None,
                    wilcoxon_pvalue=None,
                    effect_direction="insufficient_data",
                )
            )
            return
        wins = int(np.sum(deltas < 0))
        losses = int(np.sum(deltas > 0))
        ties = int(np.sum(deltas == 0))
        mean_delta = float(np.mean(deltas))
        rows.append(
            ComparisonResult(
                group_name=name,
                n_datasets=int(deltas.size),
                mean_delta_aurc=mean_delta,
                median_delta_aurc=float(np.median(deltas)),
                wins=wins,
                losses=losses,
                ties=ties,
                sign_test_pvalue=exact_sign_test_pvalue(-deltas),
                wilcoxon_pvalue=wilcoxon_pvalue(deltas),
                effect_direction="candidate_better" if mean_delta < 0 else "baseline_better" if mean_delta > 0 else "tie",
            )
        )

    for calibrator, frame in dataset_level.groupby("calibrator_type", dropna=False):
        summarize(f"overall::{calibrator}", frame)
        for family, fam_frame in frame.merge(
            primary_table[["dataset_slug", "calibrator_type", "model_family"]].drop_duplicates(),
            on=["dataset_slug", "calibrator_type"],
            how="left",
        ).groupby("model_family", dropna=False):
            summarize(f"model_family::{calibrator}::{family}", fam_frame.drop_duplicates(subset=["dataset_slug", "calibrator_type"]))
        for col in ["class_count_bin", "sample_size_bin", "imbalance_bin", "stability_status"]:
            if col not in frame.columns:
                continue
            for value, sub in frame.groupby(col, dropna=False):
                summarize(f"{col}::{calibrator}::{value}", sub)

    return pd.DataFrame([vars(r) for r in rows])


def make_final_metrics_table(primary: pd.DataFrame) -> pd.DataFrame:
    preferred_cols = [
        "dataset_slug",
        "dataset_name",
        "model_family",
        "seed",
        "calibrator_type",
        "baseline_aurc",
        "candidate_aurc",
        "delta_aurc",
        "baseline_norm_aurc",
        "candidate_norm_aurc",
        "delta_norm_aurc",
        "baseline_accuracy_full",
        "candidate_accuracy_full",
        "delta_accuracy_full",
        "baseline_spearman_acceptance_correct",
        "candidate_spearman_acceptance_correct",
        "delta_spearman_acceptance_correct",
        "n_classes",
        "n_rows",
        "validation_label_imbalance_ratio",
        "stability_status",
    ]
    for prefix in ["baseline_risk_at_cov_", "candidate_risk_at_cov_", "delta_risk_at_cov_", "baseline_coverage_at_risk_", "candidate_coverage_at_risk_", "delta_coverage_at_risk_"]:
        preferred_cols.extend(discover_metric_columns(primary.columns.tolist(), prefix))
    present = [col for col in preferred_cols if col in primary.columns]
    remaining = [col for col in primary.columns if col not in present]
    return primary[present + remaining]


def save_tables(
    final_metrics: pd.DataFrame,
    dataset_level: pd.DataFrame,
    group_comparisons: pd.DataFrame,
    bootstrap_summary: dict[str, Any],
    curve_df: pd.DataFrame,
) -> dict[str, str]:
    paths = {
        "final_metrics_table": str((TABLE_DIR / "final_metrics_table.csv").relative_to(ROOT)),
        "dataset_level_summary": str((TABLE_DIR / "dataset_level_summary.csv").relative_to(ROOT)),
        "paired_comparisons": str((TABLE_DIR / "paired_comparisons.csv").relative_to(ROOT)),
        "bootstrap_summary": str((TABLE_DIR / "bootstrap_summary.json").relative_to(ROOT)),
        "risk_coverage_curves": str((TABLE_DIR / "risk_coverage_curves.csv").relative_to(ROOT)),
        "win_rate_summary": str((TABLE_DIR / "win_rate_summary.csv").relative_to(ROOT)),
    }
    final_metrics.to_csv(ROOT / paths["final_metrics_table"], index=False)
    dataset_level.to_csv(ROOT / paths["dataset_level_summary"], index=False)
    group_comparisons.to_csv(ROOT / paths["paired_comparisons"], index=False)
    write_json(ROOT / paths["bootstrap_summary"], to_native(bootstrap_summary))
    curve_df.to_csv(ROOT / paths["risk_coverage_curves"], index=False)

    win_rate = (
        final_metrics.groupby(["calibrator_type", "model_family"], dropna=False)["delta_aurc"]
        .agg(
            n_cells="size",
            candidate_win_rate=lambda s: float(np.mean(pd.to_numeric(s, errors="coerce") < 0)),
            baseline_win_rate=lambda s: float(np.mean(pd.to_numeric(s, errors="coerce") > 0)),
            tie_rate=lambda s: float(np.mean(pd.to_numeric(s, errors="coerce") == 0)),
            mean_delta_aurc="mean",
            median_delta_aurc="median",
        )
        .reset_index()
    )
    win_rate.to_csv(ROOT / paths["win_rate_summary"], index=False)
    return paths


def write_simple_svg(
    path: Path,
    title: str,
    series: list[dict[str, Any]],
    x_label: str,
    y_label: str,
    width: int = 1000,
    height: int = 700,
) -> str:
    margin_left, margin_right, margin_top, margin_bottom = 90, 40, 70, 80
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    all_x = []
    all_y = []
    for s in series:
        all_x.extend([p[0] for p in s.get("points", []) if p[0] is not None and np.isfinite(p[0])])
        all_y.extend([p[1] for p in s.get("points", []) if p[1] is not None and np.isfinite(p[1])])
    if not all_x:
        all_x = [0.0, 1.0]
    if not all_y:
        all_y = [0.0, 1.0]
    x_min, x_max = float(min(all_x)), float(max(all_x))
    y_min, y_max = float(min(all_y)), float(max(all_y))
    if x_min == x_max:
        x_min, x_max = x_min - 0.5, x_max + 0.5
    if y_min == y_max:
        y_min, y_max = y_min - 0.5, y_max + 0.5
    pad_y = 0.05 * (y_max - y_min)
    y_min -= pad_y
    y_max += pad_y

    def sx(x: float) -> float:
        return margin_left + (x - x_min) / (x_max - x_min) * plot_w

    def sy(y: float) -> float:
        return margin_top + plot_h - (y - y_min) / (y_max - y_min) * plot_h

    colors = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2:.1f}" y="32" text-anchor="middle" font-size="24" font-family="Arial">{svg_escape(title)}</text>',
        f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="black" stroke-width="1.5"/>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="black" stroke-width="1.5"/>',
        f'<text x="{width/2:.1f}" y="{height - 20}" text-anchor="middle" font-size="18" font-family="Arial">{svg_escape(x_label)}</text>',
        f'<text x="24" y="{height/2:.1f}" text-anchor="middle" font-size="18" transform="rotate(-90 24 {height/2:.1f})" font-family="Arial">{svg_escape(y_label)}</text>',
    ]
    for i in range(5):
        xt = x_min + i * (x_max - x_min) / 4
        yt = y_min + i * (y_max - y_min) / 4
        xpix = sx(xt)
        ypix = sy(yt)
        parts.append(f'<line x1="{xpix:.1f}" y1="{margin_top}" x2="{xpix:.1f}" y2="{margin_top + plot_h}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<line x1="{margin_left}" y1="{ypix:.1f}" x2="{margin_left + plot_w}" y2="{ypix:.1f}" stroke="#dddddd" stroke-width="1"/>')
        parts.append(f'<text x="{xpix:.1f}" y="{margin_top + plot_h + 22}" text-anchor="middle" font-size="14" font-family="Arial">{xt:.2f}</text>')
        parts.append(f'<text x="{margin_left - 10}" y="{ypix + 5:.1f}" text-anchor="end" font-size="14" font-family="Arial">{yt:.3f}</text>')

    legend_y = margin_top + 10
    for idx, s in enumerate(series):
        color = colors[idx % len(colors)]
        pts = [(sx(x), sy(y)) for x, y in s.get("points", []) if np.isfinite(x) and np.isfinite(y)]
        if len(pts) >= 2:
            point_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{point_str}"/>')
        for x, y in pts:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>')
        ly = legend_y + idx * 22
        lx = width - 260
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 22}" y2="{ly}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{lx + 30}" y="{ly + 5}" font-size="14" font-family="Arial">{svg_escape(s.get("label", f"series_{idx}"))}</text>')

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")
    return rel_to_root(path)


def plot_risk_coverage(curve_df: pd.DataFrame) -> str:
    plot_df = curve_df[
        curve_df["method_id"].isin([PRIMARY_BASELINE, PRIMARY_CANDIDATE]) & curve_df["acceptance_type"].isin(list(CALIBRATOR_COLUMNS.keys()))
    ].copy()
    if plot_df.empty:
        return ""
    label_map = {
        PRIMARY_BASELINE: "Calibrated probability control",
        PRIMARY_CANDIDATE: "Calibrated top-2 margin",
    }
    plot_df["method_label"] = plot_df["method_id"].map(label_map).fillna(plot_df["method_id"])
    if HAVE_PLOTTING:
        sns.set_theme(style="whitegrid", context="talk")
        g = sns.relplot(
            data=plot_df,
            x="coverage",
            y="risk",
            hue="method_label",
            col="acceptance_type",
            kind="line",
            estimator="mean",
            errorbar=("ci", 95),
            facet_kws={"sharey": True, "sharex": True},
            height=5,
            aspect=1.15,
        )
        g.set_axis_labels("Coverage", "Selective Risk")
        g.set_titles("{col_name}")
        out = FIG_DIR / "risk_coverage_curves.png"
        g.savefig(out, dpi=220, bbox_inches="tight")
        plt.close("all")
        return rel_to_root(out)
    series = []
    avg = plot_df.groupby(["acceptance_type", "method_label", "coverage"], dropna=False)["risk"].mean().reset_index()
    for (acceptance_type, method_label), sub in avg.groupby(["acceptance_type", "method_label"], dropna=False):
        series.append(
            {
                "label": f"{acceptance_type}: {method_label}",
                "points": list(zip(sub["coverage"].astype(float), sub["risk"].astype(float))),
            }
        )
    return write_simple_svg(FIG_DIR / "risk_coverage_curves.svg", "Risk-Coverage Curves", series, "Coverage", "Selective Risk")


def plot_reliability(per_example: pd.DataFrame) -> str:
    rows = []
    for (method_id, acceptance_type), group in per_example.groupby(["method_id", "acceptance_type"], dropna=False):
        if method_id not in {PRIMARY_BASELINE, PRIMARY_CANDIDATE}:
            continue
        acceptance = pd.to_numeric(group["acceptance"], errors="coerce")
        correct = pd.to_numeric(group["correct"], errors="coerce")
        valid = acceptance.notna() & correct.notna()
        if valid.sum() < 20:
            continue
        bins = pd.qcut(acceptance[valid], q=min(10, valid.sum()), duplicates="drop")
        tmp = pd.DataFrame({"acceptance": acceptance[valid], "correct": correct[valid], "bin": bins})
        grouped = tmp.groupby("bin", observed=True).agg(mean_acceptance=("acceptance", "mean"), empirical_accuracy=("correct", "mean"), n=("correct", "size"))
        for _, row in grouped.reset_index(drop=True).iterrows():
            rows.append(
                {
                    "method_id": method_id,
                    "acceptance_type": acceptance_type,
                    "mean_acceptance": row["mean_acceptance"],
                    "empirical_accuracy": row["empirical_accuracy"],
                    "n": row["n"],
                }
            )
    rel_df = pd.DataFrame(rows)
    if rel_df.empty:
        return ""
    rel_df["method_label"] = rel_df["method_id"].map(
        {
            PRIMARY_BASELINE: "Calibrated probability control",
            PRIMARY_CANDIDATE: "Calibrated top-2 margin",
        }
    )
    if HAVE_PLOTTING:
        sns.set_theme(style="whitegrid", context="talk")
        g = sns.FacetGrid(rel_df, col="acceptance_type", hue="method_label", height=5, aspect=1.1, sharex=True, sharey=True)
        g.map_dataframe(sns.lineplot, x="mean_acceptance", y="empirical_accuracy", marker="o")
        for ax in g.axes.flat:
            ax.plot([0, 1], [0, 1], linestyle="--", color="black", linewidth=1)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_xlabel("Mean Acceptance")
            ax.set_ylabel("Empirical Accuracy")
        g.add_legend()
        out = FIG_DIR / "reliability_plots.png"
        g.savefig(out, dpi=220, bbox_inches="tight")
        plt.close("all")
        return rel_to_root(out)
    series = []
    for (acceptance_type, method_label), sub in rel_df.groupby(["acceptance_type", "method_label"], dropna=False):
        series.append(
            {
                "label": f"{acceptance_type}: {method_label}",
                "points": list(zip(sub["mean_acceptance"].astype(float), sub["empirical_accuracy"].astype(float))),
            }
        )
    series.append({"label": "ideal", "points": [(0.0, 0.0), (1.0, 1.0)]})
    return write_simple_svg(FIG_DIR / "reliability_plots.svg", "Reliability Plot", series, "Mean Acceptance", "Empirical Accuracy")


def plot_method_scatter(primary: pd.DataFrame) -> str:
    plot_df = primary.copy()
    if plot_df.empty:
        return ""
    if HAVE_PLOTTING:
        sns.set_theme(style="whitegrid", context="talk")
        fig, axes = plt.subplots(1, max(1, plot_df["calibrator_type"].nunique()), figsize=(7 * max(1, plot_df["calibrator_type"].nunique()), 6), squeeze=False)
        for ax, (cal, sub) in zip(axes.flat, plot_df.groupby("calibrator_type", dropna=False)):
            sns.scatterplot(data=sub, x="baseline_aurc", y="candidate_aurc", hue="model_family", ax=ax, s=70, alpha=0.85)
            limit_low = float(np.nanmin([sub["baseline_aurc"].min(), sub["candidate_aurc"].min()]))
            limit_high = float(np.nanmax([sub["baseline_aurc"].max(), sub["candidate_aurc"].max()]))
            ax.plot([limit_low, limit_high], [limit_low, limit_high], linestyle="--", color="black", linewidth=1)
            ax.set_title(f"{cal}")
            ax.set_xlabel("Control AURC")
            ax.set_ylabel("Top-2 Margin AURC")
        out = FIG_DIR / "method_comparison_scatter.png"
        fig.tight_layout()
        fig.savefig(out, dpi=220, bbox_inches="tight")
        plt.close(fig)
        return rel_to_root(out)
    series = []
    for cal, sub in plot_df.groupby("calibrator_type", dropna=False):
        series.append({"label": str(cal), "points": list(zip(sub["baseline_aurc"].astype(float), sub["candidate_aurc"].astype(float)))})
    return write_simple_svg(FIG_DIR / "method_comparison_scatter.svg", "Method Comparison Scatter", series, "Control AURC", "Top-2 Margin AURC")


def plot_meta_analysis(dataset_level: pd.DataFrame) -> str:
    plot_df = dataset_level.copy()
    if plot_df.empty:
        return ""
    if HAVE_PLOTTING:
        sns.set_theme(style="whitegrid", context="talk")
        fig, axes = plt.subplots(1, 3, figsize=(20, 6))
        sns.scatterplot(
            data=plot_df,
            x="mean_n_classes",
            y="mean_delta_aurc",
            hue="calibrator_type",
            style="sample_size_bin",
            ax=axes[0],
            s=80,
        )
        axes[0].axhline(0.0, linestyle="--", color="black", linewidth=1)
        axes[0].set_xlabel("Class Count")
        axes[0].set_ylabel("Mean Delta AURC")

        sns.scatterplot(
            data=plot_df,
            x="mean_n_rows",
            y="mean_delta_aurc",
            hue="calibrator_type",
            style="imbalance_bin" if "imbalance_bin" in plot_df.columns else None,
            ax=axes[1],
            s=80,
        )
        axes[1].axhline(0.0, linestyle="--", color="black", linewidth=1)
        axes[1].set_xlabel("Dataset Size")
        axes[1].set_ylabel("Mean Delta AURC")
        axes[1].set_xscale("log")

        sns.boxplot(data=plot_df, x="class_count_bin", y="mean_delta_aurc", hue="calibrator_type", ax=axes[2])
        axes[2].axhline(0.0, linestyle="--", color="black", linewidth=1)
        axes[2].set_xlabel("Class Count Bin")
        axes[2].set_ylabel("Mean Delta AURC")
        out = FIG_DIR / "meta_analysis_plots.png"
        fig.tight_layout()
        fig.savefig(out, dpi=220, bbox_inches="tight")
        plt.close(fig)
        return rel_to_root(out)
    series = []
    for cal, sub in plot_df.groupby("calibrator_type", dropna=False):
        series.append({"label": f"{cal}: classes", "points": list(zip(sub["mean_n_classes"].astype(float), sub["mean_delta_aurc"].astype(float)))})
        series.append({"label": f"{cal}: rows", "points": list(zip(np.log10(sub["mean_n_rows"].astype(float)), sub["mean_delta_aurc"].astype(float)))})
    return write_simple_svg(FIG_DIR / "meta_analysis_plots.svg", "Meta-Analysis Plots", series, "Property Value", "Mean Delta AURC")


def detect_research_seeds(group_comparisons: pd.DataFrame, dataset_level: pd.DataFrame) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    overall = group_comparisons[group_comparisons["group_name"].str.startswith("overall::")].copy()
    if overall.empty:
        return seeds
    overall_map = {
        row["group_name"].split("::", 1)[1]: row for _, row in overall.iterrows()
    }
    for calibrator in sorted(dataset_level["calibrator_type"].dropna().unique()):
        base = overall_map.get(calibrator)
        if base is None or pd.isna(base.get("mean_delta_aurc")):
            continue
        overall_sign = float(base["mean_delta_aurc"])
        if overall_sign == 0:
            continue
        for subgroup_col in ["class_count_bin", "sample_size_bin", "imbalance_bin", "stability_status"]:
            if subgroup_col not in dataset_level.columns:
                continue
            for subgroup_value, sub in dataset_level[dataset_level["calibrator_type"] == calibrator].groupby(subgroup_col, dropna=False):
                if len(sub) < 3:
                    continue
                subgroup_mean = float(pd.to_numeric(sub["mean_delta_aurc"], errors="coerce").mean())
                if math.isnan(subgroup_mean) or subgroup_mean == 0:
                    continue
                if subgroup_mean * overall_sign < 0 and abs(subgroup_mean - overall_sign) > 0.001:
                    seeds.append(
                        {
                            "title": f"Subgroup reversal for {calibrator} on {subgroup_col}={subgroup_value}",
                            "summary": "The direction of the AURC delta flips in this subgroup relative to the overall dataset-level average, suggesting a hidden moderator for calibrated top-2 margin.",
                            "seed_type": "subgroup_reversal",
                            "trigger": {
                                "calibrator_type": calibrator,
                                "subgroup_column": subgroup_col,
                                "subgroup_value": str(subgroup_value),
                                "overall_mean_delta_aurc": overall_sign,
                                "subgroup_mean_delta_aurc": subgroup_mean,
                                "n_subgroup_datasets": int(len(sub)),
                            },
                            "follow_up_questions": [
                                "Is the reversal explained by label imbalance, class count, or calibration sample size?",
                                "Does class-conditional top-2 calibration remove the reversal?",
                                "Are the reversed datasets concentrated in one model family or one stability regime?",
                            ],
                            "tags": ["selective-classification", "calibration", "top2-margin", "subgroup-analysis"],
                            "confidence": "medium",
                            "evidence_paths": [
                                "tables/dataset_level_summary.csv",
                                "tables/paired_comparisons.csv",
                                "figures/meta_analysis_plots.png",
                            ],
                        }
                    )
    return seeds


def main() -> int:
    ensure_dirs()
    safe_print("Loading artifacts...")
    dataset_meta = load_dataset_metadata()
    ablation, class_conditional, stability = load_task05_tables()
    task04_results = load_json(TASK_04_DIR / "results.json")

    safe_print("Reading per-example selective scores from task_04...")
    per_example = load_per_example_rows(task04_results)
    if per_example.empty:
        raise RuntimeError("No per-example test score rows were loaded from task_04.")

    safe_print("Computing selective metrics and bootstrap intervals...")
    per_method_metrics, curve_df, bootstrap_summary = build_metric_rows(per_example)
    if per_method_metrics.empty:
        raise RuntimeError("No per-method metrics could be computed from task_04 test scores.")

    safe_print("Merging task_04 metrics with task_05 ablations and dataset metadata...")
    global primary_table
    primary_table, dataset_level = merge_primary_tables(per_method_metrics, ablation, class_conditional, dataset_meta, stability)
    if primary_table.empty:
        raise RuntimeError("Primary comparison table is empty after merging baseline and top-2 metrics.")

    safe_print("Running paired dataset-level comparisons...")
    group_comparisons = build_group_comparisons(dataset_level)
    final_metrics = make_final_metrics_table(primary_table)

    per_example_long = []
    for acceptance_type, acceptance_col in [("logistic", "logistic_acceptance"), ("isotonic", "isotonic_acceptance")]:
        if acceptance_col not in per_example.columns:
            continue
        tmp = per_example[
            per_example["method_id"].isin([PRIMARY_BASELINE, PRIMARY_CANDIDATE])
        ][["method_id", "correct", acceptance_col]].copy()
        tmp = tmp.rename(columns={acceptance_col: "acceptance"})
        tmp["acceptance_type"] = acceptance_type
        per_example_long.append(tmp)
    reliability_input = pd.concat(per_example_long, ignore_index=True) if per_example_long else pd.DataFrame()

    safe_print("Saving tables and figures...")
    table_paths = save_tables(final_metrics, dataset_level, group_comparisons, bootstrap_summary, curve_df)
    figure_paths = {
        "risk_coverage": plot_risk_coverage(curve_df),
        "reliability": plot_reliability(reliability_input),
        "scatter": plot_method_scatter(primary_table),
        "meta_analysis": plot_meta_analysis(dataset_level),
    }

    seeds = detect_research_seeds(group_comparisons, dataset_level)
    if seeds:
        if len(seeds) == 1:
            write_json(RESEARCH_SEED_JSON, to_native(seeds[0]))
        else:
            write_json(RESEARCH_SEEDS_JSON, to_native(seeds))

    summary = {}
    for calibrator, sub in dataset_level.groupby("calibrator_type", dropna=False):
        deltas = pd.to_numeric(sub["mean_delta_aurc"], errors="coerce")
        summary[str(calibrator)] = {
            "n_datasets": int(deltas.notna().sum()),
            "mean_dataset_delta_aurc": to_native(float(deltas.mean())),
            "median_dataset_delta_aurc": to_native(float(deltas.median())),
            "candidate_win_rate": to_native(float((deltas < 0).mean())),
            "baseline_win_rate": to_native(float((deltas > 0).mean())),
        }

    results = {
        "status": "ok",
        "project_root": str(PROJECT_ROOT),
        "task_root": str(ROOT),
        "inputs": {
            "task_01_results": rel_to_root(TASK_01_DIR / "results.json"),
            "task_04_results": rel_to_root(TASK_04_DIR / "results.json"),
            "task_05_ablation_results": rel_to_root(TASK_05_DIR / "ablation_results.csv"),
            "task_05_class_conditional_results": rel_to_root(TASK_05_DIR / "class_conditional_results.csv"),
            "task_05_dataset_stability_summary": rel_to_root(TASK_05_DIR / "dataset_stability_summary.csv"),
        },
        "analysis_scope": {
            "primary_baseline_method": PRIMARY_BASELINE,
            "primary_candidate_method": PRIMARY_CANDIDATE,
            "calibrators": sorted(CALIBRATOR_COLUMNS.keys()),
            "n_per_example_rows": int(len(per_example)),
            "n_method_metric_rows": int(len(per_method_metrics)),
            "n_primary_cells": int(len(primary_table)),
            "n_dataset_level_rows": int(len(dataset_level)),
            "bootstrap_rounds": BOOTSTRAP_ROUNDS,
        },
        "overall_summary": summary,
        "artifacts": {
            "tables": table_paths,
            "figures": figure_paths,
            "research_seed": "research_seed.json" if seeds and len(seeds) == 1 else None,
            "research_seeds": "research_seeds.json" if len(seeds) > 1 else None,
        },
        "paired_comparisons_preview": to_native(group_comparisons.head(20).to_dict(orient="records")),
        "research_seeds": to_native(seeds) if seeds else [],
    }
    write_json(RESULTS_JSON, to_native(results))
    safe_print("Analysis complete.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "project_root": str(PROJECT_ROOT),
            "task_root": str(ROOT),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_JSON, error_payload)
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise