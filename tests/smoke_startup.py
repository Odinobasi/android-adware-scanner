
import os, sys, time, tempfile, io, zipfile, traceback
from pathlib import Path

mode = sys.argv[1]
tmp = Path(tempfile.mkdtemp(prefix="aas-smoke-"))
os.environ["HOME"] = str(tmp)
os.environ["GS_USER_DESKTOP"] = str(tmp / "Desktop")
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

fake = tmp / "adb"
fixtures = root / "tests" / "fixtures"
fake.write_text(f"""#!{sys.executable}
import sys, time
a = sys.argv[1:]
if a[:1] == ["-s"]:
    a = a[2:]
if a == ["version"]:
    print("Android Debug Bridge version 1.0.41")
elif a == ["devices", "-l"]:
    print("List of devices attached")
    if {mode!r} != "none":
        print("TEST123 device product:x model:TestPhone transport_id:1")
elif a[:1] == ["shell"]:
    c = a[1]
    time.sleep(0.01)
    if c.startswith("pm list packages"):
        sys.stdout.write(open({str(fixtures / 'pm_list_packages.txt')!r}).read())
    elif c.startswith("getprop"):
        print("Test")
""")
fake.chmod(0o755)

from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
from PySide6.QtCore import QTimer
from PySide6.QtGui import QDesktopServices

import adware_scanner.__main__ as entry
from adware_scanner import paths, prerequisites, lists, updater
from adware_scanner.adb_client import AdbClient
from adware_scanner.progress import tracker
from adware_scanner.gui import main_window as mw
from adware_scanner.gui.prereq_dialog import PrerequisiteDialog

paths.cache_dir = lambda: tmp
entry.stop_adb_server = lambda: None
import atexit
atexit.unregister(entry.stop_adb_server)

AdbClient.__init__ = (lambda orig: (lambda self, adb_path=None, default_timeout=20.0: orig(self, adb_path or fake, default_timeout)))(AdbClient.__init__)
prerequisites.adb_executable = lambda: fake

seen = []
orig_update = tracker.update
def record(*a, **k):
    orig_update(*a, **k)
    s = tracker.snapshot()
    if s.active:
        seen.append((round(s.overall, 1), s.current, s.message))
tracker.update = record

lists.PackageLists.refresh_from_github = lambda self, timeout=12.0: (time.sleep(.15) or (True, "Lists refreshed."))
mw.check_for_update = lambda: updater.UpdateInfo(current="1.0.3", latest="1.0.3", newer=False)

messages = []
errors = []
QMessageBox.information = staticmethod(lambda *a, **k: messages.append(a[1:3]))
QMessageBox.warning = staticmethod(lambda *a, **k: errors.append(a[1:3]))
QMessageBox.critical = staticmethod(lambda *a, **k: errors.append(a[1:3]))
QDesktopServices.openUrl = staticmethod(lambda *a: True)

# Make driver dialog appear even on Linux.
def missing():
    return prerequisites.CheckItem("samsung_driver", "Samsung Android USB Driver (Galaxy)", False, "Not installed", installable=True)
prerequisites.check_samsung_driver = missing

class Response(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

def fake_install(progress=None):
    data = b"x" * (200 * 1024)
    old = prerequisites.urllib.request.urlopen
    prerequisites.urllib.request.urlopen = lambda *a, **k: Response(data)
    try:
        return prerequisites.download("https://example.invalid/driver", tmp / "driver.bin", label="Samsung Android USB Driver")
    finally:
        prerequisites.urllib.request.urlopen = old

prerequisites.install_samsung_driver = lambda progress=None: (fake_install(progress), tracker.update("Installing Samsung Android USB Driver…", 70, 100), "Samsung installed")[-1]

def run_dialog(self):
    self.show()
    app = QApplication.instance()
    deadline = time.time() + 10
    while self.list.count() == 0 and time.time() < deadline:
        app.processEvents()
        time.sleep(.01)
    rows = [self.list.item(i).text() for i in range(self.list.count())]
    assert len(rows) >= 5, rows
    print("DIALOG", len(rows), flush=True)
    self._install()
    while not self.installed and time.time() < deadline:
        app.processEvents()
        time.sleep(.01)
    assert self.installed
    self.installed = False  # don't relaunch during the smoke test
    self.refresh()
    assert self.list.count() >= 5
    self.close()
    return 0

PrerequisiteDialog.exec = run_dialog

orig_exec = QApplication.exec
def exec_(self):
    app = QApplication.instance()
    ticks = [0]
    state = {"stage": 0, "start": time.time()}

    def tick():
        try:
            ticks[0] += 1
            wins = [w for w in app.topLevelWidgets() if isinstance(w, mw.MainWindow)]
            if not wins:
                return
            w = wins[0]
            if time.time() - state["start"] > 20:
                raise AssertionError("timeout: " + str(tracker.snapshot()))
            snap = tracker.snapshot()
            if state["stage"] == 0:
                if time.time() - state["start"] < 1.0 or snap.active or w._scanning:
                    return
                print("STARTUP", snap.message, snap.overall, flush=True)
                if mode == "none":
                    assert "No phone connected" in w.device_status.text(), w.device_status.text()
                else:
                    assert w.scan is not None, "scan did not finish"
                    assert len(w.scan.apps) == 5, len(w.scan.apps)
                w.save_session_report()
                saved = list((tmp / "Desktop" / "Android Adware Scanner Reports").glob("*"))
                assert len(saved) == 2, saved
                w.refresh_all()
                state["stage"] = 1
                return
            if state["stage"] == 1:
                if snap.active or w._scanning:
                    return
                w.open_prerequisites()
                assert not [e for e in errors], errors
                w.grab()
                timer.stop()
                w.close()
                app.quit()
        except BaseException:
            errors.append(traceback.format_exc())
            timer.stop()
            app.quit()

    timer = QTimer()
    timer.setInterval(50)
    timer.timeout.connect(tick)
    timer.start()
    return orig_exec()

QApplication.exec = lambda self: exec_(self)
code = entry.run([])
print("EXIT", code, flush=True)
import json
print(json.dumps(seen[:200]))
if errors:
    print("ERRORS", errors, flush=True)
    sys.exit(2)
sys.exit(code)
