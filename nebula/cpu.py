"""Phase 4: check whether this computer can mine a coin with its CPU.

The result is a fit check, not a hash rate test. It compares the detected
processor, memory and thread count with the memory the algorithm needs.
No miner is downloaded and nothing is mined.
"""

from __future__ import annotations

import ctypes
import json
import logging
import platform
import subprocess
import threading
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional

from .classification import normalize_algorithm
from .config import CPU_FRIENDLY_ALGORITHMS, POW_ALGORITHMS
from .database import NebulaDatabase

logger = logging.getLogger(__name__)

# Memory one thread needs, in MiB. Values are the usual published figures.
ALGORITHM_MEMORY_MIB = {
    "randomx": 256,
    "verushash": 2,
    "ghostrider": 2048,
    "yescrypt": 2,
    "cryptonight": 2,
    "cryptonight-light": 2,
    "cryptonight-heavy": 4,
    "cryptonight-r": 2,
    "argon2": 64,
    "balloon": 32,
}

VERDICT_LABELS = {
    "compatible": "Compatible",
    "limited": "Limited",
    "not_compatible": "Not compatible",
    "not_cpu_friendly": "Not CPU-mined",
    "unknown_algorithm": "Unknown algorithm",
    "unknown": "Unknown",
}

ProgressCallback = Callable[[Dict[str, Any]], None]


@dataclass
class CpuProfile:
    """The parts of this computer that matter for CPU mining."""

    name: str = ""
    physical_cores: int = 0
    logical_cores: int = 0
    memory_gb: float = 0.0
    architecture: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _windows_cpu_details() -> Dict[str, Any]:
    """Read the processor name, cores and cache on Windows."""
    script = ("Get-CimInstance Win32_Processor | Select-Object -First 1 "
              "Name,NumberOfCores,NumberOfLogicalProcessors,L3CacheSize | "
              "ConvertTo-Json -Compress")
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", script],
            capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return json.loads(result.stdout or "{}")
    except Exception as exc:  # noqa: BLE001 - fall back to os.cpu_count
        logger.debug("Could not read processor details: %s", exc)
        return {}


def _memory_gb() -> float:
    """Return installed physical memory in GiB."""
    try:
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return round(status.ullTotalPhys / (1024 ** 3), 1)
    except Exception:  # noqa: BLE001 - not on Windows or blocked
        return 0.0


@lru_cache(maxsize=1)
def detect_cpu() -> CpuProfile:
    """Return the processor profile of this computer. Cached per session."""
    details: Dict[str, Any] = {}
    if platform.system() == "Windows":
        details = _windows_cpu_details()
    logical = int(details.get("NumberOfLogicalProcessors") or 0)
    if logical <= 0:
        logical = 1
    physical = int(details.get("NumberOfCores") or 0) or logical
    return CpuProfile(
        name=str(details.get("Name") or platform.processor() or "Unknown CPU").strip(),
        physical_cores=physical,
        logical_cores=logical,
        memory_gb=_memory_gb(),
        architecture=platform.machine() or "",
    )


def assess_coin(profile: CpuProfile, coin: Dict[str, Any]) -> Dict[str, Any]:
    """Judge whether one coin fits this CPU. Return verdict, score, reasons."""
    algorithm = normalize_algorithm(coin.get("algorithm"))
    if not algorithm:
        return {
            "verdict": "unknown",
            "score": 0,
            "reasons": "No algorithm is known. Fetch coin details first.",
        }

    if algorithm not in CPU_FRIENDLY_ALGORITHMS:
        if algorithm in POW_ALGORITHMS:
            return {
                "verdict": "not_cpu_friendly",
                "score": 0,
                "reasons": (f"{coin.get('algorithm')} is proof-of-work, but it is "
                            "normally mined with a GPU or an ASIC, not a CPU."),
            }
        return {
            "verdict": "unknown_algorithm",
            "score": 0,
            "reasons": (f"{coin.get('algorithm')} is not in the known CPU-friendly "
                        "set, so this computer cannot be matched to it."),
        }

    need_mib = ALGORITHM_MEMORY_MIB.get(algorithm, 32)
    threads = max(1, profile.logical_cores)
    memory_mib = profile.memory_gb * 1024
    reasons: List[str] = []

    if threads >= 2:
        reasons.append(f"{threads} threads are available.")
    else:
        reasons.append("Only one thread is available. Mining needs more.")

    if memory_mib >= need_mib * 2:
        reasons.append(
            f"{profile.memory_gb:.1f} GB memory covers the {need_mib} MiB "
            "per thread this algorithm needs.")
    else:
        reasons.append(
            f"This algorithm needs about {need_mib} MiB per thread and the "
            f"computer has {profile.memory_gb:.1f} GB.")

    if threads < 2:
        verdict = "not_compatible"
    elif memory_mib < need_mib * 2:
        verdict = "limited"
    else:
        verdict = "compatible"

    score = 50
    if threads >= 4:
        score += 20
    if threads >= 8:
        score += 10
    if memory_mib >= need_mib * 4:
        score += 20
    if verdict == "limited":
        score -= 20
    if verdict == "not_compatible":
        score = 0

    return {
        "verdict": verdict,
        "score": max(0, min(100, score)),
        "reasons": " ".join(reasons),
    }


class CpuEngine:
    """Assess coins against this computer and store the results."""

    def __init__(self, database: NebulaDatabase,
                 profile: Optional[CpuProfile] = None) -> None:
        self.database = database
        self.profile = profile or detect_cpu()

    def assess_one(self, coin_id: int) -> Dict[str, Any]:
        """Assess one coin and store the result."""
        coin = self.database.get_coin(coin_id)
        if not coin:
            raise ValueError("Coin not found")
        result = assess_coin(self.profile, coin)
        self.database.save_cpu_assessment(
            coin_id, result["verdict"], result["score"],
            result["reasons"], json.dumps(self.profile.to_dict()))
        return result

    def assess_all(self, limit: int = 500,
                   progress: Optional[ProgressCallback] = None,
                   cancel_event: Optional[threading.Event] = None) -> Dict[str, Any]:
        """Assess coins that have no stored result yet."""
        summary: Dict[str, Any] = {
            "coins_considered": 0, "assessed": 0, "compatible": 0,
            "limited": 0, "not_compatible": 0, "not_cpu_friendly": 0,
            "unknown": 0, "cancelled": False,
        }
        coins = self.database.coins_to_assess(limit)
        summary["coins_considered"] = len(coins)
        profile_json = json.dumps(self.profile.to_dict())

        for index, coin in enumerate(coins):
            if cancel_event is not None and cancel_event.is_set():
                summary["cancelled"] = True
                break
            result = assess_coin(self.profile, coin)
            self.database.save_cpu_assessment(
                coin["id"], result["verdict"], result["score"],
                result["reasons"], profile_json)
            summary["assessed"] += 1
            key = result["verdict"]
            if key in ("compatible", "limited", "not_compatible",
                       "not_cpu_friendly"):
                summary[key] += 1
            else:
                summary["unknown"] += 1
            if progress is not None and index % 250 == 0:
                progress({"phase": "coin", "source": "cpu",
                          "coin": coin.get("name", ""), "done": index,
                          "total": len(coins), "summary": summary})

        if progress is not None:
            progress({"phase": "complete", "done": len(coins),
                      "total": len(coins), "summary": summary})
        return summary
