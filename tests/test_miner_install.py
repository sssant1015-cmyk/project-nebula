"""Tests for the miner downloader: asset choice, checksums and unpacking."""

import os
import zipfile

import pytest

from nebula.miner_install import (MinerInstaller, parse_checksums, pick_asset,
                                  pick_named_asset, safe_extract, sha256_file)


RELEASE = {
    "tag_name": "v1.2.3",
    "assets": [
        {"name": "xmrig-1.2.3-linux-x64.tar.gz",
         "browser_download_url": "https://example.com/linux"},
        {"name": "xmrig-1.2.3-windows-x64.zip",
         "browser_download_url": "https://example.com/windows", "size": 10},
        {"name": "SHA256SUMS",
         "browser_download_url": "https://example.com/sums"},
    ],
}


def test_pick_asset_prefers_the_windows_zip():
    asset = pick_asset(RELEASE, "-windows-x64.zip")
    assert asset["browser_download_url"] == "https://example.com/windows"
    assert pick_asset(RELEASE, "-macos.zip") is None
    assert pick_named_asset(RELEASE, "SHA256SUMS")["name"] == "SHA256SUMS"


def test_parse_checksums():
    digest = "a" * 64
    text = f"{digest}  xmrig-1.2.3-windows-x64.zip\n{'b' * 64} *other.zip\nbad line\n"
    parsed = parse_checksums(text)
    assert parsed["xmrig-1.2.3-windows-x64.zip"] == digest
    assert parsed["other.zip"] == "b" * 64
    assert len(parsed) == 2


def test_sha256_and_safe_extract(tmp_path):
    archive_path = tmp_path / "miner.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("xmrig/xmrig.exe", b"program")
        archive.writestr("xmrig/README.txt", b"notes")

    digest = sha256_file(str(archive_path))
    assert len(digest) == 64

    target = tmp_path / "out"
    target.mkdir()
    exes = safe_extract(str(archive_path), str(target))
    assert len(exes) == 1
    assert exes[0].endswith("xmrig.exe")


def test_safe_extract_refuses_unsafe_paths(tmp_path):
    archive_path = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../escape.exe", b"nope")
    with pytest.raises(ValueError):
        safe_extract(str(archive_path), str(tmp_path / "out"))


def test_best_exe_choice():
    exes = ["C:/m/cpuminer-sse2.exe", "C:/m/cpuminer-avx2.exe",
            "C:/m/cpuminer-aes-sse42.exe"]
    assert MinerInstaller.best_exe(exes, "cpuminer-opt").endswith("avx2.exe")
    assert MinerInstaller.best_exe(
        ["C:/m/xmrig.exe"], "xmrig").endswith("xmrig.exe")
    assert MinerInstaller.best_exe(
        ["C:/m/SRBMiner-Multi.exe"], "srbminer").endswith(
            "SRBMiner-Multi.exe")
    assert MinerInstaller.best_exe([], "xmrig") == ""
