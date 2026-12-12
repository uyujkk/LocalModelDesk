"""Launch preview and context budget computed from the same selected profile."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout

from i18n import tr
from launch import LaunchState
from ui.widgets import Card, ContextRing, Hint, StatTile, button, divider, label
from .base import tokens


class LaunchPreview(Card):
    def __init__(self):
        super().__init__("hero", (18, 14, 18, 16), 11)
        self._last_preview = None
        self.match_button = button(tr('使用当前配置'), "link", 28)
        self.preview_header = self.header(tr('启动预览'), trailing=self.match_button)
        self.selection_title = label("—", "cardSubtitle", True, plain=True)
        self.box.addWidget(self.selection_title)
        self.build_note = label("", "muted", True, plain=True)
        self.box.addWidget(self.build_note)
        ring_row = QHBoxLayout()
        ring_row.setSpacing(10)
        self.ring = ContextRing(136)
        ring_row.addWidget(self.ring)
        self.budget_legend = label("", "muted", True)
        self.budget_legend.setTextFormat(Qt.TextFormat.RichText)
        ring_row.addWidget(self.budget_legend, 1)
        self.box.addLayout(ring_row)
        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.threshold_tile = StatTile(tr('压缩触发点'))
        self.download_tile = StatTile(tr('模型大小'))
        self.download_tile.setToolTip(tr('目录标注的模型大小。实际待下载量请查看下载预检。'))
        self.threshold_value = self.threshold_tile.value
        stats.addWidget(self.threshold_tile, 1)
        stats.addWidget(self.download_tile, 1)
        self.box.addLayout(stats)
        self.box.addStretch()
        self.box.addWidget(divider())
        self.active_model = label("", "muted", True, plain=True)
        self.box.addWidget(self.active_model)
        self.model_hint = Hint("")
        self.model_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.box.addWidget(self.model_hint)

    def show_profile(self, profile, colors):
        # Polls update status and hints frequently. Only redraw the ring when its inputs change.
        key = (profile, profile.spec, colors)
        if key == self._last_preview:
            return
        build = profile.spec.build(profile.quant)
        title = profile.title + (tr(' · 图片输入') if profile.images else "")
        self.selection_title.setText(title)
        self.build_note.setText(build.note_text if build else "")
        self.build_note.setVisible(bool(self.build_note.text()))
        self.download_tile.value.setText(f"{build.download_gb:g} GB" if build and build.download_gb else "—")
        self.threshold_value.setText(tr('{0}（默认）', tokens(profile.input - profile.reserved)))
        self.render_budget(profile, colors)
        self._last_preview = key

    def render_budget(self, profile, c):
        usable = profile.input - profile.reserved
        self.ring.set_values([(usable, c["accent"]), (profile.reserved, c["accent3"]), (profile.output, c["strong"])],
                             profile.context_name, c, "CONTEXT")
        parts = [(c["accent2"], tr('可用输入 {0}', tokens(usable))), (c["accent3"], tr('压缩预留 {0}', tokens(profile.reserved))),
                 (c["muted"], tr('输出上限 {0}', tokens(profile.output)))]
        self.budget_legend.setText("<br>".join(
            f'<span style="color:{color}">●</span>&nbsp;&nbsp;<span style="font-family:Cascadia Mono,Consolas">{text}</span>'
            for color, text in parts))

    def show_hint(self, state: LaunchState, *, busy, operation_label, needs_setup):
        profile = state.profile
        family = profile.spec
        warnings = family.warning_texts(profile.quant, profile.context, profile.images)
        if busy:
            self.model_hint.set((operation_label or tr('操作中')) + "…", "accent")
        elif state.failed:
            self.model_hint.set(tr('暂时无法确认服务状态。请刷新重试，或查看运行日志。'), "danger")
        elif state.pending:
            self.model_hint.set(tr('正在检查本地服务…'), "accent")
        elif state.external:
            self.model_hint.set(tr('当前服务是目录外的模型；此工作台不会停止或替换它。') if state.external["kind"] == "model"
                                else tr('此服务仅供查看，请在原启动器中管理。'), "warn")
        elif needs_setup:
            self.model_hint.set(tr('找不到 strata.cmd，请在设置中确认部署目录。'), "warn")
        elif warnings:
            self.model_hint.set(" ".join(warnings), "warn")
        elif state.reuse:
            self.model_hint.set(tr('模型已加载，将复用当前服务，不会重复加载。') if state.linked
                                else tr('模型已就绪，可连接本地服务。'), "success")
        elif state.active == profile:
            self.model_hint.set(tr('模型已卸载时会自动重新加载，不需要再次下载。'), "accent")
        elif state.active:
            self.model_hint.set(tr('切换配置会重新加载模型，可能重启 OpenCode。请先保存工作。') if state.linked
                                else tr('切换会中断当前生成任务，不会更改 OpenCode 配置。'), "warn")
        elif family.min_strata:
            self.model_hint.set(tr('{0} 需要 Strata {1} 或更新版本。首次使用前可先做下载预检。', family.title, family.min_strata), "accent")
        else:
            self.model_hint.set(tr('首次使用此量化前，可预检剩余空间和下载容量。'), "neutral")
