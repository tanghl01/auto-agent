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


def _ensure_user_site() -> None:
    import site
    from pathlib import Path

    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    candidates = []
    try:
        candidates.extend(site.getsitepackages())
    except Exception:
        pass
    try:
        candidates.append(site.getusersitepackages())
    except Exception:
        pass
    home = Path.home()
    candidates.extend(
        [
            home / ".local" / "lib" / f"python{version}" / "site-packages",
            home / ".local" / "lib" / f"python{version}" / "dist-packages",
            Path("/home/biostar/.local/lib") / f"python{version}" / "site-packages",
            Path("/home/biostar/.local/lib") / f"python{version}" / "dist-packages",
            home / ".codex" / "memories" / "ara-runtime-home" / ".local" / "lib" / f"python{version}" / "site-packages",
            home / ".codex" / "memories" / "ara-runtime-home" / ".local" / "lib" / f"python{version}" / "dist-packages",
        ]
    )
    seen = set()
    for candidate in candidates:
        candidate = str(candidate)
        if candidate in seen:
            continue
        seen.add(candidate)
        if os.path.isdir(candidate) and candidate not in sys.path:
            sys.path.append(candidate)


_ensure_user_site()

import gzip
import importlib
import importlib.metadata as md
import inspect
import json
import math
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_module(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' could not be imported: {type(exc).__name__}: {exc}") from exc


np = require_module("numpy")
pd = require_module("pandas")

from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def write_csv(path: Path, frame: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_probabilities(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    values = np.clip(values, 1e-9, 1.0 - 1e-9)
    return values


def safe_log_loss_binary(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    if y_true.size == 0:
        return None
    try:
        probs = normalize_probabilities(probs)
        return float(log_loss(y_true, probs, labels=[0, 1]))
    except Exception:
        return None


def safe_roc_auc_binary(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    try:
        if np.unique(y_true).size < 2:
            return None
        return float(roc_auc_score(y_true, probs))
    except Exception:
        return None


def brier_score(y_true: np.ndarray, probs: np.ndarray) -> float | None:
    if y_true.size == 0:
        return None
    return float(np.mean((np.asarray(y_true, dtype=float) - np.asarray(probs, dtype=float)) ** 2))


def sigmoid(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    values = np.clip(values, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-values))


@dataclass
class ConstantCalibrator:
    value: float

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        scores = np.asarray(scores)
        return np.full(scores.shape[0], float(self.value), dtype=float)


@dataclass
class LogisticScoreCalibrator:
    model: Any

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        scores = np.asarray(scores, dtype=float).reshape(-1, 1)
        return np.asarray(self.model.predict_proba(scores)[:, 1], dtype=float)


@dataclass
class IsotonicScoreCalibrator:
    model: Any

    def predict_proba(self, scores: np.ndarray) -> np.ndarray:
        scores = np.asarray(scores, dtype=float).reshape(-1)
        return np.clip(np.asarray(self.model.predict(scores), dtype=float), 0.0, 1.0)


def fit_binary_calibrator(method: str, scores: np.ndarray, correctness: np.ndarray) -> tuple[Any, dict[str, Any]]:
    scores = np.asarray(scores, dtype=float).reshape(-1)
    correctness = np.asarray(correctness, dtype=int).reshape(-1)
    meta = {
        "method": method,
        "n_examples": int(scores.size),
        "n_positive": int(np.sum(correctness == 1)),
        "n_negative": int(np.sum(correctness == 0)),
        "fitted": False,
        "reason": None,
    }
    if scores.size == 0:
        meta["reason"] = "empty_subset"
        return ConstantCalibrator(0.5), meta
    if np.unique(correctness).size < 2:
        meta["reason"] = "single_correctness_class"
        return ConstantCalibrator(float(np.mean(correctness))), meta
    if np.unique(scores).size < 2:
        meta["reason"] = "constant_score"
        return ConstantCalibrator(float(np.mean(correctness))), meta
    if method == "logistic":
        model = LogisticRegression(max_iter=1000, solver="lbfgs")
        model.fit(scores.reshape(-1, 1), correctness)
        meta["fitted"] = True
        return LogisticScoreCalibrator(model), meta
    if method == "isotonic":
        model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        model.fit(scores, correctness)
        meta["fitted"] = True
        return IsotonicScoreCalibrator(model), meta
    raise ValueError(f"Unsupported calibrator method: {method}")


def project_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task_01": exp_dir / "task_01",
        "task_04": exp_dir / "task_04",
        "task_04_outputs": exp_dir / "task_04" / "outputs",
    }


def load_dataset_manifest(task_01_dir: Path) -> dict[str, Any]:
    manifest_path = task_01_dir / "datasets" / "manifest.json"
    if not manifest_path.exists():
        return {}
    payload = read_json(manifest_path)
    records = payload.get("datasets", [])
    return {str(record.get("dataset_slug")): record for record in records if record.get("dataset_slug") is not None}


@dataclass
class RunArtifact:
    dataset_slug: str
    model_family: str
    seed: int
    run_dir: Path
    validation_scores_path: Path
    test_scores_path: Path
    diagnostics_path: Path | None
    manifest_path: Path | None


def discover_run_artifacts(outputs_dir: Path) -> list[RunArtifact]:
    runs: list[RunArtifact] = []
    for validation_scores_path in sorted(outputs_dir.glob("*/*/seed_*/validation_scores.csv.gz")):
        run_dir = validation_scores_path.parent
        test_scores_path = run_dir / "test_scores.csv.gz"
        if not test_scores_path.exists():
            continue
        dataset_slug = run_dir.parent.parent.name
        model_family = run_dir.parent.name
        seed_name = run_dir.name
        try:
            seed = int(seed_name.split("_", 1)[1])
        except Exception:
            continue
        diagnostics_path = run_dir / "diagnostics.json"
        manifest_path = run_dir / "method_manifest.json"
        runs.append(
            RunArtifact(
                dataset_slug=dataset_slug,
                model_family=model_family,
                seed=seed,
                run_dir=run_dir,
                validation_scores_path=validation_scores_path,
                test_scores_path=test_scores_path,
                diagnostics_path=diagnostics_path if diagnostics_path.exists() else None,
                manifest_path=manifest_path if manifest_path.exists() else None,
            )
        )
    return runs


def inspect_score_schema(frame: Any) -> dict[str, Any]:
    columns = list(frame.columns)
    acceptance_columns = sorted([column for column in columns if column.endswith("_acceptance")])
    return {
        "columns": columns,
        "acceptance_columns": acceptance_columns,
        "has_prediction_index": "prediction_index" in columns,
        "has_label_index": "label_index" in columns,
        "has_correct": "correct" in columns,
        "has_ranking_score": "ranking_score" in columns,
        "method_ids": sorted(frame["method_id"].dropna().astype(str).unique().tolist()) if "method_id" in columns else [],
    }


def load_score_frame(path: Path) -> Any:
    return pd.read_csv(path, compression="gzip")


def sample_validation_subset(frame: Any, fraction: float, seed: int) -> Any:
    if frame.empty:
        return frame.copy()
    fraction = float(fraction)
    if fraction >= 0.999999:
        return frame.copy()
    n_total = len(frame)
    n_target = max(1, int(round(n_total * fraction)))
    rng = np.random.default_rng(seed)
    if "correct" in frame.columns and frame["correct"].nunique() > 1:
        parts = []
        for correct_value, group in frame.groupby("correct", sort=False):
            group_size = len(group)
            target = int(round(group_size * fraction))
            if group_size > 0 and target == 0:
                target = 1
            target = min(group_size, target)
            if target > 0:
                indices = rng.choice(group.index.to_numpy(), size=target, replace=False)
                parts.append(frame.loc[np.sort(indices)])
        subset = pd.concat(parts, ignore_index=False) if parts else frame.sample(n=n_target, random_state=seed)
    else:
        subset = frame.sample(n=n_target, random_state=seed)
    subset = subset.drop_duplicates()
    if len(subset) > n_target:
        subset = subset.sample(n=n_target, random_state=seed)
    elif len(subset) < n_target:
        remaining = frame.loc[~frame.index.isin(subset.index)]
        if not remaining.empty:
            need = min(len(remaining), n_target - len(subset))
            top_up = remaining.sample(n=need, random_state=seed)
            subset = pd.concat([subset, top_up], ignore_index=False)
    return subset.sort_index().reset_index(drop=True)


def coverage_grid() -> list[float]:
    return [0.1, 0.25, 0.5, 0.75, 0.9, 1.0]


def compute_selective_metrics(correct: np.ndarray, acceptance: np.ndarray, coverages: list[float]) -> dict[str, Any]:
    correct = np.asarray(correct, dtype=int).reshape(-1)
    acceptance = np.asarray(acceptance, dtype=float).reshape(-1)
    if correct.size == 0:
        return {"n_examples": 0}
    order = np.argsort(-acceptance, kind="mergesort")
    sorted_correct = correct[order]
    sorted_acceptance = acceptance[order]
    prefix_counts = np.arange(1, correct.size + 1, dtype=float)
    prefix_accuracy = np.cumsum(sorted_correct) / prefix_counts
    prefix_risk = 1.0 - prefix_accuracy
    metrics: dict[str, Any] = {
        "n_examples": int(correct.size),
        "mean_acceptance": float(np.mean(acceptance)),
        "accuracy_full": float(np.mean(correct)),
        "auroc": safe_roc_auc_binary(correct, acceptance),
        "brier": brier_score(correct, acceptance),
        "log_loss": safe_log_loss_binary(correct, acceptance),
        "aurc": float(np.mean(prefix_risk)),
        "eaurc": float(np.mean(prefix_risk) - (1.0 - float(np.mean(correct)))),
    }
    for coverage in coverages:
        k = max(1, int(math.ceil(correct.size * float(coverage))))
        idx = k - 1
        metrics[f"coverage_{coverage:.2f}"] = float(k / correct.size)
        metrics[f"accuracy_at_cov_{coverage:.2f}"] = float(prefix_accuracy[idx])
        metrics[f"risk_at_cov_{coverage:.2f}"] = float(prefix_risk[idx])
        metrics[f"threshold_at_cov_{coverage:.2f}"] = float(sorted_acceptance[idx])
    return metrics


def metrics_to_row(prefix: str, metrics: dict[str, Any]) -> dict[str, Any]:
    return {f"{prefix}_{key}": value for key, value in metrics.items()}


def pick_metric_columns(columns: list[str], prefixes: list[str]) -> list[str]:
    matched = []
    for prefix in prefixes:
        matched.extend(sorted([column for column in columns if column.startswith(prefix)]))
    extra = [column for column in ["auroc", "brier", "log_loss", "aurc", "eaurc", "accuracy_full", "mean_acceptance", "n_examples"] if column in columns]
    return sorted(set(matched + extra))


def build_delta_row(candidate_metrics: dict[str, Any], baseline_metrics: dict[str, Any], metric_columns: list[str]) -> dict[str, Any]:
    row = {}
    for column in metric_columns:
        cand_value = candidate_metrics.get(column)
        base_value = baseline_metrics.get(column)
        if cand_value is None or base_value is None:
            row[f"delta_{column}"] = None
        else:
            row[f"delta_{column}"] = float(cand_value - base_value)
    return row


def fit_class_conditional_calibrator(
    method: str,
    validation_frame: Any,
    test_frame: Any,
    min_total_examples: int,
    min_per_class: int,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    meta: dict[str, Any] = {
        "eligible": False,
        "reason": None,
        "classes_requested": 0,
        "classes_fitted": 0,
        "global_fallback_used": False,
    }
    if "prediction_index" not in validation_frame.columns or "prediction_index" not in test_frame.columns:
        meta["reason"] = "missing_prediction_index"
        return None, meta
    if len(validation_frame) < min_total_examples:
        meta["reason"] = "validation_subset_too_small"
        return None, meta
    global_calibrator, global_meta = fit_binary_calibrator(method, validation_frame["ranking_score"].to_numpy(), validation_frame["correct"].to_numpy())
    predictions = []
    group_sizes = validation_frame.groupby("prediction_index")["prediction_index"].size().to_dict()
    meta["classes_requested"] = int(len(group_sizes))
    per_class_models: dict[Any, Any] = {}
    per_class_details = {}
    for prediction_index, group in validation_frame.groupby("prediction_index", sort=False):
        if len(group) < min_per_class or group["correct"].nunique() < 2 or group["ranking_score"].nunique() < 2:
            continue
        calibrator, class_meta = fit_binary_calibrator(method, group["ranking_score"].to_numpy(), group["correct"].to_numpy())
        if class_meta.get("fitted"):
            per_class_models[prediction_index] = calibrator
            per_class_details[str(prediction_index)] = class_meta
    if not per_class_models:
        meta["reason"] = "insufficient_per_class_support"
        meta["global_fallback_used"] = True
        return None, meta
    meta["eligible"] = True
    meta["classes_fitted"] = int(len(per_class_models))
    meta["global_fallback_used"] = True
    meta["global_fit"] = global_meta
    meta["per_class_fit"] = per_class_details
    for _, row in test_frame.iterrows():
        pred_class = row["prediction_index"]
        calibrator = per_class_models.get(pred_class, global_calibrator)
        value = float(np.clip(calibrator.predict_proba(np.asarray([row["ranking_score"]], dtype=float))[0], 0.0, 1.0))
        predictions.append(value)
    return np.asarray(predictions, dtype=float), meta


def classify_stability(delta_values: list[float], strong_threshold: float = 0.005) -> str:
    if not delta_values:
        return "insufficient_data"
    positives = sum(value > strong_threshold for value in delta_values)
    negatives = sum(value < -strong_threshold for value in delta_values)
    if negatives == len(delta_values):
        return "stable_gain"
    if positives == len(delta_values):
        return "stable_loss"
    if positives > 0 and negatives > 0:
        return "sign_flip"
    return "mixed_small_effect"


def maybe_make_research_seed(stability_frame: Any, results_frame: Any, output_paths: list[str]) -> list[dict[str, Any]]:
    seeds = []
    if stability_frame.empty or results_frame.empty:
        return seeds
    sign_flips = stability_frame[stability_frame["stability_status"] == "sign_flip"]
    for _, row in sign_flips.head(3).iterrows():
        seeds.append(
            {
                "title": f"Calibration method flips the top-2 margin conclusion on {row['dataset_slug']}",
                "summary": (
                    "The direction of the calibrated top-2 margin delta versus temperature-scaled max-softmax "
                    "changes across calibration methods or validation fractions on the same dataset."
                ),
                "seed_type": "contradiction",
                "trigger": {
                    "dataset_slug": row["dataset_slug"],
                    "stability_status": row["stability_status"],
                    "full_fraction_logistic_delta_aurc_mean": row.get("full_fraction_logistic_delta_aurc_mean"),
                    "full_fraction_isotonic_delta_aurc_mean": row.get("full_fraction_isotonic_delta_aurc_mean"),
                },
                "follow_up_questions": [
                    "Does the flip track validation-set size, class imbalance, or model family?",
                    "Are method-specific failures concentrated in low-margin or minority-class examples?",
                    "Would monotone Bayesian or beta calibration remove the contradiction?",
                ],
                "tags": ["calibration", "selective-classification", "margin", "validation-regime", "openml"],
                "confidence": "medium",
                "evidence_paths": output_paths,
            }
        )
    return seeds


def main() -> int:
    paths = project_paths()
    task_dir = paths["task_dir"]
    results_path = task_dir / "results.json"
    ablation_table_path = task_dir / "ablation_results.csv"
    stability_table_path = task_dir / "dataset_stability_summary.csv"
    class_conditional_path = task_dir / "class_conditional_results.csv"
    dataset_manifest = load_dataset_manifest(paths["task_01"])
    environment = {
        "python": sys.version,
        "python_executable": sys.executable,
        "numpy": md.version("numpy") if importlib.util.find_spec("numpy") else None,
        "pandas": md.version("pandas") if importlib.util.find_spec("pandas") else None,
        "scikit_learn": md.version("scikit-learn") if importlib.util.find_spec("sklearn") else None,
        "logistic_regression_signature": str(inspect.signature(LogisticRegression.__init__)),
        "isotonic_regression_signature": str(inspect.signature(IsotonicRegression.__init__)),
    }
    results: dict[str, Any] = {
        "started_at": utc_now(),
        "task": "calibration_ablation_by_method_and_data_regime",
        "project_root": str(task_dir),
        "environment": environment,
        "status": "running",
    }
    write_json(results_path, results)
    try:
        runs = discover_run_artifacts(paths["task_04_outputs"])
        if not runs:
            raise RuntimeError(f"No task_04 score artifacts found under {paths['task_04_outputs']}")
        safe_print(f"[info] discovered {len(runs)} calibration runs from task_04")
        subset_fractions = [1.0, 0.75, 0.5, 0.25, 0.1]
        calibrator_types = ["logistic", "isotonic"]
        coverage_targets = coverage_grid()
        ablation_rows = []
        class_conditional_rows = []
        schema_samples = []
        for run_index, run in enumerate(runs, start=1):
            safe_print(f"[run {run_index}/{len(runs)}] {run.dataset_slug} | {run.model_family} | seed={run.seed}")
            validation_frame = load_score_frame(run.validation_scores_path)
            test_frame = load_score_frame(run.test_scores_path)
            validation_schema = inspect_score_schema(validation_frame)
            test_schema = inspect_score_schema(test_frame)
            if not schema_samples:
                schema_samples.append({"split": "validation", **validation_schema})
                schema_samples.append({"split": "test", **test_schema})
            required_columns = {"method_id", "ranking_score", "correct"}
            missing_columns = sorted([column for column in required_columns if column not in validation_frame.columns or column not in test_frame.columns])
            if missing_columns:
                raise RuntimeError(f"Missing required score columns for {run.run_dir}: {missing_columns}")
            available_methods = sorted(set(validation_frame["method_id"].astype(str)))
            baseline_method_id = "temperature_scaled_max_softmax" if "temperature_scaled_max_softmax" in available_methods else None
            top2_method_id = "raw_top2_margin" if "raw_top2_margin" in available_methods else None
            if baseline_method_id is None or top2_method_id is None:
                safe_print(f"[skip] missing baseline or top2 method for {run.run_dir}")
                continue
            validation_baseline = validation_frame[validation_frame["method_id"].astype(str) == baseline_method_id].reset_index(drop=True)
            validation_top2 = validation_frame[validation_frame["method_id"].astype(str) == top2_method_id].reset_index(drop=True)
            test_baseline = test_frame[test_frame["method_id"].astype(str) == baseline_method_id].reset_index(drop=True)
            test_top2 = test_frame[test_frame["method_id"].astype(str) == top2_method_id].reset_index(drop=True)
            if validation_baseline.empty or validation_top2.empty or test_baseline.empty or test_top2.empty:
                safe_print(f"[skip] empty method slice for {run.run_dir}")
                continue
            label_counts = validation_top2["label_index"].value_counts().to_dict() if "label_index" in validation_top2.columns else {}
            min_label_count = int(min(label_counts.values())) if label_counts else None
            max_label_count = int(max(label_counts.values())) if label_counts else None
            imbalance_ratio = None
            if min_label_count and min_label_count > 0 and max_label_count is not None:
                imbalance_ratio = float(max_label_count / min_label_count)
            dataset_info = dataset_manifest.get(run.dataset_slug, {})
            for fraction in subset_fractions:
                subset_seed = int(run.seed * 1000 + round(fraction * 100))
                baseline_subset = sample_validation_subset(validation_baseline, fraction, subset_seed + 11)
                top2_subset = sample_validation_subset(validation_top2, fraction, subset_seed + 29)
                for calibrator_type in calibrator_types:
                    baseline_calibrator, baseline_fit = fit_binary_calibrator(
                        calibrator_type,
                        baseline_subset["ranking_score"].to_numpy(),
                        baseline_subset["correct"].to_numpy(),
                    )
                    top2_calibrator, top2_fit = fit_binary_calibrator(
                        calibrator_type,
                        top2_subset["ranking_score"].to_numpy(),
                        top2_subset["correct"].to_numpy(),
                    )
                    baseline_acceptance = np.clip(
                        baseline_calibrator.predict_proba(test_baseline["ranking_score"].to_numpy()),
                        0.0,
                        1.0,
                    )
                    top2_acceptance = np.clip(
                        top2_calibrator.predict_proba(test_top2["ranking_score"].to_numpy()),
                        0.0,
                        1.0,
                    )
                    baseline_metrics = compute_selective_metrics(test_baseline["correct"].to_numpy(), baseline_acceptance, coverage_targets)
                    top2_metrics = compute_selective_metrics(test_top2["correct"].to_numpy(), top2_acceptance, coverage_targets)
                    metric_columns = pick_metric_columns(list({*baseline_metrics.keys(), *top2_metrics.keys()}), ["risk_at_cov_", "accuracy_at_cov_", "coverage_", "threshold_at_cov_"])
                    row = {
                        "dataset_slug": run.dataset_slug,
                        "dataset_name": dataset_info.get("dataset_name"),
                        "model_family": run.model_family,
                        "seed": run.seed,
                        "validation_fraction": float(fraction),
                        "validation_subset_size_baseline": int(len(baseline_subset)),
                        "validation_subset_size_top2": int(len(top2_subset)),
                        "calibrator_type": calibrator_type,
                        "baseline_method_id": baseline_method_id,
                        "candidate_method_id": top2_method_id,
                        "validation_size_full": int(len(validation_top2)),
                        "test_size": int(len(test_top2)),
                        "n_classes": dataset_info.get("n_classes") or len(label_counts) or None,
                        "min_validation_label_count": min_label_count,
                        "max_validation_label_count": max_label_count,
                        "validation_label_imbalance_ratio": imbalance_ratio,
                        "baseline_fit_fitted": bool(baseline_fit.get("fitted")),
                        "baseline_fit_reason": baseline_fit.get("reason"),
                        "top2_fit_fitted": bool(top2_fit.get("fitted")),
                        "top2_fit_reason": top2_fit.get("reason"),
                    }
                    row.update(metrics_to_row("baseline", baseline_metrics))
                    row.update(metrics_to_row("top2_margin", top2_metrics))
                    row.update(build_delta_row(top2_metrics, baseline_metrics, metric_columns))
                    ablation_rows.append(row)
                    class_acceptance, class_meta = fit_class_conditional_calibrator(
                        calibrator_type,
                        top2_subset,
                        test_top2,
                        min_total_examples=500,
                        min_per_class=25,
                    )
                    if class_acceptance is not None:
                        class_metrics = compute_selective_metrics(test_top2["correct"].to_numpy(), class_acceptance, coverage_targets)
                        class_row = {
                            "dataset_slug": run.dataset_slug,
                            "dataset_name": dataset_info.get("dataset_name"),
                            "model_family": run.model_family,
                            "seed": run.seed,
                            "validation_fraction": float(fraction),
                            "calibrator_type": calibrator_type,
                            "validation_subset_size_top2": int(len(top2_subset)),
                            "classes_requested": class_meta.get("classes_requested"),
                            "classes_fitted": class_meta.get("classes_fitted"),
                            "global_fallback_used": class_meta.get("global_fallback_used"),
                        }
                        class_row.update(metrics_to_row("baseline", baseline_metrics))
                        class_row.update(metrics_to_row("class_conditional_top2_margin", class_metrics))
                        class_row.update(build_delta_row(class_metrics, baseline_metrics, metric_columns))
                        class_conditional_rows.append(class_row)
        ablation_frame = pd.DataFrame(ablation_rows)
        class_conditional_frame = pd.DataFrame(class_conditional_rows)
        if ablation_frame.empty:
            raise RuntimeError("No ablation rows were produced")
        write_csv(ablation_table_path, ablation_frame)
        if not class_conditional_frame.empty:
            write_csv(class_conditional_path, class_conditional_frame)
        delta_aurc_col = "delta_aurc"
        delta_auroc_col = "delta_auroc"
        full_fraction = ablation_frame[np.isclose(ablation_frame["validation_fraction"], 1.0)]
        grouped = (
            ablation_frame.groupby(["dataset_slug", "validation_fraction", "calibrator_type"], dropna=False)
            .agg(
                runs=("seed", "count"),
                mean_delta_aurc=(delta_aurc_col, "mean"),
                median_delta_aurc=(delta_aurc_col, "median"),
                mean_delta_auroc=(delta_auroc_col, "mean"),
                mean_validation_size=("validation_size_full", "mean"),
                mean_imbalance_ratio=("validation_label_imbalance_ratio", "mean"),
            )
            .reset_index()
        )
        stability_rows = []
        for dataset_slug, dataset_group in grouped.groupby("dataset_slug", sort=True):
            delta_values = dataset_group["mean_delta_aurc"].dropna().astype(float).tolist()
            full_group = full_fraction[full_fraction["dataset_slug"] == dataset_slug]
            full_logistic = full_group[full_group["calibrator_type"] == "logistic"]["delta_aurc"].mean() if not full_group.empty else None
            full_isotonic = full_group[full_group["calibrator_type"] == "isotonic"]["delta_aurc"].mean() if not full_group.empty else None
            low_fraction_group = ablation_frame[(ablation_frame["dataset_slug"] == dataset_slug) & (np.isclose(ablation_frame["validation_fraction"], 0.1))]
            low_fraction_delta = low_fraction_group["delta_aurc"].mean() if not low_fraction_group.empty else None
            row = {
                "dataset_slug": dataset_slug,
                "dataset_name": dataset_manifest.get(dataset_slug, {}).get("dataset_name"),
                "n_cells": int(len(dataset_group)),
                "stability_status": classify_stability(delta_values),
                "mean_delta_aurc_overall": float(np.mean(delta_values)) if delta_values else None,
                "min_delta_aurc_overall": float(np.min(delta_values)) if delta_values else None,
                "max_delta_aurc_overall": float(np.max(delta_values)) if delta_values else None,
                "full_fraction_logistic_delta_aurc_mean": None if pd.isna(full_logistic) else float(full_logistic),
                "full_fraction_isotonic_delta_aurc_mean": None if pd.isna(full_isotonic) else float(full_isotonic),
                "fraction_0_10_delta_aurc_mean": None if pd.isna(low_fraction_delta) else float(low_fraction_delta),
                "failure_mode_small_validation": bool(
                    full_logistic is not None and low_fraction_delta is not None and np.sign(full_logistic) != np.sign(low_fraction_delta) and abs(float(full_logistic) - float(low_fraction_delta)) > 0.005
                ),
                "failure_mode_imbalance_risk": bool(
                    dataset_group["mean_imbalance_ratio"].notna().any()
                    and float(dataset_group["mean_imbalance_ratio"].max()) >= 5.0
                    and dataset_group["mean_delta_aurc"].max() > 0.0
                ),
            }
            stability_rows.append(row)
        stability_frame = pd.DataFrame(stability_rows).sort_values(["stability_status", "dataset_slug"]).reset_index(drop=True)
        write_csv(stability_table_path, stability_frame)
        aggregate_by_fraction = (
            ablation_frame.groupby(["validation_fraction", "calibrator_type"], dropna=False)
            .agg(
                runs=("seed", "count"),
                mean_delta_aurc=(delta_aurc_col, "mean"),
                median_delta_aurc=(delta_aurc_col, "median"),
                mean_delta_auroc=(delta_auroc_col, "mean"),
            )
            .reset_index()
            .sort_values(["validation_fraction", "calibrator_type"])
        )
        aggregate_by_dataset = (
            ablation_frame.groupby(["dataset_slug", "calibrator_type", "validation_fraction"], dropna=False)
            .agg(
                runs=("seed", "count"),
                mean_delta_aurc=(delta_aurc_col, "mean"),
                mean_delta_auroc=(delta_auroc_col, "mean"),
            )
            .reset_index()
            .sort_values(["dataset_slug", "calibrator_type", "validation_fraction"])
        )
        research_seeds = maybe_make_research_seed(
            stability_frame,
            ablation_frame,
            [
                str(ablation_table_path.relative_to(task_dir)),
                str(stability_table_path.relative_to(task_dir)),
            ],
        )
        if research_seeds:
            seed_path = task_dir / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
            write_json(seed_path, research_seeds[0] if len(research_seeds) == 1 else research_seeds)
        results.update(
            {
                "completed_at": utc_now(),
                "status": "completed",
                "input_runs_discovered": len(runs),
                "schema_samples": schema_samples,
                "settings": {
                    "subset_fractions": subset_fractions,
                    "calibrator_types": calibrator_types,
                    "coverage_targets": coverage_targets,
                    "baseline_method_id": "temperature_scaled_max_softmax",
                    "candidate_method_id": "raw_top2_margin",
                    "class_conditional_min_total_examples": 500,
                    "class_conditional_min_per_class": 25,
                },
                "artifacts": {
                    "ablation_results": str(ablation_table_path.relative_to(task_dir)),
                    "dataset_stability_summary": str(stability_table_path.relative_to(task_dir)),
                    "class_conditional_results": str(class_conditional_path.relative_to(task_dir)) if class_conditional_path.exists() else None,
                },
                "summary": {
                    "n_ablation_rows": int(len(ablation_frame)),
                    "n_class_conditional_rows": int(len(class_conditional_frame)),
                    "datasets": sorted(ablation_frame["dataset_slug"].dropna().astype(str).unique().tolist()),
                    "model_families": sorted(ablation_frame["model_family"].dropna().astype(str).unique().tolist()),
                    "calibrator_types": sorted(ablation_frame["calibrator_type"].dropna().astype(str).unique().tolist()),
                    "subset_fractions": sorted(float(x) for x in ablation_frame["validation_fraction"].dropna().unique().tolist()),
                    "mean_delta_aurc_overall": float(ablation_frame["delta_aurc"].mean()),
                    "mean_delta_auroc_overall": float(ablation_frame["delta_auroc"].mean()),
                    "stable_gain_datasets": sorted(stability_frame.loc[stability_frame["stability_status"] == "stable_gain", "dataset_slug"].astype(str).tolist()),
                    "stable_loss_datasets": sorted(stability_frame.loc[stability_frame["stability_status"] == "stable_loss", "dataset_slug"].astype(str).tolist()),
                    "sign_flip_datasets": sorted(stability_frame.loc[stability_frame["stability_status"] == "sign_flip", "dataset_slug"].astype(str).tolist()),
                    "small_validation_failure_datasets": sorted(stability_frame.loc[stability_frame["failure_mode_small_validation"], "dataset_slug"].astype(str).tolist()),
                    "imbalance_risk_datasets": sorted(stability_frame.loc[stability_frame["failure_mode_imbalance_risk"], "dataset_slug"].astype(str).tolist()),
                },
                "aggregate_tables": {
                    "by_fraction_and_calibrator": aggregate_by_fraction.to_dict(orient="records"),
                    "by_dataset": aggregate_by_dataset.to_dict(orient="records"),
                },
                "research_seeds": research_seeds,
            }
        )
        write_json(results_path, results)
        safe_print(f"[done] ablation_rows={len(ablation_frame)} class_conditional_rows={len(class_conditional_frame)}")
        return 0
    except Exception as exc:
        results.update(
            {
                "completed_at": utc_now(),
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        write_json(results_path, results)
        safe_print(f"[fatal] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())