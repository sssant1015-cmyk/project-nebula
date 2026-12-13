"""Independent discovery sources for Project Nebula.

Each source is a small class with:
* ``fetch``: an async HTTP request that returns raw records.
* ``parse``: a pure function that validates a JSON payload and returns records.

Keeping ``parse`` free of network access makes the sources easy to test.
All external data is treated as untrusted: names, tickers, URLs and text are
validated and length-limited before they reach the database.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from .classification import detect_algorithm, normalize_consensus
from .config import SOURCE_DEFINITIONS

logger = logging.getLogger(__name__)

MAX_NAME = 120
MAX_TICKER = 20
MAX_DESCRIPTION = 2000
MAX_URL = 500
MAX_ALGORITHM = 80


def _text(value: Any, limit: int) -> str:
    """Return a clean, length-limited string."""
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        return ""
    return " ".join(str(value).split())[:limit]


def _url(value: Any) -> str:
    """Return an http(s) URL, or an empty string."""
    text = _text(value, MAX_URL)
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return text


def normalize_record(raw: Any) -> Optional[Dict[str, str]]:
    """Validate one raw record. Return a clean record, or None to skip it."""
    if not isinstance(raw, dict):
        return None

    name = _text(raw.get("name"), MAX_NAME)
    if not name or name.lower() in ("n/a", "none", "unknown"):
        return None

    ticker = _text(raw.get("ticker") or raw.get("symbol"), MAX_TICKER).upper()
    ticker = ticker.replace("$", "").strip()

    return {
        "name": name,
        "ticker": ticker,
        "external_id": _text(raw.get("external_id") or raw.get("id"), 200),
        "website": _url(raw.get("website")),
        "github_repo": _url(raw.get("github_repo")),
        "blockchain_explorer": _url(raw.get("blockchain_explorer")),
        "algorithm": _text(raw.get("algorithm"), MAX_ALGORITHM),
        "consensus": _text(raw.get("consensus"), MAX_ALGORITHM),
        "description": _text(raw.get("description"), MAX_DESCRIPTION),
    }


def _as_list(value: Any) -> List[str]:
    """Return the first string from a list/string field."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


class DataSource:
    """Base class for an independent discovery source."""

    name: str = "base"
    label: str = "Base"
    base_url: str = ""
    requires_key: bool = False
    env_key: str = ""

    def __init__(self) -> None:
        self.enabled = True
        self.last_error = ""

    def api_key(self) -> str:
        """Return the API key from the environment, or an empty string."""
        return os.environ.get(self.env_key, "").strip() if self.env_key else ""

    def can_fetch(self) -> bool:
        """Return True when the source is enabled and has what it needs."""
        if not self.enabled:
            self.last_error = "Source is disabled"
            return False
        if self.requires_key and not self.api_key():
            self.last_error = f"API key not set ({self.env_key})"
            return False
        return True

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        """Fetch raw records from the source."""
        raise NotImplementedError

    @staticmethod
    def _raise_for_status(response: httpx.Response, source: str) -> None:
        """Raise a clear error for a bad HTTP status."""
        if response.status_code >= 400:
            raise RuntimeError(f"{source} returned HTTP {response.status_code}")


class CryptoCompareSource(DataSource):
    """CryptoCompare coin list. Free, no key, includes algorithm and proof type."""

    name = "cryptocompare"
    label = "CryptoCompare"
    base_url = "https://min-api.cryptocompare.com"
    requires_key = True
    env_key = "CRYPTOCOMPARE_API_KEY"
    URL = "https://min-api.cryptocompare.com/data/all/coinlist"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        response = await client.get(self.URL, params={"summary": "true"}, timeout=30)
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse CryptoCompare ``Data`` into clean records."""
        if not isinstance(payload, dict):
            raise ValueError("CryptoCompare response is not an object")
        data = payload.get("Data")
        if not isinstance(data, dict):
            raise ValueError("CryptoCompare response has no Data object")

        records: List[Dict[str, Any]] = []
        for item in data.values():
            if not isinstance(item, dict):
                continue
            algorithm = item.get("Algorithm") or ""
            proof = item.get("ProofType") or ""
            normalized = normalize_record({
                "name": item.get("CoinName") or item.get("FullName") or item.get("Name"),
                "ticker": item.get("Symbol"),
                "algorithm": algorithm,
                "consensus": proof,
                "description": "",
                "website": item.get("WebsiteUrl"),
            })
            if not normalized:
                continue
            # Keep the list useful: require a recognised algorithm or a PoW mark.
            if not normalized["algorithm"] and "pow" not in proof.lower():
                continue
            records.append(normalized)
        return records


class CoinGeckoSource(DataSource):
    """CoinGecko coin list. Free, no key, identity data only."""

    name = "coingecko"
    label = "CoinGecko"
    base_url = "https://api.coingecko.com/api/v3"
    URL = "https://api.coingecko.com/api/v3/coins/list"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        response = await client.get(
            self.URL, params={"include_platform": "false"}, timeout=30
        )
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse the CoinGecko coin list array."""
        if not isinstance(payload, list):
            raise ValueError("CoinGecko response is not a list")
        records: List[Dict[str, Any]] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            normalized = normalize_record({
                "name": item.get("name"),
                "ticker": item.get("symbol"),
                "external_id": item.get("id"),
            })
            if normalized:
                records.append(normalized)
        return records


class CoinPaprikaSource(DataSource):
    """CoinPaprika coin list. Free, no key, identity data only."""

    name = "coinpaprika"
    label = "CoinPaprika"
    base_url = "https://api.coinpaprika.com/v1"
    URL = "https://api.coinpaprika.com/v1/coins"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        response = await client.get(self.URL, timeout=30)
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse the CoinPaprika coin list array."""
        if not isinstance(payload, list):
            raise ValueError("CoinPaprika response is not a list")
        records: List[Dict[str, Any]] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            if item.get("is_active") is False:
                continue
            normalized = normalize_record({
                "name": item.get("name"),
                "ticker": item.get("symbol"),
                "external_id": item.get("id"),
            })
            if normalized:
                records.append(normalized)
        return records


class GitHubSource(DataSource):
    """GitHub repository search for cryptocurrency mining projects."""

    name = "github"
    label = "GitHub"
    base_url = "https://api.github.com"
    URL = "https://api.github.com/search/repositories"
    QUERY = "cryptocurrency mining in:name,description,topics"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        headers = {"Accept": "application/vnd.github+json"}
        token = self.api_key()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = await client.get(
            self.URL,
            params={"q": self.QUERY, "sort": "updated", "order": "desc", "per_page": 50},
            headers=headers,
            timeout=30,
        )
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse a GitHub repository search response."""
        if not isinstance(payload, dict):
            raise ValueError("GitHub response is not an object")
        items = payload.get("items")
        if not isinstance(items, list):
            raise ValueError("GitHub response has no items list")

        records: List[Dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            description = _text(item.get("description"), MAX_DESCRIPTION)
            topics = item.get("topics") or []
            topic_text = " ".join(t for t in topics if isinstance(t, str))
            if not self._looks_like_mining(item, description, topic_text):
                continue
            algorithm = detect_algorithm(f"{description} {topic_text}")
            consensus = "Proof-of-Work" if algorithm else ""
            normalized = normalize_record({
                "name": item.get("name") or item.get("full_name"),
                "ticker": "",
                "external_id": item.get("full_name"),
                "website": item.get("homepage"),
                "github_repo": item.get("html_url"),
                "description": description,
                "algorithm": algorithm,
                "consensus": consensus,
            })
            if normalized:
                records.append(normalized)
        return records

    @staticmethod
    def _looks_like_mining(item: Dict[str, Any], description: str,
                           topics: str) -> bool:
        """Check that a repository is about cryptocurrency mining."""
        text = " ".join([
            str(item.get("name") or ""),
            description,
            topics,
        ]).lower()
        keywords = ("crypto", "coin", "mining", "miner", "blockchain", "randomx",
                    "cryptonight", "proof of work", "pow")
        return any(word in text for word in keywords)


class CoinMarketCapSource(DataSource):
    """CoinMarketCap listings. Requires CMC_API_KEY."""

    name = "coinmarketcap"
    label = "CoinMarketCap"
    base_url = "https://pro-api.coinmarketcap.com"
    requires_key = True
    env_key = "CMC_API_KEY"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        response = await client.get(
            f"{self.base_url}/v1/cryptocurrency/listings/latest",
            params={"start": "1", "limit": "500", "convert": "USD"},
            headers={"Accept": "application/json", "X-CMC_PRO_API_KEY": self.api_key()},
            timeout=30,
        )
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse CoinMarketCap listings."""
        if not isinstance(payload, dict):
            raise ValueError("CoinMarketCap response is not an object")
        data = payload.get("data")
        if not isinstance(data, list):
            raise ValueError("CoinMarketCap response has no data list")
        records: List[Dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            normalized = normalize_record({
                "name": item.get("name"),
                "ticker": item.get("symbol"),
            })
            if normalized:
                records.append(normalized)
        return records


class CoinLibSource(DataSource):
    """CoinLib coin list. Requires COINLIB_API_KEY."""

    name = "coinlib"
    label = "CoinLib"
    base_url = "https://coinlib.io/api/v1"
    requires_key = True
    env_key = "COINLIB_API_KEY"

    async def fetch(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        response = await client.get(
            f"{self.base_url}/coinlist",
            params={"key": self.api_key(), "pref": "USD", "page": "1"},
            timeout=30,
        )
        self._raise_for_status(response, self.label)
        return self.parse(response.json())

    def parse(self, payload: Any) -> List[Dict[str, Any]]:
        """Parse the CoinLib coin list."""
        if not isinstance(payload, dict):
            raise ValueError("CoinLib response is not an object")
        data = payload.get("coins")
        if not isinstance(data, list):
            raise ValueError("CoinLib response has no coins list")
        records: List[Dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            normalized = normalize_record({
                "name": item.get("name"),
                "ticker": item.get("symbol"),
                "algorithm": item.get("algorithm"),
            })
            if normalized:
                records.append(normalized)
        return records


SOURCE_CLASSES = {
    "cryptocompare": CryptoCompareSource,
    "coingecko": CoinGeckoSource,
    "coinpaprika": CoinPaprikaSource,
    "github": GitHubSource,
    "coinmarketcap": CoinMarketCapSource,
    "coinlib": CoinLibSource,
}


def build_default_sources() -> List[DataSource]:
    """Create one instance of each configured source."""
    sources: List[DataSource] = []
    for name in SOURCE_DEFINITIONS:
        source_class = SOURCE_CLASSES.get(name)
        if source_class is None:
            continue
        source = source_class()
        source.base_url = SOURCE_DEFINITIONS[name]["base_url"]
        source.enabled = SOURCE_DEFINITIONS[name]["enabled_by_default"]
        sources.append(source)
    return sources
