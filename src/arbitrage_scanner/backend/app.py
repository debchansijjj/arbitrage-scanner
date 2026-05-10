"""FastAPI service that wraps :class:`ScannerService` for HTTP/WS clients.

This is primarily for headless deployments (run on a server, connect the
GUI as a thin client) or integrating from external tooling. The GUI can
also be used standalone without ever starting this backend.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import asdict
from typing import Any

import orjson
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import ORJSONResponse

from ..config import Settings, get_settings
from ..logging_setup import configure_logging
from ..workers.scanner import ScannerService


def _serialise(value: Any) -> Any:
    """Turn dataclasses / datetimes into JSON-friendly primitives."""
    return orjson.loads(orjson.dumps(value, default=_default))


def _default(o: Any) -> Any:
    if hasattr(o, "__dict__"):
        return o.__dict__
    if hasattr(o, "value"):
        return o.value
    raise TypeError(f"Cannot serialise {type(o)}")


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Arbitrage Scanner",
        version="0.1.0",
        default_response_class=ORJSONResponse,
    )
    scanner = ScannerService(settings)
    app.state.scanner = scanner
    app.state.settings = settings

    @app.on_event("startup")
    async def _startup() -> None:
        configure_logging(settings)
        await scanner.start()

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await scanner.stop()

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "snapshots": len(scanner.last_snapshots),
            "opportunities": len(scanner.last_opportunities),
            "last_run_ts": scanner.last_run_ts,
            "last_error": scanner.last_error,
        }

    @app.get("/snapshots")
    async def snapshots() -> list[dict[str, Any]]:
        return [_dataclass_to_dict(s) for s in scanner.last_snapshots]

    @app.get("/opportunities")
    async def opportunities() -> list[dict[str, Any]]:
        return [_dataclass_to_dict(o) for o in scanner.last_opportunities]

    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        await socket.accept()
        queue = await scanner.bus.subscribe(scanner.TOPIC_OPPORTUNITIES)
        try:
            # Initial snapshot to onboard the client
            await socket.send_json(
                {
                    "type": "init",
                    "opportunities": [
                        _dataclass_to_dict(o) for o in scanner.last_opportunities
                    ],
                }
            )
            while True:
                opps = await queue.get()
                await socket.send_json(
                    {"type": "opportunities", "data": [_dataclass_to_dict(o) for o in opps]}
                )
        except WebSocketDisconnect:
            pass
        finally:
            with contextlib.suppress(Exception):
                await scanner.bus.unsubscribe(scanner.TOPIC_OPPORTUNITIES, queue)

    return app


def _dataclass_to_dict(value: Any) -> dict[str, Any]:
    try:
        return asdict(value)
    except TypeError:
        return _serialise(value)


def run() -> None:
    """Entry point used by the ``arb-backend`` console script."""
    settings = get_settings()
    configure_logging(settings)
    uvicorn.run(
        "arbitrage_scanner.backend.app:build_app",
        factory=True,
        host=settings.backend_host,
        port=settings.backend_port,
        log_level=settings.log_level.lower(),
    )


async def main_async() -> None:
    """Programmatic entrypoint used in headless mode."""
    settings = get_settings()
    configure_logging(settings)
    service = ScannerService(settings)
    await service.start()
    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:
        await service.stop()
