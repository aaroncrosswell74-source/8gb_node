#!/usr/bin/env python3
"""
Root entrypoint fallback for Gunicorn when rootDir is omitted in Render dashboard.
"""

import sys
import importlib.util
from pathlib import Path

_dir = Path(__file__).resolve().parent
_target = _dir / "interceptor" / "interceptor.py"

if _target.exists():
    spec = importlib.util.spec_from_file_location("interceptor_module", str(_target))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["interceptor_module"] = mod
    spec.loader.exec_module(mod)
    app = getattr(mod, "app")
else:
    raise RuntimeError(f"Could not find target application at {_target}")

if __name__ == "__main__":
    app.run()
