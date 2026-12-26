"""Main application window for Project Nebula."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog,
                               QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QProgressBar, QPushButton,
                               QScrollArea, QStackedWidget, QStatusBar,
                               QVBoxLayout, QWidget)

from ..background import DiscoveryWorker, ScanScheduler
from ..config import APP_VERSION
from ..database import NebulaDatabase
from ..discovery_engine import DiscoveryEngine
from ..metrics import format_hashrate
from .coin_explorer import CoinExplorerSection
from .dashboard import DashboardSection
from .discover import DiscoverSection
from .mining import MiningSection
from .overview import OverviewSection
from .research import ResearchSection
from .scene3d import NebulaScene
from .settings import SettingsSection
from .texts import scan_summary_text
from .theme import HudButton, apply_theme

logger = logging.getLogger(__name__)

HELP_STEPS = (
    "1. Discover: search the coin catalogue. A double click, or Enter, "
    "opens one coin.\n"
    "2. Research: fetch details, pools and the CPU fit for many coins.\n"
    "3. Mining: choose a pool and a coin, then open the pool page before "
    "you start.\n\n"
    "All data stays on this computer. Nebula never asks for a private key."
)


class HelpDialog(QDialog):
    """The short How to use text in one small window."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("How to use Nebula")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        title = QLabel("How to use Nebula")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        text = QLabel(HELP_STEPS)
        text.setWordWrap(True)
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class QuickCoinDialog(QDialog):
    """Find one coin from any page. The Enter key opens the top result."""

    def __init__(self, coins: List[Dict],
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find a coin")
        self.resize(480, 380)
        self._coins = list(coins)
        self._chosen: Optional[Dict] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Type a coin name or ticker...")
        self.search_edit.textChanged.connect(self._fill)
        self.search_edit.returnPressed.connect(self._open_top)
        layout.addWidget(self.search_edit)

        self.results = QListWidget()
        self.results.itemActivated.connect(self._open_item)
        layout.addWidget(self.results, 1)

        hint = QLabel("Enter opens the top result. A double click opens a row.")
        hint.setProperty("class", "hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._fill("")
        self.search_edit.setFocus()

    def _fill(self, text: str) -> None:
        """List the coins that match the typed text."""
        needle = text.strip().lower()
        self.results.clear()
        shown = 0
        for coin in self._coins:
            name = str(coin.get("name") or "")
            ticker = str(coin.get("ticker") or "")
            if (needle and needle not in name.lower()
                    and needle not in ticker.lower()):
                continue
            item = QListWidgetItem(f"{name} ({ticker})")
            item.setData(Qt.UserRole, coin)
            self.results.addItem(item)
            shown += 1
            if shown >= 40:
                break
        if self.results.count():
            self.results.setCurrentRow(0)

    def _open_top(self) -> None:
        """Open the first row in the list."""
        if self.results.count():
            self._open_item(self.results.item(0))

    def _open_item(self, item) -> None:
        if item is None:
            return
        self._chosen = item.data(Qt.UserRole)
        self.accept()

    def chosen(self) -> Optional[Dict]:
        """Return the coin that the user opened, or None."""
        return self._chosen


class NebulaMainWindow(QMainWindow):
    """Main window for the Universal Cryptocurrency Discovery Engine."""

    def __init__(self, database: Optional[NebulaDatabase] = None,
                 engine: Optional[DiscoveryEngine] = None) -> None:
        super().__init__()
        self.database = database
        self.engine = engine
        self.worker: Optional[DiscoveryWorker] = None
        # Apply the saved text size before the pages are built.
        self._apply_text_scale(self._text_scale())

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

        # The mining state shows on every page, with one Stop button.
        self.mining_badge = QLabel("Mining: idle")
        self.mining_badge.setObjectName("miningBadge")
        self.mining_badge.setVisible(False)
        self.stop_mining_button = HudButton("Stop mining")
        self.stop_mining_button.setProperty("class", "copy")
        self.stop_mining_button.setToolTip("Stop the miner from any page")
        self.stop_mining_button.setVisible(False)
        self.stop_mining_button.clicked.connect(self.mining.stop_mining)
        self.status_bar.addPermanentWidget(self.mining_badge)
        self.status_bar.addPermanentWidget(self.stop_mining_button)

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
        self.dashboard.first_scan.connect(lambda: self.start_scan("manual"))

        self.scheduler = ScanScheduler(self)
        self.scheduler.triggered.connect(lambda: self.start_scan("scheduled"))
        if self.database:
            self.scheduler.configure(
                self.database.get_setting("scan_frequency", "manual")
            )

        self.settings.text_scale_changed.connect(self._apply_text_scale)
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.activated.connect(self._focus_search)
        self._quick_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self._quick_shortcut.activated.connect(self._quick_search)

        # The badge follows a miner that the Mining page started.
        self._badge_timer = QTimer(self)
        self._badge_timer.setInterval(2000)
        self._badge_timer.timeout.connect(self._update_mining_badge)
        self._badge_timer.start()

        self.refresh_all()
        self._restore_session()
        self._update_mining_badge()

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

        column.addSpacing(10)
        self.help_button = QPushButton("How to use  ?")
        self.help_button.setObjectName("navButton")
        self.help_button.setCursor(Qt.PointingHandCursor)
        self.help_button.setToolTip(
            "The three steps: Discover, Research, Mining")
        self.help_button.clicked.connect(self._show_help)
        column.addWidget(self.help_button)
        column.addStretch(1)

        # A thin line stays under the buttons while a scan runs.
        self.scan_bar = QProgressBar()
        self.scan_bar.setTextVisible(False)
        self.scan_bar.setFixedHeight(4)
        self.scan_bar.setRange(0, 100)
        self.scan_bar.setValue(0)
        self.scan_bar.setVisible(False)
        column.addWidget(self.scan_bar)
        column.addSpacing(8)

        version = QLabel(f"Version {APP_VERSION}")
        version.setObjectName("navVersion")
        column.addWidget(version)
        return sidebar

    def show_page(self, index: int) -> None:
        """Show one page and mark its navigation button, then keep it."""
        self.pages.setCurrentIndex(index)
        button = self.nav_group.button(index)
        if button is not None:
            button.setChecked(True)
        self._remember_page(index)

    def _remember_page(self, index: int) -> None:
        """Save the open page, so the next start shows it again."""
        if not self.database:
            return
        try:
            self.database.set_setting("ui_page", str(int(index)))
        except Exception as error:  # noqa: BLE001 - the UI must not break
            logger.error("Could not save the open page: %s", error)

    def _restore_session(self) -> None:
        """Open the last page again, with the last search and filters."""
        if not self.database:
            return
        try:
            page = int(self.database.get_setting("ui_page", "0") or 0)
        except (TypeError, ValueError):
            page = 0
        if 0 <= page < self.pages.count():
            self.pages.setCurrentIndex(page)
            button = self.nav_group.button(page)
            if button is not None:
                button.setChecked(True)
        self.discover.restore({
            "search": self.database.get_setting("ui_search", ""),
            "algorithm": self.database.get_setting("ui_algorithm", ""),
            "consensus": self.database.get_setting("ui_consensus", ""),
            "classification": self.database.get_setting(
                "ui_classification", ""),
        })

    def _save_session(self) -> None:
        """Keep the search and the filters for the next start."""
        if not self.database:
            return
        try:
            state = self.discover.state()
            self.database.set_setting("ui_search",
                                     str(state.get("search") or ""))
            self.database.set_setting("ui_algorithm",
                                     str(state.get("algorithm") or ""))
            self.database.set_setting("ui_consensus",
                                     str(state.get("consensus") or ""))
            self.database.set_setting(
                "ui_classification",
                str(state.get("classification") or ""))
        except Exception as error:  # noqa: BLE001 - closing must work
            logger.error("Could not save the search: %s", error)

    # ----------------------------------------------------------- appearance

    def _text_scale(self) -> float:
        """Return the saved text size factor."""
        if not self.database:
            return 1.0
        try:
            return float(self.database.get_setting("text_scale", "1") or 1)
        except (TypeError, ValueError):
            return 1.0

    def _apply_text_scale(self, scale: float) -> None:
        """Apply a larger or smaller text size and save the choice."""
        try:
            scale = float(scale)
        except (TypeError, ValueError):
            scale = 1.0
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, scale)
        if self.database:
            self.database.set_setting("text_scale", str(scale))

    # -------------------------------------------------------------- helpers

    def _show_help(self) -> None:
        """Open the short How to use text."""
        HelpDialog(self).exec()

    def _focus_search(self) -> None:
        """Ctrl+F: jump to the Discover search box."""
        self.show_page(2)
        self.discover.focus_search()

    def _quick_search(self) -> None:
        """Ctrl+K: find one coin from any page."""
        if not self.database:
            return
        try:
            coins = self.database.get_catalogue_coins()
        except Exception as error:  # noqa: BLE001 - the window must stay up
            logger.error("Could not load the coin list: %s", error)
            self.status_bar.showMessage("Could not load the coin list.")
            return
        dialog = QuickCoinDialog(coins, self)
        if dialog.exec() == QDialog.Accepted and dialog.chosen():
            self._show_coin(dialog.chosen())

    def _set_scan_bar(self, running: bool) -> None:
        """Show or hide the thin progress line under the sidebar."""
        self.scan_bar.setVisible(running)
        if running:
            self.scan_bar.setRange(0, 0)
        else:
            self.scan_bar.setRange(0, 100)
            self.scan_bar.setValue(0)

    def _update_mining_badge(self) -> None:
        """Show the mining state in the status bar on every page."""
        try:
            running = self.mining.is_mining()
        except Exception:  # noqa: BLE001 - the bar must not break
            running = False
        if not running:
            self.mining_badge.setVisible(False)
            self.stop_mining_button.setVisible(False)
            return
        stats = self.mining.live_stats()
        coin = stats.get("coin") or {}
        ticker = str(coin.get("ticker") or "")
        rate = format_hashrate(float(stats.get("hashrate") or 0.0))
        self.mining_badge.setText(f"Mining {ticker}: {rate}".strip())
        self.mining_badge.setToolTip(
            "The miner runs on this computer. Choose Stop mining to end it.")
        self.mining_badge.setVisible(True)
        self.stop_mining_button.setVisible(True)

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
        self._update_mining_badge()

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
        self._set_scan_bar(True)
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
        self._set_scan_bar(False)
        self.refresh_all()
        message = scan_summary_text(summary)
        self.status_bar.showMessage(message)
        self.settings.message_label.setText(message)

    def _on_failed(self, message: str) -> None:
        self.settings.set_scanning(False)
        self._set_scan_bar(False)
        text = f"The scan could not run: {message}"
        self.status_bar.showMessage(text)
        self.settings.message_label.setText(text)

    def _on_worker_finished(self) -> None:
        self.settings.set_scanning(False)
        self._set_scan_bar(False)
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
            self._save_session()
            self._badge_timer.stop()
            self.scheduler.stop()
            self.dashboard.stop()
            self.mining.stop_mining()
            if self.worker is not None and self.worker.isRunning():
                self.worker.cancel()
                self.worker.wait(3000)
        finally:
            super().closeEvent(event)
