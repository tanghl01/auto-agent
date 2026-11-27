from pathlib import Path
import sys
import json

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ara.tools.paper_artifact_validator import PaperArtifactValidator


def _write_png(path: Path, size: tuple[int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "white").save(path)


def _write_edge_touched_png(path: Path, size: tuple[int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", size, "white")
    for x in range(size[0]):
        for y in range(4):
            image.putpixel((x, y), (0, 0, 0))
    image.save(path)


class DummyFigureTextAuditor:
    def __init__(self, results: dict[str, dict]):
        self.results = results
        self.backend = "dummy"
        self.model = "dummy-vision"
        self.max_images_per_paper = 8

    def is_available(self) -> bool:
        return True

    def audit_figure(self, image_path: str | Path, context: str | None = None) -> dict:
        path = Path(image_path)
        result = self.results.get(path.name)
        if result is None:
            return {
                "figure": path.name,
                "path": str(path),
                "status": "clean",
                "summary": "No issue",
                "issues": [],
                "model": self.model,
                "error": None,
            }
        return {
            "figure": path.name,
            "path": str(path),
            "model": self.model,
            "error": None,
            **result,
        }

    def audit_diagram_origin(self, image_path: str | Path, context: str | None = None) -> dict:
        path = Path(image_path)
        return {
            "figure": path.name,
            "path": str(path),
            "status": "likely_paperbanana_gemini",
            "confidence": "high",
            "summary": "Visually matches PaperBanana+Gemini style.",
            "visual_evidence": ["rich grouped academic layout"],
            "issues": [],
            "model": self.model,
            "error": None,
        }


def test_audit_manuscript_style_flags_discussion_headings_and_missing_result_figures(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    (paper_dir / "sections").mkdir(parents=True)
    (paper_dir / "figures").mkdir(parents=True)

    (paper_dir / "sections" / "discussion.tex").write_text(
        "\\section{Discussion}\n\\paragraph{Practical Implications.} Text.\n",
        encoding="utf-8",
    )
    (paper_dir / "sections" / "experiments.tex").write_text(
        "\\section{Experiments}\n"
        "\\begin{figure}[t]\n"
        "\\includegraphics[width=\\linewidth]{experiment_setup.png}\n"
        "\\end{figure}\n",
        encoding="utf-8",
    )
    _write_png(paper_dir / "figures" / "experiment_setup.png", (1536, 1024))

    report = PaperArtifactValidator().audit_manuscript_style(paper_dir)

    assert report["discussion_mini_heading_count"] == 1
    assert report["has_result_figure"] is False
    assert any("mini-headings" in issue for issue in report["issues"])
    assert any("does not reference any result figure" in issue for issue in report["issues"])


def test_audit_manuscript_style_flags_revision_language_and_low_resolution_result_figures(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    (paper_dir / "sections").mkdir(parents=True)
    (paper_dir / "figures").mkdir(parents=True)

    (paper_dir / "sections" / "discussion.tex").write_text(
        "\\section{Discussion}\nThe revised paper now makes a narrower claim.\n",
        encoding="utf-8",
    )
    (paper_dir / "sections" / "experiments.tex").write_text(
        "\\section{Experiments}\n"
        "\\begin{figure}[t]\n"
        "\\includegraphics[width=\\linewidth]{quality_by_task.png}\n"
        "\\end{figure}\n",
        encoding="utf-8",
    )
    _write_png(paper_dir / "figures" / "quality_by_task.png", (1400, 800))

    report = PaperArtifactValidator().audit_manuscript_style(paper_dir)

    assert len(report["revision_process_language_hits"]) == 1
    assert report["result_figure_refs"] == ["quality_by_task.png"]
    assert report["low_resolution_referenced_figures"][0]["figure"] == "quality_by_task.png"
    assert any("revision-process wording" in issue for issue in report["issues"])


def test_audit_manuscript_style_flags_suspicious_figure_text(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    (paper_dir / "sections").mkdir(parents=True)
    (paper_dir / "figures").mkdir(parents=True)

    (paper_dir / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "\\includegraphics{experiment_setup.png}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    (paper_dir / "sections" / "discussion.tex").write_text("\\section{Discussion}\nClean text.\n", encoding="utf-8")
    (paper_dir / "sections" / "experiments.tex").write_text(
        "\\section{Experiments}\n"
        "\\includegraphics{quality_by_task.png}\n",
        encoding="utf-8",
    )
    _write_png(paper_dir / "figures" / "experiment_setup.png", (1536, 1024))
    _write_png(paper_dir / "figures" / "quality_by_task.png", (2200, 1400))

    auditor = DummyFigureTextAuditor(
        {
            "experiment_setup.png": {
                "status": "issues_found",
                "summary": "Detected a likely misspelling in the diagram title.",
                "issues": [
                    {
                        "observed_text": "Experimnt Pipeline",
                        "suggested_text": "Experiment Pipeline",
                        "reason": "misspelling",
                        "confidence": "high",
                    }
                ],
            }
        }
    )
    report = PaperArtifactValidator(figure_text_auditor=auditor).audit_manuscript_style(paper_dir)

    assert report["figure_text_audit"]["issue_count"] == 1
    assert report["figure_text_issue_figures"][0]["figure"] == "experiment_setup.png"
    assert report["figure_text_issue_figures"][0]["issues"][0]["suggested_text"] == "Experiment Pipeline"
    assert any("suspicious in-image English text" in issue for issue in report["issues"])


def test_validate_figure_layout_flags_edge_clipped_result_figures(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True)
    _write_edge_touched_png(figures_dir / "quality_by_task.png", (3200, 2400))
    _write_png(figures_dir / "mechanism_diagnostics.png", (3200, 2400))

    report = PaperArtifactValidator().validate_figure_layout(paper_dir)

    assert report["ok"] is False
    assert any("content touching the top edge" in issue for issue in report["issues"])


def test_diagram_provenance_accepts_visual_inference_without_sidecar(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    (paper_dir / "figures").mkdir(parents=True)
    _write_png(paper_dir / "figures" / "system_architecture.png", (1600, 1000))
    _write_png(paper_dir / "figures" / "experiment_setup.png", (1600, 1000))

    validator = PaperArtifactValidator(figure_text_auditor=DummyFigureTextAuditor({}))
    report = validator.audit_diagram_provenance(paper_dir)

    assert report["ok"] is True
    assert report["requires_regeneration"] is False
    assert all(
        item["provenance_status"] == "visual_inferred_paperbanana_gemini"
        for item in report["diagrams"]
    )


def test_diagram_provenance_accepts_paperbanana_gpt_image_sidecar(tmp_path: Path) -> None:
    paper_dir = tmp_path / "paper"
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True)
    for figure in PaperArtifactValidator.REQUIRED_DIAGRAMS:
        image_path = figures_dir / figure
        _write_png(image_path, (1600, 1000))
        Path(str(image_path) + PaperArtifactValidator.SIDE_CAR_SUFFIX).write_text(
            json.dumps(
                {
                    "backend": "paperbanana",
                    "provider": "openai",
                    "main_model_name": "gemini-3.1-pro-preview",
                    "image_model_name": "gpt-image-2",
                }
            ),
            encoding="utf-8",
        )

    validator = PaperArtifactValidator(
        cfg={
            "diagram_stack": {
                "paperbanana_main_model_name": "gemini-3.1-pro-preview",
                "paperbanana_image_model_name": "gpt-image-2",
            }
        }
    )
    report = validator.audit_diagram_provenance(paper_dir)

    assert report["ok"] is True
    assert all(item["provenance_status"] == "sidecar_verified" for item in report["diagrams"])
