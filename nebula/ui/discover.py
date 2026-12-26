"""Discover section for searching and filtering cryptocurrencies."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QTimer, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QTableView,
                               QVBoxLayout, QWidget)

from ..database import NebulaDatabase
from .theme import HudButton, add_shadow

logger = logging.getLogger(__name__)

CLASS_FILTERS = [
    ("All classifications", None),
    ("Discovered", "discovered"),
    ("Potential Proof-of-Work", "potential_pow"),
    ("Potentially CPU-mineable", "potentially_cpu_mineable"),
    ("Requires verification", "requires_verification"),
    ("Unknown", "unknown"),
]

# One short line per class filter, so the words are clear.
CLASS_HELP = {
    None: "All coins in the catalogue, whatever their state.",
    "discovered": "A source listed this coin. No check has run yet.",
    "potential_pow": "A source says the coin uses proof of work. "
                     "Nebula has not proved it.",
    "potentially_cpu_mineable": "The coin may run on a normal processor. "
                                 "This is a score, not a promise.",
    "requires_verification": "The facts need a check before you trust them.",
    "unknown": "Nebula has too little information about this coin.",
}

HEADERS = ["Name", "Ticker", "Algorithm", "Consensus", "Classification",
           "Source", "Discovered"]

# Column index -> field name used for sorting.
SORT_FIELDS = ["name", "ticker", "algorithm", "consensus", "classification",
               "source", "discovery_date"]


class CoinTableModel(QAbstractTableModel):
    """Light table model over a list of coin dicts.

    A ``QStandardItemModel`` needs one item object per cell, which is slow and
    heavy for a catalogue of tens of thousands of coins. This model keeps only
    the dicts and renders cells on demand.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: List[Dict] = []
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder

    # ------------------------------------------------------------- Qt API

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(HEADERS)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        if role != Qt.DisplayRole:
            return None
        coin = self._rows[index.row()]
        field = SORT_FIELDS[index.column()]
        value = coin.get(field, "")
        if value is None:
            value = ""
        if field == "classification":
            return str(value).replace("_", " ").title() or "Unknown"
        if field == "discovery_date":
            return str(value)[:10]
        if field in ("algorithm", "consensus", "source"):
            return str(value) or "N/A"
        return str(value)

    def headerData(self, section: int, orientation: Qt.Orientation,  # noqa: N802
                   role: int = Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return HEADERS[section]
        return None

    def sort(self, column: int, order: Qt.SortOrder = Qt.AscendingOrder) -> None:
        """Sort the rows in place by one column."""
        if not (0 <= column < len(SORT_FIELDS)):
            return
        self._sort_column = column
        self._sort_order = order
        field = SORT_FIELDS[column]
        reverse = order == Qt.DescendingOrder

        def key(coin: Dict):
            value = str(coin.get(field) or "").strip().lower()
            # Empty values go last in both directions.
            return (value == "", value)

        self.layoutAboutToBeChanged.emit()
        self._rows.sort(key=key, reverse=reverse)
        self.layoutChanged.emit()

    # --------------------------------------------------------- own API

    def set_coins(self, coins: List[Dict]) -> None:
        """Replace every row. A current sort is applied again."""
        self.beginResetModel()
        self._rows = list(coins)
        if self._sort_column >= 0:
            field = SORT_FIELDS[self._sort_column]
            reverse = self._sort_order == Qt.DescendingOrder

            def key(coin: Dict):
                value = str(coin.get(field) or "").strip().lower()
                return (value == "", value)

            self._rows.sort(key=key, reverse=reverse)
        self.endResetModel()

    def coin_at(self, row: int) -> Optional[Dict]:
        """Return the coin shown in one row, or None."""
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None


class DiscoverSection(QWidget):
    """Discover section with a searchable cryptocurrency catalogue."""

    coin_selected = Signal(dict)

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._coins: List[Dict] = []
        self._filtered: List[Dict] = []
        self._init_ui()
        self.refresh()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        """Initialize the UI layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        filter_frame = QFrame()
        filter_frame.setObjectName("card")
        add_shadow(filter_frame, blur=20, offset_y=5)
        filter_box = QVBoxLayout(filter_frame)
        filter_box.setContentsMargins(14, 12, 14, 12)
        filter_box.setSpacing(10)
        filter_layout = QHBoxLayout()

        filter_layout.addWidget(QLabel("Search:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type a coin name or ticker...")
        self.search_input.setMinimumWidth(240)
        self.search_input.setClearButtonEnabled(True)
        # Wait for a short pause so typing does not filter on every key.
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self._apply_filters)
        self.search_input.textChanged.connect(self._on_search_text)
        filter_layout.addWidget(self.search_input, 1)

        self.refresh_button = HudButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        filter_layout.addWidget(self.refresh_button)
        filter_box.addLayout(filter_layout)

        combo_row = QHBoxLayout()
        combo_row.setSpacing(8)
        combo_row.addWidget(QLabel("Algorithm:"))
        self.alg_combo = QComboBox()
        self.alg_combo.setMinimumWidth(150)
        self.alg_combo.currentIndexChanged.connect(self._apply_filters)
        combo_row.addWidget(self.alg_combo, 1)

        combo_row.addWidget(QLabel("Consensus:"))
        self.consensus_combo = QComboBox()
        self.consensus_combo.setMinimumWidth(140)
        self.consensus_combo.currentIndexChanged.connect(self._apply_filters)
        combo_row.addWidget(self.consensus_combo, 1)

        combo_row.addWidget(QLabel("Class:"))
        self.class_combo = QComboBox()
        self.class_combo.setMinimumWidth(180)
        for label, value in CLASS_FILTERS:
            self.class_combo.addItem(label, value)
            self.class_combo.setItemData(self.class_combo.count() - 1,
                                         CLASS_HELP.get(value, ""),
                                         Qt.ToolTipRole)
        self.class_combo.setToolTip(
            "Pick the state of the coin. A short note follows each state.")
        self.class_combo.currentIndexChanged.connect(self._apply_filters)
        combo_row.addWidget(self.class_combo, 1)
        combo_row.addStretch(1)

        filter_box.addLayout(combo_row)
        layout.addWidget(filter_frame)

        self.table_view = QTableView()
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_view.setSortingEnabled(True)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.verticalHeader().setVisible(False)
        # One click chooses a row. A double click or the Enter key opens it.
        self.table_view.activated.connect(self._on_row_activated)

        hint = QLabel("Double-click a row, or press Enter, to open Coin "
                      "Explorer.")
        hint.setProperty("class", "hint")
        layout.addWidget(hint)

        self._model = CoinTableModel(self)
        self.table_view.setModel(self._model)

        # Fixed widths keep the header cheap; resizing to contents would scan
        # every row in a large catalogue.
        header = self.table_view.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column, width in enumerate([0, 100, 120, 115, 165, 110, 100]):
            if column and width:
                self.table_view.setColumnWidth(column, width)

        layout.addWidget(self.table_view)

        self.count_label = QLabel("0 coins")
        layout.addWidget(self.count_label)

        self.empty_label = QLabel("")
        self.empty_label.setProperty("class", "hint")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

    # ---------------------------------------------------------------- data

    def refresh(self) -> None:
        """Reload all coins and filter options from the database."""
        if not self.database:
            return
        try:
            self._coins = self.database.get_catalogue_coins()
        except Exception as exc:  # noqa: BLE001
            logger.error("Error loading discover data: %s", exc)
            self._coins = []
        self._reload_combo(self.alg_combo, "All algorithms",
                           self._distinct("algorithm"))
        self._reload_combo(self.consensus_combo, "All consensus",
                           self._distinct("consensus"))
        self._apply_filters()

    def _distinct(self, column: str) -> List[str]:
        try:
            return self.database.get_distinct_values(column)
        except Exception as exc:  # noqa: BLE001
            logger.error("Error reading %s values: %s", column, exc)
            return []

    @staticmethod
    def _reload_combo(combo: QComboBox, all_label: str, values: List[str]) -> None:
        """Replace the items of a filter combo and keep its selection."""
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(all_label, None)
        for value in values:
            combo.addItem(value, value)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _on_search_text(self, _text: str) -> None:
        """Restart the short pause before the search is applied."""
        self._search_timer.start()

    def _apply_filters(self) -> None:
        """Filter the stored coins and repopulate the table."""
        text = self.search_input.text().strip().lower()
        algorithm = self.alg_combo.currentData()
        consensus = self.consensus_combo.currentData()
        classification = self.class_combo.currentData()

        if text:
            filtered = [
                coin for coin in self._coins
                if text in str(coin.get("name", "")).lower()
                or text in str(coin.get("ticker", "")).lower()
            ]
        else:
            filtered = list(self._coins)

        if algorithm:
            filtered = [c for c in filtered if c.get("algorithm") == algorithm]
        if consensus:
            filtered = [c for c in filtered if c.get("consensus") == consensus]
        if classification:
            filtered = [c for c in filtered
                        if c.get("classification") == classification]

        self._filtered = filtered
        self._model.set_coins(filtered)
        self.count_label.setText(
            f"{len(filtered):,} of {len(self._coins):,} coins")
        self.empty_label.setText(self._empty_text(filtered))
        self.table_view.scrollToTop()

    def _empty_text(self, filtered: List[Dict]) -> str:
        """Return the next step when the table shows no row."""
        if filtered:
            return ""
        if not self._coins:
            return ("No coins yet. Open Settings, choose Scan Now, then "
                    "choose Refresh here.")
        return "No coin matches this search and these filters. Clear a filter."

    def _on_row_activated(self, index) -> None:
        """Emit the chosen coin. A double click or Enter opens it."""
        coin = self._model.coin_at(index.row())
        if coin is not None:
            self.coin_selected.emit(coin)

    def focus_search(self) -> None:
        """Put the cursor in the search box."""
        self.search_input.setFocus()
        self.search_input.selectAll()

    def state(self) -> Dict:
        """Return the search and filters, to restore at the next start."""
        return {
            "search": self.search_input.text(),
            "algorithm": self.alg_combo.currentData() or "",
            "consensus": self.consensus_combo.currentData() or "",
            "classification": self.class_combo.currentData() or "",
        }

    def restore(self, state: Dict) -> None:
        """Put back the search and filters of the last session."""
        if not state:
            return
        self.search_input.setText(str(state.get("search") or ""))
        for combo, key in ((self.alg_combo, "algorithm"),
                           (self.consensus_combo, "consensus"),
                           (self.class_combo, "classification")):
            value = str(state.get(key) or "")
            index = combo.findData(value if value else None)
            if index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
        self._apply_filters()
