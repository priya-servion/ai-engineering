import os
import sys
from pathlib import Path

# the app reads its settings when it is imported, so set them first
os.environ.update({"APP_ENV": "development", "LLM_MODE": "offline", "LOG_LEVEL": "WARNING"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
