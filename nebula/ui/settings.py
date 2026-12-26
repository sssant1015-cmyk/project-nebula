"""Settings section for discovery sources, scans and database information."""

from __future__ import annotations

import logging
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QDoubleSpinBox, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QSizePolicy,
                               QTableView, QVBoxLayout, QWidget)

from ..config import CLASSIFICATION_LABELS, SCAN_INTERVALS
from ..fees import DEFAULT_FEE_PERCENT, format_decimal
from ..database import NebulaDatabase
from .texts import scan_summary_text, source_failed_text
from .theme import HudButton

logger = logging.getLogger(__name__)

# A larger text size helps on a small screen.
TEXT_SIZES = [
    ("Normal", 1.0),
    ("Large", 1.15),
    ("Largest", 1.3),
]


class SettingsSection(QWidget):
    """Settings for managing discovery sources and configuration."""

    scan_requested = Signal()
    cancel_requested = Signal()
    frequency_changed = Signal(str)
    fee_changed = Signal()
    text_scale_changed = Signal(float)

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._fee_unlocked = False
        self._init_ui()
        self.refresh()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        """Initialize the UI layout."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        # Discovery sources
        source_group = QGroupBox("Discovery Sources")
        source_layout = QVBoxLayout(source_group)

        self.source_model = QStandardItemModel()
        self.source_model.setHorizontalHeaderLabels(
            ["Source", "Status", "Enabled", "Last scan", "Coins on last scan"]
        )
        self.source_table = QTableView()
        self.source_table.setModel(self.source_model)
        self.source_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.source_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.source_table.verticalHeader().setVisible(False)
        self.source_table.setMinimumHeight(160)
        header = self.source_table.horizontalHeader()
        header.setStretchLastSection(True)
        self.source_table.setColumnWidth(0, 170)
        self.source_table.setColumnWidth(1, 130)
        self.source_table.setColumnWidth(2, 90)
        self.source_table.setColumnWidth(3, 200)
        source_layout.addWidget(self.source_table)

        button_layout = QHBoxLayout()
        self.enable_btn = HudButton("Enable selected")
        self.disable_btn = HudButton("Disable selected")
        self.refresh_btn = HudButton("Refresh")
        self.enable_btn.clicked.connect(lambda: self._set_selected_enabled(True))
        self.disable_btn.clicked.connect(lambda: self._set_selected_enabled(False))
        self.refresh_btn.clicked.connect(self.refresh)
        button_layout.addWidget(self.enable_btn)
        button_layout.addWidget(self.disable_btn)
        button_layout.addWidget(self.refresh_btn)
        button_layout.addStretch(1)
        source_layout.addLayout(button_layout)

        layout.addWidget(source_group)

        # Scan control
        scan_group = QGroupBox("Discovery Scan")
        scan_layout = QVBoxLayout(scan_group)

        controls = QHBoxLayout()
        self.scan_now_btn = HudButton("Scan Now")
        self.scan_now_btn.setProperty("accent", True)
        self.cancel_btn = HudButton("Cancel Scan")
        self.cancel_btn.setEnabled(False)
        self.scan_now_btn.clicked.connect(self.scan_requested.emit)
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        controls.addWidget(self.scan_now_btn)
        controls.addWidget(self.cancel_btn)
        controls.addStretch(1)
        scan_layout.addLayout(controls)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        scan_layout.addWidget(self.progress_bar)

        self.current_source_label = QLabel("Current source: idle")
        self.counts_label = QLabel(
            "Successful: 0   Failed: 0   Skipped: 0   "
            "New coins: 0   Merged: 0"
        )
        self.message_label = QLabel("No scan has run in this session.")
        self.message_label.setWordWrap(True)
        scan_layout.addWidget(self.current_source_label)
        scan_layout.addWidget(self.counts_label)
        scan_layout.addWidget(self.message_label)

        layout.addWidget(scan_group)

        # Transaction fees
        fee_group = self._build_fee_group()
        layout.addWidget(fee_group)

        # Scan frequency
        freq_group = QGroupBox("Scan Frequency")
        freq_layout = QHBoxLayout(freq_group)
        freq_layout.addWidget(QLabel("Automatic scan:"))
        self.freq_combo = QComboBox()
        for key, label in SCAN_INTERVALS.items():
            self.freq_combo.addItem(label, key)
        self.freq_combo.currentIndexChanged.connect(self._on_frequency_changed)
        freq_layout.addWidget(self.freq_combo)
        freq_layout.addStretch(1)
        layout.addWidget(freq_group)

        # Text size
        size_group = QGroupBox("Text size")
        size_layout = QHBoxLayout(size_group)
        size_layout.addWidget(QLabel("Text size, for a small screen:"))
        self.text_size_combo = QComboBox()
        for label, value in TEXT_SIZES:
            self.text_size_combo.addItem(label, value)
        self.text_size_combo.currentIndexChanged.connect(
            self._on_text_size_changed)
        size_layout.addWidget(self.text_size_combo)
        size_layout.addStretch(1)
        layout.addWidget(size_group)

        # Scan history
        history_group = QGroupBox("Scan History")
        history_layout = QVBoxLayout(history_group)
        self.history_label = QLabel("No scans recorded yet.")
        self.history_label.setWordWrap(True)
        history_layout.addWidget(self.history_label)
        layout.addWidget(history_group)

        # Database information
        db_group = QGroupBox("Database Settings")
        db_layout = QVBoxLayout(db_group)
        self.path_label = QLabel("Database: nebula.db")
        db_layout.addWidget(self.path_label)
        layout.addWidget(db_group)
        layout.addStretch(1)

        # Keep each panel at its natural height so the empty space stays at
        # the bottom of the tab.
        for group in (source_group, scan_group, fee_group, freq_group,
                      size_group, history_group, db_group):
            group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

    def _build_fee_group(self) -> QGroupBox:
        """Build the administrator panel for the transaction fee rule."""
        group = QGroupBox("Transaction Fees")
        layout = QVBoxLayout(group)

        self.fee_status_label = QLabel(
            "Transaction fees are enabled at 1%.")
        self.fee_status_label.setWordWrap(True)
        layout.addWidget(self.fee_status_label)

        rule_row = QHBoxLayout()
        self.fee_enabled_check = QCheckBox(
            "Charge a fee on each transaction")
        rule_row.addWidget(self.fee_enabled_check)
        rule_row.addWidget(QLabel("Fee (%):"))
        self.fee_percent_spin = QDoubleSpinBox()
        self.fee_percent_spin.setRange(0.0, 100.0)
        self.fee_percent_spin.setDecimals(4)
        self.fee_percent_spin.setValue(float(DEFAULT_FEE_PERCENT))
        self.fee_percent_spin.setMinimumWidth(110)
        rule_row.addWidget(self.fee_percent_spin)
        rule_row.addStretch(1)
        layout.addLayout(rule_row)

        admin_row = QHBoxLayout()
        admin_row.addWidget(QLabel("Administrator password:"))
        self.fee_password_edit = QLineEdit()
        self.fee_password_edit.setEchoMode(QLineEdit.Password)
        admin_row.addWidget(self.fee_password_edit, 1)
        self.fee_unlock_button = HudButton("Unlock")
        self.fee_unlock_button.clicked.connect(self._unlock_fee_settings)
        admin_row.addWidget(self.fee_unlock_button)
        self.fee_save_button = HudButton("Save fee settings")
        self.fee_save_button.setProperty("accent", True)
        self.fee_save_button.setEnabled(False)
        self.fee_save_button.clicked.connect(self._save_fee_settings)
        admin_row.addWidget(self.fee_save_button)
        layout.addLayout(admin_row)

        self.fee_message_label = QLabel(
            "Only an administrator can change the fee rule.")
        self.fee_message_label.setWordWrap(True)
        self.fee_message_label.setProperty("class", "hint")
        layout.addWidget(self.fee_message_label)
        return group

    # ---------------------------------------------------------------- data

    def refresh(self) -> None:
        """Reload sources and the saved scan frequency."""
        self._load_sources()
        if self.database:
            frequency = self.database.get_setting("scan_frequency", "manual")
            index = self.freq_combo.findData(frequency)
            if index >= 0:
                self.freq_combo.blockSignals(True)
                self.freq_combo.setCurrentIndex(index)
                self.freq_combo.blockSignals(False)
            db_path = getattr(self.database, "path", "nebula.db")
            self.path_label.setText(f"Database: {db_path}")
            index = self.text_size_combo.findData(self._text_scale())
            if index >= 0:
                self.text_size_combo.blockSignals(True)
                self.text_size_combo.setCurrentIndex(index)
                self.text_size_combo.blockSignals(False)
        self._refresh_fee_panel()
        self.refresh_history()

    def refresh_history(self) -> None:
        """Show the last few scan runs."""
        if not self.database:
            return
        try:
            runs = self.database.get_scan_runs(5)
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not read scan history: %s", exc)
            return
        if not runs:
            self.history_label.setText("No scans recorded yet.")
            return
        lines = []
        for run in runs:
            when = str(run.get("finished_at", ""))[:19].replace("T", " ")
            lines.append(
                f"{when}  {run.get('trigger')}  new {run.get('coins_new', 0)}  "
                f"merged {run.get('coins_merged', 0)}  "
                f"failed {run.get('failed_sources', 0)}")
        self.history_label.setText("\n".join(lines))

    def _load_sources(self) -> None:
        """Load discovery sources from the database."""
        if not self.database:
            return
        try:
            sources = self.database.get_all_sources()
        except Exception as exc:  # noqa: BLE001
            logger.error("Error loading sources: %s", exc)
            return

        self.source_model.setRowCount(0)
        for source in sources:
            name = source.get("name", "Unknown")
            enabled = bool(source.get("enabled", 1))
            status = source.get("scan_status", "idle")
            if source.get("error_message"):
                status = f"{status}: {source['error_message']}"
            last_scan = source.get("last_scanned") or "Never"
            if last_scan != "Never":
                last_scan = str(last_scan)[:19].replace("T", " ")
            row = [
                QStandardItem(name),
                QStandardItem(str(status).title()),
                QStandardItem("Yes" if enabled else "No"),
                QStandardItem(last_scan),
                QStandardItem(str(source.get("coins_discovered", 0))),
            ]
            for item in row:
                item.setEditable(False)
            self.source_model.appendRow(row)

    def _selected_source_name(self) -> Optional[str]:
        index = self.source_table.currentIndex()
        if not index.isValid():
            return None
        item = self.source_model.item(index.row(), 0)
        return item.text() if item else None

    def _set_selected_enabled(self, enabled: bool) -> None:
        name = self._selected_source_name()
        if not name or not self.database:
            self.message_label.setText("Select a source first.")
            return
        ok = self.database.set_source_enabled(name, enabled)
        if ok:
            self.message_label.setText(
                f"{name} is now {'enabled' if enabled else 'disabled'}."
            )
        else:
            self.message_label.setText(f"Could not change {name}.")
        self._load_sources()

    def _refresh_fee_panel(self) -> None:
        """Load the fee rule and lock the controls until an unlock."""
        if not self.database:
            return
        settings = self.database.get_fee_settings()
        self._fee_unlocked = False
        self.fee_enabled_check.setChecked(settings["enabled"])
        self.fee_percent_spin.setValue(float(settings["percent"]))
        rate = format_decimal(settings["percent"], 4)
        if settings["enabled"]:
            self.fee_status_label.setText(
                f"Transaction fees are enabled at {rate}%.")
        else:
            self.fee_status_label.setText(
                "Transaction fees are disabled. Users see no fee.")
        if settings["has_password"]:
            self.fee_password_edit.setPlaceholderText("Administrator password")
            self.fee_message_label.setText(
                "Enter the administrator password and choose Unlock to "
                "change the fee rule.")
        else:
            self.fee_password_edit.setPlaceholderText(
                "New password, at least 4 characters")
            self.fee_message_label.setText(
                "No administrator password is set yet. Type a new password "
                "of at least 4 characters and choose Unlock to create it.")
        self.fee_password_edit.clear()
        self._set_fee_controls_enabled(False)

    def _set_fee_controls_enabled(self, enabled: bool) -> None:
        """Allow fee changes only after a successful unlock."""
        self._fee_unlocked = bool(enabled)
        self.fee_enabled_check.setEnabled(enabled)
        self.fee_percent_spin.setEnabled(enabled)
        self.fee_save_button.setEnabled(enabled)

    def _unlock_fee_settings(self) -> None:
        """Check or create the administrator password."""
        if not self.database:
            return
        password = self.fee_password_edit.text()
        if not self.database.has_admin_password():
            ok, message = self.database.set_admin_password(password)
        elif self.database.verify_admin_password(password):
            ok, message = True, "Administrator mode is unlocked."
        else:
            ok, message = False, "The administrator password is not correct."
        self.fee_message_label.setText(message)
        if ok:
            self._set_fee_controls_enabled(True)
            if not self.database.has_admin_password():
                self.fee_password_edit.clear()
            self.fee_password_edit.setPlaceholderText(
                "Administrator password")

    def _save_fee_settings(self) -> None:
        """Save the fee rule after a second password check in the database."""
        if not self.database:
            return
        ok, message = self.database.save_fee_settings(
            self.fee_enabled_check.isChecked(),
            self.fee_percent_spin.value(),
            self.fee_password_edit.text())
        self.fee_message_label.setText(message)
        if not ok:
            return
        self._refresh_fee_panel()
        self.fee_message_label.setText(message)
        self.fee_changed.emit()

    def _text_scale(self) -> float:
        """Return the saved text size factor."""
        if not self.database:
            return 1.0
        try:
            return float(self.database.get_setting("text_scale", "1") or 1)
        except (TypeError, ValueError):
            return 1.0

    def _on_text_size_changed(self) -> None:
        """Save a new text size and apply it at once."""
        key = self.text_size_combo.currentData()
        if not key:
            return
        if self.database:
            self.database.set_setting("text_scale", str(key))
        self.text_scale_changed.emit(float(key))

    def _on_frequency_changed(self) -> None:
        key = self.freq_combo.currentData()
        if not key:
            return
        if self.database:
            self.database.set_setting("scan_frequency", key)
        self.frequency_changed.emit(key)

    # ------------------------------------------------------- scan progress

    def set_scanning(self, scanning: bool) -> None:
        """Update the controls for a running or finished scan."""
        self.scan_now_btn.setEnabled(not scanning)
        self.cancel_btn.setEnabled(scanning)
        if scanning:
            self.progress_bar.setRange(0, 0)
            self.current_source_label.setText("Current source: starting...")
        else:
            self.progress_bar.setRange(0, 100)
            self.current_source_label.setText("Current source: idle")

    def update_progress(self, event: Dict) -> None:
        """Show one progress event from the discovery worker."""
        phase = event.get("phase")
        summary = event.get("summary") or {}
        counts = (
            f"Successful: {summary.get('successful_sources', 0)}   "
            f"Failed: {summary.get('failed_sources', 0)}   "
            f"Skipped: {summary.get('skipped_sources', 0)}   "
            f"New coins: {summary.get('coins_new', 0):,}   "
            f"Merged: {summary.get('coins_merged', 0):,}"
        )
        self.counts_label.setText(counts)

        if phase == "started":
            self.current_source_label.setText(
                f"Current source: {event.get('label', event.get('source', ''))}"
            )
            self.message_label.setText("Scanning...")
        elif phase == "skipped":
            self.message_label.setText(
                f"{event.get('source')} skipped: {event.get('reason', '')}"
            )
        elif phase == "finished":
            if event.get("ok"):
                self.message_label.setText(
                    f"{event.get('source')} completed. "
                    f"New coins: {event.get('new', 0):,}. "
                    f"Merged records: {event.get('merged', 0):,}."
                )
            else:
                self.message_label.setText(source_failed_text(
                    str(event.get("source") or ""),
                    str(event.get("error") or "")))
        elif phase == "complete":
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
            self.set_scanning(False)
            self.message_label.setText(scan_summary_text(summary))
