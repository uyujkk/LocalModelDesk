"""GPU power controls. The window supplies confirmation and background execution."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout

from gpu_power import query_gpus, set_power_limit, watts_value
from i18n import tr
from ui.theme import LIGHT, symbol
from ui.widgets import Card, Gauge, Hint, Pill, StatTile, button, label
from .base import ScrollPage


class PowerPage(ScrollPage):
    detected = Signal(int)
    logged = Signal(str)
    notified = Signal(str, str)

    def __init__(self, submit, confirm):
        refresh = button(tr('刷新读数'))
        super().__init__(tr('显卡功耗'), tr('按显卡设置功耗上限。应用时可能需要 Windows 管理员授权。'),
                         [refresh], "04 · GPU POWER")
        self.submit = submit
        self.confirm = confirm
        self.busy = False
        self.layouts = []
        self.available_width = self.width()
        self.refresh_button = refresh
        refresh.clicked.connect(self.refresh)
        self.set_colors(LIGHT)
        box = self.body
        self.status = Hint(tr('等待读取 NVIDIA 显卡。'))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.status)
        self.cards = QVBoxLayout()
        self.cards.setSpacing(14)
        box.addLayout(self.cards)
        box.addStretch()

    def refresh(self):
        if self.busy or not self.refresh_button.isEnabled():
            return
        self.refresh_button.setEnabled(False)
        self.status.set(tr('正在读取 NVIDIA 驱动…'))
        self.submit(lambda _: query_gpus(), self.set_cards, self.error)

    def error(self, message):
        self.busy = False
        self.refresh_button.setEnabled(True)
        self.status.set(tr('功耗操作失败：{0}', message), "danger")
        self.logged.emit(tr('显卡功耗：{0}', message))

    def set_cards(self, cards, message=None):
        self.busy = False
        self.refresh_button.setEnabled(True)
        self.detected.emit(len(cards))
        self.layouts.clear()
        while self.cards.count():
            self.cards.takeAt(0).widget().deleteLater()
        self.status.set(message or (
            tr('已读取 {0} 张 NVIDIA 显卡。', len(cards)) if cards else tr('驱动未返回 NVIDIA 显卡。')
        ), "success" if message else "neutral")

        def display(value):
            return f"{value:g} W" if value is not None else tr('不可用')

        for gpu in cards:
            card = Card("card", (22, 18, 22, 18), 10)
            head = QHBoxLayout()
            title = label(f"GPU {gpu.index}   {gpu.name}", "cardTitle", True, plain=True)
            head.addWidget(title, 1)
            head.addWidget(Pill(tr('可调整') if gpu.adjustable else tr('只读'), "accent" if gpu.adjustable else "neutral", False))
            card.box.addLayout(head)
            stats = QGridLayout()
            tiles = []
            stats.setSpacing(10)
            for caption, value in [(tr('当前上限'), display(gpu.current)), (tr('当前读数'), display(gpu.draw)),
                                   (tr('默认'), display(gpu.default)),
                                   (tr('可设范围'), f"{display(gpu.minimum)} – {display(gpu.maximum)}")]:
                tiles.append(StatTile(caption, value))
            card.box.addLayout(stats)
            gauge = Gauge()
            gauge.set_values(gpu.minimum, gpu.maximum, gpu.current, gpu.draw, gpu.default,
                             self.gauge_colors)
            card.box.addWidget(gauge)
            card.box.addWidget(label(tr('蓝色为当前读数，深色竖线为当前上限，灰线为默认值。'), "subtle", True))
            row = None
            if gpu.adjustable:
                row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
                row.setSpacing(8)
                fields = QHBoxLayout()
                watts = QLineEdit(format(gpu.current, "f"))
                watts.setAccessibleName(tr('GPU {0} 目标功耗上限（瓦）', gpu.index))
                watts.setMaximumWidth(120)
                watts.setMaxLength(12)
                watts.setMinimumHeight(38)
                fields.addWidget(label(tr('目标上限'), "muted"))
                fields.addWidget(watts)
                fields.addWidget(label("W", "muted"))
                row.addLayout(fields)
                controls = QHBoxLayout()
                apply = button(tr('应用'), "primary")
                apply.clicked.connect(lambda _, item=gpu, edit=watts: self.change_power(
                    item, watts_value(edit.text().strip()), False,
                ))
                controls.addWidget(apply)
                reset = button(tr('恢复默认'))
                reset.setEnabled(gpu.accepts(gpu.default))
                reset.clicked.connect(lambda _, item=gpu: self.change_power(item, item.default, True))
                controls.addWidget(reset)
                controls.addStretch()
                row.addLayout(controls, 1)
                card.box.addLayout(row)
            else:
                card.box.addWidget(label(tr('驱动未提供可调整的功耗范围。'), "muted"))
            self.cards.addWidget(card)
            self.layouts.append((stats, tiles, row))
        self.adapt(self.available_width)

    def adapt(self, width):
        super().adapt(width)
        self.available_width = width
        columns = 1 if width < 450 else 2 if width < 800 else 4
        for grid, tiles, row in self.layouts:
            if grid.count() != len(tiles) or grid.getItemPosition(len(tiles) - 1)[1] != columns - 1:
                for i, tile in enumerate(tiles):
                    grid.removeWidget(tile)
                    grid.addWidget(tile, i // columns, i % columns)
            if row:
                row.setDirection(QBoxLayout.Direction.TopToBottom if width < 640 else QBoxLayout.Direction.LeftToRight)

    def change_power(self, gpu, target, reset):
        if self.busy or not self.refresh_button.isEnabled():
            return
        if not gpu.accepts(target):
            self.status.set(
                tr('请输入 GPU {0} 允许的瓦数（{1}–{2} W）。', gpu.index, format(gpu.minimum, 'g'), format(gpu.maximum, 'g')),
                "warn")
            return
        action = tr('恢复默认') if reset else tr('应用')
        if not self.confirm(tr('{0}功耗上限', action), tr('将 GPU {0}（{1}）设为 {2} W。', gpu.index, gpu.name, format(target, 'g')), action):
            return
        self.busy = True
        self.refresh_button.setEnabled(False)
        self.status.set(tr('正在应用并读取驱动结果…'))
        message = tr('GPU {0} 已确认设为 {1} W。', gpu.index, format(target, 'g'))
        def done(cards):
            self.set_cards(cards, message)
            self.logged.emit(message)
            self.notified.emit(message, "check")
        self.submit(lambda _: set_power_limit(gpu.uuid, target), done, self.error)


    def set_colors(self, colors):
        super().set_colors(colors)
        self.refresh_button.setIcon(symbol("refresh", colors["muted"], 16))
        self.gauge_colors = {"track": colors["border"], "fill": colors["accent"],
                             "marker": colors["fg"], "default": colors["subtle"]}
        for gauge in self.findChildren(Gauge):
            gauge.set_values(*gauge.values, self.gauge_colors)
