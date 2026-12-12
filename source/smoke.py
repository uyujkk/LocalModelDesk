"""Local rendering and background worker acceptance; no real Strata calls."""
from pathlib import Path
import json
import time

from PySide6.QtCore import QThread, QRect, QSize, Qt
from PySide6.QtWidgets import QLabel, QScrollArea

from ui.commands import palette_commands
from app import HOME, LIBRARY, LOGS, MONITOR, POWER, SETTINGS, VERSION, Window
from controller import MODEL, CONTEXT


def check_workbench(app, window):
    """The footer must be visible without scrolling at both ends of the page."""
    app.processEvents()
    scroll = window.stack.widget(HOME).findChild(QScrollArea)
    app.processEvents()  # A sidebar change queues a second resize of the scroll content.
    assert scroll.horizontalScrollBar().maximum() == 0, (scroll.width(), scroll.widget().minimumSizeHint())
    bar = scroll.verticalScrollBar()
    for value in (bar.maximum(), 0):
        bar.setValue(value)
        app.processEvents()
        for item in (window.home.bar.start_button, window.home.bar.plan_button):
            bounds = QRect(item.mapTo(window, item.rect().topLeft()), item.size())
            assert window.rect().contains(bounds) and item.visibleRegion().boundingRect().contains(item.rect()), (
                item.text(), bounds, item.visibleRegion().boundingRect())
            assert item.width() >= item.minimumSizeHint().width(), (item.text(), item.width(), item.minimumSizeHint())
    for tile in window.home.picker.quant.widgets:
        for meta in tile.findChildren(QLabel, "tileMeta"):
            assert meta.height() >= meta.heightForWidth(meta.width()), meta.text()


def check_snap_sizes(app, window, output, lang, monitor_model):
    from ui.widgets import CommandPalette
    assert window.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    window.monitor.received(monitor_model)
    window.set_rail_compact(False, manual=True)
    selected = window.home.picker.selected_profile()
    for width, height in [(960, 500), (850, 750), (640, 640), (570, 680), (425, 720), (410, 300)]:
        window.resize(width, height)
        window.navigate(HOME)
        check_workbench(app, window)
        assert window.size() == QSize(width, height)
        assert window.home.picker.selected_profile() == selected and window.sidebar.nav[-1].geometry().bottom() < height
        if width == 640:
            window.grab().save(str(output / f"LocalModelDesk-snap-{lang}.png"))
        for index in (LIBRARY, MONITOR, POWER, LOGS, SETTINGS):
            window.navigate(index)
            app.processEvents()
            app.processEvents()
            page = window.stack.currentWidget()
            scroll = page if isinstance(page, QScrollArea) else page.findChild(QScrollArea)
            assert page.width() + window.sidebar.width() <= width and page.height() <= height
            assert scroll.horizontalScrollBar().maximum() == 0, (lang, width, index, scroll.widget().minimumSizeHint())
            if index == MONITOR and width == 425:
                frame = "".join(part.text for row in window.monitor.canvas.lines for part in row)
                assert all(value in frame for value in ("89%", "802.7", "RTX 3080", "Recent requests"))
                window.grab().save(str(output / f"LocalModelDesk-snap-monitor-{lang}.png"))
    palette = CommandPalette(window, palette_commands(window), "test")
    palette.setStyleSheet(window.styleSheet())
    palette.adjustSize()
    assert palette.width() <= window.width() and palette.height() <= window.height()
    palette.deleteLater()
    window.resize(1240, 840)
    window.navigate(HOME)
    check_workbench(app, window)
    assert not window.sidebar.compact and window.home.picker.selected_profile() == selected


def run(app, output: Path) -> int:
    output.mkdir(parents=True, exist_ok=True)
    window = Window(output / "settings-fixture", test=True)
    window.gpu_count = 2
    window.preferences.theme.setCurrentIndex(window.preferences.theme.findData("light"))
    window.show()
    assert window.sidebar.rail_version.text() == f"v{VERSION}" and app.applicationVersion() == VERSION
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-light.png"))
    assert "未连接" in window.home.status_pill.text()
    assert all(page is None for page in (window.library, window.power, window.monitor))
    window.set_busy(True)
    window.navigate(LIBRARY)
    assert not window.preferences.root.isEnabled() and not window.home.bar.start_button.isEnabled()
    assert not window.home.open_desktop.isEnabled() and not any(b.isEnabled() for b in window.library.library_buttons)
    window.navigate(HOME)
    assert not any(terms.startswith(("model ", "context ", "start ", "unload ", "close ", "plan "))
                   for _, terms, _ in palette_commands(window))
    window.set_busy(False)
    assert window.preferences.root.isEnabled()
    health = {"service": "strata", "model": MODEL, "max_context": CONTEXT, "loaded": True}
    window.render_status({"health": health, "desktop_count": 1})
    assert "已就绪" in window.home.status_pill.text()
    assert "运行中" in window.home.desktop_status.text()
    window.home.picker.quant.setCurrentText("IQ3_XXS")
    assert window.home.picker.selected_profile().context == 65536
    assert "IQ2_XS / 256K" in window.home.preview.active_model.text()
    window.home.picker.context_pick.setCurrentIndex(window.home.picker.context_pick.findData(262144))
    assert window.home.picker.selected_profile().quant == "IQ3_XXS"
    assert "208K" in window.home.preview.threshold_value.text()
    assert "内存上限" in window.home.preview.model_hint.text()
    assert "切换" in window.home.bar.start_button.text()
    window.home.picker.images_pick.setChecked(True)
    assert window.home.picker.selected_profile().images
    assert "图片已关闭" in window.home.preview.active_model.text()
    selected = window.home.picker.selected_profile()
    window.render_status({"health": {"service": "strata", "model": selected.model,
        "max_context": selected.context, "loaded": True, "images": True}, "desktop_count": 0})
    assert "图片已开启" in window.home.preview.active_model.text()
    assert not "切换" in window.home.bar.start_button.text()
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-model-switch.png"))
    window.preferences.theme.setCurrentIndex(window.preferences.theme.findData("dark"))
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-dark.png"))
    window.home.picker.family_pick.setCurrentData("qwen4-35b-a3b")
    qwen4 = window.home.picker.selected_profile()
    assert (qwen4.family, qwen4.quant, qwen4.context, qwen4.images) == ("qwen4-35b-a3b", "Balanced", 131072, True)
    window.home.picker.images_pick.setChecked(False)
    assert window.home.picker.images_pick.isEnabled()
    assert window.home.picker.context_pick.findData(1048576) >= 0
    assert "切换" in window.home.bar.start_button.text() and "22.64 GB" in window.home.preview.download_tile.value.text()
    window.home.picker.context_pick.setCurrentData(524288)
    assert "512K" in window.home.preview.model_hint.text()
    window.home.picker.context_pick.setCurrentData(131072)
    window.render_status({"health": {"service": "strata", "model": "qwen4-35b-a3b-balanced",
        "max_context": 131072, "loaded": True}, "desktop_count": 1, "strata_version": "0.2.29", "free_bytes": 512 * 1024 ** 3})
    assert "Qwen4-35B-A3B Balanced / 128K" in window.home.preview.active_model.text() and "已就绪" in window.home.status_pill.text()
    assert "复用" in window.home.preview.model_hint.text() and "0.2.29" in window.home.engine_tile.value.text()
    assert window.home.bar.start_button.text() == "同步 OpenCode"
    check_workbench(app, window)
    window.grab().save(str(output / "LocalModelDesk-qwen4-dark.png"))
    window.resize(980, 720)
    check_workbench(app, window)
    window.grab().save(str(output / "LocalModelDesk-qwen4-small.png"))
    window.resize(1240, 840)
    window.home.picker.context_pick.widgets[window.home.picker.context_pick.currentIndex()].click()
    assert window.home.picker.context_pick.widgets[window.home.picker.context_pick.currentIndex()].isChecked()
    window.home.picker.context_pick.setCurrentData(8192)
    assert "512" in window.home.preview.budget_legend.text() and "6,656" in window.home.preview.threshold_value.text()
    window.home.preview.match_button.click()
    assert window.home.picker.selected_profile().context == 131072 and "复用" in window.home.preview.model_hint.text()
    window.home.open_desktop.click()
    assert not window.home.bar.start_button.isEnabled() and window.home.bar.start_button.text() == "模型已就绪"
    window.home.open_desktop.click()
    from ui.widgets import CommandPalette
    palette = CommandPalette(window, palette_commands(window), "test")
    palette.search.setText("context 1M")
    assert palette.list.count() == 1
    palette.run_current()
    palette.chosen()
    assert window.home.picker.selected_profile().context == 1048576 and "1M" in window.home.preview.ring.text
    palette.search.setText("Ultra")
    palette.run_current()
    palette.chosen()
    assert window.home.picker.selected_profile().quant == "Ultra"
    palette.deleteLater()
    window.home.picker.quant.setCurrentData("Balanced")
    window.home.picker.context_pick.setCurrentData(131072)
    window.render_status({"health": {"service": "strata", "model": "mystery-70b", "max_context": 32768,
        "loaded": True}, "desktop_count": 0})
    assert "目录外" in window.home.status_pill.text() and "mystery-70b" in window.home.preview.active_model.text()
    assert not any(item.isEnabled() for item in (window.home.bar.start_button, window.home.all_button, window.home.unload_button))
    window.navigate(LIBRARY)
    app.processEvents()
    window.grab().save(str(output / "LocalModelDesk-library-dark.png"))
    window.navigate(HOME)
    window.home.picker.family_pick.setCurrentData("qwen3.8-flash-next")
    window.home.picker.quant.setCurrentText("IQ3_XXS")
    window.home.picker.context_pick.setCurrentData(262144)
    window.home.picker.images_pick.setChecked(True)
    window.preferences.theme.setCurrentIndex(window.preferences.theme.findData("light"))
    window.resize(980, 720)
    check_workbench(app, window)
    assert "目录外" in window.home.preview.model_hint.text()
    window.grab().save(str(output / "QwenDesk-small.png"))
    for item in [window.home.bar.start_button, window.home.close_button, window.home.unload_button, window.home.all_button]:
        assert item.width() >= item.fontMetrics().horizontalAdvance(item.text()) + 16 and item.height() >= 38
    window.navigate(SETTINGS)
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-settings.png"))
    window.navigate(LOGS)
    window.log("测试日志：中文输出和操作信息正常显示。")
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-logs.png"))
    from monitor_fixture import sample
    from monitor_ui import overview_model
    window.resize(1250, 900)
    window.navigate(MONITOR)
    fixture = sample()
    fixture["live"].update(state="reading", prompt_read=50471, prompt_total=56834, prompt_tokens=56834,
                           generated=0, prefill_tok_s_mean=802.7)
    fixture["hardware"].update(gpu_pcie_gen=2, gpu_pcie_width=16)
    fixture["hardware_static"] = {"cores": 32, "threads": 64}
    fixture["history"] = {"tok_s": [12, 24, 120, 42, 70, 160, 128],
                          "gpu_util": [40, 65, 55, 91, 80, 66],
                          "gpu_temp": [60, 61, 63, 65], "cpu_pct": [4, 14, 9, 13],
                          "gpu_pcie_rx_mb": [0, 50, 0, 180, 0, 190, 60],
                          "disk_read_mb": [0, 0, 12.1, 0, 1.2], "gpu_power": [62, 95, 130, 122, 160]}
    monitor_model = overview_model(fixture, "metrics")
    window.monitor.received(monitor_model)
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-embedded-overview.png"))
    canvas = window.monitor.canvas
    def frame_text():
        return "\n".join("".join(segment.text for segment in row) for row in canvas.lines)
    frame = frame_text()
    assert "802.7" in frame and "89%" in frame
    assert "RTX 3080 Ti" in frame and "Recent requests" in frame and "System RAM" in frame
    window.resize(980, 720)
    app.processEvents()
    window.grab().save(str(output / "QwenDesk-embedded-compact.png"))
    assert "GPU temp" in frame_text()
    from PySide6.QtTest import QTest
    QTest.keyClick(canvas, Qt.Key.Key_Space)
    assert window.monitor.paused
    QTest.keyClick(canvas, Qt.Key.Key_R)
    assert not window.monitor.paused
    window.monitor.failed("offline test")
    assert "offline test" in frame_text() and "802.7" not in frame_text()
    received = []
    window.jobs.submit(lambda emit: {"thread_test": True},
                       lambda value: received.append((value, QThread.currentThread() == app.thread())),
                       lambda error: received.append((error, False)))
    deadline = time.monotonic() + 5
    while not received and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert received and received[0][1], "Worker callback did not run on UI thread"
    from unittest.mock import patch
    from PySide6.QtWidgets import QLineEdit, QPushButton
    from gpu_power import parse_gpus
    import gpu_power

    first = "GPU-12345678-abcd-1234-5678-123456789abc"
    second = "GPU-87654321-dcba-4321-8765-cba987654321"
    fixture = (
        f"0, RTX 3080 Ti, {first}, 151.25, 250.00, 350.00, 100.00, 400.00\n"
        f"1, RTX 3080, {second}, 90.00, 250.00, 350.00, 120.00, 380.00\n"
    )
    initial = parse_gpus(fixture)
    window.navigate(POWER)
    window.power.set_cards(initial)
    app.processEvents()
    window.grab().save(str(output / "LocalModelDesk-power-zh.png"))
    second_card = window.power.cards.itemAt(1).widget()
    editor = second_card.findChild(QLineEdit)
    editor.setText("100")
    buttons = {button.text(): button for button in second_card.findChildren(QPushButton)}
    buttons["应用"].click()
    assert "120.00" in window.power.status.text()
    editor.setText("200")
    after_apply = parse_gpus(fixture.replace("90.00, 250.00", "90.00, 200.00"))
    after_reset = parse_gpus(fixture.replace("90.00, 250.00", "90.00, 350.00"))
    with patch.object(window, "confirm", return_value=True), \
         patch.object(gpu_power, "query_gpus", side_effect=[initial, after_apply, after_apply, after_reset]), \
         patch.object(gpu_power.nvidia, "nvidia_smi", return_value=Path("mock-driver.exe")), \
         patch.object(gpu_power.nvidia, "_run_elevated") as elevate:
        buttons["应用"].click()
        deadline = time.monotonic() + 5
        while window.power.busy and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert "200" in window.power.status.text()
        second_card = window.power.cards.itemAt(1).widget()
        next(button for button in second_card.findChildren(QPushButton) if button.text() == "恢复默认").click()
        deadline = time.monotonic() + 5
        while window.power.busy and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert "350" in window.power.status.text()
        assert [call.args[1] for call in elevate.call_args_list] == [
            ["-i", second, "-pl", "200"], ["-i", second, "-pl", "350.00"],
        ]
    assert not parse_gpus(f"0, RTX 3080, {second}, [N/A], [N/A], [N/A], [N/A], [N/A]")[0].adjustable

    window.preferences.theme.setCurrentData("dark")
    window.home.picker.family_pick.setCurrentData("qwen4-35b-a3b")
    window.render_status({"health": {"service": "strata", "model": window.home.picker.selected_profile().model,
        "max_context": 131072, "loaded": True, "images": True}, "desktop_count": 0,
        "strata_version": "0.2.29", "free_bytes": 512 * 1024 ** 3})
    window.toast.hide()
    window.log("模拟服务已就绪。")
    check_snap_sizes(app, window, output, "zh", monitor_model)
    english_state = output / "settings-english"
    english_state.mkdir(exist_ok=True)
    (english_state / "settings.json").write_text(json.dumps({"language": "en"}), encoding="utf-8")
    english = Window(english_state, test=True)
    english.show()
    assert english.windowTitle() == "Local Model Desk"
    assert english.home.bar.start_button.text() == "Start model and open OpenCode"
    english.gpu_count = 2
    english.home.picker.family_pick.setCurrentData("qwen4-35b-a3b")
    english.home.picker.images_pick.setChecked(True)
    english.preferences.theme.setCurrentData("dark")
    english.render_status({"health": {"service": "strata", "model": english.home.picker.selected_profile().model,
        "max_context": 131072, "loaded": True, "images": True}, "desktop_count": 0,
        "strata_version": "0.2.29", "free_bytes": 512 * 1024 ** 3})
    assert english.home.bar.start_button.text() == "Open OpenCode"
    check_workbench(app, english)
    english.grab().save(str(output / "LocalModelDesk-home-en.png"))
    english.navigate(LIBRARY)
    app.processEvents()
    english.grab().save(str(output / "LocalModelDesk-library-en.png"))
    english.navigate(HOME)
    english.home.picker.quant.setCurrentText("UD-Q4_K_XL")
    english.resize(980, 720)
    check_workbench(app, english)
    english.grab().save(str(output / "LocalModelDesk-small-en.png"))
    english.set_rail_compact(False, manual=True)
    check_workbench(app, english)
    english.set_rail_compact(True, manual=True)
    english.settings.pop("rail_compact")
    english.resize(1240, 840)
    english.navigate(POWER)
    english.power.set_cards(initial)
    assert english.power.status.text() == "NVIDIA GPUs detected: 2"
    assert english.power.refresh_button.text() == "Refresh readings"
    app.processEvents()
    english.grab().save(str(output / "LocalModelDesk-power-en.png"))
    english.resize(1250, 900)
    english.navigate(MONITOR)
    english.monitor.received(monitor_model)
    app.processEvents()
    assert english.monitor.title.text() == "Strata monitor"
    english.grab().save(str(output / "LocalModelDesk-monitor-en.png"))
    english.navigate(SETTINGS)
    app.processEvents()
    english.grab().save(str(output / "LocalModelDesk-settings-en.png"))
    check_snap_sizes(app, english, output, "en", monitor_model)
    english.close()
    window.jobs.pool.waitForDone(5000)
    window.close()
    app.processEvents()
    (output / "checks.json").write_text(json.dumps({"ui_load": True, "light_dark": True,
        "small_layout": True, "busy_controls": True, "status_render": True, "sticky_footer": True,
        "profile_restore": True, "context_budget": True, "model_only": True, "read_only_service": True,
        "background_callback_on_ui_thread": True, "gpu_power": True, "english_ui": True,
        "snap_sizes": True, "narrow_monitor": True, "version": VERSION}, indent=2), encoding="utf-8")
    return 0
