"""Isolated launcher state and action tests. Never query the user's deployment."""
from pathlib import Path
import json
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from app import HOME, LIBRARY, LOGS, MONITOR, POWER, SETTINGS, Window
from controller import DEFAULT_PROFILE, MODEL
from i18n import set_language


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.window = Window(self.root, test=True)
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(set_language, "zh")
        self.window.settings["root"] = str(self.root)
        self.online = {"health": {"service": "strata", "model": MODEL, "max_context": DEFAULT_PROFILE.context,
                                  "loaded": True}, "desktop_count": 1, "cli_available": True}
        self.window.render_status(self.online)

    def test_lazy_pages_reuse_slots_and_respect_busy_close(self):
        window = self.window
        self.assertIsNone(window.power)
        self.assertIsNone(window.monitor)
        window.navigate(POWER)
        power = window.power
        self.assertIsNotNone(power)
        self.assertIsNone(window.monitor)
        window.navigate(MONITOR)
        monitor = window.monitor
        self.assertIsNotNone(monitor)
        for index, page in ((LOGS, window.log_page), (SETTINGS, window.preferences),
                            (MONITOR, monitor), (POWER, power)):
            window.navigate(index)
            self.assertIs(window.stack.currentWidget(), page)
            self.assertEqual(window.stack.currentIndex(), index)
        self.assertEqual(window.stack.count(), 6)
        power.busy = True
        self.assertFalse(window.close())
        self.assertFalse(window.jobs.closed)
        power.busy = False
        self.assertTrue(window.close())

    def test_first_library_visit_during_operation_honors_busy_and_selection(self):
        window = self.window
        self.assertIsNone(window.library)
        window.set_busy(True)
        window.navigate(LIBRARY)
        library = window.library
        self.assertFalse(library.reload_button.isEnabled())
        self.assertTrue(library.library_buttons)
        self.assertFalse(any(item.isEnabled() for item in library.library_buttons))
        library.adapt(410)
        self.assertFalse(any(item.isEnabled() for item in library.library_buttons))
        window.set_busy(False)
        with patch.object(window, "notify"):
            library.reload_button.click()
        self.assertIs(library.catalog, window.catalog)
        library.library_buttons[0].click()
        self.assertEqual(window.stack.currentIndex(), HOME)
        self.assertEqual(window.home.picker.selected_profile().family, window.catalog.families[0].key)
        window.navigate(LIBRARY)
        self.assertIs(window.library, library)

    def test_status_changes_only_render_affected_fields(self):
        window = self.window
        window.home.refresh_button.setEnabled(False)
        with patch.object(window, "render_status", wraps=window.render_status) as render:
            window.status_done(dict(self.online))
            self.assertTrue(window.home.refresh_button.isEnabled())
            response = dict(self.online, free_bytes=2**30, health=dict(self.online["health"], uptime=42))
            window.status_done(response)
            self.assertEqual(window.home.disk_value.text(), "1.0 GiB")
            self.assertIs(window.last_poll, response)
            render.assert_not_called()
            window.status_done({"error": "offline"})
            render.assert_called_once()
            self.assertFalse(window.home.unload_button.isEnabled())
            window.status_done(self.online)
            self.assertEqual(render.call_count, 2)

    def test_background_and_minimized_timers_preserve_pause(self):
        window = self.window
        window.show()
        window.navigate(MONITOR)
        monitor = window.monitor
        monitor.submit = Mock()
        with patch.object(window, "refresh") as refresh, patch.object(window, "isActiveWindow") as active:
            try:
                window.test = monitor.test = False
                active.return_value = True
                window.sync_polling()
                refresh.assert_called_once()
                self.assertEqual((window.timer.interval(), monitor.timer.interval()), (8000, 500))
                active.return_value = False
                window.sync_polling()
                self.assertEqual((window.timer.interval(), monitor.timer.interval()), (30000, 2000))
                refresh.assert_called_once()
                monitor.submit.assert_called_once()
                with patch.object(window, "isMinimized", return_value=True):
                    window.sync_polling()
                    self.assertFalse(window.timer.isActive() or monitor.timer.isActive())
                    monitor.toggle_pause()
                window.sync_polling()
                window.sync_polling()
                self.assertEqual(refresh.call_count, 2)
                self.assertTrue(window.timer.isActive())
                self.assertFalse(monitor.timer.isActive())
                monitor.toggle_pause()
                self.assertTrue(monitor.timer.isActive())
                window.hide()
                self.assertFalse(window.timer.isActive() or monitor.timer.isActive())
            finally:
                monitor.test = window.test = True
                window.close()

    def test_idle_measurement_resumes_once_with_a_simulated_service(self):
        from ui_benchmark import measure
        from PySide6.QtCore import QTimer
        original = QTimer.start
        output = self.root / "idle.json"

        def shortened(timer, *args):
            return original(timer, 15) if args == (65000,) else original(timer, *args)

        with patch.object(QTimer, "start", shortened), patch("app.query_gpus") as gpu:
            measure(self.app, Window, output, long_idle=True)
        gpu.assert_not_called()
        report = json.loads(output.read_bytes())
        self.assertEqual(report["minimized"]["polls"], 0)
        self.assertEqual(report["minimized"]["end_interval_ms"], 0)
        self.assertEqual(report["restore_polls"], 1)

    def test_live_indicator_only_animates_in_foreground(self):
        window = self.window
        window.show()
        dot = window.home.status_pill.dot
        with patch.object(window, "isActiveWindow") as active:
            active.return_value = True
            window.sync_polling()
            self.assertTrue(dot.timer.isActive())
            active.return_value = False
            window.sync_polling()
            self.assertFalse(dot.timer.isActive())
            window.render_status(self.online)
            self.assertFalse(dot.timer.isActive())
        window.close()

    def test_rail_click_and_palette_follow_busy_state(self):
        from ui.commands import palette_commands
        window = self.window
        window.sidebar.nav_by_page[SETTINGS].click()
        self.assertEqual(window.stack.currentIndex(), SETTINGS)
        window.sidebar.collapse_button.click()
        self.assertTrue(window.settings["rail_compact"])
        self.assertTrue(window.sidebar.compact)
        window.set_busy(True)
        actions = {terms: action for _, terms, action in palette_commands(window)}
        self.assertNotIn("start launch run opencode", actions)
        actions["page go navigate home"]()
        self.assertEqual(window.stack.currentIndex(), HOME)
        actions["theme dark"]()
        self.assertTrue(window.dark)

    def test_monitor_polling_follows_visibility_and_pause(self):
        window = self.window
        window.show()
        window.navigate(MONITOR)
        monitor = window.monitor
        window.navigate(HOME)
        monitor.submit = Mock()
        monitor.test = False
        window.navigate(MONITOR)
        self.assertTrue(monitor.timer.isActive())
        monitor.submit.assert_called_once()
        window.navigate(HOME)
        self.assertFalse(monitor.timer.isActive())
        window.navigate(MONITOR)
        self.assertTrue(monitor.timer.isActive())
        monitor.submit.assert_called_once()  # The earlier request is still pending.
        monitor.toggle_pause()
        window.navigate(HOME)
        window.navigate(MONITOR)
        self.assertFalse(monitor.timer.isActive())
        monitor.toggle_pause()
        self.assertTrue(monitor.timer.isActive())
        window.close()
        self.assertFalse(monitor.timer.isActive())

    def test_logs_before_navigation_can_be_exported_and_cleared(self):
        window = self.window
        window.log("后台任务完成")
        window.navigate(LOGS)
        page = window.log_page
        output = self.root / "log.txt"
        with patch("pages.logs.QFileDialog.getSaveFileName", return_value=(str(output), "")):
            page.log_buttons[1].click()
        self.assertIn("后台任务完成", output.read_text(encoding="utf-8"))
        page.log_buttons[2].click()
        self.assertEqual(page.logs.toPlainText(), "")
        self.assertEqual(window.last_message, "后台任务完成")

    def test_language_button_saves_only_language_and_keeps_draft(self):
        window = self.window
        page = window.preferences
        page.root.setText("draft")
        page.language_choice.setCurrentData("en")
        with patch.object(window, "confirm") as confirm:
            page.save_language.click()
            confirm.assert_called_once()
        self.assertEqual(json.loads((self.root / "settings.json").read_bytes())["language"], "en")
        self.assertEqual(window.deployment().root, self.root)
        self.assertEqual(page.root.text(), "draft")

    def test_user_changes_emit_one_complete_profile_each(self):
        picker = self.window.home.picker
        observed = []
        picker.changed.connect(lambda: observed.append(picker.selected_profile()))
        picker.quant.setCurrentText("IQ3_XXS")
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[-1].context, 65536)
        picker.images_pick.click()
        self.assertEqual(len(observed), 2)
        self.assertTrue(observed[-1].images)
        self.assertIn("图片输入", self.window.home.preview.selection_title.text())
        picker.apply_profile(DEFAULT_PROFILE)
        self.assertEqual(len(observed), 2)
        self.assertEqual(picker.selected_profile(), DEFAULT_PROFILE)

    def test_poll_does_not_redraw_unchanged_budget(self):
        window = self.window
        preview = window.home.preview
        with patch.object(preview, "render_budget", wraps=preview.render_budget) as draw:
            window.render_status({"health": None})
            window.render_status(self.online)
            draw.assert_not_called()
            window.home.picker.context_pick.setCurrentData(65536)
            draw.assert_called_once()
            self.assertEqual(draw.call_args.args[0].context, 65536)
            window.preferences.theme.setCurrentData("dark" if not window.dark else "light")
            self.assertEqual(draw.call_count, 2)

    def test_action_bar_tracks_width_without_changing_full_label(self):
        window = self.window
        window.render_status({"health": None})
        home = window.home
        home.adapt(410, 300, False)
        self.assertEqual(home.bar.start_button.text(), "启动 + OpenCode")
        self.assertEqual(home.bar.start_button.accessibleName(), "启动模型并打开 OpenCode")
        self.assertTrue(home.bar.notice.isHidden())
        home.adapt(410, 300, True)
        self.assertFalse(home.bar.notice.isHidden())
        home.adapt(950, 700, False)
        self.assertEqual(home.bar.start_button.text(), home.bar.start_button.accessibleName())

    def test_status_error_survives_profile_and_theme_changes(self):
        window = self.window
        window.status_done({"error": "timeout"})
        window.home.picker.quant.setCurrentText("IQ3_XXS")
        window.preferences.theme.setCurrentData("dark")
        self.assertEqual(window.home.status_pill.text(), "状态异常")
        self.assertEqual(window.home.running_tile.value.full_text, "—")
        self.assertNotIn("复用", window.home.preview.model_hint.text())
        self.assertFalse(window.home.bar.start_button.isEnabled())
        self.assertFalse(window.home.unload_button.isEnabled())
        window.render_status(self.online)
        self.assertTrue(window.home.unload_button.isEnabled())

    def test_stale_success_and_failure_do_not_replace_current_poll(self):
        window = self.window
        workers = []
        window.test = False
        try:
            with patch.object(window.jobs.pool, "start", side_effect=workers.append), patch("launch.Controller") as factory:
                window.refresh()
                window.refresh()
                self.assertEqual(len(workers), 1)
                window.set_busy(True)
                self.assertEqual(window.home.status_pill.text(), "操作中")
                window.set_busy(False)
                window.recheck_status()
                window.settings["root"] = str(self.root / "next")
                window.recheck_status()
                self.assertEqual(len(workers), 3)
                factory.return_value.status.side_effect = [RuntimeError("late failure"),
                                                         {"health": None, "desktop_count": 0}, self.online]
                workers[0].run()
                self.app.processEvents()
                self.assertTrue(window.jobs.running("status"))
                self.assertTrue(window.status.pending)
                self.assertFalse(window.home.refresh_button.isEnabled())
                workers[2].run()
                self.app.processEvents()
                self.assertEqual(factory.call_args.args[0], self.root / "next")
                workers[1].run()
                self.app.processEvents()
                self.assertFalse(window.jobs.pending)
                self.assertTrue(window.home.refresh_button.isEnabled())
                self.assertEqual(window.home.status_pill.text(), "未连接")
                self.assertFalse(window.home.all_button.isEnabled())
                self.assertFalse(window.home.close_button.isEnabled())
        finally:
            window.test = True

    def test_closed_window_discards_queued_callbacks_and_rejects_work(self):
        window = self.window
        callback = Mock()
        with patch.object(window.jobs.pool, "start", side_effect=lambda worker: worker.run()):
            window.jobs.submit(lambda log: log("stale"), callback, callback, log=callback)
            window.jobs.submit(lambda log: 1 / 0, callback, callback)
            window.close()
            self.app.processEvents()
            self.assertFalse(window.jobs.pending)
            self.assertFalse(window.jobs.submit(Mock(), callback, callback))
            callback.assert_not_called()

    def test_failed_poll_releases_refresh_and_allows_retry(self):
        window = self.window
        window.test = False
        try:
            with patch.object(window.jobs.pool, "start", side_effect=lambda worker: worker.run()), patch("launch.Controller") as factory:
                factory.return_value.status.side_effect = [RuntimeError("timeout"), self.online]
                window.refresh()
                self.app.processEvents()
                self.assertEqual(window.status.error, "timeout")
                self.assertTrue(window.home.refresh_button.isEnabled())
                window.refresh()
                self.app.processEvents()
                self.assertTrue(window.status.ready)
                self.assertIsNone(window.status.error)
        finally:
            window.test = True

    def test_setup_shortcut_and_reuse_without_cli(self):
        window = self.window
        window.render_status({"health": None, "cli_available": False})
        self.assertFalse(window.home.bar.plan_button.isEnabled())
        window.home.bar.start_button.click()
        self.assertEqual(window.stack.currentIndex(), SETTINGS)
        window.navigate(HOME)
        window.render_status(dict(self.online, cli_available=False, desktop_count=0))
        self.assertEqual(window.home.bar.start_button.text(), "打开 OpenCode")
        self.assertTrue(window.home.bar.start_button.isEnabled())
        self.assertFalse(window.home.unload_button.isEnabled())
        window.render_status(dict(self.online, health=dict(self.online["health"], loaded=False)))
        self.assertIn("重新加载", window.home.bar.start_button.text())

    def test_automatic_gpu_selection_waits_for_detection(self):
        window = self.window
        window.gpu_detecting = True
        window.render_status({"health": None})
        self.assertFalse(window.home.bar.start_button.isEnabled())
        self.assertFalse(window.home.bar.plan_button.isEnabled())
        window.preferences.gpu_mode.setCurrentData("single")
        self.assertTrue(window.home.bar.start_button.isEnabled())
        self.assertFalse(window.deployment().dual)
        window.gpu_detecting = False
        window.gpu_count = 2
        window.preferences.gpu_mode.setCurrentData("auto")
        self.assertTrue(window.deployment().dual)

    def test_deployment_drafts_and_failed_saves_do_not_replace_active_paths(self):
        window = self.window
        draft = self.root / "draft"
        draft.mkdir()
        window.preferences.root.setText(str(draft))
        window.preferences.strata_cli.setText(str(draft / "strata.cmd"))
        window.home.open_desktop.setChecked(False)
        self.assertTrue(window.save_settings())
        self.assertEqual(window.deployment().root, self.root)
        self.assertIsNone(window.deployment().cli)
        original = (self.root / "settings.json").read_bytes()
        with patch("services.settings.write_json", side_effect=PermissionError), patch.object(window, "notify") as notice:
            window.preferences.save_button.click()
            self.assertEqual(notice.call_args.args[1], "warning")
        self.assertEqual(window.deployment().root, self.root)
        self.assertEqual((self.root / "settings.json").read_bytes(), original)
        with patch.object(window, "notify"):
            window.preferences.save_button.click()
        self.assertEqual(window.deployment().root, draft)
        self.assertEqual(window.deployment().cli, draft / "strata.cmd")
        self.assertFalse(json.loads((self.root / "settings.json").read_bytes())["open_desktop"])

    def test_pick_is_frozen_across_confirmation_and_retry(self):
        window = self.window
        window.home.picker.quant.setCurrentText("IQ3_XXS")
        choice = window.home.picker.selected_profile()

        def confirm(*_):
            window.render_status({"health": None, "desktop_count": 0})
            return True

        with patch.object(window, "confirm", side_effect=confirm), patch.object(window, "run_operation") as run:
            window.home.bar.start_button.click()
            request = run.call_args.args[0]
            self.assertEqual(request.expected, DEFAULT_PROFILE)
            self.assertEqual(request.profile, choice)
            self.assertTrue(request.open_desktop)
            window.use_family("qwen4-35b-a3b")
            window.choose_profile(DEFAULT_PROFILE)
            self.assertEqual(window.home.picker.selected_profile(), choice)
            window.operation_done({"needs_force": True}, request, restart_service=True)
            run.assert_called_with(request, force=True, restart_service=True)
            self.assertTrue(window.busy)

    def test_model_only_uses_frozen_settings_in_worker(self):
        window = self.window
        window.render_status({"health": None})
        window.home.open_desktop.click()
        self.assertEqual(window.home.bar.start_button.text(), "仅启动模型")
        with patch.object(window, "confirm", return_value=True), patch.object(window, "run_operation") as run:
            window.home.bar.start_button.click()
            request = run.call_args.args[0]
        window.settings["root"] = "changed"
        with patch("launch.Controller") as controller:
            request.execute(Mock())
            self.assertEqual(controller.call_args.args[0], self.root)
            controller.return_value.start.assert_called_once_with(
                DEFAULT_PROFILE, force=False, restart_service=False, expected=None, open_desktop=False)

    def test_start_button_worker_and_followup_poll(self):
        window = self.window
        window.render_status({"health": None})
        window.home.open_desktop.click()
        window.test = False  # Enable the automatic post-operation poll with a fake controller.
        try:
            with patch("launch.Controller") as factory, patch.object(window, "confirm", return_value=True), \
                    patch.object(window, "notify"):
                controller = factory.return_value
                controller.start.return_value = {"message": "ready"}
                controller.status.return_value = dict(self.online, desktop_count=0)
                window.home.bar.start_button.click()
                self.assertTrue(window.busy)
                end = time.monotonic() + 5
                while window.jobs.pending and time.monotonic() < end:
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertFalse(window.jobs.pending)
                self.assertFalse(window.busy)
                self.assertEqual(window.home.status_pill.text(), "已就绪")
                self.assertTrue(window.home.unload_button.isEnabled())
                self.assertFalse(window.home.bar.start_button.isEnabled())
                controller.start.assert_called_once()
                controller.status.assert_called_once()
        finally:
            window.test = True
