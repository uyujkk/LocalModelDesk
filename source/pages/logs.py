"""Log display, copy and export."""
from pathlib import Path
import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit

from i18n import tr
from ui.theme import symbol
from ui.widgets import button
from .base import ScrollPage


class LogsPage(ScrollPage):
    copied = Signal(str, str)
    save_failed = Signal(str)

    def __init__(self):
        copy = button(tr('复制日志'))
        save = button(tr('保存日志…'))
        clear = button(tr('清空显示'), "subtle")
        super().__init__(tr('运行日志'), tr('模型启动、停止和配置更新的实际输出。'), [clear, copy, save], "05 · LOGS")
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(self.logs.toPlainText()),
                                      self.copied.emit(tr('日志已复制。'), "copy")))
        save.clicked.connect(self.save_log)
        clear.clicked.connect(lambda: self.logs.clear())
        self.log_buttons = (copy, save, clear)
        for item in self.log_buttons:
            item.setAccessibleName(item.text())
            item.setToolTip(item.text())
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(3000)
        self.logs.setObjectName("logs")
        self.logs.setMinimumHeight(460)
        self.logs.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.body.addWidget(self.logs, 1)

    def save_log(self):
        path, _ = QFileDialog.getSaveFileName(self, tr('保存运行日志'), "LocalModelDesk-log.txt", tr('文本文件 (*.txt)'))
        if path:
            try:
                Path(path).write_text(self.logs.toPlainText(), encoding="utf-8")
            except OSError as exc:
                self.save_failed.emit(str(exc))

    def append(self, text):
        self.logs.appendPlainText(time.strftime("%H:%M:%S") + "  " + text)

    def adapt(self, width):
        super().adapt(width)
        for item in self.log_buttons:
            item.setText("" if width < 500 else item.accessibleName())

    def set_colors(self, colors):
        super().set_colors(colors)
        for item, glyph in zip(self.log_buttons, ("copy", "save", "delete")):
            item.setIcon(symbol(glyph, colors["muted"], 16))
