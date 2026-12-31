APP_STYLESHEET = """
QMainWindow, QDialog, QStackedWidget, QStackedWidget > QWidget {
    background: #f4f6f8;
    color: #1c2430;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}
QWidget {
    color: #1c2430;
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}
QLabel {
    background: transparent;
}
QFrame#Header {
    background: #1f3b57;
    color: white;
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
    color: #d5e2ef;
    font-size: 12px;
    background: transparent;
}
QPushButton {
    background: #2f5d8c;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 7px 12px;
    min-height: 28px;
}
QPushButton:hover { background: #3b73ab; }
QPushButton:disabled { background: #9aa8b5; color: #eef2f5; }
QPushButton#Danger { background: #9b1c1c; }
QPushButton#Danger:hover { background: #b42323; }
QPushButton#Secondary { background: #5b6775; }
QPushButton#ScanButton {
    background: #1f7a4d;
    font-size: 16px;
    font-weight: 700;
    min-height: 42px;
    padding: 10px 18px;
}
QPushButton#ScanButton:disabled { background: #9aa8b5; }
QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QTableWidget {
    background: white;
    border: 1px solid #c9d3de;
    border-radius: 4px;
    padding: 4px;
}
QHeaderView::section {
    background: #e7eef5;
    padding: 6px;
    border: none;
    border-right: 1px solid #d5dde6;
    font-weight: 600;
}
QTableWidget { gridline-color: #e3e9ef; }
QCheckBox { spacing: 8px; }
QStatusBar { background: #e7eef5; }
QGroupBox {
    font-weight: 600;
    border: 1px solid #d5dde6;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px;
    background: white;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
"""
