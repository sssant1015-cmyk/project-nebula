"""Configuration for Project Nebula.

All tunable constants live here so other modules do not hard-code values.
"""

from __future__ import annotations

import os
import sys

APP_NAME = "Project Nebula"
APP_VERSION = "1.0.0"


def application_dir() -> str:
    """Return the folder that holds the database, log and miner files.

    A packaged program keeps its files next to Nebula.exe, so the whole
    folder can be moved or copied. A run from source keeps the current
    working folder, as before.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.getcwd())


DATA_DIR = application_dir()
DATABASE_PATH = os.path.join(DATA_DIR, "nebula.db")
LOG_PATH = os.path.join(DATA_DIR, "nebula.log")
MINERS_DIR = os.path.join(DATA_DIR, "miners")

# Timeout for a single discovery source, in seconds.
SOURCE_TIMEOUT = 45

# Discovery sources.
# Free sources are enabled by default. Keyed sources are implemented but stay
# disabled until the user sets the environment variable that holds the key.
SOURCE_DEFINITIONS = {
    "cryptocompare": {
        "label": "CryptoCompare",
        "base_url": "https://min-api.cryptocompare.com",
        "enabled_by_default": False,
        "requires_key": True,
        "env_key": "CRYPTOCOMPARE_API_KEY",
    },
    "coingecko": {
        "label": "CoinGecko",
        "base_url": "https://api.coingecko.com/api/v3",
        "enabled_by_default": True,
        "requires_key": False,
        "env_key": "",
    },
    "coinpaprika": {
        "label": "CoinPaprika",
        "base_url": "https://api.coinpaprika.com/v1",
        "enabled_by_default": True,
        "requires_key": False,
        "env_key": "",
    },
    "github": {
        "label": "GitHub",
        "base_url": "https://api.github.com",
        "enabled_by_default": True,
        "requires_key": False,
        "env_key": "GITHUB_TOKEN",
    },
    "coinmarketcap": {
        "label": "CoinMarketCap",
        "base_url": "https://pro-api.coinmarketcap.com",
        "enabled_by_default": False,
        "requires_key": True,
        "env_key": "CMC_API_KEY",
    },
    "coinlib": {
        "label": "CoinLib",
        "base_url": "https://coinlib.io/api/v1",
        "enabled_by_default": False,
        "requires_key": True,
        "env_key": "COINLIB_API_KEY",
    },
}

# Algorithms with a practical CPU-mining implementation.
# Scrypt and SHA-256 are deliberately absent: they are proof-of-work, but they
# are not CPU-friendly by default.
CPU_FRIENDLY_ALGORITHMS = {
    "randomx",
    "verushash",
    "ghostrider",
    "yescrypt",
    "cryptonight",
    "cryptonight-light",
    "cryptonight-heavy",
    "cryptonight-r",
    "cn-lite",
    "cn-heavy",
    "argon2",
    "balloon",
}

# Known proof-of-work algorithms that do not imply CPU friendliness.
POW_ALGORITHMS = {
    "sha256",
    "scrypt",
    "ethash",
    "etchash",
    "kawpow",
    "equihash",
    "x11",
    "x16r",
    "x16rv2",
    "x17",
    "lyra2rev2",
    "lyra2z",
    "lyra2re",
    "neoscrypt",
    "blake2s",
    "blake2b",
    "groestl",
    "quark",
    "hodl",
    "tribus",
    "skunk",
    "phi1612",
    "phi2",
    "cuckoo",
    "cuckatoo",
    "heavyhash",
}

# Coins that the free catalogue sources often miss. The app adds them at
# start-up so the Mining tab can offer them. Public chain facts only.
CURATED_COINS = (
    {
        "name": "Babacoin",
        "ticker": "BBC",
        "algorithm": "GhostRider",
        "consensus": "Proof-of-Work",
        "website": "https://babacoin.network/",
        "github_repo": "https://github.com/babacoinbbc/babacoin",
        "blockchain_explorer": "https://explorer.babacoin.network/",
        "description": (
            "Babacoin is a GhostRider proof-of-work chain and a fork of the "
            "Raptoreum codebase. It can be mined on a CPU."),
        "source": "curated",
    },
)

# Preliminary classification labels.
CLASSIFICATION_LABELS = {
    "discovered": "Discovered",
    "potential_pow": "Potential Proof-of-Work",
    "potentially_cpu_mineable": "Potentially CPU-mineable",
    "requires_verification": "Requires verification",
    "unknown": "Unknown",
}

# Higher rank wins when two sources report the same project.
CLASSIFICATION_RANK = {
    "unknown": 0,
    "discovered": 1,
    "requires_verification": 2,
    "potential_pow": 3,
    "potentially_cpu_mineable": 4,
}

# Scan intervals. "manual" means no automatic scan.
SCAN_INTERVALS = {
    "manual": "Manual only",
    "1h": "Every 1 hour",
    "6h": "Every 6 hours",
    "24h": "Every 24 hours",
}

# Milliseconds for each non-manual scan interval.
SCAN_INTERVAL_MS = {
    "1h": 60 * 60 * 1000,
    "6h": 6 * 60 * 60 * 1000,
    "24h": 24 * 60 * 60 * 1000,
}

# User interface settings.
UI = {
    "window_width": 1280,
    "window_height": 820,
}
