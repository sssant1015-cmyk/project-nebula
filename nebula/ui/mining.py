"""Mining tab: plan and run a miner, track wallets, estimate profit.

The app never downloads miner software. The user installs a miner and picks
its file. Running it needs an explicit confirmation each time.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shlex
import uuid
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog,
                               QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QScrollArea, QSpinBox,
                               QTextEdit, QVBoxLayout, QWidget)

from ..background import TaskWorker
from ..classification import (DISPLAY_ALGORITHMS, display_algorithm,
                              normalize_algorithm)
from ..config import CPU_FRIENDLY_ALGORITHMS, POW_ALGORITHMS
from ..database import NebulaDatabase
from ..fees import DEFAULT_FEE_PERCENT, FeeError, calculate_fee, format_decimal
from ..metrics import summarize_output
from ..miner_install import MINER_RELEASES, MinerInstaller
from ..mining import (MINER_ALGORITHMS, MINER_LABELS, MiningPlan, MiningRunner,
                      resolve_pool_host, split_pool_scheme, short_wallet,
                      validate_wallet)
from ..profitability import ProfitInputs, estimate, fetch_price, unit_multiplier
from .theme import HudButton

logger = logging.getLogger(__name__)


class AddCoinDialog(QDialog):
    """Ask for the public details of a coin that is not in the list."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add a coin")
        layout = QFormLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Coin name, for example Babacoin")
        layout.addRow("Name:", self.name_edit)

        self.ticker_edit = QLineEdit()
        self.ticker_edit.setPlaceholderText("Ticker, for example BBC")
        layout.addRow("Ticker:", self.ticker_edit)

        # Every known algorithm is offered, and the box is editable, so a coin
        # with an algorithm that Nebula does not know can still be added.
        self.algorithm_combo = QComboBox()
        self.algorithm_combo.setEditable(True)
        self.algorithm_combo.setInsertPolicy(QComboBox.NoInsert)
        self.algorithm_combo.lineEdit().setPlaceholderText(
            "Pick an algorithm, or type one")
        keys = (set(CPU_FRIENDLY_ALGORITHMS) | set(POW_ALGORITHMS)
                | set(DISPLAY_ALGORITHMS)
                | {key for table in MINER_ALGORITHMS.values() for key in table})
        for key in sorted(keys, key=lambda name: display_algorithm(name)):
            self.algorithm_combo.addItem(display_algorithm(key), key)
        index = self.algorithm_combo.findData("ghostrider")
        self.algorithm_combo.setCurrentIndex(index if index >= 0 else 0)
        layout.addRow("Algorithm:", self.algorithm_combo)

        self.website_edit = QLineEdit()
        self.website_edit.setPlaceholderText("Website (optional)")
        layout.addRow("Website:", self.website_edit)

        note = QLabel("The coin is stored on this computer and appears in the "
                      "plan at once. Type the algorithm if it is not in the "
                      "list. Pool names must list this coin before the pool "
                      "appears.")
        note.setWordWrap(True)
        note.setProperty("class", "hint")
        layout.addRow(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self.name_edit.setFocus()

    def values(self) -> tuple[str, str, str, str]:
        """Return the name, ticker, algorithm key and website."""
        return (self.name_edit.text().strip(),
                self.ticker_edit.text().strip().upper(),
                self._algorithm_key(),
                self.website_edit.text().strip())

    def _algorithm_key(self) -> str:
        """Return the algorithm that the user picked or typed."""
        text = self.algorithm_combo.currentText().strip()
        index = self.algorithm_combo.findText(text)
        if index >= 0:
            stored = str(self.algorithm_combo.itemData(index) or "")
            if stored:
                return stored
        return normalize_algorithm(text)


class CommandDialog(QDialog):
    """Let the user edit or replace the command arguments."""

    def __init__(self, arguments: str,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit the command")
        self.resize(640, 260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        note = QLabel(
            "These are the arguments after the miner program. Add flags, or "
            "paste the full command from the pool page. Nebula removes the "
            "miner name at the start and uses the file you chose. The wallet "
            "is shown in full here.")
        note.setWordWrap(True)
        note.setProperty("class", "hint")
        layout.addWidget(note)

        self.text_edit = QPlainTextEdit(arguments)
        self.text_edit.setProperty("class", "code")
        layout.addWidget(self.text_edit, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def text(self) -> str:
        """Return the edited argument line."""
        return self.text_edit.toPlainText().strip()


class MiningSection(QWidget):
    """Mining plan, wallet tracking and a profit estimate."""

    data_changed = Signal()

    def __init__(self, database: Optional[NebulaDatabase] = None) -> None:
        super().__init__()
        self.database = database
        self._coins: List[Dict] = []
        self._runner = MiningRunner()
        self._session_id = 0
        self._log_index = 0
        self._price_worker: Optional[TaskWorker] = None
        self._check_worker: Optional[TaskWorker] = None
        self._pool_hosts: Dict[tuple, str] = {}
        self._start_after_check = False
        self._custom_args: List[str] = []
        self._fee_settings = {"enabled": True, "percent": DEFAULT_FEE_PERCENT}
        # One draft has one reference, so a double click cannot charge twice.
        self._fee_reference = uuid.uuid4().hex
        self._init_ui()
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(150)
        self._filter_timer.timeout.connect(self._fill_coin_combo)
        self._log_timer = QTimer(self)
        self._log_timer.setInterval(700)
        self._log_timer.timeout.connect(self._refresh_log)
        self.refresh()

    # ------------------------------------------------------------------- UI

    def _init_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        layout = QVBoxLayout(inner)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        note = QLabel(
            "Use Download to get the official miner release, or install one "
            "yourself and choose the file. Nebula runs it only after you "
            "confirm. Only public wallet addresses are stored. Never paste a "
            "seed phrase.")
        note.setWordWrap(True)
        note.setProperty("class", "hint")
        layout.addWidget(note)

        columns = QHBoxLayout()
        columns.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)
        right = QVBoxLayout()
        right.setSpacing(14)
        left.addWidget(self._build_plan_group())
        left.addWidget(self._build_wallet_group())
        left.addWidget(self._build_fee_group())
        left.addStretch(1)
        right.addWidget(self._build_run_group())
        right.addStretch(1)
        columns.addLayout(left, 3)
        columns.addLayout(right, 2)
        layout.addLayout(columns)

        layout.addWidget(self._build_profit_group())
        layout.addStretch(1)

    def _build_plan_group(self) -> QGroupBox:
        group = QGroupBox("Mining plan")
        layout = QVBoxLayout(group)

        form = QFormLayout()
        self.coin_filter = QLineEdit()
        self.coin_filter.setPlaceholderText(
            "Type part of a name or ticker, for example monero or xmr")
        self.coin_filter.setClearButtonEnabled(True)
        self.coin_filter.textChanged.connect(self._on_coin_filter_changed)
        self.coin_filter.returnPressed.connect(self._coin_filter_return)
        form.addRow("Find coin:", self.coin_filter)

        coin_row = QHBoxLayout()
        coin_row.setSpacing(8)
        self.coin_combo = QComboBox()
        self.coin_combo.currentIndexChanged.connect(self._coin_changed)
        coin_row.addWidget(self.coin_combo, 1)
        self.add_coin_button = HudButton("Add coin")
        self.add_coin_button.clicked.connect(self._add_coin)
        coin_row.addWidget(self.add_coin_button)
        form.addRow("Coin:", coin_row)

        self.coin_hint = QLabel("")
        self.coin_hint.setWordWrap(True)
        self.coin_hint.setProperty("class", "hint")
        form.addRow("", self.coin_hint)

        self.pool_combo = QComboBox()
        self.pool_combo.setEditable(True)
        self.pool_combo.setInsertPolicy(QComboBox.NoInsert)
        self.pool_combo.lineEdit().setPlaceholderText(
            "Pool host, for example na.rplant.xyz")
        self.pool_combo.editTextChanged.connect(lambda _text: self._build_command())
        form.addRow("Pool:", self.pool_combo)

        self.port_edit = QLineEdit()
        self.port_edit.setPlaceholderText("Pool port, for example 3333")
        self.port_edit.textChanged.connect(self._build_command)
        form.addRow("Pool port:", self.port_edit)

        self.wallet_combo = QComboBox()
        form.addRow("Saved wallet:", self.wallet_combo)
        layout.addLayout(form)

        wallet_row = QHBoxLayout()
        wallet_row.addWidget(QLabel("New wallet:"))
        self.wallet_edit = QLineEdit()
        self.wallet_edit.setPlaceholderText("Public wallet address")
        wallet_row.addWidget(self.wallet_edit, 1)
        self.wallet_label_edit = QLineEdit()
        self.wallet_label_edit.setPlaceholderText("Label (optional)")
        self.wallet_label_edit.setMaximumWidth(180)
        wallet_row.addWidget(self.wallet_label_edit)
        self.save_wallet_button = HudButton("Save wallet")
        self.save_wallet_button.clicked.connect(self._save_wallet)
        wallet_row.addWidget(self.save_wallet_button)
        layout.addLayout(wallet_row)

        wallet_note = QLabel(
            "Nebula never asks for a private key. Paste only a public "
            "address that the pool can pay.")
        wallet_note.setWordWrap(True)
        wallet_note.setProperty("class", "hint")
        layout.addWidget(wallet_note)

        copy_row = QHBoxLayout()
        copy_row.setSpacing(8)
        self.copy_ticker_button = HudButton("Copy ticker")
        self.copy_pool_button = HudButton("Copy pool address")
        self.copy_wallet_button = HudButton("Copy wallet")
        for button, field in ((self.copy_ticker_button, "ticker"),
                              (self.copy_pool_button, "pool"),
                              (self.copy_wallet_button, "wallet")):
            button.setProperty("class", "copy")
            button.setToolTip("Copy this text to the clipboard")
            button.clicked.connect(
                lambda _checked=False, key=field: self._copy_plan_text(key))
            copy_row.addWidget(button)
        copy_row.addStretch(1)
        layout.addLayout(copy_row)

        settings_form = QFormLayout()
        self.worker_edit = QLineEdit("nebula")
        settings_form.addRow("Worker name:", self.worker_edit)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, 256)
        self.threads_spin.setValue(max(1, (os.cpu_count() or 2) // 2))
        settings_form.addRow("Threads:", self.threads_spin)
        self.miner_combo = QComboBox()
        for key, label in MINER_LABELS.items():
            self.miner_combo.addItem(label, key)
        self.miner_combo.currentIndexChanged.connect(self._miner_changed)
        settings_form.addRow("Miner:", self.miner_combo)
        layout.addLayout(settings_form)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("Miner file:"))
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Path to the miner program you installed")
        self.path_edit.textChanged.connect(self._build_command)
        path_row.addWidget(self.path_edit, 1)
        self.browse_button = HudButton("Browse")
        self.browse_button.clicked.connect(self._browse_miner)
        path_row.addWidget(self.browse_button)
        self.download_button = HudButton("Download")
        self.download_button.clicked.connect(self._download_miner)
        path_row.addWidget(self.download_button)
        layout.addLayout(path_row)

        av_note = QLabel(
            "Antivirus programs can remove a miner file after the download.")
        av_note.setWordWrap(True)
        av_note.setProperty("class", "hint")
        layout.addWidget(av_note)
        layout.addStretch(1)
        return group

    def _build_run_group(self) -> QGroupBox:
        group = QGroupBox("Run the miner")
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        self.plan_status = QLabel("")
        self.plan_status.setProperty("class", "plan-status")
        self.plan_status.setWordWrap(True)
        self.plan_status.setMinimumHeight(42)
        layout.addWidget(self.plan_status)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.start_button = HudButton("Start mining")
        self.start_button.setProperty("accent", True)
        self.start_button.clicked.connect(self._start_mining)
        self.stop_button = HudButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop_mining)
        buttons.addWidget(self.start_button, 1)
        buttons.addWidget(self.stop_button, 1)
        layout.addLayout(buttons)

        check_row = QHBoxLayout()
        check_row.setSpacing(8)
        self.check_button = HudButton("Check pool")
        self.check_button.clicked.connect(self._check_pool)
        self.build_button = HudButton("Show command")
        self.build_button.clicked.connect(self._build_command)
        check_row.addWidget(self.check_button, 1)
        check_row.addWidget(self.build_button, 1)
        layout.addLayout(check_row)

        command_header = QHBoxLayout()
        command_header.setSpacing(6)
        self.command_label = QLabel("COMMAND")
        self.command_label.setProperty("class", "section-label")
        command_header.addWidget(self.command_label)
        command_header.addStretch(1)
        self.edit_command_button = HudButton("Edit")
        self.edit_command_button.clicked.connect(self._edit_command)
        self.reset_command_button = HudButton("Reset")
        self.reset_command_button.clicked.connect(self._reset_command)
        command_header.addWidget(self.edit_command_button)
        command_header.addWidget(self.reset_command_button)
        layout.addLayout(command_header)

        self.command_view = QTextEdit()
        self.command_view.setReadOnly(True)
        self.command_view.setProperty("class", "code")
        self.command_view.setFixedHeight(120)
        layout.addWidget(self.command_view)

        extra_row = QHBoxLayout()
        extra_row.setSpacing(8)
        extra_row.addWidget(QLabel("Extra arguments:"))
        self.extra_edit = QLineEdit()
        self.extra_edit.setPlaceholderText(
            "Flags to add to the command, for example --tls")
        self.extra_edit.textChanged.connect(self._build_command)
        extra_row.addWidget(self.extra_edit, 1)
        layout.addLayout(extra_row)

        log_label = QLabel("MINER OUTPUT")
        log_label.setProperty("class", "section-label")
        layout.addWidget(log_label)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setProperty("class", "code")
        self.log_view.setMinimumHeight(220)
        self.log_view.setPlaceholderText("Miner output appears here.")
        layout.addWidget(self.log_view, 1)
        return group

    def _build_wallet_group(self) -> QGroupBox:
        group = QGroupBox("Wallets and rewards")
        layout = QVBoxLayout(group)
        self.wallets_view = QTextEdit()
        self.wallets_view.setReadOnly(True)
        self.wallets_view.setFixedHeight(88)
        layout.addWidget(self.wallets_view)

        reward_row = QHBoxLayout()
        reward_row.addWidget(QLabel("Reward amount:"))
        self.reward_amount = QDoubleSpinBox()
        self.reward_amount.setRange(0.0, 1e12)
        self.reward_amount.setDecimals(8)
        self.reward_amount.setMinimumWidth(140)
        reward_row.addWidget(self.reward_amount)
        reward_row.addWidget(QLabel("Note:"))
        self.reward_note = QLineEdit()
        self.reward_note.setPlaceholderText("Pool payout, date, tx id...")
        reward_row.addWidget(self.reward_note, 1)
        self.add_reward_button = HudButton("Add reward")
        self.add_reward_button.clicked.connect(self._add_reward)
        reward_row.addWidget(self.add_reward_button)
        layout.addLayout(reward_row)
        self.rewards_label = QLabel("No rewards recorded.")
        layout.addWidget(self.rewards_label)
        return group

    def _build_fee_group(self) -> QGroupBox:
        group = QGroupBox("Transactions and fee")
        layout = QVBoxLayout(group)

        self.fee_info_label = QLabel(
            "A transaction fee of 1% is added to each amount.")
        self.fee_info_label.setWordWrap(True)
        self.fee_info_label.setProperty("class", "hint")
        layout.addWidget(self.fee_info_label)

        amount_row = QHBoxLayout()
        amount_row.addWidget(QLabel("Transaction amount:"))
        self.fee_amount_spin = QDoubleSpinBox()
        self.fee_amount_spin.setRange(0.0, 1e12)
        self.fee_amount_spin.setDecimals(8)
        self.fee_amount_spin.setMinimumWidth(160)
        self.fee_amount_spin.valueChanged.connect(self._update_fee_preview)
        amount_row.addWidget(self.fee_amount_spin)
        amount_row.addWidget(QLabel("Note:"))
        self.fee_note_edit = QLineEdit()
        self.fee_note_edit.setPlaceholderText("Reason, date, tx id...")
        amount_row.addWidget(self.fee_note_edit, 1)
        self.fee_record_button = HudButton("Record transaction")
        self.fee_record_button.clicked.connect(self._record_transaction)
        amount_row.addWidget(self.fee_record_button)
        layout.addLayout(amount_row)

        # The breakdown is visible before the transaction is recorded.
        self.fee_breakdown_view = QTextEdit()
        self.fee_breakdown_view.setReadOnly(True)
        self.fee_breakdown_view.setFixedHeight(76)
        layout.addWidget(self.fee_breakdown_view)

        self.transactions_view = QTextEdit()
        self.transactions_view.setReadOnly(True)
        self.transactions_view.setProperty("class", "code")
        self.transactions_view.setFixedHeight(96)
        self.transactions_view.setPlaceholderText("No transactions recorded.")
        layout.addWidget(self.transactions_view)
        return group

    def _build_profit_group(self) -> QGroupBox:
        group = QGroupBox("Profitability estimate")
        layout = QVBoxLayout(group)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.hashrate_spin = self._number_field(
            grid, "Your hash rate (H/s):", 1e18, 0, 0)
        self.network_spin = self._number_field(
            grid, "Network hash rate (H/s):", 1e24, 1, 0)
        self.reward_spin = self._number_field(
            grid, "Block reward (coins):", 1e9, 2, 0)
        self.blocktime_spin = self._number_field(
            grid, "Block time (seconds):", 86400, 3, 0)
        self.price_spin = self._number_field(
            grid, "Coin price (USD):", 1e9, 0, 1)
        self.fee_spin = self._number_field(grid, "Pool fee (%):", 100, 1, 1)
        self.power_spin = self._number_field(
            grid, "Computer power (watts):", 10000, 2, 1)
        self.cost_spin = self._number_field(
            grid, "Power cost (USD per kWh):", 100, 3, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)

        buttons = QHBoxLayout()
        self.price_button = HudButton("Fetch price")
        self.price_button.clicked.connect(self._fetch_price)
        self.estimate_button = HudButton("Estimate")
        self.estimate_button.setProperty("accent", True)
        self.estimate_button.clicked.connect(self._estimate)
        buttons.addWidget(self.price_button)
        buttons.addWidget(self.estimate_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.profit_view = QTextEdit()
        self.profit_view.setReadOnly(True)
        self.profit_view.setFixedHeight(110)
        layout.addWidget(self.profit_view)
        layout.addStretch(1)
        return group

    @staticmethod
    def _number_field(grid: QGridLayout, label: str, maximum: float,
                      row: int, column: int) -> QDoubleSpinBox:
        field = QDoubleSpinBox()
        field.setRange(0.0, maximum)
        field.setDecimals(4)
        text = QLabel(label)
        text.setProperty("class", "field-label")
        grid.addWidget(text, row, column * 2)
        grid.addWidget(field, row, column * 2 + 1)
        return field

    # ---------------------------------------------------------------- data

    def refresh(self) -> None:
        """Reload coins, pools and wallets from the database."""
        if not self.database:
            return
        try:
            coins = self.database.get_catalogue_coins()
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not load the coin list: %s", exc)
            coins = []
        # A coin whose algorithm Nebula knows comes first, because only those
        # can build a command today.
        self._coins = sorted(
            coins,
            key=lambda coin: (not str(coin.get("algorithm") or "").strip(),
                              str(coin.get("name") or "").lower()))
        self._fill_coin_combo(force=True)
        self._load_wallets()
        self._miner_changed()
        self.refresh_fees()

    @staticmethod
    def _coin_label(coin: Dict) -> str:
        """Return the text of one coin in the Coin field."""
        label = f"{coin['name']} ({coin['ticker']})"
        algorithm = str(coin.get("algorithm") or "").strip()
        if algorithm:
            label += f" - {algorithm}"
        return label

    def _matching_coins(self) -> List[Dict]:
        """Return the coins that match the text in the Find field."""
        text = self.coin_filter.text().strip().lower()
        if not text:
            return self._coins
        return [coin for coin in self._coins
                if text in str(coin.get("name") or "").lower()
                or text in str(coin.get("ticker") or "").lower()]

    def _on_coin_filter_changed(self, _text: str) -> None:
        """Narrow the Coin field after the user stops typing for a moment."""
        self._filter_timer.start()

    def _coin_filter_return(self) -> None:
        """Enter in the Find field: show the matches now and go to the list."""
        self._filter_timer.stop()
        self._fill_coin_combo()
        self.coin_combo.setFocus()

    def _fill_coin_combo(self, force: bool = False) -> None:
        """Fill the Coin field from the coins that match the Find text.

        The field keeps its coin when the new text still shows it, so a half
        typed name does not drop the plan that is on screen.
        """
        shown = self._matching_coins()
        previous = self.coin_combo.currentData()
        self.coin_combo.blockSignals(True)
        self.coin_combo.clear()
        for coin in shown:
            self.coin_combo.addItem(self._coin_label(coin), coin["id"])
        if not shown:
            self.coin_combo.addItem("No coin matches that text", None)
        index = self.coin_combo.findData(previous)
        self.coin_combo.setCurrentIndex(index if index >= 0 else 0)
        self.coin_combo.blockSignals(False)
        self._update_coin_hint(len(shown))
        if force or self.coin_combo.currentData() != previous:
            self._coin_changed()

    def _update_coin_hint(self, shown: Optional[int] = None) -> None:
        """Say how many coins are listed, and which ones can build a command."""
        total = len(self._coins)
        if not total:
            self.coin_hint.setText(
                "The catalogue is empty. Run a scan on the Command Center, or "
                "use Add coin.")
            return
        if shown is not None and shown < total:
            self.coin_hint.setText(
                f"{shown:,} of {total:,} coins match. Add more words to "
                "narrow the list, or clear the Find field to see them all.")
            return
        known = sum(1 for coin in self._coins
                    if str(coin.get("algorithm") or "").strip())
        text = f"All {total:,} coins from Coin Explorer are in this list."
        if known:
            text += (f" Nebula can build a command for {known:,} of them, "
                     "because only those have an algorithm. Run Fetch details "
                     "in Coin Explorer to fill the algorithm of a coin.")
        else:
            text += (" No coin has an algorithm yet, so no command can be "
                     "built. Run Fetch details in Coin Explorer, or use Add "
                     "coin.")
        self.coin_hint.setText(text)

    def set_coin(self, coin: Dict) -> None:
        """Select one coin in the planner, even when the Find field hides it."""
        coin_id = coin.get("id")
        if self.coin_combo.findData(coin_id) < 0:
            self.coin_filter.clear()
            self._fill_coin_combo()
        index = self.coin_combo.findData(coin_id)
        if index < 0:
            return
        self.coin_combo.setCurrentIndex(index)

    def current_coin(self) -> Optional[Dict]:
        """Return the selected coin row."""
        coin_id = self.coin_combo.currentData()
        for coin in self._coins:
            if coin["id"] == coin_id:
                return coin
        return None

    def _coin_changed(self) -> None:
        coin = self.current_coin()
        self.pool_combo.clear()
        self.wallet_combo.clear()
        self._pool_hosts.clear()
        if not coin or not self.database:
            # A filter with no match leaves no coin, so the plan must say so
            # instead of keeping the words of the last coin.
            self._build_command()
            return
        for pool in self.database.get_pools_for_ticker(
                coin.get("ticker", ""), coin.get("name", ""), 25):
            fee = pool.get("fee")
            fee_text = f"{fee:g}%" if isinstance(fee, (int, float)) else "fee n/a"
            self.pool_combo.addItem(
                f"{pool['name']} ({fee_text})", pool["domain"])
        for wallet in self.database.get_wallets(coin["id"]):
            self.wallet_combo.addItem(
                f"{short_wallet(wallet['address'])} {wallet['label']}".strip(),
                wallet["address"])

        network = self.database.get_coin_network(
            coin.get("ticker", ""), coin.get("name", ""))
        if network and network.get("hashrate"):
            self.network_spin.setValue(
                float(network["hashrate"]) * unit_multiplier(network.get("unit", "")))
        self._build_command()

    def _load_wallets(self) -> None:
        if not self.database:
            return
        lines = []
        for wallet in self.database.get_wallets():
            total = self.database.get_reward_total(wallet["id"])
            lines.append(
                f"{wallet.get('ticker', '')}  {short_wallet(wallet['address'])}"
                f"  {wallet.get('label', '')}  total rewards {total:g}"
            )
        self.wallets_view.setPlainText(
            "\n".join(lines) if lines else "No wallets saved yet.")
        self._rewards_summary()

    def _rewards_summary(self) -> None:
        if not self.database:
            return
        rewards = self.database.get_rewards(limit=5)
        if not rewards:
            self.rewards_label.setText("No rewards recorded.")
            return
        parts = [f"{row['amount']:g} ({row['note'][:20]})" for row in rewards]
        self.rewards_label.setText("Latest rewards: " + ", ".join(parts))

    # ------------------------------------------------------- transaction fee

    def refresh_fees(self) -> None:
        """Reload the fee rule and the saved transactions."""
        if not self.database:
            return
        self._fee_settings = self.database.get_fee_settings()
        rate = format_decimal(self._fee_settings["percent"], 4)
        if self._fee_settings["enabled"]:
            self.fee_info_label.setText(
                f"A transaction fee of {rate}% is added to each amount. "
                "The fee is shown before you record the transaction.")
        else:
            self.fee_info_label.setText(
                "Transaction fees are off. An administrator can turn them "
                "on in Settings.")
        self._update_fee_preview()
        self._load_transactions()

    def _update_fee_preview(self) -> None:
        """Recalculate the breakdown when the amount changes."""
        try:
            breakdown = calculate_fee(
                self.fee_amount_spin.value(),
                self._fee_settings["percent"],
                self._fee_settings["enabled"])
        except FeeError as error:
            self.fee_breakdown_view.setPlainText(str(error))
            self.fee_record_button.setEnabled(False)
            return
        self.fee_breakdown_view.setPlainText("\n".join(breakdown.lines()))
        self.fee_record_button.setEnabled(breakdown.original > 0)

    def _load_transactions(self) -> None:
        """Show the latest transactions with their saved fee numbers."""
        if not self.database:
            return
        try:
            rows = self.database.get_transactions(limit=5)
        except Exception as error:  # noqa: BLE001 - the page must still open
            logger.error("Could not load transactions: %s", error)
            return
        if not rows:
            self.transactions_view.setPlainText("No transactions recorded.")
            return
        lines = []
        for row in rows:
            when = str(row.get("created_at", ""))[:19].replace("T", " ")
            ticker = row.get("ticker") or "-"
            fee_text = (f"{format_decimal(row['fee'])} "
                        f"({format_decimal(row['fee_percent_value'], 4)}%)")
            if not row["fee_charged"]:
                fee_text = "off"
            lines.append(
                f"{when}  {ticker}  amount {format_decimal(row['original'])}"
                f"  fee {fee_text}  total {format_decimal(row['total'])}")
        self.transactions_view.setPlainText("\n".join(lines))

    def _record_transaction(self) -> None:
        """Store the transaction. The database calculates the fee again."""
        coin = self.current_coin()
        if not coin or not self.database:
            return
        amount = self.fee_amount_spin.value()
        if amount <= 0:
            QMessageBox.warning(self, "Transaction",
                               "Enter an amount above zero.")
            return
        wallet_id = 0
        address = self.wallet_combo.currentData()
        if address:
            wallet_id = next(
                (wallet["id"] for wallet in self.database.get_wallets(coin["id"])
                 if wallet["address"] == address), 0)
        result = self.database.record_transaction(
            coin["id"], wallet_id, amount, self.fee_note_edit.text(),
            self._fee_reference)
        if not result["ok"]:
            QMessageBox.information(self, "Transaction", result["reason"])
            return
        # A new draft gets a new reference, so the fee is charged one time.
        self._fee_reference = uuid.uuid4().hex
        self.fee_note_edit.clear()
        self.fee_amount_spin.setValue(0.0)
        self._load_transactions()
        self._update_fee_preview()
        self.data_changed.emit()

    # ------------------------------------------------------------- actions

    def _miner_changed(self) -> None:
        """Restore the saved program path for the chosen miner."""
        miner = self.miner_combo.currentData()
        if self.database:
            saved = self.database.get_setting(f"miner_path_{miner}", "")
            if saved and os.path.isfile(saved):
                self.path_edit.setText(saved)
        self._build_command()

    def _browse_miner(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose the miner program", "",
            "Programs (*.exe);;All files (*)")
        if path:
            self.path_edit.setText(path)

    def _download_miner(self) -> None:
        """Download the official miner release and unpack it."""
        miner = self.miner_combo.currentData()
        info = MINER_RELEASES.get(miner)
        if info is None:
            return
        verified = bool(info.get("checksum_asset") or info.get("digest"))
        if verified:
            question = (
                f"Download {MINER_LABELS.get(miner, miner)} from its official "
                f"GitHub release?\n\n{info['website']}\n\n"
                "The SHA256 checksum is checked before the files are kept.")
        else:
            question = (
                f"Download {MINER_LABELS.get(miner, miner)} from its official "
                f"GitHub release?\n\n{info['website']}\n\n"
                "That release publishes no checksum. The file is unverified. "
                "You can compare its SHA256 with the project page.")
        answer = QMessageBox.question(
            self, "Download miner", question,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return

        installer = MinerInstaller()
        self.download_button.setEnabled(False)
        self.plan_status.setText("Downloading...")

        def task(progress, cancel):
            return asyncio.run(installer.install(
                miner, progress, cancel, accept_unverified=not verified))

        worker = TaskWorker(task, self)
        worker.progress.connect(self._download_progress)
        worker.completed.connect(self._download_done)
        worker.failed.connect(self._download_failed)
        worker.finished.connect(
            lambda: self.download_button.setEnabled(True))
        worker.finished.connect(lambda: worker.deleteLater())
        worker.start()

    def _download_progress(self, event: Dict) -> None:
        total = event.get("total") or 0
        done = event.get("done") or 0
        if total:
            self.plan_status.setText(
                f"Downloading... {100 * done // total}%")

    def _download_done(self, result: Dict) -> None:
        from ..miner_install import MinerInstaller as _Installer
        exes = result.get("exes") or []
        chosen = _Installer.best_exe(exes, result.get("miner", ""))
        if len(exes) > 1:
            names = [os.path.basename(path) for path in exes]
            name, ok = QInputDialog.getItem(
                self, "Choose the program",
                "This package holds more than one program. Pick one:",
                names, names.index(os.path.basename(chosen))
                if os.path.basename(chosen) in names else 0, False)
            if ok and name:
                chosen = exes[names.index(name)]
        self.path_edit.setText(chosen)
        state = "checksum verified" if result.get("verified") else "unverified"
        self.plan_status.setText(
            f"Installed {result.get('miner')} {result.get('version')} "
            f"({state}).")
        if self.database:
            self.database.set_setting(
                f"miner_path_{result.get('miner')}", chosen)

    def _download_failed(self, message: str) -> None:
        self.plan_status.setText(f"Download failed: {message}")

    def _pool_entry(self) -> str:
        """Return the pool host from the list, or the one the user typed.

        The box is editable, because a pool website and its mining host are
        often different names. A typed name always wins over the list.
        """
        index = self.pool_combo.currentIndex()
        data = str(self.pool_combo.currentData() or "")
        text = self.pool_combo.currentText().strip()
        if data and index >= 0 and text == self.pool_combo.itemText(index):
            return data
        return text

    def _selected_pool_domain(self) -> str:
        """Return the pool host to use. A checked host wins."""
        domain = self._pool_entry()
        port = self.port_edit.text().strip()
        return self._pool_hosts.get((domain, port), domain)

    def _pool_answers(self) -> None:
        """Check the pool link, then start the miner if it was pending."""
        domain = self._pool_entry()
        port = self.port_edit.text().strip()
        if not domain or not port.isdigit():
            self.plan_status.setText("Pick a pool and enter its port first.")
            self._start_after_check = False
            return
        self.check_button.setEnabled(False)
        self.plan_status.setText(f"Checking {domain}:{port}...")

        def task(progress, cancel):
            return {"domain": domain, "port": port,
                    "answer": resolve_pool_host(domain, port)}

        worker = TaskWorker(task, self)
        worker.completed.connect(self._pool_checked)
        worker.failed.connect(self._pool_check_failed)
        worker.finished.connect(lambda: self.check_button.setEnabled(True))
        worker.finished.connect(lambda: worker.deleteLater())
        self._check_worker = worker
        worker.start()

    def _check_pool(self) -> None:
        self._start_after_check = False
        self._pool_answers()

    def _pool_checked(self, result: Dict) -> None:
        domain = result.get("domain", "")
        port = result.get("port", "")
        answer = result.get("answer") or ""
        pending, self._start_after_check = self._start_after_check, False
        if answer:
            self._pool_hosts[(domain, port)] = answer
        self._build_command()
        if not answer:
            scheme, bare = split_pool_scheme(domain)
            text = (f"No answer from {bare}:{port}. "
                    "Check the pool page for the right host and port. "
                    "A TLS port needs stratum+ssl:// in front of the host.")
            self.plan_status.setText(text)
            if pending:
                QMessageBox.warning(self, "Pool", text)
            return
        if answer == domain:
            text = f"The pool answers at {answer}:{port}."
        else:
            text = (f"The pool answers at {answer}:{port}. "
                    f"Nebula uses that name instead of {domain}.")
        self.plan_status.setText(text)
        if pending:
            self._run_plan()

    def _pool_check_failed(self, message: str) -> None:
        self._start_after_check = False
        self.plan_status.setText(f"Pool check failed: {message}")

    def _plan(self) -> MiningPlan:
        coin = self.current_coin() or {}
        pool_host = self._selected_pool_domain()
        wallet = self.wallet_combo.currentData() or self.wallet_edit.text().strip()
        return MiningPlan(
            coin_name=coin.get("name", ""),
            ticker=coin.get("ticker", ""),
            algorithm=coin.get("algorithm", ""),
            pool_host=pool_host,
            pool_port=self.port_edit.text().strip(),
            wallet=wallet,
            worker=self.worker_edit.text().strip() or "nebula",
            threads=self.threads_spin.value(),
            miner=self.miner_combo.currentData(),
            miner_path=self.path_edit.text().strip(),
            extra_arguments=self.extra_edit.text().strip(),
            custom_arguments=list(self._custom_args),
        )

    def _build_command(self) -> None:
        plan = self._plan()
        problems = plan.problems()
        self.command_label.setText(
            "COMMAND (EDITED)" if self._custom_args else "COMMAND")
        self.command_view.setPlainText(plan.command_text())
        if problems:
            self.plan_status.setText(problems[0])
        else:
            self.plan_status.setText("The plan looks ready. Check the address.")

    def _copy_plan_text(self, field: str) -> None:
        """Copy one part of the plan, such as the wallet, to the clipboard."""
        plan = self._plan()
        texts = {
            "ticker": plan.ticker,
            "pool": self._pool_display() or plan.pool_host,
            "wallet": plan.wallet,
        }
        labels = {"ticker": "Ticker", "pool": "Pool address",
                  "wallet": "Wallet address"}
        text = texts.get(field, "")
        if not text:
            self.plan_status.setText("There is nothing to copy yet.")
            return
        QApplication.clipboard().setText(text)
        self.plan_status.setText(f"{labels.get(field, 'Text')} copied.")

    def _start_mining(self) -> None:
        plan = self._plan()
        problems = plan.problems()
        if problems:
            self.plan_status.setText(problems[0])
            QMessageBox.warning(self, "Mining plan", "\n".join(problems))
            return
        # Show the plan in short lines, so the user can check it before yes.
        miner = MINER_LABELS.get(str(plan.miner or ""),
                                 str(plan.miner or "-"))
        _scheme, bare_host = split_pool_scheme(plan.pool_host)
        box = QMessageBox(self)
        box.setWindowTitle("Start mining?")
        box.setIcon(QMessageBox.Question)
        box.setText("Start this miner on this computer?")
        box.setInformativeText(
            f"Coin: {plan.coin_name} ({plan.ticker})\n"
            f"Pool: {plan.pool_host}:{plan.pool_port}\n"
            f"Wallet: {short_wallet(plan.wallet)}\n"
            f"Miner: {miner}, {plan.threads} threads\n"
            f"Pool page: https://{bare_host}\n\n"
            "This starts a real miner and uses electricity. Check the pool "
            "page, the wallet and the miner file first.")
        box.setDetailedText(plan.command_text())
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        key = (str(self.pool_combo.currentData() or ""),
               self.port_edit.text().strip())
        if key not in self._pool_hosts:
            self._start_after_check = True
            self._pool_answers()
            return
        self._run_plan()

    def _run_plan(self) -> None:
        """Start the miner with the current plan."""
        plan = self._plan()
        try:
            self._runner.start(plan)
        except Exception as exc:  # noqa: BLE001
            self.plan_status.setText(f"Could not start: {exc}")
            return
        coin = self.current_coin() or {}
        wallet_id = 0
        if self.database:
            wallet_id = self.database.add_wallet(
                coin.get("id", 0), plan.wallet, "")
            self._session_id = self.database.add_mining_session(
                coin.get("id", 0), wallet_id, plan.pool_host, plan.miner,
                plan.threads)
        self._log_index = 0
        self.log_view.clear()
        self._log_timer.start()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.plan_status.setText("Mining started.")

    def _stop_mining(self) -> None:
        status = self._runner.stop()
        self._log_timer.stop()
        self._refresh_log()
        if self.database and self._session_id:
            self.database.finish_mining_session(self._session_id, status)
            self._session_id = 0
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.plan_status.setText(f"Miner {status}.")
        self.data_changed.emit()

    def _refresh_log(self) -> None:
        lines = self._runner.lines()
        if len(lines) <= self._log_index:
            return
        new = lines[self._log_index:]
        self._log_index = len(lines)
        self.log_view.append("\n".join(new))

    def _edit_command(self) -> None:
        """Let the user change the arguments or paste a pool command."""
        dialog = CommandDialog(self._plan().argument_text(), self)
        if dialog.exec() != QDialog.Accepted:
            return
        text = dialog.text()
        if not text:
            self._custom_args = []
            self._build_command()
            return
        try:
            args = shlex.split(text)
        except ValueError:
            QMessageBox.warning(self, "Command",
                                "There is an unmatched quote in the command.")
            return
        self._custom_args = self._strip_program(args)
        self._build_command()

    def _strip_program(self, args: List[str]) -> List[str]:
        """Drop the program name when a full command was pasted."""
        if not args:
            return args
        first = os.path.basename(args[0]).lower()
        chosen = os.path.basename(self.path_edit.text().strip()).lower()
        if first.endswith(".exe") or first == chosen or "miner" in first:
            return args[1:]
        return args

    def _reset_command(self) -> None:
        """Go back to the command that the plan makes."""
        self._custom_args = []
        self.extra_edit.blockSignals(True)
        self.extra_edit.clear()
        self.extra_edit.blockSignals(False)
        self._build_command()

    def _add_coin(self) -> None:
        """Add a coin by hand and select it in the plan."""
        if not self.database:
            return
        dialog = AddCoinDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        name, ticker, algorithm, website = dialog.values()
        if not name or not ticker:
            QMessageBox.warning(self, "Add coin",
                                "Enter a name and a ticker.")
            return
        coin_id = self.database.add_manual_coin(name, ticker, algorithm,
                                                website)
        if not coin_id:
            QMessageBox.information(
                self, "Add coin",
                "A coin with this name and ticker is already in the list.")
            return
        self.refresh()
        index = self.coin_combo.findData(coin_id)
        if index >= 0:
            self.coin_combo.setCurrentIndex(index)
        self.data_changed.emit()

    def _save_wallet(self) -> None:
        coin = self.current_coin()
        if not coin or not self.database:
            return
        address = self.wallet_edit.text().strip()
        ok, reason = validate_wallet(coin.get("ticker", ""), address)
        if not ok:
            QMessageBox.warning(self, "Wallet", reason)
            return
        self.database.add_wallet(
            coin["id"], address, self.wallet_label_edit.text().strip())
        self.wallet_edit.clear()
        self.wallet_label_edit.clear()
        self._coin_changed()
        self._load_wallets()
        self.rewards_label.setText(reason)

    def _add_reward(self) -> None:
        coin = self.current_coin()
        if not coin or not self.database:
            return
        address = self.wallet_combo.currentData()
        wallets = self.database.get_wallets(coin["id"])
        wallet_id = next(
            (wallet["id"] for wallet in wallets if wallet["address"] == address), 0)
        if not wallet_id:
            QMessageBox.warning(self, "Rewards", "Save a wallet for this coin first.")
            return
        amount = self.reward_amount.value()
        if amount <= 0:
            QMessageBox.warning(self, "Rewards", "Enter an amount above zero.")
            return
        self.database.add_reward(
            wallet_id, coin["id"], amount, self.reward_note.text())
        self.reward_amount.setValue(0.0)
        self.reward_note.clear()
        self._load_wallets()

    def _estimate(self) -> None:
        inputs = ProfitInputs(
            hashrate_hs=self.hashrate_spin.value(),
            network_hashrate_hs=self.network_spin.value(),
            block_reward=self.reward_spin.value(),
            block_time_seconds=self.blocktime_spin.value(),
            price_usd=self.price_spin.value(),
            pool_fee_percent=self.fee_spin.value(),
            power_watts=self.power_spin.value(),
            power_cost_per_kwh=self.cost_spin.value(),
        )
        result = estimate(inputs)
        if result["errors"]:
            self.profit_view.setPlainText("\n".join(result["errors"]))
            return
        lines = [
            f"Coins per day: {result['coins_per_day']:.8f}",
            f"Revenue: {result['revenue_usd_day']:.2f} USD per day",
            f"Power cost: {result['power_usd_day']:.2f} USD per day",
            f"Profit: {result['profit_usd_day']:.2f} USD per day "
            f"({result['profit_usd_month']:.2f} USD per month)",
        ]
        lines.extend(result["notes"])
        self.profit_view.setPlainText("\n".join(lines))

    def _fetch_price(self) -> None:
        coin = self.current_coin()
        if not coin or not self.database:
            return
        paprika_id = self.database.get_external_ids(coin["id"]).get("coinpaprika")
        if not paprika_id:
            self.profit_view.setPlainText("No CoinPaprika id for this coin.")
            return
        if self._price_worker is not None and self._price_worker.isRunning():
            return

        def task(progress, cancel):
            return {"price": asyncio.run(fetch_price(paprika_id))}

        self.profit_view.setPlainText("Fetching price...")
        worker = TaskWorker(task, self)
        worker.completed.connect(self._price_ready)
        worker.failed.connect(
            lambda message: self.profit_view.setPlainText(f"Failed: {message}"))
        self._price_worker = worker
        worker.start()

    def _price_ready(self, result: Dict) -> None:
        price = result.get("price")
        if price is None:
            self.profit_view.setPlainText("No price was returned.")
            return
        self.price_spin.setValue(float(price))
        self.profit_view.setPlainText(f"Price set to {price:.6f} USD.")

    def is_mining(self) -> bool:
        """Return True while the miner runs."""
        return self._runner.is_running

    def live_stats(self) -> Dict:
        """Return the live numbers the command center shows.

        The speed and the share counts are read from the miner output that
        Nebula already collects. The rest comes from the saved plan.
        """
        runner = self._runner
        stats = summarize_output(runner.lines())
        coin = self.current_coin() or {}
        stats.update({
            "running": runner.is_running,
            "uptime": runner.uptime_seconds(),
            "miner": self.miner_combo.currentData(),
            "threads": self.threads_spin.value(),
            "coin": coin,
            "wallet": self.wallet_combo.currentData() or "",
            "pool": self._pool_display(),
            "profit": self.profit_snapshot(),
        })
        return stats

    def _pool_display(self) -> str:
        """Return the pool and port of the plan, or an empty string."""
        host = self._selected_pool_domain()
        port = self.port_edit.text().strip()
        if not host:
            return ""
        return f"{host}:{port}" if port else host

    def profit_snapshot(self) -> Dict:
        """Estimate profit from the console inputs and the live hash rate."""
        live = float(summarize_output(self._runner.lines()).get("hashrate")
                     or 0.0)
        hashrate = (live if live > 0 and self._runner.is_running
                    else self.hashrate_spin.value())
        inputs = ProfitInputs(
            hashrate_hs=hashrate,
            network_hashrate_hs=self.network_spin.value(),
            block_reward=self.reward_spin.value(),
            block_time_seconds=self.blocktime_spin.value(),
            price_usd=self.price_spin.value(),
            pool_fee_percent=self.fee_spin.value(),
            power_watts=self.power_spin.value(),
            power_cost_per_kwh=self.cost_spin.value(),
        )
        try:
            return estimate(inputs)
        except Exception as error:  # noqa: BLE001 - the dashboard must work
            logger.error("Could not estimate profit: %s", error)
            return {}

    def stop_mining(self) -> None:
        """Stop the miner without asking. Used when the window closes."""
        if self._runner.is_running:
            self._stop_mining()
