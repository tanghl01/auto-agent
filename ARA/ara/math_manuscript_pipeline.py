"""Deterministic formal-math manuscript generation for AMRA result bundles."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.drafting.context import ClaimBackedDraftingContext, build_claim_backed_drafting_context
from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.tools.chinese_companion import build_formal_chinese_companion
from ara.tools.paper_artifact_validator import PaperArtifactValidator
from ara.tools.topvenue_review import TopVenueReviewSimulator


MATH_MANUSCRIPT_PIPELINE_SCHEMA_VERSION = "ara.math_manuscript_pipeline.v1"
MATH_MANUSCRIPT_WORKSPACE_SCHEMA_VERSION = "ara.math_manuscript_workspace.v1"


REFERENCES = r"""
@book{diestel2017graph,
  author = {Reinhard Diestel},
  title = {Graph Theory},
  edition = {5},
  publisher = {Springer},
  year = {2017}
}

@book{bondy2008graph,
  author = {J. A. Bondy and U. S. R. Murty},
  title = {Graph Theory},
  publisher = {Springer},
  year = {2008}
}

@book{haynes1998domination,
  author = {Teresa W. Haynes and Stephen T. Hedetniemi and Peter J. Slater},
  title = {Fundamentals of Domination in Graphs},
  publisher = {Marcel Dekker},
  year = {1998}
}

@book{henning2013total,
  author = {Michael A. Henning and Anders Yeo},
  title = {Total Domination in Graphs},
  publisher = {Springer},
  year = {2013}
}

@inproceedings{deMoura2021lean,
  author = {Leonardo de Moura and Sebastian Ullrich},
  title = {The Lean 4 Theorem Prover and Programming Language},
  booktitle = {Automated Deduction -- CADE 28},
  pages = {625--635},
  publisher = {Springer},
  year = {2021}
}

@misc{mathlib2020,
  author = {{The mathlib Community}},
  title = {The Lean Mathematical Library},
  year = {2020},
  eprint = {1910.09336},
  archivePrefix = {arXiv},
  primaryClass = {cs.LO}
}
""".strip() + "\n"


WOWII19_REFERENCES = REFERENCES + r"""

@misc{delavinaWOWII,
  author = {Ermelinda DeLaVina},
  title = {Written on the Wall II},
  howpublished = {\url{http://cms.dt.uh.edu/faculty/delavinae/research/wowII/}},
  note = {Accessed 2026-06-08}
}

@misc{delavinaWOWIIOpen,
  author = {Ermelinda DeLaVina},
  title = {Written on the Wall II: Open Conjectures},
  howpublished = {\url{http://cms.dt.uh.edu/faculty/delavinae/research/wowII/open.html}},
  note = {Accessed 2026-06-08}
}

@misc{delavinaWOWIIResolved,
  author = {Ermelinda DeLaVina},
  title = {Written on the Wall II: Resolved Conjectures},
  howpublished = {\url{http://cms.dt.uh.edu/faculty/delavinae/research/wowII/resolved.htm}},
  note = {Accessed 2026-06-08}
}

@misc{delavinaHistory,
  author = {Ermelinda DeLaVina},
  title = {Some History of the Development of Written on the Wall},
  howpublished = {\url{https://www.uhd.edu/documents/academics/sciences/history.pdf}},
  note = {Accessed 2026-06-08}
}
""".strip() + "\n"


A357513_REFERENCES = REFERENCES + r"""

@misc{oeisA357513,
  author = {{OEIS Foundation Inc.}},
  title = {A357513: Numerators of an Apery-type binomial sum},
  year = {2026},
  howpublished = {\url{https://oeis.org/A357513}},
  note = {Accessed 2026-06-10}
}

@misc{formalConjecturesA357513,
  author = {{Google DeepMind Formal Conjectures Authors}},
  title = {FormalConjectures/OEIS/357513.lean},
  year = {2026},
  howpublished = {\url{https://github.com/google-deepmind/formal-conjectures/blob/879bf00811ed2e504511fe6f78b59605fddcfa31/FormalConjectures/OEIS/357513.lean}},
  note = {Accessed 2026-06-10}
}

@article{straub2014multivariate,
  author = {Armin Straub},
  title = {Multivariate Apery numbers and supercongruences of rational functions},
  journal = {Algebra \& Number Theory},
  volume = {8},
  number = {8},
  pages = {1985--2008},
  year = {2014},
  eprint = {1401.0854},
  archivePrefix = {arXiv},
  primaryClass = {math.NT}
}
""".strip() + "\n"


ERDOS866_REFERENCES = r"""

@inproceedings{deMoura2021lean,
  author = {Leonardo de Moura and Sebastian Ullrich},
  title = {The Lean 4 Theorem Prover and Programming Language},
  booktitle = {Automated Deduction -- CADE 28},
  pages = {625--635},
  publisher = {Springer},
  year = {2021}
}

@misc{mathlib2020,
  author = {{The mathlib Community}},
  title = {The Lean Mathematical Library},
  year = {2020},
  eprint = {1910.09336},
  archivePrefix = {arXiv},
  primaryClass = {cs.LO}
}

@article{choiErdosSzemeredi1975,
  author = {S. L. G. Choi and Paul Erd\H{o}s and Endre Szemer\'edi},
  title = {Some additive and multiplicative problems in number theory},
  journal = {Acta Arithmetica},
  volume = {27},
  number = {1},
  pages = {37--50},
  year = {1975},
  url = {https://eudml.org/doc/205351}
}

@misc{vanDoorn2026,
  author = {Wouter van Doorn},
  title = {The cardinality of a set containing the pairwise sums of a fixed number of integers},
  year = {2026},
  eprint = {2605.00040},
  archivePrefix = {arXiv},
  primaryClass = {math.NT},
  doi = {10.48550/arXiv.2605.00040}
}

@misc{bloomErdos866,
  author = {Thomas F. Bloom},
  title = {{Erd{\H{o}}s} Problem \#866},
  year = {2026},
  howpublished = {\url{https://www.erdosproblems.com/866}},
  note = {Accessed 2026-07-19}
}

@article{green2005cayley,
  author = {Ben Green},
  title = {Counting sets with small sumset, and the clique number of random Cayley graphs},
  journal = {Combinatorica},
  volume = {25},
  number = {3},
  pages = {307--326},
  year = {2005},
  doi = {10.1007/s00493-005-0018-2}
}

@article{bishnoiIhringerPepe2020,
  author = {Anurag Bishnoi and Ferdinand Ihringer and Valentina Pepe},
  title = {A Construction for Clique-Free Pseudorandom Graphs},
  journal = {Combinatorica},
  volume = {40},
  number = {3},
  pages = {307--314},
  year = {2020},
  doi = {10.1007/s00493-020-4226-6}
}

@article{chevalley1935,
  author = {Claude Chevalley},
  title = {D\'emonstration d'une hypoth\`ese de M. Artin},
  journal = {Abhandlungen aus dem Mathematischen Seminar der Universit\"at Hamburg},
  volume = {11},
  pages = {73--75},
  year = {1935}
}

@article{warning1935,
  author = {Ewald Warning},
  title = {Bemerkung zur vorstehenden Arbeit von Herrn Chevalley},
  journal = {Abhandlungen aus dem Mathematischen Seminar der Universit\"at Hamburg},
  volume = {11},
  pages = {76--83},
  year = {1935}
}
""".strip() + "\n"


MATH_COMMANDS = r"""
\newcommand{\N}{\operatorname{N}}
\newcommand{\td}{\operatorname{td}}
\newcommand{\MinTD}{\operatorname{MinTD}}
\newcommand{\ind}{\operatorname{ind}}
\newcommand{\dist}{\operatorname{dist}}
\newcommand{\diam}{\operatorname{diam}}
\newcommand{\ecc}{\operatorname{ecc}}
\newcommand{\pend}{\operatorname{pend}}
\newcommand{\supp}{\operatorname{supp}}
""".strip() + "\n"


MAIN_TEMPLATE = r"""\documentclass[11pt]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{amsmath,amssymb,amsthm,mathtools}
\usepackage[margin=1.12in]{geometry}
\usepackage{booktabs}
\usepackage[numbers]{natbib}
\usepackage{xurl}
\usepackage[colorlinks=true,linkcolor=blue,citecolor=blue,urlcolor=blue]{hyperref}
\usepackage[nameinlink,capitalize,noabbrev]{cleveref}
\usepackage{microtype}
\input{math_commands.tex}

\newtheorem{theorem}{Theorem}
\newtheorem{lemma}{Lemma}
\newtheorem{proposition}{Proposition}
\newtheorem{corollary}{Corollary}
\theoremstyle{definition}
\newtheorem{definition}{Definition}
\newtheorem{remark}{Remark}

\title{<<TITLE>>}
\author{Anonymous author(s)}
\date{}

\begin{document}
\maketitle

\begin{abstract}
<<ABSTRACT>>
\end{abstract}

<<SECTION_INPUTS>>

\bibliographystyle{plainnat}
\bibliography{references}
\end{document}
"""


@dataclass(frozen=True)
class MathManuscriptSpec:
    title: str
    abstract: str
    sections: dict[str, str]
    section_order: list[str]
    chinese_translations: dict[str, str]
    status_note: str = "Lean-verified theorem"
    venue: str = "mathematics journal pre-submission"
    references: str = REFERENCES
    math_commands: str = MATH_COMMANDS


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def build_math_manuscript_from_result_bundle(
    result_bundle: str | Path,
    *,
    project_root: str | Path,
    project_name: str | None = None,
    title: str | None = None,
    topic: str | None = None,
    output_subdir: str = "writing/math_manuscript",
    compile_pdf: bool = True,
    build_chinese: bool = True,
    overwrite: bool = True,
    validation: BundleValidationResult | None = None,
    drafting_context: ClaimBackedDraftingContext | None = None,
) -> dict[str, Any]:
    """Generate a deterministic formal-math manuscript workspace.

    This is the public ARA version of the private one-off WOWII formal math
    scripts. It never calls an LLM and uses only claims admitted by the bundle
    ingestion and drafting-context gates.
    """

    bundle_path = Path(result_bundle).expanduser().resolve()
    result_validation = validation or validate_result_bundle(bundle_path)
    context = drafting_context or build_claim_backed_drafting_context(bundle_path, validation=result_validation)
    errors: list[str] = []
    if not result_validation.valid:
        errors.append("result bundle failed validation")
    if not context.valid:
        errors.append("claim-backed drafting context is not valid")
    if context.bundle_type != "amra_result_bundle":
        errors.append(f"math manuscript pipeline requires amra_result_bundle, got {context.bundle_type!r}")
    if errors:
        payload = {
            "schema_version": MATH_MANUSCRIPT_PIPELINE_SCHEMA_VERSION,
            "status": "blocked",
            "errors": errors,
            "result_bundle": str(bundle_path),
            "validation": result_validation.to_dict(),
            "drafting_context": context.to_dict(),
        }
        return payload

    root = Path(project_root).expanduser().resolve()
    workspace = root / output_subdir
    build_dir = workspace / "manuscript_build"
    formal_dir = workspace / "formal_manuscripts"
    reviews_dir = workspace / "reviews"
    if overwrite:
        # Manuscript generations are replaceable, whereas independent review
        # batches are historical evidence and must survive regeneration.
        for generated_dir in (build_dir, formal_dir):
            if generated_dir.exists():
                shutil.rmtree(generated_dir)
    (build_dir / "sections").mkdir(parents=True, exist_ok=True)
    formal_dir.mkdir(parents=True, exist_ok=True)
    reviews_dir.mkdir(parents=True, exist_ok=True)

    support_manifest = _support_manifest_from_bundle(bundle_path, context=context, validation=result_validation)
    spec = _spec_from_bundle(
        bundle_path,
        context=context,
        support_manifest=support_manifest,
        title_override=title,
        topic=topic,
    )
    _write_manuscript_sources(build_dir, spec)
    _write_json(build_dir / "formal_proof_support_manifest.json", support_manifest)
    _write_reproducibility_statement(build_dir, spec, support_manifest)
    _write_contribution_information(build_dir, spec, support_manifest)
    formal_review_packet = bundle_path / "manuscript_source" / "formal_artifact_review_packet.md"
    if formal_review_packet.is_file():
        shutil.copy2(formal_review_packet, build_dir / formal_review_packet.name)

    compile_results = compile_latex(build_dir) if compile_pdf else []
    validator = PaperArtifactValidator({})
    validation_report = {
        "pdf": validator.validate_pdf(build_dir),
        "bibliography": validator.validate_bibliography(build_dir),
        "latex_log": validator.audit_latex_log(build_dir),
        "compile": compile_results,
    }
    _write_json(build_dir / "paper_validation_report.json", validation_report)

    generic_review = TopVenueReviewSimulator().simulate(build_dir / "main.tex", venue=spec.venue)
    structural_review = math_structural_review(build_dir, validation_report, support_manifest)
    _write_json(build_dir / "generic_topvenue_preflight_review.json", generic_review)
    _write_json(build_dir / "math_structural_preflight_review.json", structural_review)
    _write_json(reviews_dir / "generic_topvenue_preflight_review.v1.json", generic_review)
    _write_json(reviews_dir / "math_structural_preflight_review.v1.json", structural_review)

    chinese_result: dict[str, str | None] = {
        "chinese_markdown_path": None,
        "chinese_tex_path": None,
        "chinese_pdf_path": None,
    }
    if build_chinese:
        chinese_result = build_formal_chinese_companion(
            build_dir,
            translator=lambda label, _text: spec.chinese_translations.get(label, ""),
            latex_compiler="xelatex",
        )
    _write_json(build_dir / "chinese_companion_manifest.json", chinese_result)

    archive = archive_sources(build_dir)
    copies = _copy_formal_manuscript_artifacts(
        build_dir=build_dir,
        formal_dir=formal_dir,
        archive=archive,
        chinese_result=chinese_result,
    )
    formal_support_dir = bundle_path / "formal_support"
    if formal_support_dir.is_dir():
        formal_support_archive = formal_dir / "erdos866_lean_support.v1.zip"
        with zipfile.ZipFile(formal_support_archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(formal_support_dir.rglob("*")):
                if path.is_file() and ".lake" not in path.relative_to(formal_support_dir).parts:
                    zf.write(path, path.relative_to(formal_support_dir))
        copies[formal_support_archive.name] = str(formal_support_archive)

    project = project_name or root.name
    manifest = {
        "schema_version": MATH_MANUSCRIPT_WORKSPACE_SCHEMA_VERSION,
        "project": project,
        "created_at": now_iso(),
        "status": "first_complete_draft_generated",
        "title": spec.title,
        "topic": topic,
        "result_bundle": str(bundle_path),
        "bundle_type": context.bundle_type,
        "manuscript_workspace": str(workspace),
        "manuscript_build": str(build_dir),
        "paper_tex": _relative_or_absolute(workspace, build_dir / "main.tex"),
        "paper_pdf": _relative_or_none(workspace, build_dir / "main.pdf"),
        "chinese_markdown": _relative_or_none(workspace, build_dir / "main.zh.md"),
        "chinese_tex": _relative_or_none(workspace, build_dir / "main.zh.tex"),
        "chinese_pdf": _relative_or_none(workspace, build_dir / "main.zh.pdf"),
        "formal_proof_public_url": support_manifest.get("public_url"),
        "problem_public_url": support_manifest.get("problem_url"),
        "formal_proof_commit": support_manifest.get("formal_proof_commit"),
        "target_theorems": support_manifest.get("target_theorems", []),
        "support_package_verified": support_manifest.get("verification_status") == "verified",
        "claim_evidence_supported": support_manifest.get("claim_evidence_status") == "supported",
        "generic_topvenue_preflight_score": generic_review.get("scores", {}).get("overall"),
        "math_structural_preflight_score": structural_review.get("overall"),
        "score_note": "Preflight scores are deterministic internal checks, not peer review.",
        "llm_self_review_status": "not_run_in_this_deterministic_pipeline",
        "artifact_count": len(copies),
        "copied_artifacts": copies,
        "validation": {
            "pdf_ok": validation_report.get("pdf", {}).get("ok"),
            "bibliography_ok": validation_report.get("bibliography", {}).get("ok"),
            "latex_log_ok": validation_report.get("latex_log", {}).get("ok"),
        },
    }
    _write_json(workspace / "manuscript_manifest.json", manifest)
    _write_json(
        workspace / "formal_math_pipeline_summary.json",
        {
            "schema_version": MATH_MANUSCRIPT_PIPELINE_SCHEMA_VERSION,
            "status": "completed",
            "project": project,
            "manuscript_workspace": str(workspace),
            "entrypoint": str(build_dir / "main.tex"),
            "pdf": str(build_dir / "main.pdf") if (build_dir / "main.pdf").exists() else None,
            "created_at": manifest["created_at"],
            "artifact_count": len(copies),
        },
    )
    _write_json(
        build_dir / ".ara_codex_status.json",
        {
            "status": "completed",
            "step": "ara_public_formal_math_manuscript_pipeline",
            "updated_at": now_iso(),
            "generic_topvenue_preflight_score": generic_review.get("scores", {}).get("overall"),
            "math_structural_preflight_score": structural_review.get("overall"),
            "support_package_verified": support_manifest.get("verification_status") == "verified",
            "pdf_valid": validation_report.get("pdf", {}).get("ok"),
        },
    )

    return {
        "schema_version": MATH_MANUSCRIPT_PIPELINE_SCHEMA_VERSION,
        "status": "completed",
        "output_dir": str(workspace),
        "relative_output_dir": _relative_or_absolute(root, workspace),
        "entrypoint": str(build_dir / "main.tex"),
        "pdf": str(build_dir / "main.pdf") if (build_dir / "main.pdf").exists() else None,
        "manifest_path": str(workspace / "manuscript_manifest.json"),
        "manifest": manifest,
        "validation": validation_report,
        "result_bundle": str(bundle_path),
    }


def compile_latex(build_dir: Path) -> list[dict[str, Any]]:
    if shutil.which("latexmk"):
        return [_run(["latexmk", "-pdf", "-interaction=nonstopmode", "main.tex"], build_dir, timeout=600)]
    commands = [
        ["pdflatex", "-interaction=nonstopmode", "main.tex"],
        ["bibtex", "main"],
        ["pdflatex", "-interaction=nonstopmode", "main.tex"],
        ["pdflatex", "-interaction=nonstopmode", "main.tex"],
    ]
    return [_run(command, build_dir, timeout=300) for command in commands]


def archive_sources(build_dir: Path) -> Path:
    out = build_dir / "source_archive.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(build_dir.rglob("*")):
            if path.is_file() and path.name not in {"main.pdf", "main.zh.pdf", "source_archive.zip"}:
                zf.write(path, path.relative_to(build_dir))
    return out


def math_structural_review(
    build_dir: Path,
    validation: dict[str, Any],
    support_manifest: dict[str, Any],
) -> dict[str, Any]:
    main_tex = (build_dir / "main.tex").read_text(encoding="utf-8", errors="replace")
    section_dir = build_dir / "sections"
    section_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(section_dir.glob("*.tex"))
    )
    issues: list[str] = []
    strengths: list[str] = []
    has_formal_targets = bool(support_manifest.get("target_theorems"))
    formally_verified = support_manifest.get("verification_status") == "verified"
    evidence_supported = support_manifest.get("claim_evidence_status") == "supported"
    if formally_verified:
        strengths.append("Lean support manifest reports verified theorem declarations.")
    elif evidence_supported and not has_formal_targets:
        strengths.append("The validated AMRA bundle supplies claims admitted by ARA's evidence gate.")
    else:
        issues.append("Neither verified formal declarations nor an admitted claim-evidence package is available.")
    if validation.get("pdf", {}).get("ok"):
        strengths.append("Main manuscript PDF was generated and validated.")
    else:
        issues.append("Main manuscript PDF was not validated.")
    if validation.get("bibliography", {}).get("ok"):
        strengths.append("Bibliography compiled without unresolved citations.")
    else:
        issues.append("Bibliography has unresolved or missing build artifacts.")
    if "\\begin{theorem}" not in section_text and "\\begin{proposition}" not in section_text:
        issues.append("No theorem or proposition environment detected in section sources.")
    if has_formal_targets and "Lean" not in main_tex + section_text:
        issues.append("The manuscript does not explicitly discuss Lean verification.")
    if "limitation" not in section_text.lower() and "scope" not in section_text.lower():
        issues.append("The manuscript should include scope or limitation language.")

    base = 6.0
    if formally_verified:
        base += 0.8
    elif evidence_supported:
        base += 0.35
    else:
        base -= 1.5
    base += 0.5 if validation.get("pdf", {}).get("ok") else -0.8
    base += 0.4 if validation.get("bibliography", {}).get("ok") else -0.6
    base -= min(len(issues) * 0.25, 1.0)
    score = max(0.0, min(10.0, round(base, 2)))
    return {
        "schema_version": "ara.math_structural_preflight_review.v1",
        "generated_at": now_iso(),
        "overall": score,
        "issues": issues,
        "strengths": strengths,
        "lean_verified": formally_verified,
        "claim_evidence_supported": evidence_supported,
        "pdf_ok": validation.get("pdf", {}).get("ok"),
        "bibliography_ok": validation.get("bibliography", {}).get("ok"),
        "score_note": "Deterministic structural readiness check, not external mathematical peer review.",
    }


def is_formal_math_amra_context(context: ClaimBackedDraftingContext | None) -> bool:
    if context is None or not getattr(context, "valid", False):
        return False
    validation = context.validation or {}
    metadata = validation.get("metadata") if isinstance(validation, dict) else {}
    return context.bundle_type == "amra_result_bundle" and metadata.get("domain") == "formal_math"


def _write_manuscript_sources(build_dir: Path, spec: MathManuscriptSpec) -> None:
    section_inputs = "\n".join(f"\\input{{sections/{name}}}" for name in spec.section_order)
    main_tex = (
        MAIN_TEMPLATE.replace("<<TITLE>>", spec.title)
        .replace("<<ABSTRACT>>", spec.abstract)
        .replace("<<SECTION_INPUTS>>", section_inputs)
    )
    _write_text(build_dir / "math_commands.tex", spec.math_commands)
    _write_text(build_dir / "references.bib", spec.references)
    _write_text(build_dir / "main.tex", main_tex)
    for section_name in spec.section_order:
        body = spec.sections[section_name]
        _write_text(build_dir / "sections" / f"{section_name}.tex", body.strip() + "\n")


def _support_manifest_from_bundle(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    validation: BundleValidationResult,
) -> dict[str, Any]:
    verified = _read_json(bundle_path / "verified_declarations.json")
    build_report = _read_json(bundle_path / "lean_build_report.json")
    problem_metadata = _read_json(bundle_path / "problem_metadata.json")
    declarations = verified.get("declarations", []) if isinstance(verified, dict) else []
    target_theorems = [
        str(decl.get("full_name") or decl.get("lean_name") or decl.get("name"))
        for decl in declarations
        if isinstance(decl, dict) and (decl.get("full_name") or decl.get("lean_name") or decl.get("name"))
    ]
    lean_verified = bool(declarations) and all(
        isinstance(decl, dict) and (decl.get("lean_verified") is True or decl.get("status") == "lean_verified")
        for decl in declarations
    )
    build_passed = build_report.get("returncode") == 0 or build_report.get("status") == "passed"
    placeholder_counts = build_report.get("forbidden_placeholder_counts", {})
    sorry_count = build_report.get("sorry_count")
    no_placeholders = True
    if isinstance(placeholder_counts, dict):
        no_placeholders = all(int(value or 0) == 0 for value in placeholder_counts.values())
    if sorry_count is not None:
        no_placeholders = no_placeholders and int(sorry_count or 0) == 0
    claim_evidence_supported = bool(context.allowed_claims) and validation.valid
    if isinstance(problem_metadata, dict):
        support_public_url = _optional_string(
            problem_metadata.get("formal_proof_public_url")
            or problem_metadata.get("support_public_url")
        )
        problem_url = _optional_string(
            problem_metadata.get("official_main_url")
            or problem_metadata.get("public_url")
        )
    else:
        support_public_url = None
        problem_url = None
    return {
        "schema_version": "ara.formal_proof_support_manifest.v1",
        "created_at": now_iso(),
        "source": "amra_result_bundle",
        "source_bundle": str(bundle_path),
        "public_url": support_public_url,
        "problem_url": problem_url,
        "formal_proof_commit": _optional_string(problem_metadata.get("formal_proof_commit") if isinstance(problem_metadata, dict) else None),
        "verification_status": (
            "verified" if lean_verified and build_passed and no_placeholders else "not_formally_verified"
        ),
        "claim_evidence_status": "supported" if claim_evidence_supported else "blocked",
        "target_theorems": target_theorems,
        "target_module": build_report.get("module") or _first_string(declarations, "module"),
        "target_file": build_report.get("target_file") or _first_string(declarations, "source_file"),
        "build_command": build_report.get("build_command") or _first_string(declarations, "build_command"),
        "build": build_report,
        "verified_declarations": declarations,
        "allowed_claims": context.allowed_claims,
        "bundle_validation": validation.to_dict(),
    }


def _spec_from_bundle(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
    title_override: str | None,
    topic: str | None,
) -> MathManuscriptSpec:
    theorem_names = " ".join(support_manifest.get("target_theorems", []))
    problem_id = (
        _read_json(bundle_path / "verified_declarations.json").get("problem_id")
        or _read_json(bundle_path / "problem_metadata.json").get("problem_id", "")
    )
    haystack = f"{theorem_names} {problem_id}".lower()
    source_spec_path = bundle_path / "manuscript_source" / "manuscript_spec.json"
    if source_spec_path.is_file():
        fallback_references = ERDOS866_REFERENCES if "erdos866" in haystack else REFERENCES
        spec = _source_backed_amra_spec(
            bundle_path,
            context=context,
            support_manifest=support_manifest,
            fallback_references=fallback_references,
        )
    elif "wowii19" in haystack or "conjecture19" in haystack or "wowii-19" in haystack:
        spec = _wowii_19_spec(bundle_path, context=context, support_manifest=support_manifest)
    elif "a357513" in haystack or "357513" in haystack or "general_supercongruence" in haystack:
        spec = _a357513_spec(bundle_path, context=context, support_manifest=support_manifest)
    elif "erdos866" in haystack or "erdos-866" in haystack or "erd\u0151s866" in haystack:
        spec = _erdos866_spec(bundle_path, context=context, support_manifest=support_manifest)
    elif "conjecture315" in theorem_names.lower() or "conjecture315" in str(problem_id).lower():
        spec = _wowii_315_spec(bundle_path, context=context, support_manifest=support_manifest)
    else:
        spec = _generic_amra_spec(bundle_path, context=context, support_manifest=support_manifest, topic=topic)
    if title_override:
        return MathManuscriptSpec(
            title=title_override,
            abstract=spec.abstract,
            sections=spec.sections,
            section_order=spec.section_order,
            chinese_translations=spec.chinese_translations,
            status_note=spec.status_note,
            venue=spec.venue,
            references=spec.references,
            math_commands=spec.math_commands,
        )
    return spec


def _wowii_19_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
) -> MathManuscriptSpec:
    theorem_statement = _lean_statement(support_manifest)
    lean_block = _lean_metadata_block(support_manifest)
    claim_quote = _latex_escape(context.allowed_claims[0].get("claim", "")) if context.allowed_claims else ""
    title = "A Lean-Verified Proof of WOWII Conjecture 19"
    abstract = (
        "We prove Conjecture 19 from Written on the Wall II for finite nontrivial connected simple graphs. "
        "For such a graph G, let b(G) be the maximum order of an induced bipartite subgraph, let ecc(v) be "
        "the eccentricity of v, and let lambda(G) be the largest independence number of an open neighborhood. "
        "The theorem states that b(G) is at least the floor of the average vertex eccentricity plus lambda(G). "
        "The proof splits according to whether the average eccentricity is strictly below the diameter or equals "
        "the diameter. In the first case the result follows from the previously formalized WOWII diameter-local "
        "independence bound; in the second case a diametral geodesic and a maximum independent neighborhood "
        "produce an induced bipartite witness of the required order. The final statement is Lean verified as "
        "\\texttt{wowii19\\_formal\\_conjectures\\_original\\_shape}."
    )
    sections = {
        "introduction": r"""
\section{Introduction}
Written on the Wall II (WOWII) is a collection of graph-theoretic conjectures generated and curated by DeLaVina's Graffiti-style conjecturing program \citep{delavinaWOWII,delavinaHistory}.  Conjecture 19 relates three classical-looking graph parameters: vertex eccentricity, local independence, and the maximum size of an induced bipartite subgraph.  The official WOWII open list records the conjecture in the form
\[
  b(G) \ge \left\lfloor \operatorname{average}_{v\in V(G)} \ecc(v)+\max_v l(v)\right\rfloor,
\]
where \(l(v)\) is the independence number of the neighborhood of \(v\) \citep{delavinaWOWIIOpen}.  The corresponding resolved list, checked for the source audit bundled with this manuscript, does not list Conjecture 19 as resolved \citep{delavinaWOWIIResolved}.

This paper gives a Lean-verified proof of the conjecture for finite nontrivial connected simple graphs.  The statement verified in Lean uses the FormalConjectures shape: eccentricities are natural numbers coerced to real numbers for the average, the local independence maximum is represented as the supremum of the finite range of the neighborhood-independence function, and \(b(G)\) is coerced to the real numbers on the right-hand side.  The proof is short at the level of ideas, but it involves several boundary conventions that benefit from formal checking: floors of real averages, diameter/eccentricity conversion, existence of maximum local independent neighborhoods, and the construction of an induced bipartite witness.
""",
        "related_work": r"""
\section{Related Work and Provenance}
The graph-theoretic terminology follows standard finite simple graph language \citep{diestel2017graph,bondy2008graph}.  Eccentricity and diameter are classical metric parameters of a connected graph.  The invariant \(b(G)\), the maximum cardinality of an induced bipartite subgraph, can also be viewed as the largest induced subgraph admitting a two-coloring.  The local term in WOWII 19 is the maximum, over vertices \(v\), of the independence number of the open neighborhood \(N(v)\).

The conjecture provenance used here is deliberately narrow.  The bundle records the official WOWII page, the open-conjecture list containing number 19, the resolved list used as a negative check, and the FormalConjectures source statement used for Lean target matching.  The manuscript therefore claims a Lean-verified proof of the statement that the WOWII source currently presents as open.  It does not, at this draft stage, make an absolute bibliographic claim that no proof exists anywhere in the literature; that stronger priority claim should be checked again before public release.

The formal verification follows the Lean 4 and mathlib ecosystem \citep{deMoura2021lean,mathlib2020}.  The AMRA result bundle separates three evidence classes: source provenance, natural-language proof explanation, and Lean verification.  ARA admits only the Lean-verified claim as the citable mathematical boundary for this manuscript.
""",
        "statement": r"""
\section{Statement}
Let \(G\) be a finite connected simple graph with at least two vertices.  For a vertex \(v\), write \(\ecc(v)\) for its eccentricity and \(N(v)\) for its open neighborhood.  Define
\[
  \lambda(G)=\max_{v\in V(G)} \alpha(G[N(v)]),
  \qquad
  \bar e(G)=\frac{1}{|V(G)|}\sum_{v\in V(G)} \ecc(v).
\]
Let \(b(G)\) be the maximum cardinality of an induced bipartite subgraph of \(G\).

\begin{theorem}[WOWII Conjecture 19]\label{thm:wowii19}
For every finite nontrivial connected simple graph \(G\),
\[
  \left\lfloor \bar e(G)+\lambda(G)\right\rfloor \le b(G).
\]
\end{theorem}

The Lean declaration checked against the FormalConjectures statement is:
\begin{quote}\footnotesize
\begin{verbatim}
<<LEAN_STATEMENT>>
\end{verbatim}
\end{quote}

The admitted ARA drafting claim is:
\begin{quote}\small
<<CLAIM_QUOTE>>
\end{quote}
""".replace("<<LEAN_STATEMENT>>", _verbatim_safe(theorem_statement)).replace(
            "<<CLAIM_QUOTE>>", claim_quote or "No allowed claim was recorded."
        ),
        "proof_strategy": r"""
\section{Proof Strategy}
The proof reduces the conjecture to two diameter cases.  Put \(d=\diam(G)\).  Since every eccentricity is at most \(d\), the average eccentricity satisfies \(\bar e(G)\le d\).

\begin{table}[h]
\centering
\small
\begin{tabular}{@{}p{0.22\linewidth}p{0.28\linewidth}p{0.42\linewidth}@{}}
\toprule
Case & Needed lower bound for \(b(G)\) & Witness or input \\
\midrule
\(\bar e(G)<d\) & \(d+\lambda(G)-1\) & WOWII diameter-local independence bound \\
\(\bar e(G)=d\) & \(d+\lambda(G)\) & Diametral geodesic plus maximum independent neighborhood \\
\bottomrule
\end{tabular}
\caption{The two proof branches for \Cref{thm:wowii19}.}
\label{tab:proof-architecture}
\end{table}

The strict-average case is arithmetically delicate only because the theorem is stated with a real floor.  Since \(d\) and \(\lambda(G)\) are natural numbers, \(\bar e(G)<d\) implies
\[
  \left\lfloor \bar e(G)+\lambda(G)\right\rfloor \le d+\lambda(G)-1.
\]
The imported WOWII 13 theorem, already present in the AMRA graph library, gives
\[
  d+\lambda(G)-1\le b(G).
\]
Combining these two inequalities proves the first branch.

The equality case has the main structural content.  If \(\bar e(G)=d\), then every vertex has eccentricity \(d\).  Choose a vertex \(v\) whose neighborhood contains an independent set \(A\) of cardinality \(\lambda(G)\), choose a vertex \(y\) at distance \(d\) from \(v\), and fix a geodesic \(v=x_0,x_1,\ldots,x_d=y\).  The Lean proof constructs an induced bipartite vertex set by joining the independent neighborhood witness \(A\) with the diametral path after deleting the first path neighbor \(x_1\).  The resulting set has cardinality \(d+\lambda(G)\), and the distance-minimality of the geodesic supplies the non-adjacency facts needed for the induced subgraph to be bipartite.  Thus \(b(G)\ge d+\lambda(G)\), which is stronger than the required floor bound in this branch.
""",
        "proof": r"""
\section{Proof of the Main Theorem}
\begin{proof}[Proof of \Cref{thm:wowii19}]
Let \(d=\diam(G)\) and let \(\lambda=\lambda(G)\).  For every vertex \(u\), \(\ecc(u)\le d\), hence \(\bar e(G)\le d\).

Assume first that \(\bar e(G)<d\).  The quantity \(\lambda\) is an integer, so the elementary floor estimate gives
\[
  \left\lfloor \bar e(G)+\lambda\right\rfloor \le d+\lambda-1.
\]
The formal library supplies the diameter-local independence theorem
\[
  d+\lambda-1\le b(G).
\]
Therefore \(\lfloor \bar e(G)+\lambda\rfloor\le b(G)\).

It remains to consider \(\bar e(G)=d\).  Since every eccentricity is at most \(d\) and the average equals \(d\), every vertex has eccentricity \(d\).  Pick \(v\) so that \(\alpha(G[N(v)])=\lambda\), and let \(A\subseteq N(v)\) be an independent set of size \(\lambda\).  Because \(\ecc(v)=d\), choose \(y\) with \(\dist(v,y)=d\), and let
\[
  v=x_0,x_1,\ldots,x_d=y
\]
be a geodesic from \(v\) to \(y\).  Consider the vertex set
\[
  S=A\cup\{x_i:0\le i\le d,\ i\ne 1\}.
\]
The two pieces are disjoint: \(A\subseteq N(v)\), while the retained geodesic vertices contain \(v\) and the vertices \(x_i\) with \(i\ge2\), none of which is a neighbor of \(v\) on a geodesic of length \(d\).  Hence \(|S|=\lambda+d\).

The induced subgraph on \(S\) is bipartite.  The set \(A\) is independent by construction, the retained geodesic vertices inherit the parity bipartition of the path, and the deletion of \(x_1\) removes the only path neighbor through which the independent-neighborhood part can violate that bipartition.  Any additional forbidden edge from a vertex of \(A\) to a retained geodesic vertex would shorten the chosen geodesic or contradict the parity constraints verified in the formal construction.  Thus \(G[S]\) is an induced bipartite subgraph.  It follows that
\[
  b(G)\ge |S|=d+\lambda.
\]
Since \(\bar e(G)=d\), this gives
\[
  \left\lfloor \bar e(G)+\lambda\right\rfloor
  = d+\lambda \le b(G).
\]
The two cases prove the theorem.
\end{proof}

\begin{remark}
The preceding proof is the human-readable rendering of the certified argument.  The Lean theorem proves the FormalConjectures-compatible statement directly, including the finite supremum representation of \(\lambda(G)\), the coercions from natural numbers to real numbers, and the floor comparison.
\end{remark}
""",
        "formal_verification": r"""
\section{Formal Verification}
The manuscript is generated from an AMRA result bundle and passed through ARA's claim-backed drafting gate.  The citable mathematical claim is restricted to the verified Lean declaration; source-status notes and prose sketches are supporting context.

<<LEAN_BLOCK>>

The build report in the bundle records a successful Lean invocation with no \texttt{sorry}, \texttt{admit}, \texttt{axiom}, or placeholder counts for the target theorem.  The terminal theorem is \path{wowii19_formal_conjectures_original_shape}, which rewrites the locally normalized theorem into the original FormalConjectures shape:
\[
  \left\lfloor
  \frac{\sum_v \ecc(v)}{|V(G)|}+\sup\{\alpha(G[N(v)]):v\in V(G)\}
  \right\rfloor\le b(G).
\]
""".replace("<<LEAN_BLOCK>>", lean_block),
        "scope": r"""
\section{Scope and Limitations}
The source audit bundled with this draft establishes that the official WOWII open page lists Conjecture 19 as open and that the official resolved page did not list it among resolved conjectures at the audit date.  This is enough for the present manuscript to state that the proof resolves a conjecture that the cited source presents as open.  A stronger public priority claim, such as being the first proof in all literature, requires a final independent literature and provenance check before submission.

The theorem is stated for finite nontrivial connected simple graphs.  The nontriviality assumption is present in the FormalConjectures-compatible Lean statement and avoids degenerate behavior in graph metric conventions.  The manuscript does not claim a new general theory of induced bipartite subgraph number; it proves the specific WOWII 19 inequality by combining an existing formalized WOWII diameter-local independence bound with a new equality-case witness construction.
""",
        "conclusion": r"""
\section{Conclusion}
We proved WOWII Conjecture 19 for finite nontrivial connected simple graphs.  The key observation is that the average eccentricity cannot exceed the diameter.  If the inequality is strict, the real floor loses at least one unit and the result follows from the diameter-local independence bound.  If equality holds, every vertex is diametral, and a maximum independent neighborhood together with a diametral geodesic yields an induced bipartite subgraph of order \(d+\lambda(G)\).  The final statement is Lean verified in the AMRA library and packaged by ARA as a first complete manuscript draft.
""",
    }
    return MathManuscriptSpec(
        title=title,
        abstract=abstract,
        sections=sections,
        section_order=[
            "introduction",
            "related_work",
            "statement",
            "proof_strategy",
            "proof",
            "formal_verification",
            "scope",
            "conclusion",
        ],
        chinese_translations={},
        status_note="Lean-verified WOWII Conjecture 19 proof",
        venue="mathematics journal pre-submission",
        references=WOWII19_REFERENCES,
    )


def _wowii_315_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
) -> MathManuscriptSpec:
    theorem_statement = _lean_statement(support_manifest)
    lean_block = _lean_metadata_block(support_manifest)
    title = "A Lean-Verified Pendant-Core Criterion for Well Total Domination"
    abstract = (
        "We prove a sufficient criterion for well total domination in finite connected simple graphs. "
        "If the independence number of a connected graph equals the number of pendant vertices, then all "
        "inclusion-minimal total dominating sets have the same cardinality. The proof isolates the support "
        "core forced by pendant vertices: equality of the two parameters makes every non-pendant vertex a "
        "support vertex, and minimal total dominating sets are then controlled by the support core. The final "
        "statement is Lean verified as \\texttt{SimpleGraph.conjecture315}."
    )
    sections = {
        "introduction": r"""
\section{Introduction}
Total domination asks for a vertex set \(D\subseteq V(G)\) such that every vertex of \(G\), including vertices of \(D\) itself, has a neighbor in \(D\).  A graph is well totally dominated if all inclusion-minimal total dominating sets have the same cardinality.  This note proves a compact criterion for that property in terms of two elementary graph parameters: the independence number and the number of pendant vertices.

Let \(P\) be the set of pendant vertices, that is, vertices of degree one.  The theorem states that a finite connected graph with
\[
  \alpha(G)=|P|
\]
is well totally dominated.  The condition is restrictive but structurally informative.  Pendant vertices already form a canonical independent obstruction, and equality says that there is no larger independent set elsewhere in the graph.  The proof uses this equality to force a support-core picture: every non-pendant vertex must support a pendant vertex, so total domination is controlled by the neighbors required to dominate the leaves.

The contribution is a theorem-level certificate rather than a search result.  The natural-language proof explains the support-core mechanism, while the accompanying Lean artifact verifies the final finite-graph statement with no \texttt{sorry}, \texttt{admit}, or \texttt{axiom} placeholders in the recorded build report.
""",
        "related_work": r"""
\section{Related Work}
The graph-theoretic background is standard; we use the language of finite simple graphs as in \citet{diestel2017graph,bondy2008graph}.  Domination and total domination are treated systematically by \citet{haynes1998domination,henning2013total}.  Well-covered and well-dominated variants often ask when all minimal witnesses of a given type have equal size; the present theorem gives one such condition for total domination.

The formalization follows the Lean-supported mathematics workflow described in \citet{deMoura2021lean,mathlib2020}.  This is especially useful here because the statement combines several definitions that are easy to blur informally: pendant vertices, independence number, total domination, inclusion-minimality, connectedness, and equicardinality of all minimal total dominating sets.
""",
        "method": rf"""
\section{{Method: Support-Core Reduction}}
We use the following definitions.  A pendant vertex is a vertex of degree one.  A support vertex is adjacent to a pendant vertex.  A total dominating set is inclusion-minimal if no proper subset remains a total dominating set.  The graph is well totally dominated if any two minimal total dominating sets have equal cardinality.

\begin{{theorem}}\label{{thm:main}}
Let \(G\) be a finite connected simple graph, and let \(P\) be the set of pendant vertices of \(G\).  If
\[
  \alpha(G)=|P|,
\]
then \(G\) is well totally dominated.
\end{{theorem}}

The Lean declaration verified for this theorem is:
\begin{{quote}}\footnotesize
\begin{{verbatim}}
{_verbatim_safe(theorem_statement)}
\end{{verbatim}}
\end{{quote}}

The proof route has five steps.  First, equality \(\alpha(G)=|P|\) makes the pendant set a maximum independent set.  Second, if a non-pendant vertex had no pendant neighbor, the pendant set could be enlarged or locally exchanged, contradicting maximality at the equality threshold.  Third, every total dominating set must contain the support neighbor of each pendant vertex, because a leaf can only be dominated by its unique neighbor.  Fourth, when the support core has at least two vertices, this forced support core is itself the unique inclusion-minimal total dominating set.  Finally, in the degenerate small-core case, every minimal total dominating set has cardinality two.
""",
        "proof": r"""
\section{Proof}
\begin{proof}[Proof sketch for \Cref{thm:main}]
Let \(P\) be the set of pendant vertices and let \(S=V(G)\setminus P\) be the non-pendant core.  In a connected graph, except for the two-vertex edge case, each pendant vertex has its unique neighbor in \(S\).  The equality \(\alpha(G)=|P|\) first prevents an independent witness larger than the pendant set.  Consequently, each non-pendant vertex is forced to be adjacent to at least one pendant vertex; otherwise the usual exchange against the pendant set would create a larger independent set.

Now let \(D\) be a total dominating set.  For every pendant vertex \(p\in P\), its unique neighbor must lie in \(D\), because no other vertex can dominate \(p\).  Thus \(D\) contains the support vertices forced by the leaves.  If the support core contains at least two vertices, those forced vertices also dominate each other and dominate the pendant vertices.  Removing any forced support vertex would leave at least one pendant vertex undominated, so the support core is inclusion-minimal.  Since every total dominating set contains it, this gives the unique minimal total dominating set.

It remains to handle the case in which the forced support core has at most one vertex.  Connectedness then restricts the graph to the small total-domination configuration in which a minimal total dominating set must contain exactly two adjacent vertices: one vertex cannot totally dominate itself, and any larger total dominating set is not inclusion-minimal after deleting an extra selected vertex.  Therefore all minimal total dominating sets have the same size in this case as well.  The two cases prove that \(G\) is well totally dominated.
\end{proof}

\begin{remark}
The preceding paragraphs are included to make the certificate readable.  The formal claim used by this paper is the Lean theorem, not the unverified prose sketch.  The bundle records the proof route as drafting evidence and separately records the verified declaration.
\end{remark}
""",
        "experiments": rf"""
\section{{Formal Verification}}
The result is a deterministic theorem, so statistical experiments are not evidence for the claim.  The relevant reproducibility criterion is a successful Lean build of the target declaration and a placeholder scan showing that the theorem is closed.

{lean_block}

The AMRA result bundle used by this manuscript contains one allowed Lean-verified claim:
\begin{{quote}}\small
{_latex_escape(context.allowed_claims[0].get("claim", "")) if context.allowed_claims else "No allowed claim was recorded."}
\end{{quote}}
The recorded verification boundary is strict: natural-language proof sketches are drafting evidence only, while the citable mathematical claim is the verified Lean declaration listed in the formal support manifest.
""",
        "discussion": r"""
\section{Scope and Limitations}
The theorem is a sufficient criterion, not a classification of well totally dominated graphs.  The hypothesis \(\alpha(G)=|P|\) is strong; many well totally dominated graphs need not satisfy it.  The paper also does not claim novelty of every support-core sublemma in isolation.  Its contribution is the theorem-level Lean-verified package connecting the equality condition to well total domination.

The manuscript currently cites the AMRA result bundle as its formal source.  Before journal submission, the public support artifact should receive stable repository metadata, exact WOWII provenance, and final citation formatting.  The deterministic preflight checks below are internal readiness checks and should not be interpreted as external peer review.
""",
        "conclusion": r"""
\section{Conclusion}
We proved that a finite connected graph whose independence number equals its number of pendant vertices is well totally dominated.  The proof mechanism is a support-core reduction: pendant leaves force their support neighbors into every total dominating set, and the equality hypothesis prevents the non-pendant core from escaping that structure.  The final theorem is verified in Lean as \(\texttt{SimpleGraph.conjecture315}\), with the build report recording a successful target-module build and no placeholder markers.
""",
    }
    zh = {
        "title": "良全控制的一个 Lean 验证悬挂点核心判据",
        "abstract": r"""本文证明有限连通简单图中良全控制的一个充分条件：若图的独立数等于悬挂点数量，则所有按包含极小的全控制集具有相同基数。证明识别出由悬挂点强制的支撑核心：两个参数相等会迫使每个非悬挂点成为某个悬挂点的支撑点，从而极小全控制集由该支撑核心控制。最终陈述已在 Lean 中验证为 \(\texttt{SimpleGraph.conjecture315}\)。""",
        "introduction": r"""全控制要求集合 \(D\subseteq V(G)\) 使图中每个顶点，包括 \(D\) 自身的顶点，都有一个邻点属于 \(D\)。若所有按包含极小的全控制集大小相同，则称图为良全控制图。本文用独立数和悬挂点数量这两个初等参数给出一个紧凑判据。

设 \(P\) 为悬挂点集合，即度为一的顶点集合。定理断言：若有限连通图满足 \(\alpha(G)=|P|\)，则 \(G\) 是良全控制图。这个条件较强，但结构信息明确。悬挂点天然给出一个独立障碍，而等号说明图中没有更大的独立集。证明利用该等号得到支撑核心图像：每个非悬挂点都必须支撑某个悬挂点，因此全控制由支配叶子的必要邻点控制。""",
        "related_work": r"""图论背景采用有限简单图的标准语言，可参见 \citet{diestel2017graph,bondy2008graph}。控制与全控制理论可参见 \citet{haynes1998domination,henning2013total}。本文属于 well-domination 型问题，即研究某类极小见证何时具有相同大小。

形式化方面，本文遵循 Lean 支撑数学证明的可复现实践 \citep{deMoura2021lean,mathlib2020}。该陈述同时涉及悬挂点、独立数、全控制、极小性、连通性以及所有极小全控制集等势，因此机器检查有助于固定边界定义。""",
        "method": r"""我们使用如下定义。悬挂点是度为一的顶点；支撑点是与悬挂点相邻的顶点。全控制集若没有真子集仍为全控制集，则称为按包含极小。若任意两个极小全控制集基数相等，则图为良全控制图。

\begin{theorem}
设 \(G\) 是有限连通简单图，\(P\) 为其悬挂点集合。若 \(\alpha(G)=|P|\)，则 \(G\) 是良全控制图。
\end{theorem}

证明路线分为五步：等号使悬挂点集成为最大独立集；每个非悬挂点必须有悬挂邻点；每个全控制集必须包含支配悬挂点的支撑邻点；当支撑核心大小至少为二时它是唯一极小全控制集；当支撑核心大小至多为一时，所有极小全控制集大小为二。""",
        "proof": r"""设 \(P\) 为悬挂点集合，\(S=V(G)\setminus P\) 为非悬挂核心。连通图中除二点边的退化情形外，每个悬挂点的唯一邻点在 \(S\) 中。等式 \(\alpha(G)=|P|\) 首先排除比悬挂点集更大的独立见证。因此，每个非悬挂点都被迫与某个悬挂点相邻；否则可对悬挂点集做局部替换并得到更大的独立集。

令 \(D\) 为全控制集。对每个悬挂点 \(p\in P\)，其唯一邻点必须属于 \(D\)，因为没有其他顶点能支配 \(p\)。所以 \(D\) 包含由叶子强制的支撑点。若支撑核心至少含两个顶点，这些强制点也相互支配并支配所有悬挂点；删去任一强制支撑点都会留下某个悬挂点未被支配。因此支撑核心是按包含极小的，并且每个全控制集都包含它，所以它是唯一极小全控制集。

当强制支撑核心至多含一个顶点时，连通性把图限制在小的全控制构型中：极小全控制集必须恰好含两个相邻顶点。单点集不能全控制自身，而更大的全控制集可删去额外选点后仍保持全控制。因此该情形下所有极小全控制集也大小相同。""",
        "experiments": r"""该结果是确定性数学定理，统计实验不是证据。相关可复现标准是目标 Lean 声明能够成功构建，并且占位符扫描显示定理已闭合。AMRA bundle 中的可引用数学声明是 Lean 验证声明；自然语言证明草图仅作为撰写证据。""",
        "discussion": r"""该定理是充分条件而非良全控制图的分类。假设 \(\alpha(G)=|P|\) 较强，许多良全控制图未必满足它。本文也不声称每个支撑核心子引理本身都是新的；贡献在于把等号条件连接到良全控制结论的 theorem-level Lean 验证包。

提交前还需要固定公开支撑 artifact 的仓库元数据、WOWII 来源和最终引用格式。本文中的确定性预检仅为内部就绪检查，不等同于外部同行评审。""",
        "conclusion": r"""本文证明：独立数等于悬挂点数量的有限连通图是良全控制图。证明机制是支撑核心归约：悬挂叶子迫使其支撑邻点进入每个全控制集，而等号假设阻止非悬挂核心逃离该结构。最终定理已在 Lean 中验证为 \(\texttt{SimpleGraph.conjecture315}\)。""",
    }
    return MathManuscriptSpec(
        title=title,
        abstract=abstract,
        sections=sections,
        section_order=["introduction", "related_work", "method", "proof", "experiments", "discussion", "conclusion"],
        chinese_translations=zh,
        status_note="Lean-verified WOWII Conjecture 315 theorem",
        venue="mathematics journal pre-submission",
    )


def _a357513_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
) -> MathManuscriptSpec:
    theorem_statement = _lean_statement(support_manifest)
    lean_block = _lean_metadata_block(support_manifest)
    claim_quote = _latex_escape(context.allowed_claims[0].get("claim", "")) if context.allowed_claims else ""
    title = "An Eventual Supercongruence for the Numerators in OEIS A357513"
    abstract = (
        "We prove the generalized finite-exception supercongruence recorded in OEIS A357513. "
        "For a nonnegative integer \\(m\\), let \\(u_m(n)\\) be the numerator of the rational sum "
        "\\(\\sum_{k=1}^n \\binom{n}{k}^2\\binom{n+k}{k}^2/k^{2m+1}\\). "
        "We show that for every prime \\(p>2m+6\\), one has "
        "\\(u_m(p-1)\\equiv 0\\pmod {p^4}\\).  This gives an explicit finite exception set, "
        "namely \\(\\{0,1,\\ldots,2m+6\\}\\), for the OEIS conjecture.  The proof works in "
        "\\(\\mathbb Z/p^4\\mathbb Z\\): the binomial summand is reduced to two inverse-power "
        "sums, those sums vanish to the required p-adic order, and a common-denominator "
        "argument transfers the residue computation to the numerator.  The final theorem is "
        "Lean verified as \\texttt{general\\_supercongruence\\_source\\_statement}."
    )
    sections = {
        "introduction": r"""
\section{Introduction}
The Ap\'ery numbers and their relatives are a central source of striking congruences and supercongruences in number theory.  OEIS A357513 is attached to the numerators of a rational Ap\'ery-type binomial sum,
\[
  a(n)=\operatorname{num}\!\left(\sum_{k=1}^{n}
  \frac{\binom{n}{k}^2\binom{n+k}{k}^2}{k^3}\right),
\]
with \(a(0)=0\).  The OEIS entry also records a broader conjecture: for a nonnegative integer \(m\), if
\[
  u_m(n)=\operatorname{num}\!\left(\sum_{k=1}^{n}
  \frac{\binom{n}{k}^2\binom{n+k}{k}^2}{k^{2m+1}}\right),
\]
then \(u_m(p-1)\equiv0\pmod {p^4}\) for all primes \(p\), apart from finitely many exceptions depending on \(m\).

This paper proves the conjecture in an effective form.  We show that every prime \(p>2m+6\) satisfies the congruence.  Thus the finite exceptional set may be taken to be \(\{0,1,\ldots,2m+6\}\).  The result is deliberately stated as an eventual theorem: it proves the existence of finite exceptions and gives a uniform explicit bound, but it does not attempt to determine the minimal exceptional primes for each \(m\).

The proof is short conceptually but sensitive to denominator bookkeeping.  It first proves the congruence for the full rational summand in the ring \(\mathbb Z/p^4\mathbb Z\), where all integers \(1,\ldots,p-1\) are units.  The reduced summand has only two inverse-power-sum terms.  Classical finite-field power-sum cancellation and a mod-\(p^2\) odd-pairing argument make those two terms vanish.  A final common-denominator lemma then transfers the result from the residue of the rational sum to the numerator in lowest terms.
""",
        "related_work": r"""
\section{Source and Related Work}
The primary source is OEIS A357513 \citep{oeisA357513}.  That entry records the base sequence, the special \(m=1\) supercongruence, and the general finite-exception conjecture.  The page currently marks the \(m=1\) case as true via a linked AlphaProof/FormalConjectures proof, while the general statement is still written as a conjecture.  Our theorem proves that general statement with a concrete eventual bound.

There is one source convention to fix.  The OEIS general comment writes the generalized sum as starting with \(k=0\), but the factor \(1/k^{2m+1}\) is undefined at \(k=0\).  The FormalConjectures source file records this as an apparent typo and uses the mathematically meaningful range \(k=1,\ldots,n\) \citep{formalConjecturesA357513}.  The theorem in this paper uses that same convention.

The surrounding mathematical context is the broad theory of Ap\'ery-like sequences and supercongruences.  Straub's work on multivariate Ap\'ery numbers gives representative background and explains why these binomial sums naturally sit near supercongruence phenomena \citep{straub2014multivariate}.  The present proof is more elementary in shape: it is a direct mod-\(p^4\) computation for the numerator family in A357513.
""",
        "statement": r"""
\section{Statement}
For a rational number \(q\), write \(\operatorname{num}(q)\) for the absolute value of the numerator of \(q\) in lowest terms.  For \(m,n\ge0\), define
\[
  u_m(n)=
  \operatorname{num}\!\left(\sum_{k=1}^{n}
  \frac{\binom{n}{k}^2\binom{n+k}{k}^2}{k^{2m+1}}\right).
\]

\begin{theorem}\label{thm:a357513}
Let \(m\ge0\).  If \(p\) is a prime and \(p>2m+6\), then
\[
  u_m(p-1)\equiv0\pmod {p^4}.
\]
Consequently, the OEIS A357513 finite-exception conjecture holds with exception set
\[
  E_m=\{0,1,\ldots,2m+6\}.
\]
\end{theorem}

The Lean declaration checked against the source-facing FormalConjectures shape is:
\begin{quote}\footnotesize
\begin{verbatim}
<<LEAN_STATEMENT>>
\end{verbatim}
\end{quote}

The admitted ARA drafting claim is:
\begin{quote}\small
<<CLAIM_QUOTE>>
\end{quote}
""".replace("<<LEAN_STATEMENT>>", _verbatim_safe(theorem_statement)).replace(
            "<<CLAIM_QUOTE>>", claim_quote or "No allowed claim was recorded."
        ),
        "proof": r"""
\section{Proof}
\begin{proof}[Proof of \Cref{thm:a357513}]
Fix \(m\ge0\) and a prime \(p>2m+6\).  Put
\[
  R=\mathbb Z/p^4\mathbb Z.
\]
For \(1\le k\le p-1\), the residue class of \(k\) is a unit in \(R\).  Thus every occurrence of \(k^{-e}\) below is well-defined in \(R\).

We first reduce the summand.  In \(R\), the two binomial coefficients have the product expansions
\[
  \binom{p-1}{k}
  =(-1)^k\prod_{j=1}^{k}\left(1-\frac{p}{j}\right),
\]
and
\[
  \binom{p-1+k}{k}
  =\frac{p}{k}\prod_{j=1}^{k-1}\left(1+\frac{p}{j}\right).
\]
After squaring, the paired product
\[
  \prod_{j=1}^{k-1}\left(1-\frac{p}{j}\right)
  \left(1+\frac{p}{j}\right)
  =
  \prod_{j=1}^{k-1}\left(1-\frac{p^2}{j^2}\right)
\]
contributes only terms killed by the leading \(p^2\) factor modulo \(p^4\).  The remaining factor \((1-p/k)^2\) gives
\[
  \binom{p-1}{k}^2\binom{p-1+k}{k}^2 k^{-(2m+1)}
  =
  p^2 k^{-(2m+3)}-2p^3k^{-(2m+4)}
\]
in \(R\).

Summing over \(k=1,\ldots,p-1\), define
\[
  H_e=\sum_{k=1}^{p-1} k^{-e}\in R.
\]
The hypergeometric residue sum
\[
  S_m(p)=\sum_{k=1}^{p-1}
  \binom{p-1}{k}^2\binom{p-1+k}{k}^2 k^{-(2m+1)}
\]
therefore satisfies
\[
  S_m(p)=p^2H_{2m+3}-2p^3H_{2m+4}
  \quad\text{in }R.
\]

We now show that both terms vanish.  Since \(p>2m+6\), the even exponent \(2m+4\) satisfies \(0<2m+4<p-1\).  The usual power-sum identity in \(\mathbb F_p^\times\) gives
\[
  H_{2m+4}\equiv0\pmod p,
\]
and hence \(2p^3H_{2m+4}=0\) in \(R\).

For the odd exponent \(e=2m+3\), pair \(k\) with \(p-k\) modulo \(p^2\).  The binomial expansion of \((p-k)^{-e}\) gives
\[
  k^{-e}+(p-k)^{-e}\equiv -ep\,k^{-(e+1)}\pmod {p^2}.
\]
Here \(e+1=2m+4\), and the same finite-field power-sum cancellation shows that the right-hand side has total sum \(0\) modulo \(p^2\).  Since \(2\) is a unit modulo \(p^2\), we get
\[
  H_{2m+3}\equiv0\pmod {p^2}.
\]
Therefore \(p^2H_{2m+3}=0\) in \(R\).  Thus \(S_m(p)=0\) in \(R\).

It remains to pass from the residue sum to the numerator.  Let
\[
  e=2m+1,\qquad
  A_k=\binom{p-1}{k}^2\binom{p-1+k}{k}^2,\qquad
  D=\prod_{k=1}^{p-1} k^e.
\]
Then \(D\) is prime to \(p\), hence a unit in \(R\), and
\[
  \sum_{k=1}^{p-1}\frac{A_k}{k^e}
  =
  \frac{N}{D},
  \qquad
  N=\sum_{k=1}^{p-1}A_k\,\frac{D}{k^e}.
\]
Modulo \(p^4\), this identity gives
\[
  N=D\,S_m(p)=0.
\]
If the rational number \(N/D\) is reduced to lowest terms, its numerator is obtained from \(N\) by dividing by a factor of \(D\).  That factor is still a unit modulo \(p^4\).  Hence the numerator of the rational sum is also \(0\) modulo \(p^4\).  This numerator is exactly \(u_m(p-1)\), proving the congruence.

Finally, take \(E_m=\{0,1,\ldots,2m+6\}\).  If \(p\) is prime and \(p\notin E_m\), then \(p>2m+6\), so the congruence just proved applies.  This proves the finite-exception statement.
\end{proof}
""",
        "formal_verification": r"""
\section{Formal Verification}
The proof above is backed by a Lean 4 theorem in the AMRA library.  The main formal file proves the effective theorem and then provides the source-facing wrapper matching the raw FormalConjectures statement.

<<LEAN_BLOCK>>

The core Lean declarations used in the proof are:
\begin{itemize}
  \item \texttt{zmod\_hypergeometric\_summand\_expansion\_mod\_p4}, the binomial-summand reduction;
  \item \texttt{zmod\_hypergeometric\_sum\_vanish\_mod\_p4\_of\_large}, the inverse-power-sum vanishing step;
  \item \texttt{zmod\_u\_eq\_hypergeometric\_sum\_mod\_p4\_of\_large}, the transfer from the rational sum to the numerator;
  \item \texttt{general\_supercongruence\_source\_statement}, the final source-facing theorem.
\end{itemize}

The AMRA build report in the result bundle records a successful Lean invocation and zero counts for \texttt{sorry}, \texttt{admit}, \texttt{axiom}, and other placeholder markers in the target file.
""".replace("<<LEAN_BLOCK>>", lean_block),
        "scope": r"""
\section{Scope and Limitations}
\Cref{thm:a357513} is an eventual theorem.  It proves the finite-exception conjecture and gives an explicit exception set, but it does not determine the minimal exceptional set for each \(m\).  This distinction matters already because the OEIS entry records sharper behavior for special cases.

The source page separately marks the \(m=1\) case as proved by AlphaProof/FormalConjectures.  The present theorem is not a reproof only of that special case; it proves the general \(m\)-parameter statement for all sufficiently large primes relative to \(m\).

The provenance claim should remain cautious.  The OEIS page records the general statement as a conjecture, and the audit bundled with this manuscript did not locate a public proof of the general theorem in the indexed sources checked.  A stronger claim of absolute first priority should be made only after an independent final literature check.
""",
        "conclusion": r"""
\section{Conclusion}
We proved the generalized OEIS A357513 numerator supercongruence outside the explicit finite set \(E_m=\{0,1,\ldots,2m+6\}\).  The proof combines a direct mod-\(p^4\) expansion of the Ap\'ery-type binomial summand, standard inverse-power-sum cancellation, and a common-denominator transfer from a rational congruence to the numerator in lowest terms.  The final source-facing theorem is Lean verified in the AMRA library and packaged here by ARA for journal-style mathematical exposition.
""",
    }
    return MathManuscriptSpec(
        title=title,
        abstract=abstract,
        sections=sections,
        section_order=[
            "introduction",
            "related_work",
            "statement",
            "proof",
            "formal_verification",
            "scope",
            "conclusion",
        ],
        chinese_translations={},
        status_note="Lean-verified OEIS A357513 supercongruence",
        venue="mathematics journal pre-submission",
        references=A357513_REFERENCES,
    )


def _erdos866_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
) -> MathManuscriptSpec:
    """Load the claim-backed Erdős 866 manuscript source carried by its bundle."""

    return _source_backed_amra_spec(
        bundle_path,
        context=context,
        support_manifest=support_manifest,
        fallback_references=ERDOS866_REFERENCES,
    )


def _source_backed_amra_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
    fallback_references: str = REFERENCES,
) -> MathManuscriptSpec:
    """Load a complete, claim-gated manuscript source carried by an AMRA bundle."""

    source_dir = bundle_path / "manuscript_source"
    metadata = _read_json(source_dir / "manuscript_spec.json")
    section_order = [
        str(name) for name in metadata.get("section_order", [])
        if isinstance(name, str) and name.strip()
    ]
    sections = {
        name: (source_dir / "sections" / f"{name}.tex").read_text(encoding="utf-8")
        for name in section_order
    }
    for name, body in list(sections.items()):
        sections[name] = (
            body.replace("<<LEAN_BLOCK>>", _lean_metadata_block(support_manifest))
            .replace("<<EVIDENCE_BLOCK>>", _evidence_metadata_block(support_manifest))
        )
    translations_path = source_dir / "chinese_translations.json"
    translations = _read_json(translations_path) if translations_path.is_file() else {}
    abstract_path = source_dir / "abstract.tex"
    references_path = source_dir / "references.bib"
    math_commands_path = source_dir / "math_commands.tex"
    return MathManuscriptSpec(
        title=str(metadata.get("title") or "A Claim-Backed Mathematical Result"),
        abstract=(
            abstract_path.read_text(encoding="utf-8").strip()
            if abstract_path.is_file()
            else str(metadata.get("abstract") or "")
        ),
        sections=sections,
        section_order=section_order,
        chinese_translations={
            str(key): str(value)
            for key, value in translations.items()
            if isinstance(key, str) and isinstance(value, str)
        },
        status_note=str(metadata.get("status_note") or "claim-backed mathematical result"),
        venue=str(metadata.get("venue") or "mathematics journal pre-submission"),
        references=(
            references_path.read_text(encoding="utf-8")
            if references_path.is_file()
            else fallback_references
        ),
        math_commands=(
            math_commands_path.read_text(encoding="utf-8")
            if math_commands_path.is_file()
            else MATH_COMMANDS
        ),
    )


def _generic_amra_spec(
    bundle_path: Path,
    *,
    context: ClaimBackedDraftingContext,
    support_manifest: dict[str, Any],
    topic: str | None,
) -> MathManuscriptSpec:
    claims = context.allowed_claims
    target_theorems = support_manifest.get("target_theorems", [])
    first_claim = claims[0].get("claim", "") if claims else "A Lean-verified theorem was produced by AMRA."
    title = topic or "A Lean-Verified Formal-Math Result"
    abstract = (
        "We present a deterministic manuscript draft for an AMRA result bundle. "
        "The mathematical claim is limited to the Lean-verified declarations admitted by the ARA bundle gate. "
        f"The primary recorded claim is: {_latex_escape(first_claim)}"
    )
    theorem_lines = "\n".join(f"\\item \\texttt{{{_latex_escape(str(name))}}}" for name in target_theorems) or "\\item No target theorem recorded."
    sections = {
        "introduction": rf"""
\section{{Introduction}}
This manuscript is generated from an AMRA formal-math result bundle.  ARA uses only claims that pass bundle validation and the claim-backed drafting gate.  The central claim recorded by the bundle is:
\begin{{quote}}\small
{_latex_escape(first_claim)}
\end{{quote}}
""",
        "related_work": r"""
\section{Related Work}
The manuscript uses standard finite-mathematics terminology and cites the Lean ecosystem for the formal proof artifact \citep{deMoura2021lean,mathlib2020}.  Domain-specific literature should be filled in before submission, using the exact theorem provenance from the AMRA bundle and any source notes attached to the proof.
""",
        "method": rf"""
\section{{Method}}
The source of the citable claim is the formal support manifest generated from the AMRA bundle.  The verified Lean declarations are:
\begin{{itemize}}
{theorem_lines}
\end{{itemize}}
""",
        "proof": r"""
\section{Proof}
The natural-language proof should be expanded by the authors from the AMRA proof notes.  At this stage, the manuscript does not treat prose sketches as verified evidence; the Lean declarations are the formal proof boundary.
""",
        "experiments": rf"""
\section{{Formal Verification}}
{_lean_metadata_block(support_manifest)}
""",
        "discussion": r"""
\section{Scope and Limitations}
This draft is limited to the claims admitted by ARA's bundle and claim gates.  It should not cite blocked claims, unverified sketches, or private build paths as mathematical evidence.  Public release requires stable artifact provenance and final citation checks.
""",
        "conclusion": r"""
\section{Conclusion}
The ARA formal-math pipeline generated a deterministic manuscript workspace from the AMRA result bundle.  The next author-facing step is to expand the exposition while preserving the Lean-verified claim boundary.
""",
    }
    return MathManuscriptSpec(
        title=title,
        abstract=abstract,
        sections=sections,
        section_order=["introduction", "related_work", "method", "proof", "experiments", "discussion", "conclusion"],
        chinese_translations={},
        status_note="Lean-verified AMRA theorem",
    )


def _lean_metadata_block(support_manifest: dict[str, Any]) -> str:
    target_module = _path_arg(str(support_manifest.get("target_module") or "not recorded"))
    build_command = _path_arg(str(support_manifest.get("build_command") or "not recorded"))
    verification_status = _latex_escape(str(support_manifest.get("verification_status") or "unknown"))
    theorem_items = "\n".join(
        f"  \\item \\texttt{{{_latex_escape(str(name))}}}"
        for name in support_manifest.get("target_theorems", [])
    ) or "  \\item No target theorem recorded."
    build = support_manifest.get("build") if isinstance(support_manifest.get("build"), dict) else {}
    build_summary = _latex_escape(str(build.get("summary") or build.get("output_excerpt") or "No build summary recorded."))
    return rf"""
The target Lean module is:
\begin{{quote}}\footnotesize
\path{{{target_module}}}
\end{{quote}}
The target declarations are:
\begin{{itemize}}
{theorem_items}
\end{{itemize}}
The recorded build command is:
\begin{{quote}}\footnotesize
\path{{{build_command}}}
\end{{quote}}
The support manifest reports verification status \(\texttt{{{verification_status}}}\).  The build summary is:
\begin{{quote}}\small
{build_summary}
\end{{quote}}
"""


def _evidence_metadata_block(support_manifest: dict[str, Any]) -> str:
    claim_items = "\n".join(
        f"  \\item \\texttt{{{_latex_escape(str(claim.get('claim_id') or 'unnamed-claim'))}}}: "
        f"{_latex_escape(str(claim.get('status') or 'unknown'))}"
        for claim in support_manifest.get("allowed_claims", [])
        if isinstance(claim, dict)
    ) or "  \\item No claim passed the evidence gate."
    evidence_status = _latex_escape(str(support_manifest.get("claim_evidence_status") or "unknown"))
    formal_status = _latex_escape(str(support_manifest.get("verification_status") or "unknown"))
    return rf"""
The ARA evidence gate reports claim-evidence status
\(\texttt{{{evidence_status}}}\) and formal-verification status
\(\texttt{{{formal_status}}}\).  The admitted claims are:
\begin{{itemize}}
{claim_items}
\end{{itemize}}
The bundle's claim limitations remain part of the evidentiary boundary; an
admitted natural-language proof or independent internal QA record is not a
machine-checked proof and is not external peer review.
"""


def _lean_statement(support_manifest: dict[str, Any]) -> str:
    declarations = support_manifest.get("verified_declarations", [])
    for declaration in declarations:
        if isinstance(declaration, dict) and declaration.get("statement"):
            return str(declaration["statement"])
    names = support_manifest.get("target_theorems", [])
    return str(names[0]) if names else "Lean theorem statement not recorded"


def _write_reproducibility_statement(
    build_dir: Path,
    spec: MathManuscriptSpec,
    support_manifest: dict[str, Any],
) -> None:
    source_bundle = Path(str(support_manifest.get("source_bundle") or "result_bundle"))
    portable_bundle = source_bundle.name or "result_bundle"
    lines = [
        f"# Reproducibility Statement for {spec.title}",
        "",
        f"Source evidence bundle: `{portable_bundle}/` (repository-relative)",
        f"Claim evidence status: `{support_manifest.get('claim_evidence_status')}`",
        f"Formal verification status: `{support_manifest.get('verification_status')}`",
        "Admitted claim IDs: `"
        + ", ".join(
            str(claim.get("claim_id"))
            for claim in support_manifest.get("allowed_claims", [])
            if isinstance(claim, dict) and claim.get("claim_id")
        )
        + "`",
    ]
    if support_manifest.get("target_theorems"):
        lines.extend(
            [
                f"Lean target module: `{support_manifest.get('target_module')}`",
                f"Build command: `{support_manifest.get('build_command')}`",
                f"Target theorems: `{', '.join(map(str, support_manifest.get('target_theorems', [])))}`",
            ]
        )
    problem_url = support_manifest.get("problem_url")
    if problem_url:
        lines.insert(2, f"Problem/source record: `{problem_url}`")
    public_url = support_manifest.get("public_url")
    if public_url:
        lines.insert(2, f"Formal support package: `{public_url}`")
    _write_text(build_dir / "reproducibility_statement.md", "\n".join(lines).strip() + "\n")


def _write_contribution_information(
    build_dir: Path,
    spec: MathManuscriptSpec,
    support_manifest: dict[str, Any],
) -> None:
    formally_verified = support_manifest.get("verification_status") == "verified"
    if "mixed natural-language" in spec.status_note.lower():
        evidence_note = (
            "The manuscript contains both natural-language proofs and Lean-verified results. "
            "The evidence level of each claim is recorded in `formal_proof_support_manifest.json`; "
            "only claims explicitly marked as Lean verified are machine checked, and the remaining "
            "claims must not be represented as formally verified."
        )
    elif formally_verified:
        evidence_note = (
            "The citable mathematical claim is restricted to the Lean declarations recorded in "
            "`formal_proof_support_manifest.json`."
        )
    else:
        evidence_note = (
            "The citable mathematical claims are restricted to the claims admitted by ARA's bundle and "
            "claim-evidence gates. The bundle records natural-language proofs, source audits, computation, "
            "and internal QA at their stated evidence levels; none is represented as Lean verification or "
            "external peer review."
        )
    text = (
        "# Contribution Information\n\n"
        f"This manuscript presents a {spec.status_note}. {evidence_note}\n\n"
        f"Claim evidence status: `{support_manifest.get('claim_evidence_status')}`.\n"
        f"Formal verification status: `{support_manifest.get('verification_status')}`.\n"
    )
    _write_text(build_dir / "contribution_information.md", text)


def _copy_formal_manuscript_artifacts(
    *,
    build_dir: Path,
    formal_dir: Path,
    archive: Path,
    chinese_result: dict[str, str | None],
) -> dict[str, str]:
    copies: dict[str, Path] = {
        "main.v1.tex": build_dir / "main.tex",
        "references.v1.bib": build_dir / "references.bib",
        "formal_proof_support_manifest.v1.json": build_dir / "formal_proof_support_manifest.json",
        "paper_validation_report.v1.json": build_dir / "paper_validation_report.json",
        "generic_topvenue_preflight_review.v1.json": build_dir / "generic_topvenue_preflight_review.json",
        "math_structural_preflight_review.v1.json": build_dir / "math_structural_preflight_review.json",
        "reproducibility_statement.v1.md": build_dir / "reproducibility_statement.md",
        "contribution_information.v1.md": build_dir / "contribution_information.md",
        "source_archive.v1.zip": archive,
        "chinese_companion_manifest.v1.json": build_dir / "chinese_companion_manifest.json",
    }
    if (build_dir / "formal_artifact_review_packet.md").exists():
        copies["formal_artifact_review_packet.v1.md"] = build_dir / "formal_artifact_review_packet.md"
    if (build_dir / "main.zh.md").exists():
        copies["main.zh.v1.md"] = build_dir / "main.zh.md"
    if (build_dir / "main.zh.tex").exists():
        copies["main.zh.v2.tex"] = build_dir / "main.zh.tex"
    if (build_dir / "main.pdf").exists():
        copies["main.v2.pdf"] = build_dir / "main.pdf"
    chinese_pdf = chinese_result.get("chinese_pdf_path")
    if chinese_pdf and Path(chinese_pdf).is_file():
        copies["main.zh.v3.pdf"] = Path(chinese_pdf)
    copied: dict[str, str] = {}
    for name, source in copies.items():
        if source.exists():
            destination = formal_dir / name
            shutil.copy2(source, destination)
            copied[name] = str(destination)
    return copied


def _run(command: list[str], cwd: Path, *, timeout: int) -> dict[str, Any]:
    if not shutil.which(command[0]):
        return {
            "command": command,
            "returncode": None,
            "skipped": True,
            "reason": f"missing executable: {command[0]}",
            "stdout_tail": "",
            "stderr_tail": "",
        }
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command,
            "returncode": None,
            "timed_out": True,
            "stdout_tail": (exc.stdout or "")[-3000:] if isinstance(exc.stdout, str) else "",
            "stderr_tail": (exc.stderr or "")[-3000:] if isinstance(exc.stderr, str) else "",
        }
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout_tail": completed.stdout[-3000:],
        "stderr_tail": completed.stderr[-3000:],
    }


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    _write_text(path, json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def _relative_or_absolute(root: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _relative_or_none(root: Path, path: Path) -> str | None:
    if not path.exists():
        return None
    return _relative_or_absolute(root, path)


def _optional_string(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _first_string(items: list[Any], key: str) -> str | None:
    for item in items:
        if isinstance(item, dict):
            value = _optional_string(item.get(key))
            if value:
                return value
    return None


def _latex_escape(text: str) -> str:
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
    return "".join(replacements.get(ch, ch) for ch in str(text))


def _verb_safe(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(text)).replace("|", "/").strip()
    return cleaned.encode("ascii", "backslashreplace").decode("ascii")


def _verbatim_safe(text: str) -> str:
    return str(text).replace("\r\n", "\n").strip().encode("ascii", "backslashreplace").decode("ascii")


def _path_arg(text: str) -> str:
    return str(text).replace("{", "(").replace("}", ")")
