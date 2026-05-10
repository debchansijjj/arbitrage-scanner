"""Manifold connector.

Uses the public REST API:
    GET /v0/markets?limit=...

Manifold is play-money but provides binary markets whose probabilities can
be useful as a sanity check or for non-financial arbitrage signal. The
collector includes only ``BINARY`` markets and uses ``probability`` as the
implied YES mid (Manifold returns no order book).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from loguru import logger

from ..core.models import MarketSnapshot, Quote, Side
from ..core.normalizer import clean_text, ensure_both_sides, to_float
from .base import BaseCollector, register_collector


@register_collector("manifold")
class ManifoldCollector(BaseCollector):
    async def fetch_snapshots(self) -> list[MarketSnapshot]:
        base = self.settings.manifold_rest_url.rstrip("/")
        try:
            resp = await self.client.get(f"{base}/markets", params={"limit": 200})
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning(f"[manifold] list failed: {exc}")
            return []
        markets = resp.json()
        if not isinstance(markets, list):
            return []

        snapshots: list[MarketSnapshot] = []
        for m in markets:
            if m.get("outcomeType") != "BINARY":
                continue
            if m.get("isResolved"):
                continue
            snap = self._normalize(m)
            if snap is not None:
                snapshots.append(snap)
        return snapshots

    def _normalize(self, m: dict[str, Any]) -> MarketSnapshot | None:
        prob = to_float(m.get("probability"))
        if prob <= 0 or prob >= 1:
            return None
        # No order book on Manifold; treat probability as both bid+ask.
        # Liquidity = pool * 2 (M = mana; treat 1:1 for ranking).
        liq = to_float(m.get("totalLiquidity")) or to_float((m.get("pool") or {}).get("YES"))
        size = max(liq, 25.0)

        yes_q = Quote(side=Side.YES, bid=prob, ask=prob, bid_size_usd=size, ask_size_usd=size)
        close_ms = m.get("closeTime")
        end_time = (
            datetime.fromtimestamp(close_ms / 1000.0, tz=UTC)
            if isinstance(close_ms, (int, float)) and close_ms
            else None
        )

        snap = MarketSnapshot(
            exchange="manifold",
            market_id=str(m.get("id") or m.get("slug")),
            question=clean_text(m.get("question") or ""),
            description=clean_text(m.get("textDescription") or ""),
            end_time=end_time,
            yes=yes_q,
            liquidity_usd=liq,
            volume_usd=to_float(m.get("volume24Hours")),
            url=f"https://manifold.markets/{m.get('creatorUsername','')}/{m.get('slug','')}",
            raw=m,
        )
        return ensure_both_sides(snap)
