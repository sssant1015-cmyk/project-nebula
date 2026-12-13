"""Tests for the discovery engine: failures, invalid data and cancellation."""

import asyncio
import threading

import pytest

from nebula.data_sources import DataSource, normalize_record
from nebula.database import NebulaDatabase
from nebula.discovery_engine import DiscoveryEngine


class FakeSource(DataSource):
    """A source that returns prepared records without using the network."""

    requires_key = False
    enabled = True

    def __init__(self, name="fake", records=None, error=None):
        super().__init__()
        self.name = name
        self.label = name.title()
        self.records = records or []
        self.error = error
        self.calls = 0

    async def fetch(self, client):
        self.calls += 1
        if self.error:
            raise self.error
        return self.records


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "engine.db"))
    yield database
    database.close()


def _record(name, ticker, algorithm="", consensus=""):
    return normalize_record({
        "name": name, "ticker": ticker,
        "algorithm": algorithm, "consensus": consensus,
    })


def test_engine_stores_and_classifies(db):
    source = FakeSource(records=[
        _record("Monero", "XMR", "RandomX", "PoW"),
        _record("Bitcoin", "BTC", "SHA256", "PoW"),
        _record("Cardano", "ADA", "", "PoS"),
    ])
    engine = DiscoveryEngine(db, sources=[source])

    summary = asyncio.run(engine.discover_all())

    assert summary["successful_sources"] == 1
    assert summary["coins_stored"] == 3
    assert db.count_coins() == 3
    coins = {coin["ticker"]: coin for coin in db.get_all_coins()}
    assert coins["XMR"]["classification"] == "potentially_cpu_mineable"
    assert coins["BTC"]["classification"] == "potential_pow"
    assert coins["ADA"]["classification"] == "discovered"


def test_engine_skips_invalid_records(db):
    source = FakeSource(records=[
        _record("Valid", "VAL", "RandomX", "PoW"),
        {"name": ""},
        "not a dict",
    ])
    engine = DiscoveryEngine(db, sources=[source])

    summary = asyncio.run(engine.discover_all())

    assert summary["coins_stored"] == 1
    assert db.count_coins() == 1


def test_engine_isolates_failing_source(db):
    broken = FakeSource(name="broken", error=RuntimeError("API down"))
    working = FakeSource(name="working", records=[_record("GoodCoin", "GOOD")])
    engine = DiscoveryEngine(db, sources=[broken, working])

    summary = asyncio.run(engine.discover_all())

    assert summary["failed_sources"] == 1
    assert summary["successful_sources"] == 1
    assert db.count_coins() == 1
    assert db.get_source("broken")["scan_status"] == "failed"


def test_engine_invalid_response_is_reported(db):
    class BadParseSource(FakeSource):
        async def fetch(self, client):
            raise ValueError("invalid response")

    engine = DiscoveryEngine(db, sources=[BadParseSource(name="badparse")])
    summary = asyncio.run(engine.discover_all())

    assert summary["failed_sources"] == 1
    assert summary["details"][0]["error"].startswith("invalid response")


def test_engine_cancellation_before_start(db):
    source = FakeSource(records=[_record("Ignored", "IGN")])
    engine = DiscoveryEngine(db, sources=[source])
    event = threading.Event()
    event.set()

    summary = asyncio.run(engine.discover_all(cancel_event=event))

    assert summary["cancelled"] is True
    assert db.count_coins() == 0
    assert source.calls == 0


def test_engine_reports_disabled_source(db):
    source = FakeSource(records=[_record("Ignored", "IGN")])
    db.seed_sources()
    db.set_source_enabled("fake", False)
    engine = DiscoveryEngine(db, sources=[source])

    summary = asyncio.run(engine.discover_all())

    assert summary["skipped_sources"] == 1
    assert db.count_coins() == 0
    assert source.calls == 0


def test_engine_progress_events(db):
    source = FakeSource(records=[_record("ProgressCoin", "PRG")])
    engine = DiscoveryEngine(db, sources=[source])
    events = []

    asyncio.run(engine.discover_all(progress=events.append))

    phases = [event["phase"] for event in events]
    assert "started" in phases
    assert "finished" in phases
    assert phases[-1] == "complete"
