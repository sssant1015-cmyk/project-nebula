"""Overview section displaying discovery statistics."""

from __future__ import annotations

import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QVBoxLayout, QWidget)

from ..database import NebulaDatabase
from .theme import HudButton, add_shadow

logger = logging.getLogger(__name__)

# One short line per card, so the number has a clear meaning.
CARD_HELP = {
    "total": "Every coin in the local database.",
    "pow": "Coins that a source says use proof of work.",
    "cpu": "Coins that may run on a normal processor. A score, not a "
           "promise.",
    "pools": "Mining pools in the local directory. Refresh them in Research.",
    "details": "Coins that hold at least one detail record.",
    "verified": "Coins whose facts were checked against public sources.",
    "recent": "Coins added to the database in the last 7 days.",
    "scan": "The time of the last finished discovery scan.",
}


class OverviewSection(QWidget):
    """Overview section showing discovery statistics."""

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._init_ui()
        self.refresh()

    def _init_ui(self) -> None:
        """Initialize the UI layout."""
        page = QVBoxLayout(self)
        page.setSpacing(16)
        page.setContentsMargins(24, 22, 24, 22)

        page.addWidget(self._build_hero())

        cards_layout = QGridLayout()
        cards_layout.setSpacing(14)

        self._values: Dict[str, QLabel] = {}
        self._notes: Dict[str, QLabel] = {}
        cards = [
            ("total", "Total coins", 0, 0, 1, 1),
            ("pow", "Proof-of-work coins", 0, 1, 1, 1),
            ("cpu", "CPU-mineable coins", 0, 2, 1, 1),
            ("pools", "Pools in directory", 1, 0, 1, 1),
            ("details", "Coins with details", 1, 1, 1, 1),
            ("verified", "Verified coins", 1, 2, 1, 1),
            ("recent", "New in the last 7 days", 2, 0, 1, 1),
            ("scan", "Last discovery scan", 2, 1, 1, 2),
        ]
        for key, label_text, row, column, row_span, column_span in cards:
            label = QLabel(label_text)
            label.setProperty("class", "stat-label")
            value = QLabel("0")
            value.setProperty("class", "stat-value")
            value.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)

            card = QFrame()
            card.setObjectName("statCard")
            add_shadow(card, blur=22, offset_y=6, alpha=110)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(20, 16, 20, 16)
            card_layout.setSpacing(4)
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            note = QLabel("")
            note.setProperty("class", "hint")
            note.setWordWrap(True)
            note.setVisible(False)
            card_layout.addWidget(note)
            cards_layout.addWidget(card, row, column, row_span, column_span)
            self._values[key] = value
            self._notes[key] = note
            help_text = CARD_HELP.get(key, "")
            if help_text:
                card.setToolTip(help_text)
                label.setToolTip(help_text)
                value.setToolTip(help_text)

        for column in range(3):
            cards_layout.setColumnStretch(column, 1)
        page.addLayout(cards_layout)
        page.addWidget(self._build_last_scan())

        howto = QGroupBox("How to use Nebula")
        howto_layout = QVBoxLayout(howto)
        howto_text = QLabel(
            "1. Discover: search the coin catalogue.\n"
            "2. Research: fetch details, pools and the CPU fit.\n"
            "3. Mining: choose a pool and coin, then check the pool link "
            "before you start.")
        howto_text.setWordWrap(True)
        howto_layout.addWidget(howto_text)
        page.addWidget(howto)
        page.addStretch(1)

    def _build_last_scan(self) -> QFrame:
        """Build the card that keeps the summary of the last scan."""
        card = QFrame()
        card.setObjectName("statCard")
        add_shadow(card, blur=22, offset_y=6, alpha=110)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(4)
        title = QLabel("LAST SCAN")
        title.setProperty("class", "stat-label")
        layout.addWidget(title)
        self.last_scan_label = QLabel("No scan recorded yet.")
        self.last_scan_label.setWordWrap(True)
        layout.addWidget(self.last_scan_label)
        self.last_scan_note = QLabel("Open Settings and choose Scan Now.")
        self.last_scan_note.setProperty("class", "hint")
        self.last_scan_note.setWordWrap(True)
        layout.addWidget(self.last_scan_note)
        return card

    def _build_hero(self) -> QFrame:
        """Build the welcome card at the top of the page."""
        hero = QFrame()
        hero.setObjectName("heroCard")
        add_shadow(hero, blur=34, offset_y=10, alpha=140)
        layout = QVBoxLayout(hero)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(10)

        top_row = QHBoxLayout()
        title = QLabel(
            'Welcome to <span style="color:#a78bfa">Nebula</span>')
        title.setObjectName("heroTitle")
        top_row.addWidget(title)
        top_row.addStretch(1)
        self.status_pill = QLabel("Local data")
        self.status_pill.setObjectName("statusPill")
        self.status_pill.setToolTip(
            "Every number comes from the database on this computer. "
            "No account and no cloud.")
        top_row.addWidget(self.status_pill, 0, Qt.AlignTop)
        layout.addLayout(top_row)

        subtitle = QLabel(
            "Free coin data, a local database, and a mining plan you "
            "control.")
        subtitle.setObjectName("heroSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addSpacing(6)
        button_row = QHBoxLayout()
        button_row.setSpacing(10)
        self.refresh_button = HudButton("Refresh statistics")
        self.refresh_button.setProperty("accent", True)
        self.refresh_button.clicked.connect(self.refresh)
        button_row.addWidget(self.refresh_button)
        hint = QLabel("All data is stored on this computer.")
        hint.setProperty("class", "hint")
        button_row.addWidget(hint)
        button_row.addStretch(1)
        layout.addLayout(button_row)
        return hero

    def refresh(self) -> None:
        """Reload the statistics from the database."""
        self._update_stats()

    def _update_stats(self) -> None:
        """Update statistics from the database.

        Each card reads its own number, so one failed query marks one card
        and keeps the other numbers.
        """
        if not self.database:
            return
        database = self.database
        readers = {
            "total": lambda: str(database.count_coins()),
            "pow": lambda: str(database.get_classification_stats().get(
                "Potential Proof-of-Work", 0)),
            "cpu": lambda: str(database.get_classification_stats().get(
                "Potentially CPU-mineable", 0)),
            # Count in SQL: loading every recent row just to count it is slow.
            "recent": lambda: str(database.count_recent_coins(7)),
            "details": lambda: str(database.count_details()),
            "verified": lambda: str(database.count_verified_coins()),
            "pools": lambda: str(database.count_pools()),
            "scan": self._last_scan_time,
        }
        for key, reader in readers.items():
            self._set_card(key, reader)
        self._update_last_scan()

    def _set_card(self, key: str, reader) -> None:
        """Fill one card, or mark only that card when its query fails."""
        value = self._values[key]
        note = self._notes[key]
        try:
            text = str(reader())
        except Exception as exc:  # noqa: BLE001 - one card only
            logger.error("Could not load the %s card: %s", key, exc)
            value.setText("-")
            value.setToolTip(f"Could not load: {exc}")
            note.setText("Could not load this number. Choose Refresh "
                         "statistics to try again.")
            note.setVisible(True)
            return
        value.setText(text)
        value.setToolTip(CARD_HELP.get(key, ""))
        note.setVisible(False)

    def _last_scan_time(self) -> str:
        """Return the time of the last scan, or the word Never."""
        if not self.database:
            return "Never"
        last_scan = self.database.get_last_scan()
        if not last_scan:
            return "Never"
        return str(last_scan)[:19].replace("T", " ")

    def _update_last_scan(self) -> None:
        """Show the summary of the last scan, with its time."""
        if not self.database:
            return
        try:
            runs = self.database.get_scan_runs(1)
        except Exception as exc:  # noqa: BLE001 - the page must stay open
            logger.error("Could not load the last scan: %s", exc)
            self.last_scan_label.setText("Could not load the last scan.")
            self.last_scan_note.setText(str(exc))
            return
        if not runs:
            self.last_scan_label.setText("No scan recorded yet.")
            self.last_scan_note.setText("Open Settings and choose Scan Now.")
            return
        run = runs[0]
        self.last_scan_label.setText(
            f"New coins: {int(run.get('coins_new') or 0):,}.  "
            f"Merged records: {int(run.get('coins_merged') or 0):,}.  "
            f"Sources that did not answer: "
            f"{int(run.get('failed_sources') or 0)}.")
        when = str(run.get("finished_at") or "").replace("T", " ")[:19]
        self.last_scan_note.setText(
            f"Finished {when or 'at an unknown time'} "
            f"({run.get('trigger') or 'manual'} scan).")
