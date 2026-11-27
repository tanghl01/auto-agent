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
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import numpy as np
    import pandas as pd
    from sklearn.metrics import average_precision_score, roc_auc_score
except Exception as exc:  # pragma: no cover
    sys.stderr.write(f"Dependency import failed: {exc}\n")
    raise


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_builtin(value: Any) -> Any:
    if isinstance(value, (np.floating,)):
        if np.isnan(value):
            return None
        return float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if pd.isna(value):
        return None
    return value


def bounded_mean(df: pd.DataFrame, columns: Sequence[str]) -> pd.Series:
    if not columns:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return df.loc[:, list(columns)].astype(float).mean(axis=1)


def bool_int(series: pd.Series) -> pd.Series:
    return series.fillna(0).astype(float).clip(0.0, 1.0)


def normalize_score(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.dropna().empty:
        return pd.Series(np.nan, index=series.index, dtype=float)
    max_abs = float(np.nanmax(np.abs(numeric.to_numpy(dtype=float))))
    if max_abs > 1.0:
        return numeric / 100.0
    return numeric.astype(float)


def ordinal_encode(label: str) -> int:
    mapping = {
        "not_implemented_backlog": 0,
        "attempted_but_unreplayable": 1,
        "verified": 2,
    }
    return mapping.get(str(label), -1)


def outcome_family(label: str) -> str:
    if label == "verified":
        return "verified"
    if label == "attempted_but_unreplayable":
        return "attempted"
    return "not_implemented"


def confusion_counts(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, int]:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn}


def safe_div(num: float, den: float) -> float:
    return float(num) / float(den) if den else float("nan")


def mcc_from_counts(tp: int, tn: int, fp: int, fn: int) -> float:
    num = tp * tn - fp * fn
    den = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return safe_div(num, den)


def binary_metrics_from_scores(
    y_true: np.ndarray,
    scores: np.ndarray,
    threshold: float,
) -> Dict[str, Any]:
    y_pred = (scores >= threshold).astype(int)
    counts = confusion_counts(y_true, y_pred)
    tp = counts["tp"]
    tn = counts["tn"]
    fp = counts["fp"]
    fn = counts["fn"]
    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    specificity = safe_div(tn, tn + fp)
    accuracy = safe_div(tp + tn, len(y_true))
    f1 = safe_div(2 * precision * recall, precision + recall) if not (math.isnan(precision) or math.isnan(recall)) else float("nan")
    balanced_accuracy = np.nanmean([recall, specificity])
    metrics = {
        "threshold": float(threshold),
        "predicted_positive_count": int(y_pred.sum()),
        "accuracy": accuracy,
        "balanced_accuracy": balanced_accuracy,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "f1": f1,
        "mcc": mcc_from_counts(tp, tn, fp, fn),
        **counts,
    }
    if len(np.unique(y_true)) >= 2 and np.unique(y_true).size == 2:
        try:
            metrics["auc"] = float(roc_auc_score(y_true, scores))
        except Exception:
            metrics["auc"] = float("nan")
        try:
            metrics["average_precision"] = float(average_precision_score(y_true, scores))
        except Exception:
            metrics["average_precision"] = float("nan")
    else:
        metrics["auc"] = float("nan")
        metrics["average_precision"] = float("nan")
    return metrics


def ordinal_partition_metrics(y_ord: np.ndarray, score: np.ndarray) -> Dict[str, Any]:
    valid = y_ord >= 0
    y_ord = y_ord[valid]
    score = score[valid]
    n = len(y_ord)
    total_pairs = 0
    concordant = 0.0
    discordant = 0.0
    ties = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            if y_ord[i] == y_ord[j]:
                continue
            total_pairs += 1
            label_diff = y_ord[i] - y_ord[j]
            score_diff = score[i] - score[j]
            if score_diff == 0:
                ties += 1.0
            elif label_diff * score_diff > 0:
                concordant += 1.0
            else:
                discordant += 1.0
    pair_acc = safe_div(concordant + 0.5 * ties, total_pairs)
    score_by_class = {cls: float(np.mean(score[y_ord == cls])) for cls in sorted(set(y_ord.tolist()))}
    return {
        "ordinal_pair_accuracy": pair_acc,
        "ordinal_concordant_pairs": concordant,
        "ordinal_discordant_pairs": discordant,
        "ordinal_tied_pairs": ties,
        "ordinal_total_pairs": total_pairs,
        "mean_score_by_ordinal_class": score_by_class,
    }


def bootstrap_ci(
    y_true: np.ndarray,
    scores: np.ndarray,
    metric_fn,
    rng: np.random.Generator,
    n_boot: int = 4000,
) -> Dict[str, Any]:
    pos_idx = np.flatnonzero(y_true == 1)
    neg_idx = np.flatnonzero(y_true == 0)
    if len(pos_idx) == 0 or len(neg_idx) == 0:
        return {"estimate": None, "ci_low": None, "ci_high": None, "n_boot": 0}
    samples: List[float] = []
    for _ in range(n_boot):
        boot_pos = rng.choice(pos_idx, size=len(pos_idx), replace=True)
        boot_neg = rng.choice(neg_idx, size=len(neg_idx), replace=True)
        idx = np.concatenate([boot_pos, boot_neg])
        yb = y_true[idx]
        sb = scores[idx]
        try:
            value = float(metric_fn(yb, sb))
        except Exception:
            continue
        if np.isfinite(value):
            samples.append(value)
    if not samples:
        return {"estimate": None, "ci_low": None, "ci_high": None, "n_boot": 0}
    arr = np.array(samples, dtype=float)
    est = float(metric_fn(y_true, scores))
    return {
        "estimate": est,
        "ci_low": float(np.quantile(arr, 0.025)),
        "ci_high": float(np.quantile(arr, 0.975)),
        "n_boot": int(arr.size),
    }


def bootstrap_ci_threshold_metric(
    y_true: np.ndarray,
    scores: np.ndarray,
    threshold: float,
    metric_key: str,
    rng: np.random.Generator,
    n_boot: int = 4000,
) -> Dict[str, Any]:
    def metric_fn(yb: np.ndarray, sb: np.ndarray) -> float:
        return float(binary_metrics_from_scores(yb, sb, threshold).get(metric_key, float("nan")))

    return bootstrap_ci(y_true, scores, metric_fn, rng, n_boot=n_boot)


def candidate_thresholds(values: Sequence[float]) -> List[float]:
    arr = sorted(set(float(v) for v in values if pd.notna(v)))
    if not arr:
        return [0.5]
    mids = []
    for left, right in zip(arr[:-1], arr[1:]):
        mids.append((left + right) / 2.0)
    candidates = [0.0] + arr + mids + [1.0]
    clipped = sorted(set(max(0.0, min(1.0, x)) for x in candidates))
    return clipped


@dataclass
class InputPaths:
    audited_case_appendix: Path
    legacy_robustness_summary: Path
    legacy_baseline_casewise: Path
    legacy_baseline_summary: Path


def resolve_inputs(task_dir: Path) -> InputPaths:
    project_root = task_dir.parent.parent
    local_base = project_root.parent / "blockchain-local-readiness-ara-20260514" / "exp"
    return InputPaths(
        audited_case_appendix=task_dir.parent / "revrun_20260515_043345_r03_task_01" / "audited_case_appendix.csv",
        legacy_robustness_summary=local_base / "revrun_20260514_122352_r01_task_02" / "robustness_summary.csv",
        legacy_baseline_casewise=local_base / "revrun_20260514_122352_r01_task_02" / "baseline_comparison.csv",
        legacy_baseline_summary=local_base / "revrun_20260514_224925_r01_task_02" / "baseline_comparison.csv",
    )


def require_paths(paths: Iterable[Path]) -> None:
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing required input files: " + ", ".join(missing))


def build_case_frame(audited: pd.DataFrame, legacy_casewise: pd.DataFrame) -> pd.DataFrame:
    feature_cols = sorted(
        c for c in audited.columns
        if c.startswith("feature__") and "__" not in c[len("feature__"):]
    )
    audited = audited.copy()
    for col in feature_cols:
        audited[col] = bool_int(pd.to_numeric(audited[col], errors="coerce"))

    join_col = "matched__stable_case_id" if "matched__stable_case_id" in audited.columns else "audit_case_key"
    case_id = audited[join_col].fillna(audited.get("audit_case_key"))
    audited["stable_case_id"] = case_id.astype(str)
    audited["outcome_label"] = audited["matched__revised_outcome_label"].astype(str)
    audited["verified_binary"] = (audited["outcome_label"] == "verified").astype(int)
    audited["attempted_binary"] = audited["outcome_label"].eq("attempted_but_unreplayable").astype(int)
    audited["ordinal_label"] = audited["outcome_label"].map(ordinal_encode).astype(int)
    audited["outcome_family"] = audited["outcome_label"].map(outcome_family)
    audited["incident_name"] = audited.get("readiness__incident_name", audited["stable_case_id"])
    audited["chain"] = audited.get("readiness__chain_normalized", np.nan)

    implementation_axis_cols = [c for c in [
        "feature__contract_context",
        "feature__replay_scaffold",
        "feature__no_logic_gap",
        "feature__protocol_linkage",
    ] if c in audited.columns]
    executability_axis_cols = [c for c in [
        "feature__chain_specificity",
        "feature__evm_harness_fit",
        "feature__metadata_ready",
        "feature__no_archive_blocker",
        "feature__rpc_binding",
        "feature__tx_or_fork_anchor",
    ] if c in audited.columns]
    provenance_cols = [c for c in audited.columns if c.startswith("provenance__") and (c.endswith("_path") or c.endswith("_sha256"))]

    audited["scalar_readiness_equal"] = normalize_score(audited.get("readiness__equal_score", pd.Series(np.nan, index=audited.index)))
    audited["scalar_readiness_necessity"] = normalize_score(audited.get("readiness__necessity_score", pd.Series(np.nan, index=audited.index)))
    audited["implementation_only_axis"] = bounded_mean(audited, implementation_axis_cols)
    audited["executability_only_axis"] = bounded_mean(audited, executability_axis_cols)
    audited["artifact_completeness_baseline"] = bounded_mean(audited, feature_cols)
    audited["provenance_completeness_baseline"] = (
        audited.loc[:, provenance_cols].notna().astype(float).mean(axis=1) if provenance_cols else pd.Series(np.nan, index=audited.index, dtype=float)
    )
    audited["two_axis_mean_score"] = audited[["implementation_only_axis", "executability_only_axis"]].mean(axis=1)
    audited["two_axis_min_score"] = audited[["implementation_only_axis", "executability_only_axis"]].min(axis=1)
    audited["two_axis_geometric_score"] = np.sqrt(
        audited["implementation_only_axis"].clip(lower=0) * audited["executability_only_axis"].clip(lower=0)
    )
    audited["two_axis_gap_abs"] = (audited["implementation_only_axis"] - audited["executability_only_axis"]).abs()

    merge_cols = [
        "stable_case_id",
        "artifact_completeness_score",
        "anchors_only_score",
        "harness_scaffold_only_score",
        "readiness_score",
        "baseline_threshold",
        "pred_readiness",
        "pred_artifact_completeness",
        "pred_anchors_only",
        "pred_harness_scaffold_only",
        "verified_bool",
        "loss_usd",
    ]
    available_merge_cols = [c for c in merge_cols if c in legacy_casewise.columns]
    merged = audited.merge(
        legacy_casewise.loc[:, available_merge_cols].rename(
            columns={
                "artifact_completeness_score": "legacy_artifact_completeness_score",
                "anchors_only_score": "legacy_anchors_only_score",
                "harness_scaffold_only_score": "legacy_harness_scaffold_only_score",
                "readiness_score": "legacy_readiness_score",
                "baseline_threshold": "legacy_baseline_threshold",
                "verified_bool": "legacy_verified_bool",
            }
        ),
        on="stable_case_id",
        how="left",
        suffixes=("", "_legacy"),
    )

    merged["provenance_artifact_delta"] = merged["artifact_completeness_baseline"] - merged["provenance_completeness_baseline"]
    merged["scalar_vs_two_axis_delta"] = merged["scalar_readiness_necessity"] - merged["two_axis_mean_score"]
    merged["legacy_vs_repaired_readiness_delta"] = merged["legacy_readiness_score"] - merged["scalar_readiness_necessity"]
    return merged


def score_catalog(case_df: pd.DataFrame) -> Dict[str, pd.Series]:
    return {
        "scalar_readiness_necessity": case_df["scalar_readiness_necessity"],
        "scalar_readiness_equal": case_df["scalar_readiness_equal"],
        "implementation_only_axis": case_df["implementation_only_axis"],
        "executability_only_axis": case_df["executability_only_axis"],
        "provenance_completeness_baseline": case_df["provenance_completeness_baseline"],
        "artifact_completeness_baseline": case_df["artifact_completeness_baseline"],
        "two_axis_mean_score": case_df["two_axis_mean_score"],
        "two_axis_min_score": case_df["two_axis_min_score"],
        "two_axis_geometric_score": case_df["two_axis_geometric_score"],
        "legacy_artifact_completeness_score": case_df.get("legacy_artifact_completeness_score", pd.Series(np.nan, index=case_df.index)),
        "legacy_anchors_only_score": case_df.get("legacy_anchors_only_score", pd.Series(np.nan, index=case_df.index)),
        "legacy_harness_scaffold_only_score": case_df.get("legacy_harness_scaffold_only_score", pd.Series(np.nan, index=case_df.index)),
        "legacy_readiness_score": case_df.get("legacy_readiness_score", pd.Series(np.nan, index=case_df.index)),
    }


def summarize_scores(case_df: pd.DataFrame, rng: np.random.Generator) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    y_true = case_df["verified_binary"].to_numpy(dtype=int)
    y_ord = case_df["ordinal_label"].to_numpy(dtype=int)
    rows: List[Dict[str, Any]] = []
    intervals: Dict[str, Any] = {"binary_verified": {}, "ordinal": {}}
    for name, series in score_catalog(case_df).items():
        scores = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
        if np.all(~np.isfinite(scores)):
            continue
        thresholds = candidate_thresholds(scores[np.isfinite(scores)])
        sweep = [binary_metrics_from_scores(y_true, scores, thr) for thr in thresholds]
        best_bal = max(sweep, key=lambda x: (x["balanced_accuracy"], x["f1"] if not math.isnan(x["f1"]) else -1, -abs(x["predicted_positive_count"] - y_true.sum())))
        ord_metrics = ordinal_partition_metrics(y_ord, scores)
        auc_ci = bootstrap_ci(y_true, scores, lambda yt, sc: roc_auc_score(yt, sc), rng)
        ap_ci = bootstrap_ci(y_true, scores, lambda yt, sc: average_precision_score(yt, sc), rng)
        bal_ci = bootstrap_ci_threshold_metric(y_true, scores, best_bal["threshold"], "balanced_accuracy", rng)
        f1_ci = bootstrap_ci_threshold_metric(y_true, scores, best_bal["threshold"], "f1", rng)
        intervals["binary_verified"][name] = {
            "auc": auc_ci,
            "average_precision": ap_ci,
            "balanced_accuracy_at_best_threshold": bal_ci,
            "f1_at_best_threshold": f1_ci,
            "best_threshold": float(best_bal["threshold"]),
            "predicted_positive_count_at_best_threshold": int(best_bal["predicted_positive_count"]),
        }
        intervals["ordinal"][name] = ord_metrics
        rows.append({
            "model": name,
            "n": int(len(case_df)),
            "n_verified": int(y_true.sum()),
            "threshold": float(best_bal["threshold"]),
            "predicted_verified_count": int(best_bal["predicted_positive_count"]),
            "auc": best_bal.get("auc"),
            "average_precision": best_bal.get("average_precision"),
            "balanced_accuracy": best_bal["balanced_accuracy"],
            "f1": best_bal["f1"],
            "precision": best_bal["precision"],
            "recall": best_bal["recall"],
            "specificity": best_bal["specificity"],
            "accuracy": best_bal["accuracy"],
            "mcc": best_bal["mcc"],
            "ordinal_pair_accuracy": ord_metrics["ordinal_pair_accuracy"],
            "mean_score": float(np.nanmean(scores)),
        })
    return pd.DataFrame(rows).sort_values(["balanced_accuracy", "auc", "ordinal_pair_accuracy"], ascending=False), intervals


def threshold_sensitivity(case_df: pd.DataFrame) -> pd.DataFrame:
    y_true = case_df["verified_binary"].to_numpy(dtype=int)
    rows: List[Dict[str, Any]] = []
    for name, series in score_catalog(case_df).items():
        scores = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
        if np.all(~np.isfinite(scores)):
            continue
        for thr in candidate_thresholds(scores[np.isfinite(scores)]):
            metrics = binary_metrics_from_scores(y_true, scores, thr)
            rows.append({"model": name, "analysis_type": "single_score_threshold", **metrics})

    impl = case_df["implementation_only_axis"].to_numpy(dtype=float)
    exe = case_df["executability_only_axis"].to_numpy(dtype=float)
    impl_thrs = candidate_thresholds(impl[np.isfinite(impl)])
    exe_thrs = candidate_thresholds(exe[np.isfinite(exe)])
    gating_specs = {
        "and_gate": lambda i, e, ti, te: (i >= ti) & (e >= te),
        "or_gate": lambda i, e, ti, te: (i >= ti) | (e >= te),
        "min_gate": lambda i, e, ti, te: np.minimum(i, e) >= max(ti, te),
        "mean_gate": lambda i, e, ti, te: ((i + e) / 2.0) >= ((ti + te) / 2.0),
        "geometric_gate": lambda i, e, ti, te: np.sqrt(np.clip(i, 0, None) * np.clip(e, 0, None)) >= math.sqrt(max(ti, 0.0) * max(te, 0.0)),
    }
    for gate_name, gate_fn in gating_specs.items():
        for ti in impl_thrs:
            for te in exe_thrs:
                pred = gate_fn(impl, exe, ti, te).astype(int)
                counts = confusion_counts(y_true, pred)
                tp = counts["tp"]
                tn = counts["tn"]
                fp = counts["fp"]
                fn = counts["fn"]
                precision = safe_div(tp, tp + fp)
                recall = safe_div(tp, tp + fn)
                specificity = safe_div(tn, tn + fp)
                f1 = safe_div(2 * precision * recall, precision + recall) if not (math.isnan(precision) or math.isnan(recall)) else float("nan")
                rows.append({
                    "model": "two_axis_representation",
                    "analysis_type": gate_name,
                    "implementation_threshold": float(ti),
                    "executability_threshold": float(te),
                    "predicted_positive_count": int(pred.sum()),
                    "accuracy": safe_div(tp + tn, len(y_true)),
                    "balanced_accuracy": np.nanmean([recall, specificity]),
                    "precision": precision,
                    "recall": recall,
                    "specificity": specificity,
                    "f1": f1,
                    "mcc": mcc_from_counts(tp, tn, fp, fn),
                    **counts,
                })
    out = pd.DataFrame(rows)
    sort_cols = [c for c in ["balanced_accuracy", "f1", "mcc"] if c in out.columns]
    return out.sort_values(sort_cols, ascending=False)


def casewise_diagnostics(case_df: pd.DataFrame) -> pd.DataFrame:
    full_summary, _ = summarize_scores(case_df, np.random.default_rng(123))
    best_models = full_summary["model"].tolist()[:6]
    rows: List[Dict[str, Any]] = []
    for dropped_idx in range(len(case_df)):
        kept = case_df.drop(case_df.index[dropped_idx]).reset_index(drop=True)
        dropped_case = case_df.iloc[dropped_idx]
        summary, _ = summarize_scores(kept, np.random.default_rng(123))
        row: Dict[str, Any] = {
            "diagnostic_type": "leave_one_case_out",
            "dropped_case_id": dropped_case["stable_case_id"],
            "dropped_outcome_label": dropped_case["outcome_label"],
            "remaining_n": int(len(kept)),
        }
        for model in best_models:
            sub = summary.loc[summary["model"] == model]
            if not sub.empty:
                row[f"{model}__balanced_accuracy"] = float(sub["balanced_accuracy"].iloc[0])
                row[f"{model}__auc"] = float(sub["auc"].iloc[0]) if pd.notna(sub["auc"].iloc[0]) else np.nan
                row[f"{model}__threshold"] = float(sub["threshold"].iloc[0])
        rows.append(row)

    positives = case_df.loc[case_df["verified_binary"] == 1]
    if not positives.empty:
        for _, pos_row in positives.iterrows():
            kept = case_df.loc[case_df["stable_case_id"] != pos_row["stable_case_id"]].reset_index(drop=True)
            row = {
                "diagnostic_type": "leave_single_positive_out",
                "dropped_case_id": pos_row["stable_case_id"],
                "dropped_outcome_label": pos_row["outcome_label"],
                "remaining_n": int(len(kept)),
                "note": "Binary verified metrics become undefined without any positive examples.",
            }
            for name, series in score_catalog(kept).items():
                scores = pd.to_numeric(series, errors="coerce")
                row[f"{name}__ordinal_pair_accuracy"] = float(ordinal_partition_metrics(kept["ordinal_label"].to_numpy(dtype=int), scores.to_numpy(dtype=float))["ordinal_pair_accuracy"])
            rows.append(row)
    return pd.DataFrame(rows)


def maybe_research_seed(summary_df: pd.DataFrame, case_df: pd.DataFrame) -> Optional[Dict[str, Any]]:
    if summary_df.empty:
        return None
    best = summary_df.iloc[0]
    artifact = summary_df.loc[summary_df["model"] == "artifact_completeness_baseline"]
    two_axis = summary_df.loc[summary_df["model"] == "two_axis_mean_score"]
    if not artifact.empty and not two_axis.empty:
        artifact_auc = float(artifact["auc"].iloc[0]) if pd.notna(artifact["auc"].iloc[0]) else None
        two_axis_auc = float(two_axis["auc"].iloc[0]) if pd.notna(two_axis["auc"].iloc[0]) else None
        if artifact_auc is not None and two_axis_auc is not None and artifact_auc >= two_axis_auc:
            return {
                "title": "Artifact completeness matches or exceeds the two-axis representation in the one-positive regime",
                "summary": "A simpler artifact-quality baseline performed at least as well as the proposed two-axis score on verified-vs-rest discrimination, suggesting the apparent gain may come from artifact availability rather than axis factorization.",
                "seed_type": "negative_result",
                "trigger": {
                    "artifact_auc": artifact_auc,
                    "two_axis_auc": two_axis_auc,
                    "best_model": str(best["model"]),
                },
                "follow_up_questions": [
                    "Does the two-axis representation add value once more verified cases are available?",
                    "Would an external provenance audit break the tie between artifact quantity and executable readiness?",
                    "Are the current implementation and executability axes too correlated to separate signal from shared artifact presence?",
                ],
                "tags": ["baseline", "small-sample", "artifact-quality", "readiness"],
                "confidence": "medium",
                "evidence_paths": [
                    "baseline_comparison_repaired.csv",
                    "uncertainty_intervals.json",
                    "threshold_sensitivity_repaired.csv",
                ],
            }
    return None


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    safe_print("Resolving inputs from", task_dir)
    paths = resolve_inputs(task_dir)
    require_paths([
        paths.audited_case_appendix,
        paths.legacy_robustness_summary,
        paths.legacy_baseline_casewise,
        paths.legacy_baseline_summary,
    ])

    safe_print("Loading CSV inputs")
    audited = pd.read_csv(paths.audited_case_appendix)
    legacy_casewise = pd.read_csv(paths.legacy_baseline_casewise)
    legacy_robustness = pd.read_csv(paths.legacy_robustness_summary)
    legacy_summary = pd.read_csv(paths.legacy_baseline_summary)

    safe_print("Building repaired per-case comparison table")
    case_df = build_case_frame(audited, legacy_casewise)
    case_df = case_df.sort_values(["verified_binary", "ordinal_label", "stable_case_id"], ascending=[False, False, True]).reset_index(drop=True)
    case_df.to_csv(task_dir / "baseline_comparison_repaired.csv", index=False)

    safe_print("Computing headline metrics and uncertainty intervals")
    rng = np.random.default_rng(20260515)
    summary_df, intervals = summarize_scores(case_df, rng)
    threshold_df = threshold_sensitivity(case_df)
    diagnostics_df = casewise_diagnostics(case_df)

    summary_df.to_csv(task_dir / "baseline_summary_repaired.csv", index=False)
    threshold_df.to_csv(task_dir / "threshold_sensitivity_repaired.csv", index=False)
    diagnostics_df.to_csv(task_dir / "casewise_diagnostics.csv", index=False)

    intervals["metadata"] = {
        "n_cases": int(len(case_df)),
        "n_verified": int(case_df["verified_binary"].sum()),
        "n_attempted": int(case_df["attempted_binary"].sum()),
        "n_not_implemented": int((case_df["ordinal_label"] == 0).sum()),
        "legacy_metric_names": sorted(legacy_robustness["metric_name"].dropna().astype(str).unique().tolist()) if "metric_name" in legacy_robustness.columns else [],
        "legacy_summary_models": sorted(legacy_summary["model"].dropna().astype(str).unique().tolist()) if "model" in legacy_summary.columns else [],
    }
    with open(task_dir / "uncertainty_intervals.json", "w", encoding="utf-8") as f:
        json.dump(to_builtin(intervals), f, indent=2, sort_keys=True)

    seed = maybe_research_seed(summary_df, case_df)
    results = {
        "inputs": {k: str(v) for k, v in paths.__dict__.items()},
        "n_cases": int(len(case_df)),
        "n_verified": int(case_df["verified_binary"].sum()),
        "n_attempted": int(case_df["attempted_binary"].sum()),
        "n_not_implemented": int((case_df["ordinal_label"] == 0).sum()),
        "feature_columns_discovered": sorted(
            c for c in case_df.columns if c.startswith("feature__") and "__" not in c[len("feature__"):]
        ),
        "top_models_by_balanced_accuracy": to_builtin(summary_df.head(6).to_dict(orient="records")),
        "best_two_axis_gate": to_builtin(
            threshold_df.loc[
                (threshold_df["model"] == "two_axis_representation"),
            ].head(1).to_dict(orient="records")
        ),
        "strongest_case_leverage": to_builtin(
            diagnostics_df.head(6).to_dict(orient="records")
        ),
        "output_files": [
            "baseline_comparison_repaired.csv",
            "baseline_summary_repaired.csv",
            "uncertainty_intervals.json",
            "threshold_sensitivity_repaired.csv",
            "casewise_diagnostics.csv",
        ],
    }
    if seed is not None:
        results["research_seed"] = seed
        with open(task_dir / "research_seed.json", "w", encoding="utf-8") as f:
            json.dump(to_builtin(seed), f, indent=2, sort_keys=True)
    with open(task_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump(to_builtin(results), f, indent=2, sort_keys=True)

    safe_print("Completed analysis")
    safe_print("Wrote baseline_comparison_repaired.csv, uncertainty_intervals.json, threshold_sensitivity_repaired.csv, casewise_diagnostics.csv, results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with open(Path(__file__).resolve().parent / "results.json", "w", encoding="utf-8") as f:
                json.dump(error_payload, f, indent=2)
        except Exception:
            pass
        safe_print("Failed:", exc)
        raise