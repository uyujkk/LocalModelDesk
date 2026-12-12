"""Shared scrollable page with a responsive header."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from catalog import context_name
from ui.widgets import GradientLabel, label


def tokens(value: int) -> str:
    if value % 1024:
        return f"{value:,}"
    return context_name(value)


class ScrollPage(QScrollArea):
    def __init__(self, title, subtitle="", trailing=None, eyebrow=""):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.viewport().setAutoFillBackground(False)
        content = QWidget()
        content.setObjectName("page")
        box = QVBoxLayout(content)
        box.setContentsMargins(32, 26, 32, 20)
        box.setSpacing(16)
        header = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        header.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(4)
        if eyebrow:
            words.addWidget(label(eyebrow, "eyebrow"))
        heading = GradientLabel(title)
        self.heading = heading
        words.addWidget(heading)
        if subtitle:
            words.addWidget(label(subtitle, "pageSubtitle", True))
        header.addLayout(words, 1)
        if trailing:
            tools = QHBoxLayout()
            tools.setSpacing(6)
            for widget in trailing:
                tools.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
            header.addLayout(tools)
        self.body = box
        self.header = header
        box.addLayout(header)
        self.setWidget(content)
        self.margins = (32, 26, 32, 20)

    def adapt(self, width):
        compact = width < 710
        self.body.setContentsMargins(*((12, 12, 12, 14) if compact else self.margins))
        self.header.setDirection(QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight)

    def set_colors(self, colors):
        self.heading.set_colors(colors)
