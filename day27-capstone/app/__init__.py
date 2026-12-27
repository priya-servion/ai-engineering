"""CXone Implementation Assistant: the capstone that connects the earlier days.

Code reused from other folders (imported, not copied):
  day16-mcp-server    MCP server with search_documents / get_checklist (started over stdio)
  day21-ai-security   prompt injection screening (security.injection)
  day23-reliability   retries with backoff, timeouts, error classification (reliability.*)
"""
import sys
from pathlib import Path

DAYS = Path(__file__).resolve().parent.parent.parent
for folder in ("day23-reliability", "day21-ai-security"):
    if str(DAYS / folder) not in sys.path:
        sys.path.append(str(DAYS / folder))
