"""Resolve install, bundle, cache, and report paths independently of the working directory."""

from __future__ import annotations

import logging
import os
import sys
import tempfile
from pathlib import Path

# Report folder chosen for this run (set by --report-dir or resolved once).
_report_dir_override: Path | None = None
_report_dir_cached: Path | None = None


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


def _ensure_writable_dir(path: Path) -> bool:
    """Create the folder if needed and confirm a file can be written there. Never raises."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except (OSError, ValueError):
        return False


def cache_dir() -> Path:
    candidates: list[Path] = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "AndroidAdwareScanner")
        candidates.append(Path(tempfile.gettempdir()) / "AndroidAdwareScanner")
        candidates.append(app_dir() / "cache")
    else:
        candidates.append(Path.home() / ".cache" / "android-adware-scanner")
        candidates.append(Path(tempfile.gettempdir()) / "android-adware-scanner")
    for path in candidates:
        if _ensure_writable_dir(path):
            return path
    return Path(tempfile.gettempdir())


# ---------------------------------------------------------------------------
# Desktop of the signed-in user
# ---------------------------------------------------------------------------

_FOLDERID_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def _known_folder_desktop() -> Path | None:
    """Desktop of the account running this process, from SHGetKnownFolderPath (handles OneDrive redirection)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        guid = GUID()
        if ctypes.windll.ole32.CLSIDFromString(_FOLDERID_DESKTOP, ctypes.byref(guid)) != 0:
            return None
        out = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out))
        try:
            if hr != 0 or not out.value:
                return None
            return Path(out.value)
        finally:
            if out:
                ctypes.windll.ole32.CoTaskMemFree(out)
    except Exception:  # noqa: BLE001 - never let folder lookup crash the program
        return None


def _is_elevated() -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def _expand_user_value(value: str, profile: str, user_env: dict[str, str]) -> str:
    import re

    text = (value or "").strip()
    if not text:
        return ""
    env = {k.upper(): v for k, v in user_env.items() if v}
    if profile:
        env["USERPROFILE"] = profile
        env.setdefault("APPDATA", profile.rstrip("\\") + "\\AppData\\Roaming")
        env.setdefault("LOCALAPPDATA", profile.rstrip("\\") + "\\AppData\\Local")
    for _ in range(3):
        if "%" not in text:
            break
        for match in re.findall(r"%([A-Za-z0-9_()]+)%", text):
            name = match.upper()
            replacement = env.get(name) or os.environ.get(name, "")
            if replacement:
                text = text.replace("%" + match + "%", replacement)
    if "%" in text:
        return ""
    return text


def _signed_in_user_desktop() -> Path | None:
    """Desktop of the person signed in at the PC, read from their registry hive (works when elevated as another admin)."""
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None

    sid = ""
    # Owner of explorer.exe in this session.
    try:
        import subprocess

        ps = (
            "$s=(Get-Process -Id $PID).SessionId;"
            "Get-CimInstance Win32_Process -Filter \"Name='explorer.exe'\" | Sort-Object { if ($_.SessionId -eq $s) {0} else {1} } |"
            " ForEach-Object { $o=Invoke-CimMethod -InputObject $_ -MethodName GetOwnerSid -ErrorAction SilentlyContinue;"
            " if ($o -and $o.Sid -match '^S-1-(5-21|12-1)-') { $o.Sid; break } }"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        sid = (result.stdout or "").strip().splitlines()[0].strip() if (result.stdout or "").strip() else ""
    except Exception:  # noqa: BLE001
        sid = ""
    if not sid:
        return None

    def read(key: str, name: str) -> str:
        try:
            with winreg.OpenKey(winreg.HKEY_USERS, key) as handle:
                value, _kind = winreg.QueryValueEx(handle, name)
                return str(value or "")
        except OSError:
            return ""

    try:
        profile = ""
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList\\" + sid) as handle:
                profile = os.path.expandvars(str(winreg.QueryValueEx(handle, "ProfileImagePath")[0] or ""))
        except OSError:
            profile = ""
        user_env: dict[str, str] = {}
        for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "USERPROFILE"):
            value = read(sid + "\\Volatile Environment", name) or read(sid + "\\Environment", name)
            if value:
                user_env[name] = value
        if not profile:
            profile = user_env.get("USERPROFILE", "")
        shell = sid + "\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\"
        candidates: list[str] = []
        for sub, name in (
            ("User Shell Folders", "Desktop"),
            ("User Shell Folders", _FOLDERID_DESKTOP),
            ("Shell Folders", "Desktop"),
            ("Shell Folders", _FOLDERID_DESKTOP),
        ):
            expanded = _expand_user_value(read(shell + sub, name), profile, user_env)
            if expanded:
                candidates.append(expanded)
        if profile:
            candidates.append(os.path.join(profile, "Desktop"))
        for candidate in candidates:
            if os.path.isdir(candidate):
                return Path(candidate)
        # Nothing exists yet: return the first candidate so it can be created.
        if candidates:
            return Path(candidates[0])
    except Exception:  # noqa: BLE001
        return None
    return None


def desktop_dir() -> Path | None:
    """Real Desktop of the signed-in user, or None when it cannot be found."""
    override = os.environ.get("GS_USER_DESKTOP", "").strip().strip('"')
    if override:
        return Path(override)
    if os.name != "nt":
        desk = Path.home() / "Desktop"
        return desk
    if _is_elevated():
        signed_in = _signed_in_user_desktop()
        if signed_in:
            return signed_in
    known = _known_folder_desktop()
    if known:
        return known
    profile = os.environ.get("USERPROFILE")
    if profile:
        return Path(profile) / "Desktop"
    return None


def set_report_dir(path: str | os.PathLike[str] | None) -> None:
    global _report_dir_override, _report_dir_cached
    _report_dir_override = Path(path) if path else None
    _report_dir_cached = None


def _report_candidates() -> list[Path]:
    candidates: list[Path] = []
    if _report_dir_override:
        candidates.append(_report_dir_override)
    desk = desktop_dir()
    if desk:
        candidates.append(desk / "Android Adware Scanner Reports")
    candidates.append(app_dir() / "reports")
    program_data = os.environ.get("ProgramData") or ("C:\\ProgramData" if os.name == "nt" else "")
    if program_data:
        candidates.append(Path(program_data) / "GeekSquad" / "Reports")
    candidates.append(cache_dir() / "reports")
    candidates.append(Path(tempfile.gettempdir()) / "AndroidAdwareScanner" / "reports")
    return candidates


def reports_dir() -> Path:
    """Folder for scan reports: the signed-in user's Desktop first, then safe fallbacks. Never raises."""
    global _report_dir_cached
    if _report_dir_cached and _ensure_writable_dir(_report_dir_cached):
        return _report_dir_cached
    for candidate in _report_candidates():
        if _ensure_writable_dir(candidate):
            _report_dir_cached = candidate
            return candidate
    fallback = Path(tempfile.gettempdir())
    _report_dir_cached = fallback
    logging.warning("No writable reports folder was found; using %s", fallback)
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
