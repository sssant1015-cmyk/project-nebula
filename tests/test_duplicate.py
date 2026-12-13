"""Tests for duplicate detection and ticker collisions."""

import pytest

from nebula.database import NebulaDatabase
from nebula.models import Cryptocurrency


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "dupes.db"))
    yield database
    database.close()


def _coin(name, ticker, source="source1", **extra):
    values = dict(name=name, ticker=ticker, source=source)
    values.update(extra)
    return Cryptocurrency(**values)


def test_same_ticker_different_projects_are_not_merged(db):
    first = db.insert_coin(_coin("Alpha", "ABC"))
    second = db.insert_coin(_coin("Beta", "ABC", source="source2"))

    assert first != second
    assert db.count_coins() == 2

    coins = {coin["name"]: coin for coin in db.get_all_coins()}
    assert coins["Beta"]["is_duplicate"] == 1
    assert coins["Beta"]["duplicate_of_id"] == first


def test_same_name_and_ticker_from_two_sources_is_one_project(db):
    db.insert_coin(_coin("Gamma", "GMA", source="source1"))
    db.insert_coin(_coin("Gamma", "GMA", source="source2"))

    assert db.count_coins() == 1


def test_same_project_merges_missing_fields(db):
    db.insert_coin(_coin("Delta", "DLT", source="source1"))
    db.insert_coin(_coin("Delta", "DLT", source="source2",
                         website="https://delta.example"))

    assert db.count_coins() == 1
    assert db.get_all_coins()[0]["website"] == "https://delta.example"


def test_rename_with_same_name_flags_relation(db):
    first = db.insert_coin(_coin("Epsilon", "EPS"))
    db.insert_coin(_coin("Epsilon", "EPS2", source="source2"))

    coins = {coin["ticker"]: coin for coin in db.get_all_coins()}
    assert len(coins) == 2
    assert coins["EPS2"]["is_duplicate"] == 1
    assert coins["EPS2"]["duplicate_of_id"] == first


def test_empty_ticker_does_not_match_other_empty_tickers(db):
    db.insert_coin(_coin("RepoOne", ""))
    db.insert_coin(_coin("RepoTwo", ""))

    assert db.count_coins() == 2


def test_missing_name_is_rejected(db):
    assert db.insert_coin(_coin("", "NONAME")) == 0
    assert db.count_coins() == 0
