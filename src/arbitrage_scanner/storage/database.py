"""Async SQLAlchemy engine + session factory.

The schema is created on startup via ``Base.metadata.create_all`` so no
migrations are needed for the common SQLite case. For Postgres in prod
plug in Alembic later — models live in :mod:`.models`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from loguru import logger
from sqlalchemy import (
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MarketSnapshotORM(Base):
    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[str] = mapped_column(String(32), index=True)
    market_id: Mapped[str] = mapped_column(String(128), index=True)
    question: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(64), default="")
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    yes_bid: Mapped[float] = mapped_column(Float, default=0.0)
    yes_ask: Mapped[float] = mapped_column(Float, default=0.0)
    no_bid: Mapped[float] = mapped_column(Float, default=0.0)
    no_ask: Mapped[float] = mapped_column(Float, default=0.0)
    liquidity_usd: Mapped[float] = mapped_column(Float, default=0.0)
    volume_usd: Mapped[float] = mapped_column(Float, default=0.0)
    url: Mapped[str] = mapped_column(String(512), default="")
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(tz=UTC),
        index=True,
    )

    __table_args__ = (
        Index("ix_market_snapshots_ex_id_time", "exchange", "market_id", "fetched_at"),
    )


class OpportunityORM(Base):
    __tablename__ = "opportunities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_question: Mapped[str] = mapped_column(Text)
    buy_exchange: Mapped[str] = mapped_column(String(32))
    buy_market_id: Mapped[str] = mapped_column(String(128))
    buy_side: Mapped[str] = mapped_column(String(8))
    buy_price: Mapped[float] = mapped_column(Float)
    sell_exchange: Mapped[str] = mapped_column(String(32))
    sell_market_id: Mapped[str] = mapped_column(String(128))
    sell_side: Mapped[str] = mapped_column(String(8))
    sell_price: Mapped[float] = mapped_column(Float)
    edge_bps: Mapped[int] = mapped_column(Integer, index=True)
    max_volume_usd: Mapped[float] = mapped_column(Float)
    expected_profit_usd: Mapped[float] = mapped_column(Float)
    match_score: Mapped[float] = mapped_column(Float, default=0.0)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(tz=UTC),
        index=True,
    )


class Database:
    """Lightweight wrapper that owns the engine + session factory."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    async def connect(self) -> None:
        if self._engine is not None:
            return
        logger.info(f"Connecting to database: {self.url}")
        self._engine = create_async_engine(self.url, future=True)
        self._sessionmaker = async_sessionmaker(self._engine, expire_on_commit=False)
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database ready")

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessionmaker = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        if self._sessionmaker is None:
            await self.connect()
        assert self._sessionmaker is not None
        async with self._sessionmaker() as session:
            yield session
