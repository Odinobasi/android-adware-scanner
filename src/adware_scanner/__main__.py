"""Entry point. Works from any working directory and as a frozen exe."""

from __future__ import annotations

import argparse
import logging
import os
import sys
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
    parser.add_argument("--demo", action="store_true", help="Show a sample scan without a phone")
    parser.add_argument("--skip-prereq", action="store_true", help="Skip the launch-time driver check")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--check-prereqs", action="store_true", help="Print prerequisite status and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # Never depend on the caller's working directory.
    try:
        os.chdir(Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT)
    except OSError:
        pass

    from adware_scanner.logging_setup import setup_logging
    from adware_scanner.version import VERSION

    setup_logging(launched_from_toolkit=args.launched_from_toolkit)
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
    from adware_scanner.gui.prereq_dialog import PrerequisiteDialog
    from adware_scanner.gui.styles import APP_STYLESHEET
    from adware_scanner.prerequisites import relaunch_self, run_prerequisite_check

    app = QApplication(sys.argv)
    app.setApplicationName("Android Adware Scanner")
    app.setStyleSheet(APP_STYLESHEET)

    if not args.skip_prereq and not args.demo:
        report = run_prerequisite_check()
        needs_dialog = (not report.adb_ok) or bool(report.missing_drivers)
        if needs_dialog:
            dialog = PrerequisiteDialog(allow_skip=True)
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
    window.show()
    logging.info("Main window shown")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
