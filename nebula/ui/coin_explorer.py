"""Coin Explorer section showing details for one cryptocurrency."""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QLabel, QVBoxLayout,
                               QWidget)

from .theme import add_shadow


class CoinExplorerSection(QWidget):
    """Coin Explorer displaying detailed information about an individual coin."""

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

    def __init__(self, database=None) -> None:
        super().__init__()
        self.database = database
        self._coin: Optional[Dict] = None
        self._init_ui()

    def _init_ui(self) -> None:
        """Initialize the UI layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        self.title_label = QLabel("Select a coin in the Discover tab")
        self.title_label.setObjectName("panelTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        info_frame = QFrame()
        info_frame.setObjectName("card")
        add_shadow(info_frame, blur=22, offset_y=5)
        info_layout = QGridLayout(info_frame)
        info_layout.setContentsMargins(24, 20, 24, 20)
        info_layout.setVerticalSpacing(10)
        info_layout.setColumnStretch(1, 1)

        self._labels: Dict[str, QLabel] = {}
        for row, (key, label_text) in enumerate(self.FIELDS):
            label = QLabel(label_text)
            label.setStyleSheet("font-weight: bold;")
            label.setAlignment(Qt.AlignRight | Qt.AlignTop)
            value = QLabel("N/A")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            info_layout.addWidget(label, row, 0)
            info_layout.addWidget(value, row, 1)
            self._labels[key] = value

        layout.addWidget(info_frame)
        layout.addStretch(1)

    def set_coin(self, coin_data: Dict) -> None:
        """Display information for a selected cryptocurrency."""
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
            if key == "source":
                text = str(value) if value else "N/A"
            self._labels[key].setText(text)

        if coin_data.get("is_duplicate") or coin_data.get("duplicate_of_id"):
            target = coin_data.get("duplicate_of_id") or "another entry"
            self._labels["duplicate"].setText(
                f"Flagged as a different project (related to coin id {target})"
            )
        else:
            self._labels["duplicate"].setText("No duplicate flag")

    def clear(self) -> None:
        """Reset the view."""
        self._coin = None
        self.title_label.setText("Select a coin in the Discover tab")
        for label in self._labels.values():
            label.setText("N/A")
