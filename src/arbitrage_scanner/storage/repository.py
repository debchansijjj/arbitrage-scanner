"""Repositories: thin functional layer over the async session."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ..core.models import ArbitrageOpportunity, MarketSnapshot
from .database import Database, MarketSnapshotORM, OpportunityORM


class SnapshotRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def insert_many(self, snapshots: Sequence[MarketSnapshot]) -> int:
        if not snapshots:
            return 0
        rows = [
            MarketSnapshotORM(
                exchange=s.exchange,
                market_id=s.market_id,
                question=s.question,
                category=s.category,
                end_time=s.end_time,
                yes_bid=s.yes.bid if s.yes else 0.0,
                yes_ask=s.yes.ask if s.yes else 0.0,
                no_bid=s.no.bid if s.no else 0.0,
                no_ask=s.no.ask if s.no else 0.0,
                liquidity_usd=s.liquidity_usd,
                volume_usd=s.volume_usd,
                url=s.url,
                fetched_at=s.fetched_at,
            )
            for s in snapshots
        ]
        async with self.db.session() as session:
            session.add_all(rows)
            await session.commit()
        return len(rows)

    async def recent(self, exchange: str | None = None, limit: int = 200) -> list[MarketSnapshotORM]:
        async with self.db.session() as session:
            stmt = select(MarketSnapshotORM).order_by(MarketSnapshotORM.fetched_at.desc())
            if exchange:
                stmt = stmt.where(MarketSnapshotORM.exchange == exchange)
            stmt = stmt.limit(limit)
            return list((await session.execute(stmt)).scalars().all())


class OpportunityRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def insert_many(self, opportunities: Sequence[ArbitrageOpportunity]) -> int:
        if not opportunities:
            return 0
        rows = [
            OpportunityORM(
                event_question=o.event_question,
                buy_exchange=o.buy_exchange,
                buy_market_id=o.buy_market_id,
                buy_side=o.buy_side.value,
                buy_price=o.buy_price,
                sell_exchange=o.sell_exchange,
                sell_market_id=o.sell_market_id,
                sell_side=o.sell_side.value,
                sell_price=o.sell_price,
                edge_bps=o.edge_bps,
                max_volume_usd=o.max_volume_usd,
                expected_profit_usd=o.expected_profit_usd,
                match_score=o.match_score,
                detected_at=o.detected_at,
            )
            for o in opportunities
        ]
        async with self.db.session() as session:
            session.add_all(rows)
            await session.commit()
        return len(rows)

    async def recent(self, since_minutes: int = 60, limit: int = 200) -> list[OpportunityORM]:
        cutoff = datetime.now(tz=UTC) - timedelta(minutes=since_minutes)
        async with self.db.session() as session:
            stmt = (
                select(OpportunityORM)
                .where(OpportunityORM.detected_at >= cutoff)
                .order_by(OpportunityORM.edge_bps.desc())
                .limit(limit)
            )
            return list((await session.execute(stmt)).scalars().all())
