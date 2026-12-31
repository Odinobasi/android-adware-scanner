"""Collect third-party packages and device roles, then score them."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from .adb_client import AdbClient, AdbError
from .device import enrich_device, require_ready_device
from .lists import PackageLists
from .models import DeviceInfo, PackageRecord, ScanResult
from .parsers import (
    merge_package_records,
    parse_appops_allow,
    parse_device_admins,
    parse_deviceidle_whitelist,
    parse_dumpsys_package,
    parse_enabled_components,
    parse_pm_list_packages,
    parse_resolve_activity,
    parse_role_holders,
)
from .scoring import score_package

ProgressFn = Callable[[str], None]


def _safe_shell(adb: AdbClient, command: str, timeout: float = 25.0) -> str:
    try:
        return adb.shell(command, timeout=timeout)
    except AdbError:
        return ""


def _list_third_party(adb: AdbClient) -> list[PackageRecord]:
    output = _safe_shell(adb, "pm list packages -f -i -U -3", timeout=30)
    records = parse_pm_list_packages(output)
    if records:
        return records
    output = _safe_shell(adb, "pm list packages -f -i -3", timeout=30)
    records = parse_pm_list_packages(output)
    if records:
        return records
    output = _safe_shell(adb, "pm list packages -3", timeout=20)
    return parse_pm_list_packages(output)


def scan_device(
    adb: AdbClient,
    lists: PackageLists,
    serial: str | None = None,
    progress: ProgressFn | None = None,
) -> ScanResult:
    def note(message: str) -> None:
        if progress:
            progress(message)

    note("Checking device connection…")
    device = require_ready_device(adb, serial)
    adb.serial = device.serial
    device = enrich_device(adb, device)

    notes: list[str] = []
    note("Listing user-installed apps…")
    packages = _list_third_party(adb)
    if not packages:
        notes.append("No third-party packages were returned. The phone may still be authorizing, or pm failed.")

    note("Reading package details…")
    dump = _safe_shell(adb, "dumpsys package", timeout=90)
    dumps = parse_dumpsys_package(dump) if dump else {}
    if not dumps:
        # Fall back to per-package dumps for the third-party set only.
        collected: dict[str, PackageRecord] = {}
        for index, rec in enumerate(packages, start=1):
            note(f"Reading package details ({index}/{len(packages)})…")
            one = _safe_shell(adb, f"dumpsys package {rec.package}", timeout=15)
            collected.update(parse_dumpsys_package(one))
        dumps = collected

    packages = merge_package_records(packages, dumps)

    note("Checking overlay, accessibility, and admin roles…")
    overlay = parse_appops_allow(_safe_shell(adb, "appops query-op SYSTEM_ALERT_WINDOW allow", timeout=15))
    if not overlay:
        overlay = parse_appops_allow(_safe_shell(adb, "cmd appops query-op SYSTEM_ALERT_WINDOW allow", timeout=15))
    usage = parse_appops_allow(_safe_shell(adb, "appops query-op GET_USAGE_STATS allow", timeout=15))
    accessibility = parse_enabled_components(
        _safe_shell(adb, "settings get secure enabled_accessibility_services", timeout=10)
    )
    listeners = parse_enabled_components(
        _safe_shell(adb, "settings get secure enabled_notification_listeners", timeout=10)
    )
    admins = parse_device_admins(_safe_shell(adb, "dumpsys device_policy", timeout=20))
    battery = parse_deviceidle_whitelist(_safe_shell(adb, "dumpsys deviceidle whitelist", timeout=15))

    launcher = ""
    holders = parse_role_holders(_safe_shell(adb, "cmd role get-role-holders android.app.role.HOME", timeout=10))
    if holders:
        launcher = next(iter(holders))
    if not launcher:
        launcher = parse_resolve_activity(
            _safe_shell(
                adb,
                "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME",
                timeout=10,
            )
        )

    browser = ""
    browser_holders = parse_role_holders(
        _safe_shell(adb, "cmd role get-role-holders android.app.role.BROWSER", timeout=10)
    )
    if browser_holders:
        browser = next(iter(browser_holders))
    if not browser:
        browser = parse_resolve_activity(
            _safe_shell(
                adb,
                "cmd package resolve-activity --brief -a android.intent.action.VIEW -d https://example.com",
                timeout=10,
            )
        )

    vpn_app = _safe_shell(adb, "settings get secure always_on_vpn_app", timeout=8).strip()
    if vpn_app.lower() in {"null", "none"}:
        vpn_app = ""

    note("Scoring apps…")
    scored = []
    for rec in packages:
        rec.overlay_allowed = rec.overlay_allowed or rec.package in overlay
        rec.accessibility_enabled = rec.package in accessibility
        rec.device_admin = rec.package in admins
        rec.notification_listener = rec.package in listeners
        rec.usage_access = rec.package in usage
        rec.battery_exempt = rec.package in battery
        rec.is_default_launcher = bool(launcher) and rec.package == launcher
        rec.is_default_browser = bool(browser) and rec.package == browser
        rec.vpn_service = rec.vpn_service or rec.package == vpn_app
        rec.hidden = rec.hidden or not rec.has_launcher
        scored.append(score_package(rec, lists))

    return ScanResult(
        device=device,
        scanned_at=datetime.now(),
        apps=scored,
        list_source=lists.bad_source,
        notes=notes,
    )
