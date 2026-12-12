"""Workbench composition, responsive layout and presentation of launch state."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QGridLayout, QVBoxLayout, QWidget

from i18n import tr
from launch import LaunchState
from ui.theme import symbol
from ui.widgets import StatTile, StatusChip, Switch, button, glow, label
from .action_bar import ActionBar
from .base import ScrollPage
from .model_picker import ModelPicker
from .preview import LaunchPreview


class WorkbenchPage(QWidget):
    def __init__(self, catalog, initial, linked):
        super().__init__()
        self.bar = ActionBar()
        self.status_pill = StatusChip(tr('未连接'))
        self.command_button = button(tr('搜索命令…') + "      Ctrl K", "command", 36)
        self.command_button.setToolTip(tr('命令面板（Ctrl+K）'))
        self.command_button.setAccessibleName(tr('命令面板（Ctrl+K）'))
        self.refresh_button = button(tr('刷新'), "subtle")
        scroll = ScrollPage(tr('本地工作台'), trailing=[self.status_pill, self.command_button, self.refresh_button])
        scroll.margins = (24, 18, 24, 18)
        self.scroll = scroll
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.bar)
        box = scroll.body
        box.setSpacing(14)
        self.kpis = QGridLayout()
        self.kpis.setSpacing(10)
        self.running_tile = StatTile(tr('当前模型'), elide=True)
        self.engine_tile = StatTile("Strata Control", elide=True)
        self.gpu_tile = StatTile(tr('显卡模式'))
        self.disk_tile = StatTile(tr('磁盘剩余'))
        self.disk_value = self.disk_tile.value
        for tile in (self.running_tile, self.engine_tile, self.gpu_tile, self.disk_tile):
            tile.setObjectName("kpi")
        self.kpi_columns = 0
        box.addLayout(self.kpis)

        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(14)
        self.picker = ModelPicker(catalog, initial)
        self.preview = LaunchPreview()
        self.columns.addWidget(self.picker, 3)
        self.columns.addWidget(self.preview, 2)
        box.addLayout(self.columns)

        session = QFrame()
        session.setObjectName("card")
        row = QBoxLayout(QBoxLayout.Direction.LeftToRight, session)
        self.session_row = row
        row.setContentsMargins(18, 12, 18, 12)
        row.setSpacing(10)
        desktop = QVBoxLayout()
        desktop.setSpacing(3)
        self.open_desktop = Switch(tr('联动 OpenCode'))
        self.open_desktop.setToolTip(tr('关闭后仅启动模型，不打开或修改 OpenCode。'))
        self.open_desktop.setChecked(linked)
        desktop.addWidget(self.open_desktop, 0, Qt.AlignmentFlag.AlignLeft)
        self.desktop_status = label(tr('未运行'), "muted", True)
        desktop.addWidget(self.desktop_status)
        row.addLayout(desktop, 1)
        self.close_button = button(tr('关闭 OpenCode'))
        self.unload_button = button(tr('卸载模型'))
        self.unload_button.setToolTip(tr('停止模型服务，保留磁盘上的模型文件。'))
        self.all_button = button(tr('全部关闭'), "danger")
        self.all_button.setToolTip(tr('先退出代码助手，再卸载模型。'))
        self.session_buttons = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        for control in (self.close_button, self.unload_button, self.all_button):
            self.session_buttons.addWidget(control)
        row.addLayout(self.session_buttons)
        box.addWidget(session)
        box.addStretch()

        self.controls = {"start": self.bar.start_button, "plan": self.bar.plan_button,
                         "unload": self.unload_button, "close": self.close_button, "all": self.all_button}

    def adapt(self, width, height, busy):
        narrow = width < 890
        compact = width < 710
        tiny = width < 500
        vertical, horizontal = QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.LeftToRight
        self.scroll.adapt(width)
        self.picker.adapt(width)
        self.bar.adapt(width, height, busy)
        self.session_row.setDirection(vertical if compact else horizontal)
        self.session_buttons.setDirection(vertical if width < 560 else horizontal)
        self.preview.preview_header.setDirection(vertical if tiny else horizontal)
        columns = 2 if width < 640 else 4
        if columns != self.kpi_columns:
            self.kpi_columns = columns
            tiles = (self.running_tile, self.engine_tile, self.gpu_tile, self.disk_tile)
            for i, tile in enumerate(tiles):
                self.kpis.removeWidget(tile)
                self.kpis.addWidget(tile, i // columns, i % columns)
                self.kpis.setColumnStretch(i, (5, 2, 2, 2)[i] if columns == 4 else (3, 2, 0, 0)[i])
        self.command_button.setText("" if width < 410 else "Ctrl K" if narrow else tr('搜索命令…') + "      Ctrl K")
        self.columns.setDirection(vertical if narrow else horizontal)
        self.preview.setMaximumWidth(16777215 if narrow else 460)

    def set_colors(self, p, dark):
        self.scroll.set_colors(p)
        self.status_pill.set_colors(p)
        self.refresh_button.setIcon(symbol("refresh", p["muted"], 16))
        self.bar.plan_button.setIcon(symbol("download", p["muted"], 16))
        self.bar.details.setIcon(symbol("logs", p["accent2"], 16))
        self.close_button.setIcon(symbol("close", p["muted"], 14))
        self.unload_button.setIcon(symbol("stop", p["muted"], 14))
        self.all_button.setIcon(symbol("power", p["danger"], 14))
        self.picker.images_pick.set_colors(p)
        self.open_desktop.set_colors(p)
        glow(self.bar.start_button, p["accent"], 34, 120 if dark else 90)
        self.command_button.setIcon(symbol("search", p["muted"], 16))

    def set_busy(self, busy, polling):
        self.picker.set_busy(busy)
        self.open_desktop.setEnabled(not busy)
        self.refresh_button.setEnabled(not busy and not polling)
        self.bar.progress.setVisible(busy)

    def show_state(self, state: LaunchState, *, busy, operation_label, colors):
        actions = state.actions(busy=busy)
        self.needs_setup = actions.needs_setup
        self.preview.match_button.setVisible(actions.match_visible)
        self.preview.match_button.setEnabled(actions.match)
        self.bar.plan_button.setEnabled(actions.plan)
        self.close_button.setEnabled(actions.close)
        self.unload_button.setEnabled(actions.unload)
        self.all_button.setEnabled(actions.close_all)
        self.bar.start_button.setEnabled(actions.start)
        self.preview.show_profile(state.profile, colors)
        self.preview.show_hint(state, busy=busy, operation_label=operation_label, needs_setup=self.needs_setup)
        self.bar.show_action(state, needs_setup=self.needs_setup, busy=busy, colors=colors)
        self.bar.notice.setVisible(self.bar.available_width >= 710 or self.window().height() >= 430 or busy)
