"""Research tab: run the Phase 2 to 5 jobs over many coins."""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QProgressBar, QVBoxLayout, QWidget)

from ..background import TaskWorker
from ..cpu import CpuEngine
from ..database import NebulaDatabase
from ..enrichment import EnrichmentEngine
from ..pools import PoolEngine
from ..verification import VerificationEngine
from .theme import HudButton, add_shadow

logger = logging.getLogger(__name__)


class ResearchSection(QWidget):
    """Coverage counts and batch jobs for the intelligence pipeline."""

    data_changed = Signal()

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._worker: Optional[TaskWorker] = None
        self._init_ui()
        self.refresh()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        coverage = QGroupBox("Coverage")
        coverage_layout = QHBoxLayout(coverage)
        coverage_layout.setContentsMargins(14, 10, 14, 10)
        coverage_layout.setSpacing(10)
        self.coin_count_label = self._stat_card(coverage_layout, "Coins")
        self.details_count_label = self._stat_card(
            coverage_layout, "With details")
        self.verdict_count_label = self._stat_card(
            coverage_layout, "Verified")
        self.cpu_count_label = self._stat_card(
            coverage_layout, "CPU assessed")
        self.pool_count_label = self._stat_card(
            coverage_layout, "Pools")
        layout.addWidget(coverage)

        jobs = QGroupBox("Research jobs")
        jobs_layout = QVBoxLayout(jobs)
        jobs_layout.setContentsMargins(18, 14, 18, 14)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.enrich_button = HudButton("Enrich 25 coins")
        self.verify_button = HudButton("Verify 25 coins")
        self.cpu_button = HudButton("Assess 500 coins")
        self.pools_button = HudButton("Refresh pools")
        self.cancel_button = HudButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.enrich_button.clicked.connect(self._start_enrichment)
        self.verify_button.clicked.connect(self._start_verification)
        self.cpu_button.clicked.connect(self._start_cpu)
        self.pools_button.clicked.connect(self._start_pools)
        self.cancel_button.clicked.connect(self._cancel)
        for button in (self.enrich_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            buttons.addWidget(button)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        jobs_layout.addLayout(buttons)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        jobs_layout.addWidget(self.progress_bar)

        self.message_label = QLabel(
            "No research job has run in this session.")
        self.message_label.setWordWrap(True)
        jobs_layout.addWidget(self.message_label)

        note = QLabel(
            "Free public sources only. Detail records come from CoinGecko and "
            "CoinPaprika. Pools come from the Mining Scan directory. "
            "No miner is downloaded and nothing is mined."
        )
        note.setWordWrap(True)
        note.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        jobs_layout.addWidget(note)

        layout.addWidget(jobs)

        guide = QGroupBox("What each job does")
        guide_layout = QVBoxLayout(guide)
        guide_text = QLabel(
            "Enrich: reads coin details from CoinGecko and CoinPaprika.\n"
            "Verify: compares the stored facts with the public sources.\n"
            "Assess CPU: scores how well a coin fits a normal computer.\n"
            "Refresh pools: rebuilds the pool list from the Mining Scan "
            "directory.")
        guide_text.setWordWrap(True)
        guide_layout.addWidget(guide_text)
        layout.addWidget(guide)
        layout.addStretch(1)

    @staticmethod
    def _stat_card(layout: QHBoxLayout, title: str) -> QLabel:
        """Add one small count card and return its value label."""
        card = QFrame()
        card.setObjectName("statCard")
        add_shadow(card, blur=16, offset_y=3)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 10, 16, 12)
        card_layout.setSpacing(2)
        name = QLabel(title)
        name.setProperty("class", "stat-label")
        value = QLabel("0")
        value.setProperty("class", "stat-count")
        card_layout.addWidget(name)
        card_layout.addWidget(value)
        layout.addWidget(card, 1)
        return value

    # ---------------------------------------------------------------- data

    def refresh(self) -> None:
        """Reload the coverage counts."""
        if not self.database:
            return
        try:
            self.coin_count_label.setText(
                f"{self.database.count_coins():,}")
            self.details_count_label.setText(
                f"{self.database.count_details():,}")
            self.verdict_count_label.setText(
                f"{self.database.count_verified_coins():,}")
            self.cpu_count_label.setText(
                f"{self.database.count_cpu_assessments():,}")
            self.pool_count_label.setText(
                f"{self.database.count_pools():,}")
        except Exception as exc:  # noqa: BLE001 - keep the UI live
            logger.error("Could not read coverage counts: %s", exc)

    # -------------------------------------------------------------- actions

    def _set_busy(self, busy: bool) -> None:
        for button in (self.enrich_button, self.verify_button,
                       self.cpu_button, self.pools_button):
            button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        if not busy:
            self.progress_bar.setRange(0, 100)

    def _start(self, label: str, task) -> None:
        if self._worker is not None and self._worker.isRunning():
            self.message_label.setText("A research job is already running.")
            return
        self.message_label.setText(f"{label}...")
        self.progress_bar.setRange(0, 0)
        self._set_busy(True)
        worker = TaskWorker(task, self)
        worker.progress.connect(self._on_progress)
        worker.completed.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _start_enrichment(self) -> None:
        engine = EnrichmentEngine(self.database)

        def task(progress, cancel):
            return asyncio.run(engine.enrich(25, progress, cancel))

        self._start("Fetching coin details", task)

    def _start_verification(self) -> None:
        engine = VerificationEngine(self.database)

        def task(progress, cancel):
            return asyncio.run(engine.verify(25, progress, cancel))

        self._start("Checking sources and links", task)

    def _start_cpu(self) -> None:
        engine = CpuEngine(self.database)

        def task(progress, cancel):
            return engine.assess_all(500, progress, cancel)

        self._start("Assessing CPU fit", task)

    def _start_pools(self) -> None:
        engine = PoolEngine()
        engine.bind(self.database)

        def task(progress, cancel):
            return asyncio.run(engine.refresh(progress, cancel))

        self._start("Refreshing the pool directory", task)

    def _cancel(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.message_label.setText("Cancelling...")

    # ------------------------------------------------------------ callbacks

    def _on_progress(self, event: Dict) -> None:
        total = event.get("total") or 0
        done = event.get("done") or 0
        if total:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(done)
        source = event.get("source", "")
        if event.get("phase") == "started":
            self.message_label.setText(f"Working on {source}...")

    def _on_done(self, result: Dict) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.message_label.setText(self._describe(result))
        self.refresh()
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
            return (f"Coins considered: {result.get('coins_considered', 0)}. "
                    f"Coins updated: {result.get('coins_updated', 0)}. "
                    f"Records saved: {result.get('records_saved', 0)}. "
                    f"Failed: {result.get('failed', 0)}.")
        if "coins_checked" in result:
            return (f"Coins checked: {result.get('coins_checked', 0)}. "
                    f"Confirmed: {result.get('confirmed', 0)}. "
                    f"Conflicts: {result.get('conflicts', 0)}. "
                    f"Unreachable links: {result.get('unreachable', 0)}.")
        if "assessed" in result:
            return (f"Coins assessed: {result.get('assessed', 0)}. "
                    f"Compatible: {result.get('compatible', 0)}. "
                    f"Limited: {result.get('limited', 0)}. "
                    f"Not CPU-mined: {result.get('not_cpu_friendly', 0)}.")
        return "Done."

    def _on_failed(self, message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.message_label.setText(f"Job failed: {message}")

    def _on_finished(self) -> None:
        self._set_busy(False)
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.deleteLater()
