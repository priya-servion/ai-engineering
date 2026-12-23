"""Guardrail middleware for the agents from days 16, 18 and 21.

Reuses code from earlier days instead of copying it:
  day21-ai-security          security.injection, security.secret_scan, security.output_guard
  day16-mcp-server           doc_tools (document search, checklists)
  day18-agent-orchestration  knowledge_search, orchestrator
"""
import sys
from pathlib import Path

DAYS = Path(__file__).resolve().parent.parent.parent
for folder in ("day21-ai-security", "day16-mcp-server", "day18-agent-orchestration"):
    path = str(DAYS / folder)
    if path not in sys.path:
        sys.path.append(path)
