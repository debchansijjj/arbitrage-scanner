"""Qt model + view for the live arbitrage opportunities table."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor

from ..core.models import ArbitrageOpportunity

COLUMNS = [
    ("Time", lambda o: o.detected_at.strftime("%H:%M:%S")),
    ("Event", lambda o: o.event_question),
    (
        "Leg A",
        lambda o: (
            f"{o.leg_a_action().value} {o.buy_exchange.upper()} "
            f"{o.buy_side.value} @ {o.buy_price:.3f}"
        ),
    ),
    (
        "Leg B",
        lambda o: (
            f"{o.leg_b_action().value} {o.sell_exchange.upper()} "
            f"{o.sell_side.value} @ {o.sell_price:.3f}"
        ),
    ),
    ("Edge bps", lambda o: f"{o.edge_bps}"),
    ("Max $", lambda o: f"{o.max_volume_usd:,.0f}"),
    ("Profit $", lambda o: f"{o.expected_profit_usd:,.2f}"),
    ("Match", lambda o: f"{o.match_score:.2f}"),
]


def _edge_color(edge_bps: int) -> QColor:
    """Return a QColor used as the row background for the edge column."""
    if edge_bps >= 300:
        return QColor("#1f5e3b")  # strong green
    if edge_bps >= 150:
        return QColor("#1f3f5e")  # blue
    if edge_bps >= 50:
        return QColor("#5e4d1f")  # amber
    return QColor("#3a1f1f")  # red


class ArbitrageTableModel(QAbstractTableModel):
    """Append-only-ish model — rows are replaced wholesale on each tick."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._rows: list[ArbitrageOpportunity] = []

    # ------- required overrides -------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return COLUMNS[section][0]
        return section + 1

    def data(
        self,
        index: QModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[col][1](row)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (4, 5, 6, 7):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.BackgroundRole and col == 4:
            return _edge_color(row.edge_bps)
        if role == Qt.ItemDataRole.ForegroundRole and col == 4:
            return QColor("#ffffff")
        if role == Qt.ItemDataRole.UserRole:
            return row
        # Sort role: provide raw numeric values where appropriate.
        if role == Qt.ItemDataRole.EditRole:
            mapping = {
                0: row.detected_at.timestamp(),
                4: row.edge_bps,
                5: row.max_volume_usd,
                6: row.expected_profit_usd,
                7: row.match_score,
            }
            if col in mapping:
                return mapping[col]
            return COLUMNS[col][1](row)
        return None

    # ------- helpers -------
    def replace_rows(self, rows: list[ArbitrageOpportunity]) -> None:
        self.beginResetModel()
        self._rows = list(rows)
        self.endResetModel()

    def opportunity_at(self, row: int) -> ArbitrageOpportunity | None:
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None


class ArbitrageProxy(QSortFilterProxyModel):
    """Provides filtering by exchange + min edge + free text."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._exchange_filter: str = ""
        self._min_edge_bps: int = 0
        self._text_filter: str = ""
        self.setSortRole(Qt.ItemDataRole.EditRole)

    def set_exchange_filter(self, value: str) -> None:
        self._exchange_filter = value.strip().lower()
        self.invalidateFilter()

    def set_min_edge_bps(self, value: int) -> None:
        self._min_edge_bps = max(0, int(value))
        self.invalidateFilter()

    def set_text_filter(self, value: str) -> None:
        self._text_filter = value.strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if not isinstance(model, ArbitrageTableModel):
            return True
        opp = model.opportunity_at(source_row)
        if opp is None:
            return False
        if opp.edge_bps < self._min_edge_bps:
            return False
        if self._exchange_filter:
            ex = self._exchange_filter
            if ex not in (opp.buy_exchange.lower(), opp.sell_exchange.lower()):
                return False
        if self._text_filter:
            if self._text_filter not in opp.event_question.lower():
                return False
        return True


__all__ = ["ArbitrageProxy", "ArbitrageTableModel"]


# Lightweight helper used by main_window for the status bar.
def fmt_timestamp(ts: float) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")
