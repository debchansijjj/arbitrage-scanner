"""Unit tests for the Telegram alert formatter.

Telegram's parse_mode=Markdown breaks on unbalanced underscores. We use
HTML parse mode instead — verify that special HTML characters in event
questions and exchange names are escaped and that the leg labels reflect
the opportunity kind.
"""

from __future__ import annotations

from arbitrage_scanner.alerts.telegram import TelegramAlerter
from arbitrage_scanner.core.models import (
    ArbitrageOpportunity,
    OpportunityKind,
    Side,
)


def _opp(kind: OpportunityKind, question: str) -> ArbitrageOpportunity:
    return ArbitrageOpportunity(
        event_question=question,
        buy_exchange="polymarket",
        buy_market_id="m1",
        buy_side=Side.YES,
        buy_price=0.40,
        buy_size_usd=1000.0,
        sell_exchange="manifold",
        sell_market_id="m2",
        sell_side=Side.NO if kind is OpportunityKind.DIRECT_EDGE else Side.YES,
        sell_price=0.55,
        sell_size_usd=1000.0,
        edge=0.05,
        edge_bps=500,
        max_volume_usd=1000.0,
        expected_profit_usd=50.0,
        match_score=0.95,
        kind=kind,
    )


def test_format_escapes_html_special_chars_in_question() -> None:
    opp = _opp(
        OpportunityKind.CROSS_HEDGE,
        "Will <Acme & Co> stock_price reach $100 by 2025?",
    )
    text = TelegramAlerter._format(opp)
    assert "&lt;Acme &amp; Co&gt;" in text
    # Underscores in event names must NOT trip the parser: HTML mode renders
    # them literally — there should be no surrounding asterisks or italic
    # markdown that would attempt to interpret them.
    assert "stock_price" in text
    assert "*" not in text  # we left Markdown mode entirely


def test_format_labels_direct_edge_with_buy_buy() -> None:
    opp = _opp(OpportunityKind.DIRECT_EDGE, "Will X happen?")
    text = TelegramAlerter._format(opp)
    # Both legs should be BUYs — no SELL anywhere in the message.
    assert "BUY" in text
    assert "SELL" not in text


def test_format_labels_cross_hedge_with_buy_then_sell() -> None:
    opp = _opp(OpportunityKind.CROSS_HEDGE, "Will X happen?")
    text = TelegramAlerter._format(opp)
    assert "BUY" in text
    assert "SELL" in text
    assert text.index("BUY") < text.index("SELL")
