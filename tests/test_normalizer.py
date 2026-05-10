from arbitrage_scanner.core.models import MarketSnapshot, Quote, Side
from arbitrage_scanner.core.normalizer import (
    clean_text,
    ensure_both_sides,
    invert_quote_to_no,
    to_float,
)


def test_clean_text_collapses_whitespace_and_strips_noise() -> None:
    assert clean_text("  Will it\train?  ") == "Will it rain"
    assert clean_text("$100 ??? 2025!") == "$100 2025"
    assert clean_text(None) == ""


def test_to_float_handles_bad_values() -> None:
    assert to_float("1.5") == 1.5
    assert to_float(None) == 0.0
    assert to_float("not a number", default=42.0) == 42.0


def test_invert_quote_swaps_sides_correctly() -> None:
    yes = Quote(Side.YES, bid=0.30, ask=0.32, bid_size_usd=100, ask_size_usd=200)
    no = invert_quote_to_no(yes)
    assert no.side == Side.NO
    assert round(no.bid, 3) == 0.68
    assert round(no.ask, 3) == 0.70
    assert no.bid_size_usd == 200
    assert no.ask_size_usd == 100


def test_ensure_both_sides_fills_missing_side() -> None:
    yes = Quote(Side.YES, 0.30, 0.32, 100, 100)
    snap = MarketSnapshot(exchange="x", market_id="1", question="q", yes=yes)
    out = ensure_both_sides(snap)
    assert out.no is not None
    assert round(out.no.bid + yes.ask, 3) == 1.0
