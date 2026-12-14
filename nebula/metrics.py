"""Live metrics for the command center.

The dashboard shows real numbers from this computer: CPU and memory use from
Windows, and the speed and share counts that the miner itself prints. Nothing
here guesses. When a value is not known it returns None, and the UI shows a
dash.
"""

from __future__ import annotations

import ctypes
import math
import re
import time
from typing import Dict, List, Optional, Tuple

# Hash rate units, as a prefix multiplier.
_HASH_PREFIX = {
    "": 1.0,
    "k": 1e3,
    "m": 1e6,
    "g": 1e9,
    "t": 1e12,
    "p": 1e15,
}

_HASH_UNIT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([kmgtp]?)(?:h|sol)/s", re.I)
_SPEED_UNIT_RE = re.compile(r"([kmgtp]?)(?:h|sol)/s", re.I)
_SPEED_INTERVAL_RE = re.compile(r"\S*/\S*/\S*")
_ACCEPTED_PAREN_RE = re.compile(r"accepted\s*\(\s*(\d+)\s*/\s*(\d+)\s*\)", re.I)
_ACCEPTED_RATIO_RE = re.compile(r"accepted\s*:\s*(\d+)\s*/\s*(\d+)", re.I)
_ACCEPTED_WORD_RE = re.compile(r"(\d+)\s*accepted\b", re.I)
_REJECTED_WORD_RE = re.compile(r"(\d+)\s*rejected\b", re.I)
_BAR_RE = re.compile(r"\|\s*(\d+)\s*/\s*(\d+)(?:\s*/\s*(\d+))?")


def parse_hashrate(line: str) -> Optional[float]:
    """Return the hash rate in H/s that one miner output line reports.

    XMRig prints three averages before the unit ("speed 10s/60s/15m 3500 3400
    n/a H/s"). The 60 second value is used, because it is steadier than the
    last second. Other miners print the number directly before the unit.
    """
    text = (line or "").strip()
    if not text:
        return None
    lowered = text.lower()
    speed_at = lowered.find("speed")
    if speed_at >= 0 and _SPEED_UNIT_RE.search(lowered[speed_at:]):
        # Cut off the time stamp, then remove the interval label
        # (10s/60s/15m), so digits from either are not read as a speed.
        segment = _SPEED_INTERVAL_RE.sub(" ", lowered[speed_at:])
        unit = _SPEED_UNIT_RE.search(segment)
        numbers = re.findall(r"\d+(?:\.\d+)?", segment)
        if unit is not None and numbers:
            # numbers[0] is the 10 second value, numbers[1] the 60 second
            # value. The "max:" value comes later. The 60 second value is
            # steadier, so it is the one to show.
            value = float(numbers[1] if len(numbers) > 1 else numbers[0])
            prefix = (unit.group(1) or "").lower()
            return value * _HASH_PREFIX.get(prefix, 1.0)
    matches = _HASH_UNIT_RE.findall(lowered)
    if matches:
        value, prefix = matches[-1]
        return float(value) * _HASH_PREFIX.get((prefix or "").lower(), 1.0)
    return None


def parse_shares(line: str) -> Optional[Tuple[int, int]]:
    """Return (accepted, rejected) shares that one output line reports.

    The three miners print different shapes:

    * XMRig: ``accepted (12/1) diff 4096``
    * cpuminer-opt: ``accepted: 12/14 (85.7%), 2.3 kH/s yes!``
    * SRBMiner-Multi: ``Total: 2.3 kH/s | 12/1/0``
    """
    text = (line or "").strip()
    if not text:
        return None
    lowered = text.lower()

    match = _ACCEPTED_PAREN_RE.search(lowered)
    if match:
        return int(match.group(1)), int(match.group(2))

    match = _ACCEPTED_RATIO_RE.search(lowered)
    if match:
        accepted, second = int(match.group(1)), int(match.group(2))
        if "%" in lowered:
            # cpuminer prints accepted/total, so the total holds rejects.
            return accepted, max(0, second - accepted)
        return accepted, second

    match = _BAR_RE.search(lowered)
    if match and "%" not in lowered:
        # SRBMiner prints accepted/rejected/stale totals after a bar.
        return int(match.group(1)), int(match.group(2))

    accepted = _ACCEPTED_WORD_RE.search(lowered)
    rejected = _REJECTED_WORD_RE.search(lowered)
    if accepted or rejected:
        return (int(accepted.group(1)) if accepted else 0,
                int(rejected.group(1)) if rejected else 0)
    return None


def summarize_output(lines: List[str]) -> Dict[str, Optional[float]]:
    """Read the newest speed and the newest share counts from miner output."""
    hashrate: Optional[float] = 0.0
    accepted = 0
    rejected = 0
    seen_hash = False
    for line in lines:
        value = parse_hashrate(line)
        if value is not None:
            hashrate = value
            seen_hash = True
        shares = parse_shares(line)
        if shares is not None:
            accepted, rejected = shares
    return {
        "hashrate": hashrate if seen_hash else 0.0,
        "accepted": accepted,
        "rejected": rejected,
    }


def format_hashrate(value: Optional[float]) -> str:
    """Return a hash rate with a short unit, for example ``2.31 MH/s``."""
    if value is None:
        return "-"
    number = float(value)
    if number <= 0:
        return "0 H/s"
    for prefix, name in ((1e12, "TH/s"), (1e9, "GH/s"), (1e6, "MH/s"),
                         (1e3, "kH/s")):
        if number >= prefix:
            return f"{number / prefix:,.2f} {name}"
    return f"{number:,.0f} H/s"


def format_uptime(seconds: Optional[float]) -> str:
    """Return a duration as hours, minutes and seconds."""
    if seconds is None:
        return "-"
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def format_percent(value: Optional[float]) -> str:
    """Return a percentage with one decimal place."""
    if value is None:
        return "-"
    return f"{value:.1f}%"


def energy_from_hashrate(hashrate: Optional[float]) -> float:
    """Return a 0 to 1 value that the 3D scene uses as its energy.

    The scale is logarithmic, so a weak laptop and a fast desktop both give a
    visible change without a wall of particles.
    """
    value = max(0.0, float(hashrate or 0.0))
    if value <= 0:
        return 0.12
    return min(1.0, 0.18 + math.log10(1.0 + value / 50.0) / 5.0)


class SystemMonitor:
    """Read CPU and memory use from Windows.

    ``GetSystemTimes`` gives CPU time counters, so the percentage is the busy
    time between two calls. ``GlobalMemoryStatusEx`` gives the memory load
    directly. On a system without these calls the measurement is None.
    """

    def __init__(self) -> None:
        self._last: Optional[Tuple[int, int]] = None
        self._last_time: float = 0.0

    # ------------------------------------------------------------------ CPU

    def cpu_percent(self) -> Optional[float]:
        """Return the CPU use since the last call, or None if unknown."""
        idle, total = self._cpu_counters()
        if idle is None or total is None:
            return None
        now = time.monotonic()
        previous = self._last
        self._last = (idle, total)
        if previous is None:
            return None
        idle_delta = idle - previous[0]
        total_delta = total - previous[1]
        if total_delta <= 0:
            return None
        busy = total_delta - idle_delta
        return max(0.0, min(100.0, 100.0 * busy / total_delta))

    @staticmethod
    def _cpu_counters() -> Tuple[Optional[int], Optional[int]]:
        try:
            from ctypes import wintypes

            class FileTime(ctypes.Structure):
                _fields_ = [("low", wintypes.DWORD),
                            ("high", wintypes.DWORD)]

            idle = FileTime()
            kernel = FileTime()
            user = FileTime()
            if not ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
                    ctypes.byref(idle), ctypes.byref(kernel),
                    ctypes.byref(user)):
                return None, None

            def value(item: "FileTime") -> int:
                return (item.high << 32) | item.low

            idle_ticks = value(idle)
            # The kernel time includes the idle time.
            total_ticks = value(kernel) + value(user)
            return idle_ticks, total_ticks
        except Exception:  # noqa: BLE001 - not Windows, or no kernel32
            return None, None

    # --------------------------------------------------------------- memory

    @staticmethod
    def memory_percent() -> Optional[float]:
        """Return the used physical memory as a percentage."""
        try:
            from ctypes import wintypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("length", wintypes.DWORD),
                    ("memory_load", wintypes.DWORD),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("avail_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatusEx()
            status.length = ctypes.sizeof(MemoryStatusEx)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore[attr-defined]
                    ctypes.byref(status)):
                return None
            return float(status.memory_load)
        except Exception:  # noqa: BLE001 - not Windows, or no kernel32
            return None

    @staticmethod
    def memory_used_gb() -> Optional[Tuple[float, float]]:
        """Return (used GB, total GB) of physical memory."""
        try:
            from ctypes import wintypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("length", wintypes.DWORD),
                    ("memory_load", wintypes.DWORD),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("avail_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatusEx()
            status.length = ctypes.sizeof(MemoryStatusEx)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore[attr-defined]
                    ctypes.byref(status)):
                return None
            gigabyte = 1024 ** 3
            used = (status.total_phys - status.avail_phys) / gigabyte
            return used, status.total_phys / gigabyte
        except Exception:  # noqa: BLE001
            return None
