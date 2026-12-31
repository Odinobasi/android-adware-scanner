from datetime import datetime
from pathlib import Path

from adware_scanner.lists import PackageLists
from adware_scanner.models import PackageRecord
from adware_scanner.parsers import (
    merge_package_records,
    parse_appops_allow,
    parse_device_admins,
    parse_dumpsys_package,
    parse_enabled_components,
    parse_pm_list_packages,
)
from adware_scanner.scoring import score_package

FIX = Path(__file__).parent / "fixtures"


def _lists() -> PackageLists:
    lists = PackageLists()
    # Tests should not depend on a previously cached GitHub download.
    lists.load_bundled()
    lists.bad_source = "bundled"
    return lists


def test_known_bad_hidden_overlay_is_high():
    lists = _lists()
    rec = PackageRecord(
        package="com.document.pdf.viewer",
        installer="",
        overlay_allowed=True,
        has_launcher=False,
        hidden=True,
        boot_completed=True,
        first_install="2026-12-29 10:15:00",
        requested_permissions=["android.permission.SYSTEM_ALERT_WINDOW", "android.permission.RECEIVE_BOOT_COMPLETED"],
        granted_permissions=["android.permission.SYSTEM_ALERT_WINDOW"],
    )
    scored = score_package(rec, lists, now=datetime(2026, 12, 31, 12, 0, 0))
    assert scored.known_bad is True
    assert scored.risk == "High"
    assert any(r.code == "known_bad" for r in scored.reasons)
    assert any(r.code == "overlay" for r in scored.reasons)
    assert any(r.code == "hidden" for r in scored.reasons)


def test_play_store_spotify_is_clean_or_low():
    lists = _lists()
    rec = PackageRecord(
        package="com.spotify.music",
        installer="com.android.vending",
        has_launcher=True,
        boot_completed=True,
        first_install="2026-08-01 09:00:00",
        requested_permissions=["android.permission.RECEIVE_BOOT_COMPLETED"],
    )
    scored = score_package(rec, lists, now=datetime(2026, 12, 31, 12, 0, 0))
    assert scored.risk in {"Clean", "Low"}
    assert scored.whitelisted is True


def test_youtube_whitelist_stays_clean():
    lists = _lists()
    rec = PackageRecord(
        package="com.google.android.youtube",
        installer="com.android.vending",
        has_launcher=True,
        first_install="2026-01-10 08:00:00",
    )
    scored = score_package(rec, lists, now=datetime(2026, 12, 31, 12, 0, 0))
    assert scored.risk == "Clean"
    assert scored.whitelisted is True


def test_sideloaded_admin_accessibility_is_high():
    lists = _lists()
    rec = PackageRecord(
        package="com.example.cleaner.free",
        installer="com.google.android.packageinstaller",
        has_launcher=True,
        accessibility_enabled=True,
        device_admin=True,
        request_install=True,
        boot_completed=True,
        notification_listener=True,
        first_install="2026-12-30 16:40:00",
        requested_permissions=[
            "android.permission.REQUEST_INSTALL_PACKAGES",
            "android.permission.RECEIVE_BOOT_COMPLETED",
        ],
    )
    scored = score_package(rec, lists, now=datetime(2026, 12, 31, 12, 0, 0))
    assert scored.risk == "High"
    codes = {r.code for r in scored.reasons}
    assert {"sideload", "accessibility", "device_admin", "install_packages"} <= codes


def test_fixture_pipeline_scores_known_adware():
    lists = _lists()
    base = parse_pm_list_packages((FIX / "pm_list_packages.txt").read_text(encoding="utf-8"))
    dumps = parse_dumpsys_package((FIX / "dumpsys_package.txt").read_text(encoding="utf-8"))
    merged = merge_package_records(base, dumps)
    overlay = parse_appops_allow((FIX / "appops_overlay.txt").read_text(encoding="utf-8"))
    admins = parse_device_admins((FIX / "dumpsys_device_policy.txt").read_text(encoding="utf-8"))
    access = parse_enabled_components((FIX / "enabled_accessibility_services.txt").read_text(encoding="utf-8"))
    scored = []
    for rec in merged:
        rec.overlay_allowed = rec.overlay_allowed or rec.package in overlay
        rec.device_admin = rec.package in admins
        rec.accessibility_enabled = rec.package in access
        rec.hidden = rec.hidden or not rec.has_launcher
        scored.append(score_package(rec, lists, now=datetime(2026, 12, 31, 12, 0, 0)))
    by_pkg = {s.record.package: s for s in scored}
    assert by_pkg["com.document.pdf.viewer"].risk == "High"
    assert by_pkg["com.st.launcher.lite"].known_bad is True
    assert by_pkg["com.google.android.youtube"].risk == "Clean"
    assert by_pkg["com.example.cleaner.free"].risk == "High"
