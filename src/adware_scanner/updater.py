"""Check GitHub Releases for a newer portable exe and self-replace on Windows."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .paths import app_dir, is_frozen
from .version import (
    EXE_ASSET_NAME,
    GITHUB_RELEASES_API,
    VERSION,
)


@dataclass
class UpdateInfo:
    current: str
    latest: str
    newer: bool
    download_url: str = ""
    notes: str = ""
    html_url: str = ""


def parse_version(value: str) -> tuple[int, ...]:
    text = (value or "").strip().lstrip("vV")
    parts: list[int] = []
    for chunk in text.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:4])


def is_newer(latest: str, current: str = VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def _get_json(url: str, timeout: float = 12.0) -> object:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "AndroidAdwareScanner",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def find_latest_v_release(timeout: float = 12.0) -> dict | None:
    payload = _get_json(GITHUB_RELEASES_API, timeout=timeout)
    if not isinstance(payload, list):
        return None
    candidates = []
    for item in payload:
        tag = str(item.get("tag_name") or "")
        if item.get("draft") or item.get("prerelease"):
            continue
        if tag.startswith("v") or tag[:1].isdigit():
            candidates.append(item)
    if not candidates:
        return None
    candidates.sort(key=lambda r: parse_version(str(r.get("tag_name") or "")), reverse=True)
    return candidates[0]


def check_for_update(timeout: float = 12.0) -> UpdateInfo:
    try:
        release = find_latest_v_release(timeout=timeout)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return UpdateInfo(current=VERSION, latest=VERSION, newer=False, notes=str(exc))
    if not release:
        return UpdateInfo(current=VERSION, latest=VERSION, newer=False, notes="No v* release found.")
    tag = str(release.get("tag_name") or VERSION)
    download = ""
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if name == EXE_ASSET_NAME or name.lower().endswith(".exe"):
            download = str(asset.get("browser_download_url") or "")
            if name == EXE_ASSET_NAME:
                break
    return UpdateInfo(
        current=VERSION,
        latest=tag.lstrip("vV"),
        newer=is_newer(tag, VERSION),
        download_url=download,
        notes=str(release.get("body") or ""),
        html_url=str(release.get("html_url") or ""),
    )


def download_file(url: str, dest: Path, timeout: float = 60.0) -> None:
    from .progress import byte_text, content_length, tracker

    tracker.update("Downloading the update from the online update server…", 50, 90)
    request = urllib.request.Request(url, headers={"User-Agent": "AndroidAdwareScanner"})
    with urllib.request.urlopen(request, timeout=timeout) as response, dest.open("wb") as handle:
        total = content_length(response)
        done = 0
        reader = getattr(response, "read1", response.read)
        while True:
            chunk = reader(64 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            done += len(chunk)
            tracker.update(
                "Downloading the update from the online update server…", 50, 90,
                done, total, detail=byte_text(done, total),
            )
    tracker.update("Preparing to install the update and reopen…", 90, 100)


def apply_windows_update(download_url: str) -> str:
    """Download the new exe next to the current one and relaunch via a helper script."""
    if not download_url:
        raise RuntimeError("The latest release does not include a portable exe asset.")
    if os.name != "nt" or not is_frozen():
        raise RuntimeError("Self-update is only available in the portable Windows exe.")
    current = Path(sys.executable).resolve()
    new_path = current.with_suffix(".exe.new")
    download_file(download_url, new_path)
    helper = current.parent / "adware_scanner_update.bat"
    helper.write_text(
        "\r\n".join(
            [
                "@echo off",
                "setlocal",
                f'set "TARGET={current}"',
                f'set "NEWFILE={new_path}"',
                "timeout /t 2 /nobreak >nul",
                ":retry",
                "del /f /q \"%TARGET%\" >nul 2>&1",
                "if exist \"%TARGET%\" (",
                "  timeout /t 1 /nobreak >nul",
                "  goto retry",
                ")",
                "move /y \"%NEWFILE%\" \"%TARGET%\" >nul",
                "start \"\" \"%TARGET%\" --updated\"",
                "del /f /q \"%~f0\" >nul 2>&1",
                "",
            ]
        ),
        encoding="utf-8",
    )
    subprocess.Popen(
        ["cmd.exe", "/c", str(helper)],
        cwd=str(current.parent),
        close_fds=True,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
    )
    return str(new_path)


def maybe_update(auto_apply: bool = False) -> UpdateInfo:
    info = check_for_update()
    if info.newer and auto_apply and info.download_url and os.name == "nt" and is_frozen():
        apply_windows_update(info.download_url)
    return info
