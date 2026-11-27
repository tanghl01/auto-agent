"""Submission-target selection and LaTeX-template adaptation helpers."""

from __future__ import annotations

import json
import re
import shutil
import urllib.error
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from ara.tools.author_info import AuthorProfile, load_author_profile


SUBMISSION_SCHEMA_VERSION = "ara.manuscript_private.submission_targeting.v1"


@dataclass(frozen=True)
class Venue:
    name: str
    venue_type: str
    fields: tuple[str, ...]
    sci_indexed: bool = False
    sci_quartile: int | None = None
    ccf_rank: str | None = None
    deadline: str | None = None
    homepage: str = ""
    template_url: str = ""
    template_family: str = "generic"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


JOURNAL_CATALOG: tuple[Venue, ...] = (
    Venue(
        name="Applicable Analysis and Discrete Mathematics",
        venue_type="journal",
        fields=("mathematics", "discrete_mathematics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=2,
        homepage="https://pefmath.etf.bg.ac.rs/",
        template_family="generic",
        notes="2Q stretch target for strong discrete mathematics manuscripts.",
    ),
    Venue(
        name="Journal of Combinatorial Theory Series B",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=2,
        homepage="https://www.sciencedirect.com/journal/journal-of-combinatorial-theory-series-b",
        template_url="https://mirrors.ctan.org/macros/latex/contrib/elsarticle.zip",
        template_family="elsarticle",
        notes="Very selective; use only for major combinatorics or graph theory results.",
    ),
    Venue(
        name="Combinatorica",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=2,
        homepage="https://www.springer.com/journal/493",
        template_family="springer",
        notes="Very selective; current short notes usually need substantial expansion.",
    ),
    Venue(
        name="Journal of Graph Theory",
        venue_type="journal",
        fields=("mathematics", "graph_theory", "discrete_mathematics"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://onlinelibrary.wiley.com/journal/10970118",
        template_family="generic",
        notes="Strong graph theory fit.",
    ),
    Venue(
        name="European Journal of Combinatorics",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://www.sciencedirect.com/journal/european-journal-of-combinatorics",
        template_url="https://mirrors.ctan.org/macros/latex/contrib/elsarticle.zip",
        template_family="elsarticle",
        notes="Good fit for polished combinatorics/graph theory contributions.",
    ),
    Venue(
        name="Graphs and Combinatorics",
        venue_type="journal",
        fields=("mathematics", "graph_theory", "combinatorics"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://www.springer.com/journal/373",
        template_family="springer",
        notes="Realistic graph theory journal target.",
    ),
    Venue(
        name="Discussiones Mathematicae Graph Theory",
        venue_type="journal",
        fields=("mathematics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://www.discuss.wmie.uz.zgora.pl/",
        template_family="generic",
        notes="Good fit for concise graph-theoretic proof notes.",
    ),
    Venue(
        name="AKCE International Journal of Graphs and Combinatorics",
        venue_type="journal",
        fields=("mathematics", "graph_theory", "combinatorics"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://www.tandfonline.com/journals/uakc20",
        template_family="generic",
        notes="Good fit for graph theory and combinatorics notes.",
    ),
    Venue(
        name="SIAM Journal on Discrete Mathematics",
        venue_type="journal",
        fields=("mathematics", "applied_mathematics", "discrete_mathematics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=3,
        homepage="https://www.siam.org/publications/siam-journals/siam-journal-on-discrete-mathematics/",
        template_family="siam",
        notes="Selective applied/discrete mathematics target.",
    ),
    Venue(
        name="Discrete Mathematics",
        venue_type="journal",
        fields=("mathematics", "discrete_mathematics", "graph_theory", "combinatorics"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://www.sciencedirect.com/journal/discrete-mathematics",
        template_url="https://mirrors.ctan.org/macros/latex/contrib/elsarticle.zip",
        template_family="elsarticle",
        notes="Broad and realistic fallback for discrete mathematics manuscripts.",
    ),
    Venue(
        name="Electronic Journal of Combinatorics",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://www.combinatorics.org/",
        template_family="generic",
        notes="Open combinatorics venue; verify current indexing before submission.",
    ),
    Venue(
        name="Electronic Journal of Graph Theory and Applications",
        venue_type="journal",
        fields=("mathematics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://www.ejgta.org/",
        template_family="generic",
        notes="Good fallback for graph theory notes and counterexamples.",
    ),
    Venue(
        name="Journal of Combinatorics",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://www.intlpress.com/site/pub/pages/journals/items/joc/_home/_main/",
        template_family="generic",
        notes="Fallback for concise combinatorics manuscripts.",
    ),
    Venue(
        name="Australasian Journal of Combinatorics",
        venue_type="journal",
        fields=("mathematics", "combinatorics", "graph_theory"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://ajc.maths.uq.edu.au/",
        template_family="generic",
        notes="Fallback for concise graph theory and combinatorics notes.",
    ),
    Venue(
        name="Examples and Counterexamples",
        venue_type="journal",
        fields=("mathematics", "counterexample", "graph_theory"),
        sci_indexed=True,
        sci_quartile=4,
        homepage="https://www.sciencedirect.com/journal/examples-and-counterexamples",
        template_url="https://mirrors.ctan.org/macros/latex/contrib/elsarticle.zip",
        template_family="elsarticle",
        notes="Best suited to compact counterexample manuscripts.",
    ),
)


FALLBACK_CONFERENCE_CATALOG: tuple[Venue, ...] = (
    Venue(
        name="ICLR 2027",
        venue_type="conference",
        fields=("machine_learning", "artificial_intelligence", "computer_science"),
        ccf_rank="B",
        deadline="2026-09-25",
        homepage="https://iclr.cc/",
        template_family="openreview",
        notes="Deadline is a planning placeholder; verify official OpenReview dates before submission.",
    ),
    Venue(
        name="AAAI 2027",
        venue_type="conference",
        fields=("artificial_intelligence", "computer_science"),
        ccf_rank="A",
        deadline="2026-08-15",
        homepage="https://aaai.org/conference/aaai/",
        template_family="aaai",
        notes="Deadline is a planning placeholder; verify official call-for-papers dates.",
    ),
    Venue(
        name="KDD 2027",
        venue_type="conference",
        fields=("data_mining", "machine_learning", "computer_science"),
        ccf_rank="A",
        deadline="2026-08-08",
        homepage="https://kdd.org/kdd2027/",
        template_family="acm",
        template_url="https://www.acm.org/binaries/content/assets/publications/consolidated-tex-template/acmart-primary.zip",
        notes="Use only for data mining / empirical CS manuscripts; verify official deadline.",
    ),
)

CCF_DEADLINES_RAW_BASE = "https://raw.githubusercontent.com/ccfddl/ccf-deadlines/main"
CCF_DEADLINE_FILES = (
    "conference/AI/aaai.yml",
    "conference/AI/iclr.yml",
    "conference/AI/icml.yml",
    "conference/AI/ijcai.yml",
    "conference/AI/nips.yml",
    "conference/AI/acl.yml",
    "conference/AI/emnlp.yml",
    "conference/DB/sigkdd.yml",
    "conference/DB/sigir.yml",
    "conference/DB/www.yml",
    "conference/SC/ccs.yml",
    "conference/SC/uss.yml",
    "conference/SC/ndss.yml",
    "conference/SE/icse.yml",
    "conference/SE/fse.yml",
    "conference/CT/lics.yml",
    "conference/CT/stoc.yml",
)


def build_submission_plan(
    *,
    paper_dir: str | Path,
    revision_summary: dict[str, Any] | None = None,
    cfg: dict[str, Any] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Build a submission recommendation plan for a revised manuscript."""

    config = cfg or {}
    paper_path = Path(paper_dir)
    manuscript_text = _read_manuscript_text(paper_path)
    paper_type = infer_paper_type(manuscript_text, config)
    score = infer_quality_score(revision_summary, paper_path)
    target = target_level_for_score(score)
    today = today or _configured_today(config)

    journals = rank_journals(paper_type, target, manuscript_text)
    conferences = rank_conferences(paper_type, target, today, config)
    primary = choose_primary_venue(paper_type, journals, conferences)
    author = load_author_profile(_basic_info_dir(config))

    return {
        "schema_version": SUBMISSION_SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "paper_dir": str(paper_path.resolve()),
        "paper_type": paper_type,
        "quality_score": score,
        "target_level": target,
        "date_checked": today.isoformat(),
        "selection_policy": (
            "Journals are restricted to SCI/SCIE-indexed catalog entries. "
            "Conferences are restricted to CCF A/B/C entries with deadlines on or after date_checked. "
            "Conference deadline records must be re-verified against official CFP pages before submission."
        ),
        "primary_venue": primary.to_dict() if primary else None,
        "journal_candidates": [venue.to_dict() for venue in journals],
        "conference_candidates": [venue.to_dict() for venue in conferences],
        "author_profile": author.to_dict(),
    }


def infer_paper_type(manuscript_text: str, cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg or {}
    forced = str(cfg.get("submission", {}).get("paper_type") or "").strip().lower()
    if forced:
        return forced
    text = manuscript_text.lower()
    if any(token in text for token in ("\\begin{proof}", " theorem", "conjecture", "girth", "graph theory", "lean")):
        return "mathematics"
    if any(token in text for token in ("dataset", "benchmark", "baseline", "neural", "model", "experiment")):
        return "computer_science"
    return "general_science"


def infer_quality_score(revision_summary: dict[str, Any] | None, paper_dir: Path) -> float:
    for source in (revision_summary or {}, _read_revision_status(paper_dir)):
        for key in ("best_score", "final_score", "overall", "average_overall"):
            value = source.get(key) if isinstance(source, dict) else None
            if isinstance(value, (int, float)):
                return float(value)
    return 6.0


def target_level_for_score(score: float) -> dict[str, Any]:
    if score >= 8.0:
        return {"sci_quartile": 1, "ccf_rank": "A", "label": "top"}
    if score >= 7.0:
        return {"sci_quartile": 2, "ccf_rank": "B", "label": "strong"}
    if score >= 6.0:
        return {"sci_quartile": 3, "ccf_rank": "C", "label": "realistic"}
    return {"sci_quartile": 4, "ccf_rank": "C", "label": "safe"}


def rank_journals(paper_type: str, target: dict[str, Any], manuscript_text: str) -> list[Venue]:
    target_q = int(target.get("sci_quartile") or 3)
    fields = _paper_fields(paper_type, manuscript_text)
    candidates = [
        venue
        for venue in JOURNAL_CATALOG
        if venue.sci_indexed and venue.sci_quartile is not None and _field_overlap(fields, venue.fields)
    ]

    def key(venue: Venue) -> tuple[int, int, str]:
        assert venue.sci_quartile is not None
        distance = abs(venue.sci_quartile - target_q)
        stretch_bonus = 0 if venue.sci_quartile <= target_q else 1
        return (distance, stretch_bonus, venue.name)

    return sorted(candidates, key=key)[:8]


def rank_conferences(
    paper_type: str,
    target: dict[str, Any],
    today: date,
    cfg: dict[str, Any] | None = None,
) -> list[Venue]:
    if paper_type == "mathematics":
        return []
    fields = _paper_fields(paper_type, "")
    target_rank = str(target.get("ccf_rank") or "C").upper()
    catalog = [
        *_load_configured_conferences(cfg or {}),
        *_load_live_ccf_conferences(today, cfg or {}),
    ]
    if not catalog:
        catalog = list(FALLBACK_CONFERENCE_CATALOG)
    upcoming = []
    for venue in catalog:
        if venue.venue_type != "conference" or not venue.ccf_rank:
            continue
        if not _field_overlap(fields, venue.fields):
            continue
        deadline = _parse_date(venue.deadline)
        if deadline is None or deadline < today:
            continue
        upcoming.append(venue)

    rank_order = {"A": 0, "B": 1, "C": 2}
    target_rank_idx = rank_order.get(target_rank, 2)
    upcoming.sort(key=lambda venue: (abs(rank_order.get(str(venue.ccf_rank).upper(), 2) - target_rank_idx), venue.deadline or "", venue.name))
    return upcoming[:8]


def choose_primary_venue(paper_type: str, journals: list[Venue], conferences: list[Venue]) -> Venue | None:
    if paper_type == "mathematics":
        return journals[0] if journals else None
    return (conferences or journals)[0] if (conferences or journals) else None


def download_template(venue: Venue, output_dir: str | Path, *, enabled: bool = True, timeout: int = 25) -> dict[str, Any]:
    """Download the venue template when a direct template URL is known."""

    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "venue": venue.name,
        "template_family": venue.template_family,
        "template_url": venue.template_url,
        "download_enabled": enabled,
        "downloaded": False,
        "template_dir": str(target_dir.resolve()),
        "error": None,
    }
    if not enabled or not venue.template_url:
        return report

    archive_path = target_dir / "template_download"
    try:
        with urllib.request.urlopen(venue.template_url, timeout=timeout) as response:
            archive_path.write_bytes(response.read())
        report["downloaded"] = True
        report["archive_path"] = str(archive_path.resolve())
        if zipfile.is_zipfile(archive_path):
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(target_dir / "template")
            report["extracted_dir"] = str((target_dir / "template").resolve())
    except (urllib.error.URLError, TimeoutError, OSError, zipfile.BadZipFile) as exc:
        report["error"] = f"{exc.__class__.__name__}: {exc}"
    return report


def adapt_latex_for_venue(
    *,
    paper_dir: str | Path,
    venue: Venue,
    output_dir: str | Path,
    author: AuthorProfile | None = None,
) -> dict[str, Any]:
    """Create a best-effort venue-formatted LaTeX submission directory."""

    source_dir = Path(paper_dir)
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    author = author or load_author_profile()

    for name in ("sections", "figures"):
        src = source_dir / name
        if src.is_dir():
            shutil.copytree(src, target_dir / name, dirs_exist_ok=True)
    for name in ("references.bib", "math_commands.tex"):
        src = source_dir / name
        if src.is_file():
            shutil.copy2(src, target_dir / name)

    title, abstract = extract_title_abstract(source_dir / "main.tex")
    main_tex = build_venue_main_tex(venue, title=title, abstract=abstract, author=author)
    (target_dir / "main.tex").write_text(main_tex, encoding="utf-8")
    report = {
        "venue": venue.name,
        "template_family": venue.template_family,
        "adapted_dir": str(target_dir.resolve()),
        "main_tex_path": str((target_dir / "main.tex").resolve()),
        "copied_sections": (target_dir / "sections").is_dir(),
        "copied_figures": (target_dir / "figures").is_dir(),
        "notes": (
            "This is a best-effort LaTeX adaptation. Before submission, compare against the "
            "downloaded official template and journal author instructions."
        ),
    }
    (target_dir / "venue_adaptation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def build_venue_main_tex(venue: Venue, *, title: str, abstract: str, author: AuthorProfile) -> str:
    family = venue.template_family
    if family == "elsarticle":
        return rf"""\documentclass[preprint,12pt]{{elsarticle}}
\usepackage{{amsmath,amssymb,amsthm,mathtools}}
\usepackage{{graphicx,booktabs,hyperref,cleveref}}
\input{{math_commands.tex}}
\graphicspath{{{{figures/}}}}

\journal{{{_latex_escape(venue.name)}}}

\begin{{document}}
\begin{{frontmatter}}
\title{{{_latex_escape(title)}}}
\author[sdju]{{{_latex_escape(author.name_en)}}}
\ead{{{_latex_escape(author.email)}}}
\affiliation[sdju]{{organization={{{_latex_escape(author.affiliation_en)}}}, addressline={{{_latex_escape(author.address_en)}}}}}
\begin{{abstract}}
{abstract}
\end{{abstract}}
\end{{frontmatter}}

\IfFileExists{{sections/introduction.tex}}{{\input{{sections/introduction}}}}{{}}
\IfFileExists{{sections/related_work.tex}}{{\input{{sections/related_work}}}}{{}}
\IfFileExists{{sections/preliminaries.tex}}{{\input{{sections/preliminaries}}}}{{}}
\IfFileExists{{sections/method.tex}}{{\input{{sections/method}}}}{{}}
\IfFileExists{{sections/experiments.tex}}{{\input{{sections/experiments}}}}{{}}
\IfFileExists{{sections/proof.tex}}{{\input{{sections/proof}}}}{{}}
\IfFileExists{{sections/sharpness.tex}}{{\input{{sections/sharpness}}}}{{}}
\IfFileExists{{sections/formalization.tex}}{{\input{{sections/formalization}}}}{{}}
\IfFileExists{{sections/discussion.tex}}{{\input{{sections/discussion}}}}{{}}
\IfFileExists{{sections/conclusion.tex}}{{\input{{sections/conclusion}}}}{{}}

\bibliographystyle{{elsarticle-num}}
\bibliography{{references}}
\end{{document}}
"""
    return rf"""\documentclass[11pt]{{article}}
\usepackage[T1]{{fontenc}}
\usepackage[utf8]{{inputenc}}
\usepackage{{amsmath,amssymb,amsthm,mathtools}}
\usepackage{{graphicx,booktabs,hyperref,cleveref}}
\input{{math_commands.tex}}
\graphicspath{{{{figures/}}}}

\title{{{_latex_escape(title)}}}
\author{{{author.latex_author()}}}
\date{{}}

\begin{{document}}
\maketitle

\begin{{abstract}}
{abstract}
\end{{abstract}}

\IfFileExists{{sections/introduction.tex}}{{\input{{sections/introduction}}}}{{}}
\IfFileExists{{sections/related_work.tex}}{{\input{{sections/related_work}}}}{{}}
\IfFileExists{{sections/preliminaries.tex}}{{\input{{sections/preliminaries}}}}{{}}
\IfFileExists{{sections/method.tex}}{{\input{{sections/method}}}}{{}}
\IfFileExists{{sections/experiments.tex}}{{\input{{sections/experiments}}}}{{}}
\IfFileExists{{sections/proof.tex}}{{\input{{sections/proof}}}}{{}}
\IfFileExists{{sections/sharpness.tex}}{{\input{{sections/sharpness}}}}{{}}
\IfFileExists{{sections/formalization.tex}}{{\input{{sections/formalization}}}}{{}}
\IfFileExists{{sections/discussion.tex}}{{\input{{sections/discussion}}}}{{}}
\IfFileExists{{sections/conclusion.tex}}{{\input{{sections/conclusion}}}}{{}}

\bibliographystyle{{plain}}
\bibliography{{references}}
\end{{document}}
"""


def render_submission_markdown(plan: dict[str, Any]) -> str:
    primary = plan.get("primary_venue") or {}
    lines = [
        "# 投稿目标推荐",
        "",
        f"- 论文类型：`{plan.get('paper_type')}`",
        f"- 当前质量分：`{plan.get('quality_score')}`",
        f"- 匹配档次：SCI `{plan.get('target_level', {}).get('sci_quartile')}` 区 / CCF `{plan.get('target_level', {}).get('ccf_rank')}`",
        f"- 检查日期：`{plan.get('date_checked')}`",
        "",
        "## 首选目标",
        "",
    ]
    if primary:
        lines.extend(
            [
                f"- 名称：`{primary.get('name')}`",
                f"- 类型：`{primary.get('venue_type')}`",
                f"- SCI 分区：`{primary.get('sci_quartile') or ''}`",
                f"- CCF 等级：`{primary.get('ccf_rank') or ''}`",
                f"- 截稿日期：`{primary.get('deadline') or ''}`",
                f"- 官网：{primary.get('homepage') or ''}",
                f"- 说明：{primary.get('notes') or ''}",
            ]
        )
    else:
        lines.append("未找到合适首选目标。")

    lines.extend(["", "## 期刊候选", "", "| 期刊 | SCI 分区 | 说明 |", "| --- | ---: | --- |"])
    for venue in plan.get("journal_candidates", []):
        lines.append(f"| `{venue.get('name')}` | {venue.get('sci_quartile') or ''} | {venue.get('notes') or ''} |")

    lines.extend(["", "## 会议候选", "", "| 会议 | CCF | 截稿日期 | 说明 |", "| --- | --- | --- | --- |"])
    conferences = plan.get("conference_candidates", [])
    if conferences:
        for venue in conferences:
            lines.append(
                f"| `{venue.get('name')}` | {venue.get('ccf_rank') or ''} | {venue.get('deadline') or ''} | {venue.get('notes') or ''} |"
            )
    else:
        lines.append("| 无 |  |  | 当前论文类型或日期过滤后没有合适 CCF 会议目标。 |")

    lines.extend(
        [
            "",
            "## 注意事项",
            "",
            "- 期刊候选限制为 SCI/SCIE 目录中的目标；正式投稿前仍需核对单位认可的最新版分区。",
            "- 会议候选限制为 CCF A/B/C，并过滤掉检查日期之前已截稿的会议；正式投稿前必须核对官方 CFP。",
            "- 已生成首选目标的 LaTeX 适配目录，但投稿前仍应逐条比对期刊或会议的官方模板说明。",
        ]
    )
    return "\n".join(lines) + "\n"


def extract_title_abstract(main_tex_path: Path) -> tuple[str, str]:
    if not main_tex_path.is_file():
        return "Untitled Manuscript", ""
    text = main_tex_path.read_text(encoding="utf-8", errors="ignore")
    title = _first_latex_arg(text, "title") or "Untitled Manuscript"
    abstract_match = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", text, flags=re.DOTALL)
    abstract = abstract_match.group(1).strip() if abstract_match else ""
    return title, abstract


def _read_manuscript_text(paper_dir: Path) -> str:
    parts = []
    for path in [paper_dir / "main.tex", *sorted((paper_dir / "sections").glob("*.tex"))]:
        if path.is_file():
            parts.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(parts)


def _read_revision_status(paper_dir: Path) -> dict[str, Any]:
    project_root = paper_dir.parent.parent if paper_dir.name == "paper" else paper_dir.parent
    for rel in ("writing/revisions/status.json", "writing/revisions/best_checkpoint.json"):
        path = project_root / rel
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
    return {}


def _paper_fields(paper_type: str, manuscript_text: str) -> tuple[str, ...]:
    text = manuscript_text.lower()
    if paper_type == "mathematics":
        fields = ["mathematics"]
        if "graph" in text or "girth" in text:
            fields.extend(["graph_theory", "discrete_mathematics", "combinatorics"])
        if "counterexample" in text:
            fields.append("counterexample")
        return tuple(fields)
    if paper_type == "computer_science":
        fields = ["computer_science"]
        if "learning" in text or "model" in text:
            fields.extend(["machine_learning", "artificial_intelligence"])
        if "data" in text:
            fields.append("data_mining")
        return tuple(fields)
    return ("mathematics", "computer_science")


def _field_overlap(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    return bool(set(left) & set(right))


def _configured_today(cfg: dict[str, Any]) -> date:
    value = str(cfg.get("submission", {}).get("current_date") or "").strip()
    parsed = _parse_date(value)
    return parsed or date.today()


def _basic_info_dir(cfg: dict[str, Any]) -> str | Path | None:
    return (
        cfg.get("author_info", {}).get("basic_info_dir")
        or cfg.get("manuscript_private", {}).get("basic_info_dir")
        or "/home/biostar/work/basic_info"
    )


def _load_configured_conferences(cfg: dict[str, Any]) -> list[Venue]:
    raw = cfg.get("submission", {}).get("ccf_conferences", [])
    venues = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            venues.append(
                Venue(
                    name=str(item.get("name") or ""),
                    venue_type="conference",
                    fields=tuple(item.get("fields") or ("computer_science",)),
                    ccf_rank=str(item.get("ccf_rank") or "C").upper(),
                    deadline=str(item.get("deadline") or ""),
                    homepage=str(item.get("homepage") or ""),
                    template_url=str(item.get("template_url") or ""),
                    template_family=str(item.get("template_family") or "generic"),
                    notes=str(item.get("notes") or "Configured CCF conference."),
                )
            )
    return [venue for venue in venues if venue.name]


def _load_live_ccf_conferences(today: date, cfg: dict[str, Any]) -> list[Venue]:
    submission_cfg = cfg.get("submission", {})
    if submission_cfg.get("live_ccf_deadlines_enabled", True) is False:
        return []
    timeout = int(submission_cfg.get("live_deadline_timeout_seconds", 8))
    files = submission_cfg.get("ccf_deadline_files") or CCF_DEADLINE_FILES
    if not isinstance(files, (list, tuple)):
        return []

    try:
        import yaml  # type: ignore
    except Exception:
        return []

    venues: list[Venue] = []
    for rel_path in files:
        rel_path = str(rel_path).strip()
        if not rel_path:
            continue
        url = f"{CCF_DEADLINES_RAW_BASE}/{rel_path}"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
            payload = yaml.safe_load(raw)
        except Exception:
            continue
        entries = payload if isinstance(payload, list) else [payload]
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or "").strip()
            rank = entry.get("rank") if isinstance(entry.get("rank"), dict) else {}
            ccf_rank = str(rank.get("ccf") or "").upper()
            if ccf_rank not in {"A", "B", "C"}:
                continue
            future = _nearest_future_conference(entry, today)
            if not future:
                continue
            deadline, conf = future
            venues.append(
                Venue(
                    name=f"{title} {conf.get('year')}" if conf.get("year") else title,
                    venue_type="conference",
                    fields=_ccf_fields_for_path(rel_path),
                    ccf_rank=ccf_rank,
                    deadline=deadline.isoformat(),
                    homepage=str(conf.get("link") or ""),
                    template_family=_template_family_for_conference(title),
                    template_url=_template_url_for_conference(title),
                    notes=(
                        "Live CCF deadline record loaded from ccfddl/ccf-deadlines; "
                        "verify against the official CFP before submission."
                    ),
                )
            )
    return venues


def _nearest_future_conference(entry: dict[str, Any], today: date) -> tuple[date, dict[str, Any]] | None:
    best: tuple[date, dict[str, Any]] | None = None
    confs = entry.get("confs") if isinstance(entry.get("confs"), list) else []
    for conf in confs:
        if not isinstance(conf, dict):
            continue
        timelines = conf.get("timeline") if isinstance(conf.get("timeline"), list) else []
        for item in timelines:
            if not isinstance(item, dict):
                continue
            deadline_text = str(item.get("deadline") or item.get("abstract_deadline") or "").strip()
            deadline = _parse_date(deadline_text)
            if deadline is None or deadline < today:
                continue
            if best is None or deadline < best[0]:
                best = (deadline, conf)
    return best


def _ccf_fields_for_path(rel_path: str) -> tuple[str, ...]:
    if "/AI/" in rel_path:
        return ("computer_science", "artificial_intelligence", "machine_learning")
    if "/DB/" in rel_path:
        return ("computer_science", "data_mining", "machine_learning")
    if "/SC/" in rel_path:
        return ("computer_science", "security")
    if "/SE/" in rel_path:
        return ("computer_science", "software_engineering")
    if "/CT/" in rel_path:
        return ("computer_science", "theory")
    return ("computer_science",)


def _template_family_for_conference(title: str) -> str:
    title = title.upper()
    if title in {"SIGKDD", "SIGIR", "WWW", "CCS"}:
        return "acm"
    if title in {"AAAI"}:
        return "aaai"
    if title in {"ICLR", "ICML", "NIPS", "NEURIPS"}:
        return "openreview"
    return "generic"


def _template_url_for_conference(title: str) -> str:
    family = _template_family_for_conference(title)
    if family == "acm":
        return "https://www.acm.org/binaries/content/assets/publications/consolidated-tex-template/acmart-primary.zip"
    return ""


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _first_latex_arg(text: str, command: str) -> str | None:
    match = re.search(rf"\\{re.escape(command)}\{{(.+?)\}}", text, flags=re.DOTALL)
    return match.group(1).strip() if match else None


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


__all__ = [
    "FALLBACK_CONFERENCE_CATALOG",
    "JOURNAL_CATALOG",
    "SUBMISSION_SCHEMA_VERSION",
    "Venue",
    "adapt_latex_for_venue",
    "build_submission_plan",
    "choose_primary_venue",
    "download_template",
    "infer_paper_type",
    "rank_conferences",
    "rank_journals",
    "render_submission_markdown",
    "target_level_for_score",
]
