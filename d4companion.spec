# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller single-folder portable Windows build specification for SanctumForge (Diablo IV & Path of Exile 2).

Build from PowerShell inside the project venv:
    .\.venv\Scripts\pip.exe install pyinstaller
    .\.venv\Scripts\pyinstaller.exe --noconfirm d4companion.spec

Output folder:
    dist\SanctumForge\SanctumForge.exe
"""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "src" / "d4companion" / "data" / "drop_sources.yaml"), "d4companion/data"),
    (str(ROOT / "src" / "d4companion" / "data" / "dlc_catalog.yaml"), "d4companion/data"),
    (str(ROOT / "src" / "d4companion" / "data" / "skill_notes.yaml"), "d4companion/data"),
    (str(ROOT / "src" / "d4companion" / "data" / "season_blessings.yaml"), "d4companion/data"),
    (str(ROOT / "src" / "d4companion" / "data" / "paragon_layouts.json"), "d4companion/data"),
    (str(ROOT / "src" / "d4companion" / "parsing" / "tr_catalog.yaml"), "d4companion/parsing"),
    (str(ROOT / "builds"), "builds"),
    (str(ROOT / "models"), "models"),
] + collect_data_files("rapidocr_onnxruntime")

hiddenimports = [
    "winrt.windows.foundation",
    "winrt.windows.foundation.collections",
    "winrt.windows.globalization",
    "winrt.windows.graphics.imaging",
    "winrt.windows.media.ocr",
    "winrt.windows.storage.streams",
    "http.server",
    "winreg",
]

a = Analysis(
    [str(ROOT / "src" / "d4companion" / "overlay" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["paddlepaddle", "paddleocr", "tkinter", "matplotlib"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SanctumForge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # Tray app — no console window popping up during gameplay
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SanctumForge",
)
