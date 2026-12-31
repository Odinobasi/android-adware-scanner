"""Small frozen test program for the Windows update integration test."""
import json
import os
import sys
import traceback
from pathlib import Path

try:
    from build_marker import BUILD
except ImportError:
    BUILD = "source"

from adware_scanner import relaunch, updater
from adware_scanner.__main__ import parse_args


def run():
    target = relaunch.original_executable()
    folder = target.parent
    mode = os.environ.get("AAS_TEST_MODE", "")
    args = parse_args()
    relaunch.set_launch_args(args)

    def record(name, **extra):
        data = {
            "build": BUILD,
            "executable": sys.executable,
            "target": str(target),
            "argv": sys.argv[1:],
            "bundle": getattr(sys, "_MEIPASS", ""),
            "parent_alive": None,
            **extra,
        }
        old = folder / "old-pids.json"
        if old.exists():
            import ctypes
            pids = json.loads(old.read_text())
            k = ctypes.WinDLL("kernel32")
            k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
            k.OpenProcess.restype = ctypes.c_void_p
            k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            k.WaitForSingleObject.restype = ctypes.c_uint
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            alive = []
            for pid in pids:
                h = k.OpenProcess(0x00100000, False, int(pid))
                if h:
                    if k.WaitForSingleObject(h, 0) == 258:
                        alive.append(pid)
                    k.CloseHandle(h)
            data["parent_alive"] = alive
        temp = folder / (name + ".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(folder / (name + ".json"))

    if (folder / "old-pids.json").exists():
        record("restarted")
        return

    # Controlled release feed; all update and restart code below is the scanner's own.
    url = os.environ["AAS_TEST_URL"]
    latest = updater.VERSION if mode == "same" else "99.0.0"
    payload = Path(os.environ["AAS_TEST_NEW"]).read_bytes()
    import hashlib
    release = {
        "tag_name": "v" + latest,
        "assets": [{
            "name": "AndroidAdwareScanner.exe",
            "browser_download_url": url,
            "size": len(payload),
            "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
        }],
    }
    updater.find_latest_v_release = lambda timeout=12: release

    if mode == "driver":
        from adware_scanner.prerequisites import relaunch_self
        (folder / "old-pids.json").write_text(json.dumps(relaunch.exit_pids(target)), encoding="utf-8")
        relaunch_self([])
        return

    if relaunch.self_update_disabled() or mode == "same":
        info = updater.maybe_update(auto_apply=True)
        assert not info.newer or not relaunch.self_update_disabled()
        assert not relaunch._scheduled
        record("unchanged", newer=info.newer)
        return

    (folder / "old-pids.json").write_text(json.dumps(relaunch.exit_pids(target)), encoding="utf-8")
    updater.maybe_update(auto_apply=True)
    assert relaunch._scheduled
    import time
    time.sleep(1)
    assert BUILD == "old"


if __name__ == "__main__":
    try:
        run()
    except BaseException:
        try:
            Path(sys.executable).with_name("error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            raise
