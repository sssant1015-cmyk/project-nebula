"""Universal Cryptocurrency Discovery Engine for Project Nebula.

The engine coordinates independent sources. It never runs downloaded code,
never asks for keys, and treats every external record as untrusted.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import httpx

from .analytics import classification_breakdown
from .classification import classify_coin, display_algorithm, normalize_consensus
from .config import APP_VERSION, SOURCE_TIMEOUT
from .data_sources import DataSource, build_default_sources, normalize_record
from .database import NebulaDatabase
from .models import Cryptocurrency

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[Dict[str, Any]], None]


class DiscoveryEngine:
    """Main discovery engine coordinating multiple sources."""

    def __init__(self, database: NebulaDatabase,
                 sources: Optional[List[DataSource]] = None,
                 timeout: float = SOURCE_TIMEOUT) -> None:
        self.database = database
        self.sources: List[DataSource] = sources if sources is not None else build_default_sources()
        self.timeout = timeout

    # ------------------------------------------------------------------ state

    def _apply_saved_state(self) -> None:
        """Apply the enabled/disabled state stored in the database."""
        for source in self.sources:
            row = self.database.get_source(source.name)
            if row is not None:
                source.enabled = bool(row.get("enabled", 1))

    @staticmethod
    def _emit(progress: Optional[ProgressCallback], **event: Any) -> None:
        if progress is not None:
            try:
                progress(event)
            except Exception as exc:  # noqa: BLE001 - a bad callback must not stop the scan
                logger.error("Progress callback failed: %s", exc)

    # ------------------------------------------------------------------- scan

    async def discover_all(self, progress: Optional[ProgressCallback] = None,
                           cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
        """Scan every enabled source and store valid results.

        A failing source is reported and skipped; it never stops the scan.
        """
        summary: Dict[str, Any] = {
            "total_sources": 0,
            "successful_sources": 0,
            "failed_sources": 0,
            "skipped_sources": 0,
            "coins_found": 0,
            "coins_stored": 0,
            "coins_new": 0,
            "coins_merged": 0,
            "cancelled": False,
            "details": [],
            "breakdown": {},
        }

        self._apply_saved_state()
        if cancel_event is not None and cancel_event.is_set():
            summary["cancelled"] = True
            self._emit(progress, phase="cancelled", summary=summary)
            return summary

        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "application/json"}
        async with httpx.AsyncClient(headers=headers) as client:
            for source in self.sources:
                if cancel_event is not None and cancel_event.is_set():
                    summary["cancelled"] = True
                    break

                summary["total_sources"] += 1

                if not source.enabled:
                    summary["skipped_sources"] += 1
                    self.database.record_scan(source.name, "disabled", "Source is disabled")
                    self._emit(progress, phase="skipped", source=source.name,
                               reason="disabled", summary=summary)
                    continue

                if not source.can_fetch():
                    summary["skipped_sources"] += 1
                    reason = source.last_error or "Source is unavailable"
                    self.database.record_scan(source.name, "unavailable", reason)
                    self._emit(progress, phase="skipped", source=source.name,
                               reason=reason, summary=summary)
                    continue

                self._emit(progress, phase="started", source=source.name,
                           label=source.label, summary=summary)
                try:
                    records = await asyncio.wait_for(
                        source.fetch(client), timeout=self.timeout
                    )
                    summary["coins_found"] += len(records)
                    new, merged = self._store(records, source.name, cancel_event)
                    stored = new + merged
                    summary["coins_new"] += new
                    summary["coins_merged"] += merged
                    summary["coins_stored"] += stored
                    summary["successful_sources"] += 1
                    self.database.record_scan(source.name, "completed", "", stored)
                    summary["details"].append({
                        "source": source.name,
                        "status": "completed",
                        "records": len(records),
                        "stored": stored,
                        "new": new,
                        "merged": merged,
                        "error": "",
                    })
                    self._emit(progress, phase="finished", source=source.name,
                               ok=True, stored=stored, new=new, merged=merged,
                               summary=summary)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - isolate every source
                    message = str(exc)[:500] or exc.__class__.__name__
                    logger.error("Error scanning %s: %s", source.name, message)
                    summary["failed_sources"] += 1
                    summary["details"].append({
                        "source": source.name,
                        "status": "failed",
                        "records": 0,
                        "stored": 0,
                        "error": message,
                    })
                    self.database.record_scan(source.name, "failed", message)
                    self._emit(progress, phase="finished", source=source.name,
                               ok=False, error=message, summary=summary)

        if cancel_event is not None and cancel_event.is_set():
            summary["cancelled"] = True

        try:
            summary["breakdown"] = classification_breakdown(
                self.database.get_all_coins()
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not build breakdown: %s", exc)

        self._emit(progress, phase="complete", summary=summary)
        return summary

    # -------------------------------------------------------------- store

    def _store(self, records: List[Dict[str, Any]], source_name: str,
               cancel_event: Optional[threading.Event]) -> tuple:
        """Validate, classify and store records.

        Returns ``(new_rows, merged_records)``. A merged record matched a coin
        that was already in the catalogue, so it did not add a row.
        """
        new_rows = 0
        merged = 0
        # One transaction for the whole batch: a commit per record is slow.
        with self.database.bulk():
            for index, raw in enumerate(records):
                if cancel_event is not None and cancel_event.is_set():
                    break
                if index % 500 == 0 and index:
                    logger.debug("Storing %s: %d records", source_name, index)

                record = normalize_record(raw)
                if not record:
                    continue

                try:
                    algorithm = record["algorithm"]
                    consensus = normalize_consensus(record["consensus"])
                    classification = classify_coin(
                        algorithm, consensus, record["description"]
                    )
                    now = datetime.now().isoformat()
                    coin = Cryptocurrency(
                        name=record["name"],
                        ticker=record["ticker"],
                        website=record["website"],
                        github_repo=record["github_repo"],
                        blockchain_explorer=record["blockchain_explorer"],
                        algorithm=display_algorithm(algorithm),
                        consensus=consensus,
                        description=record["description"],
                        source=source_name,
                        discovery_date=now,
                        last_updated=now,
                        classification=classification,
                    )
                    row_id, is_new = self.database.store_coin(coin)
                    if row_id:
                        if is_new:
                            new_rows += 1
                        else:
                            merged += 1
                        external_id = record.get("external_id", "")
                        if external_id:
                            self.database.set_external_id(
                                row_id, source_name, external_id)
                except Exception as exc:  # noqa: BLE001 - skip one bad record
                    logger.error("Error storing record from %s: %s", source_name, exc)
        return new_rows, merged

    def get_classification_stats(self) -> Dict[str, int]:
        """Get statistics by classification."""
        return self.database.get_classification_stats()
