"""Research-domain guidance and external repository configuration helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


DEFAULT_DOMAIN = "ai_ml"


DOMAIN_STAGE_GUIDANCE: dict[str, dict[str, str]] = {
    "blockchain_security": {
        "all": """\
RESEARCH DOMAIN: blockchain security and DeFi incident analysis.
- Treat experiments as security evidence gathering: contract/source inventory, static analysis, incident normalization, fork replay, trace analysis, invariant checks, and patch evaluation.
- Use historical incidents, verified sources, public datasets, local artifacts, and read-only chain/RPC calls as evidence.
- Keep claims evidence-bound: separate verified replay results, scanner findings, manual triage, and unverified incident-report claims.
- Do not generate actionable exploit instructions for live undisclosed vulnerabilities; prefer historical disclosed incidents, sanitized summaries, and responsible-disclosure language.""",
        "ideation": """\
ABRA ideation should derive ideas from gaps between audit findings, real exploit families, incident-report completeness, replay reproducibility, and defense effectiveness. Prefer ideas that can be tested with the local ABRA corpus and compact Foundry/static-analysis pilots.""",
        "planning": """\
For ABRA planning, tasks may be Python scripts or configured external-repository commands. Suitable task types include data_collection, static_analysis, incident_normalization, fork_replay, trace_analysis, invariant_test, patch_eval, taxonomy, and evidence_synthesis.
Plans should explicitly record data provenance, replay assumptions, fork block or chain requirements, failure modes, and go/kill criteria. Avoid plans that require mainnet writes, private keys, production deployment, or undisclosed live exploitation.""",
        "experiment": """\
For ABRA experiments, prefer deterministic wrappers around local tools such as scanner scripts, incident pipeline scripts, and Foundry tests. Save manifests, stdout/stderr, copied artifacts, and a results.json that distinguishes success, partial success, skipped replay due to missing RPC, and hard failure.""",
        "analysis_report": """\
Blockchain-security analysis reports should include threat model, dataset/source provenance, incident taxonomy, contract/protocol scope, scanner findings, replay status, evidence confidence, false-positive caveats, and follow-up experiments. Tables should distinguish raw findings, triaged findings, and replay-verified evidence.""",
        "writing": """\
Blockchain-security manuscripts should be final-paper style, evidence-bound, and submission-ready. Include threat model, dataset/source provenance, methodology, replay/evaluation protocol, results, disclosure ethics, limitations, artifact availability, and reproducibility statements. Do not frame scanner alerts as vulnerabilities unless manually verified or replay-supported.""",
        "revision": """\
Blockchain-security revision should prioritize proof/evidence gaps, threat-model precision, disclosure ethics, reproducibility, and distinction between raw scanner alerts, triaged findings, and replay-verified evidence.""",
        "submission": """\
Blockchain-security submission targeting should prefer SCI-indexed security/software-engineering journals or CCF A/B/C conferences whose official deadlines are still open. Verify templates and disclosure requirements before final packaging.""",
        "drafting": """\
Blockchain-security drafts should present a human-in-the-loop scaffold with threat model, dataset, taxonomy, methodology, replay/evaluation protocol, case studies, results, disclosure ethics, limitations, artifact availability, and explicit author decisions. Do not frame scanner alerts as vulnerabilities unless manually verified or replay-supported.""",
    }
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def get_research_domain(cfg: dict[str, Any]) -> str:
    """Return the active research domain id, defaulting to the original AI/ML behavior."""
    research_cfg = cfg.get("research", {}) if isinstance(cfg, dict) else {}
    configured = ""
    if isinstance(research_cfg, dict):
        configured = str(research_cfg.get("domain") or "").strip()
    configured = configured or str(cfg.get("research_domain") or "").strip()
    return configured or DEFAULT_DOMAIN


def get_stage_domain_context(cfg: dict[str, Any], stage: str) -> str:
    """Return compact stage-specific guidance for the active non-default domain."""
    domain = get_research_domain(cfg)
    if domain in {"", DEFAULT_DOMAIN, "ai", "ml", "ai_ml"}:
        return ""

    profile = DOMAIN_STAGE_GUIDANCE.get(domain)
    if not profile:
        return (
            "RESEARCH DOMAIN GUIDANCE:\n"
            f"- Active domain is `{domain}`, but no built-in guidance profile is registered. "
            "Use the project proposal and local artifacts as the source of truth."
        )

    parts = ["RESEARCH DOMAIN GUIDANCE:"]
    all_guidance = profile.get("all", "").strip()
    stage_guidance = profile.get(stage, "").strip()
    if all_guidance:
        parts.append(all_guidance)
    if stage_guidance:
        parts.append(stage_guidance)
    return "\n".join(parts).strip()


def configured_external_repositories(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return configured external repositories with a default sibling blockchain repo if present."""
    raw = cfg.get("external_repositories", {}) if isinstance(cfg, dict) else {}
    repos: dict[str, dict[str, Any]] = {}
    if isinstance(raw, dict):
        for repo_id, repo_cfg in raw.items():
            if isinstance(repo_cfg, dict):
                repos[str(repo_id)] = dict(repo_cfg)
            else:
                repos[str(repo_id)] = {"path": str(repo_cfg)}

    sibling_blockchain_repo = repo_root().parent / "abra"
    repos.setdefault(
        "abra",
        {
            "path": str(sibling_blockchain_repo),
            "allowed_command_prefixes": [
                "python3 tools/",
                "python3 scanner.py",
                "python3 tools/scanner.py",
                "forge test --match-path test/replay/",
                "forge test --match-contract",
            ],
            "artifact_globs": [
                "data/processed/*.csv",
                "reports/*.md",
                "reports/events/*.md",
                "findings/*.md",
                "paper/*/exp/results/*.csv",
                "paper/*/pipeline_results.json",
            ],
        },
    )
    return repos
