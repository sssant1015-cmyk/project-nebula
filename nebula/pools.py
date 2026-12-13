"""Phase 5: discover and compare mining pools.

The pool directory comes from the free, keyless Mining Scan data API. It is a
read-only export: one request returns every pool with its coins, fee, miner
count and payout schemes.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable, Dict, List, Optional

import httpx

from .config import APP_VERSION

logger = logging.getLogger(__name__)

POOLS_URL = "https://mining-scan.com/api/export/pools"
COINS_URL = "https://mining-scan.com/api/export/coins"

ProgressCallback = Callable[[Dict[str, Any]], None]


def _number(value: Any) -> Optional[float]:
    """Return a float, or None. Never invents a zero."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().rstrip("%"))
        except ValueError:
            return None
    return None


def _integer(value: Any) -> Optional[int]:
    """Return an int, or None."""
    number = _number(value)
    return int(number) if number is not None else None


def _joined(value: Any, limit: int = 200) -> str:
    """Turn a list or string into one short line."""
    if isinstance(value, str):
        return value[:limit]
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("scheme") or item.get("type")
                if isinstance(name, str):
                    parts.append(name)
        return ", ".join(parts)[:limit]
    if isinstance(value, dict):
        return ", ".join(str(key) for key in value)[:limit]
    return ""


def _coin_refs(row: Dict[str, Any]) -> List[Dict[str, str]]:
    """Return the named coin references of one pool.

    The ticker alone is not enough to identify a coin, so these names are
    stored with the pool and used for matching.
    """
    refs: List[Dict[str, str]] = []
    for ref in row.get("coin_refs") or []:
        if not isinstance(ref, dict):
            continue
        symbol = str(ref.get("symbol") or "").strip().upper()[:20]
        name = str(ref.get("name") or "").strip()[:120]
        if not symbol or not name:
            continue
        refs.append({"symbol": symbol, "name": name})
    return refs


def parse_pools(payload: Any) -> List[Dict[str, Any]]:
    """Turn the Mining Scan export into clean pool rows."""
    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise ValueError("Pool export has no data list")

    pools: List[Dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        domain = str(row.get("domain") or row.get("name") or "").strip()[:200]
        if not domain:
            continue
        coins = []
        for coin in row.get("coins") or []:
            if isinstance(coin, str) and coin.strip():
                coins.append(coin.strip().upper()[:20])
        fee = _number(row.get("fee"))
        if fee is None:
            fee = _number(row.get("avg_fee"))
        pools.append({
            "id": str(row.get("id") or domain)[:80],
            "name": str(row.get("name") or domain).strip()[:120],
            "domain": domain,
            "fee": fee,
            "miners": _integer(row.get("miners")),
            "hashrate": _joined(row.get("best_hashrate"), 60),
            "payout_schemes": _joined(row.get("payout_schemes"), 120),
            "coins": coins,
            "coin_refs": _coin_refs(row),
            "confidence": _integer(row.get("confidence")) or 0,
            "last_metric_at": str(row.get("last_metric_at") or "")[:40],
        })
    return pools


def parse_coin_directory(payload: Any) -> List[Dict[str, Any]]:
    """Turn the Mining Scan coin export into network rows.

    The network hash rate is used by the profitability estimate.
    """
    from .classification import normalize_name_key

    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise ValueError("Coin export has no data list")
    rows: List[Dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()[:20]
        name = str(row.get("coin_name") or "").strip()[:120]
        key = normalize_name_key(name)
        if not symbol or not key:
            continue
        network = row.get("network")
        if not isinstance(network, dict):
            network = {}
        rows.append({
            "symbol": symbol,
            "name": name,
            "name_key": key,
            "algorithm": str(row.get("algorithm") or "")[:80],
            "hashrate": _number(network.get("hashrate")),
            "unit": str(network.get("hashrate_unit") or "")[:20],
        })
    return rows


class PoolEngine:
    """Download the pool directory and store it for coin lookups."""

    def __init__(self, timeout: float = 150.0) -> None:
        self.timeout = timeout
        self.database: Optional[Any] = None

    def bind(self, database: Any) -> None:
        """Attach the database that receives the rows."""
        self.database = database

    async def refresh(self, progress: Optional[ProgressCallback] = None,
                      cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
        """Fetch the directory once and replace the stored pools."""
        summary: Dict[str, Any] = {
            "pools": 0, "coins_covered": 0, "cancelled": False, "error": "",
        }
        if self.database is None:
            raise RuntimeError("PoolEngine has no database")

        if progress is not None:
            progress({"phase": "started", "source": "pools"})

        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "application/json"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True,
                                     timeout=self.timeout) as client:
            payload = None
            last_error: Optional[Exception] = None
            for attempt in range(2):
                try:
                    response = await client.get(POOLS_URL)
                    if response.status_code >= 400:
                        raise RuntimeError(
                            f"Pool directory returned HTTP {response.status_code}"
                        )
                    payload = response.json()
                    break
                except Exception as exc:  # noqa: BLE001 - retry once
                    last_error = exc
                    logger.warning("Pool download attempt %d failed: %s",
                                   attempt + 1, exc)
                    await asyncio.sleep(3)
            if payload is None:
                raise RuntimeError(f"Pool directory download failed: {last_error}")

            networks: List[Dict[str, Any]] = []
            try:
                coins_response = await client.get(COINS_URL)
                if coins_response.status_code < 400:
                    networks = parse_coin_directory(coins_response.json())
            except Exception as exc:  # noqa: BLE001 - network figures are optional
                logger.warning("Coin network download failed: %s", exc)

        if cancel_event is not None and cancel_event.is_set():
            summary["cancelled"] = True
            return summary

        pools = parse_pools(payload)
        summary["pools"] = self.database.replace_pools(pools)
        summary["coins_covered"] = len({coin for pool in pools
                                        for coin in pool["coins"]})
        summary["named_refs"] = len({(ref["symbol"], ref["name"])
                                     for pool in pools
                                     for ref in pool.get("coin_refs", [])})
        summary["networks"] = (self.database.replace_coin_networks(networks)
                               if networks else 0)
        summary["coins_added"] = self.database.import_directory_coins()
        if progress is not None:
            progress({"phase": "complete", "source": "pools",
                      "summary": summary})
        return summary
