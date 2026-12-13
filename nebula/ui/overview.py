"""Overview section displaying discovery statistics."""

from __future__ import annotations

import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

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
        layout = QGridLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        self._values: Dict[str, QLabel] = {}
        cards = [
            ("total", "Total Discovered:", 0, 0, 1, 1),
            ("pow", "Potential Proof-of-Work:", 0, 1, 1, 1),
            ("cpu", "Potentially CPU-mineable:", 0, 2, 1, 1),
            ("recent", "Recently Discovered (7 days):", 1, 0, 1, 3),
            ("scan", "Last Discovery Scan:", 2, 0, 1, 3),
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
            add_shadow(card, blur=18, offset_y=4)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 14, 18, 14)
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            layout.addWidget(card, row, column, row_span, column_span)
            self._values[key] = value

        self.refresh_button = HudButton("Refresh statistics")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(self.refresh_button, 3, 0, 1, 3)

        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        layout.setColumnStretch(2, 1)
        layout.setRowStretch(4, 1)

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
            self._values["pow"].setText(str(stats.get("Potential Proof-of-Work", 0)))
            self._values["cpu"].setText(str(stats.get("Potentially CPU-mineable", 0)))

            # Count in SQL: loading every recent row just to count it is slow.
            self._values["recent"].setText(
                str(self.database.count_recent_coins(7)))


            last_scan = self.database.get_last_scan()
            if last_scan:
                self._values["scan"].setText(last_scan[:19].replace("T", " "))
            else:
                self._values["scan"].setText("Never")
        except Exception as exc:  # noqa: BLE001 - keep the UI alive
            logger.error("Error updating overview stats: %s", exc)
            for value in self._values.values():
                value.setText("Error")
