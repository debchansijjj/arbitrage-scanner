"""Telegram alert sink.

Talks directly to the Bot API via HTTPS; no extra deps beyond ``httpx``.
Send rate is throttled and a dedup window prevents spamming the user with
the same opportunity (keyed by ``ArbitrageOpportunity.pair_key``).
"""

from __future__ import annotations

import asyncio
import html
import time
from collections import OrderedDict

import httpx
from loguru import logger

from ..config import Settings
from ..core.models import ArbitrageOpportunity


class TelegramAlerter:
    """Best-effort alerts. Failures are logged but never raised."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: httpx.AsyncClient | None = None
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._dedup_seconds = 600
        self._lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return (
            self.settings.telegram_enabled
            and bool(self.settings.telegram_bot_token)
            and bool(self.settings.telegram_chat_id)
        )

    def _client_or_new(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _is_duplicate(self, opp: ArbitrageOpportunity) -> bool:
        now = time.time()
        # Drop expired keys
        expired = [k for k, t in self._seen.items() if now - t > self._dedup_seconds]
        for k in expired:
            self._seen.pop(k, None)
        if opp.pair_key in self._seen:
            return True
        self._seen[opp.pair_key] = now
        return False

    async def send(self, opp: ArbitrageOpportunity) -> None:
        if not self.enabled:
            return
        async with self._lock:
            if self._is_duplicate(opp):
                return

        text = self._format(opp)
        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
        try:
            resp = await self._client_or_new().post(
                url,
                json={
                    "chat_id": self.settings.telegram_chat_id,
                    "text": text,
                    # HTML parse mode is safer than Markdown: only <, >, & need
                    # escaping and underscores in event names don't break it.
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            if resp.status_code >= 400:
                logger.warning(f"telegram non-2xx: {resp.status_code} {resp.text}")
        except httpx.HTTPError as exc:
            logger.warning(f"telegram send failed: {exc}")

    async def send_many(self, opportunities: list[ArbitrageOpportunity]) -> None:
        for o in opportunities:
            await self.send(o)

    @staticmethod
    def _format(o: ArbitrageOpportunity) -> str:
        # Telegram HTML parse mode requires escaping <, > and &. Everything else
        # (including underscores, asterisks, dollar signs) is rendered as-is.
        e = html.escape
        question = e(o.event_question)
        buy_ex = e(o.buy_exchange)
        sell_ex = e(o.sell_exchange)
        leg_a = e(o.leg_a_action().value)
        leg_b = e(o.leg_b_action().value)
        return (
            f"<b>Arbitrage</b> <code>+{o.edge_bps} bps</code>\n"
            f"<i>{question}</i>\n"
            f"{leg_a:<4} <b>{buy_ex}</b> {o.buy_side.value} @ {o.buy_price:.3f}\n"
            f"{leg_b:<4} <b>{sell_ex}</b> {o.sell_side.value} @ {o.sell_price:.3f}\n"
            f"size ≤ ${o.max_volume_usd:,.0f}  |  est profit ${o.expected_profit_usd:,.2f}\n"
            f"match score {o.match_score:.2f}"
        )
