"""Restart the portable program as a new, independent process after this one exits."""

from __future__ import annotations

import base64
import ctypes
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

NO_SELF_UPDATE_ENV = "GS_SCANNER_NO_SELF_UPDATE"
_initial_argv0 = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
_launch_args: list[str] | None = None


def set_launch_args(args) -> None:
    global _launch_args
    saved: list[str] = []
    if args.launched_from_toolkit:
        saved.append("--launched-from-toolkit")
    if getattr(args, "no_self_update", False):
        saved.append("--no-self-update")
    if args.demo:
        saved.append("--demo")
    if args.skip_prereq:
        saved.append("--skip-prereq")
    if args.report_dir:
        saved.extend(["--report-dir", str(Path(args.report_dir).absolute())])
    if args.user_desktop:
        saved.extend(["--user-desktop", args.user_desktop])
    _launch_args = saved


def restart_args(extra: list[str] | None = None) -> list[str]:
    saved = list(_launch_args or [])
    for arg in extra or []:
        if arg not in saved:
            saved.append(arg)
    return saved


def self_update_disabled() -> bool:
    return (
        os.environ.get(NO_SELF_UPDATE_ENV, "").strip().lower() in {"1", "true", "yes"}
        or "--no-self-update" in sys.argv[1:]
        or "--launched-from-toolkit" in sys.argv[1:]
        or "--no-self-update" in (_launch_args or [])
        or "--launched-from-toolkit" in (_launch_args or [])
    )


def _inside(path: Path, directory: str | Path | None) -> bool:
    if not directory:
        return False
    try:
        p = os.path.normcase(str(path.resolve()))
        d = os.path.normcase(str(Path(directory).resolve()))
        return os.path.commonpath([p, d]) == d
    except (OSError, ValueError):
        return False


def original_executable() -> Path:
    """Return the portable outer executable, never a binary inside the extraction folder."""
    main = sys.modules.get("__main__")
    nuitka = "__compiled__" in globals() or hasattr(main, "__compiled__") or bool(os.environ.get("NUITKA_ONEFILE_PARENT"))
    executable = Path(sys.executable)
    candidates = [Path(_initial_argv0), executable] if nuitka and _initial_argv0 else [executable]
    if not nuitka and _initial_argv0:
        candidates.append(Path(_initial_argv0))

    bundle = getattr(sys, "_MEIPASS", None)
    for candidate in candidates:
        if candidate.suffix.lower() != ".exe" or not candidate.is_file():
            continue
        candidate = candidate.resolve()
        if _inside(candidate, bundle):
            continue
        if nuitka and _inside(candidate, os.environ.get("NUITKA_ONEFILE_DIRECTORY")):
            continue
        return candidate
    raise RuntimeError("Could not find the portable program file to restart.")


def clean_environment(base=None, reset: bool = False) -> dict[str, str]:
    """Remove one-file bootloader state so another process starts independently."""
    env = dict(os.environ if base is None else base)
    for key in list(env):
        upper = key.upper()
        if upper.startswith("_PYI_") or upper.startswith("NUITKA_ONEFILE") or upper in {"_MEIPASS2", "_MEIPASS"}:
            del env[key]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        for key in list(env):
            if key.upper() == "PATH":
                entries = [p for p in env[key].split(os.pathsep) if p and not _inside(Path(p), bundle)]
                env[key] = os.pathsep.join(entries)
    if reset:
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def _process_image(pid: int) -> str:
    if os.name != "nt" or pid <= 0:
        return ""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        k.OpenProcess.restype = ctypes.c_void_p
        k.QueryFullProcessImageNameW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint)
        ]
        k.QueryFullProcessImageNameW.restype = ctypes.c_int
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k.OpenProcess(0x1000, 0, pid)
        if not handle:
            return ""
        try:
            size = ctypes.c_uint(32768)
            buf = ctypes.create_unicode_buffer(size.value)
            if k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value
        finally:
            k.CloseHandle(handle)
    except Exception:  # noqa: BLE001
        pass
    return ""


def exit_pids(target: Path) -> list[int]:
    pids = [os.getpid()]
    parent = os.getppid()
    image = _process_image(parent)
    if image:
        try:
            if os.path.normcase(str(Path(image).resolve())) == os.path.normcase(str(target.resolve())):
                pids.append(parent)
        except OSError:
            pass
    nuitka_parent = os.environ.get("NUITKA_ONEFILE_PARENT", "")
    if nuitka_parent.isdigit():
        pids.append(int(nuitka_parent))
    return list(dict.fromkeys(p for p in pids if p > 0))


HELPER = r'''$ErrorActionPreference = 'Stop'
$cfg = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__CONFIG__')) | ConvertFrom-Json
$target = [string]$cfg.target
$newFile = [string]$cfg.new
$backup = $target + '.previous'
$stagedBackup = $target + '.previous-pending'
$log = [string]$cfg.log

function Write-HelperLog([string]$message) {
    try { [IO.File]::AppendAllText($log, ([DateTime]::Now.ToString('s') + ' ' + $message + [Environment]::NewLine)) } catch { }
}

function Start-PortableProgram([string]$arguments) {
    foreach ($name in @([Environment]::GetEnvironmentVariables('Process').Keys)) {
        $n = [string]$name
        if ($n -like '_PYI_*' -or $n -like 'NUITKA_ONEFILE*' -or $n -eq '_MEIPASS2' -or $n -eq '_MEIPASS') {
            [Environment]::SetEnvironmentVariable($n, $null, 'Process')
        }
    }
    [Environment]::SetEnvironmentVariable('PYINSTALLER_RESET_ENVIRONMENT', '1', 'Process')
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $target
    $psi.WorkingDirectory = [IO.Path]::GetDirectoryName($target)
    $psi.Arguments = $arguments
    $psi.UseShellExecute = $false
    [void][Diagnostics.Process]::Start($psi)
}

try {
    [IO.File]::WriteAllText($log, '')
} catch { }

try {
    $deadline = [DateTime]::UtcNow.AddSeconds(120)
    Write-HelperLog 'Waiting for the previous program to close.'
    foreach ($id in @($cfg.pids)) {
        $proc = $null
        $proc = Get-Process -Id ([int]$id) -ErrorAction SilentlyContinue
        if ($null -ne $proc) {
            try {
                $remaining = [int][Math]::Max(0, ($deadline - [DateTime]::UtcNow).TotalMilliseconds)
                if (-not $proc.WaitForExit($remaining)) { throw "The previous program (process $id) did not close in time." }
            } finally { $proc.Dispose() }
        }
    }

    if ($newFile) {
        Write-HelperLog 'Installing the downloaded program.'
        $moved = $false
        $swapDeadline = [DateTime]::UtcNow.AddSeconds(60)
        while (-not $moved) {
            try {
                if ([IO.File]::Exists($stagedBackup)) { [IO.File]::Delete($stagedBackup) }
                [IO.File]::Move($target, $stagedBackup)
                $moved = $true
            } catch {
                if ([DateTime]::UtcNow -ge $swapDeadline) { throw }
                Start-Sleep -Milliseconds 300
            }
        }
        try {
            $installed = $false
            while (-not $installed) {
                try {
                    [IO.File]::Move($newFile, $target)
                    $installed = $true
                } catch {
                    if ([DateTime]::UtcNow -ge $swapDeadline) { throw }
                    Start-Sleep -Milliseconds 300
                }
            }
        } catch {
            if (-not [IO.File]::Exists($target)) { [IO.File]::Move($stagedBackup, $target) }
            throw
        }
        try {
            if ([IO.File]::Exists($backup)) { [IO.File]::Delete($backup) }
            [IO.File]::Move($stagedBackup, $backup)
        } catch { Write-HelperLog ('Could not finish saving the previous version: ' + $_.Exception.Message) }
    }

    Write-HelperLog 'Starting the portable program.'
    Start-PortableProgram ([string]$cfg.arguments)
    Write-HelperLog 'Portable program started.'
} catch {
    Write-HelperLog ('Restart failed: ' + $_.Exception.Message)
    try {
        if ([IO.File]::Exists($target) -and (-not $newFile -or [IO.File]::Exists($newFile))) {
            Write-HelperLog 'Reopening the previous program.'
            Start-PortableProgram ([string]$cfg.fallbackArguments)
        }
    } catch { Write-HelperLog ('Could not reopen the previous program: ' + $_.Exception.Message) }
} finally {
    try { [IO.File]::Delete($PSCommandPath) } catch { }
    try { [IO.Directory]::Delete([IO.Path]::GetDirectoryName($PSCommandPath), $false) } catch { }
}
'''


_scheduled = False


def schedule_restart(target: Path, new_file: Path | None = None, extra_args: list[str] | None = None) -> None:
    global _scheduled
    if _scheduled:
        raise RuntimeError("The program is already restarting.")
    target = Path(target).resolve()
    bundle = getattr(sys, "_MEIPASS", None)
    if _inside(target, bundle):
        raise RuntimeError("Refusing to restart from the temporary program folder.")

    fallback = restart_args([a for a in (extra_args or []) if a != "--updated"])
    arguments = restart_args(extra_args)
    local = os.environ.get("LOCALAPPDATA")
    log_dir = Path(local) / "AndroidAdwareScanner" if local else Path(tempfile.gettempdir())
    log_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "target": str(target),
        "new": str(Path(new_file).resolve()) if new_file else "",
        "pids": exit_pids(target),
        "arguments": subprocess.list2cmdline(arguments),
        "fallbackArguments": subprocess.list2cmdline(fallback),
        "log": str(log_dir / "update.log"),
    }
    encoded = base64.b64encode(json.dumps(config).encode("utf-8")).decode("ascii")
    helper_dir = Path(tempfile.mkdtemp(prefix="AAS-restart-"))
    helper = helper_dir / "restart.ps1"
    try:
        helper.write_bytes(HELPER.replace("__CONFIG__", encoded).replace("\n", "\r\n").encode("ascii"))
        system_root = Path(os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or r"C:\Windows")
        powershell = system_root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        command = [
            str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-WindowStyle", "Hidden", "-File", str(helper),
        ]
        # Give the independent helper its own hidden console. Starting Windows
        # PowerShell with no console at all can prevent the helper from running.
        flags = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        diagnostic = open(log_dir / "update-helper-output.log", "wb")
        options = dict(
            cwd=str(helper_dir),
            env=clean_environment(reset=True),
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=diagnostic,
            stderr=subprocess.STDOUT,
        )
        try:
            # Leave the old one-file process's job, if the system allows it.
            try:
                subprocess.Popen(command, creationflags=flags | 0x01000000, **options)
            except OSError as exc:
                if getattr(exc, "winerror", None) != 5 and not isinstance(exc, PermissionError):
                    raise
                subprocess.Popen(command, creationflags=flags, **options)
        finally:
            diagnostic.close()
    except Exception:
        try:
            helper.unlink(missing_ok=True)
            helper_dir.rmdir()
        except OSError:
            pass
        raise
    _scheduled = True
