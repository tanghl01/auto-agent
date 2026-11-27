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

import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Callable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def ensure_optional_site_packages() -> None:
    here = Path(__file__).resolve()
    inferred_user_home = None
    parts = here.parts
    if len(parts) >= 3 and parts[1] == "home":
        inferred_user_home = Path(parts[0]) / parts[1] / parts[2]
    candidates = [
        Path.home() / ".ara_venv" / "lib" / "python3.12" / "site-packages",
        *(([inferred_user_home / ".ara_venv" / "lib" / "python3.12" / "site-packages"] if inferred_user_home else [])),
        here.parent / ".venv" / "lib" / "python3.12" / "site-packages",
        here.parent.parent / ".venv" / "lib" / "python3.12" / "site-packages",
        here.parent.parent.parent / ".venv" / "lib" / "python3.12" / "site-packages",
    ]
    for site_packages in candidates:
        if site_packages.exists() and str(site_packages) not in sys.path:
            sys.path.insert(0, str(site_packages))


ensure_optional_site_packages()

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    roc_auc_score,
)


SEED = 42
RNG = np.random.default_rng(SEED)
N_BOOTSTRAP = int(os.environ.get("ARA_BOOTSTRAP_REPS", "300"))
CALIBRATION_BINS = 10
METRIC_DIRECTIONS = {
    "accuracy_at_0p5": "higher",
    "auroc": "higher",
    "auprc": "higher",
    "brier": "lower",
    "ece": "lower",
}


def to_native(value: Any) -> Any:
    if isinstance(value, (np.floating,)):
        val = float(value)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_native(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_native(v) for v in value]
    if isinstance(value, pd.DataFrame):
        return [to_native(rec) for rec in value.to_dict(orient="records")]
    if isinstance(value, pd.Series):
        return {str(k): to_native(v) for k, v in value.to_dict().items()}
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(to_native(obj), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def find_artifact_dir() -> Path:
    task_dir = Path(__file__).resolve().parent
    required = [
        "prediction_table.csv",
        "metric_summary.csv",
        "split_manifest.csv",
        "canonical_excluded_metrics.csv",
    ]
    if all((task_dir / name).exists() for name in required):
        return task_dir
    sibling_task_01 = task_dir.parent / task_dir.name.replace("_task_02", "_task_01")
    if all((sibling_task_01 / name).exists() for name in required):
        return sibling_task_01
    for candidate in [task_dir, task_dir.parent]:
        for child in candidate.glob("**/prediction_table.csv"):
            if (child.parent / "metric_summary.csv").exists() and (child.parent / "split_manifest.csv").exists():
                return child.parent
    raise FileNotFoundError("Could not locate required task_01 artifacts.")


def read_csv_checked(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    safe_print(f"Loaded {path.name}: shape={df.shape}")
    safe_print(f"Columns for {path.name}: {list(df.columns)}")
    return df


def required_columns(df: pd.DataFrame, columns: list[str], name: str) -> None:
    missing = [col for col in columns if col not in df.columns]
    if missing:
        raise KeyError(f"{name} missing required columns: {missing}")


def sorted_metric_columns(df: pd.DataFrame) -> list[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")

    def key_fn(col: str) -> tuple[int, str]:
        for idx, prefix in enumerate(prefixes):
            if col.startswith(prefix):
                suffix = col[len(prefix) :]
                try:
                    return (idx, f"{float(suffix):012.6f}")
                except Exception:
                    return (idx, suffix)
        return (len(prefixes), col)

    base = [c for c in df.columns if c in METRIC_DIRECTIONS]
    dynamic = [c for c in df.columns if any(c.startswith(prefix) for prefix in prefixes)]
    return sorted(set(base + dynamic), key=key_fn)


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = CALIBRATION_BINS) -> float:
    if len(y_true) == 0:
        return float("nan")
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    bin_ids = np.clip(np.digitize(y_prob, bins[1:-1], right=False), 0, n_bins - 1)
    ece = 0.0
    for idx in range(n_bins):
        mask = bin_ids == idx
        if not np.any(mask):
            continue
        weight = float(np.mean(mask))
        ece += weight * abs(float(np.mean(y_prob[mask])) - float(np.mean(y_true[mask])))
    return ece


def reliability_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = CALIBRATION_BINS) -> list[dict[str, Any]]:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    bin_ids = np.clip(np.digitize(y_prob, bins[1:-1], right=False), 0, n_bins - 1)
    rows: list[dict[str, Any]] = []
    for idx in range(n_bins):
        mask = bin_ids == idx
        count = int(mask.sum())
        if count == 0:
            rows.append(
                {
                    "bin_index": idx,
                    "bin_left": float(bins[idx]),
                    "bin_right": float(bins[idx + 1]),
                    "count": 0,
                    "mean_prediction": None,
                    "mean_label": None,
                    "abs_gap": None,
                }
            )
            continue
        mean_pred = float(np.mean(y_prob[mask]))
        mean_label = float(np.mean(y_true[mask]))
        rows.append(
            {
                "bin_index": idx,
                "bin_left": float(bins[idx]),
                "bin_right": float(bins[idx + 1]),
                "count": count,
                "mean_prediction": mean_pred,
                "mean_label": mean_label,
                "abs_gap": abs(mean_pred - mean_label),
            }
        )
    return rows


def safe_metric(metric_fn: Callable[..., float], *args: Any) -> float:
    try:
        return float(metric_fn(*args))
    except Exception:
        return float("nan")


def compute_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> dict[str, float]:
    y_hat = (y_prob >= 0.5).astype(int)
    return {
        "n": int(len(y_true)),
        "positive_rate": float(np.mean(y_true)) if len(y_true) else float("nan"),
        "mean_predicted_probability": float(np.mean(y_prob)) if len(y_prob) else float("nan"),
        "accuracy_at_0p5": safe_metric(accuracy_score, y_true, y_hat),
        "auroc": safe_metric(roc_auc_score, y_true, y_prob),
        "auprc": safe_metric(average_precision_score, y_true, y_prob),
        "brier": safe_metric(brier_score_loss, y_true, y_prob),
        "ece": expected_calibration_error(y_true, y_prob, n_bins=CALIBRATION_BINS),
    }


def bootstrap_group_metric(
    df: pd.DataFrame, metric_names: list[str], n_bootstrap: int = N_BOOTSTRAP, seed: int = SEED
) -> dict[str, dict[str, float]]:
    groups = sorted(df["group_id"].astype(str).unique().tolist())
    grouped = {g: grp.copy() for g, grp in df.groupby("group_id", sort=False)}
    estimates = {metric: [] for metric in metric_names}
    rng = np.random.default_rng(seed)
    for _ in range(n_bootstrap):
        sampled_groups = rng.choice(groups, size=len(groups), replace=True)
        parts = [grouped[g] for g in sampled_groups]
        sample_df = pd.concat(parts, ignore_index=True)
        metrics = compute_metrics(
            sample_df["true_flip_label"].to_numpy(dtype=int),
            sample_df["predicted_probability"].to_numpy(dtype=float),
        )
        for metric in metric_names:
            estimates[metric].append(metrics.get(metric, float("nan")))
    output: dict[str, dict[str, float]] = {}
    for metric, values in estimates.items():
        arr = np.asarray(values, dtype=float)
        arr = arr[np.isfinite(arr)]
        if len(arr) == 0:
            output[metric] = {"ci_low": float("nan"), "ci_high": float("nan"), "bootstrap_std": float("nan")}
            continue
        output[metric] = {
            "ci_low": float(np.quantile(arr, 0.025)),
            "ci_high": float(np.quantile(arr, 0.975)),
            "bootstrap_std": float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
        }
    return output


def paired_group_bootstrap_delta(
    model_a: pd.DataFrame,
    model_b: pd.DataFrame,
    metric_names: list[str],
    n_bootstrap: int = N_BOOTSTRAP,
    seed: int = SEED,
) -> dict[str, dict[str, float]]:
    merged = model_a.merge(
        model_b,
        on=["fold", "split", "group_id", "paper_id", "perturbation_id", "perturbation_family", "canonical_replay", "true_flip_label"],
        suffixes=("_a", "_b"),
        how="inner",
    )
    groups = sorted(merged["group_id"].astype(str).unique().tolist())
    grouped = {g: grp.copy() for g, grp in merged.groupby("group_id", sort=False)}
    rng = np.random.default_rng(seed)
    deltas = {metric: [] for metric in metric_names}
    for _ in range(n_bootstrap):
        sampled_groups = rng.choice(groups, size=len(groups), replace=True)
        sample = pd.concat([grouped[g] for g in sampled_groups], ignore_index=True)
        y_true = sample["true_flip_label"].to_numpy(dtype=int)
        metrics_a = compute_metrics(y_true, sample["predicted_probability_a"].to_numpy(dtype=float))
        metrics_b = compute_metrics(y_true, sample["predicted_probability_b"].to_numpy(dtype=float))
        for metric in metric_names:
            deltas[metric].append(metrics_a.get(metric, float("nan")) - metrics_b.get(metric, float("nan")))
    results: dict[str, dict[str, float]] = {}
    for metric, values in deltas.items():
        arr = np.asarray(values, dtype=float)
        arr = arr[np.isfinite(arr)]
        if len(arr) == 0:
            results[metric] = {
                "delta_mean": float("nan"),
                "ci_low": float("nan"),
                "ci_high": float("nan"),
                "p_two_sided": float("nan"),
            }
            continue
        prob_le_zero = float(np.mean(arr <= 0.0))
        prob_ge_zero = float(np.mean(arr >= 0.0))
        p_two_sided = min(1.0, 2.0 * min(prob_le_zero, prob_ge_zero))
        results[metric] = {
            "delta_mean": float(np.mean(arr)),
            "ci_low": float(np.quantile(arr, 0.025)),
            "ci_high": float(np.quantile(arr, 0.975)),
            "p_two_sided": p_two_sided,
        }
    return results


def fold_summary(df: pd.DataFrame, metric_names: list[str]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for fold, fold_df in sorted(df.groupby("fold"), key=lambda item: item[0]):
        metrics = compute_metrics(
            fold_df["true_flip_label"].to_numpy(dtype=int),
            fold_df["predicted_probability"].to_numpy(dtype=float),
        )
        row = {"fold": int(fold)}
        for metric in metric_names:
            row[metric] = metrics.get(metric, float("nan"))
        rows.append(row)
    return pd.DataFrame(rows)


def cross_fold_calibration(model_df: pd.DataFrame, method: str) -> np.ndarray:
    calibrated = np.full(len(model_df), np.nan, dtype=float)
    fold_values = sorted(model_df["fold"].dropna().unique().tolist())
    for fold in fold_values:
        train_mask = model_df["fold"] != fold
        test_mask = model_df["fold"] == fold
        train_df = model_df.loc[train_mask]
        test_df = model_df.loc[test_mask]
        x_train = train_df["predicted_probability"].to_numpy(dtype=float).reshape(-1, 1)
        y_train = train_df["true_flip_label"].to_numpy(dtype=int)
        x_test = test_df["predicted_probability"].to_numpy(dtype=float)
        if len(np.unique(y_train)) < 2:
            calibrated[test_mask.to_numpy()] = np.clip(x_test, 0.0, 1.0)
            continue
        if method == "platt":
            calibrator = LogisticRegression(solver="lbfgs", max_iter=1000, random_state=SEED)
            calibrator.fit(x_train, y_train)
            calibrated[test_mask.to_numpy()] = calibrator.predict_proba(x_test.reshape(-1, 1))[:, 1]
        elif method == "isotonic":
            calibrator = IsotonicRegression(out_of_bounds="clip")
            calibrator.fit(train_df["predicted_probability"].to_numpy(dtype=float), y_train)
            calibrated[test_mask.to_numpy()] = calibrator.predict(x_test)
        else:
            raise ValueError(f"Unknown calibration method: {method}")
    return np.clip(calibrated, 0.0, 1.0)


def choose_best_calibration(df: pd.DataFrame, scope_name: str) -> dict[str, Any]:
    methods = {"none": df["predicted_probability"].to_numpy(dtype=float)}
    for name in ("platt", "isotonic"):
        try:
            methods[name] = cross_fold_calibration(df, name)
        except Exception as exc:
            safe_print(f"Calibration method {name} failed for {scope_name}: {exc}")
    rows: list[dict[str, Any]] = []
    for method_name, probs in methods.items():
        metrics = compute_metrics(df["true_flip_label"].to_numpy(dtype=int), probs)
        metrics["method"] = method_name
        rows.append(metrics)
    table = pd.DataFrame(rows).sort_values(["brier", "ece", "auprc"], ascending=[True, True, False]).reset_index(drop=True)
    best = table.iloc[0].to_dict()
    return {
        "table": table,
        "best_method": str(best["method"]),
        "best_metrics": {k: best[k] for k in table.columns if k != "method"},
        "probs": methods[str(best["method"])],
    }


def fmt_ci(mean: float, low: float, high: float) -> str:
    if not all(np.isfinite([mean, low, high])):
        return "NA"
    return f"{mean:.4f} [{low:.4f}, {high:.4f}]"


def short_label(model: str) -> str:
    mapping = {
        "original_boundary_logistic": "Boundary",
        "margin_only_logistic": "Margin",
        "family_plus_margin_logistic": "Family+Margin",
        "family_template_rate": "Family",
    }
    return mapping.get(model, model)


def write_svg(path: Path, width: int, height: int, body: str) -> None:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>
{body}
</svg>
"""
    path.write_text(svg, encoding="utf-8")


def line_chart_svg(
    path: Path,
    series: list[dict[str, Any]],
    title: str,
    x_label: str,
    y_label: str,
    x_range: tuple[float, float],
    y_range: tuple[float, float],
) -> None:
    width, height = 900, 620
    left, right, top, bottom = 90, 40, 60, 80
    plot_w = width - left - right
    plot_h = height - top - bottom

    def x_map(x: float) -> float:
        x0, x1 = x_range
        return left + (x - x0) / max(x1 - x0, 1e-12) * plot_w

    def y_map(y: float) -> float:
        y0, y1 = y_range
        return top + (1.0 - (y - y0) / max(y1 - y0, 1e-12)) * plot_h

    colors = ["#0b6e4f", "#c2410c", "#1d4ed8", "#7c3aed", "#be123c"]
    parts = [
        f'<text x="{width / 2:.1f}" y="32" text-anchor="middle" font-size="22" font-family="Arial">{title}</text>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#111" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#111" stroke-width="1.5"/>',
        f'<text x="{width / 2:.1f}" y="{height - 22}" text-anchor="middle" font-size="16" font-family="Arial">{x_label}</text>',
        f'<text x="24" y="{height / 2:.1f}" transform="rotate(-90 24 {height / 2:.1f})" text-anchor="middle" font-size="16" font-family="Arial">{y_label}</text>',
    ]
    for idx in range(6):
        xv = x_range[0] + idx * (x_range[1] - x_range[0]) / 5.0
        x = x_map(xv)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" stroke="#ddd" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{top + plot_h + 24}" text-anchor="middle" font-size="12" font-family="Arial">{xv:.2f}</text>')
    for idx in range(6):
        yv = y_range[0] + idx * (y_range[1] - y_range[0]) / 5.0
        y = y_map(yv)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#ddd" stroke-width="1"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" font-size="12" font-family="Arial">{yv:.2f}</text>')
    for idx, item in enumerate(series):
        pts = " ".join(f"{x_map(float(x)):.1f},{y_map(float(y)):.1f}" for x, y in item["points"])
        color = item.get("color", colors[idx % len(colors)])
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{pts}"/>')
        if item.get("dots", True):
            for x_val, y_val in item["points"]:
                parts.append(f'<circle cx="{x_map(float(x_val)):.1f}" cy="{y_map(float(y_val)):.1f}" r="3.5" fill="{color}"/>')
        legend_y = top + idx * 24
        parts.append(f'<line x1="{width - 180}" y1="{legend_y}" x2="{width - 150}" y2="{legend_y}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{width - 142}" y="{legend_y + 4}" font-size="14" font-family="Arial">{item["label"]}</text>')
    write_svg(path, width, height, "\n".join(parts))


def forest_svg(path: Path, rows: list[dict[str, Any]], title: str) -> None:
    width = 980
    row_h = 42
    top = 80
    bottom = 50
    height = top + bottom + row_h * max(len(rows), 1)
    left = 280
    right = 60
    plot_w = width - left - right
    values = [r["ci_low"] for r in rows if np.isfinite(r["ci_low"])] + [r["ci_high"] for r in rows if np.isfinite(r["ci_high"])]
    xmin = min(values) if values else -0.1
    xmax = max(values) if values else 0.1
    span = max(xmax - xmin, 1e-6)
    xmin -= 0.08 * span
    xmax += 0.08 * span

    def x_map(x: float) -> float:
        return left + (x - xmin) / max(xmax - xmin, 1e-12) * plot_w

    parts = [
        f'<text x="{width / 2:.1f}" y="34" text-anchor="middle" font-size="22" font-family="Arial">{title}</text>',
        f'<line x1="{x_map(0.0):.1f}" y1="{top - 18}" x2="{x_map(0.0):.1f}" y2="{height - bottom + 10}" stroke="#888" stroke-dasharray="4,4" stroke-width="1.5"/>',
    ]
    for idx in range(6):
        xv = xmin + idx * (xmax - xmin) / 5.0
        x = x_map(xv)
        parts.append(f'<line x1="{x:.1f}" y1="{top - 12}" x2="{x:.1f}" y2="{height - bottom}" stroke="#eee" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{height - 18}" text-anchor="middle" font-size="12" font-family="Arial">{xv:.3f}</text>')
    for idx, row in enumerate(rows):
        y = top + idx * row_h
        parts.append(f'<text x="16" y="{y + 5}" font-size="14" font-family="Arial">{row["label"]}</text>')
        low = row["ci_low"]
        high = row["ci_high"]
        mean = row["delta_mean"]
        color = "#0b6e4f" if row.get("supports_boundary", False) else "#c2410c"
        if np.isfinite(low) and np.isfinite(high):
            parts.append(f'<line x1="{x_map(low):.1f}" y1="{y}" x2="{x_map(high):.1f}" y2="{y}" stroke="{color}" stroke-width="3"/>')
        if np.isfinite(mean):
            parts.append(f'<circle cx="{x_map(mean):.1f}" cy="{y}" r="5" fill="{color}"/>')
        parts.append(f'<text x="{width - 8}" y="{y + 5}" text-anchor="end" font-size="12" font-family="Arial">{row["display"]}</text>')
    write_svg(path, width, height, "\n".join(parts))


def reliability_svg(path: Path, reliability_rows: dict[str, list[dict[str, Any]]], title: str) -> None:
    width, height = 900, 620
    left, right, top, bottom = 90, 40, 60, 80
    plot_w = width - left - right
    plot_h = height - top - bottom
    colors = ["#0b6e4f", "#c2410c", "#1d4ed8", "#7c3aed"]

    def x_map(x: float) -> float:
        return left + x * plot_w

    def y_map(y: float) -> float:
        return top + (1.0 - y) * plot_h

    parts = [
        f'<text x="{width / 2:.1f}" y="32" text-anchor="middle" font-size="22" font-family="Arial">{title}</text>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#111" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#111" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top}" stroke="#999" stroke-dasharray="5,5" stroke-width="1.5"/>',
        f'<text x="{width / 2:.1f}" y="{height - 22}" text-anchor="middle" font-size="16" font-family="Arial">Mean predicted probability</text>',
        f'<text x="24" y="{height / 2:.1f}" transform="rotate(-90 24 {height / 2:.1f})" text-anchor="middle" font-size="16" font-family="Arial">Observed frequency</text>',
    ]
    for idx in range(6):
        tick = idx / 5.0
        x = x_map(tick)
        y = y_map(tick)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" stroke="#eee" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{top + plot_h + 24}" text-anchor="middle" font-size="12" font-family="Arial">{tick:.1f}</text>')
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#eee" stroke-width="1"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" font-size="12" font-family="Arial">{tick:.1f}</text>')
    for idx, (label, rows) in enumerate(reliability_rows.items()):
        pts = [(r["mean_prediction"], r["mean_label"]) for r in rows if r["count"] > 0 and r["mean_prediction"] is not None and r["mean_label"] is not None]
        if not pts:
            continue
        color = colors[idx % len(colors)]
        poly = " ".join(f"{x_map(float(x)):.1f},{y_map(float(y)):.1f}" for x, y in pts)
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{poly}"/>')
        for x_val, y_val in pts:
            parts.append(f'<circle cx="{x_map(float(x_val)):.1f}" cy="{y_map(float(y_val)):.1f}" r="4" fill="{color}"/>')
        legend_y = top + idx * 24
        parts.append(f'<line x1="{width - 220}" y1="{legend_y}" x2="{width - 190}" y2="{legend_y}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{width - 182}" y="{legend_y + 4}" font-size="14" font-family="Arial">{label}</text>')
    write_svg(path, width, height, "\n".join(parts))


def compute_curves(df: pd.DataFrame) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    y_true = df["true_flip_label"].to_numpy(dtype=int)
    y_prob = df["predicted_probability"].to_numpy(dtype=float)
    order = np.argsort(-y_prob, kind="mergesort")
    y_true = y_true[order]
    y_prob = y_prob[order]
    tp = np.cumsum(y_true)
    fp = np.cumsum(1 - y_true)
    positives = max(int(np.sum(y_true)), 1)
    negatives = max(len(y_true) - int(np.sum(y_true)), 1)
    tpr = tp / positives
    fpr = fp / negatives
    precision = tp / np.maximum(tp + fp, 1)
    recall = tpr
    roc_points = [(0.0, 0.0)] + list(zip(fpr.tolist(), tpr.tolist())) + [(1.0, 1.0)]
    pr_points = list(zip(recall.tolist(), precision.tolist()))
    return roc_points, pr_points


def maybe_research_seed(
    comparison_df: pd.DataFrame, family_df: pd.DataFrame, boundary_model: str, simpler_model: str
) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    subset = comparison_df[
        (comparison_df["model_a"] == boundary_model)
        & (comparison_df["model_b"] == simpler_model)
        & (comparison_df["condition"] == "canonical_excluded")
    ]
    if not subset.empty:
        auroc = subset[subset["metric"] == "auroc"]
        ece = subset[subset["metric"] == "ece"]
        if not auroc.empty and not ece.empty:
            auroc_gain = float(auroc.iloc[0]["delta_mean"])
            ece_gap = float(ece.iloc[0]["delta_mean"])
            if auroc_gain > 0.02 and ece_gap > 0.01:
                seeds.append(
                    {
                        "title": "Ranking gain may trade off with calibration against the simpler margin baseline",
                        "summary": "The boundary model improves discrimination over the margin-only baseline but appears less calibrated on the canonical-excluded set, suggesting a possible decision-theoretic trade-off worth isolating in future work.",
                        "seed_type": "negative_result",
                        "trigger": {
                            "auroc_delta_boundary_minus_margin": auroc_gain,
                            "ece_delta_boundary_minus_margin": ece_gap,
                        },
                        "follow_up_questions": [
                            "Does this trade-off persist within specific perturbation families or margin ranges?",
                            "Can cross-fit calibration recover calibration without erasing the ranking advantage?",
                            "Are boundary-specific features learning spurious confidence cues?"
                        ],
                        "tags": ["calibration", "ranking-vs-confidence", "boundary-model"],
                        "confidence": "medium",
                        "evidence_paths": [
                            "paired_comparison_summary.csv",
                            "calibration_summary.csv",
                            "family_level_metrics.csv",
                            "reliability_diagram.svg",
                        ],
                    }
                )
    if not family_df.empty:
        grouped = family_df.groupby("perturbation_family")
        reversals = []
        for family, frame in grouped:
            piv = frame.pivot_table(index="perturbation_family", columns="model", values="auroc")
            if boundary_model in piv.columns and simpler_model in piv.columns:
                if float(piv.iloc[0][boundary_model]) + 1e-12 < float(piv.iloc[0][simpler_model]):
                    reversals.append(family)
        if len(reversals) >= 2:
            seeds.append(
                {
                    "title": "Boundary advantage reverses in multiple perturbation families",
                    "summary": "The overall boundary-model benefit does not appear uniform across perturbation families; at least two families favor the simpler margin baseline on AUROC.",
                    "seed_type": "subgroup_reversal",
                    "trigger": {"families": reversals},
                    "follow_up_questions": [
                        "Which family attributes predict when boundary-specific modeling fails?",
                        "Would a mixture-of-experts or family-conditional calibration strategy reduce these reversals?"
                    ],
                    "tags": ["heterogeneity", "subgroup-reversal", "perturbation-family"],
                    "confidence": "medium",
                    "evidence_paths": ["family_level_metrics.csv", "results.json"],
                }
            )
    return seeds


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    artifact_dir = find_artifact_dir()
    safe_print(f"Task directory: {task_dir}")
    safe_print(f"Artifact directory: {artifact_dir}")

    prediction_df = read_csv_checked(artifact_dir / "prediction_table.csv")
    metric_summary_df = read_csv_checked(artifact_dir / "metric_summary.csv")
    split_manifest_df = read_csv_checked(artifact_dir / "split_manifest.csv")
    canonical_excluded_df = read_csv_checked(artifact_dir / "canonical_excluded_metrics.csv")

    required_columns(
        prediction_df,
        [
            "fold",
            "split",
            "model",
            "group_id",
            "paper_id",
            "perturbation_id",
            "perturbation_family",
            "canonical_replay",
            "true_flip_label",
            "predicted_probability",
        ],
        "prediction_table.csv",
    )
    required_columns(metric_summary_df, ["model", "condition"], "metric_summary.csv")
    required_columns(split_manifest_df, ["fold", "group_id", "split"], "split_manifest.csv")
    required_columns(canonical_excluded_df, ["model", "condition"], "canonical_excluded_metrics.csv")

    available_metric_columns = sorted_metric_columns(metric_summary_df)
    safe_print(f"Metric columns discovered: {available_metric_columns}")

    prediction_df = prediction_df.copy()
    prediction_df["group_id"] = prediction_df["group_id"].astype(str)
    prediction_df["model"] = prediction_df["model"].astype(str)
    prediction_df["split"] = prediction_df["split"].astype(str)
    prediction_df["condition"] = np.where(prediction_df["canonical_replay"].astype(int) == 1, "canonical_only", "canonical_excluded")

    test_df = prediction_df[prediction_df["split"] == "test"].copy()
    if test_df.empty:
        raise ValueError("No test rows found in prediction table.")
    models = sorted(test_df["model"].unique().tolist())
    safe_print(f"Models discovered: {models}")
    safe_print(f"Bootstrap replicates: {N_BOOTSTRAP}")

    boundary_model = "original_boundary_logistic" if "original_boundary_logistic" in models else models[0]
    baseline_candidates = [m for m in ["margin_only_logistic", "family_plus_margin_logistic", "family_template_rate"] if m in models]
    metric_names = [m for m in ["accuracy_at_0p5", "auroc", "auprc", "brier", "ece"] if m in available_metric_columns or m in METRIC_DIRECTIONS]

    conditions = {
        "overall": test_df,
        "canonical_excluded": test_df[test_df["canonical_replay"].astype(int) == 0].copy(),
    }

    summary_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    calibration_rows: list[dict[str, Any]] = []
    calibration_details: dict[str, Any] = {}
    comparison_rows: list[dict[str, Any]] = []
    family_rows: list[dict[str, Any]] = []
    reliability_payload: dict[str, list[dict[str, Any]]] = {}
    curve_payload_roc: list[dict[str, Any]] = []
    curve_payload_pr: list[dict[str, Any]] = []

    for model in models:
        safe_print(f"Summarizing model: {model}")
        model_all = test_df[test_df["model"] == model].copy()
        family_metric_rows: list[dict[str, Any]] = []
        for family, family_df in model_all[model_all["canonical_replay"].astype(int) == 0].groupby("perturbation_family", dropna=False):
            metrics = compute_metrics(
                family_df["true_flip_label"].to_numpy(dtype=int),
                family_df["predicted_probability"].to_numpy(dtype=float),
            )
            metrics.update({"model": model, "perturbation_family": str(family)})
            family_metric_rows.append(metrics)
        family_rows.extend(family_metric_rows)

        for condition_name, condition_df in conditions.items():
            safe_print(f"  Condition: {condition_name}")
            model_df = condition_df[condition_df["model"] == model].copy()
            if model_df.empty:
                continue
            metrics = compute_metrics(
                model_df["true_flip_label"].to_numpy(dtype=int),
                model_df["predicted_probability"].to_numpy(dtype=float),
            )
            cis = bootstrap_group_metric(model_df, metric_names, n_bootstrap=N_BOOTSTRAP, seed=SEED)
            fold_df = fold_summary(model_df, metric_names)
            for _, row in fold_df.iterrows():
                out = {"model": model, "condition": condition_name}
                out.update({k: row[k] for k in row.index})
                fold_rows.append(out)
            row = {"model": model, "condition": condition_name, "n_groups": int(model_df["group_id"].nunique())}
            row.update(metrics)
            for metric in metric_names:
                row[f"{metric}_ci_low"] = cis[metric]["ci_low"]
                row[f"{metric}_ci_high"] = cis[metric]["ci_high"]
                row[f"{metric}_bootstrap_std"] = cis[metric]["bootstrap_std"]
                row[f"{metric}_summary"] = fmt_ci(metrics[metric], cis[metric]["ci_low"], cis[metric]["ci_high"])
            summary_rows.append(row)

            if condition_name == "canonical_excluded":
                roc_points, pr_points = compute_curves(model_df)
                curve_payload_roc.append({"label": short_label(model), "points": roc_points})
                curve_payload_pr.append({"label": short_label(model), "points": pr_points})

                calibration = choose_best_calibration(model_df, f"{model}/{condition_name}")
                calib_table = calibration["table"].copy()
                calib_table.insert(0, "model", model)
                calib_table.insert(1, "condition", condition_name)
                calibration_rows.extend(calib_table.to_dict(orient="records"))
                calibration_details[model] = {
                    "condition": condition_name,
                    "best_method": calibration["best_method"],
                    "best_metrics": calibration["best_metrics"],
                    "pre_metrics": calib_table[calib_table["method"] == "none"].iloc[0].to_dict(),
                }
                if model in {boundary_model, "margin_only_logistic", "family_plus_margin_logistic"}:
                    reliability_payload[f"{short_label(model)} ({calibration['best_method']})"] = reliability_bins(
                        model_df["true_flip_label"].to_numpy(dtype=int),
                        calibration["probs"],
                    )

    family_level_df = pd.DataFrame(family_rows)
    summary_df = pd.DataFrame(summary_rows).sort_values(["condition", "model"]).reset_index(drop=True)
    fold_summary_df = pd.DataFrame(fold_rows).sort_values(["condition", "model", "fold"]).reset_index(drop=True)
    calibration_df = pd.DataFrame(calibration_rows).sort_values(["condition", "model", "brier", "ece"]).reset_index(drop=True)

    for baseline in baseline_candidates:
        safe_print(f"Running paired bootstrap: {boundary_model} vs {baseline}")
        for condition_name, condition_df in conditions.items():
            model_a = condition_df[condition_df["model"] == boundary_model].copy()
            model_b = condition_df[condition_df["model"] == baseline].copy()
            if model_a.empty or model_b.empty:
                continue
            deltas = paired_group_bootstrap_delta(model_a, model_b, metric_names, n_bootstrap=N_BOOTSTRAP, seed=SEED)
            for metric, stats in deltas.items():
                direction = METRIC_DIRECTIONS.get(metric, "higher")
                supports_boundary = (
                    stats["ci_low"] > 0 if direction == "higher" else stats["ci_high"] < 0
                )
                comparison_rows.append(
                    {
                        "condition": condition_name,
                        "model_a": boundary_model,
                        "model_b": baseline,
                        "metric": metric,
                        "delta_mean": stats["delta_mean"],
                        "ci_low": stats["ci_low"],
                        "ci_high": stats["ci_high"],
                        "p_two_sided": stats["p_two_sided"],
                        "direction": direction,
                        "supports_boundary": bool(supports_boundary),
                    }
                )

    comparison_df = pd.DataFrame(comparison_rows).sort_values(["condition", "model_b", "metric"]).reset_index(drop=True)

    forest_rows = []
    if not comparison_df.empty:
        focus_metrics = ["auroc", "auprc", "brier", "ece"]
        focus = comparison_df[(comparison_df["condition"] == "canonical_excluded") & (comparison_df["metric"].isin(focus_metrics))].copy()
        for _, row in focus.iterrows():
            forest_rows.append(
                {
                    "label": f"{short_label(row['model_a'])} - {short_label(row['model_b'])}: {row['metric']}",
                    "delta_mean": float(row["delta_mean"]),
                    "ci_low": float(row["ci_low"]),
                    "ci_high": float(row["ci_high"]),
                    "display": f"{row['delta_mean']:.4f} [{row['ci_low']:.4f}, {row['ci_high']:.4f}]",
                    "supports_boundary": bool(row["supports_boundary"]),
                }
            )

    summary_df.to_csv(task_dir / "final_summary_table.csv", index=False)
    fold_summary_df.to_csv(task_dir / "fold_level_metrics.csv", index=False)
    calibration_df.to_csv(task_dir / "calibration_summary.csv", index=False)
    comparison_df.to_csv(task_dir / "paired_comparison_summary.csv", index=False)
    family_level_df.to_csv(task_dir / "family_level_metrics.csv", index=False)

    line_chart_svg(
        task_dir / "roc_comparison.svg",
        curve_payload_roc,
        "ROC Comparison (Canonical-Excluded Test Set)",
        "False positive rate",
        "True positive rate",
        (0.0, 1.0),
        (0.0, 1.0),
    )
    line_chart_svg(
        task_dir / "pr_comparison.svg",
        curve_payload_pr,
        "Precision-Recall Comparison (Canonical-Excluded Test Set)",
        "Recall",
        "Precision",
        (0.0, 1.0),
        (0.0, 1.0),
    )
    reliability_svg(task_dir / "reliability_diagram.svg", reliability_payload, "Cross-Fold Held-Out Reliability")
    forest_svg(task_dir / "paired_delta_forest.svg", forest_rows, "Boundary vs Baseline Paired Bootstrap Deltas")

    claims: list[dict[str, Any]] = []
    for _, row in comparison_df.iterrows():
        metric = str(row["metric"])
        direction = str(row["direction"])
        if direction == "higher":
            confirmatory = bool(row["ci_low"] > 0)
        else:
            confirmatory = bool(row["ci_high"] < 0)
        claim_text = (
            f"{short_label(row['model_a'])} {'outperforms' if confirmatory else 'does not clearly outperform'} "
            f"{short_label(row['model_b'])} on {metric} for {row['condition']} "
            f"(delta={row['delta_mean']:.4f}, 95% CI [{row['ci_low']:.4f}, {row['ci_high']:.4f}], p≈{row['p_two_sided']:.4f})."
        )
        claims.append(
            {
                "claim_id": f"{row['condition']}_{row['model_b']}_{metric}",
                "status": "confirmatory" if confirmatory else "descriptive",
                "claim": claim_text,
                "condition": row["condition"],
                "metric": metric,
                "model_a": row["model_a"],
                "model_b": row["model_b"],
                "delta_mean": row["delta_mean"],
                "ci_low": row["ci_low"],
                "ci_high": row["ci_high"],
                "p_two_sided": row["p_two_sided"],
            }
        )

    deployment_claim = {
        "status": "descriptive",
        "claim": "Calibration can be interpreted for held-out folds because cross-fold post-hoc calibration was evaluated on unseen folds."
    }
    boundary_calib = calibration_df[(calibration_df["model"] == boundary_model) & (calibration_df["condition"] == "canonical_excluded")]
    if not boundary_calib.empty:
        pre = boundary_calib[boundary_calib["method"] == "none"].iloc[0]
        best = boundary_calib.sort_values(["brier", "ece"]).iloc[0]
        improved = float(best["brier"]) + 1e-12 < float(pre["brier"]) or float(best["ece"]) + 1e-12 < float(pre["ece"])
        calibrated_ok = float(best["ece"]) <= 0.05
        if improved and calibrated_ok and str(best["method"]) != "none":
            deployment_claim = {
                "status": "confirmatory",
                "claim": f"Boundary-model probabilities support a held-out calibrated interpretation after {best['method']} cross-fold calibration (Brier {best['brier']:.4f}, ECE {best['ece']:.4f}).",
            }
        elif calibrated_ok:
            deployment_claim = {
                "status": "descriptive",
                "claim": f"Boundary-model probabilities are reasonably calibrated without additional post-hoc calibration (Brier {pre['brier']:.4f}, ECE {pre['ece']:.4f}).",
            }
        else:
            deployment_claim = {
                "status": "descriptive",
                "claim": "Calibration remains weak after held-out cross-fold post-hoc calibration, so deployment claims should be narrowed to ranking and prioritization utility rather than literal probability interpretation.",
            }
    claims.append({"claim_id": "deployment_scope", **deployment_claim})

    seeds = maybe_research_seed(comparison_df, family_level_df, boundary_model, "margin_only_logistic")
    if seeds:
        if len(seeds) == 1:
            write_json(task_dir / "research_seed.json", seeds[0])
        else:
            write_json(task_dir / "research_seeds.json", seeds)

    results = {
        "task_dir": str(task_dir),
        "artifact_dir": str(artifact_dir),
        "seed": SEED,
        "bootstrap_replicates": N_BOOTSTRAP,
        "models": models,
        "boundary_model": boundary_model,
        "baseline_models": baseline_candidates,
        "metric_columns_discovered": available_metric_columns,
        "outputs": {
            "final_summary_table_csv": "final_summary_table.csv",
            "fold_level_metrics_csv": "fold_level_metrics.csv",
            "paired_comparison_summary_csv": "paired_comparison_summary.csv",
            "calibration_summary_csv": "calibration_summary.csv",
            "family_level_metrics_csv": "family_level_metrics.csv",
            "roc_figure_svg": "roc_comparison.svg",
            "pr_figure_svg": "pr_comparison.svg",
            "paired_delta_forest_svg": "paired_delta_forest.svg",
            "reliability_diagram_svg": "reliability_diagram.svg",
        },
        "summary_table": summary_df,
        "paired_comparisons": comparison_df,
        "calibration": {
            "table": calibration_df,
            "details": calibration_details,
            "deployment_claim": deployment_claim,
        },
        "claims_summary": claims,
    }
    if seeds:
        results["research_seeds"] = seeds
    write_json(task_dir / "claims_summary.json", claims)
    write_json(task_dir / "results.json", results)
    safe_print("Analysis complete. Outputs written to current directory.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "error_type": type(exc).__name__,
            "traceback": traceback.format_exc(),
        }
        safe_print(f"ERROR: {exc}")
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        raise