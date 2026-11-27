#!/usr/bin/env python3
from __future__ import annotations

import json
import traceback
from pathlib import Path
from typing import Any

import pandas as pd


ROLE_MAP = {
    "adult_income": ("Primary evidence", "Retained in the tabular case study and the fixed-model clean audit."),
    "default_credit_card_clients": ("Primary evidence", "Retained in the tabular case study and the fixed-model clean audit."),
    "breast_cancer_wisconsin": (
        "Auxiliary only",
        "Excluded from the full prevalence-size grid because the prevalence-controlled subset was too small for the requested split sizes.",
    ),
    "text_binary": (
        "Development only",
        "Removed from the final paper claims so the scope stays aligned with the public-tabular case study.",
    ),
    "synthetic_logistic_linear": (
        "Development only",
        "Used for early sanity checks but excluded from the final empirical claim because the final paper is restricted to public data.",
    ),
    "synthetic_logistic_nonlinear": (
        "Development only",
        "Used for early sanity checks but excluded from the final empirical claim because the final paper is restricted to public data.",
    ),
}


def to_source_string(source: dict[str, Any]) -> str:
    if not isinstance(source, dict):
        return "unknown"
    if source.get("source") == "openml":
        return f"OpenML:{source.get('openml_name') or source.get('name')}"
    if source.get("source") == "sklearn":
        return f"sklearn:{source.get('name')}"
    if source.get("source") == "huggingface_datasets":
        return f"HF:{source.get('name')}"
    return str(source.get("name") or source.get("source") or "unknown")


def escape_tex(text: str) -> str:
    replacements = {
        "\\": "\\textbackslash{}",
        "_": "\\_",
        "%": "\\%",
        "&": "\\&",
        "#": "\\#",
    }
    escaped = str(text)
    for src, dst in replacements.items():
        escaped = escaped.replace(src, dst)
    return escaped


def build_dataset_table(audit_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        (
            "\\caption{Dataset audit for the threshold-calibration project. The final paper is intentionally narrowed "
            "to a public-tabular case study; rows marked Development only remain in the artifact for transparency but "
            "are not used as primary evidence.}"
        ),
        "\\label{tab:rev05_dataset_audit}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{llll}",
        "\\hline",
        "Dataset & Source & Final role & Rationale / failure note \\\\",
        "\\hline",
    ]
    for _, row in audit_df.iterrows():
        lines.append(
            f"{escape_tex(row['dataset_label'])} & "
            f"{escape_tex(row['source'])} & "
            f"{escape_tex(row['final_role'])} & "
            f"{escape_tex(row['rationale'])} \\\\"
        )
    lines.extend(
        [
            "\\hline",
            "\\end{tabular}",
            "\\end{adjustbox}",
            "\\end{table*}",
        ]
    )
    return "\n".join(lines) + "\n"


def build_setting_table(setting_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Primary fixed-model clean-audit settings retained for the final tabular case study.}",
        "\\label{tab:rev05_primary_settings}",
        "\\begin{adjustbox}{max width=\\linewidth}",
        "\\begin{tabular}{ll}",
        "\\hline",
        "Setting & Selection / test sizes \\\\",
        "\\hline",
    ]
    for _, row in setting_df.iterrows():
        lines.append(
            f"{escape_tex(row['setting_label'])} & "
            f"{int(row['selection_pool_size'])} / {int(row['test_size'])} \\\\"
        )
    lines.extend(
        [
            "\\hline",
            "\\end{tabular}",
            "\\end{adjustbox}",
            "\\end{table}",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[2]
    outputs_dir = task_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    task01_results = json.loads((project_root / "exp" / "task_01" / "results.json").read_text(encoding="utf-8"))
    reference_csv = project_root / "exp" / "rev04_task_01" / "outputs" / "tables" / "reference_summary.csv"
    error_by_dataset = {
        item.get("dataset"): str(item.get("error", ""))
        for item in task01_results.get("errors", [])
        if isinstance(item, dict) and item.get("dataset")
    }

    dataset_rows: list[dict[str, Any]] = []
    for dataset in task01_results.get("datasets", []):
        slug = str(dataset.get("name", "unknown"))
        label = slug.replace("_", " ").title()
        role, rationale = ROLE_MAP.get(
            slug,
            ("Development only", "Present in the artifact but not retained for the final public-tabular case study."),
        )
        if slug in error_by_dataset:
            rationale = f"{rationale} Failure observed in the full-grid generator: {error_by_dataset[slug]}"
        dataset_rows.append(
            {
                "dataset_slug": slug,
                "dataset_label": label,
                "source": to_source_string(dataset.get("source", {})),
                "kind": dataset.get("kind", "unknown"),
                "final_role": role,
                "rationale": rationale,
            }
        )

    dataset_df = pd.DataFrame(dataset_rows).sort_values(["final_role", "dataset_label"]).reset_index(drop=True)

    setting_df = pd.read_csv(reference_csv)
    if "modality" in setting_df.columns:
        setting_df = setting_df[setting_df["modality"] == "tabular"].copy()
    setting_df = setting_df.sort_values("setting_label").reset_index(drop=True)

    dataset_csv_path = outputs_dir / "dataset_audit.csv"
    setting_csv_path = outputs_dir / "primary_setting_audit.csv"
    dataset_table_path = outputs_dir / "dataset_audit_table.tex"
    setting_table_path = outputs_dir / "primary_setting_table.tex"
    paper_dataset_table_path = project_root / "writing" / "paper" / "sections" / "rev05_dataset_audit_table.tex"
    paper_setting_table_path = project_root / "writing" / "paper" / "sections" / "rev05_primary_setting_table.tex"

    dataset_df.to_csv(dataset_csv_path, index=False)
    setting_df.to_csv(setting_csv_path, index=False)
    dataset_table_text = build_dataset_table(dataset_df)
    setting_table_text = build_setting_table(setting_df)
    dataset_table_path.write_text(dataset_table_text, encoding="utf-8")
    setting_table_path.write_text(setting_table_text, encoding="utf-8")
    paper_dataset_table_path.write_text(dataset_table_text, encoding="utf-8")
    paper_setting_table_path.write_text(setting_table_text, encoding="utf-8")

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "outputs": {
            "dataset_csv": str(dataset_csv_path),
            "setting_csv": str(setting_csv_path),
            "dataset_table_tex": str(dataset_table_path),
            "setting_table_tex": str(setting_table_path),
            "paper_dataset_table_tex": str(paper_dataset_table_path),
            "paper_setting_table_tex": str(paper_setting_table_path),
        },
        "dataset_rows": dataset_df.to_dict(orient="records"),
        "setting_rows": setting_df.to_dict(orient="records"),
    }
    (task_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        (Path(__file__).resolve().parent / "results.json").write_text(
            json.dumps(error_payload, indent=2),
            encoding="utf-8",
        )
        raise
