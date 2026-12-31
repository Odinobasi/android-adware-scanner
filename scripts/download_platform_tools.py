"""Download Google's official Windows platform-tools and keep only ADB files."""

from __future__ import annotations

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
KEEP = {"adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll", "NOTICE.txt", "source.properties"}
ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "vendor" / "platform-tools"


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {URL}")
    with urllib.request.urlopen(URL, timeout=120) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    print(f"SHA-256 {digest}")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            name = Path(info.filename).name
            if name in KEEP:
                target = DEST / name
                target.write_bytes(zf.read(info))
                print(f"Wrote {target}")
    missing = [name for name in ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll") if not (DEST / name).exists()]
    if missing:
        raise SystemExit(f"Missing platform-tools files: {missing}")


if __name__ == "__main__":
    main()
