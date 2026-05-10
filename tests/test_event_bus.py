import asyncio

import pytest

from arbitrage_scanner.core.events import EventBus


@pytest.mark.asyncio
async def test_event_bus_fanout() -> None:
    bus = EventBus()
    q1 = await bus.subscribe("t")
    q2 = await bus.subscribe("t")
    await bus.publish("t", 42)
    assert await asyncio.wait_for(q1.get(), 1) == 42
    assert await asyncio.wait_for(q2.get(), 1) == 42


@pytest.mark.asyncio
async def test_event_bus_unsubscribe_stops_delivery() -> None:
    bus = EventBus()
    q = await bus.subscribe("x")
    await bus.unsubscribe("x", q)
    await bus.publish("x", "hi")
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(q.get(), 0.2)
