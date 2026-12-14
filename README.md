# Project Nebula

![Project Nebula](nebula/ui/assets/nebula.png)

A Windows desktop app that finds CPU-mineable cryptocurrencies from free
public sources, checks what it found, and helps plan and run a mining session.
Version 1.2.0 adds a 3D mining command center, a proper Windows installer,
a wider coin list for the mining plan and a 1% transaction fee with an
administrator setting.

Python, PySide6, SQLite. No paid API is used. A miner is downloaded only from
its own official GitHub release, and only after you agree to it.

## What it does

| Area | Function |
| --- | --- |
| Discover | Scans CoinGecko, CoinPaprika and GitHub. Stores one row per project and merges repeats. |
| Details | Fetches description, algorithm, links and start date from CoinGecko and CoinPaprika. |
| Verify | Compares algorithm and consensus across sources. Checks website, GitHub and explorer links. |
| CPU fit | Compares your real CPU, threads and memory with each algorithm's memory need. |
| Pools | Downloads a free pool directory (1,168 pools) and matches pools by ticker **and** coin name. |
| Mining | Builds a miner command, shows it, and runs a miner you installed after you confirm. You can add a coin by hand when the sources miss it. |
| Wallets | Stores public wallet addresses and a reward ledger. |
| Transactions | Records each amount with a 1% fee, its rate, the fee and the total. An administrator can turn the fee off or change its rate. |
| Profit | Estimates coins per day, revenue, power cost and profit from numbers you enter. |
| Schedule | Runs scans on a timer and keeps a scan history. |

## Download

Both files are on the [1.2.0 release page]
(https://github.com/sssant1015-cmyk/project-nebula/releases/tag/v1.2.0):

* [`NebulaSetup-1.2.0.exe`]
  (https://github.com/sssant1015-cmyk/project-nebula/releases/download/v1.2.0/NebulaSetup-1.2.0.exe)
  – the installer. It installs for the current user and needs no administrator
  rights. It adds a Start menu entry and an optional desktop shortcut. The
  uninstaller removes the program, its database and its log.
* [`Nebula-1.2.0-portable-win64.zip`]
  (https://github.com/sssant1015-cmyk/project-nebula/releases/download/v1.2.0/Nebula-1.2.0-portable-win64.zip)
  – unpack it anywhere and run `Nebula.exe`. The program keeps its database,
  log and miners in its own folder, so the folder can be copied or moved.

System requirements: Windows 10 or Windows 11, 64-bit. No Python and no other
software is needed. The dashboard reads CPU and RAM use from Windows. A miner
program is still needed to mine: the Mining page can download the official
release of XMRig, cpuminer-opt or SRBMiner-Multi, or you can point it at a
miner you installed.

## Install

To use the program without Python, run `NebulaSetup-1.2.0.exe`. See
"Make an installer" below.

To run from source, you need Windows 10 or 11 and Python 3.11 or newer.

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bat
python -m nebula.main
```

The first scan takes a few seconds and fills `nebula.db` with about 25,000
coins. The database and log are ignored by git.

## Test

```bat
python -m pytest -q
```

## Build a Windows program

Install PyInstaller, then use the included spec file:

```bat
pip install pyinstaller
pyinstaller Nebula.spec
```

The program appears in `dist\Nebula\Nebula.exe`, about 126 MB. Copy the whole
`dist\Nebula` folder to move the program. The folder keeps `nebula.db`,
`nebula.log` and downloaded miners next to `Nebula.exe`, so it works from any
start folder. The `.spec` file includes the theme asset. It leaves pandas out
of the build, so the analytics code uses its pure-Python fallback.

## Make an installer

Install Inno Setup 6, build the program with the step above, then compile the
script:

```bat
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\nebula.iss
```

The result is `dist\NebulaSetup-1.2.0.exe`, about 40 MB. It installs the
program for the current user in `%LOCALAPPDATA%\Programs\Nebula`. It needs no
administrator rights. It adds a Start menu entry and an optional desktop
shortcut. It leaves out `nebula.db`, `nebula.log` and the `miners` folder from
the build folder. The app makes a new database on the first start. The
uninstaller removes the program, its database and its log.

## Screens

* **Command Center** – the start page: a 3D dashboard with live hash rate,
  accepted and rejected shares, the profit estimate, CPU and RAM use, uptime,
  the wallet and pool of the plan, the available algorithms and the mining
  history. Both 3D scenes turn faster as the hash rate rises. Drag a scene to
  turn it; use the wheel to zoom.
* **Overview** – totals, recent discoveries, last scan.
* **Discover** – search and filter every stored coin.
* **Coin Explorer** – one coin, with intelligence, verification, CPU fit and
  pools, plus buttons to fetch and check.
* **Research** – coverage counts and batch jobs.
* **Mining** – plan, wallets, rewards, transactions with their fee and
  the profit estimate.
* **Settings** – sources, scan controls, frequency, scan history and the
  administrator panel for the transaction fee.

## Free sources

* CoinGecko `coins/list` and `coins/{id}`
* CoinPaprika `coins` and `coins/{id}`
* GitHub repository search
* Mining Scan pool and coin exports (no key). The export also adds the
  coins it lists to the catalogue, so a pool can show its coins.

Optional keyed sources are built in but off: CryptoCompare, CoinMarketCap,
CoinLib. Set `CRYPTOCOMPARE_API_KEY`, `CMC_API_KEY` or `COINLIB_API_KEY` to use
them.

## Safety and limits

* The app never runs code from a coin repository. It can download a miner
  only from that project's official GitHub release, and it checks the SHA256
  checksum when one is published. You can also install a miner yourself.
* Miner programs: XMRig (RandomX and CryptoNight), cpuminer-opt (SHA-256,
  Scrypt and older algorithms) and SRBMiner-Multi (GhostRider, used by
  Babacoin (BBC) and Raptoreum (RTM)).
* Windows Defender and other antivirus programs can remove a miner file
  after the download, because miner programs look like a threat to them. If
  the miner file disappears, allow the `miners` folder in your antivirus, or
  restore the file from quarantine.
* Only public wallet addresses are stored. Never enter a seed phrase.
* Starting a miner asks for confirmation and shows the exact command. Mining
  uses electricity and can cost money.
* The CPU result is a fit check, not a hash rate test.
* Pool data is third party and can be stale.
* Profit is an estimate. Luck, difficulty and pool luck change the real result.

## Notes

Design decisions and limits are in `ARCHITECTURE.md`.
