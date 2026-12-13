"""Tests for the background worker and cancellation."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication

from nebula.background import DiscoveryWorker, ScanScheduler
from nebula.data_sources import DataSource
from nebula.database import NebulaDatabase
from nebula.discovery_engine import DiscoveryEngine


class SlowSource(DataSource):
    name = "slow"
    label = "Slow"
    requires_key = False

    def __init__(self):
        super().__init__()
        self.enabled = True

    async def fetch(self, client):
        import asyncio
        await asyncio.sleep(0.05)
        return [{"name": "SlowCoin", "ticker": "SLOW"}]


@pytest.fixture(scope="module")
def qt_app():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "background.db"))
    yield database
    database.close()


def test_worker_cancel_sets_event(db, qt_app):
    engine = DiscoveryEngine(db, sources=[SlowSource()])
    worker = DiscoveryWorker(engine)
    assert worker.cancel_event.is_set() is False
    worker.cancel()
    assert worker.cancel_event.is_set() is True


def _wait_for_worker(qt_app, worker, timeout=10.0):
    """Pump the Qt event loop until the worker stops or the timeout ends."""
    deadline = time.monotonic() + timeout
    while worker.isRunning() and time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.01)
    qt_app.processEvents()
    return not worker.isRunning()


def test_worker_runs_in_background(db, qt_app):
    engine = DiscoveryEngine(db, sources=[SlowSource()])
    worker = DiscoveryWorker(engine)
    results = []
    worker.summary.connect(results.append)

    worker.start()
    assert _wait_for_worker(qt_app, worker)

    assert results, "worker did not emit a summary"
    assert db.count_coins() == 1
    assert worker.isRunning() is False


def test_worker_cancelled_run(db, qt_app):
    engine = DiscoveryEngine(db, sources=[SlowSource()])
    worker = DiscoveryWorker(engine)
    results = []
    worker.summary.connect(results.append)

    worker.cancel()
    worker.start()
    assert _wait_for_worker(qt_app, worker)

    assert results
    assert results[-1]["cancelled"] is True
    assert db.count_coins() == 0


def test_scheduler_defaults_to_manual(db, qt_app):
    scheduler = ScanScheduler()
    scheduler.configure("manual")
    assert scheduler.interval_key == "manual"
    scheduler.stop()
