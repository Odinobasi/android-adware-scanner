"""Check GitHub Releases for a newer portable exe and self-replace on Windows."""

from __future__ import annotations

import hashlib
import json
import re
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .paths import app_dir, is_frozen
from .relaunch import original_executable, schedule_restart, self_update_disabled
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
    digest: str = ""
    size: int = 0


_VERSION_PATTERN = re.compile(r"[vV]?\s*(\d+(?:\.\d+)*)")


def _valid_version(value: str) -> bool:
    return bool(_VERSION_PATTERN.fullmatch((value or "").strip()))


def parse_version(value: str) -> tuple[int, ...]:
    match = _VERSION_PATTERN.fullmatch((value or "").strip())
    parts = [int(ch) for ch in match.group(1).split(".")] if match else []
    while len(parts) < 3:
        parts.append(0)
    while len(parts) > 3 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(latest: str, current: str = VERSION) -> bool:
    """Only a valid, strictly higher version is an update."""
    if not _valid_version(latest) or not _valid_version(current):
        return False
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
        if _valid_version(tag):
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
    tag = str(release.get("tag_name") or VERSION).strip()
    download = ""
    selected = None
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        if name == EXE_ASSET_NAME or name.lower().endswith(".exe"):
            if selected is None or name == EXE_ASSET_NAME:
                selected = asset
            if name == EXE_ASSET_NAME:
                break
    if selected:
        download = str(selected.get("browser_download_url") or "")
    return UpdateInfo(
        current=VERSION,
        latest=tag.lstrip("vV").strip(),
        newer=is_newer(tag, VERSION),
        download_url=download,
        notes=str(release.get("body") or ""),
        html_url=str(release.get("html_url") or ""),
        digest=str((selected or {}).get("digest") or ""),
        size=int((selected or {}).get("size") or 0),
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


def apply_windows_update(download_url: str, info: UpdateInfo | None = None) -> str:
    """Download the new exe next to the current one and relaunch via a detached helper."""
    if self_update_disabled():
        raise RuntimeError("The Toolkit manages updates for this copy of the scanner.")
    if info is not None and not is_newer(info.latest, VERSION):
        raise RuntimeError("This program is already up to date.")
    if not download_url:
        raise RuntimeError("The latest release does not include a portable exe asset.")
    if os.name != "nt" or not is_frozen():
        raise RuntimeError("Self-update is only available in the portable Windows exe.")
    current = original_executable()
    new_path = current.with_suffix(".exe.new")
    try:
        download_file(download_url, new_path)
        hasher = hashlib.sha256()
        with new_path.open("rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("The downloaded update is not a valid program.")
            f.seek(0)
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                hasher.update(chunk)
        if info is not None:
            if info.size and new_path.stat().st_size != info.size:
                raise RuntimeError("The downloaded update is incomplete.")
            if re.fullmatch(r"sha256:[0-9a-fA-F]{64}", info.digest or ""):
                if hasher.hexdigest().lower() != info.digest.split(":", 1)[1].lower():
                    raise RuntimeError("The downloaded update did not pass verification.")
        schedule_restart(current, new_path, ["--updated"])
    except Exception:
        try:
            new_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return str(new_path)


def maybe_update(auto_apply: bool = False) -> UpdateInfo:
    if self_update_disabled():
        return UpdateInfo(current=VERSION, latest=VERSION, newer=False)
    info = check_for_update()
    if info.newer and is_newer(info.latest, VERSION) and auto_apply and info.download_url and os.name == "nt" and is_frozen():
        apply_windows_update(info.download_url, info)
    return info
