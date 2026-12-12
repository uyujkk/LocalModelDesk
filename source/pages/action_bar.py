"""Fixed workbench actions outside the scrolling area."""
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QProgressBar, QVBoxLayout

from i18n import tr
from ui.theme import symbol
from ui.widgets import ElidedLabel, button


class ActionBar(QFrame):
    def __init__(self):
        self.available_width = 0
        super().__init__()
        self.setObjectName("actionBar")
        actions = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.actions = actions
        actions.setContentsMargins(24, 14, 24, 14)
        actions.setSpacing(12)
        info = QVBoxLayout()
        info.setSpacing(4)
        self.launch_title = ElidedLabel("selection")
        self.notice = ElidedLabel("muted")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        info.addWidget(self.launch_title)
        info.addWidget(self.notice)
        info.addWidget(self.progress)
        actions.addLayout(info, 1)
        details = button(tr('查看日志'), "link", 32)
        self.details = details
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        actions.addLayout(buttons)
        buttons.addWidget(details)
        self.plan_button = button(tr('下载预检'), "secondary", 44)
        buttons.addWidget(self.plan_button)
        self.start_button = button(tr('启动模型并打开 OpenCode'), "primary", 46)
        self.start_button.setMinimumWidth(184)
        buttons.addWidget(self.start_button, 1)
        for control in (details, self.plan_button):
            control.setAccessibleName(control.text())
            control.setToolTip(control.text())
        self.start_button.setAccessibleName(self.start_button.text())

    def adapt(self, width, height, busy):
        self.available_width = width
        compact, tiny = width < 710, width < 500
        vertical, horizontal = QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.LeftToRight
        self.actions.setDirection(vertical if compact else horizontal)
        self.actions.setContentsMargins(*((12, 8, 12, 8) if compact else (24, 14, 24, 14)))
        self.actions.setSpacing(6 if compact else 12)
        self.details.setText("" if width < 620 else self.details.accessibleName())
        self.plan_button.setText("" if tiny else self.plan_button.accessibleName())
        self.update_action_title()
        self.notice.setVisible(not compact or height >= 430 or busy)

    def update_action_title(self):
        action = self.start_button.accessibleName()
        if self.available_width < 620:
            action = {tr('启动模型并打开 OpenCode'): tr('启动 + OpenCode'),
                      tr('切换模型并打开 OpenCode'): tr('切换 + OpenCode'),
                      tr('重新加载并打开 OpenCode'): tr('重载 + OpenCode')}.get(action, action)
        self.start_button.setText(action)

    def show_action(self, state, *, needs_setup, busy, colors):
        profile = state.profile
        self.launch_title.setText(f"{profile.title}  ·  {profile.context_name}" + (tr(' · 图片输入') if profile.images else ""))
        if busy:
            action = tr('操作中') + "…"
        elif needs_setup:
            action = tr('设置部署路径')
        elif not state.linked:
            if state.reuse:
                action = tr('模型已就绪')
            elif state.active == state.profile:
                action = tr('重新加载模型')
            else:
                action = tr('切换模型') if state.active else tr('仅启动模型')
        elif state.reuse:
            action = tr('同步 OpenCode') if state.desktop else tr('打开 OpenCode')
        elif state.active == state.profile:
            action = tr('重新加载并打开 OpenCode')
        elif state.active:
            action = tr('切换模型并打开 OpenCode')
        else:
            action = tr('启动模型并打开 OpenCode')
        self.start_button.setAccessibleName(action)
        self.start_button.setToolTip(action)
        self.update_action_title()
        self.start_button.setIcon(symbol("settings" if needs_setup else "play",
                                         colors["accent_fg"] if self.start_button.isEnabled() else colors["subtle"], 16))
        self.start_button.graphicsEffect().setEnabled(self.start_button.isEnabled())
