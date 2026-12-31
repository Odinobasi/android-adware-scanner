"""Parsers for recorded and live ADB output. Kept free of subprocess calls."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable

from .models import DeviceInfo, PackageRecord

PACKAGE_HEADER_RE = re.compile(r"^\s*Package \[([^\]]+)\]")
PERM_LINE_RE = re.compile(r"^\s+(android\.permission\.[A-Z0-9_]+|[a-zA-Z0-9_.]+\.permission\.[A-Z0-9_]+)")
GRANTED_PERM_RE = re.compile(
    r"^\s+(android\.permission\.[A-Z0-9_]+|[a-zA-Z0-9_.]+):\s+granted=(true|false)",
    re.I,
)
INSTALLER_RE = re.compile(r"installerPackageName=(\S+)")
VERSION_NAME_RE = re.compile(r"versionName=(\S+)")
VERSION_CODE_RE = re.compile(r"versionCode=(\S+)")
FIRST_INSTALL_RE = re.compile(r"firstInstallTime=(.+)")
LAST_UPDATE_RE = re.compile(r"lastUpdateTime=(.+)")
USER_LINE_RE = re.compile(
    r"User\s+(\d+):\s+.*installed=(true|false).*hidden=(true|false).*enabled=(\d+)",
    re.I,
)
PM_LIST_RE = re.compile(
    r"^package:(?P<path>\S+?)=(?P<pkg>[A-Za-z0-9._]+)"
    r"(?:\s+installer=(?P<installer>\S+))?"
    r"(?:\s+uid:(?P<uid>\d+))?"
)
DEVICES_RE = re.compile(
    r"^(?P<serial>\S+)\s+(?P<state>device|unauthorized|offline|bootloader|recovery|sideload|authorizing|connecting|no permissions)"
    r"(?P<rest>.*)$"
)
ADMIN_COMPONENT_RE = re.compile(
    r"(?:ComponentInfo\{)?(?P<pkg>[A-Za-z0-9._]+)/(?P<cls>[A-Za-z0-9._$]+)"
)
LABEL_RE = re.compile(r"application-label(?:-\w+)?:'([^']*)'")


def parse_adb_devices(output: str) -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("list of devices"):
            continue
        match = DEVICES_RE.match(line)
        if not match:
            continue
        rest = match.group("rest") or ""
        extras = dict(re.findall(r"(\w+):(\S+)", rest))
        devices.append(
            DeviceInfo(
                serial=match.group("serial"),
                state=match.group("state"),
                model=extras.get("model", "").replace("_", " "),
                product=extras.get("product", ""),
            )
        )
    return devices


def parse_pm_list_packages(output: str) -> list[PackageRecord]:
    records: list[PackageRecord] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("package:"):
            continue
        match = PM_LIST_RE.match(line)
        if not match:
            # Fallback: package:/path/base.apk=pkg
            body = line[len("package:") :]
            if "=" not in body:
                continue
            path, pkg = body.rsplit("=", 1)
            pkg = pkg.split()[0]
            records.append(PackageRecord(package=pkg, apk_path=path))
            continue
        installer = match.group("installer") or ""
        if installer in {"null", "unknown"}:
            installer = ""
        records.append(
            PackageRecord(
                package=match.group("pkg"),
                apk_path=match.group("path"),
                installer=installer,
                uid=match.group("uid") or "",
            )
        )
    return records


def _split_package_blocks(dump: str) -> dict[str, str]:
    blocks: dict[str, list[str]] = {}
    current: str | None = None
    for line in dump.splitlines():
        header = PACKAGE_HEADER_RE.match(line)
        if header:
            current = header.group(1)
            blocks[current] = [line]
            continue
        if current is not None:
            blocks[current].append(line)
    return {pkg: "\n".join(lines) for pkg, lines in blocks.items()}


def parse_dumpsys_package(dump: str) -> dict[str, PackageRecord]:
    """Parse `dumpsys package` or `dumpsys package <pkg>` output."""
    result: dict[str, PackageRecord] = {}
    blocks = _split_package_blocks(dump)
    if not blocks and "Package [" not in dump:
        # Single-package dump without a header still has useful keys.
        rec = _parse_package_block("", dump)
        if rec.package:
            result[rec.package] = rec
        return result
    for pkg, block in blocks.items():
        rec = _parse_package_block(pkg, block)
        result[pkg] = rec
    return result


def _parse_package_block(package: str, block: str) -> PackageRecord:
    rec = PackageRecord(package=package, raw_dump=block)
    requested: list[str] = []
    granted: list[str] = []
    in_requested = False
    in_install_perms = False
    in_runtime = False
    launcher = False
    labels = LABEL_RE.findall(block)
    if labels:
        rec.label = labels[0]

    for raw in block.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("requested permissions:"):
            in_requested, in_install_perms, in_runtime = True, False, False
            continue
        if stripped.startswith("install permissions:"):
            in_requested, in_install_perms, in_runtime = False, True, False
            continue
        if stripped.startswith("runtime permissions:"):
            in_requested, in_install_perms, in_runtime = False, False, True
            continue
        if stripped.endswith(":") and not stripped.startswith("android.permission"):
            if stripped not in {"requested permissions:", "install permissions:", "runtime permissions:"}:
                if not stripped.startswith("User "):
                    in_requested = in_install_perms = False
                    if stripped != "runtime permissions:":
                        in_runtime = stripped.startswith("runtime permissions")

        if in_requested:
            perm_match = PERM_LINE_RE.match(line)
            if perm_match:
                requested.append(perm_match.group(1))
            elif stripped and not stripped.startswith("android.permission") and ":" in stripped:
                in_requested = False

        granted_match = GRANTED_PERM_RE.match(line)
        if granted_match and granted_match.group(2).lower() == "true":
            granted.append(granted_match.group(1))

        if "android.intent.category.LAUNCHER" in line:
            launcher = True

        installer = INSTALLER_RE.search(line)
        if installer and installer.group(1) not in {"null", "unknown"}:
            rec.installer = installer.group(1)
        version_name = VERSION_NAME_RE.search(line)
        if version_name:
            rec.version_name = version_name.group(1)
        version_code = VERSION_CODE_RE.search(line)
        if version_code:
            rec.version_code = version_code.group(1).split()[0]
        first = FIRST_INSTALL_RE.search(line)
        if first and not rec.first_install:
            rec.first_install = first.group(1).strip()
        last = LAST_UPDATE_RE.search(line)
        if last:
            rec.last_update = last.group(1).strip()
        user = USER_LINE_RE.search(line)
        if user and user.group(1) == "0":
            rec.hidden = user.group(3).lower() == "true"
            rec.enabled = user.group(4) in {"0", "1"}  # 0 default, 1 enabled
            if user.group(4) in {"2", "3", "4"}:
                rec.enabled = False

        if "pkgFlags=" in line or stripped.startswith("flags=["):
            if "SYSTEM" in line and "UPDATED_SYSTEM_APP" not in line:
                rec.system = True

        pkg_match = re.search(r"pkg=Package\{[^ ]+ ([A-Za-z0-9._]+)\}", line)
        if pkg_match and not rec.package:
            rec.package = pkg_match.group(1)

    rec.requested_permissions = sorted(set(requested))
    rec.granted_permissions = sorted(set(granted))
    rec.has_launcher = launcher
    rec.boot_completed = "android.permission.RECEIVE_BOOT_COMPLETED" in rec.requested_permissions
    rec.request_install = "android.permission.REQUEST_INSTALL_PACKAGES" in rec.requested_permissions
    rec.vpn_service = "android.permission.BIND_VPN_SERVICE" in block
    if "SYSTEM_ALERT_WINDOW" in rec.granted_permissions or any(
        "SYSTEM_ALERT_WINDOW" in p and p in rec.granted_permissions for p in rec.granted_permissions
    ):
        rec.overlay_allowed = True
    if "android.permission.SYSTEM_ALERT_WINDOW" in rec.granted_permissions:
        rec.overlay_allowed = True
    return rec


def parse_enabled_components(setting_value: str) -> set[str]:
    """Parse colon-separated component lists from secure settings."""
    value = (setting_value or "").strip()
    if not value or value.lower() in {"null", "none"}:
        return set()
    packages: set[str] = set()
    for item in value.split(":"):
        item = item.strip()
        if not item:
            continue
        packages.add(item.split("/", 1)[0])
    return packages


def parse_device_admins(dump: str) -> set[str]:
    packages: set[str] = set()
    in_admins = False
    for raw in dump.splitlines():
        line = raw.strip()
        lower = line.lower()
        if "enabled device admin" in lower or lower.startswith("device admins") or "menableddeadmins" in lower.replace(" ", ""):
            in_admins = True
        if in_admins:
            match = ADMIN_COMPONENT_RE.search(line)
            if match:
                packages.add(match.group("pkg"))
        # Common dumpsys form: "  com.example/.AdminReceiver:"
        if re.match(r"^[A-Za-z0-9._]+/[A-Za-z0-9._$]+:?\s*$", line):
            packages.add(line.split("/", 1)[0])
        match = re.search(r"admin=ComponentInfo\{([A-Za-z0-9._]+)/", line)
        if match:
            packages.add(match.group(1))
    return packages


def parse_appops_allow(output: str) -> set[str]:
    """Parse `appops query-op OP allow` or dumpsys appops snippets."""
    packages: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("no operations"):
            continue
        # query-op prints package names, sometimes "Package com.foo"
        if line.startswith("Package "):
            packages.add(line.split()[1].rstrip(":"))
            continue
        if re.match(r"^[A-Za-z0-9._]+$", line):
            packages.add(line)
            continue
        match = re.search(r"Package\s+([A-Za-z0-9._]+)", line)
        if match:
            packages.add(match.group(1))
        match = re.match(r"^([A-Za-z0-9._]+):\s*$", line)
        if match:
            packages.add(match.group(1))
    return packages


def parse_deviceidle_whitelist(output: str) -> set[str]:
    packages: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[0] in {"user", "system", "system-excidle"}:
            packages.add(parts[1])
        elif re.match(r"^[A-Za-z0-9._]+$", line):
            packages.add(line)
    return packages


def parse_role_holders(output: str) -> set[str]:
    packages: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("no ") or "error" in line.lower():
            continue
        if "/" in line:
            packages.add(line.split("/", 1)[0])
        elif re.match(r"^[A-Za-z0-9._]+$", line):
            packages.add(line)
    return packages


def parse_resolve_activity(output: str) -> str:
    """Return the package name from `cmd package resolve-activity --brief`."""
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    for line in reversed(lines):
        if "/" in line and not line.lower().startswith("priority"):
            return line.split("/", 1)[0]
        match = re.search(r"packageName=([A-Za-z0-9._]+)", line)
        if match:
            return match.group(1)
    return ""


def parse_datetime(value: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(value[:26], fmt)
        except ValueError:
            continue
    if value.isdigit():
        # epoch millis
        try:
            ts = int(value)
            if ts > 10_000_000_000:
                ts //= 1000
            return datetime.fromtimestamp(ts)
        except (OSError, ValueError, OverflowError):
            return None
    return None


def merge_package_records(base: Iterable[PackageRecord], dumps: dict[str, PackageRecord]) -> list[PackageRecord]:
    merged: list[PackageRecord] = []
    for rec in base:
        dump = dumps.get(rec.package)
        if dump:
            rec.label = dump.label or rec.label
            rec.version_name = dump.version_name or rec.version_name
            rec.version_code = dump.version_code or rec.version_code
            rec.first_install = dump.first_install or rec.first_install
            rec.last_update = dump.last_update or rec.last_update
            rec.installer = rec.installer or dump.installer
            rec.requested_permissions = dump.requested_permissions or rec.requested_permissions
            rec.granted_permissions = dump.granted_permissions or rec.granted_permissions
            rec.has_launcher = dump.has_launcher
            rec.hidden = dump.hidden or rec.hidden
            rec.enabled = dump.enabled
            rec.system = dump.system
            rec.overlay_allowed = dump.overlay_allowed or rec.overlay_allowed
            rec.boot_completed = dump.boot_completed
            rec.request_install = dump.request_install
            rec.vpn_service = dump.vpn_service or rec.vpn_service
            rec.raw_dump = dump.raw_dump
        if not rec.label:
            rec.label = rec.package.split(".")[-1]
        merged.append(rec)
    return merged
