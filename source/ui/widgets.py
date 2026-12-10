"""Reusable, theme-aware building blocks for the Local Model Desk interface."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)


def label(text: str, name: str = "", wrap: bool = False, plain: bool = False) -> QLabel:
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    item.setWordWrap(wrap)
    if plain:
        item.setTextFormat(Qt.TextFormat.PlainText)
    return item


def button(text: str, kind: str = "secondary", height: int = 38) -> QPushButton:
    item = QPushButton(text)
    item.setProperty("kind", kind)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.setMinimumHeight(height)
    return item


def repolish(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


class Card(QFrame):
    def __init__(self, name: str = "card", margins=(20, 18, 20, 18), spacing: int = 12):
        super().__init__()
        self.setObjectName(name)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(*margins)
        self.box.setSpacing(spacing)

    def header(self, title: str, subtitle: str = "", trailing: QWidget | None = None):
        row = QHBoxLayout()
        row.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(3)
        self.title_label = label(title, "cardTitle")
        words.addWidget(self.title_label)
        if subtitle:
            self.subtitle_label = label(subtitle, "muted", True)
            words.addWidget(self.subtitle_label)
        row.addLayout(words, 1)
        if trailing is not None:
            row.addWidget(trailing, 0, Qt.AlignmentFlag.AlignTop)
        self.box.addLayout(row)
        return row


class Pill(QLabel):
    """A rounded status label with a coloured dot; tone is neutral, accent, success, warn or danger."""
    def __init__(self, text: str = "", tone: str = "neutral", dot: bool = True):
        super().__init__()
        self.setObjectName("pill")
        self.dot = dot
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set(text, tone)

    def set(self, text: str, tone: str | None = None):
        self.setText(("●  " if self.dot else "") + text)
        if tone and tone != self.property("tone"):
            self.setProperty("tone", tone)
            repolish(self)


class Hint(QLabel):
    def __init__(self, text: str = "", tone: str = "neutral"):
        super().__init__(text)
        self.setObjectName("hint")
        self.setWordWrap(True)
        self.setProperty("tone", tone)

    def set(self, text: str, tone: str = "neutral"):
        self.setText(text)
        if tone != self.property("tone"):
            self.setProperty("tone", tone)
            repolish(self)


class Switch(QCheckBox):
    """A Fluent-style toggle switch; keeps QCheckBox's API (isChecked, setChecked, toggled)."""
    def __init__(self, text: str = ""):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.colors = {"accent": "#3366ff", "strong": "#cfd6e2", "surface": "#ffffff", "fg": "#0f172a",
                       "subtle": "#8b95a7", "accent_fg": "#ffffff"}
        self.setMinimumHeight(28)

    def set_colors(self, colors: dict):
        self.colors = colors
        self.update()

    def sizeHint(self):
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(44 + (12 + width if self.text() else 0), 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colors
        track = QRectF(1, (self.height() - 22) / 2, 42, 22)
        on = self.isChecked()
        enabled = self.isEnabled()
        if on:
            painter.setPen(Qt.PenStyle.NoPen)
            color = QColor(c["accent"])
            if not enabled:
                color.setAlpha(110)
            painter.setBrush(color)
        else:
            painter.setPen(QPen(QColor(c["subtle"] if enabled else c["strong"]), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(track, 11, 11)
        knob = 14 if on else 12
        x = track.right() - knob - 4 if on else track.left() + 5
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(c["accent_fg"] if on else (c["subtle"] if enabled else c["strong"])))
        painter.drawEllipse(QRectF(x, track.center().y() - knob / 2, knob, knob))
        if self.text():
            painter.setPen(QColor(c["fg"] if enabled else c["subtle"]))
            painter.setFont(self.font())
            painter.drawText(QRectF(56, 0, self.width() - 56, self.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class Tile(QFrame):
    clicked = Signal()

    def __init__(self, title: str, meta: str = "", note: str = "", badge: str = ""):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(title)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 11, 14, 11)
        box.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = label(title, "tileTitle", plain=True)
        top.addWidget(self.title)
        top.addStretch()
        if badge:
            chip = label(badge, "chip")
            top.addWidget(chip)
        box.addLayout(top)
        if meta:
            box.addWidget(label(meta, "tileMeta", True))
        if note:
            box.addWidget(label(note, "subtle", True))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_checked(self, checked: bool):
        self.setProperty("checked", checked)
        repolish(self)
        for child in self.findChildren(QLabel):
            repolish(child)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.EnabledChange:
            self.setProperty("enabled", self.isEnabled())
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
            repolish(self)

    def mouseReleaseEvent(self, event):
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class Choice(QWidget):
    """Single choice shown as segmented buttons or option tiles, with a QComboBox-like API."""
    currentIndexChanged = Signal(int)
    changed = Signal(object)

    def __init__(self, style: str = "segment", columns: int = 0):
        super().__init__()
        self.style_name = style
        self.columns = columns
        self.items: list[tuple[str, object]] = []
        self.widgets: list[QWidget] = []
        self.index = -1
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        if style == "segment":
            self.frame = QFrame()
            self.frame.setObjectName("segment")
            self.row = QHBoxLayout(self.frame)
            self.row.setContentsMargins(3, 3, 3, 3)
            self.row.setSpacing(2)
            outer.addWidget(self.frame)
        else:
            from PySide6.QtWidgets import QGridLayout
            self.row = QGridLayout()
            self.row.setSpacing(10)
            outer.addLayout(self.row)

    def set_items(self, items: list[dict]):
        """items: [{"text", "data", "meta"?, "note"?, "badge"?, "enabled"?, "tip"?}]"""
        for widget in self.widgets:
            widget.setParent(None)
            widget.deleteLater()
        self.items, self.widgets, self.index = [], [], -1
        for number, item in enumerate(items):
            self.items.append((item["text"], item["data"]))
            if self.style_name == "segment":
                widget = QPushButton(item["text"])
                widget.setObjectName("segmentButton")
                widget.setCheckable(True)
                widget.setCursor(Qt.CursorShape.PointingHandCursor)
                widget.clicked.connect(lambda _=False, i=number: self.pick(i))
                self.row.addWidget(widget, 1)
            else:
                widget = Tile(item["text"], item.get("meta", ""), item.get("note", ""), item.get("badge", ""))
                widget.clicked.connect(lambda i=number: self.pick(i))
                columns = self.columns or max(1, len(items))
                self.row.addWidget(widget, number // columns, number % columns)
            widget.setEnabled(item.get("enabled", True))
            if item.get("tip"):
                widget.setToolTip(item["tip"])
            self.widgets.append(widget)

    def pick(self, index: int):
        if index != self.index:
            self.setCurrentIndex(index)

    def _mark(self):
        for number, widget in enumerate(self.widgets):
            if isinstance(widget, QPushButton):
                widget.setChecked(number == self.index)
            else:
                widget.set_checked(number == self.index)

    # QComboBox-compatible surface
    def count(self):
        return len(self.items)

    def currentIndex(self):
        return self.index

    def setCurrentIndex(self, index: int):
        if not 0 <= index < len(self.items) or index == self.index:
            if 0 <= index < len(self.items):
                self._mark()
            return
        self.index = index
        self._mark()
        if not self.signalsBlocked():
            self.currentIndexChanged.emit(index)
            self.changed.emit(self.items[index][1])

    def currentData(self):
        return self.items[self.index][1] if 0 <= self.index < len(self.items) else None

    def currentText(self):
        return self.items[self.index][0] if 0 <= self.index < len(self.items) else ""

    def itemData(self, index):
        return self.items[index][1]

    def findData(self, data):
        return next((i for i, item in enumerate(self.items) if item[1] == data), -1)

    def findText(self, text):
        return next((i for i, item in enumerate(self.items) if item[0] == text), -1)

    def setCurrentText(self, text):
        self.setCurrentIndex(self.findText(text))

    def setCurrentData(self, data):
        self.setCurrentIndex(self.findData(data))


class BudgetBar(QWidget):
    """Context window split into input, compaction reserve and output."""
    def __init__(self):
        super().__init__()
        self.parts = [(1, "#3366ff"), (0, "#8b5cf6"), (0, "#cfd6e2")]
        self.track = "#e2e7ef"
        self.setFixedHeight(12)

    def set_parts(self, parts: list[tuple[float, str]], track: str):
        self.parts, self.track = parts, track
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())
        clip = QPainterPath()
        clip.addRoundedRect(rect, 6, 6)
        painter.setClipPath(clip)
        painter.fillRect(rect, QColor(self.track))
        total = sum(value for value, _ in self.parts) or 1
        x = 0.0
        for value, color in self.parts:
            width = rect.width() * value / total
            if width > 0:
                painter.fillRect(QRectF(x, 0, max(width - 2, 1), rect.height()), QColor(color))
            x += width


class Gauge(QWidget):
    """A horizontal range bar: allowed range, current limit marker and live draw."""
    def __init__(self):
        super().__init__()
        self.values = (0.0, 1.0, None, None, None)
        self.colors = {"track": "#e2e7ef", "fill": "#3366ff", "marker": "#0f172a", "default": "#8b95a7"}
        self.setFixedHeight(18)

    def set_values(self, minimum, maximum, limit, draw, default, colors):
        self.values = (float(minimum or 0), float(maximum or 1), limit, draw, default)
        self.colors = colors
        self.update()

    def paintEvent(self, _):
        low, high, limit, draw, default = self.values
        span = max(high, 1.0)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bar = QRectF(0, 5, self.width(), 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.colors["track"]))
        painter.drawRoundedRect(bar, 4, 4)
        if draw is not None:
            painter.setBrush(QColor(self.colors["fill"]))
            painter.drawRoundedRect(QRectF(0, 5, bar.width() * min(float(draw) / span, 1.0), 8), 4, 4)
        for value, key, width in ((default, "default", 1.5), (limit, "marker", 2.5)):
            if value is not None:
                x = bar.width() * min(float(value) / span, 1.0)
                painter.setPen(QPen(QColor(self.colors[key]), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(int(x), 1, int(x), self.height() - 1)
        if low > 0:
            x = bar.width() * low / span
            painter.setPen(QPen(QColor(self.colors["default"]), 1, Qt.PenStyle.DotLine))
            painter.drawLine(int(x), 2, int(x), self.height() - 2)


class StatTile(QFrame):
    def __init__(self, caption: str, value: str = "—", name: str = "statSmall"):
        super().__init__()
        self.setObjectName("inset")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 11, 14, 11)
        box.setSpacing(4)
        self.caption = label(caption, "statCaption")
        self.value = label(value, name, plain=True)
        box.addWidget(self.caption)
        box.addWidget(self.value)


class Toast(QFrame):
    """A transient notification anchored to the bottom-right corner of its parent."""
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        box = QHBoxLayout(self)
        box.setContentsMargins(14, 11, 16, 11)
        box.setSpacing(10)
        self.icon = QLabel()
        self.text = label("", "", True, plain=True)
        self.text.setMaximumWidth(380)
        box.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        box.addWidget(self.text, 1)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 60))
        self.setGraphicsEffect(shadow)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, icon, duration: int = 4200):
        self.text.setText(text[:300])
        self.icon.setPixmap(icon.pixmap(18, 18))
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.timer.start(duration)

    def place(self):
        parent = self.parentWidget()
        if parent:
            self.adjustSize()
            self.move(parent.width() - self.width() - 24, parent.height() - self.height() - 24)

    def mousePressEvent(self, event):
        self.hide()
