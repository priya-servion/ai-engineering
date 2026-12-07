import sys
from pathlib import Path

# let tests import schemas.py and llm_connector from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
