"""Polymarket CLOB connector.

Uses the public read-only REST API:
    GET /markets?active=true&closed=false
    GET /book?token_id=...

We aggregate the YES token's top-of-book into a MarketSnapshot. NO is
derived as ``1 - YES``.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from loguru import logger

from ..core.models import MarketSnapshot, Quote, Side
from ..core.normalizer import clean_text, ensure_both_sides, to_float
from .base import BaseCollector, register_collector


def _parse_end_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


@register_collector("polymarket")
class PolymarketCollector(BaseCollector):
    """Top-of-book snapshots for Polymarket binary markets."""

    async def fetch_snapshots(self) -> list[MarketSnapshot]:
        base = self.settings.polymarket_rest_url.rstrip("/")
        # 1. List active markets (paginated). We grab the first 2 pages by default.
        markets: list[dict[str, Any]] = []
        next_cursor: str | None = ""
        for _ in range(2):
            params: dict[str, str] = {"active": "true", "closed": "false"}
            if next_cursor:
                params["next_cursor"] = next_cursor
            try:
                resp = await self.client.get(f"{base}/markets", params=params)
                resp.raise_for_status()
            except Exception as exc:
                logger.warning(f"[polymarket] markets list failed: {exc}")
                break
            data = resp.json()
            page = data.get("data", []) if isinstance(data, dict) else []
            markets.extend(page)
            next_cursor = data.get("next_cursor") if isinstance(data, dict) else None
            if not next_cursor:
                break

        # 2. Filter binary markets + fetch books concurrently (bounded).
        binary_markets = [m for m in markets if self._is_binary(m)]
        logger.debug(f"[polymarket] {len(binary_markets)} binary markets to query")

        sem = asyncio.Semaphore(8)

        async def _one(market: dict[str, Any]) -> MarketSnapshot | None:
            async with sem:
                return await self._snapshot_for_market(market, base)

        tasks = [asyncio.create_task(_one(m)) for m in binary_markets[:120]]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        snapshots: list[MarketSnapshot] = []
        for r in results:
            if isinstance(r, MarketSnapshot):
                snapshots.append(r)
        return snapshots

    @staticmethod
    def _is_binary(market: dict[str, Any]) -> bool:
        tokens = market.get("tokens") or []
        return len(tokens) == 2

    async def _snapshot_for_market(
        self,
        market: dict[str, Any],
        base: str,
    ) -> MarketSnapshot | None:
        tokens = market.get("tokens") or []
        yes_token = next((t for t in tokens if str(t.get("outcome", "")).lower() == "yes"), None)
        no_token = next((t for t in tokens if str(t.get("outcome", "")).lower() == "no"), None)
        if not yes_token:
            yes_token = tokens[0] if tokens else None
        if not yes_token:
            return None
        token_id = yes_token.get("token_id") or yes_token.get("tokenID")
        if not token_id:
            return None

        try:
            book_resp = await self.client.get(f"{base}/book", params={"token_id": token_id})
            book_resp.raise_for_status()
            book = book_resp.json()
        except Exception:
            return None

        bids = book.get("bids") or []
        asks = book.get("asks") or []
        if not bids and not asks:
            return None

        best_bid = max(bids, key=lambda b: to_float(b.get("price"))) if bids else None
        best_ask = min(asks, key=lambda a: to_float(a.get("price"))) if asks else None

        yes_quote = Quote(
            side=Side.YES,
            bid=to_float(best_bid.get("price")) if best_bid else 0.0,
            ask=to_float(best_ask.get("price")) if best_ask else 0.0,
            bid_size_usd=to_float(best_bid.get("size")) if best_bid else 0.0,
            ask_size_usd=to_float(best_ask.get("size")) if best_ask else 0.0,
        )

        snap = MarketSnapshot(
            exchange="polymarket",
            market_id=str(market.get("condition_id") or market.get("question_id") or token_id),
            question=clean_text(market.get("question") or ""),
            description=clean_text(market.get("description") or ""),
            category=clean_text(market.get("category") or ""),
            end_time=_parse_end_time(market.get("end_date_iso") or market.get("end_date")),
            yes=yes_quote,
            liquidity_usd=to_float(market.get("liquidity")),
            volume_usd=to_float(market.get("volume")),
            url=f"https://polymarket.com/market/{market.get('slug', '')}",
            raw=market,
        )

        if no_token and to_float(no_token.get("price")):
            # If the API exposed prices directly on the tokens we can sanity-check, but
            # we still prefer book-derived quotes when available.
            pass

        return ensure_both_sides(snap)
