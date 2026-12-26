"""Checks the settings before the server starts: python -m app.check_config

The production entrypoint runs this first. If the check only happened inside a gunicorn worker,
gunicorn would treat the failed worker like a crash and start a new one again and again,
so the container would never stop and the error would scroll by in a loop."""
import json
import sys

from app.settings import ConfigError, load_settings

if __name__ == "__main__":
    try:
        settings = load_settings()
    except ConfigError as e:
        print(f"CONFIG ERROR: {e}", file=sys.stderr, flush=True)
        sys.exit(1)
    print(f"config ok: {json.dumps(settings.public())}", flush=True)
