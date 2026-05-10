"""FastAPI backend exposing the scanner over REST + WebSocket."""

from .app import build_app

__all__ = ["build_app"]
