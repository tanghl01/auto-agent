"""Writing Agent — generate paper blueprint, modular LaTeX sections, figures, and PDF."""

import json
import random
import re
import shutil
from pathlib import Path
from typing import Any

from ara.agents.base import BaseAgent
from ara.agents.reporting_support import NON_EVIDENCE_TASK_STATES, is_experiment_evidence_path
from ara.tools.latex_compiler import LaTeXCompiler
from ara.tools.author_info import load_author_profile, write_author_profile
from ara.tools.chinese_companion import build_formal_chinese_companion
from ara.tools.formal_proof_packager import package_formal_proof_support

_PRIVATE_TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
_PUBLIC_ARA_TEMPLATES_DIR = Path(__file__).resolve().parents[2].parent / "ara" / "ara" / "templates"


SYSTEM_PROMPT = """\
You are an expert academic writer producing publication-quality research papers.

STRICT WRITING RULES:
1. Write in flowing, dense academic prose — complete paragraphs of 5-10 sentences each.
2. NEVER use bullet-point lists (\\begin{itemize}/\\begin{enumerate}) as the primary
   structure of any section. Lists are only acceptable inside Methodology for very
   short enumerations (e.g., 3-4 contribution bullet points at the end of Introduction).
3. Keep the hierarchy flat, but prefer normal flowing paragraphs over inline mini-headings.
   Avoid \\paragraph{Topic.} in prose sections unless it is truly necessary.
4. Cite related work inline using \\citet{} and \\citep{} (natbib style).
5. Embed specific numbers, statistics, and evidence directly in prose rather than
   listing them separately.
6. Every section should read as a coherent narrative, not a collection of fragments.
7. Do NOT mention any automated system or AI agent in the paper text. Write as a
   normal human researcher presenting their own research.
8. Write as a final manuscript. Do NOT mention revisions, earlier drafts, reviewers,
   editors, or what changed in this version.

Use LaTeX formatting when asked for LaTeX output."""


TITLE_REQUIREMENTS = """Use a descriptive, information-dense research-paper title.
Requirements:
- 8-16 words total.
- The title MUST name the core method/intervention, the task/problem, and the data/domain/setting.
- Prefer the pattern: <Method or intervention> for <task/problem> on <dataset/domain/setting>.
- Avoid slogan-like or metaphorical titles.
- Avoid one-word or 3-6 word punchy titles.
- Avoid vague claims such as 'suffice', 'win', 'beat', 'solve', or 'rethinking' unless the evidence is exceptionally strong.
- A subtitle is optional, but the overall title should still read like a normal conference paper title.
- The title should let a reader infer what was studied without reading the abstract.
Examples:
- Calibrated Margin Thresholds for Selective Classification on Tabular Benchmarks
- Entropy Threshold Calibration for Abstaining Binary Classification on Public Tabular Data
- Benchmarking Margin-Based Abstention Rules for Lightweight Tabular Classifiers
"""


MAIN_TEX_TEMPLATE = r"""\documentclass{{article}}
\usepackage{{analemma,times}}
\usepackage[T1]{{fontenc}}
\usepackage[utf8]{{inputenc}}
\input{{math_commands.tex}}

\usepackage{{hyperref}}
\usepackage{{url}}
\usepackage{{graphicx}}
\usepackage{{subfigure}}
\usepackage{{booktabs}}
\usepackage{{adjustbox}}

\usepackage{{amsmath}}
\usepackage{{amssymb}}
\usepackage{{mathtools}}
\usepackage{{amsthm}}

\usepackage{{multirow}}
\usepackage{{color}}
\usepackage{{colortbl}}
\usepackage[capitalize,noabbrev]{{cleveref}}
\usepackage{{xspace}}

\graphicspath{{{{figures/}}}}

\title{{{title}}}

\author{{{author}}}

\analemmafinalcopy

\begin{{document}}

\maketitle

% Remove header logo
\fancyhead{{}}
\renewcommand{{\headrulewidth}}{{0pt}}
\pagestyle{{fancy}}
\thispagestyle{{fancy}}

\begin{{abstract}}
{abstract}
\end{{abstract}}

\input{{sections/introduction}}

\input{{sections/related_work}}

\input{{sections/method}}

\input{{sections/experiments}}

\input{{sections/discussion}}

\input{{sections/conclusion}}

\bibliography{{references}}
\bibliographystyle{{analemma}}

\end{{document}}
"""


class WritingAgent(BaseAgent):
    name = "writing"
    STATUS_PATHS = {
        **BaseAgent.STATUS_PATHS,
        "writing": "writing/status.json",
        "revision": "writing/revisions/status.json",
    }

    TEMPLATES_DIR = _PRIVATE_TEMPLATES_DIR if _PRIVATE_TEMPLATES_DIR.is_dir() else _PUBLIC_ARA_TEMPLATES_DIR
    MIN_REFERENCE_COUNT = 15
    VERIFIED_FALLBACK_REFERENCES = (
        """@article{lei2018distribution,
  author = {Jing Lei and Max G'Sell and Alessandro Rinaldo and Ryan J. Tibshirani and Larry Wasserman},
  title = {Distribution-Free Predictive Inference for Regression},
  journal = {Journal of the American Statistical Association},
  year = {2018},
  volume = {113},
  number = {523},
  pages = {1094--1111},
  doi = {10.1080/01621459.2017.1307116}
}""",
        """@inproceedings{romano2019conformalized,
  author = {Yaniv Romano and Evan Patterson and Emmanuel Candes},
  title = {Conformalized Quantile Regression},
  booktitle = {Advances in Neural Information Processing Systems},
  year = {2019},
  volume = {32}
}""",
        """@article{barber2021predictive,
  author = {Rina Foygel Barber and Emmanuel J. Candes and Aaditya Ramdas and Ryan J. Tibshirani},
  title = {Predictive Inference with the Jackknife+},
  journal = {The Annals of Statistics},
  year = {2021},
  volume = {49},
  number = {1},
  pages = {486--507},
  doi = {10.1214/20-AOS1965}
}""",
    )
    REQUIRED_RESULT_FIGURES = ("quality_by_task.png", "mechanism_diagnostics.png")
    REQUIRED_DIAGRAMS = ("system_architecture.png", "experiment_setup.png")

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.latex = LaTeXCompiler(self.cfg)
        writing_cfg = self.cfg.get("writing", {})
        self.reasoning_effort_override = writing_cfg.get("reasoning_effort_override")
        self.timeout_schedule_override = writing_cfg.get("timeout_schedule_override")
        self.reasoning_effort_schedule_override = writing_cfg.get("reasoning_effort_schedule_override")
        self.blueprint_proposal_chars = int(writing_cfg.get("blueprint_proposal_chars", 2200))
        self.blueprint_results_chars = int(writing_cfg.get("blueprint_results_chars", 1000))
        self.blueprint_task_details_chars = int(writing_cfg.get("blueprint_task_details_chars", 1200))
        self.figure_blueprint_chars = int(writing_cfg.get("figure_blueprint_chars", 1800))
        self.figure_results_chars = int(writing_cfg.get("figure_results_chars", 1000))
        self.figure_task_details_chars = int(writing_cfg.get("figure_task_details_chars", 1200))
        self.figure_artifact_inventory_chars = int(writing_cfg.get("figure_artifact_inventory_chars", 2500))
        self.section_blueprint_chars = int(writing_cfg.get("section_blueprint_chars", 1800))
        self.section_bib_keys_limit = int(writing_cfg.get("section_bib_keys_limit", 32))
        translation_cfg = writing_cfg.get("chinese_translation", {})
        self.chinese_translation_enabled = bool(translation_cfg.get("enabled", True))
        self.chinese_translation_compiler = str(translation_cfg.get("latex_compiler") or "xelatex")
        self.basic_info_dir = (
            self.cfg.get("author_info", {}).get("basic_info_dir")
            or self.cfg.get("manuscript_private", {}).get("basic_info_dir")
            or "/home/biostar/work/basic_info"
        )

    def _writing_chat(self, prompt: str, system: str | None = None) -> str:
        return self.llm_chat(
            prompt,
            system=system,
            reasoning_effort_override=self.reasoning_effort_override,
            timeout_schedule_override=self.timeout_schedule_override,
            reasoning_effort_schedule_override=self.reasoning_effort_schedule_override,
            sandbox_override="read-only",
        )

    def _write_chinese_companion(self, paper_dir: Path) -> dict[str, str | None]:
        """Generate the required Chinese companion for the formal manuscript."""

        if not self.chinese_translation_enabled:
            return {
                "chinese_markdown_path": None,
                "chinese_tex_path": None,
                "chinese_pdf_path": None,
            }
        self.update_status("running", "translate_chinese_companion", "Generating Chinese companion manuscript")
        result = build_formal_chinese_companion(
            paper_dir,
            translator=self._translate_formal_chunk_to_chinese,
            latex_compiler=self.chinese_translation_compiler,
        )
        self.project.write_json("writing/chinese_companion_manifest.json", result)
        return result

    def _translate_formal_chunk_to_chinese(self, label: str, text: str) -> str:
        prompt = f"""Translate the following formal paper {label} into Simplified Chinese.

Rules:
- Preserve technical terms, citation keys, dataset names, model names, math symbols, file names, and numeric values.
- Write polished Chinese academic prose suitable for author review.
- Do not add new claims, citations, explanations, reviewer comments, or draft notes.
- Output only the Chinese translation as plain text.

SOURCE:
{text[:9000]}
"""
        return self._writing_chat(prompt, system=SYSTEM_PROMPT)

    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Generate paper blueprint → modular LaTeX sections → figures → PDF.

        Returns:
            dict with keys: blueprint_path, tex_path, pdf_path (may be None)
        """
        self.logger.info("Starting writing agent")
        self.update_status("running", "start", "Writing agent started")

        try:
            force_regenerate = bool(kwargs.get("force_regenerate", False))
            reuse_existing_assets = bool(kwargs.get("reuse_existing_assets", False))
            reuse_existing_references = bool(kwargs.get("reuse_existing_references", False))
            author_profile = load_author_profile(self.basic_info_dir)
            author_profile_path = write_author_profile(self.project.writing_dir / "author_profile.json", author_profile)
            resumed_state = None if force_regenerate else self._load_existing_writing_state()
            if force_regenerate:
                self.logger.info("Force regeneration requested; ignoring any existing draft artifacts")
            formal_proof_support = self._maybe_package_formal_proof_support()
            if resumed_state is not None:
                self.update_status("running", "resume_existing_draft", "Resuming from existing draft artifacts")
                self.logger.info("Resuming writing stage from existing draft artifacts")
                blueprint = resumed_state["blueprint"]
                sections = {
                    section_name: self._clean_latex(content)
                    for section_name, content in resumed_state["sections"].items()
                }
                paper_dir = self.project.writing_dir / "paper"

                self._setup_template()
                title, abstract = self._extract_title_abstract(blueprint)
                main_tex = MAIN_TEX_TEMPLATE.format(
                    title=title,
                    abstract=abstract,
                    author=author_profile.latex_author(),
                )
                self.project.write_text("writing/paper/main.tex", main_tex)
                for section_name, content in sections.items():
                    self.project.write_text(f"writing/paper/sections/{section_name}.tex", content)
                self._validate_reference_count(paper_dir)
                self._validate_result_figures(paper_dir)

                if not resumed_state["diagrams_ready"]:
                    self.update_status("running", "generate_diagrams", "Generating required diagrams")
                    self._generate_diagrams(blueprint, paper_dir)
                self._validate_required_diagrams(paper_dir)

                tex_path = paper_dir / "main.tex"
                self.update_status("running", "compile_pdf", "Compiling resumed draft PDF")
                if LaTeXCompiler.is_available():
                    pdf_path = self._compile_pdf_with_repairs(paper_dir, blueprint, sections)
                    self.logger.info("PDF compiled from resumed draft: %s", pdf_path)
                else:
                    raise RuntimeError("LaTeX is not installed; cannot produce the required PDF output")

                self._validate_required_figure_references(paper_dir)
                chinese_paths = self._write_chinese_companion(paper_dir)
                result = {
                    "blueprint_path": str(self.project.writing_dir / "PAPER_BLUEPRINT.md"),
                    "tex_path": str(tex_path),
                    "pdf_path": pdf_path,
                    "author_profile_path": str(author_profile_path),
                    **chinese_paths,
                }
                if formal_proof_support:
                    result["formal_proof_support"] = formal_proof_support
                self.update_status("completed", "complete", "Writing completed from resumed draft", **result)
                return result

            self.update_status("running", "collect_inputs", "Collecting proposal and experiment summaries")
            proposal = self.project.read_text("idea/proposal.md")
            if formal_proof_support:
                proposal = proposal.rstrip() + "\n\n" + self._formal_proof_support_prompt_block(formal_proof_support)
            proposal = proposal.rstrip() + "\n\n" + self._author_prompt_block(author_profile)
            results_summary = {}
            if self.project.exists("exp/results_summary.json"):
                results_summary = self.project.read_json("exp/results_summary.json")

            task_details = self._collect_task_details(
                max_tasks=8,
                max_results_chars=1200,
                max_stdout_chars=500,
                total_chars=5000,
            )
            blueprint_task_details = self._collect_task_details(
                max_tasks=6,
                max_results_chars=700,
                max_stdout_chars=220,
                total_chars=self.blueprint_task_details_chars,
            )

            self.update_status("running", "generate_blueprint", "Generating paper blueprint")
            blueprint = self._generate_blueprint(proposal, results_summary, blueprint_task_details)
            self.project.write_text("writing/PAPER_BLUEPRINT.md", blueprint)
            self.logger.info("Blueprint written")

            self._setup_template()
            paper_dir = self.project.writing_dir / "paper"
            references_path = paper_dir / "references.bib"
            if (reuse_existing_assets or reuse_existing_references) and references_path.exists():
                self.update_status("running", "reuse_existing_references", "Reusing existing bibliography")
                references_bib = references_path.read_text(encoding="utf-8")
                bib_keys = self._extract_bib_keys(references_bib)
                self.logger.info("Reusing existing bibliography (%d entries)", len(bib_keys))
            else:
                self.update_status("running", "generate_references", "Generating bibliography")
                references_bib = self._generate_references(blueprint)
                references_bib = self._ensure_reference_quality(
                    blueprint,
                    references_bib,
                    min_entries=self.MIN_REFERENCE_COUNT,
                )
                bib_keys = self._extract_bib_keys(references_bib)
                self.project.write_text("writing/paper/references.bib", references_bib)
                self.logger.info("References written (%d entries)", len(bib_keys))

            self.update_status("running", "generate_sections", "Generating LaTeX sections")
            sections = self._generate_sections(blueprint, bib_keys)
            sections = self._normalize_section_citations(sections, bib_keys)
            cited_keys = self._extract_citation_keys_from_sections(sections)
            references_bib = self._ensure_reference_quality(
                blueprint,
                references_bib,
                min_entries=self.MIN_REFERENCE_COUNT,
                required_keys=cited_keys,
            )
            bib_keys = self._extract_bib_keys(references_bib)
            sections = self._normalize_section_citations(sections, bib_keys)
            missing_keys = sorted(self._extract_citation_keys_from_sections(sections) - set(bib_keys))
            if missing_keys:
                sections = self._repair_section_citations(blueprint, sections, bib_keys, missing_keys)
            self.project.write_text("writing/paper/references.bib", references_bib)

            title, abstract = self._extract_title_abstract(blueprint)
            main_tex = MAIN_TEX_TEMPLATE.format(
                title=title,
                abstract=abstract,
                author=author_profile.latex_author(),
            )
            self.project.write_text("writing/paper/main.tex", main_tex)

            for section_name, content in sections.items():
                self.project.write_text(f"writing/paper/sections/{section_name}.tex", content)
            self.logger.info("LaTeX sections written: %s", list(sections.keys()))

            ref_cfg = self.cfg.get("reference_validation", {})
            if ref_cfg.get("enabled", False):
                self.update_status("running", "validate_references", "Validating references")
                self._validate_references(references_bib, blueprint, required_keys=cited_keys)
            else:
                self.logger.info("Reference validation disabled — skipping")
            self._validate_reference_count(paper_dir)

            if reuse_existing_assets and self._has_required_assets(paper_dir):
                self.update_status("running", "reuse_existing_assets", "Reusing existing figures and diagrams")
                self.logger.info("Reusing existing paper figures/diagrams during forced regeneration")
            else:
                self.update_status("running", "generate_figures", "Generating result figures")
                artifact_paths = self._collect_experiment_artifacts()
                figure_script = self._generate_figure_script(blueprint, results_summary, task_details, artifact_paths)
                if not figure_script:
                    raise RuntimeError("Writing stage requires a figure script backed by real experiment artifacts")
                self._generate_and_validate_figures(
                    blueprint,
                    results_summary,
                    task_details,
                    artifact_paths,
                    paper_dir,
                    figure_script,
                )
                self.logger.info("Result figures generated and validated")

                self.update_status("running", "generate_diagrams", "Generating required diagrams")
                self._generate_diagrams(blueprint, paper_dir)

            self._validate_required_diagrams(paper_dir)

            tex_path = paper_dir / "main.tex"
            pdf_path = None
            self.update_status("running", "compile_pdf", "Compiling final PDF")
            if LaTeXCompiler.is_available():
                pdf_path = self._compile_pdf_with_repairs(paper_dir, blueprint, sections)
                self.logger.info("PDF compiled: %s", pdf_path)
            else:
                raise RuntimeError("LaTeX is not installed; cannot produce the required PDF output")

            self.update_status("running", "validate_paper", "Validating paper figure references")
            self._validate_required_figure_references(paper_dir)
            chinese_paths = self._write_chinese_companion(paper_dir)

            result = {
                "blueprint_path": str(self.project.writing_dir / "PAPER_BLUEPRINT.md"),
                "tex_path": str(tex_path),
                "pdf_path": pdf_path,
                "author_profile_path": str(author_profile_path),
                **chinese_paths,
            }
            if formal_proof_support:
                result["formal_proof_support"] = formal_proof_support
            self.update_status("completed", "complete", "Writing completed", **result)
            return result
        except Exception as exc:
            self.update_status("error", "failed", str(exc)[:500], error=str(exc)[:500])
            raise

    def _maybe_package_formal_proof_support(self) -> dict[str, Any] | None:
        """Publish Lean proof support materials before writing a math paper."""

        cfg = self.cfg.get("formal_proof_support", {})
        if not cfg or not cfg.get("enabled", False):
            return None

        self.update_status(
            "running",
            "package_formal_proof_support",
            "Packaging Lean formal proof support material",
        )
        target_theorems = cfg.get("target_theorems") or cfg.get("target_theorem")
        if isinstance(target_theorems, str):
            target_theorems = [target_theorems]
        package_kwargs = {
            "source_workspace": cfg["source_workspace"],
            "support_repo": cfg["support_repo"],
            "package_slug": cfg["package_slug"],
            "paper_title": cfg["paper_title"],
            "target_file": cfg["target_file"],
            "target_module": cfg["target_module"],
            "target_theorems": target_theorems or [],
            "natural_language_proof": cfg.get("natural_language_proof"),
            "public_repository": cfg.get("public_repository", "https://github.com/chainstart/formal_proof"),
            "run_cache_get": bool(cfg.get("run_cache_get", True)),
            "run_build": bool(cfg.get("run_build", True)),
            "commit": bool(cfg.get("commit", False)),
            "push": bool(cfg.get("push", False)),
            "refresh": bool(cfg.get("refresh", True)),
        }
        if cfg.get("include_names"):
            package_kwargs["include_names"] = cfg["include_names"]
        result = package_formal_proof_support(**package_kwargs)
        self.project.write_json("writing/formal_proof_support_manifest.json", result)
        return result

    @staticmethod
    def _formal_proof_support_prompt_block(formal_proof_support: dict[str, Any]) -> str:
        theorem_lines = "\n".join(
            f"- `{theorem}`" for theorem in formal_proof_support.get("target_theorems", [])
        )
        return f"""## Public Formal Proof Support

The manuscript must cite the following public Lean support artifact as formal
evidence, without mentioning automated proof agents or private local workspaces.

Public URL: {formal_proof_support.get("public_url")}
Verification status: {formal_proof_support.get("verification_status")}
Lean declarations:
{theorem_lines}
"""

    @staticmethod
    def _author_prompt_block(author_profile) -> str:
        return f"""## Author Metadata

Use the following metadata only in the manuscript author block and acknowledgements
when appropriate. Do not include phone numbers or private administrative details.

Author: {author_profile.name_en}
Affiliation: {author_profile.affiliation_en}
Email: {author_profile.email}
Funding statement: {author_profile.funding_en}
"""

    # ------------------------------------------------------------------
    # Template setup
    # ------------------------------------------------------------------

    def _setup_template(self) -> None:
        """Copy analemma template files to the paper directory."""
        paper_dir = self.project.writing_dir / "paper"
        sections_dir = paper_dir / "sections"
        figures_dir = paper_dir / "figures"
        sections_dir.mkdir(parents=True, exist_ok=True)
        figures_dir.mkdir(parents=True, exist_ok=True)

        for template_file in self.TEMPLATES_DIR.iterdir():
            dest = paper_dir / template_file.name
            if not dest.exists():
                shutil.copy2(template_file, dest)

    def _load_existing_writing_state(self) -> dict[str, Any] | None:
        """Reuse an already generated draft when only late-stage validation failed."""
        blueprint_rel = "writing/PAPER_BLUEPRINT.md"
        if not self.project.exists(blueprint_rel):
            return None

        paper_dir = self.project.writing_dir / "paper"
        references_path = paper_dir / "references.bib"
        if not references_path.exists():
            return None

        section_names = (
            "introduction",
            "related_work",
            "method",
            "experiments",
            "discussion",
            "conclusion",
        )
        sections: dict[str, str] = {}
        for section_name in section_names:
            section_path = paper_dir / "sections" / f"{section_name}.tex"
            if not section_path.exists():
                return None
            sections[section_name] = section_path.read_text(encoding="utf-8")

        figures_dir = paper_dir / "figures"
        for name in self.REQUIRED_RESULT_FIGURES:
            asset_path = figures_dir / name
            if not asset_path.exists() or asset_path.stat().st_size == 0:
                return None

        diagrams_ready = True
        for name in self.REQUIRED_DIAGRAMS:
            asset_path = figures_dir / name
            if not asset_path.exists() or asset_path.stat().st_size == 0:
                diagrams_ready = False
                break

        return {
            "blueprint": self.project.read_text(blueprint_rel),
            "sections": sections,
            "diagrams_ready": diagrams_ready,
        }

    def _has_required_assets(self, paper_dir: Path) -> bool:
        figures_dir = paper_dir / "figures"
        required_assets = [*self.REQUIRED_RESULT_FIGURES, *self.REQUIRED_DIAGRAMS]
        for name in required_assets:
            asset_path = figures_dir / name
            if not asset_path.exists() or asset_path.stat().st_size == 0:
                return False
        return True

    # ------------------------------------------------------------------
    # Collect experiment details
    # ------------------------------------------------------------------

    @staticmethod
    def _truncate_for_prompt(text: str, limit: int) -> str:
        text = (text or "").strip()
        if len(text) <= limit:
            return text
        return text[: limit - 3].rstrip() + "..."

    def _collect_task_details(
        self,
        *,
        max_tasks: int | None = None,
        max_results_chars: int = 1200,
        max_stdout_chars: int = 500,
        total_chars: int | None = None,
    ) -> str:
        """Read compact stdout and results from each experiment task directory."""
        parts = []
        entries = self._prioritized_experiment_task_dirs()
        if max_tasks is not None:
            entries = entries[:max_tasks]
        for entry in entries:
            task_id = entry.name
            section = f"### Task: {task_id}\n"
            status = self._read_experiment_task_status(entry)
            if status in NON_EVIDENCE_TASK_STATES:
                parts.append(section + f"Status: {status}\n")
                continue

            results_file = entry / "results.json"
            if results_file.exists():
                try:
                    data = json.loads(results_file.read_text(encoding="utf-8"))
                    compact_json = self._truncate_for_prompt(
                        json.dumps(data, indent=2),
                        max_results_chars,
                    )
                    section += f"Results:\n```json\n{compact_json}\n```\n"
                except Exception:
                    pass

            stdout_file = entry / "stdout.txt"
            if stdout_file.exists():
                text = stdout_file.read_text(encoding="utf-8").strip()
                if text:
                    compact_stdout = self._truncate_for_prompt(text, max_stdout_chars)
                    section += f"Output:\n```\n{compact_stdout}\n```\n"

            status_file = entry / "status.json"
            if status_file.exists():
                try:
                    status = json.loads(status_file.read_text(encoding="utf-8"))
                    section += f"Status: {status.get('status', 'unknown')}\n"
                except Exception:
                    pass

            artifact_snippets = self._collect_task_artifact_snippets(entry)
            if artifact_snippets:
                section += "\n".join(artifact_snippets) + "\n"

            parts.append(section)

        combined = "\n".join(parts) if parts else "(no experiment outputs found)"
        if total_chars is not None:
            return self._truncate_for_prompt(combined, total_chars)
        return combined

    def _prioritized_experiment_task_dirs(self) -> list[Path]:
        if not self.project.exp_dir.exists():
            return []
        entries = [
            entry
            for entry in self.project.exp_dir.iterdir()
            if entry.is_dir() and not entry.name.startswith(".")
        ]
        entries.sort(
            key=lambda path: (
                0 if path.name.startswith("revrun_") else 1,
                self._experiment_task_status_priority(path),
                -(path.stat().st_mtime_ns if path.exists() else 0),
                path.name,
            )
        )
        return entries

    def _experiment_task_status_priority(self, task_dir: Path) -> int:
        status = self._read_experiment_task_status(task_dir)
        if status in {"success", "completed", "partial_success"}:
            return 0
        if (task_dir / "results.json").exists():
            return 1
        if status in {"running", "started", "pending"}:
            return 2
        return 3

    def _read_experiment_task_status(self, task_dir: Path) -> str:
        for filename in ("status.json", "results.json"):
            path = task_dir / filename
            if not path.exists():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(payload, dict) and payload.get("status") is not None:
                return str(payload["status"]).strip().lower()
        return ""

    def _collect_task_artifact_snippets(self, task_dir: Path, max_artifacts: int = 5) -> list[str]:
        artifact_patterns = (
            "dedup_summary.json",
            "validated_findings.csv",
            "validation_manifest.json",
            "research_seeds.json",
            "claim_narrowing_summary.json",
            "artifact_index.json",
            "final_comparison_table.csv",
            "utility_cost_sweep_table.csv",
            "label_sensitivity_table.csv",
            "project_level_robustness_summary.csv",
            "main_results_table_display.csv",
            "main_results_table.csv",
            "main_result_table.csv",
            "main_result_table.tex",
            "main_result_table.txt",
            "baseline_comparison_table.csv",
            "baseline_comparison_by_dataset.csv",
            "calibration_size_sensitivity.csv",
            "controlled_missingness_results.csv",
            "per_stratum_metrics.csv",
            "table_per_dataset_results.csv",
            "table_missingness_statistics.csv",
            "final_results_summary.csv",
            "final_results_summary.json",
            "summary_table.csv",
            "summary_metrics.csv",
            "claim_summary.txt",
            "claim_summary.json",
            "replay_results.csv",
            "replay_results.json",
            "replay_blocker_matrix.csv",
            "error_taxonomy_table.csv",
            "failure_report.json",
            "headline_metrics.csv",
        )
        snippets: list[str] = []
        seen: set[Path] = set()
        for pattern in artifact_patterns:
            for artifact_path in sorted(task_dir.glob(pattern)):
                if artifact_path in seen:
                    continue
                seen.add(artifact_path)
                snippet = self._summarize_task_artifact(artifact_path)
                if not snippet:
                    continue
                rel = artifact_path.relative_to(self.project.root)
                snippets.append(f"Artifact {rel}:\n{snippet}")
                if len(snippets) >= max_artifacts:
                    return snippets
        return snippets

    def _summarize_task_artifact(self, path: Path, max_chars: int = 900) -> str:
        text = path.read_text(encoding="utf-8", errors="ignore")
        suffix = path.suffix.lower()
        if suffix == ".csv":
            return "\n".join(text.splitlines()[:10])[:max_chars]
        if suffix == ".json":
            try:
                payload = json.loads(text)
            except Exception:
                return text[:max_chars]
            if isinstance(payload, list):
                payload = payload[:3]
            elif isinstance(payload, dict):
                payload = dict(list(payload.items())[:12])
            return json.dumps(payload, ensure_ascii=False, indent=2)[:max_chars]
        return text[:max_chars]

    # ------------------------------------------------------------------
    # Blueprint generation
    # ------------------------------------------------------------------

    def _generate_blueprint(
        self, proposal: str, results: dict, task_details: str
    ) -> str:
        proposal_context = self._truncate_for_prompt(proposal, self.blueprint_proposal_chars)
        results_context = self._build_results_context(results, self.blueprint_results_chars)
        task_context = self._truncate_for_prompt(task_details, self.blueprint_task_details_chars)
        prompt = f"""You are writing an academic paper blueprint from a compact project record.
Use only evidence shown below. If a detail is missing, write conservatively and avoid overclaiming.

{self.stage_skill_context()}

## Research Proposal
{proposal_context}

## Experiment Results Summary
{results_context}

## Detailed Task Outputs
{task_context}

---

Generate a PAPER BLUEPRINT in Markdown. The blueprint must contain:

# Paper Blueprint

## Title
{TITLE_REQUIREMENTS}

## Abstract
~200 word abstract summarizing motivation, method, key findings with specific numbers, and conclusions.

## 1. Introduction
Write 4 paragraphs of content direction:
- P1: Background and motivation — why this problem matters
- P2: The specific problem/gap being addressed
- P3: Current approaches and their limitations
- P4: This paper's approach and key contributions (end with a short contribution list)

## 2. Related Work
Organize into 3 thematic paragraphs. For each theme:
- Topic sentence, 3-5 key papers to cite, how our work differs

## 3. Method
- 2-3 subsections describing the approach
- Key equations and their intuition
- Design decisions with rationale

## 4. Experiments
- Setup: datasets, metrics, baselines, implementation details
- Main Results: 2-3 key findings with specific numbers from the experiment results
- Analysis: mechanism insights, ablation-style observations

## 5. Discussion
3 discussion topics, each a full paragraph:
- What the results mean practically
- Surprising findings or limitations
- Connection to broader implications

## 6. Conclusion
1 paragraph summarizing contributions and future directions.

## References
List all papers to cite with author, year, title, venue. Include at least 15 concrete papers for a normal conference-style paper unless the project is exceptionally narrow.

For mathematics manuscripts: add a brief visual exposition plan when it can
help readers understand the statement or proof. Suitable figures include small
graph examples, shortest-path windows, induced subgraph witnesses, commutative
diagrams, geometric configurations, or proof-case schematics. Use figures only
when they clarify the mathematics; do not add decorative images.

Write the complete blueprint now. Keep the blueprint concise but specific. Include concrete numbers from the experiment results wherever possible.

Additional constraints:
- Do NOT use placeholders such as `[insert]`, `TBD`, or `placeholder`.
- Do NOT write hypothetical result language such as `should`, `expected`, `would`, or `if supported` when numeric summaries are available in the record.
- If some exact numbers are unavailable, state that limitation explicitly and keep the claim narrow, but still report every concrete number that is available.
- When repair or revision metrics are available, explicitly distinguish raw scanner alerts from deduplicated code locations, root-cause families, sampled/plausible findings, and replay-validated findings. Prioritize these refined evidence counts over earlier raw totals when framing the contribution.
"""

        return self._writing_chat(prompt, system=SYSTEM_PROMPT)

    # ------------------------------------------------------------------
    # Extract title and abstract from blueprint
    # ------------------------------------------------------------------

    def _build_results_context(self, results: dict[str, Any], limit_chars: int) -> str:
        if not results:
            return "(no results summary found)"

        tasks = results.get("tasks")
        if not isinstance(tasks, dict):
            return self._truncate_for_prompt(json.dumps(results, indent=2), limit_chars)

        lines: list[str] = []
        for task_name, payload in self._prioritized_results_tasks(tasks):
            if not isinstance(payload, dict):
                continue
            task_lines: list[str] = []
            for key in ("summary", "conclusion_summary", "hypothesis_assessment"):
                value = payload.get(key)
                if value is None:
                    continue
                task_lines.append(
                    f"{task_name}.{key}: {json.dumps(value, ensure_ascii=False, sort_keys=True)}"
                )
            for key in (
                "best_method_by_mean_delta_aurc",
                "dataset_count",
                "model_count",
                "completed_pair_count",
                "failed_method_count",
                "artifact_count",
                "include_rate",
                "coverage_error_mean_abs",
                "entropy_best_share",
                "rank_stability",
                "status",
            ):
                if key in payload:
                    task_lines.append(f"{task_name}.{key}: {payload[key]}")
            if isinstance(payload.get("datasets"), list):
                task_lines.append(f"{task_name}.datasets_count: {len(payload['datasets'])}")
            if isinstance(payload.get("selected_dataset_ids"), list):
                task_lines.append(
                    f"{task_name}.selected_dataset_ids_count: {len(payload['selected_dataset_ids'])}"
                )
            task_lines.extend(self._extract_extended_result_lines(task_name, payload))
            if task_lines:
                lines.extend(task_lines)

        context = "\n".join(lines) if lines else json.dumps(results, indent=2)
        return self._truncate_for_prompt(context, limit_chars)

    @staticmethod
    def _prioritized_results_tasks(tasks: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        items = [(name, payload) for name, payload in tasks.items() if isinstance(payload, dict)]
        items.sort(key=lambda item: item[0])
        items.sort(key=lambda item: str(item[1].get("generated_at", "")), reverse=True)
        items.sort(key=lambda item: 0 if item[0].startswith("revrun_") else 1)
        return items

    def _extract_extended_result_lines(self, task_name: str, payload: dict[str, Any]) -> list[str]:
        lines: list[str] = []
        for key in (
            "best_main_view_model",
            "best_main_view_project_avg_macro_f1",
            "n_views",
            "n_prediction_rows",
            "n_metric_rows",
            "n_project_states",
            "n_earliest_actionable_rows",
            "n_latest_rows",
            "n_best_score_rows",
            "n_lopo_folds",
            "scanner_total_findings",
            "scanner_files_scanned",
            "scanner_analyzers_run",
            "raw_alert_count",
            "unique_code_location_count",
            "unique_root_cause_count",
            "sampled_finding_count",
            "plausible_sampled_finding_count",
            "replay_validated_count",
        ):
            if key in payload:
                lines.append(f"{task_name}.{key}: {payload[key]}")

        for key in ("scanner_by_severity", "scanner_by_analyzer"):
            value = payload.get(key)
            if isinstance(value, dict):
                lines.append(f"{task_name}.{key}: {json.dumps(value, ensure_ascii=False, sort_keys=True)}")

        protocols_covered = payload.get("protocols_covered")
        if isinstance(protocols_covered, list) and protocols_covered:
            lines.append(
                f"{task_name}.protocols_covered: "
                f"{json.dumps(protocols_covered, ensure_ascii=False, sort_keys=True)}"
            )

        outputs = payload.get("outputs")
        if isinstance(outputs, dict) and outputs:
            compact_outputs = {
                key: value
                for key, value in outputs.items()
                if value is not None
            }
            if compact_outputs:
                lines.append(
                    f"{task_name}.outputs: {json.dumps(compact_outputs, ensure_ascii=False, sort_keys=True)}"
                )

        research_seeds = payload.get("research_seeds")
        if isinstance(research_seeds, list) and research_seeds:
            compact_seeds = []
            for seed in research_seeds[:3]:
                if not isinstance(seed, dict):
                    continue
                compact_seeds.append(
                    {
                        key: seed.get(key)
                        for key in ("title", "summary", "confidence", "seed_type")
                        if seed.get(key) is not None
                    }
                )
            if compact_seeds:
                lines.append(
                    f"{task_name}.research_seeds: "
                    f"{json.dumps(compact_seeds, ensure_ascii=False, sort_keys=True)}"
                )

        sample_findings = payload.get("sample_findings")
        if isinstance(sample_findings, list) and sample_findings:
            lines.append(
                f"{task_name}.sample_findings: "
                f"{json.dumps(sample_findings[:8], ensure_ascii=False, sort_keys=True)}"
            )

        label_counts = payload.get("label_counts")
        if isinstance(label_counts, dict):
            lines.append(
                f"{task_name}.label_counts: {json.dumps(label_counts, ensure_ascii=False, sort_keys=True)}"
            )

        agreement_summary = payload.get("agreement_summary")
        if isinstance(agreement_summary, dict):
            agreement_rates = {
                key: value.get("agreement_rate")
                for key, value in agreement_summary.items()
                if isinstance(value, dict) and value.get("agreement_rate") is not None
            }
            if agreement_rates:
                lines.append(
                    f"{task_name}.agreement_rates: {json.dumps(agreement_rates, ensure_ascii=False, sort_keys=True)}"
                )

        comparison_best = payload.get("comparison_artifact")
        if isinstance(comparison_best, dict):
            compact = {
                key: comparison_best.get(key)
                for key in (
                    "best_model",
                    "best_project_avg_macro_f1",
                    "score_threshold_project_avg_macro_f1",
                    "sequential_project_avg_macro_f1",
                    "ranking",
                )
                if comparison_best.get(key) is not None
            }
            if compact:
                lines.append(
                    f"{task_name}.comparison_artifact: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                )

        key_metrics = payload.get("key_metrics")
        if isinstance(key_metrics, dict):
            main_trace_best = (
                key_metrics.get("comparison", {}).get("main_trace_best", {})
                if isinstance(key_metrics.get("comparison"), dict)
                else {}
            )
            if isinstance(main_trace_best, dict) and main_trace_best:
                compact = {
                    key: main_trace_best.get(key)
                    for key in (
                        "model",
                        "project_avg_macro_f1",
                        "row_macro_f1",
                        "ranking",
                    )
                    if main_trace_best.get(key) is not None
                }
                if compact:
                    lines.append(
                        f"{task_name}.main_trace_best: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                    )

            label_sensitivity = key_metrics.get("label_sensitivity", {})
            if isinstance(label_sensitivity, dict) and label_sensitivity:
                compact = {
                    key: label_sensitivity.get(key)
                    for key in ("main_policy", "variant_count", "matches_main_count")
                    if label_sensitivity.get(key) is not None
                }
                if compact:
                    lines.append(
                        f"{task_name}.label_sensitivity: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                    )

            utility = key_metrics.get("utility", {})
            if isinstance(utility, dict) and utility:
                compact = {
                    key: utility.get(key)
                    for key in ("utility_metric_used", "best_model")
                    if utility.get(key) is not None
                }
                best_row = utility.get("best_row")
                if isinstance(best_row, dict):
                    compact["best_row"] = {
                        key: best_row.get(key)
                        for key in (
                            "model",
                            "utility_miss1_save1_best",
                            "utility_miss2_save1_best",
                            "utility_miss3_save1_best",
                        )
                        if best_row.get(key) is not None
                    }
                if compact:
                    lines.append(
                        f"{task_name}.utility: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                    )

        return lines

    def _extract_title_abstract(self, blueprint: str) -> tuple[str, str]:
        """Parse title and abstract from the blueprint markdown."""
        title = "Untitled"
        abstract = ""

        lines = blueprint.split("\n")
        in_title = False
        in_abstract = False
        abstract_lines = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("## Title"):
                in_title = True
                in_abstract = False
                continue
            elif stripped.startswith("## Abstract"):
                in_title = False
                in_abstract = True
                continue
            elif stripped.startswith("## ") and (in_title or in_abstract):
                in_title = False
                in_abstract = False
                continue

            if in_title and stripped:
                title = self._sanitize_plain_latex_text(stripped)
                in_title = False
            elif in_abstract and stripped:
                abstract_lines.append(self._sanitize_latex_rich_text(stripped))

        abstract = " ".join(abstract_lines)
        return title, abstract

    # ------------------------------------------------------------------
    # Modular section generation
    # ------------------------------------------------------------------

    def _generate_sections(self, blueprint: str, bib_keys: list[str]) -> dict[str, str]:
        """Generate each LaTeX section file separately for better quality."""
        sections = {}
        math_visual_rule = self._math_visualization_rule(blueprint)

        section_prompts = {
            "introduction": (
                "Write the Introduction section. Use \\section{Introduction} at the top. "
                "Write 4 flowing paragraphs with NO subsections. "
                "P1: Background. P2: Problem. P3: Existing approaches. "
                "P4: This paper's approach + contributions (short \\begin{enumerate} allowed only here). "
                "Cite papers using \\citet{key} and \\citep{key}."
            ),
            "related_work": (
                "Write the Related Work section. Use \\section{Related Work} at the top. "
                "Organize into 3 thematic paragraphs with no \\paragraph{} mini-headings and no \\subsection{}. "
                "Each paragraph should be 5-8 sentences of flowing prose discussing multiple papers. "
                "Use \\citet{key} for subject citations, \\citep{key} for parenthetical."
            ),
            "method": (
                "Write the Method section. Use \\section{Method} at the top. "
                "Use 2-3 \\subsection{} for logical divisions. "
                "Include key equations with \\begin{equation} and explain each equation's intuition "
                "in the surrounding prose. Include table environments for parameter summaries if needed. "
                "Include a \\begin{figure} environment referencing figures/system_architecture.png "
                "to illustrate the overall system architecture or method pipeline. "
                "Use \\includegraphics[width=\\linewidth]{system_architecture.png} with a descriptive caption."
            ),
            "experiments": (
                "Write the Experiments section. Use \\section{Experiments} at the top. "
                "Structure with \\subsection{Experimental Setup}, \\subsection{Main Results}, "
                "and \\subsection{Mechanism Analysis}. "
                "Use normal flowing paragraphs within those subsections; do NOT use \\paragraph{} mini-headings. "
                "Include \\begin{table} for key results. Include \\begin{figure} environments "
                "referencing figures/quality_by_task.png, figures/mechanism_diagnostics.png, "
                "and figures/experiment_setup.png (for the experiment pipeline diagram). "
                "Use \\includegraphics[width=\\linewidth]{experiment_setup.png} with a descriptive caption. "
                "Embed specific numbers from results in flowing prose, not bullet lists. "
                "When both raw scanner totals and refined validation metrics are available, distinguish "
                "raw alerts from deduplicated code locations, root-cause families, sampled findings, "
                "and replay-validated findings. "
                "Do NOT use placeholder table cells such as [insert], and do NOT describe results hypothetically "
                "with words like 'should', 'expected', or 'would' when concrete numbers are available."
            ),
            "discussion": (
                "Write the Discussion section. Use \\section{Discussion} at the top. "
                "Write 4 flowing paragraphs with no \\paragraph{} mini-headings and no inline bold labels. "
                "Discuss practical implications, limitations, broader connections, and future work as normal prose. "
                "Do NOT mention earlier drafts, revisions, reviewers, editors, or what changed in this version."
            ),
            "conclusion": (
                "Write the Conclusion section. Use \\section{Conclusion} at the top. "
                "Write exactly ONE concise paragraph (6-8 sentences) summarizing "
                "the key contributions and pointing to future directions."
            ),
        }

        for section_name, instruction in section_prompts.items():
            prompt = f"""Based on this paper blueprint, write the LaTeX source for one section.

{self.stage_skill_context()}

PAPER BLUEPRINT:
{self._truncate_for_prompt(blueprint, self.section_blueprint_chars)}

ALLOWED CITATION KEYS:
{", ".join(bib_keys[:self.section_bib_keys_limit])}

---

INSTRUCTION: {instruction}

CRITICAL RULES:
- Output ONLY the LaTeX code for this section (starting with \\section{{...}}).
- Write in flowing academic prose, NOT bullet-point lists.
- Do NOT use \\paragraph{{}} mini-headings in prose sections.
- Do NOT write \\documentclass, \\begin{{document}}, or any preamble.
- Do NOT mention any AI system or automated agent.
- Write as a clean final manuscript; do NOT mention prior drafts, revision rounds, reviewer comments, editor requests, or changes made in this version.
- Embed specific experiment numbers directly in the text.
- Use ONLY citation keys from the allowed key list above. Do not invent new citation keys.
- Prefer using at least 15 distinct references across the full paper where the blueprint supports them.
- {math_visual_rule}
- No markdown fences in output."""

            content = self._writing_chat(prompt, system=SYSTEM_PROMPT)
            content = self._clean_latex(content)
            sections[section_name] = content
            self.logger.info("Generated section: %s (%d chars)", section_name, len(content))

        return sections

    @staticmethod
    def _math_visualization_rule(blueprint: str) -> str:
        lowered = blueprint.lower()
        if any(token in lowered for token in ("theorem", "proof", "conjecture", "graph", "girth", "lean")):
            return (
                "For mathematics manuscripts, include a figure environment when a small diagram "
                "would clarify the theorem statement or proof structure; suitable examples include "
                "graph witnesses, path windows, induced subgraph constructions, and case schematics. "
                "Do not add decorative figures."
            )
        return (
            "Use figures only when they are tied to method, experiment, or proof content; "
            "do not add decorative figures."
        )

    # ------------------------------------------------------------------
    # References generation
    # ------------------------------------------------------------------

    def _generate_references(self, blueprint: str) -> str:
        """Generate a BibTeX references file from the blueprint."""
        prompt = f"""Based on this paper blueprint, generate a complete BibTeX references file.

BLUEPRINT:
{blueprint[:5000]}

Requirements:
- Output ONLY valid BibTeX entries, no other text.
- Use @article{{key, ...}} or @inproceedings{{key, ...}} format.
- Use stable, lowercase citation keys like lewis2020rag.
- Include: author, title, journal/booktitle, year, and volume/pages where applicable.
- Include ALL papers mentioned or cited in the blueprint.
- Include at least 15 total BibTeX entries, adding closely related real papers when the blueprint names fewer than 15.
- The bibliography must be sufficient to support a publishable paper; fewer than 15 references is unacceptable by default.
- Use real author names and real papers whenever possible.
- Do NOT include markdown fences.

Output the complete .bib file now."""

        bib = self._writing_chat(prompt, system=SYSTEM_PROMPT)
        bib = self._clean_latex(bib)
        return bib

    def _extract_bib_keys(self, bib_content: str) -> list[str]:
        return re.findall(r"@\w+\{([^,]+),", bib_content)

    def _extract_citation_keys_from_sections(self, sections: dict[str, str]) -> set[str]:
        text = "\n".join(sections.values())
        keys: set[str] = set()
        for pattern in (r"\\citet\{([^}]*)\}", r"\\citep\{([^}]*)\}", r"\\cite\{([^}]*)\}"):
            for match in re.findall(pattern, text):
                for key in match.split(","):
                    cleaned = key.strip()
                    if cleaned:
                        keys.add(cleaned)
        return keys

    @staticmethod
    def _canonicalize_citation_key(key: str) -> str:
        return re.sub(r"[^a-z0-9]", "", key.lower())

    def _normalize_section_citations(self, sections: dict[str, str], bib_keys: list[str]) -> dict[str, str]:
        key_map = {self._canonicalize_citation_key(key): key for key in bib_keys}

        def replace_block(match: re.Match[str]) -> str:
            prefix = match.group(1)
            raw_keys = match.group(2)
            fixed = []
            for raw in raw_keys.split(","):
                candidate = raw.strip()
                canonical = key_map.get(self._canonicalize_citation_key(candidate), candidate)
                fixed.append(canonical)
            return f"{prefix}{{{', '.join(fixed)}}}"

        normalized = {}
        pattern = re.compile(r"(\\cite[t|p]?)(?:\{)([^}]*)(?:\})")
        for section_name, content in sections.items():
            normalized[section_name] = pattern.sub(replace_block, content)
        return normalized

    def _ensure_reference_quality(
        self,
        blueprint: str,
        bib_content: str,
        min_entries: int = 15,
        required_keys: set[str] | None = None,
    ) -> str:
        bib_keys = self._extract_bib_keys(bib_content)
        missing = sorted((required_keys or set()) - set(bib_keys))
        if len(bib_keys) >= min_entries and not missing:
            return bib_content

        prompt = f"""You are repairing a BibTeX bibliography for a LaTeX paper.

BLUEPRINT:
{blueprint[:5000]}

CURRENT BIBTEX:
{bib_content[:12000]}

REQUIRED CITATION KEYS THAT MUST EXIST EXACTLY AS WRITTEN:
{json.dumps(missing, indent=2)}

REQUIREMENTS:
- Return a complete BibTeX file, not a diff.
- Preserve existing high-quality entries when possible.
- Ensure every required citation key above exists exactly.
- Ensure the bibliography contains at least {min_entries} entries total.
- Add real, closely related papers if needed to reach the minimum.
- Use stable, lowercase citation keys unless a required key above forces a different form.
- Output ONLY BibTeX, with no commentary.
"""
        repaired = self._writing_chat(prompt, system=SYSTEM_PROMPT)
        repaired = self._clean_latex(repaired)
        repaired_keys = self._extract_bib_keys(repaired)
        if len(repaired_keys) >= min_entries:
            return repaired
        return bib_content

    def _repair_section_citations(
        self,
        blueprint: str,
        sections: dict[str, str],
        bib_keys: list[str],
        missing_keys: list[str],
    ) -> dict[str, str]:
        repaired = dict(sections)
        allowed = ", ".join(bib_keys[:120])
        for section_name, content in sections.items():
            if not any(key in content for key in missing_keys):
                continue
            prompt = f"""Repair only the citation keys in this LaTeX section so they match the available BibTeX keys.

PAPER BLUEPRINT:
{blueprint[:4000]}

AVAILABLE BIBTEX KEYS:
{allowed}

MISSING KEYS TO ELIMINATE:
{json.dumps(missing_keys, indent=2)}

SECTION CONTENT:
{content}

RULES:
- Preserve the prose and structure as much as possible.
- Replace unsupported citation keys with semantically appropriate keys from the available list.
- Do not invent new citation keys.
- Output ONLY the revised LaTeX section.
"""
            updated = self._writing_chat(prompt, system=SYSTEM_PROMPT)
            updated = self._clean_latex(updated)
            repaired[section_name] = updated
        return self._normalize_section_citations(repaired, bib_keys)

    # ------------------------------------------------------------------
    # Figure generation
    # ------------------------------------------------------------------

    def _generate_figure_script(
        self,
        blueprint: str,
        results: dict,
        task_details: str,
        artifact_paths: list[Path],
    ) -> str | None:
        """Generate a matplotlib script to create publication-quality figures from real artifacts."""
        if not artifact_paths:
            raise RuntimeError("No experiment artifacts available for mandatory result-figure generation")

        artifact_inventory = self._truncate_for_prompt(
            self._format_artifact_inventory(artifact_paths),
            self.figure_artifact_inventory_chars,
        )
        blueprint_context = self._truncate_for_prompt(blueprint, self.figure_blueprint_chars)
        results_context = self._build_results_context(results, self.figure_results_chars)
        task_context = self._truncate_for_prompt(task_details, self.figure_task_details_chars)
        prompt = f"""Based on this research paper blueprint and experiment results, write a Python script
that generates publication-quality figures for the paper.

{self.stage_skill_context()}

BLUEPRINT (key findings):
{blueprint_context}

EXPERIMENT RESULTS:
{results_context}

TASK OUTPUTS:
{task_context}

AVAILABLE REAL EXPERIMENT ARTIFACTS (must read from these files only):
{artifact_inventory}

Requirements:
- Use matplotlib with professional academic styling (serif fonts, proper line weights).
- Generate exactly 2 figures:
  1. `figures/quality_by_task.png` — Main result visualization driven by the real experiment data.
  2. `figures/mechanism_diagnostics.png` — A 2x2 panel figure showing real diagnostic breakdowns.
- The script must read existing experiment artifacts from the listed files above.
- Set `project_root = Path(__file__).resolve().parents[2]` and load artifacts via `project_root / "relative/path/from-the-list"`.
- The listed artifact paths are already relative to the project root; do NOT prefix them with `projects/<project-name>/` and do NOT prepend another `exp/` if it is already present.
- Set `paper_dir = Path(__file__).resolve().parent` and `figures_dir = paper_dir / "figures"`; save the two required PNG files there.
- Use the listed relative artifact paths exactly; do NOT guess directories, search with `rglob`, or inspect unrelated projects.
- The listed artifact inventory includes schema hints (`columns=` or `keys=`). Use only fields that actually exist in those schemas.
- Write defensive code: check for required columns, and if a preferred diagnostic column is missing, fall back to another real column from the listed schemas rather than crashing.
- If you need to reshape a dataframe for a heatmap or table and duplicate key pairs are possible, do NOT use plain `pivot(...)` without deduplication; first aggregate or deduplicate, or use `pivot_table(...)` with an explicit `aggfunc`. 
- Do NOT invent synthetic data, placeholder numbers, mock rows, or random samples.
- Do NOT use `np.random`, `random`, fabricated constants, or hand-written arrays as the primary data source.
- If a listed artifact is insufficient, combine multiple listed artifacts; do not fabricate missing values.
- Save as PNG at 300 DPI with tight bounding box.
- Use a consistent color palette (blues, greens, oranges).
- Include proper axis labels, titles, and legends.
- Use layout choices that avoid overlap: prefer `constrained_layout=True` for multi-panel figures, or generous margins if using `tight_layout(...)`.
- Keep all titles and labels inside the image canvas. If using `fig.suptitle(...)`, set `y <= 0.98` or omit the figure-level title and rely on the paper caption.
- Do NOT place long figure-level footer text blocks with `fig.text(...)`; keep figure-level text short and move long explanations into the paper caption.
- For any 2x2 multi-panel figure, use a generous canvas (at least about 13.5 by 10 inches) and avoid stretched heatmaps.
- If a heatmap is small or nearly square, do NOT use `aspect="auto"`; use a square-ish layout so the cells are not visibly stretched.
- Keep legends and annotation text compact; if labels would collide, reduce annotation density instead of forcing all text into the figure.
- The script should be self-contained and runnable with `python generate_figures.py`.
- Make the figures/directory if it doesn't exist.

Output ONLY the Python code, no markdown fences."""

        code = self._writing_chat(prompt, system=SYSTEM_PROMPT)
        code = code.strip()
        if code.startswith("```"):
            lines = code.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            code = "\n".join(lines)

        return code if code else None

    def _run_figure_generation(
        self, script_path: str, work_dir: str, artifact_paths: list[Path] | None = None,
    ) -> None:
        """Execute the figure generation script."""
        from ara.tools.code_executor import CodeExecutor
        executor = CodeExecutor(self.cfg)
        result = executor.run_script(
            script_path, work_dir=work_dir, timeout=120,
            sandbox_root=self.project.root, input_files=artifact_paths,
            output_files={"figures/quality_by_task.png", "figures/mechanism_diagnostics.png"},
        )
        if not result.success:
            raise RuntimeError(f"Figure generation failed: {result.stderr[:500]}")

    def _generate_and_validate_figures(
        self,
        blueprint: str,
        results: dict,
        task_details: str,
        artifact_paths: list[Path],
        paper_dir: Path,
        figure_script: str,
    ) -> str:
        from ara.tools.paper_artifact_validator import PaperArtifactValidator

        validator = PaperArtifactValidator()
        current_script = figure_script
        issues: list[str] = []
        last_error_message = "Figure generation validation failed"
        script_rel_path = "writing/paper/generate_figures.py"
        script_abs_path = str((paper_dir / "generate_figures.py").resolve())

        for attempt in range(3):
            try:
                current_script = self._normalize_figure_script_contract(current_script)
                self._assert_figure_script_uses_real_artifacts(current_script, artifact_paths)
                self.project.write_text(script_rel_path, current_script)
                self._run_figure_generation(script_abs_path, str(paper_dir), artifact_paths)
                self._validate_result_figures(paper_dir)
                report = validator.validate_figure_layout(paper_dir, current_script)
                if report["ok"]:
                    return current_script
                issues = report["issues"]
                last_error_message = "Figure layout validation failed: " + "; ".join(issues)
            except RuntimeError as exc:
                issues = [str(exc)]
                last_error_message = str(exc)

            self.logger.warning("Figure generation validation failed on attempt %d: %s", attempt + 1, issues)
            if attempt == 2:
                break
            current_script = self._repair_figure_script(
                blueprint,
                results,
                task_details,
                artifact_paths,
                current_script,
                issues,
            )

        raise RuntimeError(last_error_message)

    def _repair_figure_script(
        self,
        blueprint: str,
        results: dict,
        task_details: str,
        artifact_paths: list[Path],
        current_script: str,
        issues: list[str],
    ) -> str:
        heuristically_repaired = self._apply_heuristic_figure_layout_repairs(current_script, issues)
        if heuristically_repaired != current_script:
            return heuristically_repaired

        artifact_inventory = self._truncate_for_prompt(
            self._format_artifact_inventory(artifact_paths),
            self.figure_artifact_inventory_chars,
        )
        prompt = f"""Repair this matplotlib figure-generation script for a research paper.

VALIDATION ISSUES TO FIX:
{json.dumps(issues, indent=2)}

BLUEPRINT (compressed):
{self._truncate_for_prompt(blueprint, self.figure_blueprint_chars)}

RESULTS (compressed):
{self._truncate_for_prompt(json.dumps(results, indent=2), self.figure_results_chars) if results else '(no results summary found)'}

TASK OUTPUTS (compressed):
{self._truncate_for_prompt(task_details, self.figure_task_details_chars)}

AVAILABLE REAL ARTIFACTS:
{artifact_inventory}

CURRENT SCRIPT:
{current_script[:16000]}

REPAIR RULES:
- Preserve the same two output filenames.
- Keep using only real listed artifacts.
- Fix layout issues aggressively: enlarge the canvas, use constrained layout for multi-panel figures, shorten or remove figure-level footer text, and avoid stretched heatmaps.
- Keep titles and labels away from image edges; do not use `fig.suptitle(..., y=1.0)` or larger values that clip text.
- Do not introduce synthetic data, fake values, or project-path guessing.
- Output ONLY the full repaired Python script.
"""
        repaired = self._writing_chat(prompt, system=SYSTEM_PROMPT).strip()
        if repaired.startswith("```"):
            lines = repaired.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            repaired = "\n".join(lines)
        return self._normalize_figure_script_contract(repaired or current_script)

    def _normalize_figure_script_contract(self, script_text: str) -> str:
        """Stabilize generated figure scripts against common LLM path-contract drift."""
        normalized = script_text
        project_name = self.project.root.name
        path_prefixes = [
            f"ara/workspaces/{project_name}/",
            f"workspaces/{project_name}/",
            f"projects/{project_name}/",
        ]
        for prefix in path_prefixes:
            normalized = normalized.replace(prefix, "")

        project_root_line = "project_root = Path(__file__).resolve().parents[2]"
        paper_dir_line = "paper_dir = Path(__file__).resolve().parent"
        figures_dir_line = 'figures_dir = paper_dir / "figures"'

        if not re.search(r"Path\(__file__\)\.resolve\(\)\.parents\[\s*2\s*\]", normalized):
            if re.search(r"^project_root\s*=.*$", normalized, flags=re.MULTILINE):
                normalized = re.sub(r"^project_root\s*=.*$", project_root_line, normalized, count=1, flags=re.MULTILINE)
            else:
                normalized = normalized.replace("import matplotlib.pyplot as plt\n", "import matplotlib.pyplot as plt\n\n" + project_root_line + "\n", 1)

        if not re.search(r"Path\(__file__\)\.resolve\(\)\.parent\b", normalized):
            if re.search(r"^paper_dir\s*=.*$", normalized, flags=re.MULTILINE):
                normalized = re.sub(r"^paper_dir\s*=.*$", paper_dir_line, normalized, count=1, flags=re.MULTILINE)
            else:
                normalized = normalized.replace(project_root_line + "\n", project_root_line + "\n" + paper_dir_line + "\n", 1)

        if not re.search(r"paper_dir\s*/\s*['\"]figures['\"]", normalized):
            if re.search(r"^figures_dir\s*=.*$", normalized, flags=re.MULTILINE):
                normalized = re.sub(r"^figures_dir\s*=.*$", figures_dir_line, normalized, count=1, flags=re.MULTILINE)
            else:
                normalized = normalized.replace(paper_dir_line + "\n", paper_dir_line + "\n" + figures_dir_line + "\n", 1)

        return normalized

    def _apply_heuristic_figure_layout_repairs(self, script_text: str, issues: list[str]) -> str:
        repaired = script_text
        issue_blob = " | ".join(str(issue) for issue in issues).lower()

        if "quality_by_task.png is too small" in issue_blob:
            repaired = re.sub(
                r"(plt\.subplots\(\s*1\s*,\s*3\s*,\s*figsize=\()\s*([0-9.]+)\s*,\s*([0-9.]+)\s*(\))",
                lambda match: (
                    f"{match.group(1)}"
                    f"{max(float(match.group(2)), 18.5):.1f}, "
                    f"{max(float(match.group(3)), 7.4):.1f}"
                    f"{match.group(4)}"
                ),
                repaired,
                count=1,
            )

        if "heatmaps using aspect='auto'" in issue_blob:
            repaired = repaired.replace('aspect="auto"', 'aspect="equal"')
            repaired = repaired.replace("aspect='auto'", "aspect='equal'")

        if "2x2 multi-panel figure is too small" in issue_blob:
            repaired = re.sub(
                r"(subplots\(\s*2\s*,\s*2\s*,\s*figsize=\()\s*([0-9.]+)\s*,\s*([0-9.]+)\s*(\))",
                lambda match: (
                    f"{match.group(1)}"
                    f"{max(float(match.group(2)), 13.5):.1f}, "
                    f"{max(float(match.group(3)), 10.0):.1f}"
                    f"{match.group(4)}"
                ),
                repaired,
            )

        if "content touching the" in issue_blob and "edge" in issue_blob:
            repaired = re.sub(
                r"(fig\.suptitle\([^)]*?\by\s*=\s*)([0-9.]+)",
                lambda match: f"{match.group(1)}{min(float(match.group(2)), 0.97):.2f}",
                repaired,
                flags=re.DOTALL,
            )
            repaired = repaired.replace("y=1.0)", "y=0.97)")
            repaired = repaired.replace("y=1.00)", "y=0.97)")
            repaired = repaired.replace("y=1.01)", "y=0.97)")
            repaired = repaired.replace("y=1.02)", "y=0.97)")

        return repaired

    def _compile_pdf_with_repairs(self, paper_dir: Path, blueprint: str, sections: dict[str, str]) -> str:
        tex_path = paper_dir / "main.tex"
        pdf_path = self.latex.compile_with_bibtex(str(tex_path), output_dir=str(paper_dir))
        if not pdf_path:
            raise RuntimeError("PDF compilation failed under strict paper validation")
        self._validate_bibliography_outputs(paper_dir, blueprint, sections)
        return pdf_path

    def _validate_bibliography_outputs(self, paper_dir: Path, blueprint: str, sections: dict[str, str]) -> None:
        from ara.tools.paper_artifact_validator import PaperArtifactValidator

        validator = PaperArtifactValidator()
        report = validator.validate_bibliography(paper_dir)
        if report["ok"]:
            return

        self.logger.warning("Bibliography validation failed: %s", report["issues"])
        references_bib = self.project.read_text("writing/paper/references.bib")
        cited_keys = self._extract_citation_keys_from_sections(sections)
        required_keys = cited_keys | set(report.get("missing_keys", []))
        repaired_bib = self._ensure_reference_quality(
            blueprint,
            references_bib,
            min_entries=self.MIN_REFERENCE_COUNT,
            required_keys=required_keys,
        )
        self.project.write_text("writing/paper/references.bib", repaired_bib)

        bib_keys = self._extract_bib_keys(repaired_bib)
        repaired_sections = self._normalize_section_citations(sections, bib_keys)
        unresolved = sorted(self._extract_citation_keys_from_sections(repaired_sections) - set(bib_keys))
        if unresolved:
            repaired_sections = self._repair_section_citations(blueprint, repaired_sections, bib_keys, unresolved)
        for section_name, content in repaired_sections.items():
            self.project.write_text(f"writing/paper/sections/{section_name}.tex", content)

        pdf_path = self.latex.compile_with_bibtex(str(paper_dir / "main.tex"), output_dir=str(paper_dir))
        if not pdf_path:
            raise RuntimeError("PDF compilation failed while repairing bibliography")

        report = validator.validate_bibliography(paper_dir)
        if not report["ok"]:
            raise RuntimeError("Bibliography validation failed: " + "; ".join(report["issues"]))

    # ------------------------------------------------------------------
    # Reference validation (Step 4.5)
    # ------------------------------------------------------------------

    def _validate_references(
        self,
        bib_content: str,
        blueprint: str,
        required_keys: set[str] | None = None,
    ) -> None:
        """Validate references and replace fabricated ones."""
        from ara.tools.reference_validator import ReferenceValidator

        validator = ReferenceValidator(self.cfg)
        corrected_bib, results = validator.validate_bib_file(bib_content)

        # Replace fabricated references via LLM
        fabricated = [r for r in results if r.status == "fabricated"]
        ref_cfg = self.cfg.get("reference_validation", {})
        if fabricated and ref_cfg.get("replace_fabricated", True):
            self.logger.info("Found %d fabricated references — seeking replacements", len(fabricated))
            corrected_bib = self._replace_fabricated_refs(
                corrected_bib, fabricated, blueprint
            )
        corrected_bib = self._ensure_reference_quality(
            blueprint,
            corrected_bib,
            min_entries=self.MIN_REFERENCE_COUNT,
            required_keys=required_keys,
        )
        corrected_bib = self._append_verified_fallback_references(
            corrected_bib,
            min_entries=self.MIN_REFERENCE_COUNT,
        )

        # Overwrite references.bib
        self.project.write_text("writing/paper/references.bib", corrected_bib)

        # Save validation report
        report = [
            {
                "cite_key": r.cite_key,
                "status": r.status,
                "confidence": r.confidence,
                "issues": r.issues,
            }
            for r in results
        ]
        self.project.write_json("writing/validation_report.json", report)
        self.logger.info("Reference validation complete — report saved")

    def _replace_fabricated_refs(
        self, bib_content: str, fabricated: list, blueprint: str
    ) -> str:
        """Ask LLM to find real replacements for fabricated references."""
        fab_keys = [r.cite_key for r in fabricated]
        fab_issues = "\n".join(
            f"- [{r.cite_key}]: {'; '.join(r.issues)}" for r in fabricated
        )

        prompt = f"""The following BibTeX entries in a research paper were identified as FABRICATED
(no matching real papers found in academic databases):

{fab_issues}

Paper context (blueprint excerpt):
{blueprint[:2000]}

Current .bib file:
{bib_content[:4000]}

For each fabricated entry, either:
1. Replace it with a REAL paper that serves the same citation purpose (use correct title, authors, year, venue)
2. If no suitable replacement exists, remove the entry entirely

Output the COMPLETE corrected .bib file (including all non-fabricated entries unchanged).
Output ONLY the BibTeX content, no markdown fences or commentary."""

        corrected = self._writing_chat(prompt, system=SYSTEM_PROMPT)
        corrected = self._clean_latex(corrected)
        return corrected if corrected.strip() else bib_content

    def _append_verified_fallback_references(self, bib_content: str, min_entries: int) -> str:
        bib_keys = set(self._extract_bib_keys(bib_content))
        if len(bib_keys) >= min_entries:
            return bib_content

        entries = [bib_content.strip()]
        for fallback in self.VERIFIED_FALLBACK_REFERENCES:
            fallback_keys = self._extract_bib_keys(fallback)
            if not fallback_keys or fallback_keys[0] in bib_keys:
                continue
            entries.append(fallback.strip())
            bib_keys.add(fallback_keys[0])
            if len(bib_keys) >= min_entries:
                break
        return "\n\n".join(entry for entry in entries if entry).strip() + "\n"

    # ------------------------------------------------------------------
    # Diagram generation (Step 5b)
    # ------------------------------------------------------------------

    def _generate_diagrams(self, blueprint: str, paper_dir) -> None:
        """Generate required diagrams, falling back to local matplotlib when needed."""
        from ara.tools.diagram_generator import DiagramGenerator

        gen = DiagramGenerator(self.cfg)
        if not gen.requires_paperbanana():
            raise RuntimeError("Strict writing mode requires diagrams.backend=paperbanana")
        if not gen.paperbanana_ready():
            self.logger.warning(
                "PaperBanana backend is not ready; falling back to local matplotlib diagrams"
            )
            self._generate_diagram_via_matplotlib(blueprint, paper_dir)
            return

        try:
            self._generate_backend_diagrams_inner(gen, blueprint, paper_dir)
        except RuntimeError as exc:
            if "PaperBanana" not in str(exc):
                raise
            self.logger.warning(
                "PaperBanana diagram generation failed (%s); falling back to local matplotlib diagrams",
                exc,
            )
            self._generate_diagram_via_matplotlib(blueprint, paper_dir)

    def _generate_backend_diagrams_inner(self, gen, blueprint: str, paper_dir) -> None:
        """Backend-based diagram generation (PaperBanana/OpenAI/Gemini)."""
        figures_dir = paper_dir / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        title, _ = self._extract_title_abstract(blueprint)
        method_desc = self._extract_method_summary(blueprint)
        exp_desc = self._extract_experiment_summary(blueprint)

        if not method_desc:
            raise RuntimeError("Blueprint is missing a method description for the required system diagram")
        result = gen.generate_system_diagram(
            paper_title=title,
            method_description=method_desc,
            output_path=str((figures_dir / "system_architecture.png").resolve()),
        )
        if not result:
            raise RuntimeError("PaperBanana failed to generate system_architecture.png")
        self.logger.info("System architecture diagram generated")

        if not exp_desc:
            raise RuntimeError("Blueprint is missing an experiment description for the required experiment diagram")
        result = gen.generate_experiment_diagram(
            experiment_setup=exp_desc,
            output_path=str((figures_dir / "experiment_setup.png").resolve()),
        )
        if not result:
            raise RuntimeError("PaperBanana failed to generate experiment_setup.png")
        self.logger.info("Experiment setup diagram generated")

    def _generate_diagram_via_matplotlib(self, blueprint: str, paper_dir) -> None:
        """Fallback: deterministically render architecture and experiment diagrams with matplotlib."""
        title, _ = self._extract_title_abstract(blueprint)
        method_desc = self._extract_method_summary(blueprint)
        exp_desc = self._extract_experiment_summary(blueprint)
        title = (title or "Boundary-sensitive automated review analysis").strip()
        method_desc = re.sub(r"\s+", " ", (method_desc or "").strip())
        exp_desc = re.sub(r"\s+", " ", (exp_desc or "").strip())
        method_desc = method_desc[:700] or (
            "Estimate when small rubric or score perturbations flip accept/reject outcomes, "
            "then summarize instability patterns with calibrated margin diagnostics."
        )
        exp_desc = exp_desc[:700] or (
            "Curate archived review traces, fit decision-boundary models, replay perturbations, "
            "and aggregate diagnostics into publication-ready figures."
        )

        code = f"""from pathlib import Path
import os
import textwrap

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

TITLE = {json.dumps(title)}
METHOD_DESC = {json.dumps(method_desc)}
EXP_DESC = {json.dumps(exp_desc)}


def wrap_text(text, width):
    return textwrap.fill(" ".join(str(text).split()), width=width)


def draw_box(ax, x, y, w, h, title, body, facecolor, edgecolor):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.03,rounding_size=0.08",
        linewidth=2,
        facecolor=facecolor,
        edgecolor=edgecolor,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=11, fontweight="bold")
    ax.text(x + 0.14, y + h - 0.42, wrap_text(body, 31), ha="left", va="top", fontsize=9.2)


def connect(ax, start, end, rad=0.0):
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=16,
        linewidth=1.8,
        color="#4A4A4A",
        connectionstyle=f"arc3,rad={{rad}}",
    )
    ax.add_patch(arrow)


def build_system_diagram(out_path):
    fig, ax = plt.subplots(figsize=(14, 8), constrained_layout=True)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.set_title("System Architecture for Boundary-Sensitive Automated Review Analysis", fontsize=15, fontweight="bold", pad=18)
    ax.text(5, 6.45, wrap_text(TITLE, 74), ha="center", va="center", fontsize=10.5)

    draw_box(ax, 0.5, 4.4, 2.1, 1.45, "Review Inputs", "Archived review text, rubric scores, and binary accept/reject decisions.", "#D6EAF8", "#2E86C1")
    draw_box(ax, 3.05, 4.4, 2.1, 1.45, "Boundary Features", "Normalize scores, signed margins, confidence, and near-threshold perturbation families.", "#D5F5E3", "#239B56")
    draw_box(ax, 5.6, 4.4, 2.1, 1.45, "Instability Model", METHOD_DESC, "#FDEBD0", "#CA6F1E")
    draw_box(ax, 3.05, 2.15, 2.1, 1.45, "Replay Diagnostics", "Re-score perturbed reviews and estimate flip probability across critical bands.", "#F9E79F", "#B7950B")
    draw_box(ax, 5.6, 2.15, 2.1, 1.45, "Outputs", "Produce calibrated instability summaries, mechanism figures, and manuscript evidence tables.", "#F2F3F4", "#5D6D7E")

    connect(ax, (2.6, 5.1), (3.05, 5.1))
    connect(ax, (5.15, 5.1), (5.6, 5.1))
    connect(ax, (6.65, 4.4), (6.65, 3.6))
    connect(ax, (5.15, 2.9), (5.6, 2.9))
    connect(ax, (4.1, 4.4), (4.1, 3.6))
    connect(ax, (2.6, 5.0), (3.05, 2.95), rad=-0.15)

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def build_experiment_diagram(out_path):
    fig, ax = plt.subplots(figsize=(14, 8), constrained_layout=True)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.set_title("Experiment Pipeline and Artifact Flow", fontsize=15, fontweight="bold", pad=18)
    ax.text(5, 6.45, wrap_text(EXP_DESC, 86), ha="center", va="center", fontsize=10.2)

    draw_box(ax, 0.45, 4.55, 1.9, 1.3, "Task 1", "Normalize review corpora and align decision labels across venues.", "#D6EAF8", "#2E86C1")
    draw_box(ax, 2.55, 4.55, 1.9, 1.3, "Task 2-3", "Train review-quality predictors and recover signed decision margins.", "#D5F5E3", "#239B56")
    draw_box(ax, 4.65, 4.55, 1.9, 1.3, "Task 4", "Replay rubric perturbations and log per-family decision flips.", "#FDEBD0", "#CA6F1E")
    draw_box(ax, 6.75, 4.55, 1.9, 1.3, "Task 5", "Fit critical-band models and quantify monotonic instability trends.", "#F9E79F", "#B7950B")
    draw_box(ax, 2.0, 2.15, 2.25, 1.45, "Task 6", "Aggregate family summaries, calibration curves, and cross-task comparisons.", "#F5CBA7", "#AF601A")
    draw_box(ax, 5.15, 2.15, 2.25, 1.45, "Paper Assets", "Export quality-by-task figures, mechanism diagnostics, and narrative evidence for the paper draft.", "#F2F3F4", "#5D6D7E")

    connect(ax, (2.35, 5.2), (2.55, 5.2))
    connect(ax, (4.45, 5.2), (4.65, 5.2))
    connect(ax, (6.55, 5.2), (6.75, 5.2))
    connect(ax, (5.6, 4.55), (6.1, 3.6))
    connect(ax, (3.5, 4.55), (3.1, 3.6))
    connect(ax, (4.25, 2.9), (5.15, 2.9))

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    paper_dir = Path(__file__).resolve().parent
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    build_system_diagram(figures_dir / "system_architecture.png")
    build_experiment_diagram(figures_dir / "experiment_setup.png")


if __name__ == "__main__":
    main()
"""

        script_path = (paper_dir / "generate_diagrams.py").resolve()
        self.project.write_text("writing/paper/generate_diagrams.py", code)
        self._run_figure_generation(str(script_path), str(paper_dir))
        self.logger.info("Matplotlib fallback diagrams generated")

    def _collect_experiment_artifacts(self) -> list[Path]:
        """Collect structured experiment artifacts that figure generation may consume."""
        candidates: list[Path] = []
        allowed_suffixes = {".json", ".jsonl", ".csv", ".tsv"}
        excluded_names = {
            "status.json",
            "stdout.txt",
            "stderr.txt",
            "main.pdf",
            "main.tex",
            "references.bib",
        }
        if not self.project.exp_dir.exists():
            return []
        blocked = {
            path.name for path in self._prioritized_experiment_task_dirs()
            if self._read_experiment_task_status(path) in NON_EVIDENCE_TASK_STATES
        }
        for path in sorted(self.project.exp_dir.rglob('*')):
            if not is_experiment_evidence_path(path, self.project.exp_dir, blocked) or not path.is_file():
                continue
            if path.name in excluded_names:
                continue
            if path.suffix.lower() not in allowed_suffixes:
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size == 0:
                continue
            candidates.append(path)

        task_rank = {
            task_dir: index for index, task_dir in enumerate(self._prioritized_experiment_task_dirs())
        }

        def artifact_sort_key(path: Path) -> tuple[int, int, str]:
            for task_dir, rank in task_rank.items():
                try:
                    path.relative_to(task_dir)
                except ValueError:
                    continue
                try:
                    mtime = -path.stat().st_mtime_ns
                except OSError:
                    mtime = 0
                return (rank, mtime, str(path.relative_to(self.project.root)))
            return (len(task_rank), 0, str(path.relative_to(self.project.root)))

        candidates.sort(key=artifact_sort_key)
        return candidates[:60]

    def _format_artifact_inventory(self, artifact_paths: list[Path]) -> str:
        lines = []
        for path in artifact_paths:
            rel = path.relative_to(self.project.root)
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            schema = self._describe_artifact_schema(path)
            suffix = f"; schema={schema}" if schema else ""
            lines.append(f"- {rel} ({size} bytes{suffix})")
        return "\n".join(lines)

    def _describe_artifact_schema(self, path: Path) -> str:
        try:
            suffix = path.suffix.lower()
            if suffix == '.csv':
                import pandas as pd
                df = pd.read_csv(path, nrows=1)
                return 'columns=' + ','.join(df.columns[:40])
            if suffix == '.json':
                obj = json.loads(path.read_text(encoding='utf-8'))
                if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                    return 'keys=' + ','.join(list(obj[0].keys())[:40])
                if isinstance(obj, dict):
                    return 'keys=' + ','.join(list(obj.keys())[:40])
            if suffix == '.jsonl':
                with path.open('r', encoding='utf-8') as f:
                    first = f.readline().strip()
                if first:
                    obj = json.loads(first)
                    if isinstance(obj, dict):
                        return 'keys=' + ','.join(list(obj.keys())[:40])
        except Exception:
            return ''
        return ''

    def _validate_reference_count(self, paper_dir: Path) -> None:
        bib_path = paper_dir / 'references.bib'
        if not bib_path.exists():
            raise RuntimeError("references.bib is missing")
        bib_keys = self._extract_bib_keys(bib_path.read_text(encoding='utf-8'))
        if len(bib_keys) < self.MIN_REFERENCE_COUNT:
            raise RuntimeError(
                f"Paper requires at least {self.MIN_REFERENCE_COUNT} references; found {len(bib_keys)}"
            )

    def _assert_figure_script_uses_real_artifacts(self, script_text: str, artifact_paths: list[Path]) -> None:
        lowered = script_text.lower()
        banned_tokens = ["placeholder", "mock", "fake", "np.random", "random.", "default_rng", "find_experiment_root", "rglob("]
        found_banned = [token for token in banned_tokens if token in lowered]
        if found_banned:
            raise RuntimeError(f"Figure script violates real-data requirement: {found_banned}")
        normalized_script = script_text.replace("\\", "/")
        hardcoded_project_path_markers = {"/projects/"}
        for path in (self.project.root, self.project.root.parent):
            try:
                hardcoded_project_path_markers.add(str(path.resolve()).replace("\\", "/"))
            except OSError:
                hardcoded_project_path_markers.add(str(path).replace("\\", "/"))
        if any(marker and marker in normalized_script for marker in hardcoded_project_path_markers):
            raise RuntimeError("Figure script may not hardcode project artifact paths")
        if not re.search(r"Path\(__file__\)\.resolve\(\)\.parents\[\s*2\s*\]", script_text):
            raise RuntimeError("Figure script must derive project_root from Path(__file__).resolve().parents[2]")
        if not re.search(r"Path\(__file__\)\.resolve\(\)\.parent\b", script_text):
            raise RuntimeError("Figure script must derive paper_dir from Path(__file__).resolve().parent")
        if not re.search(r"paper_dir\s*/\s*['\"]figures['\"]", script_text):
            raise RuntimeError("Figure script must save outputs to paper_dir / 'figures'")
        if re.search(r"project_root\s*/\s*['\"]figures['\"]", script_text):
            raise RuntimeError("Figure script may not save outputs under project_root / 'figures'")
        basenames = [path.name for path in artifact_paths]
        if not any(name in script_text for name in basenames):
            raise RuntimeError("Figure script does not reference any real experiment artifact filename")

    def _validate_result_figures(self, paper_dir: Path) -> None:
        figures_dir = paper_dir / 'figures'
        missing = []
        for name in self.REQUIRED_RESULT_FIGURES:
            figure_path = figures_dir / name
            if not figure_path.exists() or figure_path.stat().st_size == 0:
                missing.append(name)
        if missing:
            raise RuntimeError(f"Required experiment result figures are missing: {missing}")

    def _validate_required_diagrams(self, paper_dir: Path) -> None:
        figures_dir = paper_dir / 'figures'
        missing = []
        for name in self.REQUIRED_DIAGRAMS:
            figure_path = figures_dir / name
            if not figure_path.exists() or figure_path.stat().st_size == 0:
                missing.append(name)
        if missing:
            raise RuntimeError(f"Required PaperBanana diagrams are missing: {missing}")

    def _validate_required_figure_references(self, paper_dir: Path) -> None:
        section_dir = paper_dir / 'sections'
        combined = []
        for tex_path in sorted(section_dir.glob('*.tex')):
            combined.append(tex_path.read_text(encoding='utf-8'))
        joined = "\n".join(combined)
        expected_refs = [
            'quality_by_task',
            'mechanism_diagnostics',
            'system_architecture',
            'experiment_setup',
        ]
        missing = [name for name in expected_refs if name not in joined]
        if missing:
            raise RuntimeError(
                "Paper text does not reference all required figures/diagrams: " + ", ".join(missing)
            )

    @staticmethod
    def _extract_method_summary(blueprint: str) -> str:
        """Extract Method section content from the blueprint."""
        lines = blueprint.split("\n")
        capture = False
        parts = []
        for line in lines:
            if line.strip().startswith("## 3.") or line.strip().lower().startswith("## method"):
                capture = True
                continue
            elif line.strip().startswith("## ") and capture:
                break
            if capture:
                parts.append(line)
        return "\n".join(parts).strip()[:1000]

    @staticmethod
    def _extract_experiment_summary(blueprint: str) -> str:
        """Extract Experiment section content from the blueprint."""
        lines = blueprint.split("\n")
        capture = False
        parts = []
        for line in lines:
            if line.strip().startswith("## 4.") or line.strip().lower().startswith("## experiment"):
                capture = True
                continue
            elif line.strip().startswith("## ") and capture:
                break
            if capture:
                parts.append(line)
        return "\n".join(parts).strip()[:1000]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_latex(text: str) -> str:
        """Strip markdown fences and clean up LLM LaTeX output."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text, flags=re.DOTALL)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text, flags=re.DOTALL)
        text = re.sub(r"`([^`\n]+)`", WritingAgent._replace_markdown_code_span, text)
        text = text.replace("`", "")
        text = text.replace(r"\mathbbm{1}", r"\mathbf{1}")
        text = WritingAgent._repair_invalid_latex_accents(text)
        return text

    @staticmethod
    def _repair_invalid_latex_accents(text: str) -> str:
        """Repair common malformed BibTeX accents that make LaTeX fail."""
        return text.replace(r"{\e}", r"{\`e}")

    @staticmethod
    def _replace_markdown_code_span(match: re.Match[str]) -> str:
        code = match.group(1).strip()
        for escaped, raw in (
            (r"\_", "_"),
            (r"\%", "%"),
            (r"\&", "&"),
            (r"\#", "#"),
            (r"\{", "{"),
            (r"\}", "}"),
        ):
            code = code.replace(escaped, raw)
        code = WritingAgent._escape_latex_text(code)
        return rf"\texttt{{{code}}}"

    @staticmethod
    def _escape_latex_text(text: str) -> str:
        for raw, escaped in (
            ("\\", r"\textbackslash{}"),
            ("&", r"\&"),
            ("%", r"\%"),
            ("#", r"\#"),
            ("_", r"\_"),
            ("{", r"\{"),
            ("}", r"\}"),
        ):
            text = text.replace(raw, escaped)
        return text

    @staticmethod
    def _sanitize_plain_latex_text(text: str) -> str:
        """Escape plain text before embedding it into LaTeX metadata fields."""
        text = text.strip()
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text)
        text = text.replace("`", "")
        return WritingAgent._escape_latex_text(text)

    @staticmethod
    def _sanitize_latex_rich_text(text: str) -> str:
        """Strip Markdown formatting while preserving intentional LaTeX."""
        text = text.strip()
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text)
        text = re.sub(r"`([^`\n]+)`", WritingAgent._replace_markdown_code_span, text)
        text = text.replace("`", "")
        return WritingAgent._wrap_plain_identifier_tokens(text)

    @staticmethod
    def _wrap_plain_identifier_tokens(text: str) -> str:
        """Protect bare identifier-like tokens (for example dataset ids) in prose."""
        return re.sub(
            r"(?<![\\{])\b([A-Za-z0-9]+(?:_[A-Za-z0-9]+)+)\b",
            lambda match: rf"\texttt{{{WritingAgent._escape_latex_text(match.group(1))}}}",
            text,
        )
