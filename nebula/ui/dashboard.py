"""Command center: the live 3D dashboard of Project Nebula.

Every number on this page comes from the running application: the miner output
that Nebula reads, the saved plan, the database and the Windows system
counters. Nothing here is a placeholder.

The two 3D scenes react to the live hash rate, so the page shows the mining
state at a glance.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from ..classification import display_algorithm
from ..config import CURATED_COINS
from ..database import NebulaDatabase
from ..metrics import (SystemMonitor, energy_from_hashrate, format_hashrate,
                       format_percent, format_uptime)
from ..mining import MINER_ALGORITHMS, MINER_LABELS, short_wallet
from .scene3d import NebulaScene
from .theme import HudButton, add_shadow

logger = logging.getLogger(__name__)


class MetricValue(QLabel):
    """A label that animates from one number to the next."""

    def __init__(self, formatter: Optional[Callable[[float], str]] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__("-", parent)
        self.setProperty("class", "stat-value")
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._formatter = formatter or (lambda value: f"{value:,.0f}")
        self._number = 0.0
        self._animation = QPropertyAnimation(self, b"number", self)
        self._animation.setDuration(520)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)

    # The property exists so QPropertyAnimation can drive the number.
    def _get_number(self) -> float:
        return self._number

    def _set_number(self, value: float) -> None:
        self._number = float(value)
        self.setText(self._formatter(self._number))

    number = Property(float, _get_number, _set_number)

    def set_number(self, value: Optional[float], animate: bool = True) -> None:
        """Move to a new value, or show a dash when the value is unknown."""
        if value is None:
            self._animation.stop()
            self._number = 0.0
            self.setText("-")
            return
        target = float(value)
        if not animate:
            self._animation.stop()
            self._set_number(target)
            return
        if abs(target - self._number) < 1e-9:
            self._set_number(target)
            return
        self._animation.stop()
        self._animation.setStartValue(float(self._number))
        self._animation.setEndValue(target)
        self._animation.start()

    def set_text(self, text: str) -> None:
        """Show fixed text instead of a number."""
        self._animation.stop()
        self.setText(text)


def _card(title: str, hint: str = "") -> tuple[QFrame, QVBoxLayout]:
    """Return an empty card frame with a title and its body layout."""
    card = QFrame()
    card.setObjectName("statCard")
    add_shadow(card, blur=22, offset_y=6, alpha=110)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(4)
    label = QLabel(title.upper())
    label.setProperty("class", "stat-label")
    layout.addWidget(label)
    if hint:
        note = QLabel(hint)
        note.setProperty("class", "hint")
        note.setWordWrap(True)
        layout.addWidget(note)
    return card, layout


class DashboardSection(QWidget):
    """Live mining dashboard with 3D elements."""

    open_mining = Signal()
    first_scan = Signal()

    def __init__(self, database: Optional[NebulaDatabase] = None,
                 mining: Optional[QWidget] = None) -> None:
        super().__init__()
        self.database = database
        self.mining = mining
        self.system = SystemMonitor()
        self._algorithms: List[str] = []
        # "Later" hides the welcome card until the next start.
        self._first_run_hidden = False
        self._init_ui()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.tick)
        self._timer.start()
        self.refresh()
        self.tick()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(22, 18, 22, 18)
        page.setSpacing(14)

        page.addLayout(self._build_header())
        self.first_run_card = self._build_first_run()
        page.addWidget(self.first_run_card)
        page.addLayout(self._build_hero_row())
        page.addLayout(self._build_stat_row())
        page.addLayout(self._build_detail_row())
        page.addWidget(self._build_history())
        page.addStretch(1)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Mining command center")
        title.setObjectName("pageTitle")
        titles.addWidget(title)
        subtitle = QLabel(
            "Live hash rate, shares and system load from this computer and "
            "the miner Nebula runs.")
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(subtitle)
        row.addLayout(titles, 1)

        self.state_pill = QLabel("IDLE")
        self.state_pill.setObjectName("statePillIdle")
        row.addWidget(self.state_pill, 0, Qt.AlignVCenter)

        self.console_button = HudButton("Mining console")
        self.console_button.clicked.connect(self.open_mining.emit)
        row.addWidget(self.console_button, 0, Qt.AlignVCenter)
        return row

    def _build_first_run(self) -> QFrame:
        """Build the short card that a new user sees before the first scan."""
        card = QFrame()
        card.setObjectName("heroCard")
        add_shadow(card, blur=30, offset_y=8, alpha=130)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(8)

        title = QLabel("Welcome to Nebula")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        text = QLabel(
            "Nebula finds public coin data and keeps it in a database on this "
            "computer. It also helps you plan CPU mining. No scan has run yet, "
            "so the coin list holds only a few starter coins. Run one scan to "
            "fill it.")
        text.setObjectName("pageSubtitle")
        text.setWordWrap(True)
        layout.addWidget(text)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.first_scan_button = HudButton("Run the first scan")
        self.first_scan_button.setProperty("accent", True)
        self.first_scan_button.clicked.connect(self._on_first_scan)
        row.addWidget(self.first_scan_button)

        self.first_later_button = HudButton("Later")
        self.first_later_button.setToolTip("Hide this card until the next start")
        self.first_later_button.clicked.connect(self._hide_first_run)
        row.addWidget(self.first_later_button)
        row.addStretch(1)
        layout.addLayout(row)
        return card

    def _on_first_scan(self) -> None:
        """Hide the card and ask the main window to start a scan."""
        self._hide_first_run()
        self.first_scan.emit()

    def _hide_first_run(self) -> None:
        """Hide the welcome card for the rest of this session."""
        self._first_run_hidden = True
        self.first_run_card.setVisible(False)

    def _update_first_run(self) -> None:
        """Show the welcome card only before the first scan."""
        if self._first_run_hidden:
            self.first_run_card.setVisible(False)
            return
        self.first_run_card.setVisible(self._is_first_run())

    def _is_first_run(self) -> bool:
        """True when no scan has run, so the catalogue is still the starter set."""
        if self.database is None:
            return False
        try:
            # This returns an empty string when no scan is recorded.
            if self.database.get_last_scan():
                return False
            return self.database.count_coins() <= len(CURATED_COINS)
        except Exception as error:  # noqa: BLE001 - the page must not break
            logger.error("Could not read the first-run state: %s", error)
            return False

    def _build_hero_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)

        hero = QFrame()
        hero.setObjectName("heroCard")
        add_shadow(hero, blur=34, offset_y=10, alpha=140)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(26, 20, 20, 20)
        hero_layout.setSpacing(16)

        stats = QVBoxLayout()
        stats.setSpacing(3)
        caption = QLabel("LIVE HASH RATE")
        caption.setProperty("class", "stat-label")
        stats.addWidget(caption)

        self.hero_hashrate = MetricValue(format_hashrate)
        self.hero_hashrate.setObjectName("heroValue")
        stats.addWidget(self.hero_hashrate)

        self.hero_coin = QLabel("No coin selected")
        self.hero_coin.setObjectName("heroSubtitle")
        self.hero_coin.setWordWrap(True)
        stats.addWidget(self.hero_coin)

        self.hero_algorithm = QLabel("Algorithm: -")
        self.hero_algorithm.setProperty("class", "hint")
        stats.addWidget(self.hero_algorithm)

        self.hero_uptime = QLabel("Uptime: 0s")
        self.hero_uptime.setProperty("class", "hint")
        stats.addWidget(self.hero_uptime)
        stats.addStretch(1)
        hero_layout.addLayout(stats, 1)

        self.hero_scene = NebulaScene("nebula", hero)
        self.hero_scene.setMinimumSize(240, 170)
        self.hero_scene.setToolTip(
            "Drag to turn the nebula. Use the wheel to zoom.")
        hero_layout.addWidget(self.hero_scene, 1)
        row.addWidget(hero, 1)

        visual = QFrame()
        visual.setObjectName("card")
        add_shadow(visual, blur=24, offset_y=8, alpha=120)
        visual_layout = QVBoxLayout(visual)
        visual_layout.setContentsMargins(18, 14, 18, 14)
        visual_layout.setSpacing(6)
        visual_title = QLabel("MINING VISUALIZATION")
        visual_title.setProperty("class", "stat-label")
        visual_layout.addWidget(visual_title)
        self.rig_scene = NebulaScene("rig", visual)
        self.rig_scene.setMinimumSize(230, 150)
        self.rig_scene.setToolTip(
            "Rings are hash channels and dots are network peers. "
            "They move faster as the hash rate rises.")
        visual_layout.addWidget(self.rig_scene, 1)
        self.rig_caption = QLabel("Idle: the rig waits for a plan.")
        self.rig_caption.setProperty("class", "hint")
        self.rig_caption.setWordWrap(True)
        visual_layout.addWidget(self.rig_caption)
        row.addWidget(visual, 1)
        return row

    def _build_stat_row(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(12)

        accepted_card, accepted_layout = _card("Accepted shares")
        self.accepted_value = MetricValue(lambda value: f"{value:,.0f}")
        accepted_layout.addWidget(self.accepted_value)
        grid.addWidget(accepted_card, 0, 0)

        rejected_card, rejected_layout = _card("Rejected shares")
        self.rejected_value = MetricValue(lambda value: f"{value:,.0f}")
        rejected_layout.addWidget(self.rejected_value)
        grid.addWidget(rejected_card, 0, 1)

        profit_card, profit_layout = _card(
            "Profit estimate", "USD per day, from the console inputs")
        self.profit_value = MetricValue(lambda value: f"${value:,.2f}")
        profit_layout.addWidget(self.profit_value)
        grid.addWidget(profit_card, 0, 2)

        process_card, process_layout = _card(
            "Active miners", "Miner programs Nebula runs now")
        self.process_value = MetricValue(lambda value: f"{value:,.0f}")
        process_layout.addWidget(self.process_value)
        grid.addWidget(process_card, 1, 0)

        cpu_card, cpu_layout = _card("CPU utilization")
        self.cpu_value = MetricValue(format_percent)
        cpu_layout.addWidget(self.cpu_value)
        grid.addWidget(cpu_card, 1, 1)

        ram_card, ram_layout = _card("RAM utilization")
        self.ram_value = MetricValue(format_percent)
        ram_layout.addWidget(self.ram_value)
        grid.addWidget(ram_card, 1, 2)

        for column in range(3):
            grid.setColumnStretch(column, 1)
        return grid

    def _build_detail_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)

        algorithm_card, algorithm_layout = _card(
            "Available mining algorithms",
            "Algorithms the built-in miner integrations can drive.")
        self.algorithm_chips = QGridLayout()
        self.algorithm_chips.setHorizontalSpacing(6)
        self.algorithm_chips.setVerticalSpacing(6)
        holder = QWidget()
        holder.setLayout(self.algorithm_chips)
        algorithm_layout.addWidget(holder)
        algorithm_layout.addStretch(1)
        row.addWidget(algorithm_card, 1)

        wallet_card, wallet_layout = _card(
            "Wallet and pool",
            "Saved wallets for the selected coin. Only public addresses are "
            "stored.")
        self.wallet_value = MetricValue(lambda value: f"{value:,.0f}")
        wallet_layout.addWidget(self.wallet_value)
        self.wallet_detail = QLabel("No wallet saved for this coin.")
        self.wallet_detail.setProperty("class", "hint")
        self.wallet_detail.setWordWrap(True)
        wallet_layout.addWidget(self.wallet_detail)
        self.pool_detail = QLabel("No pool selected.")
        self.pool_detail.setProperty("class", "hint")
        self.pool_detail.setWordWrap(True)
        wallet_layout.addWidget(self.pool_detail)
        wallet_layout.addStretch(1)
        row.addWidget(wallet_card, 1)
        return row

    def _build_history(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("MINING HISTORY")
        title.setProperty("class", "stat-label")
        header.addWidget(title)
        header.addStretch(1)
        self.history_note = QLabel("")
        self.history_note.setProperty("class", "hint")
        header.addWidget(self.history_note)
        layout.addLayout(header)

        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(
            ["Coin", "Pool", "Miner", "Started", "Status"])
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setShowGrid(False)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.history_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.history_table.setFocusPolicy(Qt.NoFocus)
        self.history_table.setFixedHeight(190)
        self.history_table.setSizePolicy(QSizePolicy.Expanding,
                                         QSizePolicy.Fixed)
        header_view = self.history_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        layout.addWidget(self.history_table)
        return card

    # ------------------------------------------------------------------ data

    def _fill_algorithms(self) -> None:
        """Fill the algorithm chips from the miner integrations."""
        while self.algorithm_chips.count():
            item = self.algorithm_chips.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        names: List[str] = []
        for miner_key, table in MINER_ALGORITHMS.items():
            label = MINER_LABELS.get(miner_key, miner_key)
            for algorithm in table:
                text = f"{display_algorithm(algorithm)} - {label}"
                if text not in names:
                    names.append(text)
        names.sort()
        self._algorithms = names
        for index, text in enumerate(names):
            chip = QLabel(text)
            chip.setObjectName("cardChip")
            self.algorithm_chips.addWidget(chip, index // 2, index % 2)
        self.algorithm_chips.setColumnStretch(0, 1)
        self.algorithm_chips.setColumnStretch(1, 1)

    def refresh(self) -> None:
        """Reload the saved plan, wallets and session history."""
        if not self._algorithms:
            self._fill_algorithms()
        if self.database is not None:
            self._fill_history()
        self._update_first_run()
        self.tick()

    def _fill_history(self) -> None:
        rows: List[Dict] = []
        try:
            rows = self.database.get_mining_sessions(8) if self.database else []
        except Exception as error:  # noqa: BLE001 - the page must not break
            logger.error("Could not load mining sessions: %s", error)
            rows = []
        self.history_table.setRowCount(0)
        if not rows:
            self.history_table.insertRow(0)
            item = QTableWidgetItem(
                "No mining sessions yet. Start a plan in the mining console.")
            self.history_table.setItem(0, 0, item)
            self.history_table.setSpan(0, 0, 1, 5)
            self.history_note.setText("")
            return
        for row in rows:
            index = self.history_table.rowCount()
            self.history_table.insertRow(index)
            coin = f"{row.get('coin_name', '')} ({row.get('ticker', '')})"
            started = str(row.get("started_at") or "").replace("T", " ")[:19]
            status = str(row.get("status") or "")
            if row.get("ended_at"):
                status = f"{status} - {self._duration(row)}"
            values = [coin, str(row.get("pool_domain") or "-"),
                      MINER_LABELS.get(str(row.get("miner") or ""),
                                       str(row.get("miner") or "-")),
                      started[:16] or "-", status]
            for column, text in enumerate(values):
                self.history_table.setItem(index, column,
                                           QTableWidgetItem(text))
        total = len(rows)
        self.history_note.setText(
            f"{total} session{'s' if total != 1 else ''} recorded")

    @staticmethod
    def _duration(row: Dict) -> str:
        try:
            start = datetime.fromisoformat(str(row.get("started_at")))
            end = datetime.fromisoformat(str(row.get("ended_at")))
        except (TypeError, ValueError):
            return "unknown time"
        return format_uptime((end - start).total_seconds())

    def live_stats(self) -> Dict:
        """Return the live values of the mining console."""
        if self.mining is None or not hasattr(self.mining, "live_stats"):
            return {}
        try:
            return self.mining.live_stats()
        except Exception as error:  # noqa: BLE001 - the page must not break
            logger.error("Could not read mining stats: %s", error)
            return {}

    def tick(self) -> None:
        """Update every live number. Runs once a second."""
        stats = self.live_stats()
        running = bool(stats.get("running"))
        hashrate = float(stats.get("hashrate") or 0.0)

        self.hero_hashrate.set_number(hashrate)
        self.accepted_value.set_number(float(stats.get("accepted") or 0))
        self.rejected_value.set_number(float(stats.get("rejected") or 0))
        self.process_value.set_number(1.0 if running else 0.0)
        self.hero_uptime.setText(
            f"Uptime: {format_uptime(stats.get('uptime') or 0.0)}")

        coin = stats.get("coin") or {}
        if coin:
            self.hero_coin.setText(
                f"{coin.get('name', '')} ({coin.get('ticker', '')})")
            algorithm = str(coin.get("algorithm") or "")
            self.hero_algorithm.setText(
                f"Algorithm: {display_algorithm(algorithm) if algorithm else '-'}")
        else:
            self.hero_coin.setText("No coin selected")
            self.hero_algorithm.setText("Algorithm: -")

        if running:
            self.state_pill.setText("MINING")
            self.state_pill.setObjectName("statusPill")
            miner = MINER_LABELS.get(str(stats.get("miner") or ""), "")
            self.rig_caption.setText(
                f"{miner} runs with {int(stats.get('threads') or 0)} threads.")
        else:
            self.state_pill.setText("IDLE")
            self.state_pill.setObjectName("statePillIdle")
            self.rig_caption.setText("Idle: the rig waits for a plan.")
        # A changed object name needs a style refresh.
        self.state_pill.style().unpolish(self.state_pill)
        self.state_pill.style().polish(self.state_pill)

        energy = energy_from_hashrate(hashrate if running else None)
        self.hero_scene.set_energy(energy)
        self.rig_scene.set_energy(energy)

        self.cpu_value.set_number(self.system.cpu_percent())
        self.ram_value.set_number(self.system.memory_percent())

        estimate = stats.get("profit") or {}
        if estimate.get("errors"):
            self.profit_value.set_text("-")
        elif estimate.get("profit_usd_day") is not None:
            profit = float(estimate["profit_usd_day"])
            self.profit_value.set_number(profit)
        else:
            self.profit_value.set_text("-")

        self._update_wallet(stats)

    def _update_wallet(self, stats: Dict) -> None:
        """Show the saved wallets and the pool of the current plan."""
        wallets = 0
        address = str(stats.get("wallet") or "")
        coin = stats.get("coin") or {}
        if self.database is not None and coin:
            try:
                rows = self.database.get_wallets(coin.get("id"))
            except Exception:  # noqa: BLE001
                rows = []
            wallets = len(rows)
            if not address and rows:
                address = str(rows[0].get("address") or "")
        self.wallet_value.set_number(float(wallets))
        if address:
            self.wallet_detail.setText(
                f"{coin.get('ticker', '')} {short_wallet(address)}")
        else:
            self.wallet_detail.setText("No wallet saved for this coin.")

        pool = str(stats.get("pool") or "")
        if pool:
            self.pool_detail.setText(f"Pool: {pool}")
        else:
            self.pool_detail.setText("No pool selected.")

    def stop(self) -> None:
        """Stop the refresh timer. Used when the window closes."""
        self._timer.stop()
