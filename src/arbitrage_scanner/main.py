"""Top-level entrypoints: ``arb-scanner`` (GUI) and ``arb-headless``."""

from __future__ import annotations

import asyncio
import signal
import sys

from loguru import logger

from .config import get_settings
from .logging_setup import configure_logging
from .workers.scanner import ScannerService


def _gui_main() -> int:
    """Launch the PySide6 GUI on top of the asyncio event loop (via qasync)."""
    import qasync
    from PySide6.QtWidgets import QApplication

    settings = get_settings()
    configure_logging(settings)
    logger.info("Starting Arbitrage Scanner GUI")

    app = QApplication.instance() or QApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    # Late import so Qt classes are constructed under the qasync loop.
    from .gui.main_window import MainWindow

    scanner = ScannerService(settings)
    window = MainWindow(settings, scanner)
    window.show()

    async def _start_after_show() -> None:
        await window.start_async()

    loop.create_task(_start_after_show())

    with loop:
        try:
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(window.stop_async())
            except Exception:  # pragma: no cover
                pass
    return 0


def main() -> None:
    """Console script entrypoint (``arb-scanner``)."""
    raise SystemExit(_gui_main())


def headless_main() -> None:
    """Console script entrypoint (``arb-headless``) — no GUI, just collectors + alerts."""
    settings = get_settings()
    configure_logging(settings)
    logger.info("Starting Arbitrage Scanner (headless)")
    service = ScannerService(settings)

    async def _run() -> None:
        loop = asyncio.get_event_loop()
        stop_evt = asyncio.Event()

        def _on_signal() -> None:
            logger.info("Shutdown signal received")
            stop_evt.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _on_signal)
            except NotImplementedError:
                # Windows asyncio loops don't support add_signal_handler.
                pass
        await service.start()
        try:
            await stop_evt.wait()
        finally:
            await service.stop()

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":  # pragma: no cover
    main()
