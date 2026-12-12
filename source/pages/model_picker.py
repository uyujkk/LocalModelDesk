"""Model selection and coherent profile changes for the workbench."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal

from catalog import localized
from controller import Profile
from i18n import tr
from ui.widgets import Card, Choice, Switch, button, label
from .base import tokens


class ModelPicker(Card):
    changed = Signal()
    library_requested = Signal()

    def __init__(self, catalog, initial):
        super().__init__("card", (18, 14, 18, 16), 9)
        self.catalog = catalog
        self.busy = False
        library = button(tr('模型库'), "link", 28)
        library.clicked.connect(lambda: self.library_requested.emit())
        self.header(tr('模型配置'), trailing=library)
        self.family_pick = Choice("tile", columns=2)
        self.family_pick.setAccessibleName(tr('模型'))
        self.box.addWidget(self.family_pick)
        self.box.addWidget(label(tr('版本'), "sectionTitle"))
        self.quant = Choice("tile", columns=2)
        self.quant.setAccessibleName(tr('模型量化'))
        self.box.addWidget(self.quant)
        self.box.addWidget(label(tr('上下文'), "sectionTitle"))
        self.context_pick = Choice("segment")
        self.context_pick.setAccessibleName(tr('上下文长度'))
        self.box.addWidget(self.context_pick)
        self.box.addSpacing(2)
        self.images_pick = Switch(tr('启用图片输入'))
        self.box.addWidget(self.images_pick, 0, Qt.AlignmentFlag.AlignLeft)
        self.images_note = label("", "subtle", True, plain=True)
        self.box.addWidget(self.images_note)
        self.box.addStretch()
        self.fill_families()
        self.apply_profile(initial)
        self.family_pick.changed.connect(self.family_changed)
        self.quant.changed.connect(self.quant_changed)
        self.context_pick.changed.connect(lambda _: self.changed.emit())
        self.images_pick.toggled.connect(lambda _: self.changed.emit())

    def fill_families(self):
        with QSignalBlocker(self.family_pick):
            self.family_pick.set_items([{"text": family.title, "data": family.key, "meta": localized(family.tag),
                                     "tip": localized(family.description)}
                                    for family in self.catalog.families])

    def fill_family_options(self, family):
        def meta(build):
            parts = []
            if build.download_gb:
                parts.append(f"{build.download_gb:g} GB")
            if build.quality:
                parts.append(tr('一致率 {0}', build.quality))
            return " · ".join(parts)
        self.quant.set_items([{"text": build.name, "data": build.name, "meta": meta(build),
                               "tip": build.note_text, "badge": tr('推荐') if build.recommended else ""}
                              for build in family.builds])
        self.context_pick.set_items([{"text": tokens(value), "data": value} for value in family.contexts])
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
        with (QSignalBlocker(self.family_pick), QSignalBlocker(self.quant),
              QSignalBlocker(self.context_pick), QSignalBlocker(self.images_pick)):
            self.family_pick.setCurrentData(family.key)
            self.fill_family_options(family)
            self.quant.setCurrentData(profile.quant if family.build(profile.quant) else family.default_build().name)
            context = profile.context if profile.context in family.contexts else family.context_for(self.quant.currentData())
            self.context_pick.setCurrentData(context)
            self.images_pick.setChecked(profile.images and family.supports_images)

    def family_changed(self, key):
        family = self.catalog.get(key)
        if family is None:
            return
        build = family.default_build().name
        self.apply_profile(Profile(build, family.context_for(build), self.images_pick.isChecked(), family.key))
        self.changed.emit()

    def quant_changed(self):
        family = self.current_family()
        build = self.quant.currentData()
        with QSignalBlocker(self.context_pick):
            self.context_pick.setCurrentData(family.context_for(build))
        self.changed.emit()

    def set_catalog(self, catalog, profile):
        self.catalog = catalog
        self.fill_families()
        self.apply_profile(profile)

    def set_busy(self, busy):
        self.busy = busy
        for control in (self.family_pick, self.quant, self.context_pick):
            control.setEnabled(not busy)
        self.images_pick.setEnabled(not busy and self.current_family().supports_images)

    def adapt(self, width):
        self.family_pick.set_columns(1 if width < 500 else 2)
        self.quant.set_columns(1 if width < 500 else 2)
        self.context_pick.set_columns(4 if width < 500 else 7)
