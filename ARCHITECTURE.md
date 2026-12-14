# Project Nebula - Phase 1 Architecture

## Goal

Discover CPU-mineable cryptocurrency projects from free public sources and show
them in a Windows desktop catalogue. Phase 1 does no mining and runs no code
from discovered repositories.

## Module layout

| Module | Responsibility |
| --- | --- |
| `nebula/config.py` | Constants: sources, algorithms, classification labels, scan intervals |
| `nebula/models.py` | `Cryptocurrency`, `DiscoverySource`, `AlgorithmInfo` dataclasses |
| `nebula/database.py` | SQLite storage, duplicate detection, scan records, settings |
| `nebula/data_sources.py` | One independent class per source, with a pure `parse` method |
| `nebula/classification.py` | Algorithm name normalisation and preliminary classification |
| `nebula/discovery_engine.py` | Coordinates sources, validates records, stores results |
| `nebula/background.py` | `QThread` worker with cancellation and a scan scheduler |
| `nebula/analytics.py` | Small pandas-based breakdown with a pure-Python fallback |
| `nebula/ui/` | PySide6 sections: Overview, Discover, Coin Explorer, Settings |
| `nebula/main.py` | Starts logging, database, engine and window |

## Important decisions

1. **Free sources first.** CoinGecko, CoinPaprika and GitHub need no key.
   CryptoCompare, CoinMarketCap and CoinLib are implemented but disabled until
   the user sets an environment variable: `CRYPTOCOMPARE_API_KEY`,
   `CMC_API_KEY` or `COINLIB_API_KEY`. No paid API is used without approval.

2. **Untrusted input.** Every record passes through `normalize_record`, which
   requires a name, limits text length, accepts only `http`/`https` URLs and
   drops empty or placeholder values. A bad record is skipped; a bad source is
   reported and the scan continues.

3. **Conservative classification.** `potentially_cpu_mineable` is used only for
   algorithms with a practical CPU implementation (RandomX, VerusHash,
   GhostRider, Yescrypt, CryptoNight variants). Scrypt and SHA-256 are
   `potential_pow`, not CPU-friendly. Unknown algorithms are
   `requires_verification`. Nothing is marked verified.

4. **Duplicate rules.** Same name and same ticker means the same project and the
   records merge. Same ticker with a different name, or same name with a
   different ticker, is kept as a separate row and flagged with
   `duplicate_of_id`. A ticker is never enough reason to merge two projects.

5. **Background work.** The engine is async; `DiscoveryWorker` runs it in a
   `QThread` and sends progress through Qt signals. A cancel event stops the
   scan between sources and between stored records. The UI thread never blocks.

6. **Shared SQLite connection.** The database is opened with
   `check_same_thread=False` and every operation takes an `RLock`, because the
   scan thread and the UI thread use the same connection.

7. **Scheduling is prepared, not forced.** `ScanScheduler` can run scans on a
   timer. The default is manual only. The selected interval is stored in the
   `settings` table.

## Database tables

* `cryptocurrencies` - coin identity, links, algorithm, consensus, description,
  source, timestamps, classification, duplicate flag.
* `discovery_sources` - enabled state, scan status, last scan, error, coin count.
* `algorithms` - known algorithms and whether they are CPU-friendly.
* `settings` - key/value application settings such as `scan_frequency`.

## Limitations

* Sources that only publish identity data (CoinGecko, CoinPaprika) do not give
  an algorithm, so those coins stay `discovered` until another source adds
  evidence.
* GitHub records have no ticker. They are stored by repository name and are not
  merged with coins that have a ticker.
* Classification is preliminary. It is not a security audit and not a promise
  that a coin can be mined on a CPU.
* No automatic scheduled scan runs until the user picks an interval.

## Phase 2 to 5 (added 2026-12-13)

| Module | Responsibility |
| --- | --- |
| `nebula/enrichment.py` | Phase 2: fetch coin details from CoinGecko and CoinPaprika and fill empty coin fields |
| `nebula/verification.py` | Phase 3: compare algorithm and consensus across sources, check stored links |
| `nebula/cpu.py` | Phase 4: detect this computer and judge whether a coin's algorithm fits it |
| `nebula/pools.py` | Phase 5: download and store the mining pool directory |
| `nebula/background.py` | `TaskWorker`: runs one job in a thread with progress and cancel |
| `nebula/ui/research.py` | Research page: coverage counts and batch jobs |

New tables: `coin_external_ids`, `coin_details`, `verifications`,
`cpu_assessments`, `pools`, `pool_coins`.

Decisions:

1. **Enrichment needs a source id.** Each source now keeps the id it uses for a
   coin (`external_id`) in `coin_external_ids`. Only CoinGecko and CoinPaprika
   ids feed enrichment.
2. **Fill, never overwrite.** `apply_details_to_coin` writes a field only when
   it is empty. A classification can rise, never fall.
3. **Verification is evidence.** An algorithm is `confirmed` only when two or
   more sources agree. Different values are stored as `conflict`, not resolved
   silently. Links are checked by HTTP status.
4. **CPU fit is a comparison, not a benchmark.** It uses real detected cores,
   threads and memory, and the published memory need per thread. No miner is
   downloaded, no hashing test is run.
5. **Pools come from one free directory.** The Mining Scan export lists every
   pool with its coins, fee, miners and payout schemes. Pool data is third
   party and may be stale; the export publishes its own freshness marker.
   A pool is attached to a coin only when the pool lists the same ticker **and**
   the same coin name. A shared ticker alone is not evidence, because many
   different coins use the same short ticker. Pools with no named reference
   stay unattached. A refresh also adds the directory coins that the
   catalogue lacks, so the coins reach Discover and the CPU coins reach
   Mining. Those rows use the source name `mining-scan`.
6. **Rate limits are respected.** CoinGecko free tier allows few calls per
   minute, so enrichment waits 5 seconds between calls, retries once after a
   429, and continues with the other source when one fails.

Limits: enrichment of the full catalogue takes hours at the free rate. A third
of GitHub-only records have no detail source. Pool fees and miner counts are
as published by the directory, not measured here.

## Phase 6 to 10 (added 2026-12-13)

| Module | Responsibility |
| --- | --- |
| `nebula/mining.py` | Phase 6: build a miner command, check the inputs, run a miner the user installed |
| `nebula/profitability.py` | Phase 8: coins per day, revenue, power cost and profit estimate |
| `nebula/ui/mining.py` | Mining page: plan, wallets, rewards and the profit estimate |
| `nebula/ui/settings.py` | Phase 9: scan history under the scan controls |

New tables: `coin_networks`, `wallets`, `mining_sessions`, `rewards`,
`scan_runs`.

Decisions:

1. **Miner software comes from the official release only.** The user can
   install a miner themselves and pick the file, or use the optional download
   button. That download uses only the official GitHub release, checks the
   SHA256 checksum when the release publishes one, refuses to continue when a
   checksum exists and does not match, and asks the user to accept an
   unverified file when no checksum is published. Nothing is executed during
   install. Files go to `miners/`, which git ignores. Supported miners are
   XMRig, cpuminer-opt and SRBMiner-Multi; SRBMiner-Multi is the one that
   mines GhostRider, the algorithm of Babacoin (BBC) and Raptoreum (RTM).
2. **Show the command, then ask.** The exact command is visible before start.
   A confirmation dialog names the pool, the wallet prefix and the electricity
   cost. The process is started with an argument list, never through a shell.
3. **Public data only.** Only public wallet addresses are stored. A seed phrase
   or private key is never requested. Wallet checks are format checks, not proof
   that an address exists.
4. **Profit is an estimate with named inputs.** Block reward and block time
   come from the user. Price can be fetched from CoinPaprika. Network hash rate
   comes from the pool directory when a coin name and ticker match.
5. **Scheduled scans are recorded.** Every scan writes a row to `scan_runs`
   with its trigger (`manual` or `scheduled`) and its new and merged counts.

Limits: a real mining run is untested here, because no miner was installed.
Profit does not model difficulty changes, orphan blocks or pool luck.

## Windows build (added 2026-12-14)

`Nebula.spec` builds a windowed, one-folder program in `dist\Nebula`.

Decisions:

1. **A top-level launcher is the entry point.** PyInstaller runs the entry
   script as `__main__`, and `nebula/main.py` uses relative imports, which
   fail in that role. `nebula_launcher.py` imports the package first, then
   calls `main()`.
2. **Files live next to the program.** `nebula/config.py` gives the database,
   log and `miners` folder the folder of `Nebula.exe` when the app is frozen,
   and the current folder when it runs from source. The folder is portable.
3. **The build is kept small.** `pandas` is optional in `nebula/analytics.py`,
   so the spec leaves out pandas and the data science stack that its hook
   pulls in (torch and others). The fallback code runs in the packaged app.
   The result is about 126 MB and builds in about one minute.
4. **Small screens get a scroll area.** Each page sits in a `QScrollArea`, and
   the window opens at no more than the screen work area, so the app fits a
   1280x720 screen. The design size stays 1280x820.
5. **A failed start shows a dialog.** A windowed program has no console, so a
   database error opens a message box with the log path.

## 3D command center (added 2026-12-14, version 1.1.0)

| Module | Responsibility |
| --- | --- |
| `nebula/ui/dashboard.py` | The Command Center page: live cards, 3D scenes, mining history |
| `nebula/ui/scene3d.py` | The 3D point clouds and the renderer: nebula logo and mining rig |
| `nebula/metrics.py` | Miner output parsing, Windows CPU and RAM counters, formatters |
| `nebula/ui/mining.py` | `live_stats()` and `profit_snapshot()`: the page's data source |

Decisions:

1. **The page reads the running app, not a second source.** `DashboardSection`
   asks `MiningSection` for `live_stats()`. That method reads the miner output
   lines that `MiningRunner` already collects, the current plan and the profit
   model. There is one miner runner, one database connection and one set of
   settings, so the dashboard can never disagree with the Mining page.
2. **Parsing is tolerant, and a missing value stays missing.** XMRig,
   cpuminer-opt and SRBMiner-Multi print different lines for speed and shares.
   `nebula/metrics.py` understands the usual shapes of all three, and returns
   None when a line is not understood. The page shows a dash for None. It
   never shows a guessed number.
3. **3D is painted by Qt, not by OpenGL.** Both scenes are real 3D point
   clouds with perspective projection, depth scaling and additive glow from
   cached sprites. Qt painting needs no graphics driver feature beyond what
   the window already uses, so it also works over a remote session, in a
   virtual machine and on an old driver. No new dependency is added.
4. **The animation follows the miner.** `energy_from_hashrate()` turns the live
   hash rate into a 0 to 1 value on a log scale. It sets the turn speed and the
   glow of both scenes. The animation timer stops while a scene is hidden, so
   an open but unseen page costs nothing.
5. **System values come from Windows itself.** CPU use is the busy time
   between two `GetSystemTimes` calls; memory use is `GlobalMemoryStatusEx`.
   Both are called through `ctypes`, so the build stays one dependency smaller
   than a psutil build would be.
6. **The mark and the icon are made from code.** `nebula/ui/scene3d.py` draws
   the sidebar mark; `installer/make_icon.py` draws the `.ico` file from the
   same spiral, so the icon, the sidebar and the hero scene match.
7. **The window build adds metadata.** `installer/version_info.txt` gives the
   executable its product name and version. The installer uses the same icon
   and version, so Windows shows one consistent program in the app list.

The mining engine, the database schema, the coin data, the pool matching and
the settings format are unchanged from 1.0.0.
