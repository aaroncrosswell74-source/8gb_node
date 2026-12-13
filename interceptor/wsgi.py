#!/usr/bin/env python3
"""
WSGI entrypoint inside interceptor directory.
"""

import sys
from pathlib import Path

_dir = Path(__file__).resolve().parent
if str(_dir) not in sys.path:
    sys.path.insert(0, str(_dir))

try:
    from interceptor import app
except Exception:
    from .interceptor import app

app = app

if __name__ == "__main__":
    app.run()
