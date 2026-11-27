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
import traceback
from collections import Counter, defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def normalize_text(value):
    if value is None:
        return ""
    text = str(value).strip()
    text = re.sub(r"`+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def slugify_incident(value):
    text = normalize_text(value).lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append({normalize_text(k): normalize_text(v) for k, v in row.items()})
        return reader.fieldnames or [], rows


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def parse_bool(value):
    text = normalize_text(value).lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no", ""}:
        return False
    return None


def parse_markdown_case_matrix(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    rows = []
    summary = {}
    in_summary = False
    in_table = False
    headers = []
    for line in lines:
        stripped = line.strip()
        if stripped == "## Summary":
            in_summary = True
            in_table = False
            continue
        if stripped == "## Case Matrix":
            in_table = True
            in_summary = False
            continue
        if stripped.startswith("## ") and stripped not in {"## Summary", "## Case Matrix"}:
            in_summary = False
            in_table = False
        if in_summary and stripped.startswith("- "):
            match = re.match(r"-\s+(.*?):\s+(.*)", stripped)
            if match:
                summary[normalize_text(match.group(1))] = normalize_text(match.group(2))
        if in_table and stripped.startswith("|"):
            parts = [normalize_text(part) for part in stripped.strip("|").split("|")]
            if not headers:
                headers = parts
                continue
            if all(re.fullmatch(r"-+:?", part) or re.fullmatch(r":-+:?", part) for part in parts):
                continue
            if len(parts) != len(headers):
                continue
            row = dict(zip(headers, parts))
            rows.append(row)
    return summary, rows


def find_project_root(task_dir):
    candidates = [task_dir] + list(task_dir.parents)
    for candidate in candidates:
        auto_projects = candidate / "projects"
        external_reports = candidate.parent / "blockchain-security" / "reports"
        if auto_projects.exists() or external_reports.exists():
            return candidate
    return task_dir


def resolve_input_paths(task_dir):
    project_root = find_project_root(task_dir)
    candidate_paths = {
        "replay_results": [
            project_root / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
            project_root / "../../blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
        ],
        "replay_blocker_matrix": [
            project_root / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
            project_root / "../../blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
        ],
        "replay_report_md": [
            project_root / "../blockchain-security/reports/27_replay_verification_results.md",
            project_root.parent / "blockchain-security/reports/27_replay_verification_results.md",
        ],
        "counterfactual_blockers": [
            project_root / "projects/blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv",
            project_root / "../../blockchain-security-pilot/exp/revrun_20260513_115409_r03_task_03/table_replay_blockers_counterfactual.csv",
        ],
    }
    resolved = {}
    for key, paths in candidate_paths.items():
        found = None
        for path in paths:
            real = path.resolve()
            if real.exists():
                found = real
                break
        if found is None:
            raise FileNotFoundError(f"Could not resolve required input: {key}")
        resolved[key] = found
    return project_root.resolve(), resolved


def pick_single(values):
    cleaned = [normalize_text(value) for value in values if normalize_text(value)]
    unique = sorted(set(cleaned))
    if not unique:
        return ""
    return unique[0]


def evidence_level(status, blocker, has_replay_test):
    status = normalize_text(status).lower()
    blocker = normalize_text(blocker).lower()
    if status == "verified":
        return "L3_replayed"
    if has_replay_test or status == "failed":
        return "L2_executable_but_unverified"
    return "L1_narrative_only"


def first_failure_locus(row):
    blocker = normalize_text(row.get("replay_block", "")).lower()
    chain = normalize_text(row.get("chain", "")).lower()
    harness = normalize_text(row.get("replay_harness_availability", "")).lower()
    evidence = normalize_text(row.get("final_evidence_level", "")).lower()
    if evidence.startswith("l3"):
        return "none_verified"
    if blocker == "archive_state_unavailable":
        return "rpc_archive_state"
    if blocker == "replay_assertion_or_execution_failure":
        return "replay_logic_or_assertion"
    if blocker == "replay_test_not_implemented":
        if chain in {"eos", "terra", "sui"}:
            return "missing_non_evm_harness"
        if harness == "available":
            return "missing_test_implementation"
        return "missing_replay_harness"
    if blocker:
        return blocker
    return "narrative_only"


def inferred_ceiling(row):
    locus = row.get("first_failure_locus", "")
    evidence = row.get("final_evidence_level", "")
    if evidence == "L3_replayed":
        return "L3_replayed"
    if locus == "rpc_archive_state":
        return "L3_if_archive_rpc_available"
    if locus == "replay_logic_or_assertion":
        return "L3_if_replay_logic_fixed"
    if locus in {"missing_test_implementation", "missing_replay_harness", "missing_non_evm_harness"}:
        return "L2_until_replay_harness_exists"
    return "L1_narrative_only"


def derive_source_code_availability(result_row, blocker_row):
    has_replay_test = parse_bool((blocker_row or {}).get("has_replay_test"))
    metadata_passed = parse_bool((blocker_row or {}).get("metadata_passed"))
    test_path = normalize_text((result_row or {}).get("test_path"))
    if has_replay_test or metadata_passed or test_path:
        return "available"
    return "unconfirmed"


def derive_harness_availability(chain, result_row, blocker_row):
    has_replay_test = parse_bool((blocker_row or {}).get("has_replay_test"))
    if has_replay_test:
        return "available"
    if normalize_text(chain).lower() in {"eos", "terra", "sui"}:
        return "missing_non_evm_harness"
    return "missing_test"


def build_corpus(replay_rows, blocker_rows, markdown_rows, inconsistencies):
    by_slug = defaultdict(dict)
    for row in replay_rows:
        by_slug[slugify_incident(row.get("incident") or row.get("slug"))]["replay"] = row
    for row in blocker_rows:
        by_slug[slugify_incident(row.get("incident") or row.get("slug"))]["blocker"] = row
    for row in markdown_rows:
        by_slug[slugify_incident(row.get("Incident"))]["markdown"] = row

    corpus_rows = []
    for slug in sorted(by_slug):
        source_rows = by_slug[slug]
        replay = source_rows.get("replay", {})
        blocker = source_rows.get("blocker", {})
        markdown = source_rows.get("markdown", {})

        incident_values = [replay.get("incident"), blocker.get("incident"), markdown.get("Incident")]
        chain_values = [replay.get("chain"), blocker.get("chain"), markdown.get("Chain")]
        family_values = [replay.get("attack_family"), markdown.get("Family")]
        status_values = [replay.get("status"), blocker.get("status"), markdown.get("Status")]
        blocker_values = [replay.get("blocker"), blocker.get("blocker"), markdown.get("Blocker")]

        def track_field_conflict(field_name, values):
            unique = sorted({normalize_text(v) for v in values if normalize_text(v)})
            if len(unique) > 1:
                inconsistencies.append(
                    {
                        "issue_type": "field_conflict",
                        "scope": "incident",
                        "incident_slug": slug,
                        "incident": pick_single(incident_values),
                        "field": field_name,
                        "observed_values": " | ".join(unique),
                        "details": f"Conflicting {field_name} across replay/blocker/report artifacts",
                    }
                )
            return unique

        track_field_conflict("chain", chain_values)
        track_field_conflict("attack_family", family_values)
        track_field_conflict("status", status_values)
        track_field_conflict("blocker", blocker_values)

        incident = pick_single(incident_values)
        chain = pick_single(chain_values)
        attack_family = pick_single(family_values)
        final_status = pick_single(status_values)
        replay_block = pick_single(blocker_values)
        source_code = derive_source_code_availability(replay, blocker)
        harness = derive_harness_availability(chain, replay, blocker)
        has_replay_test = parse_bool(blocker.get("has_replay_test")) or bool(normalize_text(replay.get("replay_test")))
        final_evidence = evidence_level(final_status, replay_block, has_replay_test)
        row = {
            "incident": incident,
            "incident_slug": slug,
            "chain": chain,
            "attack_family": attack_family,
            "provenance": "replay_results|replay_blocker_matrix|report_27_case_matrix",
            "source_code_availability": source_code,
            "replay_harness_availability": harness,
            "replay_block": replay_block or "none",
            "final_replay_status": final_status,
            "final_evidence_level": final_evidence,
            "fork_block": pick_single([replay.get("fork_block"), markdown.get("Fork block")]),
            "replay_test": pick_single([replay.get("replay_test"), markdown.get("Test")]),
            "metadata_status": normalize_text(replay.get("metadata_status")),
            "verified_flag": str(parse_bool(replay.get("verified")) or parse_bool(blocker.get("verified")) or False),
        }
        row["first_failure_locus"] = first_failure_locus(row)
        row["inferred_evidentiary_ceiling"] = inferred_ceiling(row)
        corpus_rows.append(row)
    return corpus_rows


def evaluate_counterfactual(counterfactual_rows, corpus_rows, inconsistencies):
    corpus_n = len(corpus_rows)
    observed_counts = Counter(row["replay_block"] for row in corpus_rows if row["replay_block"] and row["replay_block"] != "none")
    mapping = {
        "rpc_configuration": "missing_rpc_configuration",
        "historical_state": "archive_state_unavailable",
        "block_number": "missing_block_number",
        "transaction_hash": "missing_transaction_hash",
        "contract_addresses": "missing_contract_addresses",
        "test_scaffold": "replay_test_not_implemented",
        "replay_logic": "replay_assertion_or_execution_failure",
    }
    denominator_mismatch_added = False
    for row in counterfactual_rows:
        blocker_type = row.get("blocker_type", "")
        denom = normalize_text(row.get("benchmark_denominator_groups"))
        if denom and denom.isdigit() and int(denom) != corpus_n and not denominator_mismatch_added:
            inconsistencies.append(
                {
                    "issue_type": "denominator_mismatch",
                    "scope": "artifact",
                    "incident_slug": "",
                    "incident": "",
                    "field": "benchmark_denominator_groups",
                    "observed_values": f"counterfactual={denom} | corpus={corpus_n}",
                    "details": f"Counterfactual blocker table is calibrated on {denom} groups, not the 12-incident corpus",
                }
            )
            denominator_mismatch_added = True
        mapped_blocker = mapping.get(blocker_type, blocker_type)
        observed = observed_counts.get(mapped_blocker, 0)
        observed_in_table = normalize_text(row.get("observed_blocker_count"))
        if observed_in_table.isdigit() and int(observed_in_table) != observed:
            inconsistencies.append(
                {
                    "issue_type": "cross_artifact_count_mismatch",
                    "scope": "artifact",
                    "incident_slug": "",
                    "incident": "",
                    "field": blocker_type,
                    "observed_values": f"counterfactual={observed_in_table} | corpus={observed}",
                    "details": f"Mapped blocker count for {blocker_type} does not match observed 12-incident corpus counts",
                }
            )


def build_summary(corpus_rows, inconsistencies, input_paths):
    evidence_counts = Counter(row["final_evidence_level"] for row in corpus_rows)
    status_counts = Counter(row["final_replay_status"] for row in corpus_rows)
    blocker_counts = Counter(row["replay_block"] for row in corpus_rows)
    failure_counts = Counter(row["first_failure_locus"] for row in corpus_rows)
    summary = {
        "incident_count": len(corpus_rows),
        "evidence_level_counts": dict(sorted(evidence_counts.items())),
        "final_status_counts": dict(sorted(status_counts.items())),
        "replay_block_counts": dict(sorted(blocker_counts.items())),
        "first_failure_locus_counts": dict(sorted(failure_counts.items())),
        "inconsistency_count": len(inconsistencies),
        "inconsistency_type_counts": dict(sorted(Counter(row["issue_type"] for row in inconsistencies).items())),
        "inputs": {key: str(value) for key, value in input_paths.items()},
    }
    return summary


def maybe_build_research_seed(corpus_rows, inconsistencies, output_dir):
    denominator_issue = [row for row in inconsistencies if row["issue_type"] == "denominator_mismatch"]
    if not denominator_issue:
        return None
    seed = {
        "title": "Counterfactual blocker table uses a different denominator than the audited 12-incident replay corpus",
        "summary": "The blocker counterfactual artifact reports a denominator of 20 benchmark groups and blocker counts of 17-20, which cannot reconcile directly with the 12-incident replay corpus. This indicates an unstable accounting boundary between corpus-level evidence claims and auxiliary blocker analyses.",
        "seed_type": "contradiction",
        "trigger": denominator_issue[0]["details"],
        "follow_up_questions": [
            "Which exact 20 benchmark groups were used to build the counterfactual blocker table?",
            "Can each counterfactual blocker count be back-mapped to the 12 audited incidents or to a larger benchmark inventory?",
            "Did any manuscript claims mix corpus-level replay evidence with benchmark-level blocker statistics?"
        ],
        "tags": ["blockchain-security", "replay-audit", "corpus-accounting", "evidence-boundary"],
        "confidence": 0.95,
        "evidence_paths": [
            str(output_dir / "corpus_inconsistency_report.csv"),
            str(output_dir / "corpus_evidence_table.csv"),
        ],
    }
    return seed


def main():
    task_dir = Path(__file__).resolve().parent
    output_dir = task_dir / "exp" / "remediation_task_01"
    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = task_dir / "results.json"
    try:
        safe_print("Resolving input artifacts...")
        project_root, input_paths = resolve_input_paths(task_dir)
        safe_print(f"Project root: {project_root}")

        safe_print("Loading replay CSV artifacts...")
        replay_fields, replay_rows = read_csv_rows(input_paths["replay_results"])
        blocker_fields, blocker_rows = read_csv_rows(input_paths["replay_blocker_matrix"])
        counter_fields, counterfactual_rows = read_csv_rows(input_paths["counterfactual_blockers"])
        safe_print(f"Replay results columns: {replay_fields}")
        safe_print(f"Replay blocker matrix columns: {blocker_fields}")
        safe_print(f"Counterfactual columns: {counter_fields}")

        safe_print("Parsing markdown case matrix...")
        md_summary, markdown_rows = parse_markdown_case_matrix(input_paths["replay_report_md"])
        safe_print(f"Markdown summary keys: {sorted(md_summary)}")

        inconsistencies = []
        corpus_rows = build_corpus(replay_rows, blocker_rows, markdown_rows, inconsistencies)
        if len(corpus_rows) != 12:
            inconsistencies.append(
                {
                    "issue_type": "unexpected_corpus_size",
                    "scope": "artifact",
                    "incident_slug": "",
                    "incident": "",
                    "field": "incident_count",
                    "observed_values": str(len(corpus_rows)),
                    "details": "Expected a 12-incident corpus after reconciliation",
                }
            )
        evaluate_counterfactual(counterfactual_rows, corpus_rows, inconsistencies)

        corpus_rows = sorted(corpus_rows, key=lambda row: row["incident_slug"])
        inconsistency_rows = sorted(
            inconsistencies,
            key=lambda row: (
                row.get("scope", ""),
                row.get("incident_slug", ""),
                row.get("field", ""),
                row.get("issue_type", ""),
            ),
        )

        corpus_fields = [
            "incident",
            "incident_slug",
            "chain",
            "attack_family",
            "provenance",
            "source_code_availability",
            "replay_harness_availability",
            "replay_block",
            "final_replay_status",
            "final_evidence_level",
            "first_failure_locus",
            "inferred_evidentiary_ceiling",
            "fork_block",
            "replay_test",
            "metadata_status",
            "verified_flag",
        ]
        inconsistency_fields = [
            "issue_type",
            "scope",
            "incident_slug",
            "incident",
            "field",
            "observed_values",
            "details",
        ]

        write_csv(output_dir / "corpus_evidence_table.csv", corpus_rows, corpus_fields)
        write_csv(output_dir / "corpus_inconsistency_report.csv", inconsistency_rows, inconsistency_fields)

        summary = build_summary(corpus_rows, inconsistency_rows, input_paths)
        summary["output_paths"] = {
            "corpus_evidence_table": str(output_dir / "corpus_evidence_table.csv"),
            "corpus_inconsistency_report": str(output_dir / "corpus_inconsistency_report.csv"),
            "corpus_audit_summary": str(output_dir / "corpus_audit_summary.json"),
            "results_json": str(results_path),
        }
        (output_dir / "corpus_audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        research_seed = maybe_build_research_seed(corpus_rows, inconsistency_rows, output_dir)
        if research_seed is not None:
            seed_path = task_dir / "research_seed.json"
            seed_path.write_text(json.dumps(research_seed, indent=2), encoding="utf-8")
            summary["research_seed"] = research_seed
            summary["research_seed_path"] = str(seed_path)

        results = {
            "status": "ok",
            "project_root": str(project_root),
            "metrics": {
                "incident_count": len(corpus_rows),
                "verified_replays": sum(1 for row in corpus_rows if row["final_evidence_level"] == "L3_replayed"),
                "implemented_replay_tests": sum(1 for row in corpus_rows if row["replay_harness_availability"] == "available"),
                "inconsistency_count": len(inconsistency_rows),
            },
            "summary": summary,
        }
        results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

        safe_print("Wrote outputs:")
        safe_print(output_dir / "corpus_evidence_table.csv")
        safe_print(output_dir / "corpus_inconsistency_report.csv")
        safe_print(output_dir / "corpus_audit_summary.json")
        safe_print(results_path)
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        results_path.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()