"""Unit tests for the arbitrage engine."""

from __future__ import annotations

from arbitrage_scanner.config import Settings
from arbitrage_scanner.core.arbitrage import ArbitrageEngine
from arbitrage_scanner.core.models import MarketSnapshot, MatchedEvent, Quote, Side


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
