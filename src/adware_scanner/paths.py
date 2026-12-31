"""Resolve install, bundle, and cache paths independently of the working directory."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Directory that contains the running executable or the source tree root."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    # src/adware_scanner/paths.py -> repo root
    return Path(__file__).resolve().parents[2]


def bundle_dir() -> Path:
    """PyInstaller extraction dir when frozen, otherwise the repo root."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return app_dir()


def resource_path(*parts: str) -> Path:
    candidate = bundle_dir().joinpath(*parts)
    if candidate.exists():
        return candidate
    return app_dir().joinpath(*parts)


def data_file(name: str) -> Path:
    for base in (bundle_dir() / "data", app_dir() / "data", Path(__file__).resolve().parents[2] / "data"):
        path = base / name
        if path.exists():
            return path
    return app_dir() / "data" / name


def cache_dir() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", str(app_dir())))
        path = root / "AndroidAdwareScanner"
    else:
        path = Path.home() / ".cache" / "android-adware-scanner"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = app_dir() / "reports"
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return path
    except OSError:
        fallback = cache_dir() / "reports"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def log_file() -> Path:
    return cache_dir() / "scanner.log"


def platform_tools_dir() -> Path:
    """Prefer tools extracted next to the app, then bundled copies."""
    candidates = [
        app_dir() / "platform-tools",
        bundle_dir() / "platform-tools",
        bundle_dir() / "vendor" / "platform-tools",
        app_dir() / "vendor" / "platform-tools",
    ]
    for candidate in candidates:
        adb_name = "adb.exe" if os.name == "nt" else "adb"
        if (candidate / adb_name).exists():
            return candidate
    return candidates[0]


def adb_executable() -> Path:
    tools = platform_tools_dir()
    name = "adb.exe" if os.name == "nt" else "adb"
    bundled = tools / name
    if bundled.exists():
        return bundled
    # Last resort: PATH (development only). Portable builds always bundle ADB.
    return Path(name)
