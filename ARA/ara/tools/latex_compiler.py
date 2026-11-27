"""LaTeX compilation tool with BibTeX support."""

import logging
import subprocess
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class LaTeXCompiler:
    """Compile LaTeX documents to PDF, with optional BibTeX pass."""

    def __init__(self, cfg: dict[str, Any]):
        latex_cfg = cfg.get("latex", {}) or cfg.get("writing", {})
        self.compiler = latex_cfg.get("latex_compiler", "pdflatex")
        self.timeout = latex_cfg.get("compile_timeout", 120)

    def compile(self, tex_path: str, output_dir: str | None = None) -> str | None:
        """Compile a .tex file to PDF. Returns PDF path or None on failure.

        Runs twice to resolve references.
        """
        tex = Path(tex_path).resolve()
        if not tex.exists():
            logger.error("TeX file not found: %s", tex_path)
            return None

        out_dir = Path(output_dir or tex.parent).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        cwd = str(tex.parent)

        latex_cmd = [
            self.compiler,
            "-interaction=nonstopmode",
            f"-output-directory={out_dir}",
            tex.name,
        ]

        for pass_num in (1, 2):
            logger.info("LaTeX pass %d: %s", pass_num, tex.name)
            if not self._run_cmd(latex_cmd, cwd, label=f"latex-pass-{pass_num}"):
                return None

        return self._find_pdf(tex, str(out_dir))

    def compile_with_bibtex(self, tex_path: str, output_dir: str | None = None) -> str | None:
        """Full compilation: pdflatex → bibtex → pdflatex x2.

        This resolves both cross-references and bibliography citations.
        """
        tex = Path(tex_path).resolve()
        if not tex.exists():
            logger.error("TeX file not found: %s", tex_path)
            return None

        out_dir = Path(output_dir or tex.parent).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        latex_cwd = str(tex.parent)
        bib_cwd = str(out_dir)

        latex_cmd = [
            self.compiler,
            "-interaction=nonstopmode",
            f"-output-directory={out_dir}",
            tex.name,
        ]

        # A stale BBL can make the pre-BibTeX LaTeX pass fail before BibTeX gets
        # a chance to regenerate it from a repaired bibliography.
        bbl_path = out_dir / f"{tex.stem}.bbl"
        if bbl_path.exists():
            bbl_path.unlink()

        logger.info("LaTeX pass 1 (pre-bibtex): %s", tex.name)
        if not self._run_cmd(latex_cmd, latex_cwd, label="latex-pre-bibtex"):
            return None

        aux_path = out_dir / f"{tex.stem}.aux"
        if not aux_path.exists():
            logger.error("Expected AUX file missing before BibTeX: %s", aux_path)
            return None

        bibtex_cmd = ["bibtex", tex.stem]
        logger.info("BibTeX pass: %s", tex.stem)
        if not self._run_cmd(bibtex_cmd, bib_cwd, label="bibtex"):
            return None

        if not bbl_path.exists() or bbl_path.stat().st_size == 0:
            logger.error("BibTeX did not produce a usable BBL file: %s", bbl_path)
            return None

        for pass_num in (2, 3):
            logger.info("LaTeX pass %d (post-bibtex): %s", pass_num, tex.name)
            if not self._run_cmd(latex_cmd, latex_cwd, label=f"latex-post-bibtex-{pass_num}"):
                return None

        return self._find_pdf(tex, str(out_dir))

    def _run_cmd(self, cmd: list[str], cwd: str, *, label: str = "command") -> subprocess.CompletedProcess | None:
        """Run a subprocess command with timeout handling and non-zero checking."""
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=self.timeout,
                cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            logger.error("Command timed out (%s): %s", label, " ".join(cmd[:3]))
            return None
        except FileNotFoundError:
            logger.error("Command not found (%s): %s", label, cmd[0])
            return None

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            stdout = (result.stdout or "").strip()
            logger.error(
                "Command failed (%s) rc=%s: %s\nstdout: %s\nstderr: %s",
                label,
                result.returncode,
                " ".join(cmd),
                stdout[:500],
                stderr[:500],
            )
            return None

        return result

    def _find_pdf(self, tex: Path, out_dir: str) -> str | None:
        """Locate the generated PDF."""
        pdf_path = Path(out_dir) / (tex.stem + ".pdf")
        if pdf_path.exists():
            logger.info("PDF generated: %s", pdf_path)
            return str(pdf_path)

        pdf_alt = tex.with_suffix(".pdf")
        if pdf_alt.exists():
            return str(pdf_alt)

        logger.error("PDF not found after compilation")
        return None

    @staticmethod
    def is_available() -> bool:
        """Check if a LaTeX compiler is installed."""
        return LaTeXCompiler.compiler_available("pdflatex")

    @staticmethod
    def compiler_available(compiler: str) -> bool:
        """Check whether a named LaTeX compiler is installed."""
        try:
            subprocess.run(
                [compiler, "--version"],
                capture_output=True,
                timeout=10,
            )
            return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False
