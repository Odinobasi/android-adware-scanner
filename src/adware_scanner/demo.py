"""Fixture-backed demo scan used for screenshots and UI checks without a phone."""

from __future__ import annotations

from datetime import datetime, timedelta

from .lists import PackageLists
from .models import DeviceInfo, PackageRecord, ScanResult
from .scoring import score_package


def demo_scan(lists: PackageLists | None = None) -> ScanResult:
    lists = lists or PackageLists()
    now = datetime.now()
    recent = (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    older = (now - timedelta(days=120)).strftime("%Y-%m-%d %H:%M:%S")
    records = [
        PackageRecord(
            package="com.document.pdf.viewer",
            label="PDF reader – documents viewer",
            version_name="3.2.1",
            installer="",
            first_install=recent,
            last_update=recent,
            requested_permissions=[
                "android.permission.SYSTEM_ALERT_WINDOW",
                "android.permission.RECEIVE_BOOT_COMPLETED",
            ],
            granted_permissions=["android.permission.SYSTEM_ALERT_WINDOW"],
            overlay_allowed=True,
            boot_completed=True,
            has_launcher=False,
            hidden=True,
        ),
        PackageRecord(
            package="com.example.cleaner.free",
            label="Free Phone Cleaner",
            version_name="1.0.8",
            installer="com.android.packageinstaller",
            first_install=recent,
            last_update=recent,
            requested_permissions=["android.permission.RECEIVE_BOOT_COMPLETED"],
            accessibility_enabled=True,
            device_admin=True,
            boot_completed=True,
            has_launcher=True,
        ),
        PackageRecord(
            package="com.st.launcher.lite",
            label="Lite Launcher",
            version_name="2.4.0",
            installer="",
            first_install=older,
            last_update=older,
            is_default_launcher=True,
            has_launcher=True,
            battery_exempt=True,
        ),
        PackageRecord(
            package="com.spotify.music",
            label="Spotify",
            version_name="8.9.0",
            installer="com.android.vending",
            first_install=older,
            last_update=recent,
            has_launcher=True,
            requested_permissions=["android.permission.RECEIVE_BOOT_COMPLETED"],
            boot_completed=True,
        ),
        PackageRecord(
            package="com.google.android.youtube",
            label="YouTube",
            version_name="19.0",
            installer="com.android.vending",
            first_install=older,
            last_update=older,
            has_launcher=True,
        ),
    ]
    apps = [score_package(rec, lists, now=now) for rec in records]
    device = DeviceInfo(
        serial="DEMO123456",
        state="device",
        model="Pixel 7",
        manufacturer="Google",
        android_version="14",
        sdk="34",
    )
    return ScanResult(device=device, scanned_at=now, apps=apps, list_source=lists.bad_source)
