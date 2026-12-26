"""SQLite database operations for Project Nebula.

The connection is shared with the background scan thread, so it is opened with
``check_same_thread=False`` and every operation is protected by a lock.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional, Tuple

from .classification import (classify_coin, display_algorithm,
                             normalize_algorithm, normalize_name_key)
from . import fees
from .config import (
    CLASSIFICATION_RANK,
    CPU_FRIENDLY_ALGORITHMS,
    CURATED_COINS,
    POW_ALGORITHMS,
    SOURCE_DEFINITIONS,
)
from .models import AlgorithmInfo, Cryptocurrency

# Settings that hold the transaction fee rule and its administrator password.
FEE_ENABLED_KEY = "transaction_fee_enabled"
FEE_PERCENT_KEY = "transaction_fee_percent"
FEE_PASSWORD_KEY = "transaction_fee_admin_password"

logger = logging.getLogger(__name__)

# Algorithm values that name no algorithm. A specific fact replaces them.
VAGUE_ALGORITHMS = {
    "various algo",
    "various algo.",
    "various",
    "various algorithms",
    "various algs",
    "several",
    "multiple",
    "multi",
    "other",
    "unknown",
    "n/a",
    "none",
    "-",
}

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
        self._ensure_fee_defaults()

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

                CREATE TABLE IF NOT EXISTS coin_external_ids (
                    coin_id INTEGER NOT NULL,
                    source TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    PRIMARY KEY (coin_id, source)
                );
                CREATE INDEX IF NOT EXISTS idx_external_ids
                    ON coin_external_ids(external_id);

                CREATE TABLE IF NOT EXISTS coin_details (
                    coin_id INTEGER NOT NULL,
                    source TEXT NOT NULL,
                    name TEXT,
                    algorithm TEXT,
                    consensus TEXT,
                    description TEXT,
                    homepage TEXT,
                    github TEXT,
                    explorer TEXT,
                    genesis_date TEXT,
                    categories TEXT,
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY (coin_id, source)
                );

                CREATE TABLE IF NOT EXISTS verifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    coin_id INTEGER NOT NULL,
                    field TEXT NOT NULL,
                    value TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    confidence INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT '',
                    evidence TEXT NOT NULL DEFAULT '',
                    checked_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_verifications_coin
                    ON verifications(coin_id);

                CREATE TABLE IF NOT EXISTS cpu_assessments (
                    coin_id INTEGER PRIMARY KEY,
                    verdict TEXT NOT NULL,
                    score INTEGER NOT NULL DEFAULT 0,
                    reasons TEXT NOT NULL DEFAULT '',
                    profile TEXT NOT NULL DEFAULT '',
                    checked_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pools (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    fee REAL,
                    miners INTEGER,
                    hashrate TEXT,
                    payout_schemes TEXT,
                    coins TEXT NOT NULL DEFAULT '',
                    confidence INTEGER NOT NULL DEFAULT 0,
                    last_metric_at TEXT,
                    fetched_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pool_coins (
                    pool_id TEXT NOT NULL,
                    ticker TEXT NOT NULL,
                    coin_name TEXT NOT NULL DEFAULT '',
                    name_key TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (pool_id, ticker, name_key)
                );
                CREATE INDEX IF NOT EXISTS idx_pool_coins_ticker
                    ON pool_coins(ticker);

                CREATE TABLE IF NOT EXISTS coin_networks (
                    symbol TEXT NOT NULL,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL,
                    algorithm TEXT NOT NULL DEFAULT '',
                    hashrate REAL,
                    unit TEXT NOT NULL DEFAULT '',
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY (symbol, name_key)
                );

                CREATE TABLE IF NOT EXISTS wallets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    coin_id INTEGER NOT NULL,
                    address TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(coin_id, address)
                );

                CREATE TABLE IF NOT EXISTS mining_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    coin_id INTEGER NOT NULL,
                    wallet_id INTEGER NOT NULL DEFAULT 0,
                    pool_domain TEXT NOT NULL DEFAULT '',
                    miner TEXT NOT NULL DEFAULT '',
                    threads INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    status TEXT NOT NULL DEFAULT 'running'
                );

                CREATE TABLE IF NOT EXISTS rewards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wallet_id INTEGER NOT NULL,
                    coin_id INTEGER NOT NULL,
                    amount REAL NOT NULL DEFAULT 0,
                    note TEXT NOT NULL DEFAULT '',
                    recorded_at TEXT NOT NULL
                );

                -- Amounts are text so an eight-place decimal stays exact.
                -- The reference is unique: a fee cannot be charged twice for
                -- one transaction.
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reference TEXT NOT NULL UNIQUE,
                    coin_id INTEGER NOT NULL DEFAULT 0,
                    wallet_id INTEGER NOT NULL DEFAULT 0,
                    original_amount TEXT NOT NULL,
                    fee_enabled INTEGER NOT NULL DEFAULT 1,
                    fee_percent TEXT NOT NULL,
                    fee_amount TEXT NOT NULL,
                    total_amount TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_transactions_created
                    ON transactions(created_at);

                CREATE TABLE IF NOT EXISTS scan_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    trigger TEXT NOT NULL DEFAULT 'manual',
                    coins_new INTEGER NOT NULL DEFAULT 0,
                    coins_merged INTEGER NOT NULL DEFAULT 0,
                    failed_sources INTEGER NOT NULL DEFAULT 0,
                    cancelled INTEGER NOT NULL DEFAULT 0
                );
            """)
            # Older databases stored only the ticker. Rebuild that cache so a
            # shared ticker can no longer link a pool to the wrong coin.
            columns = {row["name"] for row in self.conn.execute(
                "PRAGMA table_info(pool_coins)")}
            if "name_key" not in columns:
                self.conn.executescript("""
                    DROP TABLE IF EXISTS pool_coins;
                    CREATE TABLE pool_coins (
                        pool_id TEXT NOT NULL,
                        ticker TEXT NOT NULL,
                        coin_name TEXT NOT NULL DEFAULT '',
                        name_key TEXT NOT NULL DEFAULT '',
                        PRIMARY KEY (pool_id, ticker, name_key)
                    );
                    CREATE INDEX IF NOT EXISTS idx_pool_coins_ticker
                        ON pool_coins(ticker);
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

    def ensure_curated_coins(self) -> int:
        """Add the curated coins, or fill the gaps in the ones already stored.

        Safe to call more than once. A coin is added only when no coin with
        the same ticker and the same name exists; a name that differs only in
        spaces or punctuation is the same coin. When the row exists, an empty
        field is filled from the curated facts. A coin that a source listed
        without an algorithm therefore reaches the Mining page after an
        upgrade. The database constructor does not call this, so scans and
        tests still start with an empty catalogue.
        """
        changed = 0
        now = datetime.now().isoformat()
        with self._lock:
            for info in CURATED_COINS:
                row = self.conn.execute(
                    """SELECT * FROM cryptocurrencies
                       WHERE ticker = ? COLLATE NOCASE
                         AND (name = ? COLLATE NOCASE
                              OR lower(replace(replace(name, ' ', ''),
                                               '-', '')) = ?)
                       ORDER BY (name = ? COLLATE NOCASE) DESC, id
                       LIMIT 1""",
                    (info["ticker"], info["name"],
                     normalize_name_key(info["name"]), info["name"]),
                ).fetchone()
                if row is not None:
                    changed += self._fill_curated_coin(row, info, now)
                    continue
                classification = classify_coin(
                    info.get("algorithm"), info.get("consensus"),
                    info.get("description"))
                self.conn.execute(
                    """INSERT INTO cryptocurrencies
                       (name, ticker, website, github_repo,
                        blockchain_explorer, algorithm, consensus, description,
                        source, discovery_date, last_updated, classification,
                        is_duplicate, duplicate_of_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)""",
                    (info["name"], info["ticker"], info.get("website", ""),
                     info.get("github_repo", ""),
                     info.get("blockchain_explorer", ""),
                     info.get("algorithm", ""), info.get("consensus", ""),
                     info.get("description", ""), info.get("source", "curated"),
                     now, now, classification),
                )
                changed += 1
            self._commit()
        return changed

    def _fill_curated_coin(self, row, info: Dict, now: str) -> int:
        """Fill the empty fields of a stored curated coin. 1 means changed."""
        updates: List[str] = []
        values: List = []
        for field in FILL_FIELDS:
            wanted = str(info.get(field) or "").strip()
            stored = str(row[field] or "").strip()
            if field == "algorithm" and stored.lower() in VAGUE_ALGORITHMS \
                    and wanted:
                # "Various Algo" is not an algorithm. A known fact wins.
                updates.append("algorithm = ?")
                values.append(wanted)
                continue
            if wanted and not stored:
                updates.append(f"{field} = ?")
                values.append(wanted)
        if not updates:
            return 0
        algorithm = str(row["algorithm"] or "").strip()
        if algorithm.lower() in VAGUE_ALGORITHMS or not algorithm:
            algorithm = str(info.get("algorithm") or algorithm)
        consensus = str(row["consensus"] or "").strip() \
            or str(info.get("consensus") or "")
        description = str(row["description"] or "").strip() \
            or str(info.get("description") or "")
        classification = classify_coin(algorithm, consensus, description)
        if CLASSIFICATION_RANK.get(classification, 0) > \
                CLASSIFICATION_RANK.get(str(row["classification"]), 0):
            updates.append("classification = ?")
            values.append(classification)
        updates.append("last_updated = ?")
        values.append(now)
        values.append(int(row["id"]))
        self.conn.execute(
            f"UPDATE cryptocurrencies SET {', '.join(updates)} WHERE id = ?",
            values)
        return 1

    def reclassify_known_algorithms(self) -> int:
        """Raise the classification of coins whose algorithm is now known.

        A new release learns algorithm names, and an older catalogue stored
        some of them as unknown. This runs at start-up. It only raises a
        classification, so no coin loses its place. The return value is the
        number of changed rows.
        """
        changed = 0
        with self._lock:
            rows = self.conn.execute(
                """SELECT id, algorithm, consensus, description, classification
                   FROM cryptocurrencies
                   WHERE COALESCE(TRIM(algorithm), '') != ''"""
            ).fetchall()
            for row in rows:
                new = classify_coin(row["algorithm"], row["consensus"],
                                    row["description"])
                current = str(row["classification"] or "")
                if CLASSIFICATION_RANK.get(new, 0) > \
                        CLASSIFICATION_RANK.get(current, 0):
                    self.conn.execute(
                        "UPDATE cryptocurrencies SET classification = ? "
                        "WHERE id = ?", (new, int(row["id"])))
                    changed += 1
            self._commit()
        return changed

    def add_manual_coin(self, name: str, ticker: str, algorithm: str,
                        website: str = "") -> int:
        """Add one coin by hand. Return its id, or 0 for a duplicate.

        The coin gets a proof-of-work classification from the algorithm, so it
        appears in the Mining tab at once. A coin is a duplicate only when
        both the name and the ticker match.
        """
        name = (name or "").strip()
        ticker = (ticker or "").strip().upper()
        key = (algorithm or "").strip().lower()
        if not name or not ticker or not key:
            return 0
        with self._lock:
            row = self.conn.execute(
                """SELECT id FROM cryptocurrencies
                   WHERE ticker = ? COLLATE NOCASE
                     AND name = ? COLLATE NOCASE""",
                (ticker, name),
            ).fetchone()
            if row:
                return 0
        coin = Cryptocurrency(
            name=name,
            ticker=ticker,
            website=(website or "").strip(),
            algorithm=display_algorithm(key),
            consensus="Proof-of-Work",
            source="manual",
            # The user names the coin and its algorithm, so it is offered in
            # the Mining page at once. That is the point of adding it by hand.
            classification="potentially_cpu_mineable",
        )
        return self._insert_new(coin)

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

    def get_catalogue_coins(self) -> List[Dict]:
        """Get the rows that a user can browse as coins, newest first.

        A repository source reports projects, not coins, and a project has no
        ticker. Those rows are not coins, so they stay out of the lists.
        """
        return [coin for coin in self.get_all_coins()
                if str(coin.get("ticker") or "").strip()]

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

    # ------------------------------------------------------------ intelligence

    def set_external_id(self, coin_id: int, source: str,
                        external_id: str) -> None:
        """Remember the id a source uses for a coin."""
        external_id = (external_id or "").strip()[:200]
        if not coin_id or not source or not external_id:
            return
        try:
            with self._lock:
                self.conn.execute(
                    """INSERT INTO coin_external_ids (coin_id, source, external_id)
                       VALUES (?, ?, ?)
                       ON CONFLICT(coin_id, source) DO UPDATE SET
                           external_id = excluded.external_id""",
                    (coin_id, source, external_id),
                )
                self._commit()
        except sqlite3.Error as exc:
            logger.error("Error saving external id for %s: %s", coin_id, exc)

    def get_external_ids(self, coin_id: int) -> Dict[str, str]:
        """Return ``{source: external id}`` for one coin."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT source, external_id FROM coin_external_ids WHERE coin_id = ?",
                (coin_id,),
            ).fetchall()
        return {row["source"]: row["external_id"] for row in rows}

    def save_details(self, coin_id: int, source: str, details: Dict) -> None:
        """Store or replace the detail record of one source for one coin."""
        now = datetime.now().isoformat()
        with self._lock:
            self.conn.execute(
                """INSERT INTO coin_details
                       (coin_id, source, name, algorithm, consensus, description,
                        homepage, github, explorer, genesis_date, categories,
                        fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(coin_id, source) DO UPDATE SET
                       name = excluded.name,
                       algorithm = excluded.algorithm,
                       consensus = excluded.consensus,
                       description = excluded.description,
                       homepage = excluded.homepage,
                       github = excluded.github,
                       explorer = excluded.explorer,
                       genesis_date = excluded.genesis_date,
                       categories = excluded.categories,
                       fetched_at = excluded.fetched_at""",
                (coin_id, source, details.get("name", ""),
                 details.get("algorithm", ""), details.get("consensus", ""),
                 details.get("description", ""), details.get("homepage", ""),
                 details.get("github", ""), details.get("explorer", ""),
                 details.get("genesis_date", ""), details.get("categories", ""),
                 now),
            )
            self._commit()

    def get_details(self, coin_id: int) -> List[Dict]:
        """Return every stored detail record for one coin."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM coin_details WHERE coin_id = ? ORDER BY source",
                (coin_id,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count_details(self) -> int:
        """Return the number of coins that have at least one detail record."""
        with self._lock:
            row = self.conn.execute(
                "SELECT COUNT(DISTINCT coin_id) AS count FROM coin_details"
            ).fetchone()
        return int(row["count"]) if row else 0

    def coins_to_enrich(self, limit: int = 25,
                        only_unknown: bool = False) -> List[Dict]:
        """Return coins that have a source id but no detail record yet.

        Coins that look CPU-mineable come first, then proof-of-work coins.
        """
        where = "AND d.coin_id IS NULL" if only_unknown else ""
        query = f"""
            SELECT c.* FROM cryptocurrencies c
            JOIN coin_external_ids e ON e.coin_id = c.id
            LEFT JOIN coin_details d ON d.coin_id = c.id
            WHERE e.external_id != ''
              AND e.source IN ('coingecko', 'coinpaprika') {where}
            GROUP BY c.id
            ORDER BY CASE c.classification
                         WHEN 'potentially_cpu_mineable' THEN 0
                         WHEN 'potential_pow' THEN 1
                         WHEN 'requires_verification' THEN 2
                         ELSE 3 END,
                     c.id
            LIMIT ?
        """
        with self._lock:
            rows = self.conn.execute(query, (int(limit),)).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def coins_to_verify(self, limit: int = 25) -> List[Dict]:
        """Return coins that can be checked and have no result yet."""
        query = """
            SELECT c.* FROM cryptocurrencies c
            WHERE (EXISTS (SELECT 1 FROM coin_details d WHERE d.coin_id = c.id)
                   OR COALESCE(TRIM(c.website), '') != ''
                   OR COALESCE(TRIM(c.github_repo), '') != '')
              AND NOT EXISTS (SELECT 1 FROM verifications v WHERE v.coin_id = c.id)
            ORDER BY CASE c.classification
                         WHEN 'potentially_cpu_mineable' THEN 0
                         WHEN 'potential_pow' THEN 1
                         ELSE 2 END,
                     c.id
            LIMIT ?
        """
        with self._lock:
            rows = self.conn.execute(query, (int(limit),)).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def coins_to_assess(self, limit: int = 500) -> List[Dict]:
        """Return coins with an algorithm and no CPU result yet."""
        query = """
            SELECT c.* FROM cryptocurrencies c
            WHERE COALESCE(TRIM(c.algorithm), '') != ''
              AND NOT EXISTS (SELECT 1 FROM cpu_assessments a
                              WHERE a.coin_id = c.id)
            ORDER BY CASE c.classification
                         WHEN 'potentially_cpu_mineable' THEN 0
                         WHEN 'potential_pow' THEN 1
                         ELSE 2 END,
                     c.id
            LIMIT ?
        """
        with self._lock:
            rows = self.conn.execute(query, (int(limit),)).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_coin(self, coin_id: int) -> Optional[Dict]:
        """Return one coin row by id."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM cryptocurrencies WHERE id = ?", (coin_id,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def apply_details_to_coin(self, coin_id: int, details: List[Dict]) -> List[str]:
        """Fill empty coin fields from detail records.

        Only missing values are written, so discovery data is never overwritten
        by a later source. Returns the names of the fields that changed.
        """
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM cryptocurrencies WHERE id = ?", (coin_id,)
            ).fetchone()
        if not row:
            return []
        coin = Cryptocurrency.from_dict(dict(row))
        changed: List[str] = []
        pairs = (
            ("website", "homepage"),
            ("github_repo", "github"),
            ("blockchain_explorer", "explorer"),
            ("algorithm", "algorithm"),
            ("consensus", "consensus"),
            ("description", "description"),
        )
        for field, key in pairs:
            if getattr(coin, field):
                continue
            for detail in details:
                value = (detail.get(key) or "").strip()
                if value:
                    if key == "algorithm":
                        from .classification import display_algorithm
                        value = display_algorithm(value)
                    setattr(coin, field, value)
                    changed.append(field)
                    break

        if "algorithm" in changed or "consensus" in changed:
            from .classification import classify_coin
            new_class = classify_coin(
                coin.algorithm, coin.consensus, coin.description
            )
            if CLASSIFICATION_RANK.get(new_class, 0) > CLASSIFICATION_RANK.get(
                    coin.classification, 0):
                coin.classification = new_class
                changed.append("classification")

        if changed:
            coin.last_updated = datetime.now().isoformat()
            self.update_coin(coin)
        return changed

    def replace_verifications(self, coin_id: int, rows: List[Dict]) -> None:
        """Replace the current verification records of one coin."""
        now = datetime.now().isoformat()
        with self._lock:
            self.conn.execute(
                "DELETE FROM verifications WHERE coin_id = ?", (coin_id,)
            )
            for row in rows:
                self.conn.execute(
                    """INSERT INTO verifications
                           (coin_id, field, value, status, confidence, source,
                            evidence, checked_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (coin_id, row.get("field", ""), row.get("value", ""),
                     row.get("status", "unverified"),
                     int(row.get("confidence", 0)), row.get("source", ""),
                     row.get("evidence", "")[:1000], now),
                )
            self._commit()

    def get_verifications(self, coin_id: int) -> List[Dict]:
        """Return the verification records of one coin."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM verifications WHERE coin_id = ? ORDER BY id",
                (coin_id,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count_verified_coins(self) -> int:
        """Return the number of coins with at least one confirmed field."""
        with self._lock:
            row = self.conn.execute(
                """SELECT COUNT(DISTINCT coin_id) AS count FROM verifications
                   WHERE status = 'confirmed'"""
            ).fetchone()
        return int(row["count"]) if row else 0

    def save_cpu_assessment(self, coin_id: int, verdict: str, score: int,
                            reasons: str, profile: str) -> None:
        """Store the CPU fit result of one coin."""
        now = datetime.now().isoformat()
        with self._lock:
            self.conn.execute(
                """INSERT INTO cpu_assessments
                       (coin_id, verdict, score, reasons, profile, checked_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(coin_id) DO UPDATE SET
                       verdict = excluded.verdict,
                       score = excluded.score,
                       reasons = excluded.reasons,
                       profile = excluded.profile,
                       checked_at = excluded.checked_at""",
                (coin_id, verdict, int(score), reasons, profile, now),
            )
            self._commit()

    def get_cpu_assessment(self, coin_id: int) -> Optional[Dict]:
        """Return the stored CPU fit result of one coin."""
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM cpu_assessments WHERE coin_id = ?", (coin_id,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def count_cpu_assessments(self) -> int:
        """Return the number of assessed coins."""
        with self._lock:
            row = self.conn.execute(
                "SELECT COUNT(*) AS count FROM cpu_assessments"
            ).fetchone()
        return int(row["count"]) if row else 0

    def replace_pools(self, pool_rows: List[Dict]) -> int:
        """Replace the whole pool directory. Return the stored pool count."""
        now = datetime.now().isoformat()
        with self._lock:
            self.conn.execute("DELETE FROM pool_coins")
            self.conn.execute("DELETE FROM pools")
            for pool in pool_rows:
                self.conn.execute(
                    """INSERT OR REPLACE INTO pools
                           (id, name, domain, fee, miners, hashrate,
                            payout_schemes, coins, confidence, last_metric_at,
                            fetched_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (pool["id"], pool["name"], pool["domain"], pool.get("fee"),
                     pool.get("miners"), pool.get("hashrate", ""),
                     pool.get("payout_schemes", ""),
                     " ".join(pool.get("coins", []))[:20000],
                     int(pool.get("confidence", 0)),
                     pool.get("last_metric_at", ""), now),
                )
                for ref in pool.get("coin_refs", []):
                    ticker = str(ref.get("symbol", "")).upper()[:20]
                    name = str(ref.get("name", "")).strip()[:120]
                    key = normalize_name_key(name)
                    if not ticker or not key:
                        continue
                    self.conn.execute(
                        """INSERT OR IGNORE INTO pool_coins
                               (pool_id, ticker, coin_name, name_key)
                           VALUES (?, ?, ?, ?)""",
                        (pool["id"], ticker, name, key),
                    )
            self._commit()
        return len(pool_rows)

    def get_pools_for_ticker(self, ticker: str, name: str = "",
                             limit: int = 10) -> List[Dict]:
        """Return pools that list both the ticker and the coin name.

        A shared ticker alone is not evidence: many different coins use the
        same short ticker. An empty name returns nothing.
        """
        ticker = (ticker or "").strip().upper()
        key = normalize_name_key(name)
        if not ticker or not key:
            return []
        with self._lock:
            rows = self.conn.execute(
                """SELECT p.* FROM pools p
                   JOIN pool_coins pc ON pc.pool_id = p.id
                   WHERE pc.ticker = ? AND pc.name_key = ?
                   ORDER BY COALESCE(p.miners, -1) DESC, p.confidence DESC,
                            p.fee ASC
                   LIMIT ?""",
                (ticker, key, int(limit)),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def count_pools(self) -> int:
        """Return the number of stored pools."""
        with self._lock:
            row = self.conn.execute("SELECT COUNT(*) AS count FROM pools").fetchone()
        return int(row["count"]) if row else 0

    def get_mineable_coins(self, limit: int = 200,
                           algorithms: Optional[List[str]] = None) -> List[Dict]:
        """Return the coins that a miner can be pointed at.

        A coin is listed when its classification says it is CPU-mineable, or
        when its stored algorithm is one of the ``algorithms`` keys. The
        second rule catches a coin whose algorithm a source wrote in its own
        words, such as "RandomX Variants". A coin without any algorithm is
        never listed, because no miner command can be built for it.
        """
        wanted = {normalize_algorithm(name) for name in (algorithms or [])}
        wanted.discard("")
        with self._lock:
            rows = self.conn.execute(
                """SELECT * FROM cryptocurrencies
                   WHERE COALESCE(TRIM(algorithm), '') != ''
                   ORDER BY name"""
            ).fetchall()
        coins = []
        for row in rows:
            coin = self._row_to_dict(row)
            # A source sometimes stores a repository instead of a coin, and a
            # coin without a ticker cannot be mined. Keep the list to coins.
            if not str(coin.get("ticker") or "").strip():
                continue
            if coin["classification"] == "potentially_cpu_mineable":
                coins.append(coin)
            elif wanted and normalize_algorithm(coin["algorithm"]) in wanted:
                coins.append(coin)
            if len(coins) >= int(limit):
                break
        return coins

    # ----------------------------------------------------------- coin networks

    def replace_coin_networks(self, rows: List[Dict]) -> int:
        """Replace the coin network table from the pool directory."""
        now = datetime.now().isoformat()
        with self._lock:
            self.conn.execute("DELETE FROM coin_networks")
            for row in rows:
                self.conn.execute(
                    """INSERT OR REPLACE INTO coin_networks
                           (symbol, name, name_key, algorithm, hashrate, unit,
                            fetched_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (row["symbol"], row["name"], row["name_key"],
                     row.get("algorithm", ""), row.get("hashrate"),
                     row.get("unit", ""), now),
                )
            self._commit()
        return len(rows)

    def import_directory_coins(self) -> int:
        """Add coins from the pool directory that the catalogue lacks.

        The directory is the free Mining Scan export. A coin is added only
        when no coin with the same ticker and name exists, so a second call
        adds nothing. The algorithm comes from the coin export when it has
        one, which lets CPU coins reach the Mining tab.
        """
        with self._lock:
            existing = {
                (str(row["ticker"] or "").upper(), normalize_name_key(row["name"]))
                for row in self.conn.execute(
                    "SELECT ticker, name FROM cryptocurrencies")
            }
            network_rows = self.conn.execute(
                "SELECT symbol, name, name_key, algorithm FROM coin_networks"
            ).fetchall()
            algorithms = {
                (str(row["symbol"] or "").upper(), row["name_key"]):
                    str(row["algorithm"] or "")
                for row in network_rows
            }
            candidates: Dict[Tuple[str, str], str] = {}
            for row in network_rows:
                symbol = str(row["symbol"] or "").strip().upper()[:20]
                name = str(row["name"] or "").strip()[:120]
                if symbol and name:
                    candidates[(symbol, name)] = str(row["algorithm"] or "")
            for row in self.conn.execute(
                    "SELECT DISTINCT ticker, coin_name FROM pool_coins"):
                symbol = str(row["ticker"] or "").strip().upper()[:20]
                name = str(row["coin_name"] or "").strip()[:120]
                if not symbol or not name:
                    continue
                key = (symbol, name)
                if key not in candidates:
                    candidates[key] = algorithms.get(
                        (symbol, normalize_name_key(name)), "")

            now = datetime.now().isoformat()
            added = 0
            for (symbol, name), algorithm in candidates.items():
                key = (symbol, normalize_name_key(name))
                if not key[1] or key in existing:
                    continue
                display = display_algorithm(algorithm)
                consensus = "Proof-of-Work" if display else ""
                self.conn.execute(
                    """INSERT INTO cryptocurrencies
                       (name, ticker, website, github_repo,
                        blockchain_explorer, algorithm, consensus, description,
                        source, discovery_date, last_updated, classification,
                        is_duplicate, duplicate_of_id)
                       VALUES (?, ?, '', '', '', ?, ?, '', 'mining-scan',
                               ?, ?, ?, 0, 0)""",
                    (name, symbol, display, consensus, now, now,
                     classify_coin(display, consensus)),
                )
                existing.add(key)
                added += 1
            self._commit()
        return added

    def get_coin_network(self, ticker: str, name: str = "") -> Optional[Dict]:
        """Return the network figures for one coin, matched on ticker and name."""
        ticker = (ticker or "").strip().upper()
        key = normalize_name_key(name)
        if not ticker or not key:
            return None
        with self._lock:
            row = self.conn.execute(
                """SELECT * FROM coin_networks
                   WHERE symbol = ? AND name_key = ?""",
                (ticker, key),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    # ---------------------------------------------------------------- wallets

    def add_wallet(self, coin_id: int, address: str, label: str = "") -> int:
        """Save a public wallet address. Returns its id, or 0."""
        address = (address or "").strip()
        if not coin_id or not address:
            return 0
        now = datetime.now().isoformat()
        try:
            with self._lock:
                cursor = self.conn.execute(
                    """INSERT INTO wallets (coin_id, address, label, created_at)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(coin_id, address) DO UPDATE SET
                           label = excluded.label""",
                    (coin_id, address[:200], (label or "")[:120], now),
                )
                self._commit()
                if cursor.lastrowid:
                    return int(cursor.lastrowid)
                row = self.conn.execute(
                    """SELECT id FROM wallets
                       WHERE coin_id = ? AND address = ?""",
                    (coin_id, address[:200]),
                ).fetchone()
            return int(row["id"]) if row else 0
        except sqlite3.Error as exc:
            logger.error("Error saving wallet: %s", exc)
            return 0

    def get_wallets(self, coin_id: Optional[int] = None) -> List[Dict]:
        """Return saved wallets, newest first."""
        with self._lock:
            if coin_id:
                rows = self.conn.execute(
                    """SELECT w.*, c.name AS coin_name, c.ticker AS ticker
                       FROM wallets w JOIN cryptocurrencies c ON c.id = w.coin_id
                       WHERE w.coin_id = ? ORDER BY w.id DESC""",
                    (coin_id,),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    """SELECT w.*, c.name AS coin_name, c.ticker AS ticker
                       FROM wallets w JOIN cryptocurrencies c ON c.id = w.coin_id
                       ORDER BY w.id DESC"""
                ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def delete_wallet(self, wallet_id: int) -> bool:
        """Delete one saved wallet."""
        with self._lock:
            self.conn.execute("DELETE FROM wallets WHERE id = ?", (wallet_id,))
            self._commit()
        return True

    # ------------------------------------------------------- sessions/rewards

    def add_mining_session(self, coin_id: int, wallet_id: int,
                           pool_domain: str, miner: str,
                           threads: int) -> int:
        """Record the start of a mining session."""
        now = datetime.now().isoformat()
        with self._lock:
            cursor = self.conn.execute(
                """INSERT INTO mining_sessions
                       (coin_id, wallet_id, pool_domain, miner, threads,
                        started_at, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'running')""",
                (coin_id, int(wallet_id), (pool_domain or "")[:200],
                 (miner or "")[:120], int(threads), now),
            )
            self._commit()
        return int(cursor.lastrowid or 0)

    def finish_mining_session(self, session_id: int, status: str) -> None:
        """Mark a mining session as stopped."""
        with self._lock:
            self.conn.execute(
                """UPDATE mining_sessions SET ended_at = ?, status = ?
                   WHERE id = ?""",
                (datetime.now().isoformat(), status[:40], int(session_id)),
            )
            self._commit()

    def get_mining_sessions(self, limit: int = 20) -> List[Dict]:
        """Return recent mining sessions."""
        with self._lock:
            rows = self.conn.execute(
                """SELECT s.*, c.name AS coin_name, c.ticker AS ticker
                   FROM mining_sessions s
                   JOIN cryptocurrencies c ON c.id = s.coin_id
                   ORDER BY s.id DESC LIMIT ?""",
                (int(limit),),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def add_reward(self, wallet_id: int, coin_id: int, amount: float,
                   note: str = "") -> int:
        """Record a reward for a wallet."""
        with self._lock:
            cursor = self.conn.execute(
                """INSERT INTO rewards
                       (wallet_id, coin_id, amount, note, recorded_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (int(wallet_id), int(coin_id), float(amount),
                 (note or "")[:200], datetime.now().isoformat()),
            )
            self._commit()
        return int(cursor.lastrowid or 0)

    def get_rewards(self, wallet_id: Optional[int] = None,
                    limit: int = 50) -> List[Dict]:
        """Return recorded rewards, newest first."""
        with self._lock:
            if wallet_id:
                rows = self.conn.execute(
                    """SELECT * FROM rewards WHERE wallet_id = ?
                       ORDER BY id DESC LIMIT ?""",
                    (int(wallet_id), int(limit)),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM rewards ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ----------------------------------------------------- transaction fees

    def _ensure_fee_defaults(self) -> None:
        """Store the default 1% fee when no fee setting exists yet."""
        with self._lock:
            for key, value in ((FEE_ENABLED_KEY, "1"),
                               (FEE_PERCENT_KEY, "1.0000")):
                self.conn.execute(
                    """INSERT INTO settings (key, value) VALUES (?, ?)
                       ON CONFLICT(key) DO NOTHING""",
                    (key, value),
                )
            self.conn.commit()

    def get_fee_settings(self) -> Dict:
        """Return the stored fee rule: enabled state and percentage."""
        enabled = self.get_setting(FEE_ENABLED_KEY, "1").strip().lower() \
            not in ("0", "false", "no", "off", "")
        percent = fees.parse_stored(
            self.get_setting(FEE_PERCENT_KEY, "1.0000"),
            str(fees.DEFAULT_FEE_PERCENT))
        return {
            "enabled": enabled,
            "percent": percent,
            "percent_text": fees.format_decimal(percent, 4),
            "has_password": self.has_admin_password(),
        }

    def has_admin_password(self) -> bool:
        """Return True when a fee administrator password is stored."""
        return bool(self.get_setting(FEE_PASSWORD_KEY, "").strip())

    def verify_admin_password(self, password: str) -> bool:
        """Return True when the password opens the fee settings."""
        return fees.verify_password(
            password, self.get_setting(FEE_PASSWORD_KEY, ""))

    def set_admin_password(self, new_password: str,
                           current_password: str = "") -> Tuple[bool, str]:
        """Set or replace the administrator password for fee settings."""
        if self.has_admin_password() \
                and not self.verify_admin_password(current_password):
            return False, "The current administrator password is not correct."
        try:
            stored = fees.hash_password(new_password)
        except fees.FeeError as error:
            return False, str(error)
        if not self.set_setting(FEE_PASSWORD_KEY, stored):
            return False, "The password could not be saved."
        return True, "The administrator password is saved."

    def save_fee_settings(self, enabled: bool, percent,
                          password: str) -> Tuple[bool, str]:
        """Save the fee rule after the administrator password is checked.

        The database validates the percentage, so the user interface cannot
        store a fee that the rule does not allow.
        """
        if not self.has_admin_password():
            return False, "Set an administrator password first."
        if not self.verify_admin_password(password):
            return False, "The administrator password is not correct."
        try:
            percent_value = fees.validate_fee_percent(percent)
        except fees.FeeError as error:
            return False, str(error)
        ok = self.set_setting(FEE_ENABLED_KEY, "1" if enabled else "0") \
            and self.set_setting(FEE_PERCENT_KEY,
                                 fees.format_decimal(percent_value, 4))
        if not ok:
            return False, "The fee settings could not be saved."
        return True, ("Transaction fees are now "
                      f"{'on' if enabled else 'off'} at "
                      f"{fees.format_decimal(percent_value, 4)}%.")

    def record_transaction(self, coin_id: int, wallet_id: int, amount,
                           note: str = "",
                           reference: str = "") -> Dict:
        """Store one transaction with the fee that the settings require.

        The fee is calculated here, not by the caller, so the stored numbers
        and the stored rule always agree. A reference identifies the
        transaction: a second call with the same reference returns the first
        record and charges no second fee.
        """
        settings = self.get_fee_settings()
        try:
            breakdown = fees.calculate_fee(
                amount, settings["percent"], settings["enabled"])
        except fees.FeeError as error:
            return {"ok": False, "id": 0, "reason": str(error),
                    "duplicate": False}
        ref = (reference or "").strip()[:80] or uuid.uuid4().hex
        now = datetime.now().isoformat()
        values = (
            ref, int(coin_id or 0), int(wallet_id or 0),
            fees.format_decimal(breakdown.original),
            1 if breakdown.enabled else 0,
            fees.format_decimal(breakdown.fee_percent, 4),
            fees.format_decimal(breakdown.fee_amount),
            fees.format_decimal(breakdown.total),
            (note or "")[:200], now,
        )
        with self._lock:
            existing = self.conn.execute(
                "SELECT id FROM transactions WHERE reference = ?", (ref,)
            ).fetchone()
            if existing:
                return self._transaction_result(
                    int(existing["id"]), breakdown, ref, duplicate=True)
            try:
                cursor = self.conn.execute(
                    """INSERT INTO transactions
                           (reference, coin_id, wallet_id, original_amount,
                            fee_enabled, fee_percent, fee_amount,
                            total_amount, note, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    values,
                )
                self._commit()
            except sqlite3.IntegrityError:
                row = self.conn.execute(
                    "SELECT id FROM transactions WHERE reference = ?", (ref,)
                ).fetchone()
                return self._transaction_result(
                    int(row["id"]) if row else 0, breakdown, ref,
                    duplicate=True)
        return self._transaction_result(
            int(cursor.lastrowid or 0), breakdown, ref)

    @staticmethod
    def _transaction_result(transaction_id: int, breakdown,
                            reference: str, duplicate: bool = False) -> Dict:
        """Return the saved fee numbers in one dictionary."""
        result = {"ok": not duplicate, "id": int(transaction_id),
                  "duplicate": duplicate, "reference": reference}
        result.update(breakdown.as_dict())
        if duplicate:
            result["reason"] = "This transaction is already recorded."
        else:
            result["reason"] = ""
        return result

    def get_transactions(self, limit: int = 50) -> List[Dict]:
        """Return recent transactions with their stored fee numbers."""
        with self._lock:
            rows = self.conn.execute(
                """SELECT t.*, c.name AS coin_name, c.ticker AS ticker
                   FROM transactions t
                   LEFT JOIN cryptocurrencies c ON c.id = t.coin_id
                   ORDER BY t.id DESC LIMIT ?""",
                (int(limit),),
            ).fetchall()
        records = []
        for row in rows:
            record = self._row_to_dict(row)
            record["original"] = fees.parse_stored(record["original_amount"])
            record["fee_percent_value"] = fees.parse_stored(
                record["fee_percent"])
            record["fee"] = fees.parse_stored(record["fee_amount"])
            record["total"] = fees.parse_stored(record["total_amount"])
            record["fee_charged"] = bool(record["fee_enabled"])
            records.append(record)
        return records

    def get_reward_total(self, wallet_id: int) -> float:
        """Return the recorded reward sum of one wallet."""
        with self._lock:
            row = self.conn.execute(
                """SELECT COALESCE(SUM(amount), 0) AS total FROM rewards
                   WHERE wallet_id = ?""",
                (int(wallet_id),),
            ).fetchone()
        return float(row["total"]) if row else 0.0

    # ------------------------------------------------------------ scan history

    def add_scan_run(self, trigger: str, summary: Dict) -> int:
        """Record one scan in the history table."""
        now = datetime.now().isoformat()
        with self._lock:
            cursor = self.conn.execute(
                """INSERT INTO scan_runs
                       (started_at, finished_at, trigger, coins_new,
                        coins_merged, failed_sources, cancelled)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (now, now, (trigger or "manual")[:20],
                 int(summary.get("coins_new", 0)),
                 int(summary.get("coins_merged", 0)),
                 int(summary.get("failed_sources", 0)),
                 1 if summary.get("cancelled") else 0),
            )
            self._commit()
        return int(cursor.lastrowid or 0)

    def get_scan_runs(self, limit: int = 10) -> List[Dict]:
        """Return recent scan runs, newest first."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM scan_runs ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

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
