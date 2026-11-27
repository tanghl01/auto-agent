from pathlib import Path

from ara.config import load_config


ROOT = Path(__file__).parent.parent


def test_default_config_targets_production_profile():
    cfg = load_config(str(ROOT / "config.yaml"))

    assert cfg["llm"]["disable_api_backends"] is False
    assert cfg["reference_validation"]["live_lookup"] is True
    assert cfg["reference_validation"]["require_live_verification"] is True
    assert cfg["writing"]["chinese_translation"]["enabled"] is True


def test_test_config_is_explicitly_offline():
    cfg = load_config(str(ROOT / "config.test.yaml"))

    assert cfg["llm"]["disable_api_backends"] is True
    assert cfg["reference_validation"]["live_lookup"] is False
    assert cfg["reference_validation"]["require_live_verification"] is False
    assert cfg["reference_validation"]["backends"] == ["curated"]
