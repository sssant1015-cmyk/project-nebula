"""Configuration for Project Nebula.

All tunable constants live here so other modules do not hard-code values.
"""

from __future__ import annotations

import os
import sys

APP_NAME = "Project Nebula"
APP_VERSION = "1.2.0"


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
# Scrypt, SHA-256 and the GPU algorithms are deliberately absent: they are
# proof-of-work, but they are not CPU-friendly by default.
#
# The list follows the algorithms that cpuminer-opt, XMRig and SRBMiner-Multi
# really run on a processor. It is the reason a coin reaches the Mining page.
CPU_FRIENDLY_ALGORITHMS = {
    "randomx",
    "verushash",
    "ghostrider",
    "yescrypt",
    "yespower",
    "yespowerr16",
    "yescryptr16",
    "yescryptr32",
    "cryptonight",
    "cryptonight-light",
    "cryptonight-heavy",
    "cryptonight-r",
    "argon2",
    "balloon",
    "lyra2z",
    "neoscrypt",
    "minotaurx",
    "x21s",
    "allium",
    "scryptn2",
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
#
# The sources publish the name and the ticker of most coins, but not always
# the algorithm. Without an algorithm a coin cannot reach a mining plan. These
# entries fill that gap for the coins people mine on a processor.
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
    {
        "name": "Monero",
        "ticker": "XMR",
        "algorithm": "RandomX",
        "consensus": "Proof-of-Work",
        "website": "https://www.getmonero.org/",
        "github_repo": "https://github.com/monero-project/monero",
        "blockchain_explorer": "https://xmrchain.net/",
        "description": (
            "Monero is a private proof-of-work chain that mines with RandomX. "
            "It is the reference CPU-mined coin."),
        "source": "curated",
    },
    {
        "name": "Zephyr Protocol",
        "ticker": "ZEPH",
        "algorithm": "RandomX",
        "consensus": "Proof-of-Work",
        "website": "https://zephyrprotocol.com/",
        "github_repo": "https://github.com/ZephyrProtocol/zephyr",
        "blockchain_explorer": "https://explorer.zephyrprotocol.com/",
        "description": (
            "Zephyr Protocol is a private stablecoin protocol on a Monero "
            "codebase. It mines with unmodified RandomX on a CPU, with XMRig "
            "or SRBMiner-Multi."),
        "source": "curated",
    },
    {
        "name": "Raptoreum",
        "ticker": "RTM",
        "algorithm": "GhostRider",
        "consensus": "Proof-of-Work",
        "website": "https://raptoreum.io/",
        "github_repo": "https://github.com/RaptoreumProject/raptoreum",
        "blockchain_explorer": "https://explorer.raptoreum.com/",
        "description": (
            "Raptoreum is a GhostRider proof-of-work chain built for CPU "
            "mining. SRBMiner-Multi mines it."),
        "source": "curated",
    },
    {
        "name": "Verus Coin",
        "ticker": "VRSC",
        "algorithm": "VerusHash",
        "consensus": "PoW/PoS",
        "website": "https://verus.io/",
        "github_repo": "https://github.com/VerusCoin/VerusCoin",
        "blockchain_explorer": "https://explorer.verus.io/",
        "description": (
            "Verus Coin uses VerusHash, a proof-of-work algorithm designed "
            "for ordinary processors, next to proof of stake."),
        "source": "curated",
    },
    {
        "name": "Bitcoin Subsidium",
        "ticker": "XBTX",
        "algorithm": "ScryptN2",
        "consensus": "Proof-of-Work",
        "website": "https://bitcoin-subsidium.org/",
        "github_repo": "https://github.com/phoenixkonsole/xbtx",
        "blockchain_explorer": "https://xbtx.1337.cx:3444/",
        "description": (
            "Bitcoin Subsidium is a proof-of-work coin on the Ravencoin "
            "codebase. It mines with ScryptN2 (Scrypt squared), a CPU "
            "algorithm of the Verium family."),
        "source": "curated",
    },
    {
        "name": "Veinium",
        "ticker": "VNM",
        "algorithm": "Multi-algorithm",
        "consensus": "Proof-of-Work",
        "website": "https://veinium.org/",
        "github_repo": "https://github.com/Veinium/veinium",
        "blockchain_explorer": "https://testnet-explorer.veinium.org/",
        "description": (
            "Veinium is a multi-algorithm proof-of-work chain with merged "
            "mining, on public testnet now. Not mineable yet: mainnet "
            "launches on 2 January 2027 at 17:00 UTC. No premine, no sale, "
            "max supply 21,024,000 VNM."),
        "source": "curated",
        "mineable": False,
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
