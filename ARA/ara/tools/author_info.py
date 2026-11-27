"""Author-profile extraction for formal manuscript generation."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


DEFAULT_BASIC_INFO_DIR = Path("/home/biostar/work/basic_info")


@dataclass(frozen=True)
class AuthorProfile:
    """Minimal author metadata safe to place in a manuscript."""

    name_cn: str = "陈智鹏"
    name_en: str = "Zhipeng Chen"
    affiliation_cn: str = "上海电机学院电子信息学院"
    affiliation_en: str = "School of Electronic and Information Engineering, Shanghai Dianji University"
    email: str = "chenzhipeng@sdju.edu.cn"
    address_cn: str = "上海市浦东新区水华路300号，201306"
    address_en: str = "No. 300 Shuihua Road, Pudong New Area, Shanghai 201306, China"
    funding_en: str = "This work was supported by the National Natural Science Foundation of China (Grant No. 62501380)."
    funding_cn: str = "本工作得到国家自然科学基金（项目编号：62501380）资助。"
    source_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def latex_author(self) -> str:
        return (
            f"{_latex_escape(self.name_en)}\\\\\n"
            f"{_latex_escape(self.affiliation_en)}\\\\\n"
            f"{_latex_escape(self.address_en)}\\\\\n"
            f"\\texttt{{{_latex_escape(self.email)}}}"
        )


def load_author_profile(basic_info_dir: str | Path | None = None) -> AuthorProfile:
    """Load a best-effort author profile from the local basic_info directory.

    The source directory may contain broad personal records, so this helper only
    extracts fields suitable for publication metadata: name, affiliation, email,
    address, and funding statement. It deliberately ignores phone numbers and
    other private administrative fields.
    """

    root = Path(basic_info_dir).expanduser() if basic_info_dir else DEFAULT_BASIC_INFO_DIR
    candidates = [
        root / "basic_info.md",
        root / "陈智鹏基本信息与教学科研资料汇总.md",
        root / "agentslabs_org_records.json",
    ]
    texts: list[tuple[Path, str]] = []
    for path in candidates:
        if path.is_file():
            texts.append((path, path.read_text(encoding="utf-8", errors="ignore")))

    if not texts:
        return AuthorProfile(source_path=None)

    combined = "\n".join(text for _, text in texts)
    source_path = str(texts[0][0])

    name_cn = _first_match(combined, [r"姓名[：|]\s*([^|\n]+)", r"负责人[：：]\s*([^，,\n]+)"]) or "陈智鹏"
    email = _first_match(combined, [r"邮箱[：:]\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+)", r"邮件地址[：:]\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+)"]) or "chenzhipeng@sdju.edu.cn"
    affiliation_cn = (
        _first_match(combined, [r"所在单位[：|]\s*([^|\n]+)", r"单位[：:]\s*([^\n]+)"])
        or "上海电机学院电子信息学院"
    )
    address_cn = _first_match(combined, [r"地址[：:]\s*([^\n]+)"]) or "上海市浦东新区水华路300号，201306"
    funding_en = (
        _first_match(combined, [r"英文资助表述[：:]\s*([^\n]+)"])
        or AuthorProfile.funding_en
    )
    funding_cn = (
        _first_match(combined, [r"中文资助表述[：:]\s*([^\n]+)"])
        or AuthorProfile.funding_cn
    )

    affiliation_en = _affiliation_en(affiliation_cn)
    return AuthorProfile(
        name_cn=name_cn.strip(),
        name_en=_name_en(name_cn),
        affiliation_cn=affiliation_cn.strip(),
        affiliation_en=affiliation_en,
        email=email.strip(),
        address_cn=address_cn.strip(),
        address_en=AuthorProfile.address_en,
        funding_en=funding_en.strip(),
        funding_cn=funding_cn.strip(),
        source_path=source_path,
    )


def write_author_profile(path: str | Path, profile: AuthorProfile) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def _first_match(text: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            value = match.group(1).strip().strip("|").strip()
            if value:
                return value
    return None


def _name_en(name_cn: str) -> str:
    if "陈智鹏" in name_cn:
        return "Zhipeng Chen"
    return "Zhipeng Chen"


def _affiliation_en(affiliation_cn: str) -> str:
    if "人工智能学院" in affiliation_cn:
        return "School of Artificial Intelligence, Shanghai Dianji University"
    if "电子信息学院" in affiliation_cn:
        return "School of Electronic and Information Engineering, Shanghai Dianji University"
    if "上海电机学院" in affiliation_cn:
        return "Shanghai Dianji University"
    return "School of Electronic and Information Engineering, Shanghai Dianji University"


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


__all__ = ["AuthorProfile", "DEFAULT_BASIC_INFO_DIR", "load_author_profile", "write_author_profile"]
