# Project Nebula

Desktop app for finding and researching cryptocurrencies that can be mined on a
CPU. It also has a 1% transaction fee calculator. The user interface uses Qt
(PySide6).

## Requirements

- Python 3.11 or newer (tested with 3.13)
- Windows, macOS or Linux with a desktop session (the app opens a window)

## Setup

Run these steps from the repository folder:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && python -m pip install -r requirements.txt   # macOS / Linux
```

On macOS and Linux use `.venv/bin/python` instead of `.venv/Scripts/python` in
the steps below.

## Run the app

```bash
.venv/Scripts/python -m nebula.main
```

Run it as a module (`-m`). Running `python nebula/main.py` directly fails,
because the package uses relative imports.

On first start the app creates its data folder `~/.nebula_android`. That folder
holds `nebula.db` (database), `nebula.log` (log) and `miners`, and the app
creates it when it starts. To use a different base folder, set the
`ANDROID_DATA` environment variable before you start the app.

## API keys (optional)

The free sources (CoinGecko, CoinPaprika, GitHub) work without a key. The
CryptoCompare, CoinMarketCap and CoinLib sources stay off until you set these
environment variables:

- `CRYPTOCOMPARE_API_KEY`
- `CMC_API_KEY`
- `COINLIB_API_KEY`
- `GITHUB_TOKEN` (optional; raises the GitHub rate limit)

## Tests

```bash
.venv/Scripts/python -m pytest tests
```

## Android build

`pyproject.toml` holds the Briefcase settings, and `build_release.sh` and
`sign_release.sh` build the APK. The Android build needs the Android SDK and a
Linux environment, and it needs the signing keystore, which is not in the
repository.

## Layout

- `nebula/` – application package. `main.py` is the desktop entry point,
  `config.py` holds constants and paths.
- `nebula/ui/` – Qt windows and sections, plus the dark theme.
- `tests/` – pytest suite.
