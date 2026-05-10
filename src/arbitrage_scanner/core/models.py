"""Normalized in-memory domain models shared by all components.

All collectors produce :class:`MarketSnapshot` instances. The matcher groups
markets across exchanges into :class:`MatchedEvent` clusters. The arbitrage
engine emits :class:`ArbitrageOpportunity` records describing a tradeable edge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class Side(StrEnum):
    YES = "YES"
    NO = "NO"


class Action(StrEnum):
    """Trade action for a single leg of an opportunity."""

    BUY = "BUY"
    SELL = "SELL"


class OpportunityKind(StrEnum):
    """Shape of an arbitrage opportunity.

    DIRECT_EDGE: buy YES on one venue + buy NO on another for a guaranteed
    $1 payout. Both legs are BUYs.

    CROSS_HEDGE: buy a side cheap on one venue and sell the same side dear
    on another. Leg A is a BUY, leg B is a SELL.
    """

    DIRECT_EDGE = "direct_edge"
    CROSS_HEDGE = "cross_hedge"


@dataclass(slots=True, frozen=True)
class Quote:
    """Top-of-book quote for one side of a binary outcome."""

    side: Side
    bid: float  # best bid (price you can sell at), 0..1
    ask: float  # best ask (price you can buy at), 0..1
    bid_size_usd: float
    ask_size_usd: float

    @property
    def mid(self) -> float:
        if self.bid <= 0 or self.ask <= 0:
            return max(self.bid, self.ask)
        return (self.bid + self.ask) / 2.0


@dataclass(slots=True)
class MarketSnapshot:
    """A single binary market on a given exchange at a point in time."""

    exchange: str  # 'polymarket' | 'kalshi' | 'manifold'
    market_id: str  # exchange-specific id
    question: str  # human readable question
    description: str = ""
    category: str = ""
    end_time: datetime | None = None
    yes: Quote | None = None
    no: Quote | None = None
    volume_usd: float = 0.0
    liquidity_usd: float = 0.0
    fee_bps: int = 0
    url: str = ""
    raw: dict = field(default_factory=dict)
    fetched_at: datetime = field(
        default_factory=lambda: datetime.now(tz=UTC)
    )

    @property
    def unique_id(self) -> str:
        return f"{self.exchange}:{self.market_id}"

    def implied_yes_ask(self) -> float | None:
        return self.yes.ask if self.yes else None

    def implied_yes_bid(self) -> float | None:
        return self.yes.bid if self.yes else None


@dataclass(slots=True)
class MatchedEvent:
    """A cluster of MarketSnapshot objects representing the same real-world event."""

    canonical_question: str
    members: list[MarketSnapshot] = field(default_factory=list)
    score: float = 1.0  # confidence in [0, 1]


@dataclass(slots=True)
class ArbitrageOpportunity:
    """Detected arbitrage between two markets on different exchanges.

    The two legs are named ``buy_*`` / ``sell_*`` for backwards compatibility,
    but in a DIRECT_EDGE both legs are actually BUYs (you cannot guarantee a
    $1 payout by selling). The ``kind`` and ``sell_action`` fields make the
    intended action explicit; UI surfaces should render the verb from
    :meth:`leg_a_action` / :meth:`leg_b_action` rather than hard-coding
    "Buy"/"Sell".
    """

    event_question: str
    buy_exchange: str
    buy_market_id: str
    buy_side: Side
    buy_price: float
    buy_size_usd: float
    sell_exchange: str
    sell_market_id: str
    sell_side: Side
    sell_price: float
    sell_size_usd: float
    edge: float  # absolute edge in price units (0..1)
    edge_bps: int  # edge in basis points
    max_volume_usd: float  # how much can be deployed before order book runs out
    expected_profit_usd: float
    match_score: float
    kind: OpportunityKind = OpportunityKind.CROSS_HEDGE
    buy_url: str = ""
    sell_url: str = ""
    detected_at: datetime = field(
        default_factory=lambda: datetime.now(tz=UTC)
    )

    @property
    def pair_key(self) -> str:
        a = f"{self.buy_exchange}:{self.buy_market_id}"
        b = f"{self.sell_exchange}:{self.sell_market_id}"
        return "|".join(sorted([a, b]))

    def leg_a_action(self) -> Action:
        """Action for the first leg. Always BUY in both supported shapes."""
        return Action.BUY

    def leg_b_action(self) -> Action:
        """Action for the second leg.

        In a direct edge both legs are BUYs (we buy YES on one venue and buy
        NO on the other). In a cross hedge the second leg is a SELL.
        """
        if self.kind is OpportunityKind.DIRECT_EDGE:
            return Action.BUY
        return Action.SELL
