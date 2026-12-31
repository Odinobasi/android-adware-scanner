import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from adware_scanner import relaunch, updater


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.delenv(relaunch.NO_SELF_UPDATE_ENV, raising=False)
    monkeypatch.setattr(sys, "argv", ["AndroidAdwareScanner.exe"])
    monkeypatch.setattr(relaunch, "_launch_args", None)
    monkeypatch.setattr(relaunch, "_scheduled", False)


@pytest.mark.parametrize("latest,current,expected", [
    ("v1.0.3", "1.0.3", False),
    ("V1.0.3", "v1.0.3", False),
    (" 1.0.3 ", "1.0.3", False),
    ("v1.0.3.0", "1.0.3", False),
    ("1.0.2", "1.0.3", False),
    ("v1.0.4", "1.0.3", True),
    ("v1.0.10", "1.0.9", True),
    ("latest", "1.0.3", False),
    ("v1.0.4-beta", "1.0.3", False),
    ("", "1.0.3", False),
])
def test_version_comparison(latest, current, expected):
    assert updater.is_newer(latest, current) is expected


def test_same_release_does_not_install(monkeypatch):
    release = {
        "tag_name": "v" + updater.VERSION,
        "assets": [{"name": "AndroidAdwareScanner.exe", "browser_download_url": "https://example.invalid/app.exe"}],
    }
    monkeypatch.setattr(updater, "find_latest_v_release", lambda timeout=12: release)
    monkeypatch.setattr(updater, "apply_windows_update", lambda *a, **k: pytest.fail("unexpected update"))
    info = updater.maybe_update(auto_apply=True)
    assert not info.newer


@pytest.mark.parametrize("mode", ["flag", "env", "toolkit", "current"])
def test_gui_skips_unnecessary_updates(mode):
    pytest.importorskip("PySide6")
    root = Path(__file__).resolve().parents[1]
    code = r'''
import os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
tmp = tempfile.mkdtemp()
os.environ["HOME"] = tmp
mode = sys.argv[1]
from PySide6.QtWidgets import QApplication
app = QApplication([])
from adware_scanner.gui import main_window as mw
from adware_scanner import relaunch
from adware_scanner.updater import UpdateInfo
from adware_scanner.version import VERSION

calls = []
def check():
    calls.append("check")
    # Even an inconsistent flag must not cause an update to the same version.
    return UpdateInfo(current=VERSION, latest="v" + VERSION, newer=True, download_url="https://example.invalid/app.exe")
mw.check_for_update = check
mw.apply_windows_update = lambda *a, **k: calls.append("apply")
w = mw.MainWindow(demo=True, launched_from_toolkit=(mode == "toolkit"))
w.poll_timer.stop()
if mode == "flag":
    sys.argv.append("--no-self-update")
elif mode == "env":
    os.environ[relaunch.NO_SELF_UPDATE_ENV] = "1"
assert w._check_updates(silent=True) is False
assert calls == (["check"] if mode == "current" else []), calls
w.close()
os._exit(0)
'''
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(root / "src"))
    result = subprocess.run([sys.executable, "-c", code, mode], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr


def test_original_executable_is_outer_file(tmp_path, monkeypatch):
    outer = tmp_path / "AndroidAdwareScanner.exe"
    outer.write_bytes(b"MZ")
    bundle = tmp_path / "extracted"
    bundle.mkdir()
    inner = bundle / "AndroidAdwareScanner.exe"
    inner.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(sys, "executable", str(outer))
    monkeypatch.setattr(relaunch, "_initial_argv0", str(inner))
    assert relaunch.original_executable() == outer.resolve()

    monkeypatch.setenv("NUITKA_ONEFILE_PARENT", "123")
    monkeypatch.setattr(sys, "executable", str(inner))
    monkeypatch.setattr(relaunch, "_initial_argv0", str(outer))
    assert relaunch.original_executable() == outer.resolve()


def test_helper_is_detached_and_uses_clean_environment(tmp_path, monkeypatch):
    folder = tmp_path / "Scanner & test % folder"
    folder.mkdir()
    outer = folder / "AndroidAdwareScanner.exe"
    outer.write_bytes(b"MZ old")
    bundle = tmp_path / "extracted"
    bundle.mkdir()
    new = outer.with_suffix(".exe.new")
    data = b"MZ new program"

    monkeypatch.setattr(sys, "executable", str(outer))
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", str(bundle))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(updater, "is_frozen", lambda: True)
    monkeypatch.setattr(updater, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(updater, "download_file", lambda url, dest: Path(dest).write_bytes(data))

    launched = []
    def popen(cmd, **kwargs):
        launched.append((cmd, kwargs))
    monkeypatch.setattr(relaunch.subprocess, "Popen", popen)

    info = updater.UpdateInfo(
        current="1.0.0", latest="99.0.0", newer=True,
        download_url="https://example.invalid/app.exe",
        digest="sha256:" + hashlib.sha256(data).hexdigest(), size=len(data),
    )
    try:
        updater.apply_windows_update(info.download_url, info)
        assert len(launched) == 1
        cmd, kw = launched[0]
        helper = Path(cmd[-1])
        text = helper.read_text(encoding="ascii")
        encoded = text.split("FromBase64String('", 1)[1].split("'", 1)[0]
        cfg = json.loads(base64.b64decode(encoded))
        assert cfg["target"] == str(outer.resolve())
        assert cfg["new"] == str(new.resolve())
        assert os.getpid() in cfg["pids"]
        assert cfg["arguments"] == "--updated"
        flags = kw["creationflags"]
        assert flags & 0x00000008
        assert flags & 0x00000200
        assert not flags & 0x08000000
        assert kw["close_fds"] is True
        assert kw["cwd"] == str(folder.resolve())
        assert not any(k.startswith("_PYI_") for k in kw["env"])
        assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
        assert outer.read_bytes() == b"MZ old"
    finally:
        for cmd, _ in launched:
            h = Path(cmd[-1])
            h.unlink(missing_ok=True)
            h.parent.rmdir()


def test_toolkit_blocks_direct_update(monkeypatch):
    monkeypatch.setenv(relaunch.NO_SELF_UPDATE_ENV, "1")
    monkeypatch.setattr(updater, "download_file", lambda *a, **k: pytest.fail("unexpected download"))
    with pytest.raises(RuntimeError):
        updater.apply_windows_update("https://example.invalid/app.exe")
    assert not updater.maybe_update(auto_apply=True).newer
