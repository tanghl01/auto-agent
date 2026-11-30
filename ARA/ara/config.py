"""Global configuration management."""

import os
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml


def resolve_execution_python(cfg: dict[str, Any]) -> str:
    """Resolve the preferred Python interpreter for launching ARA workers/subprocesses."""
    configured = str(cfg.get("execution", {}).get("python_path", "") or "").strip()
    if configured:
        configured_path = Path(configured)
        if configured_path.is_absolute() and configured_path.exists():
            return str(configured_path)
        resolved = shutil.which(configured)
        if resolved:
            return resolved
    return sys.executable or "python3"


def load_config(config_path: str | None = None) -> dict[str, Any]:
    """Load configuration from YAML file with env var overrides."""
    if config_path is None:
        config_file = Path(__file__).parent.parent / "config.yaml"
    else:
        config_file = Path(config_path).expanduser()
    config_base = config_file.resolve().parent

    with config_file.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Environment variable overrides
    if api_key := os.environ.get("OPENAI_API_KEY"):
        cfg.setdefault("llm", {}).setdefault("openai", {})["api_key"] = api_key

    if api_key := os.environ.get("ANTHROPIC_API_KEY"):
        cfg.setdefault("llm", {}).setdefault("anthropic", {})["api_key"] = api_key

    if google_key := os.environ.get("GOOGLE_API_KEY"):
        cfg.setdefault("diagrams", {})["google_api_key"] = google_key

    # Resolve projects_dir to absolute path
    projects_dir = cfg["output"]["projects_dir"]
    if not os.path.isabs(projects_dir):
        cfg["output"]["projects_dir"] = str(config_base / projects_dir)

    codex_cfg = cfg.get("llm", {}).get("codex_cli", {})
    workdir = codex_cfg.get("workdir")
    if workdir and not os.path.isabs(str(workdir)):
        codex_cfg["workdir"] = str(config_base / str(workdir))

    diag_cfg = cfg.get("diagrams", {})
    paperbanana_path = diag_cfg.get("paperbanana_path")
    if paperbanana_path and not os.path.isabs(str(paperbanana_path)):
        diag_cfg["paperbanana_path"] = str((config_base / str(paperbanana_path)).resolve())

    # Auto-detect GPU
    try:
        import torch
        if torch.cuda.is_available():
            gpu_cfg = cfg.setdefault("resources", {}).setdefault("gpu", {})
            gpu_cfg.setdefault("available", True)
            gpu_cfg.setdefault("name", torch.cuda.get_device_name(0))
            gpu_cfg.setdefault("memory_gb", round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1))
    except ImportError:
        pass

    return cfg
