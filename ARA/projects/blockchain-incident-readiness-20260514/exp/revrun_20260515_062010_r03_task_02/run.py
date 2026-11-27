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
import struct
import sys
import traceback
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def derive_project_root(script_path: Path) -> Path:
    return script_path.resolve().parents[2]


def find_input(root: Path, task_dir: Path, filename: str) -> Path | None:
    direct = task_dir / filename
    if direct.exists():
        return direct
    candidates = sorted(root.rglob(filename))
    if not candidates:
        return None
    return max(candidates, key=lambda p: (p.parent.name.endswith("task_01"), str(p)))


def normalize_bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series.astype(bool)
    mapped = series.astype(str).str.strip().str.lower().map(
        {"true": True, "false": False, "1": True, "0": False, "yes": True, "no": False}
    )
    return mapped.fillna(False).astype(bool)


def infer_artifact_columns(columns: list[str]) -> list[str]:
    artifact_keywords = (
        "replay_cases",
        "core_metrics",
        "verification_markdown",
        "baseline_label",
        "replay_evidence_table",
        "repair_action",
        "readiness_appendix",
        "test_path",
        "fork_block",
        "blocker_detail",
    )
    result = []
    for col in columns:
        if not col.startswith("missing_"):
            continue
        if any(keyword in col for keyword in artifact_keywords):
            result.append(col)
    return sorted(result)


def infer_provenance_columns(columns: list[str]) -> list[str]:
    provenance_keywords = (
        "provenance",
        "normalized_case",
        "repaired_taxonomy",
    )
    result = []
    for col in columns:
        if not col.startswith("missing_"):
            continue
        if any(keyword in col for keyword in provenance_keywords):
            result.append(col)
    return sorted(result)


def label_to_positive(label: Any) -> float:
    if pd.isna(label):
        return np.nan
    text = str(label).strip().lower()
    positive = {"verified", "verified_replay"}
    negative = {
        "failed",
        "no_test",
        "not_implemented_backlog",
        "replay_not_implemented",
        "non_evm_or_harness_out_of_scope",
        "attempted_but_unreplayable",
        "archive_state_failure",
        "post_fork_execution_revert",
    }
    if text in positive:
        return 1.0
    if text in negative:
        return 0.0
    return np.nan


def auc_direction(y_true: np.ndarray, scores: np.ndarray) -> dict[str, Any]:
    if len(np.unique(y_true)) < 2:
        return {
            "metric_defined": False,
            "auc": None,
            "orientation": None,
            "effective_auc": None,
            "n": int(len(y_true)),
            "positives": int(y_true.sum()),
            "negatives": int((1 - y_true).sum()),
            "reason": "single_class_target",
        }
    auc = float(roc_auc_score(y_true, scores))
    flipped = float(roc_auc_score(y_true, -scores))
    if flipped > auc:
        return {
            "metric_defined": True,
            "auc": auc,
            "orientation": "lower_is_better",
            "effective_auc": flipped,
            "n": int(len(y_true)),
            "positives": int(y_true.sum()),
            "negatives": int((1 - y_true).sum()),
        }
    return {
        "metric_defined": True,
        "auc": auc,
        "orientation": "higher_is_better",
        "effective_auc": auc,
        "n": int(len(y_true)),
        "positives": int(y_true.sum()),
        "negatives": int((1 - y_true).sum()),
    }


def mann_whitney_probability(y_true: np.ndarray, scores: np.ndarray) -> float | None:
    pos = scores[y_true == 1]
    neg = scores[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    wins = 0.0
    total = 0
    for p in pos:
        for n in neg:
            total += 1
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    if total == 0:
        return None
    return wins / total


def bootstrap_auc_interval(
    y_true: np.ndarray, scores: np.ndarray, rng: np.random.Generator, n_boot: int = 2000
) -> dict[str, Any]:
    if len(np.unique(y_true)) < 2:
        return {"method": "undefined", "ci": None, "samples": 0}
    values = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_boot = y_true[idx]
        if len(np.unique(y_boot)) < 2:
            continue
        values.append(float(roc_auc_score(y_boot, scores[idx])))
    if not values:
        return {"method": "bootstrap", "ci": None, "samples": 0}
    return {
        "method": "bootstrap",
        "ci": [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))],
        "samples": len(values),
    }


def bootstrap_delta_interval(
    y_true: np.ndarray,
    primary: np.ndarray,
    baseline: np.ndarray,
    rng: np.random.Generator,
    n_boot: int = 2000,
) -> dict[str, Any]:
    if len(np.unique(y_true)) < 2:
        return {"method": "undefined", "ci": None, "samples": 0}
    values = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_boot = y_true[idx]
        if len(np.unique(y_boot)) < 2:
            continue
        try:
            primary_auc = float(roc_auc_score(y_boot, primary[idx]))
            baseline_auc = float(roc_auc_score(y_boot, baseline[idx]))
        except ValueError:
            continue
        values.append(primary_auc - baseline_auc)
    if not values:
        return {"method": "bootstrap", "ci": None, "samples": 0}
    return {
        "method": "bootstrap",
        "ci": [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))],
        "samples": len(values),
    }


def draw_basic_png_bar_chart(path: Path, rows: list[dict[str, Any]], title: str) -> None:
    width = 900
    height = 520
    img = np.full((height, width, 3), 255, dtype=np.uint8)
    left = 80
    right = 40
    top = 70
    bottom = 80
    plot_w = width - left - right
    plot_h = height - top - bottom
    axis_color = np.array([40, 40, 40], dtype=np.uint8)
    grid_color = np.array([225, 225, 225], dtype=np.uint8)
    bar_color = np.array([54, 113, 196], dtype=np.uint8)
    err_color = np.array([190, 70, 60], dtype=np.uint8)

    img[top : top + plot_h, left - 1 : left + 1] = axis_color
    img[top + plot_h - 1 : top + plot_h + 1, left : left + plot_w] = axis_color
    for frac in (0.25, 0.5, 0.75):
        y = top + int(plot_h * (1 - frac))
        img[y : y + 1, left : left + plot_w] = grid_color

    valid_rows = [r for r in rows if r.get("effective_auc") is not None]
    if valid_rows:
        bar_space = plot_w / max(len(valid_rows), 1)
        for i, row in enumerate(valid_rows):
            value = float(row["effective_auc"])
            x0 = int(left + i * bar_space + 0.2 * bar_space)
            x1 = int(left + (i + 1) * bar_space - 0.2 * bar_space)
            y1 = top + plot_h
            y0 = top + int(plot_h * (1 - max(0.0, min(1.0, value))))
            img[y0:y1, x0:x1] = bar_color
            ci = row.get("auc_ci")
            if isinstance(ci, list) and len(ci) == 2:
                low = top + int(plot_h * (1 - max(0.0, min(1.0, float(ci[0])))))
                high = top + int(plot_h * (1 - max(0.0, min(1.0, float(ci[1])))))
                xm = (x0 + x1) // 2
                img[min(low, high) : max(low, high) + 1, xm - 1 : xm + 1] = err_color
                img[low - 1 : low + 1, xm - 8 : xm + 8] = err_color
                img[high - 1 : high + 1, xm - 8 : xm + 8] = err_color
            label_band_top = top + plot_h + 12
            label_band_bottom = min(height, label_band_top + 18)
            img[label_band_top:label_band_bottom, x0:x1] = np.array(
                [(i * 70) % 255, (110 + i * 45) % 255, (180 + i * 20) % 255], dtype=np.uint8
            )

    write_png(path, img)


def write_png(path: Path, rgb: np.ndarray) -> None:
    height, width, channels = rgb.shape
    if channels != 3:
        raise ValueError("Expected RGB image.")
    raw = b"".join(b"\x00" + rgb[row].tobytes() for row in range(height))
    compressor = zlib.compress(raw, level=9)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = [
        b"\x89PNG\r\n\x1a\n",
        chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)),
        chunk(b"IDAT", compressor),
        chunk(b"IEND", b""),
    ]
    path.write_bytes(b"".join(png))


def clean_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): clean_for_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_for_json(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if math.isnan(float(value)):
            return None
        return float(value)
    if pd.isna(value):
        return None
    return value


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    root = derive_project_root(script_path)
    rng = np.random.default_rng(42)

    safe_print("Project root:", root)
    input_names = [
        "case_provenance_audit.csv",
        "final_comparison_table.csv",
        "robustness_summary.csv",
        "counterfactual_threshold_coverage_summary.csv",
    ]
    inputs = {name: find_input(root, task_dir, name) for name in input_names}
    for name, path in inputs.items():
        safe_print(f"{name}: {path if path else 'missing'}")

    if not inputs["case_provenance_audit.csv"]:
        raise FileNotFoundError("Required input case_provenance_audit.csv was not found.")

    df = pd.read_csv(inputs["case_provenance_audit.csv"])
    safe_print("Loaded provenance audit with shape:", df.shape)

    missing_cols = sorted(col for col in df.columns if col.startswith("missing_"))
    artifact_cols = infer_artifact_columns(df.columns.tolist())
    provenance_cols = infer_provenance_columns(df.columns.tolist())
    other_missing_cols = sorted(set(missing_cols) - set(artifact_cols) - set(provenance_cols))

    if not artifact_cols:
        artifact_cols = other_missing_cols[: max(1, len(other_missing_cols) // 2)]
    if not provenance_cols:
        provenance_cols = sorted(set(other_missing_cols) - set(artifact_cols))
    if not provenance_cols and artifact_cols:
        provenance_cols = artifact_cols[-1:]

    for col in missing_cols:
        df[col] = normalize_bool(df[col])

    if "has_join_failure" in df.columns:
        df["has_join_failure"] = normalize_bool(df["has_join_failure"])
    else:
        df["has_join_failure"] = False

    artifact_missing = df[artifact_cols].astype(int).sum(axis=1)
    provenance_missing = df[provenance_cols].astype(int).sum(axis=1)
    artifact_completeness = 1.0 - artifact_missing / max(len(artifact_cols), 1)
    provenance_completeness = 1.0 - provenance_missing / max(len(provenance_cols), 1)
    two_axis_readiness = np.sqrt(np.clip(artifact_completeness, 0, 1) * np.clip(provenance_completeness, 0, 1))
    scalar_readiness = 1.0 - df["missing_component_count"].astype(float) / max(len(missing_cols), 1)
    scalar_readiness = np.clip(scalar_readiness - 0.05 * df["has_join_failure"].astype(int), 0.0, 1.0)

    analysis = pd.DataFrame(
        {
            "stable_case_key": df.get("stable_case_key", pd.Series(np.arange(len(df)))).astype(str),
            "incident_name": df.get("incident_name", pd.Series([""] * len(df))).astype(str),
            "original_label": df.get("original_label"),
            "repaired_label": df.get("repaired_label"),
            "artifact_completeness": artifact_completeness,
            "provenance_completeness": provenance_completeness,
            "two_axis_readiness": two_axis_readiness,
            "scalar_readiness": scalar_readiness,
            "artifact_missing_count": artifact_missing,
            "provenance_missing_count": provenance_missing,
            "missing_component_count": df.get("missing_component_count", pd.Series(np.nan, index=df.index)),
            "has_join_failure": df["has_join_failure"].astype(bool),
        }
    )

    label_columns = {"historical": "original_label", "repaired": "repaired_label"}
    metric_specs = [
        ("scalar_readiness", "Scalar readiness"),
        ("two_axis_readiness", "Two-axis readiness"),
        ("artifact_completeness", "Artifact completeness"),
        ("provenance_completeness", "Provenance completeness"),
    ]

    comparison_rows: list[dict[str, Any]] = []
    uncertainty_summary: dict[str, Any] = {
        "inputs": {k: str(v) if v else None for k, v in inputs.items()},
        "score_components": {
            "artifact_columns": artifact_cols,
            "provenance_columns": provenance_cols,
            "other_missing_columns": other_missing_cols,
        },
        "settings": {},
        "notes": [],
    }
    historical_vs_repaired_rows: list[dict[str, Any]] = []

    for setting, label_col in label_columns.items():
        y = analysis[label_col].map(label_to_positive)
        valid = y.notna()
        subset = analysis.loc[valid].copy()
        y_true = y.loc[valid].astype(int).to_numpy()
        label_counts = subset[label_col].value_counts(dropna=False).to_dict()
        n_pos = int(y_true.sum()) if len(y_true) else 0
        n_neg = int((1 - y_true).sum()) if len(y_true) else 0
        confirmatory = len(np.unique(y_true)) == 2 and valid.sum() >= 12 and min(n_pos, n_neg) >= 3
        setting_uncertainty: dict[str, Any] = {
            "n_cases": int(valid.sum()),
            "label_counts": clean_for_json(label_counts),
            "metrics": {},
            "interpretation": "confirmatory" if confirmatory else "descriptive_only",
        }

        for score_col, score_label in metric_specs:
            scores = subset[score_col].to_numpy(dtype=float)
            auc_info = auc_direction(y_true, scores)
            auc_ci = None
            delta_vs_scalar = None
            rank_sep = mann_whitney_probability(y_true, scores)
            if auc_info["metric_defined"]:
                ci_info = bootstrap_auc_interval(y_true, scores, rng)
                auc_ci = ci_info["ci"]
            else:
                ci_info = {"method": "undefined", "ci": None, "samples": 0}

            row = {
                "setting": setting,
                "target_label_column": label_col,
                "score_name": score_col,
                "score_label": score_label,
                "n_cases": int(len(subset)),
                "n_positive": n_pos,
                "n_negative": n_neg,
                "metric_defined": bool(auc_info["metric_defined"]),
                "orientation": auc_info.get("orientation"),
                "auc_raw": auc_info.get("auc"),
                "auc_effective": auc_info.get("effective_auc"),
                "auc_ci_low": auc_ci[0] if auc_ci else None,
                "auc_ci_high": auc_ci[1] if auc_ci else None,
                "rank_separation_probability": rank_sep,
                "mean_score_positive": float(scores[y_true == 1].mean()) if np.any(y_true == 1) else None,
                "mean_score_negative": float(scores[y_true == 0].mean()) if np.any(y_true == 0) else None,
                "median_score_positive": float(np.median(scores[y_true == 1])) if np.any(y_true == 1) else None,
                "median_score_negative": float(np.median(scores[y_true == 0])) if np.any(y_true == 0) else None,
                "descriptive_only": setting_uncertainty["interpretation"] != "confirmatory",
            }
            comparison_rows.append(row)
            setting_uncertainty["metrics"][score_col] = {
                "auc_effective": auc_info.get("effective_auc"),
                "auc_raw": auc_info.get("auc"),
                "orientation": auc_info.get("orientation"),
                "auc_interval": ci_info,
                "rank_separation_probability": rank_sep,
                "metric_defined": bool(auc_info["metric_defined"]),
            }

        metrics_df = pd.DataFrame([r for r in comparison_rows if r["setting"] == setting])
        metric_lookup = {r["score_name"]: r for r in comparison_rows if r["setting"] == setting}
        if (
            "two_axis_readiness" in metric_lookup
            and "scalar_readiness" in metric_lookup
            and metric_lookup["two_axis_readiness"]["metric_defined"]
            and metric_lookup["scalar_readiness"]["metric_defined"]
        ):
            primary = subset["two_axis_readiness"].to_numpy(dtype=float)
            baseline = subset["scalar_readiness"].to_numpy(dtype=float)
            delta = (
                float(metric_lookup["two_axis_readiness"]["auc_effective"])
                - float(metric_lookup["scalar_readiness"]["auc_effective"])
            )
            delta_ci = bootstrap_delta_interval(y_true, primary, baseline, rng)
            setting_uncertainty["two_axis_vs_scalar_delta_auc"] = {
                "delta_auc": delta,
                "interval": delta_ci,
            }
        else:
            setting_uncertainty["two_axis_vs_scalar_delta_auc"] = {
                "delta_auc": None,
                "interval": {"method": "undefined", "ci": None, "samples": 0},
            }

        uncertainty_summary["settings"][setting] = setting_uncertainty

        for score_col, _score_label in metric_specs:
            row = metric_lookup.get(score_col, {})
            historical_vs_repaired_rows.append(
                {
                    "setting": setting,
                    "score_name": score_col,
                    "auc_effective": row.get("auc_effective"),
                    "rank_separation_probability": row.get("rank_separation_probability"),
                    "mean_score_positive": row.get("mean_score_positive"),
                    "mean_score_negative": row.get("mean_score_negative"),
                    "descriptive_only": row.get("descriptive_only"),
                }
            )

    baseline_results = pd.DataFrame(comparison_rows)
    baseline_results.to_csv(task_dir / "baseline_comparison_results.csv", index=False)

    history_comp = (
        pd.DataFrame(historical_vs_repaired_rows)
        .pivot_table(
            index="score_name",
            columns="setting",
            values=[
                "auc_effective",
                "rank_separation_probability",
                "mean_score_positive",
                "mean_score_negative",
                "descriptive_only",
            ],
            aggfunc="first",
        )
        .reset_index()
    )
    history_comp.columns = [
        "__".join(str(part) for part in col if str(part) != "").strip("_") if isinstance(col, tuple) else str(col)
        for col in history_comp.columns
    ]
    if (
        "auc_effective__historical" in history_comp.columns
        and "auc_effective__repaired" in history_comp.columns
    ):
        history_comp["delta_auc_repaired_minus_historical"] = (
            history_comp["auc_effective__repaired"] - history_comp["auc_effective__historical"]
        )
    history_comp.to_csv(task_dir / "historical_vs_repaired_comparison.csv", index=False)

    figure_rows = []
    for score_name in ["scalar_readiness", "two_axis_readiness", "artifact_completeness", "provenance_completeness"]:
        row = baseline_results[
            (baseline_results["setting"] == "repaired") & (baseline_results["score_name"] == score_name)
        ]
        if row.empty:
            row = baseline_results[
                (baseline_results["setting"] == "historical") & (baseline_results["score_name"] == score_name)
            ]
        if not row.empty:
            r = row.iloc[0].to_dict()
            figure_rows.append(
                {
                    "name": score_name,
                    "effective_auc": r.get("auc_effective"),
                    "auc_ci": [r.get("auc_ci_low"), r.get("auc_ci_high")]
                    if pd.notna(r.get("auc_ci_low")) and pd.notna(r.get("auc_ci_high"))
                    else None,
                }
            )
    draw_basic_png_bar_chart(task_dir / "baseline_effect_figure.png", figure_rows, "Baseline comparison")

    confirmatory_possible = any(
        summary.get("interpretation") == "confirmatory"
        for summary in uncertainty_summary["settings"].values()
    )
    two_axis_advantage = {}
    for setting in label_columns:
        setting_rows = baseline_results[baseline_results["setting"] == setting]
        if setting_rows.empty:
            continue
        best_row = setting_rows.sort_values("auc_effective", ascending=False, na_position="last").iloc[0].to_dict()
        two_axis_row = setting_rows[setting_rows["score_name"] == "two_axis_readiness"]
        scalar_row = setting_rows[setting_rows["score_name"] == "scalar_readiness"]
        artifact_row = setting_rows[setting_rows["score_name"] == "artifact_completeness"]
        provenance_row = setting_rows[setting_rows["score_name"] == "provenance_completeness"]
        advantage = {
            "best_score": best_row.get("score_name"),
            "best_auc_effective": best_row.get("auc_effective"),
            "two_axis_auc_effective": two_axis_row["auc_effective"].iloc[0] if not two_axis_row.empty else None,
            "scalar_auc_effective": scalar_row["auc_effective"].iloc[0] if not scalar_row.empty else None,
            "artifact_auc_effective": artifact_row["auc_effective"].iloc[0] if not artifact_row.empty else None,
            "provenance_auc_effective": provenance_row["auc_effective"].iloc[0] if not provenance_row.empty else None,
            "claim_strength": "confirmatory" if uncertainty_summary["settings"][setting]["interpretation"] == "confirmatory" else "descriptive_only",
        }
        two_axis_advantage[setting] = clean_for_json(advantage)

    uncertainty_summary["notes"].append(
        "Missing downstream task-local comparison CSVs were not found; the analysis was rebuilt from case_provenance_audit.csv and treats the other named inputs as optional."
    )
    if not confirmatory_possible:
        uncertainty_summary["notes"].append(
            "No setting met a comfortable threshold for confirmatory inference; all performance comparisons should be treated as descriptive structure under severe small-sample degeneracy."
        )

    with open(task_dir / "uncertainty_summary.json", "w", encoding="utf-8") as f:
        json.dump(clean_for_json(uncertainty_summary), f, indent=2, sort_keys=True)

    surprising_seeds = []
    repaired = baseline_results[baseline_results["setting"] == "repaired"].copy()
    if not repaired.empty:
        repaired = repaired.set_index("score_name")
        if (
            "two_axis_readiness" in repaired.index
            and "artifact_completeness" in repaired.index
            and pd.notna(repaired.at["two_axis_readiness", "auc_effective"])
            and pd.notna(repaired.at["artifact_completeness", "auc_effective"])
            and repaired.at["two_axis_readiness", "auc_effective"] + 0.10
            < repaired.at["artifact_completeness", "auc_effective"]
        ):
            surprising_seeds.append(
                {
                    "title": "Two-axis score underperforms artifact completeness in repaired setting",
                    "summary": "The combined two-axis formulation appears materially weaker than the simpler artifact completeness baseline on repaired labels, suggesting the provenance axis may add noise rather than signal in this corpus.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "repaired_two_axis_auc": repaired.at["two_axis_readiness", "auc_effective"],
                        "repaired_artifact_auc": repaired.at["artifact_completeness", "auc_effective"],
                    },
                    "follow_up_questions": [
                        "Is provenance completeness mostly measuring documentation hygiene rather than replay readiness?",
                        "Does the provenance axis become useful only after deduplicating contradictory cases?",
                    ],
                    "tags": ["baseline", "negative-result", "readiness", "small-sample"],
                    "confidence": "low_to_moderate",
                    "evidence_paths": [
                        str(task_dir / "baseline_comparison_results.csv"),
                        str(task_dir / "historical_vs_repaired_comparison.csv"),
                    ],
                }
            )

    results = {
        "status": "ok",
        "project_root": str(root),
        "task_dir": str(task_dir),
        "inputs_found": {k: str(v) if v else None for k, v in inputs.items()},
        "n_cases": int(len(analysis)),
        "n_cases_historical_target_defined": int(analysis["original_label"].map(label_to_positive).notna().sum()),
        "n_cases_repaired_target_defined": int(analysis["repaired_label"].map(label_to_positive).notna().sum()),
        "artifact_columns": artifact_cols,
        "provenance_columns": provenance_cols,
        "two_axis_advantage": two_axis_advantage,
        "confirmatory_possible": confirmatory_possible,
        "descriptive_only": not confirmatory_possible,
        "outputs": {
            "baseline_comparison_results_csv": "baseline_comparison_results.csv",
            "uncertainty_summary_json": "uncertainty_summary.json",
            "historical_vs_repaired_comparison_csv": "historical_vs_repaired_comparison.csv",
            "baseline_effect_figure_png": "baseline_effect_figure.png",
        },
    }
    if surprising_seeds:
        seed_path = task_dir / ("research_seed.json" if len(surprising_seeds) == 1 else "research_seeds.json")
        with open(seed_path, "w", encoding="utf-8") as f:
            json.dump(clean_for_json(surprising_seeds[0] if len(surprising_seeds) == 1 else surprising_seeds), f, indent=2)
        results["research_seed_file"] = seed_path.name
        results["research_seeds"] = clean_for_json(surprising_seeds)

    with open(task_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump(clean_for_json(results), f, indent=2, sort_keys=True)

    safe_print("Wrote baseline_comparison_results.csv")
    safe_print("Wrote uncertainty_summary.json")
    safe_print("Wrote historical_vs_repaired_comparison.csv")
    safe_print("Wrote baseline_effect_figure.png")
    safe_print("Wrote results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        Path("results.json").write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print("Analysis failed:", exc, file=sys.stderr)
        raise