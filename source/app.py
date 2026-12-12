"""Local Model Desk — Python / PySide6 desktop shell."""
from __future__ import annotations

from i18n import set_language, tr

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import traceback

from PySide6.QtCore import QEvent, QTimer, QLocale, Slot, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout,
    QMainWindow, QStackedWidget,
    QVBoxLayout, QWidget,
)

import catalog as model_catalog
from gpu_power import query_gpus
from pages.base import ScrollPage, tokens
from pages.home import WorkbenchPage
from pages.logs import LogsPage
from pages.settings import SettingsPage
from services import settings as settings_store
from jobs import Jobs
from launch import Deployment, Operation, ServiceStatus
from ui import polling
from ui.appearance import apply_chrome, apply_palette
from ui.theme import LIGHT, symbol
from ui.commands import open_palette
from ui.navigation import HOME, LIBRARY, MONITOR, POWER, LOGS, SETTINGS, NavigationRail
from ui.widgets import AuroraBackground, Toast, button, label

VERSION = "1.2.0"
APP_NAME = "Local Model Desk"
ASSETS = Path(__file__).resolve().parent / "assets"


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


class Window(QMainWindow):
    def __init__(self, state_dir: Path, test: bool = False):
        super().__init__()
        self.state_dir = state_dir
        self.test = test
        self.settings = settings_store.read_settings(state_dir)
        language = self.settings.get("language", "zh" if test else "system")
        if language == "system":
            language = "zh" if QLocale.system().name().startswith("zh") else "en"
        set_language(language)
        self.catalog = model_catalog.use_catalog(None if test else self.user_catalog)
        self.follow_running = "profile" not in self.settings
        self.status = ServiceStatus()
        self.last_poll = {}
        self.busy = False
        self.operation_label = ""
        self.power = None
        self.monitor = None
        self.gpu_count = None
        self.gpu_detecting = not test
        self.dark = False
        self.colors = LIGHT
        self.jobs = Jobs(self)
        self.last_message = tr('就绪。选择启动，开始本地工作。')
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(make_app_icon())
        # Keep Qt's native title bar and maximize button for Windows Snap Layouts.
        self.setMinimumSize(410, 300)
        area = self.screen().availableGeometry()
        self.resize(1240 if test else min(1240, area.width() - 24),
                    840 if test else min(840, area.height() - 56))
        self.scroll_pages = []
        self.library = None
        self.build_ui()
        self.toast = Toast(self.centralWidget())
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.log(tr('Local Model Desk {0} 已就绪。', VERSION))
        for problem in self.catalog.problems:
            self.log(tr('自定义模型目录未加载：{0}', problem))
        self.render_status({"health": None, "desktop_count": 0} if test else {"pending": True})
        if not test:
            QTimer.singleShot(400, self.detect_gpus)

    # ── settings ─────────────────────────────────────────────────────────
    @property
    def user_catalog(self) -> Path:
        return self.state_dir / "models.json"

    def save_settings(self, **changes) -> bool:
        # Only Save deployment commits path edits. Automatic saves must leave drafts alone.
        profile = self.home.picker.selected_profile()
        try:
            settings = settings_store.save_settings(
                self.state_dir, self.settings, profile, theme=self.preferences.theme.currentData(),
                gpu_mode=self.preferences.gpu_mode.currentData(), open_desktop=self.home.open_desktop.isChecked(),
                **changes)
        except OSError as exc:
            message = tr('设置未能保存：{0}', exc)
            self.log(message)
            self.notify(message, "warning")
            return False
        self.settings = settings
        return True

    def saved_profile(self):
        return settings_store.saved_profile(self.settings, self.catalog, test=self.test)

    # ── shell ────────────────────────────────────────────────────────────
    def build_ui(self):
        shell = AuroraBackground()
        shell.setObjectName("shell")
        self.shell = shell
        self.setCentralWidget(shell)
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.sidebar = NavigationRail(self.windowIcon(), VERSION)
        self.sidebar.selected.connect(self.navigate)
        self.sidebar.compact_requested.connect(lambda value: self.set_rail_compact(value, manual=True))
        layout.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.make_dashboard()
        # Reserve stable navigation indices without constructing hidden pages.
        self.stack.addWidget(QWidget())  # LIBRARY
        self.stack.addWidget(QWidget())  # MONITOR
        self.stack.addWidget(QWidget())  # POWER
        self.log_page = LogsPage()
        self.log_page.copied.connect(self.notify)
        self.log_page.save_failed.connect(
            lambda error: self.confirm(tr('无法保存日志'), error, tr('知道了'), informational=True))
        self.preferences = SettingsPage(self.settings)
        self.preferences.save_requested.connect(self.save_root)
        self.preferences.language_requested.connect(self.save_language)
        self.preferences.theme.currentIndexChanged.connect(self.theme_changed)
        self.preferences.gpu_mode.changed.connect(self.gpu_mode_changed)
        for page in (self.log_page, self.preferences):
            self.scroll_pages.append(page)
            self.stack.addWidget(page)
        self.layout_dashboard()
        self.navigate(HOME)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: open_palette(self))

    def set_rail_compact(self, compact: bool, manual: bool = False):
        if manual:
            self.settings["rail_compact"] = compact
        self.sidebar.adapt(compact, self.width(), self.height())
        self.layout_dashboard()

    # ── workbench ────────────────────────────────────────────────────────
    def make_dashboard(self):
        home = WorkbenchPage(self.catalog, self.saved_profile(), self.settings.get("open_desktop") is not False)
        self.home = home
        self.stack.addWidget(home)
        home.command_button.clicked.connect(lambda: open_palette(self))
        home.refresh_button.clicked.connect(self.refresh)
        home.picker.library_requested.connect(lambda: self.navigate(LIBRARY))
        home.picker.changed.connect(self.profile_changed)
        home.open_desktop.toggled.connect(self.profile_changed)
        home.preview.match_button.clicked.connect(self.match_running)
        home.bar.details.clicked.connect(lambda: self.navigate(LOGS))
        home.bar.plan_button.clicked.connect(lambda: self.operation("plan"))
        home.bar.start_button.clicked.connect(self.start)
        home.close_button.clicked.connect(lambda: self.operation("close"))
        home.unload_button.clicked.connect(self.unload)
        home.all_button.clicked.connect(self.close_all)

    def match_running(self):
        active = self.status.active
        if active and not self.busy:
            self.choose_profile(active)

    def profile_changed(self):
        self.follow_running = False
        self.render_status()
        if not self.test:
            self.save_settings()

    # ── model library ────────────────────────────────────────────────────
    def use_family(self, key):
        if self.busy:
            return
        self.home.picker.family_pick.setCurrentData(key)
        self.navigate(HOME)

    def reload_catalog(self):
        if self.busy:
            return
        profile = self.home.picker.selected_profile()
        self.catalog = model_catalog.use_catalog(None if self.test else self.user_catalog)
        self.home.picker.set_catalog(self.catalog, profile if self.catalog.get(profile.family) else self.saved_profile())
        if self.library is not None:
            self.library.set_catalog(self.catalog)
        self.render_status(self.last_poll)  # Resolve the service against the updated catalog.
        if self.catalog.problems:
            self.notify(tr('自定义模型目录未加载：{0}', self.catalog.problems[0]), "warning")
        else:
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

    # ── settings ─────────────────────────────────────────────────────────
    def gpu_mode_changed(self):
        self.render_status()
        if not self.test:
            self.save_settings()

    def save_language(self):
        if self.save_settings(language=self.preferences.language_choice.currentData()):
            self.confirm(tr("界面语言"), tr("保存后重新打开应用，语言设置即可生效。"), tr("知道了"), True)

    # ── GPU power ────────────────────────────────────────────────────────
    def gpu_count_changed(self, count):
        self.gpu_count = count
        self.gpu_detecting = False
        self.render_status()

    def detect_gpus(self):
        def failed(error):
            self.gpu_detecting = False
            self.preferences.gpu_state.setText(tr('无法读取 NVIDIA 显卡：{0}', error))
            self.render_status()
        self.jobs.submit(lambda _: query_gpus(), lambda cards: self.gpu_count_changed(len(cards)), failed)

    def dual_gpu(self) -> bool:
        mode = self.preferences.gpu_mode.currentData()
        if mode in ("dual", "single"):
            return mode == "dual"
        return self.gpu_count is not None and self.gpu_count >= 2

    def render_gpu_state(self):
        if self.gpu_count is not None:
            self.preferences.gpu_state.setText(tr('检测到 {0} 张 NVIDIA 显卡，当前按{1}启动。', self.gpu_count,
                                      tr('双卡') if self.dual_gpu() else tr('单卡')))

    # ── navigation & theme ───────────────────────────────────────────────
    def load_page(self, index):
        if index == LIBRARY and self.library is None:
            from pages.library import LibraryPage
            page = LibraryPage(self.catalog, self.busy)
            page.selected.connect(self.use_family)
            page.reload_requested.connect(self.reload_catalog)
            page.edit_requested.connect(self.open_user_catalog)
            self.library = page
        elif index == MONITOR and self.monitor is None:
            from monitor_ui import MonitorPage
            page = MonitorPage(self.jobs.submit, self.test)
            page.setContentsMargins(14, 10, 14, 6)
            page.title.set_colors(self.colors)
            self.monitor = page
            page.sync_polling(polling.intervals(self).monitor)
        elif index == POWER and self.power is None:
            from pages.power import PowerPage
            page = PowerPage(self.jobs.submit, lambda *args: self.confirm(*args))
            page.detected.connect(self.gpu_count_changed)
            page.logged.connect(self.log)
            page.notified.connect(self.notify)
            self.power = page
        else:
            return
        if isinstance(page, ScrollPage):
            page.set_colors(self.colors)
            page.adapt(self.width() - self.sidebar.width())
            self.scroll_pages.append(page)
        placeholder = self.stack.widget(index)
        self.stack.removeWidget(placeholder)
        placeholder.deleteLater()
        self.stack.insertWidget(index, page)

    def navigate(self, index):
        self.load_page(index)
        self.stack.setCurrentIndex(index)
        self.sidebar.select(index, self.colors)
        if index == POWER and not self.test:
            self.power.refresh()

    def apply_theme(self):
        theme = self.preferences.theme.currentData()
        self.dark, self.colors = apply_palette(self, theme)
        p = self.colors
        self.sidebar.set_colors(p)
        self.home.set_colors(p, self.dark)
        self.shell.set_colors(p)
        for page in self.scroll_pages:
            page.set_colors(p)
        if self.monitor is not None:
            self.monitor.title.set_colors(p)
        self.render_status()
        self.modern_chrome()

    def modern_chrome(self):
        if not self.test:
            apply_chrome(self, self.dark, self.colors)

    def sync_polling(self):
        if not hasattr(self, "timer") or self.jobs.closed:
            return
        self.home.status_pill.dot.sync_animation()
        self.sidebar.rail_state.dot.sync_animation()
        rates = polling.intervals(self)
        if polling.schedule(self.timer, 0 if self.test else rates.status):
            self.refresh()
        if self.monitor is not None:
            self.monitor.sync_polling(rates.monitor)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            self.sync_polling()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.sync_polling()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_polling()
        self.set_rail_compact(self.settings.get("rail_compact", self.width() < 1120) is True)
        QTimer.singleShot(0, self.modern_chrome)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_rail_compact(self.settings.get("rail_compact", self.width() < 1120) is True)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.place()

    def layout_dashboard(self):
        width = self.width() - self.sidebar.width()
        for page in self.scroll_pages:
            page.adapt(width)
        self.home.adapt(width, self.height(), self.busy)

    def theme_changed(self):
        self.apply_theme()
        if not self.test:
            self.save_settings()

    def choose_profile(self, profile):
        if self.busy:
            return
        self.home.picker.apply_profile(profile)
        self.profile_changed()
        self.navigate(HOME)

    def notify(self, text: str, glyph: str = "info"):
        tone = {"warning": "warn", "check": "success"}.get(glyph, "accent")
        color = {"warn": self.colors["warn"], "success": self.colors["success"]}.get(tone, self.colors["accent"])
        self.toast.show_message(text, symbol(glyph, color, 18))

    # ── file pickers ─────────────────────────────────────────────────────
    def deployment(self):
        def optional_path(key):
            value = self.settings.get(key)
            return Path(value) if isinstance(value, str) and value else None
        return Deployment(optional_path("root") or Path(r"E:\Strata-Qwen-Test"),
                          optional_path("opencode_exe"), optional_path("strata_cli"), self.dual_gpu())

    def save_root(self):
        root = self.preferences.root.text().strip()
        if not root or not Path(root).is_absolute() or not Path(root).is_dir():
            self.preferences.root.setFocus()
            self.notify(tr('请选择有效的 Strata 部署根目录。'), "warning")
            return
        if not self.save_settings(root=root, opencode_exe=self.preferences.opencode_exe.text().strip(),
                                  strata_cli=self.preferences.strata_cli.text().strip()):
            return
        self.log(tr('安装位置已保存：') + root)
        self.notify(tr('部署设置已保存。'), "check")
        self.recheck_status()

    @Slot(str)
    def log(self, text):
        if text.strip():
            self.log_page.append(text)
            self.last_message = text.splitlines()[-1]
            self.home.bar.notice.setText(self.last_message)

    def confirm(self, title: str, text: str, action: str, informational: bool = False) -> bool:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setFixedWidth(min(480, self.width() - 20))
        dialog.setStyleSheet(self.styleSheet())
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(28, 26, 28, 22)
        layout.setSpacing(14)
        layout.addWidget(label(title, "cardTitle"))
        layout.addWidget(label(text, "muted", True, plain=True))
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
    def set_busy(self, busy: bool, label: str = ""):
        self.busy = busy
        self.operation_label = label
        if busy:
            self.jobs.invalidate("status")
        self.preferences.set_busy(busy)
        if self.library is not None:
            self.library.set_busy(busy)
        self.home.set_busy(busy, self.jobs.running("status"))
        self.render_status()

    def operation(self, action: str):
        controls = self.home.controls
        if self.busy or not controls[action].isEnabled():
            return
        # Snapshot both the target and the service the user saw *before* opening a modal dialog.
        # A status poll can finish while the confirmation dialog is on screen.
        profile = self.home.picker.selected_profile()
        active = self.status.active
        request = Operation(action, self.deployment(), profile, active, self.home.open_desktop.isChecked())
        if not request.deployment.root.is_dir():
            self.navigate(SETTINGS)
            self.notify(tr('请选择有效的 Strata 部署根目录。'), "warning")
            return
        if action == "start" and (active != profile or not self.status.ready):
            detail = tr('启动 {0} / {1}。首次启动可能下载模型。', profile.title, profile.context_name)
            if active == profile:
                detail = tr('重新加载 {0} / {1}。', profile.title, profile.context_name)
            elif active:
                detail = tr('从 {0} / {1} 切换到 {2} / {3}。请先保存正在运行的任务。', active.title, active.context_name,
                            profile.title, profile.context_name)
            if not request.open_desktop:
                detail += " " + tr('仅启动模型，不修改 OpenCode。')
            if profile.spec.supports_images:
                detail += " " + ((tr("图片输入将开启（CPU）。") if profile.spec.vision == "cpu" else tr("图片输入将开启。"))
                                 if profile.images else tr("图片输入将关闭。"))
            for warning in profile.spec.warning_texts(profile.quant, profile.context, profile.images):
                detail += " " + warning
            if not self.confirm(tr('启动所选配置'), detail, tr('继续')):
                return
        elif action == "unload":
            if not self.confirm(tr('卸载模型'), tr('停止模型服务并释放内存和显存。模型文件会保留，正在生成的任务会被中断。'), tr('卸载模型')):
                return
        elif action == "all":
            if not self.confirm(tr('结束本次工作'), tr('关闭 OpenCode 后卸载模型。请先保存工作并结束正在执行的任务。'), tr('全部关闭')):
                return
        if action == "plan":
            self.navigate(LOGS)
        self.set_busy(True, controls[action].text())
        self.run_operation(request)

    def run_operation(self, request, force=False, restart_service=False):
        self.home.bar.notice.setText(tr('正在执行，请稍候。详细输出可在运行日志中查看。'))
        self.jobs.submit(lambda emit: request.execute(emit, force, restart_service),
                         lambda result: self.operation_done(result, request, restart_service),
                         self.operation_error, log=self.log)

    def operation_done(self, result, request, restart_service=False):
        if result.get("needs_service_restart"):
            if self.confirm(tr("重启 OpenCode 后台服务"),
                            tr("当前后台服务由其他配置启动。请先保存工作并结束运行中的任务，再切换到 Local Model Desk 的配置。"),
                            tr("重启并继续")):
                self.run_operation(request, restart_service=True)
                return
            self.log(tr("已取消切换 OpenCode 后台服务。"))
        elif result.get("needs_force"):
            if self.confirm(tr('OpenCode 仍在运行'), tr('它可能已经最小化到托盘。是否强制退出此安装的 OpenCode？未完成的任务可能中断。'), tr('强制退出')):
                self.run_operation(request, force=True, restart_service=restart_service)
                return
            self.log(tr('已取消强制退出。没有继续卸载模型。') if request.action == "all" else tr('已取消强制退出。'))
        else:
            message = result.get("message", tr('操作完成。'))
            self.log(message)
            self.notify(message, "check")
        self.set_busy(False)
        self.recheck_status()

    def operation_error(self, error):
        self.log(tr('操作未完成：') + error)
        self.navigate(LOGS)
        self.set_busy(False)
        self.recheck_status()
        self.confirm(tr('操作未完成'), error, tr('知道了'), True)

    def start(self):
        if self.home.needs_setup:
            self.navigate(SETTINGS)
            self.preferences.root.setFocus()
            return
        self.operation("start")

    def unload(self):
        self.operation("unload")

    def close_all(self):
        self.operation("all")

    def recheck_status(self):
        self.jobs.invalidate("status")
        if not self.test:
            self.render_status({"pending": True})
            self.refresh()

    @Slot()
    def refresh(self):
        if self.busy or self.test or self.jobs.closed or self.jobs.running("status"):
            return
        deployment = self.deployment()
        self.home.refresh_button.setEnabled(False)
        self.jobs.submit(lambda _: deployment.controller().status(), self.status_done,
                         lambda error: self.status_done({"error": error}), key="status")

    def status_done(self, result):
        self.home.refresh_button.setEnabled(not self.busy)
        previous = self.status
        self.last_poll = result
        self.status = ServiceStatus.from_result(result)
        # Free space may drift between reads even while the service is idle.
        if self.status != replace(previous, free_bytes=self.status.free_bytes):
            self.render_status()
        elif self.status.free_bytes != previous.free_bytes:
            self.render_disk()
        if self.status.error is not None:
            message = tr('状态检查：') + self.status.error
            if self.last_message != message:
                self.log(message)

    # ── rendering ────────────────────────────────────────────────────────
    def render_disk(self):
        free = self.status.free_bytes
        self.home.disk_value.setText(f"{free / 1024 ** 3:.1f} GiB" if free is not None else "—")

    def render_status(self, result=None):
        if result is not None:
            self.last_poll = result
            self.status = ServiceStatus.from_result(result)
        status = self.status
        active, external = status.active, status.external
        if active and self.follow_running:
            self.home.picker.apply_profile(active)
            self.follow_running = False
        profile = self.home.picker.selected_profile()
        linked = self.home.open_desktop.isChecked()
        detecting = self.gpu_detecting and self.preferences.gpu_mode.currentData() == "auto"
        state = status.for_selection(profile, linked=linked, detecting=detecting)
        ready, has_cli = state.ready, state.has_cli
        images = (" · " + (tr("图片已开启") if active.images else tr("图片已关闭"))) if active and active.spec.supports_images else ""
        if state.pending:
            badge, tone, text = tr('检查中'), "accent", tr('正在检查本地服务…')
        elif state.failed:
            badge, tone, text = tr('状态异常'), "danger", tr('状态检查失败')
        elif ready:
            badge, tone = tr('已就绪'), "success"
            text = tr('当前运行：{0} / {1}', active.title, active.context_name) + images
        elif active:
            badge, tone = tr('已卸载'), "warn"
            text = tr('当前服务：{0} / {1}（已卸载）', active.title, active.context_name) + images
        elif external and external["kind"] == "model":
            badge, tone = tr('目录外模型'), "warn"
            text = tr('当前服务：{0} / {1}（不在模型目录中）', external["model"],
                      tokens(external["context"]) if external["context"] else "?")
        elif external:
            badge, tone = (tr('端口占用') if external["kind"] == "service" else tr('其他配置')), "warn"
            text = tr('无法管理 8080 端口上的服务。')
        else:
            badge, tone, text = tr('未连接'), "neutral", tr('当前服务未连接')
        if self.busy:
            badge, tone = tr('操作中'), "accent"
        self.home.status_pill.set(badge, tone)
        self.home.preview.active_model.setText(text)
        self.sidebar.rail_state.set(tr('本地模型已就绪') if ready and not self.busy else badge, tone)
        running = f"{active.title} · {active.context_name}" if active else external["model"] if external else "—"
        self.sidebar.rail_model.setText(running)
        self.home.running_tile.value.setText(running)
        self.home.running_tile.setToolTip(running)
        desktop_state = badge if status.desktop_count is None else tr('运行中') if state.desktop else tr('未运行')
        if not linked:
            desktop_state += tr(' · 仅启动模型')
        self.home.desktop_status.setText(desktop_state)
        self.render_disk()
        version = status.version
        self.home.engine_tile.value.setText(version or "—")
        auto = self.preferences.gpu_mode.currentData() == "auto"
        self.home.gpu_tile.value.setText(tr('检测中') if detecting else tr('未识别') if auto and not self.gpu_count
                                    else tr('双卡') if self.dual_gpu() else tr('单卡'))
        self.home.gpu_tile.setToolTip(tr('自动检测不到显卡时，不传双卡角色。可在设置中手动选择。')
                                 if auto and not self.gpu_count else self.preferences.gpu_mode.currentText())
        self.render_gpu_state()
        self.preferences.cli_state.setText(tr('当前生效的 Strata Control 版本：{0}', version) if version and has_cli
                               else tr('尚未找到 strata.cmd。') if not has_cli else badge)

        self.home.show_state(state, busy=self.busy, operation_label=self.operation_label, colors=self.colors)

    def closeEvent(self, event):
        if self.busy or (self.power is not None and self.power.busy):
            event.ignore()
            self.log(tr('操作正在进行，请等待完成后关闭控制台。'))
            self.notify(tr('操作正在进行，请等待完成后关闭控制台。'), "warning")
        else:
            self.timer.stop()
            if self.monitor is not None:
                self.monitor.timer.stop()
            self.jobs.shutdown()
            if not self.test:
                self.save_settings()
            event.accept()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", type=Path)
    parser.add_argument("--benchmark", type=Path, help="Write isolated UI measurements to a new JSON file")
    parser.add_argument("--idle-benchmark", type=Path, help="Measure 65 seconds with simulated service polls")
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--generate-icon", type=Path)
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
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
    if args.benchmark or args.idle_benchmark:
        from ui_benchmark import measure
        return measure(app, Window, args.idle_benchmark or args.benchmark, long_idle=bool(args.idle_benchmark))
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
