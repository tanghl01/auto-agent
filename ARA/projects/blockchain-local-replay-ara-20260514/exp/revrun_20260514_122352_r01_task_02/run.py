from __future__ import annotations

import csv
import json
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


from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


@dataclass
class Paths:
    task_dir: Path
    local_project_root: Path
    auto_research_root: Path
    workspace_root: Path
    local_task_01_dirs: list[Path]
    local_task_02_dirs: list[Path]
    pilot_task_01_dir: Path
    pilot_task_03_dir: Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require_exists(path: Path, label: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Missing required {label}: {path}")
    return path


def find_ancestor_by_name(path: Path, name: str) -> Path | None:
    for candidate in [path] + list(path.parents):
        if candidate.name == name:
            return candidate
    return None


def first_existing_path(candidates: list[Path], label: str) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Missing required {label}; checked: {', '.join(str(path) for path in candidates)}")


def derive_paths(script_path: Path) -> Paths:
    task_dir = script_path.resolve().parent
    local_project_root = next(
        (
            candidate
            for candidate in [task_dir] + list(task_dir.parents)
            if candidate.name.startswith("blockchain-local-replay-") and (candidate / "exp").exists()
        ),
        None,
    )
    if local_project_root is None:
        raise RuntimeError("Could not derive local project root from __file__.")

    auto_research_root = find_ancestor_by_name(task_dir, "auto-research-agent")
    if auto_research_root is None:
        raise RuntimeError("Could not derive auto-research-agent root from __file__.")

    workspace_root = auto_research_root.parent
    local_task_01_dirs = [task_dir.parent / "revrun_20260514_122352_r01_task_01", task_dir.parent / "task_01"]
    local_task_02_dirs = [task_dir.parent / "task_02", task_dir.parent / "revrun_20260514_122352_r01_task_02"]

    first_existing_path(local_task_01_dirs, "local task_01 directory")
    first_existing_path(local_task_02_dirs, "local task_02 directory")
    pilot_task_01_dir = auto_research_root / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01"
    pilot_task_03_dir = auto_research_root / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03"

    require_exists(pilot_task_01_dir, "pilot task_01 directory")
    require_exists(pilot_task_03_dir, "pilot task_03 directory")

    return Paths(
        task_dir=task_dir,
        local_project_root=local_project_root,
        auto_research_root=auto_research_root,
        workspace_root=workspace_root,
        local_task_01_dirs=local_task_01_dirs,
        local_task_02_dirs=local_task_02_dirs,
        pilot_task_01_dir=pilot_task_01_dir,
        pilot_task_03_dir=pilot_task_03_dir,
    )


def resolve_from_dirs(directories: list[Path], relative_name: str, label: str) -> Path:
    candidates = [directory / relative_name for directory in directories]
    return first_existing_path(candidates, label)


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]
        return list(reader.fieldnames or []), rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: stringify(row.get(name)) for name in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(make_json_safe(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def make_json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): make_json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [make_json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [make_json_safe(v) for v in value]
    return value


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 6)


def discover_schema(paths: Paths) -> dict[str, list[str]]:
    schema: dict[str, list[str]] = {}
    targets = {
        "normalized_cases_csv": resolve_from_dirs(paths.local_task_01_dirs, "normalized_cases.csv", "normalized_cases.csv"),
        "per_incident_evidence_table_csv": resolve_from_dirs(paths.local_task_01_dirs, "per_incident_evidence_table.csv", "per_incident_evidence_table.csv"),
        "baseline_metadata_table_csv": resolve_from_dirs(paths.local_task_02_dirs, "baseline_metadata_table.csv", "baseline_metadata_table.csv"),
        "replay_results_csv": paths.pilot_task_01_dir / "replay_results.csv",
        "replay_blocker_matrix_csv": paths.pilot_task_01_dir / "replay_blocker_matrix.csv",
        "counterfactual_blockers_csv": paths.pilot_task_03_dir / "table_replay_blockers_counterfactual.csv",
    }
    for key, path in targets.items():
        fieldnames, _ = read_csv_rows(require_exists(path, key))
        schema[key] = fieldnames
    return schema


def index_by(rows: list[dict[str, str]], key: str) -> dict[str, dict[str, str]]:
    indexed: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row.get(key, "").strip()
        if value:
            indexed[value] = row
    return indexed


def select_value(*values: Any, default: str = "") -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return default


def canonical_blocker(row: dict[str, str]) -> str:
    blocker = select_value(
        row.get("blocker", ""),
        row.get("report_blocker", ""),
        row.get("metadata_reason_codes", ""),
    )
    return blocker if blocker else "none"


def l1_supported(row: dict[str, str], metadata_row: dict[str, str] | None) -> bool:
    candidates = [
        metadata_row.get("credible_under_metadata_only", "") if metadata_row else "",
        row.get("metadata_passed", ""),
        row.get("metadata_status", ""),
    ]
    for value in candidates:
        parsed = parse_bool(value)
        if parsed is not None:
            return parsed
        if str(value).strip().lower() == "passed":
            return True
    return False


def l2_supported(row: dict[str, str], blocker_row: dict[str, str] | None, metadata_row: dict[str, str] | None) -> bool:
    candidates = [
        blocker_row.get("has_replay_test", "") if blocker_row else "",
        metadata_row.get("has_replay_test", "") if metadata_row else "",
        row.get("has_replay_test", ""),
    ]
    for value in candidates:
        parsed = parse_bool(value)
        if parsed is not None:
            return parsed
    return bool(select_value(row.get("replay_test", ""), row.get("test_path", "")))


def l3_supported(row: dict[str, str], replay_row: dict[str, str] | None, blocker_row: dict[str, str] | None) -> bool:
    for value in [
        replay_row.get("verified", "") if replay_row else "",
        blocker_row.get("verified", "") if blocker_row else "",
        row.get("verified", ""),
    ]:
        parsed = parse_bool(value)
        if parsed is not None:
            return parsed
    return str(select_value(replay_row.get("status", "") if replay_row else "", row.get("status", ""))).strip().lower() == "verified"


def protocol_label(l1: bool, l2: bool, l3: bool) -> str:
    if l3:
        return "L3_replay_verified"
    if l2:
        return "L2_harness_only"
    if l1:
        return "L1_metadata_only"
    return "unsupported"


def next_level_blocker(l1: bool, l2: bool, l3: bool, row: dict[str, str], blocker_row: dict[str, str] | None) -> str:
    if not l1:
        return canonical_blocker(row)
    if not l2:
        return "replay_test_not_implemented"
    if not l3:
        return canonical_blocker(blocker_row or row)
    return "none"


def blocker_family(blocker: str, counterfactual_rows: list[dict[str, str]]) -> str:
    if blocker in {"", "none"}:
        return "none"
    mapping = {
        "archive_state_unavailable": "historical_state",
        "replay_assertion_or_execution_failure": "execution_divergence",
        "replay_test_not_implemented": "missing_harness",
        "non_evm_harness_required": "non_evm_harness",
    }
    if blocker in mapping:
        return mapping[blocker]
    known = {row.get("blocker_type", "").strip(): row.get("blocker_type", "").strip() for row in counterfactual_rows}
    return mapping.get(blocker, known.get(blocker, blocker))


def build_transition_rows(
    normalized_rows: list[dict[str, str]],
    metadata_index: dict[str, dict[str, str]],
    replay_index: dict[str, dict[str, str]],
    blocker_index: dict[str, dict[str, str]],
    counterfactual_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source_row in normalized_rows:
        case_id = source_row.get("case_id", "").strip()
        metadata_row = metadata_index.get(case_id)
        replay_row = replay_index.get(case_id)
        blocker_row = blocker_index.get(case_id)

        l1 = l1_supported(source_row, metadata_row)
        l2 = l2_supported(source_row, blocker_row, metadata_row)
        l3 = l3_supported(source_row, replay_row, blocker_row)

        ladder_state = protocol_label(l1, l2, l3)
        blocker = next_level_blocker(l1, l2, l3, source_row, blocker_row)
        blocker_class = blocker_family(blocker, counterfactual_rows)

        rows.append(
            {
                "case_id": case_id,
                "incident_name": source_row.get("incident_name", ""),
                "slug": source_row.get("slug", ""),
                "chain": source_row.get("chain", ""),
                "attack_family": source_row.get("attack_family", ""),
                "metadata_only_status": "supported" if l1 else "not_supported",
                "harness_only_status": "supported" if l2 else "not_supported",
                "replay_backed_status": "supported" if l3 else "not_supported",
                "highest_supported_protocol": ladder_state,
                "metadata_to_harness_change": "promoted_or_retained" if l2 and l1 else "blocked_at_l1",
                "harness_to_replay_change": "retained" if l3 and l2 else ("reclassified_downward" if l2 and not l3 else "not_applicable"),
                "reclassified_downward_by_replay": l2 and not l3,
                "ceiling_level": ladder_state if ladder_state != "unsupported" else "unsupported",
                "next_level_blocker": blocker,
                "next_level_blocker_class": blocker_class,
                "source_status": source_row.get("status", ""),
                "source_blocker": canonical_blocker(source_row),
                "verified": parse_bool(source_row.get("verified", "")) is True,
            }
        )
    rows.sort(key=lambda row: (row["highest_supported_protocol"], row["incident_name"]))
    return rows


def build_level_metrics(transition_rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(transition_rows)
    l1_count = sum(row["metadata_only_status"] == "supported" for row in transition_rows)
    l2_count = sum(row["harness_only_status"] == "supported" for row in transition_rows)
    l3_count = sum(row["replay_backed_status"] == "supported" for row in transition_rows)
    l1_to_l3_drops = [row["case_id"] for row in transition_rows if row["metadata_only_status"] == "supported" and row["replay_backed_status"] != "supported"]
    l2_to_l3_drops = [row["case_id"] for row in transition_rows if row["harness_only_status"] == "supported" and row["replay_backed_status"] != "supported"]
    only_l1_cases = [row["case_id"] for row in transition_rows if row["highest_supported_protocol"] == "L1_metadata_only"]
    only_l2_cases = [row["case_id"] for row in transition_rows if row["highest_supported_protocol"] == "L2_harness_only"]
    l3_cases = [row["case_id"] for row in transition_rows if row["highest_supported_protocol"] == "L3_replay_verified"]

    return {
        "denominator_incidents": total,
        "levels": {
            "L1_metadata_only": {
                "supported_count": l1_count,
                "supported_proportion": pct(l1_count, total),
            },
            "L2_harness_only": {
                "supported_count": l2_count,
                "supported_proportion": pct(l2_count, total),
            },
            "L3_archive_backed_replay": {
                "supported_count": l3_count,
                "supported_proportion": pct(l3_count, total),
            },
        },
        "reclassification_deltas": {
            "L1_to_L2_supported_delta": l2_count - l1_count,
            "L2_to_L3_supported_delta": l3_count - l2_count,
            "L1_to_L3_supported_delta": l3_count - l1_count,
            "reclassified_downward_by_replay_count": len(l2_to_l3_drops),
            "reclassified_downward_by_replay_proportion_of_l2": pct(len(l2_to_l3_drops), l2_count),
            "l1_supported_but_not_l3_count": len(l1_to_l3_drops),
            "l1_supported_but_not_l3_proportion": pct(len(l1_to_l3_drops), total),
            "only_l1_case_count": len(only_l1_cases),
            "only_l2_case_count": len(only_l2_cases),
            "l3_case_count": len(l3_cases),
            "reclassified_case_ids": l2_to_l3_drops,
        },
    }


def build_blocker_ceiling_summary(transition_rows: list[dict[str, Any]], counterfactual_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    counterfactual_index = {row.get("blocker_type", "").strip(): row for row in counterfactual_rows}
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in transition_rows:
        highest = row["highest_supported_protocol"]
        blocker = row["next_level_blocker"]
        if highest == "L3_replay_verified":
            blocker = "none"
        groups[(highest, blocker)].append(row)

    summary_rows: list[dict[str, Any]] = []
    total = len(transition_rows)
    order = {"L1_metadata_only": 1, "L2_harness_only": 2, "L3_replay_verified": 3, "unsupported": 4}
    for (highest, blocker), rows in sorted(groups.items(), key=lambda item: (order.get(item[0][0], 99), item[0][1])):
        blocker_class = blocker_family(blocker, counterfactual_rows)
        cf_row = counterfactual_index.get(blocker_class, {})
        summary_rows.append(
            {
                "ceiling_level": highest,
                "blocker": blocker,
                "blocker_class": blocker_class,
                "incident_count": len(rows),
                "incident_proportion": pct(len(rows), total),
                "incident_names": "; ".join(sorted(row["incident_name"] for row in rows)),
                "counterfactual_observed_blocker_count": cf_row.get("observed_blocker_count", ""),
                "counterfactual_rpc_fixed_count": cf_row.get("rpc_fixed_counterfactual_count", ""),
                "counterfactual_note": cf_row.get("note", ""),
            }
        )
    return summary_rows


def build_guardrails(transition_rows: list[dict[str, Any]], level_metrics: dict[str, Any], blocker_summary: list[dict[str, Any]]) -> dict[str, Any]:
    confirmatory_case_ids = [row["case_id"] for row in transition_rows if row["replay_backed_status"] == "supported"]
    descriptive_harness_case_ids = [row["case_id"] for row in transition_rows if row["harness_only_status"] == "supported" and row["replay_backed_status"] != "supported"]
    descriptive_metadata_only_case_ids = [row["case_id"] for row in transition_rows if row["harness_only_status"] != "supported" and row["metadata_only_status"] == "supported"]
    downward_rows = [row for row in transition_rows if row["reclassified_downward_by_replay"]]

    blocker_counts = Counter(row["next_level_blocker"] for row in transition_rows if row["next_level_blocker"] != "none")
    confirmatory_claims = [
        {
            "claim_id": "l3_replay_supported_incidents",
            "scope": "incident-level",
            "status": "confirmatory",
            "statement": "Only archive-backed replay verified incidents should support confirmatory causal claims.",
            "supported_case_ids": confirmatory_case_ids,
            "supported_count": len(confirmatory_case_ids),
        }
    ]
    descriptive_claims = [
        {
            "claim_id": "metadata_or_harness_only_incidents",
            "scope": "incident-level",
            "status": "descriptive_only",
            "statement": "Incidents without L3 verification should be described as cataloged or partially implemented, not confirmatorily reproduced.",
            "metadata_only_case_ids": descriptive_metadata_only_case_ids,
            "harness_only_case_ids": descriptive_harness_case_ids,
        },
        {
            "claim_id": "baseline_gap_summary",
            "scope": "study-level",
            "status": "descriptive_only",
            "statement": "Stopping at metadata-only or harness-only evidence would materially overstate supported incidents relative to replay-backed evidence.",
            "supported_counts": {
                "L1": level_metrics["levels"]["L1_metadata_only"]["supported_count"],
                "L2": level_metrics["levels"]["L2_harness_only"]["supported_count"],
                "L3": level_metrics["levels"]["L3_archive_backed_replay"]["supported_count"],
            },
            "downward_reclassifications": [row["case_id"] for row in downward_rows],
        },
    ]
    explicit_guardrails = [
        "Treat L1 metadata-only incidents as descriptive inventory evidence only.",
        "Treat L2 harness-only incidents as implementation evidence, not successful replay evidence.",
        "Reserve confirmatory causal wording for L3 replay-verified incidents only.",
        "Name blocker classes explicitly when an incident fails to progress to the next evidence level.",
    ]
    return {
        "generated_at": utc_now(),
        "confirmatory_claims": confirmatory_claims,
        "descriptive_claims": descriptive_claims,
        "explicit_guardrails": explicit_guardrails,
        "reclassification_examples": [
            {
                "case_id": row["case_id"],
                "incident_name": row["incident_name"],
                "from_protocol": "L2_harness_only",
                "to_protocol": "L3_archive_backed_replay",
                "change": "reclassified_downward",
                "reason": row["next_level_blocker"],
            }
            for row in downward_rows
        ],
        "blocker_frequency_excerpt": dict(sorted(blocker_counts.items())),
        "ceiling_summary_excerpt": blocker_summary,
    }


def maybe_build_research_seed(transition_rows: list[dict[str, Any]], level_metrics: dict[str, Any]) -> dict[str, Any] | None:
    l2_count = level_metrics["levels"]["L2_harness_only"]["supported_count"]
    l3_count = level_metrics["levels"]["L3_archive_backed_replay"]["supported_count"]
    dropped = [row for row in transition_rows if row["reclassified_downward_by_replay"]]
    if l2_count <= 0 or not dropped or l3_count >= l2_count:
        return None
    return {
        "title": "Harness availability overstates support relative to replay verification",
        "summary": f"{len(dropped)} of {l2_count} harness-supported incidents are downgraded once archive-backed replay is required.",
        "seed_type": "negative_result",
        "trigger": "Explicit baseline ladder comparison showed materially fewer supported incidents at L3 than at L2.",
        "follow_up_questions": [
            "How often do archive-state access problems versus execution divergence explain L2 to L3 downgrades in a larger incident set?",
            "Can replay harness design be scored for likely divergence risk before costly archive-backed execution?",
        ],
        "tags": ["baseline", "evidence-ladder", "replay", "blockchain-security"],
        "confidence": "high",
        "evidence_paths": [
            "evidence_ladder_transition_table.csv",
            "evidence_ladder_baseline_metrics.json",
            "blocker_ceiling_summary.csv",
        ],
    }


def main() -> int:
    try:
        safe_print("Resolving task inputs...")
        paths = derive_paths(Path(__file__))

        normalized_cases_path = resolve_from_dirs(paths.local_task_01_dirs, "normalized_cases.csv", "normalized_cases.csv")
        baseline_metadata_path = resolve_from_dirs(paths.local_task_02_dirs, "baseline_metadata_table.csv", "baseline_metadata_table.csv")
        replay_results_path = require_exists(paths.pilot_task_01_dir / "replay_results.csv", "replay_results.csv")
        replay_blocker_matrix_path = require_exists(paths.pilot_task_01_dir / "replay_blocker_matrix.csv", "replay_blocker_matrix.csv")
        counterfactual_blockers_path = require_exists(paths.pilot_task_03_dir / "table_replay_blockers_counterfactual.csv", "table_replay_blockers_counterfactual.csv")

        schema = discover_schema(paths)
        safe_print("Reading incident tables...")
        _, normalized_rows = read_csv_rows(normalized_cases_path)
        _, metadata_rows = read_csv_rows(baseline_metadata_path)
        _, replay_rows = read_csv_rows(replay_results_path)
        _, blocker_rows = read_csv_rows(replay_blocker_matrix_path)
        _, counterfactual_rows = read_csv_rows(counterfactual_blockers_path)

        metadata_index = index_by(metadata_rows, "case_id")
        replay_index = index_by(replay_rows, "incident")
        replay_index.update(index_by(replay_rows, "slug"))
        blocker_index = index_by(blocker_rows, "incident")
        blocker_index.update(index_by(blocker_rows, "slug"))

        replay_case_index: dict[str, dict[str, str]] = {}
        blocker_case_index: dict[str, dict[str, str]] = {}
        for row in normalized_rows:
            case_id = row.get("case_id", "").strip()
            slug = row.get("slug", "").strip()
            incident = row.get("incident_name", "").strip()
            if slug and slug in replay_index:
                replay_case_index[case_id] = replay_index[slug]
            elif incident and incident in replay_index:
                replay_case_index[case_id] = replay_index[incident]
            if slug and slug in blocker_index:
                blocker_case_index[case_id] = blocker_index[slug]
            elif incident and incident in blocker_index:
                blocker_case_index[case_id] = blocker_index[incident]

        safe_print("Computing evidence ladder transitions...")
        transition_rows = build_transition_rows(
            normalized_rows=normalized_rows,
            metadata_index=metadata_index,
            replay_index=replay_case_index,
            blocker_index=blocker_case_index,
            counterfactual_rows=counterfactual_rows,
        )
        level_metrics = build_level_metrics(transition_rows)
        blocker_summary = build_blocker_ceiling_summary(transition_rows, counterfactual_rows)
        guardrails = build_guardrails(transition_rows, level_metrics, blocker_summary)
        research_seed = maybe_build_research_seed(transition_rows, level_metrics)

        transition_path = paths.task_dir / "evidence_ladder_transition_table.csv"
        blocker_summary_path = paths.task_dir / "blocker_ceiling_summary.csv"
        metrics_path = paths.task_dir / "evidence_ladder_baseline_metrics.json"
        guardrails_path = paths.task_dir / "descriptive_claim_guardrails.json"
        results_path = paths.task_dir / "results.json"

        write_csv(
            transition_path,
            transition_rows,
            [
                "case_id",
                "incident_name",
                "slug",
                "chain",
                "attack_family",
                "metadata_only_status",
                "harness_only_status",
                "replay_backed_status",
                "highest_supported_protocol",
                "metadata_to_harness_change",
                "harness_to_replay_change",
                "reclassified_downward_by_replay",
                "ceiling_level",
                "next_level_blocker",
                "next_level_blocker_class",
                "source_status",
                "source_blocker",
                "verified",
            ],
        )
        write_csv(
            blocker_summary_path,
            blocker_summary,
            [
                "ceiling_level",
                "blocker",
                "blocker_class",
                "incident_count",
                "incident_proportion",
                "incident_names",
                "counterfactual_observed_blocker_count",
                "counterfactual_rpc_fixed_count",
                "counterfactual_note",
            ],
        )

        baseline_metrics = {
            "generated_at": utc_now(),
            "denominator_incidents": len(transition_rows),
            "inputs": {
                "normalized_cases_csv": str(normalized_cases_path),
                "baseline_metadata_table_csv": str(baseline_metadata_path),
                "replay_results_csv": str(replay_results_path),
                "replay_blocker_matrix_csv": str(replay_blocker_matrix_path),
                "counterfactual_blockers_csv": str(counterfactual_blockers_path),
            },
            "discovered_schema": schema,
            "metrics": level_metrics,
            "ceiling_counts": dict(Counter(row["highest_supported_protocol"] for row in transition_rows)),
            "blocker_counts_to_next_level": dict(
                sorted(Counter(row["next_level_blocker"] for row in transition_rows if row["next_level_blocker"] != "none").items())
            ),
            "explicit_reclassification_examples": [
                {
                    "case_id": row["case_id"],
                    "incident_name": row["incident_name"],
                    "from": "L2_harness_only",
                    "to": "below_L3",
                    "blocker": row["next_level_blocker"],
                }
                for row in transition_rows
                if row["reclassified_downward_by_replay"]
            ],
        }
        write_json(metrics_path, baseline_metrics)
        write_json(guardrails_path, guardrails)

        results = {
            "status": "ok",
            "generated_at": utc_now(),
            "task": "baseline_ladder_comparison",
            "tracked_incident_count": len(transition_rows),
            "supported_counts": {
                "L1_metadata_only": level_metrics["levels"]["L1_metadata_only"]["supported_count"],
                "L2_harness_only": level_metrics["levels"]["L2_harness_only"]["supported_count"],
                "L3_archive_backed_replay": level_metrics["levels"]["L3_archive_backed_replay"]["supported_count"],
            },
            "reclassified_downward_by_replay_count": level_metrics["reclassification_deltas"]["reclassified_downward_by_replay_count"],
            "outputs": {
                "evidence_ladder_baseline_metrics_json": str(metrics_path.name),
                "evidence_ladder_transition_table_csv": str(transition_path.name),
                "blocker_ceiling_summary_csv": str(blocker_summary_path.name),
                "descriptive_claim_guardrails_json": str(guardrails_path.name),
            },
            "research_seed": research_seed,
        }
        write_json(results_path, results)

        if research_seed is not None:
            write_json(paths.task_dir / "research_seed.json", research_seed)

        safe_print("Completed baseline ladder comparison.")
        safe_print(f"L1/L2/L3 supported counts: {results['supported_counts']}")
        safe_print(f"Replay downward reclassifications: {results['reclassified_downward_by_replay_count']}")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())