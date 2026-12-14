"""Main application window for Project Nebula."""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QFrame, QLabel, QMainWindow,
                               QScrollArea, QStatusBar, QTabWidget,
                               QVBoxLayout, QWidget)

from ..background import DiscoveryWorker, ScanScheduler
from ..database import NebulaDatabase
from ..discovery_engine import DiscoveryEngine
from .coin_explorer import CoinExplorerSection
from .discover import DiscoverSection
from .mining import MiningSection
from .overview import OverviewSection
from .research import ResearchSection
from .settings import SettingsSection
from .theme import add_shadow

logger = logging.getLogger(__name__)


class NebulaMainWindow(QMainWindow):
    """Main window for the Universal Cryptocurrency Discovery Engine."""

    def __init__(self, database: Optional[NebulaDatabase] = None,
                 engine: Optional[DiscoveryEngine] = None) -> None:
        super().__init__()
        self.database = database
        self.engine = engine
        self.worker: Optional[DiscoveryWorker] = None

        self.setWindowTitle(
            "Project Nebula - Universal Cryptocurrency Discovery Engine"
        )
        self._fit_to_screen()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        header = QFrame()
        header.setObjectName("headerCard")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(24, 16, 24, 16)
        header_layout.setSpacing(2)

        title_label = QLabel("PROJECT NEBULA")
        title_label.setObjectName("appTitle")
        title_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(title_label)

        subtitle_label = QLabel("UNIVERSAL CRYPTO DISCOVERY CONSOLE")
        subtitle_label.setObjectName("appSubtitle")
        subtitle_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(subtitle_label)

        add_shadow(header, blur=30, offset_y=6)
        main_layout.addWidget(header)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        self.overview = OverviewSection(database)
        self.discover = DiscoverSection(database)
        self.coin_explorer = CoinExplorerSection(database)
        self.research = ResearchSection(database)
        self.mining = MiningSection(database)
        self.settings = SettingsSection(database)

        # The sections need more room than a small screen has. A scroll area
        # lets the window shrink, and the section scrolls instead.
        self.tabs.addTab(self._scrolled(self.overview), "Overview")
        self.tabs.addTab(self._scrolled(self.discover), "Discover")
        self.tabs.addTab(self._scrolled(self.coin_explorer), "Coin Explorer")
        self.tabs.addTab(self._scrolled(self.research), "Research")
        self.tabs.addTab(self.mining, "Mining")
        self.tabs.addTab(self._scrolled(self.settings), "Settings")

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

        # Wiring
        self.discover.coin_selected.connect(self._show_coin)
        self.coin_explorer.data_changed.connect(self._refresh_lists)
        self.research.data_changed.connect(self._refresh_lists)
        self.mining.data_changed.connect(self._refresh_lists)
        self.settings.scan_requested.connect(lambda: self.start_scan("manual"))
        self.settings.cancel_requested.connect(self.cancel_scan)
        self.settings.frequency_changed.connect(self._on_frequency_changed)

        self.scheduler = ScanScheduler(self)
        self.scheduler.triggered.connect(lambda: self.start_scan("scheduled"))
        if self.database:
            self.scheduler.configure(
                self.database.get_setting("scan_frequency", "manual")
            )

        self.refresh_all()

    def _fit_to_screen(self) -> None:
        """Open at the design size, but never larger than the screen."""
        width, height = 1280, 820
        screen = QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            width = min(width, max(900, available.width() - 40))
            height = min(height, max(600, available.height() - 40))
        self.resize(width, height)
        self.setMinimumSize(900, 600)

    @staticmethod
    def _scrolled(section: QWidget) -> QScrollArea:
        """Put one section in a scroll area so a small screen still fits."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(section)
        return scroll

    # --------------------------------------------------------------- actions

    def refresh_all(self) -> None:
        """Reload every section from the database."""
        self.overview.refresh()
        self.discover.refresh()
        self.research.refresh()
        self.mining.refresh()
        self.settings.refresh()

    def _refresh_lists(self) -> None:
        """Reload the lists after a research job changed coin data."""
        self.overview.refresh()
        self.discover.refresh()

    def start_scan(self, trigger: str = "manual") -> None:
        """Start a background discovery scan."""
        if self.engine is None:
            self.status_bar.showMessage("Discovery engine is not ready.")
            return
        if self.worker is not None and self.worker.isRunning():
            self.status_bar.showMessage("A scan is already running.")
            return
        self._scan_trigger = trigger

        self.worker = DiscoveryWorker(self.engine, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.summary.connect(self._on_summary)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._on_worker_finished)

        self.settings.set_scanning(True)
        self.status_bar.showMessage("Discovery scan started.")
        self.worker.start()

    def cancel_scan(self) -> None:
        """Ask the running scan to stop."""
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.status_bar.showMessage("Cancelling scan...")
            self.settings.message_label.setText("Cancelling scan...")

    def _on_frequency_changed(self, interval_key: str) -> None:
        """Apply a new automatic scan interval."""
        self.scheduler.configure(interval_key)
        label = "manual" if interval_key == "manual" else interval_key
        self.status_bar.showMessage(f"Automatic scan setting: {label}")

    # -------------------------------------------------------------- callbacks

    def _on_progress(self, event: dict) -> None:
        self.settings.update_progress(event)
        phase = event.get("phase")
        if phase == "started":
            self.status_bar.showMessage(f"Scanning {event.get('source')}...")
        elif phase == "complete":
            summary = event.get("summary") or {}
            self.status_bar.showMessage(
                f"Scan complete. New coins: {summary.get('coins_new', 0):,}. "
                f"Merged records: {summary.get('coins_merged', 0):,}."
            )

    def _on_summary(self, summary: dict) -> None:
        if self.database:
            try:
                self.database.add_scan_run(
                    getattr(self, "_scan_trigger", "manual"), summary)
            except Exception:  # noqa: BLE001 - history must not break the UI
                logger.exception("Could not record the scan run")
        self.refresh_all()
        if summary.get("cancelled"):
            message = "Scan cancelled."
        else:
            message = (
                f"Scan finished. New coins: {summary.get('coins_new', 0):,}. "
                f"Merged records: {summary.get('coins_merged', 0):,}. "
                f"Failed sources: {summary.get('failed_sources', 0)}."
            )
        self.status_bar.showMessage(message)
        self.settings.message_label.setText(message)

    def _on_failed(self, message: str) -> None:
        self.settings.set_scanning(False)
        self.status_bar.showMessage(f"Scan failed: {message}")
        self.settings.message_label.setText(f"Scan failed: {message}")

    def _on_worker_finished(self) -> None:
        self.settings.set_scanning(False)
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.deleteLater()

    def _show_coin(self, coin: dict) -> None:
        self.coin_explorer.database = self.database
        self.coin_explorer.set_coin(coin)
        self.mining.set_coin(coin)
        self.tabs.setCurrentWidget(self.coin_explorer)

    # ------------------------------------------------------------------ close

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Stop background work before closing."""
        try:
            self.scheduler.stop()
            self.mining.stop_mining()
            if self.worker is not None and self.worker.isRunning():
                self.worker.cancel()
                self.worker.wait(3000)
        finally:
            super().closeEvent(event)
