"""Tests for the individual discovery sources.

Network calls are not made: each source exposes a pure ``parse`` method.
"""

import pytest

from nebula.data_sources import (CoinGeckoSource, CoinPaprikaSource,
                                 CryptoCompareSource, GitHubSource,
                                 build_default_sources, normalize_record)


# ------------------------------------------------------------- CryptoCompare

def test_cryptocompare_parse_pow_coins():
    payload = {
        "Data": {
            "XMR": {"CoinName": "Monero", "Symbol": "XMR",
                    "Algorithm": "RandomX", "ProofType": "PoW"},
            "BTC": {"CoinName": "Bitcoin", "Symbol": "BTC",
                    "Algorithm": "SHA256", "ProofType": "PoW"},
            "ADA": {"CoinName": "Cardano", "Symbol": "ADA",
                    "Algorithm": "", "ProofType": "PoS"},
        }
    }
    records = CryptoCompareSource().parse(payload)
    names = {record["name"] for record in records}
    assert names == {"Monero", "Bitcoin"}
    assert all(record["ticker"] for record in records)


def test_cryptocompare_invalid_payload():
    with pytest.raises(ValueError):
        CryptoCompareSource().parse([])
    with pytest.raises(ValueError):
        CryptoCompareSource().parse({"Data": "not a dict"})


# ------------------------------------------------------------------ CoinGecko

def test_coingecko_parse_list():
    payload = [
        {"id": "monero", "name": "Monero", "symbol": "xmr"},
        {"id": "bitcoin", "name": "Bitcoin", "symbol": "btc"},
        {"id": "bad", "name": "", "symbol": "bad"},
    ]
    records = CoinGeckoSource().parse(payload)
    assert [record["ticker"] for record in records] == ["XMR", "BTC"]


def test_coingecko_invalid_payload():
    with pytest.raises(ValueError):
        CoinGeckoSource().parse({"unexpected": True})


# ---------------------------------------------------------------- CoinPaprika

def test_coinpaprika_parse_list():
    payload = [
        {"id": "monero", "name": "Monero", "symbol": "XMR", "is_active": True},
        {"id": "bitcoin", "name": "Bitcoin", "symbol": "BTC", "is_active": True},
        {"id": "bad", "name": "", "symbol": "BAD"},
        {"id": "dead", "name": "DeadCoin", "symbol": "DEAD", "is_active": False},
    ]
    records = CoinPaprikaSource().parse(payload)
    assert [record["ticker"] for record in records] == ["XMR", "BTC"]


def test_coinpaprika_invalid_payload():
    with pytest.raises(ValueError):
        CoinPaprikaSource().parse({"unexpected": True})


# --------------------------------------------------------------------- GitHub

def test_github_parse_mining_repo():
    payload = {
        "items": [
            {
                "name": "xmrig",
                "description": "RandomX, KawPow, CryptoNight miner",
                "homepage": "https://xmrig.com",
                "html_url": "https://github.com/xmrig/xmrig",
                "topics": ["mining", "randomx"],
            },
            {
                "name": "react-dashboard",
                "description": "A dashboard for a web app",
                "homepage": "",
                "html_url": "https://github.com/example/react",
                "topics": ["react"],
            },
        ]
    }
    records = GitHubSource().parse(payload)
    assert len(records) == 1
    assert records[0]["github_repo"] == "https://github.com/xmrig/xmrig"
    assert records[0]["algorithm"] == "RandomX"
    assert records[0]["ticker"] == ""


def test_github_invalid_payload():
    with pytest.raises(ValueError):
        GitHubSource().parse([])
    with pytest.raises(ValueError):
        GitHubSource().parse({"items": "nope"})


# ----------------------------------------------------------- record validation

def test_normalize_record_rejects_missing_name():
    assert normalize_record({"ticker": "ABC"}) is None
    assert normalize_record("not a dict") is None
    assert normalize_record({"name": "N/A"}) is None


def test_normalize_record_rejects_bad_urls():
    record = normalize_record({
        "name": "SafeCoin",
        "ticker": "safe",
        "website": "javascript:alert(1)",
        "github_repo": "https://github.com/safe/coin",
    })
    assert record is not None
    assert record["website"] == ""
    assert record["github_repo"] == "https://github.com/safe/coin"
    assert record["ticker"] == "SAFE"


def test_normalize_record_limits_text():
    record = normalize_record({"name": "A" * 500, "ticker": "B" * 100})
    assert len(record["name"]) <= 120
    assert len(record["ticker"]) <= 20


def test_default_sources_are_instances():
    sources = build_default_sources()
    assert len(sources) == 6
    names = {source.name for source in sources}
    assert {"coingecko", "coinpaprika", "github"} <= names
    enabled = {source.name for source in sources if source.enabled}
    assert enabled == {"coingecko", "coinpaprika", "github"}
