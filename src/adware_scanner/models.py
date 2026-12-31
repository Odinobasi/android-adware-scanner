"""Shared data models for devices, packages, scan results, and removal."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any


RISK_ORDER = {"High": 0, "Medium": 1, "Low": 2, "Clean": 3}


@dataclass
class DeviceInfo:
    serial: str
    state: str
    model: str = ""
    manufacturer: str = ""
    android_version: str = ""
    sdk: str = ""
    product: str = ""

    @property
    def display_name(self) -> str:
        bits = [self.manufacturer, self.model]
        label = " ".join(b for b in bits if b).strip() or self.serial
        return f"{label} ({self.serial})"


@dataclass
class PackageRecord:
    package: str
    apk_path: str = ""
    installer: str = ""
    uid: str = ""
    label: str = ""
    version_name: str = ""
    version_code: str = ""
    first_install: str = ""
    last_update: str = ""
    requested_permissions: list[str] = field(default_factory=list)
    granted_permissions: list[str] = field(default_factory=list)
    has_launcher: bool = True
    hidden: bool = False
    enabled: bool = True
    system: bool = False
    overlay_allowed: bool = False
    accessibility_enabled: bool = False
    device_admin: bool = False
    notification_listener: bool = False
    usage_access: bool = False
    battery_exempt: bool = False
    is_default_launcher: bool = False
    is_default_browser: bool = False
    vpn_service: bool = False
    boot_completed: bool = False
    request_install: bool = False
    raw_dump: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoreReason:
    code: str
    text: str
    points: int
    severity: str = "info"


@dataclass
class ScoredApp:
    record: PackageRecord
    score: int
    risk: str
    reasons: list[ScoreReason] = field(default_factory=list)
    known_bad: bool = False
    whitelisted: bool = False
    recent_install: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = self.record.to_dict()
        data.update(
            {
                "score": self.score,
                "risk": self.risk,
                "known_bad": self.known_bad,
                "whitelisted": self.whitelisted,
                "recent_install": self.recent_install,
                "reasons": [asdict(r) for r in self.reasons],
            }
        )
        return data


@dataclass
class ScanResult:
    device: DeviceInfo
    scanned_at: datetime
    apps: list[ScoredApp]
    list_source: str = "bundled"
    notes: list[str] = field(default_factory=list)

    def ranked(self) -> list[ScoredApp]:
        return sorted(
            self.apps,
            key=lambda a: (RISK_ORDER.get(a.risk, 9), -a.score, a.record.package),
        )


@dataclass
class RemovalActionResult:
    package: str
    action: str
    success: bool
    detail: str
    method: str = ""


@dataclass
class SessionReport:
    device: DeviceInfo | None
    scan: ScanResult | None
    removals: list[RemovalActionResult] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.now)
