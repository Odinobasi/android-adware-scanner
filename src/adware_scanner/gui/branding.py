"""Geek Squad window icons, native title bars, and dark application palette."""

from __future__ import annotations

import ctypes
import logging
import os

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from ..paths import resource_path

DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36


def colorref(red: int, green: int, blue: int) -> int:
    return red | (green << 8) | (blue << 16)


def set_app_user_model_id() -> None:
    """Group the scanner under its own taskbar entry so Windows uses the Geek Squad icon."""
    if os.name != "nt":
        return
    try:
        fn = ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
        fn.argtypes = [ctypes.c_wchar_p]
        fn.restype = ctypes.c_long
        fn("GeekSquad.AndroidAdwareScanner")
    except Exception:  # noqa: BLE001
        logging.debug("Could not set the taskbar application ID", exc_info=True)


def app_icon() -> QIcon:
    try:
        path = resource_path("data", "GeekSquad.ico")
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
        png = resource_path("data", "GeekSquad-Logo.png")
        if png.exists():
            return QIcon(str(png))
    except Exception:  # noqa: BLE001
        logging.debug("Could not load the Geek Squad icon", exc_info=True)
    return QIcon()


def apply_title_bar(widget: QWidget) -> None:
    """Color the native caption on Windows 11. Older Windows versions ignore these attributes."""
    if os.name != "nt":
        return
    try:
        # Only use an existing native window; never create one just to color it.
        if widget.windowHandle() is None:
            return
        hwnd = int(widget.effectiveWinId())
        if not hwnd:
            return
        user32 = ctypes.WinDLL("user32")
        user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.GetAncestor.restype = ctypes.c_void_p
        hwnd = int(user32.GetAncestor(ctypes.c_void_p(hwnd), 2) or hwnd)  # GA_ROOT
        dwm = ctypes.WinDLL("dwmapi")
        fn = dwm.DwmSetWindowAttribute
        fn.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        fn.restype = ctypes.c_long
        for attribute, color in (
            (DWMWA_CAPTION_COLOR, colorref(0xF5, 0x80, 0x25)),
            (DWMWA_TEXT_COLOR, colorref(0x14, 0x14, 0x14)),
            (DWMWA_BORDER_COLOR, colorref(0xF5, 0x80, 0x25)),
        ):
            value = ctypes.c_uint32(color)
            fn(ctypes.c_void_p(hwnd), attribute, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:  # noqa: BLE001 - branding must never stop the scanner
        logging.debug("Could not color the window title bar", exc_info=True)


def _is_app_window(obj) -> bool:
    if not isinstance(obj, QWidget) or not obj.isWindow():
        return False
    kind = obj.windowType()
    return kind in (Qt.WindowType.Window, Qt.WindowType.Dialog, Qt.WindowType.Sheet, Qt.WindowType.Tool)


class BrandingFilter(QObject):
    """Automatically brand the main window, dialogs, and message boxes whenever they open."""

    def __init__(self, icon: QIcon, parent=None):
        super().__init__(parent)
        self.icon = icon

    def _deferred(self, widget: QWidget) -> None:
        try:
            if _is_app_window(widget) and widget.isVisible():
                apply_title_bar(widget)
        except RuntimeError:
            pass  # The dialog was already deleted.

    def eventFilter(self, obj, event):  # noqa: N802
        try:
            kind = event.type()
            if kind in (QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.WinIdChange, QEvent.Type.WindowActivate):
                if _is_app_window(obj):
                    if not self.icon.isNull() and kind in (QEvent.Type.Polish, QEvent.Type.Show):
                        if obj.windowIcon().cacheKey() != self.icon.cacheKey():
                            obj.setWindowIcon(self.icon)
                    if kind != QEvent.Type.Polish:
                        apply_title_bar(obj)
                    if kind == QEvent.Type.Show and os.name == "nt":
                        QTimer.singleShot(0, lambda w=obj: self._deferred(w))
        except Exception:  # noqa: BLE001
            logging.debug("Could not apply window branding", exc_info=True)
        return False


def dark_palette() -> QPalette:
    p = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#121212",
        QPalette.ColorRole.WindowText: "#E6E6E6",
        QPalette.ColorRole.Base: "#1C1C1C",
        QPalette.ColorRole.AlternateBase: "#222222",
        QPalette.ColorRole.Text: "#E6E6E6",
        QPalette.ColorRole.Button: "#2A2A2A",
        QPalette.ColorRole.ButtonText: "#E6E6E6",
        QPalette.ColorRole.BrightText: "#FFFFFF",
        QPalette.ColorRole.Highlight: "#F58025",
        QPalette.ColorRole.HighlightedText: "#141414",
        QPalette.ColorRole.ToolTipBase: "#1C1C1C",
        QPalette.ColorRole.ToolTipText: "#E6E6E6",
        QPalette.ColorRole.PlaceholderText: "#9A9A9A",
        QPalette.ColorRole.Link: "#F58025",
        QPalette.ColorRole.LinkVisited: "#F58025",
        QPalette.ColorRole.Light: "#3C3C3C",
        QPalette.ColorRole.Midlight: "#333333",
        QPalette.ColorRole.Mid: "#2C2C2C",
        QPalette.ColorRole.Dark: "#0B0B0B",
        QPalette.ColorRole.Shadow: "#000000",
    }
    for role, color in colors.items():
        p.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor("#707070"))
    return p


def install_branding(app: QApplication) -> None:
    try:
        from .styles import APP_STYLESHEET, stylesheet

        app.setStyle("Fusion")
        app.setPalette(dark_palette())
        try:
            app.setStyleSheet(stylesheet())
        except Exception:  # noqa: BLE001
            app.setStyleSheet(APP_STYLESHEET)
        icon = app_icon()
        if not icon.isNull():
            app.setWindowIcon(icon)
        if getattr(app, "_gs_branding", None) is None:
            app._gs_branding = BrandingFilter(icon, app)
            app.installEventFilter(app._gs_branding)
    except Exception:  # noqa: BLE001
        logging.exception("Could not apply the Geek Squad theme")
