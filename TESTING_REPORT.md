# Testing report - Project Nebula 1.1.1

Computer used: Windows, 64-bit, Python 3.13, PySide6 6.12.1.
Date: 2026-12-14.

## 1.1.1 - coin coverage

| Test | Method | Result |
| --- | --- | --- |
| Unit tests | `python -m pytest -q` | 158 passed, 22 new for algorithm coverage |
| Family names | `normalize_algorithm` on "RandomX Variants", "CryptoNight Variants", "Zephyr", "Scrypt^2" | Passed |
| New CPU algorithms | `classify_coin` on ScryptN2, YesPower, MinotaurX, X21S | All CPU-mineable |
| XBTX command | Plan with cpuminer-opt | `scryptn2` in the command, no problems |
| ZEPH command | Plan with XMRig | `rx/0` in the command, no problems |
| Mining list, full catalogue | 27,165 coins in `nebula.db` | 108 coins, was 48. Zephyr Protocol (ZEPH) and Bitcoin Subsidium (XBTX) present |
| Existing database upgrade | Start-up migration on a backup copy | 4 curated rows filled, 56 rows reclassified |
| Add coin dialog | Built the dialog in a headless window | 44 algorithm choices; random text becomes an algorithm key |
| Packaged 1.1.1 | Silent install, start, close, uninstall | Passed. Fresh database holds 6 curated coins, both new coins in the plan |
| Portable 1.1.1 | Unpack, start, close | Passed, log shows 1.1.1 |

Not tested: a real mining run; a coin with a VerusHash, Argon2 or Balloon algorithm,
because the built-in miners cannot run those.

## 1.1.0 - desktop release

## What was tested

| Test | Method | Result |
| --- | --- | --- |
| Unit tests | `python -m pytest -q` | 136 passed, 17 new for the metrics module |
| Hash rate parsing | XMRig, cpuminer-opt and SRBMiner-Multi sample lines | Passed. The 60 second XMRig value is used, and the digits of `10s/60s/15m` are ignored |
| Share parsing | `accepted (a/r)`, `accepted: a/total (%)`, `a/b/c` and `a accepted, b rejected` | Passed |
| Window and new page build | Headless Qt run with the real database; full window painted to PNG | Passed. 7 pages, Command Center first |
| 3D scenes | Painted to PNG and checked by eye | The nebula and the rig draw, the rounded viewport blends into the cards |
| Live values on the page | `DashboardSection.live_stats()` with a running plan | Passed: hash rate, shares, uptime, pool and profit keys returned |
| Miner start and stop | `MiningRunner` with a stand-in program that prints miner lines | Passed: starts, reads 10 lines, shows 1.18 kH/s and 2/1 shares, stops, restarts, stops again |
| Package build | `python -m PyInstaller --noconfirm Nebula.spec` | Passed, `dist/Nebula` 126 MB |
| Packaged start | `dist/Nebula/Nebula.exe` | Passed: log shows "Starting Project Nebula 1.1.0", database made next to the exe, no error |
| Executable metadata | Windows file properties | Product version 1.1.0, file version 1.1.0, product name Project Nebula |
| Installer build | `ISCC.exe installer/nebula.iss` | Passed, `dist/NebulaSetup-1.1.0.exe` 39.9 MB |
| Silent install | `/VERYSILENT` into a test folder | Passed, exit code 0, program and uninstaller in place |
| Installed program start | Start from the installed folder | Passed: start log written, no error |
| Settings survive a restart | Saved `scan_frequency=6h`, started the program again | Passed: log shows "Automatic scan enabled: 6h" and the value is still stored |
| Clean close | `CloseMainWindow()` | Passed: the process ended |
| Uninstall | `unins000.exe /VERYSILENT` | Passed: the install folder and the database were removed |

## What was not tested

* **A real mining run.** No miner was started against a pool, because that
  costs electricity and needs the user's wallet and consent. A stand-in
  program that prints miner output was used instead, so the process start,
  output reading, parsing, uptime and stop logic are tested, but a real pool
  connection is not.
* **Coin switching during a run.** Switching a coin is a plan change; the
  running miner keeps its command. This is unchanged 1.0.0 behaviour.
* **The 3D scenes on a real screen with a moving animation.** The scenes were
  painted to an image and checked, and the packaged program started, but the
  animation was not watched at full speed on a monitor.
* **Windows 10.** The tests ran on one machine. The installer and the program
  make no Windows-11-only call. The dark title bar falls back silently when
  Windows does not support it.
* **Antivirus interference.** Not tested. A miner program can be removed by
  Windows Defender; the README and the Mining page tell the user what to do.
