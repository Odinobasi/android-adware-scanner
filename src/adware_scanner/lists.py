"""Load and refresh the known-adware list and the trusted-package whitelist."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .paths import cache_dir, data_file
from .progress import tracker
from .version import BAD_PACKAGES_URL, WHITELIST_URL


@dataclass
class BadPackageHit:
    package: str
    name: str
    family: str
    source: str
    source_url: str
    match_type: str


class PackageLists:
    def __init__(self) -> None:
        self.bad_packages: dict[str, dict[str, Any]] = {}
        self.bad_patterns: list[dict[str, Any]] = []
        self.whitelist_packages: set[str] = set()
        self.whitelist_prefixes: list[str] = []
        self.trusted_installers: set[str] = set()
        self.bad_source = "bundled"
        self.whitelist_source = "bundled"
        self.load_bundled()

    def load_bundled(self) -> None:
        self._apply_bad(self._read_json(data_file("bad_packages.json")), source="bundled")
        self._apply_whitelist(self._read_json(data_file("whitelist.json")), source="bundled")
        cached_bad = cache_dir() / "bad_packages.json"
        cached_white = cache_dir() / "whitelist.json"
        if cached_bad.exists():
            try:
                self._apply_bad(self._read_json(cached_bad), source="cached")
            except (OSError, json.JSONDecodeError, ValueError):
                pass
        if cached_white.exists():
            try:
                self._apply_whitelist(self._read_json(cached_white), source="cached")
            except (OSError, json.JSONDecodeError, ValueError):
                pass

    def refresh_from_github(self, timeout: float = 12.0) -> tuple[bool, str]:
        messages: list[str] = []
        ok = True
        tracker.update("Downloading the adware list…", 0, 50, 0, 2)
        try:
            payload = self._download_json(BAD_PACKAGES_URL, timeout)
            self._validate_bad(payload)
            (cache_dir() / "bad_packages.json").write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
            self._apply_bad(payload, source="github")
            messages.append("Known-adware list updated from the online update server.")
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError) as exc:
            ok = False
            messages.append(f"Could not refresh adware list ({exc}). Using {self.bad_source} copy.")
        tracker.update("Downloading the trusted apps list…", 0, 50, 1, 2)
        try:
            payload = self._download_json(WHITELIST_URL, timeout)
            self._validate_whitelist(payload)
            (cache_dir() / "whitelist.json").write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
            self._apply_whitelist(payload, source="github")
            messages.append("Whitelist updated from the online update server.")
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError) as exc:
            messages.append(f"Could not refresh whitelist ({exc}). Using {self.whitelist_source} copy.")
        tracker.update("Lists refreshed — 2/2", 0, 100, 2, 2)
        return ok, " ".join(messages)

    def match_bad(self, package: str) -> BadPackageHit | None:
        entry = self.bad_packages.get(package)
        if entry:
            return BadPackageHit(
                package=package,
                name=entry.get("name", package),
                family=entry.get("family", "known adware"),
                source=entry.get("source", ""),
                source_url=entry.get("source_url", ""),
                match_type="exact",
            )
        for pattern in self.bad_patterns:
            prefix = pattern.get("prefix") or ""
            if prefix and package.startswith(prefix):
                return BadPackageHit(
                    package=package,
                    name=pattern.get("name", prefix),
                    family=pattern.get("family", "known adware"),
                    source=pattern.get("source", ""),
                    source_url=pattern.get("source_url", ""),
                    match_type="pattern",
                )
        return None

    def is_whitelisted(self, package: str, installer: str) -> bool:
        if package in self.whitelist_packages:
            return True
        trusted = installer in self.trusted_installers or installer == ""
        # Prefix whitelist only applies to packages installed by a trusted store
        # or preloaded components. Sideloaded look-alikes are not trusted.
        if installer in self.trusted_installers:
            for prefix in self.whitelist_prefixes:
                if package.startswith(prefix):
                    return True
        if trusted and package.startswith("com.android."):
            return True
        return False

    def _apply_bad(self, payload: dict[str, Any], source: str) -> None:
        self._validate_bad(payload)
        packages = {}
        for item in payload.get("packages", []):
            pkg = item.get("package")
            if pkg:
                packages[pkg] = item
        self.bad_packages = packages
        self.bad_patterns = list(payload.get("patterns", []))
        self.bad_source = source

    def _apply_whitelist(self, payload: dict[str, Any], source: str) -> None:
        self._validate_whitelist(payload)
        self.whitelist_packages = set(payload.get("packages", []))
        self.whitelist_prefixes = list(payload.get("prefixes", []))
        self.trusted_installers = set(payload.get("trusted_installers", []))
        self.whitelist_source = source

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _download_json(url: str, timeout: float) -> dict[str, Any]:
        request = urllib.request.Request(url, headers={"User-Agent": "AndroidAdwareScanner"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
        return json.loads(raw)

    @staticmethod
    def _validate_bad(payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict) or "packages" not in payload:
            raise ValueError("bad_packages.json is missing a packages list")
        if not isinstance(payload["packages"], list):
            raise ValueError("packages must be a list")

    @staticmethod
    def _validate_whitelist(payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict) or "packages" not in payload:
            raise ValueError("whitelist.json is missing a packages list")
