"""Build and run real Windows onefile programs to verify update and restart behavior."""
import functools
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(work: Path, name: str) -> Path:
    marker = work / ("marker-" + name)
    marker.mkdir()
    (marker / "build_marker.py").write_text(f"BUILD = {name!r}\n", encoding="utf-8")
    dist = work / ("dist-" + name)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console",
        "--name", "AndroidAdwareScanner",
        "--distpath", str(dist),
        "--workpath", str(work / ("build-" + name)),
        "--specpath", str(work / ("spec-" + name)),
        "--paths", str(ROOT / "src"),
        "--paths", str(marker),
        "--exclude-module", "PySide6",
        str(ROOT / "tests" / "windows_update_app.py"),
    ], check=True, cwd=work)
    return dist / "AndroidAdwareScanner.exe"


def main():
    if os.name != "nt":
        raise SystemExit("This integration test requires Windows.")
    work = Path(tempfile.mkdtemp(prefix="aas-integration-"))
    try:
        old = build(work, "old")
        new = build(work, "new")
        serve = work / "server"
        serve.mkdir()
        shutil.copy2(new, serve / "new.exe")
        requests = []

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                super().do_GET()
            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Handler, directory=str(serve))
        )
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}/new.exe"

        cases = [
            ("update", "update", [], {}, "restarted"),
            ("driver", "driver", [], {}, "restarted"),
            ("same", "same", [], {}, "unchanged"),
            ("toolkit-flag", "update", ["--launched-from-toolkit"], {}, "unchanged"),
            ("explicit-flag", "update", ["--no-self-update"], {}, "unchanged"),
            ("toolkit-env", "update", [], {"GS_SCANNER_NO_SELF_UPDATE": "1"}, "unchanged"),
        ]
        try:
            for name, mode, args, extra, expected in cases:
                folder = work / (name + " Scanner & test")
                folder.mkdir()
                target = folder / "AndroidAdwareScanner.exe"
                shutil.copy2(old, target)
                local = folder / "local"
                local.mkdir()
                env = {k: v for k, v in os.environ.items()
                       if not k.upper().startswith("_PYI_") and k != "GS_SCANNER_NO_SELF_UPDATE"}
                env.update({
                    "AAS_TEST_MODE": mode,
                    "AAS_TEST_URL": url,
                    "AAS_TEST_NEW": str(new),
                    "LOCALAPPDATA": str(local),
                    **extra,
                })
                before = len(requests)
                desktop = folder / "User Desktop"
                cmd = [str(target), *args, "--user-desktop", str(desktop)]
                result = subprocess.run(cmd, env=env, cwd=str(folder), timeout=90)
                deadline = time.time() + 90
                marker = folder / (expected + ".json")
                error = folder / "error.txt"
                while time.time() < deadline and not marker.exists() and not error.exists():
                    time.sleep(0.25)
                log = local / "AndroidAdwareScanner" / "update.log"
                details = (log.read_text(errors="replace") if log.exists() else "")
                diagnostic = local / "AndroidAdwareScanner" / "update-helper-output.log"
                if diagnostic.exists():
                    details += "\nHelper output:\n" + diagnostic.read_text(errors="replace")
                details += "\nFiles: " + ", ".join(str(x.relative_to(folder)) for x in folder.rglob("*"))
                if error.exists():
                    details += "\n" + error.read_text(errors="replace")
                assert result.returncode == 0 and marker.exists(), f"{name} failed ({result.returncode})\n{details}"
                data = json.loads(marker.read_text(encoding="utf-8"))

                if expected == "restarted":
                    wanted = new if name == "update" else old
                    assert data["build"] == ("new" if name == "update" else "old"), (name, data)
                    assert Path(data["executable"]).resolve() == target.resolve(), (name, data)
                    assert hashlib.sha256(target.read_bytes()).digest() == hashlib.sha256(wanted.read_bytes()).digest()
                    assert not data["parent_alive"], (name, data)
                    assert str(desktop) in data["argv"], (name, data)
                    assert len(requests) - before == (1 if name == "update" else 0)
                else:
                    assert not data["newer"], (name, data)
                    assert len(requests) == before, (name, requests)
                    assert target.read_bytes() == old.read_bytes()
                    time.sleep(0.5)
                    assert not (folder / "restarted.json").exists()
                print(f"PASS {name}", flush=True)
        finally:
            server.shutdown()
            server.server_close()
    finally:
        time.sleep(1)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
