"""Tests for Phase 2 to 5: details, verification, CPU fit and pools."""

import asyncio

import httpx
import pytest

from nebula.cpu import CpuProfile, assess_coin, detect_cpu
from nebula.database import NebulaDatabase
from nebula.enrichment import (parse_coingecko_detail, parse_paprika_detail)
from nebula.models import Cryptocurrency
from nebula.pools import parse_pools
from nebula.verification import (CONFIRMED, CONFLICT, UNVERIFIED, check_algorithm,
                                 check_consensus, check_link)


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "intel.db"))
    yield database
    database.close()


# ------------------------------------------------------------------ details

def test_coingecko_detail_parsing():
    payload = {
        "name": "Monero",
        "hashing_algorithm": "RandomX",
        "genesis_date": "2014-04-18",
        "categories": ["Privacy Coins", "Proof of Work (PoW)"],
        "description": {"en": "Private digital cash.\r\nFast and cheap."},
        "links": {
            "homepage": ["https://www.getmonero.org/", ""],
            "blockchain_site": ["https://xmrchain.net/"],
            "repos_url": {"github": ["https://github.com/monero-project/monero"]},
        },
    }
    parsed = parse_coingecko_detail(payload)
    assert parsed["algorithm"] == "RandomX"
    assert parsed["homepage"] == "https://www.getmonero.org/"
    assert parsed["github"] == "https://github.com/monero-project/monero"
    assert parsed["explorer"] == "https://xmrchain.net/"
    assert parsed["genesis_date"] == "2014-04-18"
    assert "Privacy Coins" in parsed["categories"]
    assert "\r" not in parsed["description"]


def test_paprika_detail_parsing():
    payload = {
        "name": "Monero",
        "hash_algorithm": "CryptoNight",
        "proof_type": "PoW",
        "started_at": "2014-04-18T00:00:00Z",
        "description": "Privacy coin.",
        "tags": [{"name": "Privacy"}, {"name": "Mining"}],
        "links": [
            {"type": "website", "url": "https://www.getmonero.org/"},
            {"type": "github", "url": "https://github.com/monero-project/monero"},
            {"type": "explorer", "url": "https://xmrchain.net/"},
        ],
    }
    parsed = parse_paprika_detail(payload)
    assert parsed["algorithm"] == "CryptoNight"
    assert parsed["consensus"] == "PoW"
    assert parsed["genesis_date"] == "2014-04-18"
    assert parsed["homepage"].endswith("getmonero.org/")
    assert parsed["explorer"] == "https://xmrchain.net/"
    assert "Privacy" in parsed["categories"]


def test_detail_parsers_reject_bad_payloads():
    with pytest.raises(ValueError):
        parse_coingecko_detail([])
    with pytest.raises(ValueError):
        parse_paprika_detail("no")


# ------------------------------------------------------------- verification

def test_algorithm_check_confirms_when_sources_agree():
    coin = {"algorithm": "RandomX"}
    details = [{"source": "coingecko", "algorithm": "RandomX"},
               {"source": "coinpaprika", "algorithm": "random-x"}]
    result = check_algorithm(coin, details)
    assert result["status"] == CONFIRMED
    assert result["confidence"] >= 80


def test_algorithm_check_flags_conflict():
    coin = {"algorithm": "RandomX"}
    details = [{"source": "coinpaprika", "algorithm": "CryptoNight"}]
    result = check_algorithm(coin, details)
    assert result["status"] == CONFLICT
    assert "disagree" in result["evidence"].lower()


def test_missing_value_is_unverified():
    assert check_consensus({}, [])["status"] == UNVERIFIED


def test_link_check_reads_http_status():
    def handler(request):
        return httpx.Response(200, text="ok")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(check_link(client, "website", "https://example.com"))
    assert result["status"] == CONFIRMED
    assert result["confidence"] >= 80


def test_link_check_reports_dead_link():
    def handler(request):
        return httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = asyncio.run(check_link(client, "website", "https://example.com"))
    assert result["status"] == "unreachable"


# --------------------------------------------------------------------- cpu

def test_cpu_assess_compatible_randomx():
    profile = CpuProfile(name="Test", physical_cores=8, logical_cores=16,
                         memory_gb=32.0, architecture="AMD64")
    result = assess_coin(profile, {"algorithm": "RandomX"})
    assert result["verdict"] == "compatible"
    assert result["score"] > 50
    assert "16 threads" in result["reasons"]


def test_cpu_assess_gpu_algorithms_are_not_cpu_friendly():
    profile = CpuProfile(name="Test", logical_cores=16, memory_gb=32.0)
    result = assess_coin(profile, {"algorithm": "Ethash"})
    assert result["verdict"] == "not_cpu_friendly"
    assert result["score"] == 0


def test_cpu_assess_unknown_algorithm():
    profile = CpuProfile(name="Test", logical_cores=8, memory_gb=16.0)
    assert assess_coin(profile, {"algorithm": ""})["verdict"] == "unknown"


def test_detect_cpu_returns_real_values():
    profile = detect_cpu()
    assert profile.logical_cores >= 1
    assert profile.memory_gb >= 0


# ------------------------------------------------------------------- pools

def test_pool_parsing_and_lookup(db):
    payload = {"data": [
        {"id": "p1", "name": "Pool One", "domain": "pool.example",
         "fee": 0.9, "miners": 120, "coins": ["XMR", "BTC"],
         "coin_refs": [{"symbol": "XMR", "name": "Monero"},
                       {"symbol": "BTC", "name": "Bitcoin"}],
         "payout_schemes": ["PPLNS"], "confidence": 80},
        {"id": "p2", "name": "Pool Two", "domain": "two.example",
         "avg_fee": 1.5, "miners": 4, "coins": ["XMR"],
         "coin_refs": [{"symbol": "XMR", "name": "Monero"}],
         "confidence": 40},
        {"id": "bad", "domain": "", "coins": ["XMR"]},
    ]}
    pools = parse_pools(payload)
    assert len(pools) == 2
    assert db.replace_pools(pools) == 2
    rows = db.get_pools_for_ticker("xmr", "Monero")
    assert [row["name"] for row in rows] == ["Pool One", "Pool Two"]
    assert db.get_pools_for_ticker("NOPE", "Monero") == []
    assert db.count_pools() == 2


def test_shared_ticker_alone_does_not_match_a_pool(db):
    payload = {"data": [
        {"id": "p1", "name": "Pool One", "domain": "one.example",
         "coins": ["XMR"],
         "coin_refs": [{"symbol": "XMR", "name": "Monero"}]},
        {"id": "p2", "name": "Pool Two", "domain": "two.example",
         "coins": ["XMR"],
         "coin_refs": [{"symbol": "XMR", "name": "MimbleWimble XMR"}]},
        {"id": "p3", "name": "Pool Three", "domain": "three.example",
         "coins": ["XMR"], "coin_refs": []},
    ]}
    db.replace_pools(parse_pools(payload))

    # A ticker without a name is never enough.
    assert db.get_pools_for_ticker("XMR") == []
    # Only the pool that names the same coin is attached.
    assert [row["name"] for row in db.get_pools_for_ticker("XMR", "Monero")] == [
        "Pool One"]
    assert db.get_pools_for_ticker("XMR", "Not Monero") == []
    # A pool with no named reference stays unattached.
    assert all(row["name"] != "Pool Three"
               for row in db.get_pools_for_ticker("XMR", "Monero"))


def test_pool_parse_rejects_bad_payload():
    with pytest.raises(ValueError):
        parse_pools({"data": "nope"})


# --------------------------------------------------------------- database

def test_details_fill_empty_coin_fields(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", source="coingecko"))
    db.save_details(coin_id, "coingecko", {
        "name": "Monero", "algorithm": "RandomX", "consensus": "",
        "description": "Private cash.", "homepage": "https://getmonero.org",
        "github": "https://github.com/monero-project/monero",
        "explorer": "", "genesis_date": "2014-04-18", "categories": "Privacy",
    })
    changed = db.apply_details_to_coin(coin_id, db.get_details(coin_id))
    assert "website" in changed
    assert "algorithm" in changed
    coin = db.get_coin(coin_id)
    assert coin["algorithm"] == "RandomX"
    assert coin["classification"] == "potentially_cpu_mineable"
    assert coin["website"] == "https://getmonero.org"
    assert db.count_details() == 1


def test_external_id_roundtrip_and_enrichment_queue(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", source="coingecko"))
    db.set_external_id(coin_id, "coingecko", "monero")
    assert db.get_external_ids(coin_id) == {"coingecko": "monero"}
    queue = db.coins_to_enrich(10)
    assert [coin["id"] for coin in queue] == [coin_id]
    db.save_details(coin_id, "coingecko", {"name": "Monero"})
    assert db.coins_to_enrich(10, only_unknown=True) == []


def test_verifications_are_replaced_and_counted(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", source="coingecko"))
    db.replace_verifications(coin_id, [
        {"field": "algorithm", "value": "RandomX", "status": "confirmed",
         "confidence": 90, "source": "both", "evidence": "agree"},
    ])
    assert len(db.get_verifications(coin_id)) == 1
    assert db.count_verified_coins() == 1
    db.replace_verifications(coin_id, [
        {"field": "algorithm", "value": "", "status": "unverified",
         "confidence": 0, "source": "", "evidence": "none"},
    ])
    assert len(db.get_verifications(coin_id)) == 1
    assert db.count_verified_coins() == 0


def test_cpu_assessment_roundtrip(db):
    coin_id = db.insert_coin(Cryptocurrency(
        name="Monero", ticker="XMR", algorithm="RandomX", source="test"))
    db.save_cpu_assessment(coin_id, "compatible", 70, "Fits.", "{}")
    db.save_cpu_assessment(coin_id, "limited", 40, "Low memory.", "{}")
    result = db.get_cpu_assessment(coin_id)
    assert result["verdict"] == "limited"
    assert db.count_cpu_assessments() == 1
