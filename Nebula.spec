# PyInstaller spec for Project Nebula.
# Build with: pyinstaller Nebula.spec
# The result is dist\Nebula\Nebula.exe
#
# The launcher is a top-level file. PyInstaller runs the entry script as
# __main__, and a file inside the package cannot use relative imports there.

from pathlib import Path

block_cipher = None

project = Path(SPECPATH)
assets = project / "nebula" / "ui" / "assets"

# Large packages that the app never imports. pandas is optional in
# nebula/analytics.py, so the pure-Python fallback runs instead of packing
# the data science stack (torch alone is about 380 MB).
excluded = [
    "av",
    "datasets",
    "IPython",
    "matplotlib",
    "numpy",
    "onnxruntime",
    "pandas",
    "PIL",
    "scipy",
    "sklearn",
    "sqlalchemy",
    "tkinter",
    "tokenizers",
    "torch",
    "torchaudio",
    "torchvision",
    "transformers",
]

a = Analysis(
    ["nebula_launcher.py"],
    pathex=[str(project)],
    binaries=[],
    datas=[(str(assets / "chevron_down.svg"), "nebula/ui/assets"),
           (str(assets / "chevron_up.svg"), "nebula/ui/assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excluded,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Nebula",
    debug=False,
    icon=str(assets / "nebula.ico"),
    version=str(project / "installer" / "version_info.txt"),
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Nebula",
)
