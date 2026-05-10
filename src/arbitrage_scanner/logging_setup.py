"""Loguru-based logging configuration and an in-memory log buffer for the GUI."""

from __future__ import annotations

import sys
from collections import deque
from collections.abc import Iterable
from pathlib import Path
from threading import Lock

from loguru import logger

from .config import Settings

_BUFFER_SIZE = 5000
_buffer: deque[str] = deque(maxlen=_BUFFER_SIZE)
_buffer_lock = Lock()
_subscribers: list[callable] = []  # type: ignore[type-arg]


def _buffer_sink(message: object) -> None:
    text = str(message).rstrip()
    with _buffer_lock:
        _buffer.append(text)
    for cb in list(_subscribers):
        try:
            cb(text)
        except Exception:  # pragma: no cover - subscriber errors must not break logging
            pass


def configure_logging(settings: Settings) -> None:
    """Set up loguru sinks (console, file, in-memory ring buffer)."""
    logger.remove()
    fmt = (
        "<green>{time:HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
    )
    logger.add(sys.stderr, format=fmt, level=settings.log_level, enqueue=True)

    log_path: Path = settings.log_file_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_path,
        rotation="10 MB",
        retention=5,
        level=settings.log_level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{line} | {message}",
        enqueue=True,
    )

    # Ring buffer for GUI logs window.
    logger.add(
        _buffer_sink,
        level=settings.log_level,
        format="{time:HH:mm:ss} | {level: <8} | {name}:{line} | {message}",
        enqueue=True,
    )


def get_log_buffer() -> Iterable[str]:
    with _buffer_lock:
        return list(_buffer)


def subscribe(callback) -> None:  # type: ignore[no-untyped-def]
    """Register a callback fired for every new log line. Returns nothing."""
    _subscribers.append(callback)


def unsubscribe(callback) -> None:  # type: ignore[no-untyped-def]
    if callback in _subscribers:
        _subscribers.remove(callback)
