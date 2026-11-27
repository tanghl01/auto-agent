#!/usr/bin/env python3
"""Validate the seven-paper deepening protocols without running experiments."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs" / "seven-paper-deepening-state-20260820.json"
REQUIRED_PROTOCOL_KEYS = {
    "schema_version",
    "paper_id",
    "project_slug",
    "protocol_date",
    "status",
    "research_question",
    "primary_hypotheses",
    "primary_metrics",
    "data_plan",
    "split_plan",
    "go_no_go",
    "stopping_rules",
    "evidence_boundary",
}


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    errors: list[str] = []
    state = load_json(STATE)
    papers = state.get("papers", [])
    if len(papers) != 7:
        errors.append(f"portfolio must contain 7 papers, found {len(papers)}")

    ids = [paper.get("paper_id") for paper in papers]
    if len(set(ids)) != len(ids):
        errors.append("paper_id values are not unique")

    for paper in papers:
        worktree = ROOT / paper["worktree"]
        protocol_path = worktree / "protocol.json"
        if not protocol_path.is_file():
            errors.append(f"missing protocol: {protocol_path.relative_to(ROOT)}")
            continue
        protocol = load_json(protocol_path)
        missing = sorted(REQUIRED_PROTOCOL_KEYS - protocol.keys())
        if missing:
            errors.append(f"{paper['paper_id']}: missing keys {missing}")
        if protocol.get("paper_id") != paper["paper_id"]:
            errors.append(f"{paper['paper_id']}: protocol paper_id mismatch")
        if protocol.get("status") not in {"draft", "frozen"}:
            errors.append(f"{paper['paper_id']}: invalid protocol status")
        boundary = protocol.get("evidence_boundary", {})
        if boundary.get("confirmatory_unlocked") is not False:
            errors.append(f"{paper['paper_id']}: confirmatory work must remain locked")
        if boundary.get("old_results_read_only") is not True:
            errors.append(f"{paper['paper_id']}: old results must be read-only")
        if not protocol.get("primary_hypotheses"):
            errors.append(f"{paper['paper_id']}: no primary hypothesis")
        if not protocol.get("primary_metrics"):
            errors.append(f"{paper['paper_id']}: no primary metric")

    if errors:
        print("INVALID")
        for error in errors:
            print(f"- {error}")
        return 1

    print("VALID")
    print(f"portfolio={state['portfolio_id']}")
    print(f"papers={len(papers)}")
    print("confirmatory_unlocked=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
