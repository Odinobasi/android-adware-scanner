from ..paths import resource_path

APP_STYLESHEET = """
QMainWindow, QDialog, QStackedWidget, QStackedWidget > QWidget {
    background: #121212;
    color: #E6E6E6;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}
QWidget {
    color: #E6E6E6;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
    selection-background-color: #F58025;
    selection-color: #141414;
}
QWidget:disabled { color: #808080; }
QLabel {
    background: transparent;
}
QLabel:disabled { color: #808080; }
QFrame#Header {
    background: #0B0B0B;
    color: white;
    border-bottom: 2px solid #F58025;
}
QFrame#Header QLabel {
    background: transparent;
    color: white;
}
QLabel#Title {
    color: white;
    font-size: 20px;
    font-weight: 700;
    background: transparent;
}
QLabel#Subtitle {
    color: #B8B8B8;
    font-size: 12px;
    background: transparent;
}
QPushButton {
    background: #F58025;
    color: #141414;
    border: 1px solid #F58025;
    border-radius: 4px;
    padding: 6px 11px;
    min-height: 28px;
    font-weight: 600;
}
QPushButton:hover { background: #FF9A4D; border-color: #FF9A4D; }
QPushButton:pressed { background: #D96A17; border-color: #D96A17; }
QPushButton:focus { border-color: #FFE0C7; }
QPushButton#Danger { background: #9B1C1C; color: #FFFFFF; border-color: #C03939; }
QPushButton#Danger:hover { background: #B42323; }
QPushButton#Secondary { background: #2A2A2A; color: #E6E6E6; border-color: #3C3C3C; font-weight: 400; }
QPushButton#Secondary:hover { background: #333333; border-color: #F58025; }
QPushButton#Secondary:pressed { background: #1C1C1C; }
QPushButton#ScanButton {
    background: #F58025;
    color: #141414;
    font-size: 16px;
    font-weight: 700;
    min-height: 42px;
    padding: 10px 18px;
}
QPushButton:disabled, QPushButton#Danger:disabled, QPushButton#Secondary:disabled, QPushButton#ScanButton:disabled {
    background: #242424;
    color: #777777;
    border-color: #303030;
}
QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QTableWidget, QListWidget, QTreeView {
    background: #1C1C1C;
    color: #E6E6E6;
    border: 1px solid #3C3C3C;
    border-radius: 4px;
    padding: 4px;
    selection-background-color: #F58025;
    selection-color: #141414;
}
QLineEdit:focus, QComboBox:focus { border-color: #F58025; }
QComboBox { min-height: 24px; padding-right: 28px; }
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
}
QComboBox::down-arrow { image: url("{{down}}"); width: 12px; height: 12px; }
QComboBox QAbstractItemView {
    background: #1C1C1C;
    color: #E6E6E6;
    border: 1px solid #F58025;
    selection-background-color: #F58025;
    selection-color: #141414;
    outline: none;
}
QHeaderView { background: #0B0B0B; }
QHeaderView::section {
    background: #242424;
    color: #F58025;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #3C3C3C;
    border-right: 1px solid #2C2C2C;
    font-weight: 600;
}
QTableCornerButton::section { background: #242424; border: none; }
QTableWidget, QListWidget { gridline-color: #2C2C2C; outline: none; }
QTableWidget::item:selected {
    background: #4A3020;
    color: #FFFFFF;
}
QListWidget::item:selected, QTreeView::item:selected {
    background: #F58025;
    color: #141414;
}
QTableWidget::item:selected:disabled, QListWidget::item:selected:disabled {
    background: #5A3B25;
    color: #D0D0D0;
}
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator, QTableView::indicator, QListView::indicator, QTreeView::indicator {
    width: 14px;
    height: 14px;
    background: #1C1C1C;
    border: 1px solid #8C8C8C;
    border-radius: 3px;
}
QCheckBox::indicator:hover, QTableView::indicator:hover { border-color: #F58025; }
QCheckBox::indicator:checked, QTableView::indicator:checked, QListView::indicator:checked, QTreeView::indicator:checked {
    background: #F58025;
    border-color: #F58025;
    image: url("{{check}}");
}
QCheckBox::indicator:indeterminate, QTableView::indicator:indeterminate {
    background: #F58025;
    border-color: #F58025;
    image: url("{{dash}}");
}
QCheckBox::indicator:disabled { background: #242424; border-color: #454545; }
QCheckBox::indicator:checked:disabled, QTableView::indicator:checked:disabled {
    background: #8A5530;
    border-color: #8A5530;
}
QStatusBar { background: #0B0B0B; color: #B8B8B8; border-top: 1px solid #2C2C2C; }
QStatusBar::item { border: none; }
QGroupBox {
    font-weight: 600;
    border: 1px solid #2C2C2C;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px;
    background: #1C1C1C;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #F58025; }
QProgressBar {
    background: #121212;
    color: #E6E6E6;
    border: 1px solid #3C3C3C;
    border-radius: 3px;
    text-align: center;
}
QProgressBar::chunk { background: #F58025; border-radius: 2px; }
QScrollBar:vertical { background: #121212; width: 12px; margin: 0; }
QScrollBar:horizontal { background: #121212; height: 12px; margin: 0; }
QScrollBar::handle:vertical { background: #454545; min-height: 24px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:horizontal { background: #454545; min-width: 24px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover { background: #F58025; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QAbstractScrollArea::corner { background: #121212; border: none; }
QSplitter::handle { background: #121212; }
QSplitter::handle:hover { background: #F58025; }
QToolTip { background: #1C1C1C; color: #E6E6E6; border: 1px solid #F58025; padding: 4px; }
QMenu { background: #1C1C1C; color: #E6E6E6; border: 1px solid #3C3C3C; }
QMenu::item { padding: 5px 20px; }
QMenu::item:selected { background: #F58025; color: #141414; }
QMenu::item:disabled { color: #777777; }
QMenu::separator { height: 1px; background: #3C3C3C; margin: 4px 8px; }
"""


def stylesheet() -> str:
    result = APP_STYLESHEET
    for name in ("check", "dash", "down"):
        path = resource_path("data", name + ".png").as_posix()
        result = result.replace("{{" + name + "}}", path)
    return result
