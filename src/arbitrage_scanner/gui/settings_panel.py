"""Settings panel — view + edit live Settings values."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..config import Settings


class SettingsPanel(QWidget):
    """Compact form to tweak runtime settings without restart."""

    settings_changed = Signal(object)

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._build_ui()
        self._populate()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        gb_exchanges = QGroupBox("Exchanges")
        form_ex = QFormLayout(gb_exchanges)
        self.cb_polymarket = QCheckBox("Polymarket")
        self.cb_kalshi = QCheckBox("Kalshi")
        self.cb_manifold = QCheckBox("Manifold")
        for cb in (self.cb_polymarket, self.cb_kalshi, self.cb_manifold):
            form_ex.addRow(cb)
        root.addWidget(gb_exchanges)

        gb_match = QGroupBox("Matching")
        form_match = QFormLayout(gb_match)
        self.sp_fuzzy = QSpinBox()
        self.sp_fuzzy.setRange(0, 100)
        self.sp_semantic = QDoubleSpinBox()
        self.sp_semantic.setRange(0.0, 1.0)
        self.sp_semantic.setSingleStep(0.01)
        self.sp_semantic.setDecimals(2)
        self.cb_semantic = QCheckBox("Use sentence-transformers")
        form_match.addRow("Fuzzy threshold", self.sp_fuzzy)
        form_match.addRow("Semantic threshold", self.sp_semantic)
        form_match.addRow(self.cb_semantic)
        root.addWidget(gb_match)

        gb_arb = QGroupBox("Arbitrage")
        form_arb = QFormLayout(gb_arb)
        self.sp_min_edge = QSpinBox()
        self.sp_min_edge.setRange(0, 10_000)
        self.sp_min_edge.setSuffix(" bps")
        self.sp_min_liq = QDoubleSpinBox()
        self.sp_min_liq.setRange(0.0, 100_000.0)
        self.sp_min_liq.setSuffix(" $")
        self.sp_poll = QDoubleSpinBox()
        self.sp_poll.setRange(2.0, 600.0)
        self.sp_poll.setSuffix(" s")
        form_arb.addRow("Min edge", self.sp_min_edge)
        form_arb.addRow("Min liquidity", self.sp_min_liq)
        form_arb.addRow("Poll interval", self.sp_poll)
        root.addWidget(gb_arb)

        gb_tg = QGroupBox("Telegram alerts")
        form_tg = QFormLayout(gb_tg)
        self.cb_tg = QCheckBox("Enabled")
        self.le_tg_token = QLineEdit()
        self.le_tg_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.le_tg_chat = QLineEdit()
        form_tg.addRow(self.cb_tg)
        form_tg.addRow("Bot token", self.le_tg_token)
        form_tg.addRow("Chat id", self.le_tg_chat)
        root.addWidget(gb_tg)

        btn_row = QHBoxLayout()
        self.btn_apply = QPushButton("Apply")
        self.btn_apply.setProperty("accent", True)
        self.btn_apply.clicked.connect(self._on_apply)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_apply)
        root.addLayout(btn_row)
        root.addStretch(1)

    def _populate(self) -> None:
        s = self.settings
        self.cb_polymarket.setChecked(s.polymarket_enabled)
        self.cb_kalshi.setChecked(s.kalshi_enabled)
        self.cb_manifold.setChecked(s.manifold_enabled)

        self.sp_fuzzy.setValue(s.match_fuzzy_threshold)
        self.sp_semantic.setValue(s.match_semantic_threshold)
        self.cb_semantic.setChecked(s.semantic_matching_enabled)

        self.sp_min_edge.setValue(s.min_edge_bps)
        self.sp_min_liq.setValue(s.match_min_liquidity_usd)
        self.sp_poll.setValue(s.poll_interval_seconds)

        self.cb_tg.setChecked(s.telegram_enabled)
        self.le_tg_token.setText(s.telegram_bot_token)
        self.le_tg_chat.setText(s.telegram_chat_id)

    def _on_apply(self) -> None:
        s = self.settings
        s.polymarket_enabled = self.cb_polymarket.isChecked()
        s.kalshi_enabled = self.cb_kalshi.isChecked()
        s.manifold_enabled = self.cb_manifold.isChecked()

        s.match_fuzzy_threshold = int(self.sp_fuzzy.value())
        s.match_semantic_threshold = float(self.sp_semantic.value())
        s.semantic_matching_enabled = self.cb_semantic.isChecked()

        s.min_edge_bps = int(self.sp_min_edge.value())
        s.match_min_liquidity_usd = float(self.sp_min_liq.value())
        s.poll_interval_seconds = float(self.sp_poll.value())

        s.telegram_enabled = self.cb_tg.isChecked()
        s.telegram_bot_token = self.le_tg_token.text().strip()
        s.telegram_chat_id = self.le_tg_chat.text().strip()

        self.settings_changed.emit(s)
