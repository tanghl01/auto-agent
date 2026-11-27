#!/usr/bin/env python3
"""Compare PaperBanana diagram generation across image models."""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
PUBLIC_ARA_ROOT = REPO_ROOT.parent / "ara"
if PUBLIC_ARA_ROOT.exists() and str(PUBLIC_ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(PUBLIC_ARA_ROOT))

from ara.config import load_config
from ara.tools.diagram_generator import DiagramGenerator
from ara.tools.figure_text_auditor import FigureTextAuditor


MODEL_ALIASES = {
    "gpt-image-2": "gpt-image-2",
    "gemini-banana-2": "gemini-3.1-flash-image-preview",
    "nano-banana-2": "gemini-3.1-flash-image-preview",
}

TEST_CASES = [
    {
        "id": "scientific_agent_architecture",
        "kind": "system",
        "title": "Uncertainty-Aware Scientific Agent Pipeline",
        "caption": "System architecture for an uncertainty-aware automated research agent.",
        "text": (
            "The paper introduces an automated research agent that proposes hypotheses, retrieves papers, "
            "runs small experiments, checks statistical validity, and writes a manuscript. The core method "
            "has five modules: literature retrieval, hypothesis planner, experiment executor, uncertainty "
            "calibrator, and manuscript verifier. The uncertainty calibrator computes selective risk, "
            "coverage, and abstention decisions. The diagram should show data flow, feedback loops, audit "
            "checkpoints, and the final paper output. Visible labels must be short, correctly spelled, and "
            "not split inside words."
        ),
    },
    {
        "id": "openml_calibration_experiment",
        "kind": "experiment",
        "title": "OpenML Selective Calibration Benchmark",
        "caption": "Experimental pipeline for an OpenML selective-calibration benchmark.",
        "text": (
            "The experiment evaluates selective calibration on 15 OpenML tabular datasets. Data are split "
            "into train, validation, calibration, and test partitions. Baselines include max softmax, "
            "temperature scaling, vector scaling, isotonic calibration, and classwise temperature scaling. "
            "Metrics include negative log likelihood, expected calibration error, AURC, coverage at 1% "
            "risk, and selective risk at 80% coverage. The diagram should include dataset preparation, "
            "model fitting, calibration, threshold sweep, paired statistical tests, and reporting. Avoid "
            "tiny text, overlapping legends, and malformed labels."
        ),
    },
]


def format_metric(value: Any, *, decimals: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.{decimals}f}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.yaml")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "reports" / "paperbanana_image_model_comparison")
    parser.add_argument("--main-model", default="gemini-3.1-pro-preview")
    parser.add_argument(
        "--models",
        nargs="+",
        default=["gpt-image-2", "gemini-banana-2"],
        help="Image models or aliases to compare.",
    )
    parser.add_argument("--judge-model", default="gpt-4.1-mini")
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument(
        "--no-preflight",
        action="store_true",
        help="Skip direct image API availability checks before invoking PaperBanana.",
    )
    return parser.parse_args()


def resolve_model(name: str) -> str:
    return MODEL_ALIASES.get(name, name)


def model_slug(model_name: str) -> str:
    return model_name.replace("/", "_").replace(".", "_").replace("-", "_")


def build_generator(base_cfg: dict[str, Any], *, main_model: str, image_model: str) -> DiagramGenerator:
    cfg = json.loads(json.dumps(base_cfg))
    diag_cfg = cfg.setdefault("diagrams", {})
    diag_cfg["enabled"] = True
    diag_cfg["backend"] = "paperbanana"
    diag_cfg["paperbanana_main_model_name"] = main_model
    diag_cfg["paperbanana_image_model_name"] = image_model
    return DiagramGenerator(cfg)


def generate_case(generator: DiagramGenerator, case: dict[str, str], output_path: Path) -> tuple[bool, float, str | None]:
    started = time.perf_counter()
    if case["kind"] == "system":
        result = generator.generate_system_diagram(case["title"], case["text"], str(output_path))
    else:
        result = generator.generate_experiment_diagram(case["text"], str(output_path))
    elapsed = time.perf_counter() - started
    return bool(result), elapsed, result


def image_info(path: Path) -> dict[str, Any]:
    with Image.open(path) as img:
        return {
            "size": [img.size[0], img.size[1]],
            "format": img.format,
            "bytes": path.stat().st_size,
        }


def audit_text(path: Path, case: dict[str, str], model: str) -> dict[str, Any]:
    auditor = FigureTextAuditor(
        {
            "audit": {
                "figure_text": {
                    "enabled": True,
                    "backend": "openai",
                    "model": model,
                    "max_images_per_paper": 12,
                }
            }
        }
    )
    return auditor.audit_figure(path, context=case["caption"])


def score_image(path: Path, case: dict[str, str], model: str) -> dict[str, Any]:
    if not os.environ.get("OPENAI_API_KEY"):
        return {"error": "OPENAI_API_KEY is not configured"}
    from openai import OpenAI

    client = OpenAI()
    image_b64 = base64.b64encode(path.read_bytes()).decode("utf-8")
    prompt = (
        "You are judging a scientific diagram for a machine-learning paper. "
        "Return JSON only. Score each criterion from 1 to 10, where 10 is best. "
        "Criteria: scientific_fidelity, text_legibility, layout_clarity, visual_polish, "
        "publication_readiness, caption_alignment, overall. Also include a short rationale "
        "and any blocking_issues as a list. "
        f"Figure caption: {case['caption']}\nSource context: {case['text'][:1800]}"
    )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                ],
            }
        ],
        response_format={"type": "json_object"},
    )
    raw = response.choices[0].message.content or "{}"
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"error": "judge returned non-JSON", "raw": raw}


def preflight_image_model(model_name: str) -> str | None:
    """Return an error string when a direct OpenAI image model is unavailable."""

    canonical = model_name.removeprefix("openai/")
    if not canonical.startswith("gpt-image-"):
        return None
    if not os.environ.get("OPENAI_API_KEY"):
        return "OPENAI_API_KEY is not configured"

    from openai import OpenAI

    try:
        OpenAI().images.generate(
            model=canonical,
            prompt="Preflight: simple three-box scientific pipeline diagram.",
            size="1024x1024",
            quality="low",
        )
    except Exception as exc:  # noqa: BLE001 - report provider-specific availability errors verbatim.
        return str(exc)
    return None


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# PaperBanana Image Model Comparison",
        "",
        f"- Main model: `{report['main_model']}`",
        f"- Judge model: `{report['judge_model']}`",
        f"- Models: `{', '.join(report['models'])}`",
        "",
        "## Summary",
        "",
        "| Model | Generated | Text issues | Mean overall | Mean publication readiness | Mean generation seconds |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model, summary in report["summary_by_model"].items():
        lines.append(
            f"| `{model}` | {summary['generated']} | {summary['text_issue_count']} | "
            f"{summary['mean_overall']:.2f} | {summary['mean_publication_readiness']:.2f} | "
            f"{format_metric(summary['mean_generation_seconds'])} |"
        )
    lines.extend(["", f"Winner by mean overall score: `{report['winner']}`", "", "## Runs", ""])
    lines.append("| Case | Model | Image | Text audit | Overall | Readiness | Seconds |")
    lines.append("| --- | --- | --- | --- | ---: | ---: | ---: |")
    for run in report["runs"]:
        score = run.get("score", {})
        overall = score.get("overall", 0)
        readiness = score.get("publication_readiness", 0)
        text_status = run.get("text_audit", {}).get("status", "n/a")
        rel = Path(run["image_path"]).relative_to(REPO_ROOT)
        seconds = format_metric(run.get("generation_seconds"))
        lines.append(
            f"| `{run['case_id']}` | `{run['image_model']}` | `{rel}` | `{text_status}` | "
            f"{float(overall):.1f} | {float(readiness):.1f} | {seconds} |"
        )
    lines.extend(["", "## Notes", ""])
    for run in report["runs"]:
        if run.get("error"):
            lines.append(f"- `{run['case_id']}` / `{run['image_model']}` unavailable: {run['error']}")
        score = run.get("score", {})
        rationale = score.get("rationale")
        if rationale:
            lines.append(f"- `{run['case_id']}` / `{run['image_model']}`: {rationale}")
    return "\n".join(lines) + "\n"


def summarize(runs: list[dict[str, Any]], models: list[str]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for model in models:
        model_runs = [run for run in runs if run["image_model"] == model]
        generated = [run for run in model_runs if run.get("ok")]
        scores = [run.get("score", {}) for run in generated]
        overall = [float(score.get("overall", 0) or 0) for score in scores]
        readiness = [float(score.get("publication_readiness", 0) or 0) for score in scores]
        text_issues = sum(len(run.get("text_audit", {}).get("issues", []) or []) for run in generated)
        seconds = [float(run["generation_seconds"]) for run in generated if run.get("generation_seconds") is not None]
        summary[model] = {
            "generated": len(generated),
            "text_issue_count": text_issues,
            "mean_overall": sum(overall) / len(overall) if overall else 0.0,
            "mean_publication_readiness": sum(readiness) / len(readiness) if readiness else 0.0,
            "mean_generation_seconds": sum(seconds) / len(seconds) if seconds else None,
        }
    return summary


def main() -> int:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    image_dir = args.output_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    base_cfg = load_config(str(args.config))
    models = [resolve_model(name) for name in args.models]
    runs: list[dict[str, Any]] = []

    for image_model in models:
        preflight_error = None if args.no_preflight else preflight_image_model(image_model)
        if preflight_error:
            for case in TEST_CASES:
                out = image_dir / f"{case['id']}__{model_slug(image_model)}.png"
                runs.append(
                    {
                        "case_id": case["id"],
                        "case_kind": case["kind"],
                        "main_model": args.main_model,
                        "image_model": image_model,
                        "image_path": str(out),
                        "ok": False,
                        "generation_seconds": None,
                        "error": preflight_error,
                    }
                )
            continue

        generator = build_generator(base_cfg, main_model=args.main_model, image_model=image_model)
        for case in TEST_CASES:
            out = image_dir / f"{case['id']}__{model_slug(image_model)}.png"
            run: dict[str, Any] = {
                "case_id": case["id"],
                "case_kind": case["kind"],
                "main_model": args.main_model,
                "image_model": image_model,
                "image_path": str(out),
                "ok": False,
            }
            if args.skip_existing and out.exists():
                ok, elapsed = True, None
                run["reused_existing"] = True
            else:
                ok, elapsed, _ = generate_case(generator, case, out)
            run["ok"] = ok and out.exists()
            run["generation_seconds"] = elapsed
            if run["ok"]:
                run["image_info"] = image_info(out)
                run["text_audit"] = audit_text(out, case, args.judge_model)
                run["score"] = score_image(out, case, args.judge_model)
            runs.append(run)

    summary = summarize(runs, models)
    winner = max(summary, key=lambda model: (summary[model]["mean_overall"], -summary[model]["text_issue_count"]))
    report = {
        "main_model": args.main_model,
        "judge_model": args.judge_model,
        "models": models,
        "winner": winner,
        "summary_by_model": summary,
        "runs": runs,
    }
    (args.output_dir / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.output_dir / "comparison.md").write_text(render_markdown(report), encoding="utf-8")
    print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
