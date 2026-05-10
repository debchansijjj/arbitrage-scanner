"""Matcher tests (fuzzy-only fallback)."""

from __future__ import annotations

from arbitrage_scanner.config import Settings
from arbitrage_scanner.core.matcher import EventMatcher
from arbitrage_scanner.core.models import MarketSnapshot, Quote, Side


def _snap(exchange: str, question: str) -> MarketSnapshot:
    return MarketSnapshot(
        exchange=exchange,
        market_id=f"{exchange}-{question[:8]}",
        question=question,
        yes=Quote(Side.YES, 0.5, 0.51, 100, 100),
    )


def _settings() -> Settings:
    return Settings(semantic_matching_enabled=False, match_fuzzy_threshold=80)


def test_matcher_clusters_paraphrased_questions() -> None:
    # Without the semantic model loaded we rely on fuzzy alone, so the test
    # uses questions with a high token overlap (the realistic fallback case).
    snaps = [
        _snap("polymarket", "Will Bitcoin reach $100,000 by end of 2025?"),
        _snap("kalshi", "Will Bitcoin reach 100,000 dollars by end of 2025?"),
        _snap("manifold", "Will Bitcoin reach $100,000 USD by end of 2025?"),
        _snap("polymarket", "Will it rain tomorrow in Berlin?"),
    ]
    matcher = EventMatcher(_settings())
    clusters = matcher.match(snaps)
    assert any(len(c.members) >= 2 for c in clusters), "expected at least one cluster"
    cluster = max(clusters, key=lambda c: len(c.members))
    assert len({m.exchange for m in cluster.members}) >= 2


def test_matcher_ignores_same_exchange_duplicates() -> None:
    snaps = [
        _snap("polymarket", "Will Bitcoin reach $100,000 by end of 2025?"),
        _snap("polymarket", "Will BTC hit 100k by end of 2025?"),
    ]
    matcher = EventMatcher(_settings())
    clusters = matcher.match(snaps)
    assert clusters == []
