"""Model catalog cards, built on the first visit to the library."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from catalog import localized
from i18n import tr
from ui.theme import symbol
from ui.widgets import Card, Hint, button, divider, label
from .base import ScrollPage, tokens


class LibraryPage(ScrollPage):
    selected = Signal(str)
    reload_requested = Signal()
    edit_requested = Signal()

    def __init__(self, catalog, busy):
        reload_button = button(tr('重新加载'), "subtle")
        open_button = button(tr('编辑自定义目录'))
        super().__init__(tr('模型库'), tr('内置目录与自定义 models.json 合并显示；自定义条目可新增模型或覆盖同名内置模型。'),
                         [reload_button, open_button], "02 · MODELS")
        self.catalog = catalog
        self.busy = busy
        self.narrow = None
        self.reload_button = reload_button
        self.open_button = open_button
        reload_button.clicked.connect(self.reload_requested.emit)
        open_button.clicked.connect(self.edit_requested.emit)
        self.library_box = QVBoxLayout()
        self.library_box.setSpacing(14)
        self.body.addLayout(self.library_box)
        self.body.addStretch()
        self.library_buttons = []
        self.set_busy(busy)

    def set_busy(self, busy):
        self.busy = busy
        self.reload_button.setEnabled(not busy)
        for item in self.library_buttons:
            item.setEnabled(not busy)

    def set_colors(self, colors):
        super().set_colors(colors)
        self.reload_button.setIcon(symbol("refresh", colors["muted"], 16))
        self.open_button.setIcon(symbol("edit", colors["muted"], 16))

    def adapt(self, width):
        super().adapt(width)
        if self.narrow != (width < 890):
            self.narrow = width < 890
            self.fill_library()

    def set_catalog(self, catalog):
        self.catalog = catalog
        self.fill_library()

    def fill_library(self):
        self.library_buttons = []
        while self.library_box.count():
            item = self.library_box.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        for problem in self.catalog.problems:
            self.library_box.addWidget(Hint(tr('自定义模型目录未加载：{0}', problem), "danger"))
        for family in self.catalog.families:
            card = Card()
            chips = QHBoxLayout()
            chips.setSpacing(6)
            use = button(tr('在工作台使用'), "primary", 34)
            use.setEnabled(not self.busy)
            self.library_buttons.append(use)
            use.clicked.connect(lambda _=False, key=family.key: self.selected.emit(key))
            card.header(family.title, localized(family.description), None if self.narrow else use)
            if self.narrow:
                card.box.addWidget(use)
                details = [localized(family.tag), tr('内置') if family.source == "builtin" else tr('自定义'),
                           tr('图片输入') if family.supports_images else tr('仅文本'), family.strata_family]
                if family.min_strata:
                    details.append(f"Strata ≥ {family.min_strata}")
                card.box.addWidget(label(" · ".join(filter(None, details)), "subtle", True, plain=True))
                for build in family.builds:
                    card.box.addWidget(divider())
                    parts = [build.name + (" ★" if build.recommended else ""),
                             f"{build.download_gb:g} GB" if build.download_gb else "", build.quality]
                    card.box.addWidget(label(" · ".join(filter(None, parts)), "cardSubtitle", True, plain=True))
                    card.box.addWidget(label(family.model_id(build.name), "mono", True, plain=True))
                    if build.note_text:
                        card.box.addWidget(label(build.note_text, "muted", True, plain=True))
                card.box.addWidget(label(tr('可选上下文：{0}', " · ".join(tokens(v) for v in family.contexts)), "subtle", True))
                self.library_box.addWidget(card)
                continue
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
