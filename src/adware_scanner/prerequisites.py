"""PC prerequisite checks and official USB driver installation."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .adb_client import AdbClient, AdbError
from .paths import adb_executable, cache_dir, platform_tools_dir
from .progress import byte_text, content_length, tracker

GOOGLE_USB_URL = "https://dl.google.com/android/repository/usb_driver_r13-windows.zip"
GOOGLE_USB_SHA256 = "360b01d3dfb6c41621a3a64ae570dfac2c9a40cca1b5a1f136ae90d02f5e9e0b"
SAMSUNG_PAGE = "https://developer.samsung.com/android-usb-driver"
SAMSUNG_FALLBACK_URL = "https://developer.samsung.com/SDP/file/0b673b1e-0592-41ff-8ac2-db4cd5a468b2"
SAMSUNG_SHA256 = "19faaca58d4e5ff44730c968fca2217eea96779c1c52ba5d4c1af4307a80b9c1"
MOTOROLA_URL = "https://en-us.support.motorola.com/euf/assets/downloads/Motorola_Mobile_Drivers_64bit.msi"
MOTOROLA_SHA256 = "495cdc3fd15a8790686a7802cbaf8e0e85f9a422f252dbb5fb2a613b6443c72a"


@dataclass
class CheckItem:
    key: str
    title: str
    ok: bool
    detail: str
    installable: bool = False


@dataclass
class PrerequisiteReport:
    items: list[CheckItem] = field(default_factory=list)

    @property
    def adb_ok(self) -> bool:
        return any(i.key == "adb" and i.ok for i in self.items)

    @property
    def missing_drivers(self) -> list[CheckItem]:
        return [i for i in self.items if i.installable and not i.ok]

    @property
    def all_ok(self) -> bool:
        return all(i.ok for i in self.items)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path, timeout: float = 90.0, label: str = "driver") -> None:
    message = f"Downloading {label}…"
    tracker.update(message, 0, 60, 0, None)
    request = urllib.request.Request(url, headers={"User-Agent": "AndroidAdwareScanner"})
    with urllib.request.urlopen(request, timeout=timeout) as response, dest.open("wb") as handle:
        total = content_length(response)
        done = 0
        tracker.update(message, 0, 60, 0, total, detail=byte_text(0, total))
        reader = getattr(response, "read1", response.read)
        while True:
            chunk = reader(64 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            done += len(chunk)
            tracker.update(message, 0, 60, done, total, detail=byte_text(done, total))
        if total is not None and done != total:
            raise RuntimeError(f"The download of {label} ended early ({byte_text(done, total)}).")


def verify_hash(path: Path, expected: str) -> None:
    actual = sha256_file(path)
    if actual.lower() != expected.lower():
        raise RuntimeError(f"Checksum mismatch for {path.name}: expected {expected}, got {actual}")


def _run(cmd: list[str], timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def check_adb() -> CheckItem:
    path = adb_executable()
    if not path.exists() and path.name in {"adb", "adb.exe"} and not path.is_absolute():
        return CheckItem("adb", "Bundled ADB", False, "adb executable was not found next to the program.")
    if path.is_absolute() and not path.exists():
        return CheckItem("adb", "Bundled ADB", False, f"ADB is missing: {path}")
    try:
        version = AdbClient(path).version()
    except AdbError as exc:
        return CheckItem("adb", "Bundled ADB", False, str(exc))
    if "Android Debug Bridge" not in version and "Version" not in version:
        return CheckItem("adb", "Bundled ADB", False, f"ADB did not start correctly: {version[:200]}")
    return CheckItem("adb", "Bundled ADB", True, version.splitlines()[0] if version else str(path))


def _decode_console(raw: bytes) -> str:
    if not raw:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")) or raw[:200].count(b"\x00") > 20:
        try:
            return raw.decode("utf-16", "replace")
        except UnicodeError:
            pass
    for encoding in ("utf-8", "mbcs" if os.name == "nt" else "latin-1", "latin-1"):
        try:
            return raw.decode(encoding)
        except (UnicodeError, LookupError):
            continue
    return raw.decode("latin-1", "replace")


def _driver_store_text() -> str:
    """Third-party drivers in the Windows driver store, as text (handles UTF-16 pnputil output)."""
    if os.name != "nt":
        return ""
    chunks: list[str] = []
    try:
        result = subprocess.run(
            ["pnputil", "/enum-drivers"],
            capture_output=True,
            timeout=40,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        chunks.append(_decode_console(result.stdout or b""))
        chunks.append(_decode_console(result.stderr or b""))
    except (OSError, subprocess.TimeoutExpired):
        pass
    # Also list the driver store folders (named like ssudbus.inf_amd64_<hash>).
    try:
        repo = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "DriverStore" / "FileRepository"
        if repo.is_dir():
            chunks.extend(child.name for child in repo.iterdir())
    except OSError:
        pass
    return "\n".join(chunks).lower()


def _driver_store_has(patterns: list[str], text: str | None = None) -> bool:
    import re

    haystack = _driver_store_text() if text is None else text.lower()
    return any(re.search(pattern, haystack) for pattern in patterns)


# Original INF names, as listed by pnputil ("Original Name:") and as DriverStore folder prefixes.
SAMSUNG_DRIVER_PATTERNS = [
    r"\bssud[a-z0-9_]*\.inf",
    r"\bss_conn_usb_driver2?\.inf",
    r"\bssad(bus|adb2?|sdm2|mdm2)\.inf",
    r"\bss_mobile_usb_[a-z]+\.inf",
]
GOOGLE_DRIVER_PATTERNS = [
    r"\bandroid_winusb\.inf",
    r"\bandroid_winusb\.inf_",
]
MOTOROLA_DRIVER_PATTERNS = [
    r"\bmotoandroid2?\.inf",
    r"\bmotodrv\.inf",
    r"\bmotccgp\.inf",
    r"\bmotusbdevice\.inf",
    r"\bmotusbser\.inf",
    r"\bmotousbnet\.inf",
    r"\bmotport\.inf",
    r"\bmotmodem\.inf",
]


def check_google_driver() -> CheckItem:
    if os.name != "nt":
        return CheckItem("google_driver", "Google USB Driver", True, "USB drivers are only required on Windows.")
    ok = _driver_store_has(GOOGLE_DRIVER_PATTERNS)
    detail = (
        "Google USB Driver is present in the Windows driver store."
        if ok
        else "Google USB Driver is not installed. Pixel phones and the generic ADB interface need it."
    )
    return CheckItem("google_driver", "Google USB Driver (Pixel / generic ADB)", ok, detail, installable=True)


def check_samsung_driver() -> CheckItem:
    if os.name != "nt":
        return CheckItem("samsung_driver", "Samsung Android USB Driver", True, "USB drivers are only required on Windows.")
    ok = _driver_store_has(SAMSUNG_DRIVER_PATTERNS)
    detail = (
        "Samsung Android USB Driver is present in the Windows driver store."
        if ok
        else "Samsung Android USB Driver is not installed. Galaxy phones usually need it for ADB."
    )
    return CheckItem("samsung_driver", "Samsung Android USB Driver (Galaxy)", ok, detail, installable=True)


def check_motorola_driver() -> CheckItem:
    if os.name != "nt":
        return CheckItem("motorola_driver", "Motorola USB Driver", True, "USB drivers are only required on Windows.")
    ok = _driver_store_has(MOTOROLA_DRIVER_PATTERNS)
    detail = (
        "Motorola USB driver is present in the Windows driver store."
        if ok
        else "Motorola USB driver is not installed. Needed for many Motorola phones on Windows."
    )
    return CheckItem("motorola_driver", "Motorola USB Driver", ok, detail, installable=True)


def check_oneplus_note() -> CheckItem:
    # OnePlus no longer publishes a stable official standalone driver URL.
    # Modern Windows often binds OnePlus ADB through WinUSB after the Google driver is present.
    return CheckItem(
        "oneplus_note",
        "OnePlus / OPPO ADB support",
        True,
        "There is no current official OnePlus standalone driver download. "
        "The Google USB Driver plus Windows Update covers most OnePlus/OPPO ADB connections. "
        "If a OnePlus phone is not detected, install the driver from the phone's virtual CD drive.",
        installable=False,
    )


def run_prerequisite_check() -> PrerequisiteReport:
    checks = [
        ("Checking bundled ADB", check_adb),
        ("Checking for the Samsung Android USB Driver", check_samsung_driver),
        ("Checking for the Google USB Driver", check_google_driver),
        ("Checking for the Motorola USB Driver", check_motorola_driver),
        ("Checking other phone brands", check_oneplus_note),
    ]
    found = {}
    total = len(checks)
    for index, (label, fn) in enumerate(checks):
        tracker.update(
            f"{label}…", 100.0 * index / total, 100.0 * index / total,
            detail=f"{index}/{total} checks complete",
        )
        item = fn()
        found[label] = item
    tracker.update(f"Driver check complete — {total}/{total} checks complete", 100, 100, total, total)
    # Keep the familiar display order: ADB, Google, Samsung, Motorola, other brands.
    order = [checks[i][0] for i in (0, 2, 1, 3, 4)]
    return PrerequisiteReport(items=[found[name] for name in order])


def _elevate_and_wait(command: list[str], timeout: float = 300.0) -> int:
    """Run a command elevated with UAC on Windows and wait for it to finish."""
    if os.name != "nt":
        raise RuntimeError("Driver installation is only supported on Windows.")
    # Use PowerShell Start-Process -Verb RunAs so only the install step elevates.
    joined = " ".join(f"'{c}'" if " " in c else c for c in command)
    ps = (
        "$p = Start-Process -FilePath "
        + _ps_quote(command[0])
        + " -ArgumentList "
        + _ps_quote(subprocess.list2cmdline(command[1:]))
        + " -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.returncode


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def install_google_driver(progress=None) -> str:
    work = Path(tempfile.mkdtemp(prefix="aas-google-usb-", dir=str(cache_dir())))
    archive = work / "usb_driver_r13-windows.zip"
    if progress:
        progress("Downloading Google USB Driver from Google…")
    download(GOOGLE_USB_URL, archive, label="Google USB Driver from Google")
    tracker.update("Verifying Google USB Driver download…", 60, 64)
    verify_hash(archive, GOOGLE_USB_SHA256)
    with zipfile.ZipFile(archive) as zf:
        members = zf.infolist()
        for index, member in enumerate(members):
            tracker.update(
                "Extracting Google USB Driver…", 64, 72, index, len(members),
                detail=f"{index}/{len(members)} files",
            )
            zf.extract(member, work)
    inf = work / "usb_driver" / "android_winusb.inf"
    if not inf.exists():
        raise RuntimeError("Google USB Driver archive did not contain android_winusb.inf")
    if progress:
        progress("Installing Google USB Driver (approve the Windows permission prompt)…")
    tracker.update("Installing Google USB Driver (approve the Windows permission prompt)…", 72, 100)
    code = _elevate_and_wait(["pnputil", "/add-driver", str(inf), "/install"])
    if code not in {0, 3010}:
        raise RuntimeError(f"Google USB Driver install failed with exit code {code}")
    return "Google USB Driver installed."


def _samsung_download_url() -> str:
    try:
        request = urllib.request.Request(SAMSUNG_PAGE, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            html = response.read().decode("utf-8", "replace")
        marker = 'href="/SDP/file/'
        idx = html.find(marker)
        if idx >= 0:
            end = html.find('"', idx + 6)
            path = html[idx + 6 : end]
            if path.startswith("/SDP/file/"):
                return "https://developer.samsung.com" + path
    except OSError:
        pass
    return SAMSUNG_FALLBACK_URL


def install_samsung_driver(progress=None) -> str:
    work = Path(tempfile.mkdtemp(prefix="aas-samsung-usb-", dir=str(cache_dir())))
    installer = work / "SAMSUNG_USB_Driver_for_Mobile_Phones.exe"
    tracker.update("Finding the Samsung Android USB Driver download…", 0, 0)
    url = _samsung_download_url()
    if progress:
        progress("Downloading Samsung Android USB Driver from Samsung…")
    download(url, installer, label="Samsung Android USB Driver from Samsung")
    tracker.update("Verifying Samsung Android USB Driver download…", 60, 70)
    digest = sha256_file(installer)
    if digest.lower() != SAMSUNG_SHA256.lower():
        # Samsung rotates the installer. Accept a PE file from the official host
        # only when Authenticode can be checked on Windows; otherwise require the pin.
        if os.name == "nt":
            sig = _run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"(Get-AuthenticodeSignature -FilePath '{installer}').Status; "
                    f"(Get-AuthenticodeSignature -FilePath '{installer}').SignerCertificate.Subject",
                ],
                timeout=30,
            )
            text = (sig.stdout or "") + (sig.stderr or "")
            if "Valid" not in text or "Samsung" not in text:
                raise RuntimeError(
                    "Samsung driver checksum changed and the Authenticode signature is not a valid Samsung signature."
                )
        else:
            raise RuntimeError("Samsung driver checksum mismatch.")
    if progress:
        progress("Installing Samsung USB Driver (approve the Windows permission prompt)…")
    tracker.update("Installing Samsung Android USB Driver (approve the Windows permission prompt)…", 70, 100)
    code = _elevate_and_wait([str(installer), "/S"])
    if code not in {0, 3010}:
        # Some Samsung builds use NSIS -style silent flags.
        tracker.update("Retrying Samsung Android USB Driver installation…", 70, 100)
        code = _elevate_and_wait([str(installer), "-s", "-quiet"])
    if code not in {0, 3010}:
        raise RuntimeError(f"Samsung USB Driver install failed with exit code {code}")
    return "Samsung Android USB Driver installed."


def install_motorola_driver(progress=None) -> str:
    work = Path(tempfile.mkdtemp(prefix="aas-moto-usb-", dir=str(cache_dir())))
    msi = work / "Motorola_Mobile_Drivers_64bit.msi"
    if progress:
        progress("Downloading Motorola USB Driver from Motorola…")
    download(MOTOROLA_URL, msi, label="Motorola USB Driver from Motorola")
    tracker.update("Verifying Motorola USB Driver download…", 60, 70)
    verify_hash(msi, MOTOROLA_SHA256)
    if progress:
        progress("Installing Motorola USB Driver (approve the Windows permission prompt)…")
    tracker.update("Installing Motorola USB Driver (approve the Windows permission prompt)…", 70, 100)
    code = _elevate_and_wait(["msiexec", "/i", str(msi), "/qn", "/norestart"])
    if code not in {0, 3010}:
        raise RuntimeError(f"Motorola USB Driver install failed with exit code {code}")
    return "Motorola USB Driver installed."


def install_missing_drivers(report: PrerequisiteReport, progress=None) -> list[str]:
    messages: list[str] = []
    keys = {item.key for item in report.missing_drivers}
    jobs = [
        (key, name, fn)
        for key, name, fn in (
            ("samsung_driver", "Samsung Android USB Driver", lambda p: install_samsung_driver(p)),
            ("google_driver", "Google USB Driver", lambda p: install_google_driver(p)),
            ("motorola_driver", "Motorola USB Driver", lambda p: install_motorola_driver(p)),
        )
        if key in keys
    ]
    total = len(jobs)
    for index, (_key, name, fn) in enumerate(jobs):
        a = 100.0 * index / total
        b = 100.0 * (index + 1) / total
        with tracker.scope(a, b, prefix=f"Driver {index + 1} of {total}: "):
            messages.append(fn(progress))
            tracker.update(f"{name} installed", 100, 100, 1, 1)
    return messages


def relaunch_self(extra_args: list[str] | None = None) -> None:
    extra_args = extra_args or []
    if getattr(__import__("sys"), "frozen", False) or os.environ.get("NUITKA_ONEFILE_PARENT"):
        from .relaunch import original_executable, schedule_restart

        schedule_restart(original_executable(), None, extra_args)
    else:
        import sys

        subprocess.Popen([sys.executable, "-m", "adware_scanner", *extra_args], cwd=str(Path(__file__).resolve().parents[2]))
