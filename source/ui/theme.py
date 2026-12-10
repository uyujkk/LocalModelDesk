"""Design tokens, the application stylesheet and Fluent icon glyphs."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

LIGHT = {
    "bg": "#f3f5f9", "rail": "#eceff5", "surface": "#ffffff", "surface2": "#f7f8fb", "field": "#ffffff",
    "border": "#e2e7ef", "strong": "#cfd6e2", "fg": "#0f172a", "muted": "#5b667a", "subtle": "#8b95a7",
    "hover": "#eef2f8", "pressed": "#e3e9f3",
    "accent": "#3366ff", "accent_hover": "#2552e6", "accent_fg": "#ffffff", "accent_soft": "#e8eeff",
    "accent2": "#8b5cf6",
    "success": "#15803d", "success_soft": "#e6f6ec", "warn": "#b45309", "warn_soft": "#fff3df",
    "danger": "#dc2626", "danger_soft": "#fdecec", "shadow": "#1a0f172a",
}
DARK = {
    "bg": "#0e1015", "rail": "#12151b", "surface": "#171a21", "surface2": "#1c2029", "field": "#13161c",
    "border": "#252a35", "strong": "#333a48", "fg": "#eef1f7", "muted": "#9aa3b5", "subtle": "#6b7487",
    "hover": "#20252f", "pressed": "#272d39",
    "accent": "#6f94ff", "accent_hover": "#8aa8ff", "accent_fg": "#0a1020", "accent_soft": "#1b2544",
    "accent2": "#a78bfa",
    "success": "#4ade80", "success_soft": "#11261a", "warn": "#fbbf24", "warn_soft": "#2a2111",
    "danger": "#f87171", "danger_soft": "#2c1517", "shadow": "#66000000",
}

GLYPHS = {
    "home": "", "monitor": "", "logs": "", "settings": "", "power": "",
    "library": "", "refresh": "", "play": "", "stop": "", "close": "",
    "folder": "", "copy": "", "save": "", "info": "", "warning": "",
    "check": "", "menu": "", "download": "", "image": "", "chip": "",
    "code": "", "delete": "", "edit": "", "external": "", "sparkle": "",
}

_icon_font: str | None = None


def icon_font() -> str:
    global _icon_font
    if _icon_font is None:
        families = set(QFontDatabase.families())
        _icon_font = "Segoe Fluent Icons" if "Segoe Fluent Icons" in families else "Segoe MDL2 Assets"
    return _icon_font


def symbol(name: str, color: str = "#65758b", size: int = 20) -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont(icon_font())
    font.setPixelSize(int(size * 1.45))
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, GLYPHS[name])
    painter.end()
    return QIcon(pixmap)


UI_FONT = "'Segoe UI Variable Text','Segoe UI','Microsoft YaHei UI'"
MONO_FONT = "'Cascadia Mono','Cascadia Code','Consolas','Microsoft YaHei UI'"

STYLE = """
QWidget { font-family:FONT; font-size:14px; color:@fg; }
QMainWindow, QWidget#shell, QWidget#page, QScrollArea, QStackedWidget, QDialog { background:@bg; }
QScrollArea > QWidget > QWidget { background:@bg; }
QFrame#rail { background:@rail; border-right:1px solid @border; }
QLabel { background:transparent; border:0; }
QLabel#brand { font-size:16px; font-weight:700; letter-spacing:0.2px; }
QLabel#brandSub { font-size:11px; color:@subtle; }
QLabel#railCaption { font-size:11px; font-weight:600; color:@subtle; letter-spacing:0.6px; padding-left:10px; }
QLabel#pageTitle { font-size:26px; font-weight:700; }
QLabel#pageSubtitle { font-size:13px; color:@muted; }
QLabel#sectionTitle { font-size:12px; font-weight:700; color:@muted; letter-spacing:0.5px; }
QLabel#cardTitle { font-size:16px; font-weight:650; }
QLabel#cardSubtitle { font-size:14px; font-weight:600; }
QLabel#muted { font-size:13px; color:@muted; }
QLabel#subtle { font-size:12px; color:@subtle; }
QLabel#statCaption { font-size:12px; color:@muted; }
QLabel#statValue { font-size:22px; font-weight:700; }
QLabel#statSmall { font-size:15px; font-weight:650; }
QLabel#heroValue { font-size:34px; font-weight:750; }
QLabel#mono { font-family:MONO; font-size:12px; color:@muted; }
QLabel#tileTitle { font-size:14px; font-weight:650; }
QLabel#tileMeta { font-size:12px; color:@muted; }
QLabel#chip { background:@accent_soft; color:@accent; border-radius:9px; padding:2px 8px; font-size:11px; font-weight:600; }
QLabel#chipNeutral { background:@surface2; color:@muted; border:1px solid @border; border-radius:9px; padding:2px 8px; font-size:11px; }

QLabel[tone="neutral"] { background:@surface2; color:@muted; border:1px solid @border; }
QLabel[tone="accent"] { background:@accent_soft; color:@accent; border:1px solid transparent; }
QLabel[tone="success"] { background:@success_soft; color:@success; border:1px solid transparent; }
QLabel[tone="warn"] { background:@warn_soft; color:@warn; border:1px solid transparent; }
QLabel[tone="danger"] { background:@danger_soft; color:@danger; border:1px solid transparent; }
QLabel#pill { border-radius:13px; padding:5px 12px; font-size:12px; font-weight:600; }
QLabel#hint { border-radius:10px; padding:10px 12px; font-size:13px; }

QFrame#card { background:@surface; border:1px solid @border; border-radius:14px; }
QFrame#hero { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent_soft, stop:0.55 @surface, stop:1 @surface); border:1px solid @border; border-radius:16px; }
QFrame#inset { background:@surface2; border:1px solid @border; border-radius:12px; }
QFrame#divider { background:@border; border:0; }
QFrame#railStatus { background:@surface; border:1px solid @border; border-radius:12px; }

QFrame#tile { background:@surface; border:1px solid @border; border-radius:12px; }
QFrame#tile:hover { border-color:@strong; background:@hover; }
QFrame#tile[checked="true"] { border:2px solid @accent; background:@accent_soft; }
QFrame#tile[enabled="false"] { background:@surface2; }

QFrame#segment { background:@surface2; border:1px solid @border; border-radius:10px; }
QPushButton#segmentButton { background:transparent; border:0; border-radius:7px; padding:6px 12px; color:@muted; font-weight:600; min-height:20px; }
QPushButton#segmentButton:hover { background:@hover; color:@fg; }
QPushButton#segmentButton:checked { background:@surface; color:@accent; border:1px solid @border; }
QPushButton#segmentButton:disabled { color:@subtle; }

QPushButton { background:@surface; border:1px solid @strong; border-radius:9px; padding:8px 16px; font-weight:600; }
QPushButton:hover { background:@hover; }
QPushButton:pressed { background:@pressed; }
QPushButton:focus { border:1px solid @accent; }
QPushButton:disabled { color:@subtle; background:@surface2; border-color:@border; }
QPushButton[kind="primary"] { background:@accent; color:@accent_fg; border:1px solid @accent; }
QPushButton[kind="primary"]:hover { background:@accent_hover; border-color:@accent_hover; }
QPushButton[kind="primary"]:disabled { background:@border; border-color:@border; color:@subtle; }
QPushButton[kind="danger"] { color:@danger; }
QPushButton[kind="danger"]:hover { background:@danger_soft; border-color:@danger; }
QPushButton[kind="subtle"], QPushButton[kind="link"], QPushButton[kind="icon"] { background:transparent; border:1px solid transparent; }
QPushButton[kind="subtle"]:hover, QPushButton[kind="link"]:hover, QPushButton[kind="icon"]:hover { background:@hover; }
QPushButton[kind="link"] { color:@accent; padding:4px 8px; font-size:12px; }
QPushButton[kind="icon"] { padding:6px; border-radius:8px; }
QPushButton[kind="nav"] { background:transparent; border:0; border-radius:9px; text-align:left; padding:9px 12px; font-weight:500; color:@muted; }
QPushButton[kind="nav"]:hover { background:@hover; color:@fg; }
QPushButton[kind="nav"]:checked { background:@surface; color:@fg; font-weight:650; border:1px solid @border; }

QLineEdit, QComboBox { background:@field; border:1px solid @strong; border-radius:9px; padding:8px 11px; selection-background-color:@accent; selection-color:@accent_fg; }
QLineEdit:hover, QComboBox:hover { border-color:@subtle; }
QLineEdit:focus, QComboBox:focus { border:1px solid @accent; }
QLineEdit:disabled, QComboBox:disabled { color:@subtle; background:@surface2; }
QComboBox::drop-down { border:0; width:26px; }
QComboBox QAbstractItemView { background:@surface; selection-background-color:@accent_soft; selection-color:@fg; border:1px solid @border; outline:0; padding:4px; }

QPlainTextEdit#logs { background:@surface; border:1px solid @border; border-radius:14px; padding:14px; font-family:MONO; font-size:12px; selection-background-color:@accent; }
QProgressBar { border:0; background:@border; border-radius:2px; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent, stop:1 @accent2); border-radius:2px; }
QScrollBar:vertical { background:transparent; width:10px; margin:4px 2px; }
QScrollBar::handle:vertical { background:@strong; border-radius:3px; min-height:36px; }
QScrollBar::handle:vertical:hover { background:@subtle; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { height:0; }
QTableWidget#monitorTable { background:@surface; border:0; font-size:12px; }
QHeaderView::section { background:@surface; color:@muted; border:0; border-bottom:1px solid @border; padding:7px 5px; }
QTableWidget#monitorTable::item { padding:5px; border-bottom:1px solid @border; }
QToolTip { background:@surface; color:@fg; border:1px solid @border; padding:6px 8px; border-radius:6px; }
QFrame#toast { background:@surface; border:1px solid @strong; border-radius:12px; }
"""


def stylesheet(colors: dict) -> str:
    sheet = STYLE.replace("FONT", UI_FONT).replace("MONO", MONO_FONT)
    for key in sorted(colors, key=len, reverse=True):
        sheet = sheet.replace("@" + key, colors[key])
    return sheet
