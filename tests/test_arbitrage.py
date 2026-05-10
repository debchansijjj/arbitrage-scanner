"""Unit tests for the arbitrage engine."""

from __future__ import annotations

from arbitrage_scanner.config import Settings
from arbitrage_scanner.core.arbitrage import ArbitrageEngine
from arbitrage_scanner.core.models import (
    Action,
    MarketSnapshot,
    MatchedEvent,
    OpportunityKind,
    Quote,
    Side,
)


def _snap(exchange: str, question: str, yes_bid: float, yes_ask: float, size: float = 5000.0) -> MarketSnapshot:
    return MarketSnapshot(
        exchange=exchange,
        market_id=f"{exchange}-1",
        question=question,
        yes=Quote(
            side=Side.YES,
            bid=yes_bid,
            ask=yes_ask,
            bid_size_usd=size,
            ask_size_usd=size,
        ),
        no=Quote(
            side=Side.NO,
            bid=1 - yes_ask,
            ask=1 - yes_bid,
            bid_size_usd=size,
            ask_size_usd=size,
        ),
        liquidity_usd=size,
    )


def _settings(min_edge_bps: int = 50, min_liq: float = 100.0) -> Settings:
    return Settings(
        min_edge_bps=min_edge_bps,
        match_min_liquidity_usd=min_liq,
        fee_bps_default=0,
        semantic_matching_enabled=False,
    )


def test_direct_edge_detected_when_yes_plus_no_below_one() -> None:
    a = _snap("polymarket", "Will X happen?", yes_bid=0.45, yes_ask=0.46)  # NO ask = 0.55
    b = _snap("manifold", "Will X happen?", yes_bid=0.40, yes_ask=0.41)    # NO ask = 0.60
    # buy YES on A @0.46 + buy NO on A @0.55 = 1.01 (no arb)
    # buy YES on A @0.46 + buy NO on B @0.60 = 1.06 (no arb)
    # buy YES on B @0.41 + buy NO on A @0.55 = 0.96 → +400 bps
    engine = ArbitrageEngine(_settings(min_edge_bps=100))
    cluster = MatchedEvent("Will X happen?", [a, b], score=0.95)
    opps = engine.detect([cluster])
    assert opps, "expected at least one opportunity"
    # The top opportunity should give ~0.04 edge
    top = opps[0]
    assert top.edge >= 0.03
    assert top.max_volume_usd > 0


def test_no_edge_when_prices_align() -> None:
    a = _snap("polymarket", "Will X happen?", yes_bid=0.50, yes_ask=0.51)
    b = _snap("kalshi", "Will X happen?", yes_bid=0.50, yes_ask=0.51)
    engine = ArbitrageEngine(_settings(min_edge_bps=10))
    cluster = MatchedEvent("Will X happen?", [a, b], score=0.95)
    opps = engine.detect([cluster])
    assert opps == []


def test_liquidity_check_filters_thin_books() -> None:
    a = _snap("polymarket", "Q", yes_bid=0.30, yes_ask=0.31, size=10.0)
    b = _snap("manifold", "Q", yes_bid=0.50, yes_ask=0.55, size=10.0)
    engine = ArbitrageEngine(_settings(min_edge_bps=10, min_liq=1_000.0))
    cluster = MatchedEvent("Q", [a, b], score=0.99)
    assert engine.detect([cluster]) == []


def test_direct_edge_labels_both_legs_as_buy() -> None:
    """A direct YES+NO arbitrage must report both legs as BUY actions.

    Both legs are BUYs: the user buys YES at price p on venue A and buys NO at
    price q on venue B so that p + q + fees < 1 and the $1 payout is locked
    in. Calling the NO leg "SELL" would invert the intended trade.
    """
    a = _snap("polymarket", "Will X happen?", yes_bid=0.45, yes_ask=0.46)
    b = _snap("manifold", "Will X happen?", yes_bid=0.40, yes_ask=0.41)
    engine = ArbitrageEngine(_settings(min_edge_bps=100))
    cluster = MatchedEvent("Will X happen?", [a, b], score=0.95)
    opps = engine.detect([cluster])
    direct = [o for o in opps if o.kind is OpportunityKind.DIRECT_EDGE]
    assert direct, "expected at least one direct-edge opportunity"
    top = direct[0]
    assert top.buy_side is Side.YES
    assert top.sell_side is Side.NO
    assert top.leg_a_action() is Action.BUY
    assert top.leg_b_action() is Action.BUY


def test_cross_hedge_labels_legs_as_buy_then_sell() -> None:
    """A cross-exchange hedge keeps the BUY/SELL semantics intact."""
    a = _snap("polymarket", "Will X happen?", yes_bid=0.45, yes_ask=0.46)
    b = _snap("manifold", "Will X happen?", yes_bid=0.55, yes_ask=0.56)
    engine = ArbitrageEngine(_settings(min_edge_bps=100))
    cluster = MatchedEvent("Will X happen?", [a, b], score=0.95)
    opps = engine.detect([cluster])
    cross = [o for o in opps if o.kind is OpportunityKind.CROSS_HEDGE]
    assert cross, "expected at least one cross-hedge opportunity"
    top = cross[0]
    assert top.buy_side is Side.YES
    assert top.sell_side is Side.YES
    assert top.leg_a_action() is Action.BUY
    assert top.leg_b_action() is Action.SELL
