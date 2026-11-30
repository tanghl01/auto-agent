import json
import shutil
from pathlib import Path
from types import SimpleNamespace

from ara.agents.drafting import DraftingAgent
from ara.drafting.context import build_claim_backed_drafting_context
from ara.shared_fs import ProjectFS
from ara.tools.latex_compiler import LaTeXCompiler


ROOT = Path(__file__).parent
AIRA_VALID = ROOT / "fixtures" / "bundles" / "aira_valid"
AIRA_UNREPRODUCED = ROOT / "fixtures" / "bundles" / "aira_invalid_unreproduced"
ABRA_VALID = ROOT / "fixtures" / "bundles" / "abra_valid"
AMRA_VALID = ROOT / "fixtures" / "bundles" / "amra_valid"


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "unused"


TEST_REFERENCE_VALIDATION = {
    "enabled": True,
    "live_lookup": False,
    "require_live_verification": False,
    "backends": ["curated"],
}
TEST_DRAFT_CFG = {
    "drafting": {"chinese_translation": {"enabled": True, "latex_compiler": "xelatex"}},
    "reference_validation": TEST_REFERENCE_VALIDATION,
}


def test_valid_aira_bundle_emits_claim_backed_drafting_context():
    context = build_claim_backed_drafting_context(AIRA_VALID)
    payload = context.to_dict()

    assert context.valid
    assert payload["schema_version"] == "ara.claim_backed_drafting_context.v1"
    assert payload["allowed_claim_count"] == 1
    assert payload["blocked_claim_count"] == 0
    assert payload["allowed_claims"][0]["claim_id"] == "aira-c1"
    assert payload["allowed_claims"][0]["allowed_reason"] == "confirmed-with-reproduction"
    assert payload["citation_map"]["aira-c1"] == [
        {
            "artifact_id": "reproduction_status",
            "path": "artifacts/reproduction_status.json",
            "kind": "reproduction_status",
            "description": "Deterministic reproduction status for the AIRA fixture.",
        },
        {
            "artifact_id": "metrics_table",
            "path": "artifacts/metrics_table.csv",
            "kind": "table",
            "description": "Metrics supporting the confirmed fixture claim.",
        },
    ]
    assert {artifact["artifact_id"] for artifact in payload["artifact_dependencies"]} == {
        "metrics_table",
        "reproduction_status",
    }
    assert "reproduction status is reproduced" in payload["drafting_brief"]
    assert "real ML benchmark" in payload["limitations"]["bundle"]


def test_claim_backed_drafting_context_accepts_legacy_writing_brief_alias(tmp_path):
    bundle = tmp_path / "aira_legacy_brief"
    shutil.copytree(AIRA_VALID, bundle)
    (bundle / "drafting_brief.md").rename(bundle / "writing_brief.md")

    context = build_claim_backed_drafting_context(bundle)
    payload = context.to_dict()

    assert context.valid
    assert "reproduction status is reproduced" in payload["drafting_brief"]
    assert any("writing_brief.md is accepted as a legacy alias" in warning for warning in payload["warnings"])


def test_unreproduced_aira_claim_is_reported_but_not_allowed():
    context = build_claim_backed_drafting_context(AIRA_UNREPRODUCED)
    payload = context.to_dict()

    assert not context.valid
    assert context.reportable
    assert payload["allowed_claims"] == []
    assert payload["blocked_claim_count"] == 1
    assert payload["blocked_claims"][0]["claim_id"] == "aira-bad-c1"
    assert "confirmed claims require reproduced reproduction_status" in payload["blocked_claims"][0]["reason"]
    assert payload["citation_map"] == {}
    assert payload["artifact_dependencies"] == []
    assert payload["validation"]["valid"] is False


def test_supported_and_verified_domain_claims_are_allowed():
    abra = build_claim_backed_drafting_context(ABRA_VALID)
    amra = build_claim_backed_drafting_context(AMRA_VALID)

    assert abra.valid
    assert abra.allowed_claims[0]["allowed_reason"] == "supported"
    assert abra.citation_map["abra-c1"][0]["path"] == "artifacts/fork_replay_trace.json"
    assert amra.valid
    assert amra.allowed_claims[0]["allowed_reason"] == "verified"
    assert amra.citation_map["amra-c1"][0]["path"] == "artifacts/lean_build_verified_pythagorean.log"


def test_supported_claim_with_unknown_artifact_is_blocked(tmp_path):
    bundle = tmp_path / "bundle"
    shutil.copytree(ABRA_VALID, bundle)
    claims_path = bundle / "claims.json"
    claims = json.loads(claims_path.read_text(encoding="utf-8"))
    claims["claims"][0]["supported_by"] = ["not_declared"]
    claims_path.write_text(json.dumps(claims, indent=2), encoding="utf-8")

    context = build_claim_backed_drafting_context(bundle)

    assert not context.valid
    assert context.allowed_claims == []
    assert context.blocked_claims[0]["claim_id"] == "abra-c1"
    assert any("unknown artifacts" in reason for reason in context.blocked_claims[0]["reasons"])


def test_drafting_agent_writes_public_claim_backed_draft_package(tmp_path):
    context = build_claim_backed_drafting_context(AIRA_VALID)
    project = ProjectFS(str(tmp_path), "claim-backed-draft")
    agent = DraftingAgent(DummyLLM(), project, TEST_DRAFT_CFG)

    result = agent.write_claim_backed_draft_package(
        context,
        topic="AIRA fixture smoke execution",
        result_bundle=AIRA_VALID,
        pipeline_run_id="run_test_1234",
        dry_run=False,
    )

    assert result["status"] == "completed"
    assert result["relative_output_dir"] == "drafts/claim_backed"
    assert result["final_manuscript"] is False
    can_compile_pdf = LaTeXCompiler.is_available()
    assert result["draft_pdf"] is can_compile_pdf
    assert Path(result["entrypoint"]).is_file()

    scaffold = project.read_text("drafts/claim_backed/manuscript_scaffold.md")
    assert "public draft-only first manuscript" in scaffold
    assert "not a final manuscript" in scaffold
    assert "AUTHOR DECISION" in scaffold
    assert "TODO" in scaffold
    assert "OPTION" in scaffold
    assert "aira-c1" in scaffold

    tex = project.read_text("drafts/claim_backed/draft_manuscript.tex")
    assert r"\fancyhead[L]{DRAFT}" in tex
    assert "DRAFT: Claim-Backed Manuscript Drafts from unknown Result Bundles" in tex
    assert "Study Brief" in tex
    assert "AIRA fixture smoke execution" in tex
    assert r"\textbf{Status:} paper draft, not final manuscript. Human author review required." in tex
    assert "75-80" not in tex
    assert "75--80" not in tex
    assert "Assembly Control Page" in tex
    assert "Candidate Title Options" in tex
    assert "Abstract Variants" in tex
    assert "System Overview" in tex
    assert "Experimental Setup" in tex
    assert "system_architecture_paperbanana.png" in tex
    assert "experiment_setup_paperbanana.png" in tex
    assert "task_status_results.png" in tex
    assert "claim_evidence_coverage.png" in tex
    assert "artifact_dependency_matrix.png" in tex
    assert "reproduction_boundary.png" in tex
    assert "Evidence Table" in tex
    assert "Mechanism Diagnostics" in tex
    assert "Composable Draft Workspace" in tex
    assert "Preliminary Reviewer Comments" in tex
    assert "Author Decision Checklist" in tex
    assert "Appendix A: Artifact Dependency Matrix" in tex
    assert "Appendix B: Draft Deletion Plan" in tex
    assert "Appendix C: Evidence-To-Paper Trace" in tex
    assert "Candidate Reference Set" in tex
    assert r"reference\_audit.json" in tex
    assert tex.count(r"\bibitem") >= 20
    assert tex.count(r"\section") >= 10
    assert "conventional 9" not in tex
    assert "9--10 page" not in tex
    assert "12 pages" not in tex
    assert project.root.joinpath("drafts/claim_backed/draft_manuscript.pdf").is_file() is can_compile_pdf
    assert project.root.joinpath("drafts/claim_backed/draft_manuscript.zh.md").is_file()
    assert project.root.joinpath("drafts/claim_backed/draft_manuscript.zh.tex").is_file()
    if LaTeXCompiler.compiler_available("xelatex"):
        assert project.root.joinpath("drafts/claim_backed/draft_manuscript.zh.pdf").is_file()

    zh_markdown = project.read_text("drafts/claim_backed/draft_manuscript.zh.md")
    assert "中文论文初稿" in zh_markdown
    assert "AUTHOR DECISION" in zh_markdown
    assert "英译中" in zh_markdown

    zh_tex = project.read_text("drafts/claim_backed/draft_manuscript.zh.tex")
    assert r"\fancyhead[L]{DRAFT}" in zh_tex
    assert "中文论文初稿" in zh_tex
    assert "参考文献候选集" in zh_tex

    figure_manifest = project.read_json("drafts/claim_backed/figure_manifest.json")
    assert figure_manifest["schema"] == "ara.claim_backed_draft_figure_manifest.v1"
    assert len(figure_manifest["figures"]) >= 6
    for figure in figure_manifest["figures"]:
        assert project.root.joinpath(figure["path"]).is_file()
        assert figure["bytes"] > 0

    references_bib = project.read_text("drafts/claim_backed/references.bib")
    assert "@article{peng2011reproducible" in references_bib
    assert "title = {Reproducible research in computational science}" in references_bib

    reference_audit = project.read_json("drafts/claim_backed/reference_audit.json")
    assert reference_audit["schema"] == "ara.reference_audit.v1"
    assert reference_audit["status"] == "needs_live_verification"
    assert reference_audit["summary"]["structural_status"] == "pass"
    assert reference_audit["summary"]["live_lookup"] is False
    assert reference_audit["summary"]["declared_reference_count"] >= 20
    assert reference_audit["summary"]["missing_citation_count"] == 0
    assert reference_audit["summary"]["duplicate_key_count"] == 0
    assert any(entry["key"] == "peng2011reproducible" and entry["cited_in_tex"] for entry in reference_audit["entries"])
    assert all(entry["live_status"] == "not_requested" for entry in reference_audit["entries"])

    citation_coverage = project.read_text("drafts/claim_backed/citation_coverage.md")
    assert "Live lookup: disabled" in citation_coverage
    assert "`peng2011reproducible`" in citation_coverage

    metadata = project.read_json("drafts/claim_backed/draft_metadata.json")
    assert metadata["schema"] == "ara.claim_backed_draft_package.v1"
    assert metadata["completion_level"] == "paper_draft"
    assert metadata["figure_count"] >= 6
    assert metadata["draft_only"] is True
    assert metadata["draft_pdf"] is can_compile_pdf
    suffix = "pdf" if can_compile_pdf else "tex"
    assert metadata["entrypoint"] == f"drafts/claim_backed/draft_manuscript.{suffix}"
    assert metadata["entrypoint_zh"].startswith("drafts/claim_backed/draft_manuscript.zh.")
    assert metadata["chinese_translation"]["enabled"] is True
    assert metadata["human_author_required"] is True
    assert metadata["deterministic_output_path"] == "drafts/claim_backed"
    assert metadata["allowed_claim_count"] == 1
    assert metadata["reference_audit_status"] == "needs_live_verification"
    assert metadata["reference_live_lookup"] is False
    assert metadata["reference_count"] >= 20
    assert "drafts/claim_backed/references.bib" in metadata["companion_files"]
    assert "drafts/claim_backed/draft_manuscript.zh.md" in metadata["companion_files"]
    assert "drafts/claim_backed/draft_manuscript.zh.tex" in metadata["companion_files"]
    assert "drafts/claim_backed/reference_audit.json" in metadata["companion_files"]
    assert "drafts/claim_backed/citation_coverage.md" in metadata["companion_files"]
    assert project.read_json("drafts/claim_backed/claim_backed_context.json")["allowed_claim_count"] == 1


def test_reference_audit_live_lookup_uses_validator_without_network(tmp_path, monkeypatch):
    project = ProjectFS(str(tmp_path), "reference-audit-live")
    agent = DraftingAgent(
        DummyLLM(),
        project,
        {"reference_validation": {"enabled": True, "live_lookup": True, "require_live_verification": True}},
    )
    references = agent._candidate_references()[:2]
    bib_content = agent._candidate_references_bib(references)
    calls = []

    class FakeReferenceValidator:
        def __init__(self, cfg):
            calls.append(cfg["reference_validation"])

        def validate_bib_file(self, bib_content):
            assert "@article{peng2011reproducible" in bib_content
            return bib_content, [
                SimpleNamespace(cite_key=references[0]["key"], status="verified", confidence=0.99, issues=[]),
                SimpleNamespace(cite_key=references[1]["key"], status="corrected", confidence=0.91, issues=["Year normalized"]),
            ]

    monkeypatch.setattr("ara.agents.drafting.ReferenceValidator", FakeReferenceValidator)

    audit = agent._build_reference_audit(
        {"candidate_references": references},
        r"\cite{peng2011reproducible,stodden2010enabling}",
        bib_content,
    )

    assert calls == [{"enabled": True, "live_lookup": True, "require_live_verification": True}]
    assert audit["summary"]["live_lookup"] is True
    assert audit["summary"]["require_live_verification"] is True
    assert audit["summary"]["live_verified_count"] == 2
    assert audit["summary"]["live_needs_review_count"] == 0
    assert audit["status"] == "verified"
    assert [entry["live_status"] for entry in audit["entries"]] == ["verified", "corrected"]
