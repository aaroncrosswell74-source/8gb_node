#!/usr/bin/env python3
"""
WSGI entrypoint for Gunicorn deployments on Render.
"""

import sys
from pathlib import Path

_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(_dir / "interceptor"))
sys.path.insert(0, str(_dir))

try:
    from interceptor.interceptor import app
except Exception:
    from interceptor import app

app = app

if __name__ == "__main__":
    app.run()
