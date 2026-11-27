#!/usr/bin/env python3
"""Run ARA's deterministic math manuscript pipeline for A357513."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ARA_ROOT = Path(__file__).resolve().parents[3]
if str(ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(ARA_ROOT))

from ara.math_manuscript_pipeline import build_math_manuscript_from_result_bundle


PROJECT_NAME = "a357513-general-supercongruence-20260610"
PROJECT_ROOT = ARA_ROOT / "projects" / PROJECT_NAME
BUNDLE_DIR = PROJECT_ROOT / "result_bundle"


def main() -> None:
    payload = build_math_manuscript_from_result_bundle(
        BUNDLE_DIR,
        project_root=PROJECT_ROOT,
        project_name=PROJECT_NAME,
        compile_pdf=True,
        build_chinese=False,
        overwrite=True,
    )
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))
    if payload.get("status") != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
