"""Robust ADB subprocess wrapper with timeouts and serial targeting."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from .paths import adb_executable, platform_tools_dir
from .progress import tracker


class AdbError(RuntimeError):
    def __init__(self, message: str, output: str = "", returncode: int | None = None):
        super().__init__(message)
        self.output = output
        self.returncode = returncode


class AdbClient:
    def __init__(self, adb_path: Path | None = None, default_timeout: float = 20.0):
        self.adb_path = Path(adb_path) if adb_path else adb_executable()
        self.default_timeout = default_timeout
        self.serial: str | None = None

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        for key in list(env):
            upper = key.upper()
            if upper.startswith("_PYI_") or upper.startswith("NUITKA_ONEFILE"):
                del env[key]
        tools = str(platform_tools_dir())
        env["PATH"] = tools + os.pathsep + env.get("PATH", "")
        # Keep ADB from inheriting a surprising cwd; Windows USB stack is fine.
        env.setdefault("ADB_TRACE", "")
        return env

    def run(
        self,
        args: list[str],
        timeout: float | None = None,
        check: bool = False,
        serial: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [str(self.adb_path)]
        use_serial = serial if serial is not None else self.serial
        if use_serial and args and args[0] not in {"devices", "start-server", "kill-server", "version", "connect", "disconnect"}:
            cmd.extend(["-s", use_serial])
        cmd.extend(args)
        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout or self.default_timeout,
                env=self._env(),
                cwd=str(platform_tools_dir()) if platform_tools_dir().exists() else None,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except FileNotFoundError as exc:
            raise AdbError(f"ADB executable not found: {self.adb_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError(
                f"ADB timed out after {timeout or self.default_timeout:.0f}s: {' '.join(args)}",
                output=(exc.stdout or "") + (exc.stderr or ""),
            ) from exc
        if check and completed.returncode != 0:
            raise AdbError(
                f"ADB command failed ({completed.returncode}): {' '.join(args)}",
                output=(completed.stdout or "") + (completed.stderr or ""),
                returncode=completed.returncode,
            )
        return completed

    def version(self) -> str:
        result = self.run(["version"], timeout=8)
        return (result.stdout or result.stderr or "").strip()

    def start_server(self) -> None:
        tracker.update("Starting ADB…", 0, 30)
        self.run(["start-server"], timeout=15)
        tracker.update("ADB started", 0, 30, 1, 1)

    def kill_server(self) -> None:
        tracker.update("Stopping ADB…", 0, 100)
        try:
            self.run(["kill-server"], timeout=10)
        except AdbError:
            pass

    def devices_raw(self) -> str:
        self.start_server()
        tracker.update("Looking for connected phones…", 30, 50)
        result = self.run(["devices", "-l"], timeout=12)
        return result.stdout or ""

    def shell(self, command: str, timeout: float | None = None, serial: str | None = None) -> str:
        result = self.run(["shell", command], timeout=timeout or 25, serial=serial)
        output = (result.stdout or "") + (("\n" + result.stderr) if result.stderr else "")
        if result.returncode != 0 and not output.strip():
            raise AdbError(
                f"adb shell failed: {command}",
                output=output,
                returncode=result.returncode,
            )
        return output.replace("\r\n", "\n")

    def getprop(self, key: str, serial: str | None = None) -> str:
        try:
            return self.shell(f"getprop {key}", timeout=8, serial=serial).strip()
        except AdbError:
            return ""

    def wait_for_device(self, timeout: float = 20.0) -> None:
        started = time.time()
        deadline = started + timeout
        last_error = ""
        while time.time() < deadline:
            tracker.update(
                "Waiting for the phone…", 0, 100,
                detail=f"{int(time.time() - started)} of up to {int(timeout)} seconds",
            )
            try:
                self.run(["wait-for-device"], timeout=min(8, deadline - time.time() + 0.1), check=True)
                return
            except AdbError as exc:
                last_error = str(exc)
                time.sleep(0.4)
        raise AdbError(f"Timed out waiting for device. {last_error}")
