from pathlib import Path

from app.common.settings import load_settings


def test_settings_load_smoke():
    root = Path(__file__).resolve().parents[1]
    settings = load_settings(root)
    assert settings.runtime.top_k > 0
    assert settings.models.agent_a
