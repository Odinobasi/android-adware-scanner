# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "data" / "bad_packages.json"), "data"),
    (str(ROOT / "data" / "whitelist.json"), "data"),
    (str(ROOT / "docs" / "Android-Adware-Scanner-Guide.pdf"), "docs"),
    *[(str(ROOT / "data" / name), "data") for name in (
        "GeekSquad.ico", "GeekSquad-Logo.png", "check.png", "dash.png", "down.png"
    )],
]
binaries = []
tools = ROOT / "vendor" / "platform-tools"
for name in ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll"):
    path = tools / name
    if path.exists():
        binaries.append((str(path), "platform-tools"))

a = Analysis(
    [str(ROOT / "src" / "adware_scanner" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=["adware_scanner", "adware_scanner.progress", "adware_scanner.relaunch", "adware_scanner.gui.progress_panel", "adware_scanner.gui.branding", "adware_scanner.gui.window_fit", "adware_scanner.gui.main_window", "adware_scanner.gui.prereq_dialog", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AndroidAdwareScanner",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "data" / "GeekSquad.ico"),
    disable_windowed_traceback=False,
)
