"""Entry point. Works from any working directory and as a frozen exe."""

from __future__ import annotations

import argparse
import atexit
import logging
import os
import sys
import traceback
from pathlib import Path

# Allow `python -m adware_scanner` from the repo without installing the package.
SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Portable Android adware scanner")
    parser.add_argument("--launched-from-toolkit", action="store_true", help="Mark that a toolkit launcher started this program")
    parser.add_argument("--no-self-update", action="store_true", help="Do not update this program; the Toolkit manages its updates")
    parser.add_argument("--demo", action="store_true", help="Show a sample scan without a phone")
    parser.add_argument("--skip-prereq", action="store_true", help="Skip the launch-time driver check")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--check-prereqs", action="store_true", help="Print prerequisite status and exit")
    parser.add_argument("--report-dir", default="", help="Folder where scan reports are saved")
    parser.add_argument("--user-desktop", default="", help="Desktop folder of the signed-in user")
    parser.add_argument("--updated", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


import threading

_cleanup_lock = threading.Lock()
_cleanup_done = False


def stop_adb_server() -> None:
    """Finish ADB cleanup once, before the one-file process and its extraction folder go away."""
    global _cleanup_done
    with _cleanup_lock:
        if _cleanup_done:
            return
        _cleanup_done = True
        # Leave the extraction folder so neither this process nor a helper holds it open.
        try:
            from adware_scanner.relaunch import original_executable
            if getattr(sys, "frozen", False):
                os.chdir(original_executable().parent)
        except Exception:  # noqa: BLE001
            pass
        _stop_adb_server()


def _stop_adb_server() -> None:
    """Stop the ADB server started from the bundled tools so it cannot keep the temporary program folder locked."""
    try:
        import subprocess

        from adware_scanner.paths import adb_executable
        from adware_scanner.relaunch import clean_environment

        adb = adb_executable()
        if not adb.is_absolute() or not adb.exists():
            return
        subprocess.run(
            [str(adb), "kill-server"],
            capture_output=True,
            timeout=10,
            cwd=str(adb.parent),
            env=clean_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
    except Exception:  # noqa: BLE001
        pass
    if os.name == "nt":
        # A server left over from this program's own extracted copy keeps the folder locked.
        try:
            import subprocess

            bundle = getattr(sys, "_MEIPASS", "")
            if bundle:
                script = (
                    "Get-CimInstance Win32_Process -Filter \"Name='adb.exe'\" | Where-Object { $_.ExecutablePath -and "
                    "$_.ExecutablePath.StartsWith($env:AAS_BUNDLE, [StringComparison]::OrdinalIgnoreCase) } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
                )
                from adware_scanner.relaunch import clean_environment

                env = clean_environment()
                env["AAS_BUNDLE"] = str(bundle)
                subprocess.run(
                    [str(Path(os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                    capture_output=True,
                    timeout=15,
                    env=env,
                    cwd=os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or None,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        except Exception:  # noqa: BLE001
            pass


def _show_error(message: str) -> None:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        from adware_scanner.gui.branding import install_branding, set_app_user_model_id

        if QApplication.instance() is None:
            set_app_user_model_id()
        app = QApplication.instance() or QApplication(sys.argv)
        install_branding(app)
        QMessageBox.warning(None, "Android Adware Scanner", message)
        del app
    except Exception:  # noqa: BLE001
        try:
            print(message)
        except Exception:  # noqa: BLE001
            pass


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    from adware_scanner.relaunch import NO_SELF_UPDATE_ENV, set_launch_args

    if os.environ.get(NO_SELF_UPDATE_ENV, "").strip().lower() in {"1", "true", "yes"}:
        args.no_self_update = True
    if args.launched_from_toolkit or args.no_self_update:
        args.no_self_update = True
    set_launch_args(args)
    # Never depend on the caller's working directory.
    try:
        os.chdir(Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT)
    except OSError:
        pass

    from adware_scanner.logging_setup import setup_logging
    from adware_scanner.paths import set_report_dir
    from adware_scanner.version import VERSION

    if args.user_desktop:
        os.environ["GS_USER_DESKTOP"] = args.user_desktop
    if args.report_dir:
        set_report_dir(args.report_dir)

    setup_logging(launched_from_toolkit=args.launched_from_toolkit)
    logging.info("Version %s", VERSION)
    atexit.register(stop_adb_server)
    if args.version:
        print(VERSION)
        return 0
    if args.check_prereqs:
        from adware_scanner.prerequisites import run_prerequisite_check

        report = run_prerequisite_check()
        for item in report.items:
            print(f"{'OK' if item.ok else 'MISSING'}\t{item.title}\t{item.detail}")
        return 0 if report.adb_ok else 2

    from PySide6.QtWidgets import QApplication, QMessageBox

    from adware_scanner.gui.main_window import MainWindow
    from adware_scanner.gui.window_fit import fit_to_work_area
    from adware_scanner.gui.prereq_dialog import PrerequisiteDialog
    from adware_scanner.gui.styles import APP_STYLESHEET
    from adware_scanner.prerequisites import relaunch_self, run_prerequisite_check

    from adware_scanner.gui.branding import install_branding, set_app_user_model_id

    set_app_user_model_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Android Adware Scanner")
    app.setStyleSheet(APP_STYLESHEET)
    install_branding(app)
    app.aboutToQuit.connect(stop_adb_server)

    from adware_scanner.gui.progress_panel import StartupProgress, run_background
    from adware_scanner.progress import tracker

    startup = None
    if not args.skip_prereq and not args.demo:
        tracker.begin("Checking PC prerequisites", "Checking ADB and USB drivers…")
        startup = StartupProgress()
        fit_to_work_area(startup)
        startup.show()
        try:
            report = run_background(run_prerequisite_check, owner=startup)
        except BaseException:
            startup.close()
            raise
        tracker.finish("Driver check complete")
        startup.hide()
        needs_dialog = (not report.adb_ok) or bool(report.missing_drivers)
        if needs_dialog:
            dialog = PrerequisiteDialog(allow_skip=True, initial_report=report)
            fit_to_work_area(dialog)
            dialog.exec()
            if dialog.installed:
                relaunch_self(
                    [flag for flag, on in (("--launched-from-toolkit", args.launched_from_toolkit),) if on]
                )
                return 0
            if not dialog.report.adb_ok and not dialog.skipped:
                QMessageBox.critical(None, "ADB missing", "Bundled ADB is required to scan a phone.")
                return 2

    window = MainWindow(demo=args.demo, launched_from_toolkit=args.launched_from_toolkit)
    fit_to_work_area(window)
    window.show()
    if startup is not None:
        startup.close()
    logging.info("Main window shown")
    return app.exec()


def run(argv: list[str] | None = None) -> int:
    try:
        return main(argv)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - show a friendly message instead of a crash dialog
        detail = "".join(traceback.format_exception(exc))
        try:
            logging.error("Unhandled error:\n%s", detail)
            log_hint = ""
            from adware_scanner.paths import log_file

            log_hint = f"\n\nDetails were saved to:\n{log_file()}"
        except Exception:  # noqa: BLE001
            log_hint = ""
        _show_error(
            "The Android Adware Scanner ran into a problem and had to stop.\n\n"
            f"{exc}{log_hint}\n\nNothing on the phone was changed."
        )
        return 1
    finally:
        stop_adb_server()


if __name__ == "__main__":
    raise SystemExit(run())
