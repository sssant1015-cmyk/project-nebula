"""Main application window for Project Nebula."""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame,
                               QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QScrollArea, QStackedWidget, QStatusBar,
                               QVBoxLayout, QWidget)

from ..background import DiscoveryWorker, ScanScheduler
from ..config import APP_VERSION
from ..database import NebulaDatabase
from ..discovery_engine import DiscoveryEngine
from .coin_explorer import CoinExplorerSection
from .dashboard import DashboardSection
from .discover import DiscoverSection
from .mining import MiningSection
from .overview import OverviewSection
from .research import ResearchSection
from .scene3d import NebulaScene
from .settings import SettingsSection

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

        self.overview = OverviewSection(database)
        self.discover = DiscoverSection(database)
        self.coin_explorer = CoinExplorerSection(database)
        self.research = ResearchSection(database)
        self.mining = MiningSection(database)
        self.settings = SettingsSection(database)
        # The command center reads live numbers from the mining console, so
        # it is built after it.
        self.dashboard = DashboardSection(database, self.mining)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # The sections need more room than a small screen has. A scroll area
        # lets the window shrink, and the section scrolls instead.
        self.pages = QStackedWidget()
        self.pages.addWidget(self._scrolled(self.dashboard))
        self.pages.addWidget(self._scrolled(self.overview))
        self.pages.addWidget(self._scrolled(self.discover))
        self.pages.addWidget(self._scrolled(self.coin_explorer))
        self.pages.addWidget(self._scrolled(self.research))
        self.pages.addWidget(self.mining)
        self.pages.addWidget(self._scrolled(self.settings))

        main_layout.addWidget(self._build_sidebar())
        main_layout.addWidget(self.pages, 1)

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
        self.settings.fee_changed.connect(self._on_fee_changed)
        self.dashboard.open_mining.connect(lambda: self.show_page(5))

        self.scheduler = ScanScheduler(self)
        self.scheduler.triggered.connect(lambda: self.start_scan("scheduled"))
        if self.database:
            self.scheduler.configure(
                self.database.get_setting("scan_frequency", "manual")
            )

        self.refresh_all()

    def _build_sidebar(self) -> QFrame:
        """Build the left navigation column with the page buttons."""
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(244)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(18, 20, 18, 18)
        column.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(11)
        # A small animated 3D nebula is the application mark.
        self.logo_scene = NebulaScene("nebula", sidebar)
        self.logo_scene.setFixedSize(42, 42)
        self.logo_scene.setToolTip("Project Nebula")
        brand_row.addWidget(self.logo_scene)
        name = QLabel("Nebula")
        name.setObjectName("brandName")
        brand_row.addWidget(name)
        brand_row.addStretch(1)
        column.addLayout(brand_row)
        column.addSpacing(24)

        caption = QLabel("WORKSPACE")
        caption.setObjectName("navGroupLabel")
        column.addWidget(caption)
        column.addSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self._nav_buttons = []
        for index, label in enumerate(
                ["Command Center", "Overview", "Discover", "Coin Explorer",
                 "Research", "Mining", "Settings"]):
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, page=index: self.show_page(page))
            self.nav_group.addButton(button, index)
            self._nav_buttons.append(button)
            column.addWidget(button)

        self._nav_buttons[0].setChecked(True)
        column.addStretch(1)

        version = QLabel(f"Version {APP_VERSION}")
        version.setObjectName("navVersion")
        column.addWidget(version)
        return sidebar

    def show_page(self, index: int) -> None:
        """Show one page and mark its navigation button."""
        self.pages.setCurrentIndex(index)
        button = self.nav_group.button(index)
        if button is not None:
            button.setChecked(True)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Ask Windows for a dark title bar once the window is shown."""
        super().showEvent(event)
        if getattr(self, "_dark_title_done", False):
            return
        self._apply_dark_title_bar()

    def _apply_dark_title_bar(self) -> None:
        """Ask Windows to draw the title bar in dark mode.

        Windows needs the setting before it draws the frame, so this runs
        again after the window is shown.
        """
        try:
            import ctypes
            import ctypes.wintypes as wintypes

            # 20 is the current Windows attribute, 19 the older one.
            call = ctypes.windll.dwmapi.DwmSetWindowAttribute  # type: ignore[attr-defined]
            call.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.DWORD]
            call.restype = ctypes.c_long
            value = ctypes.c_int(1)
            handle = wintypes.HWND(int(self.winId()))
            for attribute in (20, 19):
                call(handle, attribute, ctypes.byref(value),
                     ctypes.sizeof(value))
            # Windows 11 also takes an exact caption colour. COLORREF is
            # 0x00BBGGRR. This keeps the frame dark on every theme.
            caption = ctypes.c_uint(0x0017080C)
            text = ctypes.c_uint(0x00FFFFFF)
            call(handle, 35, ctypes.byref(caption), ctypes.sizeof(caption))
            call(handle, 36, ctypes.byref(text), ctypes.sizeof(text))
            # Redraw the frame, or Windows keeps the colour it drew first.
            ctypes.windll.user32.SetWindowPos(  # type: ignore[attr-defined]
                handle, None, 0, 0, 0, 0,
                0x0020 | 0x0002 | 0x0001 | 0x0004)
        except Exception:  # noqa: BLE001 - not Windows, or no DWM
            logger.debug("Dark title bar is not available")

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
        self._apply_dark_title_bar()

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
        self.dashboard.refresh()
        self.overview.refresh()
        self.discover.refresh()
        self.research.refresh()
        self.mining.refresh()
        self.settings.refresh()

    def _refresh_lists(self) -> None:
        """Reload the lists after a job changed coin or mining data."""
        self.dashboard.refresh()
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

    def _on_fee_changed(self) -> None:
        """Apply a saved fee rule to the mining page at once."""
        self.mining.refresh_fees()
        self.status_bar.showMessage("Transaction fee settings saved.")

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
        self.show_page(3)

    # ------------------------------------------------------------------ close

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Stop background work before closing."""
        try:
            self.scheduler.stop()
            self.dashboard.stop()
            self.mining.stop_mining()
            if self.worker is not None and self.worker.isRunning():
                self.worker.cancel()
                self.worker.wait(3000)
        finally:
            super().closeEvent(event)
