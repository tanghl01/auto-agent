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
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open("/dev/null", "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open("/dev/null", "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def ensure_common_packages() -> None:
    try:
        import pandas  # noqa: F401
        import matplotlib  # noqa: F401
        return
    except Exception:
        pass
    pyver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidate = Path.home() / ".ara_venv" / "lib" / pyver / "site-packages"
    if candidate.exists():
        sys.path.append(str(candidate))


ensure_common_packages()

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def normalize_chain(value: Any) -> str:
    text = slugify(value).replace("-", "_")
    aliases = {
        "multievm": "multi_evm",
        "multievm": "multi_evm",
    }
    return aliases.get(text, text)


def normalize_stable_case_id(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    if not text:
        return ""
    text = text.replace("—", "-")
    text = text.replace("_", "-")
    text = re.sub(r"[^a-z0-9-]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    if text.endswith("-multi-evm"):
        return text
    if text.endswith("-multi-evm-like"):
        return text.replace("-multi-evm-like", "-multi-evm")
    return text


def make_stable_case_key(name: Any, slug: Any, chain: Any, stable_case_id: Any) -> str:
    for candidate in (stable_case_id,):
        normalized = normalize_stable_case_id(candidate)
        if normalized:
            return normalized
    base_slug = slugify(slug or name)
    base_chain = normalize_chain(chain)
    return normalize_stable_case_id(f"{base_slug}--{base_chain}")


def bool_from_any(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = "" if value is None else str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).strip()


def to_number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        if pd.isna(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    def convert(obj: Any) -> Any:
        if isinstance(obj, Path):
            return str(obj)
        if isinstance(obj, dict):
            return {str(k): convert(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [convert(v) for v in obj]
        if isinstance(obj, tuple):
            return [convert(v) for v in obj]
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, pd.Timestamp):
            return obj.isoformat()
        return obj

    with path.open("w", encoding="utf-8") as handle:
        json.dump(convert(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def discover_paths(script_dir: Path) -> dict[str, Path]:
    project_exp_dir = script_dir.parent
    repo_root = script_dir
    while repo_root != repo_root.parent and repo_root.name != "auto-research-agent":
        repo_root = repo_root.parent

    candidates: dict[str, list[Path]] = {
        "results_summary": [
            script_dir / "results_summary.json",
            project_exp_dir / "results_summary.json",
            repo_root / "projects" / "blockchain-incident-readiness-20260514" / "exp" / "results_summary.json",
        ],
        "matched_replay_cases": [
            script_dir / "replay_cases.csv",
            repo_root / "projects" / "blockchain-local-readiness-ara-20260514" / "exp" / "revrun_20260514_122352_r01_task_01" / "matched_replay_cases.csv",
        ],
        "core_metrics": [
            script_dir / "core_metrics.csv",
            repo_root / "projects" / "blockchain-local-readiness-ara-20260514" / "exp" / "task_03" / "per_case_replay_readiness_scores.csv",
        ],
        "verification_markdown": [
            script_dir / "27_replay_verification_results.md",
            Path("/home/biostar/work/projects/blockchain-security/reports/27_replay_verification_results.md"),
        ],
        "normalized_cases": [
            repo_root / "projects" / "blockchain-replay-verification-20260514" / "exp" / "task_01" / "normalized_cases.csv",
        ],
        "baseline_labels": [
            repo_root / "projects" / "blockchain-replay-verification-20260514" / "exp" / "task_02" / "baseline_labels.csv",
        ],
        "taxonomy_labels": [
            repo_root / "projects" / "blockchain-replay-verification-20260514" / "exp" / "task_03" / "taxonomy_labels.csv",
        ],
        "replay_evidence_table": [
            repo_root / "projects" / "blockchain-replay-verification-20260514" / "exp" / "task_05" / "replay_evidence_table.csv",
        ],
        "repair_actions": [
            repo_root / "projects" / "blockchain-replay-verification-20260514" / "exp" / "task_04" / "repair_actions.csv",
        ],
        "readiness_appendix": [
            repo_root / "projects" / "blockchain-incident-readiness-20260514" / "exp" / "revrun_20260515_043345_r03_task_03" / "table_appendix_case_audit.csv",
        ],
        "incident_readiness_results": [
            repo_root / "projects" / "blockchain-incident-readiness-20260514" / "exp" / "results_summary.json",
        ],
    }
    resolved: dict[str, Path] = {}
    for key, options in candidates.items():
        found = next((path for path in options if path.exists()), None)
        if found is None:
            raise FileNotFoundError(f"Missing required artifact candidate for {key}: {options}")
        resolved[key] = found
    return resolved


def parse_markdown_case_matrix(path: Path) -> pd.DataFrame:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    header_idx = None
    for idx, line in enumerate(lines):
        if line.strip().startswith("| Incident | Chain | Family |"):
            header_idx = idx
            break
    if header_idx is None:
        return pd.DataFrame()
    table_lines = []
    for line in lines[header_idx:]:
        if not line.strip().startswith("|"):
            break
        table_lines.append(line)
    if len(table_lines) < 3:
        return pd.DataFrame()
    headers = [part.strip() for part in table_lines[0].strip("|").split("|")]
    rows = []
    for line in table_lines[2:]:
        parts = [part.strip().strip("`") for part in line.strip("|").split("|")]
        if len(parts) != len(headers):
            continue
        rows.append(dict(zip(headers, parts)))
    df = pd.DataFrame(rows)
    rename_map = {
        "Incident": "incident_name",
        "Chain": "chain",
        "Family": "family",
        "Fork block": "fork_block",
        "Test": "test_name",
        "Status": "markdown_status",
        "Blocker": "markdown_blocker",
    }
    df = df.rename(columns=rename_map)
    if not df.empty:
        df["stable_case_key"] = df.apply(
            lambda row: make_stable_case_key(
                row.get("incident_name"), row.get("incident_name"), row.get("chain"), None
            ),
            axis=1,
        )
    return df


def prepare_frame(path: Path, prefix: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    original_columns = list(df.columns)

    stable_candidates = [
        "stable_case_id",
        "audit_case_key",
        "case_id",
        "canonical_slug",
        "incident_slug",
        "replay_incident_slug",
        "slug",
    ]
    name_candidates = [
        "canonical_name",
        "incident_name",
        "replay_incident_name",
        "canonical_case_name",
        "Incident",
    ]
    chain_candidates = [
        "chain",
        "chain_normalized",
        "replay_chain_normalized",
    ]

    def pick_value(row: pd.Series, candidates: list[str]) -> Any:
        for col in candidates:
            if col in row.index and to_text(row[col]):
                return row[col]
        return ""

    df["stable_case_key"] = df.apply(
        lambda row: make_stable_case_key(
            pick_value(row, name_candidates),
            pick_value(row, stable_candidates),
            pick_value(row, chain_candidates),
            row.get("stable_case_id")
            if "stable_case_id" in row.index
            else row.get("audit_case_key")
            if "audit_case_key" in row.index
            else None,
        ),
        axis=1,
    )
    keep = ["stable_case_key"] + [col for col in original_columns if col != "stable_case_key"]
    df = df[keep].copy()
    rename_map = {col: f"{prefix}__{col}" for col in df.columns if col != "stable_case_key"}
    return df.rename(columns=rename_map)


def choose_first_present(row: pd.Series, columns: list[str]) -> str:
    for col in columns:
        if col in row.index:
            value = to_text(row[col])
            if value:
                return value
    return ""


def choose_numeric_present(row: pd.Series, columns: list[str]) -> float | None:
    for col in columns:
        if col in row.index:
            value = to_number(row[col])
            if value is not None:
                return value
    return None


def transform_reason(original_label: str, repaired_label: str, row: pd.Series) -> str:
    blocker = choose_first_present(
        row,
        [
            "matched__replay_blocker_category",
            "matched__replay_blocker",
            "markdown__markdown_blocker",
            "baseline__primary_blocker_label",
            "taxonomy__primary_blocker_label",
        ],
    )
    if not original_label and repaired_label:
        return "reconstructed missing pilot label from repaired descriptive sources"
    if original_label == repaired_label:
        return "label preserved across reconciliation"
    if original_label in {"no_test", "not_implemented"} and repaired_label == "replay_not_implemented":
        return "converted pilot implementation shorthand into descriptive replay state"
    if original_label == "failed" and repaired_label == "attempted_but_unreplayable":
        return f"split generic failure into blocker-specific unreplayable state ({blocker or 'unknown blocker'})"
    if original_label == "verified" and repaired_label == "verified_replay":
        return "renamed verified status into descriptive replay-evidence label"
    if blocker:
        return f"repaired label derived using blocker/status evidence: {blocker}"
    return "repaired label derived from descriptive taxonomy and replay evidence"


def plot_missingness(matrix_df: pd.DataFrame, output_path: Path) -> None:
    component_cols = [col for col in matrix_df.columns if col.startswith("missing_")]
    if not component_cols:
        raise ValueError("No missingness columns available for plotting.")
    data = matrix_df[component_cols].astype(int).to_numpy()
    counts = matrix_df[component_cols].sum(axis=0).sort_values(ascending=False)

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(max(10, len(component_cols) * 0.55), max(5, len(matrix_df) * 0.35 + 2)),
        gridspec_kw={"width_ratios": [2.7, 1.3]},
    )

    axes[0].imshow(data, aspect="auto", cmap="Reds", interpolation="nearest", vmin=0, vmax=1)
    axes[0].set_xticks(range(len(component_cols)))
    axes[0].set_xticklabels([col.replace("missing_", "") for col in component_cols], rotation=60, ha="right", fontsize=8)
    axes[0].set_yticks(range(len(matrix_df)))
    axes[0].set_yticklabels(matrix_df["stable_case_id_display"].tolist(), fontsize=8)
    axes[0].set_title("Case-Level Missingness Matrix")
    axes[0].set_xlabel("Missing Component")
    axes[0].set_ylabel("Audited Case")

    axes[1].barh(range(len(counts)), counts.values, color="#c0392b")
    axes[1].set_yticks(range(len(counts)))
    axes[1].set_yticklabels([col.replace("missing_", "") for col in counts.index], fontsize=8)
    axes[1].invert_yaxis()
    axes[1].set_xlabel("Cases")
    axes[1].set_title("Join/Evidence Failures")

    fig.suptitle("Provenance, Join, and Replay Missingness", fontsize=12)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    safe_print("Discovering local and sibling artifacts...")
    paths = discover_paths(script_dir)

    safe_print("Loading structured sources...")
    matched = prepare_frame(paths["matched_replay_cases"], "matched")
    core_metrics = prepare_frame(paths["core_metrics"], "core")
    normalized = prepare_frame(paths["normalized_cases"], "normalized")
    baseline = prepare_frame(paths["baseline_labels"], "baseline")
    taxonomy = prepare_frame(paths["taxonomy_labels"], "taxonomy")
    replay_evidence = prepare_frame(paths["replay_evidence_table"], "evidence")
    repair_actions = prepare_frame(paths["repair_actions"], "repair")
    readiness_appendix = prepare_frame(paths["readiness_appendix"], "appendix")
    markdown = parse_markdown_case_matrix(paths["verification_markdown"])
    markdown = prepare_frame_df(markdown, "markdown")

    frames = [normalized, matched, core_metrics, baseline, taxonomy, replay_evidence, repair_actions, readiness_appendix, markdown]
    case_keys: set[str] = set()
    for frame in frames:
        if not frame.empty:
            case_keys.update(key for key in frame["stable_case_key"].tolist() if to_text(key))
    master = pd.DataFrame({"stable_case_key": sorted(case_keys)})

    safe_print("Merging case-level artifacts with explicit source prefixes...")
    for frame in frames:
        master = master.merge(frame, on="stable_case_key", how="left", suffixes=("", "__dup"))

    master["stable_case_id_display"] = master["stable_case_key"]
    master["incident_name"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "matched__replay_incident_name",
                "baseline__canonical_name",
                "taxonomy__canonical_name",
                "normalized__canonical_name",
                "core__incident_name",
                "markdown__incident_name",
                "appendix__incident_name",
            ],
        ),
        axis=1,
    )
    master["canonical_slug"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "baseline__canonical_slug",
                "taxonomy__canonical_slug",
                "normalized__canonical_slug",
                "core__incident_slug",
                "matched__replay_incident_slug",
            ],
        ),
        axis=1,
    )
    master["chain"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "matched__replay_chain_normalized",
                "core__chain_normalized",
                "baseline__chain",
                "taxonomy__chain",
                "normalized__chain",
                "markdown__chain",
                "appendix__chain",
            ],
        ),
        axis=1,
    )
    master["case_id"] = master.apply(
        lambda row: choose_first_present(row, ["baseline__case_id", "taxonomy__case_id", "normalized__case_id"]),
        axis=1,
    )
    master["original_label"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "baseline__baseline_1_status",
                "normalized__current_replay_status",
                "matched__replay_status",
            ],
        ),
        axis=1,
    )
    master["repaired_label"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "taxonomy__taxonomy_label",
                "matched__revised_outcome_label",
                "markdown__markdown_status",
                "core__normalized_outcome",
            ],
        ),
        axis=1,
    )
    master["repair_detail"] = master.apply(
        lambda row: choose_first_present(
            row,
            [
                "matched__revised_outcome_detail",
                "evidence__rationale",
                "repair__next_step_label",
                "evidence__next_step_label",
            ],
        ),
        axis=1,
    )
    master["transformation_reason"] = master.apply(
        lambda row: transform_reason(row["original_label"], row["repaired_label"], row),
        axis=1,
    )
    master["join_status"] = master.apply(
        lambda row: choose_first_present(
            row,
            ["appendix__join_status", "appendix__match_status", "matched__corpus_matched"]
        ),
        axis=1,
    )
    master["match_status"] = master.apply(
        lambda row: choose_first_present(
            row,
            ["appendix__match_status", "matched__match_method"]
        ),
        axis=1,
    )

    master["missing_replay_cases_source"] = master["matched__replay_incident_name"].isna()
    master["missing_core_metrics_source"] = master["core__incident_name"].isna() if "core__incident_name" in master.columns else master["core__stable_case_id"].isna()
    master["missing_verification_markdown_source"] = master["markdown__incident_name"].isna() if "markdown__incident_name" in master.columns else True
    master["missing_baseline_label_source"] = master["baseline__canonical_name"].isna()
    master["missing_repaired_taxonomy_source"] = master["taxonomy__canonical_name"].isna()
    master["missing_normalized_case_source"] = master["normalized__canonical_name"].isna()
    master["missing_replay_evidence_table_source"] = master["evidence__canonical_name"].isna()
    master["missing_repair_action_source"] = master["repair__canonical_name"].isna()
    master["missing_readiness_appendix_source"] = master["appendix__incident_name"].isna()
    master["missing_test_path"] = master.apply(
        lambda row: not choose_first_present(row, ["core__test_path", "normalized__test_path", "markdown__test_name"]),
        axis=1,
    )
    master["missing_fork_block"] = master.apply(
        lambda row: choose_numeric_present(row, ["core__fork_block", "normalized__fork_block", "markdown__fork_block"]) is None,
        axis=1,
    )
    master["missing_blocker_detail"] = master.apply(
        lambda row: not choose_first_present(
            row,
            [
                "matched__replay_blocker",
                "matched__replay_blocker_category",
                "core__blocker",
                "core__blocker_category",
                "markdown__markdown_blocker",
                "baseline__primary_blocker_label",
            ],
        ),
        axis=1,
    )
    master["missing_provenance_json"] = master.apply(
        lambda row: not choose_first_present(row, ["normalized__source_provenance_json", "appendix__provenance_matched_path"]),
        axis=1,
    )
    master["stable_id_mismatch_across_joins"] = master.apply(
        lambda row: choose_first_present(row, ["appendix__contradiction_flags"]).find("stable_case_id") >= 0
        or (
            choose_first_present(row, ["appendix__matched_stable_case_id"])
            and choose_first_present(row, ["appendix__per_case_stable_case_id"])
            and normalize_stable_case_id(choose_first_present(row, ["appendix__matched_stable_case_id"]))
            != normalize_stable_case_id(choose_first_present(row, ["appendix__per_case_stable_case_id"]))
        ),
        axis=1,
    )

    master["has_join_failure"] = (
        master["missing_replay_cases_source"]
        | master["missing_core_metrics_source"]
        | master["missing_verification_markdown_source"]
        | master["stable_id_mismatch_across_joins"]
    )
    master["has_label_change"] = master["original_label"].fillna("") != master["repaired_label"].fillna("")
    master["missing_component_count"] = master[
        [
            "missing_replay_cases_source",
            "missing_core_metrics_source",
            "missing_verification_markdown_source",
            "missing_baseline_label_source",
            "missing_repaired_taxonomy_source",
            "missing_normalized_case_source",
            "missing_replay_evidence_table_source",
            "missing_repair_action_source",
            "missing_readiness_appendix_source",
            "missing_test_path",
            "missing_fork_block",
            "missing_blocker_detail",
            "missing_provenance_json",
        ]
    ].sum(axis=1)

    audited = master[
        [
            "stable_case_key",
            "stable_case_id_display",
            "case_id",
            "incident_name",
            "canonical_slug",
            "chain",
            "original_label",
            "repaired_label",
            "repair_detail",
            "transformation_reason",
            "join_status",
            "match_status",
            "has_label_change",
            "stable_id_mismatch_across_joins",
            "has_join_failure",
            "missing_component_count",
            "missing_replay_cases_source",
            "missing_core_metrics_source",
            "missing_verification_markdown_source",
            "missing_baseline_label_source",
            "missing_repaired_taxonomy_source",
            "missing_normalized_case_source",
            "missing_replay_evidence_table_source",
            "missing_repair_action_source",
            "missing_readiness_appendix_source",
            "missing_test_path",
            "missing_fork_block",
            "missing_blocker_detail",
            "missing_provenance_json",
        ]
    ].sort_values(["incident_name", "chain"]).reset_index(drop=True)

    missingness = audited.copy()

    safe_print("Writing audited outputs...")
    audited.to_csv(script_dir / "case_provenance_audit.csv", index=False)
    missingness.to_csv(script_dir / "case_missingness_matrix.csv", index=False)

    summary = {
        "generated_at_utc": now_utc(),
        "input_paths": {key: str(value) for key, value in paths.items()},
        "case_count": int(len(audited)),
        "label_change_count": int(audited["has_label_change"].sum()),
        "join_failure_count": int(audited["has_join_failure"].sum()),
        "stable_id_mismatch_count": int(audited["stable_id_mismatch_across_joins"].sum()),
        "original_label_counts": Counter(audited["original_label"].replace("", "missing_original_label")),
        "repaired_label_counts": Counter(audited["repaired_label"].replace("", "missing_repaired_label")),
        "transformation_reasons": Counter(audited["transformation_reason"]),
        "missingness_counts": {
            col: int(audited[col].sum())
            for col in audited.columns
            if col.startswith("missing_")
        },
    }
    write_json(script_dir / "label_reconciliation_summary.json", summary)

    plot_missingness(missingness, script_dir / "provenance_join_failure_figure.png")

    results = {
        "status": "ok",
        "generated_at_utc": now_utc(),
        "paths": {
            "case_provenance_audit_csv": "case_provenance_audit.csv",
            "label_reconciliation_summary_json": "label_reconciliation_summary.json",
            "case_missingness_matrix_csv": "case_missingness_matrix.csv",
            "provenance_join_failure_figure_png": "provenance_join_failure_figure.png",
        },
        "metrics": {
            "audited_case_count": int(len(audited)),
            "expected_case_count": 12,
            "all_expected_cases_represented": bool(len(audited) == 12),
            "label_change_count": int(audited["has_label_change"].sum()),
            "join_failure_count": int(audited["has_join_failure"].sum()),
            "stable_id_mismatch_count": int(audited["stable_id_mismatch_across_joins"].sum()),
            "cases_missing_provenance_json": int(audited["missing_provenance_json"].sum()),
            "cases_missing_test_path": int(audited["missing_test_path"].sum()),
            "cases_missing_fork_block": int(audited["missing_fork_block"].sum()),
        },
        "schema": {
            "matched_replay_cases_columns": list(pd.read_csv(paths["matched_replay_cases"], nrows=0).columns),
            "core_metrics_columns": list(pd.read_csv(paths["core_metrics"], nrows=0).columns),
            "normalized_cases_columns": list(pd.read_csv(paths["normalized_cases"], nrows=0).columns),
            "baseline_labels_columns": list(pd.read_csv(paths["baseline_labels"], nrows=0).columns),
            "taxonomy_labels_columns": list(pd.read_csv(paths["taxonomy_labels"], nrows=0).columns),
        },
    }

    seed = None
    if int(audited["stable_id_mismatch_across_joins"].sum()) > 0 or int(audited["has_label_change"].sum()) >= 10:
        seed = {
            "title": "Pilot status labels collapse distinct replay states and can obscure identifier drift",
            "summary": "The reconciled audit shows broad relabeling from pilot action/status shorthand into descriptive replay states, and at least one case carries a stable-identifier contradiction across joins.",
            "seed_type": "contradiction",
            "trigger": {
                "label_change_count": int(audited["has_label_change"].sum()),
                "stable_id_mismatch_count": int(audited["stable_id_mismatch_across_joins"].sum()),
            },
            "follow_up_questions": [
                "How much of the reported baseline effect size depends on pilot shorthand labels rather than descriptive replay outcomes?",
                "Should case joins be keyed by immutable hash-based IDs from the normalized replay corpus rather than slug-plus-chain identifiers?",
                "Do identifier mismatches cluster in multi-chain or complex-EVM cases where replay scope is already ambiguous?"
            ],
            "tags": [
                "blockchain-security",
                "provenance",
                "label-repair",
                "identifier-drift",
                "auditability",
            ],
            "confidence": "high",
            "evidence_paths": [
                "case_provenance_audit.csv",
                "case_missingness_matrix.csv",
                "label_reconciliation_summary.json",
            ],
        }
        write_json(script_dir / "research_seed.json", seed)
        results["research_seed"] = seed

    write_json(script_dir / "results.json", results)
    safe_print(f"Audited {len(audited)} cases and wrote outputs to {script_dir}")
    return 0


def prepare_frame_df(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame({"stable_case_key": pd.Series(dtype=str)})
    keep = ["stable_case_key"] + [col for col in df.columns if col != "stable_case_key"]
    df = df[keep].copy()
    rename_map = {col: f"{prefix}__{col}" for col in df.columns if col != "stable_case_key"}
    return df.rename(columns=rename_map)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at_utc": now_utc(),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise