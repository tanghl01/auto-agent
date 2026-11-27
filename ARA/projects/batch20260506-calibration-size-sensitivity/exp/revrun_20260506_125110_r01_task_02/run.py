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

import json
import math
import sys
import traceback
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


RNG = np.random.default_rng(42)
BOOTSTRAP_RESAMPLES = 200
EPS = 1e-12


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def infer_project_paths(script_path: Path) -> dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task01_dir": exp_dir / "revrun_20260506_125110_r01_task_01",
        "task03_dir": exp_dir / "task_03",
        "task04_dir": exp_dir / "task_04",
        "task05_dir": exp_dir / "task_05",
        "task06_dir": exp_dir / "task_06",
    }


def read_csv_checked(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    return pd.read_csv(path)


def read_json_checked(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def to_numeric_frame(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def normalize_key_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    numeric_candidates = [
        "task_id",
        "data_id",
        "fraction",
        "resample",
        "seed",
        "calibration_size",
        "calibration_rows",
        "test_size",
        "class_count",
        "task_n_classes",
        "samples_per_class_min",
        "samples_per_class_mean",
        "samples_per_class_max",
        "imbalance_ratio",
        "mean_abs_conf_shift",
        "median_abs_conf_shift",
        "max_abs_conf_shift",
        "mean_rank_distortion",
        "median_rank_distortion",
        "top1_prediction_change_rate",
        "top10_confidence_jaccard",
        "delta_nll_test_vs_raw",
        "delta_aurc_test_vs_raw",
        "raw_cal_nll",
        "raw_cal_aurc",
        "calibrated_cal_nll",
        "calibrated_cal_aurc",
        "delta_nll_calibration",
        "delta_aurc_calibration",
        "delta_nll_cal_boot_mean",
        "delta_nll_cal_boot_std",
        "delta_nll_cal_boot_ci_lower",
        "delta_nll_cal_boot_ci_upper",
        "delta_nll_cal_boot_p_improve",
        "delta_nll_cal_boot_p_harm",
        "raw_test_nll",
        "raw_test_aurc",
        "calibrated_test_nll",
        "calibrated_test_aurc",
    ]
    out = to_numeric_frame(out, [c for c in numeric_candidates if c in out.columns])
    if "resample" in out.columns:
        out["resample"] = out["resample"].round().astype("Int64")
    if "task_id" in out.columns:
        out["task_id"] = out["task_id"].round().astype("Int64")
    return out


def case_columns_present(df: pd.DataFrame) -> list[str]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    cols = []
    for prefix in prefixes:
        cols.extend(sorted([c for c in df.columns if c.startswith(prefix)]))
    return cols


def percentile_ci(values: np.ndarray, alpha: float = 0.05) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return (np.nan, np.nan)
    return (
        float(np.nanpercentile(values, 100 * (alpha / 2))),
        float(np.nanpercentile(values, 100 * (1 - alpha / 2))),
    )


def bootstrap_mean_ci(values: np.ndarray, rng: np.random.Generator, n_boot: int = BOOTSTRAP_RESAMPLES) -> tuple[float, float, float]:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return (np.nan, np.nan, np.nan)
    if values.size == 1:
        v = float(values[0])
        return (v, v, v)
    boots = np.empty(n_boot, dtype=float)
    n = values.size
    for i in range(n_boot):
        sample = values[rng.integers(0, n, size=n)]
        boots[i] = np.mean(sample)
    mean = float(np.mean(values))
    lo, hi = percentile_ci(boots)
    return mean, lo, hi


def binomial_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (np.nan, np.nan)
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return ((centre - half) / denom, (centre + half) / denom)


def summarize_paired_deltas(
    df: pd.DataFrame,
    group_cols: list[str],
    delta_col: str,
    improvement_direction: str = "lower",
) -> pd.DataFrame:
    rows = []
    for keys, group in df.groupby(group_cols, dropna=False):
        values = pd.to_numeric(group[delta_col], errors="coerce").dropna().to_numpy(dtype=float)
        if values.size == 0:
            continue
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {col: key for col, key in zip(group_cols, keys)}
        mean_delta, ci_lo, ci_hi = bootstrap_mean_ci(values, RNG)
        if improvement_direction == "lower":
            wins = int(np.sum(values < 0))
            losses = int(np.sum(values > 0))
        else:
            wins = int(np.sum(values > 0))
            losses = int(np.sum(values < 0))
        ties = int(np.sum(values == 0))
        row.update(
            {
                "metric": delta_col,
                "n_cases": int(values.size),
                "mean_delta": mean_delta,
                "ci_lower": ci_lo,
                "ci_upper": ci_hi,
                "median_delta": float(np.median(values)),
                "wins": wins,
                "losses": losses,
                "ties": ties,
                "win_rate": wins / values.size,
                "loss_rate": losses / values.size,
            }
        )
        rows.append(row)
    return pd.DataFrame(rows)


def prepare_case_table(manifest: pd.DataFrame, diagnostics: pd.DataFrame) -> pd.DataFrame:
    keep_manifest_cols = [
        "dataset_slug",
        "data_id",
        "task_id",
        "dataset_name",
        "model",
        "calibration_fraction",
        "seed",
        "resample",
        "calibrator",
        "n_classes",
        "nll",
        "aurc",
        "accuracy",
        "ece",
        "brier",
        "delta_nll_vs_raw",
        "delta_aurc_vs_raw",
        "nll_recomputable_from_saved_predictions",
        "aurc_recomputable_from_saved_predictions",
        "risk_recomputable_from_saved_predictions",
        "raw_test_prediction_path",
        "raw_calibration_prediction_path",
        "calibrated_test_prediction_path",
    ]
    existing_manifest_cols = [c for c in keep_manifest_cols if c in manifest.columns]
    mf = manifest[existing_manifest_cols].copy()
    if "calibration_fraction" in mf.columns and "fraction" not in mf.columns:
        mf = mf.rename(columns={"calibration_fraction": "fraction"})
    if "n_classes" in mf.columns and "class_count" not in mf.columns:
        mf = mf.rename(columns={"n_classes": "class_count_manifest"})

    diag = diagnostics.copy()
    merge_cols = [c for c in ["dataset_slug", "task_id", "model", "fraction", "resample", "calibrator"] if c in mf.columns and c in diag.columns]
    case_df = pd.merge(
        diag,
        mf,
        on=merge_cols,
        how="left",
        suffixes=("_diag", "_manifest"),
    )
    if "class_count" not in case_df.columns:
        if "task_n_classes" in case_df.columns:
            case_df["class_count"] = case_df["task_n_classes"]
        elif "class_count_manifest" in case_df.columns:
            case_df["class_count"] = case_df["class_count_manifest"]
    if "calibration_fraction" in case_df.columns and "fraction" not in case_df.columns:
        case_df["fraction"] = case_df["calibration_fraction"]
    case_df["case_id"] = (
        case_df["dataset_slug"].astype(str)
        + "::"
        + case_df["model"].astype(str)
        + "::"
        + case_df["fraction"].astype(str)
        + "::"
        + case_df["resample"].astype(str)
    )
    return normalize_key_columns(case_df)


def select_rows(case_df: pd.DataFrame, metric: str) -> pd.DataFrame:
    metric_delta = f"delta_{metric}_test_vs_raw"
    metric_cal = f"delta_{metric}_calibration"
    required = ["case_id", "dataset_slug", "task_id", "model", "fraction", "resample", "calibrator", metric_delta]
    required = [c for c in required if c in case_df.columns]
    df = case_df.copy()
    for col in [metric_delta, metric_cal]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if metric_cal in df.columns:
        df["selector_cal_metric"] = df[metric_cal]
    else:
        df["selector_cal_metric"] = np.nan
    return df.dropna(subset=[metric_delta]).copy()


def baseline_selectors(case_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    case_ids = sorted(case_df["case_id"].dropna().unique().tolist())
    for case_id in case_ids:
        group = case_df[case_df["case_id"] == case_id].copy()
        raw_row = group[group["calibrator"] == "raw"]
        if raw_row.empty:
            continue
        raw_row = raw_row.iloc[0]
        dataset_slug = raw_row["dataset_slug"]
        task_id = raw_row["task_id"]
        model = raw_row["model"]
        fraction = raw_row["fraction"]
        resample = raw_row["resample"]

        raw_test_nll = float(raw_row["raw_test_nll"]) if pd.notna(raw_row.get("raw_test_nll")) else float(raw_row.get("nll", np.nan))
        raw_test_aurc = float(raw_row["raw_test_aurc"]) if pd.notna(raw_row.get("raw_test_aurc")) else float(raw_row.get("aurc", np.nan))
        candidates = group[group["calibrator"] != "raw"].copy()

        oracle_nll = "raw"
        oracle_aurc = "raw"
        if "delta_nll_test_vs_raw" in group.columns:
            nll_series = pd.to_numeric(group["delta_nll_test_vs_raw"], errors="coerce").fillna(np.inf)
            oracle_nll = group.iloc[int(np.argmin(nll_series.to_numpy()))]["calibrator"]
        if "delta_aurc_test_vs_raw" in group.columns:
            aurc_series = pd.to_numeric(group["delta_aurc_test_vs_raw"], errors="coerce").fillna(np.inf)
            oracle_aurc = group.iloc[int(np.argmin(aurc_series.to_numpy()))]["calibrator"]

        policies = {}
        policies["always_raw"] = "raw"
        if not candidates.empty:
            if (candidates["calibrator"] == "temperature_scaling").any():
                policies["always_temperature"] = "temperature_scaling"
            if (candidates["calibrator"] == "dirichlet_calibration").any():
                policies["always_dirichlet"] = "dirichlet_calibration"

            if "delta_nll_calibration" in candidates.columns:
                cand = candidates.dropna(subset=["delta_nll_calibration"])
                if not cand.empty:
                    policies["selector_calibration_nll"] = cand.sort_values("delta_nll_calibration").iloc[0]["calibrator"]
            if "delta_aurc_calibration" in candidates.columns:
                cand = candidates.dropna(subset=["delta_aurc_calibration"])
                if not cand.empty:
                    policies["selector_calibration_aurc"] = cand.sort_values("delta_aurc_calibration").iloc[0]["calibrator"]
            if "delta_nll_cal_boot_p_harm" in candidates.columns:
                cand = candidates.dropna(subset=["delta_nll_cal_boot_p_harm"])
                if not cand.empty:
                    cand = cand.sort_values(["delta_nll_cal_boot_p_harm", "delta_nll_cal_boot_mean", "delta_nll_calibration"], na_position="last")
                    best = cand.iloc[0]
                    if pd.notna(best["delta_nll_cal_boot_p_harm"]) and float(best["delta_nll_cal_boot_p_harm"]) < 0.5:
                        policies["selector_bootstrap_harm"] = best["calibrator"]
                    else:
                        policies["selector_bootstrap_harm"] = "raw"

        policies["oracle_nll"] = oracle_nll
        policies["oracle_aurc"] = oracle_aurc

        calibrator_to_row = {row["calibrator"]: row for _, row in group.iterrows()}
        for policy_name, chosen_calibrator in policies.items():
            row = calibrator_to_row.get(chosen_calibrator)
            if row is None:
                continue
            if chosen_calibrator == "raw":
                delta_nll = 0.0
                delta_aurc = 0.0
                selected_test_nll = raw_test_nll
                selected_test_aurc = raw_test_aurc
            else:
                delta_nll = float(row.get("delta_nll_test_vs_raw", np.nan))
                delta_aurc = float(row.get("delta_aurc_test_vs_raw", np.nan))
                selected_test_nll = float(row.get("calibrated_test_nll", np.nan))
                selected_test_aurc = float(row.get("calibrated_test_aurc", np.nan))

            oracle_nll_val = raw_test_nll
            if oracle_nll != "raw" and oracle_nll in calibrator_to_row:
                oracle_nll_val = float(calibrator_to_row[oracle_nll].get("calibrated_test_nll", np.nan))
            oracle_aurc_val = raw_test_aurc
            if oracle_aurc != "raw" and oracle_aurc in calibrator_to_row:
                oracle_aurc_val = float(calibrator_to_row[oracle_aurc].get("calibrated_test_aurc", np.nan))

            rows.append(
                {
                    "policy_name": policy_name,
                    "dataset_slug": dataset_slug,
                    "task_id": task_id,
                    "model": model,
                    "fraction": fraction,
                    "resample": resample,
                    "selected_action": chosen_calibrator,
                    "selected_delta_nll_vs_raw": delta_nll,
                    "selected_delta_aurc_vs_raw": delta_aurc,
                    "selected_test_nll": selected_test_nll,
                    "selected_test_aurc": selected_test_aurc,
                    "raw_test_nll": raw_test_nll,
                    "raw_test_aurc": raw_test_aurc,
                    "oracle_nll_action": oracle_nll,
                    "oracle_aurc_action": oracle_aurc,
                    "oracle_test_nll": oracle_nll_val,
                    "oracle_test_aurc": oracle_aurc_val,
                    "nll_regret_to_oracle": selected_test_nll - oracle_nll_val if pd.notna(selected_test_nll) and pd.notna(oracle_nll_val) else np.nan,
                    "aurc_regret_to_oracle": selected_test_aurc - oracle_aurc_val if pd.notna(selected_test_aurc) and pd.notna(oracle_aurc_val) else np.nan,
                }
            )
    return normalize_key_columns(pd.DataFrame(rows))


def summarize_policy_table(policy_cases: pd.DataFrame) -> pd.DataFrame:
    summary_rows = []
    for policy_name, group in policy_cases.groupby("policy_name", dropna=False):
        n = len(group)
        harm_nll = int((pd.to_numeric(group["selected_delta_nll_vs_raw"], errors="coerce") > 0).sum())
        harm_aurc = int((pd.to_numeric(group["selected_delta_aurc_vs_raw"], errors="coerce") > 0).sum())
        summary_rows.append(
            {
                "policy_name": policy_name,
                "n_cases": n,
                "selection_rate": float(np.mean(group["selected_action"] != "raw")),
                "mean_delta_nll_vs_raw": float(pd.to_numeric(group["selected_delta_nll_vs_raw"], errors="coerce").mean()),
                "mean_delta_aurc_vs_raw": float(pd.to_numeric(group["selected_delta_aurc_vs_raw"], errors="coerce").mean()),
                "mean_nll_regret_to_oracle": float(pd.to_numeric(group["nll_regret_to_oracle"], errors="coerce").mean()),
                "mean_aurc_regret_to_oracle": float(pd.to_numeric(group["aurc_regret_to_oracle"], errors="coerce").mean()),
                "harm_rate_nll": harm_nll / n if n else np.nan,
                "harm_rate_aurc": harm_aurc / n if n else np.nan,
                "harm_rate_nll_ci_lower": binomial_ci(harm_nll, n)[0] if n else np.nan,
                "harm_rate_nll_ci_upper": binomial_ci(harm_nll, n)[1] if n else np.nan,
                "harm_rate_aurc_ci_lower": binomial_ci(harm_aurc, n)[0] if n else np.nan,
                "harm_rate_aurc_ci_upper": binomial_ci(harm_aurc, n)[1] if n else np.nan,
            }
        )
    order = [
        "always_raw",
        "always_temperature",
        "always_dirichlet",
        "selector_calibration_nll",
        "selector_calibration_aurc",
        "selector_bootstrap_harm",
        "oracle_nll",
        "oracle_aurc",
        "logistic_meta_policy",
    ]
    out = pd.DataFrame(summary_rows)
    if not out.empty:
        out["sort_key"] = out["policy_name"].map({name: i for i, name in enumerate(order)}).fillna(999)
        out = out.sort_values(["sort_key", "policy_name"]).drop(columns=["sort_key"])
    return out


def pick_feature_columns(case_df: pd.DataFrame) -> list[str]:
    preferred = [
        "calibration_size",
        "calibration_rows",
        "test_size",
        "class_count",
        "samples_per_class_min",
        "samples_per_class_mean",
        "samples_per_class_max",
        "imbalance_ratio",
        "missing_class_fraction_in_calibration",
        "delta_nll_calibration",
        "delta_aurc_calibration",
        "delta_nll_cal_boot_mean",
        "delta_nll_cal_boot_std",
        "delta_nll_cal_boot_ci_lower",
        "delta_nll_cal_boot_ci_upper",
        "delta_nll_cal_boot_p_improve",
        "delta_nll_cal_boot_p_harm",
        "confidence_spearman_raw_vs_cal",
        "confidence_pearson_raw_vs_cal",
        "mean_abs_conf_shift",
        "median_abs_conf_shift",
        "max_abs_conf_shift",
        "mean_rank_distortion",
        "median_rank_distortion",
        "top1_prediction_change_rate",
        "top10_confidence_jaccard",
    ]
    return [c for c in preferred if c in case_df.columns]


def fit_predict_lodo(case_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    feature_cols = pick_feature_columns(case_df)
    safe_print(f"Using {len(feature_cols)} meta-features for LODO logistic gate")
    rows = []
    coef_rows = []

    model_cases = case_df[case_df["calibrator"] != "raw"].copy()
    if model_cases.empty or not feature_cols:
        return pd.DataFrame(rows), pd.DataFrame(coef_rows)

    model_cases["target_help_nll"] = (pd.to_numeric(model_cases["delta_nll_test_vs_raw"], errors="coerce") < 0).astype(int)

    dataset_groups = list(model_cases.groupby("dataset_slug", dropna=False))
    for heldout_dataset, test_df in dataset_groups:
        train_df = model_cases[model_cases["dataset_slug"] != heldout_dataset].copy()
        if train_df.empty or test_df.empty:
            continue
        y_train = train_df["target_help_nll"].to_numpy(dtype=int)
        if np.unique(y_train).size < 2:
            train_rate = float(np.mean(y_train)) if y_train.size else 0.0
            test_prob = np.full(len(test_df), train_rate, dtype=float)
            coef_payload = {"intercept": np.nan}
            for feature in feature_cols:
                coef_payload[feature] = np.nan
        else:
            X_train = train_df[feature_cols]
            X_test = test_df[feature_cols]
            clf = Pipeline(
                steps=[
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                    ("model", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
                ]
            )
            clf.fit(X_train, y_train)
            test_prob = clf.predict_proba(X_test)[:, 1]
            model = clf.named_steps["model"]
            coef_payload = {"intercept": float(model.intercept_[0])}
            for feature, coef in zip(feature_cols, model.coef_[0]):
                coef_payload[feature] = float(coef)

        for _, row in test_df.assign(logistic_meta_prob=test_prob).iterrows():
            choose_calibrated = int(float(row["logistic_meta_prob"]) >= 0.5)
            selected_action = row["calibrator"] if choose_calibrated else "raw"
            raw_nll = float(row["raw_test_nll"])
            raw_aurc = float(row["raw_test_aurc"])
            cal_nll = float(row["calibrated_test_nll"])
            cal_aurc = float(row["calibrated_test_aurc"])

            oracle_group = case_df[case_df["case_id"] == row["case_id"]]
            nll_deltas = pd.to_numeric(oracle_group["delta_nll_test_vs_raw"], errors="coerce").fillna(np.inf)
            aurc_deltas = pd.to_numeric(oracle_group["delta_aurc_test_vs_raw"], errors="coerce").fillna(np.inf)
            oracle_nll_row = oracle_group.iloc[int(np.argmin(nll_deltas.to_numpy()))]
            oracle_aurc_row = oracle_group.iloc[int(np.argmin(aurc_deltas.to_numpy()))]
            oracle_test_nll = float(oracle_nll_row["raw_test_nll"]) if oracle_nll_row["calibrator"] == "raw" else float(oracle_nll_row["calibrated_test_nll"])
            oracle_test_aurc = float(oracle_aurc_row["raw_test_aurc"]) if oracle_aurc_row["calibrator"] == "raw" else float(oracle_aurc_row["calibrated_test_aurc"])

            rows.append(
                {
                    "heldout_dataset_slug": heldout_dataset,
                    "dataset_slug": row["dataset_slug"],
                    "task_id": row["task_id"],
                    "model": row["model"],
                    "fraction": row["fraction"],
                    "resample": row["resample"],
                    "candidate_calibrator": row["calibrator"],
                    "selected_action": selected_action,
                    "logistic_meta_prob": float(row["logistic_meta_prob"]),
                    "selected_delta_nll_vs_raw": float(row["delta_nll_test_vs_raw"]) if choose_calibrated else 0.0,
                    "selected_delta_aurc_vs_raw": float(row["delta_aurc_test_vs_raw"]) if choose_calibrated else 0.0,
                    "selected_test_nll": cal_nll if choose_calibrated else raw_nll,
                    "selected_test_aurc": cal_aurc if choose_calibrated else raw_aurc,
                    "raw_test_nll": raw_nll,
                    "raw_test_aurc": raw_aurc,
                    "oracle_nll_action": oracle_nll_row["calibrator"],
                    "oracle_aurc_action": oracle_aurc_row["calibrator"],
                    "oracle_test_nll": oracle_test_nll,
                    "oracle_test_aurc": oracle_test_aurc,
                    "nll_regret_to_oracle": (cal_nll if choose_calibrated else raw_nll) - oracle_test_nll,
                    "aurc_regret_to_oracle": (cal_aurc if choose_calibrated else raw_aurc) - oracle_test_aurc,
                    "target_help_nll": int(row["target_help_nll"]),
                }
            )

        coef_payload["heldout_dataset_slug"] = heldout_dataset
        coef_rows.append(coef_payload)

    pred_df = normalize_key_columns(pd.DataFrame(rows))
    if pred_df.empty:
        return pred_df, pd.DataFrame(coef_rows)

    case_level_rows = []
    group_cols = ["dataset_slug", "task_id", "model", "fraction", "resample"]
    for keys, group in pred_df.groupby(group_cols, dropna=False):
        chosen = group.sort_values("logistic_meta_prob", ascending=False).iloc[0]
        if chosen["selected_action"] == "raw":
            final = chosen.copy()
            final["candidate_calibrator"] = "raw"
        else:
            final = chosen.copy()
        case_level_rows.append(final.to_dict())
    case_level_df = normalize_key_columns(pd.DataFrame(case_level_rows))
    return case_level_df, pd.DataFrame(coef_rows)


def build_mechanism_diagnostics(case_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    features = [
        "mean_rank_distortion",
        "median_rank_distortion",
        "mean_abs_conf_shift",
        "median_abs_conf_shift",
        "max_abs_conf_shift",
        "top1_prediction_change_rate",
        "top10_confidence_jaccard",
        "calibration_size",
        "class_count",
        "samples_per_class_mean",
    ]
    for calibrator, group in case_df[case_df["calibrator"] != "raw"].groupby("calibrator", dropna=False):
        for feature in features:
            if feature not in group.columns:
                continue
            x = pd.to_numeric(group[feature], errors="coerce")
            y_aurc = pd.to_numeric(group["delta_aurc_test_vs_raw"], errors="coerce")
            y_nll = pd.to_numeric(group["delta_nll_test_vs_raw"], errors="coerce")
            mask_aurc = x.notna() & y_aurc.notna()
            mask_nll = x.notna() & y_nll.notna()
            if mask_aurc.sum() >= 3:
                aurc_corr = pd.DataFrame({"x": x[mask_aurc], "y": y_aurc[mask_aurc]}).corr(method="spearman").iloc[0, 1]
                rows.append(
                    {
                        "analysis_type": "spearman_feature_vs_delta_aurc",
                        "calibrator": calibrator,
                        "feature": feature,
                        "n_cases": int(mask_aurc.sum()),
                        "value": float(aurc_corr),
                    }
                )
            if mask_nll.sum() >= 3:
                harm_rate = float((y_nll[mask_nll] > 0).mean())
                x_median = float(np.nanmedian(x[mask_nll]))
                lower = y_nll[mask_nll & (x <= x_median)]
                upper = y_nll[mask_nll & (x > x_median)]
                rows.append(
                    {
                        "analysis_type": "harm_rate_overall_nll",
                        "calibrator": calibrator,
                        "feature": feature,
                        "n_cases": int(mask_nll.sum()),
                        "value": harm_rate,
                    }
                )
                if len(lower) > 0 and len(upper) > 0:
                    rows.append(
                        {
                            "analysis_type": "harm_rate_difference_high_minus_low_nll",
                            "calibrator": calibrator,
                            "feature": feature,
                            "n_cases": int(mask_nll.sum()),
                            "value": float((upper > 0).mean() - (lower > 0).mean()),
                        }
                    )
    return pd.DataFrame(rows)


def maybe_extract_research_seed(policy_summary: pd.DataFrame, meta_results: pd.DataFrame, mechanism_df: pd.DataFrame) -> list[dict]:
    seeds = []
    if policy_summary.empty:
        return seeds

    row_raw = policy_summary[policy_summary["policy_name"] == "always_raw"]
    row_boot = policy_summary[policy_summary["policy_name"] == "selector_bootstrap_harm"]
    row_meta = policy_summary[policy_summary["policy_name"] == "logistic_meta_policy"]
    row_oracle = policy_summary[policy_summary["policy_name"] == "oracle_nll"]

    if not row_boot.empty and not row_raw.empty:
        boot = row_boot.iloc[0]
        raw = row_raw.iloc[0]
        if pd.notna(boot["mean_delta_nll_vs_raw"]) and float(boot["mean_delta_nll_vs_raw"]) < -0.01 and float(boot["harm_rate_nll"]) < 0.15:
            seeds.append(
                {
                    "title": "Bootstrap harm filtering may dominate naive calibration selection",
                    "summary": "A calibration-set bootstrap harm selector improved mean test NLL over raw while keeping harm rate low, suggesting uncertainty-aware screening can outperform both always-calibrate and always-skip baselines.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "selector_bootstrap_harm_mean_delta_nll_vs_raw": float(boot["mean_delta_nll_vs_raw"]),
                        "selector_bootstrap_harm_harm_rate_nll": float(boot["harm_rate_nll"]),
                        "always_raw_mean_delta_nll_vs_raw": float(raw["mean_delta_nll_vs_raw"]),
                    },
                    "follow_up_questions": [
                        "Does a richer bootstrap harm criterion using AURC or risk-at-coverage generalize better than NLL-only screening?",
                        "Can the bootstrap threshold be tuned to optimize regret under task-level holdout?",
                    ],
                    "tags": ["calibration", "selection", "bootstrap", "harm-control"],
                    "confidence": 0.69,
                    "evidence_paths": ["baseline_selection_results.csv", "mechanism_diagnostics.csv"],
                }
            )

    if not row_meta.empty and not row_oracle.empty:
        meta = row_meta.iloc[0]
        oracle = row_oracle.iloc[0]
        if pd.notna(meta["mean_nll_regret_to_oracle"]) and float(meta["mean_nll_regret_to_oracle"]) < 0.02 and float(meta["harm_rate_nll"]) > 0.10:
            seeds.append(
                {
                    "title": "Near-oracle mean regret can still hide nontrivial harm rates",
                    "summary": "The logistic meta-policy stays close to oracle in mean NLL regret under leave-one-dataset-out evaluation, but it still harms a meaningful fraction of tasks, indicating average regret can mask deployment risk.",
                    "seed_type": "broken_assumption",
                    "trigger": {
                        "logistic_meta_policy_mean_nll_regret_to_oracle": float(meta["mean_nll_regret_to_oracle"]),
                        "logistic_meta_policy_harm_rate_nll": float(meta["harm_rate_nll"]),
                        "oracle_nll_mean_nll_regret_to_oracle": float(oracle["mean_nll_regret_to_oracle"]),
                    },
                    "follow_up_questions": [
                        "Should meta-policy training optimize conditional value at risk or harm probability instead of mean regret?",
                        "Which meta-features flag the cases where low-regret policies still cause harm?",
                    ],
                    "tags": ["meta-policy", "regret", "safety", "evaluation"],
                    "confidence": 0.63,
                    "evidence_paths": ["meta_policy_lodo_results.csv", "baseline_selection_results.csv"],
                }
            )

    if not mechanism_df.empty:
        subset = mechanism_df[
            (mechanism_df["analysis_type"] == "spearman_feature_vs_delta_aurc")
            & (mechanism_df["feature"] == "mean_rank_distortion")
            & (mechanism_df["value"].abs() >= 0.3)
        ]
        if not subset.empty:
            top = subset.iloc[0]
            seeds.append(
                {
                    "title": "Rank distortion tracks downstream selective-risk movement",
                    "summary": "Confidence rank distortion shows a moderate or stronger association with AURC change, suggesting that ordering perturbation may be a direct mechanism for selective-risk harm.",
                    "seed_type": "mechanistic_hypothesis",
                    "trigger": {
                        "calibrator": top["calibrator"],
                        "spearman_mean_rank_distortion_vs_delta_aurc": float(top["value"]),
                    },
                    "follow_up_questions": [
                        "Can rank-preserving calibrators reduce AURC harm without sacrificing NLL gains?",
                        "Does this effect strengthen at small calibration sizes or high class counts?",
                    ],
                    "tags": ["aurc", "rank-distortion", "mechanism", "confidence-ordering"],
                    "confidence": 0.58,
                    "evidence_paths": ["mechanism_diagnostics.csv"],
                }
            )
    return seeds


def main():
    paths = infer_project_paths(Path(__file__))
    safe_print(f"Task directory: {paths['task_dir']}")
    safe_print("Loading audited artifacts and diagnostic tables")

    manifest = normalize_key_columns(read_csv_checked(paths["task01_dir"] / "artifact_manifest.csv"))
    recompute_queue = read_json_checked(paths["task01_dir"] / "recompute_queue.json")
    diagnostics = normalize_key_columns(read_csv_checked(paths["task04_dir"] / "diagnostic_feature_table.csv"))

    available_metric_columns = sorted([c for c in manifest.columns if c in {"nll", "aurc", "accuracy", "ece", "brier"} or c.startswith(("delta_", "risk_at_cov_", "coverage_", "threshold_"))])
    diagnostic_metric_columns = sorted([c for c in diagnostics.columns if c.startswith(("delta_", "raw_", "calibrated_", "confidence_", "mean_", "median_", "max_", "top")) or c in {"calibration_size", "class_count", "samples_per_class_mean", "imbalance_ratio"}])
    discovered_prefixed_columns = case_columns_present(manifest)

    case_df = prepare_case_table(manifest, diagnostics)
    safe_print(f"Loaded {len(manifest)} manifest rows and {len(diagnostics)} diagnostic rows")
    safe_print(f"Joined case table has {len(case_df)} rows")

    paired_group_cols = ["dataset_slug", "model", "fraction", "calibrator"]
    robustness_nll = summarize_paired_deltas(case_df[case_df["calibrator"] != "raw"], paired_group_cols, "delta_nll_test_vs_raw", improvement_direction="lower")
    robustness_aurc = summarize_paired_deltas(case_df[case_df["calibrator"] != "raw"], paired_group_cols, "delta_aurc_test_vs_raw", improvement_direction="lower")
    robustness_results = pd.concat([robustness_nll, robustness_aurc], ignore_index=True, sort=False)
    robustness_results.to_csv(paths["task_dir"] / "robustness_results.csv", index=False)
    safe_print("Wrote robustness_results.csv")

    policy_cases = baseline_selectors(case_df)
    meta_policy_cases, coef_df = fit_predict_lodo(case_df)
    if not meta_policy_cases.empty:
        meta_policy_cases = meta_policy_cases.copy()
        meta_policy_cases["policy_name"] = "logistic_meta_policy"
        policy_cases = pd.concat([policy_cases, meta_policy_cases], ignore_index=True, sort=False)
    policy_summary = summarize_policy_table(policy_cases)
    policy_summary.to_csv(paths["task_dir"] / "baseline_selection_results.csv", index=False)
    safe_print("Wrote baseline_selection_results.csv")

    meta_summary_rows = []
    if not meta_policy_cases.empty:
        for heldout_dataset, group in meta_policy_cases.groupby("heldout_dataset_slug", dropna=False):
            meta_summary_rows.append(
                {
                    "heldout_dataset_slug": heldout_dataset,
                    "n_cases": int(len(group)),
                    "selection_rate": float(np.mean(group["selected_action"] != "raw")),
                    "mean_delta_nll_vs_raw": float(pd.to_numeric(group["selected_delta_nll_vs_raw"], errors="coerce").mean()),
                    "mean_delta_aurc_vs_raw": float(pd.to_numeric(group["selected_delta_aurc_vs_raw"], errors="coerce").mean()),
                    "harm_rate_nll": float((pd.to_numeric(group["selected_delta_nll_vs_raw"], errors="coerce") > 0).mean()),
                    "harm_rate_aurc": float((pd.to_numeric(group["selected_delta_aurc_vs_raw"], errors="coerce") > 0).mean()),
                    "mean_nll_regret_to_oracle": float(pd.to_numeric(group["nll_regret_to_oracle"], errors="coerce").mean()),
                    "mean_aurc_regret_to_oracle": float(pd.to_numeric(group["aurc_regret_to_oracle"], errors="coerce").mean()),
                }
            )
    meta_policy_lodo_results = pd.DataFrame(meta_summary_rows)
    if not coef_df.empty:
        coef_out = coef_df.copy()
        coef_out.to_csv(paths["task_dir"] / "meta_policy_lodo_coefficients.csv", index=False)
    meta_policy_lodo_results.to_csv(paths["task_dir"] / "meta_policy_lodo_results.csv", index=False)
    safe_print("Wrote meta_policy_lodo_results.csv")

    mechanism_df = build_mechanism_diagnostics(case_df)
    mechanism_df.to_csv(paths["task_dir"] / "mechanism_diagnostics.csv", index=False)
    safe_print("Wrote mechanism_diagnostics.csv")

    seeds = maybe_extract_research_seed(policy_summary, meta_policy_lodo_results, mechanism_df)
    results = {
        "status": "ok",
        "n_manifest_rows": int(len(manifest)),
        "n_diagnostic_rows": int(len(diagnostics)),
        "n_joined_rows": int(len(case_df)),
        "n_policy_case_rows": int(len(policy_cases)),
        "n_meta_policy_case_rows": int(len(meta_policy_cases)),
        "available_metric_columns": available_metric_columns,
        "diagnostic_metric_columns_sample": diagnostic_metric_columns[:40],
        "discovered_prefixed_metric_columns": discovered_prefixed_columns[:80],
        "recompute_queue_items": int(len(recompute_queue) if isinstance(recompute_queue, list) else 0),
        "risk_metric_recompute_queue_items": int(sum(1 for x in recompute_queue if isinstance(x, dict) and x.get("metric_family") == "risk_at_fixed_coverage")) if isinstance(recompute_queue, list) else 0,
        "baseline_summary": policy_summary.to_dict(orient="records"),
        "meta_policy_summary": meta_policy_lodo_results.to_dict(orient="records"),
        "output_files": [
            "robustness_results.csv",
            "baseline_selection_results.csv",
            "meta_policy_lodo_results.csv",
            "mechanism_diagnostics.csv",
        ],
    }
    if seeds:
        results["research_seeds"] = seeds
        seed_path = paths["task_dir"] / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
        with seed_path.open("w", encoding="utf-8") as f:
            json.dump(seeds[0] if len(seeds) == 1 else seeds, f, indent=2)
        safe_print(f"Wrote {seed_path.name}")

    with (paths["task_dir"] / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    safe_print("Wrote results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with (Path(__file__).resolve().parent / "results.json").open("w", encoding="utf-8") as f:
                json.dump(error_payload, f, indent=2)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        safe_print(traceback.format_exc(), file=sys.stderr)
        raise