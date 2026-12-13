"""Coin Explorer: details, intelligence, verification, CPU fit and pools."""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QTextEdit, QVBoxLayout, QWidget)

from ..background import TaskWorker
from ..cpu import VERDICT_LABELS, CpuEngine
from ..database import NebulaDatabase
from ..enrichment import EnrichmentEngine
from ..pools import PoolEngine
from ..verification import VerificationEngine
from .theme import HudButton, add_shadow

logger = logging.getLogger(__name__)

STATUS_WORDS = {
    "confirmed": "Confirmed",
    "conflict": "Conflict",
    "unreachable": "Unreachable",
    "unverified": "Unverified",
}


class CoinExplorerSection(QWidget):
    """Coin Explorer for one coin, with the Phase 2 to 5 tools."""

    data_changed = Signal()

    FIELDS = (
        ("name", "Name:"),
        ("ticker", "Ticker:"),
        ("algorithm", "Algorithm:"),
        ("consensus", "Consensus:"),
        ("website", "Website:"),
        ("github_repo", "GitHub:"),
        ("blockchain_explorer", "Blockchain Explorer:"),
        ("description", "Description:"),
        ("source", "Source:"),
        ("classification", "Verification status:"),
        ("duplicate", "Duplicate check:"),
        ("discovery_date", "Discovered:"),
        ("last_updated", "Last Updated:"),
    )

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._coin: Optional[Dict] = None
        self._worker: Optional[TaskWorker] = None
        self._init_ui()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        """Initialize the UI layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.title_label = QLabel("Select a coin in the Discover tab")
        self.title_label.setObjectName("panelTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        info_frame = QFrame()
        info_frame.setObjectName("card")
        add_shadow(info_frame, blur=22, offset_y=5)
        info_layout = QGridLayout(info_frame)
        info_layout.setContentsMargins(24, 16, 24, 16)
        info_layout.setVerticalSpacing(6)
        info_layout.setColumnStretch(1, 1)

        self._labels: Dict[str, QWidget] = {}
        for row, (key, label_text) in enumerate(self.FIELDS):
            label = QLabel(label_text)
            label.setStyleSheet("font-weight: bold;")
            label.setAlignment(Qt.AlignRight | Qt.AlignTop)
            if key == "description":
                # A wrapped label does not grow in a grid row. A small
                # read-only text box always renders the full text.
                value = QTextEdit()
                value.setReadOnly(True)
                value.setFrameShape(QFrame.NoFrame)
                value.setStyleSheet(
                    "QTextEdit { background: transparent; border: none; "
                    "color: #0a1a2a; font-size: 13px; }")
                value.setFixedHeight(58)
            else:
                value = QLabel("N/A")
                value.setWordWrap(True)
                value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            info_layout.addWidget(label, row, 0)
            info_layout.addWidget(value, row, 1)
            self._labels[key] = value

        layout.addWidget(info_frame)

        action_row = QHBoxLayout()
        self.fetch_button = HudButton("Fetch details")
        self.verify_button = HudButton("Verify")
        self.cpu_button = HudButton("Check CPU fit")
        self.pools_button = HudButton("Refresh pools")
        self.fetch_button.clicked.connect(self._fetch_details)
        self.verify_button.clicked.connect(self._verify_coin)
        self.cpu_button.clicked.connect(self._check_cpu)
        self.pools_button.clicked.connect(self._refresh_pools)
        for button in (self.fetch_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(False)
            action_row.addWidget(button)
        action_row.addStretch(1)
        self.status_label = QLabel("Select a coin to use these tools.")
        action_row.addWidget(self.status_label)
        layout.addLayout(action_row)

        panels = QGridLayout()
        panels.setSpacing(12)
        self.intelligence_label = self._panel(
            panels, "Intelligence", 0, 0)
        self.verification_label = self._panel(
            panels, "Verification", 0, 1)
        self.cpu_label = self._panel(panels, "CPU fit", 1, 0)
        self.pools_label = self._panel(panels, "Pools", 1, 1)
        panels.setColumnStretch(0, 1)
        panels.setColumnStretch(1, 1)
        layout.addLayout(panels, 1)

    @staticmethod
    def _panel(layout: QGridLayout, title: str, row: int,
               column: int) -> QTextEdit:
        """Add one titled text panel and return its read-only text box."""
        box = QGroupBox(title)
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(12, 10, 12, 10)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setFrameShape(QFrame.NoFrame)
        text.setStyleSheet(
            "QTextEdit { background: transparent; border: none; "
            "color: #0a1a2a; font-size: 13px; }")
        text.setMinimumHeight(120)
        box.setMinimumHeight(160)
        box_layout.addWidget(text)
        layout.addWidget(box, row, column)
        return text

    # ---------------------------------------------------------------- data

    def set_coin(self, coin_data: Dict) -> None:
        """Display one coin and its stored research results."""
        self._coin = coin_data
        self.title_label.setText(
            f"{coin_data.get('name', 'N/A')} ({coin_data.get('ticker', '')})"
        )

        for key, _ in self.FIELDS:
            if key == "duplicate":
                continue
            value = coin_data.get(key)
            text = str(value) if value else "N/A"
            if key in ("discovery_date", "last_updated") and value:
                text = str(value)[:10]
            if key == "classification":
                text = text.replace("_", " ").title()
            if key == "description" and len(text) > 600:
                text = text[:600].rstrip() + "..."
            self._labels[key].setText(text)

        if coin_data.get("is_duplicate") or coin_data.get("duplicate_of_id"):
            target = coin_data.get("duplicate_of_id") or "another entry"
            self._labels["duplicate"].setText(
                f"Flagged as a different project (related to coin id {target})"
            )
        else:
            self._labels["duplicate"].setText("No duplicate flag")

        for button in (self.fetch_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(True)
        self.status_label.setText("Ready.")
        self._refresh_panels()

    def clear(self) -> None:
        """Reset the view."""
        self._coin = None
        self.title_label.setText("Select a coin in the Discover tab")
        for label in self._labels.values():
            label.setText("N/A")
        for button in (self.fetch_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(False)
        self.status_label.setText("Select a coin to use these tools.")

    def _refresh_panels(self) -> None:
        """Read the stored research results of the selected coin."""
        self.intelligence_label.setText(self._details_text())
        self.verification_label.setText(self._verification_text())
        self.cpu_label.setText(self._cpu_text())
        self.pools_label.setText(self._pools_text())

    def _details_text(self) -> str:
        if not self.database or not self._coin:
            return "No coin selected."
        rows = self.database.get_details(self._coin["id"])
        if not rows:
            return "No detail records yet. Use Fetch details."
        lines = []
        for row in rows:
            parts = [str(row.get("source", "")).title()]
            if row.get("algorithm"):
                parts.append(str(row["algorithm"]))
            if row.get("consensus"):
                parts.append(str(row["consensus"]))
            if row.get("genesis_date"):
                parts.append(f"started {row['genesis_date']}")
            if row.get("categories"):
                parts.append(str(row["categories"])[:100])
            lines.append(" | ".join(parts))
        return "\n".join(lines)

    def _verification_text(self) -> str:
        if not self.database or not self._coin:
            return "No coin selected."
        rows = self.database.get_verifications(self._coin["id"])
        if not rows:
            return "Not checked yet. Use Verify."
        lines = []
        for row in rows[:5]:
            status = STATUS_WORDS.get(row.get("status"), row.get("status"))
            lines.append(
                f"{row.get('field')}: {status} "
                f"({row.get('confidence', 0)}%) — {row.get('evidence', '')}"
            )
        if len(rows) > 5:
            lines.append(f"+{len(rows) - 5} more checks")
        return "\n".join(lines)

    def _cpu_text(self) -> str:
        if not self.database or not self._coin:
            return "No coin selected."
        result = self.database.get_cpu_assessment(self._coin["id"])
        if not result:
            return "Not assessed yet. Use Check CPU fit."
        verdict = VERDICT_LABELS.get(result.get("verdict"), result.get("verdict"))
        lines = [f"{verdict}  (score {result.get('score', 0)}/100)"]
        if result.get("reasons"):
            lines.append(str(result["reasons"]))
        return "\n".join(lines)

    def _pools_text(self) -> str:
        if not self.database or not self._coin:
            return "No coin selected."
        if not self.database.count_pools():
            return "Pool directory is empty. Use Refresh pools."
        ticker = self._coin.get("ticker", "")
        name = self._coin.get("name", "")
        rows = self.database.get_pools_for_ticker(ticker, name, 5)
        if not rows:
            return (f"No pool lists {name or 'this coin'} {ticker}.".strip()
                    + " A pool must name the coin as well as the ticker.")
        lines = []
        for pool in rows:
            fee = pool.get("fee")
            fee_text = f"{fee:g}%" if isinstance(fee, (int, float)) else "fee n/a"
            miners = pool.get("miners")
            miners_text = f"{miners:,} miners" if isinstance(miners, int) else "miners n/a"
            lines.append(
                f"{pool.get('name')} — {fee_text}, {miners_text} "
                f"(https://{pool.get('domain')})"
            )
        return "\n".join(lines)

    # --------------------------------------------------------------- actions

    def _run(self, label: str, task) -> None:
        """Start one background task for the selected coin."""
        if not self.database or not self._coin:
            return
        if self._worker is not None and self._worker.isRunning():
            self.status_label.setText("A task is already running.")
            return
        self.status_label.setText(f"{label}...")
        for button in (self.fetch_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(False)
        worker = TaskWorker(task, self)
        worker.completed.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()

    def _fetch_details(self) -> None:
        coin_id = self._coin["id"] if self._coin else 0
        engine = EnrichmentEngine(self.database)
        self._run("Fetching details",
                  lambda progress, cancel: asyncio.run(
                      engine.enrich_coin(coin_id)))

    def _verify_coin(self) -> None:
        coin_id = self._coin["id"] if self._coin else 0
        engine = VerificationEngine(self.database)
        self._run("Checking sources and links",
                  lambda progress, cancel: asyncio.run(
                      engine.verify_coin(coin_id)))

    def _check_cpu(self) -> None:
        coin_id = self._coin["id"] if self._coin else 0
        engine = CpuEngine(self.database)
        self._run("Checking CPU fit",
                  lambda progress, cancel: engine.assess_one(coin_id))

    def _refresh_pools(self) -> None:
        engine = PoolEngine()
        engine.bind(self.database)

        def task(progress, cancel):
            return asyncio.run(engine.refresh(progress, cancel))

        self._run("Refreshing the pool directory", task)

    def _on_done(self, result: Dict) -> None:
        """Show the outcome and reload the stored results."""
        if self._coin and self.database:
            fresh = self.database.get_coin(self._coin["id"])
            if fresh:
                self._coin = fresh
                self.set_coin(fresh)
        message = self._describe(result)
        self.status_label.setText(message)
        self.data_changed.emit()

    @staticmethod
    def _describe(result: Dict) -> str:
        if not isinstance(result, dict):
            return "Done."
        if "pools" in result:
            return (f"Pools stored: {result.get('pools', 0)}. "
                    f"Coins covered: {result.get('coins_covered', 0)}. "
                    f"Coins added: {result.get('coins_added', 0)}.")
        if "coins_updated" in result:
            return (f"Detail records saved: {result.get('records_saved', 0)}. "
                    f"Failed: {result.get('failed', 0)}.")
        if "coins_checked" in result:
            return (f"Checked {result.get('coins_checked', 0)} coin. "
                    f"Confirmed: {result.get('confirmed', 0)}. "
                    f"Conflicts: {result.get('conflicts', 0)}.")
        if "verdict" in result:
            verdict = VERDICT_LABELS.get(result["verdict"], result["verdict"])
            return f"CPU fit: {verdict}, score {result.get('score', 0)}/100."
        return "Done."

    def _on_failed(self, message: str) -> None:
        self.status_label.setText(f"Failed: {message}")

    def _on_worker_finished(self) -> None:
        for button in (self.fetch_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(self._coin is not None)
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.deleteLater()
