# Changelog

## 1.1.1 - 2026-12-14

A fix release: coins that the catalogue knew only by name can now reach a
mining plan.

### Fixed

* **Missing coins in the Mining page.** The list held 48 coins on a full
  catalogue. It now holds 108, because a coin is listed when its algorithm is
  a CPU family, not only when an earlier classification said so. Zephyr
  Protocol (ZEPH) and Bitcoin Subsidium (XBTX) are in the list.
* **Family names in the algorithm field.** A source that writes "RandomX
  Variants", "CryptoNight Variants" or "kHeavyHash Variants" now gives the
  family name that a miner understands.
* **A curated coin is matched when its name differs only in spaces.**
  "BitcoinSubsidium" from the pool directory is the same coin as "Bitcoin
  Subsidium". The curated facts fill the empty fields of the stored row, and a
  vague value such as "Various Algo" is replaced by the real algorithm.
* **Manual coins appear at once.** A coin that you add by hand is offered in
  the plan, whatever algorithm you typed. Before, an algorithm that Nebula did
  not know left the coin out of the list.
* **The Add coin dialog offers every known algorithm**, and you can type one
  that is not in the list.

### Added

* CPU algorithms: ScryptN2 (Bitcoin Subsidium), YesPower, YesPowerR16,
  YescryptR16, YescryptR32, MinotaurX, X21S and Allium.
* cpuminer-opt flags for those algorithms, plus X11, X16R, Blake2s, Phi1612
  and Quark. SRBMiner-Multi can be pointed at RandomX coins.
* Curated coins: Monero (XMR), Zephyr Protocol (ZEPH), Raptoreum (RTM),
  Verus Coin (VRSC) and Bitcoin Subsidium (XBTX), next to Babacoin (BBC).
* `reclassify_known_algorithms()` runs at start-up and raises the
  classification of a coin whose algorithm this release now knows. An
  existing database is upgraded without a rescan.

### Known issues

* VerusHash, Argon2 and Balloon are CPU algorithms that the three built-in
  miners cannot run. Those coins are listed, and the plan says that the
  chosen miner does not support the algorithm. Edit the command to use a
  miner you installed.
* A coin with two names in the sources stays two rows, because a shared
  ticker is not proof that two names are one project.

## 1.1.0 - 2026-12-14

The first release with the 3D command center and a tested Windows installer.

### Added

* **Command Center page**, now the start page. It shows live data only:
  * live hash rate, read from the miner output that Nebula already collects;
  * the coin and algorithm of the current plan;
  * accepted and rejected shares;
  * the profit estimate, from the console inputs and the live hash rate;
  * active miners;
  * CPU use and RAM use of this computer;
  * miner uptime;
  * the saved wallet and the pool of the plan;
  * the algorithms that the built-in miner integrations can drive;
  * the mining history from the database, with the duration of each session.
* **Two 3D scenes**: a rotating nebula logo (also used as the application mark
  in the sidebar) and a mining rig visualisation with orbit rings, network
  nodes and links. Both turn faster and glow brighter as the hash rate rises.
  Drag a scene to turn it and use the wheel to zoom.
* **Smooth value changes**: dashboard numbers animate to their new value
  instead of jumping.
* `nebula/metrics.py`: miner output parsing and Windows CPU and RAM counters,
  with no new dependency.

### Packaging

* Windows icon for the program, the installer and the title of the setup
  window. The icon is drawn from code by `installer/make_icon.py`.
* Version resource in `Nebula.exe`: product name "Project Nebula", version
  1.1.0.
* Installer `NebulaSetup-1.1.0.exe` and portable zip
  `Nebula-1.1.0-portable-win64.zip`.

### Unchanged

The mining engine, the coin configurations, the pool matching, automatic coin
selection, the wallet and reward records, the profit model and the settings
are the 1.0.0 code. Version 1.1.0 adds a page and packaging, and changes no
mining behaviour.

### Known issues

* The dashboard parses the text that a miner prints. The three supported
  miners print different lines, and a future version of a miner can change
  them. When a line is not understood the page shows a dash, not a wrong
  number.
* The profit estimate needs the block reward, the block time, the price and
  the power cost. Until those fields are filled in, the card shows a dash.
* Antivirus programs can remove a miner program. Allow the `miners` folder or
  restore the file from quarantine.
