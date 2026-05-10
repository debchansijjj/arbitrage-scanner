"""Kalshi connector.

For the read-only "best price + volume" snapshots we use the public
``/markets`` endpoint that returns top-of-book on each market without
authentication. If RSA-signed auth (key id + private key path) is
supplied via env, signed requests can be issued by ``_signed_get``;
otherwise we silently use unauthenticated mode.
"""

from __future__ import annotations

import base64
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from loguru import logger

from ..core.models import MarketSnapshot, Quote, Side
from ..core.normalizer import clean_text, ensure_both_sides, to_float
from .base import BaseCollector, register_collector


def _parse_iso(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _kalshi_signature(method: str, path: str, key_id: str, private_key_path: str) -> dict[str, str]:
    """Build Kalshi v2 RSA-PSS auth headers.

    Reads the PEM key once per call (cheap for our cadence). Falls back to
    returning an empty dict if cryptography / key is unavailable.
    """
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except Exception:  # pragma: no cover - cryptography is in deps
        return {}

    pem_path = Path(private_key_path).expanduser()
    if not pem_path.exists():
        return {}

    timestamp_ms = str(int(time.time() * 1000))
    message = f"{timestamp_ms}{method.upper()}{path}".encode()

    try:
        with pem_path.open("rb") as fh:
            private_key = serialization.load_pem_private_key(fh.read(), password=None)
        signature = private_key.sign(
            message,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
            hashes.SHA256(),
        )
    except Exception as exc:  # pragma: no cover
        logger.warning(f"[kalshi] signing failed: {exc}")
        return {}

    return {
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-SIGNATURE": base64.b64encode(signature).decode(),
        "KALSHI-ACCESS-TIMESTAMP": timestamp_ms,
    }


@register_collector("kalshi")
class KalshiCollector(BaseCollector):
    async def fetch_snapshots(self) -> list[MarketSnapshot]:
        base = self.settings.kalshi_rest_url.rstrip("/")
        path = "/markets"
        params = {"status": "open", "limit": 200}
        headers: dict[str, str] = {}

        if self.settings.kalshi_api_key_id and self.settings.kalshi_private_key_path:
            headers.update(
                _kalshi_signature(
                    "GET",
                    path,
                    self.settings.kalshi_api_key_id,
                    self.settings.kalshi_private_key_path,
                )
            )

        try:
            resp = await self.client.get(f"{base}{path}", params=params, headers=headers)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning(f"[kalshi] markets list failed: {exc}")
            return []

        payload = resp.json()
        markets = payload.get("markets", []) if isinstance(payload, dict) else []

        snapshots: list[MarketSnapshot] = []
        for m in markets:
            snap = self._normalize(m)
            if snap is not None:
                snapshots.append(snap)
        return snapshots

    def _normalize(self, m: dict[str, Any]) -> MarketSnapshot | None:
        ticker = m.get("ticker") or m.get("market_ticker")
        if not ticker:
            return None
        # Kalshi prices are in cents; convert to 0..1.
        yes_bid = to_float(m.get("yes_bid")) / 100.0
        yes_ask = to_float(m.get("yes_ask")) / 100.0
        no_bid = to_float(m.get("no_bid")) / 100.0
        no_ask = to_float(m.get("no_ask")) / 100.0
        if yes_bid <= 0 and yes_ask <= 0 and no_bid <= 0 and no_ask <= 0:
            return None

        yes_q = Quote(
            side=Side.YES,
            bid=yes_bid,
            ask=yes_ask if yes_ask > 0 else max(0.0, 1.0 - no_bid),
            bid_size_usd=to_float(m.get("yes_bid_size")),
            ask_size_usd=to_float(m.get("yes_ask_size")),
        )
        no_q = Quote(
            side=Side.NO,
            bid=no_bid,
            ask=no_ask if no_ask > 0 else max(0.0, 1.0 - yes_bid),
            bid_size_usd=to_float(m.get("no_bid_size")),
            ask_size_usd=to_float(m.get("no_ask_size")),
        )

        snap = MarketSnapshot(
            exchange="kalshi",
            market_id=str(ticker),
            question=clean_text(m.get("title") or m.get("subtitle") or ""),
            description=clean_text(m.get("rules_primary") or ""),
            category=clean_text(m.get("category") or ""),
            end_time=_parse_iso(m.get("close_time") or m.get("expiration_time")),
            yes=yes_q,
            no=no_q,
            liquidity_usd=to_float(m.get("liquidity")),
            volume_usd=to_float(m.get("volume_24h") or m.get("volume")),
            fee_bps=200,
            url=f"https://kalshi.com/markets/{ticker}",
            raw=m,
        )
        return ensure_both_sides(snap)
