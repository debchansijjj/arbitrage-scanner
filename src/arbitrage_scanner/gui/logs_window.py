"""Logs panel — tails the in-memory log buffer."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

from ..logging_setup import get_log_buffer, subscribe, unsubscribe


class LogsWindow(QWidget):
    """Plain text view that scrolls with new log lines."""

    new_line = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(5000)
        layout.addWidget(self.text)

        # Backfill from buffer
        for line in get_log_buffer():
            self.text.appendPlainText(line)

        self.new_line.connect(self._append_line)
        subscribe(self._on_log_line)

    def closeEvent(self, event) -> None:
        unsubscribe(self._on_log_line)
        super().closeEvent(event)

    def _on_log_line(self, line: str) -> None:
        # This is called from worker threads (loguru enqueue=True);
        # bounce to GUI thread via the queued signal.
        self.new_line.emit(line)

    def _append_line(self, line: str) -> None:
        self.text.appendPlainText(line)
        # Auto-scroll to bottom
        cursor = self.text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.text.setTextCursor(cursor)
