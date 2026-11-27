from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score


LABELS = ["continue", "minimal_repair", "stop"]


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def macro_metrics(df: pd.DataFrame, pred_col: str) -> dict[str, float]:
    y_true = df["triage_label"]
    y_pred = df[pred_col]
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=LABELS)),
        "continue_recall": float(((y_true == "continue") & (y_pred == "continue")).sum() / max((y_true == "continue").sum(), 1)),
        "stop_precision": float(((y_true == "stop") & (y_pred == "stop")).sum() / max((y_pred == "stop").sum(), 1)),
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    df = pd.read_csv(task1_dir / "trace_dataset.csv")

    df["baseline_continue_all"] = "continue"
    df["baseline_score_threshold"] = df["overall"].apply(
        lambda x: "continue" if x >= 6 else ("minimal_repair" if x >= 5 else "stop")
    )

    def blocker_rule(row) -> str:
        if row["overall"] >= 6:
            return "continue"
        blocker_sum = int(row["scope_flag"] + row["baseline_flag"] + row["stats_flag"] + row["method_flag"])
        if row["overall"] < 5 and blocker_sum >= 1:
            return "stop"
        if blocker_sum >= 2 or row["scientific_gap_count"] >= 3:
            return "stop"
        return "minimal_repair"

    df["baseline_blocker_rule"] = df.apply(blocker_rule, axis=1)

    metrics = {
        "continue_all": macro_metrics(df, "baseline_continue_all"),
        "score_threshold": macro_metrics(df, "baseline_score_threshold"),
        "blocker_rule": macro_metrics(df, "baseline_blocker_rule"),
    }

    pred_cols = [
        "project",
        "review_path",
        "triage_label",
        "baseline_continue_all",
        "baseline_score_threshold",
        "baseline_blocker_rule",
    ]
    df[pred_cols].to_csv(out_dir / "baseline_predictions.csv", index=False)
    (out_dir / "baseline_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    results = {
        "num_rows": int(len(df)),
        "best_baseline_by_macro_f1": max(metrics.items(), key=lambda item: item[1]["macro_f1"])[0],
        "metrics": metrics,
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
