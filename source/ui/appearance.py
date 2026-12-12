"""Application palette and native Windows title bar."""
import ctypes
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from ui.theme import DARK, LIGHT, stylesheet


def apply_palette(window, theme):
    dark = theme == "dark" or (theme == "system" and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    p = DARK if dark else LIGHT
    window.setStyleSheet(stylesheet(p))
    palette = QApplication.palette()
    for role, key in [(QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.WindowText, "fg"),
                      (QPalette.ColorRole.Base, "surface"), (QPalette.ColorRole.Text, "fg"),
                      (QPalette.ColorRole.Button, "surface"), (QPalette.ColorRole.ButtonText, "fg"),
                      (QPalette.ColorRole.Highlight, "accent"), (QPalette.ColorRole.HighlightedText, "accent_fg"),
                      (QPalette.ColorRole.PlaceholderText, "subtle")]:
        palette.setColor(role, QColor(p[key]))
    QApplication.setPalette(palette)
    return dark, p


def apply_chrome(window, dark, colors):
    if os.name != "nt":
        return
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        def colorref(value):
            color = QColor(value)
            return color.red() | color.green() << 8 | color.blue() << 16
        # 20 dark title bar, 33 rounded corners, 35 caption colour, 36 caption text colour (Windows 11).
        for attribute, value in [(20, int(dark)), (33, 2), (35, colorref(colors["bg"])),
                                 (36, colorref(colors["fg"]))]:
            data = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(int(window.winId()), attribute, ctypes.byref(data), 4)
    except OSError:
        pass
