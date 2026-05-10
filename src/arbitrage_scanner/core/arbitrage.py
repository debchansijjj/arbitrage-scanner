"""Arbitrage detection engine.

For each cluster of cross-exchange snapshots we look for two kinds of edges:

1. **Direct edge** — buy YES on exchange A at price ``p_a`` and buy NO on
   exchange B at price ``p_b`` such that ``p_a + p_b < 1 - fees``. Guaranteed
   $1 payout.
2. **Cross hedge** — buy YES on A at ``p_a`` and sell YES on B at ``p_b``
   such that ``p_b > p_a + fees``. Locks in spread.

Liquidity check: the smaller of the two top-of-book sizes is used as the
deployable volume; fee adjustment is applied per exchange.
"""

from __future__ import annotations

from loguru import logger

from ..config import Settings
from .models import (
    ArbitrageOpportunity,
    MarketSnapshot,
    MatchedEvent,
    OpportunityKind,
    Side,
)


def _exchange_fee_bps(exchange: str, default_bps: int) -> int:
    # Rough estimate of effective taker fee. Override via collector.fee_bps if known.
    table = {
        "polymarket": 0,    # CLOB has no maker/taker, but slippage exists
        "kalshi": 200,      # ~2% trading fee
        "manifold": 0,      # play money / mana — left for completeness
    }
    return table.get(exchange.lower(), default_bps)


def _effective_fee_bps(snapshot: MarketSnapshot, default_bps: int) -> int:
    return snapshot.fee_bps or _exchange_fee_bps(snapshot.exchange, default_bps)


class ArbitrageEngine:
    """Stateless detector — produces opportunities from matched clusters."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def detect(self, clusters: list[MatchedEvent]) -> list[ArbitrageOpportunity]:
        opportunities: list[ArbitrageOpportunity] = []
        min_edge = self.settings.min_edge_bps / 10_000.0
        min_liquidity = self.settings.match_min_liquidity_usd

        for cluster in clusters:
            members = cluster.members
            for i, a in enumerate(members):
                for b in members[i + 1 :]:
                    if a.exchange == b.exchange:
                        continue
                    opportunities.extend(
                        self._detect_pair(a, b, cluster.score, min_edge, min_liquidity)
                    )

        opportunities.sort(key=lambda o: o.edge_bps, reverse=True)
        logger.debug(f"Detected {len(opportunities)} arbitrage opportunities")
        return opportunities

    def _detect_pair(
        self,
        a: MarketSnapshot,
        b: MarketSnapshot,
        match_score: float,
        min_edge: float,
        min_liquidity: float,
    ) -> list[ArbitrageOpportunity]:
        results: list[ArbitrageOpportunity] = []

        fee_a = _effective_fee_bps(a, self.settings.fee_bps_default) / 10_000.0
        fee_b = _effective_fee_bps(b, self.settings.fee_bps_default) / 10_000.0

        # ---- Direct edge: YES on A + NO on B (and vice-versa).
        results += self._direct_edge(a, b, fee_a, fee_b, min_edge, min_liquidity, match_score)
        results += self._direct_edge(b, a, fee_b, fee_a, min_edge, min_liquidity, match_score)

        # ---- Cross hedge: buy YES low on A, sell YES high on B.
        results += self._cross_edge(a, b, fee_a, fee_b, min_edge, min_liquidity, match_score)
        results += self._cross_edge(b, a, fee_b, fee_a, min_edge, min_liquidity, match_score)

        return results

    def _direct_edge(
        self,
        buy_yes: MarketSnapshot,
        buy_no: MarketSnapshot,
        fee_yes: float,
        fee_no: float,
        min_edge: float,
        min_liquidity: float,
        match_score: float,
    ) -> list[ArbitrageOpportunity]:
        if not buy_yes.yes or not buy_no.no:
            return []

        p_yes = buy_yes.yes.ask
        p_no = buy_no.no.ask
        if p_yes <= 0 or p_no <= 0:
            return []

        cost = p_yes + p_no + (p_yes * fee_yes) + (p_no * fee_no)
        edge = 1.0 - cost
        if edge < min_edge:
            return []

        size_yes = buy_yes.yes.ask_size_usd
        size_no = buy_no.no.ask_size_usd
        max_size = min(size_yes, size_no)
        if max_size < min_liquidity:
            return []

        return [
            ArbitrageOpportunity(
                event_question=buy_yes.question,
                buy_exchange=buy_yes.exchange,
                buy_market_id=buy_yes.market_id,
                buy_side=Side.YES,
                buy_price=p_yes,
                buy_size_usd=size_yes,
                sell_exchange=buy_no.exchange,
                sell_market_id=buy_no.market_id,
                sell_side=Side.NO,
                sell_price=p_no,
                sell_size_usd=size_no,
                edge=edge,
                edge_bps=round(edge * 10_000),
                max_volume_usd=max_size,
                expected_profit_usd=edge * max_size,
                match_score=match_score,
                kind=OpportunityKind.DIRECT_EDGE,
                buy_url=buy_yes.url,
                sell_url=buy_no.url,
            )
        ]

    def _cross_edge(
        self,
        buy: MarketSnapshot,
        sell: MarketSnapshot,
        fee_buy: float,
        fee_sell: float,
        min_edge: float,
        min_liquidity: float,
        match_score: float,
    ) -> list[ArbitrageOpportunity]:
        if not buy.yes or not sell.yes:
            return []
        p_buy = buy.yes.ask
        p_sell = sell.yes.bid
        if p_buy <= 0 or p_sell <= 0:
            return []
        edge = p_sell - p_buy - (p_buy * fee_buy) - (p_sell * fee_sell)
        if edge < min_edge:
            return []

        size_buy = buy.yes.ask_size_usd
        size_sell = sell.yes.bid_size_usd
        max_size = min(size_buy, size_sell)
        if max_size < min_liquidity:
            return []

        return [
            ArbitrageOpportunity(
                event_question=buy.question,
                buy_exchange=buy.exchange,
                buy_market_id=buy.market_id,
                buy_side=Side.YES,
                buy_price=p_buy,
                buy_size_usd=size_buy,
                sell_exchange=sell.exchange,
                sell_market_id=sell.market_id,
                sell_side=Side.YES,
                sell_price=p_sell,
                sell_size_usd=size_sell,
                edge=edge,
                edge_bps=round(edge * 10_000),
                max_volume_usd=max_size,
                expected_profit_usd=edge * max_size,
                match_score=match_score,
                kind=OpportunityKind.CROSS_HEDGE,
                buy_url=buy.url,
                sell_url=sell.url,
            )
        ]
