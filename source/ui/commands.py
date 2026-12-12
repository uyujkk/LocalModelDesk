"""Create actions from the current selection each time the command palette opens."""
from controller import Profile
from i18n import tr
from pages.base import tokens
from ui.widgets import CommandPalette


def palette_commands(window):
    go = tr('前往')
    commands = [(f"{go} · {item.property('title')}", "page go navigate " + item.property("glyph"),
                 lambda p=page: window.navigate(p)) for page, item in window.sidebar.nav_by_page.items()]
    commands += [(tr('切换到深色主题'), "theme dark", lambda: window.preferences.theme.setCurrentData("dark")),
                 (tr('切换到浅色主题'), "theme light", lambda: window.preferences.theme.setCurrentData("light")),
                 (tr('主题跟随系统'), "theme system", lambda: window.preferences.theme.setCurrentData("system"))]
    if window.busy:
        return commands
    for item, terms in ((window.home.bar.start_button, "start launch run opencode"),
                        (window.home.bar.plan_button, "plan check download"), (window.home.unload_button, "unload stop"),
                        (window.home.close_button, "close opencode"), (window.home.all_button, "close all end"),
                        (window.home.refresh_button, "refresh status")):
        if item.isEnabled():
            commands.append((item.accessibleName() or item.text(), terms, item.click))
    images = window.home.picker.images_pick.isChecked()
    for family in window.catalog.families:
        for build in family.builds:
            profile = Profile(build.name, family.context_for(build.name), images and family.supports_images, family.key)
            commands.append((f"{tr('选择模型')} · {family.title} {build.name}", f"model {family.key} {build.arg}",
                             lambda pr=profile: window.choose_profile(pr)))
    family = window.home.picker.current_family()
    for value in family.contexts:
        commands.append((f"{tr('上下文')} · {tokens(value)}", f"context {tokens(value)} {value}",
                         lambda v=value: window.home.picker.context_pick.setCurrentData(v)))
    return commands


def open_palette(window):
    palette = CommandPalette(window, palette_commands(window), tr('输入命令、页面或模型…'))
    palette.setStyleSheet(window.styleSheet())
    try:
        if palette.open_over(window) and callable(palette.chosen):
            palette.chosen()
    finally:
        palette.deleteLater()
