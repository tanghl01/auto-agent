"""Build a page-anchored Markdown reader for the user-provided Mann (2005) PDF."""

from __future__ import annotations

import json
import re
from pathlib import Path

import fitz


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "mann2005.pdf"
OUTPUT = ROOT / "mann2005_reader"
TRANSLATIONS = ROOT / "mann2005_translations.json"

HEADER_PATTERNS = (
    "Avinoam Mann",
    "The number of generators of finite p-groups",
    "The number of generators of ﬁnite p-groups",
    "J. Group Theory 8 (2005)",
)
FOOTER_PATTERNS = (
    "Brought to you by",
    "Authenticated",
    "Download Date",
)


def normalize(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    joined = " ".join(lines)
    joined = re.sub(r"\s+", " ", joined)
    return joined.strip()


def skip_block(page: int, bbox: tuple[float, float, float, float], text: str) -> bool:
    y0 = bbox[1]
    if y0 > 630:
        return True
    if any(marker in text for marker in FOOTER_PATTERNS):
        return True
    if y0 < 70 and any(text.startswith(marker) for marker in HEADER_PATTERNS):
        return True
    if page > 1 and re.fullmatch(r"\d+", text):
        return True
    return False


def block_type(text: str) -> str:
    if re.match(r"^\d+\s+[A-Z]", text):
        return "heading"
    if re.match(r"^(Theorem|Corollary|Proposition|Lemma|Remark)\b", text):
        return "heading"
    if len(text) < 90 and not text.endswith((".", ":", ";")):
        return "note"
    return "paragraph"


def main() -> None:
    translations = (
        json.loads(TRANSLATIONS.read_text(encoding="utf-8"))
        if TRANSLATIONS.exists()
        else {}
    )
    doc = fitz.open(SOURCE)
    blocks: list[dict[str, object]] = []
    pages: list[dict[str, object]] = []
    current_section = "Introduction"
    order = 0

    for page_index, page in enumerate(doc, start=1):
        page_ids: list[str] = []
        raw_blocks = sorted(
            page.get_text("blocks"),
            key=lambda item: (round(item[1], 1), round(item[0], 1)),
        )
        for raw in raw_blocks:
            bbox = tuple(round(float(value), 2) for value in raw[:4])
            original = normalize(raw[4])
            if not original or skip_block(page_index, bbox, original):
                continue
            if match := re.match(r"^(\d+\s+.+)$", original):
                current_section = match.group(1)
            order += 1
            block_id = f"S{order:03d}"
            translation = str(translations.get(block_id, "")).strip()
            blocks.append(
                {
                    "id": block_id,
                    "page": page_index,
                    "type": block_type(original),
                    "order": order,
                    "section": current_section,
                    "original_text": original,
                    "translation": translation,
                    "bbox": list(bbox),
                    "confidence": "high",
                    "refs": [],
                    "insert_after": block_id,
                }
            )
            page_ids.append(block_id)
        pages.append({"page": page_index, "block_ids": page_ids})

    source_map = {
        "paper": {
            "title": "The number of generators of finite p-groups",
            "author": "Avinoam Mann",
            "venue": "Journal of Group Theory 8 (2005), 317–337",
            "doi": "10.1515/jgth.2005.8.3.317",
            "source_type": "pdf",
            "source_format": "pdf-text",
            "language": "en",
            "source_path": "../mann2005.pdf",
            "source_sha256": "0a37f6fc56436046feb0485fe44897b1f9d08c705b2a1474c06fa21676a2bc30",
            "pages": doc.page_count,
        },
        "blocks": blocks,
        "pages": pages,
        "figures": [],
        "glossary": [
            {
                "term": "power-closed p-group",
                "translation": "幂闭 p-群（逐 section 定义）",
                "note": "Mann requires products of p-th powers to remain p-th powers in every section.",
            },
            {
                "term": "section",
                "translation": "截面（子群的商群）",
                "note": "A section is a quotient H/N with N normal in H and H a subgroup.",
            },
            {
                "term": "monotone p-group",
                "translation": "单调 p-群",
                "note": "Generator rank does not increase when passing to a subgroup.",
            },
            {
                "term": "powerful p-group",
                "translation": "强力 p-群",
                "note": "Keep distinct from power-closed.",
            },
            {
                "term": "raw square-value set",
                "translation": "原始平方值集",
                "note": "Terminology of the KOU-21.137 manuscript, not Mann's notation.",
            },
        ],
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "assets").mkdir(exist_ok=True)
    (OUTPUT / "source_map.json").write_text(
        json.dumps(source_map, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    markdown = [
        "# Mann (2005): full-paper anchored reader",
        "",
        "- **Paper:** Avinoam Mann, “The number of generators of finite p-groups”",
        "- **Venue:** *Journal of Group Theory* 8 (2005), 317–337",
        "- **DOI:** <https://doi.org/10.1515/jgth.2005.8.3.317>",
        "- **Source:** user-provided 21-page selectable-text PDF",
        "- **Mode:** comparison-oriented draft reader; every extractable block is indexed",
        "",
        "## Page index",
        "",
        " | ".join(f"[p.{page}](#page-{page})" for page in range(1, doc.page_count + 1)),
        "",
        "## Terminology ledger",
        "",
        "| Canonical term | 中文 | Decision |",
        "|---|---|---|",
        "| power-closed p-group | 幂闭 p-群（逐 section 定义） | Do not equate with one-group raw-value closure. |",
        "| section | 截面（子群的商群） | Use Mann's subgroup-quotient quantifier. |",
        "| monotone p-group | 单调 p-群 | Keep separate from power-closed. |",
        "| powerful p-group | 强力 p-群 | Keep separate from power-closed. |",
        "| raw square-value set | 原始平方值集 | KOU manuscript terminology. |",
        "",
    ]
    for page in pages:
        markdown.extend([f'<a id="page-{page["page"]}"></a>', f'## Page {page["page"]}', ""])
        for block_id in page["block_ids"]:
            block = blocks[int(block_id[1:]) - 1]
            translation = block["translation"] or (
                "_[中文逐段翻译待补；原文、页码、边界框和稳定块号已完整保留。]_"
            )
            markdown.extend(
                [
                    f'<a id="{block_id}"></a>',
                    f'**Source:** p.{block["page"]} {block_id}',
                    "",
                    f'**Original:** {block["original_text"]}',
                    "",
                    f"**中文:** {translation}",
                    "",
                ]
            )
    markdown.extend(
        [
            "## 阅读提示",
            "",
            "本 reader 的源文地图覆盖全部 21 页。与 KOU-21.137 的直接比较见",
            "[comparison_with_kou21137.md](comparison_with_kou21137.md)。",
            "",
            "PDF 中没有可提取的图或表，因此 `assets/` 为空；公式保留 PDF 文本层",
            "的字符编码，个别关系符号存在字体映射失真，比较时以 PDF 页面为准。",
            "",
        ]
    )
    (OUTPUT / "paper.md").write_text("\n".join(markdown), encoding="utf-8")

    missing = [block["id"] for block in blocks if not block["translation"]]
    notes = [
        "# Translation and extraction notes",
        "",
        f"- Source format: selectable-text PDF (`pdf-text`), {doc.page_count} pages.",
        f"- Extracted source blocks: {len(blocks)}.",
        f"- Blocks with Chinese translation: {len(blocks) - len(missing)}.",
        f"- Blocks still marked pending: {len(missing)}.",
        "- No figures or tables were detected by `pdfimages -list`; `assets/` is intentionally empty.",
        "- The publisher font encoding maps some mathematical glyphs imperfectly in the text layer",
        "  (for example parentheses and relation symbols). Page images in `mann2005.pdf` are the",
        "  controlling source whenever an extracted formula is ambiguous.",
        "- The current task is theorem-overlap comparison. Relevant blocks are translated and",
        "  discussed first; the full source map is retained so later translation can use the same IDs.",
        "",
    ]
    (OUTPUT / "translation_notes.md").write_text("\n".join(notes), encoding="utf-8")


if __name__ == "__main__":
    main()
