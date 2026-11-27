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
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


try:
    import pandas as pd  # type: ignore
except Exception:
    pd = None


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT
EXTERNAL_ROOT = Path("/home/biostar/work/projects/blockchain-security")

INPUT_PATHS = {
    "replay_results_csv": EXTERNAL_ROOT / "data/processed/replay_results.csv",
    "replay_blocker_matrix_csv": EXTERNAL_ROOT / "data/processed/replay_blocker_matrix.csv",
    "replay_report_md": EXTERNAL_ROOT / "reports/27_replay_verification_results.md",
    "archive_report_md": EXTERNAL_ROOT / "reports/26_archive_rpc_validation_attempts.md",
    "shortlist_report_md": EXTERNAL_ROOT / "reports/19_phase2_batch1_incident_shortlist.md",
    "deeper_plan_md": EXTERNAL_ROOT / "reports/28_deeper_replay_experiment_plan.md",
    "progress_note_md": EXTERNAL_ROOT / "reports/25_phase2_progress_note.md",
}

OUTPUT_NORMALIZED = ROOT / "normalized_cases.csv"
OUTPUT_LOGS = ROOT / "parsed_logs.json"
OUTPUT_QUALITY = ROOT / "data_quality_report.json"
OUTPUT_RESULTS = ROOT / "results.json"
OUTPUT_RESEARCH_SEED = ROOT / "research_seed.json"


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text.lower())
    text = re.sub(r"\s+", " ", text).strip()
    return text


def slugify(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text


def alias_slugs(name: str, existing_slug: str | None = None) -> set[str]:
    aliases = set()
    canonical = slugify(name)
    if canonical:
        aliases.add(canonical)
        aliases.add(canonical.replace("-and-", "-"))
    normalized = normalize_text(name)
    replacements = {
        "bonqdao allianceblock": "bonqdao-allianceblock",
        "fei protocol rari capital": "fei-rari",
    }
    if normalized in replacements:
        aliases.add(replacements[normalized])
    if existing_slug:
        aliases.add(existing_slug)
    return {alias for alias in aliases if alias}


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def discover_available_columns(path: Path) -> list[str]:
    rows = read_csv_rows(path)
    return list(rows[0].keys()) if rows else []


def parse_markdown_table(text: str) -> list[dict[str, str]]:
    lines = [line.rstrip() for line in text.splitlines()]
    tables: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line.strip().startswith("|") and line.strip().endswith("|"):
            current.append(line)
        else:
            if current:
                tables.append(current)
                current = []
    if current:
        tables.append(current)

    parsed: list[dict[str, str]] = []
    for table in tables:
        if len(table) < 2:
            continue
        header = [cell.strip() for cell in table[0].strip("|").split("|")]
        divider = table[1]
        if set(divider.replace("|", "").replace("-", "").replace(":", "").strip()):
            continue
        for row_line in table[2:]:
            cells = [cell.strip() for cell in row_line.strip("|").split("|")]
            if len(cells) < len(header):
                cells.extend([""] * (len(header) - len(cells)))
            parsed.append({header[i]: cells[i] for i in range(len(header))})
    return parsed


def parse_bullet_value_map(section_text: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for line in section_text.splitlines():
        match = re.match(r"-\s+([^:]+):\s+`?(.*?)`?\s*$", line.strip())
        if match:
            mapping[match.group(1).strip()] = match.group(2).strip()
    return mapping


@dataclass
class SourceValue:
    value: Any
    source: str


@dataclass
class CaseRecord:
    case_id: str
    fields: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: defaultdict(list))

    def set_field(self, name: str, value: Any, source: str, overwrite: bool = True) -> None:
        if value is None:
            return
        if isinstance(value, str) and not value.strip():
            return
        if not overwrite and name in self.fields and self.fields[name] not in {None, ""}:
            return
        self.fields[name] = value
        self.provenance[name].append({"source": source, "value": value})

    def append_list_field(self, name: str, values: Iterable[Any], source: str) -> None:
        cleaned = []
        for value in values:
            if value is None:
                continue
            text = str(value).strip()
            if text:
                cleaned.append(text)
        if not cleaned:
            return
        existing = self.fields.get(name, [])
        if not isinstance(existing, list):
            existing = [existing] if existing not in {None, ""} else []
        for item in cleaned:
            if item not in existing:
                existing.append(item)
                self.provenance[name].append({"source": source, "value": item})
        self.fields[name] = existing


def load_shortlist(shortlist_path: Path) -> list[dict[str, Any]]:
    tables = parse_markdown_table(read_text(shortlist_path))
    selected: list[dict[str, Any]] = []
    for row in tables:
        if "Target" not in row or "Incident ID" not in row:
            continue
        incident_id = row["Incident ID"].strip().strip("`")
        target = row["Target"].strip()
        date = row.get("Date", "").strip()
        family = row.get("Family", "").strip()
        loss = row.get("Loss USD", "").replace(",", "").strip()
        selected.append(
            {
                "incident_name": target,
                "canonical_name": target,
                "case_id": incident_id,
                "incident_date": date,
                "attack_family": family,
                "loss_usd": float(loss) if loss else None,
                "reference_url": row.get("Reference", "").strip(),
                "shortlist_rank": int(row["Rank"].strip()) if row.get("Rank", "").strip().isdigit() else None,
            }
        )
    return selected


def load_event_cards(events_dir: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for path in sorted(events_dir.glob("*.md")):
        text = read_text(path)
        title_match = re.search(r"^# Incident Card - (.+)$", text, re.MULTILINE)
        meta_match = re.search(r"## Metadata\s*(.*?)\n## ", text, re.DOTALL)
        replay_match = re.search(r"## Replay Plan\s*(.*?)\n## ", text, re.DOTALL)
        notes_match = re.search(r"## Sandbox Experiment Notes\s*(.*)$", text, re.DOTALL)
        metadata = parse_bullet_value_map(meta_match.group(1) if meta_match else "")
        replay_plan = replay_match.group(1) if replay_match else ""
        notes = parse_bullet_value_map(notes_match.group(1) if notes_match else "")
        fork_match = re.search(r"^\s*5\.\s+Fork Block Number:\s*`?([0-9]+)`?\s*$", replay_plan, re.MULTILINE)
        result[path.stem] = {
            "path": str(path),
            "title": title_match.group(1).strip() if title_match else path.stem,
            "incident_id": metadata.get("Incident ID", "").strip("`"),
            "incident_date": metadata.get("Date", "").strip("`"),
            "attack_family": metadata.get("Attack Family", "").strip("`"),
            "attack_method_raw": metadata.get("Attack Method (raw)", "").strip("`"),
            "loss_usd": float(metadata["Estimated Loss"].strip("`").replace("$", "")) if metadata.get("Estimated Loss") else None,
            "reference_url": metadata.get("Reference URL", ""),
            "protocol_slug_guess": metadata.get("Protocol Slug Guess", "").strip("`"),
            "fork_block": int(fork_match.group(1)) if fork_match else None,
            "poc_status": notes.get("PoC status", ""),
            "repro_command": notes.get("Repro command", ""),
            "defense_patch_idea": notes.get("Defense patch idea", ""),
            "residual_risk": notes.get("Residual risk after patch", ""),
        }
    return result


def extract_section(text: str, heading: str) -> str:
    pattern = rf"## {re.escape(heading)}\s*(.*?)(?=\n## |\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else ""


def parse_completed_replay_candidates(progress_note_path: Path) -> set[str]:
    text = read_text(progress_note_path)
    section = extract_section(text, "Completed replay candidates")
    names = set()
    for line in section.splitlines():
        match = re.match(r"\d+\.\s+(.+)", line.strip())
        if match:
            names.add(match.group(1).strip())
    return names


def parse_archive_report(archive_path: Path) -> dict[str, dict[str, Any]]:
    text = read_text(archive_path)
    entries: dict[str, dict[str, Any]] = {}
    for case_name in ("Lendf.Me", "BonqDAO"):
        section_match = re.search(rf"### {re.escape(case_name)}\s*(.*?)(?=\n### |\n## |\Z)", text, re.DOTALL)
        if not section_match:
            continue
        section = section_match.group(1)
        failure_modes: list[str] = []
        observed_match = re.search(r"Observed failure modes:\s*(.*?)(?=\nInterpretation:|\n## |\Z)", section, re.DOTALL)
        if observed_match:
            failure_modes = [
                item.strip()
                for item in re.findall(r"-\s+`?([^`\n]+?)`?\s*$", observed_match.group(1), re.MULTILINE)
                if item.strip()
            ]
        interpretation_lines = []
        interp_match = re.search(r"Interpretation:\s*(.*?)(?=\n## |\Z)", section, re.DOTALL)
        if interp_match:
            interpretation_lines = [line.strip("- ").strip() for line in interp_match.group(1).splitlines() if line.strip().startswith("-")]
        entries[normalize_text(case_name)] = {
            "archive_validation_attempted": True,
            "archive_failure_modes": failure_modes,
            "archive_interpretation": interpretation_lines,
        }
    return entries


def parse_deeper_plan(plan_path: Path) -> dict[str, dict[str, Any]]:
    text = read_text(plan_path)
    result: dict[str, dict[str, Any]] = {}
    table_rows = parse_markdown_table(text)
    for row in table_rows:
        if "Incident" in row and "Current blocker" in row:
            result[normalize_text(row["Incident"])] = {
                "plan_fork_block": int(row["Fork block"]) if row.get("Fork block", "").isdigit() else None,
                "plan_current_blocker": row.get("Current blocker", "").strip().strip("`"),
            }
    priority_section = extract_section(text, "Phase C: New Replay Implementations")
    priority_rank = 0
    for line in priority_section.splitlines():
        match = re.match(r"(\d+)\.\s+([^\:]+)", line.strip())
        if not match:
            continue
        priority_rank += 1
        raw_name = match.group(2).strip()
        normalized = normalize_text(raw_name)
        result.setdefault(normalized, {})
        result[normalized]["implementation_priority_rank"] = priority_rank
    return result


def infer_implementation_status(case_name: str, replay_results_row: dict[str, Any] | None, completed_candidates: set[str]) -> str:
    if replay_results_row:
        status = (replay_results_row.get("status") or "").strip()
        test_path = (replay_results_row.get("test_path") or "").strip()
        if status == "verified":
            return "implemented_verified"
        if status == "failed":
            return "implemented_failed"
        if status == "no_test":
            return "not_implemented"
        if test_path:
            return "implemented"
    if case_name in completed_candidates:
        return "implemented_candidate"
    return "not_implemented"


def relative_or_absolute(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except Exception:
        return str(path)


def parse_log_file(path: Path, project_base: Path) -> dict[str, Any]:
    text = read_text(path)
    lines = text.splitlines()
    lower_text = text.lower()
    status = "unknown"
    if "[pass]" in lower_text and "suite result: ok" in lower_text:
        status = "verified"
    elif "[fail:" in lower_text or "suite result: failed" in lower_text:
        status = "failed"

    suite_match = re.search(r"Ran \d+ tests? for ([^:\n]+):([^\n]+)", text)
    test_names = re.findall(r"\[(?:PASS|FAIL:[^\]]+)\]\s+([A-Za-z0-9_]+)\(", text)
    error_lines = [line.strip() for line in lines if "ERROR sharedbackend" in line]
    fail_reasons = re.findall(r"\[FAIL:\s*(.*?)\]\s+([A-Za-z0-9_]+)\(", text)
    block = {
        "path": relative_or_absolute(path, project_base),
        "absolute_path": str(path),
        "log_exists": True,
        "run_directory": path.parent.name,
        "incident_slug_from_log": path.name.replace(".replay.log", ""),
        "status": status,
        "test_path": suite_match.group(1).strip() if suite_match else "",
        "test_suite": suite_match.group(2).strip() if suite_match else "",
        "test_names": sorted(set(test_names)),
        "contains_metadata_test": any("metadata" in name.lower() for name in test_names),
        "contains_trace": "Traces:" in text,
        "contains_backtrace": "Backtrace:" in text,
        "error_lines": error_lines,
        "fail_reasons": [{"reason": reason.strip(), "test_name": test_name.strip()} for reason, test_name in fail_reasons],
        "signatures": [],
        "parsed_at": datetime.now(timezone.utc).isoformat(),
    }

    signatures: list[str] = []
    if "historical state" in lower_text and "not available" in lower_text:
        signatures.append("archive_state_unavailable")
    if "fork id not initialized" in lower_text:
        signatures.append("fork_not_initialized")
    if "safemath: subtraction overflow" in lower_text:
        signatures.append("assertion_or_execution_failure_safemath_overflow")
    if "vm.prank:" in lower_text:
        signatures.append("vm_prank_account_fetch_failure")
    if "database error" in lower_text:
        signatures.append("rpc_database_error")
    if status == "verified":
        signatures.append("verified_replay")
    block["signatures"] = sorted(set(signatures))
    return block


def build_log_index(reports_root: Path, project_base: Path) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    flat: list[dict[str, Any]] = []
    for path in sorted(reports_root.glob("replay_runs/*/*.replay.log")):
        parsed = parse_log_file(path, project_base)
        grouped[parsed["incident_slug_from_log"]].append(parsed)
        flat.append(parsed)
    return grouped, flat


def choose_latest_log(logs: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not logs:
        return None
    return sorted(logs, key=lambda item: item.get("run_directory", ""))[-1]


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return
    headers = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def maybe_load_with_pandas(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {"available": False, "columns": [], "shape": None}
    if pd is None:
        return info
    try:
        df = pd.read_csv(path)
        info["available"] = True
        info["columns"] = list(df.columns)
        info["shape"] = [int(df.shape[0]), int(df.shape[1])]
    except Exception as exc:
        info["error"] = str(exc)
    return info


def main() -> int:
    safe_print("Inspecting input artifacts...")
    missing_inputs = [name for name, path in INPUT_PATHS.items() if not path.exists()]
    if missing_inputs:
        payload = {
            "status": "error",
            "missing_inputs": missing_inputs,
            "checked_paths": {name: str(path) for name, path in INPUT_PATHS.items()},
        }
        OUTPUT_RESULTS.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        safe_print("Missing required inputs:", ", ".join(missing_inputs))
        return 1

    replay_results_columns = discover_available_columns(INPUT_PATHS["replay_results_csv"])
    replay_blocker_columns = discover_available_columns(INPUT_PATHS["replay_blocker_matrix_csv"])
    replay_results_rows = read_csv_rows(INPUT_PATHS["replay_results_csv"])
    replay_blocker_rows = read_csv_rows(INPUT_PATHS["replay_blocker_matrix_csv"])

    safe_print(f"Replay results columns: {replay_results_columns}")
    safe_print(f"Replay blocker columns: {replay_blocker_columns}")

    shortlist = load_shortlist(INPUT_PATHS["shortlist_report_md"])
    event_cards = load_event_cards(EXTERNAL_ROOT / "reports/events")
    archive_notes = parse_archive_report(INPUT_PATHS["archive_report_md"])
    deeper_plan = parse_deeper_plan(INPUT_PATHS["deeper_plan_md"])
    completed_candidates = parse_completed_replay_candidates(INPUT_PATHS["progress_note_md"])
    log_grouped, parsed_logs_flat = build_log_index(EXTERNAL_ROOT / "reports", EXTERNAL_ROOT)

    replay_by_slug = {row.get("slug", "").strip(): row for row in replay_results_rows if row.get("slug")}
    blocker_by_slug = {row.get("slug", "").strip(): row for row in replay_blocker_rows if row.get("slug")}
    shortlist_slug_set = set()

    cases: dict[str, CaseRecord] = {}
    unmatched_event_cards: list[str] = []

    safe_print("Normalizing shortlisted cases...")
    for item in shortlist:
        case_id = item["case_id"]
        case = CaseRecord(case_id=case_id)
        cases[case_id] = case
        canonical_name = item["canonical_name"]
        shortlist_aliases = alias_slugs(canonical_name)
        shortlist_slug = sorted(shortlist_aliases, key=len)[0]
        shortlist_slug_set.update(shortlist_aliases)

        case.set_field("case_id", case_id, "shortlist_report")
        case.set_field("canonical_name", canonical_name, "shortlist_report")
        case.set_field("canonical_slug", shortlist_slug, "shortlist_report")
        case.set_field("incident_name", item["incident_name"], "shortlist_report")
        case.set_field("incident_date", item["incident_date"], "shortlist_report")
        case.set_field("attack_family", item["attack_family"], "shortlist_report")
        case.set_field("loss_usd", item["loss_usd"], "shortlist_report")
        case.set_field("reference_url", item["reference_url"], "shortlist_report")
        case.set_field("shortlist_rank", item["shortlist_rank"], "shortlist_report")

        event_card = None
        for stem, payload in event_cards.items():
            if payload.get("incident_id") == case_id:
                event_card = payload
                break
        if event_card is None:
            for stem, payload in event_cards.items():
                if normalize_text(payload.get("title")) == normalize_text(canonical_name):
                    event_card = payload
                    break
        if event_card is None:
            unmatched_event_cards.append(canonical_name)
        else:
            case.set_field("event_card_path", relative_or_absolute(Path(event_card["path"]), EXTERNAL_ROOT), "event_card")
            case.set_field("attack_method_raw", event_card.get("attack_method_raw"), "event_card")
            case.set_field("protocol_slug_guess", event_card.get("protocol_slug_guess"), "event_card")
            case.set_field("fork_block", event_card.get("fork_block"), "event_card")
            case.set_field("repro_command", event_card.get("repro_command"), "event_card")
            case.set_field("event_card_poc_status", event_card.get("poc_status"), "event_card")
            case.set_field("defense_patch_idea", event_card.get("defense_patch_idea"), "event_card")
            case.set_field("residual_risk", event_card.get("residual_risk"), "event_card")

        replay_row = None
        for candidate_slug in shortlist_aliases:
            replay_row = replay_by_slug.get(candidate_slug)
            if replay_row:
                break
        if replay_row is None:
            possible = [row for row in replay_results_rows if normalize_text(row.get("incident")) == normalize_text(canonical_name)]
            replay_row = possible[0] if possible else None
        blocker_row = None
        for candidate_slug in shortlist_aliases:
            blocker_row = blocker_by_slug.get(candidate_slug)
            if blocker_row:
                break
        if blocker_row is None:
            possible = [row for row in replay_blocker_rows if normalize_text(row.get("incident")) == normalize_text(canonical_name)]
            blocker_row = possible[0] if possible else None

        if replay_row:
            for field_name in [
                "incident",
                "slug",
                "chain",
                "rpc_env",
                "attack_family",
                "fork_block",
                "test_path",
                "replay_test",
                "status",
                "metadata_status",
                "command",
                "returncode",
                "duration_seconds",
                "log_path",
                "blocker",
                "verified",
            ]:
                if field_name not in replay_row:
                    continue
                output_name = {
                    "incident": "incident_name_csv",
                    "slug": "source_slug",
                    "status": "current_replay_status",
                    "blocker": "primary_blocker_label",
                    "command": "latest_replay_command",
                    "log_path": "latest_replay_log_path",
                }.get(field_name, field_name)
                value: Any = replay_row[field_name]
                if field_name in {"fork_block", "returncode"}:
                    value = int(value) if str(value).strip() else None
                elif field_name == "duration_seconds":
                    value = float(value) if str(value).strip() else None
                elif field_name == "verified":
                    value = parse_bool(value)
                case.set_field(output_name, value, "replay_results_csv")

        if blocker_row:
            for field_name in [
                "status",
                "has_replay_test",
                "rpc_configured",
                "metadata_passed",
                "needs_archive_rpc",
                "needs_replay_logic",
                "needs_non_evm_harness",
                "verified",
                "blocker",
            ]:
                if field_name not in blocker_row:
                    continue
                output_name = {
                    "status": "blocker_matrix_status",
                    "blocker": "blocker_matrix_label",
                }.get(field_name, field_name)
                value: Any = blocker_row[field_name]
                if field_name in {
                    "has_replay_test",
                    "rpc_configured",
                    "metadata_passed",
                    "needs_archive_rpc",
                    "needs_replay_logic",
                    "needs_non_evm_harness",
                    "verified",
                }:
                    value = parse_bool(value)
                case.set_field(output_name, value, "replay_blocker_matrix_csv")

        archive_key = normalize_text(canonical_name)
        archive_entry = archive_notes.get(archive_key)
        if archive_entry is None and "bonqdao" in archive_key:
            archive_entry = archive_notes.get(normalize_text("BonqDAO"))
        if archive_entry:
            case.set_field("archive_validation_attempted", archive_entry["archive_validation_attempted"], "archive_report")
            case.append_list_field("archive_failure_modes", archive_entry["archive_failure_modes"], "archive_report")
            case.append_list_field("archive_interpretation", archive_entry["archive_interpretation"], "archive_report")

        plan_entry = deeper_plan.get(archive_key)
        if plan_entry is None and canonical_name == "Fei Protocol & Rari Capital":
            plan_entry = deeper_plan.get(normalize_text("Fei Protocol / Rari Capital"))
        if plan_entry:
            case.set_field("implementation_priority_rank", plan_entry.get("implementation_priority_rank"), "deeper_plan")
            case.set_field("plan_current_blocker", plan_entry.get("plan_current_blocker"), "deeper_plan")
            case.set_field("plan_fork_block", plan_entry.get("plan_fork_block"), "deeper_plan")

        logs: list[dict[str, Any]] = []
        for candidate_slug in shortlist_aliases:
            logs.extend(log_grouped.get(candidate_slug, []))
        deduped_logs = {entry["absolute_path"]: entry for entry in logs}
        logs = [deduped_logs[key] for key in sorted(deduped_logs)]
        latest_log = choose_latest_log(logs)
        case.set_field("replay_log_exists", bool(logs), "log_scan")
        case.set_field("log_count", len(logs), "log_scan")
        case.append_list_field("all_log_paths", [entry["path"] for entry in logs], "log_scan")
        if latest_log:
            case.set_field("latest_log_run_directory", latest_log.get("run_directory"), "log_scan")
            case.set_field("latest_log_status", latest_log.get("status"), "log_scan")
            case.set_field("latest_log_test_path", latest_log.get("test_path"), "log_scan")
            case.append_list_field("latest_log_signatures", latest_log.get("signatures", []), "log_scan")

        impl_status = infer_implementation_status(canonical_name, replay_row, completed_candidates)
        case.set_field("implementation_status", impl_status, "derived")

        chain = case.fields.get("chain")
        if not chain and canonical_name == "BonqDAO & AllianceBlock":
            chain = "polygon"
        if chain in {"eos", "terra", "sui"}:
            scope = "non_evm_out_of_scope"
        elif chain == "multi_evm":
            scope = "multi_chain_or_complex_evm"
        else:
            scope = "evm_or_evm_like"
        case.set_field("replay_scope", scope, "derived")

        blocker_labels = []
        for label_field in ["primary_blocker_label", "blocker_matrix_label", "plan_current_blocker"]:
            value = case.fields.get(label_field)
            if isinstance(value, str) and value.strip():
                blocker_labels.append(value.strip())
        latest_sigs = case.fields.get("latest_log_signatures", [])
        if isinstance(latest_sigs, list):
            blocker_labels.extend(sig for sig in latest_sigs if sig != "verified_replay")
        case.set_field("blocker_labels", "|".join(sorted(set(blocker_labels))) if blocker_labels else "", "derived")

        case.fields["source_provenance_json"] = json.dumps(case.provenance, sort_keys=True)

    normalized_rows: list[dict[str, Any]] = []
    field_order = [
        "case_id",
        "canonical_name",
        "canonical_slug",
        "incident_date",
        "chain",
        "attack_family",
        "attack_method_raw",
        "loss_usd",
        "shortlist_rank",
        "fork_block",
        "implementation_status",
        "current_replay_status",
        "primary_blocker_label",
        "blocker_labels",
        "verified",
        "has_replay_test",
        "rpc_configured",
        "metadata_passed",
        "needs_archive_rpc",
        "needs_replay_logic",
        "needs_non_evm_harness",
        "replay_scope",
        "archive_validation_attempted",
        "archive_failure_modes",
        "archive_interpretation",
        "implementation_priority_rank",
        "test_path",
        "replay_test",
        "latest_replay_command",
        "returncode",
        "duration_seconds",
        "replay_log_exists",
        "log_count",
        "latest_replay_log_path",
        "all_log_paths",
        "latest_log_run_directory",
        "latest_log_status",
        "latest_log_test_path",
        "latest_log_signatures",
        "event_card_path",
        "event_card_poc_status",
        "repro_command",
        "reference_url",
        "source_provenance_json",
    ]
    for case_id in [item["case_id"] for item in shortlist]:
        case = cases[case_id]
        row: dict[str, Any] = {}
        case.fields["source_provenance_json"] = json.dumps(case.provenance, sort_keys=True)
        for key in field_order:
            value = case.fields.get(key)
            if isinstance(value, list):
                row[key] = json.dumps(value, ensure_ascii=False)
            else:
                row[key] = value
        normalized_rows.append(row)

    safe_print("Writing normalized outputs...")
    write_csv(normalized_rows, OUTPUT_NORMALIZED)

    parsed_logs_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT_ROOT),
        "artifact_root": str(EXTERNAL_ROOT),
        "log_count": len(parsed_logs_flat),
        "logs": parsed_logs_flat,
    }
    OUTPUT_LOGS.write_text(json.dumps(parsed_logs_payload, indent=2), encoding="utf-8")

    shortlist_case_ids = {item["case_id"] for item in shortlist}
    normalized_case_ids = set(cases.keys())
    replay_result_slugs = set(replay_by_slug.keys())
    blocker_slugs = set(blocker_by_slug.keys())
    logs_slugs = set(log_grouped.keys())
    missing_log_cases = [case.fields.get("canonical_name") for case in cases.values() if not case.fields.get("replay_log_exists")]
    missing_fork_block_cases = [case.fields.get("canonical_name") for case in cases.values() if not case.fields.get("fork_block")]
    missing_chain_cases = [case.fields.get("canonical_name") for case in cases.values() if not case.fields.get("chain")]

    source_coverage = {
        "shortlist_cases": len(shortlist),
        "event_cards_matched": sum(1 for case in cases.values() if case.fields.get("event_card_path")),
        "replay_results_matches": sum(1 for case in cases.values() if case.fields.get("source_slug")),
        "blocker_matrix_matches": sum(1 for case in cases.values() if "blocker_matrix_status" in case.fields),
        "archive_notes_matches": sum(1 for case in cases.values() if case.fields.get("archive_validation_attempted")),
        "log_cases_with_any_log": sum(1 for case in cases.values() if case.fields.get("replay_log_exists")),
        "parsed_log_files": len(parsed_logs_flat),
    }

    surprising_observation = None
    lendf_case = next((case for case in cases.values() if case.fields.get("canonical_slug") == "lendf-me"), None)
    if lendf_case:
        archive_modes = lendf_case.fields.get("archive_failure_modes", [])
        latest_signatures = lendf_case.fields.get("latest_log_signatures", [])
        if isinstance(archive_modes, list) and isinstance(latest_signatures, list):
            if archive_modes and "assertion_or_execution_failure_safemath_overflow" in latest_signatures:
                surprising_observation = {
                    "title": "Lendf.Me blocker changed from archive-state failure to replay-logic failure",
                    "summary": "The April 1, 2026 archive-validation note attributes Lendf.Me failure to missing historical state on public Ethereum RPCs, while the May 13, 2026 latest replay log reaches execution and fails with `SafeMath: subtraction overflow`. This indicates replay blocker labels are environment-sensitive and can flip from infrastructure to exploit-logic once archive access improves.",
                    "seed_type": "broken_assumption",
                    "trigger": "Archive validation notes and latest replay logs disagree on the dominant blocker class for the same incident.",
                    "follow_up_questions": [
                        "How often do incident replay failures switch categories after RPC quality improves?",
                        "Should replay studies report blocker trajectories over time rather than only the latest status?",
                        "Can blocker-category transitions predict which incidents are closest to becoming verified replays?"
                    ],
                    "tags": [
                        "blockchain-security",
                        "replay-evaluation",
                        "methodology",
                        "infrastructure-vs-logic"
                    ],
                    "confidence": 0.85,
                    "evidence_paths": [
                        relative_or_absolute(INPUT_PATHS["archive_report_md"], EXTERNAL_ROOT),
                        lendf_case.fields.get("latest_replay_log_path") or "reports/replay_runs/20260513_152704/lendf-me.replay.log",
                        relative_or_absolute(INPUT_PATHS["replay_results_csv"], EXTERNAL_ROOT),
                    ],
                }

    quality_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok",
        "missing_fields": {
            "missing_log_cases": missing_log_cases,
            "missing_fork_block_cases": missing_fork_block_cases,
            "missing_chain_cases": missing_chain_cases,
        },
        "unmatched_cases": {
            "shortlist_without_event_card_match": unmatched_event_cards,
            "replay_results_extra_slugs_not_in_shortlist": sorted(replay_result_slugs - shortlist_slug_set),
            "blocker_matrix_extra_slugs_not_in_shortlist": sorted(blocker_slugs - shortlist_slug_set),
            "log_extra_slugs_not_in_shortlist": sorted(logs_slugs - shortlist_slug_set),
            "normalized_case_id_diff": sorted(shortlist_case_ids ^ normalized_case_ids),
        },
        "source_coverage": source_coverage,
        "schema_inspection": {
            "replay_results_columns": replay_results_columns,
            "replay_blocker_matrix_columns": replay_blocker_columns,
            "pandas_probe_replay_results": maybe_load_with_pandas(INPUT_PATHS["replay_results_csv"]),
            "pandas_probe_replay_blocker_matrix": maybe_load_with_pandas(INPUT_PATHS["replay_blocker_matrix_csv"]),
        },
        "field_conflicts": [
            {
                "case": case.fields.get("canonical_name"),
                "field": field_name,
                "values": list({json.dumps(item["value"], sort_keys=True) if isinstance(item["value"], (dict, list)) else str(item["value"]) for item in provenance_entries}),
            }
            for case in cases.values()
            for field_name, provenance_entries in case.provenance.items()
            if len({str(item["value"]) for item in provenance_entries}) > 1
        ],
    }
    if surprising_observation:
        quality_report["research_seed_candidate"] = surprising_observation

    OUTPUT_QUALITY.write_text(json.dumps(quality_report, indent=2), encoding="utf-8")

    if surprising_observation:
        OUTPUT_RESEARCH_SEED.write_text(json.dumps(surprising_observation, indent=2), encoding="utf-8")

    status_counts = Counter(row.get("current_replay_status") or "unknown" for row in normalized_rows)
    impl_counts = Counter(row.get("implementation_status") or "unknown" for row in normalized_rows)
    blocker_counts = Counter()
    for row in normalized_rows:
        blocker_value = row.get("blocker_labels")
        if blocker_value:
            for label in str(blocker_value).split("|"):
                if label:
                    blocker_counts[label] += 1

    results = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT_ROOT),
        "artifact_root": str(EXTERNAL_ROOT),
        "inputs": {name: str(path) for name, path in INPUT_PATHS.items()},
        "outputs": {
            "normalized_cases_csv": str(OUTPUT_NORMALIZED),
            "parsed_logs_json": str(OUTPUT_LOGS),
            "data_quality_report_json": str(OUTPUT_QUALITY),
        },
        "metrics": {
            "shortlisted_cases": len(shortlist),
            "normalized_rows": len(normalized_rows),
            "parsed_log_files": len(parsed_logs_flat),
            "cases_with_logs": source_coverage["log_cases_with_any_log"],
            "cases_without_logs": len(missing_log_cases),
            "verified_cases": sum(1 for row in normalized_rows if parse_bool(row.get("verified")) is True),
            "status_counts": dict(status_counts),
            "implementation_status_counts": dict(impl_counts),
            "blocker_label_counts": dict(blocker_counts),
            "source_coverage": source_coverage,
        },
        "schema_inspection": {
            "replay_results_columns": replay_results_columns,
            "replay_blocker_matrix_columns": replay_blocker_columns,
        },
    }
    if surprising_observation:
        results["research_seed"] = surprising_observation

    OUTPUT_RESULTS.write_text(json.dumps(results, indent=2), encoding="utf-8")
    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        OUTPUT_RESULTS.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise