from pathlib import Path

from ara.tools.chinese_companion import build_formal_chinese_companion


def test_formal_chinese_companion_writes_markdown_and_tex(tmp_path: Path):
    paper = tmp_path / "paper"
    sections = paper / "sections"
    sections.mkdir(parents=True)
    (paper / "main.tex").write_text(
        r"""
\title{Reliable Reasoning}
\begin{abstract}
We study calibrated acceptance.
\end{abstract}
\input{sections/introduction}
\input{sections/method}
""",
        encoding="utf-8",
    )
    (sections / "introduction.tex").write_text(
        r"\section{Introduction} We introduce $x+y$ and cite \cref{thm:main}.",
        encoding="utf-8",
    )
    (sections / "method.tex").write_text(
        r"\section{Method} We define the method.",
        encoding="utf-8",
    )

    result = build_formal_chinese_companion(
        paper,
        translator=lambda label, text: f"中文-{label}-{text[:12]}",
        latex_compiler=None,
    )

    assert Path(result["chinese_markdown_path"]).is_file()
    assert Path(result["chinese_tex_path"]).is_file()
    assert result["chinese_pdf_path"] is None
    markdown = Path(result["chinese_markdown_path"]).read_text(encoding="utf-8")
    assert "中文-title" in markdown
    assert "## 引言" in markdown
    assert "## 方法" in markdown
    tex = Path(result["chinese_tex_path"]).read_text(encoding="utf-8")
    assert r"\crefname{theorem}{定理}{定理}" in tex
    assert r"\textbackslash{}" not in tex
    assert r"$x+y$" in tex
