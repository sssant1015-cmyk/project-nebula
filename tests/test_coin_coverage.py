"""Tests for how coins reach the Mining page.

A coin can only reach a mining plan when Nebula knows its algorithm. These
tests check the three ways that happens: a known family name, a curated fact,
and a coin the user added by hand.
"""

from __future__ import annotations

import pytest

from nebula.classification import classify_coin, normalize_algorithm
from nebula.config import CURATED_COINS
from nebula.database import NebulaDatabase
from nebula.mining import MINER_ALGORITHMS, MiningPlan


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "nebula.db"))
    yield database
    database.close()


@pytest.mark.parametrize("raw,expected", [
    ("RandomX Variants", "randomx"),
    ("CryptoNight Variants", "cryptonight"),
    ("Zephyr", "randomx"),
    ("Rx/0", "randomx"),
    ("Scrypt^2", "scryptn2"),
    ("ScryptN2", "scryptn2"),
    ("YesPower", "yespower"),
])
def test_family_names_become_algorithm_keys(raw, expected):
    assert normalize_algorithm(raw) == expected


@pytest.mark.parametrize("algorithm", [
    "RandomX Variants",
    "ScryptN2",
    "YesPower",
    "MinotaurX",
    "X21S",
])
def test_new_cpu_algorithms_are_cpu_mineable(algorithm):
    assert classify_coin(algorithm) == "potentially_cpu_mineable"


def test_sources_without_an_algorithm_still_reach_the_plan(db):
    coin_id = db.add_manual_coin("Test Coin", "TST", "RandomX Variants")
    coin = db.get_coin(coin_id)
    assert coin["classification"] == "potentially_cpu_mineable"
    assert any(row["id"] == coin_id for row in db.get_mineable_coins(500))


def test_an_unknown_algorithm_can_be_added(db):
    coin_id = db.add_manual_coin("Mystery Coin", "MYS", "mysteryalgo")
    assert coin_id > 0
    rows = db.get_mineable_coins(500)
    assert any(row["id"] == coin_id for row in rows)


def test_a_directory_coin_with_a_vague_algorithm_is_listed(db):
    db.replace_coin_networks([{
        "symbol": "ZEPH", "name": "Zephyr", "name_key": "zephyr",
        "algorithm": "RandomX Variants", "hashrate": None, "unit": "",
    }])
    db.replace_pools([])
    db.import_directory_coins()
    rows = db.get_mineable_coins(500, algorithms=["randomx"])
    assert any(row["ticker"] == "ZEPH" for row in rows)


def test_curated_coins_have_an_algorithm_and_are_listed(db):
    assert db.ensure_curated_coins() > 0
    offered = {row["ticker"]: row for row in db.get_mineable_coins(500)}
    listed = {row["ticker"]: row for row in db.get_all_coins()}
    for info in CURATED_COINS:
        assert info["algorithm"], info["ticker"]
        assert info["ticker"] in listed, info["ticker"]
        assert listed[info["ticker"]]["algorithm"] == info["algorithm"]
        if info.get("mineable", True):
            assert info["ticker"] in offered, info["ticker"]


def test_veinium_is_listed_but_not_mineable_yet(db):
    assert db.ensure_curated_coins() > 0
    coin = db.conn.execute(
        "SELECT * FROM cryptocurrencies WHERE ticker = 'VNM'").fetchone()
    assert coin is not None
    assert coin["name"] == "Veinium"
    assert coin["algorithm"] == "Multi-algorithm"
    assert coin["consensus"] == "Proof-of-Work"
    assert coin["classification"] == "potential_pow"
    assert "Not mineable yet" in coin["description"]
    assert coin["website"] == "https://veinium.org/"
    assert all(row["ticker"] != "VNM" for row in db.get_mineable_coins(500))


def test_a_curated_coin_fills_the_gaps_of_an_existing_row(db):
    # A source stored the coin without an algorithm, as CoinGecko does.
    db.conn.execute(
        """INSERT INTO cryptocurrencies
               (name, ticker, algorithm, consensus, source, discovery_date,
                last_updated, classification)
           VALUES ('Zephyr Protocol', 'ZEPH', '', '', 'coingecko', '2026-01-01',
                   '2026-01-01', 'discovered')"""
    )
    db.conn.commit()
    assert db.ensure_curated_coins() > 0
    coin = db.conn.execute(
        "SELECT * FROM cryptocurrencies WHERE ticker = 'ZEPH'").fetchone()
    assert coin["algorithm"] == "RandomX"
    assert coin["classification"] == "potentially_cpu_mineable"
    assert coin["website"] == "https://zephyrprotocol.com/"
    # The curated coin is not added a second time.
    assert db.ensure_curated_coins() == 0


def test_a_vague_algorithm_is_replaced_by_the_curated_fact(db):
    db.conn.execute(
        """INSERT INTO cryptocurrencies
               (name, ticker, algorithm, consensus, source, discovery_date,
                last_updated, classification)
           VALUES ('BitcoinSubsidium', 'XBTX', 'Various Algo', '', 'mining-scan',
                   '2026-01-01', '2026-01-01', 'potential_pow')"""
    )
    db.conn.commit()
    assert db.ensure_curated_coins() > 0
    coin = db.conn.execute(
        "SELECT * FROM cryptocurrencies WHERE ticker = 'XBTX'").fetchone()
    assert coin["algorithm"] == "ScryptN2"
    assert coin["classification"] == "potentially_cpu_mineable"
    assert any(row["ticker"] == "XBTX" for row in db.get_mineable_coins(500))


def test_reclassify_raises_an_old_row(db):
    db.conn.execute(
        """INSERT INTO cryptocurrencies
               (name, ticker, algorithm, consensus, source, discovery_date,
                last_updated, classification)
           VALUES ('Old Coin', 'OLD', 'RandomX Variants', 'Proof-of-Work',
                   'mining-scan', '2026-01-01', '2026-01-01', 'potential_pow')"""
    )
    db.conn.commit()
    assert db.reclassify_known_algorithms() >= 1
    coin = db.conn.execute(
        "SELECT classification FROM cryptocurrencies WHERE ticker = 'OLD'"
    ).fetchone()
    assert coin["classification"] == "potentially_cpu_mineable"


def _miner_file(tmp_path, name: str) -> str:
    """Make an empty file that stands in for a miner program."""
    path = tmp_path / name
    path.write_bytes(b"")
    return str(path)


def test_xbtx_uses_the_scryptn2_flag(tmp_path):
    plan = MiningPlan(coin_name="Bitcoin Subsidium", ticker="XBTX",
                      algorithm="ScryptN2", pool_host="pool.example",
                      pool_port="3333", wallet="A" * 40, threads=2,
                      miner="cpuminer-opt",
                      miner_path=_miner_file(tmp_path, "cpuminer.exe"))
    command = plan.command()
    assert "scryptn2" in command
    assert plan.problems() == []


def test_zephyr_mines_randomx_with_xmrig(tmp_path):
    plan = MiningPlan(coin_name="Zephyr Protocol", ticker="ZEPH",
                      algorithm="RandomX", pool_host="pool.example",
                      pool_port="3333", wallet="Z" * 40, threads=2,
                      miner="xmrig",
                      miner_path=_miner_file(tmp_path, "xmrig.exe"))
    command = plan.command()
    assert "rx/0" in command
    assert plan.problems() == []


def test_cpu_algorithms_without_a_miner_flag_are_known():
    """Name the CPU algorithms that the built-in miners cannot run.

    These coins are still listed, and the plan tells the user that the chosen
    miner does not support the algorithm. That is better than hiding the coin
    or building a wrong command.
    """
    from nebula.config import CPU_FRIENDLY_ALGORITHMS

    known = {key for table in MINER_ALGORITHMS.values() for key in table}
    missing = CPU_FRIENDLY_ALGORITHMS - known
    assert missing == {"argon2", "balloon", "verushash"}
