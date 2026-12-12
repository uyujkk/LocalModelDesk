"""Design tokens, the application stylesheet and Fluent icon glyphs.

Visual language: dark-first glass panels over an aurora backdrop, a cyan→violet neon accent,
monospaced figures for data and a bento grid whose block sizes follow importance.
Colours with transparency use #AARRGGBB so both QSS and QColor read them.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

DARK = {
    "bg": "#06070d", "rail": "#990b0d17", "surface": "#0dffffff", "surface2": "#14ffffff", "field": "#0affffff",
    "solid": "#12141f", "border": "#17ffffff", "strong": "#2bffffff", "fg": "#eef1ff", "muted": "#9aa3bd",
    "subtle": "#a2acc5", "hover": "#14ffffff", "pressed": "#21ffffff",
    "accent": "#8b7cff", "accent_hover": "#a598ff", "accent_fg": "#070614", "accent_soft": "#268b7cff",
    "accent2": "#22d3ee", "accent3": "#f472b6",
    "success": "#34d399", "success_soft": "#1f34d399", "warn": "#fbbf24", "warn_soft": "#1ffbbf24",
    "danger": "#fb7185", "danger_soft": "#1ffb7185",
    "aurora1": "#7c3aed", "aurora2": "#0891b2", "aurora3": "#be185d", "aurora_alpha": "70", "grid": "#10ffffff",
}
LIGHT = {
    "bg": "#eef1f8", "rail": "#b3ffffff", "surface": "#b8ffffff", "surface2": "#80ffffff", "field": "#e6ffffff",
    "solid": "#ffffff", "border": "#1a0f172a", "strong": "#300f172a", "fg": "#0b1020", "muted": "#4f5a72",
    "subtle": "#56647d", "hover": "#0d0f172a", "pressed": "#170f172a",
    "accent": "#5b4cff", "accent_hover": "#4a3af0", "accent_fg": "#ffffff", "accent_soft": "#1f5b4cff",
    "accent2": "#0891b2", "accent3": "#db2777",
    "success": "#059669", "success_soft": "#1f059669", "warn": "#b45309", "warn_soft": "#24f59e0b",
    "danger": "#e11d48", "danger_soft": "#1fe11d48",
    "aurora1": "#a78bfa", "aurora2": "#67e8f9", "aurora3": "#f9a8d4", "aurora_alpha": "a0", "grid": "#0c0f172a",
}

GLYPHS = {
    "home": "", "monitor": "", "logs": "", "settings": "", "power": "",
    "library": "", "refresh": "", "play": "", "stop": "", "close": "",
    "folder": "", "copy": "", "save": "", "info": "", "warning": "",
    "check": "", "menu": "", "download": "", "image": "", "chip": "",
    "code": "", "delete": "", "edit": "", "external": "", "sparkle": "",
    "search": "", "theme": "", "forward": "",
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


UI_FONT = "'Segoe UI Variable Display','Segoe UI Variable Text','Segoe UI','Microsoft YaHei UI'"
MONO_FONT = "'Cascadia Mono','JetBrains Mono','Consolas','Microsoft YaHei UI'"

STYLE = """
QWidget { font-family:FONT; font-size:14px; color:@fg; }
QMainWindow, QDialog { background:@bg; }
QWidget#shell { background:transparent; }
QStackedWidget, QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget, QWidget#page { background:transparent; border:0; }
QFrame#rail { background:@rail; border-right:1px solid @border; }
QLabel { background:transparent; border:0; }
QLabel#brand { font-size:16px; font-weight:700; letter-spacing:0.3px; }
QLabel#brandSub { font-size:10px; color:@subtle; font-family:MONO; letter-spacing:1.5px; }
QLabel#railCaption { font-size:10px; font-weight:700; color:@subtle; letter-spacing:2px; padding-left:12px; font-family:MONO; }
QLabel#pageTitle { font-size:30px; font-weight:700; }
QLabel#pageSubtitle { font-size:13px; color:@muted; }
QLabel#eyebrow { font-size:10px; font-weight:700; color:@accent2; letter-spacing:2.5px; font-family:MONO; }
QLabel#sectionTitle { font-size:12px; font-weight:650; color:@muted; letter-spacing:0.6px; }
QLabel#cardTitle { font-size:16px; font-weight:650; }
QLabel#cardSubtitle { font-size:14px; font-weight:600; }
QLabel#muted { font-size:13px; color:@muted; }
QLabel#subtle { font-size:12px; color:@subtle; }
QLabel#statCaption { font-size:11px; font-weight:600; color:@muted; letter-spacing:0.4px; }
QLabel#statValue { font-size:22px; font-weight:700; font-family:MONO; }
QLabel#statSmall { font-size:16px; font-weight:650; font-family:MONO; }
QLabel#heroValue { font-size:38px; font-weight:750; font-family:MONO; }
QLabel#mono { font-family:MONO; font-size:12px; color:@muted; }
QLabel#tileTitle { font-size:14px; font-weight:650; }
QLabel#tileMeta { font-size:12px; color:@muted; }
QLabel#chip { background:@accent_soft; color:@accent; border:1px solid @accent_soft; border-radius:9px; padding:2px 9px; font-size:10px; font-weight:700; letter-spacing:0.5px; }
QLabel#chipNeutral { background:@surface2; color:@muted; border:1px solid @border; border-radius:9px; padding:2px 9px; font-size:11px; font-family:MONO; }
QLabel#kbd { background:@surface2; color:@muted; border:1px solid @strong; border-radius:6px; padding:1px 6px; font-size:11px; font-family:MONO; }

QLabel[tone="neutral"], QFrame[tone="neutral"] { background:@surface2; color:@muted; border:1px solid @border; }
QLabel[tone="accent"], QFrame[tone="accent"] { background:@accent_soft; color:@accent; border:1px solid @accent_soft; }
QLabel[tone="success"], QFrame[tone="success"] { background:@success_soft; color:@success; border:1px solid @success_soft; }
QLabel[tone="warn"], QFrame[tone="warn"] { background:@warn_soft; color:@warn; border:1px solid @warn_soft; }
QLabel[tone="danger"], QFrame[tone="danger"] { background:@danger_soft; color:@danger; border:1px solid @danger_soft; }
QFrame#pill { border-radius:12px; }
QFrame#pill QLabel { background:transparent; border:0; font-size:12px; font-weight:650; }
QFrame#pill[tone="neutral"] QLabel { color:@muted; }
QFrame#pill[tone="accent"] QLabel { color:@accent; }
QFrame#pill[tone="success"] QLabel { color:@success; }
QFrame#pill[tone="warn"] QLabel { color:@warn; }
QFrame#pill[tone="danger"] QLabel { color:@danger; }
QLabel#pill { border-radius:13px; padding:5px 12px; font-size:12px; font-weight:650; }
QLabel#hint { border-radius:12px; padding:11px 14px; font-size:13px; }

QFrame#card { background:@surface; border:1px solid @border; border-top:1px solid @strong; border-radius:18px; }
QFrame#hero { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent_soft, stop:0.45 @surface, stop:1 @surface); border:1px solid @border; border-top:1px solid @strong; border-radius:20px; }
QFrame#inset { background:@surface2; border:1px solid @border; border-radius:14px; }
QFrame#kpi { background:@surface; border:1px solid @border; border-top:1px solid @strong; border-radius:16px; }
QFrame#divider { background:@border; border:0; }
QFrame#railStatus { background:@surface; border:1px solid @border; border-radius:14px; }
QFrame#actionBar { background:@rail; border-top:1px solid @strong; }
QLabel#selection { font-size:15px; font-weight:650; }

QFrame#tile { background:@surface2; border:1px solid @border; border-radius:14px; }
QFrame#tile:hover { border-color:@strong; background:@hover; }
QFrame#tile:focus { border:1px solid @accent2; }
QFrame#tile[checked="true"] { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent_soft, stop:1 @surface2); border:1px solid qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @accent2, stop:1 @accent); }
QFrame#tile[enabled="false"] { background:@surface; }

QFrame#segment { background:@surface2; border:1px solid @border; border-radius:12px; }
QPushButton#segmentButton { background:transparent; border:1px solid transparent; border-radius:9px; padding:6px 12px; color:@muted; font-weight:650; font-family:MONO; min-height:20px; }
QPushButton#segmentButton:hover { background:@hover; color:@fg; }
QPushButton#segmentButton:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent_soft, stop:1 @accent_soft); color:@fg; border:1px solid qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent2, stop:1 @accent); }
QPushButton#segmentButton:disabled { color:@subtle; }

QPushButton { background:@surface2; border:1px solid @strong; border-radius:11px; padding:8px 16px; font-weight:600; }
QPushButton:hover { background:@hover; border-color:@accent; }
QPushButton:pressed { background:@pressed; }
QPushButton:focus { border:1px solid @accent2; }
QPushButton:disabled { color:@subtle; background:@surface; border-color:@border; }
QPushButton[kind="primary"] { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent2, stop:1 @accent); color:@accent_fg; border:1px solid transparent; font-weight:700; letter-spacing:0.3px; }
QPushButton[kind="primary"]:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent2, stop:0.4 @accent_hover, stop:1 @accent_hover); }
QPushButton[kind="primary"]:disabled { background:@surface2; border:1px solid @border; color:@subtle; }
QPushButton[kind="danger"] { color:@danger; }
QPushButton[kind="danger"]:disabled { color:@subtle; }
QPushButton[kind="danger"]:hover { background:@danger_soft; border-color:@danger; }
QPushButton[kind="subtle"], QPushButton[kind="link"], QPushButton[kind="icon"] { background:transparent; border:1px solid transparent; }
QPushButton[kind="subtle"]:hover, QPushButton[kind="link"]:hover, QPushButton[kind="icon"]:hover { background:@hover; border-color:@border; }
QPushButton[kind="link"] { color:@accent2; padding:4px 8px; font-size:12px; }
QPushButton[kind="icon"] { padding:6px; border-radius:9px; }
QPushButton[kind="command"] { background:@surface2; border:1px solid @border; border-radius:12px; padding:6px 10px 6px 12px; color:@muted; font-weight:500; text-align:left; }
QPushButton[kind="command"]:hover { border-color:@accent; color:@fg; }
QPushButton[kind="nav"] { background:transparent; border:1px solid transparent; border-radius:11px; text-align:left; padding:9px 12px; font-weight:500; color:@muted; }
QPushButton[kind="nav"]:hover { background:@hover; color:@fg; }
QPushButton[kind="nav"]:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent_soft, stop:1 transparent); color:@fg; font-weight:650; border:1px solid @border; border-left:2px solid @accent2; }

QLineEdit, QComboBox { background:@field; border:1px solid @strong; border-radius:11px; padding:8px 12px; selection-background-color:@accent; selection-color:@accent_fg; }
QLineEdit:hover, QComboBox:hover { border-color:@subtle; }
QLineEdit:focus, QComboBox:focus { border:1px solid @accent2; }
QLineEdit:disabled, QComboBox:disabled { color:@subtle; background:@surface; }
QComboBox::drop-down { border:0; width:26px; }
QComboBox QAbstractItemView { background:@solid; selection-background-color:@accent_soft; selection-color:@fg; border:1px solid @border; outline:0; padding:4px; }

QPlainTextEdit#logs { background:@surface; border:1px solid @border; border-radius:18px; padding:16px; font-family:MONO; font-size:12px; selection-background-color:@accent; }
QProgressBar { border:0; background:@border; border-radius:2px; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @accent2, stop:0.5 @accent, stop:1 @accent3); border-radius:2px; }
QScrollBar:vertical { background:transparent; width:10px; margin:4px 2px; }
QScrollBar::handle:vertical { background:@strong; border-radius:3px; min-height:36px; }
QScrollBar::handle:vertical:hover { background:@accent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:10px; margin:2px 4px; }
QScrollBar::handle:horizontal { background:@strong; border-radius:3px; min-width:36px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
QTableWidget#monitorTable { background:@surface; border:0; font-size:12px; }
QHeaderView::section { background:@surface; color:@muted; border:0; border-bottom:1px solid @border; padding:7px 5px; }
QTableWidget#monitorTable::item { padding:5px; border-bottom:1px solid @border; }
QToolTip { background:@solid; color:@fg; border:1px solid @strong; padding:6px 8px; border-radius:8px; }
QFrame#toast { background:@solid; border:1px solid @strong; border-radius:14px; }

QFrame#palette { background:@solid; border:1px solid @strong; border-radius:18px; }
QFrame#palette QLineEdit { background:transparent; border:0; border-bottom:1px solid @border; border-radius:0; padding:14px 6px; font-size:16px; }
QListWidget#paletteList { background:transparent; border:0; outline:0; padding:6px; }
QListWidget#paletteList::item { padding:9px 12px; border-radius:10px; color:@fg; }
QListWidget#paletteList::item:selected { background:@accent_soft; color:@fg; border:1px solid @accent_soft; }
QListWidget#paletteList::item:hover { background:@hover; }
"""


def stylesheet(colors: dict) -> str:
    sheet = STYLE.replace("FONT", UI_FONT).replace("MONO", MONO_FONT)
    for key in sorted(colors, key=len, reverse=True):
        sheet = sheet.replace("@" + key, colors[key])
    return sheet
