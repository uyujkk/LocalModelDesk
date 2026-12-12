"""Deployment drafts and appearance controls. Persistence belongs to the window."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QFileDialog, QHBoxLayout, QLineEdit, QPushButton

from i18n import tr
from ui.widgets import Card, Choice, button, label
from .base import ScrollPage


class SettingsPage(ScrollPage):
    save_requested = Signal()
    language_requested = Signal()

    def __init__(self, settings):
        super().__init__(tr('设置'), tr('部署位置、硬件模式、外观与语言。'), None, "06 · SETTINGS")
        box = self.body
        install = Card("card", (16, 18, 16, 18), 10)
        install.header(tr('Strata 部署'), tr('选择包含 agent、models 和 terminal 的根目录。'))
        self.root = QLineEdit(str(settings.get("root", r"E:\Strata-Qwen-Test")))
        self.root.setAccessibleName(tr('Strata 安装根目录'))
        self.browse_button = button(tr('浏览…'))
        self.browse_button.clicked.connect(self.browse)
        install.box.addLayout(self.path_row(self.root, self.browse_button))
        install.box.addWidget(label(tr('Strata 命令行（可选）'), "sectionTitle"))
        self.strata_cli = QLineEdit(str(settings.get("strata_cli", "")))
        self.strata_cli.setPlaceholderText(tr('留空自动选择 terminal 下最新版本的 strata.cmd'))
        self.strata_cli.setAccessibleName(tr('Strata 命令行（可选）'))
        self.browse_cli_button = button(tr('浏览…'))
        self.browse_cli_button.clicked.connect(self.browse_cli)
        install.box.addLayout(self.path_row(self.strata_cli, self.browse_cli_button))
        install.box.addWidget(label(tr("OpenCode Desktop 程序"), "sectionTitle"))
        self.opencode_exe = QLineEdit(str(settings.get("opencode_exe", "")))
        self.opencode_exe.setPlaceholderText(tr("留空自动查找已安装的 OpenCode"))
        self.opencode_exe.setAccessibleName(tr("OpenCode Desktop 程序"))
        self.browse_opencode_button = button(tr("浏览…"))
        self.browse_opencode_button.clicked.connect(self.browse_opencode)
        install.box.addLayout(self.path_row(self.opencode_exe, self.browse_opencode_button))
        self.cli_state = label("", "subtle", True, plain=True)
        install.box.addWidget(self.cli_state)
        self.save_button = button(tr('保存部署设置'), "primary")
        self.save_button.clicked.connect(self.save_requested.emit)
        install.box.addWidget(self.save_button, 0, Qt.AlignmentFlag.AlignLeft)
        box.addWidget(install)

        hardware = Card("card", (16, 18, 16, 18), 10)
        hardware.header(tr('显卡模式'), tr('自动：检测到两张及以上 NVIDIA 显卡时以 0 号为主卡、1 号为辅助卡启动；单卡时不传显卡角色。'))
        self.gpu_mode = Choice("segment")
        self.gpu_mode.set_items([{"text": tr('自动'), "data": "auto"}, {"text": tr('双卡模式'), "data": "dual"},
                                 {"text": tr('单卡模式'), "data": "single"}])
        self.gpu_mode.setCurrentData(settings.get("gpu_mode", "auto"))
        if self.gpu_mode.currentIndex() < 0:
            self.gpu_mode.setCurrentIndex(0)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.gpu_mode)
        mode_row.addStretch()
        hardware.box.addLayout(mode_row)
        self.gpu_state = label(tr('尚未检测显卡。'), "subtle", True)
        hardware.box.addWidget(self.gpu_state)
        box.addWidget(hardware)

        appearance = Card("card", (16, 18, 16, 18), 10)
        appearance.header(tr('外观'), tr('跟随 Windows，或选择喜欢的明暗主题。'))
        self.theme = Choice("segment")
        self.theme.set_items([{"text": tr('跟随系统'), "data": "system"}, {"text": tr('浅色'), "data": "light"},
                              {"text": tr('深色'), "data": "dark"}])
        self.theme.setCurrentData(settings.get("theme", "system"))
        if self.theme.currentIndex() < 0:
            self.theme.setCurrentIndex(0)
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.theme)
        theme_row.addStretch()
        appearance.box.addLayout(theme_row)
        appearance.box.addSpacing(6)
        appearance.box.addWidget(label(tr("界面语言"), "sectionTitle"))
        appearance.box.addWidget(label(tr("保存后重新打开应用，语言设置即可生效。"), "subtle", True))
        language_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.language_row = language_row
        self.language_choice = Choice("segment")
        self.language_choice.set_items([{"text": tr("跟随系统"), "data": "system"},
                                        {"text": "简体中文", "data": "zh"}, {"text": "English", "data": "en"}])
        self.language_choice.setCurrentData(settings.get("language", "system"))
        if self.language_choice.currentIndex() < 0:
            self.language_choice.setCurrentIndex(0)
        language_row.addWidget(self.language_choice)
        self.save_language = button(tr("保存语言"))
        self.save_language.clicked.connect(self.language_requested.emit)
        language_row.addWidget(self.save_language)
        language_row.addStretch()
        appearance.box.addLayout(language_row)
        box.addWidget(appearance)

        about = Card("card", (16, 18, 16, 18), 8)
        about.header(tr('使用说明'))
        for text in [tr('关闭控制台后，已运行的模型和 OpenCode 会继续工作。'),
                     tr('停止模型会中断生成；强制退出 OpenCode 前会再次确认。'),
                     tr('切换模型或上下文前会备份 OpenCode 配置；目录外的模型服务不会被停止或替换。')]:
            about.box.addWidget(label("•  " + text, "muted", True))
        box.addWidget(about)
        box.addStretch()

    def path_row(self, edit: QLineEdit, browse: QPushButton):
        row = QHBoxLayout()
        row.setSpacing(8)
        edit.setMinimumHeight(40)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        return row

    def browse(self):
        selected = QFileDialog.getExistingDirectory(self, tr('选择 Strata 安装根目录'), self.root.text())
        if selected:
            self.root.setText(selected)

    def browse_cli(self):
        selected, _ = QFileDialog.getOpenFileName(self, tr('选择 strata.cmd'), self.strata_cli.text() or self.root.text(),
                                                  "Strata (strata.cmd)")
        if selected:
            self.strata_cli.setText(selected)

    def browse_opencode(self):
        selected, _ = QFileDialog.getOpenFileName(self, tr("选择 OpenCode Desktop 程序"),
                                                  self.opencode_exe.text() or self.root.text(), "OpenCode (*.exe)")
        if selected:
            self.opencode_exe.setText(selected)

    def set_busy(self, busy):
        for control in (self.root, self.browse_button, self.save_button, self.opencode_exe,
                        self.browse_opencode_button, self.strata_cli, self.browse_cli_button, self.gpu_mode):
            control.setEnabled(not busy)

    def adapt(self, width):
        super().adapt(width)
        self.language_row.setDirection(QBoxLayout.Direction.TopToBottom if width < 710 else QBoxLayout.Direction.LeftToRight)
