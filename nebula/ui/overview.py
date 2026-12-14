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
            cards_layout.addWidget(card, row, column, row_span, column_span)
            self._values[key] = value

        for column in range(3):
            cards_layout.setColumnStretch(column, 1)
        page.addLayout(cards_layout)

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
        """Update statistics from the database."""
        if not self.database:
            return
        try:
            self._values["total"].setText(str(self.database.count_coins()))

            stats = self.database.get_classification_stats()
            self._values["pow"].setText(
                str(stats.get("Potential Proof-of-Work", 0)))
            self._values["cpu"].setText(
                str(stats.get("Potentially CPU-mineable", 0)))

            # Count in SQL: loading every recent row just to count it is slow.
            self._values["recent"].setText(
                str(self.database.count_recent_coins(7)))

            self._values["details"].setText(
                str(self.database.count_details()))
            self._values["verified"].setText(
                str(self.database.count_verified_coins()))
            self._values["pools"].setText(str(self.database.count_pools()))

            last_scan = self.database.get_last_scan()
            if last_scan:
                self._values["scan"].setText(
                    last_scan[:19].replace("T", " "))
            else:
                self._values["scan"].setText("Never")
        except Exception as exc:  # noqa: BLE001 - keep the UI alive
            logger.error("Error updating overview stats: %s", exc)
            for value in self._values.values():
                value.setText("Error")
