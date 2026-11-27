import json
from pathlib import Path

from ara.shared_fs import ProjectFS
from ara.agents.submission import SubmissionAgent
from ara.tools.author_info import load_author_profile
from ara.tools.submission_targeting import build_submission_plan


class DummyLLM:
    pass


def _write_minimal_paper(project: ProjectFS) -> Path:
    paper_dir = project.root / "writing" / "paper"
    (paper_dir / "sections").mkdir(parents=True, exist_ok=True)
    (paper_dir / "figures").mkdir(parents=True, exist_ok=True)
    project.write_text(
        "writing/paper/main.tex",
        r"""\documentclass{article}
\title{A Local Girth Bound for Induced Trees}
\author{}
\begin{document}
\maketitle
\begin{abstract}
We prove a theorem in graph theory.
\end{abstract}
\input{sections/introduction}
\input{sections/related_work}
\input{sections/method}
\input{sections/discussion}
\input{sections/conclusion}
\bibliography{references}
\end{document}
""",
    )
    for section in ("introduction", "related_work", "method", "discussion", "conclusion"):
        project.write_text(
            f"writing/paper/sections/{section}.tex",
            "\\section{%s} This theorem concerns graph theory, girth, and a proof." % section.title(),
        )
    project.write_text("writing/paper/math_commands.tex", "")
    project.write_text("writing/paper/references.bib", "@article{a,title={A},author={A},journal={J},year={2024}}")
    return paper_dir


def test_load_author_profile_from_basic_info(tmp_path):
    info_dir = tmp_path / "basic_info"
    info_dir.mkdir()
    (info_dir / "basic_info.md").write_text(
        "\n".join(
            [
                "- 姓名：陈智鹏",
                "- 所在单位：上海电机学院电子信息学院",
                "- 邮箱：chenzhipeng@sdju.edu.cn",
                "- 英文资助表述：This work was supported by X.",
            ]
        ),
        encoding="utf-8",
    )

    profile = load_author_profile(info_dir)

    assert profile.name_en == "Zhipeng Chen"
    assert "Shanghai Dianji University" in profile.affiliation_en
    assert profile.email == "chenzhipeng@sdju.edu.cn"
    assert "136" not in json.dumps(profile.to_dict(), ensure_ascii=False)


def test_submission_plan_matches_math_paper_to_sci_journal(tmp_path):
    project = ProjectFS(str(tmp_path), "demo-submission-plan")
    paper_dir = _write_minimal_paper(project)

    plan = build_submission_plan(
        paper_dir=paper_dir,
        revision_summary={"best_score": 6.4},
        cfg={"submission": {"current_date": "2026-05-25"}},
    )

    assert plan["paper_type"] == "mathematics"
    assert plan["primary_venue"]["venue_type"] == "journal"
    assert plan["primary_venue"]["sci_indexed"] is True
    assert plan["conference_candidates"] == []


def test_submission_agent_writes_recommendations_and_adapted_latex(tmp_path):
    project = ProjectFS(str(tmp_path), "demo-submission-agent")
    _write_minimal_paper(project)
    project.write_json("writing/revisions/status.json", {"best_score": 6.2})
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "submission": {"download_templates": False, "current_date": "2026-05-25"},
    }
    agent = SubmissionAgent(DummyLLM(), project, cfg)

    result = agent.run()

    assert result["status"] == "completed"
    assert Path(result["submission_report_path"]).exists()
    assert Path(result["adapted_main_tex_path"]).exists()
    adapted = Path(result["adapted_main_tex_path"]).read_text(encoding="utf-8")
    assert "Zhipeng Chen" in adapted
    assert "Shanghai Dianji University" in adapted
