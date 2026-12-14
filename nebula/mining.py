"""Phase 6: build and run a mining plan with a miner the user installed.

Nebula never downloads a miner. The user installs one from its official
release page and gives Nebula the path. Nebula builds the command, shows it,
and runs it only after the user confirms.

Nebula stores public wallet addresses only. It never asks for or stores a
seed phrase or a private key.
"""

from __future__ import annotations

import logging
import os
import shlex
import socket
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# Program name -> algorithms it supports and the flag spelling for each.
MINER_ALGORITHMS = {
    "xmrig": {
        "randomx": "rx/0",
        "cryptonight": "cn/0",
        "cryptonight-light": "cn-lite/0",
        "cryptonight-heavy": "cn-heavy/0",
        "cryptonight-r": "cn/r",
    },
    # cpuminer-opt v26.1 has no RandomX or Ghostrider support. Those coins
    # need XMRig, and the plan reports that instead of a broken command.
    "cpuminer-opt": {
        "sha256": "sha256d",
        "scrypt": "scrypt",
        "scryptn2": "scryptn2",
        "yescrypt": "yescrypt",
        "yescryptr16": "yescryptr16",
        "yescryptr32": "yescryptr32",
        "yespower": "yespower",
        "yespowerr16": "yespowerr16",
        "neoscrypt": "neoscrypt",
        "lyra2z": "lyra2z",
        "minotaurx": "minotaurx",
        "x21s": "x21s",
        "allium": "allium",
        "x11": "x11",
        "x16r": "x16r",
        "blake2s": "blake2s",
        "phi1612": "phi1612",
        "quark": "quark",
    },
    # SRBMiner-Multi mines GhostRider on the CPU. Babacoin (BBC) and
    # Raptoreum (RTM) use this algorithm.
    "srbminer": {
        "ghostrider": "ghostrider",
        "randomx": "randomx",
    },
}

MINER_LABELS = {
    "xmrig": "XMRig",
    "cpuminer-opt": "cpuminer-opt",
    "srbminer": "SRBMiner-Multi",
}


POOL_HOST_PREFIX = "pool."

# Scheme that a user can put in front of a pool host. A TLS port, such as
# 17082 on rplant, needs an ssl scheme, or the miner speaks plain TCP to it.
POOL_SCHEMES = (
    "stratum+tcp://",
    "stratum+ssl://",
    "stratum+tcps://",
    "stratum://",
    "ssl://",
    "tls://",
    "tcp://",
)


def split_pool_scheme(host: str) -> tuple[str, str]:
    """Split a pool address into its scheme and its bare host name."""
    text = (host or "").strip()
    lowered = text.lower()
    for scheme in POOL_SCHEMES:
        if lowered.startswith(scheme):
            return scheme, text[len(scheme):].strip()
    return "", text


def pool_host_candidates(host: str) -> List[str]:
    """Return the host names to try for a pool website domain.

    The pool directory lists websites, such as xmr.pw, and not always the
    Stratum host, such as pool.xmr.pw. Try the given name first, then the
    pool.* form.
    """
    text = (host or "").strip()
    if not text:
        return []
    names = [text]
    if not text.lower().startswith(POOL_HOST_PREFIX):
        names.append(POOL_HOST_PREFIX + text)
    return names


def pool_answers(host: str, port: str, timeout: float = 4.0) -> bool:
    """Return True when a TCP connection to the pool host works."""
    try:
        number = int(str(port).strip())
    except (TypeError, ValueError):
        return False
    try:
        with socket.create_connection((host, number), timeout=timeout):
            return True
    except OSError:
        return False


def resolve_pool_host(host: str, port: str, timeout: float = 4.0) -> str:
    """Return the first pool host name that accepts a connection.

    Return an empty string when no name answers. A website domain on a
    Stratum port often gives no answer, because the pool uses a different
    host name for mining. A scheme in front of the host is kept in the
    result, so a TLS pool address stays a TLS pool address.
    """
    scheme, bare = split_pool_scheme(host)
    for name in pool_host_candidates(bare):
        if pool_answers(name, port, timeout):
            return scheme + name
    return ""


def algorithm_key(algorithm: Optional[str]) -> str:
    """Return the canonical algorithm key used by this module."""
    from .classification import normalize_algorithm
    return normalize_algorithm(algorithm)


def supported_algorithms(miner: str) -> List[str]:
    """Return the algorithms one miner program supports."""
    return sorted(MINER_ALGORITHMS.get(miner, {}).keys())


def validate_wallet(ticker: str, address: str) -> tuple[bool, str]:
    """Make a basic check of a public wallet address.

    This is a format check, not a proof that the address exists. A wrong
    address can send rewards to someone else, so the user must check it.
    """
    text = (address or "").strip()
    if not text:
        return False, "Enter a wallet address."
    if any(char.isspace() for char in text):
        return False, "The address must not contain spaces."
    if not 20 <= len(text) <= 120:
        return False, "The address length looks wrong."
    if (ticker or "").strip().upper() == "XMR":
        alphabet = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")
        if len(text) not in (95, 106):
            return False, "A Monero address has 95 or 106 characters."
        if any(char not in alphabet for char in text):
            return False, "This is not a valid Monero address."
        return True, "Looks like a Monero address."
    if not all(char.isalnum() for char in text):
        return False, "Use letters and digits only."
    return True, "Address format looks usable."


@dataclass
class MiningPlan:
    """Everything needed to run one miner session."""

    coin_name: str = ""
    ticker: str = ""
    algorithm: str = ""
    pool_host: str = ""
    pool_port: str = ""
    wallet: str = ""
    worker: str = "nebula"
    threads: int = 1
    miner: str = "xmrig"
    miner_path: str = ""
    # Text the user adds to the generated command, such as "--tls".
    extra_arguments: str = ""
    # Full argument list the user pasted or edited. Empty means "use the plan".
    custom_arguments: List[str] = field(default_factory=list)

    def algorithm_flag(self) -> str:
        """Return the algorithm spelling for the chosen miner."""
        key = algorithm_key(self.algorithm)
        return MINER_ALGORITHMS.get(self.miner, {}).get(key, "")

    def wallet_problem(self) -> str:
        """Return a problem with the wallet, or an empty string."""
        ok, reason = validate_wallet(self.ticker, self.wallet)
        return "" if ok else reason

    def problems(self) -> List[str]:
        """Return everything that blocks this plan."""
        problems: List[str] = []
        if not self.coin_name or not self.ticker:
            problems.append("Select a coin first.")
        if not self.algorithm:
            problems.append("The coin has no algorithm. Fetch details first.")
        elif not self.algorithm_flag() and not self.custom_arguments:
            # An edited command can use a program that this list does not know.
            problems.append(
                f"{MINER_LABELS.get(self.miner, self.miner)} does not support "
                f"{self.algorithm}.")
        if not self.pool_host:
            problems.append("Enter the pool host, for example pool.example.")
        elif " " in self.pool_host or "://" in split_pool_scheme(self.pool_host)[1]:
            problems.append(
                "Enter one pool host without spaces, for example "
                "na.rplant.xyz. Put stratum+ssl:// in front only for a TLS port.")
        if not self.pool_port.isdigit():
            problems.append("Enter the pool port as a number.")
        wallet_problem = self.wallet_problem()
        if wallet_problem:
            problems.append(wallet_problem)
        if not 1 <= int(self.threads) <= 256:
            problems.append("Threads must be between 1 and 256.")
        if not self.miner_path:
            problems.append("Choose the miner program you installed.")
        elif not os.path.isfile(self.miner_path):
            problems.append("The miner file was not found at that path.")
        try:
            self.arguments()
        except ValueError:
            problems.append("The extra arguments have an unmatched quote.")
        return problems

    def pool_scheme(self) -> str:
        """Return the scheme the user typed, or an empty string."""
        return split_pool_scheme(self.pool_host)[0]

    def pool_name(self) -> str:
        """Return the pool host name without its scheme."""
        return split_pool_scheme(self.pool_host)[1]

    def pool_url(self) -> str:
        """Return the stratum pool address, with the user's scheme."""
        return f"{self.pool_scheme()}{self.pool_name()}:{self.pool_port}"

    def arguments(self) -> List[str]:
        """Return the arguments. The user's edits win over the plan."""
        if self.custom_arguments:
            args = list(self.custom_arguments)
        else:
            args = self._default_arguments()
        if self.extra_arguments.strip():
            args.extend(shlex.split(self.extra_arguments))
        return args

    def argument_text(self) -> str:
        """Return the arguments as one line, with the full wallet."""
        parts = [self._quote(part) for part in self.arguments()]
        return " ".join(part for part in parts if part)

    @staticmethod
    def _quote(part: str) -> str:
        """Quote one argument when it holds a space or a quote."""
        if not part:
            return ""
        if any(char in part for char in ' "'):
            return '"' + part.replace('"', '\\"') + '"'
        return part

    def command(self) -> List[str]:
        """Return the command as an argument list. No shell is used."""
        return [self.miner_path] + self.arguments()

    def _default_arguments(self) -> List[str]:
        """Return the arguments that the plan itself makes."""
        if self.miner == "xmrig":
            return [
                "-o", self.pool_url(),
                "-u", self.wallet,
                "-p", self.worker or "nebula",
                "-a", self.algorithm_flag(),
                "-t", str(int(self.threads)),
                "--no-color",
            ]
        if self.miner == "srbminer":
            return [
                "--algorithm", self.algorithm_flag(),
                "--pool", self.pool_url(),
                "--wallet", self.wallet,
                "--password", self.worker or "nebula",
                "--cpu-threads", str(int(self.threads)),
            ]
        return [
            "-a", self.algorithm_flag(),
            "-o", self.pool_url() if self.pool_scheme()
            else f"stratum+tcp://{self.pool_url()}",
            "-u", self.wallet,
            "-p", self.worker or "nebula",
            "-t", str(int(self.threads)),
        ]

    def command_text(self) -> str:
        """Return the command for people to read. The wallet is shortened."""
        parts = []
        for part in self.command():
            text = part
            if self.wallet:
                text = text.replace(self.wallet, short_wallet(self.wallet))
            text = self._quote(text)
            if text:
                parts.append(text)
        return " ".join(parts)


def short_wallet(wallet: str) -> str:
    """Hide the middle of a wallet address for display."""
    text = wallet or ""
    if len(text) <= 16:
        return text
    return f"{text[:8]}...{text[-6:]}"


class MiningRunner:
    """Run one miner with the plan. No download, no background service."""

    def __init__(self) -> None:
        self._process: Optional[subprocess.Popen] = None
        self._reader: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lines: List[str] = []
        self._lock = threading.Lock()
        # Monotonic start time of the current run, for the uptime display.
        self._started_at: Optional[float] = None

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def lines(self) -> List[str]:
        """Return the output lines collected so far."""
        with self._lock:
            return list(self._lines)

    def uptime_seconds(self) -> float:
        """Return how long the current miner has run, in seconds."""
        if self._started_at is None or not self.is_running:
            return 0.0
        return max(0.0, time.monotonic() - self._started_at)

    def start(self, plan: MiningPlan) -> None:
        """Start the miner. Raises ValueError when the plan has a problem."""
        if self.is_running:
            raise ValueError("A miner is already running.")
        problems = plan.problems()
        if problems:
            raise ValueError(problems[0])
        self._lines = []
        self._stop.clear()
        self._started_at = time.monotonic()
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._process = subprocess.Popen(
            plan.command(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
            cwd=os.path.dirname(os.path.abspath(plan.miner_path)) or None,
        )
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()
        logger.info("Miner started: %s", plan.command_text())

    def _read_output(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        for line in process.stdout:
            if self._stop.is_set():
                break
            with self._lock:
                self._lines.append(line.rstrip())
                if len(self._lines) > 500:
                    del self._lines[:-400]

    def stop(self, timeout: float = 5.0) -> str:
        """Stop the miner. Return a short status word."""
        self._stop.set()
        process, self._process = self._process, None
        self._started_at = None
        if process is None:
            return "stopped"
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=timeout)
                status = "stopped"
            except subprocess.TimeoutExpired:
                process.kill()
                status = "killed"
        else:
            status = "exited"
        return status
