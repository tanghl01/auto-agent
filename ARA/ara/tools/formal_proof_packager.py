"""Package Lean proof support material for public manuscript artifacts."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable


DEFAULT_PUBLIC_REPOSITORY = "https://github.com/chainstart/formal_proof"

DEFAULT_INCLUDE_NAMES = (
    "FormalConjectures",
    "FormalConjecturesForMathlib",
    "FormalConjecturesForMathlib.lean",
    "FormalConjecturesTest",
    "scripts",
    "lakefile.toml",
    "lake-manifest.json",
    "lean-toolchain",
    "LICENSE",
    "LICENSE.txt",
    "README.md",
)

EXCLUDED_DIR_NAMES = {
    ".agents",
    ".cache",
    ".codex",
    ".devcontainer",
    ".git",
    ".github",
    ".lake",
    ".pytest_cache",
    ".venv",
    ".vscode",
    "__pycache__",
    "build",
    "docbuild",
    "site",
}

PLACEHOLDER_PATTERN = r"\bsorry\b|\badmit\b|axiom|constant|opaque"


@dataclass(frozen=True)
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "returncode": self.returncode,
            "stdout_tail": self.stdout[-4000:],
            "stderr_tail": self.stderr[-4000:],
        }


def package_formal_proof_support(
    *,
    source_workspace: str | Path,
    support_repo: str | Path,
    package_slug: str,
    paper_title: str,
    target_file: str,
    target_module: str,
    target_theorems: Iterable[str],
    natural_language_proof: str | Path | None = None,
    public_repository: str = DEFAULT_PUBLIC_REPOSITORY,
    include_names: Iterable[str] = DEFAULT_INCLUDE_NAMES,
    run_cache_get: bool = True,
    run_build: bool = True,
    commit: bool = False,
    push: bool = False,
    refresh: bool = True,
) -> dict[str, Any]:
    """Copy, document, optionally verify, and optionally publish a Lean package.

    The destination layout is always ``support_repo / package_slug``. Build
    caches and local-only directories are excluded so that the result can be
    cloned and reproduced by a third party.
    """

    slug = _validate_slug(package_slug)
    source = Path(source_workspace).expanduser().resolve()
    repo = Path(support_repo).expanduser().resolve()
    dest = repo / slug
    target_theorem_list = [str(item) for item in target_theorems]

    if not source.is_dir():
        raise FileNotFoundError(f"source workspace does not exist: {source}")
    if not repo.is_dir():
        raise FileNotFoundError(f"formal proof repository does not exist: {repo}")
    if not target_theorem_list:
        raise ValueError("at least one target theorem must be provided")
    if not (source / target_file).is_file():
        raise FileNotFoundError(f"target Lean file is missing under source workspace: {target_file}")

    if dest.exists() and refresh:
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    included: list[str] = []
    for name in include_names:
        src = source / name
        if not src.exists():
            continue
        dst = dest / name
        if src.is_dir():
            shutil.copytree(src, dst, ignore=_ignore_local_artifacts)
            included.append(f"{name}/")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            included.append(name)

    nl_proof_path = None
    if natural_language_proof:
        nl_src = Path(natural_language_proof).expanduser().resolve()
        if not nl_src.is_file():
            raise FileNotFoundError(f"natural language proof file does not exist: {nl_src}")
        nl_proof_path = "natural_language_proof.md"
        shutil.copy2(nl_src, dest / nl_proof_path)
        if nl_proof_path not in included:
            included.append(nl_proof_path)

    public_url = f"{public_repository.rstrip('/')}/tree/main/{slug}"
    lean_toolchain = _read_text_if_exists(dest / "lean-toolchain")
    mathlib_revision = _extract_mathlib_revision(dest / "lake-manifest.json")

    scan_result = _run_command(["rg", "-n", PLACEHOLDER_PATTERN, target_file], cwd=dest, ok_codes={0, 1})
    placeholder_matches = [line for line in scan_result.stdout.splitlines() if line.strip()]

    build_result = None
    cache_result = None
    if run_build:
        if run_cache_get:
            cache_result = _run_command(["lake", "exe", "cache", "get"], cwd=dest, timeout=20 * 60)
        build_result = _run_command(["lake", "build", target_module], cwd=dest, timeout=60 * 60)

    verification_status = "verified"
    if placeholder_matches:
        verification_status = "placeholder_matches_found"
    elif build_result is not None and not build_result.ok:
        verification_status = "build_failed"
    elif build_result is None:
        verification_status = "packaged_unverified"

    manifest = {
        "schema_version": "ara.formal_proof_support_package.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "package_slug": slug,
        "paper": paper_title,
        "public_repository": public_repository.rstrip("/"),
        "public_url": public_url,
        "source_workspace": str(source),
        "target_file": target_file,
        "target_module": target_module,
        "target_theorems": target_theorem_list,
        "target_theorem": target_theorem_list[0],
        "lean_toolchain": lean_toolchain,
        "mathlib_revision": mathlib_revision,
        "build_command": f"lake build {target_module}",
        "cache_command": "lake exe cache get",
        "cache_get": cache_result.as_dict() if cache_result else None,
        "placeholder_scan_command": f'rg -n "{PLACEHOLDER_PATTERN}" {target_file}',
        "placeholder_scan": {
            **scan_result.as_dict(),
            "matches": placeholder_matches,
        },
        "build": build_result.as_dict() if build_result else None,
        "verification_status": verification_status,
        "included": sorted(included),
        "excluded": sorted(EXCLUDED_DIR_NAMES),
    }

    _write_package_readme(
        dest=dest,
        paper_title=paper_title,
        target_file=target_file,
        target_module=target_module,
        target_theorems=target_theorem_list,
        public_url=public_url,
        verification_status=verification_status,
    )
    _write_reproduction_guide(
        dest=dest,
        target_file=target_file,
        target_module=target_module,
        target_theorems=target_theorem_list,
        lean_toolchain=lean_toolchain,
        mathlib_revision=mathlib_revision,
    )
    _write_local_verification(dest, manifest)
    _write_json(dest / "verification_report.json", _compact_verification_report(manifest))
    _write_json(dest / "ARTIFACT_MANIFEST.json", manifest)
    _write_root_readme(repo, public_repository.rstrip("/"))

    commit_sha = None
    if commit:
        commit_sha = _commit_and_maybe_push(repo, slug, push=push)

    return {
        "package_slug": slug,
        "package_path": str(dest),
        "public_url": public_url,
        "verification_status": verification_status,
        "target_theorems": target_theorem_list,
        "build_ok": None if build_result is None else build_result.ok,
        "cache_get_ok": None if cache_result is None else cache_result.ok,
        "placeholder_match_count": len(placeholder_matches),
        "formal_proof_commit": commit_sha,
        "manifest_path": str(dest / "ARTIFACT_MANIFEST.json"),
    }


def _validate_slug(slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,96}", slug or ""):
        raise ValueError(f"invalid proof package slug: {slug!r}")
    return slug


def _ignore_local_artifacts(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in EXCLUDED_DIR_NAMES}


def _run_command(
    command: list[str],
    *,
    cwd: Path,
    timeout: int = 300,
    ok_codes: set[int] | None = None,
) -> CommandResult:
    ok_codes = ok_codes or {0}
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            check=False,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        result = CommandResult(command, completed.returncode, completed.stdout, completed.stderr)
    except FileNotFoundError as exc:
        result = CommandResult(command, 127, "", str(exc))
    except subprocess.TimeoutExpired as exc:
        result = CommandResult(command, 124, exc.stdout or "", exc.stderr or f"timed out after {timeout}s")
    if result.returncode not in ok_codes:
        return result
    return result


def _read_text_if_exists(path: Path) -> str | None:
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").strip()


def _extract_mathlib_revision(manifest_path: Path) -> str | None:
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    for package in data.get("packages", []):
        if package.get("name") == "mathlib":
            return package.get("rev") or package.get("version") or package.get("inputRev")
    return None


def _write_package_readme(
    *,
    dest: Path,
    paper_title: str,
    target_file: str,
    target_module: str,
    target_theorems: list[str],
    public_url: str,
    verification_status: str,
) -> None:
    theorem_lines = "\n".join(f"- `{theorem}`" for theorem in target_theorems)
    content = f"""# {paper_title}

This directory contains the Lean support package for the manuscript named
above.  It is designed to be reproducible from the files in this public
repository, without local build caches.

Public artifact URL: <{public_url}>

## Main Lean Artifacts

Target source file:

```text
{target_file}
```

Target module:

```text
{target_module}
```

Verified declarations:

{theorem_lines}

Local verification status recorded by the packaging pipeline:
`{verification_status}`.

See `DEPENDENCIES_AND_REPRODUCTION.md` for setup and build commands.
"""
    dest.joinpath("README.md").write_text(content, encoding="utf-8")


def _write_reproduction_guide(
    *,
    dest: Path,
    target_file: str,
    target_module: str,
    target_theorems: list[str],
    lean_toolchain: str | None,
    mathlib_revision: str | None,
) -> None:
    theorem_lines = "\n".join(f"- `{theorem}`" for theorem in target_theorems)
    content = f"""# Dependencies And Reproduction

This package is intended to be checked with Lean 4 and Lake.

## Versions

- Lean toolchain: `{lean_toolchain or "recorded in lean-toolchain when present"}`
- Mathlib revision: `{mathlib_revision or "recorded in lake-manifest.json when present"}`

## Fresh Reproduction

From a fresh clone of the public repository:

```bash
cd formal_proof/{dest.name}
lake exe cache get
lake build {target_module}
rg -n "\\bsorry\\b|\\badmit\\b|axiom|constant|opaque" {target_file}
```

The final `rg` command should print no lines for the target file.

## Verified Declarations

{theorem_lines}
"""
    dest.joinpath("DEPENDENCIES_AND_REPRODUCTION.md").write_text(content, encoding="utf-8")


def _write_local_verification(dest: Path, manifest: dict[str, Any]) -> None:
    build = manifest.get("build") or {}
    scan = manifest.get("placeholder_scan") or {}
    content = f"""# Local Verification

- Status: `{manifest["verification_status"]}`
- Build command: `{manifest["build_command"]}`
- Build return code: `{build.get("returncode", "not run")}`
- Placeholder scan command: `{manifest["placeholder_scan_command"]}`
- Placeholder scan return code: `{scan.get("returncode", "not run")}`
- Placeholder matches: `{len(scan.get("matches", []))}`

Detailed command tails are stored in `verification_report.json` and
`ARTIFACT_MANIFEST.json`.
"""
    dest.joinpath("LOCAL_VERIFICATION.md").write_text(content, encoding="utf-8")


def _compact_verification_report(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "package_slug": manifest["package_slug"],
        "generated_at": manifest["generated_at"],
        "verification_status": manifest["verification_status"],
        "target_module": manifest["target_module"],
        "target_theorems": manifest["target_theorems"],
        "cache_get": manifest["cache_get"],
        "build": manifest["build"],
        "placeholder_scan": manifest["placeholder_scan"],
    }


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_root_readme(repo: Path, public_repository: str) -> None:
    packages = []
    for manifest_path in sorted(repo.glob("*/ARTIFACT_MANIFEST.json")):
        if _is_git_ignored(repo, manifest_path.relative_to(repo)):
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        slug = manifest_path.parent.name
        paper = manifest.get("paper") or manifest.get("paper_title") or slug
        target = manifest.get("target_theorem")
        if not target:
            theorems = manifest.get("target_theorems") or []
            target = theorems[0] if theorems else ""
        packages.append((slug, paper, target))

    rows = "\n".join(
        "| "
        f"[`{slug}`]({slug}/) | {paper} | `{target}` | "
        f"[`DEPENDENCIES_AND_REPRODUCTION.md`]({slug}/DEPENDENCIES_AND_REPRODUCTION.md) |"
        for slug, paper, target in packages
    )
    if not rows:
        rows = "| _No packages yet_ |  |  |  |"

    content = f"""# Formal Proof Support Materials

This repository is the public archive for Lean formal proof support packages
referenced by manuscripts.  The repository itself is named `formal_proof`;
each theorem or paper artifact lives in its own top-level subdirectory.

Public repository: <{public_repository}>

## Packages

| Package | Manuscript / theorem | Main Lean declaration | Reproduction guide |
| --- | --- | --- | --- |
{rows}

## Repository Layout

Each package is intended to be reproducible on a fresh machine and should
contain:

- the relevant Lean source files and `lakefile.toml`;
- `lean-toolchain` and `lake-manifest.json`, when present;
- `DEPENDENCIES_AND_REPRODUCTION.md` with exact setup and build commands;
- `LOCAL_VERIFICATION.md` or `verification_report.json` recording the local
  verification result;
- `ARTIFACT_MANIFEST.json` describing the package, theorem names, source file,
  public URL, and build status.

Local build outputs are intentionally not tracked.  In particular, `.lake/`
should be regenerated by the reader:

```bash
cd <package>
lake exe cache get
lake build <target-module>
```

## Adding A Package

Add new proof support material as a new top-level directory rather than placing
it directly at the repository root.  Use a short ASCII slug, for example
`wowii_local_girth_induced_tree/`, and update the package table above.  Keep
generated caches, editor files, local agent logs, and private working notes out
of the committed artifact.
"""
    repo.joinpath("README.md").write_text(content, encoding="utf-8")


def _is_git_ignored(repo: Path, relative_path: Path) -> bool:
    completed = subprocess.run(
        ["git", "check-ignore", "-q", str(relative_path)],
        cwd=repo,
        check=False,
    )
    return completed.returncode == 0


def _commit_and_maybe_push(repo: Path, slug: str, *, push: bool) -> str | None:
    subprocess.run(["git", "add", "README.md", slug], cwd=repo, check=True)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo, check=False)
    if diff.returncode == 0:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, text=True, capture_output=True)
        return head.stdout.strip()

    subprocess.run(["git", "commit", "-m", f"Update formal proof support package {slug}"], cwd=repo, check=True)
    if push:
        subprocess.run(["git", "push"], cwd=repo, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, text=True, capture_output=True)
    return head.stdout.strip()
