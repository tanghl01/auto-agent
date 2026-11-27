"""Chinese companion manuscript generation for formal papers."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable


Translator = Callable[[str, str], str]


SECTION_LABELS = {
    "abstract": "摘要",
    "introduction": "引言",
    "related_work": "相关工作",
    "preliminaries": "预备知识",
    "proof": "证明",
    "corollaries": "推论",
    "formalization": "Lean 形式化",
    "sharpness": "尖锐性与进一步方向",
    "method": "方法",
    "experiments": "实验",
    "discussion": "讨论",
    "ethics": "伦理与影响",
    "conclusion": "结论",
}


def build_formal_chinese_companion(
    paper_dir: str | Path,
    *,
    translator: Translator,
    latex_compiler: str | None = "xelatex",
) -> dict[str, str | None]:
    """Write a Chinese markdown/LaTeX companion for a formal manuscript.

    The companion is stored next to the English manuscript. PDF compilation is
    best-effort because Chinese TeX stacks vary by machine; markdown and TeX are
    always emitted.
    """

    root = Path(paper_dir)
    main_tex = root / "main.tex"
    if not main_tex.is_file():
        raise FileNotFoundError(f"Missing formal manuscript main.tex: {main_tex}")

    main_text = main_tex.read_text(encoding="utf-8", errors="replace")
    title = _extract_braced(main_text, "title") or "Untitled Manuscript"
    abstract = _extract_environment(main_text, "abstract") or ""
    section_paths = _section_paths(root, main_text)
    sections = [
        (path.stem, _strip_section_heading(path.read_text(encoding="utf-8", errors="replace")))
        for path in section_paths
        if path.is_file()
    ]

    translated_title = _translate_or_fallback(translator, "title", title)
    translated_abstract = _translate_or_fallback(translator, "abstract", abstract)
    translated_sections = [
        (name, _translate_or_fallback(translator, name, body))
        for name, body in sections
    ]

    markdown = _render_markdown(
        title=translated_title,
        abstract=translated_abstract,
        sections=translated_sections,
    )
    tex = _render_tex(
        title=translated_title,
        abstract=translated_abstract,
        sections=translated_sections,
        include_bibliography=(root / "references.bib").is_file(),
    )

    md_path = root / "main.zh.md"
    tex_path = root / "main.zh.tex"
    md_path.write_text(markdown, encoding="utf-8")
    tex_path.write_text(tex, encoding="utf-8")
    pdf_path = _compile_pdf(tex_path, latex_compiler)
    return {
        "chinese_markdown_path": str(md_path),
        "chinese_tex_path": str(tex_path),
        "chinese_pdf_path": str(pdf_path) if pdf_path else None,
    }


def _translate_or_fallback(translator: Translator, label: str, text: str) -> str:
    cleaned = _normalize_text(text)
    if not cleaned:
        return ""
    try:
        translated = _normalize_text(translator(label, cleaned))
    except Exception:
        translated = ""
    if translated:
        return _preserve_latex_fragments(cleaned, translated)
    return f"【机器翻译待补】\n\n{cleaned}"


def _preserve_latex_fragments(source: str, translated: str) -> str:
    """Keep essential mathematical LaTeX fragments if the translator drops them."""

    fragments: list[str] = []
    patterns = (
        r"\$\$[\s\S]*?\$\$",
        r"\$[^$\n]+\$",
        r"\\\[[\s\S]*?\\\]",
        r"\\begin\{(?:equation|align|align\*|gather|gather\*)\}[\s\S]*?\\end\{(?:equation|align|align\*|gather|gather\*)\}",
        r"\\(?:cref|Cref|cite|citep|citet)\{[^}]+\}",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, source):
            fragment = match.group(0)
            if fragment not in translated and fragment not in fragments:
                fragments.append(fragment)
    if not fragments:
        return translated
    return translated.rstrip() + "\n\n" + " ".join(fragments)


def _extract_braced(text: str, command: str) -> str | None:
    match = re.search(rf"\\{re.escape(command)}\{{([\s\S]*?)\}}", text)
    return _normalize_text(match.group(1)) if match else None


def _extract_environment(text: str, environment: str) -> str | None:
    match = re.search(
        rf"\\begin\{{{re.escape(environment)}\}}([\s\S]*?)\\end\{{{re.escape(environment)}\}}",
        text,
    )
    return _normalize_text(match.group(1)) if match else None


def _section_paths(root: Path, main_text: str) -> list[Path]:
    paths: list[Path] = []
    for match in re.finditer(r"\\(?:input|include)\{([^}]+)\}", main_text):
        raw = match.group(1).strip()
        if not raw.startswith("sections/"):
            continue
        path = root / raw
        if not path.suffix:
            path = path.with_suffix(".tex")
        try:
            path.resolve().relative_to(root.resolve())
        except ValueError:
            continue
        if path not in paths:
            paths.append(path)
    return paths


def _strip_section_heading(text: str) -> str:
    return _normalize_text(re.sub(r"\\section\*?\{[^}]+\}", "", text, count=1))


def _normalize_text(text: str) -> str:
    text = str(text or "").replace("\r\n", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _render_markdown(
    *,
    title: str,
    abstract: str,
    sections: list[tuple[str, str]],
) -> str:
    lines = [
        f"# {title}",
        "",
        "## 摘要",
        "",
        abstract,
        "",
    ]
    for name, body in sections:
        lines.extend([f"## {SECTION_LABELS.get(name, name)}", "", body, ""])
    return "\n".join(lines).strip() + "\n"


def _render_tex(
    *,
    title: str,
    abstract: str,
    sections: list[tuple[str, str]],
    include_bibliography: bool = False,
) -> str:
    lines = [
        r"\documentclass[11pt]{ctexart}",
        r"\usepackage{amsmath,amssymb,amsthm,mathtools}",
        r"\usepackage[margin=1.15in]{geometry}",
        r"\usepackage[numbers]{natbib}",
        r"\usepackage{xurl}",
        r"\usepackage[colorlinks=true,linkcolor=blue,citecolor=blue,urlcolor=blue]{hyperref}",
        r"\usepackage[nameinlink,capitalize,noabbrev]{cleveref}",
        r"\usepackage{microtype}",
        "",
        r"\newtheorem{theorem}{定理}",
        r"\newtheorem{lemma}[theorem]{引理}",
        r"\newtheorem{corollary}[theorem]{推论}",
        r"\newtheorem{proposition}[theorem]{命题}",
        r"\newtheorem{remark}[theorem]{注}",
        "",
        r"\crefname{theorem}{定理}{定理}",
        r"\Crefname{theorem}{定理}{定理}",
        r"\crefname{lemma}{引理}{引理}",
        r"\Crefname{lemma}{引理}{引理}",
        r"\crefname{corollary}{推论}{推论}",
        r"\Crefname{corollary}{推论}{推论}",
        r"\crefname{proposition}{命题}{命题}",
        r"\Crefname{proposition}{命题}{命题}",
        r"\crefname{remark}{注}{注}",
        r"\Crefname{remark}{注}{注}",
        "",
        r"\newcommand{\tree}{\operatorname{tree}}",
        r"\newcommand{\girth}{\operatorname{girth}}",
        r"\newcommand{\dist}{\operatorname{dist}}",
        r"\newcommand{\ind}{\operatorname{ind}}",
        r"\newcommand{\ceil}[1]{\left\lceil #1 \right\rceil}",
        r"\newcommand{\N}{\operatorname{N}}",
        r"\newcommand{\V}{\operatorname{V}}",
        r"\newcommand{\DeltaG}{\Delta(G)}",
        "",
        r"\title{" + _latex_escape(title) + "}",
        r"\author{}",
        r"\date{}",
        r"\begin{document}",
        r"\maketitle",
        r"\begin{abstract}",
        _latex_body(abstract),
        r"\end{abstract}",
        "",
    ]
    for name, body in sections:
        lines.extend([
            r"\section{" + _latex_escape(SECTION_LABELS.get(name, name)) + "}",
            _latex_body(body),
            "",
        ])
    if include_bibliography:
        lines.extend([
            r"\bibliographystyle{plainnat}",
            r"\bibliography{references}",
            "",
        ])
    lines.append(r"\end{document}")
    return "\n".join(lines) + "\n"


def _latex_body(text: str) -> str:
    """Return translated manuscript body while preserving embedded LaTeX.

    Translation output for mathematical papers commonly contains display math,
    theorem environments, citations, URLs, and verbatim Lean snippets. Escaping
    the entire body makes the generated TeX unreadable, so we preserve LaTeX and
    only normalize Markdown-style fenced code blocks into verbatim blocks.
    """

    lines: list[str] = []
    in_fence = False
    for line in _normalize_text(text).splitlines():
        if line.strip().startswith("```"):
            lines.append(r"\begin{verbatim}" if not in_fence else r"\end{verbatim}")
            in_fence = not in_fence
            continue
        lines.append(line)
    if in_fence:
        lines.append(r"\end{verbatim}")
    return "\n".join(lines)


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
    return "".join(replacements.get(char, char) for char in str(text))


def _compile_pdf(tex_path: Path, compiler: str | None) -> Path | None:
    if not compiler or not shutil.which(compiler):
        return None
    first = subprocess.run(
        [compiler, "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
        cwd=str(tex_path.parent),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if first.returncode != 0:
        return None
    aux_path = tex_path.with_suffix(".aux")
    if aux_path.is_file() and shutil.which("bibtex"):
        aux_text = aux_path.read_text(encoding="utf-8", errors="replace")
        if r"\citation" in aux_text:
            subprocess.run(
                ["bibtex", tex_path.stem],
                cwd=str(tex_path.parent),
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
    for _ in range(2):
        result = subprocess.run(
            [compiler, "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=str(tex_path.parent),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if result.returncode != 0:
            return None
    pdf_path = tex_path.with_suffix(".pdf")
    return pdf_path if pdf_path.is_file() else None
