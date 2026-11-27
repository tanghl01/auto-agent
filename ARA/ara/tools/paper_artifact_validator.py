"""Validation helpers for paper artifacts: bibliography resolution and figure/layout sanity."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

from ara.tools.figure_text_auditor import FigureTextAuditor


class PaperArtifactValidator:
    REQUIRED_RESULT_FIGURES = ("quality_by_task.png", "mechanism_diagnostics.png")
    REQUIRED_DIAGRAMS = ("system_architecture.png", "experiment_setup.png")
    RESULT_FIGURE_EXCLUSIONS = {"experiment_setup.png", "system_architecture.png"}
    MIN_EMBEDDED_RESULT_SIZE = (1800, 1000)
    MIN_EMBEDDED_DIAGRAM_SIZE = (1400, 900)
    EDGE_CONTENT_MARGIN_PX = 8
    EDGE_CONTENT_FRACTION_THRESHOLD = 0.01
    SIDE_CAR_SUFFIX = ".paperbanana.json"
    APPROVED_PAPERBANANA_IMAGE_PROVIDERS = {"gemini", "openai"}
    COMMON_MATH_COMMANDS = {
        "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta",
        "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi",
        "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
        "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi",
        "Psi", "Omega", "mathbb", "mathcal", "mathscr", "mathsf", "mathds", "mathbf", "mathrm", "mathit", "hat",
        "bar", "tilde", "widehat", "widetilde", "frac", "tfrac", "dfrac", "sqrt",
        "sum", "prod", "int", "min", "max", "argmin", "argmax", "log", "ln", "exp",
        "Pr", "mathbbm", "operatorname", "left", "right", "Big", "big", "Bigl",
        "Bigr", "bigl", "bigr", "cdot", "times", "le", "ge", "leq", "geq", "neq", "land", "lor", "neg",
        "approx", "sim", "in", "notin", "subset", "subseteq", "supset", "supseteq",
        "cup", "cap", "setminus", "emptyset", "varnothing", "forall", "exists",
        "nabla", "partial", "top", "bot", "perp", "parallel", "mid", "lVert",
        "rVert", "Vert", "langle", "rangle", "lceil", "rceil", "lfloor", "rfloor",
        "leftarrow", "rightarrow", "uparrow", "downarrow", "to",
        "mapsto", "Rightarrow", "Longrightarrow", "leftrightarrow", "pm", "mp",
        "wedge", "vee", "star", "ast", "dots", "ldots", "cdots", "vdots", "ddots",
        "quad", "qquad", "bigcup", "bigcap", "bigoplus", "oplus", "otimes",
        "text", "textsc", "texttt", "mbox", "label", "ref",
        "eqref", "tag", "nonumber", "notag", "begin", "end", "limits", "nolimits",
    }
    SYMBOL_CONTEXT_RE = re.compile(
        r"\b(where|denote[sd]?|let|define[sd]?|is the|are the|with|for each|"
        r"we use|we write|corresponds to|represents?)\b",
        re.IGNORECASE,
    )
    REVISION_META_PATTERNS = (
        re.compile(r"\bthis revision\b", re.IGNORECASE),
        re.compile(r"\bthis revised manuscript\b", re.IGNORECASE),
        re.compile(r"\bthe revised (?:paper|manuscript|draft|benchmark|evidence)\b", re.IGNORECASE),
        re.compile(r"\bthe earlier draft\b", re.IGNORECASE),
        re.compile(r"\bin this revised\b", re.IGNORECASE),
        re.compile(r"\bwe revised\b", re.IGNORECASE),
        re.compile(r"\bmodifications? made\b", re.IGNORECASE),
        re.compile(r"\bchanges made\b", re.IGNORECASE),
    )

    def __init__(self, cfg: dict[str, Any] | None = None, figure_text_auditor: FigureTextAuditor | None = None):
        self.cfg = cfg or {}
        self.figure_text_auditor = figure_text_auditor

    def validate_bibliography(self, paper_dir: str | Path) -> dict[str, Any]:
        paper_dir = Path(paper_dir)
        issues: list[str] = []
        missing_keys: list[str] = []

        bbl_path = paper_dir / "main.bbl"
        if not bbl_path.exists() or bbl_path.stat().st_size == 0:
            issues.append("Missing or empty main.bbl")

        log_path = paper_dir / "main.log"
        if log_path.exists():
            log_text = log_path.read_text(encoding="utf-8", errors="ignore")
            missing_keys = sorted(set(re.findall(r"Citation `([^']+)'", log_text)))
            if "No file main.bbl" in log_text:
                issues.append("main.log reports missing main.bbl")
            if "undefined citations" in log_text.lower():
                issues.append("main.log reports undefined citations")
            if missing_keys:
                issues.append(f"Undefined citation keys: {', '.join(missing_keys[:12])}")
        else:
            issues.append("Missing main.log")

        return {"ok": not issues, "issues": issues, "missing_keys": missing_keys}

    def validate_figure_layout(self, paper_dir: str | Path, script_text: str | None = None) -> dict[str, Any]:
        paper_dir = Path(paper_dir)
        figures_dir = paper_dir / "figures"
        issues: list[str] = []

        for name in self.REQUIRED_RESULT_FIGURES:
            path = figures_dir / name
            if not path.exists():
                issues.append(f"Missing figure: {name}")
                continue
            try:
                with Image.open(path) as img:
                    width, height = img.size
                    edge_hits = self._content_touching_image_edges(img)
            except Exception as exc:
                issues.append(f"Cannot read figure {name}: {exc}")
                continue
            if width < 3000 or height < 2200:
                issues.append(f"Figure {name} is too small ({width}x{height})")
            aspect = width / max(height, 1)
            if name == "mechanism_diagnostics.png" and aspect > 1.7:
                issues.append(f"Figure {name} is too wide for a 2x2 panel layout ({width}x{height})")
            if edge_hits:
                issues.append(
                    f"Figure {name} has content touching the {', '.join(edge_hits)} edge; "
                    "add margins or move titles/labels inside the canvas"
                )

        if script_text:
            issues.extend(self._lint_script(script_text))

        return {"ok": not issues, "issues": issues}

    def audit_manuscript_style(self, paper_dir: str | Path) -> dict[str, Any]:
        """Audit final paper text for style/process-language issues and figure embedding gaps."""
        paper_dir = Path(paper_dir)
        sections_dir = paper_dir / "sections"
        discussion_path = sections_dir / "discussion.tex"
        experiments_path = sections_dir / "experiments.tex"
        figures_dir = paper_dir / "figures"

        issues: list[str] = []
        discussion_hits = self._find_pattern_lines(discussion_path, re.compile(r"\\paragraph\{"))
        if discussion_hits:
            issues.append(
                f"Discussion uses {len(discussion_hits)} inline mini-headings via \\paragraph{{...}}"
            )

        revision_hits: list[dict[str, Any]] = []
        for rel_path in (
            "main.tex",
            "sections/introduction.tex",
            "sections/related_work.tex",
            "sections/method.tex",
            "sections/experiments.tex",
            "sections/discussion.tex",
            "sections/conclusion.tex",
        ):
            revision_hits.extend(self._find_revision_language_hits(paper_dir / rel_path, rel_path))
        if revision_hits:
            issues.append(
                f"Found {len(revision_hits)} revision-process wording hit(s) in final manuscript text"
            )

        experiments_text = ""
        if experiments_path.exists():
            experiments_text = experiments_path.read_text(encoding="utf-8", errors="ignore")
        figure_refs = self._extract_includegraphics_refs(experiments_text)
        result_refs = [
            ref for ref in figure_refs
            if ref.lower().endswith(".png") and ref not in self.RESULT_FIGURE_EXCLUSIONS
        ]
        if not result_refs:
            issues.append("Experiments section does not reference any result figure beyond setup/architecture diagrams")

        low_resolution: list[dict[str, Any]] = []
        for ref in figure_refs:
            path = figures_dir / ref
            if not path.exists():
                issues.append(f"Experiments section references missing figure file: {ref}")
                continue
            try:
                with Image.open(path) as img:
                    width, height = img.size
            except Exception as exc:
                issues.append(f"Cannot read referenced figure {ref}: {exc}")
                continue

            min_width, min_height = (
                self.MIN_EMBEDDED_DIAGRAM_SIZE if ref in self.RESULT_FIGURE_EXCLUSIONS
                else self.MIN_EMBEDDED_RESULT_SIZE
            )
            if width < min_width or height < min_height:
                low_resolution.append({
                    "figure": ref,
                    "size": [width, height],
                    "minimum_size": [min_width, min_height],
                    "kind": "diagram" if ref in self.RESULT_FIGURE_EXCLUSIONS else "result",
                })
        if low_resolution:
            issues.append(
                f"Found {len(low_resolution)} low-resolution figure(s) referenced in experiments.tex"
            )

        paper_figure_refs = self._extract_paper_figure_refs(paper_dir)
        figure_text_report = self._audit_paper_figure_text(figures_dir, paper_figure_refs)
        if figure_text_report["issue_count"] > 0:
            issues.append(
                f"Found {figure_text_report['issue_count']} figure(s) with suspicious in-image English text"
            )

        pdf_report = self.validate_pdf(paper_dir)
        if not pdf_report["ok"]:
            issues.append("PDF validation failed: " + "; ".join(pdf_report["issues"][:4]))

        latex_log_report = self.audit_latex_log(paper_dir)
        if not latex_log_report["ok"]:
            issues.append("LaTeX log audit found blocking issue(s)")

        bibliography_report = self.validate_bibliography(paper_dir)
        if not bibliography_report["ok"]:
            issues.append("Bibliography validation failed: " + "; ".join(bibliography_report["issues"][:4]))

        diagram_report = self.audit_diagram_provenance(paper_dir)
        if not diagram_report["ok"]:
            issues.append(
                f"Diagram provenance audit failed for {len(diagram_report['issue_diagrams'])} required diagram(s)"
            )

        table_report = self.audit_tables(paper_dir)
        if not table_report["ok"]:
            issues.append(f"Table audit found {len(table_report['issues'])} issue(s)")

        label_report = self.audit_labels(paper_dir)
        if not label_report["ok"]:
            issues.append(f"Label/reference audit found {len(label_report['issues'])} issue(s)")

        formula_report = self.audit_formulas(paper_dir)
        if not formula_report["ok"]:
            issues.append(f"Formula/symbol audit found {len(formula_report['issues'])} issue(s)")

        return {
            "ok": not issues,
            "issues": issues,
            "pdf_validation": pdf_report,
            "latex_log_audit": latex_log_report,
            "bibliography_validation": bibliography_report,
            "diagram_provenance": diagram_report,
            "table_audit": table_report,
            "label_audit": label_report,
            "formula_audit": formula_report,
            "discussion_mini_heading_count": len(discussion_hits),
            "discussion_mini_heading_lines": discussion_hits,
            "revision_process_language_hits": revision_hits,
            "experiment_figure_refs": figure_refs,
            "result_figure_refs": result_refs,
            "has_result_figure": bool(result_refs),
            "low_resolution_referenced_figures": low_resolution,
            "paper_figure_refs": paper_figure_refs,
            "figure_text_audit": figure_text_report,
            "figure_text_issue_figures": figure_text_report["issue_figures"],
        }

    def validate_pdf(self, paper_dir: str | Path) -> dict[str, Any]:
        """Validate that the final PDF exists, is non-empty, and is readable by pdfinfo."""
        paper_dir = Path(paper_dir)
        pdf_path = paper_dir / "main.pdf"
        issues: list[str] = []
        details: dict[str, Any] = {"path": str(pdf_path)}
        if not pdf_path.exists():
            return {"ok": False, "issues": ["Missing main.pdf"], **details}
        size = pdf_path.stat().st_size
        details["size_bytes"] = size
        if size < 10_000:
            issues.append(f"main.pdf is suspiciously small ({size} bytes)")

        pdfinfo = shutil.which("pdfinfo")
        if pdfinfo:
            result = subprocess.run(
                [pdfinfo, str(pdf_path)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            details["pdfinfo_returncode"] = result.returncode
            if result.returncode != 0:
                issues.append((result.stderr or result.stdout or "pdfinfo failed").strip()[:300])
            else:
                for line in result.stdout.splitlines():
                    if line.startswith("Pages:"):
                        try:
                            details["pages"] = int(line.split(":", 1)[1].strip())
                        except ValueError:
                            details["pages"] = line.split(":", 1)[1].strip()
                    elif line.startswith("Page size:"):
                        details["page_size"] = line.split(":", 1)[1].strip()
        else:
            details["pdfinfo_returncode"] = None
            details["pdfinfo_missing"] = True

        return {"ok": not issues, "issues": issues, **details}

    def audit_latex_log(self, paper_dir: str | Path) -> dict[str, Any]:
        """Audit LaTeX logs for compile, reference, and layout warnings."""
        paper_dir = Path(paper_dir)
        log_path = paper_dir / "main.log"
        issues: list[str] = []
        warnings: list[dict[str, Any]] = []
        if not log_path.exists():
            return {"ok": False, "issues": ["Missing main.log"], "warnings": warnings}

        text = log_path.read_text(encoding="utf-8", errors="ignore")
        blocking_patterns = (
            "Undefined control sequence",
            "Emergency stop",
            "Fatal error",
            "LaTeX Error",
            "Package pdftex.def Error",
        )
        for pattern in blocking_patterns:
            if pattern in text:
                issues.append(f"main.log contains '{pattern}'")

        if "undefined references" in text.lower():
            issues.append("main.log reports undefined references")
        if "undefined citations" in text.lower():
            issues.append("main.log reports undefined citations")

        overfull: list[dict[str, Any]] = []
        for match in re.finditer(r"Overfull \\\\hbox \(([-0-9.]+)pt too wide\).*?lines? ([0-9]+)(?:--([0-9]+))?", text):
            amount = float(match.group(1))
            if amount >= 2.0:
                overfull.append({
                    "points_too_wide": amount,
                    "line_start": int(match.group(2)),
                    "line_end": int(match.group(3) or match.group(2)),
                })
        if overfull:
            warnings.append({"kind": "overfull_hbox", "count": len(overfull), "examples": overfull[:10]})
        severe_overfull = [item for item in overfull if item["points_too_wide"] >= 10.0]
        if severe_overfull:
            issues.append(f"main.log contains {len(severe_overfull)} severe Overfull \\\\hbox warning(s)")

        rerun_needed = "Rerun to get cross-references right" in text or "Label(s) may have changed" in text
        if rerun_needed:
            warnings.append({"kind": "rerun_needed", "count": 1})

        return {
            "ok": not issues,
            "issues": issues,
            "warnings": warnings,
            "overfull_hbox_count": len(overfull),
            "severe_overfull_hbox_count": len(severe_overfull),
        }

    def audit_diagram_provenance(self, paper_dir: str | Path) -> dict[str, Any]:
        """Verify required framework diagrams have PaperBanana/Gemini provenance metadata."""
        paper_dir = Path(paper_dir)
        figures_dir = paper_dir / "figures"
        diagram_stack = self.cfg.get("diagram_stack", {}) if isinstance(self.cfg, dict) else {}
        current_main = str(diagram_stack.get("paperbanana_main_model_name", "") or "")
        current_image = str(diagram_stack.get("paperbanana_image_model_name", "") or "")
        issues: list[str] = []
        diagrams: list[dict[str, Any]] = []
        issue_diagrams: list[dict[str, Any]] = []

        for name in self.REQUIRED_DIAGRAMS:
            path = figures_dir / name
            entry: dict[str, Any] = {
                "figure": name,
                "path": str(path),
                "exists": path.exists(),
                "sidecar_path": str(Path(str(path) + self.SIDE_CAR_SUFFIX)),
                "requires_regeneration": False,
            }
            if not path.exists():
                entry["issues"] = ["missing required diagram"]
                entry["requires_regeneration"] = True
                diagrams.append(entry)
                issue_diagrams.append(entry)
                issues.append(f"{name}: missing required diagram")
                continue

            try:
                with Image.open(path) as img:
                    entry["size"] = [img.size[0], img.size[1]]
                    entry["format"] = img.format
            except Exception as exc:
                entry["issues"] = [f"cannot read image: {exc}"]
                entry["requires_regeneration"] = True
                diagrams.append(entry)
                issue_diagrams.append(entry)
                issues.append(f"{name}: cannot read image")
                continue

            sidecar_path = Path(str(path) + self.SIDE_CAR_SUFFIX)
            entry_issues: list[str] = []
            metadata: dict[str, Any] = {}
            visual_origin: dict[str, Any] | None = None
            provenance_status = "unverified"
            if sidecar_path.exists():
                try:
                    metadata = json.loads(sidecar_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    entry_issues.append(f"invalid PaperBanana sidecar JSON: {exc}")
            else:
                visual_origin = self._audit_diagram_origin_visual(path)
                status = str((visual_origin or {}).get("status", "") or "")
                confidence = str((visual_origin or {}).get("confidence", "") or "")
                blocking_visual_issues = [
                    issue for issue in (visual_origin or {}).get("issues", [])
                    if issue.get("severity") == "blocking"
                ]
                if status == "likely_paperbanana_gemini" and confidence in {"high", "medium"} and not blocking_visual_issues:
                    provenance_status = "visual_inferred_paperbanana_gemini"
                elif status in {"unavailable", "disabled"}:
                    entry_issues.append("missing PaperBanana sidecar and visual provenance audit is unavailable")
                else:
                    entry_issues.append(
                        "missing PaperBanana sidecar and visual audit did not accept diagram as PaperBanana+Gemini "
                        f"({status or 'unknown'}, confidence={confidence or 'unknown'})"
                    )

            entry["metadata"] = metadata
            entry["visual_origin_audit"] = visual_origin
            backend = str(metadata.get("backend", "") or metadata.get("generator", "") or "").lower()
            provider = str(metadata.get("provider", "") or "").lower()
            main_model = str(metadata.get("main_model_name", "") or "")
            image_model = str(metadata.get("image_model_name", "") or "")

            if sidecar_path.exists():
                provenance_status = "sidecar_verified"
                if backend and backend != "paperbanana":
                    entry_issues.append(f"backend is not paperbanana: {backend}")
                elif not backend:
                    entry_issues.append("backend is not recorded as paperbanana")
                if provider and provider not in self.APPROVED_PAPERBANANA_IMAGE_PROVIDERS:
                    entry_issues.append(f"provider is not an approved PaperBanana image provider: {provider}")
                elif not provider:
                    entry_issues.append("provider is not recorded")
                if main_model and not self._model_is_gemini(main_model):
                    entry_issues.append(f"main model is not Gemini: {main_model}")
                if image_model and not self._model_is_approved_paperbanana_image_model(image_model):
                    entry_issues.append(f"image model is not approved for PaperBanana: {image_model}")
                if current_main and main_model and main_model != current_main:
                    entry_issues.append(f"main model differs from current PaperBanana config: {main_model} != {current_main}")
                if current_image and image_model and image_model != current_image:
                    entry_issues.append(f"image model differs from current PaperBanana config: {image_model} != {current_image}")

            entry["provenance_status"] = provenance_status

            entry["issues"] = entry_issues
            entry["requires_regeneration"] = bool(entry_issues)
            if entry_issues:
                issue_diagrams.append(entry)
                issues.append(f"{name}: " + "; ".join(entry_issues[:3]))
            diagrams.append(entry)

        return {
            "ok": not issues,
            "issues": issues,
            "required_diagrams": list(self.REQUIRED_DIAGRAMS),
            "diagrams": diagrams,
            "issue_diagrams": issue_diagrams,
            "requires_regeneration": any(item["requires_regeneration"] for item in diagrams),
        }

    def _audit_diagram_origin_visual(self, path: Path) -> dict[str, Any] | None:
        auditor = self.figure_text_auditor
        if auditor is None or not hasattr(auditor, "audit_diagram_origin"):
            return {
                "figure": path.name,
                "path": str(path),
                "status": "unavailable",
                "confidence": "low",
                "summary": "No visual provenance auditor configured",
                "visual_evidence": [],
                "issues": [],
                "model": None,
                "error": None,
            }
        return auditor.audit_diagram_origin(
            path,
            context=(
                "Required ARA framework diagram. Accept as existing PaperBanana+Gemini output if the visual style "
                "is rich, polished, semantically grouped, and text is mostly correct; reject GPT-like, plain matplotlib/manual, "
                "or visibly malformed diagrams."
            ),
        )

    def audit_tables(self, paper_dir: str | Path) -> dict[str, Any]:
        """Check table environments for captions, labels, and likely width problems."""
        paper_dir = Path(paper_dir)
        issues: list[str] = []
        tables: list[dict[str, Any]] = []
        for rel_path, text in self._iter_tex_files(paper_dir):
            for idx, match in enumerate(re.finditer(r"\\begin\{table\}[\s\S]*?\\end\{table\}", text), start=1):
                block = match.group(0)
                line_no = text[:match.start()].count("\n") + 1
                entry: dict[str, Any] = {"file": rel_path, "index": idx, "line": line_no, "issues": []}
                if "\\caption" not in block:
                    entry["issues"].append("missing caption")
                if "\\label" not in block:
                    entry["issues"].append("missing label")
                tabular_match = re.search(r"\\begin\{tabular\}\{([^}]*)\}", block)
                if tabular_match:
                    spec = re.sub(r"[^lcrpmbX]", "", tabular_match.group(1))
                    entry["column_count_estimate"] = len(spec)
                    if len(spec) >= 9 and all(token not in block for token in ("resizebox", "adjustbox", "\\small", "\\scriptsize", "\\footnotesize")):
                        entry["issues"].append("wide table has no explicit width/font-size control")
                if entry["issues"]:
                    issues.append(f"{rel_path}:{line_no}: table issue(s): {', '.join(entry['issues'])}")
                tables.append(entry)
        return {"ok": not issues, "issues": issues, "tables": tables, "table_count": len(tables)}

    def audit_labels(self, paper_dir: str | Path) -> dict[str, Any]:
        """Check duplicate labels and references that have no matching local label."""
        paper_dir = Path(paper_dir)
        labels: dict[str, list[dict[str, Any]]] = {}
        refs: list[dict[str, Any]] = []
        issues: list[str] = []
        for rel_path, text in self._iter_tex_files(paper_dir):
            for match in re.finditer(r"\\label\{([^}]+)\}", text):
                line_no = text[:match.start()].count("\n") + 1
                labels.setdefault(match.group(1), []).append({"file": rel_path, "line": line_no})
            for match in re.finditer(r"\\(?:ref|eqref|autoref|cref|Cref)\{([^}]+)\}", text):
                line_no = text[:match.start()].count("\n") + 1
                for key in [item.strip() for item in match.group(1).split(",") if item.strip()]:
                    if key.startswith("#"):
                        continue
                    refs.append({"key": key, "file": rel_path, "line": line_no})

        duplicate_labels = {
            key: hits for key, hits in labels.items() if len(hits) > 1
        }
        for key, hits in duplicate_labels.items():
            issues.append(f"Duplicate label `{key}` at " + ", ".join(f"{h['file']}:{h['line']}" for h in hits[:5]))

        missing_refs = [ref for ref in refs if ref["key"] not in labels]
        for ref in missing_refs[:20]:
            issues.append(f"Reference `{ref['key']}` has no matching label at {ref['file']}:{ref['line']}")

        return {
            "ok": not issues,
            "issues": issues,
            "label_count": len(labels),
            "reference_count": len(refs),
            "duplicate_labels": duplicate_labels,
            "missing_refs": missing_refs,
        }

    def audit_formulas(self, paper_dir: str | Path) -> dict[str, Any]:
        """Static formula and symbol checks for LaTeX math blocks."""
        paper_dir = Path(paper_dir)
        issues: list[str] = []
        formulas: list[dict[str, Any]] = []
        defined_macros = self._collect_defined_math_macros(paper_dir)
        allowed_commands = self.COMMON_MATH_COMMANDS | defined_macros

        for rel_path, text in self._iter_tex_files(paper_dir):
            stripped = self._strip_latex_comments(text)
            for line_no, line in enumerate(stripped.splitlines(), start=1):
                if line.count("$") % 2:
                    issues.append(f"{rel_path}:{line_no}: odd number of dollar math delimiters")

            for formula in self._extract_math_blocks(stripped):
                formula["file"] = rel_path
                formulas.append(formula)
                body = formula["body"]
                line_no = formula["line"]
                if ">=" in body or "<=" in body:
                    issues.append(f"{rel_path}:{line_no}: use \\ge/\\le instead of raw >=/<= in math")
                if "+/-" in body or "+-" in body:
                    issues.append(f"{rel_path}:{line_no}: use \\pm instead of +/- or +- in math")
                has_left = re.search(r"\\left\b", body) is not None
                has_right = re.search(r"\\right\b", body) is not None
                if has_left and not has_right:
                    issues.append(f"{rel_path}:{line_no}: \\left without matching \\right")
                if has_right and not has_left:
                    issues.append(f"{rel_path}:{line_no}: \\right without matching \\left")

                unknown_commands = sorted({
                    cmd for cmd in re.findall(r"\\([A-Za-z]+)", body)
                    if cmd not in allowed_commands
                })
                # The compiler catches truly undefined commands; keep this focused on likely typos.
                likely_typos = [cmd for cmd in unknown_commands if len(cmd) >= 4 and cmd.lower() == cmd]
                if likely_typos:
                    issues.append(
                        f"{rel_path}:{line_no}: math command(s) not recognized by audit whitelist: "
                        + ", ".join(likely_typos[:8])
                    )

                symbols = self._extract_formula_symbols(body)
                if formula["kind"] == "display" and len(symbols) >= 4:
                    context = self._line_window(stripped, line_no, before=3, after=3)
                    if not self.SYMBOL_CONTEXT_RE.search(context):
                        issues.append(
                            f"{rel_path}:{line_no}: displayed formula has several symbols without nearby definition context "
                            f"({', '.join(symbols[:8])})"
                        )

        return {
            "ok": not issues,
            "issues": issues,
            "formula_count": len(formulas),
            "sample_formulas": formulas[:20],
            "defined_math_macros": sorted(defined_macros),
        }

    def _lint_script(self, script_text: str) -> list[str]:
        issues: list[str] = []
        if "fig.text(" in script_text and "tight_layout(" in script_text:
            issues.append("Global fig.text annotations combined with tight_layout can cause overlap")
        if script_text.count("fig.text(") > 1:
            issues.append("Multiple figure-level text annotations increase overlap risk")
        if len(re.findall(r"ax\.text\(", script_text)) > 36:
            issues.append("Too many inline text annotations may overcrowd the figure")
        if 'aspect="auto"' in script_text or "aspect='auto'" in script_text:
            issues.append("Heatmaps using aspect='auto' can look stretched in multi-panel figures")
        for match in re.finditer(r"subplots\(2,\s*2,\s*figsize=\(([^,]+),\s*([^)]+)\)", script_text):
            try:
                width = float(match.group(1).strip())
                height = float(match.group(2).strip())
            except Exception:
                continue
            if width < 13.5 or height < 10.0:
                issues.append(f"2x2 multi-panel figure is too small ({width}x{height})")
        if re.search(r"fig\.text\([\s\S]{160,}?ha=", script_text):
            issues.append("A very long figure-level text block is likely to collide with panel content")
        return issues

    def _content_touching_image_edges(self, image: Image.Image) -> list[str]:
        """Detect likely clipping by checking for non-background pixels on image edges."""
        rgb = image.convert("RGB")
        width, height = rgb.size
        margin = min(self.EDGE_CONTENT_MARGIN_PX, max(width, height))
        if margin <= 0:
            return []

        def non_background_fraction(box: tuple[int, int, int, int]) -> float:
            region = rgb.crop(box)
            pixels = list(region.getdata())
            if not pixels:
                return 0.0
            # Matplotlib paper figures are saved on white backgrounds. A generous
            # threshold catches black clipped text/spines without reacting to
            # antialiased near-white background pixels.
            non_background = sum(1 for red, green, blue in pixels if min(red, green, blue) < 245)
            return non_background / len(pixels)

        edge_boxes = {
            "top": (0, 0, width, margin),
            "bottom": (0, max(height - margin, 0), width, height),
            "left": (0, 0, margin, height),
            "right": (max(width - margin, 0), 0, width, height),
        }
        return [
            edge
            for edge, box in edge_boxes.items()
            if non_background_fraction(box) >= self.EDGE_CONTENT_FRACTION_THRESHOLD
        ]

    @staticmethod
    def _extract_includegraphics_refs(tex_text: str) -> list[str]:
        refs: list[str] = []
        for match in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex_text):
            name = Path(match.strip()).name
            if name and name not in refs:
                refs.append(name)
        return refs

    def _extract_paper_figure_refs(self, paper_dir: Path) -> list[str]:
        refs: list[str] = []
        rel_paths = ["main.tex"]
        sections_dir = paper_dir / "sections"
        if sections_dir.exists():
            rel_paths.extend(
                str(path.relative_to(paper_dir))
                for path in sorted(sections_dir.glob("*.tex"))
            )
        for rel_path in rel_paths:
            path = paper_dir / rel_path
            if not path.exists():
                continue
            tex = path.read_text(encoding="utf-8", errors="ignore")
            for ref in self._extract_includegraphics_refs(tex):
                if ref not in refs:
                    refs.append(ref)
        return refs

    def _iter_tex_files(self, paper_dir: Path) -> list[tuple[str, str]]:
        rel_paths = ["main.tex", "math_commands.tex"]
        sections_dir = paper_dir / "sections"
        if sections_dir.exists():
            rel_paths.extend(str(path.relative_to(paper_dir)) for path in sorted(sections_dir.glob("*.tex")))
        result: list[tuple[str, str]] = []
        for rel_path in rel_paths:
            path = paper_dir / rel_path
            if path.exists():
                result.append((rel_path, path.read_text(encoding="utf-8", errors="ignore")))
        return result

    @staticmethod
    def _strip_latex_comments(text: str) -> str:
        cleaned_lines = []
        for line in text.splitlines():
            cut = None
            for match in re.finditer("%", line):
                if match.start() == 0 or line[match.start() - 1] != "\\":
                    cut = match.start()
                    break
            cleaned_lines.append(line[:cut] if cut is not None else line)
        return "\n".join(cleaned_lines)

    def _collect_defined_math_macros(self, paper_dir: Path) -> set[str]:
        macros: set[str] = set()
        for rel_path, text in self._iter_tex_files(paper_dir):
            if rel_path != "math_commands.tex" and "\\newcommand" not in text and "\\DeclareMathOperator" not in text:
                continue
            for match in re.finditer(r"\\(?:newcommand|renewcommand)\s*\{?\\([A-Za-z]+)\}?", text):
                macros.add(match.group(1))
            for match in re.finditer(r"\\DeclareMathOperator\*?\s*\{\\([A-Za-z]+)\}", text):
                macros.add(match.group(1))
        return macros

    @staticmethod
    def _extract_math_blocks(text: str) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        display_patterns = [
            r"\\begin\{(?:equation|equation\*|align|align\*|aligned|gather|gather\*|multline|multline\*)\}([\s\S]*?)\\end\{(?:equation|equation\*|align|align\*|aligned|gather|gather\*|multline|multline\*)\}",
            r"\\\[([\s\S]*?)\\\]",
        ]
        occupied: list[tuple[int, int]] = []
        for pattern in display_patterns:
            for match in re.finditer(pattern, text):
                line_no = text[:match.start()].count("\n") + 1
                blocks.append({"kind": "display", "line": line_no, "body": match.group(1).strip()})
                occupied.append((match.start(), match.end()))

        def in_display(pos: int) -> bool:
            return any(start <= pos < end for start, end in occupied)

        for match in re.finditer(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$", text, flags=re.DOTALL):
            if in_display(match.start()):
                continue
            body = match.group(1).strip()
            if not body or "\n\n" in body:
                continue
            line_no = text[:match.start()].count("\n") + 1
            blocks.append({"kind": "inline", "line": line_no, "body": body})

        blocks.sort(key=lambda item: item["line"])
        return blocks

    @staticmethod
    def _extract_formula_symbols(body: str) -> list[str]:
        scrubbed = re.sub(r"\\(?:mathrm|mathbf|mathit|mathcal|mathbb|text|operatorname)\{[^}]*\}", " ", body)
        scrubbed = re.sub(r"\\[A-Za-z]+", " ", scrubbed)
        scrubbed = re.sub(r"[0-9]+(?:\.[0-9]+)?", " ", scrubbed)
        symbols = sorted(set(re.findall(r"\b[A-Za-z]\b", scrubbed)))
        greek = sorted(set("\\" + cmd for cmd in re.findall(
            r"\\(alpha|beta|gamma|delta|epsilon|varepsilon|theta|lambda|mu|sigma|tau|phi|psi|omega)",
            body,
        )))
        return [*symbols, *greek]

    @staticmethod
    def _line_window(text: str, line_no: int, before: int = 2, after: int = 2) -> str:
        lines = text.splitlines()
        start = max(0, line_no - before - 1)
        end = min(len(lines), line_no + after)
        return "\n".join(lines[start:end])

    @staticmethod
    def _model_is_gemini(model_name: str) -> bool:
        lowered = model_name.strip().lower()
        return lowered.startswith("gemini") or lowered.startswith("google/")

    @classmethod
    def _model_is_approved_paperbanana_image_model(cls, model_name: str) -> bool:
        lowered = model_name.strip().lower()
        return (
            cls._model_is_gemini(model_name)
            or lowered.startswith("gpt-image-")
            or lowered.startswith("openai/gpt-image-")
        )

    @staticmethod
    def _find_pattern_lines(path: Path, pattern: re.Pattern[str]) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        hits: list[dict[str, Any]] = []
        for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            if pattern.search(line):
                hits.append({"file": str(path), "line": line_no, "text": line.strip()})
        return hits

    def _find_revision_language_hits(self, path: Path, rel_path: str) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        hits: list[dict[str, Any]] = []
        for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            for pattern in self.REVISION_META_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                hits.append({
                    "file": rel_path,
                    "line": line_no,
                    "match": match.group(0),
                    "text": line.strip(),
                })
        return hits

    def _audit_paper_figure_text(self, figures_dir: Path, figure_refs: list[str]) -> dict[str, Any]:
        auditor = self.figure_text_auditor
        if auditor is None:
            return {
                "enabled": False,
                "available": False,
                "backend": None,
                "model": None,
                "max_images_per_paper": 0,
                "analyzed_figures": [],
                "skipped_figures": [],
                "issue_figures": [],
                "issue_count": 0,
            }

        available = auditor.is_available()
        max_images = auditor.max_images_per_paper if available else 0
        analyzed: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        issue_figures: list[dict[str, Any]] = []

        if not available:
            return {
                "enabled": True,
                "available": False,
                "backend": getattr(auditor, "backend", None),
                "model": getattr(auditor, "model", None),
                "max_images_per_paper": max_images,
                "analyzed_figures": analyzed,
                "skipped_figures": skipped,
                "issue_figures": issue_figures,
                "issue_count": 0,
            }

        for ref in figure_refs:
            path = figures_dir / ref
            if not path.exists():
                skipped.append({"figure": ref, "reason": "missing"})
                continue
            if len(analyzed) >= max_images:
                skipped.append({"figure": ref, "reason": "max_images_per_paper"})
                continue
            result = auditor.audit_figure(path, context=f"Referenced by manuscript as {ref}")
            analyzed.append(result)
            if result.get("status") == "issues_found":
                issue_figures.append(result)

        return {
            "enabled": True,
            "available": True,
            "backend": getattr(auditor, "backend", None),
            "model": getattr(auditor, "model", None),
            "max_images_per_paper": max_images,
            "analyzed_figures": analyzed,
            "skipped_figures": skipped,
            "issue_figures": issue_figures,
            "issue_count": len(issue_figures),
        }
