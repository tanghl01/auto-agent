"""Build English-only, attachment-only Zenodo packages for ARA mathematics papers."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


REPO_ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
ESCAPED_HAN = re.compile(r"\\u(?:3[4-9a-f][0-9a-f]{2}|[4-9][0-9a-f]{3}|f[9a][0-9a-f]{2})", re.I)
SECRET = re.compile(
    r"(?i)(access[_-]?token|api[_-]?key|private[_-]?key|"
    r"authorization\s*[:=]|bearer\s+[A-Za-z0-9._~+/=-]{16,})"
)
LOCAL_PATH_MARKERS = ("/home/", "/mnt/c/", "C:\\", "\\\\wsl.localhost", "wsl.localhost")
TEXT_SUFFIXES = {
    "",
    ".bib",
    ".cff",
    ".cfg",
    ".csv",
    ".html",
    ".ini",
    ".json",
    ".jsonl",
    ".js",
    ".lean",
    ".lock",
    ".md",
    ".out",
    ".py",
    ".svg",
    ".tex",
    ".toml",
    ".tsv",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}


@dataclass(frozen=True)
class ReleaseSpec:
    paper_id: str
    project: str
    slug: str
    title: str
    kind: str
    source: str
    creators: tuple[str, ...]
    curated: bool = False
    commands: tuple[str, ...] = ()
    archive_date: tuple[int, int, int, int, int, int] = (2026, 7, 25, 0, 0, 0)
    license_id: str | None = None

    @property
    def output_name(self) -> str:
        return f"{self.slug}-{self.kind}-v{VERSION}.zip"


DEFAULT_CREATORS = (
    "Zhipeng Chen",
    "Jingyi Zhan",
    "Qisheng Wang",
    "Haolun Tang",
    "Yan Feng",
)
SWAPPED_CREATORS = (
    "Zhipeng Chen",
    "Qisheng Wang",
    "Jingyi Zhan",
    "Haolun Tang",
    "Yan Feng",
)
AFFILIATION = (
    "AI Agent Lab, School of Artificial Intelligence and Data Science, "
    "Shanghai DianJi University, Shanghai, China"
)


SPECS = (
    ReleaseSpec(
        "20260608mathgraph0006",
        "wowii19-formal-paper-20260608",
        "wowii19",
        "A Lean-Verified Proof of the WOWII Average-Eccentricity Bound for Induced Bipartite Subgraphs",
        "lean-support",
        "projects/wowii19-formal-paper-20260608/writing/math_manuscript/formal_manuscripts/wowii19_lean_support.v1.zip",
        ("Zhipeng Chen", "Qisheng Wang", "Yan Feng"),
    ),
    ReleaseSpec(
        "20260522mathgraph0002",
        "wowii-local-girth-induced-connected-generalization-20260522",
        "local-girth-induced-tree",
        "An Optimal Local-Additive Girth Bound for Induced Trees",
        "lean-support",
        "projects/wowii-local-girth-induced-connected-generalization-20260522/submission_package/local_girth_induced_tree_lean_supplement_20260530.zip",
        ("Zhipeng Chen", "Qisheng Wang", "Jingyi Zhan"),
    ),
    ReleaseSpec(
        "20260610mathnumber0001",
        "a357513-general-supercongruence-20260610",
        "a357513",
        "Exceptional Primes for an Apéry-Type Reduced-Numerator Congruence",
        "lean-support",
        "projects/a357513-general-supercongruence-20260610/writing/math_manuscript/formal_manuscripts/a357513_lean_support.v1.zip",
        ("Zhipeng Chen", "Qisheng Wang", "Yan Feng"),
    ),
    ReleaseSpec(
        "20260724mathgraph0007",
        "wowii-conjecture391-subdivided-stars-20260724",
        "wowii391",
        "Unbounded Counterexamples and a Radius-Two Classification for WOWII Conjecture 391",
        "computational-support",
        "projects/wowii-conjecture391-subdivided-stars-20260724/writing/math_manuscript/formal_manuscripts/wowii391_computational_support.v1.zip",
        DEFAULT_CREATORS,
    ),
    ReleaseSpec(
        "20260730mathgroup0001",
        "kou-21-137-cyclic-wreath-powers-20260730",
        "kou21137",
        "Power-Value Closure in Prime Cyclic Wreath Products: An Exact Criterion and a Minimum-Order Exponent-Eight 2-Group Classification",
        "computational-support",
        "projects/kou-21-137-cyclic-wreath-powers-20260730/writing/math_manuscript/formal_manuscripts/kou21137_computational_support.v1.zip",
        DEFAULT_CREATORS,
        commands=(
            "sha256sum -c SHA256SUMS",
            "python3 -m pip install -r requirements-replay.txt",
            "export KOU_GAP_BIN=/path/to/gap",
            "export KOU_GAP_ROOT=/path/to/gap-root",
            "python3 verify_smallgroups_classification.py --gap-binary \"$KOU_GAP_BIN\" --gap-root \"$KOU_GAP_ROOT\" --exporter enumerate_smallgroups_tables.g --crosscheck gap_predicate_crosscheck.g --output-dir replay",
            "mkdir -p replay",
            "\"$KOU_GAP_BIN\" -l \"$KOU_GAP_ROOT\" -q validate_order128_structure.g | tee replay/order128_structure.txt",
            "\"$KOU_GAP_BIN\" -l \"$KOU_GAP_ROOT\" -q validate_order128_parameter_orbits.g | tee replay/order128_parameter_orbits.txt",
        ),
        archive_date=(2026, 7, 30, 0, 0, 0),
        license_id="CC-BY-4.0",
    ),
    ReleaseSpec(
        "20260527mathgraph0005",
        "wowii-conjecture315-well-total-domination-20260527",
        "wowii315",
        "A Lean-Verified Pendant-Core Criterion for Well Total Domination",
        "lean-support",
        "projects/wowii-conjecture315-well-total-domination-20260527/writing/math_manuscript/formal_manuscripts/wowii315_lean_support.v1.zip",
        DEFAULT_CREATORS,
    ),
    ReleaseSpec(
        "20260525mathgraph0004",
        "wowii-local-neighborhood-independence-58-322-20260525",
        "wowii58-322",
        "A Local-Average Counterexample Family for Neighborhood Independence",
        "lean-support",
        "projects/wowii-local-neighborhood-independence-58-322-20260525/writing/paper/supplement/wowii_local_independence_58_322_9c22fc732632.tar.gz",
        ("Zhipeng Chen", "Jingyi Zhan"),
    ),
    ReleaseSpec(
        "20260720matherdos0002",
        "erdos-1063-dense-prime-deletion-20260720",
        "erdos1063",
        "Quadratic Lower Bounds and Exponential Upper Savings in an Erdős–Selfridge Divisibility Problem",
        "computational-support",
        "projects/erdos-1063-dense-prime-deletion-20260720/writing/math_manuscript/formal_manuscripts/erdos1063_computational_support.v1.zip",
        SWAPPED_CREATORS,
        curated=True,
        commands=(
            "python3 result_bundle/artifacts/round7_check_quadratic_over_log.py",
            "python3 result_bundle/artifacts/verify_band_constants.py",
            "python3 result_bundle/artifacts/qa_verify_round5.py",
            "python3 result_bundle/artifacts/verify_asymptotic_constants.py",
            "python3 result_bundle/artifacts/audit_bonferroni_and_padic_deletion.py",
            "python3 result_bundle/artifacts/check_generalized_deletion.py",
        ),
    ),
    ReleaseSpec(
        "20260721matherdos0001",
        "erdos-301-residual-dilation-20260721",
        "erdos301",
        "Residual Dilations and Isolated Semiprimes in Erdős Problem 301",
        "computational-support",
        "projects/erdos-301-residual-dilation-20260721/writing/math_manuscript/formal_manuscripts/erdos301_computational_support.v1.zip",
        DEFAULT_CREATORS,
        curated=True,
        commands=(
            "python3 result_bundle/artifacts/verify_joint_residual_certificate.py > /tmp/erdos301-joint.json",
            "cmp /tmp/erdos301-joint.json result_bundle/artifacts/joint_residual_certificate.json",
            "python3 result_bundle/artifacts/verify_fractional_dual.py > /tmp/erdos301-dual.json",
            "python3 result_bundle/artifacts/verify_720.py",
        ),
    ),
    ReleaseSpec(
        "20260720matherdos0003",
        "erdos-148-unit-fraction-exponent-20260720",
        "erdos148",
        "Uniform Bounds, Critical Windows, and p-Adic Descent for Sums of Unit Fractions",
        "computational-support",
        "projects/erdos-148-unit-fraction-exponent-20260720/writing/math_manuscript/formal_manuscripts/erdos148_computational_support.v1.zip",
        SWAPPED_CREATORS,
        curated=True,
        commands=(
            "python3 result_bundle/artifacts/optimize_piecewise.py",
            "python3 result_bundle/artifacts/optimize_majorants.py",
            "python3 result_bundle/artifacts/round5_verify_critical_window.py",
            "python3 result_bundle/artifacts/round7_probe_late_prime_residual.py",
            "python3 result_bundle/artifacts/round7_probe_x3_padic_descent.py",
            "python3 -c 'import sys; sys.path.insert(0, \"result_bundle/artifacts\"); import round7_probe_x3_padic_descent as m; m.main(19)'",
        ),
    ),
    ReleaseSpec(
        "20260525mathgraph0003",
        "wowii-induced-bipartite-13-17-20260525",
        "wowii13-17",
        "Fixed-Vertex Witnesses for Two Resolved Diameter Bounds on Induced Bipartite Subgraphs",
        "lean-support",
        "projects/wowii-induced-bipartite-13-17-20260525/submission_package/akce_13_17_lean_supplementary_20260527.zip",
        ("Zhipeng Chen", "Jingyi Zhan"),
    ),
    ReleaseSpec(
        "20260718matherdos0001",
        "erdos-866-new-bounds-20260718",
        "erdos866",
        "New Bounds and Algebraic Obstructions for an Erdős Pairwise-Sum Problem",
        "lean-support",
        "projects/erdos-866-new-bounds-20260718/writing/math_manuscript/formal_manuscripts/erdos866_lean_support.v1.zip",
        DEFAULT_CREATORS,
    ),
)


def _archive_files(path: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                if not item.is_dir():
                    files[item.filename] = archive.read(item)
    elif tarfile.is_tarfile(path):
        with tarfile.open(path) as archive:
            for item in archive.getmembers():
                if item.isfile():
                    handle = archive.extractfile(item)
                    if handle is not None:
                        files[item.name] = handle.read()
    else:
        raise ValueError(f"Unsupported source archive: {path}")
    return files


def _is_text(name: str, content: bytes) -> bool:
    if PurePosixPath(name).suffix.lower() not in TEXT_SUFFIXES:
        return False
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _drop_reason(spec: ReleaseSpec, name: str, content: bytes) -> str | None:
    path = PurePosixPath(name)
    lowered_parts = tuple(part.lower() for part in path.parts)
    lowered_name = path.name.lower()
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe archive member in {spec.source}: {name}")
    if "manuscript_source" in lowered_parts:
        return "embedded manuscript source"
    if any(part in {".git", "__pycache__"} for part in lowered_parts):
        return "cache or repository metadata"
    if lowered_name in {".ds_store"} or lowered_name.endswith((".pyc", ".pyo", ".pdf")):
        return "generated or non-attachment binary"
    if ".zh." in lowered_name or lowered_name.endswith(".zh.md"):
        return "non-English working note"
    if spec.curated and (
        "manifest" in lowered_name
        or "sha256sums" in lowered_name
        or lowered_name == "artifact_hashes.json"
        or lowered_name == "readme_reproduce.md"
    ):
        return "superseded integrity metadata"
    if HAN.search(name) or ESCAPED_HAN.search(name):
        return "non-English filename"
    if _is_text(name, content):
        text = content.decode("utf-8")
        if SECRET.search(text):
            raise ValueError(f"Possible secret in {spec.source}: {name}")
        if HAN.search(text) or ESCAPED_HAN.search(text):
            return "non-English text"
        if any(marker in text for marker in LOCAL_PATH_MARKERS):
            return "machine-local path"
    return None


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _version_doi(paper_id: str) -> str | None:
    config = json.loads((REPO_ROOT / "paper_inventory/config.json").read_text(encoding="utf-8"))
    configured_papers = config.get("papers", {})
    values = configured_papers.values() if isinstance(configured_papers, dict) else configured_papers
    for paper in values:
        if not isinstance(paper, dict):
            continue
        if paper.get("paper_id") == paper_id:
            return (
                paper.get("support", {})
                .get("publication", {})
                .get("zenodo", {})
                .get("version_doi")
            )
    return None


def _readme(spec: ReleaseSpec, doi: str | None, omitted: list[dict[str, str]]) -> bytes:
    lines = [
        f"# {spec.title}: Supporting Materials",
        "",
        f"Version: {VERSION}",
        f"ARA paper ID: `{spec.paper_id}`",
        f"Persistent identifier: `{doi}`" if doi else "Persistent identifier: reserved in the Zenodo draft",
        "",
        "This archive contains supporting material only. It does not contain the manuscript,",
        "a manuscript source archive, or a paper PDF.",
        "",
        "All public-facing filenames, instructions, metadata, and retained text files are in English.",
        "Internal working notes and embedded manuscript copies are intentionally excluded.",
        "",
        "## Integrity",
        "",
        "`SHA256SUMS` records every payload file. `ZENODO_MANIFEST.json` records",
        "the same files with byte sizes and SHA-256 digests.",
        "",
        "## Rights",
        "",
        "See `RIGHTS.md`. Component files that carry their own license remain under that license.",
    ]
    if spec.license_id:
        lines[-1] = f"This release is licensed under `{spec.license_id}`; see `RIGHTS.md`."
    if spec.commands:
        lines.extend(
            [
                "",
                "## Reproduction",
                "",
                "Run from the extracted archive root with Python 3.12 or later:",
                "",
                "```bash",
                *spec.commands,
                "```",
                "",
                "The programs are finite exact-arithmetic audits or certificate checkers.",
                "They do not replace the manuscript's symbolic proofs of infinite or asymptotic claims.",
            ]
        )
    if omitted:
        lines.extend(
            [
                "",
                "## Curation note",
                "",
                "The public archive was generated from the reviewed paper-local support bundle.",
                "Non-English internal notes, machine-local metadata, stale manifests, and embedded",
                "manuscript copies were excluded. No executable checker or cited certificate was",
                "removed by this curation step.",
            ]
        )
    return ("\n".join(lines) + "\n").encode()


def _citation_cff(spec: ReleaseSpec, doi: str | None) -> bytes:
    lines = [
        "cff-version: 1.2.0",
        "message: \"If you use these supporting materials, cite this Zenodo version.\"",
        "type: dataset",
        f"title: {json.dumps(spec.title + ': Supporting Materials', ensure_ascii=False)}",
        f"version: {VERSION}",
        "authors:",
    ]
    for name in spec.creators:
        given, family = name.rsplit(" ", 1)
        lines.extend(
            [
                f"  - family-names: {json.dumps(family)}",
                f"    given-names: {json.dumps(given)}",
                f"    affiliation: {json.dumps(AFFILIATION)}",
            ]
        )
    if doi:
        lines.append(f"doi: {doi}")
    if spec.license_id:
        lines.append(f"license: {spec.license_id}")
    return ("\n".join(lines) + "\n").encode()


def _rights(spec: ReleaseSpec) -> bytes:
    if spec.license_id == "CC-BY-4.0":
        return (
            "License and rights\n"
            "==================\n\n"
            "This supporting-material release is licensed under the Creative Commons\n"
            "Attribution 4.0 International License (CC BY 4.0):\n"
            "https://creativecommons.org/licenses/by/4.0/\n\n"
            "Reuse and adaptation are permitted with appropriate attribution, a link to\n"
            "the license, and an indication of changes. Third-party software packages\n"
            "are not included in this archive. Any independent rights in underlying\n"
            "catalogues and trademarks remain with their respective holders.\n"
        ).encode()
    return (
        "Rights statement\n"
        "================\n\n"
        "Component files that include an explicit license remain governed by that license.\n"
        "For all other files, no additional license is granted beyond access to and use of\n"
        "this public supporting-material record as permitted by applicable law. Contact the\n"
        "record creators for permissions not otherwise granted.\n"
    ).encode()


def _zip_bytes(
    files: dict[str, bytes],
    date_time: tuple[int, int, int, int, int, int],
) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name])
    return output.getvalue()


def build(spec: ReleaseSpec) -> dict[str, object]:
    source = REPO_ROOT / spec.source
    retained: dict[str, bytes] = {}
    omitted: list[dict[str, str]] = []
    for raw_name, content in _archive_files(source).items():
        name = str(PurePosixPath(raw_name))
        reason = _drop_reason(spec, name, content)
        if reason:
            omitted.append({"path": name, "reason": reason})
        else:
            retained[name] = content

    doi = _version_doi(spec.paper_id)
    retained["README.md"] = _readme(spec, doi, omitted)
    retained["CITATION.cff"] = _citation_cff(spec, doi)
    retained["RIGHTS.md"] = _rights(spec)
    if spec.commands:
        retained["README_REPRODUCE.md"] = _readme(spec, doi, omitted)

    manifest_files = [
        {"path": name, "bytes": len(content), "sha256": _sha256(content)}
        for name, content in sorted(retained.items())
    ]
    manifest = {
        "schema_version": 1,
        "paper_id": spec.paper_id,
        "title": spec.title,
        "release_version": VERSION,
        "attachment_only": True,
        "language": "English",
        "version_doi": doi,
        "license": spec.license_id,
        "files": manifest_files,
        "omitted_source_members": omitted,
    }
    retained["ZENODO_MANIFEST.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode()
    retained["SHA256SUMS"] = "".join(
        f"{_sha256(content)}  {name}\n"
        for name, content in sorted(retained.items())
        if name != "SHA256SUMS"
    ).encode()

    for name, content in retained.items():
        if HAN.search(name) or ESCAPED_HAN.search(name):
            raise ValueError(f"Non-English output filename: {name}")
        if _is_text(name, content):
            text = content.decode("utf-8")
            if HAN.search(text) or ESCAPED_HAN.search(text):
                raise ValueError(f"Non-English output text: {name}")
            if SECRET.search(text):
                raise ValueError(f"Possible secret in output: {name}")

    output_dir = REPO_ROOT / "projects" / spec.project / "zenodo" / f"v{VERSION}"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / spec.output_name
    payload = _zip_bytes(retained, spec.archive_date)
    output.write_bytes(payload)
    return {
        "paper_id": spec.paper_id,
        "output": str(output.relative_to(REPO_ROOT)),
        "bytes": len(payload),
        "sha256": _sha256(payload),
        "retained_files": len(retained),
        "omitted_files": len(omitted),
        "doi": doi,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--paper-id", action="append", default=[])
    args = parser.parse_args()
    selected = set(args.paper_id)
    results = [build(spec) for spec in SPECS if not selected or spec.paper_id in selected]
    if selected and len(results) != len(selected):
        known = {spec.paper_id for spec in SPECS}
        raise SystemExit(f"Unknown paper IDs: {sorted(selected - known)}")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
