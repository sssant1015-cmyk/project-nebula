"""Download a miner from its official GitHub release.

Only the official repository named in ``MINER_RELEASES`` is used. When the
release publishes a SHA256 checksum, the download must match it. When it does
not, the user must accept that the file is unverified, and the computed hash is
shown so the user can compare it with the project's own page.

Nothing is executed here. Installing only unpacks files.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import shutil
import tempfile
import threading
import zipfile
from typing import Any, Callable, Dict, List, Optional

import httpx

from .config import APP_VERSION, MINERS_DIR

logger = logging.getLogger(__name__)

GITHUB_LATEST = "https://api.github.com/repos/{repo}/releases/latest"

MINER_RELEASES = {
    "xmrig": {
        "repo": "xmrig/xmrig",
        "asset_suffix": "-windows-x64.zip",
        "checksum_asset": "SHA256SUMS",
        "website": "https://github.com/xmrig/xmrig/releases",
    },
    "cpuminer-opt": {
        "repo": "JayDDee/cpuminer-opt",
        "asset_suffix": "-windows.zip",
        "checksum_asset": "",
        "website": "https://github.com/JayDDee/cpuminer-opt/releases",
    },
    "srbminer": {
        "repo": "doktor83/SRBMiner-Multi",
        "asset_suffix": "-win64.zip",
        "checksum_asset": "",
        "digest": True,
        "website": "https://github.com/doktor83/SRBMiner-Multi/releases",
    },
}

ProgressCallback = Callable[[Dict[str, Any]], None]


def pick_asset(release: Dict[str, Any], suffix: str) -> Optional[Dict[str, Any]]:
    """Return the release asset whose name ends with the suffix."""
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if name.lower().endswith(suffix.lower()):
            return asset
    return None


def pick_named_asset(release: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    """Return the asset with one exact name."""
    for asset in release.get("assets") or []:
        if str(asset.get("name") or "") == name:
            return asset
    return None


def parse_checksums(text: str) -> Dict[str, str]:
    """Read a SHA256SUMS file into ``{file name: hash}``."""
    result: Dict[str, str] = {}
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        digest, name = parts[0].lower(), parts[-1].lstrip("*")
        if len(digest) == 64 and all(char in "0123456789abcdef" for char in digest):
            result[name] = digest
    return result


def sha256_file(path: str) -> str:
    """Return the SHA256 hash of one file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_extract(zip_path: str, target: str) -> List[str]:
    """Extract a zip and return the .exe files. Refuses unsafe paths."""
    target_root = os.path.abspath(target)
    exes: List[str] = []
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            destination = os.path.abspath(
                os.path.join(target_root, member.filename))
            if not destination.startswith(target_root + os.sep):
                raise ValueError("The archive contains an unsafe path.")
        archive.extractall(target_root)
    for folder, _dirs, files in os.walk(target_root):
        for name in files:
            if name.lower().endswith(".exe"):
                exes.append(os.path.join(folder, name))
    return sorted(exes)


class MinerInstaller:
    """Download, verify and unpack one miner release."""

    def __init__(self, target_dir: str = MINERS_DIR) -> None:
        self.target_dir = target_dir

    async def install(self, miner: str,
                      progress: Optional[ProgressCallback] = None,
                      cancel_event: Optional[threading.Event] = None,
                      accept_unverified: bool = False) -> Dict[str, Any]:
        """Install one miner and return its details."""
        info = MINER_RELEASES.get(miner)
        if not info:
            raise ValueError(f"Unknown miner: {miner}")

        headers = {"User-Agent": f"Nebula/{APP_VERSION}",
                   "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True,
                                     timeout=60) as client:
            response = await client.get(GITHUB_LATEST.format(repo=info["repo"]))
            if response.status_code >= 400:
                raise RuntimeError(
                    f"GitHub returned HTTP {response.status_code} for "
                    f"{info['repo']}.")
            release = response.json()

            asset = pick_asset(release, info["asset_suffix"])
            if asset is None:
                raise RuntimeError(
                    f"{info['repo']} has no Windows program in its latest "
                    "release.")
            version = str(release.get("tag_name") or "").strip()
            asset_name = str(asset.get("name"))

            expected = ""
            if info["checksum_asset"]:
                checksum_asset = pick_named_asset(release, info["checksum_asset"])
                if checksum_asset:
                    checksum_response = await client.get(
                        checksum_asset["browser_download_url"])
                    if checksum_response.status_code < 400:
                        expected = parse_checksums(
                            checksum_response.text).get(asset_name, "")

            # GitHub publishes a SHA256 digest for newer release files. Use it
            # when the project has no checksum file of its own.
            if not expected:
                digest_value = str(asset.get("digest") or "")
                if digest_value.lower().startswith("sha256:"):
                    expected = digest_value.split(":", 1)[1].strip().lower()

            if not expected and not accept_unverified:
                raise RuntimeError(
                    "The official release publishes no checksum for this file. "
                    "The download was not started.")

            folder = os.path.join(self.target_dir, f"{miner}-{version or 'latest'}")
            os.makedirs(self.target_dir, exist_ok=True)
            temp_file = tempfile.NamedTemporaryFile(
                suffix=".zip", delete=False, dir=self.target_dir)
            temp_path = temp_file.name
            temp_file.close()

            try:
                total = int(asset.get("size") or 0)
                done = 0
                with open(temp_path, "wb") as handle:
                    async with client.stream(
                            "GET", asset["browser_download_url"]) as stream:
                        if stream.status_code >= 400:
                            raise RuntimeError(
                                f"Download failed with HTTP {stream.status_code}.")
                        async for chunk in stream.aiter_bytes(256 * 1024):
                            if cancel_event is not None and cancel_event.is_set():
                                raise RuntimeError("Download cancelled.")
                            handle.write(chunk)
                            done += len(chunk)
                            if progress is not None:
                                progress({"phase": "download", "miner": miner,
                                          "done": done, "total": total})

                digest = sha256_file(temp_path)
                if expected and digest != expected:
                    raise RuntimeError(
                        "The checksum does not match. The file was deleted.")

                if os.path.isdir(folder):
                    shutil.rmtree(folder, ignore_errors=True)
                os.makedirs(folder, exist_ok=True)
                exes = safe_extract(temp_path, folder)
                if not exes:
                    raise RuntimeError("The archive contains no program.")

                result = {
                    "miner": miner,
                    "version": version,
                    "folder": os.path.abspath(folder),
                    "exes": exes,
                    "sha256": digest,
                    "verified": bool(expected),
                    "website": info["website"],
                }
                with open(os.path.join(folder, "install.json"), "w",
                          encoding="utf-8") as handle:
                    json.dump(result, handle, indent=2)
                return result
            finally:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    @staticmethod
    def best_exe(exes: List[str], miner: str) -> str:
        """Pick a default program from an archive."""
        if not exes:
            return ""
        if miner == "xmrig":
            for path in exes:
                if os.path.basename(path).lower() == "xmrig.exe":
                    return path
            return exes[0]
        if miner == "srbminer":
            for path in exes:
                if os.path.basename(path).lower() == "srbminer-multi.exe":
                    return path
            return exes[0]
        # cpuminer ships one program per CPU feature set. The plain AVX2
        # build runs on every AVX2 CPU. The SHA and VAES builds need newer
        # instructions, so they come later.
        lowered = {os.path.basename(path).lower(): path for path in exes}
        for name in ("cpuminer-avx2.exe",):
            if name in lowered:
                return lowered[name]
        for token in ("avx2", "aes-sse42", "sse2"):
            for name, path in lowered.items():
                if token in name:
                    return path
        return exes[0]


async def _self_check() -> None:
    """Small manual check used during development."""
    installer = MinerInstaller(tempfile.mkdtemp())
    result = await installer.install("xmrig")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(_self_check())
