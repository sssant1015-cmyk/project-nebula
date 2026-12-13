"""Tests for algorithm names and preliminary classification."""

import pytest

from nebula.classification import (classify_coin, detect_algorithm,
                                   display_algorithm, normalize_algorithm,
                                   normalize_consensus)


@pytest.mark.parametrize("raw,expected", [
    ("RandomX", "RandomX"),
    ("randomx", "RandomX"),
    ("SHA-256", "SHA-256"),
    ("sha256", "SHA-256"),
    ("CryptoNight", "CryptoNight"),
    ("cryptonight-light", "CryptoNight-Light"),
    ("", ""),
    (None, ""),
])
def test_display_algorithm(raw, expected):
    assert display_algorithm(raw) == expected


def test_normalize_algorithm_aliases():
    assert normalize_algorithm("SHA-256") == "sha256"
    assert normalize_algorithm("Random X") == "randomx"


def test_normalize_consensus():
    assert normalize_consensus("PoW") == "Proof-of-Work"
    assert normalize_consensus("proof of stake") == "Proof-of-Stake"
    assert normalize_consensus("PoW/PoS") == "PoW/PoS"
    assert normalize_consensus("") == ""


@pytest.mark.parametrize("algorithm,expected", [
    ("RandomX", "potentially_cpu_mineable"),
    ("VerusHash", "potentially_cpu_mineable"),
    ("GhostRider", "potentially_cpu_mineable"),
    ("Yescrypt", "potentially_cpu_mineable"),
    ("CryptoNight", "potentially_cpu_mineable"),
    ("SHA-256", "potential_pow"),
    ("Scrypt", "potential_pow"),
    ("Ethash", "potential_pow"),
    ("MysteryAlgo", "requires_verification"),
    ("", "discovered"),
])
def test_classify_by_algorithm(algorithm, expected):
    assert classify_coin(algorithm) == expected


def test_classify_by_consensus():
    assert classify_coin("", "PoW") == "potential_pow"
    assert classify_coin("", "proof of stake") == "discovered"


def test_scrypt_is_pow_but_not_cpu_friendly():
    """Do not assume every proof-of-work algorithm is CPU-friendly."""
    assert classify_coin("Scrypt") == "potential_pow"


def test_classify_from_description():
    assert classify_coin("", "", "A RandomX miner for Monero") == \
        "potentially_cpu_mineable"
    assert classify_coin("", "", "A wallet") == "discovered"


def test_detect_algorithm_does_not_invent():
    assert detect_algorithm("RandomX miner") == "RandomX"
    assert detect_algorithm("a simple wallet") == ""
