"""Phase 3: verify discovered information against independent evidence.

Two kinds of checks are made:

* algorithm and consensus agree across sources,
* the stored website, GitHub and explorer links answer.

A result is a record, not a deletion: a conflict stays visible.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable, Dict, List, Optional

import httpx

from .classification import normalize_algorithm, normalize_consensus
from .config import APP_VERSION
from .database import NebulaDatabase

logger = logging.getLogger(__name__)

CONFIRMED = "confirmed"
CONFLICT = "conflict"
UNVERIFIED = "unverified"
UNREACHABLE = "unreachable"

ProgressCallback = Callable[[Dict[str, Any]], None]


def _compare(field: str, entries: List[tuple]) -> Dict[str, Any]:
    """Compare one field across sources and return a verification record."""
    entries = [entry for entry in entries if entry[1]]
    if not entries:
        return {"field": field, "value": "", "status": UNVERIFIED,
                "confidence": 0, "source": "",
                "evidence": "No value found in any source."}

    shown = "; ".join(f"{name}: {display}" for name, _key, display in entries)
    keys = {key for _name, key, _display in entries}
    value = entries[0][2]

    if len(entries) >= 2 and len(keys) == 1:
        return {"field": field, "value": value, "status": CONFIRMED,
                "confidence": 90, "source": ", ".join(e[0] for e in entries),
                "evidence": f"All sources agree. {shown}"}
    if len(keys) > 1:
        return {"field": field, "value": value, "status": CONFLICT,
                "confidence": 35, "source": ", ".join(e[0] for e in entries),
                "evidence": f"Sources disagree. {shown}"}
    return {"field": field, "value": value, "status": UNVERIFIED,
            "confidence": 50, "source": entries[0][0],
            "evidence": f"Only one source. {shown}"}


def check_algorithm(coin: Dict, details: List[Dict]) -> Dict[str, Any]:
    """Check that the algorithm is the same in all sources."""
    entries = []
    if coin.get("algorithm"):
        entries.append(("Nebula", normalize_algorithm(coin["algorithm"]),
                        coin["algorithm"]))
    for detail in details:
        if detail.get("algorithm"):
            entries.append((detail.get("source", "source"),
                            normalize_algorithm(detail["algorithm"]),
                            detail["algorithm"]))
    return _compare("algorithm", entries)


def check_consensus(coin: Dict, details: List[Dict]) -> Dict[str, Any]:
    """Check that the consensus is the same in all sources."""
    entries = []
    if coin.get("consensus"):
        entries.append(("Nebula", normalize_consensus(coin["consensus"]),
                        coin["consensus"]))
    for detail in details:
        if detail.get("consensus"):
            entries.append((detail.get("source", "source"),
                            normalize_consensus(detail["consensus"]),
                            detail["consensus"]))
    return _compare("consensus", entries)


async def check_link(client: httpx.AsyncClient, field: str, url: str,
                     timeout: float = 12.0) -> Dict[str, Any]:
    """Check that one stored link answers."""
    record = {"field": field, "value": url, "status": UNVERIFIED,
              "confidence": 0, "source": "link check", "evidence": ""}
    try:
        response = await asyncio.wait_for(client.get(url), timeout=timeout)
        status = response.status_code
        record["evidence"] = f"HTTP {status}"
        if 200 <= status < 400:
            record["status"] = CONFIRMED
            record["confidence"] = 85
        elif status in (404, 410):
            record["status"] = UNREACHABLE
            record["confidence"] = 70
        else:
            record["status"] = UNVERIFIED
            record["confidence"] = 45
    except Exception as exc:  # noqa: BLE001 - a dead link is a result, not a crash
        record["status"] = UNVERIFIED
        record["confidence"] = 30
        record["evidence"] = f"No answer: {str(exc)[:120]}"
    return record


class VerificationEngine:
    """Check stored data for one coin or a batch of coins."""

    def __init__(self, database: NebulaDatabase, timeout: float = 12.0,
                 pause: float = 0.1) -> None:
        self.database = database
        self.timeout = timeout
        self.pause = pause

    async def verify(self, limit: int = 25,
                     progress: Optional[ProgressCallback] = None,
                     cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
        """Verify up to ``limit`` coins that have no verification records yet."""
        summary: Dict[str, Any] = {
            "coins_considered": 0,
            "coins_checked": 0,
            "records": 0,
            "confirmed": 0,
            "conflicts": 0,
            "unreachable": 0,
            "unverified": 0,
            "failed": 0,
            "cancelled": False,
        }
        coins = self.database.coins_to_verify(limit)
        summary["coins_considered"] = len(coins)
        if not coins:
            if progress is not None:
                progress({"phase": "complete", "done": 0, "total": 0,
                          "summary": summary})
            return summary

        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "text/html,application/json"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
            for index, coin in enumerate(coins):
                if cancel_event is not None and cancel_event.is_set():
                    summary["cancelled"] = True
                    break
                if progress is not None:
                    progress({"phase": "coin", "source": "verification",
                              "coin": coin.get("name", ""), "done": index,
                              "total": len(coins), "summary": summary})
                await self._verify_one(client, coin, summary)
                if self.pause:
                    await asyncio.sleep(self.pause)

        if progress is not None:
            progress({"phase": "complete", "done": len(coins),
                      "total": len(coins), "summary": summary})
        return summary

    async def verify_coin(self, coin_id: int) -> Dict[str, Any]:
        """Verify one coin on request."""
        coin = self.database.get_coin(coin_id)
        if not coin:
            raise ValueError("Coin not found")
        summary: Dict[str, Any] = {
            "coins_considered": 1, "coins_checked": 0, "records": 0,
            "confirmed": 0, "conflicts": 0, "unreachable": 0,
            "unverified": 0, "failed": 0, "cancelled": False,
        }
        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "text/html,application/json"}
        async with httpx.AsyncClient(headers=headers,
                                     follow_redirects=True) as client:
            await self._verify_one(client, coin, summary)
        return summary

    async def _verify_one(self, client: httpx.AsyncClient, coin: Dict,
                          summary: Dict[str, Any]) -> None:
        """Check one coin and store its verification records."""
        try:
            details = self.database.get_details(coin["id"])
            records = [
                check_algorithm(coin, details),
                check_consensus(coin, details),
            ]
            for field in ("website", "github_repo", "blockchain_explorer"):
                url = (coin.get(field) or "").strip()
                if url:
                    records.append(await check_link(
                        client, field, url, self.timeout))

            self.database.replace_verifications(coin["id"], records)
            summary["coins_checked"] += 1
            summary["records"] += len(records)
            for record in records:
                status = record["status"]
                if status == CONFIRMED:
                    summary["confirmed"] += 1
                elif status == CONFLICT:
                    summary["conflicts"] += 1
                elif status == UNREACHABLE:
                    summary["unreachable"] += 1
                else:
                    summary["unverified"] += 1
        except Exception as exc:  # noqa: BLE001 - isolate one coin
            summary["failed"] += 1
            logger.error("Verification failed for %s: %s",
                         coin.get("name"), exc)
