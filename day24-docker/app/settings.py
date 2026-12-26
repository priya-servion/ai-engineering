"""Step 4: all settings come from environment variables. Nothing secret has a default.

Non-secret settings per environment are in config/dev.env and config/prod.env (committed).
The API key is only in .env (not committed, not in the image) and is passed in when the container starts."""
import os
from dataclasses import dataclass, field

ENVIRONMENTS = ("development", "production")
LLM_MODES = ("groq", "offline")
PLACEHOLDER_KEYS = {"", "your-groq-key-here", "changeme"}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    app_env: str
    log_level: str
    llm_mode: str
    groq_model: str
    fallback_model: str
    max_request_chars: int
    busy_wait_s: float
    groq_api_key: str = field(repr=False)     # never printed, never returned by the API

    @property
    def is_dev(self):
        return self.app_env == "development"

    @property
    def llm_ready(self):
        return self.llm_mode == "offline" or self.groq_api_key not in PLACEHOLDER_KEYS

    def public(self):
        """What /v1/info shows and the startup log prints: whether a key is set, never the key."""
        return {"app_env": self.app_env, "log_level": self.log_level, "llm_mode": self.llm_mode,
                "groq_model": self.groq_model, "fallback_model": self.fallback_model or None,
                "groq_api_key_set": self.groq_api_key not in PLACEHOLDER_KEYS,
                "max_request_chars": self.max_request_chars}


def load_settings(env=os.environ):
    s = Settings(
        app_env=env.get("APP_ENV", "development").strip().lower(),
        log_level=env.get("LOG_LEVEL", "INFO").strip().upper(),
        llm_mode=env.get("LLM_MODE", "groq").strip().lower(),
        groq_model=env.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
        fallback_model=env.get("FALLBACK_MODEL", "llama-3.1-8b-instant"),
        max_request_chars=_int(env, "MAX_REQUEST_CHARS", 4000),
        busy_wait_s=float(_int(env, "BUSY_WAIT_S", 5)),
        groq_api_key=env.get("GROQ_API_KEY", "").strip(),
    )
    problems = []
    if s.app_env not in ENVIRONMENTS:
        problems.append(f"APP_ENV must be one of {ENVIRONMENTS}, got '{s.app_env}'")
    if s.llm_mode not in LLM_MODES:
        problems.append(f"LLM_MODE must be one of {LLM_MODES}, got '{s.llm_mode}'")
    if s.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        problems.append(f"LOG_LEVEL '{s.log_level}' is not a log level")
    if s.app_env == "production":
        # production fails at startup instead of serving errors later
        if s.llm_mode == "offline":
            problems.append("LLM_MODE=offline is for development and tests, not production")
        elif s.groq_api_key in PLACEHOLDER_KEYS:
            problems.append("GROQ_API_KEY is missing or still the placeholder from .env.example "
                            "(pass it with --env-file .env)")
    if problems:
        raise ConfigError("; ".join(problems))
    return s


def _int(env, name, default):
    value = env.get(name, str(default))
    try:
        return int(value)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got '{value}'") from None
