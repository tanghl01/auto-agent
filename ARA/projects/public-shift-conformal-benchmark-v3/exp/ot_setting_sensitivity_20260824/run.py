"""Rerun the matched OT comparator with a smaller step size and more steps."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_PATH = HERE.parent / "shift_aware_baselines_20260813" / "run.py"


def load_base():
    specification = importlib.util.spec_from_file_location(
        "ara_ot_setting_sensitivity_base", BASE_PATH
    )
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {BASE_PATH}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


def main() -> int:
    base = load_base()
    base.RUN_DIR = HERE
    base.SCHEMA_VERSION = "ara.public_shift.ot_setting_sensitivity.v1"
    base.OT_STEPS = 2000
    base.OT_LEARNING_RATE = 5.0e-4
    return int(base.main())


if __name__ == "__main__":
    raise SystemExit(main())
