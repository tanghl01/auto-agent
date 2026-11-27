from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
REFERENCE_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_weighting_20260725" / "run.py"
)
GENERATION_PROVENANCE_PATH = RUN_DIR / "generation_provenance.json"


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module


def main() -> int:
    reference = load_module(
        "ara_outcome_blind_weighting_reference",
        REFERENCE_PATH,
    )
    reference.SCRIPT_PATH = SCRIPT_PATH
    reference.RUN_DIR = RUN_DIR
    reference.GENERATION_PROVENANCE_PATH = GENERATION_PROVENANCE_PATH
    reference.WEIGHT_NAMESPACE = (
        "ara.outcome_blind_source_roles.coarsened_weighting.v1"
    )
    return int(reference.main())


if __name__ == "__main__":
    raise SystemExit(main())
