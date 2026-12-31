"""Launch-time PC prerequisites dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ..prerequisites import (
    PrerequisiteReport,
    install_missing_drivers,
    run_prerequisite_check,
)


class InstallWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(self, report: PrerequisiteReport):
        super().__init__()
        self.report = report

    def run(self) -> None:
        try:
            messages = install_missing_drivers(self.report, progress=self.progress.emit)
            self.finished_ok.emit(messages)
        except Exception as exc:  # noqa: BLE001 - show any install failure to the tech
            self.failed.emit(str(exc))


class PrerequisiteDialog(QDialog):
    def __init__(self, parent=None, allow_skip: bool = True):
        super().__init__(parent)
        self.setWindowTitle("PC prerequisites")
        self.resize(640, 420)
        self.setMinimumSize(520, 360)
        self.report = run_prerequisite_check()
        self.skipped = False
        self.installed = False
        self.worker: InstallWorker | None = None

        layout = QVBoxLayout(self)
        intro = QLabel(
            "This repair PC needs working ADB and the official USB drivers phones use. "
            "The scanner itself stays portable. Only missing drivers are installed on the PC."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(12)
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        self.install_btn = QPushButton("Download and install missing drivers")
        self.skip_btn = QPushButton("Skip driver install")
        self.skip_btn.setObjectName("Secondary")
        self.continue_btn = QPushButton("Continue")
        self.recheck_btn = QPushButton("Recheck")
        self.recheck_btn.setObjectName("Secondary")
        buttons.addWidget(self.recheck_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.skip_btn)
        buttons.addWidget(self.install_btn)
        buttons.addWidget(self.continue_btn)
        layout.addLayout(buttons)

        self.install_btn.clicked.connect(self._install)
        self.skip_btn.clicked.connect(self._skip)
        self.continue_btn.clicked.connect(self.accept)
        self.recheck_btn.clicked.connect(self.refresh)
        self.skip_btn.setVisible(allow_skip)
        self.refresh()

    def refresh(self) -> None:
        self.report = run_prerequisite_check()
        self.list.clear()
        for item in self.report.items:
            mark = "OK" if item.ok else "MISSING"
            row = QListWidgetItem(f"[{mark}] {item.title} — {item.detail}")
            if not item.ok:
                row.setForeground(Qt.darkRed)
            self.list.addItem(row)
        missing = self.report.missing_drivers
        self.progress.setRange(0, 1)
        self.progress.setValue(1 if not missing and self.report.adb_ok else 0)
        self.install_btn.setEnabled(bool(missing) and self.report.adb_ok)
        if not self.report.adb_ok:
            self.status.setText("Bundled ADB is missing or will not start. Re-download the portable program.")
            self.continue_btn.setEnabled(False)
        elif missing:
            self.status.setText(
                "Some USB drivers are missing. Install them now, or skip if this PC already talks to the phones you service."
            )
            self.continue_btn.setEnabled(True)
        else:
            self.status.setText("This PC has the ADB tools and USB drivers the scanner needs.")
            self.continue_btn.setEnabled(True)
            self.install_btn.setEnabled(False)

    def _skip(self) -> None:
        self.skipped = True
        self.accept()

    def _install(self) -> None:
        self.install_btn.setEnabled(False)
        self.skip_btn.setEnabled(False)
        self.continue_btn.setEnabled(False)
        self.progress.setRange(0, 0)
        self.status.setText("Downloading and installing the missing drivers...")
        self.worker = InstallWorker(self.report)
        self.worker.progress.connect(self.status.setText)
        self.worker.finished_ok.connect(self._install_done)
        self.worker.failed.connect(self._install_failed)
        self.worker.start()

    def _install_done(self, messages: list) -> None:
        self.installed = True
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        QMessageBox.information(
            self,
            "Drivers installed",
            "Driver installation finished.\n\n" + "\n".join(messages) + "\n\nThe program will close and reopen.",
        )
        self.accept()

    def _install_failed(self, message: str) -> None:
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        QMessageBox.warning(self, "Driver install failed", message)
        self.skip_btn.setEnabled(True)
        self.refresh()
