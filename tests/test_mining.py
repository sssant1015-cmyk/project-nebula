"""Tests for Phase 6 to 9: plans, wallets, profit, networks and history."""

import os

import pytest

from nebula.database import NebulaDatabase
from nebula.mining import (MiningPlan, MiningRunner, pool_answers,
                           pool_host_candidates, resolve_pool_host,
                           short_wallet, split_pool_scheme,
                           validate_wallet)
from nebula.models import Cryptocurrency
from nebula.pools import parse_coin_directory
from nebula.profitability import ProfitInputs, estimate, unit_multiplier

VALID_XMR = "4" + "A" * 94


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "mining.db"))
    yield database
    database.close()


# ------------------------------------------------------------------ wallets

def test_wallet_format_checks():
    ok, reason = validate_wallet("XMR", VALID_XMR)
    assert ok, reason
    assert not validate_wallet("XMR", "4short")[0]
    assert not validate_wallet("XMR", "4" * 47 + " " + "4" * 47)[0]
    assert not validate_wallet("XMR", "0" + "A" * 94)[0]
    assert validate_wallet("XYZ", "AbC123def456ghi789jkl")[0]
    assert not validate_wallet("XYZ", "not-an-address-at-all!!")[0]


def test_short_wallet_hides_the_middle():
    text = short_wallet(VALID_XMR)
    assert text.startswith(VALID_XMR[:8])
    assert "..." in text


# ------------------------------------------------------------------- pools

def test_pool_host_candidates_try_the_pool_subdomain():
    assert pool_host_candidates("xmr.pw") == ["xmr.pw", "pool.xmr.pw"]
    assert pool_host_candidates("pool.supportxmr.com") == ["pool.supportxmr.com"]
    assert pool_host_candidates("  ") == []


def test_pool_answers_is_false_for_a_bad_port():
    assert not pool_answers("xmr.pw", "not a port")
    assert not pool_answers("xmr.pw", "")


def test_pool_scheme_is_split_from_the_host():
    assert split_pool_scheme("stratum+ssl://na.rplant.xyz") == (
        "stratum+ssl://", "na.rplant.xyz")
    assert split_pool_scheme(" na.rplant.xyz ") == ("", "na.rplant.xyz")


def test_resolve_pool_host_keeps_a_tls_scheme(monkeypatch):
    def fake(host, port, timeout=4.0):
        return host == "na.rplant.xyz"

    monkeypatch.setattr("nebula.mining.pool_answers", fake)
    assert resolve_pool_host("stratum+ssl://na.rplant.xyz", "17082") == (
        "stratum+ssl://na.rplant.xyz")


def test_srbminer_uses_a_tls_pool_address():
    plan = _plan(miner="srbminer", algorithm="GhostRider", ticker="BBC",
                 coin_name="Babacoin", wallet="B" + "a" * 33,
                 pool_host="stratum+ssl://na.rplant.xyz", pool_port="17082")
    assert "stratum+ssl://na.rplant.xyz:17082" in plan.command()
    assert plan.problems() == []


def test_cpuminer_keeps_one_tcp_scheme():
    plan = _plan(miner="cpuminer-opt", algorithm="Yescrypt",
                 pool_host="stratum+tcp://eu.rplant.xyz", pool_port="7082")
    assert "stratum+tcp://eu.rplant.xyz:7082" in plan.command()
    assert "stratum+tcp://stratum+tcp://" not in plan.command()
    assert plan.problems() == []


def test_resolve_pool_host_returns_the_name_that_answers(monkeypatch):
    tried = []

    def fake(host, port, timeout=4.0):
        tried.append((host, port))
        return host == "pool.xmr.pw"

    monkeypatch.setattr("nebula.mining.pool_answers", fake)
    assert resolve_pool_host("xmr.pw", "4242") == "pool.xmr.pw"
    assert tried[0] == ("xmr.pw", "4242")
    assert resolve_pool_host("nowhere.example", "1") == ""


# -------------------------------------------------------------------- plans

def _plan(**changes) -> MiningPlan:
    values = dict(
        coin_name="Monero", ticker="XMR", algorithm="RandomX",
        pool_host="pool.example", pool_port="3333", wallet=VALID_XMR,
        worker="nebula", threads=4, miner="xmrig",
        miner_path=os.path.abspath(__file__),
    )
    values.update(changes)
    return MiningPlan(**values)


def test_xmrig_command_is_built_without_a_shell():
    plan = _plan()
    command = plan.command()
    assert command[0] == plan.miner_path
    assert "-o" in command and "pool.example:3333" in command
    assert "rx/0" in command
    assert "-t" in command and "4" in command
    assert plan.problems() == []


def test_cpuminer_uses_stratum_prefix():
    plan = _plan(miner="cpuminer-opt", algorithm="Yescrypt")
    command = plan.command()
    assert "stratum+tcp://pool.example:3333" in command
    assert "yescrypt" in command


def test_srbminer_mines_ghostrider():
    plan = _plan(miner="srbminer", algorithm="GhostRider", ticker="BBC",
                 coin_name="BaboCoin", wallet="B" + "a" * 33)
    command = plan.command()
    assert "--algorithm" in command and "ghostrider" in command
    assert "--pool" in command and "pool.example:3333" in command
    assert "--cpu-threads" in command and "4" in command
    assert plan.problems() == []


def test_xmrig_cannot_mine_ghostrider():
    plan = _plan(miner="xmrig", algorithm="GhostRider")
    assert any("does not support" in problem for problem in plan.problems())


def test_manual_coin_is_added_and_shown_in_the_plan(db):
    coin_id = db.add_manual_coin("Babacoin", "bbc", "ghostrider",
                                 "https://babacoin.network/")
    assert coin_id > 0
    coin = db.get_coin(coin_id)
    assert coin["ticker"] == "BBC"
    assert coin["algorithm"] == "GhostRider"
    assert coin["source"] == "manual"
    assert coin["classification"] == "potentially_cpu_mineable"
    assert any(row["id"] == coin_id for row in db.get_mineable_coins(500))
    # The same name and ticker again is refused.
    assert db.add_manual_coin("Babacoin", "BBC", "ghostrider") == 0
    # A different name with the same ticker is a different coin.
    assert db.add_manual_coin("Other Coin", "BBC", "ghostrider") > 0


def test_directory_coins_are_added_once(db):
    db.replace_coin_networks([
        {"symbol": "BBC", "name": "Babacoin", "name_key": "babacoin",
         "algorithm": "GhostRider", "hashrate": None, "unit": ""},
        {"symbol": "XMR", "name": "Monero", "name_key": "monero",
         "algorithm": "RandomX", "hashrate": None, "unit": ""},
    ])
    db.replace_pools([{
        "id": "1", "name": "pool.example", "domain": "pool.example",
        "coins": ["BBC", "XMR"],
        "coin_refs": [{"symbol": "BBC", "name": "Babacoin"},
                      {"symbol": "XMR", "name": "Monero"}],
        "fee": 0.5,
    }])
    assert db.import_directory_coins() == 2
    assert db.import_directory_coins() == 0
    coins = {coin["ticker"]: coin for coin in db.get_all_coins()}
    assert coins["BBC"]["algorithm"] == "GhostRider"
    assert coins["BBC"]["source"] == "mining-scan"
    assert coins["BBC"]["classification"] == "potentially_cpu_mineable"
    assert any(coin["ticker"] == "BBC" for coin in db.get_mineable_coins(100))


def test_curated_babacoin_is_added_once(db):
    assert db.ensure_curated_coins() >= 1
    assert db.ensure_curated_coins() == 0
    coins = [coin for coin in db.get_mineable_coins(500)
             if coin["ticker"] == "BBC" and coin["name"] == "Babacoin"]
    assert len(coins) == 1
    assert coins[0]["algorithm"] == "GhostRider"
    assert coins[0]["classification"] == "potentially_cpu_mineable"


def test_plan_reports_every_problem():
    plan = _plan(algorithm="Ethash", pool_port="", wallet="", miner_path="",
                 threads=0)
    problems = "\n".join(plan.problems())
    assert "does not support" in problems
    assert "pool port" in problems
    assert "wallet" in problems.lower()
    assert "miner program" in problems
    assert "Threads" in problems


def test_missing_miner_file_is_a_problem():
    plan = _plan(miner_path="C:/does/not/exist/xmrig.exe")
    assert any("not found" in problem for problem in plan.problems())


def test_extra_arguments_are_added_to_the_command():
    plan = _plan(extra_arguments="--tls --rig-id home")
    command = plan.command()
    assert command[-3:] == ["--tls", "--rig-id", "home"]
    assert plan.problems() == []


def test_custom_arguments_replace_the_plan():
    custom = ["-o", "other.pool:4444", "-u", VALID_XMR, "-p", "x"]
    plan = _plan(custom_arguments=custom)
    assert plan.command() == [plan.miner_path] + custom
    assert "pool.example:3333" not in plan.command()


def test_edited_command_can_use_a_miner_outside_the_list():
    plan = _plan(miner="xmrig", algorithm="GhostRider",
                 custom_arguments=["-a", "gr", "-o", "pool.example:3333"])
    assert plan.problems() == []


def test_bad_quote_in_extra_arguments_is_a_problem():
    plan = _plan(extra_arguments="--tls='")
    assert any("quote" in problem for problem in plan.problems())


def test_edited_command_shows_the_full_wallet_only_for_editing():
    plan = _plan(custom_arguments=["-u", VALID_XMR + ".rig"])
    assert VALID_XMR in plan.argument_text()
    shown = plan.command_text()
    assert VALID_XMR not in shown
    assert "..." in shown


def test_wallet_is_shortened_in_the_shown_command():
    plan = _plan()
    text = plan.command_text()
    assert VALID_XMR not in text
    assert "..." in text


def test_runner_refuses_a_bad_plan():
    runner = MiningRunner()
    with pytest.raises(ValueError):
        runner.start(_plan(miner_path=""))
    assert runner.stop() == "stopped"


# ------------------------------------------------------------ profitability

def test_profit_estimate_math():
    inputs = ProfitInputs(
        hashrate_hs=1000.0, network_hashrate_hs=1_000_000.0,
        block_reward=2.0, block_time_seconds=120.0, price_usd=10.0,
        pool_fee_percent=1.0, power_watts=65.0, power_cost_per_kwh=0.15)
    result = estimate(inputs)
    assert result["errors"] == []
    assert result["blocks_per_day"] == pytest.approx(720.0)
    assert result["coins_per_day"] == pytest.approx(1.4256)
    assert result["revenue_usd_day"] == pytest.approx(14.256)
    assert result["power_usd_day"] == pytest.approx(0.234)
    assert result["profit_usd_day"] == pytest.approx(14.022)


def test_profit_estimate_reports_missing_inputs():
    result = estimate(ProfitInputs())
    assert result["errors"]
    assert "hash rate" in " ".join(result["errors"])


def test_unit_multiplier():
    assert unit_multiplier("GH/s") == 1e9
    assert unit_multiplier("EH/s") == 1e18
    assert unit_multiplier("not a unit") == 1.0


# -------------------------------------------------------------- networks

def test_coin_directory_and_network_lookup(db):
    payload = {"data": [
        {"symbol": "XMR", "coin_name": "Monero", "algorithm": "RandomX",
         "network": {"hashrate": 6.17, "hashrate_unit": "GH/s"}},
        {"symbol": "PRL", "coin_name": "Pearl", "algorithm": "PearlHash",
         "network": {"hashrate": 99.8, "hashrate_unit": "EH/s"}},
        {"symbol": "", "coin_name": "No Symbol"},
    ]}
    rows = parse_coin_directory(payload)
    assert len(rows) == 2
    assert db.replace_coin_networks(rows) == 2
    network = db.get_coin_network("XMR", "Monero")
    assert network["unit"] == "GH/s"
    assert db.get_coin_network("XMR", "Not Monero") is None
    assert db.get_coin_network("XMR") is None


# ---------------------------------------------------------- wallets/rewards

def test_wallet_and_reward_storage(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", source="test"))
    wallet_id = db.add_wallet(coin_id, VALID_XMR, "main")
    assert wallet_id > 0
    assert db.add_wallet(coin_id, "") == 0
    again = db.add_wallet(coin_id, VALID_XMR, "renamed")
    assert again == wallet_id
    wallets = db.get_wallets(coin_id)
    assert len(wallets) == 1
    assert wallets[0]["label"] == "renamed"

    db.add_reward(wallet_id, coin_id, 0.5, "first payout")
    db.add_reward(wallet_id, coin_id, 0.25, "second")
    assert db.get_reward_total(wallet_id) == pytest.approx(0.75)
    assert len(db.get_rewards(wallet_id)) == 2
    db.delete_wallet(wallet_id)
    assert db.get_wallets(coin_id) == []


def test_mining_session_lifecycle(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", source="test"))
    session_id = db.add_mining_session(
        coin_id, 0, "pool.example", "xmrig", 4)
    assert session_id > 0
    running = db.get_mining_sessions(1)[0]
    assert running["status"] == "running"
    db.finish_mining_session(session_id, "stopped")
    done = db.get_mining_sessions(1)[0]
    assert done["status"] == "stopped"
    assert done["ended_at"]


def test_scan_history(db):
    db.add_scan_run("manual", {"coins_new": 3, "coins_merged": 7,
                               "failed_sources": 0})
    db.add_scan_run("scheduled", {"coins_new": 0, "coins_merged": 10,
                                  "failed_sources": 1, "cancelled": False})
    runs = db.get_scan_runs(5)
    assert len(runs) == 2
    assert runs[0]["trigger"] == "scheduled"
    assert runs[1]["coins_new"] == 3
