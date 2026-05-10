"""Main window: trading-terminal layout with toolbar, table, side panels."""

from __future__ import annotations

import asyncio
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableView,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..config import Settings
from ..workers.scanner import ScannerService
from .arbitrage_table import ArbitrageProxy, ArbitrageTableModel, fmt_timestamp
from .logs_window import LogsWindow
from .settings_panel import SettingsPanel
from .styles import DARK_QSS


class MainWindow(QMainWindow):
    """Top-level window. Owns the ScannerService and asyncio plumbing."""

    def __init__(self, settings: Settings, scanner: ScannerService) -> None:
        super().__init__()
        self.settings = settings
        self.scanner = scanner
        self.setWindowTitle("Arbitrage Scanner")
        self.resize(1400, 900)
        self.setStyleSheet(DARK_QSS)

        self._build_toolbar()
        self._build_central()
        self._build_statusbar()

        # Asyncio bridge tasks
        self._consumer_tasks: list[asyncio.Task[None]] = []
        # Fire-and-forget tasks kept alive by holding strong references.
        self._bg_tasks: set[asyncio.Task[Any]] = set()

        # Status refresh
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start()

    # --------- UI construction ---------
    def _build_toolbar(self) -> None:
        tb = QToolBar("Main", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        self.act_start = QAction("Start", self)
        self.act_start.setShortcut(QKeySequence("Ctrl+R"))
        self.act_start.triggered.connect(self._on_start)
        tb.addAction(self.act_start)

        self.act_stop = QAction("Stop", self)
        self.act_stop.triggered.connect(self._on_stop)
        tb.addAction(self.act_stop)

        tb.addSeparator()
        tb.addWidget(QLabel("  Exchange: "))
        self.le_exchange = QLineEdit()
        self.le_exchange.setPlaceholderText("polymarket / kalshi / manifold")
        self.le_exchange.setFixedWidth(200)
        tb.addWidget(self.le_exchange)

        tb.addWidget(QLabel("  Min bps: "))
        self.sp_min_bps = QSpinBox()
        self.sp_min_bps.setRange(0, 10_000)
        self.sp_min_bps.setValue(0)
        tb.addWidget(self.sp_min_bps)

        tb.addWidget(QLabel("  Search: "))
        self.le_search = QLineEdit()
        self.le_search.setPlaceholderText("event text…")
        tb.addWidget(self.le_search)

    def _build_central(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Centre: table
        self.model = ArbitrageTableModel(self)
        self.proxy = ArbitrageProxy(self)
        self.proxy.setSourceModel(self.model)
        self.table = QTableView(self)
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.doubleClicked.connect(self._on_row_activated)

        # Right side: settings + logs tabs
        self.tabs = QTabWidget(self)
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.settings_panel = SettingsPanel(self.settings, self)
        self.settings_panel.settings_changed.connect(self._on_settings_changed)
        self.logs_window = LogsWindow(self)
        self.tabs.addTab(self.settings_panel, "Settings")
        self.tabs.addTab(self.logs_window, "Logs")

        # Left: table wrapper to add the toolbar filters bar later if needed
        table_wrap = QWidget()
        wrap_layout = QVBoxLayout(table_wrap)
        wrap_layout.setContentsMargins(0, 0, 0, 0)
        wrap_layout.addWidget(self.table)

        splitter.addWidget(table_wrap)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1000, 380])
        self.setCentralWidget(splitter)

        # Filters wiring
        self.le_exchange.textChanged.connect(self.proxy.set_exchange_filter)
        self.sp_min_bps.valueChanged.connect(self.proxy.set_min_edge_bps)
        self.le_search.textChanged.connect(self.proxy.set_text_filter)

    def _build_statusbar(self) -> None:
        bar = QStatusBar(self)
        self.setStatusBar(bar)
        self.lbl_phase = QLabel("idle")
        self.lbl_counts = QLabel("snapshots: 0 | opportunities: 0")
        self.lbl_time = QLabel("last: —")
        bar.addPermanentWidget(self.lbl_phase)
        bar.addPermanentWidget(QLabel("  |  "))
        bar.addPermanentWidget(self.lbl_counts)
        bar.addPermanentWidget(QLabel("  |  "))
        bar.addPermanentWidget(self.lbl_time)

    # --------- async bridges ---------
    async def start_async(self) -> None:
        await self.scanner.start()
        # Guard against re-entrant Start clicks: only spin up consumers when
        # we don't already have them subscribed to the event bus.
        if not self._consumer_tasks:
            self._consumer_tasks.append(
                asyncio.create_task(self._consume_opportunities(), name="gui-opps")
            )
            self._consumer_tasks.append(
                asyncio.create_task(self._consume_status(), name="gui-status")
            )

    async def stop_async(self) -> None:
        for t in self._consumer_tasks:
            t.cancel()
        for t in self._consumer_tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        self._consumer_tasks.clear()
        await self.scanner.stop()

    async def _consume_opportunities(self) -> None:
        q = await self.scanner.bus.subscribe(self.scanner.TOPIC_OPPORTUNITIES)
        try:
            while True:
                opps = await q.get()
                # Update from event loop thread — Qt is fine because qasync runs
                # the asyncio loop on the GUI thread.
                self.model.replace_rows(opps)
                self.table.resizeColumnsToContents()
        finally:
            await self.scanner.bus.unsubscribe(self.scanner.TOPIC_OPPORTUNITIES, q)

    async def _consume_status(self) -> None:
        q = await self.scanner.bus.subscribe(self.scanner.TOPIC_STATUS)
        try:
            while True:
                payload: dict[str, Any] = await q.get()
                phase = payload.get("phase", "")
                self.lbl_phase.setText(f"phase: {phase}")
                if "snapshots" in payload:
                    self.lbl_counts.setText(
                        f"snapshots: {payload.get('snapshots',0)} | "
                        f"opportunities: {payload.get('opportunities',0)}"
                    )
        finally:
            await self.scanner.bus.unsubscribe(self.scanner.TOPIC_STATUS, q)

    # --------- slots ---------
    def _spawn(self, coro) -> None:  # type: ignore[no-untyped-def]
        task = asyncio.ensure_future(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    def _on_start(self) -> None:
        self._spawn(self.start_async())

    def _on_stop(self) -> None:
        self._spawn(self.stop_async())

    def _on_settings_changed(self, settings: Settings) -> None:
        # Settings are mutated in place; restart the scanner to pick up new flags.
        async def _restart() -> None:
            await self.stop_async()
            await self.start_async()

        self._spawn(_restart())

    def _on_row_activated(self, index) -> None:  # type: ignore[no-untyped-def]
        source = self.proxy.mapToSource(index)
        opp = self.model.opportunity_at(source.row())
        if opp is None:
            return
        msg = QMessageBox(self)
        msg.setWindowTitle("Open arbitrage links?")
        msg.setText(opp.event_question)
        msg.setInformativeText(
            f"{opp.leg_a_action().value:<4} {opp.buy_exchange} "
            f"{opp.buy_side.value} @ {opp.buy_price:.3f}\n"
            f"{opp.leg_b_action().value:<4} {opp.sell_exchange} "
            f"{opp.sell_side.value} @ {opp.sell_price:.3f}\n"
            f"Edge: {opp.edge_bps} bps | Max ${opp.max_volume_usd:,.0f}"
        )
        open_btn = msg.addButton("Open both", QMessageBox.ButtonRole.AcceptRole)
        msg.addButton(QMessageBox.StandardButton.Close)
        msg.exec()
        if msg.clickedButton() is open_btn:
            from PySide6.QtCore import QUrl
            if opp.buy_url:
                QDesktopServices.openUrl(QUrl(opp.buy_url))
            if opp.sell_url:
                QDesktopServices.openUrl(QUrl(opp.sell_url))

    def _refresh_status(self) -> None:
        ts = self.scanner.last_run_ts
        self.lbl_time.setText(f"last: {fmt_timestamp(ts)}")

    # --------- Qt close ---------
    def closeEvent(self, event) -> None:
        async def _shutdown() -> None:
            await self.stop_async()
        try:
            loop = asyncio.get_event_loop()
            task = loop.create_task(_shutdown())
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
        except Exception:
            pass
        super().closeEvent(event)
