#!/usr/bin/env python3
"""
Root entrypoint fallback for Gunicorn when rootDir is omitted in Render dashboard.
"""

from interceptor.interceptor import app

if __name__ == "__main__":
    app.run()
