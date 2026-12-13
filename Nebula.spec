# PyInstaller spec for Project Nebula.
# Build with: pyinstaller Nebula.spec
# The result is dist\Nebula\Nebula.exe

from pathlib import Path

block_cipher = None

project = Path(SPECPATH)
assets = project / "nebula" / "ui" / "assets"

a = Analysis(
    ["nebula/main.py"],
    pathex=[str(project)],
    binaries=[],
    datas=[(str(assets / "chevron_down.svg"), "nebula/ui/assets")],
    hiddenimports=["pandas"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
