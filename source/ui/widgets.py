"""Reusable, theme-aware building blocks for the Local Model Desk interface."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)


def label(text: str, name: str = "", wrap: bool = False, plain: bool = False) -> QLabel:
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    item.setWordWrap(wrap)
    if plain:
        item.setTextFormat(Qt.TextFormat.PlainText)
    return item


class ElidedLabel(QLabel):
    """A single line that retains its full value for resizing and tooltips."""
    def __init__(self, name: str):
        super().__init__()
        self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.full_text = ""

    def setText(self, text: str):
        self.full_text = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.fit()

    def fit(self):
        super().setText(self.fontMetrics().elidedText(
            self.full_text, Qt.TextElideMode.ElideRight, self.contentsRect().width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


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
        box.setContentsMargins(12, 9, 12, 9)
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
            box.addWidget(label(meta, "tileMeta", True, plain=True))
        if note:
            box.addWidget(label(note, "subtle", True, plain=True))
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
            self.row = QGridLayout(self.frame)
            self.row.setContentsMargins(3, 3, 3, 3)
            self.row.setSpacing(2)
            outer.addWidget(self.frame)
        else:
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
            else:
                widget = Tile(item["text"], item.get("meta", ""), item.get("note", ""), item.get("badge", ""))
                widget.clicked.connect(lambda i=number: self.pick(i))
            widget.setEnabled(item.get("enabled", True))
            if item.get("tip"):
                widget.setToolTip(item["tip"])
            self.widgets.append(widget)
        self.arrange()

    def set_columns(self, columns: int):
        if columns != self.columns:
            self.columns = columns
            self.arrange()

    def arrange(self):
        # Reposition the existing controls so a resize does not change the selection.
        columns = self.columns or max(1, len(self.widgets))
        for i in range(self.row.columnCount()):
            self.row.setColumnStretch(i, 0)
        for i, widget in enumerate(self.widgets):
            self.row.removeWidget(widget)
            self.row.addWidget(widget, i // columns, i % columns)
            self.row.setColumnStretch(i % columns, 1)

    def pick(self, index: int):
        # A checkable button toggles before clicked(). Restore it on a repeated pick.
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
    def __init__(self, caption: str, value: str = "—", name: str = "statSmall", *, elide=False):
        super().__init__()
        self.setObjectName("inset")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 11, 14, 11)
        box.setSpacing(4)
        self.caption = label(caption, "statCaption")
        self.value = ElidedLabel(name) if elide else label(value, name, plain=True)
        if elide:
            self.value.setText(value)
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
            self.text.setMaximumWidth(min(380, parent.width() - 110))
            self.adjustSize()
            self.move(max(8, parent.width() - self.width() - 24), max(8, parent.height() - self.height() - 124))

    def mousePressEvent(self, event):
        self.hide()


def glow(widget: QWidget, color: str, blur: int = 36, alpha: int = 150):
    """A soft neon halo around a widget (a coloured, unoffset drop shadow)."""
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsDropShadowEffect):
        effect = QGraphicsDropShadowEffect(widget)
        widget.setGraphicsEffect(effect)
    shade = QColor(color)
    shade.setAlpha(alpha)
    effect.setColor(shade)
    effect.setBlurRadius(blur)
    effect.setOffset(0, 0)
    return effect


class AuroraBackground(QWidget):
    """The window backdrop: three soft aurora blooms and a faint dot grid, cached per size and theme."""
    def __init__(self):
        super().__init__()
        self.colors: dict = {}
        self.cache: QPixmap | None = None

    def set_colors(self, colors: dict):
        self.colors = colors
        self.cache = None
        self.update()

    def resizeEvent(self, event):
        self.cache = None
        super().resizeEvent(event)

    def render_cache(self):
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(int(self.width() * ratio), int(self.height() * ratio))
        pixmap.setDevicePixelRatio(ratio)
        c = self.colors
        pixmap.fill(QColor(c.get("bg", "#06070d")))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        alpha = int(c.get("aurora_alpha", "70"), 16)
        for key, (x, y, r) in (("aurora1", (0.18, -0.05, 0.62)), ("aurora2", (0.92, 0.08, 0.55)),
                               ("aurora3", (0.62, 1.05, 0.58))):
            center = QPointF(w * x, h * y)
            radius = max(w, h) * r
            gradient = QRadialGradient(center, radius)
            color = QColor(c.get(key, "#7c3aed"))
            color.setAlpha(alpha)
            gradient.setColorAt(0.0, color)
            color.setAlpha(alpha // 3)
            gradient.setColorAt(0.45, color)
            color.setAlpha(0)
            gradient.setColorAt(1.0, color)
            painter.fillRect(QRectF(0, 0, w, h), QBrush(gradient))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(c.get("grid", "#10ffffff")))
        step = 28
        for gx in range(step // 2, w, step):
            for gy in range(step // 2, h, step):
                painter.drawEllipse(QPointF(gx, gy), 0.9, 0.9)
        painter.end()
        self.cache = pixmap

    def paintEvent(self, event):
        if self.cache is None or self.cache.deviceIndependentSize().toSize() != self.size():
            self.render_cache()
        painter = QPainter(self)
        painter.drawPixmap(event.rect(), self.cache, QRectF(event.rect().topLeft() * self.cache.devicePixelRatio(),
                                                             event.rect().size() * self.cache.devicePixelRatio()).toRect())


class GradientLabel(QLabel):
    """Display text filled with the cyan → violet → pink accent gradient."""
    def __init__(self, text: str, name: str = "pageTitle"):
        super().__init__(text)
        self.setObjectName(name)
        self.stops = ("#22d3ee", "#8b7cff", "#f472b6")

    def set_colors(self, colors: dict):
        self.stops = (colors["accent2"], colors["accent"], colors["accent3"])
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(self.font())
        width = self.fontMetrics().horizontalAdvance(self.text()) or self.width()
        gradient = QLinearGradient(0, 0, width, 0)
        gradient.setColorAt(0.0, QColor(self.stops[0]))
        gradient.setColorAt(0.55, QColor(self.stops[1]))
        gradient.setColorAt(1.0, QColor(self.stops[2]))
        painter.setPen(QPen(QBrush(gradient), 1))
        painter.drawText(self.contentsRect(), int(self.alignment()) | Qt.AlignmentFlag.AlignVCenter, self.text())


class PulseDot(QWidget):
    """A status dot; live tones emit a slow expanding ring, like a heartbeat."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(16, 16)
        self.color = QColor("#9aa3bd")
        self.live = False
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.tick)

    def set_state(self, color: str, live: bool):
        self.color, self.live = QColor(color), live
        self.sync_animation()
        self.update()

    def sync_animation(self):
        window = self.window()
        if self.live and self.isVisible() and window.isActiveWindow() and not window.isMinimized():
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_animation()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def tick(self):
        self.phase = (self.phase + 0.035) % 1.0
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        if self.live:
            ring = QColor(self.color)
            ring.setAlphaF(0.55 * (1 - self.phase))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ring)
            radius = 3.5 + 4.5 * self.phase
            painter.drawEllipse(center, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.color)
        painter.drawEllipse(center, 3.5, 3.5)


class StatusChip(QFrame):
    """A rounded status chip with a pulse dot; text() reads the label, as with Pill."""
    TONES = {"neutral": "muted", "accent": "accent", "success": "success", "warn": "warn", "danger": "danger"}

    def __init__(self, text: str = "", tone: str = "neutral"):
        super().__init__()
        self.setObjectName("pill")
        self.colors: dict = {}
        box = QHBoxLayout(self)
        box.setContentsMargins(10, 4, 13, 4)
        box.setSpacing(6)
        self.dot = PulseDot()
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.dot)
        box.addWidget(self.label)
        self.tone = tone
        self.set(text, tone)

    def text(self) -> str:
        return self.label.text()

    def set_colors(self, colors: dict):
        self.colors = colors
        self.set(self.label.text(), self.tone)

    def set(self, text: str, tone: str | None = None):
        self.label.setText(text)
        if tone:
            self.tone = tone
            if tone != self.property("tone"):
                self.setProperty("tone", tone)
                repolish(self)
                repolish(self.label)
        color = self.colors.get(self.TONES.get(self.tone, "muted"), "#9aa3bd")
        self.dot.set_state(color, self.tone in ("success", "accent"))


class ContextRing(QWidget):
    """A HUD-style 300° ring: usable input, compaction reserve and output share the context window."""
    def __init__(self, size: int = 156):
        super().__init__()
        self.setFixedSize(size, size)
        self.parts: list[tuple[float, str]] = []
        self.colors = {"border": "#17ffffff", "fg": "#eef1ff", "subtle": "#5f6882",
                       "accent": "#8b7cff", "accent2": "#22d3ee"}
        self.text = "—"
        self.caption = "CONTEXT"

    def set_values(self, parts, text: str, colors: dict, caption: str = "CONTEXT"):
        self.parts, self.text, self.colors, self.caption = parts, text, colors, caption
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.colors
        inset = 12
        rect = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)
        span, start = 300.0, 240.0          # degrees, clockwise from the lower left
        track = QPen(QColor(c["border"]), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(rect, int(start * 16), int(-span * 16))
        ticks = QPen(QColor(c["subtle"]), 1)
        painter.setPen(ticks)
        center = rect.center()
        for index in range(31):
            angle = math.radians(start - span * index / 30)
            outer = rect.width() / 2 + 9
            inner = outer - (5 if index % 5 == 0 else 2.5)
            painter.drawLine(QPointF(center.x() + inner * math.cos(angle), center.y() - inner * math.sin(angle)),
                             QPointF(center.x() + outer * math.cos(angle), center.y() - outer * math.sin(angle)))
        total = sum(value for value, _ in self.parts) or 1
        cursor = start
        for number, (value, color) in enumerate(self.parts):
            sweep = span * value / total
            if sweep <= 0:
                continue
            if number == 0:
                gradient = QConicalGradient(center, start)
                gradient.setColorAt(0.0, QColor(c["accent2"]))
                gradient.setColorAt(span / 360.0, QColor(c["accent"]))
                brush = QBrush(gradient)
            else:
                brush = QBrush(QColor(color))
            pen = QPen(brush, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            gap = 1.5 if number else 0
            painter.drawArc(rect, int((cursor - gap) * 16), int(-(max(sweep - gap, 0.5)) * 16))
            cursor -= sweep
        font = QFont(self.font())
        font.setFamilies(["Cascadia Mono", "JetBrains Mono", "Consolas"])
        font.setPixelSize(int(self.height() * 0.2))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(c["fg"]))
        painter.drawText(QRectF(0, self.height() * 0.30, self.width(), self.height() * 0.30),
                         Qt.AlignmentFlag.AlignCenter, self.text)
        font.setPixelSize(max(9, int(self.height() * 0.065)))
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        painter.setFont(font)
        painter.setPen(QColor(c["subtle"]))
        painter.drawText(QRectF(0, self.height() * 0.58, self.width(), self.height() * 0.12),
                         Qt.AlignmentFlag.AlignCenter, self.caption)


class CommandPalette(QDialog):
    """Ctrl+K: type to filter every action and page, Enter runs it, Esc closes."""
    def __init__(self, parent: QWidget, commands: list[tuple[str, str, object]], placeholder: str):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.commands = commands
        self.chosen = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        frame = QFrame()
        frame.setObjectName("palette")
        outer.addWidget(frame)
        glow(frame, "#000000", 40, 110)
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 4, 12, 10)
        box.setSpacing(4)
        self.search = QLineEdit()
        self.search.setPlaceholderText(placeholder)
        self.search.setAccessibleName(placeholder)
        self.list = QListWidget()
        self.list.setObjectName("paletteList")
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        box.addWidget(self.search)
        box.addWidget(self.list)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.run_current)
        self.list.itemActivated.connect(lambda _: self.run_current())
        self.search.installEventFilter(self)
        self.setFixedWidth(min(600, parent.width() - 12))
        self.max_rows = max(2, min(9, (parent.height() - 145) // 40))
        self.filter("")

    def filter(self, text: str):
        words = text.casefold().split()
        self.list.clear()
        for title, keywords, action in self.commands:
            haystack = f"{title} {keywords}".casefold()
            if all(word in haystack for word in words):
                item = QListWidgetItem(title)
                item.setData(Qt.ItemDataRole.UserRole, action)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        rows = min(max(self.list.count(), 1), self.max_rows)
        self.list.setFixedHeight(rows * 40 + 14)
        self.adjustSize()

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == event.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if event.key() == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(row, self.list.count() - 1)))
                return True
        return super().eventFilter(watched, event)

    def run_current(self):
        item = self.list.currentItem()
        if item is not None:
            self.chosen = item.data(Qt.ItemDataRole.UserRole)
            self.accept()

    def open_over(self, window: QWidget):
        self.adjustSize()
        top = window.mapToGlobal(window.rect().topLeft())
        self.move(top.x() + (window.width() - self.width()) // 2,
                  top.y() + max(0, min(90, window.height() - self.height() - 8)))
        self.search.setFocus()
        return self.exec()
