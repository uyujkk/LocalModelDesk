"""Navigation rail and stable stack indices for the desktop shell."""
from PySide6.QtCore import Signal, QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from i18n import tr
from ui.theme import symbol
from ui.widgets import ElidedLabel, StatusChip, button, label

HOME, LIBRARY, MONITOR, POWER, LOGS, SETTINGS = range(6)


class NavigationRail(QFrame):
    selected = Signal(int)
    compact_requested = Signal(bool)

    def __init__(self, icon, version):
        super().__init__()
        self.compact = False
        self.setObjectName("rail")
        self.setFixedWidth(232)
        rail = QVBoxLayout(self)
        rail.setContentsMargins(12, 18, 12, 16)
        rail.setSpacing(2)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        self.brand_icon = QLabel()
        self.brand_icon.setPixmap(icon.pixmap(30, 30))
        brand.addWidget(self.brand_icon)
        words = QVBoxLayout()
        words.setSpacing(0)
        self.brand_title = label("Local Model Desk", "brand")
        self.brand_sub = label("LOCAL · AI · CONSOLE", "brandSub")
        words.addWidget(self.brand_title)
        words.addWidget(self.brand_sub)
        brand.addLayout(words, 1)
        rail.addLayout(brand)
        rail.addSpacing(4)
        self.collapse_button = button(tr('收起侧栏'), "nav", 36)
        self.collapse_button.setToolTip(tr('收起或展开侧栏'))
        self.collapse_button.setAccessibleName(tr('收起或展开侧栏'))
        self.collapse_button.clicked.connect(lambda: self.compact_requested.emit(not self.compact))
        rail.addWidget(self.collapse_button)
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
            rail.addSpacing(5)
            rail.addWidget(heading)
            for title, glyph, page in items:
                item = button(title, "nav", 40)
                item.setCheckable(True)
                item.setProperty("glyph", glyph)
                item.setProperty("title", title)
                item.setToolTip(title)
                item.setAccessibleName(title)
                item.clicked.connect(lambda checked=False, p=page: self.selected.emit(p))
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
        self.rail_model = ElidedLabel("subtle")
        self.rail_model.setMinimumWidth(1)
        status.addWidget(self.rail_state, 0, Qt.AlignmentFlag.AlignLeft)
        status.addWidget(self.rail_model)
        rail.addWidget(self.rail_status)
        self.rail_version = label(f"v{version}", "subtle")
        self.rail_version.setContentsMargins(8, 0, 0, 0)
        rail.addWidget(self.rail_version)

    def adapt(self, compact, width, height):
        forced = width < 900 or height < 600
        compact = compact or forced
        self.collapse_button.setVisible(not forced)
        self.brand_icon.setVisible(height >= 380)
        edge = 3 if height < 380 else 16
        self.layout().setContentsMargins(12, edge, 12, edge)
        if compact == self.compact:
            return
        self.compact = compact
        self.setFixedWidth(64 if compact else 232)
        for widget in [self.brand_title, self.brand_sub, self.rail_status, self.rail_version, *self.rail_captions]:
            widget.setVisible(not compact)
        for item in self.nav:
            item.setText("" if compact else item.property("title"))
        self.collapse_button.setText("" if compact else tr('收起侧栏'))

    def paint_icons(self, p):
        for item in self.nav:
            item.setIcon(symbol(item.property("glyph"), p["accent"] if item.isChecked() else p["muted"], 18))
            item.setIconSize(QSize(18, 18))

    def select(self, index, colors):
        for page, item in self.nav_by_page.items():
            item.setChecked(page == index)
        self.paint_icons(colors)

    def set_colors(self, colors):
        self.paint_icons(colors)
        self.collapse_button.setIcon(symbol("menu", colors["muted"], 18))
        self.rail_state.set_colors(colors)
