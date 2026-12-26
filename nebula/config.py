"""Configuration for Project Nebula - Android version.

All tunable constants live here so other modules do not hard-code values.
Adapted for Android: uses external storage for database and logs,
smaller UI dimensions, and mobile-friendly defaults.
"""

from __future__ import annotations

import os
import sys

APP_NAME = "Project Nebula"
APP_VERSION = "1.3.0"

# Android external storage paths
# The app keeps its files in its own sandbox folder.
ANDROID_BASE_DIR = os.environ.get("ANDROID_DATA", os.path.expanduser("~"))
DATA_DIR = os.path.join(ANDROID_BASE_DIR, ".nebula_android")
DATABASE_PATH = os.path.join(DATA_DIR, "nebula.db")
LOG_PATH = os.path.join(DATA_DIR, "nebula.log")
MINERS_DIR = os.path.join(DATA_DIR, "miners")

# Timeout for a single discovery source, in seconds.
SOURCE_TIMEOUT = 30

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
# The list follows the algorithms that Android CPU miners can run.
CPU_FRIENDLY_ALGORITHMS = {
    "randomx",
    "yescrypt",
    "yespower",
    "cryptonight",
    "argon2",
    "lyra2z",
    "neoscrypt",
    # SRBMiner-Multi mines GhostRider on the CPU. Babacoin (BBC) and
    # Raptoreum (RTM) use it.
    "ghostrider",
    # Families that a CPU miner can run, but that no built-in miner
    # command maps yet. The plan says so instead of hiding the coin.
    "verushash",
    "balloon",
    "scryptn2",
    "minotaurx",
    "x21s",
}

# Known proof-of-work algorithms that do not imply CPU friendliness.
POW_ALGORITHMS = {
    "sha256",
    "scrypt",
    "ethash",
    "kawpow",
    "equihash",
    "x11",
    "x16r",
}

# Coins that the free catalogue sources often miss.
CURATED_COINS = (
    {
        "name": "Monero",
        "ticker": "XMR",
        "algorithm": "RandomX",
        "consensus": "Proof-of-Work",
        "website": "https://www.getmonero.org/",
        "github_repo": "https://github.com/monero-project/monero",
        "blockchain_explorer": "https://xmrchain.net/",
        "description": ("Monero is a private proof-of-work chain that mines "
                        "with RandomX. It is the reference CPU-mined coin."),
        "source": "curated",
    },
    {
        "name": "Babacoin",
        "ticker": "BBC",
        "algorithm": "GhostRider",
        "consensus": "Proof-of-Work",
        "website": "https://babacoin.network/",
        "github_repo": "https://github.com/babacoinbbc/babacoin",
        "blockchain_explorer": "https://explorer.babacoin.network/",
        "description": ("Babacoin is a GhostRider proof-of-work chain and a fork "
                        "of the Raptoreum codebase. It can be mined on a CPU."),
        "source": "curated",
    },
    {
        "name": "Zephyr Protocol",
        "ticker": "ZEPH",
        "algorithm": "RandomX",
        "consensus": "Proof-of-Work",
        "website": "https://zephyrprotocol.com/",
        "description": ("Zephyr Protocol is a private proof-of-work chain that "
                        "mines with unmodified RandomX."),
        "source": "curated",
    },
    {
        "name": "BitcoinSubsidium",
        "ticker": "XBTX",
        "algorithm": "ScryptN2",
        "consensus": "Proof-of-Work",
        "description": ("BitcoinSubsidium is a ScryptN2 proof-of-work chain."),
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

# User interface settings - adapted for mobile.
UI = {
    "window_width": 800,
    "window_height": 600,
    "theme": "dark",  # Default theme for mobile
}