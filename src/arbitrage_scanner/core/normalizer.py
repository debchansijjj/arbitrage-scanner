"""Helpers for cleaning up raw exchange payloads into MarketSnapshot objects.

Exchange-specific normalization lives in each collector; this module contains
reusable helpers (text cleanup, robust numeric coercion, side inversion).
"""

from __future__ import annotations

import re
from typing import Any

from .models import MarketSnapshot, Quote, Side

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCTUATION_RE = re.compile(r"[^\w\s%\-\.\$]")


def clean_text(text: str | None) -> str:
    """Normalize whitespace, strip noise punctuation, keep semantic chars."""
    if not text:
        return ""
    text = text.replace("\u00a0", " ").strip()
    text = _PUNCTUATION_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text)
    return text.strip()


def to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        if isinstance(value, bool):
            return float(value)
        return float(value)
    except (TypeError, ValueError):
        return default


def invert_quote_to_no(yes: Quote) -> Quote:
    """Derive a synthetic NO quote from a YES quote (NO = 1 - YES)."""
    return Quote(
        side=Side.NO,
        bid=max(0.0, 1.0 - yes.ask),
        ask=max(0.0, 1.0 - yes.bid),
        bid_size_usd=yes.ask_size_usd,
        ask_size_usd=yes.bid_size_usd,
    )


def ensure_both_sides(snapshot: MarketSnapshot) -> MarketSnapshot:
    """If only YES or only NO is present, synthesize the other side."""
    if snapshot.yes and not snapshot.no:
        snapshot.no = invert_quote_to_no(snapshot.yes)
    elif snapshot.no and not snapshot.yes:
        snapshot.yes = Quote(
            side=Side.YES,
            bid=max(0.0, 1.0 - snapshot.no.ask),
            ask=max(0.0, 1.0 - snapshot.no.bid),
            bid_size_usd=snapshot.no.ask_size_usd,
            ask_size_usd=snapshot.no.bid_size_usd,
        )
    return snapshot
