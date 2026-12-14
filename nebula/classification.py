"""Algorithm name normalisation and preliminary coin classification.

Classification is deliberately conservative. It never claims that a coin is
verified or mineable; it only records the strength of the available evidence.
"""

from __future__ import annotations

import re
from typing import Optional

from .config import CPU_FRIENDLY_ALGORITHMS, POW_ALGORITHMS

# Normalised spelling used inside the database.
_ALIASES = {
    "sha-256": "sha256",
    "sha 256": "sha256",
    "sha-2": "sha256",
    "random-x": "randomx",
    "random x": "randomx",
    "cryptonight-lite": "cryptonight-light",
    "cryptonight-lite-v1": "cryptonight-light",
    "cn-lite": "cryptonight-light",
    "cn-heavy": "cryptonight-heavy",
    "cryptonight-r": "cryptonight-r",
    "cryptonightv7": "cryptonight",
    "cryptonightv8": "cryptonight",
    "cryptonight-v7": "cryptonight",
    "cryptonight-v8": "cryptonight",
    "cryptonightv2": "cryptonight",
    "cryptonight-xhv": "cryptonight",
    "yescript": "yescrypt",
    "equihash-144-5": "equihash",
    "equihash-125-4": "equihash",
    "eth-ash": "ethash",
    # Miner spellings that name the same family.
    "rx": "randomx",
    "rx-0": "randomx",
    "randomx-0": "randomx",
    "cn": "cryptonight",
    "gr": "ghostrider",
    # Zephyr Protocol mines with unmodified RandomX, so it is the same family.
    "zephyr": "randomx",
    "zephyr-protocol": "randomx",
    "scrypt-2": "scryptn2",
    "scrypt2": "scryptn2",
    "scrypt-n2": "scryptn2",
    "scryptn-2": "scryptn2",
    "scrypt-squared": "scryptn2",
    "yes-power": "yespower",
    "yespower-r16": "yespowerr16",
    "yescrypt-r16": "yescryptr16",
    "yescrypt-r32": "yescryptr32",
}

# Canonical display spelling for known algorithms.
DISPLAY_ALGORITHMS = {
    "randomx": "RandomX",
    "verushash": "VerusHash",
    "ghostrider": "GhostRider",
    "yescrypt": "Yescrypt",
    "cryptonight": "CryptoNight",
    "cryptonight-light": "CryptoNight-Light",
    "cryptonight-heavy": "CryptoNight-Heavy",
    "cryptonight-r": "CryptoNight-R",
    "sha256": "SHA-256",
    "scrypt": "Scrypt",
    "ethash": "Ethash",
    "etchash": "Etchash",
    "kawpow": "KawPow",
    "equihash": "Equihash",
    "x11": "X11",
    "x16r": "X16R",
    "x16rv2": "X16Rv2",
    "x17": "X17",
    "lyra2rev2": "Lyra2REv2",
    "lyra2z": "Lyra2z",
    "lyra2re": "Lyra2RE",
    "neoscrypt": "NeoScrypt",
    "blake2s": "Blake2s",
    "blake2b": "Blake2b",
    "groestl": "Groestl",
    "quark": "Quark",
    "hodl": "HoDL",
    "tribus": "Tribus",
    "skunk": "Skunk",
    "phi1612": "Phi1612",
    "phi2": "Phi2",
    "cuckoo": "Cuckoo",
    "cuckatoo": "Cuckatoo",
    "heavyhash": "HeavyHash",
    "argon2": "Argon2",
    "balloon": "Balloon",
    "yespower": "YesPower",
    "yespowerr16": "YesPowerR16",
    "yescryptr16": "YescryptR16",
    "yescryptr32": "YescryptR32",
    "minotaurx": "MinotaurX",
    "x21s": "X21S",
    "allium": "Allium",
    "scryptn2": "ScryptN2",
}

_POW_WORDS = ("pow", "proof of work", "proof-of-work", "mining", "mineable", "mine-able")
_POS_WORDS = ("pos", "proof of stake", "proof-of-stake", "staking")


def normalize_algorithm(value: Optional[str]) -> str:
    """Return a lower-case canonical algorithm name, or an empty string."""
    if not value:
        return ""
    text = re.sub(r"[^a-z0-9]+", "-", str(value).strip().lower()).strip("-")
    # A source sometimes names the family and not the algorithm, for example
    # "RandomX Variants". The family is the part that a miner needs.
    for suffix in ("-variants", "-variant", "-family", "-algorithms"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip("-")
            break
    text = _ALIASES.get(text, text)
    return text


def normalize_name_key(value: Optional[str]) -> str:
    """Return a comparison key for a coin name: letters and digits only.

    Tickers collide often, so a pool is matched to a coin only when the pool
    lists the same ticker and the same name.
    """
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def display_algorithm(value: Optional[str]) -> str:
    """Return the display form of an algorithm name."""
    key = normalize_algorithm(value)
    if not key:
        return ""
    return DISPLAY_ALGORITHMS.get(key, str(value).strip())


def normalize_consensus(value: Optional[str]) -> str:
    """Return a canonical consensus name, or an empty string."""
    if not value:
        return ""
    text = str(value).strip().lower()
    has_pow = any(word in text for word in _POW_WORDS)
    has_pos = any(word in text for word in _POS_WORDS)
    if has_pow and has_pos:
        return "PoW/PoS"
    if has_pow:
        return "Proof-of-Work"
    if has_pos:
        return "Proof-of-Stake"
    return str(value).strip()[:80]


def detect_algorithm(text: Optional[str]) -> str:
    """Find a known algorithm name inside free text.

    This is evidence collection, not invention: it only matches names that are
    already written in the text.
    """
    if not text:
        return ""
    lowered = str(text).lower()
    best: tuple[int, int, str] | None = None
    for key, label in DISPLAY_ALGORITHMS.items():
        position = lowered.find(key)
        if position < 0:
            continue
        # Prefer the earliest mention; on a tie prefer the longer name.
        if best is None or position < best[0] or (
                position == best[0] and len(key) > best[1]):
            best = (position, len(key), label)
    if "sha-256" in lowered:
        position = lowered.find("sha-256")
        if best is None or position < best[0]:
            best = (position, len("sha-256"), "SHA-256")
    return best[2] if best else ""


def classify_coin(algorithm: Optional[str] = None,
                  consensus: Optional[str] = None,
                  description: Optional[str] = None) -> str:
    """Return one of the preliminary classification keys.

    Order of evidence:
    * known CPU-friendly algorithm -> potentially_cpu_mineable
    * known proof-of-work algorithm or proof-of-work consensus -> potential_pow
    * known non-mining consensus (proof of stake) -> discovered
    * unrecognised algorithm -> requires_verification
    * nothing known -> discovered (we only know the coin exists)
    """
    alg = normalize_algorithm(algorithm)
    cons = normalize_consensus(consensus)
    if not alg and description:
        alg = normalize_algorithm(detect_algorithm(description))

    if alg in CPU_FRIENDLY_ALGORITHMS:
        return "potentially_cpu_mineable"
    if alg in POW_ALGORITHMS:
        return "potential_pow"
    if cons in ("Proof-of-Work", "PoW/PoS"):
        return "potential_pow"
    if alg:
        return "requires_verification"
    if cons in ("Proof-of-Stake",):
        return "discovered"
    return "discovered"


def is_cpu_friendly(algorithm: Optional[str]) -> bool:
    """Return True when the algorithm is known to be CPU-friendly."""
    return normalize_algorithm(algorithm) in CPU_FRIENDLY_ALGORITHMS


def is_known_pow(algorithm: Optional[str]) -> bool:
    """Return True when the algorithm is a known proof-of-work algorithm."""
    return normalize_algorithm(algorithm) in POW_ALGORITHMS
