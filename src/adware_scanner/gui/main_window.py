"""Main resizable window: checklist, scan results, removal, and reports."""

from __future__ import annotations

import logging
import threading
import os
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QColor
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..adb_client import AdbClient, AdbError
from ..checklist import BRAND_PATHS, evaluate_checklist
from ..demo import demo_scan
from ..device import connection_message, enrich_device, list_devices
from ..lists import PackageLists
from ..models import DeviceInfo, RemovalActionResult, ScanResult, ScoredApp
from ..paths import app_dir, resource_path
from ..removal import (
    disable_user,
    force_stop,
    is_system_critical,
    revoke_overlay,
    uninstall_package,
)
from ..report import build_session, save_report
from ..scanner import scan_device
from ..updater import apply_windows_update, check_for_update, is_newer
from ..relaunch import self_update_disabled
from ..version import APP_NAME, VERSION
from .prereq_dialog import PrerequisiteDialog
from .progress_panel import ProgressPanel, is_busy, run_background
from .window_fit import fit_to_work_area
from ..progress import clean, tracker

RISK_COLORS = {
    "High": QColor("#FF6B63"),
    "Medium": QColor("#E8B53A"),
    "Low": QColor("#8FC1F0"),
    "Clean": QColor("#5FD27E"),
}


class ScanWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: AdbClient, lists: PackageLists, serial: str | None, lock=None):
        super().__init__()
        self.adb = adb
        self.lists = lists
        self.serial = serial
        self.lock = lock or threading.RLock()

    def run(self) -> None:
        try:
            with self.lock:
                result = scan_device(self.adb, self.lists, serial=self.serial, progress=self.progress.emit)
            self.finished_ok.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class DetailsDialog(QDialog):
    def __init__(self, app: ScoredApp, parent=None):
        super().__init__(parent)
        rec = app.record
        self.setWindowTitle(rec.label or rec.package)
        self.resize(640, 520)
        layout = QVBoxLayout(self)
        text = QTextEdit()
        text.setReadOnly(True)
        reasons = "\n".join(f"• {r.text}" for r in app.reasons)
        perms = ", ".join(rec.granted_permissions) or "(none listed)"
        requested = ", ".join(rec.requested_permissions) or "(none listed)"
        text.setPlainText(
            f"App: {rec.label}\n"
            f"Package: {rec.package}\n"
            f"Version: {rec.version_name} ({rec.version_code})\n"
            f"Risk: {app.risk}  Score: {app.score}\n"
            f"Install source: {rec.installer or 'unknown / sideloaded'}\n"
            f"First install: {rec.first_install}\n"
            f"Last update: {rec.last_update}\n"
            f"Launcher icon: {'yes' if rec.has_launcher and not rec.hidden else 'hidden / none'}\n"
            f"Overlay allowed: {rec.overlay_allowed}\n"
            f"Accessibility enabled: {rec.accessibility_enabled}\n"
            f"Device admin: {rec.device_admin}\n"
            f"Notification listener: {rec.notification_listener}\n"
            f"Usage access: {rec.usage_access}\n"
            f"Default launcher: {rec.is_default_launcher}\n"
            f"Default browser: {rec.is_default_browser}\n"
            f"VPN service: {rec.vpn_service}\n"
            f"Battery exemption: {rec.battery_exempt}\n\n"
            f"Reasons:\n{reasons}\n\n"
            f"Granted permissions:\n{perms}\n\n"
            f"Requested permissions:\n{requested}\n"
        )
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    poll_ready = Signal(object)

    def __init__(self, demo: bool = False, launched_from_toolkit: bool = False):
        super().__init__()
        self.demo = demo
        self.launched_from_toolkit = launched_from_toolkit
        self.adb = AdbClient()
        self.lists = PackageLists()
        self.scan: ScanResult | None = None
        self.removals: list[RemovalActionResult] = []
        self.devices: list[DeviceInfo] = []
        self.scan_worker: ScanWorker | None = None
        self.auto_scan_armed = True
        self._scanned_serial: str | None = None

        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.resize(1180, 760)
        self.setMinimumSize(760, 480)
        self._update_started = False
        self._scanning = False
        self._closed = False
        self._polling = False
        self._poll_generation = 0
        self._adb_lock = threading.RLock()

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("Header")
        header.setMinimumHeight(72)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 10, 16, 10)
        titles = QVBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("Title")
        subtitle = QLabel("Portable USB scan for adware and pop-up apps  ·  no phone install required")
        subtitle.setObjectName("Subtitle")
        if launched_from_toolkit:
            subtitle.setText(subtitle.text() + "  ·  launched from toolkit")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        try:
            from PySide6.QtGui import QPixmap
            logo_pixmap = QPixmap(str(resource_path("data", "GeekSquad-Logo.png")))
            if not logo_pixmap.isNull():
                logo = QLabel()
                logo.setPixmap(logo_pixmap.scaled(84, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                header_layout.addWidget(logo)
                header_layout.addSpacing(8)
        except Exception:  # noqa: BLE001
            logging.debug("Could not show the header logo", exc_info=True)
        header_layout.addLayout(titles, 1)
        self.refresh_btn = QPushButton("Refresh")
        self.prereq_btn = QPushButton("Check / Install PC prerequisites")
        self.pdf_btn = QPushButton("Open full PDF guide")
        header_layout.addWidget(self.refresh_btn)
        header_layout.addWidget(self.prereq_btn)
        header_layout.addWidget(self.pdf_btn)
        layout.addWidget(header)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 12, 12, 12)

        device_row = QHBoxLayout()
        device_row.addWidget(QLabel("Phone:"))
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(280)
        device_row.addWidget(self.device_combo, 1)
        self.device_status = QLabel("Looking for a phone…")
        self.device_status.setWordWrap(True)
        device_row.addWidget(self.device_status, 2)
        body_layout.addLayout(device_row)

        self.stack = QStackedWidget()
        self.checklist_page = self._build_checklist_page()
        self.results_page = self._build_results_page()
        self.stack.addWidget(self.checklist_page)
        self.stack.addWidget(self.results_page)
        body_layout.addWidget(self.stack, 1)
        layout.addWidget(body, 1)
        self.progress_panel = ProgressPanel()
        layout.addWidget(self.progress_panel)

        self.statusBar().showMessage("Ready")
        self.refresh_btn.clicked.connect(self.refresh_all)
        self.prereq_btn.clicked.connect(self.open_prerequisites)
        self.pdf_btn.clicked.connect(self.open_pdf)
        self.device_combo.currentIndexChanged.connect(self._device_changed)

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(2000)
        self.poll_timer.timeout.connect(self._periodic_poll)
        self.poll_ready.connect(self._async_poll_ready)
        self.poll_timer.start()

        QTimer.singleShot(200, self._startup)

    def _bg(self, func, start: float | None = None, end: float | None = None):
        def work():
            if start is None:
                return func()
            with tracker.scope(start, end if end is not None else start):
                return func()
        return run_background(work, owner=self)

    def _locked(self, func):
        def work():
            with self._adb_lock:
                return func()
        return work

    def _build_checklist_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        heading = QLabel("Set up the phone")
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        layout.addWidget(heading)
        intro = QLabel(
            "Follow these steps. Check marks appear automatically when the program can see each stage. "
            "The full PDF guide has the same steps with more detail."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        brand_row = QHBoxLayout()
        brand_row.addWidget(QLabel("Phone brand:"))
        self.brand_combo = QComboBox()
        self.brand_combo.addItems(list(BRAND_PATHS.keys()))
        brand_row.addWidget(self.brand_combo)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        self.brand_notes = QLabel("")
        self.brand_notes.setWordWrap(True)
        layout.addWidget(self.brand_notes)
        self.brand_combo.currentTextChanged.connect(self._update_brand_notes)
        self._update_brand_notes(self.brand_combo.currentText())

        self.step_labels: list[QLabel] = []
        for _ in range(5):
            label = QLabel("")
            label.setWordWrap(True)
            label.setStyleSheet("background: #1C1C1C; color: #E6E6E6; border: 1px solid #2C2C2C; border-radius: 6px; padding: 10px;")
            self.step_labels.append(label)
            layout.addWidget(label)

        options = QHBoxLayout()
        self.auto_scan_box = QCheckBox("Auto-scan when the phone is authorized")
        self.auto_scan_box.setChecked(True)
        options.addWidget(self.auto_scan_box)
        self.pdf_link = QLabel('<a href="pdf" style="color: #F58025;">Open full PDF guide</a>')
        self.pdf_link.setTextFormat(Qt.RichText)
        self.pdf_link.setOpenExternalLinks(False)
        self.pdf_link.linkActivated.connect(lambda _: self.open_pdf())
        options.addWidget(self.pdf_link)
        options.addStretch(1)
        layout.addLayout(options)

        self.scan_btn = QPushButton("Scan Phone")
        self.scan_btn.setObjectName("ScanButton")
        self.scan_btn.setEnabled(False)
        self.scan_btn.clicked.connect(self.start_scan)
        layout.addWidget(self.scan_btn)
        layout.addStretch(1)
        return page

    def _build_results_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.summary = QLabel("Scan results")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        splitter = QSplitter(Qt.Horizontal)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["", "Risk", "App", "Package", "Version", "Install source", "Installed", "Score"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeToContents)
        header.setMinimumSectionSize(56)
        self.table.setColumnWidth(2, 170)
        self.table.setColumnWidth(3, 210)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._show_selected_details)
        splitter.addWidget(self.table)

        self.details = QTextEdit()
        self.details.setReadOnly(True)
        splitter.addWidget(self.details)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([860, 360])
        layout.addWidget(splitter, 1)

        actions = QHBoxLayout()
        self.select_flagged_btn = QPushButton("Select High/Medium")
        self.details_btn = QPushButton("Open details")
        self.remove_btn = QPushButton("Remove selected")
        self.remove_btn.setObjectName("Danger")
        self.force_btn = QPushButton("Force stop")
        self.overlay_btn = QPushButton("Revoke overlay permission")
        self.disable_btn = QPushButton("Disable if uninstall fails")
        self.report_btn = QPushButton("Save report")
        self.end_btn = QPushButton("End session")
        self.end_btn.setObjectName("Secondary")
        for btn in (
            self.select_flagged_btn,
            self.details_btn,
            self.remove_btn,
            self.force_btn,
            self.overlay_btn,
            self.disable_btn,
            self.report_btn,
            self.end_btn,
        ):
            actions.addWidget(btn)
        layout.addLayout(actions)

        self.select_flagged_btn.clicked.connect(self.select_flagged)
        self.details_btn.clicked.connect(self.open_details)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.force_btn.clicked.connect(lambda: self._soft_action("force"))
        self.overlay_btn.clicked.connect(lambda: self._soft_action("overlay"))
        self.disable_btn.clicked.connect(lambda: self._soft_action("disable"))
        self.report_btn.clicked.connect(self.save_session_report)
        self.end_btn.clicked.connect(self.end_session)
        return page

    def _refresh_lists(self, start: float, end: float):
        tracker.update("Refreshing the adware lists from the online update server…", start, start)
        return self._bg(self.lists.refresh_from_github, start, end)

    def _startup(self) -> None:
        if self._closed:
            return
        tracker.begin("Starting", "Starting Android Adware Scanner…")
        try:
            try:
                self._refresh_lists(0, 20)
            except Exception as exc:  # noqa: BLE001
                logging.info("List refresh skipped: %s", exc)
            if self._check_updates(silent=True):
                return
            if self.demo:
                self._show_demo()
                return
            tracker.update("Starting ADB and looking for a phone…", 55, 55)
            self._poll(55, 100)
            ready = [d for d in self.devices if d.state == "device"]
            if ready:
                self.stack.setCurrentWidget(self.results_page)
                tracker.finish("Phone connected")
                if self.auto_scan_box.isChecked():
                    self.start_scan()
            else:
                self.stack.setCurrentWidget(self.checklist_page)
                if not self.devices:
                    self.device_status.setText("No phone connected. Connect a phone with a data USB cable when you are ready.")
                    self.statusBar().showMessage("No phone connected")
                    tracker.finish("No phone connected. Connect a phone when you are ready.")
                else:
                    tracker.finish("Waiting for the phone to be ready: " + connection_message(self.devices))
        except Exception as exc:  # noqa: BLE001
            logging.exception("Startup failed")
            tracker.finish(f"Startup did not finish: {exc}", success=False)

    def _update_brand_notes(self, brand: str) -> None:
        notes = BRAND_PATHS.get(brand, [])
        self.brand_notes.setText(" ".join(notes))

    def selected_serial(self) -> str | None:
        data = self.device_combo.currentData()
        return str(data) if data else None

    def _collect_devices(self, current: str | None) -> dict:
        with self._adb_lock:
            error = ""
            try:
                devices = list_devices(self.adb)
            except Exception as exc:  # noqa: BLE001 - a missing phone or ADB problem must not crash the window
                error = str(exc)
                devices = []
            serial = current if current and any(d.serial == current for d in devices) else None
            if serial is None and devices:
                serial = devices[0].serial
            chosen = next((d for d in devices if d.serial == serial), None)
            if chosen and chosen.state == "device":
                try:
                    enrich_device(self.adb, chosen)
                except Exception as exc:  # noqa: BLE001
                    logging.info("Could not read phone information: %s", exc)
            return {"devices": devices, "error": error, "serial": serial}

    def poll_devices(self) -> None:
        if self.demo or self._closed or self._scanning or is_busy():
            return
        tracker.begin("Checking phone connection", "Starting ADB and looking for a phone…")
        self._poll(0, 100)
        if not self._scanning:
            if self.devices:
                chosen = next((d for d in self.devices if d.serial == self.selected_serial()), None)
                if chosen and chosen.state == "device":
                    tracker.finish("Phone connected")
                else:
                    tracker.finish("Waiting for the phone: " + connection_message(self.devices))
            else:
                tracker.finish("No phone connected")

    def _poll(self, start: float, end: float) -> None:
        self._poll_generation += 1
        current = self.selected_serial()
        data = self._bg(lambda: self._collect_devices(current), start, end)
        self._show_devices(data)

    def _periodic_poll(self) -> None:
        """Background connection check that leaves the controls and the last result alone."""
        if self.demo or self._closed or self._scanning or self._polling or is_busy() or self._update_started:
            return
        if QApplication.activeModalWidget() is not None:
            return
        self._polling = True
        generation = self._poll_generation
        current = self.selected_serial()

        def work() -> None:
            data = {"devices": [], "error": "", "serial": current}
            try:
                with tracker.mute(True):
                    data = self._collect_devices(current)
            except Exception as exc:  # noqa: BLE001
                data["error"] = str(exc)
            data["generation"] = generation
            try:
                self.poll_ready.emit(data)
            except RuntimeError:
                pass

        threading.Thread(target=work, name="phone-poll", daemon=True).start()

    def _async_poll_ready(self, data) -> None:
        self._polling = False
        if self._closed or self._scanning or is_busy() or self._update_started:
            return
        if data.get("generation") != self._poll_generation:
            return
        self._show_devices(data)

    def _show_devices(self, data: dict) -> None:
        self.devices = data["devices"]
        if data.get("error"):
            self.device_status.setText(f"No phone connected. {data['error']}")
        current = data.get("serial") or self.selected_serial()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        if not self.devices:
            self.device_combo.addItem("No phone connected", "")
        for device in self.devices:
            label = f"{device.serial}  [{device.state}]"
            if device.model:
                label = f"{device.model}  {label}"
            self.device_combo.addItem(label, device.serial)
        if current:
            index = self.device_combo.findData(current)
            if index >= 0:
                self.device_combo.setCurrentIndex(index)
        self.device_combo.blockSignals(False)

        serial = self.selected_serial()
        chosen = next((d for d in self.devices if d.serial == serial), None)
        if chosen and chosen.state == "device":
            self.device_status.setText(
                f"{chosen.manufacturer} {chosen.model}  ·  Android {chosen.android_version}  ·  serial {chosen.serial}"
            )
        elif not data.get("error"):
            self.device_status.setText(connection_message(self.devices))

        steps = evaluate_checklist(self.devices, serial)
        for label, step in zip(self.step_labels, steps):
            mark = "☑" if step.done else "☐"
            label.setText(f"{mark}  {step.title}\n{step.detail}")

        authorized = bool(chosen and chosen.state == "device")
        self.scan_btn.setEnabled(authorized and not self._scanning)
        if authorized and self.stack.currentWidget() is self.checklist_page:
            if self.auto_scan_box.isChecked() and self.auto_scan_armed and chosen.serial != self._scanned_serial:
                # Start after the current startup/refresh operation has finished its own progress.
                if is_busy():
                    return
                self._pending_auto_scan = True
                QTimer.singleShot(0, self._auto_scan)

    def _auto_scan(self) -> None:
        if not getattr(self, "_pending_auto_scan", False):
            return
        if self._closed or self._scanning:
            self._pending_auto_scan = False
            return
        if is_busy():
            QTimer.singleShot(100, self._auto_scan)
            return
        self._pending_auto_scan = False
        serial = self.selected_serial()
        chosen = next((d for d in self.devices if d.serial == serial), None)
        if (
            chosen and chosen.state == "device" and self.stack.currentWidget() is self.checklist_page
            and self.auto_scan_box.isChecked() and self.auto_scan_armed and chosen.serial != self._scanned_serial
        ):
            self.start_scan()

    def _device_changed(self) -> None:
        self.poll_devices()

    def refresh_all(self) -> None:
        if self._closed or self._scanning or is_busy():
            return
        self.statusBar().showMessage("Refreshing lists and checking for updates…")
        tracker.begin("Refreshing", "Refreshing the adware lists…")
        try:
            ok, message = self._refresh_lists(0, 20)
        except Exception as exc:  # noqa: BLE001
            message = f"Could not refresh lists ({exc})."
        message = clean(message)
        self.statusBar().showMessage(message)
        if self._check_updates(silent=False):
            return
        if self.demo:
            self._show_demo()
            return
        tracker.update("Starting ADB and looking for a phone…", 55, 55)
        self._poll(55, 100)
        chosen = next((d for d in self.devices if d.serial == self.selected_serial()), None)
        if chosen and chosen.state == "device" and self.stack.currentWidget() is self.results_page:
            self.start_scan()
        elif self.devices:
            tracker.finish("Refresh complete. " + connection_message(self.devices))
        else:
            tracker.finish("Refresh complete. No phone connected.")

    def _check_updates(self, silent: bool) -> bool:
        """Install a newer version automatically and reopen. Returns True when an update restart started."""
        if self.launched_from_toolkit or self_update_disabled():
            tracker.update("Continuing with the current version", 55, 55, 1, 1)
            self.statusBar().showMessage("The Toolkit checks for updates to this program when it opens it.")
            return False
        tracker.update("Checking the online update server for updates…", 20, 25)
        if self._update_started or "--updated" in __import__("sys").argv:
            tracker.update("Continuing with the current version", 55, 55, 1, 1)
            return False
        try:
            info = self._bg(check_for_update)
        except Exception as exc:  # noqa: BLE001
            logging.info("Update check skipped: %s", exc)
            tracker.update("Update check skipped", 55, 55, 1, 1)
            return False
        if not info.newer or not is_newer(info.latest, VERSION):
            tracker.update("Program is up to date", 55, 55, 1, 1)
            if not silent:
                QMessageBox.information(self, "Updates", f"This program is up to date (version {VERSION}).")
            return False
        self.statusBar().showMessage(f"Installing version {info.latest} from the online update server...")
        tracker.begin("Updating", f"Downloading version {info.latest} from the online update server…")
        try:
            self._bg(lambda: apply_windows_update(info.download_url, info))
        except Exception as exc:  # noqa: BLE001
            logging.warning("Automatic update failed: %s", exc)
            tracker.begin("Continuing", "Update could not be installed. Continuing with this version.")
            tracker.update("Update could not be installed. Continuing with this version.", 55, 55, 1, 1)
            if not silent:
                QMessageBox.warning(
                    self,
                    "Update",
                    "The update could not be installed automatically. The program will keep using this version.",
                )
            return False
        self._update_started = True
        tracker.finish("Update downloaded. Closing and reopening the updated program…")
        self.close()
        return True

    def start_scan(self) -> None:
        if self._closed or self._scanning or is_busy():
            return
        if self.demo:
            self._show_demo()
            return
        self._pending_auto_scan = False
        serial = self.selected_serial()
        chosen = next((d for d in self.devices if d.serial == serial), None)
        if not chosen or chosen.state != "device":
            QMessageBox.information(self, "Scan Phone", connection_message(self.devices))
            return
        self._scanning = True
        self._poll_generation += 1
        self.scan_btn.setEnabled(False)
        self._set_scan_controls(False)
        self.statusBar().showMessage("Scanning phone…")
        tracker.begin("Scanning phone", "Checking device connection…")
        self.scan_worker = ScanWorker(self.adb, self.lists, serial, lock=self._adb_lock)
        self.scan_worker.progress.connect(lambda message: self.statusBar().showMessage(clean(message)))
        self.scan_worker.finished_ok.connect(self._apply_scan)
        self.scan_worker.failed.connect(self._scan_failed)
        self.scan_worker.start()

    def _set_scan_controls(self, enabled: bool) -> None:
        for widget in (self.refresh_btn, self.prereq_btn, self.device_combo):
            widget.setEnabled(enabled)

    def _scan_failed(self, message: str) -> None:
        self._scanning = False
        self._set_scan_controls(True)
        self.scan_btn.setEnabled(True)
        self.statusBar().showMessage("Scan failed")
        message = clean(message)
        tracker.finish(f"Scan failed: {message}", success=False)
        QMessageBox.warning(self, "Scan failed", message)
        self.stack.setCurrentWidget(self.checklist_page)

    def _show_demo(self) -> None:
        tracker.begin("Demo scan", "Loading sample scan…")
        result = demo_scan(self.lists)
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self.device_combo.addItem(result.device.display_name, result.device.serial)
        self.device_combo.blockSignals(False)
        self.device_status.setText(
            f"{result.device.manufacturer} {result.device.model}  ·  "
            f"{'Android'} {result.device.android_version}  ·  serial {result.device.serial}"
        )
        self._apply_scan(result)

    def _apply_scan(self, result: ScanResult) -> None:
        self.scan = result
        self._scanned_serial = result.device.serial
        self.stack.setCurrentWidget(self.results_page)
        ranked = result.ranked()
        counts = {"High": 0, "Medium": 0, "Low": 0, "Clean": 0}
        for app in ranked:
            counts[app.risk] = counts.get(app.risk, 0) + 1
        self.summary.setText(
            f"{result.device.manufacturer} {result.device.model}  ·  Android {result.device.android_version}  ·  "
            f"{len(ranked)} user apps  ·  {counts['High']} High, {counts['Medium']} Medium, "
            f"{counts['Low']} Low, {counts['Clean']} Clean  ·  list: {clean(result.list_source)}"
        )
        self.table.setRowCount(len(ranked))
        for row, app in enumerate(ranked):
            rec = app.record
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if app.risk in {"High", "Medium"} else Qt.Unchecked)
            self.table.setItem(row, 0, check)
            values = [
                app.risk,
                rec.label or rec.package,
                rec.package,
                rec.version_name,
                rec.installer or "unknown",
                rec.first_install,
                str(app.score),
            ]
            for col, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                if col == 1:
                    item.setForeground(RISK_COLORS.get(app.risk, QColor("#E6E6E6")))
                if app.recent_install:
                    item.setBackground(QColor("#30271D"))
                self.table.setItem(row, col, item)
            self.table.item(row, 0).setData(Qt.UserRole, app)
        if ranked:
            self.table.selectRow(0)
        self._scanning = False
        self._set_scan_controls(True)
        self.statusBar().showMessage("Scan complete")
        self.scan_btn.setEnabled(True)
        tracker.begin("Displaying results") if not tracker.snapshot().active else None
        tracker.finish(f"Scan complete — {len(ranked)}/{len(ranked)} packages scanned")

    def _selected_apps(self, checked_only: bool = False) -> list[ScoredApp]:
        apps: list[ScoredApp] = []
        if checked_only:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item and item.checkState() == Qt.Checked:
                    apps.append(item.data(Qt.UserRole))
            return apps
        rows = {idx.row() for idx in self.table.selectedIndexes()}
        for row in rows:
            item = self.table.item(row, 0)
            if item:
                apps.append(item.data(Qt.UserRole))
        return apps

    def _show_selected_details(self) -> None:
        apps = self._selected_apps()
        if not apps:
            return
        app = apps[0]
        rec = app.record
        reasons = "\n".join(f"• {r.text}" for r in app.reasons)
        self.details.setPlainText(
            f"{rec.label}\n{rec.package}\nRisk {app.risk}  score {app.score}\n"
            f"Version {rec.version_name}\nInstaller {rec.installer or 'unknown'}\n"
            f"Installed {rec.first_install}\nUpdated {rec.last_update}\n\n{reasons}"
        )

    def select_flagged(self) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            app = item.data(Qt.UserRole)
            item.setCheckState(Qt.Checked if app.risk in {"High", "Medium"} else Qt.Unchecked)

    def open_details(self) -> None:
        apps = self._selected_apps()
        if not apps:
            QMessageBox.information(self, "Details", "Select an app first.")
            return
        DetailsDialog(apps[0], self).exec()

    def remove_selected(self) -> None:
        if self._scanning or is_busy():
            return
        apps = self._selected_apps(checked_only=True)
        if not apps:
            QMessageBox.information(self, "Remove", "Check one or more apps first.")
            return
        critical = [a.record.package for a in apps if is_system_critical(a.record.package, a.record)]
        warning = "Remove these apps from the phone?\n\n" + "\n".join(a.record.package for a in apps)
        if critical:
            warning += (
                "\n\nWARNING: some selected packages look system-critical:\n"
                + "\n".join(critical)
                + "\nOnly continue if you are sure."
            )
        if QMessageBox.question(self, "Confirm removal", warning) != QMessageBox.Yes:
            return
        if self.demo:
            for app in apps:
                self.removals.append(
                    RemovalActionResult(app.record.package, "uninstall", True, "Demo mode: not removed.", "demo")
                )
            QMessageBox.information(self, "Remove", "Demo mode does not change a phone.")
            return
        lines = []
        failed = []
        results = self._run_app_actions(apps, "Removing", lambda app: uninstall_package(self.adb, app.record.package))
        for result in results:
            lines.append(f"{'OK' if result.success else 'FAILED'}: {result.package} — {result.detail}")
            if not result.success:
                failed.append(result.package)
        QMessageBox.information(self, "Removal results", "\n\n".join(lines))
        if failed:
            QMessageBox.information(
                self,
                "Uninstall failed",
                "These apps did not uninstall:\n"
                + "\n".join(failed)
                + "\n\nTry Disable if uninstall fails, or boot the phone into Safe Mode and uninstall on the phone.",
            )
        self.start_scan()

    def _soft_action(self, kind: str) -> None:
        if self._scanning or is_busy():
            return
        apps = self._selected_apps(checked_only=True) or self._selected_apps()
        if not apps:
            QMessageBox.information(self, "Action", "Select or check an app first.")
            return
        if self.demo:
            QMessageBox.information(self, "Demo", "Demo mode does not change a phone.")
            return
        def action(app):
            if kind == "force":
                return force_stop(self.adb, app.record.package)
            if kind == "overlay":
                return revoke_overlay(self.adb, app.record.package)
            return disable_user(self.adb, app.record.package)

        titles = {"force": "Force stopping", "overlay": "Revoking overlay permission for", "disable": "Disabling"}
        results = self._run_app_actions(apps, titles.get(kind, "Changing"), action)
        lines = [f"{result.package} — {result.detail}" for result in results]
        QMessageBox.information(self, "Results", "\n".join(lines))

    def _run_app_actions(self, apps, title: str, action) -> list:
        total = len(apps)
        tracker.begin(title, f"{title}: 0/{total}")
        results = []

        def work():
            with self._adb_lock:
                for index, app in enumerate(apps):
                    tracker.update(
                        f"{title} {index + 1}/{total}: {app.record.package}",
                        100.0 * index / total, 100.0 * index / total,
                    )
                    results.append(action(app))
                    tracker.update(f"{title}: {index + 1}/{total} complete", 0, 100, index + 1, total)
            return results

        try:
            self._bg(work)
        except Exception as exc:  # noqa: BLE001
            logging.exception("Phone action failed")
            tracker.finish(f"{title} stopped: {exc}", success=False)
        else:
            tracker.finish(f"{title} finished — {len(results)}/{total} apps")
        self.removals.extend(results)
        return results

    def save_session_report(self) -> None:
        if self._scanning or is_busy():
            self.statusBar().showMessage("Wait for the current operation to finish before saving a report.")
            return
        tracker.begin("Saving report", "Collecting the scan results…")
        try:
            def work():
                report = build_session(self.scan, list(self.removals))
                return save_report(report)
            html_path, text_path = self._bg(work)
        except Exception as exc:  # noqa: BLE001
            logging.warning("Report could not be saved: %s", exc)
            tracker.finish(f"Report not saved: {exc}", success=False)
            QMessageBox.warning(self, "Report not saved", clean(f"The report could not be saved.\n\n{exc}"))
            return
        tracker.finish(f"Report saved — 2/2 files written to {html_path.parent}")
        self.progress_panel.sync()
        QMessageBox.information(
            self,
            "Report saved",
            f"HTML report:\n{html_path}\n\nText report:\n{text_path}",
        )
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(html_path)))
        except Exception:  # noqa: BLE001
            pass

    def end_session(self) -> None:
        if self._scanning or is_busy():
            self.statusBar().showMessage("Wait for the current operation to finish before ending the session.")
            return
        box = QMessageBox(self)
        box.setWindowTitle("End of session")
        box.setText(
            "Before returning the phone:\n\n"
            "1. Turn USB debugging off.\n"
            "2. Turn Developer options off.\n"
            "3. On Samsung, turn Auto Blocker back on if you turned it off.\n\n"
            "Disconnect ADB from this PC now?"
        )
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        if box.exec() == QMessageBox.Yes and not self.demo:
            tracker.begin("Ending session", "Stopping ADB…")
            self._bg(self._locked(self.adb.kill_server))
            tracker.finish("Session ended. ADB stopped.")
        else:
            tracker.begin("Ending session")
            tracker.finish("Session ended")
        self._scanned_serial = None
        self.auto_scan_armed = False
        self.stack.setCurrentWidget(self.checklist_page)
        self.statusBar().showMessage("Session ended. Turn USB debugging and Developer options off on the phone.")

    def open_prerequisites(self) -> None:
        if self._scanning or is_busy():
            return
        dialog = PrerequisiteDialog(self, allow_skip=True)
        fit_to_work_area(dialog)
        dialog.exec()
        if dialog.installed:
            QMessageBox.information(self, "Restart", "The program will restart to pick up the new drivers.")
            from ..prerequisites import relaunch_self

            relaunch_self(["--launched-from-toolkit"] if self.launched_from_toolkit else [])
            self.close()

    def open_pdf(self) -> None:
        candidates = [
            resource_path("docs", "Android-Adware-Scanner-Guide.pdf"),
            app_dir() / "docs" / "Android-Adware-Scanner-Guide.pdf",
            app_dir() / "Android-Adware-Scanner-Guide.pdf",
        ]
        for path in candidates:
            if path.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
                return
        QMessageBox.information(
            self,
            "PDF guide",
            "The PDF guide was not found next to the program. Open the Android Adware Scanner Guide from the Toolkit.",
        )

    def closeEvent(self, event) -> None:  # noqa: N802
        if is_busy() or self._scanning:
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        self._closed = True
        self.poll_timer.stop()
        if not self.demo:
            try:
                tracker.begin("Closing", "Stopping ADB…")
                self._bg(self.adb.kill_server)
                tracker.finish("ADB stopped")
            except Exception:  # noqa: BLE001
                pass
        super().closeEvent(event)
