"""Builds the application's parts once (on first use, not at import)."""
import logging
from functools import lru_cache

from app import db
from app.chat import Chat
from app.config import load_settings
from app.knowledge import KnowledgeBase
from app.llm import LLM
from app.mcp_tools import DeliveryTools
from app.workflow import Workflow

log = logging.getLogger("services")


@lru_cache(maxsize=1)
def get_services():
    settings = load_settings()
    db.init(settings.db_path)
    kb = KnowledgeBase(settings)
    added = kb.load_builtin()
    log.info("knowledge base: %s index, %d built-in documents added", kb.mode, added)
    llm = LLM(settings)
    tools = DeliveryTools(settings)
    return {"settings": settings, "kb": kb, "llm": llm, "tools": tools,
            "workflow": Workflow(kb, llm, tools, settings.top_k), "chat": Chat(kb, llm, settings.top_k)}
