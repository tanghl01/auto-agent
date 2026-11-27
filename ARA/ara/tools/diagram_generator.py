"""Diagram generator — produce academic figures via PaperBanana, OpenAI GPT-Image, or Gemini Imagen."""

import asyncio
import base64
import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class DiagramGenerator:
    """Generate professional academic diagrams.

    Priority order:
    1. PaperBanana (multi-agent pipeline with reference-driven generation)
    2. OpenAI GPT-Image API
    3. Gemini Imagen API
    4. Fallback to matplotlib (handled by downstream callers)
    """

    IMAGEN_MODEL = "imagen-4.0-generate-001"
    OPENAI_IMAGE_MODEL = "gpt-image-2"

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        diag_cfg = cfg.get("diagrams", {})
        self.enabled = diag_cfg.get("enabled", True)
        self.backend = diag_cfg.get("backend", "auto")  # auto | paperbanana | openai | gemini
        self.number_of_images = diag_cfg.get("number_of_images", 1)
        self.aspect_ratio = diag_cfg.get("aspect_ratio", "16:9")
        self.google_api_key = os.environ.get("GOOGLE_API_KEY") or diag_cfg.get("google_api_key", "")
        self.openai_api_key = os.environ.get("OPENAI_API_KEY") or diag_cfg.get("openai_api_key", "")
        self.paperbanana_path = diag_cfg.get("paperbanana_path", str(Path.home() / "work" / "PaperBanana"))
        self.paperbanana_timeout_seconds = int(diag_cfg.get("paperbanana_timeout_seconds", 600))
        pb_defaults = self._load_paperbanana_model_defaults()
        self.paperbanana_main_model_name = (
            os.environ.get("PAPERBANANA_MAIN_MODEL_NAME")
            or diag_cfg.get("paperbanana_main_model_name", "")
            or pb_defaults.get("main_model_name", "")
            or ""
        )
        self.paperbanana_image_model_name = (
            os.environ.get("PAPERBANANA_IMAGE_MODEL_NAME")
            or diag_cfg.get("paperbanana_image_model_name", "")
            or pb_defaults.get("image_gen_model_name", "")
            or ""
        )

    def _load_paperbanana_model_defaults(self) -> dict[str, str]:
        config_path = Path(self.paperbanana_path) / "configs" / "model_config.yaml"
        if not config_path.exists():
            return {}
        try:
            import yaml

            payload = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            logger.warning("Could not read PaperBanana model config %s: %s", config_path, exc)
            return {}
        defaults = payload.get("defaults", {}) if isinstance(payload, dict) else {}
        return {
            "main_model_name": str(defaults.get("main_model_name", "") or ""),
            "image_gen_model_name": str(defaults.get("image_gen_model_name", "") or ""),
        }

    def is_available(self) -> bool:
        """Check if any diagram generation backend is available."""
        if not self.enabled:
            return False
        return self._paperbanana_available() or self._openai_available() or self._gemini_available()

    def requires_paperbanana(self) -> bool:
        return self.backend == "paperbanana"

    def paperbanana_ready(self) -> bool:
        return self._paperbanana_available()

    def _paperbanana_available(self) -> bool:
        if self.backend not in ("auto", "paperbanana"):
            return False
        pb_path = Path(self.paperbanana_path)
        return (pb_path / "agents").exists() and (pb_path / ".venv").exists()

    def _openai_available(self) -> bool:
        if self.backend not in ("auto", "openai"):
            return False
        return bool(self.openai_api_key)

    def _gemini_available(self) -> bool:
        if self.backend not in ("auto", "gemini"):
            return False
        if not self.google_api_key:
            return False
        try:
            import google.genai  # noqa: F401
            return True
        except ImportError:
            return False

    # ------------------------------------------------------------------
    # Unified generate
    # ------------------------------------------------------------------

    def generate_diagram(
        self,
        prompt: str,
        output_path: str,
        negative_prompt: str | None = None,
        method_text: str | None = None,
        caption: str | None = None,
    ) -> str | None:
        if not self.enabled:
            return None

        if self.requires_paperbanana():
            if not self._paperbanana_available():
                logger.warning("PaperBanana backend is required but not available")
                return None
            return self._generate_via_paperbanana(
                method_text=method_text or prompt,
                caption=caption or "System architecture overview",
                output_path=output_path,
            )

        # Try PaperBanana first
        if self._paperbanana_available():
            result = self._generate_via_paperbanana(
                method_text=method_text or prompt,
                caption=caption or "System architecture overview",
                output_path=output_path,
            )
            if result:
                return result
            logger.info("PaperBanana failed, trying fallback")

        # Try OpenAI GPT-Image
        if self._openai_available():
            result = self._generate_via_openai(prompt, output_path)
            if result:
                return result
            logger.info("OpenAI image gen failed, trying fallback")

        # Try Gemini Imagen
        if self._gemini_available():
            result = self._generate_via_gemini(prompt, output_path, negative_prompt)
            if result:
                return result

        logger.warning("All diagram backends failed")
        return None

    # ------------------------------------------------------------------
    # PaperBanana backend
    # ------------------------------------------------------------------

    def _generate_via_paperbanana(
        self, method_text: str, caption: str, output_path: str
    ) -> str | None:
        """Generate diagram using PaperBanana multi-agent pipeline."""
        try:
            pb_path = Path(self.paperbanana_path)
            venv_python = str(pb_path / ".venv" / "bin" / "python3")

            # Write a temp script that calls PaperBanana
            import json
            import tempfile
            script = f'''
import sys
sys.path.insert(0, "{pb_path}")
import asyncio
import base64
from pathlib import Path
from utils.config import ExpConfig

async def main():
    config = ExpConfig(
        dataset_name="PaperBananaBench",
        task_name="diagram",
        exp_mode="demo_planner_critic",
        retrieval_setting="none",
        main_model_name={json.dumps(self.paperbanana_main_model_name)},
        image_gen_model_name={json.dumps(self.paperbanana_image_model_name)},
    )

    from agents.planner_agent import PlannerAgent
    from agents.visualizer_agent import VisualizerAgent

    planner = PlannerAgent(exp_config=config)
    visualizer = VisualizerAgent(exp_config=config)

    data = {{
        "content": {json.dumps(method_text[:2000])},
        "visual_intent": {json.dumps(caption)},
        "top10_references": [],
        "additional_info": {{"rounded_ratio": "16:9"}},
    }}

    data = await planner.process(data)
    data = await visualizer.process(data)

    img_b64 = data.get("target_diagram_desc0_base64_jpg")
    if img_b64:
        img_data = base64.b64decode(img_b64)
        out = Path({json.dumps(output_path)})
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(img_data)
        print("SUCCESS")
    else:
        print("FAILED")

asyncio.run(main())
'''
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                f.write(script)
                script_path = f.name

            import subprocess
            env = os.environ.copy()
            result = subprocess.run(
                [venv_python, script_path],
                capture_output=True,
                text=True,
                timeout=self.paperbanana_timeout_seconds,
                cwd=str(pb_path),
                env=env,
            )
            os.unlink(script_path)

            if "SUCCESS" in result.stdout:
                self._ensure_minimum_output_size(output_path)
                self._write_paperbanana_sidecar(output_path, method_text=method_text, caption=caption)
                logger.info("PaperBanana diagram saved: %s", output_path)
                return output_path
            else:
                error_output = (result.stderr or result.stdout or "").strip()
                logger.warning("PaperBanana output: %s", error_output[:500])
                return None

        except Exception as e:
            logger.warning("PaperBanana diagram generation failed: %s", e)
            return None

    def _ensure_minimum_output_size(self, output_path: str) -> None:
        """Upscale PaperBanana outputs that are below the manuscript audit threshold."""
        out = Path(output_path)
        if not out.exists():
            return
        min_width, min_height = 1600, 900
        try:
            from PIL import Image

            with Image.open(out) as img:
                width, height = img.size
                if width >= min_width and height >= min_height:
                    return
                scale = max(min_width / max(width, 1), min_height / max(height, 1))
                new_size = (max(min_width, round(width * scale)), max(min_height, round(height * scale)))
                resized = img.convert("RGB").resize(new_size, Image.Resampling.LANCZOS)
                resized.save(out)
        except Exception as exc:
            logger.warning("Could not upscale PaperBanana output %s: %s", output_path, exc)

    def _write_paperbanana_sidecar(self, output_path: str, *, method_text: str, caption: str) -> None:
        out = Path(output_path)
        try:
            image_sha = hashlib.sha256(out.read_bytes()).hexdigest() if out.exists() else ""
            metadata = {
                "schema": "ara.paperbanana_figure.v1",
                "generator": "paperbanana",
                "backend": "paperbanana",
                "provider": self._guess_provider(self.paperbanana_image_model_name or self.paperbanana_main_model_name),
                "main_model_name": self.paperbanana_main_model_name,
                "image_model_name": self.paperbanana_image_model_name,
                "paperbanana_path": str(Path(self.paperbanana_path).resolve()),
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "caption": caption,
                "method_text_sha256": hashlib.sha256(method_text.encode("utf-8")).hexdigest(),
                "image_sha256": image_sha,
            }
            Path(str(out) + ".paperbanana.json").write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning("Could not write PaperBanana sidecar for %s: %s", output_path, exc)

    @staticmethod
    def _guess_provider(model_name: str) -> str:
        lowered = (model_name or "").strip().lower()
        if lowered.startswith("gemini") or lowered.startswith("google/"):
            return "gemini"
        if lowered.startswith("gpt-"):
            return "openai"
        if lowered.startswith("claude"):
            return "anthropic"
        if lowered.startswith("openrouter/"):
            return "openrouter"
        return "other" if lowered else "unset"

    # ------------------------------------------------------------------
    # OpenAI GPT-Image backend
    # ------------------------------------------------------------------

    def _generate_via_openai(self, prompt: str, output_path: str) -> str | None:
        """Generate diagram using OpenAI GPT-Image API."""
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.openai_api_key)
            response = client.images.generate(
                model=self.OPENAI_IMAGE_MODEL,
                prompt=prompt,
                n=1,
                size="1536x1024",
                quality="high",
                background="opaque",
                output_format="png",
            )

            if response.data and response.data[0].b64_json:
                img_data = base64.b64decode(response.data[0].b64_json)
                out = Path(output_path)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(img_data)
                logger.info("OpenAI diagram saved: %s", output_path)
                return str(out)

            logger.warning("OpenAI returned no image data")
            return None

        except Exception as e:
            logger.warning("OpenAI diagram generation failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Gemini Imagen backend
    # ------------------------------------------------------------------

    def _generate_via_gemini(
        self, prompt: str, output_path: str, negative_prompt: str | None = None
    ) -> str | None:
        """Generate diagram using Gemini Imagen API."""
        try:
            from google import genai

            client = genai.Client(api_key=self.google_api_key)
            generate_kwargs: dict[str, Any] = {
                "model": self.IMAGEN_MODEL,
                "prompt": prompt,
                "config": genai.types.GenerateImagesConfig(
                    number_of_images=self.number_of_images,
                    aspect_ratio=self.aspect_ratio,
                ),
            }
            response = client.models.generate_images(**generate_kwargs)

            if response.generated_images:
                image = response.generated_images[0].image
                out = Path(output_path)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(image.image_bytes)
                logger.info("Gemini diagram saved: %s", output_path)
                return str(out)

            logger.warning("Gemini returned no images")
            return None

        except Exception as e:
            logger.warning("Gemini diagram generation failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Convenience methods for downstream report and draft builders
    # ------------------------------------------------------------------

    def generate_system_diagram(
        self,
        paper_title: str,
        method_description: str,
        output_path: str,
    ) -> str | None:
        prompt = (
            f"Create a professional academic system architecture diagram for a NeurIPS/ICML-quality research paper.\n\n"
            f"Paper title: '{paper_title}'\n\n"
            f"Method details:\n{method_description[:1500]}\n\n"
            f"DIAGRAM REQUIREMENTS (follow strictly):\n"
            f"- Use a SIDE-BY-SIDE or MULTI-COLUMN layout comparing baseline vs proposed approach when applicable\n"
            f"- Include 12-18 labeled components (boxes, nodes) with SPECIFIC technical details inside each box "
            f"(hyperparameters like LR=5e-5, model names, dataset names, exact numbers from the method)\n"
            f"- Use 5-6 SEMANTICALLY MEANINGFUL colors: blue for baseline/input, green for proposed/output, "
            f"purple for models, orange for processing steps, yellow-dashed for novel contributions\n"
            f"- Add ICONS inside boxes: document icons for datasets, gear icons for processing, "
            f"calculator icons for evaluation, chart icons for results\n"
            f"- Include mathematical formulas/equations inline where relevant (e.g. s_i = a_i - b(p_i))\n"
            f"- Use colored background PANELS to group related components visually\n"
            f"- Add a LEGEND bar at the top or bottom mapping colors/icons to their meanings\n"
            f"- Use VARIED arrow types: solid for data flow, dashed for optional/feedback paths, "
            f"curved arrows for iterative loops\n"
            f"- Include 3-5 annotations/callouts with specific metrics or key insights\n"
            f"- Use typographic hierarchy: bold for titles, regular for descriptions, "
            f"italic for annotations, subscripts for indices\n"
            f"- Spell every visible label exactly; do not invent corrupted words, duplicate words, "
            f"or use clipped text; keep labels short enough to fit inside boxes\n"
            f"- Mark the KEY CONTRIBUTION with a yellow dashed border or highlight\n"
            f"- Clean white background, sans-serif fonts, publication quality at 300 DPI\n"
            f"- The diagram should be self-contained: a reader should understand the method "
            f"from the diagram alone without reading the paper text"
        )
        negative_prompt = (
            "watermark, blurry, low resolution, hand-drawn, cartoon, 3D rendering, "
            "photograph, gradient background, empty boxes, generic labels, "
            "too few components, plain flowchart without icons or colors"
        )
        return self.generate_diagram(
            prompt, output_path, negative_prompt,
            method_text=method_description,
            caption=f"System architecture of {paper_title}",
        )

    def generate_experiment_diagram(
        self,
        experiment_setup: str,
        output_path: str,
    ) -> str | None:
        prompt = (
            f"Create a professional academic experiment pipeline diagram for a NeurIPS/ICML-quality paper.\n\n"
            f"Experiment details:\n{experiment_setup[:1500]}\n\n"
            f"DIAGRAM REQUIREMENTS (follow strictly):\n"
            f"- Show the COMPLETE experimental pipeline from data preparation to final evaluation\n"
            f"- Include 10-15 components with SPECIFIC details: dataset names and sizes, "
            f"model names and parameter counts, exact hyperparameters, metric names\n"
            f"- Use SEMANTIC color coding: blue for data/inputs, green for models, "
            f"orange for training steps, purple for evaluation, red/green for results comparison\n"
            f"- Add ICONS: database icons for datasets, GPU/chip icons for training, "
            f"chart/graph icons for evaluation metrics, checkmark/cross for pass/fail\n"
            f"- Include embedded MINI-VISUALIZATIONS where appropriate: small bar charts "
            f"for accuracy comparisons, small tables for key hyperparameters\n"
            f"- Use colored background PANELS to group experimental phases\n"
            f"- Add quantitative annotations: exact numbers, percentages, training times\n"
            f"- Show BRANCHING paths if experiments compare multiple conditions\n"
            f"- Include a LEGEND mapping colors and icons to meanings\n"
            f"- Varied arrow types: solid for main flow, dashed for comparison arrows\n"
            f"- Spell every visible label exactly; do not invent corrupted words, duplicate words, "
            f"or use clipped text; keep labels short enough to fit inside boxes\n"
            f"- Clean white background, sans-serif fonts, publication quality\n"
            f"- The diagram should function as a visual abstract of the experimental methodology"
        )
        negative_prompt = (
            "watermark, blurry, low resolution, hand-drawn, cartoon, 3D rendering, "
            "photograph, gradient background, empty boxes, generic labels, "
            "too few components, plain flowchart without detail"
        )
        return self.generate_diagram(
            prompt, output_path, negative_prompt,
            method_text=experiment_setup,
            caption="Experiment pipeline overview",
        )
