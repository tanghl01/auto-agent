import json
import zipfile
from pathlib import Path

from ara.tools.topvenue_review import (
    RequiredFormsSupport,
    RevisionStrategyBuilder,
    SubmissionPackageBuilder,
    TopVenueReviewSimulator,
)


def test_topvenue_review_simulation_archives_private_pointer_only(tmp_path: Path):
    manuscript = tmp_path / "main.tex"
    manuscript.write_text(
        r"""
\begin{abstract}
We study a compact benchmark.
\end{abstract}
\section{Introduction}
The paper makes a bounded claim.
\section{Method}
We define the method.
\section{Experiments}
We report a result but omit baselines.
""",
        encoding="utf-8",
    )

    result = TopVenueReviewSimulator().simulate_to_workspace(
        manuscript,
        project_name="demo paper",
        workspaces_root=tmp_path / "workspaces",
        venue="NeurIPS",
    )

    assert result["content_included"] is False
    assert result["summary"]["reviewer_count"] == 3
    assert result["private_workspace"]["content_included"] is False
    serialized = json.dumps(result)
    assert "omit baselines" not in serialized

    pointer = result["artifact_pointer"]
    review_path = Path(result["private_workspace"]["private_workspace"]) / pointer["workspace_relative_path"]
    review = json.loads(review_path.read_text(encoding="utf-8"))
    assert review["venue"] == "NeurIPS"
    assert review["content_included"] is True
    assert review["score_metadata"]["score_kind"] == "deterministic_pipeline_self_review_preflight"
    assert review["score_metadata"]["not_external_peer_review"] is True
    assert any("baseline" in item.lower() for item in review["required_changes"])


def test_topvenue_review_expands_latex_inputs_before_diagnostics(tmp_path: Path):
    sections = tmp_path / "sections"
    sections.mkdir()
    (sections / "introduction.tex").write_text(
        r"\section{Introduction} The paper states a bounded contribution against prior work.",
        encoding="utf-8",
    )
    (sections / "method.tex").write_text(
        r"\section{Method} We define the method with seeds, code, hyperparameters, and protocol.",
        encoding="utf-8",
    )
    (sections / "experiments.tex").write_text(
        r"\section{Experiments} We compare against baselines and report bootstrap confidence intervals.",
        encoding="utf-8",
    )
    manuscript = tmp_path / "main.tex"
    manuscript.write_text(
        r"""
\begin{abstract}
We study a compact benchmark.
\end{abstract}
\input{sections/introduction}
\input{sections/method}
\input{sections/experiments}
\section{Discussion}
We include limitations and scope boundaries.
""",
        encoding="utf-8",
    )

    review = TopVenueReviewSimulator().simulate(manuscript, venue="NeurIPS")

    assert review["diagnostics"]["sections"]["introduction"] is True
    assert review["diagnostics"]["sections"]["method"] is True
    assert review["diagnostics"]["sections"]["experiments"] is True
    assert review["diagnostics"]["signals"]["has_baseline"] is True
    assert review["diagnostics"]["signals"]["has_statistics"] is True


def test_revision_strategy_builds_private_rebuttal_plan(tmp_path: Path):
    review = TopVenueReviewSimulator().simulate(
        "\\section{Introduction} Claim. \\section{Experiments} Result.",
        venue="ICML",
    )

    result = RevisionStrategyBuilder().build_to_workspace(
        review,
        project_name="strategy-demo",
        workspaces_root=tmp_path / "workspaces",
        venue="ICML",
    )

    assert result["status"] == "strategy_ready"
    assert result["content_included"] is False
    roles = {pointer["role"] for pointer in result["artifact_pointers"]}
    assert roles == {"revision_strategy", "rebuttal_strategy"}

    workspace = Path(result["private_workspace"]["private_workspace"])
    strategy_pointer = next(pointer for pointer in result["artifact_pointers"] if pointer["role"] == "revision_strategy")
    strategy = json.loads((workspace / strategy_pointer["workspace_relative_path"]).read_text(encoding="utf-8"))
    assert strategy["revision_plan"]["priority_order"]
    assert strategy["rebuttal_strategy"]["response_points"]


def test_submission_package_builder_writes_zip_checklist_and_forms_privately(tmp_path: Path):
    paper = tmp_path / "paper.pdf"
    source = tmp_path / "source.zip"
    paper.write_bytes(b"%PDF demo")
    source.write_bytes(b"source")

    builder = SubmissionPackageBuilder("submission-demo", workspaces_root=tmp_path / "workspaces")
    result = builder.build_package(
        venue="ACL",
        artifacts={
            "paper_pdf": paper,
            "source_archive": source,
            "anonymity": True,
        },
        forms_metadata={
            "ethics_statement": "No human subjects data.",
            "limitations": "Scope is benchmark-limited.",
            "responsible_nlp_checklist": "Completed internally.",
        },
    )

    assert result["status"] == "built"
    assert result["content_included"] is False
    assert result["missing_required"] == []
    roles = {pointer["role"] for pointer in result["artifact_pointers"]}
    assert {"submission_zip", "submission_checklist", "required_forms"} <= roles

    workspace = Path(result["private_workspace"]["private_workspace"])
    zip_pointer = next(pointer for pointer in result["artifact_pointers"] if pointer["role"] == "submission_zip")
    zip_path = workspace / zip_pointer["workspace_relative_path"]
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert "paper_pdf/paper.pdf" in names
    assert "source_archive/source.zip" in names
    assert "submission_checklist.json" in names
    assert "required_forms.json" in names


def test_required_forms_are_venue_specific():
    forms = RequiredFormsSupport()
    assert "responsible_nlp_checklist" in forms.required_forms("ACL")
    assert "impact_statement" in forms.required_forms("ICML")
