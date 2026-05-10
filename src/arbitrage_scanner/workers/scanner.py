"""Orchestrator service that runs the collect → match → detect → publish loop."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from loguru import logger

from ..alerts.telegram import TelegramAlerter
from ..collectors.base import CollectorRegistry
from ..config import Settings
from ..core.arbitrage import ArbitrageEngine
from ..core.events import EventBus
from ..core.matcher import EventMatcher
from ..core.models import ArbitrageOpportunity, MarketSnapshot
from ..storage.database import Database
from ..storage.repository import OpportunityRepository, SnapshotRepository


class ScannerService:
    """Owns all background tasks for one run of the scanner."""

    TOPIC_SNAPSHOTS = "snapshots"
    TOPIC_OPPORTUNITIES = "opportunities"
    TOPIC_STATUS = "status"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.bus = EventBus()
        self.db = Database(settings.database_url)
        self.snapshots_repo = SnapshotRepository(self.db)
        self.opp_repo = OpportunityRepository(self.db)
        self.matcher = EventMatcher(settings)
        self.engine = ArbitrageEngine(settings)
        self.telegram = TelegramAlerter(settings)
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._alert_tasks: set[asyncio.Task[None]] = set()
        self.last_snapshots: list[MarketSnapshot] = []
        self.last_opportunities: list[ArbitrageOpportunity] = []
        self.last_run_ts: float = 0.0
        self.last_error: str = ""

    async def start(self) -> None:
        await self.db.connect()
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(self._run(), name="scanner-loop")
            logger.info("ScannerService started")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except TimeoutError:
                self._task.cancel()
        await self.telegram.close()
        await self.db.close()
        logger.info("ScannerService stopped")

    async def _run(self) -> None:
        collectors = CollectorRegistry.create_enabled(self.settings)
        if not collectors:
            logger.warning("No collectors enabled — check ARB_*_ENABLED env vars")
        logger.info(f"Enabled collectors: {[c.name for c in collectors]}")
        try:
            while not self._stop.is_set():
                t0 = time.monotonic()
                try:
                    await self._tick(collectors)
                except Exception as exc:  # never let the loop die
                    self.last_error = str(exc)
                    logger.exception(f"scanner tick failed: {exc}")
                    await self.bus.publish(
                        self.TOPIC_STATUS,
                        {"phase": "error", "error": str(exc)},
                    )

                elapsed = time.monotonic() - t0
                wait = max(0.5, self.settings.poll_interval_seconds - elapsed)
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=wait)
                except TimeoutError:
                    pass
        finally:
            for c in collectors:
                await c.close()

    async def _tick(self, collectors: list[Any]) -> None:
        await self.bus.publish(self.TOPIC_STATUS, {"phase": "fetching"})

        results = await asyncio.gather(
            *[c.safe_fetch() for c in collectors],
            return_exceptions=False,
        )
        snapshots: list[MarketSnapshot] = []
        for batch in results:
            snapshots.extend(batch)

        self.last_snapshots = snapshots
        await self.bus.publish(self.TOPIC_SNAPSHOTS, snapshots)
        await self.snapshots_repo.insert_many(snapshots)

        await self.bus.publish(self.TOPIC_STATUS, {"phase": "matching", "count": len(snapshots)})
        clusters = self.matcher.match(snapshots)
        opportunities = self.engine.detect(clusters)

        self.last_opportunities = opportunities
        self.last_run_ts = time.time()
        await self.opp_repo.insert_many(opportunities)
        await self.bus.publish(self.TOPIC_OPPORTUNITIES, opportunities)

        if opportunities:
            t = asyncio.create_task(self.telegram.send_many(opportunities))
            self._alert_tasks.add(t)
            t.add_done_callback(self._alert_tasks.discard)

        await self.bus.publish(
            self.TOPIC_STATUS,
            {
                "phase": "idle",
                "snapshots": len(snapshots),
                "opportunities": len(opportunities),
                "ts": self.last_run_ts,
            },
        )
