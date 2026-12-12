"""Isolated launcher state and action tests. Never query the user's deployment."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from app import HOME, SETTINGS, Window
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

    def test_status_error_survives_profile_and_theme_changes(self):
        window = self.window
        window.status_task = poll = object()
        window.status_done(poll, {"error": "timeout"})
        window.quant.setCurrentText("IQ3_XXS")
        window.theme.setCurrentData("dark")
        self.assertEqual(window.status_pill.text(), "状态异常")
        self.assertEqual(window.running_tile.value.full_text, "—")
        self.assertNotIn("复用", window.model_hint.text())
        self.assertFalse(window.start_button.isEnabled())
        self.assertFalse(window.unload_button.isEnabled())
        window.render_status(self.online)
        self.assertTrue(window.unload_button.isEnabled())

    def test_stale_success_and_failure_do_not_replace_current_poll(self):
        window = self.window
        window.status_task = old = object()
        window.set_busy(True)
        self.assertEqual(window.status_pill.text(), "操作中")
        window.set_busy(False)
        window.status_task = current = object()
        window.status_done(old, {"error": "late failure"})
        self.assertIs(window.status_task, current)
        window.status_done(current, {"health": None, "desktop_count": 0})
        window.status_done(old, self.online)
        self.assertEqual(window.status_pill.text(), "未连接")
        self.assertFalse(window.all_button.isEnabled())
        self.assertFalse(window.close_button.isEnabled())

    def test_setup_shortcut_and_reuse_without_cli(self):
        window = self.window
        window.render_status({"health": None, "cli_available": False})
        self.assertFalse(window.plan_button.isEnabled())
        window.start_button.click()
        self.assertEqual(window.stack.currentIndex(), SETTINGS)
        window.navigate(HOME)
        window.render_status(dict(self.online, cli_available=False, desktop_count=0))
        self.assertEqual(window.start_button.text(), "打开 OpenCode")
        self.assertTrue(window.start_button.isEnabled())
        self.assertFalse(window.unload_button.isEnabled())
        window.render_status(dict(self.online, health=dict(self.online["health"], loaded=False)))
        self.assertIn("重新加载", window.start_button.text())

    def test_automatic_gpu_selection_waits_for_detection(self):
        window = self.window
        window.gpu_detecting = True
        window.render_status({"health": None})
        self.assertFalse(window.start_button.isEnabled())
        self.assertFalse(window.plan_button.isEnabled())
        window.gpu_mode.setCurrentData("single")
        self.assertTrue(window.start_button.isEnabled())
        self.assertFalse(window.deployment().dual)
        window.gpu_detecting = False
        window.gpu_count = 2
        window.gpu_mode.setCurrentData("auto")
        self.assertTrue(window.deployment().dual)

    def test_deployment_drafts_and_failed_saves_do_not_replace_active_paths(self):
        window = self.window
        draft = self.root / "draft"
        draft.mkdir()
        window.root.setText(str(draft))
        window.strata_cli.setText(str(draft / "strata.cmd"))
        window.open_desktop.setChecked(False)
        self.assertTrue(window.save_settings())
        self.assertEqual(window.deployment().root, self.root)
        self.assertIsNone(window.deployment().cli)
        original = (self.root / "settings.json").read_bytes()
        with patch("app.write_json", side_effect=PermissionError), patch.object(window, "notify") as notice:
            window.save_root()
            self.assertEqual(notice.call_args.args[1], "warning")
        self.assertEqual(window.deployment().root, self.root)
        self.assertEqual((self.root / "settings.json").read_bytes(), original)
        with patch.object(window, "notify"):
            window.save_root()
        self.assertEqual(window.deployment().root, draft)
        self.assertEqual(window.deployment().cli, draft / "strata.cmd")
        self.assertFalse(window.read_settings()["open_desktop"])

    def test_pick_is_frozen_across_confirmation_and_retry(self):
        window = self.window
        window.quant.setCurrentText("IQ3_XXS")
        choice = window.selected_profile()

        def confirm(*_):
            window.render_status({"health": None, "desktop_count": 0})
            return True

        with patch.object(window, "confirm", side_effect=confirm), patch.object(window, "run_operation") as run:
            window.start_button.click()
            request = run.call_args.args[0]
            self.assertEqual(request.expected, DEFAULT_PROFILE)
            self.assertEqual(request.profile, choice)
            self.assertTrue(request.open_desktop)
            window.use_family("qwen4-35b-a3b")
            window.choose_profile(DEFAULT_PROFILE)
            self.assertEqual(window.selected_profile(), choice)
            window.operation_done(object(), {"needs_force": True}, request, restart_service=True)
            run.assert_called_with(request, force=True, restart_service=True)
            self.assertTrue(window.busy)

    def test_model_only_uses_frozen_settings_in_worker(self):
        window = self.window
        window.render_status({"health": None})
        window.open_desktop.click()
        self.assertEqual(window.start_button.text(), "仅启动模型")
        with patch.object(window, "confirm", return_value=True), patch.object(window, "run_operation") as run:
            window.start_button.click()
            request = run.call_args.args[0]
        window.settings["root"] = "changed"
        with patch("app.Controller") as controller:
            request.execute(Mock())
            self.assertEqual(controller.call_args.args[0], self.root)
            controller.return_value.start.assert_called_once_with(
                DEFAULT_PROFILE, force=False, restart_service=False, expected=None, open_desktop=False)

    def test_start_button_worker_and_followup_poll(self):
        window = self.window
        window.render_status({"health": None})
        window.open_desktop.click()
        window.test = False  # Enable the automatic post-operation poll with a fake controller.
        try:
            with patch("app.Controller") as factory, patch.object(window, "confirm", return_value=True), \
                    patch.object(window, "notify"):
                controller = factory.return_value
                controller.start.return_value = {"message": "ready"}
                controller.status.return_value = dict(self.online, desktop_count=0)
                window.start_button.click()
                self.assertTrue(window.busy)
                end = time.monotonic() + 5
                while window.tasks and time.monotonic() < end:
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertFalse(window.tasks)
                self.assertFalse(window.busy)
                self.assertEqual(window.status_pill.text(), "已就绪")
                self.assertTrue(window.unload_button.isEnabled())
                self.assertFalse(window.start_button.isEnabled())
                controller.start.assert_called_once()
                controller.status.assert_called_once()
        finally:
            window.test = True
