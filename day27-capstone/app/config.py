"""Settings from environment variables (read once at startup)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent.parent
load_dotenv(HERE / ".env")      # values already set in the environment win


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    llm_mode: str                 # groq | offline (rule-based stand-ins, for tests and demos without a key)
    groq_model: str
    small_model: str
    retriever: str                # vector (Chroma + embeddings) | keyword
    db_path: Path
    chroma_dir: Path
    knowledge_dir: Path
    mcp_server: Path              # day 16 server.py
    mcp_timeout_s: float
    llm_timeout_s: float
    top_k: int


def _number(env, name, default, kind):
    try:
        return kind(env.get(name, default))
    except ValueError:
        raise ConfigError(f"{name} must be a number, got '{env.get(name)}'") from None


def load_settings(env=os.environ):
    s = Settings(
        llm_mode=env.get("LLM_MODE", "groq").lower(),
        groq_model=env.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
        small_model=env.get("SMALL_MODEL", "llama-3.1-8b-instant"),
        retriever=env.get("RETRIEVER", "vector").lower(),
        db_path=Path(env.get("DB_PATH", HERE / "data" / "assistant.db")),
        chroma_dir=Path(env.get("CHROMA_DIR", HERE / "data" / "chroma_db")),
        knowledge_dir=Path(env.get("KNOWLEDGE_DIR", HERE / "knowledge" / "cxone")),
        mcp_server=Path(env.get("MCP_SERVER", HERE.parent / "day16-mcp-server" / "server.py")),
        mcp_timeout_s=_number(env, "MCP_TIMEOUT_S", "20", float),
        llm_timeout_s=_number(env, "LLM_TIMEOUT_S", "30", float),
        top_k=_number(env, "TOP_K", "3", int),
    )
    if s.llm_mode not in ("groq", "offline"):
        raise ConfigError(f"LLM_MODE must be groq or offline, got '{s.llm_mode}'")
    if s.retriever not in ("vector", "keyword"):
        raise ConfigError(f"RETRIEVER must be vector or keyword, got '{s.retriever}'")
    if s.llm_mode == "groq" and not env.get("GROQ_API_KEY"):
        raise ConfigError("GROQ_API_KEY is not set (add it to .env, or use LLM_MODE=offline)")
    return s
