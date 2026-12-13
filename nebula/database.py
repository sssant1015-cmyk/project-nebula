"""SQLite database operations for Project Nebula.

The connection is shared with the background scan thread, so it is opened with
``check_same_thread=False`` and every operation is protected by a lock.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional, Tuple

from .config import (
    CLASSIFICATION_RANK,
    CPU_FRIENDLY_ALGORITHMS,
    POW_ALGORITHMS,
    SOURCE_DEFINITIONS,
)
from .models import AlgorithmInfo, Cryptocurrency

logger = logging.getLogger(__name__)

# Fields that a second source may fill in without overwriting real data.
FILL_FIELDS = (
    "website",
    "github_repo",
    "blockchain_explorer",
    "algorithm",
    "consensus",
    "description",
)


class NebulaDatabase:
    """Handles all SQLite database operations."""

    def __init__(self, path: str = "nebula.db") -> None:
        self.path = path
        self.conn: Optional[sqlite3.Connection] = None
        self._lock = threading.RLock()
        self._bulk_depth = 0
        self._init_db()

    # ------------------------------------------------------------------ setup

    def _init_db(self) -> None:
        """Open the database, create tables and indexes."""
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        # NORMAL is safe with WAL and much faster for a large first scan.
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self.seed_sources()
        self.seed_algorithms()

    def _create_tables(self) -> None:
        """Create all necessary tables."""
        with self._lock:
            self.conn.executescript("""
                CREATE TABLE IF NOT EXISTS cryptocurrencies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    ticker TEXT NOT NULL,
                    website TEXT,
                    github_repo TEXT,
                    blockchain_explorer TEXT,
                    algorithm TEXT,
                    consensus TEXT,
                    description TEXT,
                    source TEXT NOT NULL,
                    discovery_date TEXT NOT NULL,
                    last_updated TEXT NOT NULL,
                    classification TEXT NOT NULL DEFAULT 'unknown',
                    is_duplicate INTEGER NOT NULL DEFAULT 0,
                    duplicate_of_id INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS discovery_sources (
                    name TEXT PRIMARY KEY,
                    base_url TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_scanned TEXT,
                    scan_status TEXT NOT NULL DEFAULT 'idle',
                    error_message TEXT,
                    coins_discovered INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS algorithms (
                    name TEXT PRIMARY KEY,
                    is_cpu_friendly INTEGER NOT NULL DEFAULT 0,
                    category TEXT NOT NULL DEFAULT '',
                    known_projects INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_coins_name
                    ON cryptocurrencies(name);
                CREATE INDEX IF NOT EXISTS idx_coins_ticker
                    ON cryptocurrencies(ticker);
                CREATE INDEX IF NOT EXISTS idx_coins_classification
                    ON cryptocurrencies(classification);
                CREATE INDEX IF NOT EXISTS idx_coins_discovery_date
                    ON cryptocurrencies(discovery_date);
            """)
            # Find candidates with "name = ? COLLATE NOCASE" so these indexes
            # are used. A LOWER() comparison cannot use an index.
            self.conn.executescript("""
                CREATE INDEX IF NOT EXISTS idx_coins_name_nocase
                    ON cryptocurrencies(name COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS idx_coins_ticker_nocase
                    ON cryptocurrencies(ticker COLLATE NOCASE);
            """)
            self.conn.commit()

    def _commit(self) -> None:
        """Commit now, or wait for the enclosing bulk block."""
        if self._bulk_depth == 0:
            self.conn.commit()

    @contextmanager
    def bulk(self) -> Iterator[None]:
        """Group many writes into one transaction and one commit."""
        with self._lock:
            self._bulk_depth += 1
        try:
            yield
        finally:
            with self._lock:
                self._bulk_depth -= 1
                if self._bulk_depth == 0:
                    try:
                        self.conn.commit()
                    except sqlite3.Error as exc:
                        logger.error("Error committing bulk writes: %s", exc)

    @staticmethod
    def _row_to_dict(row) -> Dict:
        """Convert a SQLite Row to a dictionary."""
        return dict(row) if row else {}

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            if self.conn:
                self.conn.close()
                self.conn = None

    # ------------------------------------------------------------- seed data

    def seed_sources(self) -> None:
        """Insert the configured sources if they are missing."""
        with self._lock:
            for name, info in SOURCE_DEFINITIONS.items():
                self.conn.execute(
                    """INSERT INTO discovery_sources
                           (name, base_url, enabled, scan_status)
                       VALUES (?, ?, ?, 'idle')
                       ON CONFLICT(name) DO NOTHING""",
                    (name, info["base_url"], 1 if info["enabled_by_default"] else 0),
                )
            self.conn.commit()

    def seed_algorithms(self) -> None:
        """Insert the known algorithms if they are missing."""
        rows = []
        for name in sorted(CPU_FRIENDLY_ALGORITHMS):
            rows.append((name, 1, "CPU-friendly"))
        for name in sorted(POW_ALGORITHMS):
            rows.append((name, 0, "Proof-of-Work"))
        with self._lock:
            for name, cpu, category in rows:
                self.conn.execute(
                    """INSERT INTO algorithms (name, is_cpu_friendly, category)
                       VALUES (?, ?, ?)
                       ON CONFLICT(name) DO NOTHING""",
                    (name, cpu, category),
                )
            self.conn.commit()

    # --------------------------------------------------------- cryptocurrencies

    def find_candidates(self, name: str, ticker: str) -> List[Dict]:
        """Return every coin that matches the name or the ticker."""
        name = (name or "").strip()
        ticker = (ticker or "").strip()
        clauses = []
        params: List[str] = []
        if name:
            clauses.append("name = ? COLLATE NOCASE")
            params.append(name)
        if ticker:
            clauses.append("ticker = ? COLLATE NOCASE")
            params.append(ticker)
        if not clauses:
            return []
        query = ("SELECT * FROM cryptocurrencies WHERE "
                 + " OR ".join(clauses) + " ORDER BY id")
        with self._lock:
            rows = self.conn.execute(query, params).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def find_by_name_or_ticker(self, name: str, ticker: str) -> Optional[Dict]:
        """Return the first coin that matches the name or the ticker."""
        candidates = self.find_candidates(name, ticker)
        return candidates[0] if candidates else None

    def insert_coin(self, coin: Cryptocurrency) -> int:
        """Insert a coin, or enrich an existing identical project.

        Returns the row id, or 0 when the coin has no usable name.
        Different projects that share a ticker are kept apart and flagged.
        """
        return self.store_coin(coin)[0]

    def store_coin(self, coin: Cryptocurrency) -> Tuple[int, bool]:
        """Store one coin and report whether it created a new row.

        Returns ``(row id, is_new)``. A record merged into an existing
        project returns that project's id and False. A record with no usable
        name returns ``(0, False)``.
        """
        name = (coin.name or "").strip()
        ticker = (coin.ticker or "").strip().upper()
        if not name:
            return 0, False
        coin.name = name
        coin.ticker = ticker

        candidates = self.find_candidates(name, ticker)
        same_project = None
        for candidate in candidates:
            same_name = candidate["name"].strip().lower() == name.lower()
            same_ticker = candidate["ticker"].strip().lower() == ticker.lower()
            if same_name and same_ticker:
                same_project = candidate
                break

        if same_project is not None:
            self._merge_into(same_project, coin)
            return same_project["id"], False

        if candidates:
            # Same ticker or same name, but not the same project.
            coin.is_duplicate = True
            coin.duplicate_of_id = candidates[0]["id"]

        return self._insert_new(coin), True

    def _merge_into(self, existing: Dict, coin: Cryptocurrency) -> None:
        """Fill missing fields of an existing project with new evidence."""
        merged = Cryptocurrency.from_dict(existing)
        for field in FILL_FIELDS:
            if not getattr(merged, field) and getattr(coin, field):
                setattr(merged, field, getattr(coin, field))
        old_rank = CLASSIFICATION_RANK.get(merged.classification, 0)
        new_rank = CLASSIFICATION_RANK.get(coin.classification, 0)
        if new_rank > old_rank:
            merged.classification = coin.classification
        merged.last_updated = coin.last_updated
        self.update_coin(merged)

    def _insert_new(self, coin: Cryptocurrency) -> int:
        """Insert a brand-new row."""
        with self._lock:
            cursor = self.conn.execute(
                """INSERT INTO cryptocurrencies
                   (name, ticker, website, github_repo, blockchain_explorer,
                    algorithm, consensus, description, source, discovery_date,
                    last_updated, classification, is_duplicate, duplicate_of_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (coin.name, coin.ticker, coin.website, coin.github_repo,
                 coin.blockchain_explorer, coin.algorithm, coin.consensus,
                 coin.description, coin.source, coin.discovery_date,
                 coin.last_updated, coin.classification,
                 1 if coin.is_duplicate else 0,
                 int(coin.duplicate_of_id or 0)),
            )
            self._commit()
            return int(cursor.lastrowid or 0)

    def get_all_coins(self) -> List[Dict]:
        """Get all discovered cryptocurrencies, newest first."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM cryptocurrencies ORDER BY discovery_date DESC, id DESC"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_coins_by_classification(self, classification: str) -> List[Dict]:
        """Get coins by classification."""
        with self._lock:
            rows = self.conn.execute(
                """SELECT * FROM cryptocurrencies WHERE classification = ?
                   ORDER BY discovery_date DESC""",
                (classification,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_coins_by_algorithm(self, algorithm: str) -> List[Dict]:
        """Get coins by algorithm (case-insensitive)."""
        with self._lock:
            rows = self.conn.execute(
                """SELECT * FROM cryptocurrencies WHERE LOWER(algorithm) = LOWER(?)
                   ORDER BY discovery_date DESC""",
                (algorithm,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count_recent_coins(self, days: int = 7) -> int:
        """Count coins discovered in the last N days, without loading them."""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        with self._lock:
            row = self.conn.execute(
                """SELECT COUNT(*) AS count FROM cryptocurrencies
                   WHERE discovery_date >= ?""",
                (cutoff,),
            ).fetchone()
        return int(row["count"]) if row else 0

    def get_recent_coins(self, days: int = 7) -> List[Dict]:
        """Get coins discovered in the last N days."""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        with self._lock:
            rows = self.conn.execute(
                """SELECT * FROM cryptocurrencies WHERE discovery_date >= ?
                   ORDER BY discovery_date DESC""",
                (cutoff,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count_coins(self) -> int:
        """Return the number of stored coins."""
        with self._lock:
            row = self.conn.execute(
                "SELECT COUNT(*) AS count FROM cryptocurrencies"
            ).fetchone()
        return int(row["count"]) if row else 0

    def update_coin(self, coin: Cryptocurrency) -> bool:
        """Update an existing coin."""
        try:
            if coin.id == 0:
                existing = self.find_by_name_or_ticker(coin.name, coin.ticker)
                if not existing:
                    return False
                coin.id = existing["id"]
            with self._lock:
                self.conn.execute(
                    """UPDATE cryptocurrencies
                       SET name = ?, ticker = ?, website = ?, github_repo = ?,
                           blockchain_explorer = ?, algorithm = ?, consensus = ?,
                           description = ?, source = ?, last_updated = ?,
                           classification = ?
                       WHERE id = ?""",
                    (coin.name, coin.ticker, coin.website, coin.github_repo,
                     coin.blockchain_explorer, coin.algorithm, coin.consensus,
                     coin.description, coin.source, coin.last_updated,
                     coin.classification, coin.id),
                )
                self._commit()
            return True
        except Exception as exc:  # noqa: BLE001 - database errors must not crash the UI
            logger.error("Error updating coin: %s", exc)
            return False

    def delete_coin(self, coin_id: int) -> bool:
        """Delete a coin by id."""
        try:
            with self._lock:
                self.conn.execute(
                    "DELETE FROM cryptocurrencies WHERE id = ?", (coin_id,)
                )
                self.conn.commit()
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("Error deleting coin: %s", exc)
            return False

    # ------------------------------------------------------------ sources

    def set_source_enabled(self, name: str, enabled: bool) -> bool:
        """Enable or disable a discovery source."""
        try:
            with self._lock:
                self.conn.execute(
                    """INSERT INTO discovery_sources (name, enabled)
                       VALUES (?, ?)
                       ON CONFLICT(name) DO UPDATE SET enabled = ?""",
                    (name, 1 if enabled else 0, 1 if enabled else 0),
                )
                self.conn.commit()
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("Error changing source state: %s", exc)
            return False

    def get_source(self, name: str) -> Optional[Dict]:
        """Get a discovery source by name."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM discovery_sources WHERE name = ?", (name,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def get_all_sources(self) -> List[Dict]:
        """Get all discovery sources."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM discovery_sources ORDER BY name"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def record_scan(self, name: str, status: str, error: str = "",
                    coins: int = 0) -> None:
        """Record the result of one source scan."""
        scanned = datetime.now().isoformat()
        try:
            with self._lock:
                self.conn.execute(
                    """INSERT INTO discovery_sources
                           (name, last_scanned, scan_status, error_message,
                            coins_discovered)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(name) DO UPDATE SET
                           last_scanned = excluded.last_scanned,
                           scan_status = excluded.scan_status,
                           error_message = excluded.error_message,
                           coins_discovered = excluded.coins_discovered""",
                    (name, scanned, status, error[:500], int(coins)),
                )
                self.conn.commit()
        except Exception as exc:  # noqa: BLE001
            logger.error("Error recording scan for %s: %s", name, exc)

    def get_last_scan(self) -> str:
        """Return the newest scan timestamp, or an empty string."""
        with self._lock:
            row = self.conn.execute(
                "SELECT MAX(last_scanned) AS last FROM discovery_sources"
            ).fetchone()
        if row and row["last"]:
            return str(row["last"])
        return ""

    # ------------------------------------------------------------ algorithms

    def set_algorithm_info(self, info: AlgorithmInfo) -> bool:
        """Set algorithm classification info."""
        try:
            with self._lock:
                self.conn.execute(
                    """INSERT INTO algorithms
                           (name, is_cpu_friendly, category, known_projects)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(name) DO UPDATE SET
                           is_cpu_friendly = excluded.is_cpu_friendly,
                           category = excluded.category,
                           known_projects = excluded.known_projects""",
                    (info.name, 1 if info.is_cpu_friendly else 0, info.category,
                     info.known_projects),
                )
                self.conn.commit()
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("Error saving algorithm: %s", exc)
            return False

    def get_algorithm_info(self, name: str) -> Optional[Dict]:
        """Get algorithm info."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM algorithms WHERE name = ?", (name,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def get_all_algorithms(self) -> List[Dict]:
        """Get all algorithm info."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM algorithms ORDER BY name"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ------------------------------------------------------------- statistics

    def get_classification_stats(self) -> Dict[str, int]:
        """Get coin counts by classification label."""
        stats: Dict[str, int] = {}
        labels = [
            ("discovered", "Discovered"),
            ("potential_pow", "Potential Proof-of-Work"),
            ("potentially_cpu_mineable", "Potentially CPU-mineable"),
            ("requires_verification", "Requires verification"),
            ("unknown", "Unknown"),
        ]
        with self._lock:
            for key, label in labels:
                row = self.conn.execute(
                    "SELECT COUNT(*) AS count FROM cryptocurrencies "
                    "WHERE classification = ?",
                    (key,),
                ).fetchone()
                stats[label] = int(row["count"]) if row else 0
        return stats

    def get_distinct_values(self, column: str) -> List[str]:
        """Return sorted distinct non-empty values for a known column."""
        allowed = {"algorithm", "consensus", "classification", "source"}
        if column not in allowed:
            raise ValueError(f"Unsupported column: {column}")
        with self._lock:
            rows = self.conn.execute(
                f"SELECT DISTINCT {column} AS value FROM cryptocurrencies "
                f"WHERE {column} IS NOT NULL AND TRIM({column}) != '' "
                f"ORDER BY {column}"
            ).fetchall()
        return [str(row["value"]) for row in rows if row["value"]]

    # --------------------------------------------------------------- settings

    def set_setting(self, key: str, value: str) -> bool:
        """Save one application setting."""
        try:
            with self._lock:
                self.conn.execute(
                    """INSERT INTO settings (key, value) VALUES (?, ?)
                       ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                    (key, str(value)),
                )
                self.conn.commit()
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("Error saving setting %s: %s", key, exc)
            return False

    def get_setting(self, key: str, default: str = "") -> str:
        """Read one application setting."""
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
        return str(row["value"]) if row else default
