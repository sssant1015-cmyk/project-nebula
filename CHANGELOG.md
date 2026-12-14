# Changelog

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
