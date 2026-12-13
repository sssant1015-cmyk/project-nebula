"""Phase 2: collect detailed coin intelligence from free public sources.

Only free, keyless endpoints are used. Every call is rate limited because the
CoinGecko free tier rejects bursts. A bad record is skipped; it never stops
the batch.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable, Dict, List, Optional

import httpx

from .config import APP_VERSION, SOURCE_TIMEOUT
from .database import NebulaDatabase
from .data_sources import _text, _url

logger = logging.getLogger(__name__)

MAX_DESCRIPTION = 2000

COINGECKO_DETAIL = "https://api.coingecko.com/api/v3/coins/{id}"
COINGECKO_PARAMS = {
    "localization": "false",
    "tickers": "false",
    "market_data": "false",
    "community_data": "false",
    "developer_data": "false",
    "sparkline": "false",
}
PAPRIKA_DETAIL = "https://api.coinpaprika.com/v1/coins/{id}"

ProgressCallback = Callable[[Dict[str, Any]], None]


def _first(value: Any) -> str:
    """Return the first usable string from a list or a string."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item
    return ""


def _clean_description(value: Any) -> str:
    """Flatten a long description and cut it to the database limit."""
    if not isinstance(value, str):
        return ""
    text = value.replace("\\r\\n", " ").replace("\r\n", " ")
    return " ".join(text.split())[:MAX_DESCRIPTION]


def _link_by_type(links: Any, wanted: str) -> str:
    """Pick one link of a type from the CoinPaprika link list."""
    if not isinstance(links, list):
        return ""
    for link in links:
        if not isinstance(link, dict):
            continue
        if str(link.get("type", "")).lower() == wanted:
            url = _url(link.get("url"))
            if url:
                return url
    return ""


def parse_coingecko_detail(payload: Any) -> Dict[str, str]:
    """Turn one CoinGecko ``/coins/{id}`` response into clean fields."""
    if not isinstance(payload, dict):
        raise ValueError("CoinGecko detail is not an object")
    links = payload.get("links")
    if not isinstance(links, dict):
        links = {}
    repos = links.get("repos_url")
    github = ""
    if isinstance(repos, dict):
        github = _url(_first(repos.get("github")))

    description = payload.get("description")
    if isinstance(description, dict):
        description = description.get("en")
    categories = payload.get("categories")
    category_text = ""
    if isinstance(categories, list):
        category_text = ", ".join(
            item for item in categories if isinstance(item, str)
        )[:500]

    return {
        "name": _text(payload.get("name"), 120),
        "algorithm": _text(payload.get("hashing_algorithm"), 80),
        "consensus": "",
        "description": _clean_description(description),
        "homepage": _url(_first(links.get("homepage"))),
        "github": github,
        "explorer": _url(_first(links.get("blockchain_site"))),
        "genesis_date": _text(payload.get("genesis_date"), 40),
        "categories": category_text,
    }


def parse_paprika_detail(payload: Any) -> Dict[str, str]:
    """Turn one CoinPaprika ``/coins/{id}`` response into clean fields."""
    if not isinstance(payload, dict):
        raise ValueError("CoinPaprika detail is not an object")
    links = payload.get("links")
    tags = payload.get("tags")
    tag_names: List[str] = []
    if isinstance(tags, list):
        for tag in tags:
            if isinstance(tag, dict) and isinstance(tag.get("name"), str):
                tag_names.append(tag["name"])

    started = payload.get("started_at")
    genesis = str(started)[:10] if started else ""

    return {
        "name": _text(payload.get("name"), 120),
        "algorithm": _text(payload.get("hash_algorithm"), 80),
        "consensus": _text(payload.get("proof_type"), 80),
        "description": _clean_description(payload.get("description")),
        "homepage": _link_by_type(links, "website"),
        "github": _link_by_type(links, "github"),
        "explorer": _link_by_type(links, "explorer"),
        "genesis_date": genesis,
        "categories": ", ".join(tag_names)[:500],
    }


class EnrichmentEngine:
    """Fetch and store detail records for coins that have a source id."""

    def __init__(self, database: NebulaDatabase,
                 timeout: float = SOURCE_TIMEOUT,
                 coingecko_delay: float = 5.0,
                 paprika_delay: float = 1.0) -> None:
        self.database = database
        self.timeout = timeout
        self.coingecko_delay = coingecko_delay
        self.paprika_delay = paprika_delay

    async def enrich(self, limit: int = 25,
                     progress: Optional[ProgressCallback] = None,
                     cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
        """Enrich up to ``limit`` coins. Return a summary."""
        summary: Dict[str, Any] = {
            "coins_considered": 0,
            "coins_updated": 0,
            "records_saved": 0,
            "failed": 0,
            "skipped": 0,
            "cancelled": False,
        }
        coins = self.database.coins_to_enrich(limit, only_unknown=True)
        summary["coins_considered"] = len(coins)
        if not coins:
            if progress is not None:
                progress({"phase": "complete", "done": 0, "total": 0,
                          "summary": summary})
            return summary

        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "application/json"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
            for index, coin in enumerate(coins):
                if cancel_event is not None and cancel_event.is_set():
                    summary["cancelled"] = True
                    break
                if progress is not None:
                    progress({"phase": "coin", "source": "details",
                              "coin": coin.get("name", ""),
                              "done": index, "total": len(coins),
                              "summary": summary})

                await self._enrich_one(client, coin, summary)

        if progress is not None:
            progress({"phase": "complete", "done": len(coins),
                      "total": len(coins), "summary": summary})
        return summary

    async def enrich_coin(self, coin_id: int) -> Dict[str, Any]:
        """Enrich one coin on request. Return a small summary."""
        coin = self.database.get_coin(coin_id)
        if not coin:
            raise ValueError("Coin not found")
        summary: Dict[str, Any] = {
            "coins_considered": 1, "coins_updated": 0,
            "records_saved": 0, "failed": 0, "skipped": 0,
            "cancelled": False,
        }
        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "application/json"}
        async with httpx.AsyncClient(headers=headers,
                                     follow_redirects=True) as client:
            await self._enrich_one(client, coin, summary)
        return summary

    async def _enrich_one(self, client: httpx.AsyncClient, coin: Dict,
                          summary: Dict[str, Any]) -> None:
        """Fetch and store the detail records of one coin."""
        details: List[Dict[str, str]] = []
        ids = self.database.get_external_ids(coin["id"])

        if ids.get("coingecko"):
            try:
                payload = await self._get(
                    client, COINGECKO_DETAIL.format(id=ids["coingecko"]),
                    COINGECKO_PARAMS)
                parsed = parse_coingecko_detail(payload)
                self.database.save_details(coin["id"], "coingecko", parsed)
                details.append(parsed)
                summary["records_saved"] += 1
            except Exception as exc:  # noqa: BLE001 - one coin must not stop the batch
                summary["failed"] += 1
                logger.error("CoinGecko detail failed for %s: %s",
                             coin.get("name"), exc)
            await asyncio.sleep(self.coingecko_delay)

        if ids.get("coinpaprika"):
            try:
                payload = await self._get(
                    client, PAPRIKA_DETAIL.format(id=ids["coinpaprika"]), None)
                parsed = parse_paprika_detail(payload)
                self.database.save_details(coin["id"], "coinpaprika", parsed)
                details.append(parsed)
                summary["records_saved"] += 1
            except Exception as exc:  # noqa: BLE001
                summary["failed"] += 1
                logger.error("CoinPaprika detail failed for %s: %s",
                             coin.get("name"), exc)
            await asyncio.sleep(self.paprika_delay)

        if not details:
            summary["skipped"] += 1
            return
        changed = self.database.apply_details_to_coin(coin["id"], details)
        if changed:
            summary["coins_updated"] += 1

    async def _get(self, client: httpx.AsyncClient, url: str,
                   params: Optional[Dict[str, str]]) -> Any:
        response = await asyncio.wait_for(
            client.get(url, params=params), timeout=self.timeout
        )
        if response.status_code == 429:
            # The free tier asked us to slow down. Wait once, then retry.
            await asyncio.sleep(15)
            response = await asyncio.wait_for(
                client.get(url, params=params), timeout=self.timeout
            )
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code} from {url}")
        return response.json()
