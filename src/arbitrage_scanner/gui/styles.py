"""Dark trading-terminal QSS theme."""

DARK_QSS = """
* {
    font-family: "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", Arial;
    font-size: 12px;
    color: #d6d6dc;
}

QMainWindow, QWidget, QDialog {
    background-color: #0d0f14;
}

QToolBar {
    background-color: #11141b;
    border-bottom: 1px solid #1d2230;
    spacing: 6px;
    padding: 4px;
}

QToolButton, QPushButton {
    background: #161a23;
    border: 1px solid #232839;
    border-radius: 4px;
    padding: 5px 10px;
    color: #e6e6ee;
}
QToolButton:hover, QPushButton:hover {
    background: #1d2230;
    border-color: #2f3650;
}
QPushButton[accent="true"] {
    background: #1f6feb;
    border-color: #1f6feb;
    color: #ffffff;
}

QStatusBar {
    background: #11141b;
    color: #98a0b3;
    border-top: 1px solid #1d2230;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #11141b;
    border: 1px solid #232839;
    border-radius: 4px;
    padding: 4px 6px;
    color: #e6e6ee;
    selection-background-color: #1f6feb;
}

QHeaderView::section {
    background-color: #11141b;
    color: #98a0b3;
    border: none;
    border-right: 1px solid #1d2230;
    border-bottom: 1px solid #1d2230;
    padding: 6px 8px;
    font-weight: 600;
}

QTableView {
    background-color: #0d0f14;
    alternate-background-color: #11141b;
    gridline-color: #1d2230;
    selection-background-color: #1f6feb;
    selection-color: #ffffff;
}
QTableView::item {
    padding: 4px;
}

QSplitter::handle {
    background-color: #11141b;
}

QPlainTextEdit, QTextEdit {
    background-color: #0a0c10;
    border: 1px solid #1d2230;
    color: #c8c8d0;
    font-family: "JetBrains Mono", "Consolas", "Menlo", monospace;
    font-size: 11px;
}

QGroupBox {
    border: 1px solid #1d2230;
    border-radius: 6px;
    margin-top: 12px;
    padding: 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #98a0b3;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 1px;
}

QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid #232839;
    border-radius: 3px;
    background: #11141b;
}
QCheckBox::indicator:checked {
    background: #1f6feb;
    border-color: #1f6feb;
}

QScrollBar:vertical, QScrollBar:horizontal {
    background: #0d0f14;
    width: 10px; height: 10px; margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #232839;
    border-radius: 5px;
    min-height: 25px;
}
QScrollBar::handle:hover {
    background: #2f3650;
}
QScrollBar::add-line, QScrollBar::sub-line { background: none; height: 0; width: 0; }
"""
