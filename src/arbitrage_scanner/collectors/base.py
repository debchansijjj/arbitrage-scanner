"""Base collector + plugin registry."""

from __future__ import annotations

import abc
import asyncio
from collections.abc import Callable
from typing import ClassVar

import httpx
from loguru import logger
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config import Settings
from ..core.models import MarketSnapshot


class BaseCollector(abc.ABC):
    """Abstract collector. Subclasses implement :meth:`fetch_snapshots`."""

    name: ClassVar[str] = "base"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(15.0, connect=10.0),
                limits=httpx.Limits(max_connections=20),
                headers={"User-Agent": "arbitrage-scanner/0.1"},
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @abc.abstractmethod
    async def fetch_snapshots(self) -> list[MarketSnapshot]:
        """Return current top-of-book snapshots for active markets."""

    async def safe_fetch(self) -> list[MarketSnapshot]:
        """Wrap :meth:`fetch_snapshots` with retries + logging."""
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(3),
                wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
                retry=retry_if_exception_type((httpx.HTTPError, asyncio.TimeoutError)),
                reraise=True,
            ):
                with attempt:
                    snapshots = await self.fetch_snapshots()
                    logger.info(f"[{self.name}] fetched {len(snapshots)} markets")
                    return snapshots
        except Exception as exc:
            logger.error(f"[{self.name}] fetch failed: {exc}")
            return []
        return []


class CollectorRegistry:
    """Discovery registry — collectors register themselves at import time."""

    _registry: ClassVar[dict[str, type[BaseCollector]]] = {}

    @classmethod
    def register(cls, name: str, klass: type[BaseCollector]) -> None:
        cls._registry[name] = klass

    @classmethod
    def names(cls) -> list[str]:
        return sorted(cls._registry)

    @classmethod
    def create_enabled(cls, settings: Settings) -> list[BaseCollector]:
        enabled = []
        for name, klass in cls._registry.items():
            flag = getattr(settings, f"{name}_enabled", False)
            if flag:
                enabled.append(klass(settings))
        return enabled


def register_collector(name: str) -> Callable[[type[BaseCollector]], type[BaseCollector]]:
    """Decorator that adds a collector class to the registry."""

    def wrapper(klass: type[BaseCollector]) -> type[BaseCollector]:
        klass.name = name
        CollectorRegistry.register(name, klass)
        return klass

    return wrapper
