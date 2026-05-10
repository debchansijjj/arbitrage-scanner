"""Event bus that decouples async producers (collectors, engine) from consumers (GUI, alerts).

The bus is just a thin wrapper around ``asyncio.Queue`` per topic; subscribers
receive an independent queue. Both GUI and Telegram alert workers subscribe
to the ``opportunities`` topic.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any


class EventBus:
    """In-process pub/sub for asyncio tasks."""

    def __init__(self, maxsize: int = 1000) -> None:
        self._maxsize = maxsize
        self._subscribers: dict[str, list[asyncio.Queue[Any]]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def publish(self, topic: str, payload: Any) -> None:
        async with self._lock:
            queues = list(self._subscribers.get(topic, ()))
        for q in queues:
            if q.full():
                # Drop the oldest item to make room — better than blocking producers.
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await q.put(payload)

    async def subscribe(self, topic: str) -> asyncio.Queue[Any]:
        q: asyncio.Queue[Any] = asyncio.Queue(maxsize=self._maxsize)
        async with self._lock:
            self._subscribers[topic].append(q)
        return q

    async def unsubscribe(self, topic: str, q: asyncio.Queue[Any]) -> None:
        async with self._lock:
            if q in self._subscribers.get(topic, ()):
                self._subscribers[topic].remove(q)

    async def stream(self, topic: str) -> AsyncIterator[Any]:
        q = await self.subscribe(topic)
        try:
            while True:
                yield await q.get()
        finally:
            await self.unsubscribe(topic, q)
