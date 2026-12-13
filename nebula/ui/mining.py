"""Mining tab: plan and run a miner, track wallets, estimate profit.

The app never downloads miner software. The user installs a miner and picks
its file. Running it needs an explicit confirmation each time.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QScrollArea, QSpinBox, QTextEdit, QVBoxLayout,
                               QWidget)

from ..background import TaskWorker
from ..database import NebulaDatabase
from ..miner_install import MINER_RELEASES, MinerInstaller
from ..mining import (MINER_LABELS, MiningPlan, MiningRunner, resolve_pool_host,
                      short_wallet, validate_wallet)
from ..profitability import ProfitInputs, estimate, fetch_price, unit_multiplier
from .theme import HudButton

logger = logging.getLogger(__name__)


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
        self._init_ui()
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
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        note = QLabel(
            "Use Download to get the official miner release, or install one "
            "yourself and choose the file. Nebula runs it only after you "
            "confirm. Only public wallet addresses are stored. Never paste a "
            "seed phrase.")
        note.setWordWrap(True)
        layout.addWidget(note)

        layout.addWidget(self._build_plan_group())
        layout.addWidget(self._build_wallet_group())
        layout.addWidget(self._build_profit_group())
        layout.addStretch(1)

    def _build_plan_group(self) -> QGroupBox:
        group = QGroupBox("Mining plan")
        layout = QVBoxLayout(group)

        form = QFormLayout()
        self.coin_combo = QComboBox()
        self.coin_combo.currentIndexChanged.connect(self._coin_changed)
        form.addRow("Coin:", self.coin_combo)

        self.pool_combo = QComboBox()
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

        buttons = QHBoxLayout()
        self.build_button = HudButton("Show command")
        self.build_button.clicked.connect(self._build_command)
        self.check_button = HudButton("Check pool")
        self.check_button.clicked.connect(self._check_pool)
        self.start_button = HudButton("Start mining")
        self.start_button.setProperty("accent", True)
        self.start_button.clicked.connect(self._start_mining)
        self.stop_button = HudButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self._stop_mining)
        buttons.addWidget(self.build_button)
        buttons.addWidget(self.check_button)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        self.plan_status = QLabel("")
        buttons.addWidget(self.plan_status)
        layout.addLayout(buttons)

        self.command_view = QTextEdit()
        self.command_view.setReadOnly(True)
        self.command_view.setFixedHeight(60)
        layout.addWidget(self.command_view)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(130)
        self.log_view.setPlaceholderText("Miner output appears here.")
        layout.addWidget(self.log_view)
        return group

    def _build_wallet_group(self) -> QGroupBox:
        group = QGroupBox("Wallets and rewards")
        layout = QVBoxLayout(group)
        self.wallets_view = QTextEdit()
        self.wallets_view.setReadOnly(True)
        self.wallets_view.setFixedHeight(100)
        layout.addWidget(self.wallets_view)

        reward_row = QHBoxLayout()
        reward_row.addWidget(QLabel("Reward amount:"))
        self.reward_amount = QDoubleSpinBox()
        self.reward_amount.setRange(0.0, 1e12)
        self.reward_amount.setDecimals(8)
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

    def _build_profit_group(self) -> QGroupBox:
        group = QGroupBox("Profitability estimate")
        layout = QVBoxLayout(group)
        form = QFormLayout()

        self.hashrate_spin = self._number_field(
            form, "Your hash rate (H/s):", 1e18)
        self.network_spin = self._number_field(
            form, "Network hash rate (H/s):", 1e24)
        self.reward_spin = self._number_field(
            form, "Block reward (coins):", 1e9)
        self.blocktime_spin = self._number_field(
            form, "Block time (seconds):", 86400)
        self.price_spin = self._number_field(form, "Coin price (USD):", 1e9)
        self.fee_spin = self._number_field(form, "Pool fee (%):", 100)
        self.power_spin = self._number_field(
            form, "Computer power (watts):", 10000)
        self.cost_spin = self._number_field(
            form, "Power cost (USD per kWh):", 100)
        layout.addLayout(form)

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
        self.profit_view.setFixedHeight(120)
        layout.addWidget(self.profit_view)
        return group

    @staticmethod
    def _number_field(form: QFormLayout, label: str,
                      maximum: float) -> QDoubleSpinBox:
        field = QDoubleSpinBox()
        field.setRange(0.0, maximum)
        field.setDecimals(4)
        form.addRow(label, field)
        return field

    # ---------------------------------------------------------------- data

    def refresh(self) -> None:
        """Reload coins, pools and wallets from the database."""
        if not self.database:
            return
        try:
            self._coins = self.database.get_mineable_coins(200)
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not load mineable coins: %s", exc)
            self._coins = []
        self.coin_combo.blockSignals(True)
        self.coin_combo.clear()
        for coin in self._coins:
            self.coin_combo.addItem(
                f"{coin['name']} ({coin['ticker']}) - {coin['algorithm']}",
                coin["id"])
        self.coin_combo.blockSignals(False)
        self._coin_changed()
        self._load_wallets()
        self._miner_changed()

    def set_coin(self, coin: Dict) -> None:
        """Select one coin in the planner when it is mineable."""
        index = self.coin_combo.findData(coin.get("id"))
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
        verified = bool(info.get("checksum_asset"))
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

    def _selected_pool_domain(self) -> str:
        """Return the pool host to use. A checked host wins."""
        domain = str(self.pool_combo.currentData() or "")
        port = self.port_edit.text().strip()
        return self._pool_hosts.get((domain, port), domain)

    def _pool_answers(self) -> None:
        """Check the pool link, then start the miner if it was pending."""
        domain = str(self.pool_combo.currentData() or "")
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
            text = (f"No answer from {domain}:{port} or pool.{domain}:{port}. "
                    "Check the pool page for the right host and port.")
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
        )

    def _build_command(self) -> None:
        plan = self._plan()
        problems = plan.problems()
        self.command_view.setPlainText(plan.command_text())
        if problems:
            self.plan_status.setText(problems[0])
        else:
            self.plan_status.setText("The plan looks ready. Check the address.")

    def _start_mining(self) -> None:
        plan = self._plan()
        problems = plan.problems()
        if problems:
            self.plan_status.setText(problems[0])
            QMessageBox.warning(self, "Mining plan", "\n".join(problems))
            return
        answer = QMessageBox.question(
            self, "Start mining?",
            "This starts a real miner on this computer and uses electricity.\n\n"
            f"{plan.command_text()}\n\n"
            "Check the pool, the wallet and the miner file first.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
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

    def stop_mining(self) -> None:
        """Stop the miner without asking. Used when the window closes."""
        if self._runner.is_running:
            self._stop_mining()
