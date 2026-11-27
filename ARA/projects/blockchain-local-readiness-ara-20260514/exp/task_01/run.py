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

import hashlib
import importlib
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def ensure_common_packages() -> dict[str, str]:
    added_paths: list[str] = []
    candidates = [
        Path.home() / ".local/lib/python3.12/site-packages",
        Path.home() / ".local/lib/python3.12/dist-packages",
        Path.home() / ".ara_venv/lib/python3.12/site-packages",
    ]
    for candidate in candidates:
        if candidate.exists() and str(candidate) not in sys.path:
            sys.path.append(str(candidate))
            added_paths.append(str(candidate))
    metadata: dict[str, str] = {}
    for package in ("pandas", "numpy"):
        module = importlib.import_module(package)
        metadata[package] = getattr(module, "__version__", "unknown")
    if added_paths:
        metadata["added_sys_paths"] = added_paths
    return metadata


IMPORT_METADATA = ensure_common_packages()
import numpy as np
import pandas as pd


REQUIRED_INPUTS = {
    "quality_report": "../blockchain-security/reports/17_phase1_data_quality.md",
    "incidents": "../blockchain-security/data/processed/incidents_normalized_latest.csv",
    "protocols": "../blockchain-security/data/processed/protocols_normalized_latest.csv",
    "replay_results": "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
}

REQUIRED_INCIDENT_COLUMNS = [
    "incident_id",
    "event_date",
    "target",
    "protocol_slug_guess",
    "attack_family",
    "loss_usd",
]
REQUIRED_PROTOCOL_COLUMNS = ["protocol_id", "name", "slug", "primary_chain"]
REQUIRED_REPLAY_COLUMNS = [
    "incident",
    "slug",
    "chain",
    "attack_family",
    "loss_usd",
    "status",
    "verified",
]


@dataclass
class SourceRecord:
    label: str
    requested_path: str
    resolved_path: str | None
    found: bool
    row_count: int | None = None
    columns: list[str] | None = None


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip().lower()
    text = text.replace("&", " and ")
    text = text.replace("@", " at ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text


def coerce_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "t", "1", "yes", "y"}:
        return True
    if text in {"false", "f", "0", "no", "n"}:
        return False
    return None


def coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        if pd.isna(value):
            return None
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def derive_runtime_roots(task_dir: Path) -> dict[str, Path]:
    resolved = task_dir.resolve()
    candidates = [resolved] + list(resolved.parents)
    project_root = None
    for candidate in candidates:
        if candidate.name == "auto-research-agent":
            project_root = candidate
            break
    if project_root is None:
        project_root = resolved.parents[3]
    workspace_root = project_root.parent
    return {
        "task_dir": resolved,
        "project_root": project_root,
        "workspace_root": workspace_root,
    }


def resolve_required_path(label: str, requested: str, roots: dict[str, Path], warnings: list[str]) -> Path:
    task_dir = roots["task_dir"]
    project_root = roots["project_root"]
    workspace_root = roots["workspace_root"]
    requested_path = Path(requested)
    search_bases = [task_dir, project_root, workspace_root]
    candidates: list[Path] = []
    if requested_path.is_absolute():
        candidates.append(requested_path)
    else:
        candidates.extend(base / requested_path for base in search_bases)
    for candidate in candidates:
        if candidate.exists():
            if candidate != task_dir / requested_path:
                warnings.append(f"{label}: resolved using alternate base directory for provided path")
            return candidate.resolve()
    raise FileNotFoundError(f"Required input '{label}' not found from requested path '{requested}'")


def find_optional_sibling(paths: dict[str, Path], warnings: list[str]) -> tuple[Path, Path]:
    replay_dir = paths["replay_results"].parent
    blocker_path = replay_dir / "replay_blocker_matrix.csv"
    if not blocker_path.exists():
        raise FileNotFoundError("Missing replay_blocker_matrix.csv next to replay_results.csv")
    counterfactual_candidates = [
        replay_dir / "table_replay_blockers_counterfactual.csv",
        paths["project_root"] / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv",
    ]
    for candidate in counterfactual_candidates:
        if candidate.exists():
            if candidate.parent != replay_dir:
                warnings.append("counterfactual_groups: resolved using alternate base directory for provided path")
            return blocker_path.resolve(), candidate.resolve()
    raise FileNotFoundError("Missing counterfactual blocker table")


def parse_quality_report_counts(path: Path) -> dict[str, int]:
    text = path.read_text(encoding="utf-8")
    patterns = {
        "incident_rows": r"\|\s*Incident rows\s*\|\s*(\d+)\s*\|",
        "unique_incident_ids": r"\|\s*Unique incident IDs\s*\|\s*(\d+)\s*\|",
        "protocol_rows": r"\|\s*Protocol rows\s*\|\s*(\d+)\s*\|",
    }
    counts: dict[str, int] = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            counts[key] = int(match.group(1))
    return counts


def validate_required_columns(df: pd.DataFrame, required: list[str]) -> list[str]:
    return [column for column in required if column not in df.columns]


def normalize_chain(value: Any) -> str:
    token = normalize_text(value)
    mapping = {
        "eth": "ethereum",
        "ethereum": "ethereum",
        "polygon": "polygon",
        "matic": "polygon",
        "bsc": "binance",
        "binance": "binance",
        "bnb-chain": "binance",
        "terra": "terra",
        "sui": "sui",
        "eos": "eos",
        "multi-chain": "multi_chain",
        "multi-evm": "multi_evm",
        "multi-evm-chain": "multi_evm",
    }
    return mapping.get(token, token)


def normalize_attack_family(value: Any) -> str:
    token = normalize_text(value).replace("_", "-")
    mapping = {
        "flash-loan-governance": "flash-loan-governance",
        "flash-loan": "flash-loan",
        "oracle-manipulation": "oracle-manipulation",
        "reentrancy": "reentrancy",
        "contract-bug": "contract-bug",
        "logic-bug": "logic-bug",
        "social-engineering": "social-engineering",
        "account-compromise": "account-compromise",
    }
    return mapping.get(token, token)


def normalize_outcome(status: Any, blocker: Any, verified: Any) -> str:
    status_token = normalize_text(status)
    blocker_token = normalize_text(blocker)
    verified_bool = coerce_bool(verified)
    if verified_bool or status_token == "verified":
        return "verified"
    if blocker_token in {"archive-state-unavailable", "historical-state", "needs-archive-rpc"}:
        return "blocked_archive_state"
    if blocker_token in {"replay-test-not-implemented", "test-scaffold", "needs-replay-logic"} or status_token == "no-test":
        return "not_implemented"
    if blocker_token in {"rpc-not-configured", "rpc-configuration"}:
        return "blocked_rpc_configuration"
    if blocker_token in {"non-evm-harness-missing"}:
        return "blocked_non_evm_harness"
    if blocker_token in {"replay-assertion-or-execution-failure", "replay-logic"}:
        return "failed_replay_logic"
    if status_token == "failed":
        return "failed"
    return status_token or "unknown"


def normalize_blocker_category(blocker: Any, row: pd.Series | None = None) -> str:
    token = normalize_text(blocker)
    if token in {"", "nan", "none"}:
        if row is not None and coerce_bool(row.get("verified")):
            return "none"
        return "none"
    mapping = {
        "archive-state-unavailable": "historical_state",
        "historical-state": "historical_state",
        "replay-test-not-implemented": "replay_implementation_gap",
        "test-scaffold": "replay_implementation_gap",
        "replay-assertion-or-execution-failure": "replay_logic",
        "replay-logic": "replay_logic",
        "rpc-not-configured": "rpc_configuration",
        "rpc-configuration": "rpc_configuration",
        "non-evm-harness-missing": "non_evm_harness",
        "contract-addresses": "contract_addresses",
        "transaction-hash": "transaction_hash",
        "block-number": "block_number",
    }
    if token in mapping:
        return mapping[token]
    return token.replace("-", "_")


def stable_case_id(slug: str, chain: str) -> str:
    slug_token = normalize_text(slug) or "unknown"
    chain_token = normalize_chain(chain) or "unknown"
    return f"{slug_token}--{chain_token}"


def fallback_incident_case_id(row: pd.Series) -> str:
    seed_parts = [
        str(row.get("incident_id", "")),
        str(row.get("event_date", "")),
        str(row.get("target", "")),
    ]
    digest = hashlib.sha1("|".join(seed_parts).encode("utf-8")).hexdigest()[:12]
    slug = normalize_text(row.get("protocol_slug_guess")) or normalize_text(row.get("target")) or "unknown"
    return f"{slug}--incident-{digest}"


def choose_best_incident_match(candidates: pd.DataFrame, replay_row: pd.Series) -> int | None:
    if candidates.empty:
        return None
    scored: list[tuple[float, int]] = []
    replay_attack = normalize_attack_family(replay_row.get("attack_family"))
    replay_loss = coerce_float(replay_row.get("loss_usd"))
    replay_name = normalize_text(replay_row.get("incident"))
    replay_slug = normalize_text(replay_row.get("slug"))
    for idx, row in candidates.iterrows():
        score = 0.0
        if normalize_text(row.get("target")) == replay_name:
            score += 5.0
        if normalize_text(row.get("protocol_slug_guess")) == replay_slug:
            score += 4.0
        if normalize_attack_family(row.get("attack_family")) == replay_attack:
            score += 2.0
        incident_loss = coerce_float(row.get("loss_usd"))
        if replay_loss is not None and incident_loss is not None:
            if replay_loss == incident_loss:
                score += 2.0
            else:
                rel_diff = abs(replay_loss - incident_loss) / max(abs(replay_loss), 1.0)
                score += max(0.0, 1.5 - min(rel_diff, 1.5))
        if row.get("event_date"):
            try:
                score += 0.001 * pd.Timestamp(row["event_date"]).timestamp()
            except Exception:
                pass
        scored.append((score, idx))
    scored.sort(reverse=True)
    if not scored or scored[0][0] <= 0:
        return None
    return scored[0][1]


def build_protocol_lookup(protocols: pd.DataFrame) -> pd.DataFrame:
    lookup = protocols.copy()
    lookup["protocol_slug"] = lookup["slug"].map(normalize_text)
    lookup["protocol_name"] = lookup["name"].fillna("")
    lookup["chain_normalized"] = lookup["primary_chain"].map(normalize_chain)
    lookup["protocol_key"] = lookup["protocol_slug"].replace("", np.nan).fillna(lookup["protocol_name"].map(normalize_text))
    return lookup


def summarize_missingness(df: pd.DataFrame, columns: list[str]) -> dict[str, int]:
    summary: dict[str, int] = {}
    for column in columns:
        if column in df.columns:
            series = df[column]
            if series.dtype == "object":
                summary[column] = int(series.fillna("").astype(str).str.strip().eq("").sum())
            else:
                summary[column] = int(series.isna().sum())
    return summary


def maybe_create_research_seed(join_summary: dict[str, Any], outcome_counts: dict[str, int]) -> dict[str, Any] | None:
    not_implemented = outcome_counts.get("not_implemented", 0)
    verified = outcome_counts.get("verified", 0)
    blocked_archive = outcome_counts.get("blocked_archive_state", 0)
    if not_implemented >= 5 and verified >= 1 and join_summary.get("replay_join_coverage_rate", 0) >= 0.75:
        return {
            "title": "Replay evidence is bottlenecked by harness coverage more than uniformly negative outcomes",
            "summary": "Most replay cases in the local corpus are unimplemented rather than disproven, while at least one historically verified replay exists and archive-state access blocks another subset.",
            "seed_type": "broken_assumption",
            "trigger": {
                "join_summary": join_summary,
                "outcome_counts": outcome_counts,
            },
            "follow_up_questions": [
                "How much would replay-verification coverage change if harness backlog were closed for the top historical DeFi incidents?",
                "Do archive-state blockers cluster by chain in ways that bias replay-based security evidence?"
            ],
            "tags": [
                "blockchain-security",
                "replay-evaluation",
                "measurement-validity",
                "infrastructure-bias",
            ],
            "confidence": "medium",
            "evidence_paths": [
                "cleaned_replay_results.csv",
                "cleaned_blocker_matrix.csv",
                "results.json",
            ],
        }
    if blocked_archive >= 3 and verified == 0:
        return {
            "title": "Archive-state dependence may dominate replay infeasibility",
            "summary": "Replay failure appears to be driven more by historical state access than by exploit invalidity.",
            "seed_type": "negative_result",
            "trigger": {
                "join_summary": join_summary,
                "outcome_counts": outcome_counts,
            },
            "follow_up_questions": [
                "Would chain-specific archive providers materially change replay outcomes?"
            ],
            "tags": ["blockchain-security", "rpc", "historical-state"],
            "confidence": "low",
            "evidence_paths": ["cleaned_replay_results.csv", "cleaned_blocker_matrix.csv"],
        }
    return None


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    roots = derive_runtime_roots(task_dir)
    warnings: list[str] = []
    source_records: dict[str, SourceRecord] = {}
    results: dict[str, Any] = {
        "status": "error",
        "generated_at": now_iso(),
        "task_dir": str(task_dir),
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "import_metadata": IMPORT_METADATA,
    }

    try:
        safe_print("Resolving input artifacts...")
        resolved_paths = {
            key: resolve_required_path(key, value, roots, warnings)
            for key, value in REQUIRED_INPUTS.items()
        }
        resolved_paths["project_root"] = roots["project_root"]
        blocker_path, counterfactual_path = find_optional_sibling(resolved_paths, warnings)
        resolved_paths["replay_blocker_matrix"] = blocker_path
        resolved_paths["counterfactual_groups"] = counterfactual_path

        for key, requested in REQUIRED_INPUTS.items():
            source_records[key] = SourceRecord(
                label=key,
                requested_path=requested,
                resolved_path=str(resolved_paths[key]),
                found=True,
            )
        source_records["replay_blocker_matrix"] = SourceRecord(
            label="replay_blocker_matrix",
            requested_path=str(Path(REQUIRED_INPUTS["replay_results"]).with_name("replay_blocker_matrix.csv")),
            resolved_path=str(blocker_path),
            found=True,
        )
        source_records["counterfactual_groups"] = SourceRecord(
            label="counterfactual_groups",
            requested_path="table_replay_blockers_counterfactual.csv",
            resolved_path=str(counterfactual_path),
            found=True,
        )

        safe_print("Parsing quality report...")
        documented_counts = parse_quality_report_counts(resolved_paths["quality_report"])

        safe_print("Loading CSV sources...")
        incidents = pd.read_csv(resolved_paths["incidents"])
        protocols = pd.read_csv(resolved_paths["protocols"])
        replay_results = pd.read_csv(resolved_paths["replay_results"])
        blocker_matrix = pd.read_csv(resolved_paths["replay_blocker_matrix"])
        counterfactual = pd.read_csv(resolved_paths["counterfactual_groups"])

        for key, df in {
            "incidents": incidents,
            "protocols": protocols,
            "replay_results": replay_results,
            "replay_blocker_matrix": blocker_matrix,
            "counterfactual_groups": counterfactual,
        }.items():
            source_records[key].row_count = int(len(df))
            source_records[key].columns = [str(col) for col in df.columns]

        unresolved_required = {
            "incidents_missing": validate_required_columns(incidents, REQUIRED_INCIDENT_COLUMNS),
            "protocols_missing": validate_required_columns(protocols, REQUIRED_PROTOCOL_COLUMNS),
            "replay_missing": validate_required_columns(replay_results, REQUIRED_REPLAY_COLUMNS),
        }
        missing_required = sum(len(v) for v in unresolved_required.values())
        if missing_required:
            raise ValueError(f"Required columns unresolved: {unresolved_required}")

        safe_print("Normalizing protocol registry...")
        protocol_lookup = build_protocol_lookup(protocols)
        protocol_by_slug = protocol_lookup.drop_duplicates("protocol_slug", keep="first").set_index("protocol_slug")

        safe_print("Normalizing replay results and blocker tables...")
        replay = replay_results.copy()
        replay["incident_name"] = replay["incident"].fillna("").astype(str).str.strip()
        replay["incident_slug"] = replay["slug"].map(normalize_text)
        replay["chain_normalized"] = replay["chain"].map(normalize_chain)
        replay["stable_case_id"] = replay.apply(
            lambda row: stable_case_id(row.get("incident_slug"), row.get("chain_normalized")),
            axis=1,
        )
        replay["normalized_outcome"] = replay.apply(
            lambda row: normalize_outcome(row.get("status"), row.get("blocker"), row.get("verified")),
            axis=1,
        )
        replay["blocker_category"] = replay.apply(
            lambda row: normalize_blocker_category(row.get("blocker"), row),
            axis=1,
        )
        replay["verified_bool"] = replay["verified"].map(coerce_bool).fillna(False)
        replay["attack_family_normalized"] = replay["attack_family"].map(normalize_attack_family)
        for column in ("loss_usd", "fork_block", "duration_seconds", "returncode"):
            replay[f"{column}_numeric"] = replay[column].map(coerce_float)

        blocker = blocker_matrix.copy()
        blocker["incident_name"] = blocker["incident"].fillna("").astype(str).str.strip()
        blocker["incident_slug"] = blocker["slug"].map(normalize_text)
        blocker["chain_normalized"] = blocker["chain"].map(normalize_chain)
        blocker["stable_case_id"] = blocker.apply(
            lambda row: stable_case_id(row.get("incident_slug"), row.get("chain_normalized")),
            axis=1,
        )
        blocker["blocker_category"] = blocker.apply(
            lambda row: normalize_blocker_category(row.get("blocker"), row),
            axis=1,
        )
        blocker["verified_bool"] = blocker["verified"].map(coerce_bool).fillna(False)
        for column in [
            "has_replay_test",
            "rpc_configured",
            "metadata_passed",
            "needs_archive_rpc",
            "needs_replay_logic",
            "needs_non_evm_harness",
        ]:
            blocker[f"{column}_bool"] = blocker[column].map(coerce_bool)

        counter = counterfactual.copy()
        counter["blocker_category"] = counter["blocker_type"].map(normalize_blocker_category)
        for column in counter.columns:
            if column == "blocker_type":
                continue
            if column.startswith("note"):
                continue
            counter[f"{column}_numeric"] = counter[column].map(coerce_float)

        safe_print("Normalizing incidents and linking replay cases...")
        incidents_norm = incidents.copy()
        incidents_norm["incident_name"] = incidents_norm["target"].fillna("").astype(str).str.strip()
        incidents_norm["incident_name_norm"] = incidents_norm["incident_name"].map(normalize_text)
        incidents_norm["incident_slug"] = incidents_norm["incident_name"].map(normalize_text)
        incidents_norm["protocol_slug"] = incidents_norm["protocol_slug_guess"].map(normalize_text)
        incidents_norm["attack_family_normalized"] = incidents_norm["attack_family"].map(normalize_attack_family)
        incidents_norm["loss_usd_numeric"] = incidents_norm["loss_usd"].map(coerce_float)
        incidents_norm["chain_normalized"] = ""
        incidents_norm["protocol_name"] = "Unknown"
        incidents_norm["protocol_key"] = incidents_norm["protocol_slug"].replace("", np.nan).fillna("unknown")
        incidents_norm["stable_case_id"] = ""
        incidents_norm["replay_match_method"] = ""
        incidents_norm["matched_replay_slug"] = ""

        matched_protocol_mask = incidents_norm["protocol_slug"].isin(protocol_by_slug.index)
        if matched_protocol_mask.any():
            matched = incidents_norm.loc[matched_protocol_mask, "protocol_slug"]
            incidents_norm.loc[matched_protocol_mask, "protocol_name"] = matched.map(protocol_by_slug["protocol_name"])
            incidents_norm.loc[matched_protocol_mask, "chain_normalized"] = matched.map(protocol_by_slug["chain_normalized"]).fillna("")
            incidents_norm.loc[matched_protocol_mask, "protocol_key"] = matched.map(protocol_by_slug["protocol_key"]).fillna(
                incidents_norm.loc[matched_protocol_mask, "protocol_key"]
            )

        replay_match_records: list[dict[str, Any]] = []
        used_incident_indices: set[int] = set()
        for _, replay_row in replay.iterrows():
            name_norm = normalize_text(replay_row.get("incident"))
            slug_norm = normalize_text(replay_row.get("slug"))
            mask = (
                incidents_norm["incident_name_norm"].eq(name_norm)
                | incidents_norm["protocol_slug"].eq(slug_norm)
                | incidents_norm["incident_slug"].eq(slug_norm)
            )
            candidates = incidents_norm.loc[mask].copy()
            best_idx = choose_best_incident_match(candidates, replay_row)
            matched = best_idx is not None and best_idx not in used_incident_indices
            replay_match_records.append(
                {
                    "stable_case_id": replay_row["stable_case_id"],
                    "replay_incident": replay_row["incident_name"],
                    "replay_slug": replay_row["incident_slug"],
                    "matched_incident_index": int(best_idx) if best_idx is not None else None,
                    "matched": bool(matched),
                }
            )
            if matched:
                used_incident_indices.add(int(best_idx))
                incidents_norm.at[best_idx, "stable_case_id"] = replay_row["stable_case_id"]
                incidents_norm.at[best_idx, "chain_normalized"] = replay_row["chain_normalized"]
                incidents_norm.at[best_idx, "replay_match_method"] = "name_or_slug_attack_loss"
                incidents_norm.at[best_idx, "matched_replay_slug"] = replay_row["incident_slug"]

        unmatched_mask = incidents_norm["stable_case_id"].eq("")
        incidents_norm.loc[unmatched_mask, "stable_case_id"] = incidents_norm.loc[unmatched_mask].apply(fallback_incident_case_id, axis=1)
        incidents_norm.loc[incidents_norm["incident_slug"].eq(""), "incident_slug"] = incidents_norm.loc[
            incidents_norm["incident_slug"].eq(""), "protocol_slug"
        ]
        incidents_norm.loc[incidents_norm["incident_slug"].eq(""), "incident_slug"] = incidents_norm.loc[
            incidents_norm["incident_slug"].eq(""), "incident_name_norm"
        ]
        incidents_norm.loc[incidents_norm["protocol_slug"].eq(""), "protocol_slug"] = incidents_norm.loc[
            incidents_norm["protocol_slug"].eq(""), "incident_slug"
        ]
        incidents_norm.drop(columns=["incident_name_norm"], inplace=True)

        safe_print("Computing summaries...")
        matched_case_ids = set(replay.loc[replay["stable_case_id"].isin(incidents_norm["stable_case_id"]), "stable_case_id"])
        join_summary = {
            "incident_rows": int(len(incidents_norm)),
            "replay_rows": int(len(replay)),
            "unique_incident_case_ids": int(incidents_norm["stable_case_id"].nunique()),
            "unique_replay_case_ids": int(replay["stable_case_id"].nunique()),
            "matched_case_ids": int(len(matched_case_ids)),
            "incident_case_ids_without_replay": int((~incidents_norm["stable_case_id"].isin(replay["stable_case_id"])).sum()),
            "replay_case_ids_without_incident": int((~replay["stable_case_id"].isin(incidents_norm["stable_case_id"])).sum()),
        }
        join_summary["incident_join_coverage_rate"] = round(
            join_summary["matched_case_ids"] / max(join_summary["unique_incident_case_ids"], 1), 6
        )
        join_summary["replay_join_coverage_rate"] = round(
            join_summary["matched_case_ids"] / max(join_summary["unique_replay_case_ids"], 1), 6
        )

        row_counts = {
            "incidents_source": int(len(incidents)),
            "protocols_source": int(len(protocols)),
            "replay_results_source": int(len(replay_results)),
            "blocker_matrix_source": int(len(blocker_matrix)),
            "counterfactual_groups_source": int(len(counterfactual)),
            "cleaned_incidents": int(len(incidents_norm)),
            "cleaned_replay_results": int(len(replay)),
            "cleaned_blocker_matrix": int(len(blocker)),
            "cleaned_counterfactual_groups": int(len(counter)),
        }

        expected_count_checks = {}
        for expected_key, actual_key in [("incident_rows", "incidents_source"), ("protocol_rows", "protocols_source")]:
            expected = documented_counts.get(expected_key)
            if expected is not None:
                expected_count_checks[expected_key] = {
                    "expected": expected,
                    "actual": row_counts[actual_key],
                    "matches": expected == row_counts[actual_key],
                }

        outcome_counts = {
            str(key): int(value)
            for key, value in replay["normalized_outcome"].fillna("unknown").value_counts(dropna=False).sort_index().items()
        }
        blocker_category_counts = {
            str(key): int(value)
            for key, value in blocker["blocker_category"].fillna("unknown").value_counts(dropna=False).sort_index().items()
        }
        missingness_summary = {
            "incidents": summarize_missingness(
                incidents_norm,
                ["incident_name", "incident_slug", "protocol_slug", "protocol_name", "chain_normalized", "stable_case_id"],
            ),
            "replay_results": summarize_missingness(
                replay,
                ["incident_name", "incident_slug", "chain", "chain_normalized", "normalized_outcome", "blocker_category", "stable_case_id"],
            ),
        }

        cleaned_incident_path = task_dir / "cleaned_incident_table.csv"
        cleaned_replay_path = task_dir / "cleaned_replay_results.csv"
        cleaned_blocker_path = task_dir / "cleaned_blocker_matrix.csv"
        cleaned_counterfactual_path = task_dir / "cleaned_counterfactual_groups.csv"
        manifest_path = task_dir / "provenance_manifest.json"
        results_path = task_dir / "results.json"
        research_seed_path = task_dir / "research_seed.json"

        safe_print("Writing cleaned outputs...")
        incidents_norm.to_csv(cleaned_incident_path, index=False)
        replay.to_csv(cleaned_replay_path, index=False)
        blocker.to_csv(cleaned_blocker_path, index=False)
        counter.to_csv(cleaned_counterfactual_path, index=False)

        manifest = {
            "generated_at": now_iso(),
            "project_root": str(roots["project_root"]),
            "workspace_root": str(roots["workspace_root"]),
            "source_paths": {key: record.resolved_path for key, record in source_records.items()},
            "source_requests": {key: record.requested_path for key, record in source_records.items()},
            "sources": {
                key: {
                    "path": record.resolved_path,
                    "row_count": record.row_count,
                    "columns": record.columns,
                }
                for key, record in source_records.items()
            },
            "outputs": {
                "cleaned_incident_table": cleaned_incident_path.name,
                "cleaned_replay_results": cleaned_replay_path.name,
                "cleaned_blocker_matrix": cleaned_blocker_path.name,
                "cleaned_counterfactual_groups": cleaned_counterfactual_path.name,
                "provenance_manifest": manifest_path.name,
                "results": results_path.name,
            },
            "row_counts": row_counts,
            "documented_counts": documented_counts,
            "expected_count_checks": expected_count_checks,
            "required_columns_unresolved": unresolved_required,
            "column_mappings": {
                "incidents": {
                    "normalized_columns": list(incidents.columns),
                    "derived_columns": [
                        "incident_name",
                        "incident_slug",
                        "protocol_slug",
                        "protocol_name",
                        "protocol_key",
                        "chain_normalized",
                        "attack_family_normalized",
                        "loss_usd_numeric",
                        "stable_case_id",
                        "replay_match_method",
                        "matched_replay_slug",
                    ],
                },
                "protocols": {
                    "normalized_columns": list(protocols.columns),
                    "derived_columns": ["protocol_slug", "protocol_name", "protocol_key", "chain_normalized"],
                },
                "replay_results": {
                    "normalized_columns": list(replay_results.columns),
                    "derived_columns": [
                        "incident_name",
                        "incident_slug",
                        "chain_normalized",
                        "stable_case_id",
                        "normalized_outcome",
                        "blocker_category",
                        "verified_bool",
                        "attack_family_normalized",
                        "loss_usd_numeric",
                        "fork_block_numeric",
                        "duration_seconds_numeric",
                        "returncode_numeric",
                    ],
                },
                "replay_blocker_matrix": {
                    "normalized_columns": list(blocker_matrix.columns),
                    "derived_columns": [
                        "incident_name",
                        "incident_slug",
                        "chain_normalized",
                        "stable_case_id",
                        "blocker_category",
                        "verified_bool",
                    ],
                },
                "counterfactual_groups": {
                    "normalized_columns": list(counterfactual.columns),
                    "derived_columns": ["blocker_category"]
                    + [f"{column}_numeric" for column in counterfactual.columns if column != "blocker_type" and not column.startswith("note")],
                },
            },
            "join_summary": join_summary,
            "missingness_summary": missingness_summary,
            "parse_warnings": warnings,
            "match_audit": replay_match_records,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")

        research_seed = maybe_create_research_seed(join_summary, outcome_counts)
        if research_seed is not None:
            research_seed_path.write_text(json.dumps(research_seed, indent=2, sort_keys=True), encoding="utf-8")

        results.update(
            {
                "status": "success",
                "inputs_found": {key: record.found for key, record in source_records.items()},
                "row_counts": row_counts,
                "expected_count_checks": expected_count_checks,
                "join_summary": join_summary,
                "missingness_summary": missingness_summary,
                "outcome_counts": outcome_counts,
                "blocker_category_counts": blocker_category_counts,
                "outputs": manifest["outputs"],
                "parse_warning_count": len(warnings),
                "parse_warnings": warnings,
            }
        )
        if research_seed is not None:
            results["research_seed"] = research_seed
        results_path.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")

        safe_print("Completed successfully.")
        safe_print(f"Incident/replay matched case ids: {join_summary['matched_case_ids']}/{join_summary['unique_replay_case_ids']}")
        return 0
    except Exception as exc:
        results["error"] = f"{type(exc).__name__}: {exc}"
        results["parse_warnings"] = warnings
        (task_dir / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
        safe_print(results["error"], file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())