"""Rerun the matched LR-QR reproduction with a lower regularization grid.

This wrapper deliberately reuses the frozen data-role construction and optimizer
implementation from ``lrqr_baseline_20260824``.  Only the output directory,
method identifier, schema identifier, and lambda grid change.  The expanded
log-spaced grid extends sixteen-fold below the earlier lower endpoint while
retaining the earlier upper endpoint.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
BASE_PATH = HERE.parent / "lrqr_baseline_20260824" / "run.py"


def load_base():
    specification = importlib.util.spec_from_file_location(
        "ara_lrqr_boundary_sensitivity_base", BASE_PATH
    )
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {BASE_PATH}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


def main() -> int:
    base = load_base()
    original_upper = float(base.lambda_grid()[-1])
    expanded_grid = np.geomspace(original_upper / 160.0, original_upper, 10)
    base.RUN_DIR = HERE
    base.SCHEMA_VERSION = "ara.public_shift.lrqr_boundary_sensitivity.v1"
    base.METHOD = "lrqr_expanded_lower_grid_300_300_300"
    base.lambda_grid = lambda: expanded_grid.copy()
    return int(base.main())


if __name__ == "__main__":
    raise SystemExit(main())
