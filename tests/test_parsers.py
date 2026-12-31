from pathlib import Path

from adware_scanner.parsers import (
    merge_package_records,
    parse_adb_devices,
    parse_appops_allow,
    parse_device_admins,
    parse_deviceidle_whitelist,
    parse_dumpsys_package,
    parse_enabled_components,
    parse_pm_list_packages,
)

FIX = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def test_parse_adb_devices_states():
    devices = parse_adb_devices(read("adb_devices.txt"))
    assert [d.state for d in devices] == ["device", "unauthorized", "offline"]
    assert devices[0].serial == "R58M12ABCDE"
    assert devices[0].model == "SM S911U"


def test_parse_pm_list_packages_installer_and_uid():
    records = parse_pm_list_packages(read("pm_list_packages.txt"))
    by_pkg = {r.package: r for r in records}
    assert by_pkg["com.spotify.music"].installer == "com.android.vending"
    assert by_pkg["com.document.pdf.viewer"].installer == ""
    assert by_pkg["com.st.launcher.lite"].uid == "10236"


def test_parse_dumpsys_package_permissions_dates_launcher():
    dumps = parse_dumpsys_package(read("dumpsys_package.txt"))
    pdf = dumps["com.document.pdf.viewer"]
    assert pdf.version_name == "3.2.1"
    assert pdf.first_install.startswith("2026-12-29")
    assert "android.permission.SYSTEM_ALERT_WINDOW" in pdf.requested_permissions
    assert pdf.overlay_allowed is True
    assert pdf.has_launcher is False
    assert pdf.boot_completed is True

    spotify = dumps["com.spotify.music"]
    assert spotify.has_launcher is True
    assert spotify.installer == "com.android.vending"

    cleaner = dumps["com.example.cleaner.free"]
    assert cleaner.request_install is True


def test_parse_device_policy_admins():
    admins = parse_device_admins(read("dumpsys_device_policy.txt"))
    assert "com.example.cleaner.free" in admins
    assert "com.google.android.apps.work.clouddpc" in admins


def test_parse_accessibility_and_listeners():
    access = parse_enabled_components(read("enabled_accessibility_services.txt"))
    assert "com.example.cleaner.free" in access
    assert "com.google.android.marvin.talkback" in access
    listeners = parse_enabled_components(read("enabled_notification_listeners.txt"))
    assert listeners == {"com.example.cleaner.free"}
    assert parse_enabled_components("null") == set()


def test_parse_appops_and_deviceidle():
    overlay = parse_appops_allow(read("appops_overlay.txt"))
    assert overlay == {"com.document.pdf.viewer", "com.st.launcher.lite"}
    battery = parse_deviceidle_whitelist(read("deviceidle_whitelist.txt"))
    assert "com.st.launcher.lite" in battery
    assert "com.android.phone" in battery


def test_merge_package_records():
    base = parse_pm_list_packages(read("pm_list_packages.txt"))
    dumps = parse_dumpsys_package(read("dumpsys_package.txt"))
    merged = merge_package_records(base, dumps)
    pdf = next(r for r in merged if r.package == "com.document.pdf.viewer")
    assert pdf.version_name == "3.2.1"
    assert pdf.has_launcher is False
