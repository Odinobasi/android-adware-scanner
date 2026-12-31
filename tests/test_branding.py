import ctypes
import os
import subprocess
import sys
from pathlib import Path


def test_branding_main_windows_dialogs_and_fallback():
    import pytest
    pytest.importorskip("PySide6")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        capture_output=True, text=True, timeout=60, env=env,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def run():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from types import SimpleNamespace
    import struct
    from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QMessageBox, QMenu, QMessageBox

    from adware_scanner.gui import branding
    from adware_scanner.gui.progress_panel import StartupProgress
    from adware_scanner.gui.styles import stylesheet

    data = (root / "data" / "GeekSquad.ico").read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert reserved == 0 and kind == 1
    sizes = set()
    for i in range(count):
        width, height = struct.unpack_from("<BB", data, 6 + 16 * i)
        sizes.add((width or 256, height or 256))
    assert (16, 16) in sizes and (256, 256) in sizes

    app = QApplication([])
    branding.install_branding(app)
    assert not app.windowIcon().isNull()
    assert app.palette().window().color().name().upper() == "#121212"
    sheet = stylesheet()
    assert "{{" not in sheet and "#F58025" in sheet

    calls = []

    class Fn:
        def __init__(self, f):
            self.f = f
        def __call__(self, *args):
            return self.f(*args)

    def set_attr(hwnd, attr, ptr, size):
        value = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value
        calls.append((hwnd.value, attr, value, size))
        return -2147024809  # Windows 10 returns an error; this must be harmless.

    calls_id = []
    libs = {
        "dwmapi": SimpleNamespace(DwmSetWindowAttribute=Fn(set_attr)),
        "user32": SimpleNamespace(GetAncestor=Fn(lambda hwnd, flag: 0x123456789 if flag == 2 else 0)),
        "shell32": SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=Fn(lambda value: calls_id.append(value))),
    }
    branding.os = SimpleNamespace(name="nt")
    branding.ctypes = SimpleNamespace(
        WinDLL=lambda name: libs[name],
        c_void_p=ctypes.c_void_p, c_uint=ctypes.c_uint, c_long=ctypes.c_long,
        c_uint32=ctypes.c_uint32, c_wchar_p=ctypes.c_wchar_p,
        byref=ctypes.byref, sizeof=ctypes.sizeof,
    )
    branding.set_app_user_model_id()
    assert calls_id == ["GeekSquad.AndroidAdwareScanner"]

    main = QMainWindow()
    windows = [
        main,
        QDialog(main),
        QMessageBox(QMessageBox.Information, "Info", "Message", QMessageBox.Ok, main),
        StartupProgress(),
    ]
    for w in windows:
        calls.clear()
        w.show()
        app.processEvents()
        assert not w.windowIcon().isNull(), type(w)
        assert (0x123456789, 35, 0x002580F5, 4) in calls, (type(w), calls)
        assert (0x123456789, 36, 0x00141414, 4) in calls, (type(w), calls)
        assert (0x123456789, 34, 0x002580F5, 4) in calls, (type(w), calls)

    calls.clear()
    menu = QMenu(main)
    menu.addAction("Copy")
    menu.show()
    app.processEvents()
    assert not [c for c in calls], calls
    menu.close()

    def missing(name):
        raise OSError("unavailable")
    branding.ctypes.WinDLL = missing
    branding.apply_title_bar(main)
    branding.set_app_user_model_id()
    for w in reversed(windows):
        w.close()
        w.deleteLater()
    app.processEvents()


if __name__ == "__main__":
    run()
