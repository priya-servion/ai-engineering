import pytest

from app.settings import ConfigError, load_settings

KEY = "gsk_" + "x" * 20


def test_defaults_are_development():
    s = load_settings({})
    assert s.app_env == "development" and s.llm_mode == "groq" and not s.llm_ready


def test_key_is_never_shown():
    s = load_settings({"GROQ_API_KEY": KEY})
    assert KEY not in repr(s)
    assert KEY not in str(s.public())
    assert s.public()["groq_api_key_set"] is True


def test_production_without_key_fails_at_startup():
    with pytest.raises(ConfigError, match="GROQ_API_KEY"):
        load_settings({"APP_ENV": "production"})


def test_production_with_placeholder_key_fails():
    with pytest.raises(ConfigError, match="placeholder"):
        load_settings({"APP_ENV": "production", "GROQ_API_KEY": "your-groq-key-here"})


def test_production_offline_is_refused():
    with pytest.raises(ConfigError, match="offline"):
        load_settings({"APP_ENV": "production", "LLM_MODE": "offline", "GROQ_API_KEY": KEY})


def test_production_with_key():
    s = load_settings({"APP_ENV": "production", "GROQ_API_KEY": KEY})
    assert s.llm_ready and not s.is_dev


def test_typos_are_reported_together():
    with pytest.raises(ConfigError) as e:
        load_settings({"APP_ENV": "prod", "LLM_MODE": "openai"})
    assert "APP_ENV" in str(e.value) and "LLM_MODE" in str(e.value)


def test_number_settings():
    with pytest.raises(ConfigError, match="MAX_REQUEST_CHARS"):
        load_settings({"MAX_REQUEST_CHARS": "lots"})


def test_check_config_exits_with_1_without_key():
    import os
    import subprocess
    import sys
    from pathlib import Path
    env = {k: v for k, v in os.environ.items() if k != "GROQ_API_KEY"}
    env.update({"APP_ENV": "production", "LLM_MODE": "groq"})
    done = subprocess.run([sys.executable, "-m", "app.check_config"], cwd=Path(__file__).resolve().parent.parent,
                          env=env, capture_output=True, text=True)
    assert done.returncode == 1 and "CONFIG ERROR" in done.stderr
