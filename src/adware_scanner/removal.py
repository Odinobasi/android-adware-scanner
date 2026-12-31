"""Remove or soften flagged apps over ADB without touching the phone OS."""

from __future__ import annotations

from .adb_client import AdbClient, AdbError
from .models import PackageRecord, RemovalActionResult
from .parsers import parse_device_admins, parse_enabled_components

SYSTEM_CRITICAL_PREFIXES = (
    "com.android.",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.android.vending",
    "com.samsung.android.",
    "com.sec.android.",
)


def is_system_critical(package: str, record: PackageRecord | None = None) -> bool:
    if record and record.system:
        return True
    return package.startswith(SYSTEM_CRITICAL_PREFIXES) or package in {
        "android",
        "com.android.systemui",
        "com.android.settings",
        "com.android.phone",
    }


def _ok(output: str) -> bool:
    text = (output or "").lower()
    return "success" in text or text.strip() in {"", "null"}


def _shell(adb: AdbClient, command: str, timeout: float = 25.0) -> str:
    try:
        return adb.shell(command, timeout=timeout)
    except AdbError as exc:
        return exc.output or str(exc)


def disable_accessibility(adb: AdbClient, package: str) -> str:
    current = _shell(adb, "settings get secure enabled_accessibility_services", timeout=10).strip()
    enabled = parse_enabled_components(current)
    if package not in enabled:
        return "Accessibility was not enabled for this package."
    remaining = []
    if current and current.lower() != "null":
        for item in current.split(":"):
            item = item.strip()
            if item and not item.startswith(package + "/") and item != package:
                remaining.append(item)
    new_value = ":".join(remaining) if remaining else "null"
    _shell(adb, f"settings put secure enabled_accessibility_services {new_value}", timeout=10)
    if not remaining:
        _shell(adb, "settings put secure accessibility_enabled 0", timeout=10)
    return "Disabled accessibility services for this package."


def remove_device_admin(adb: AdbClient, package: str) -> str:
    dump = _shell(adb, "dumpsys device_policy", timeout=20)
    admins = parse_device_admins(dump)
    if package not in admins:
        return "Package is not an active device admin."
    # Try the modern command, then the older shell form.
    out = _shell(adb, f"dpm remove-active-admin {package}/.AdminReceiver", timeout=15)
    dump_after = _shell(adb, "dumpsys device_policy", timeout=20)
    if package not in parse_device_admins(dump_after):
        return "Device admin removed."
    # Extract component names belonging to this package and retry.
    for line in dump.splitlines():
        if package + "/" in line:
            component = line.strip().split()[0].rstrip(":")
            if "/" in component:
                _shell(adb, f"dpm remove-active-admin {component}", timeout=15)
    dump_after = _shell(adb, "dumpsys device_policy", timeout=20)
    if package not in parse_device_admins(dump_after):
        return "Device admin removed."
    return f"Could not fully remove device admin. Last output: {out.strip()[:200]}"


def uninstall_package(adb: AdbClient, package: str) -> RemovalActionResult:
    notes = []
    notes.append(remove_device_admin(adb, package))
    notes.append(disable_accessibility(adb, package))

    out = _shell(adb, f"pm uninstall {package}", timeout=30)
    # `adb uninstall` is preferred; pm uninstall is the same package manager path.
    adb_out = ""
    try:
        result = adb.run(["uninstall", package], timeout=30)
        adb_out = ((result.stdout or "") + (result.stderr or "")).strip()
    except AdbError as exc:
        adb_out = str(exc)

    if _ok(adb_out) or _ok(out):
        return RemovalActionResult(
            package=package,
            action="uninstall",
            success=True,
            detail="; ".join(n for n in notes if n) + f" Uninstall succeeded. {adb_out or out}".strip(),
            method="adb uninstall",
        )

    fallback = _shell(adb, f"pm uninstall --user 0 {package}", timeout=30)
    if _ok(fallback):
        return RemovalActionResult(
            package=package,
            action="uninstall",
            success=True,
            detail="; ".join(n for n in notes if n) + f" Removed for user 0. {fallback}".strip(),
            method="pm uninstall --user 0",
        )

    return RemovalActionResult(
        package=package,
        action="uninstall",
        success=False,
        detail=(
            "; ".join(n for n in notes if n)
            + f" Uninstall failed. adb: {adb_out or out}. user 0: {fallback}. "
            "You can try Disable for this user, or boot the phone into Safe Mode and uninstall on-device."
        ),
        method="failed",
    )


def disable_user(adb: AdbClient, package: str) -> RemovalActionResult:
    out = _shell(adb, f"pm disable-user --user 0 {package}", timeout=20)
    success = "disabled" in out.lower() or "new state" in out.lower() or out.strip() == ""
    # Empty output often means success for pm disable-user.
    if "error" in out.lower() or "exception" in out.lower() or "failure" in out.lower():
        success = False
    return RemovalActionResult(
        package=package,
        action="disable-user",
        success=success,
        detail=out.strip() or ("Disabled for user 0." if success else "Disable failed."),
        method="pm disable-user",
    )


def force_stop(adb: AdbClient, package: str) -> RemovalActionResult:
    out = _shell(adb, f"am force-stop {package}", timeout=12)
    failed = "error" in out.lower() or "exception" in out.lower()
    return RemovalActionResult(
        package=package,
        action="force-stop",
        success=not failed,
        detail=out.strip() or "Force stop sent.",
        method="am force-stop",
    )


def revoke_overlay(adb: AdbClient, package: str) -> RemovalActionResult:
    out = _shell(adb, f"appops set {package} SYSTEM_ALERT_WINDOW deny", timeout=12)
    if "error" in out.lower() or "unknown" in out.lower():
        out = _shell(adb, f"cmd appops set {package} SYSTEM_ALERT_WINDOW deny", timeout=12)
    failed = "error" in out.lower() or "exception" in out.lower()
    return RemovalActionResult(
        package=package,
        action="revoke-overlay",
        success=not failed,
        detail=out.strip() or "Overlay permission set to deny.",
        method="appops SYSTEM_ALERT_WINDOW deny",
    )
