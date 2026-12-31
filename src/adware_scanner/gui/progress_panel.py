"""Progress panel with overall and current-step bars, and a runner that keeps the window responsive."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QEventLoop, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QFrame, QGridLayout, QLabel,
    QPushButton, QCheckBox, QVBoxLayout, QWidget,
)

from ..progress import tracker

_busy_depth = 0
_driver_context = False


def is_busy() -> bool:
    return _busy_depth > 0


class Bar(QWidget):
    """Custom-painted bar so animated (indeterminate) steps look the same with every style."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fraction: float | None = 0.0
        self.failed = False
        self.setFixedHeight(18)
        self.setMinimumWidth(160)

    def set_value(self, fraction: float | None, failed: bool = False) -> None:
        self.fraction = None if fraction is None else max(0.0, min(1.0, fraction))
        self.failed = failed
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QColor("#3C3C3C"))
        p.setBrush(QColor("#121212"))
        p.drawRoundedRect(rect, 3, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E5534B" if self.failed else "#F58025"))
        inner = rect.adjusted(2, 2, -2, -2)
        if self.fraction is None:
            width = max(30.0, inner.width() * 0.28)
            phase = (time.monotonic() % 1.4) / 1.4
            x = inner.left() - width + (inner.width() + width) * phase
            left = max(inner.left(), x)
            right = min(inner.right(), x + width)
            if right > left:
                p.drawRoundedRect(QRectF(left, inner.top(), right - left, inner.height()), 2, 2)
        elif self.fraction > 0:
            p.drawRoundedRect(
                QRectF(inner.left(), inner.top(), inner.width() * self.fraction, inner.height()), 2, 2
            )
        p.end()


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


class ProgressPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ProgressPanel")
        self.setStyleSheet("QFrame#ProgressPanel { background: #1C1C1C; border-top: 1px solid #2C2C2C; }")
        grid = QGridLayout(self)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        self.step_label = QLabel("Ready")
        self.step_label.setWordWrap(True)
        self.elapsed_label = QLabel("")
        self.elapsed_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.elapsed_label.setMinimumWidth(150)
        self.overall_bar = Bar()
        self.current_bar = Bar()
        self.overall_text = QLabel("0%")
        self.current_text = QLabel("0%")
        for label in (self.overall_text, self.current_text):
            label.setMinimumWidth(62)
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        grid.addWidget(self.step_label, 0, 0, 1, 2)
        grid.addWidget(self.elapsed_label, 0, 2)
        grid.addWidget(QLabel("Overall"), 1, 0)
        grid.addWidget(self.overall_bar, 1, 1)
        grid.addWidget(self.overall_text, 1, 2)
        grid.addWidget(QLabel("Current step"), 2, 0)
        grid.addWidget(self.current_bar, 2, 1)
        grid.addWidget(self.current_text, 2, 2)
        grid.setColumnStretch(1, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.sync)
        self.timer.start()
        self.sync()

    def sync(self) -> None:
        s = tracker.snapshot()
        self.step_label.setText(s.message)
        self.overall_bar.set_value(s.overall / 100.0, s.failed)
        self.current_bar.set_value(s.current if s.active else (s.current or 0.0), s.failed)
        self.overall_text.setText(f"{int(s.overall)}%")
        if s.active and s.current is None:
            spinner = "|/-\\"[int(time.monotonic() * 8) % 4]
            self.current_text.setText(f"Working {spinner}")
        else:
            self.current_text.setText(f"{int((s.current or 0.0) * 100)}%")
        if s.started:
            word = "Stopped after" if s.failed else ("Elapsed" if s.active else "Finished in")
            self.elapsed_label.setText(f"{word} {_clock(s.elapsed())}")
        else:
            self.elapsed_label.setText("")


class StartupProgress(QDialog):
    """Shown while the program checks ADB and drivers before the main window opens."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Android Adware Scanner")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowCloseButtonHint)
        self.resize(560, 180)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.panel = ProgressPanel(self)
        layout.addWidget(self.panel)

    def reject(self) -> None:
        if not is_busy():
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        if is_busy():
            event.ignore()
            return
        super().closeEvent(event)


def run_background(func, *args, owner=None, quiet: bool = False, **kwargs):
    """Run blocking work off the GUI thread while keeping progress and timers alive."""
    global _busy_depth
    app = QApplication.instance()
    if app is None or threading.current_thread() is not threading.main_thread():
        return func(*args, **kwargs)

    result: dict = {}

    def work() -> None:
        try:
            if quiet:
                with tracker.mute(True):
                    result["value"] = func(*args, **kwargs)
            else:
                result["value"] = func(*args, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - re-raised on the GUI thread
            result["error"] = exc

    disabled: list[QWidget] = []
    windows = []
    if owner is not None:
        windows.append(owner)
    else:
        windows.extend(w for w in app.topLevelWidgets() if w.isVisible())
    for w in windows:
        if quiet:
            continue
        # Disable controls but leave progress panels painting.
        for kind in (QPushButton, QComboBox, QCheckBox, QAbstractItemView):
            for child in w.findChildren(kind):
                if child.isEnabled():
                    child.setEnabled(False)
                    disabled.append(child)

    thread = threading.Thread(target=work, name="scanner-work", daemon=True)
    _busy_depth += 1
    try:
        thread.start()
        if thread.is_alive():
            loop = QEventLoop()
            timer = QTimer()
            timer.setInterval(40)
            timer.timeout.connect(lambda: loop.quit() if not thread.is_alive() else None)
            timer.start()
            loop.exec()
            timer.stop()
        thread.join()
    finally:
        _busy_depth -= 1
        for child in disabled:
            try:
                child.setEnabled(True)
            except RuntimeError:
                pass
    if "error" in result:
        raise result["error"]
    return result.get("value")
