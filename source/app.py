"""Local Model Desk 1.0 — Python / PySide6 desktop shell."""
from __future__ import annotations

from i18n import set_language, tr

import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import time
import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QLocale, Signal, Slot, Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap, QPalette, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QStackedWidget,
    QVBoxLayout, QWidget,
)

import catalog as model_catalog
from catalog import context_name, localized
from gpu_power import query_gpus, set_power_limit, watts_value
from controller import Controller, DEFAULT_PROFILE, Profile, external_model, running_profile, loaded
from ui.theme import DARK, LIGHT, stylesheet, symbol
from ui.widgets import (AuroraBackground, Card, Choice, CommandPalette, ContextRing, Gauge, GradientLabel, Hint, Pill,
                        StatTile, StatusChip, Switch, Toast, button, divider, glow, label)

VERSION = "1.0.0"
APP_NAME = "Local Model Desk"
ASSETS = Path(__file__).resolve().parent / "assets"
HOME, LIBRARY, MONITOR, POWER, LOGS, SETTINGS = range(6)


def make_app_icon() -> QIcon:
    existing = ASSETS / "QwenDesk.ico"
    if existing.is_file():
        return QIcon(str(existing))
    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#0078d4"))
    painter.drawRoundedRect(8, 8, 240, 240, 54, 54)
    painter.setPen(QPen(QColor("white"), 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(60, 53, 128, 128)
    painter.drawLine(159, 157, 204, 202)
    painter.setPen(QPen(QColor("#a5e6ff"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(54, 211, 106, 211)
    painter.end()
    return QIcon(pixmap)


class Signals(QObject):
    result = Signal(object)
    error = Signal(str)
    log = Signal(str)


class Task(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.signals = Signals()
        self.function = function

    @Slot()
    def run(self):
        try:
            self.signals.result.emit(self.function(self.signals.log.emit))
        except Exception as exc:
            self.signals.error.emit(str(exc))


def tokens(value: int) -> str:
    return context_name(value)


class Window(QMainWindow):
    def __init__(self, state_dir: Path, test: bool = False):
        super().__init__()
        self.state_dir = state_dir
        self.test = test
        self.settings = self.read_settings()
        language = self.settings.get("language", "zh" if test else "system")
        if language == "system":
            language = "zh" if QLocale.system().name().startswith("zh") else "en"
        set_language(language)
        self.catalog = model_catalog.use_catalog(None if test else self.user_catalog)
        self.follow_running = "profile" not in self.settings
        self.last_status = {}
        self.busy = False
        self.checking = False
        self.power_busy = False
        self.gpu_count = None
        self.dark = False
        self.colors = LIGHT
        self.rail_compact = False
        self.tasks: set[Task] = set()
        self.pool = QThreadPool(self)
        self.last_message = tr('就绪。选择启动，开始本地工作。')
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(make_app_icon())
        self.resize(1240, 840)
        self.setMinimumSize(980, 720)
        self.build_ui()
        self.toast = Toast(self.centralWidget())
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(lambda _: self.apply_theme())
        self.timer = QTimer(self)
        self.timer.setInterval(8000)
        self.timer.timeout.connect(self.refresh)
        self.log(tr('Local Model Desk {0} 已就绪。', VERSION))
        for problem in self.catalog.problems:
            self.log(tr('自定义模型目录未加载：{0}', problem))
        self.render_status({"health": None, "desktop_count": 0})
        if not test:
            self.timer.start()
            QTimer.singleShot(150, self.refresh)
            QTimer.singleShot(400, self.detect_gpus)

    # ── settings ─────────────────────────────────────────────────────────
    @property
    def user_catalog(self) -> Path:
        return self.state_dir / "models.json"

    def read_settings(self):
        try:
            data = json.loads((self.state_dir / "settings.json").read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {"root": r"E:\Strata-Qwen-Test", "theme": "system"}

    def save_settings(self):
        self.settings.update(root=self.root.text().strip(), theme=self.theme.currentData(),
                             opencode_exe=self.opencode_exe.text().strip(),
                             strata_cli=self.strata_cli.text().strip(), gpu_mode=self.gpu_mode.currentData())
        profile = self.selected_profile()
        self.settings["profile"] = {"family": profile.family, "quant": profile.quant,
                                    "context": profile.context, "images": profile.images}
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            (self.state_dir / "settings.json").write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            self.log(tr('设置未能保存：{0}', exc))

    def saved_profile(self) -> Profile:
        saved = self.settings.get("profile")
        saved = saved if isinstance(saved, dict) else {}
        family = self.catalog.get(saved.get("family") or "qwen3.8-flash-next") if saved else None
        if family and family.build(str(saved.get("quant"))) and saved.get("context") in family.contexts:
            images = saved.get("images") is True and family.supports_images
            return Profile(saved["quant"], saved["context"], images, family.key)
        if self.test:
            return DEFAULT_PROFILE
        first = self.catalog.first()
        build = first.default_build().name
        return Profile(build, first.context_for(build), False, first.key)

    # ── shell ────────────────────────────────────────────────────────────
    def build_ui(self):
        self.gradient_titles: list[GradientLabel] = []
        shell = AuroraBackground()
        shell.setObjectName("shell")
        self.shell = shell
        self.setCentralWidget(shell)
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.make_rail()
        layout.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.make_dashboard()
        self.make_library()
        from monitor_ui import MonitorPage
        self.monitor = MonitorPage(self.monitor_submit, self.test)
        self.monitor.setContentsMargins(14, 10, 14, 6)
        self.gradient_titles.append(self.monitor.title)
        self.stack.addWidget(self.monitor)
        self.make_power_page()
        self.make_logs()
        self.make_settings()
        self.navigate(HOME)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.open_palette)

    def make_rail(self):
        self.sidebar = QFrame()
        self.sidebar.setObjectName("rail")
        self.sidebar.setFixedWidth(232)
        rail = QVBoxLayout(self.sidebar)
        rail.setContentsMargins(12, 18, 12, 16)
        rail.setSpacing(2)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        self.brand_icon = QLabel()
        self.brand_icon.setPixmap(make_app_icon().pixmap(30, 30))
        brand.addWidget(self.brand_icon)
        words = QVBoxLayout()
        words.setSpacing(0)
        self.brand_title = label("Local Model Desk", "brand")
        self.brand_sub = label("LOCAL · AI · CONSOLE", "brandSub")
        words.addWidget(self.brand_title)
        words.addWidget(self.brand_sub)
        brand.addLayout(words, 1)
        rail.addLayout(brand)
        rail.addSpacing(10)
        self.collapse_button = button(tr('收起侧栏'), "nav", 36)
        self.collapse_button.setToolTip(tr('收起或展开侧栏'))
        self.collapse_button.setAccessibleName(tr('收起或展开侧栏'))
        self.collapse_button.clicked.connect(lambda: self.set_rail_compact(not self.rail_compact, manual=True))
        rail.addWidget(self.collapse_button)
        rail.addSpacing(6)
        self.nav = []
        self.rail_captions = []
        groups = [(tr('工作空间'), [(tr('工作台'), "home", HOME), (tr('模型库'), "library", LIBRARY),
                                  (tr('监控仪表盘'), "monitor", MONITOR)]),
                  (tr('系统'), [(tr('显卡功耗'), "power", POWER), (tr('运行日志'), "logs", LOGS),
                              (tr('设置'), "settings", SETTINGS)])]
        self.nav_by_page = {}
        for caption, items in groups:
            heading = label(caption.upper() if caption.isascii() else caption, "railCaption")
            self.rail_captions.append(heading)
            rail.addSpacing(8)
            rail.addWidget(heading)
            rail.addSpacing(4)
            for title, glyph, page in items:
                item = button(title, "nav", 40)
                item.setCheckable(True)
                item.setProperty("glyph", glyph)
                item.setProperty("title", title)
                item.setToolTip(title)
                item.setAccessibleName(title)
                item.clicked.connect(lambda checked=False, p=page: self.navigate(p))
                self.nav.append(item)
                self.nav_by_page[page] = item
                rail.addWidget(item)
        rail.addStretch()
        self.rail_status = QFrame()
        self.rail_status.setObjectName("railStatus")
        status = QVBoxLayout(self.rail_status)
        status.setContentsMargins(12, 10, 12, 10)
        status.setSpacing(3)
        self.rail_state = StatusChip(tr('本地服务未连接'))
        self.rail_model = label("—", "subtle", False, plain=True)
        self.rail_model.setMinimumWidth(1)
        status.addWidget(self.rail_state, 0, Qt.AlignmentFlag.AlignLeft)
        status.addWidget(self.rail_model)
        rail.addWidget(self.rail_status)
        rail.addSpacing(8)
        self.rail_version = label(f"v{VERSION}", "subtle")
        self.rail_version.setContentsMargins(8, 0, 0, 0)
        rail.addWidget(self.rail_version)

    def set_rail_compact(self, compact: bool, manual: bool = False):
        if manual:
            self.settings["rail_compact"] = compact
        if compact == self.rail_compact and not manual:
            return
        self.rail_compact = compact
        self.sidebar.setFixedWidth(64 if compact else 232)
        for widget in [self.brand_title, self.brand_sub, self.rail_status, self.rail_version, *self.rail_captions]:
            widget.setVisible(not compact)
        for item in self.nav:
            item.setText("" if compact else item.property("title"))
        self.collapse_button.setText("" if compact else tr('收起侧栏'))

    def page(self, title: str, subtitle: str = "", trailing: list[QWidget] | None = None, eyebrow: str = ""):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        content = QWidget()
        content.setObjectName("page")
        box = QVBoxLayout(content)
        box.setContentsMargins(32, 26, 32, 20)
        box.setSpacing(16)
        header = QHBoxLayout()
        header.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(4)
        if eyebrow:
            words.addWidget(label(eyebrow, "eyebrow"))
        heading = GradientLabel(title)
        self.gradient_titles.append(heading)
        words.addWidget(heading)
        if subtitle:
            words.addWidget(label(subtitle, "pageSubtitle", True))
        header.addLayout(words, 1)
        for widget in trailing or []:
            header.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(header)
        scroll.setWidget(content)
        self.stack.addWidget(scroll)
        return content, box

    def monitor_submit(self, function, on_result, on_error):
        task = Task(function)
        self.tasks.add(task)
        def complete(value):
            self.tasks.discard(task)
            on_result(value)
        def failed(error):
            self.tasks.discard(task)
            on_error(error)
        task.signals.result.connect(complete)
        task.signals.error.connect(failed)
        self.pool.start(task)

    # ── workbench ────────────────────────────────────────────────────────
    def make_dashboard(self):
        self.status_pill = StatusChip(tr('未连接'))
        self.command_button = button(tr('搜索命令…') + "      Ctrl K", "command", 36)
        self.command_button.setToolTip(tr('命令面板（Ctrl+K）'))
        self.command_button.clicked.connect(self.open_palette)
        self.refresh_button = button(tr('刷新'), "subtle")
        self.refresh_button.clicked.connect(self.refresh)
        _, box = self.page(tr('本地工作台'), tr('选择模型与上下文，一键启动本地服务并接入 OpenCode。'),
                           [self.status_pill, self.command_button, self.refresh_button], "01 · WORKBENCH")

        kpis = QHBoxLayout()
        kpis.setSpacing(12)
        self.running_tile = StatTile(tr('当前模型'))
        self.engine_tile = StatTile("STRATA CONTROL")
        self.gpu_tile = StatTile(tr('显卡模式'))
        self.disk_tile = StatTile(tr('磁盘剩余'))
        self.disk_value = self.disk_tile.value
        for tile, stretch in ((self.running_tile, 2), (self.engine_tile, 1), (self.gpu_tile, 1), (self.disk_tile, 1)):
            tile.setObjectName("kpi")
            kpis.addWidget(tile, stretch)
        box.addLayout(kpis)

        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(16)

        config = Card("card", (24, 22, 24, 24), 10)
        config.box.addWidget(label("CONFIGURE", "eyebrow"))
        config.header(tr('模型配置'), tr('模型目录驱动，新增模型只需编辑 models.json。'))
        config.box.addSpacing(2)
        config.box.addWidget(label(tr('模型'), "sectionTitle"))
        self.family_pick = Choice("tile", columns=2)
        config.box.addWidget(self.family_pick)
        self.family_note = label("", "muted", True)
        config.box.addWidget(self.family_note)
        config.box.addSpacing(6)
        self.build_caption = label(tr('版本'), "sectionTitle")
        config.box.addWidget(self.build_caption)
        self.quant = Choice("tile", columns=3)
        self.quant.setAccessibleName(tr('模型量化'))
        config.box.addWidget(self.quant)
        config.box.addSpacing(6)
        config.box.addWidget(label(tr('上下文'), "sectionTitle"))
        self.context_pick = Choice("segment")
        self.context_pick.setAccessibleName(tr('上下文长度'))
        config.box.addWidget(self.context_pick)
        config.box.addSpacing(6)
        images_row = QHBoxLayout()
        self.images_pick = Switch(tr("启用图片输入"))
        images_row.addWidget(self.images_pick)
        images_row.addStretch()
        config.box.addLayout(images_row)
        self.images_note = label("", "subtle", True)
        config.box.addWidget(self.images_note)
        config.box.addStretch()
        self.columns.addWidget(config, 3)

        summary = Card("hero", (24, 22, 24, 24), 12)
        summary.box.addWidget(label("LAUNCH", "eyebrow"))
        summary.header(tr('启动预览'), "", None)
        self.model_badge = StatusChip(tr('未连接'))
        badge_row = QHBoxLayout()
        badge_row.addWidget(self.model_badge)
        badge_row.addStretch()
        summary.box.addLayout(badge_row)
        self.active_model = label(tr('当前服务未连接'), "muted", True, plain=True)
        summary.box.addWidget(self.active_model)
        summary.box.addWidget(divider())
        self.selection_title = label("—", "cardSubtitle", True, plain=True)
        summary.box.addWidget(self.selection_title)
        ring_row = QHBoxLayout()
        ring_row.setSpacing(14)
        self.ring = ContextRing(150)
        ring_row.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignTop)
        legend = QVBoxLayout()
        legend.setSpacing(6)
        legend.addStretch()
        self.budget_legend = label("", "subtle", True)
        self.budget_legend.setTextFormat(Qt.TextFormat.RichText)
        legend.addWidget(self.budget_legend)
        legend.addStretch()
        ring_row.addLayout(legend, 1)
        summary.box.addLayout(ring_row)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.threshold_tile = StatTile(tr('OpenCode 压缩阈值'))
        self.download_tile = StatTile(tr('下载体积'))
        self.threshold_value = self.threshold_tile.value
        grid.addWidget(self.threshold_tile, 0, 0)
        grid.addWidget(self.download_tile, 0, 1)
        summary.box.addLayout(grid)
        self.model_hint = Hint(tr('模型已卸载时会自动重新加载，不需要再次下载。'))
        summary.box.addWidget(self.model_hint)
        summary.box.addStretch()
        self.start_button = button(tr('启动模型并打开 OpenCode'), "primary", 48)
        self.start_button.clicked.connect(self.start)
        summary.box.addWidget(self.start_button)
        self.plan_button = button(tr('下载预检'), "secondary", 40)
        self.plan_button.clicked.connect(lambda: self.operation("plan"))
        summary.box.addWidget(self.plan_button)
        self.summary_card = summary
        self.columns.addWidget(summary, 2)
        box.addLayout(self.columns)

        row = QHBoxLayout()
        row.setSpacing(16)
        desktop = Card()
        desktop.header("OpenCode Desktop")
        self.desktop_status = label(tr('未运行'), "muted", True)
        desktop.box.addWidget(self.desktop_status)
        self.close_button = button(tr('关闭 OpenCode'))
        self.close_button.clicked.connect(lambda: self.close_desktop(False))
        desktop.box.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignLeft)
        row.addWidget(desktop, 1)
        memory = Card()
        memory.header(tr('模型服务'))
        memory.box.addWidget(label(tr('停止模型服务，保留磁盘上的模型文件。'), "muted", True))
        self.unload_button = button(tr('卸载模型'))
        self.unload_button.clicked.connect(self.unload)
        memory.box.addWidget(self.unload_button, 0, Qt.AlignmentFlag.AlignLeft)
        row.addWidget(memory, 1)
        finish = Card()
        finish.header(tr('结束本次工作'))
        finish.box.addWidget(label(tr('先退出代码助手，再卸载模型。'), "muted", True))
        self.all_button = button(tr('全部关闭'), "danger")
        self.all_button.clicked.connect(self.close_all)
        finish.box.addWidget(self.all_button, 0, Qt.AlignmentFlag.AlignLeft)
        row.addWidget(finish, 1)
        box.addLayout(row)
        box.addStretch()
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        box.addWidget(self.progress)
        status_line = QHBoxLayout()
        self.notice = label(self.last_message, "muted", True, plain=True)
        status_line.addWidget(self.notice, 1)
        details = button(tr('查看日志'), "link", 28)
        details.clicked.connect(lambda: self.navigate(LOGS))
        status_line.addWidget(details)
        box.addLayout(status_line)

        self.fill_families()
        self.apply_profile(self.saved_profile())
        self.family_pick.changed.connect(self.family_changed)
        self.quant.changed.connect(lambda _: self.quant_changed())
        self.context_pick.changed.connect(lambda _: self.profile_changed())
        self.images_pick.toggled.connect(self.profile_changed)

    def fill_families(self):
        self.family_pick.blockSignals(True)
        self.family_pick.set_items([{"text": family.title, "data": family.key, "meta": localized(family.tag)}
                                    for family in self.catalog.families])
        self.family_pick.blockSignals(False)

    def fill_family_options(self, family):
        def meta(build):
            parts = []
            if build.download_gb:
                parts.append(f"{build.download_gb:g} GB")
            if build.quality:
                parts.append(tr('一致率 {0}', build.quality))
            return " · ".join(parts)
        for widget in (self.quant, self.context_pick):
            widget.blockSignals(True)
        self.quant.set_items([{"text": build.name, "data": build.name, "meta": meta(build),
                               "note": build.note_text, "badge": tr('推荐') if build.recommended else ""}
                              for build in family.builds])
        self.context_pick.set_items([{"text": tokens(value), "data": value} for value in family.contexts])
        for widget in (self.quant, self.context_pick):
            widget.blockSignals(False)
        self.family_note.setText(localized(family.description))
        self.images_pick.setEnabled(family.supports_images and not self.busy)
        self.images_note.setText(localized(family.vision_note) if family.supports_images
                                 else tr('此模型在当前 Strata 引擎上暂不支持图片输入。'))

    def current_family(self):
        return self.catalog.get(self.family_pick.currentData()) or self.catalog.first()

    def selected_profile(self):
        family = self.current_family()
        build = self.quant.currentData() or family.default_build().name
        context = self.context_pick.currentData() or family.context_for(build)
        return Profile(build, context, self.images_pick.isChecked() and family.supports_images, family.key)

    def apply_profile(self, profile):
        family = self.catalog.get(profile.family) or self.catalog.first()
        for widget in (self.family_pick, self.quant, self.context_pick, self.images_pick):
            widget.blockSignals(True)
        self.family_pick.setCurrentData(family.key)
        self.fill_family_options(family)
        for widget in (self.quant, self.context_pick):
            widget.blockSignals(True)
        self.quant.setCurrentData(profile.quant if family.build(profile.quant) else family.default_build().name)
        context = profile.context if profile.context in family.contexts else family.context_for(self.quant.currentData())
        self.context_pick.setCurrentData(context)
        self.images_pick.setChecked(profile.images and family.supports_images)
        for widget in (self.family_pick, self.quant, self.context_pick, self.images_pick):
            widget.blockSignals(False)

    def family_changed(self, key):
        family = self.catalog.get(key)
        if family is None:
            return
        build = family.default_build().name
        self.apply_profile(Profile(build, family.context_for(build), self.images_pick.isChecked(), family.key))
        self.profile_changed()

    def quant_changed(self):
        family = self.current_family()
        build = self.quant.currentData()
        self.apply_profile(Profile(build, family.context_for(build), self.images_pick.isChecked(), family.key))
        self.profile_changed()

    def profile_changed(self):
        self.follow_running = False
        self.render_status(self.last_status)
        if not self.test:
            self.save_settings()

    # ── model library ────────────────────────────────────────────────────
    def make_library(self):
        reload_button = button(tr('重新加载'), "subtle")
        reload_button.clicked.connect(self.reload_catalog)
        open_button = button(tr('编辑自定义目录'))
        open_button.clicked.connect(self.open_user_catalog)
        self.library_reload, self.library_open = reload_button, open_button
        _, box = self.page(tr('模型库'), tr('内置目录与自定义 models.json 合并显示；自定义条目可新增模型或覆盖同名内置模型。'),
                           [reload_button, open_button], "02 · MODELS")
        self.library_box = QVBoxLayout()
        self.library_box.setSpacing(14)
        box.addLayout(self.library_box)
        box.addStretch()
        self.fill_library()

    def fill_library(self):
        while self.library_box.count():
            item = self.library_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for problem in self.catalog.problems:
            self.library_box.addWidget(Hint(tr('自定义模型目录未加载：{0}', problem), "danger"))
        for family in self.catalog.families:
            card = Card()
            chips = QHBoxLayout()
            chips.setSpacing(6)
            use = button(tr('在工作台使用'), "primary", 34)
            use.clicked.connect(lambda _=False, key=family.key: self.use_family(key))
            card.header(family.title, localized(family.description), use)
            for text, name in [(localized(family.tag), "chip"),
                               (tr('内置') if family.source == "builtin" else tr('自定义'), "chipNeutral"),
                               (f"Strata ≥ {family.min_strata}" if family.min_strata else "", "chipNeutral"),
                               (tr('图片输入') if family.supports_images else tr('仅文本'), "chipNeutral"),
                               (f"family: {family.strata_family}", "chipNeutral")]:
                if text:
                    chips.addWidget(label(text, name, plain=True))
            chips.addStretch()
            card.box.addLayout(chips)
            table = QGridLayout()
            table.setHorizontalSpacing(18)
            table.setVerticalSpacing(6)
            for column, heading in enumerate([tr('版本'), tr('模型 ID'), tr('下载'), tr('一致率'), tr('说明')]):
                table.addWidget(label(heading, "statCaption"), 0, column)
            for row, build in enumerate(family.builds, start=1):
                values = [build.name + ("  ★" if build.recommended else ""), family.model_id(build.name),
                          f"{build.download_gb:g} GB" if build.download_gb else "—", build.quality or "—", build.note_text]
                for column, value in enumerate(values):
                    table.addWidget(label(value, "mono" if column == 1 else "muted", column == 4, plain=True), row, column)
            table.setColumnStretch(4, 1)
            card.box.addLayout(table)
            card.box.addWidget(label(tr('可选上下文：{0}', " · ".join(tokens(v) for v in family.contexts)), "subtle", True))
            self.library_box.addWidget(card)

    def use_family(self, key):
        self.family_pick.setCurrentData(key)
        self.navigate(HOME)

    def reload_catalog(self):
        profile = self.selected_profile()
        self.catalog = model_catalog.use_catalog(None if self.test else self.user_catalog)
        self.fill_families()
        self.apply_profile(profile if self.catalog.get(profile.family) else self.saved_profile())
        self.fill_library()
        self.render_status(self.last_status)
        self.notify(tr('模型目录已重新加载：{0} 个模型。', len(self.catalog.families)), "check")

    def open_user_catalog(self):
        path = self.user_catalog
        if not path.exists():
            template = {"schema": 1, "families": [], "_help": tr('在 families 中添加模型；字段参考程序目录 assets/models.json。')}
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as exc:
                self.notify(str(exc), "warning")
                return
        if os.name == "nt" and not self.test:
            os.startfile(str(path))
        self.log(tr('自定义模型目录：{0}', path))

    # ── logs ─────────────────────────────────────────────────────────────
    def make_logs(self):
        copy = button(tr('复制日志'))
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(self.logs.toPlainText()),
                                      self.notify(tr('日志已复制。'), "copy")))
        save = button(tr('保存日志…'))
        save.clicked.connect(self.save_log)
        clear = button(tr('清空显示'), "subtle")
        clear.clicked.connect(lambda: self.logs.clear())
        self.log_buttons = (copy, save, clear)
        _, box = self.page(tr('运行日志'), tr('模型启动、停止和配置更新的实际输出。'), [clear, copy, save], "05 · LOGS")
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(3000)
        self.logs.setObjectName("logs")
        self.logs.setMinimumHeight(460)
        self.logs.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        box.addWidget(self.logs, 1)

    # ── settings ─────────────────────────────────────────────────────────
    def path_row(self, edit: QLineEdit, browse: QPushButton):
        row = QHBoxLayout()
        row.setSpacing(8)
        edit.setMinimumHeight(40)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        return row

    def make_settings(self):
        _, box = self.page(tr('设置'), tr('部署位置、硬件模式、外观与语言。'), None, "06 · SETTINGS")
        install = Card("card", (22, 20, 22, 22), 10)
        install.header(tr('Strata 部署'), tr('选择包含 agent、models 和 terminal 的根目录。'))
        self.root = QLineEdit(str(self.settings.get("root", r"E:\Strata-Qwen-Test")))
        self.root.setAccessibleName(tr('Strata 安装根目录'))
        self.browse_button = button(tr('浏览…'))
        self.browse_button.clicked.connect(self.browse)
        install.box.addLayout(self.path_row(self.root, self.browse_button))
        install.box.addWidget(label(tr('Strata 命令行（可选）'), "sectionTitle"))
        self.strata_cli = QLineEdit(str(self.settings.get("strata_cli", "")))
        self.strata_cli.setPlaceholderText(tr('留空自动选择 terminal 下最新版本的 strata.cmd'))
        self.strata_cli.setAccessibleName(tr('Strata 命令行（可选）'))
        self.browse_cli_button = button(tr('浏览…'))
        self.browse_cli_button.clicked.connect(self.browse_cli)
        install.box.addLayout(self.path_row(self.strata_cli, self.browse_cli_button))
        install.box.addWidget(label(tr("OpenCode Desktop 程序"), "sectionTitle"))
        self.opencode_exe = QLineEdit(str(self.settings.get("opencode_exe", "")))
        self.opencode_exe.setPlaceholderText(tr("留空自动查找已安装的 OpenCode"))
        self.opencode_exe.setAccessibleName(tr("OpenCode Desktop 程序"))
        self.browse_opencode_button = button(tr("浏览…"))
        self.browse_opencode_button.clicked.connect(self.browse_opencode)
        install.box.addLayout(self.path_row(self.opencode_exe, self.browse_opencode_button))
        self.cli_state = label("", "subtle", True, plain=True)
        install.box.addWidget(self.cli_state)
        self.save_button = button(tr('保存部署设置'), "primary")
        self.save_button.clicked.connect(self.save_root)
        install.box.addWidget(self.save_button, 0, Qt.AlignmentFlag.AlignLeft)
        box.addWidget(install)

        hardware = Card("card", (22, 20, 22, 22), 10)
        hardware.header(tr('显卡模式'), tr('自动：检测到两张及以上 NVIDIA 显卡时以 0 号为主卡、1 号为辅助卡启动；单卡时不传显卡角色。'))
        self.gpu_mode = Choice("segment")
        self.gpu_mode.set_items([{"text": tr('自动'), "data": "auto"}, {"text": tr('双卡模式'), "data": "dual"},
                                 {"text": tr('单卡模式'), "data": "single"}])
        self.gpu_mode.setCurrentData(self.settings.get("gpu_mode", "auto"))
        if self.gpu_mode.currentIndex() < 0:
            self.gpu_mode.setCurrentIndex(0)
        self.gpu_mode.changed.connect(lambda _: (self.render_status(self.last_status),
                                                 None if self.test else self.save_settings()))
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.gpu_mode)
        mode_row.addStretch()
        hardware.box.addLayout(mode_row)
        self.gpu_state = label(tr('尚未检测显卡。'), "subtle", True)
        hardware.box.addWidget(self.gpu_state)
        box.addWidget(hardware)

        appearance = Card("card", (22, 20, 22, 22), 10)
        appearance.header(tr('外观'), tr('跟随 Windows，或选择喜欢的明暗主题。'))
        self.theme = Choice("segment")
        self.theme.set_items([{"text": tr('跟随系统'), "data": "system"}, {"text": tr('浅色'), "data": "light"},
                              {"text": tr('深色'), "data": "dark"}])
        self.theme.setCurrentData(self.settings.get("theme", "system"))
        if self.theme.currentIndex() < 0:
            self.theme.setCurrentIndex(0)
        self.theme.currentIndexChanged.connect(self.theme_changed)
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.theme)
        theme_row.addStretch()
        appearance.box.addLayout(theme_row)
        appearance.box.addSpacing(6)
        appearance.box.addWidget(label(tr("界面语言"), "sectionTitle"))
        appearance.box.addWidget(label(tr("保存后重新打开应用，语言设置即可生效。"), "subtle", True))
        language_row = QHBoxLayout()
        self.language_choice = Choice("segment")
        self.language_choice.set_items([{"text": tr("跟随系统"), "data": "system"},
                                        {"text": "简体中文", "data": "zh"}, {"text": "English", "data": "en"}])
        self.language_choice.setCurrentData(self.settings.get("language", "system"))
        if self.language_choice.currentIndex() < 0:
            self.language_choice.setCurrentIndex(0)
        language_row.addWidget(self.language_choice)
        save_language = button(tr("保存语言"))
        save_language.clicked.connect(self.save_language)
        language_row.addWidget(save_language)
        language_row.addStretch()
        appearance.box.addLayout(language_row)
        box.addWidget(appearance)

        about = Card("card", (22, 20, 22, 22), 8)
        about.header(tr('使用说明'))
        for text in [tr('关闭控制台后，已运行的模型和 OpenCode 会继续工作。'),
                     tr('停止模型会中断生成；强制退出 OpenCode 前会再次确认。'),
                     tr('切换模型或上下文前会备份 OpenCode 配置；目录外的模型服务不会被停止或替换。')]:
            about.box.addWidget(label("•  " + text, "muted", True))
        box.addWidget(about)
        box.addStretch()

    def save_language(self):
        self.settings["language"] = self.language_choice.currentData()
        self.save_settings()
        self.confirm(tr("界面语言"), tr("保存后重新打开应用，语言设置即可生效。"), tr("知道了"), True)

    # ── GPU power ────────────────────────────────────────────────────────
    def make_power_page(self):
        self.power_page_index = POWER
        self.power_refresh = button(tr('刷新读数'))
        self.power_refresh.clicked.connect(self.refresh_power)
        _, box = self.page(tr('显卡功耗'), tr('按显卡设置功耗上限。应用时可能需要 Windows 管理员授权。'), [self.power_refresh],
                           "04 · GPU POWER")
        self.power_status = Hint(tr('等待读取 NVIDIA 显卡。'))
        self.power_status.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.power_status)
        self.power_cards = QVBoxLayout()
        self.power_cards.setSpacing(14)
        box.addLayout(self.power_cards)
        box.addStretch()

    def refresh_power(self):
        if self.power_busy or not self.power_refresh.isEnabled():
            return
        self.power_refresh.setEnabled(False)
        self.power_status.set(tr('正在读取 NVIDIA 驱动…'))
        self.monitor_submit(lambda _: query_gpus(), self.render_power, self.power_error)

    def power_error(self, message):
        self.power_busy = False
        self.power_refresh.setEnabled(True)
        self.power_status.set(tr('功耗操作失败：{0}', message), "danger")
        self.log(tr('显卡功耗：{0}', message))

    def render_power(self, cards, message=None):
        self.power_busy = False
        self.power_refresh.setEnabled(True)
        self.gpu_count = len(cards)
        self.render_gpu_state()
        while self.power_cards.count():
            self.power_cards.takeAt(0).widget().deleteLater()
        self.power_status.set(message or (
            tr('已读取 {0} 张 NVIDIA 显卡。', len(cards)) if cards else tr('驱动未返回 NVIDIA 显卡。')
        ), "success" if message else "neutral")

        def display(value):
            return f"{value:g} W" if value is not None else tr('不可用')

        c = self.colors
        for gpu in cards:
            card = Card("card", (22, 18, 22, 18), 10)
            head = QHBoxLayout()
            title = label(f"GPU {gpu.index}   {gpu.name}", "cardTitle", plain=True)
            head.addWidget(title, 1)
            head.addWidget(Pill(tr('可调整') if gpu.adjustable else tr('只读'), "accent" if gpu.adjustable else "neutral", False))
            card.box.addLayout(head)
            stats = QHBoxLayout()
            stats.setSpacing(10)
            for caption, value in [(tr('当前上限'), display(gpu.current)), (tr('当前读数'), display(gpu.draw)),
                                   (tr('默认'), display(gpu.default)),
                                   (tr('可设范围'), f"{display(gpu.minimum)} – {display(gpu.maximum)}")]:
                stats.addWidget(StatTile(caption, value), 1)
            card.box.addLayout(stats)
            gauge = Gauge()
            gauge.set_values(gpu.minimum, gpu.maximum, gpu.current, gpu.draw, gpu.default,
                             {"track": c["border"], "fill": c["accent"], "marker": c["fg"], "default": c["subtle"]})
            card.box.addWidget(gauge)
            card.box.addWidget(label(tr('蓝色为当前读数，深色竖线为当前上限，灰线为默认值。'), "subtle"))
            if gpu.adjustable:
                row = QHBoxLayout()
                row.setSpacing(8)
                watts = QLineEdit(format(gpu.current, "f"))
                watts.setAccessibleName(tr('GPU {0} 目标功耗上限（瓦）', gpu.index))
                watts.setMaximumWidth(120)
                watts.setMaxLength(12)
                watts.setMinimumHeight(38)
                row.addWidget(label(tr('目标上限'), "muted"))
                row.addWidget(watts)
                row.addWidget(label("W", "muted"))
                apply = button(tr('应用'), "primary")
                apply.clicked.connect(lambda _, item=gpu, edit=watts: self.change_power(
                    item, watts_value(edit.text().strip()), False,
                ))
                row.addWidget(apply)
                reset = button(tr('恢复默认'))
                reset.setEnabled(gpu.accepts(gpu.default))
                reset.clicked.connect(lambda _, item=gpu: self.change_power(item, item.default, True))
                row.addWidget(reset)
                row.addStretch()
                card.box.addLayout(row)
            else:
                card.box.addWidget(label(tr('驱动未提供可调整的功耗范围。'), "muted"))
            self.power_cards.addWidget(card)

    def change_power(self, gpu, target, reset):
        if self.power_busy or not self.power_refresh.isEnabled():
            return
        if not gpu.accepts(target):
            self.power_status.set(
                tr('请输入 GPU {0} 允许的瓦数（{1}–{2} W）。', gpu.index, format(gpu.minimum, 'g'), format(gpu.maximum, 'g')),
                "warn")
            return
        action = tr('恢复默认') if reset else tr('应用')
        if not self.confirm(tr('{0}功耗上限', action), tr('将 GPU {0}（{1}）设为 {2} W。', gpu.index, gpu.name, format(target, 'g')), action):
            return
        self.power_busy = True
        self.power_refresh.setEnabled(False)
        self.power_status.set(tr('正在应用并读取驱动结果…'))
        message = tr('GPU {0} 已确认设为 {1} W。', gpu.index, format(target, 'g'))
        def done(cards):
            self.render_power(cards, message)
            self.log(message)
            self.notify(message, "check")
        self.monitor_submit(lambda _: set_power_limit(gpu.uuid, target), done, self.power_error)

    def detect_gpus(self):
        def found(cards):
            self.gpu_count = len(cards)
            self.render_gpu_state()
            self.render_status(self.last_status)
        def failed(error):
            self.gpu_state.setText(tr('无法读取 NVIDIA 显卡：{0}', error))
        self.monitor_submit(lambda _: query_gpus(), found, failed)

    def dual_gpu(self) -> bool:
        mode = self.gpu_mode.currentData()
        if mode in ("dual", "single"):
            return mode == "dual"
        return self.gpu_count is None or self.gpu_count >= 2

    def render_gpu_state(self):
        if self.gpu_count is not None:
            self.gpu_state.setText(tr('检测到 {0} 张 NVIDIA 显卡，当前按{1}启动。', self.gpu_count,
                                      tr('双卡') if self.dual_gpu() else tr('单卡')))

    # ── navigation & theme ───────────────────────────────────────────────
    def navigate(self, index):
        self.stack.setCurrentIndex(index)
        for page, item in self.nav_by_page.items():
            item.setChecked(page == index)
        self.paint_nav_icons()
        if index == POWER and not self.test:
            self.refresh_power()

    def paint_nav_icons(self):
        p = self.colors
        for item in self.nav:
            item.setIcon(symbol(item.property("glyph"), p["accent"] if item.isChecked() else p["muted"], 18))
            item.setIconSize(QSize(18, 18))

    def apply_theme(self):
        theme = self.theme.currentData()
        self.dark = theme == "dark" or (theme == "system" and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        p = DARK if self.dark else LIGHT
        self.colors = p
        self.setStyleSheet(stylesheet(p))
        palette = QApplication.palette()
        for role, key in [(QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.WindowText, "fg"),
                          (QPalette.ColorRole.Base, "surface"), (QPalette.ColorRole.Text, "fg"),
                          (QPalette.ColorRole.Button, "surface"), (QPalette.ColorRole.ButtonText, "fg"),
                          (QPalette.ColorRole.Highlight, "accent"), (QPalette.ColorRole.HighlightedText, "accent_fg"),
                          (QPalette.ColorRole.PlaceholderText, "subtle")]:
            palette.setColor(role, QColor(p[key]))
        QApplication.setPalette(palette)
        self.paint_nav_icons()
        self.collapse_button.setIcon(symbol("menu", p["muted"], 18))
        self.refresh_button.setIcon(symbol("refresh", p["muted"], 16))
        self.start_button.setIcon(symbol("play", p["accent_fg"], 16))
        self.plan_button.setIcon(symbol("download", p["muted"], 16))
        self.close_button.setIcon(symbol("close", p["muted"], 14))
        self.unload_button.setIcon(symbol("stop", p["muted"], 14))
        self.all_button.setIcon(symbol("power", p["danger"], 14))
        self.power_refresh.setIcon(symbol("refresh", p["muted"], 16))
        self.library_reload.setIcon(symbol("refresh", p["muted"], 16))
        self.library_open.setIcon(symbol("edit", p["muted"], 16))
        for item, glyph in zip(self.log_buttons, ("copy", "save", "delete")):
            item.setIcon(symbol(glyph, p["muted"], 16))
        self.images_pick.set_colors(p)
        self.shell.set_colors(p)
        for title in self.gradient_titles:
            title.set_colors(p)
        for chip in (self.status_pill, self.model_badge, self.rail_state):
            chip.set_colors(p)
        glow(self.start_button, p["accent"], 34, 120 if self.dark else 90)
        self.command_button.setIcon(symbol("search", p["muted"], 16))
        self.render_budget()
        self.modern_chrome()

    def modern_chrome(self):
        if os.name != "nt" or self.test:
            return
        try:
            dwm = ctypes.WinDLL("dwmapi")
            dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
            def colorref(value):
                color = QColor(value)
                return color.red() | color.green() << 8 | color.blue() << 16
            # 20 dark title bar, 33 rounded corners, 35 caption colour, 36 caption text colour (Windows 11).
            for attribute, value in [(20, int(self.dark)), (33, 2), (35, colorref(self.colors["bg"])),
                                     (36, colorref(self.colors["fg"]))]:
                data = ctypes.c_int(value)
                dwm.DwmSetWindowAttribute(int(self.winId()), attribute, ctypes.byref(data), 4)
        except OSError:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.modern_chrome)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if "rail_compact" not in self.settings:
            self.set_rail_compact(self.width() < 1120)
        narrow = self.width() - self.sidebar.width() < 940
        self.columns.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        self.summary_card.setMaximumWidth(16777215 if narrow else 420)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.place()

    def theme_changed(self):
        self.apply_theme()
        if not self.test:
            self.save_settings()

    def palette_commands(self):
        go = tr('前往')
        commands = [(f"{go} · {item.property('title')}", "page go navigate " + item.property("glyph"),
                     lambda p=page: self.navigate(p)) for page, item in self.nav_by_page.items()]
        commands += [(tr('启动模型并打开 OpenCode'), "start launch run opencode", self.start),
                     (tr('下载预检'), "plan check download", lambda: self.operation("plan")),
                     (tr('卸载模型'), "unload stop", self.unload),
                     (tr('全部关闭'), "close all end", self.close_all),
                     (tr('刷新'), "refresh status", self.refresh),
                     (tr('切换到深色主题'), "theme dark", lambda: self.theme.setCurrentData("dark")),
                     (tr('切换到浅色主题'), "theme light", lambda: self.theme.setCurrentData("light")),
                     (tr('主题跟随系统'), "theme system", lambda: self.theme.setCurrentData("system"))]
        images = self.images_pick.isChecked()
        for family in self.catalog.families:
            for build in family.builds:
                profile = Profile(build.name, family.context_for(build.name), images and family.supports_images, family.key)
                commands.append((f"{tr('选择模型')} · {family.title} {build.name}", f"model {family.key} {build.arg}",
                                 lambda pr=profile: self.choose_profile(pr)))
        family = self.current_family()
        for value in family.contexts:
            commands.append((f"{tr('上下文')} · {tokens(value)}", f"context {tokens(value)} {value}",
                             lambda v=value: self.context_pick.setCurrentData(v)))
        return commands

    def choose_profile(self, profile):
        self.apply_profile(profile)
        self.profile_changed()
        self.navigate(HOME)

    def open_palette(self):
        palette = CommandPalette(self, self.palette_commands(), tr('输入命令、页面或模型…'))
        palette.setStyleSheet(self.styleSheet())
        if palette.open_over(self) and callable(palette.chosen):
            palette.chosen()

    def notify(self, text: str, glyph: str = "info"):
        tone = {"warning": "warn", "check": "success"}.get(glyph, "accent")
        color = {"warn": self.colors["warn"], "success": self.colors["success"]}.get(tone, self.colors["accent"])
        self.toast.show_message(text, symbol(glyph, color, 18))

    # ── file pickers ─────────────────────────────────────────────────────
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

    def selected_desktop(self):
        path = self.opencode_exe.text().strip()
        return Path(path) if path else None

    def selected_cli(self):
        path = self.strata_cli.text().strip()
        return Path(path) if path else None

    def save_root(self):
        self.save_settings()
        self.log(tr('安装位置已保存：') + self.root.text().strip())
        self.notify(tr('部署设置已保存。'), "check")
        self.refresh()

    def save_log(self):
        path, _ = QFileDialog.getSaveFileName(self, tr('保存运行日志'), "LocalModelDesk-log.txt", tr('文本文件 (*.txt)'))
        if path:
            try:
                Path(path).write_text(self.logs.toPlainText(), encoding="utf-8")
            except OSError as exc:
                self.confirm(tr('无法保存日志'), str(exc), tr('知道了'), informational=True)

    @Slot(str)
    def log(self, text):
        if text.strip():
            self.logs.appendPlainText(time.strftime("%H:%M:%S") + "  " + text)
            self.last_message = text.splitlines()[-1]
            self.notice.setText(self.last_message[:160])

    def confirm(self, title: str, text: str, action: str, informational: bool = False) -> bool:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setFixedWidth(480)
        dialog.setStyleSheet(self.styleSheet())
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(28, 26, 28, 22)
        layout.setSpacing(14)
        layout.addWidget(label(title, "cardTitle"))
        layout.addWidget(label(text, "muted", True))
        layout.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch()
        if not informational:
            cancel = button(tr('取消'))
            cancel.clicked.connect(dialog.reject)
            row.addWidget(cancel)
        okay = button(action, "primary")
        okay.clicked.connect(dialog.accept)
        okay.setDefault(True)
        row.addWidget(okay)
        layout.addLayout(row)
        return dialog.exec() == QDialog.DialogCode.Accepted

    # ── operations ───────────────────────────────────────────────────────
    def set_busy(self, busy: bool):
        self.busy = busy
        family = self.current_family()
        for control in [self.start_button, self.close_button, self.unload_button, self.all_button,
                        self.root, self.browse_button, self.save_button, self.opencode_exe, self.browse_opencode_button,
                        self.strata_cli, self.browse_cli_button, self.gpu_mode, self.family_pick,
                        self.quant, self.context_pick, self.plan_button, self.library_reload]:
            control.setEnabled(not busy)
        self.images_pick.setEnabled(not busy and family.supports_images)
        self.refresh_button.setEnabled(not busy and not self.checking)
        self.progress.setVisible(busy)

    def controller(self, root: Path, emit=lambda _: None):
        return Controller(root, emit, desktop_exe=self.selected_desktop(), dual=self.dual_gpu(), cli=self.selected_cli())

    def operation(self, operation: str, force: bool = False, restart_service: bool = False):
        if self.busy:
            return
        root = Path(self.root.text().strip())
        if not root.is_dir():
            self.confirm(tr('安装位置不可用'), tr('请在设置中选择远端实际的 Strata 安装根目录。'), tr('知道了'), True)
            return
        self.set_busy(True)
        profile = self.selected_profile()
        make = self.controller
        if operation == "plan":
            self.navigate(LOGS)
        self.notice.setText(tr('正在执行，请稍候。详细输出可在运行日志中查看。'))
        def execute(emit):
            controller = make(root, emit)
            if operation == "start":
                return controller.start(profile, force=force, restart_service=restart_service)
            if operation == "plan":
                return controller.plan(profile)
            if operation == "unload":
                return controller.stop()
            return controller.close(force=force, stop_after=operation == "all")
        task = Task(execute)
        self.tasks.add(task)
        task.signals.log.connect(self.log)
        task.signals.result.connect(lambda result: self.operation_done(task, result, operation, restart_service))
        task.signals.error.connect(lambda error: self.operation_error(task, error))
        self.pool.start(task)

    def operation_done(self, task, result, operation, restart_service=False):
        self.tasks.discard(task)
        self.set_busy(False)
        if result.get("needs_service_restart"):
            if self.confirm(tr("重启 OpenCode 后台服务"),
                            tr("当前后台服务由其他配置启动。请先保存工作并结束运行中的任务，再切换到 Local Model Desk 的配置。"),
                            tr("重启并继续")):
                self.operation(operation, restart_service=True)
            else:
                self.log(tr("已取消切换 OpenCode 后台服务。"))
        elif result.get("needs_force"):
            if self.confirm(tr('OpenCode 仍在运行'), tr('它可能已经最小化到托盘。是否强制退出此安装的 OpenCode？未完成的任务可能中断。'), tr('强制退出')):
                self.operation(operation, force=True, restart_service=restart_service)
            else:
                self.log(tr('已取消强制退出。没有继续卸载模型。') if operation == "all" else tr('已取消强制退出。'))
        else:
            message = result.get("message", tr('操作完成。'))
            self.log(message)
            self.notify(message, "check")
        self.refresh()

    def operation_error(self, task, error):
        self.tasks.discard(task)
        self.set_busy(False)
        self.log(tr('操作未完成：') + error)
        self.navigate(LOGS)
        self.confirm(tr('操作未完成'), error, tr('知道了'), True)
        self.refresh()

    def start(self):
        profile = self.selected_profile()
        health = self.last_status.get("health")
        active = running_profile(health)
        if external_model(health):
            self.confirm(tr('端口已被其他模型占用'), tr('8080 上运行的是模型目录之外的服务，请先在其原启动器中停止它。'), tr('知道了'), True)
            return
        if active != profile:
            detail = tr('启动 {0} / {1}。首次启动可能下载模型。', profile.title, profile.context_name)
            if active:
                detail = tr('从 {0} / {1} 切换到 {2} / {3}。请先保存正在运行的任务。', active.title, active.context_name,
                            profile.title, profile.context_name)
            if profile.spec.supports_images:
                detail += " " + ((tr("图片输入将开启（CPU）。") if profile.spec.vision == "cpu" else tr("图片输入将开启。"))
                                 if profile.images else tr("图片输入将关闭。"))
            for warning in profile.spec.warning_texts(profile.quant, profile.context, profile.images):
                detail += " " + warning
            if not self.confirm(tr('启动所选配置'), detail, tr('继续')):
                return
        self.operation("start")

    def unload(self):
        if self.confirm(tr('卸载模型'), tr('停止模型服务并释放内存和显存。模型文件会保留，正在生成的任务会被中断。'), tr('卸载模型')):
            self.operation("unload")

    def close_desktop(self, all_after: bool):
        self.operation("all" if all_after else "close")

    def close_all(self):
        if self.confirm(tr('结束本次工作'), tr('关闭 OpenCode 后卸载模型。请先保存工作并结束正在执行的任务。'), tr('全部关闭')):
            self.close_desktop(True)

    @Slot()
    def refresh(self):
        if self.busy or self.checking or self.test:
            return
        self.checking = True
        self.refresh_button.setEnabled(False)
        root = Path(self.root.text().strip())
        make = self.controller
        task = Task(lambda _: make(root).status())
        self.tasks.add(task)
        task.signals.result.connect(lambda result: self.status_done(task, result))
        task.signals.error.connect(lambda error: self.status_error(task, error))
        self.pool.start(task)

    def status_done(self, task, result):
        self.tasks.discard(task)
        self.checking = False
        self.refresh_button.setEnabled(not self.busy)
        if not self.busy:
            self.render_status(result)

    def status_error(self, task, error):
        self.tasks.discard(task)
        self.checking = False
        self.refresh_button.setEnabled(not self.busy)
        self.model_badge.set(tr('状态异常'), "danger")
        self.status_pill.set(tr('状态异常'), "danger")
        self.rail_state.set(tr('状态检查失败'), "danger")
        if self.last_message != tr('状态检查：') + error:
            self.log(tr('状态检查：') + error)

    # ── rendering ────────────────────────────────────────────────────────
    def render_budget(self):
        if not hasattr(self, "ring"):
            return
        profile = self.selected_profile()
        c = self.colors
        usable = profile.input - profile.reserved
        self.ring.set_values([(usable, c["accent"]), (profile.reserved, c["accent3"]), (profile.output, c["strong"])],
                             profile.context_name, c, "CONTEXT")
        parts = [(c["accent2"], tr('可用输入 {0}', tokens(usable))), (c["accent3"], tr('压缩预留 {0}', tokens(profile.reserved))),
                 (c["muted"], tr('输出上限 {0}', tokens(profile.output)))]
        self.budget_legend.setText("<br>".join(
            f'<span style="color:{color}">●</span>&nbsp;&nbsp;<span style="font-family:Cascadia Mono,Consolas">{text}</span>'
            for color, text in parts))

    def render_status(self, result):
        self.last_status = result
        health = result.get("health")
        active = running_profile(health)
        external = external_model(health)
        if active and self.follow_running:
            self.apply_profile(active)
            self.follow_running = False
        profile = self.selected_profile()
        family = profile.spec
        ready = active is not None and loaded(health)
        images = (" · " + (tr("图片已开启") if active.images else tr("图片已关闭"))) if active and active.spec.supports_images else ""
        if ready:
            badge, tone = tr('已就绪'), "success"
            text = tr('当前运行：{0} / {1}', active.title, active.context_name) + images
        elif active:
            badge, tone = tr('已卸载'), "warn"
            text = tr('当前服务：{0} / {1}（已卸载）', active.title, active.context_name) + images
        elif external:
            badge, tone = tr('目录外模型'), "warn"
            text = tr('当前服务：{0} / {1}（不在模型目录中）', external["model"],
                      tokens(external["context"]) if external["context"] else "?")
        elif health:
            badge, tone, text = tr('其他配置'), "warn", tr('当前服务为其他配置')
        else:
            badge, tone, text = tr('未连接'), "neutral", tr('当前服务未连接')
        self.model_badge.set(badge, tone)
        self.status_pill.set(badge if not ready else f"{badge} · {active.title}", tone)
        self.active_model.setText(text)
        self.selection_title.setText(f"{profile.title}" + (tr(' · 图片输入') if profile.images else ""))
        self.threshold_value.setText(tr('{0}（默认）', tokens(profile.input - profile.reserved)))
        free = result.get("free_bytes")
        self.disk_value.setText(f"{free / 1024 ** 3:.1f} GiB" if free is not None else "—")
        build = family.build(profile.quant)
        self.download_tile.value.setText(f"{build.download_gb:g} GB" if build and build.download_gb else "—")
        version = result.get("strata_version")
        self.engine_tile.value.setText(version or "—")
        self.gpu_tile.value.setText(tr('双卡') if self.dual_gpu() else tr('单卡'))
        running = (f"{active.title} · {active.context_name}" if active else external["model"] if external else "—")
        self.running_tile.value.setText(self.running_tile.value.fontMetrics().elidedText(
            running, Qt.TextElideMode.ElideRight, max(self.running_tile.width() - 30, 120)))
        self.running_tile.setToolTip(running)
        self.render_budget()
        self.start_button.setText(tr('切换模型并打开 OpenCode') if active and active != profile else tr('启动模型并打开 OpenCode'))
        self.desktop_status.setText(tr('运行中 · 本地代码助手') if result.get("desktop_count") else tr('未运行 · 模型就绪后即可打开'))
        self.rail_state.set(tr('本地模型已就绪') if ready else tr('本地服务未连接') if health is None else tr('服务在线'),
                            "success" if ready else "neutral" if health is None else "warn")
        rail_text = f"{active.title} · {active.context_name}" if active else external["model"] if external else "—"
        self.rail_model.setToolTip(rail_text)
        self.rail_model.setText(self.rail_model.fontMetrics().elidedText(rail_text, Qt.TextElideMode.ElideRight, 180))
        warnings = family.warning_texts(profile.quant, profile.context, profile.images)
        if warnings:
            self.model_hint.set(" ".join(warnings), "warn")
        elif external:
            self.model_hint.set(tr('当前服务是目录外的模型；此工作台不会停止或替换它。'), "warn")
        elif ready and active == profile:
            self.model_hint.set(tr('模型已加载，将复用当前服务，不会重复加载。'), "success")
        elif health and active is None:
            self.model_hint.set(tr('当前服务是其他模型或配置；此工作台不会自动替换它。'), "warn")
        elif family.min_strata:
            self.model_hint.set(tr('{0} 需要 Strata {1} 或更新版本。首次使用前可先做下载预检。', family.title, family.min_strata), "accent")
        else:
            self.model_hint.set(tr('首次使用此量化前，可预检剩余空间和下载容量。'), "neutral")
        if hasattr(self, "cli_state"):
            self.cli_state.setText(tr('当前生效的 Strata Control 版本：{0}', version) if version else tr('尚未找到 strata.cmd。'))
        if hasattr(self, "gpu_state"):
            self.render_gpu_state()

    def closeEvent(self, event):
        if self.busy or self.power_busy:
            event.ignore()
            self.log(tr('操作正在进行，请等待完成后关闭控制台。'))
            self.notify(tr('操作正在进行，请等待完成后关闭控制台。'), "warning")
        else:
            self.timer.stop()
            if not self.test:
                self.save_settings()
            event.accept()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", type=Path)
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--generate-icon", type=Path)
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"])
    font.setPointSize(10)
    app.setFont(font)
    if args.generate_icon:
        args.generate_icon.mkdir(parents=True, exist_ok=True)
        icon = make_app_icon()
        icon.pixmap(256, 256).save(str(args.generate_icon / "QwenDesk.png"))
        if not icon.pixmap(256, 256).save(str(args.generate_icon / "QwenDesk.ico"), "ICO"):
            raise RuntimeError("ICO output failed")
        return 0
    if args.smoke_test:
        from smoke import run
        return run(app, args.smoke_test)
    state_dir = args.state_dir or Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "QwenDesk" / "Python"
    socket = QLocalSocket()
    server_name = "QwenDesk-Python-v03-" + os.environ.get("USERNAME", "local")
    socket.connectToServer(server_name)
    if socket.waitForConnected(400):
        socket.write(b"show")
        socket.flush()
        socket.waitForBytesWritten(400)
        return 0
    QLocalServer.removeServer(server_name)
    server = QLocalServer()
    window = Window(state_dir)
    def activate():
        connection = server.nextPendingConnection()
        if connection:
            connection.disconnectFromServer()
        window.showNormal()
        window.raise_()
        window.activateWindow()
    server.newConnection.connect(activate)
    if not server.listen(server_name):
        raise RuntimeError(tr('无法建立本机单实例控制通道。'))
    window.show()
    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
        try:
            (base / "LocalModelDesk-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            raise
