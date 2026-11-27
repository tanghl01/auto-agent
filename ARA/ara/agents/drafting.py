"""Drafting Agent — generate a human-in-the-loop manuscript draft."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.agents.reporting_support import ReportingSupportAgent
from ara.drafting.context import ClaimBackedDraftingContext
from ara.tools.latex_compiler import LaTeXCompiler
from ara.tools.reference_validator import ReferenceValidator


SYSTEM_PROMPT = """\
You are a careful research assistant preparing a human-in-the-loop manuscript
draft. Do not produce a final paper. Produce a substantial working paper draft:
full manuscript structure, dense academic prose, evidence-bound claims, candidate
wording, explicit author decision points, citation gaps, figure/table options,
and TODO blocks.

The output must leave visible room for human authors to decide framing, claims,
venue style, final prose, citations, and which figures to keep.
"""


class DraftingAgent(ReportingSupportAgent):
    """Create public, ethics-aware draft artifacts instead of final manuscripts."""

    name = "drafting"
    CLAIM_BACKED_OUTPUT_DIR = "drafts/claim_backed"
    CLAIM_BACKED_PACKAGE_SCHEMA = "ara.claim_backed_draft_package.v1"

    REQUIRED_MARKERS = (
        "AUTHOR DECISION",
        "TODO",
        "OPTION",
    )

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        draft_cfg = self.cfg.get("drafting", {})
        self.reasoning_effort_override = draft_cfg.get("reasoning_effort_override")
        self.timeout_schedule_override = draft_cfg.get("timeout_schedule_override")
        self.max_proposal_chars = int(draft_cfg.get("max_proposal_chars", 6000))
        self.max_results_chars = int(draft_cfg.get("max_results_chars", 10000))
        self.max_task_details_chars = int(draft_cfg.get("max_task_details_chars", 12000))
        self.max_artifact_inventory_chars = int(draft_cfg.get("max_artifact_inventory_chars", 8000))
        self.latex = LaTeXCompiler(self.cfg)

    def run(self, **kwargs: Any) -> dict[str, Any]:
        self.logger.info("Starting drafting agent")
        self.update_status("running", "start", "Drafting agent started")

        try:
            self.update_status("running", "collect_inputs", "Collecting proposal, reports, and experiment artifacts")
            payload = self._collect_drafting_payload()

            self.update_status("running", "generate_scaffold", "Generating human-in-the-loop draft scaffold")
            scaffold = self._generate_scaffold(payload)
            scaffold = self._ensure_draft_markers(scaffold, payload)

            claim_matrix = self._build_claim_evidence_matrix(payload)
            figure_options = self._build_figure_options(payload)
            author_decisions = self._build_author_decision_queue(scaffold)
            metadata = self._build_metadata(payload, scaffold)

            scaffold_path = self.project.write_text("drafts/manuscript_scaffold.md", scaffold)
            claim_matrix_path = self.project.write_text("drafts/claim_evidence_matrix.md", claim_matrix)
            figure_options_path = self.project.write_text("drafts/figure_options.md", figure_options)
            author_decisions_path = self.project.write_text("drafts/author_decisions.md", author_decisions)
            metadata_path = self.project.write_json("drafts/draft_metadata.json", metadata)

            result = {
                "status": "completed",
                "scaffold_path": str(scaffold_path),
                "claim_evidence_matrix_path": str(claim_matrix_path),
                "figure_options_path": str(figure_options_path),
                "author_decisions_path": str(author_decisions_path),
                "metadata_path": str(metadata_path),
                "completion_level": metadata["completion_level"],
                "final_manuscript": False,
            }
            self.update_status("completed", "complete", "Draft scaffold generated", **result)
            return result
        except Exception as exc:
            self.update_status("error", "failed", str(exc)[:500], error=str(exc)[:500])
            raise

    def write_claim_backed_draft_package(
        self,
        context: ClaimBackedDraftingContext,
        *,
        output_dir: str | Path | None = None,
        topic: str | None = None,
        result_bundle: str | Path | None = None,
        pipeline_run_id: str | None = None,
        dry_run: bool | None = None,
        contract_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write deterministic public draft artifacts from allowed bundle claims.

        This path is intentionally local and template-driven. It writes a
        near-complete draft manuscript, but every candidate claim remains inside
        the evidence boundary supplied by the result bundle.
        """

        if not context.valid:
            raise ValueError("Claim-backed draft package requires a valid drafting context.")

        rel_dir = self._normalize_project_rel_dir(output_dir or self.CLAIM_BACKED_OUTPUT_DIR)
        context_payload = context.to_dict()
        payload = {
            "topic": str(topic or "").strip(),
            "context": context_payload,
            "result_bundle": str(result_bundle or context.path),
            "pipeline_run_id": pipeline_run_id,
            "dry_run": dry_run,
            "contract_metadata": contract_metadata or {},
            "output_dir": rel_dir,
        }
        payload["bundle_summary"] = self._bundle_summary(payload)
        figure_manifest = self._write_claim_backed_draft_figures(payload, rel_dir)
        payload["draft_figures"] = figure_manifest["figures"]
        payload["figure_manifest"] = figure_manifest
        payload["candidate_references"] = self._candidate_references()

        scaffold = self._build_claim_backed_scaffold(payload)
        claim_matrix = self._build_claim_backed_evidence_matrix(payload)
        figure_options = self._build_claim_backed_figure_options(payload)
        author_decisions = self._build_claim_backed_author_decisions(payload)
        draft_tex = self._build_claim_backed_draft_tex(payload)
        chinese_draft = self._translate_claim_backed_draft_to_chinese(payload, draft_tex)
        references_bib = self._candidate_references_bib(payload["candidate_references"])
        reference_audit = self._build_reference_audit(payload, draft_tex, references_bib)
        citation_coverage = self._build_citation_coverage_markdown(reference_audit)
        payload["reference_audit"] = reference_audit
        payload["chinese_draft"] = chinese_draft
        metadata = self._build_claim_backed_metadata(payload, scaffold)

        scaffold_path = self.project.write_text(f"{rel_dir}/manuscript_scaffold.md", scaffold)
        claim_matrix_path = self.project.write_text(f"{rel_dir}/claim_evidence_matrix.md", claim_matrix)
        figure_options_path = self.project.write_text(f"{rel_dir}/figure_options.md", figure_options)
        author_decisions_path = self.project.write_text(f"{rel_dir}/author_decisions.md", author_decisions)
        context_path = self.project.write_json(f"{rel_dir}/claim_backed_context.json", context_payload)
        figure_manifest_path = self.project.write_json(f"{rel_dir}/figure_manifest.json", figure_manifest)
        references_bib_path = self.project.write_text(f"{rel_dir}/references.bib", references_bib)
        reference_audit_path = self.project.write_json(f"{rel_dir}/reference_audit.json", reference_audit)
        citation_coverage_path = self.project.write_text(f"{rel_dir}/citation_coverage.md", citation_coverage)
        tex_path = self.project.write_text(f"{rel_dir}/draft_manuscript.tex", draft_tex)
        zh_md_path = self.project.write_text(f"{rel_dir}/draft_manuscript.zh.md", chinese_draft["markdown"])
        zh_tex_path = self.project.write_text(f"{rel_dir}/draft_manuscript.zh.tex", chinese_draft["tex"])
        pdf_path = self._compile_claim_backed_draft_pdf(tex_path)
        zh_pdf_path = self._compile_claim_backed_chinese_draft_pdf(zh_tex_path)
        metadata["draft_pdf"] = bool(pdf_path)
        metadata["entrypoint"] = f"{rel_dir}/draft_manuscript.pdf" if pdf_path else f"{rel_dir}/draft_manuscript.tex"
        metadata["entrypoint_pdf"] = f"{rel_dir}/draft_manuscript.pdf" if pdf_path else None
        metadata["entrypoint_tex"] = f"{rel_dir}/draft_manuscript.tex"
        metadata["chinese_draft_pdf"] = bool(zh_pdf_path)
        metadata["entrypoint_zh"] = f"{rel_dir}/draft_manuscript.zh.pdf" if zh_pdf_path else f"{rel_dir}/draft_manuscript.zh.tex"
        metadata["entrypoint_zh_pdf"] = f"{rel_dir}/draft_manuscript.zh.pdf" if zh_pdf_path else None
        metadata["entrypoint_zh_tex"] = f"{rel_dir}/draft_manuscript.zh.tex"
        metadata["entrypoint_zh_md"] = f"{rel_dir}/draft_manuscript.zh.md"
        metadata_path = self.project.write_json(f"{rel_dir}/draft_metadata.json", metadata)

        artifact_paths = {
            "manuscript_scaffold": str(scaffold_path),
            "draft_manuscript_tex": str(tex_path),
            "draft_manuscript_pdf": str(pdf_path) if pdf_path else None,
            "draft_manuscript_zh_markdown": str(zh_md_path),
            "draft_manuscript_zh_tex": str(zh_tex_path),
            "draft_manuscript_zh_pdf": str(zh_pdf_path) if zh_pdf_path else None,
            "claim_evidence_matrix": str(claim_matrix_path),
            "figure_options": str(figure_options_path),
            "author_decisions": str(author_decisions_path),
            "claim_backed_context": str(context_path),
            "figure_manifest": str(figure_manifest_path),
            "references_bib": str(references_bib_path),
            "reference_audit": str(reference_audit_path),
            "citation_coverage": str(citation_coverage_path),
            "figures": [str(self.project.root / fig["path"]) for fig in figure_manifest["figures"]],
            "metadata": str(metadata_path),
        }
        return {
            "status": "completed",
            "schema_version": self.CLAIM_BACKED_PACKAGE_SCHEMA,
            "output_dir": str(self.project.root / rel_dir),
            "relative_output_dir": rel_dir,
            "artifact_paths": artifact_paths,
            "entrypoint": str(pdf_path or tex_path),
            "entrypoint_zh": str(zh_pdf_path or zh_tex_path),
            "final_manuscript": False,
            "draft_pdf": bool(pdf_path),
            "chinese_draft_pdf": bool(zh_pdf_path),
            "human_author_required": True,
            "allowed_claim_count": context_payload["allowed_claim_count"],
            "blocked_claim_count": context_payload["blocked_claim_count"],
        }

    def _draft_chat(self, prompt: str) -> str:
        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            reasoning_effort_override=self.reasoning_effort_override,
            timeout_schedule_override=self.timeout_schedule_override,
            sandbox_override="read-only",
        )

    def _collect_drafting_payload(self) -> dict[str, Any]:
        proposal = self._read_project_text_if_exists("idea/proposal.md")
        results_summary = self._read_project_json_if_exists("exp/results_summary.json")
        execution_report = self._read_project_json_if_exists("exp/execution_report.json")
        task_plan = self._read_project_json_if_exists("exp/task_plan.json")
        latest_report = self._latest_analysis_report_metadata()
        task_details = self._collect_task_details(
            max_tasks=None,
            max_results_chars=1800,
            max_stdout_chars=700,
            total_chars=self.max_task_details_chars,
        )
        artifact_paths = self._collect_experiment_artifacts()
        artifact_inventory = self._truncate_for_prompt(
            self._format_artifact_inventory(artifact_paths),
            self.max_artifact_inventory_chars,
        )
        return {
            "proposal": proposal,
            "task_plan": task_plan,
            "results_summary": results_summary,
            "execution_report": execution_report,
            "latest_analysis_report": latest_report,
            "task_details": task_details,
            "artifact_paths": artifact_paths,
            "artifact_inventory": artifact_inventory,
        }

    def _generate_scaffold(self, payload: dict[str, Any]) -> str:
        prompt = f"""Prepare a Markdown manuscript first-draft package.

{self.stage_skill_context()}

OUTPUT ROLE:
- This is not a final paper: it must read like a serious first manuscript draft while keeping visible editorial marks, alternatives, and author choices.
- Aim for a coherent first manuscript draft with conventional paper sections, dense candidate prose, figure/table choices, and visible decision points.
- Use Markdown only.
- Include evidence-bound candidate claims. Do not invent numbers.
- Include recommended wording choices and alternatives rather than a single polished final paragraph.
- Include figure/table options: system architecture diagram, result figure, bar chart, line chart, scatter plot, table, or appendix option when appropriate.
- Every major section must include `AUTHOR DECISION`, `TODO`, and at least one `OPTION`.

REQUIRED STRUCTURE:
1. Draft status and usage note
2. Candidate title set
3. Contribution and claim ledger
4. Near-complete paper body: abstract, introduction, related work, method, experimental setup, results, discussion, limitations, conclusion
5. Architecture and result figure candidates
6. Results presentation options
7. Citation and related-work gaps
8. Limitations and ethics notes
9. Author decision checklist

PROJECT PROPOSAL:
{self._truncate_for_prompt(payload["proposal"], self.max_proposal_chars) or "(missing)"}

TASK PLAN JSON:
{self._truncate_for_prompt(json.dumps(payload["task_plan"], ensure_ascii=False, indent=2), 6000)}

RESULTS SUMMARY JSON:
{self._truncate_for_prompt(json.dumps(payload["results_summary"], ensure_ascii=False, indent=2), self.max_results_chars)}

EXECUTION REPORT JSON:
{self._truncate_for_prompt(json.dumps(payload["execution_report"], ensure_ascii=False, indent=2), 5000)}

LATEST ANALYSIS REPORT METADATA:
{json.dumps(payload["latest_analysis_report"], ensure_ascii=False, indent=2)}

TASK DETAILS:
{payload["task_details"]}

ARTIFACT INVENTORY:
{payload["artifact_inventory"] or "(no structured artifacts found)"}

Return only Markdown."""
        response = self._draft_chat(prompt).strip()
        return response or self._fallback_scaffold(payload)

    def _build_claim_backed_scaffold(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        title = payload.get("topic") or self.project.root.name.replace("-", " ").title()
        allowed_claims = context.get("allowed_claims", [])
        citation_map = context.get("citation_map", {})
        limitations = context.get("limitations", {})
        bundle_limitations = limitations.get("bundle") if isinstance(limitations, dict) else ""

        lines = [
            f"# Claim-Backed Manuscript First Draft: {title}",
            "",
            "Status: public draft-only first manuscript for human authors. This is not a final manuscript.",
            "Draft type: paper draft. Human authors must verify framing, citations, venue fit, figures, and final prose.",
            "",
            "## Draft Status And Usage Note",
            "",
            "- AUTHOR DECISION: Confirm whether this bundle supports the central manuscript framing.",
            "- TODO: Verify every numeric or domain-specific statement against the cited bundle artifacts before reuse.",
            "- OPTION A: Use this scaffold as a manuscript outline.",
            "- OPTION B: Use this package as an appendix-first evidence ledger.",
            "",
            "## Candidate Title Set",
            "",
            f"- OPTION A: Claim-Backed Evaluation Notes for {title}",
            f"- OPTION B: Reproducible Result Bundle Scaffold for {title}",
            "- AUTHOR DECISION: Select a title only after deciding the target venue and central claim.",
            "",
            "## Contribution And Claim Ledger",
            "",
        ]
        for claim in allowed_claims:
            claim_id = str(claim.get("claim_id") or f"claim-{claim.get('index', 'unknown')}")
            claim_text = str(claim.get("claim") or "Claim text missing from bundle.")
            lines.extend(
                [
                    f"### {claim_id}",
                    "",
                    f"Candidate claim: {claim_text}",
                    f"Allowed reason: {claim.get('allowed_reason', 'allowed')}.",
                    f"Evidence status: {claim.get('status') or 'unspecified'}; reproduction status: {claim.get('reproduction_status') or 'unspecified'}.",
                    "",
                    "Evidence artifacts:",
                ]
            )
            for artifact in citation_map.get(claim_id, []):
                artifact_id = artifact.get("artifact_id") or artifact.get("path") or "artifact"
                path = artifact.get("path") or "(path missing)"
                kind = artifact.get("kind") or "artifact"
                description = artifact.get("description") or "No description supplied."
                lines.append(f"- `{artifact_id}` (`{kind}`): `{path}` - {description}")
            if not citation_map.get(claim_id):
                lines.append("- TODO: Add resolved evidence artifacts before using this claim.")
            claim_limitations = claim.get("limitations") or []
            if claim_limitations:
                lines.append("Limitations:")
                for limitation in claim_limitations:
                    lines.append(f"- {limitation}")
            lines.extend(
                [
                    "- AUTHOR DECISION: Decide whether this claim belongs in the abstract, results, or appendix only.",
                    "- TODO: Rewrite as venue-appropriate prose after checking the source artifact.",
                    "- OPTION A: Present as a main result claim.",
                    "- OPTION B: Present as a narrower supporting observation.",
                    "",
                ]
            )

        lines.extend(
            [
                "## Section-By-Section Manuscript First Draft",
                "",
                "### Introduction",
                "",
                "Candidate direction: introduce the problem and state that all claims in this draft are constrained to the supplied result bundle.",
                "- AUTHOR DECISION: Choose the audience and problem framing.",
                "- TODO: Add related work citations and remove any unsupported motivation.",
                "- OPTION A: Lead with the practical reproducibility need.",
                "- OPTION B: Lead with the method or benchmark gap.",
                "",
                "### Method",
                "",
                "Candidate direction: describe the result bundle, artifact manifest, claim policy, and reproduction status without overstating generality.",
                "- AUTHOR DECISION: Decide how much bundle-contract detail belongs in the main paper.",
                "- TODO: Verify dataset, benchmark, seed, and metric names against artifact files.",
                "- OPTION A: Put bundle validation in the main method.",
                "- OPTION B: Move bundle validation details to an appendix.",
                "",
                "### Results",
                "",
                "Candidate direction: present only the allowed claims listed above, each with direct evidence artifacts.",
                "- AUTHOR DECISION: Choose the first figure or table from `figure_options.md`.",
                "- TODO: Replace placeholder wording with exact checked values from artifacts.",
                "- OPTION A: Use one compact result table.",
                "- OPTION B: Use one headline figure plus an evidence ledger.",
                "",
                "### Limitations And Ethics",
                "",
                "Candidate direction: make bundle scope, reproduction limits, and blocked claims visible.",
                f"Bundle limitation notes: {bundle_limitations or 'TODO: add bundle-level limitations after human review.'}",
                "- AUTHOR DECISION: Decide which limitations must appear in the abstract or introduction.",
                "- TODO: Check whether any claims require disclosure, safety, or data-use caveats.",
                "- OPTION A: Keep limitations as a standalone section.",
                "- OPTION B: Pair limitations with artifact availability notes.",
                "",
                "## Citation And Related-Work Gaps",
                "",
                "- TODO: Add peer-reviewed citations for background, baselines, datasets, metrics, and target domain assumptions.",
                "- AUTHOR DECISION: Choose whether bundle artifacts are cited as supplementary material or archived artifacts.",
                "- OPTION A: Use artifact citations in footnotes.",
                "- OPTION B: Use an artifact availability table.",
                "",
                "## Author Decision Checklist",
                "",
                "- AUTHOR DECISION: Confirm the central claim.",
                "- AUTHOR DECISION: Select the target venue and scope.",
                "- AUTHOR DECISION: Approve final figures and tables.",
                "- TODO: Independently verify all claims against the bundle.",
                "- TODO: Convert this first draft into final prose only after human review.",
            ]
        )
        return "\n".join(lines).rstrip() + "\n"

    def _build_claim_backed_evidence_matrix(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        rows = [
            "# Claim Evidence Matrix",
            "",
            "This matrix is draft-only. Use only allowed claims for candidate manuscript prose.",
            "",
            "| Claim ID | Candidate claim | Allowed reason | Evidence artifacts | Human action |",
            "| --- | --- | --- | --- | --- |",
        ]
        citation_map = context.get("citation_map", {})
        for claim in context.get("allowed_claims", []):
            claim_id = str(claim.get("claim_id") or f"claim-{claim.get('index', 'unknown')}")
            evidence = citation_map.get(claim_id, [])
            evidence_text = "<br>".join(
                f"`{artifact.get('path') or artifact.get('artifact_id') or 'artifact'}`" for artifact in evidence
            ) or "TODO: resolve evidence artifact"
            rows.append(
                "| "
                + " | ".join(
                    [
                        self._md_table_cell(claim_id),
                        self._md_table_cell(str(claim.get("claim") or "")),
                        self._md_table_cell(str(claim.get("allowed_reason") or "")),
                        evidence_text,
                        "TODO: verify and rewrite",
                    ]
                )
                + " |"
            )
        blocked_claims = context.get("blocked_claims", [])
        if blocked_claims:
            rows.extend(
                [
                    "",
                    "## Blocked Claims",
                    "",
                    "Blocked claims are visible for limitations and diagnostics only. Do not cite them as supported results.",
                    "",
                    "| Claim ID | Reason | Human action |",
                    "| --- | --- | --- |",
                ]
            )
            for claim in blocked_claims:
                claim_id = str(claim.get("claim_id") or f"claim-{claim.get('index', 'unknown')}")
                rows.append(
                    f"| {self._md_table_cell(claim_id)} | {self._md_table_cell(str(claim.get('reason') or 'blocked'))} | TODO: address or omit |"
                )
        return "\n".join(rows) + "\n"

    def _build_claim_backed_figure_options(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        lines = [
            "# Figure And Table Options",
            "",
            "This file is a public draft choice set, not a final figure plan.",
            "",
            "## Generated Paper Draft Figures",
            "",
        ]
        for fig in payload.get("draft_figures", []):
            lines.append(
                f"- OPTION: `{fig.get('path')}` ({fig.get('kind')}, backend `{fig.get('backend')}`) - {fig.get('caption')}"
            )
        if not payload.get("draft_figures"):
            lines.append("- TODO: Generate framework and result figures before converting this draft into a full paper.")
        lines.extend(
            [
                "",
                "## Artifact-Backed Options",
                "",
            ]
        )
        dependencies = context.get("artifact_dependencies", [])
        if not dependencies:
            lines.append("- TODO: No artifact dependencies were resolved; do not create result figures yet.")
        for artifact in dependencies:
            artifact_id = artifact.get("artifact_id") or artifact.get("path") or "artifact"
            path = artifact.get("path") or "(path missing)"
            kind = str(artifact.get("kind") or "artifact")
            claim_ids = ", ".join(str(claim_id) for claim_id in artifact.get("claim_ids", [])) or "claim TBD"
            if kind in {"table", "csv"} or str(path).endswith(".csv"):
                option = "OPTION A: Use as a compact result table."
            elif kind in {"json", "metrics", "reproduction_status"} or str(path).endswith(".json"):
                option = "OPTION B: Summarize as a validation or reproduction status table."
            elif kind in {"log", "trace"} or str(path).endswith(".log"):
                option = "OPTION C: Cite as appendix evidence."
            else:
                option = "OPTION D: Review manually before choosing a visual form."
            lines.extend(
                [
                    f"### {artifact_id}",
                    "",
                    f"- Source: `{path}`",
                    f"- Supports: {claim_ids}",
                    f"- {option}",
                    "- AUTHOR DECISION: Decide whether this belongs in the main text or appendix.",
                    "- TODO: Verify the artifact can be regenerated or archived.",
                    "",
                ]
            )
        lines.extend(
            [
                "## Global Choices",
                "",
                "- OPTION A: one main evidence table plus appendix artifacts.",
                "- OPTION B: one headline reproduction/status figure plus a claim ledger.",
                "- OPTION C: appendix-only figures if the bundle is primarily a validation artifact.",
            ]
        )
        return "\n".join(lines).rstrip() + "\n"

    def _build_claim_backed_author_decisions(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        lines = [
            "# Author Decision Queue",
            "",
            "- AUTHOR DECISION: Confirm the target venue and audience before converting draft text into final prose.",
            "- AUTHOR DECISION: Choose the central claim from the allowed claim list.",
            "- AUTHOR DECISION: Decide whether blocked claims are mentioned only as limitations.",
            "- TODO: Verify all evidence artifacts in `claim_evidence_matrix.md`.",
            "- TODO: Add complete related-work citations.",
            "- TODO: Confirm artifact availability and archival plan.",
        ]
        for claim in context.get("allowed_claims", []):
            claim_id = str(claim.get("claim_id") or f"claim-{claim.get('index', 'unknown')}")
            lines.append(f"- AUTHOR DECISION: Decide final placement for `{claim_id}`.")
        return "\n".join(lines) + "\n"

    def _write_claim_backed_draft_figures(self, payload: dict[str, Any], rel_dir: str) -> dict[str, Any]:
        """Generate paper-style figure candidates for the public draft package."""

        summary = payload["bundle_summary"]
        context = payload["context"]
        title = payload.get("topic") or self.project.root.name.replace("-", " ").title()
        figures_dir = self.project.root / rel_dir / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        method_desc = self._paperbanana_method_prompt(title, summary, context)
        experiment_desc = self._paperbanana_experiment_prompt(title, summary, context)
        figure_specs = [
            {
                "filename": "system_architecture_paperbanana.png",
                "kind": "architecture_candidate",
                "caption": "Architecture candidate A: PaperBanana-generated system view of the AIRA result-bundle boundary consumed by ARA drafting.",
                "prompt": method_desc,
                "paperbanana_kind": "system",
            },
            {
                "filename": "experiment_setup_paperbanana.png",
                "kind": "experiment_setup_candidate",
                "caption": "Experiment setup candidate A: PaperBanana-generated execution, validation, and drafting pipeline for the current bundle.",
                "prompt": experiment_desc,
                "paperbanana_kind": "experiment",
            },
        ]

        figures: list[dict[str, Any]] = []
        for spec in figure_specs:
            output = figures_dir / spec["filename"]
            backend = self._try_paperbanana_figure(
                kind=str(spec["paperbanana_kind"]),
                title=title,
                prompt=str(spec["prompt"]),
                caption=str(spec["caption"]),
                output=output,
            )
            if backend is None:
                self._render_framework_figure(
                    output,
                    title=str(spec["caption"]).split(":", 1)[0],
                    subtitle=title,
                    nodes=self._framework_nodes(summary, context, str(spec["paperbanana_kind"])),
                )
                backend = "matplotlib_fallback"
            figures.append(self._figure_manifest_entry(rel_dir, output, str(spec["kind"]), str(spec["caption"]), backend))

        result_specs = [
            (
                "task_status_results.png",
                "result_candidate",
                "Result figure candidate B: task status counts from the result bundle.",
                lambda path: self._render_task_status_figure(path, summary),
            ),
            (
                "claim_evidence_coverage.png",
                "result_candidate",
                "Result figure candidate C: allowed claims, blocked claims, and evidence artifact coverage.",
                lambda path: self._render_claim_coverage_figure(path, context),
            ),
            (
                "artifact_dependency_matrix.png",
                "evidence_candidate",
                "Evidence figure candidate D: artifact dependency classes used by the draft claims.",
                lambda path: self._render_artifact_matrix_figure(path, context),
            ),
            (
                "reproduction_boundary.png",
                "mechanism_candidate",
                "Mechanism figure candidate E: reproduction and release boundary for turning draft claims into final paper claims.",
                lambda path: self._render_reproduction_boundary_figure(path, summary, context),
            ),
        ]
        for filename, kind, caption, renderer in result_specs:
            output = figures_dir / filename
            renderer(output)
            figures.append(self._figure_manifest_entry(rel_dir, output, kind, caption, "matplotlib"))

        return {
            "schema": "ara.claim_backed_draft_figure_manifest.v1",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "figures": figures,
        }

    def _try_paperbanana_figure(
        self,
        *,
        kind: str,
        title: str,
        prompt: str,
        caption: str,
        output: Path,
    ) -> str | None:
        diag_cfg = self.cfg.get("diagrams", {})
        if diag_cfg.get("backend") != "paperbanana":
            return None
        try:
            from ara.tools.diagram_generator import DiagramGenerator

            generator = DiagramGenerator(self.cfg)
            if not generator.paperbanana_ready():
                return None
            if kind == "system":
                result = generator.generate_system_diagram(
                    paper_title=title,
                    method_description=prompt,
                    output_path=str(output),
                )
            else:
                result = generator.generate_experiment_diagram(
                    experiment_setup=prompt,
                    output_path=str(output),
                )
            return "paperbanana" if result and output.exists() else None
        except Exception as exc:
            self.logger.warning("PaperBanana draft figure generation failed for %s: %s", output.name, exc)
            return None

    def _figure_manifest_entry(
        self, rel_dir: str, path: Path, kind: str, caption: str, backend: str
    ) -> dict[str, Any]:
        return {
            "path": f"{rel_dir}/figures/{path.name}",
            "filename": path.name,
            "kind": kind,
            "caption": caption,
            "backend": backend,
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
            "paperbanana_sidecar": f"{rel_dir}/figures/{path.name}.paperbanana.json"
            if Path(str(path) + ".paperbanana.json").exists()
            else None,
        }

    def _paperbanana_method_prompt(self, title: str, summary: dict[str, Any], context: dict[str, Any]) -> str:
        return (
            f"Paper draft title: {title}. Build a publication-quality system architecture diagram for a claim-backed "
            "research pipeline. Show AIRA as the experiment runner, dataset/model registry, execution policy gate, "
            "provenance ledger, reproduction status, result bundle, ARA claim checker, ARA draft generator, and human "
            "author decision layer. Mark the evidence boundary between AIRA and ARA. Include resource flags: "
            f"profile={summary['profile']}, network={summary['network_required']}, external datasets={summary['external_datasets_required']}, "
            f"GPU={summary['gpu_required']}, live model calls={summary['live_model_calls']}. Include counts: "
            f"allowed claims={context.get('allowed_claim_count', 0)}, blocked claims={context.get('blocked_claim_count', 0)}, "
            f"artifact dependencies={len(context.get('artifact_dependencies', []) or [])}."
        )

    def _paperbanana_experiment_prompt(self, title: str, summary: dict[str, Any], context: dict[str, Any]) -> str:
        return (
            f"Paper draft title: {title}. Build a publication-quality experiment pipeline diagram. Show production plan, "
            "policy check, external resource permissions, dataset/model registry lookup, command execution, task summary, "
            "artifact manifest, provenance, reproduction check, claim extraction, draft assembly, and release gate. "
            f"Use benchmark={summary['benchmark_id']}, dataset={summary['dataset_id']}, model={summary['model_id']}, "
            f"tasks={summary['task_count']}, passed={summary['passed_task_count']}, failed={summary['failed_task_count']}, "
            f"skipped={summary['skipped_task_count']}, reproduction={summary['reproduction_status']}."
        )

    def _framework_nodes(
        self, summary: dict[str, Any], context: dict[str, Any], kind: str
    ) -> list[tuple[str, str]]:
        if kind == "system":
            return [
                ("Experiment plan", f"profile={summary['profile']}"),
                ("AIRA runner", "policy + execution"),
                ("Registry", f"dataset={summary['dataset_id'][:24]}"),
                ("Result bundle", "manifest + artifacts"),
                ("Claim gate", f"allowed={context.get('allowed_claim_count', 0)}"),
                ("ARA draft", "choices + notes"),
            ]
        return [
            ("Plan", f"benchmark={summary['benchmark_id'][:24]}"),
            ("Policy", f"network={summary['network_required']}, gpu={summary['gpu_required']}"),
            ("Execute", f"tasks={summary['task_count']}"),
            ("Summarize", f"passed={summary['passed_task_count']} failed={summary['failed_task_count']}"),
            ("Reproduce", summary["reproduction_status"]),
            ("Draft", "figures + evidence"),
        ]

    def _render_framework_figure(
        self, path: Path, *, title: str, subtitle: str, nodes: list[tuple[str, str]]
    ) -> None:
        plt = self._matplotlib_pyplot()
        from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

        fig, ax = plt.subplots(figsize=(12, 6.75), dpi=180)
        ax.set_xlim(0, 12)
        ax.set_ylim(0, 7)
        ax.axis("off")
        ax.text(0.25, 6.55, title, fontsize=16, weight="bold", color="#1f2933")
        ax.text(0.25, 6.18, subtitle[:120], fontsize=9, color="#52606d")
        colors = ["#dbeafe", "#dcfce7", "#fef3c7", "#ede9fe", "#fee2e2", "#e0f2fe"]
        positions = [(0.4, 4.7), (3.1, 4.7), (5.8, 4.7), (8.5, 4.7), (3.1, 2.1), (7.0, 2.1)]
        for idx, ((name, detail), (x, y)) in enumerate(zip(nodes, positions)):
            box = FancyBboxPatch(
                (x, y),
                2.2,
                1.05,
                boxstyle="round,pad=0.06,rounding_size=0.08",
                linewidth=1.4,
                edgecolor="#334e68",
                facecolor=colors[idx % len(colors)],
            )
            ax.add_patch(box)
            ax.text(x + 0.12, y + 0.68, name, fontsize=10.5, weight="bold", color="#102a43")
            ax.text(x + 0.12, y + 0.28, detail[:34], fontsize=8.5, color="#334e68")
        arrows = [((2.6, 5.22), (3.05, 5.22)), ((5.3, 5.22), (5.75, 5.22)), ((8.0, 5.22), (8.45, 5.22)), ((9.6, 4.65), (8.3, 3.2)), ((5.1, 2.62), (6.95, 2.62))]
        for start, end in arrows:
            ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=16, linewidth=1.3, color="#486581"))
        ax.text(0.45, 1.05, "Draft note: keep this candidate only if the final paper emphasizes pipeline mechanics.", fontsize=9, color="#7b341e")
        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    def _render_task_status_figure(self, path: Path, summary: dict[str, Any]) -> None:
        plt = self._matplotlib_pyplot()
        labels = ["Passed", "Failed", "Skipped"]
        values = [summary["passed_task_count"], summary["failed_task_count"], summary["skipped_task_count"]]
        fig, ax = plt.subplots(figsize=(9, 5), dpi=180)
        ax.bar(labels, values, color=["#2f855a", "#c53030", "#b7791f"])
        ax.set_ylabel("Task count")
        ax.set_title("Task Status Summary")
        for idx, value in enumerate(values):
            ax.text(idx, value + 0.05, str(value), ha="center", va="bottom", fontsize=11)
        ax.set_ylim(0, max(values + [1]) + 1)
        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    def _render_claim_coverage_figure(self, path: Path, context: dict[str, Any]) -> None:
        plt = self._matplotlib_pyplot()
        labels = ["Allowed claims", "Blocked claims", "Evidence artifacts"]
        values = [
            int(context.get("allowed_claim_count") or 0),
            int(context.get("blocked_claim_count") or 0),
            len(context.get("artifact_dependencies", []) or []),
        ]
        fig, ax = plt.subplots(figsize=(9, 5), dpi=180)
        ax.barh(labels, values, color=["#3182ce", "#e53e3e", "#805ad5"])
        ax.set_xlabel("Count")
        ax.set_title("Claim/Evidence Coverage")
        for idx, value in enumerate(values):
            ax.text(value + 0.05, idx, str(value), va="center", fontsize=11)
        ax.set_xlim(0, max(values + [1]) + 1)
        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    def _render_artifact_matrix_figure(self, path: Path, context: dict[str, Any]) -> None:
        plt = self._matplotlib_pyplot()
        deps = [dep for dep in context.get("artifact_dependencies", []) if isinstance(dep, dict)]
        counts: dict[str, int] = {}
        for dep in deps:
            kind = str(dep.get("kind") or "artifact")
            counts[kind] = counts.get(kind, 0) + 1
        if not counts:
            counts = {"artifact": 1}
        labels = list(counts)
        values = [counts[label] for label in labels]
        fig, ax = plt.subplots(figsize=(10, 5), dpi=180)
        ax.pie(values, labels=labels, autopct="%1.0f%%", startangle=90, textprops={"fontsize": 8})
        ax.set_title("Artifact Dependency Mix")
        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    def _render_reproduction_boundary_figure(self, path: Path, summary: dict[str, Any], context: dict[str, Any]) -> None:
        plt = self._matplotlib_pyplot()
        from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

        fig, ax = plt.subplots(figsize=(11, 5.5), dpi=180)
        ax.set_xlim(0, 11)
        ax.set_ylim(0, 5.5)
        ax.axis("off")
        stages = [
            ("Bundle", f"{len(context.get('artifact_dependencies', []) or [])} artifacts"),
            ("Claim gate", f"{context.get('allowed_claim_count', 0)} allowed"),
            ("Reproduce", summary["reproduction_status"]),
            ("Author edit", "choose/fill/delete"),
            ("Release", "final paper"),
        ]
        for idx, (name, detail) in enumerate(stages):
            x = 0.5 + idx * 2.05
            box = FancyBboxPatch((x, 2.35), 1.55, 0.92, boxstyle="round,pad=0.05", facecolor="#edf2f7", edgecolor="#2d3748")
            ax.add_patch(box)
            ax.text(x + 0.1, 2.92, name, fontsize=9.5, weight="bold")
            ax.text(x + 0.1, 2.58, str(detail)[:18], fontsize=8)
            if idx < len(stages) - 1:
                ax.add_patch(FancyArrowPatch((x + 1.6, 2.8), (x + 2.0, 2.8), arrowstyle="-|>", mutation_scale=14, color="#4a5568"))
        ax.text(0.55, 4.35, "Reproduction boundary: claims graduate from draft to final only after artifact and author checks.", fontsize=12, weight="bold")
        ax.text(0.55, 1.25, "Draft extras deliberately make the manuscript longer than the final paper; unresolved notes and unchosen alternatives are deleted during finalization.", fontsize=9, color="#744210")
        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)

    @staticmethod
    def _matplotlib_pyplot():
        import os

        os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt

    def _build_claim_backed_draft_tex(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        title = payload.get("topic") or self.project.root.name.replace("-", " ").title()
        claims = context.get("allowed_claims", [])
        blocked_claims = context.get("blocked_claims", [])
        citation_map = context.get("citation_map", {})
        limitations = context.get("limitations", {})
        bundle_limitations = limitations.get("bundle") if isinstance(limitations, dict) else ""

        summary = payload.get("bundle_summary") or self._bundle_summary(payload)
        figures = {str(fig.get("filename")): fig for fig in payload.get("draft_figures", []) if isinstance(fig, dict)}
        title_options = self._title_options(title, summary)
        display_title = title_options[0]
        abstract_options = self._abstract_options(title, summary, claims)
        claim_paragraphs: list[str] = []
        for index, claim in enumerate(claims, start=1):
            claim_id = str(claim.get("claim_id") or f"claim-{index}")
            claim_text = str(claim.get("claim") or "Claim text missing from bundle.")
            evidence = citation_map.get(claim_id, [])
            evidence_text = "; ".join(
                f"{artifact.get('artifact_id') or artifact.get('path')}: {artifact.get('path') or 'path missing'}"
                for artifact in evidence[:6]
            ) or "evidence path requires author verification"
            claim_paragraphs.append(
                "\\paragraph{Draft claim "
                + self._tex_escape(str(index))
                + ".} "
                + self._tex_escape(claim_text)
                + " "
                + self._draft_note(
                    "Author decision: decide whether this claim belongs in the abstract, main results, or appendix. "
                    f"Evidence to verify: {evidence_text}."
                )
            )
        result_summary = self._result_summary_sentence(summary)
        blocked_text = (
            "No blocked claims were present in the current context."
            if not blocked_claims
            else "The current context contains blocked claims that must stay out of the abstract and headline results."
        )
        limitations_items = self._limitation_items(bundle_limitations, blocked_text)
        appendix_rows = self._artifact_dependency_rows(context)
        claim_table_rows = self._claim_table_rows(claims, citation_map)

        tex = [
            r"\documentclass[11pt]{article}",
            r"\usepackage[margin=1in]{geometry}",
            r"\usepackage{fancyhdr}",
            r"\usepackage{hyperref}",
            r"\usepackage{graphicx}",
            r"\usepackage{booktabs}",
            r"\usepackage{array}",
            r"\usepackage{longtable}",
            r"\usepackage{xcolor}",
            r"\usepackage[T1]{fontenc}",
            r"\usepackage[utf8]{inputenc}",
            r"\setlength{\parskip}{0.65em}",
            r"\setlength{\parindent}{0pt}",
            r"\pagestyle{fancy}",
            r"\fancyhf{}",
            r"\fancyhead[L]{DRAFT}",
            r"\fancyhead[R]{Composable manuscript draft}",
            r"\fancyfoot[C]{DRAFT -- author choices, evidence checks, and editorial decisions pending -- \thepage}",
            r"\newcommand{\draftnote}[1]{\par\noindent\fbox{\parbox{0.95\linewidth}{\textbf{Draft note.} #1}}\par}",
            r"\newcommand{\authordecision}[1]{\par\noindent\fbox{\parbox{0.95\linewidth}{\textbf{Author decision.} #1}}\par}",
            r"\newcommand{\drafttodo}[1]{\par\noindent\fbox{\parbox{0.95\linewidth}{\textbf{TODO before final.} #1}}\par}",
            r"\newcommand{\choiceblock}[2]{\par\noindent\textbf{#1.} #2\par}",
            r"\newcommand{\draftgap}[1]{\par\noindent\fcolorbox{orange}{yellow!10}{\parbox{0.95\linewidth}{\textbf{Author fill gap.} #1}}\par}",
            r"\begin{document}",
            r"\begin{center}",
            r"{\Large \textbf{DRAFT: " + self._tex_escape(display_title) + r"}}\\[0.5em]",
            r"{\large Claim-backed composable manuscript draft}\\[0.5em]",
            r"\textbf{Status:} paper draft, not final manuscript. Human author review required.",
            r"\end{center}",
            self._draft_note("This PDF is intended to be a real first paper draft. It contains complete manuscript prose, figure candidates, and result interpretation, but it deliberately leaves author-facing choices in place."),
            r"\section*{Assembly Control Page}",
            self._tex_escape(
                "Use this page as the decision surface for turning the draft into a final manuscript. "
                "The paper body below is written as a coherent initial manuscript; the highlighted boxes mark places where the author should select a title, choose one figure framing, verify evidence, fill missing citations, and decide whether optional paragraphs remain in the final version."
            ),
            r"\subsection*{Study Brief}",
            self._tex_escape(
                str(title).strip()
                or "No external study brief was supplied; the draft title was inferred from project and bundle metadata."
            ),
            self._author_decision("Select one title, one abstract variant, one architecture figure, and one primary result figure before producing the final paper."),
            r"\subsection*{Candidate Title Options}",
            r"\begin{enumerate}",
            *[r"\item " + self._tex_escape(option) for option in title_options],
            r"\end{enumerate}",
            r"\subsection*{Abstract Variants}",
            *[self._choice_block(f"Abstract option {idx}", abstract) for idx, abstract in enumerate(abstract_options, start=1)],
            self._draft_todo("Replace citation placeholders with venue-appropriate related work and verify every numeric or resource claim against the bundle artifacts."),
            r"\clearpage",
            r"\begin{abstract}",
            self._tex_escape(abstract_options[0]),
            r"\end{abstract}",
            r"\section{Introduction}",
            self._tex_escape(
                "Modern research automation systems can generate experiments, reports, and manuscript text faster than a human author can inspect the full evidentiary chain. "
                "That acceleration is useful only when the system preserves a visible boundary between what was executed and what the manuscript is allowed to claim. "
                "The central problem addressed by this draft is therefore not merely whether a research agent can produce text, but whether it can produce a paper-like manuscript draft whose claims remain traceable to a result bundle, a reproduction status artifact, and a concrete execution ledger."
            ),
            self._tex_escape(
                "The system studied here separates AI/ML experiment execution from manuscript drafting. "
                "AIRA owns the experiment runner, dataset and model registry surface, policy report, execution trace, provenance, and run ledger. "
                "ARA consumes only the manifest-declared bundle interface and then writes a claim-backed draft. "
                "This split is meant to prevent the platform layer from silently inheriting domain-specific experiment code while still allowing it to prepare a paper draft that is useful to human authors."
            ),
            self._choice_block(
                "Opening paragraph option B",
                "If the final paper should emphasize experiment orchestration rather than reproducibility, begin with the migration problem: legacy ARA could execute AI/ML experiments directly, but the refactored architecture needs AIRA to own that capability without degrading ARA's paper pipeline.",
            ),
            self._choice_block(
                "Opening paragraph option C",
                "If the final paper should target systems reviewers, begin with the interface contract: a research platform should be able to consume domain evidence without importing the domain runner, and the result bundle is the narrow waist of that architecture.",
            ),
            self._tex_escape(
                "This draft makes three conservative contributions. "
                "First, it describes an explicit experiment profile boundary in which deterministic local execution and open production execution are separate modes. "
                "Second, it describes a result bundle contract that carries task status, policy checks, provenance, reproduction status, and materialized artifacts. "
                "Third, it demonstrates how a manuscript draft can be generated from allowed claims rather than from unrestricted prose expansion."
            ),
            r"Computational reproducibility work has repeatedly shown that claims become fragile when papers detach prose from code, data, execution environment, and provenance records \cite{peng2011reproducible,stodden2010enabling,sandve2013ten,rule2019ten}. The draft follows that premise but moves the control point into manuscript assembly: a claim is not merely easier to audit after publication; it is prevented from entering the draft unless the bundle exposes the necessary evidence.",
            self._tex_escape(
                "The paper should also be read as an architectural migration argument. "
                "Older ARA projects could place experiment execution, paper drafting, figures, and revision machinery in one broad pipeline. "
                "The refactored design makes that boundary sharper: AIRA is the AI/ML laboratory responsible for realistic experiment execution, while ARA is the research control plane that ingests a result bundle, checks claims, and creates a draft for human authors. "
                "The draft therefore has to be rich enough to support real paper editing, but still constrained enough that unsupported results cannot be smuggled into polished prose."
            ),
            self._author_decision("Choose whether the final introduction frames the paper as a reproducibility contribution, a systems architecture contribution, or a migration case study."),
            r"\section{Related Work and Positioning}",
            self._tex_escape(
                "This manuscript sits between three bodies of work. "
                "The first is reproducible machine learning infrastructure, including benchmark harnesses, dataset registries, model registries, and artifact tracking systems. "
                "The second is research-agent orchestration, where planning and execution are split across specialized tools or domain laboratories. "
                "The third is scientific writing support, where draft generation must avoid inventing claims that the underlying experiment did not support. "
                "The current draft uses placeholder citation slots rather than fabricated bibliography entries because the bundle does not carry a verified literature review."
            ),
            r"Reproducible-research guidelines emphasize preserving analysis scripts, intermediate artifacts, parameters, and enough context for rerun or inspection \cite{boettiger2015docker,davison2012automated,rule2019ten}. Workflow and provenance systems add a complementary view: a result should be attached to lineage, execution steps, and metadata rather than described only through final tables \cite{gil2007workflows,moreau2011opm}. The result-bundle interface in this draft borrows that orientation but narrows it to paper generation: the artifact boundary determines which sentences can be written.",
            r"Experiment tracking systems such as MLflow and Sacred demonstrate that practical machine-learning projects can retain run metadata, metrics, parameters, and artifacts at scale \cite{zaharia2018mlflow,greff2017sacred}. Documentation frameworks such as model cards, datasheets, and data statements address adjacent reporting problems by making intended use, dataset context, and model behavior more explicit \cite{mitchell2019modelcards,gebru2021datasheets,bender2018datastatements}. This draft positions AIRA and ARA between those traditions: the laboratory records execution evidence, and the drafting layer turns only validated evidence into manuscript material.",
            r"Artifact evaluation and reproducibility checklists provide the evaluation culture behind this design \cite{pineau2021improving,collberg2016repeatability}. The difference is procedural. A checklist may ask authors to disclose data, code, dependencies, and compute; a claim-backed draft asks the writing system to know which bundle fields support each claim before the author begins final polishing.",
            self._draft_todo("Review the candidate reference set near the end of this draft. It is intentionally over-complete so the author can delete irrelevant references and replace placeholder positioning with venue-specific related work."),
            self._choice_block(
                "Related-work paragraph option A",
                "A final version can position AIRA as an experiment execution analogue to benchmark harnesses: the important distinction is that AIRA records profile policy and result-bundle evidence specifically for downstream paper drafting.",
            ),
            self._choice_block(
                "Related-work paragraph option B",
                "A final version can instead position the contribution as a claim-bound writing mechanism: the novelty is not a new model or dataset, but the contract that prevents a draft from exceeding reproduced evidence.",
            ),
            r"\section{System Overview}",
            self._tex_escape(
                "The architecture uses a narrow interface between domain execution and paper drafting. "
                f"In the observed run, the AIRA runner profile was {summary['profile']}, deterministic was recorded as {summary['deterministic']}, and the resource flags recorded network={summary['network_required']}, external datasets={summary['external_datasets_required']}, GPU={summary['gpu_required']}, and live model calls={summary['live_model_calls']}. "
                "These fields are not decorative metadata; they are the conditions under which a reader should interpret reproducibility. "
                "The draft therefore treats the bundle itself as a first-class experimental object."
            ),
            self._tex_escape(
                "The control plane has three responsibilities in this architecture. "
                "First, it decides which laboratory should execute a proposed study and what dispatch profile is allowed. "
                "Second, it ingests the returned bundle through a stable contract rather than through private laboratory internals. "
                "Third, it exposes a drafting context that contains allowed claims, blocked claims, citation maps, artifact dependencies, and limitations. "
                "Those responsibilities are separated so that the drafting component cannot silently recover missing experiment details by reading arbitrary code or logs."
            ),
            self._tex_escape(
                "The laboratory layer has a different responsibility. "
                "AIRA may run local deterministic fixtures, production-local jobs, or production-open experiments with external resources when explicitly configured. "
                "For open-profile work, the important promise is not bit-for-bit determinism; it is that the bundle records policy, resource permissions, provenance, task status, and enough materialized artifacts for a reviewer to understand what was actually executed. "
                "The manuscript draft must preserve that distinction in its wording."
            ),
            self._draft_figure_tex(figures, "system_architecture_paperbanana.png", "fig:architecture-a"),
            self._choice_block(
                "Architecture paragraph option A",
                "Use the figure above as the main paper architecture if the final submission emphasizes the platform boundary: AIRA owns the experiment runner and registry, while ARA owns claim checking and drafting.",
            ),
            self._choice_block(
                "Architecture paragraph option B",
                "Use a stricter governance framing if the final submission targets artifact-evaluation reviewers: the important object is not the diagrammed pipeline alone, but the policy, provenance, and reproduction evidence attached to every transition.",
            ),
            self._author_decision("Choose whether the final architecture section keeps the PaperBanana system figure as the main figure, moves it to appendix, or asks PaperBanana for a revised visual metaphor."),
            r"\section{Method}",
            r"\subsection{Experiment Profile Boundary}",
            self._tex_escape(
                "The method begins with a profile boundary. "
                "The deterministic profile is intended for CI, smoke tests, and public reproduction gates. "
                "The open production profile is intended for real AI/ML experiments that may download data, install packages, use GPU resources, call live models, or run external commands. "
                "The two profiles share the same bundle contract but make different reproducibility promises. "
                "A deterministic run can be expected to replay from local artifacts, whereas an open run must additionally preserve package versions, external data fingerprints, model or API identifiers, credential attestations, and hardware notes."
            ),
            self._tex_escape(
                "The profile boundary is also a writing boundary. "
                "A deterministic fixture can support claims about exact rerun behavior inside the sealed environment. "
                "A production-open run can support claims about explicit resource use, policy checking, and materialized evidence, but it should not be described as deterministic unless the returned bundle proves that property. "
                "The drafting module therefore treats profile metadata as part of the claim evidence rather than as background configuration."
            ),
            self._choice_block(
                "Method paragraph option",
                "For a shorter systems paper, collapse the profile boundary into one paragraph and move package, GPU, and live-model details to the appendix.",
            ),
            r"\subsection{Result Bundle Contract}",
            self._tex_escape(
                "The result bundle contains the production plan, policy report, execution trace, task summary, provenance artifact, reproduction status, run ledger entry, and materialized task outputs. "
                "A claim can enter the draft only if it is supported by declared artifacts and carries a reproduced or confirmed status. "
                "This rule is deliberately stricter than ordinary narrative report generation: the writing component does not inspect arbitrary logs and invent a conclusion; it receives a bounded claim context and converts that context into candidate manuscript prose."
            ),
            self._tex_escape(
                "The contract is useful because it converts a broad experiment directory into a smaller set of citable objects. "
                "The manifest identifies the run and profile; the artifact manifest identifies materialized evidence; the claim inventory states which sentences are eligible for drafting; the citation map binds those sentences to artifact paths; and the limitation field carries warnings that should not be lost during polishing. "
                "This bundle-shaped input is what allows a public ARA draft to be substantial without reverting to the old behavior of freely composing a final manuscript from unrestricted project state."
            ),
            r"\subsection{Draft Generation Procedure}",
            self._tex_escape(
                "The drafting procedure is deterministic and local. "
                "It reads the validated bundle context, extracts allowed claims, maps each allowed claim to supporting artifacts, and writes a LaTeX manuscript draft. "
                "Instead of emitting a final paper, it emits a composable first draft with alternative titles, alternative abstracts, architecture figure candidates, result figure candidates, editorial notes, reviewer-style objections, and explicit author decisions. "
                "When the author chooses among the alternatives and fills the marked gaps, the manuscript can be collapsed into a conventional final paper."
            ),
            self._tex_escape(
                "The procedure intentionally over-produces useful paper material. "
                "A final author may not keep every title, abstract, figure, mechanism paragraph, or reviewer comment, but those elements must exist so that the draft behaves like a serious paper-editing artifact rather than a short outline. "
                "The important constraint is not page count; it is that the draft contains enough method, evidence, figure, limitation, and reference material for an author to make informed deletions and edits."
            ),
            r"\section{Experimental Setup}",
            self._tex_escape(
                f"The demonstration run used benchmark id {summary['benchmark_id']} with dataset id {summary['dataset_id']} and model id {summary['model_id']}. "
                f"The execution trace reports {summary['task_count']} declared tasks, of which {summary['passed_task_count']} passed, {summary['failed_task_count']} failed, and {summary['skipped_task_count']} were skipped. "
                "The plan is intentionally small in the fixture run, but the contract is the same contract used for open-resource execution. "
                "The important experimental unit is therefore the preservation of an auditable execution boundary rather than the magnitude of the fixture itself."
            ),
            self._tex_escape(
                "A full production study should expand this setup into ordinary empirical detail: data source, dataset version, sampling policy, model family, model checkpoint or API version, hardware, package versions, runtime budget, credentials or license attestations, and the exact metric definitions used by the benchmark. "
                "The present draft keeps those fields visible as author work rather than filling them with invented values. "
                "If a later AIRA bundle supplies those details, this section should be rewritten as a conventional experimental setup rather than as a fixture description."
            ),
            self._tex_escape(
                "The evaluation unit is also broader than the task summary alone. "
                "The draft treats policy reports, execution traces, provenance files, reproduction status, task summaries, run ledger entries, and materialized outputs as parts of the experimental record. "
                "That choice is important for paper quality: a result section with only a metric table would look complete but would not explain why the claim is admissible."
            ),
            self._draft_figure_tex(figures, "experiment_setup_paperbanana.png", "fig:experiment-setup"),
            self._draft_todo("For a submission draft, replace the fixture-scale setup with the real dataset source, model family, hardware, package versions, license attestations, and evaluation metrics from the production run."),
            self._choice_block(
                "Experimental setup option",
                "If reviewers are expected to ask for conventional ML metrics, add a subsection here that reports dataset size, train/validation/test split, model hyperparameters, GPU type, wall-clock time, and statistical test plan.",
            ),
            r"\section{Results}",
            self._tex_escape(result_summary),
            self._tex_escape(
                "The result narrative is therefore organized around evidence availability before it is organized around performance. "
                "In a conventional benchmark paper, this section would normally begin with a metric comparison. "
                "Here, the first result is that the run produced a bundle from which ARA can derive a claim-backed drafting context. "
                "The distinction matters because the draft can be useful even when the experiment is a systems validation run rather than a high-variance model-quality study."
            ),
            self._tex_escape(
                "The figures below provide alternative result framings. "
                "The task-status figure is appropriate when the paper emphasizes execution completion and failure isolation. "
                "The claim/evidence coverage figure is more appropriate when the paper emphasizes manuscript safety and the boundary between allowed and blocked claims. "
                "A final author can keep either figure, both figures, or replace them with richer plots if a production bundle supplies model-performance metrics."
            ),
            self._draft_figure_tex(figures, "task_status_results.png", "fig:task-status"),
            self._draft_figure_tex(figures, "claim_evidence_coverage.png", "fig:claim-coverage"),
            r"\subsection{Claim-Level Results}",
            *(claim_paragraphs or [self._tex_escape("No allowed claims were available; results prose must remain empty until evidence is supplied.")]),
            self._tex_escape(
                "The main interpretation is that the draft can cite execution capability only through the bundle artifacts. "
                "The current claim should not be expanded into claims about model quality, dataset representativeness, or scientific novelty unless a later production bundle supplies those measurements. "
                "This is the main difference between a claim-backed manuscript draft and a conventional generated report: the system is allowed to be useful, but it is not allowed to be overconfident."
            ),
            self._tex_escape(
                "This conservative interpretation should be preserved even when the final manuscript becomes more polished. "
                "A fluent paper can still overclaim if it blurs fixture validation, production execution, and broad scientific evidence. "
                "For that reason, the draft states the result at the level of the bundle contract and invites the author to strengthen it only when additional evidence is present."
            ),
            r"\subsection{Evidence Table}",
            r"\begin{center}",
            r"\begin{tabular}{p{0.22\linewidth}p{0.30\linewidth}p{0.36\linewidth}}",
            r"\textbf{Claim} & \textbf{Status} & \textbf{Primary evidence} \\ \hline",
            *claim_table_rows,
            r"\end{tabular}",
            r"\end{center}",
            self._author_decision("Choose the task-status figure for a compact systems result, the claim/evidence figure for a writing-boundary result, or keep both if the final paper is systems-oriented."),
            r"\section{Mechanism Diagnostics}",
            self._tex_escape(
                "A normal final paper would likely compress this mechanism material into one subsection. "
                "The draft keeps it expanded because the author needs enough material to decide which result story survives final editing. "
                "The first diagnostic view asks whether the artifact dependencies are diverse enough to support a manuscript claim rather than a single log-derived assertion. "
                "The second diagnostic view asks where a claim leaves the draft layer and becomes eligible for release. "
                "Together, these figures turn the draft into a selection workspace: the author can retain the diagnostic figure that best matches the target venue and delete the other during finalization."
            ),
            self._tex_escape(
                "The artifact-mix diagnostic is not intended to prove scientific validity by itself. "
                "It helps the author inspect whether the draft is leaning on a narrow evidence source or on a broader record that includes policy, execution, provenance, reproduction, and task output artifacts. "
                "A narrow evidence mix may still be acceptable for a short systems note, but it should trigger a limitation in a full research paper."
            ),
            self._tex_escape(
                "The reproduction-boundary diagnostic serves a different purpose. "
                "It maps the transition from a provisional draft claim to a final paper claim. "
                "A claim that appears in the draft can remain marked for author action until the relevant artifacts have been checked, the reproduction status has been reviewed, and the final wording has been chosen. "
                "This keeps the draft productive without allowing it to become a hidden final manuscript."
            ),
            self._draft_figure_tex(figures, "artifact_dependency_matrix.png", "fig:artifact-matrix"),
            self._draft_figure_tex(figures, "reproduction_boundary.png", "fig:reproduction-boundary"),
            self._choice_block(
                "Mechanism paragraph option A",
                "For an ML systems venue, keep the artifact dependency figure and describe it as an operational audit of the evidence surface.",
            ),
            self._choice_block(
                "Mechanism paragraph option B",
                "For a reproducibility venue, keep the reproduction boundary figure and describe it as the transition from provisional draft claims to final paper claims.",
            ),
            self._draft_gap("If a real production run supplies model-performance metrics, add one paragraph here comparing benchmark quality, uncertainty, runtime, and cost against the production-local baseline."),
            r"\section{Discussion}",
            self._tex_escape(
                "The results support a systems claim rather than a model-performance claim. "
                "AIRA can now execute an open production plan under an explicit profile and emit the evidence artifacts that ARA needs for drafting. "
                "ARA can consume those artifacts without importing AIRA internals. "
                "The draft can therefore be prepared from a narrow bundle interface, which is a stronger boundary than allowing the writing layer to read arbitrary experiment code or logs."
            ),
            self._tex_escape(
                "The main practical implication is that public ARA can regain a substantial paper-drafting experience without taking back ownership of AI/ML experiment execution. "
                "That separation matters operationally because the laboratory repository can evolve provider adapters, dataset access, GPU execution, and benchmark-specific logic independently, while the platform repository maintains stable rules for evidence ingestion and writing. "
                "A public draft can therefore be rich in paper structure and figures while remaining conservative about what it claims."
            ),
            self._tex_escape(
                "The second implication concerns author control. "
                "A thin scaffold forces the author to invent most of the paper from scratch, while a finished-looking manuscript can hide unsupported choices. "
                "The intended middle ground is a dense first draft: enough prose, figures, references, and alternatives to resemble a real paper, but with unresolved decisions still visible. "
                "The quality target is therefore editorial usefulness under evidence constraints, not automatic finality."
            ),
            self._choice_block(
                "Discussion paragraph option A",
                "If the final paper emphasizes migration, state that old ARA experiment freedom has moved into AIRA while the public platform remains an evidence consumer.",
            ),
            self._choice_block(
                "Discussion paragraph option B",
                "If the final paper emphasizes reproducibility, state that open-resource experiments are not deterministic by default but can still be made auditable through recorded fingerprints and run ledgers.",
            ),
            self._choice_block(
                "Discussion paragraph option C",
                "If the final paper emphasizes writing, state that the draft is deliberately composable: the author chooses claims, paragraphs, and figures rather than accepting a single opaque generated manuscript.",
            ),
            r"\section{Threats to Validity}",
            self._tex_escape(
                "The current evidence is limited by the bundle that was supplied. "
                "When the bundle is a fixture or smoke run, it can validate the pipeline contract but cannot establish broad model-performance results. "
                "When the bundle is an open production run, it can use realistic data and models, but the paper must record any dependence on network retrieval, hosted services, package versions, credentials, and hardware state. "
                "The drafting module also cannot verify literature coverage by itself; citation quality remains a human responsibility unless a verified literature bundle is supplied."
            ),
            self._tex_escape(
                "Several failure modes remain outside the present draft. "
                "A bundle can be internally consistent yet still omit the evidence needed for a broader scientific claim. "
                "A reproduced fixture can validate a software contract without validating generalization across datasets. "
                "A PaperBanana diagram can make an architecture legible while still requiring human inspection of labels, scope, and visual emphasis. "
                "A reference list can provide useful candidates while still requiring venue-specific selection and verification."
            ),
            r"\begin{itemize}",
            *[r"\item " + self._tex_escape(item) for item in limitations_items],
            r"\end{itemize}",
            self._draft_todo("Before final submission, replace this limitation list with prose tailored to the target venue and the actual production run."),
            r"\section{Conclusion}",
            self._tex_escape(
                "This draft describes a claim-backed manuscript pipeline in which AIRA owns open AI/ML experiment execution and ARA owns evidence-bounded drafting. "
                "The resulting PDF is not merely a note about the system: it is a first-pass manuscript with a title set, abstract variants, architecture alternatives, result visualizations, methods prose, discussion alternatives, and a concrete evidence table. "
                "The remaining author work is explicit: select among the alternatives, fill the marked evidence and citation gaps, verify the artifacts, and collapse the decision boxes into final prose."
            ),
            self._tex_escape(
                "The core conclusion should remain modest unless a richer production bundle is supplied. "
                "The demonstrated value is a drafting architecture that can preserve evidence boundaries while still producing a paper-like artifact for human editing. "
                "The draft does not claim that every downstream manuscript will be correct, nor that the laboratory run proves broad empirical superiority. "
                "It claims that the writing surface can be made accountable to the experiment bundle."
            ),
            self._author_decision("Final conclusion should choose one primary contribution: production experiment migration, result-bundle reproducibility, or composable claim-backed drafting."),
            r"\section{Composable Draft Workspace}",
            self._tex_escape(
                "This section is intentionally longer than a final-paper section. "
                "It preserves candidate text that a human author may keep, merge, or delete. "
                "A finished paper would normally remove this workspace, absorb the selected sentences into the introduction, method, and discussion, and discard the unchosen alternatives. "
                "The draft keeps the workspace visible because the purpose of the public ARA drafting path is to provide a rich decision surface rather than one prematurely optimized narrative."
            ),
            self._choice_block(
                "Contribution wording option 1",
                "This paper contributes an evidence-boundary architecture for AI/ML experiment reporting: AIRA executes and records the experiment, while ARA converts only validated bundle claims into paper text.",
            ),
            self._choice_block(
                "Contribution wording option 2",
                "This paper contributes a manuscript-time claim gate that prevents draft prose from exceeding the artifacts preserved by an experiment runner.",
            ),
            self._choice_block(
                "Contribution wording option 3",
                "This paper contributes a migration case study showing how legacy AI/ML experiment execution can move out of ARA and into AIRA without losing the paper-generation interface.",
            ),
            self._draft_gap("Pick one contribution sentence, then rewrite the abstract, final introduction paragraph, and conclusion so they all use the same scope."),
            self._choice_block(
                "Result wording option 1",
                "The observed run supports a systems result: the bundle contract preserved enough evidence for ARA to produce a claim-backed paper draft with explicit figure, claim, and artifact dependencies.",
            ),
            self._choice_block(
                "Result wording option 2",
                "The observed run supports a reproducibility result: a non-final draft can remain useful while exposing which claims are reproduced, which evidence files support them, and which final statements still require author verification.",
            ),
            self._choice_block(
                "Result wording option 3",
                "The observed run supports a migration result: open-resource AI/ML execution can be owned by AIRA while the ARA paper layer remains an evidence consumer rather than a hidden experiment runner.",
            ),
            self._draft_todo("Delete this workspace section before final submission after selected alternatives have been merged into the main paper body."),
            r"\clearpage",
            r"\section{Preliminary Reviewer Comments}",
            r"\begin{enumerate}",
            r"\item " + self._tex_escape("Reviewer 1: The paper has a coherent systems story, but it must distinguish fixture validation from full empirical validation."),
            r"\item " + self._tex_escape("Reviewer 2: The architecture figures are useful; choose one primary diagram and move the alternative to appendix or supplementary material."),
            r"\item " + self._tex_escape("Reviewer 3: The claim-bound drafting idea is promising, but the final version needs real related work and a stronger explanation of what is not claimed."),
            r"\item " + self._tex_escape("Reviewer 4: If production-open uses live APIs or downloaded data, the final artifact must include model/API versions, package lockfile, hardware summary, and license notes."),
            r"\end{enumerate}",
            r"\section{Author Decision Checklist}",
            r"\begin{itemize}",
            r"\item Select one title and one abstract variant.",
            r"\item Choose architecture Figure 1A or 1B as the main figure.",
            r"\item Choose result Figure 2A or 2B as the headline result figure, or keep both for a systems venue.",
            r"\item Fill citation placeholders with verified related work.",
            r"\item Replace fixture-scale setup text with real production run details when available.",
            r"\item Verify every artifact path in the evidence matrix.",
            r"\item Decide whether blocked or unsupported claims appear in limitations or are omitted.",
            r"\item Collapse draft notes and optional paragraphs into final prose.",
            r"\end{itemize}",
            self._candidate_reference_set_tex(payload.get("candidate_references")),
            r"\section{Appendix A: Artifact Dependency Matrix}",
            r"\begin{center}",
            r"\begin{tabular}{p{0.22\linewidth}p{0.24\linewidth}p{0.42\linewidth}}",
            r"\textbf{Artifact} & \textbf{Kind} & \textbf{Use in paper} \\ \hline",
            *appendix_rows,
            r"\end{tabular}",
            r"\end{center}",
            self._draft_todo("Move this matrix to supplementary material or convert it into an artifact availability statement for the target venue."),
            r"\section{Appendix B: Draft Deletion Plan}",
            self._tex_escape(
                "A mature first draft should be longer than the final paper because it carries alternatives, editorial notes, reviewer-style objections, and evidence-selection material. "
                "The expected finalization path is to delete the assembly control page, remove unchosen title and abstract variants, keep one architecture figure, keep one or two result figures, merge the best optional paragraphs into the paper body, and move the artifact matrix to supplementary material. "
                "After that reduction, the resulting paper should preserve the evidence discipline established in this draft while matching the target venue's own length and formatting expectations."
            ),
            r"\begin{itemize}",
            r"\item Delete unselected abstract variants after the author chooses the final framing.",
            r"\item Delete one of the architecture/experiment figure candidates unless the target venue rewards detailed systems diagrams.",
            r"\item Delete the composable workspace after selected contribution and result wording has been merged.",
            r"\item Convert TODO boxes into ordinary limitation or artifact-availability prose.",
            r"\item Keep the evidence table or artifact matrix only if the venue permits an appendix.",
            r"\end{itemize}",
            r"\section{Appendix C: Evidence-To-Paper Trace}",
            self._tex_escape(
                "The table below is deliberately redundant with earlier sections. "
                "It makes the drafting contract inspectable: every final-paper claim should be traceable to a bundle artifact, a draft section, and an author action. "
                "During final editing, any row whose author action remains unresolved should either be filled from a verified artifact or removed from the final manuscript."
            ),
            r"\begin{longtable}{p{0.24\linewidth}p{0.28\linewidth}p{0.36\linewidth}}",
            r"\textbf{Paper element} & \textbf{Evidence source} & \textbf{Author action} \\ \hline",
            r"Architecture claim & Bundle manifest, policy report, provenance & Choose PaperBanana architecture figure and verify labels \\",
            r"Experiment setup claim & Execution trace, task summary, registry identifiers & Fill dataset/model/hardware details for production run \\",
            r"Result claim & Reproduction status and claim evidence map & Keep only reproduced or confirmed statements \\",
            r"Limitation claim & Bundle limitations and blocked-claim list & Decide whether blocked claims are omitted or discussed \\",
            r"Artifact availability claim & Artifact dependency matrix & Archive artifacts or move matrix to supplement \\",
            r"\end{longtable}",
            r"\end{document}",
        ]
        return "\n\n".join(tex) + "\n"

    def _bundle_summary(self, payload: dict[str, Any]) -> dict[str, Any]:
        bundle = Path(str(payload.get("result_bundle") or ""))
        manifest = self._read_bundle_json(bundle, "bundle_manifest.json")
        task_summary = self._read_bundle_json(bundle, "artifacts/task_summary.json")
        provenance = self._read_bundle_json(bundle, "artifacts/provenance.json")
        reproduction = self._read_bundle_json(bundle, "artifacts/reproduction_status.json")
        production_runner = manifest.get("production_runner") if isinstance(manifest.get("production_runner"), dict) else {}
        return {
            "profile": str(production_runner.get("profile") or manifest.get("profile") or "unknown"),
            "deterministic": str(manifest.get("deterministic", "unknown")).lower(),
            "network_required": str(manifest.get("network_required", "unknown")).lower(),
            "external_datasets_required": str(manifest.get("external_datasets_required", "unknown")).lower(),
            "gpu_required": str(manifest.get("gpu_required", "unknown")).lower(),
            "live_model_calls": str(manifest.get("live_model_calls", "unknown")).lower(),
            "run_id": str(manifest.get("run_id") or task_summary.get("run_id") or reproduction.get("run_id") or "unknown"),
            "benchmark_id": str(manifest.get("benchmark_id") or provenance.get("benchmark_id") or "unknown"),
            "dataset_id": str(manifest.get("dataset_id") or provenance.get("dataset_id") or "unknown"),
            "model_id": str(manifest.get("model_id") or provenance.get("model_id") or "unknown"),
            "task_count": int(task_summary.get("task_count") or 0),
            "passed_task_count": int(task_summary.get("passed_task_count") or 0),
            "failed_task_count": int(task_summary.get("failed_task_count") or 0),
            "skipped_task_count": int(task_summary.get("skipped_task_count") or 0),
            "reproduction_status": str(reproduction.get("status") or "unknown"),
        }

    @staticmethod
    def _read_bundle_json(bundle: Path, relative: str) -> dict[str, Any]:
        try:
            payload = json.loads((bundle / relative).read_text(encoding="utf-8"))
        except Exception:
            return {}
        return payload if isinstance(payload, dict) else {}

    def _title_options(self, title: str, summary: dict[str, Any]) -> list[str]:
        profile = summary["profile"]
        return [
            f"Claim-Backed Manuscript Drafts from {profile} Result Bundles",
            f"Evidence-Bounded Paper Drafting for {profile} AI Experiment Runs",
            f"Composable Research Manuscripts from Audited AI Experiment Bundles",
            f"Result-Bundle Boundaries for {title}",
        ]

    def _abstract_options(self, title: str, summary: dict[str, Any], claims: list[dict[str, Any]]) -> list[str]:
        claim_count = len(claims)
        profile = summary["profile"]
        return [
            (
                f"This draft studies {title} through a claim-backed research pipeline. "
                f"AIRA executes the experiment under the explicit {profile} profile and emits a result bundle with policy, trace, provenance, reproduction, and ledger artifacts. "
                f"ARA then converts {claim_count} allowed bundle-backed claim(s) into a composable manuscript draft with title alternatives, figure alternatives, evidence tables, and author decision points. "
                "The central contribution is a paper-generation boundary: draft prose can be useful and nearly complete while still remaining constrained by reproduced evidence."
            ),
            (
                "Research automation systems need a way to turn experimental artifacts into manuscripts without allowing generated prose to outrun the underlying evidence. "
                f"We describe a bundle-mediated drafting path in which the {profile} runner records experiment execution and a public drafting module builds a near-complete paper from verified claims. "
                "The resulting draft contains conventional manuscript sections, system diagrams, result visualizations, reviewer-style objections, and explicit choices for the human author."
            ),
            (
                "This paper draft presents a migration pattern for AI/ML experiment execution: domain-specific execution is moved into AIRA while ARA consumes only the manifest and result bundle. "
                "The approach keeps experiment code out of the platform layer, records open-resource execution metadata when needed, and produces a first manuscript draft that can be finalized by selecting among alternatives and filling marked evidence gaps."
            ),
        ]

    def _result_summary_sentence(self, summary: dict[str, Any]) -> str:
        return (
            "The observed run demonstrates the bundle contract and profile boundary. "
            f"The task summary records {summary['task_count']} task(s): {summary['passed_task_count']} passed, "
            f"{summary['failed_task_count']} failed, and {summary['skipped_task_count']} skipped. "
            f"The reproduction artifact reports status {summary['reproduction_status']}. "
            "These numbers should be interpreted as pipeline evidence in the fixture run; a full empirical paper should replace or supplement them with task-specific performance metrics."
        )

    @staticmethod
    def _limitation_items(bundle_limitations: Any, fallback: str) -> list[str]:
        if isinstance(bundle_limitations, list):
            return [str(item) for item in bundle_limitations if str(item).strip()]
        text = str(bundle_limitations or fallback).strip()
        if not text:
            return [fallback]
        if text.startswith("#"):
            return [part.strip("- ").strip() for part in text.splitlines() if part.strip() and not part.startswith("#")]
        return [text]

    def _claim_table_rows(self, claims: list[dict[str, Any]], citation_map: dict[str, Any]) -> list[str]:
        if not claims:
            return [r"No allowed claim & unavailable & Evidence required before results prose \\"]
        rows: list[str] = []
        for index, claim in enumerate(claims[:8], start=1):
            claim_id = str(claim.get("claim_id") or f"claim-{index}")
            evidence = citation_map.get(claim_id, [])
            evidence_names = ", ".join(
                str(item.get("artifact_id") or item.get("path") or "artifact") for item in evidence[:4]
            ) or "evidence path pending"
            rows.append(
                self._tex_escape(claim_id)
                + " & "
                + self._tex_escape(str(claim.get("status") or "unknown"))
                + " / "
                + self._tex_escape(str(claim.get("reproduction_status") or "unknown"))
                + " & "
                + self._tex_escape(evidence_names)
                + r" \\"
            )
        return rows

    def _artifact_dependency_rows(self, context: dict[str, Any]) -> list[str]:
        dependencies = context.get("artifact_dependencies", [])
        if not isinstance(dependencies, list) or not dependencies:
            return [r"None declared & unknown & Add bundle artifacts before final manuscript \\"]
        rows: list[str] = []
        for dep in dependencies[:12]:
            if not isinstance(dep, dict):
                continue
            rows.append(
                self._tex_escape(str(dep.get("artifact_id") or "artifact"))
                + " & "
                + self._tex_escape(str(dep.get("kind") or "artifact"))
                + " & "
                + self._tex_escape(str(dep.get("description") or dep.get("path") or "Evidence artifact."))
                + r" \\"
            )
        return rows or [r"None declared & unknown & Add bundle artifacts before final manuscript \\"]

    def _candidate_references(self) -> list[dict[str, Any]]:
        entries = [
            ("peng2011reproducible", "Peng, R. D. 2011. Reproducible research in computational science. Science 334(6060):1226--1227."),
            ("stodden2010enabling", "Stodden, V. 2010. Enabling reproducible research: open licensing for scientific innovation. International Journal of Communications Law and Policy 13:1--25."),
            ("sandve2013ten", "Sandve, G. K., Nekrutenko, A., Taylor, J., and Hovig, E. 2013. Ten simple rules for reproducible computational research. PLoS Computational Biology 9(10):e1003285."),
            ("rule2019ten", "Rule, A., Birmingham, A., Zuniga, C., Altintas, I., Huang, S.-C., Knight, R., Moshiri, N., Nguyen, M. H., Rosenthal, S. B., Perez, F., and Rose, P. W. 2019. Ten simple rules for writing and sharing computational analyses in Jupyter Notebooks. PLoS Computational Biology 15(7):e1007007."),
            ("wilkinson2016fair", "Wilkinson, M. D. et al. 2016. The FAIR Guiding Principles for scientific data management and stewardship. Scientific Data 3:160018."),
            ("goble2020fair", "Goble, C., Cohen-Boulakia, S., Soiland-Reyes, S., Garijo, D., Gil, Y., Crusoe, M. R., Peters, K., and Schober, D. 2020. FAIR computational workflows. Data Intelligence 2(1--2):108--121."),
            ("gil2007workflows", "Gil, Y., Deelman, E., Ellisman, M., Fahringer, T., Fox, G., Gannon, D., Goble, C., Livny, M., Moreau, L., and Myers, J. 2007. Examining the challenges of scientific workflows. Computer 40(12):24--32."),
            ("moreau2011opm", "Moreau, L. et al. 2011. The Open Provenance Model core specification. Future Generation Computer Systems 27(6):743--756."),
            ("boettiger2015docker", "Boettiger, C. 2015. An introduction to Docker for reproducible research. ACM SIGOPS Operating Systems Review 49(1):71--79."),
            ("davison2012automated", "Davison, A. P. 2012. Automated capture of experiment context for easier reproducibility in computational research. Computing in Science and Engineering 14(4):48--56."),
            ("zaharia2018mlflow", "Zaharia, M., Chen, A., Davidson, A., Ghodsi, A., Hong, S. A., Konwinski, A., Murching, S., Nykodym, T., Ogilvie, P., Parkhe, M., Xie, F., and Zumar, C. 2018. Accelerating the machine learning lifecycle with MLflow. IEEE Data Engineering Bulletin 41(4):39--45."),
            ("greff2017sacred", "Greff, K., Klein, A., Chovanec, M., Hutter, F., and Schmidhuber, J. 2017. The Sacred infrastructure for computational research. Proceedings of the Python in Science Conference."),
            ("sculley2015hidden", "Sculley, D. et al. 2015. Hidden technical debt in machine learning systems. Advances in Neural Information Processing Systems 28."),
            ("mitchell2019modelcards", "Mitchell, M. et al. 2019. Model cards for model reporting. Proceedings of the Conference on Fairness, Accountability, and Transparency."),
            ("gebru2021datasheets", "Gebru, T. et al. 2021. Datasheets for datasets. Communications of the ACM 64(12):86--92."),
            ("bender2018datastatements", "Bender, E. M., and Friedman, B. 2018. Data statements for natural language processing. Transactions of the Association for Computational Linguistics 6:587--604."),
            ("pineau2021improving", "Pineau, J. et al. 2021. Improving reproducibility in machine learning research: a report from the NeurIPS 2019 reproducibility program. Journal of Machine Learning Research 22(164):1--20."),
            ("collberg2016repeatability", "Collberg, C., and Proebsting, T. A. 2016. Repeatability in computer systems research. Communications of the ACM 59(3):62--69."),
            ("vanschoren2014openml", "Vanschoren, J., van Rijn, J. N., Bischl, B., and Torgo, L. 2014. OpenML: networked science in machine learning. ACM SIGKDD Explorations Newsletter 15(2):49--60."),
            ("amershi2019software", "Amershi, S. et al. 2019. Software engineering for machine learning: a case study. Proceedings of the International Conference on Software Engineering: Software Engineering in Practice."),
            ("henderson2018deep", "Henderson, P., Islam, R., Bachman, P., Pineau, J., Precup, D., and Meger, D. 2018. Deep reinforcement learning that matters. Proceedings of the AAAI Conference on Artificial Intelligence."),
            ("joelle2019reproducibility", "Dodge, J., Gururangan, S., Card, D., Schwartz, R., and Smith, N. A. 2019. Show your work: improved reporting of experimental results. Proceedings of EMNLP-IJCNLP."),
        ]
        return [self._parse_candidate_reference(key, formatted) for key, formatted in entries]

    def _parse_candidate_reference(self, key: str, formatted: str) -> dict[str, Any]:
        match = re.match(r"^(?P<authors>.+?)\s+(?P<year>\d{4})\.\s+(?P<title>.+?)\.\s+(?P<venue>.+)$", formatted)
        if match:
            authors = match.group("authors")
            year = match.group("year")
            title = match.group("title")
            venue = match.group("venue").rstrip(".")
        else:
            authors = ""
            year = ""
            title = formatted
            venue = ""
        entry_type = "inproceedings" if any(token in venue for token in ("Proceedings", "Advances in")) else "article"
        return {
            "key": key,
            "authors": authors.replace(", and", " and"),
            "year": year,
            "title": title,
            "venue": venue,
            "entry_type": entry_type,
            "coverage": self._reference_coverage_hint(key),
            "formatted": formatted,
        }

    @staticmethod
    def _reference_coverage_hint(key: str) -> list[str]:
        hints = {
            "peng2011reproducible": ["computational reproducibility", "artifact-backed claims"],
            "stodden2010enabling": ["open research artifacts", "reproducible science"],
            "sandve2013ten": ["reproducibility checklist", "computational workflow practice"],
            "rule2019ten": ["notebook sharing", "analysis reproducibility"],
            "wilkinson2016fair": ["FAIR data", "data stewardship"],
            "goble2020fair": ["FAIR workflows", "workflow metadata"],
            "gil2007workflows": ["scientific workflows", "execution provenance"],
            "moreau2011opm": ["provenance", "execution lineage"],
            "boettiger2015docker": ["containerization", "environment capture"],
            "davison2012automated": ["experiment context", "automated provenance capture"],
            "zaharia2018mlflow": ["experiment tracking", "ML lifecycle"],
            "greff2017sacred": ["experiment tracking", "configuration capture"],
            "sculley2015hidden": ["ML systems risk", "technical debt"],
            "mitchell2019modelcards": ["model documentation", "reporting standards"],
            "gebru2021datasheets": ["dataset documentation", "data provenance"],
            "bender2018datastatements": ["data statements", "dataset context"],
            "pineau2021improving": ["ML reproducibility", "artifact review"],
            "collberg2016repeatability": ["systems repeatability", "artifact evaluation"],
            "vanschoren2014openml": ["benchmark registry", "open ML datasets"],
            "amershi2019software": ["ML engineering", "production ML systems"],
            "henderson2018deep": ["experimental reporting", "ML benchmark variance"],
            "joelle2019reproducibility": ["experimental reporting", "result disclosure"],
        }
        return hints.get(key, ["candidate related work"])

    def _candidate_references_bib(self, references: list[dict[str, Any]]) -> str:
        entries: list[str] = []
        for ref in references:
            key = self._bibtex_escape(str(ref.get("key") or "reference"))
            entry_type = self._bibtex_escape(str(ref.get("entry_type") or "article"))
            venue_field = "booktitle" if entry_type == "inproceedings" else "journal"
            fields = [
                ("author", ref.get("authors")),
                ("title", ref.get("title")),
                (venue_field, ref.get("venue")),
                ("year", ref.get("year")),
                ("doi", ref.get("doi")),
                ("url", ref.get("url")),
            ]
            lines = [f"@{entry_type}{{{key},"]
            for field, value in fields:
                clean = self._bibtex_escape(str(value or "").strip())
                if clean:
                    lines.append(f"  {field} = {{{clean}}},")
            lines.append("}")
            entries.append("\n".join(lines))
        return "\n\n".join(entries) + "\n"

    @staticmethod
    def _bibtex_escape(value: str) -> str:
        return " ".join(value.replace("{", "").replace("}", "").split())

    def _build_reference_audit(self, payload: dict[str, Any], draft_tex: str, references_bib: str) -> dict[str, Any]:
        references = payload.get("candidate_references") or self._candidate_references()
        settings = self._reference_validation_settings()
        declared_keys = [str(ref.get("key") or "").strip() for ref in references if str(ref.get("key") or "").strip()]
        cited_keys = self._extract_citation_keys(draft_tex)
        declared_key_set = set(declared_keys)
        cited_key_set = set(cited_keys)
        duplicate_keys = sorted({key for key in declared_keys if declared_keys.count(key) > 1})
        missing_citations = sorted(key for key in cited_keys if key not in declared_key_set)
        unused_references = sorted(key for key in declared_keys if key not in cited_key_set)
        live_results: dict[str, Any] = {}
        live_error = ""

        if settings["live_lookup"]:
            try:
                _, validation_results = ReferenceValidator(self.cfg).validate_bib_file(references_bib)
                live_results = {str(result.cite_key): result for result in validation_results}
            except Exception as exc:
                live_error = str(exc)[:500]

        entries: list[dict[str, Any]] = []
        field_issue_count = 0
        live_verified_count = 0
        live_needs_review_count = 0
        for ref in references:
            key = str(ref.get("key") or "").strip()
            issues = []
            for required in ("key", "authors", "title", "year", "venue"):
                if not str(ref.get(required) or "").strip():
                    issues.append(f"missing_{required}")
            if key in duplicate_keys:
                issues.append("duplicate_key")
            field_issue_count += len(issues)

            live_status = "not_requested"
            confidence = None
            live_source = ""
            matched_title = ""
            doi = ""
            url = ""
            if settings["live_lookup"]:
                if live_error:
                    live_status = "lookup_error"
                    issues.append("live_lookup_error")
                else:
                    result = live_results.get(key)
                    if result:
                        live_status = str(result.status)
                        confidence = result.confidence
                        live_source = str(getattr(result, "source", "") or "")
                        matched_title = str(getattr(result, "matched_title", "") or "")
                        doi = str(getattr(result, "doi", "") or "")
                        url = str(getattr(result, "url", "") or "")
                        issues.extend(str(issue) for issue in result.issues)
                    else:
                        live_status = "not_found"
                        issues.append("live_lookup_returned_no_result")
                if live_status in {"verified", "corrected"}:
                    live_verified_count += 1
                else:
                    live_needs_review_count += 1

            if settings["live_lookup"]:
                status = "verified" if live_status == "verified" and not issues else "needs_review"
                if live_status == "corrected" and not any(issue.startswith("missing_") for issue in issues):
                    status = "corrected"
            else:
                status = "needs_live_verification" if settings["enabled"] else "offline_structural_check"
            if issues and not settings["live_lookup"]:
                status = "needs_review"

            entries.append(
                {
                    "key": key,
                    "title": str(ref.get("title") or ""),
                    "authors": str(ref.get("authors") or ""),
                    "year": str(ref.get("year") or ""),
                    "venue": str(ref.get("venue") or ""),
                    "coverage": list(ref.get("coverage") or []),
                    "cited_in_tex": key in cited_key_set,
                    "status": status,
                    "live_status": live_status,
                    "confidence": confidence,
                    "live_source": live_source,
                    "matched_title": matched_title,
                    "doi": doi,
                    "url": url,
                    "issues": sorted(set(issues)),
                }
            )

        structural_status = "fail" if duplicate_keys or missing_citations or field_issue_count else "pass"
        live_required_failed = settings["require_live_verification"] and (
            not settings["live_lookup"] or bool(live_error) or bool(live_needs_review_count)
        )
        if structural_status == "fail" or live_required_failed:
            status = "failed"
        elif settings["live_lookup"] and live_needs_review_count:
            status = "needs_review"
        elif settings["live_lookup"]:
            status = "verified"
        else:
            status = "needs_live_verification"

        return {
            "schema": "ara.reference_audit.v1",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status,
            "summary": {
                "structural_status": structural_status,
                "enabled": settings["enabled"],
                "live_lookup": settings["live_lookup"],
                "require_live_verification": settings["require_live_verification"],
                "backends": settings["backends"],
                "live_lookup_error": live_error or None,
                "declared_reference_count": len(declared_keys),
                "cited_reference_count": len(cited_keys),
                "missing_citation_count": len(missing_citations),
                "unused_reference_count": len(unused_references),
                "duplicate_key_count": len(duplicate_keys),
                "field_issue_count": field_issue_count,
                "live_verified_count": live_verified_count,
                "live_needs_review_count": live_needs_review_count,
            },
            "missing_citations": missing_citations,
            "unused_references": unused_references,
            "duplicate_keys": duplicate_keys,
            "entries": entries,
        }

    def _build_citation_coverage_markdown(self, audit: dict[str, Any]) -> str:
        summary = audit.get("summary", {})
        live_lookup = "enabled" if summary.get("live_lookup") else "disabled"
        require_live = "yes" if summary.get("require_live_verification") else "no"
        backends = ", ".join(str(item) for item in summary.get("backends") or [])
        lines = [
            "# Citation Coverage And Reference Audit",
            "",
            f"Audit status: `{audit.get('status')}`.",
            f"Live lookup: {live_lookup}. Require live verification: {require_live}.",
            f"Reference backends: {backends or 'not configured'}.",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Declared references | {summary.get('declared_reference_count', 0)} |",
            f"| Cited references | {summary.get('cited_reference_count', 0)} |",
            f"| Missing citations | {summary.get('missing_citation_count', 0)} |",
            f"| Unused candidate references | {summary.get('unused_reference_count', 0)} |",
            f"| Duplicate keys | {summary.get('duplicate_key_count', 0)} |",
            f"| Live verified/corrected | {summary.get('live_verified_count', 0)} |",
            "",
            "## Reference Rows",
            "",
            "| Key | Status | Cited | Coverage | Issues |",
            "| --- | --- | --- | --- | --- |",
        ]
        for entry in audit.get("entries", []):
            coverage = ", ".join(entry.get("coverage") or []) or "candidate background"
            issues = ", ".join(entry.get("issues") or []) or "none"
            cited = "yes" if entry.get("cited_in_tex") else "candidate-only"
            lines.append(
                f"| `{entry.get('key')}` | `{entry.get('status')}` / `{entry.get('live_status')}` | {cited} | "
                f"{self._md_table_cell(coverage)} | {self._md_table_cell(issues)} |"
            )
        if audit.get("missing_citations"):
            lines.extend(["", "## Missing Citation Keys", ""])
            lines.extend(f"- `{key}`" for key in audit["missing_citations"])
        if audit.get("unused_references"):
            lines.extend(["", "## Candidate References Not Yet Cited", ""])
            lines.extend(f"- `{key}`" for key in audit["unused_references"])
        lines.extend(
            [
                "",
                "## Author Action",
                "",
                "- Verify `needs_live_verification` rows with live lookup before converting this draft into a formal manuscript.",
                "- Delete candidate-only references that do not support the final framing.",
                "- Add domain-specific references for datasets, baselines, metrics, and target venue positioning.",
                "",
            ]
        )
        return "\n".join(lines)

    def _reference_validation_settings(self) -> dict[str, Any]:
        cfg = self.cfg.get("reference_validation", {})
        enabled = bool(cfg.get("enabled", True))
        live_lookup = enabled and bool(cfg.get("live_lookup", True))
        require_live = enabled and bool(cfg.get("require_live_verification", True))
        return {
            "enabled": enabled,
            "live_lookup": live_lookup,
            "require_live_verification": require_live,
            "backends": list(
                cfg.get("backends")
                or ["crossref", "openalex", "dblp", "arxiv_semantic_scholar", "curated"]
            ),
        }

    @staticmethod
    def _extract_citation_keys(tex: str) -> list[str]:
        keys: list[str] = []
        for group in re.findall(r"\\cite[a-zA-Z*]*\{([^}]*)\}", tex):
            for key in group.split(","):
                clean = key.strip()
                if clean and clean not in keys:
                    keys.append(clean)
        return keys

    def _candidate_reference_set_tex(self, candidate_references: list[dict[str, Any]] | None = None) -> str:
        references = [
            ("peng2011reproducible", "Peng, R. D. 2011. Reproducible research in computational science. Science 334(6060):1226--1227."),
            ("stodden2010enabling", "Stodden, V. 2010. Enabling reproducible research: open licensing for scientific innovation. International Journal of Communications Law and Policy 13:1--25."),
            ("sandve2013ten", "Sandve, G. K., Nekrutenko, A., Taylor, J., and Hovig, E. 2013. Ten simple rules for reproducible computational research. PLoS Computational Biology 9(10):e1003285."),
            ("rule2019ten", "Rule, A., Birmingham, A., Zuniga, C., Altintas, I., Huang, S.-C., Knight, R., Moshiri, N., Nguyen, M. H., Rosenthal, S. B., Perez, F., and Rose, P. W. 2019. Ten simple rules for writing and sharing computational analyses in Jupyter Notebooks. PLoS Computational Biology 15(7):e1007007."),
            ("wilkinson2016fair", "Wilkinson, M. D. et al. 2016. The FAIR Guiding Principles for scientific data management and stewardship. Scientific Data 3:160018."),
            ("goble2020fair", "Goble, C., Cohen-Boulakia, S., Soiland-Reyes, S., Garijo, D., Gil, Y., Crusoe, M. R., Peters, K., and Schober, D. 2020. FAIR computational workflows. Data Intelligence 2(1--2):108--121."),
            ("gil2007workflows", "Gil, Y., Deelman, E., Ellisman, M., Fahringer, T., Fox, G., Gannon, D., Goble, C., Livny, M., Moreau, L., and Myers, J. 2007. Examining the challenges of scientific workflows. Computer 40(12):24--32."),
            ("moreau2011opm", "Moreau, L. et al. 2011. The Open Provenance Model core specification. Future Generation Computer Systems 27(6):743--756."),
            ("boettiger2015docker", "Boettiger, C. 2015. An introduction to Docker for reproducible research. ACM SIGOPS Operating Systems Review 49(1):71--79."),
            ("davison2012automated", "Davison, A. P. 2012. Automated capture of experiment context for easier reproducibility in computational research. Computing in Science and Engineering 14(4):48--56."),
            ("zaharia2018mlflow", "Zaharia, M., Chen, A., Davidson, A., Ghodsi, A., Hong, S. A., Konwinski, A., Murching, S., Nykodym, T., Ogilvie, P., Parkhe, M., Xie, F., and Zumar, C. 2018. Accelerating the machine learning lifecycle with MLflow. IEEE Data Engineering Bulletin 41(4):39--45."),
            ("greff2017sacred", "Greff, K., Klein, A., Chovanec, M., Hutter, F., and Schmidhuber, J. 2017. The Sacred infrastructure for computational research. Proceedings of the Python in Science Conference."),
            ("sculley2015hidden", "Sculley, D. et al. 2015. Hidden technical debt in machine learning systems. Advances in Neural Information Processing Systems 28."),
            ("mitchell2019modelcards", "Mitchell, M. et al. 2019. Model cards for model reporting. Proceedings of the Conference on Fairness, Accountability, and Transparency."),
            ("gebru2021datasheets", "Gebru, T. et al. 2021. Datasheets for datasets. Communications of the ACM 64(12):86--92."),
            ("bender2018datastatements", "Bender, E. M., and Friedman, B. 2018. Data statements for natural language processing. Transactions of the Association for Computational Linguistics 6:587--604."),
            ("pineau2021improving", "Pineau, J. et al. 2021. Improving reproducibility in machine learning research: a report from the NeurIPS 2019 reproducibility program. Journal of Machine Learning Research 22(164):1--20."),
            ("collberg2016repeatability", "Collberg, C., and Proebsting, T. A. 2016. Repeatability in computer systems research. Communications of the ACM 59(3):62--69."),
            ("vanschoren2014openml", "Vanschoren, J., van Rijn, J. N., Bischl, B., and Torgo, L. 2014. OpenML: networked science in machine learning. ACM SIGKDD Explorations Newsletter 15(2):49--60."),
            ("amershi2019software", "Amershi, S. et al. 2019. Software engineering for machine learning: a case study. Proceedings of the International Conference on Software Engineering: Software Engineering in Practice."),
            ("henderson2018deep", "Henderson, P., Islam, R., Bachman, P., Pineau, J., Precup, D., and Meger, D. 2018. Deep reinforcement learning that matters. Proceedings of the AAAI Conference on Artificial Intelligence."),
            ("joelle2019reproducibility", "Dodge, J., Gururangan, S., Card, D., Schwartz, R., and Smith, N. A. 2019. Show your work: improved reporting of experimental results. Proceedings of EMNLP-IJCNLP."),
        ]
        reference_entries = candidate_references or [{"key": key, "formatted": entry} for key, entry in references]
        lines = [
            r"\section{Candidate Reference Set}",
            self._tex_escape(
                "This reference set is intentionally generous. "
                "It gives the author a starting bibliography for reproducibility, provenance, experiment tracking, model/data documentation, and machine-learning reporting. "
                "The draft package also writes references.bib, reference_audit.json, and citation_coverage.md. "
                "Before submission, remove references that do not support the final framing, add domain-specific prior art, and run live reference verification."
            ),
            r"\begin{thebibliography}{99}",
        ]
        for ref in reference_entries:
            key = str(ref.get("key") or "reference")
            entry = str(ref.get("formatted") or self._format_reference_for_tex(ref))
            lines.append(r"\bibitem{" + self._tex_escape(key) + "} " + self._tex_escape(entry))
        lines.append(r"\end{thebibliography}")
        return "\n\n".join(lines)

    @staticmethod
    def _format_reference_for_tex(ref: dict[str, Any]) -> str:
        authors = str(ref.get("authors") or "Unknown authors")
        year = str(ref.get("year") or "n.d.")
        title = str(ref.get("title") or "Untitled reference")
        venue = str(ref.get("venue") or "Venue pending")
        return f"{authors} {year}. {title}. {venue}."

    def _choice_block(self, label: str, value: str) -> str:
        return r"\choiceblock{" + self._tex_escape(label) + "}{" + self._tex_escape(value) + "}"

    def _author_decision(self, value: str) -> str:
        return r"\authordecision{" + self._tex_escape(value) + "}"

    def _draft_todo(self, value: str) -> str:
        return r"\drafttodo{" + self._tex_escape(value) + "}"

    def _draft_gap(self, value: str) -> str:
        return r"\draftgap{" + self._tex_escape(value) + "}"

    def _draft_figure_tex(self, figures: dict[str, dict[str, Any]], filename: str, label: str) -> str:
        figure = figures.get(filename) or {}
        caption = str(figure.get("caption") or filename)
        backend = str(figure.get("backend") or "unknown")
        sidecar = figure.get("paperbanana_sidecar")
        provenance = (
            " PaperBanana provenance sidecar: " + str(sidecar) + "."
            if sidecar
            else f" Figure backend recorded as {backend}."
        )
        return "\n".join(
            [
                r"\begin{figure}[t]",
                r"\centering",
                rf"\includegraphics[width=0.96\linewidth]{{figures/{filename}}}",
                r"\caption{" + self._tex_escape(caption + provenance) + "}",
                r"\label{" + self._tex_escape(label) + "}",
                r"\end{figure}",
            ]
        )

    @staticmethod
    def _bar_width(value: int) -> int:
        return max(1, min(95, value * 18))

    def _architecture_figure_a(self) -> str:
        return "\n".join(
            [
                r"\begin{figure}[t]",
                r"\centering",
                r"\setlength{\unitlength}{1mm}",
                r"\begin{picture}(150,48)",
                r"\put(0,32){\framebox(25,10){\shortstack{Experiment\\Plan}}}",
                r"\put(30,37){\vector(1,0){12}}",
                r"\put(45,32){\framebox(28,10){\shortstack{AIRA\\Runner}}}",
                r"\put(78,37){\vector(1,0){12}}",
                r"\put(92,32){\framebox(28,10){\shortstack{Result\\Bundle}}}",
                r"\put(125,37){\vector(1,0){12}}",
                r"\put(138,32){\framebox(12,10){ARA}}",
                r"\put(45,12){\framebox(28,10){\shortstack{Registry\\Profile}}}",
                r"\put(92,12){\framebox(28,10){\shortstack{Policy\\Trace}}}",
                r"\put(60,22){\vector(0,1){9}}",
                r"\put(106,22){\vector(0,1){9}}",
                r"\end{picture}",
                r"\caption{Architecture candidate 1A: pipeline view. The final paper can use this figure when emphasizing flow from experiment plan to ARA draft generation.}",
                r"\end{figure}",
            ]
        )

    def _architecture_figure_b(self) -> str:
        return "\n".join(
            [
                r"\begin{figure}[t]",
                r"\centering",
                r"\setlength{\unitlength}{1mm}",
                r"\begin{picture}(145,55)",
                r"\put(5,38){\framebox(38,10){\shortstack{Open resources\\datasets/models/GPU}}}",
                r"\put(52,38){\framebox(38,10){\shortstack{AIRA profile\\policy gate}}}",
                r"\put(99,38){\framebox(38,10){\shortstack{Materialized\\artifacts}}}",
                r"\put(24,26){\vector(1,0){42}}",
                r"\put(70,26){\vector(1,0){42}}",
                r"\put(5,21){\framebox(38,10){\shortstack{License and\\credential notes}}}",
                r"\put(52,21){\framebox(38,10){\shortstack{Provenance and\\run ledger}}}",
                r"\put(99,21){\framebox(38,10){\shortstack{Claim-backed\\draft PDF}}}",
                r"\put(70,38){\vector(0,-1){7}}",
                r"\put(118,38){\vector(0,-1){7}}",
                r"\end{picture}",
                r"\caption{Architecture candidate 1B: governance view. The final paper can use this figure when emphasizing evidence, permissions, and reproducibility metadata.}",
                r"\end{figure}",
            ]
        )

    def _result_figure_a(self, summary: dict[str, Any]) -> str:
        counts = [
            ("Passed tasks", int(summary["passed_task_count"])),
            ("Failed tasks", int(summary["failed_task_count"])),
            ("Skipped tasks", int(summary["skipped_task_count"])),
        ]
        rows = [
            self._tex_escape(label) + f" & {value} & " + rf"\rule{{{self._bar_width(value)}mm}}{{3mm}} \\"
            for label, value in counts
        ]
        return "\n".join(
            [
                r"\begin{figure}[t]",
                r"\centering",
                r"\begin{tabular}{lrl}",
                r"\textbf{Task category} & \textbf{Count} & \textbf{Visual summary} \\ \hline",
                *rows,
                r"\end{tabular}",
                r"\caption{Result figure candidate 2A: task-status bar chart from the result bundle task summary.}",
                r"\end{figure}",
            ]
        )

    def _result_figure_b(self, summary: dict[str, Any], context: dict[str, Any]) -> str:
        allowed = int(context.get("allowed_claim_count") or 0)
        blocked = int(context.get("blocked_claim_count") or 0)
        artifacts = len(context.get("artifact_dependencies", []) or [])
        rows = [
            ("Allowed claims", allowed),
            ("Blocked claims", blocked),
            ("Evidence artifacts", artifacts),
        ]
        bars = [
            self._tex_escape(label) + f" & {value} & " + rf"\rule{{{self._bar_width(value)}mm}}{{3mm}} \\"
            for label, value in rows
        ]
        return "\n".join(
            [
                r"\begin{figure}[t]",
                r"\centering",
                r"\begin{tabular}{lrl}",
                r"\textbf{Evidence category} & \textbf{Count} & \textbf{Visual summary} \\ \hline",
                *bars,
                r"\end{tabular}",
                r"\caption{Result figure candidate 2B: claim and evidence coverage for the claim-backed draft context.}",
                r"\end{figure}",
            ]
        )

    def _compile_claim_backed_draft_pdf(self, tex_path: Path) -> Path | None:
        if not LaTeXCompiler.is_available():
            return None
        pdf = self.latex.compile(str(tex_path), output_dir=str(tex_path.parent))
        return Path(pdf) if pdf else None

    def _translate_claim_backed_draft_to_chinese(self, payload: dict[str, Any], english_tex: str) -> dict[str, str]:
        """Create a Chinese companion draft from the English claim-backed manuscript."""

        markdown = self._build_claim_backed_chinese_markdown(payload, english_tex)
        tex = self._build_claim_backed_chinese_tex(payload)
        return {
            "schema": "ara.claim_backed_chinese_draft.v1",
            "source": "draft_manuscript.tex",
            "language": "zh-CN",
            "markdown": markdown,
            "tex": tex,
        }

    def _build_claim_backed_chinese_markdown(self, payload: dict[str, Any], english_tex: str) -> str:
        context = payload["context"]
        summary = payload.get("bundle_summary") or self._bundle_summary(payload)
        title = payload.get("topic") or self.project.root.name.replace("-", " ").title()
        claims = context.get("allowed_claims", [])
        references = payload.get("candidate_references", [])
        figures = payload.get("draft_figures", [])
        english_section_count = len(re.findall(r"\\section\{", english_tex))

        lines = [
            f"# DRAFT: {title} 中文论文初稿",
            "",
            "> 本文件是英文 `draft_manuscript.tex` 的中文伴随初稿。它保留 DRAFT 标记、作者决策点、TODO、图表候选和证据边界；中文表述用于审阅、删改和团队讨论，不替代英文正式稿的最终校对。",
            "",
            "## 摘要候选",
            "",
            (
                f"本文描述一个证据绑定的论文草稿生成路径：AIRA 在 `{summary['profile']}` profile 下执行实验并输出 result bundle，"
                "ARA 只读取 manifest、policy trace、provenance、reproduction status 和 claim map 等边界化 artifact，"
                "再把允许引用的 claim 组合成带有候选标题、候选摘要、图表备选、编辑批注和作者决策点的论文初稿。"
            ),
            "",
            "## 译稿范围",
            "",
            f"- 英文源稿章节数：{english_section_count}",
            f"- 允许进入正文的 claim 数：{context.get('allowed_claim_count', 0)}",
            f"- 被阻止或仅可讨论的 claim 数：{context.get('blocked_claim_count', 0)}",
            f"- 候选图表数：{len(figures)}",
            f"- 候选参考文献数：{len(references)}",
            "",
            "## 引言",
            "",
            (
                "研究自动化系统不仅要能运行实验和生成文本，还必须解释文本中的每一个关键主张从哪里来。"
                "如果写作层可以自由读取任意日志、代码或历史状态，那么生成的论文很容易超出实际证据。"
                "本初稿采用更窄的接口：领域仓库负责实验，ARA 负责读取经过校验的 result bundle，并在草稿中显式标注哪些内容已经有证据、哪些内容仍需作者选择或补充。"
            ),
            "",
            "## 系统方法",
            "",
            (
                "管线分为四个边界：实验执行边界、bundle 证据边界、claim 检查边界和人工作者决策边界。"
                f"当前 bundle 记录 profile=`{summary['profile']}`、network=`{summary['network_required']}`、"
                f"external datasets=`{summary['external_datasets_required']}`、GPU=`{summary['gpu_required']}`、"
                f"live model calls=`{summary['live_model_calls']}`。"
                "这些字段会进入草稿正文和图表说明，避免把 fixture、production-local 和 production-open 结果混为一谈。"
            ),
            "",
            "## 实验与证据",
            "",
            (
                f"本次 bundle 记录 `{summary['task_count']}` 个任务：通过 `{summary['passed_task_count']}` 个、失败 `{summary['failed_task_count']}` 个、跳过 `{summary['skipped_task_count']}` 个；"
                f"reproduction status 为 `{summary['reproduction_status']}`。"
                "这些数值在中文稿中只作为 bundle 合同和证据链的描述，不自动扩大为模型质量、数据代表性或科学新颖性的结论。"
            ),
            "",
            "## 允许引用的 Claim",
            "",
        ]
        if claims:
            for claim in claims:
                claim_id = str(claim.get("claim_id") or "claim")
                claim_text = str(claim.get("claim") or "bundle 中未提供 claim 文本")
                lines.append(f"- `{claim_id}`：{claim_text}（状态：{claim.get('status') or 'unknown'}；复现：{claim.get('reproduction_status') or 'unknown'}）")
        else:
            lines.append("- 当前没有允许进入正文的 claim；结果段落必须等待新的证据 bundle。")
        lines.extend(
            [
                "",
                "## 图表候选",
                "",
                "中文稿沿用英文稿的图表候选，供作者选择主图、附录图或删除项：",
            ]
        )
        for fig in figures:
            lines.append(f"- `{fig.get('path')}`：{fig.get('caption')}")
        lines.extend(
            [
                "",
                "## 作者决策点",
                "",
                "- AUTHOR DECISION：选择最终标题、摘要版本和主要贡献角度。",
                "- AUTHOR DECISION：决定保留哪一张系统架构图和哪一组实验结果图。",
                "- TODO：把 fixture 级实验描述替换为真实生产运行中的数据集、模型、硬件、包版本、许可和指标定义。",
                "- TODO：将所有参考文献通过 live reference audit 或人工核查后再进入正式稿。",
                "- OPTION：中文稿可以作为内部讨论稿；正式发表前应按目标会议或期刊语言要求重新校对。",
                "",
                "## 参考文献候选",
                "",
            ]
        )
        for ref in references:
            lines.append(f"- `{ref.get('key')}`：{ref.get('formatted') or ref.get('title')}")
        lines.extend(
            [
                "",
                "## 英译中说明",
                "",
                "本模块在 claim-backed drafting 阶段自动生成中文伴随稿。它不是把参考文献标题和专有名词强行本地化，而是在保留 key、artifact path、profile、bundle 字段和图表文件名的基础上，把正文叙述、编辑意见和作者决策点译写成中文，方便作者审阅和删改。",
                "",
            ]
        )
        return "\n".join(lines)

    def _build_claim_backed_chinese_tex(self, payload: dict[str, Any]) -> str:
        context = payload["context"]
        summary = payload.get("bundle_summary") or self._bundle_summary(payload)
        title = payload.get("topic") or self.project.root.name.replace("-", " ").title()
        claims = context.get("allowed_claims", [])
        references = payload.get("candidate_references", [])
        figures = {str(fig.get("filename")): fig for fig in payload.get("draft_figures", []) if isinstance(fig, dict)}

        claim_items = []
        for claim in claims[:8]:
            claim_items.append(
                r"\item "
                + self._tex_escape(
                    f"{claim.get('claim_id') or 'claim'}：{claim.get('claim') or 'bundle 中未提供 claim 文本'}。"
                    f"状态={claim.get('status') or 'unknown'}；复现={claim.get('reproduction_status') or 'unknown'}。"
                )
            )
        if not claim_items:
            claim_items = [r"\item 当前没有允许进入正文的 claim；结果段落必须等待新的证据 bundle。"]

        reference_items = [
            r"\item "
            + self._tex_escape(f"{ref.get('key') or 'reference'}：{ref.get('formatted') or ref.get('title') or ''}")
            for ref in references[:28]
        ]
        figure_sections = [
            self._draft_figure_tex(figures, "system_architecture_paperbanana.png", "fig:zh-system"),
            self._draft_figure_tex(figures, "experiment_setup_paperbanana.png", "fig:zh-experiment"),
            self._draft_figure_tex(figures, "task_status_results.png", "fig:zh-task-status"),
            self._draft_figure_tex(figures, "claim_evidence_coverage.png", "fig:zh-claim-coverage"),
            self._draft_figure_tex(figures, "reproduction_boundary.png", "fig:zh-reproduction"),
        ]
        tex = [
            r"\documentclass[UTF8,11pt]{ctexart}",
            r"\usepackage[a4paper,margin=1in]{geometry}",
            r"\usepackage{graphicx}",
            r"\usepackage{booktabs}",
            r"\usepackage{longtable}",
            r"\usepackage{xcolor}",
            r"\usepackage{fancyhdr}",
            r"\usepackage{hyperref}",
            r"\pagestyle{fancy}",
            r"\fancyhf{}",
            r"\fancyhead[L]{DRAFT}",
            r"\fancyhead[R]{中文论文初稿}",
            r"\fancyfoot[C]{DRAFT -- 中文伴随稿 -- \thepage}",
            r"\newcommand{\draftnote}[1]{\par\noindent\colorbox{yellow!18}{\parbox{0.94\linewidth}{\textbf{草稿批注：}#1}}\par}",
            r"\newcommand{\authordecision}[1]{\par\noindent\colorbox{blue!8}{\parbox{0.94\linewidth}{\textbf{AUTHOR DECISION：}#1}}\par}",
            r"\newcommand{\drafttodo}[1]{\par\noindent\colorbox{red!8}{\parbox{0.94\linewidth}{\textbf{TODO：}#1}}\par}",
            r"\title{DRAFT: " + self._tex_escape(title) + r" 中文论文初稿}",
            r"\author{ARA claim-backed drafting pipeline}",
            r"\date{\today}",
            r"\begin{document}",
            r"\maketitle",
            r"\begin{abstract}",
            self._tex_escape(
                f"本文是英文 claim-backed paper draft 的中文伴随稿。AIRA 在 {summary['profile']} profile 下执行实验并输出 result bundle；"
                "ARA 读取经过校验的 manifest、policy trace、provenance、reproduction status、claim map 和 artifact ledger，"
                "再生成保留作者决策点、TODO、图表候选和参考文献候选的论文初稿。中文稿用于作者审阅、删改和组合，不替代正式发表前的最终校对。"
            ),
            r"\end{abstract}",
            r"\section{译稿定位}",
            self._tex_escape(
                "这份中文稿随英文 draft_manuscript.tex 同步生成。它保留 DRAFT 状态，强调证据边界和人工决策空间："
                "作者可以选择标题、摘要、主图、实验叙述和最终 claim 表述，也可以删除未采用的候选段落。"
            ),
            self._draft_note("中文稿是英译中伴随稿；正式论文定稿前必须核对术语、参考文献、图注和所有 artifact path。"),
            r"\section{引言}",
            self._tex_escape(
                "研究自动化系统的风险不只是生成文本质量不足，而是文本可能越过证据边界。"
                "如果论文生成器可以自由读取实验代码、历史日志或未验证结果，它可能写出流畅但无法审计的主张。"
                "本初稿展示一种更受控的路径：领域实验由 AIRA 等领域仓库执行，ARA 只消费 result bundle 和 claim checker 暴露的允许主张。"
            ),
            r"\section{系统方法}",
            self._tex_escape(
                f"当前 bundle 的 profile 为 {summary['profile']}，network={summary['network_required']}，"
                f"external datasets={summary['external_datasets_required']}，GPU={summary['gpu_required']}，"
                f"live model calls={summary['live_model_calls']}。这些资源标志决定草稿可以怎样描述实验边界。"
            ),
            r"\section{图表候选}",
            *figure_sections,
            self._draft_note("作者需要选择一张系统架构图作为主图，并决定哪些结果图进入正文或附录。"),
            r"\section{实验设置与证据}",
            self._tex_escape(
                f"bundle 记录任务数 {summary['task_count']}，通过 {summary['passed_task_count']}，失败 {summary['failed_task_count']}，"
                f"跳过 {summary['skipped_task_count']}，reproduction status={summary['reproduction_status']}。"
                "这些信息支持对实验执行边界和证据链的描述，但不能自动推出模型质量或泛化性能结论。"
            ),
            r"\section{允许进入正文的 Claim}",
            r"\begin{itemize}",
            *claim_items,
            r"\end{itemize}",
            r"\authordecision{逐条确认 claim 的最终措辞；没有 artifact 支持的结论应删除或移入局限性。}",
            r"\section{讨论}",
            self._tex_escape(
                "这个草稿管线把实验执行、证据打包、claim 过滤和论文写作分开。"
                "优点是写作层可以生成接近完整的论文初稿，同时保留可审计边界；代价是最终作者必须检查资源声明、图表选择和参考文献。"
            ),
            r"\section{局限性}",
            r"\begin{itemize}",
            r"\item 中文稿不会自动证明生产实验充分；真实生产运行仍需要数据集、模型、硬件、包版本、许可和指标定义。",
            r"\item 参考文献候选必须经过 live audit 或人工核对后才应进入正式稿。",
            r"\item 所有 TODO、OPTION 和 AUTHOR DECISION 都需要在终稿前解决或删除。",
            r"\end{itemize}",
            r"\section{作者决策清单}",
            r"\begin{enumerate}",
            r"\item 选择最终标题和摘要版本。",
            r"\item 选择主架构图、结果图和附录图。",
            r"\item 补充真实生产运行细节，尤其是数据、模型、硬件、许可和统计检验。",
            r"\item 核查每条 claim 与 artifact path 的对应关系。",
            r"\item 删除未采用的候选段落、编辑批注和 reviewer-style objections。",
            r"\end{enumerate}",
            r"\section{参考文献候选集}",
            r"\begin{enumerate}",
            *reference_items,
            r"\end{enumerate}",
            r"\drafttodo{参考文献条目保留英文原题和 BibTeX key，以便与 references.bib、reference_audit.json 和 citation_coverage.md 对齐。}",
            r"\end{document}",
        ]
        return "\n\n".join(tex) + "\n"

    def _compile_claim_backed_chinese_draft_pdf(self, tex_path: Path) -> Path | None:
        translation_cfg = self.cfg.get("drafting", {}).get("chinese_translation", {})
        compiler = str(translation_cfg.get("latex_compiler") or "xelatex")
        if not shutil.which(compiler) or not LaTeXCompiler.compiler_available(compiler):
            return None
        latex_cfg = dict(self.cfg.get("latex", {}) or self.cfg.get("writing", {}) or {})
        latex_cfg["latex_compiler"] = compiler
        cfg = dict(self.cfg)
        cfg["latex"] = latex_cfg
        pdf = LaTeXCompiler(cfg).compile(str(tex_path), output_dir=str(tex_path.parent))
        return Path(pdf) if pdf else None

    @staticmethod
    def _tex_escape(value: str) -> str:
        replacements = {
            "\\": r"\textbackslash{}",
            "&": r"\&",
            "%": r"\%",
            "$": r"\$",
            "#": r"\#",
            "_": r"\_",
            "{": r"\{",
            "}": r"\}",
            "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}",
        }
        return "".join(replacements.get(ch, ch) for ch in str(value))

    def _draft_note(self, value: str) -> str:
        return r"\draftnote{" + self._tex_escape(value) + "}"

    def _build_claim_backed_metadata(self, payload: dict[str, Any], scaffold: str) -> dict[str, Any]:
        context = payload["context"]
        rel_dir = payload["output_dir"]
        reference_audit = payload.get("reference_audit") or {}
        reference_summary = reference_audit.get("summary") if isinstance(reference_audit.get("summary"), dict) else {}
        return {
            "schema": self.CLAIM_BACKED_PACKAGE_SCHEMA,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project_name": self.project.root.name,
            "topic": payload.get("topic"),
            "pipeline_run_id": payload.get("pipeline_run_id"),
            "dry_run": payload.get("dry_run"),
            "result_bundle": payload.get("result_bundle"),
            "source_context_schema": context.get("schema_version"),
            "bundle_type": context.get("bundle_type"),
            "completion_level": "paper_draft",
            "final_manuscript": False,
            "human_author_required": True,
            "draft_only": True,
            "draft_pdf": True,
            "deterministic_output_path": rel_dir,
            "entrypoint": f"{rel_dir}/draft_manuscript.pdf",
            "markdown_scaffold": f"{rel_dir}/manuscript_scaffold.md",
            "contains_author_decision_points": "AUTHOR DECISION" in scaffold,
            "contains_todos": "TODO" in scaffold,
            "contains_options": "OPTION" in scaffold,
            "allowed_claim_count": context.get("allowed_claim_count", 0),
            "blocked_claim_count": context.get("blocked_claim_count", 0),
            "artifact_dependency_count": len(context.get("artifact_dependencies", [])),
            "figure_count": len(payload.get("draft_figures", [])),
            "paperbanana_figure_count": sum(
                1 for fig in payload.get("draft_figures", []) if fig.get("backend") == "paperbanana"
            ),
            "reference_audit_status": reference_audit.get("status"),
            "reference_count": reference_summary.get("declared_reference_count", 0),
            "cited_reference_count": reference_summary.get("cited_reference_count", 0),
            "reference_live_lookup": reference_summary.get("live_lookup", False),
            "reference_live_verification_required": reference_summary.get("require_live_verification", False),
            "chinese_translation": {
                "enabled": True,
                "language": "zh-CN",
                "source": "draft_manuscript.tex",
                "markdown": f"{rel_dir}/draft_manuscript.zh.md",
                "tex": f"{rel_dir}/draft_manuscript.zh.tex",
                "pdf": f"{rel_dir}/draft_manuscript.zh.pdf",
            },
            "companion_files": [
                f"{rel_dir}/draft_manuscript.tex",
                f"{rel_dir}/draft_manuscript.pdf",
                f"{rel_dir}/draft_manuscript.zh.md",
                f"{rel_dir}/draft_manuscript.zh.tex",
                f"{rel_dir}/draft_manuscript.zh.pdf",
                f"{rel_dir}/manuscript_scaffold.md",
                f"{rel_dir}/claim_evidence_matrix.md",
                f"{rel_dir}/figure_options.md",
                f"{rel_dir}/figure_manifest.json",
                f"{rel_dir}/author_decisions.md",
                f"{rel_dir}/claim_backed_context.json",
                f"{rel_dir}/references.bib",
                f"{rel_dir}/reference_audit.json",
                f"{rel_dir}/citation_coverage.md",
                *[fig.get("path") for fig in payload.get("draft_figures", []) if fig.get("path")],
            ],
            "contract_metadata": payload.get("contract_metadata") or {},
        }

    @staticmethod
    def _normalize_project_rel_dir(path: str | Path) -> str:
        rel = Path(path)
        if rel.is_absolute() or any(part == ".." for part in rel.parts):
            raise ValueError("Draft output path must be relative to the ARA project root.")
        normalized = rel.as_posix().strip("/")
        if not normalized:
            raise ValueError("Draft output path must not be empty.")
        return normalized

    @staticmethod
    def _md_table_cell(value: str) -> str:
        return value.replace("|", "\\|").replace("\n", "<br>").strip()

    def _ensure_draft_markers(self, scaffold: str, payload: dict[str, Any]) -> str:
        required = [marker for marker in self.REQUIRED_MARKERS if marker not in scaffold]
        if not required:
            return scaffold
        appendix = [
            "",
            "## Required Author Work Queue",
            "",
            "- AUTHOR DECISION: Confirm the central framing before converting this scaffold into a manuscript.",
            "- TODO: Verify every numeric claim against the experiment report and result artifacts.",
            "- OPTION A: Present results as a compact main table plus appendix figures.",
            "- OPTION B: Present results as one headline figure plus supporting tables.",
        ]
        return scaffold.rstrip() + "\n" + "\n".join(appendix) + "\n"

    def _fallback_scaffold(self, payload: dict[str, Any]) -> str:
        title = self._project_title(payload)
        return f"""# Manuscript First Draft: {title}

Status: research-assistant first draft, not submission-ready.
Draft type: paper draft.

## Candidate Title Set

- OPTION A: Evidence-Bound Study of {title}
- OPTION B: Reproducible Experiment Notes for {title}
- AUTHOR DECISION: choose a title only after confirming the strongest supported claim.

## Contribution and Claim Ledger

- Candidate claim: summarize the most defensible result from `exp/results_summary.json`.
- Evidence source: `exp/results_summary.json`, `exp/execution_report.json`, and the latest `analysis_reports/` snapshot.
- TODO: replace this placeholder with exact numbers after human verification.

## Section-by-Section Manuscript Scaffold

### Introduction

Suggested direction: motivate the problem, state the narrow empirical question, and avoid overclaiming.
OPTION A: lead with practical failure modes observed in the experiment.
OPTION B: lead with the methodological gap.
AUTHOR DECISION: choose the framing that best matches the target venue.

### Method

Suggested direction: describe the data, task plan, evaluation protocol, and artifact provenance.
TODO: verify that every dataset, seed, model, and metric is named consistently.

### Results

Suggested direction: present only claims backed by completed tasks.
OPTION A: use one headline table for task-level metrics.
OPTION B: use one figure for trend or comparison and move detailed tables to appendix.
AUTHOR DECISION: select visual form after checking which artifacts are complete.

### Limitations

Suggested direction: state missing baselines, failed tasks, narrow scope, and artifact limitations explicitly.
TODO: add unresolved evidence gaps from the analysis report.

## Results Presentation Options

- OPTION A: bar chart for categorical comparison.
- OPTION B: line chart for trends across thresholds, time, or budgets.
- OPTION C: scatter plot for trade-off analysis.
- OPTION D: table when exact numbers matter more than visual trend.

## Author Decision Checklist

- AUTHOR DECISION: confirm central claim.
- AUTHOR DECISION: choose target venue and tone.
- AUTHOR DECISION: approve which figures/tables enter the final manuscript.
- TODO: add complete related work citations.
- TODO: independently verify all numeric claims.
"""

    def _build_claim_evidence_matrix(self, payload: dict[str, Any]) -> str:
        rows = [
            "# Claim Evidence Matrix",
            "",
            "| Candidate claim | Evidence source | Confidence | Human action |",
            "| --- | --- | --- | --- |",
        ]
        results = payload.get("results_summary")
        if isinstance(results, dict):
            tasks = results.get("tasks")
            if isinstance(tasks, dict) and tasks:
                for task_id in sorted(tasks)[:20]:
                    rows.append(
                        f"| Claim from `{task_id}` | `exp/results_summary.json` and task artifacts | needs review | TODO: verify and rewrite |"
                    )
        if len(rows) == 3:
            rows.append("| Main result claim | experiment outputs | needs review | TODO: extract exact evidence |")
        return "\n".join(rows) + "\n"

    def _build_figure_options(self, payload: dict[str, Any]) -> str:
        lines = [
            "# Figure And Table Options",
            "",
            "This file is a choice set for the human author, not a final figure plan.",
            "",
            "## Options",
            "",
            "- OPTION A: main result table for exact metric comparison.",
            "- OPTION B: bar chart for categorical task/model/protocol comparisons.",
            "- OPTION C: line chart for threshold, budget, time, or iteration trends.",
            "- OPTION D: scatter plot for two-metric trade-offs.",
            "- OPTION E: appendix-only artifact inventory table.",
            "",
            "## Available Structured Artifacts",
            "",
        ]
        inventory = payload.get("artifact_inventory") or "(no structured artifact inventory available)"
        lines.append(str(inventory))
        lines.extend(
            [
                "",
                "## Author Decisions",
                "",
                "- AUTHOR DECISION: choose which result deserves the single first figure.",
                "- AUTHOR DECISION: decide whether failures belong in the main text or appendix.",
                "- TODO: verify that selected figures can be regenerated from committed artifacts.",
            ]
        )
        return "\n".join(lines) + "\n"

    @staticmethod
    def _build_author_decision_queue(scaffold: str) -> str:
        lines = ["# Author Decision Queue", ""]
        for line in scaffold.splitlines():
            stripped = line.strip()
            if stripped.startswith(("- AUTHOR DECISION", "AUTHOR DECISION", "- TODO", "TODO")):
                lines.append(stripped if stripped.startswith("-") else f"- {stripped}")
        if len(lines) == 2:
            lines.extend(
                [
                    "- AUTHOR DECISION: confirm central claim.",
                    "- TODO: verify all quantitative statements.",
                ]
            )
        return "\n".join(lines) + "\n"

    def _build_metadata(self, payload: dict[str, Any], scaffold: str) -> dict[str, Any]:
        artifact_paths = [
            str(path.relative_to(self.project.root))
            for path in payload.get("artifact_paths", [])
            if isinstance(path, Path)
        ]
        return {
            "schema": "ara.draft_scaffold.v1",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project_name": self.project.root.name,
            "completion_level": "paper_draft",
            "final_manuscript": False,
            "human_author_required": True,
            "contains_author_decision_points": "AUTHOR DECISION" in scaffold,
            "contains_todos": "TODO" in scaffold,
            "contains_options": "OPTION" in scaffold,
            "source_results_summary": "exp/results_summary.json" if self.project.exists("exp/results_summary.json") else None,
            "source_execution_report": "exp/execution_report.json" if self.project.exists("exp/execution_report.json") else None,
            "latest_analysis_report": payload.get("latest_analysis_report"),
            "artifact_count": len(artifact_paths),
            "artifact_paths": artifact_paths,
        }

    def _latest_analysis_report_metadata(self) -> dict[str, Any]:
        index_path = self.project.analysis_reports_dir / "index.json"
        if not index_path.exists():
            return {}
        try:
            payload = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        reports = payload if isinstance(payload, list) else payload.get("reports") if isinstance(payload, dict) else []
        if not isinstance(reports, list) or not reports:
            return {}
        latest = reports[-1]
        return latest if isinstance(latest, dict) else {}

    def _project_title(self, payload: dict[str, Any]) -> str:
        task_plan = payload.get("task_plan")
        if isinstance(task_plan, dict) and task_plan.get("project_title"):
            return str(task_plan["project_title"])
        return self.project.root.name.replace("-", " ").title()

    def _read_project_text_if_exists(self, rel_path: str) -> str:
        if not self.project.exists(rel_path):
            return ""
        try:
            return self.project.read_text(rel_path)
        except Exception:
            return ""

    def _read_project_json_if_exists(self, rel_path: str) -> Any:
        if not self.project.exists(rel_path):
            return {}
        try:
            return self.project.read_json(rel_path)
        except Exception:
            return {}
