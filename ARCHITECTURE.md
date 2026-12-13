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
