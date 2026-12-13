"""Background discovery worker and scan scheduler.

The worker runs the async discovery engine in a QThread so the desktop never
freezes. Progress is delivered to the UI through Qt signals.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Optional

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .config import SCAN_INTERVAL_MS
from .discovery_engine import DiscoveryEngine

logger = logging.getLogger(__name__)


class DiscoveryWorker(QThread):
    """Run one discovery scan away from the UI thread."""

    progress = Signal(dict)
    summary = Signal(dict)
    failed = Signal(str)

    def __init__(self, engine: DiscoveryEngine, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Ask the scan to stop after the current source."""
        self._cancel_event.set()

    @property
    def cancel_event(self) -> threading.Event:
        return self._cancel_event

    def run(self) -> None:  # noqa: D401 - Qt entry point
        """Qt thread entry point."""
        try:
            result = asyncio.run(
                self.engine.discover_all(
                    progress=self.progress.emit,
                    cancel_event=self._cancel_event,
                )
            )
            self.summary.emit(result)
        except Exception as exc:  # noqa: BLE001 - report, never crash the app
            logger.exception("Discovery worker failed")
            self.failed.emit(str(exc))


class TaskWorker(QThread):
    """Run one function in a thread and report progress.

    The function receives ``(progress_callback, cancel_event)`` and returns a
    dict. It may start its own event loop with ``asyncio.run``.
    """

    progress = Signal(dict)
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, task, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.task = task
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Ask the task to stop at its next check point."""
        self._cancel_event.set()

    def run(self) -> None:  # noqa: D401 - Qt entry point
        """Qt thread entry point."""
        try:
            result = self.task(self.progress.emit, self._cancel_event)
            if asyncio.iscoroutine(result):
                result = asyncio.run(result)
            self.completed.emit(result or {})
        except Exception as exc:  # noqa: BLE001 - report, never crash the app
            logger.exception("Background task failed")
            self.failed.emit(str(exc))


class ScanScheduler(QObject):
    """Timer that can start scans at a fixed interval.

    Automatic scans are off ("manual") by default. The UI can enable an
    interval later without changing the worker.
    """

    triggered = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.triggered)
        self._interval_key = "manual"

    def configure(self, interval_key: str) -> None:
        """Start or stop the timer for an interval key."""
        self._interval_key = interval_key
        self._timer.stop()
        milliseconds = SCAN_INTERVAL_MS.get(interval_key)
        if milliseconds:
            self._timer.start(milliseconds)
            logger.info("Automatic scan enabled: %s", interval_key)
        else:
            logger.info("Automatic scan disabled")

    @property
    def interval_key(self) -> str:
        return self._interval_key

    def stop(self) -> None:
        """Stop the timer."""
        self._timer.stop()
