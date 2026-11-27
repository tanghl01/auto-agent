import json

from ara.orchestrator import PIPELINE_STAGES
from scripts.monitor_ara import infer_stage_from_pipeline


def test_monitor_detects_latest_current_pipeline_stage(tmp_path):
    payload = {stage: {"status": "completed"} for stage in PIPELINE_STAGES}
    (tmp_path / "pipeline_results.json").write_text(json.dumps(payload), encoding="utf-8")

    stage, loaded = infer_stage_from_pipeline(tmp_path)

    assert stage == "submission"
    assert loaded == payload
