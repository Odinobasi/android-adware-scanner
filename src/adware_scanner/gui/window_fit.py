"""Keep windows inside the usable area of the monitor they open on."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget


def fit_to_work_area(widget: QWidget) -> None:
    """Shrink and move a window so it fits the monitor work area and its title bar stays visible."""
    try:
        screen = widget.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        margin = 8
        max_w = max(320, area.width() - margin * 2)
        max_h = max(240, area.height() - margin * 2)
        min_w = min(widget.minimumWidth(), max_w)
        min_h = min(widget.minimumHeight(), max_h)
        widget.setMinimumSize(min_w, min_h)
        width = min(max(widget.width(), min_w), max_w)
        height = min(max(widget.height(), min_h), max_h)
        widget.resize(width, height)
        frame = widget.frameGeometry()
        frame_w = max(frame.width(), width)
        frame_h = max(frame.height(), height)
        left = area.left() + max(0, (area.width() - frame_w) // 2)
        top = area.top() + max(0, (area.height() - frame_h) // 2)
        left = max(area.left(), min(left, area.right() - frame_w + 1))
        top = max(area.top(), min(top, area.bottom() - frame_h + 1))
        widget.move(left, top)
    except Exception:  # noqa: BLE001 - fitting must never stop the program
        pass
