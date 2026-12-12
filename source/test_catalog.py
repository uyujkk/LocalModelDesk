import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import catalog
from catalog import Catalog, CatalogError, parse
from controller import (Controller, ControlError, DEFAULT_PROFILE, MODEL, Profile, command_line, control_version, external_model,
                        find_cli, running_profile, sync_config)

QWEN4 = "qwen4-35b-a3b"


class CatalogTests(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parent / "test-work"
        workspace.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=workspace)
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()
        catalog.use_catalog(None)

    def test_builtin_catalog_lists_qwen4_first_and_keeps_flash_next(self):
        families = catalog.catalog().families
        self.assertEqual(families[0].key, QWEN4)
        qwen4 = families[0]
        self.assertEqual([b.name for b in qwen4.builds], ["Compact", "Balanced", "Ultra", "UD-Q4_K_XL"])
        self.assertEqual(qwen4.default_build().name, "Balanced")
        self.assertEqual(qwen4.context_for("Balanced"), 131072)
        self.assertTrue(qwen4.supports_images)
        self.assertEqual(qwen4.contexts[-1], 1048576)
        legacy = catalog.catalog().get("qwen3.8-flash-next")
        self.assertEqual(legacy.context_for("IQ3_XXS"), 65536)
        self.assertEqual(legacy.context_for("IQ2_XS"), 262144)

    def test_qwen4_launch_arguments(self):
        profile = Profile("Balanced", 131072, False, QWEN4)
        self.assertEqual(profile.model, "qwen4-35b-a3b-balanced")
        self.assertEqual(profile.preset, "qwen4-balanced-dual12g-128k")
        args = profile.launch_args(Path(r"E:\Strata\models"))
        self.assertEqual(args[:7], ["launch", "--family", QWEN4, "--model", "balanced", "--context", "128k"])
        self.assertEqual(args[args.index("--gpu-roles") + 1], "0=main,1=helper")
        self.assertEqual(args[args.index("--vision") + 1], "off")
        self.assertNotIn("--kv", args)
        self.assertEqual(args[-1], "qwen4-balanced-dual12g-128k")
        command_line(Path(r"E:\Strata\strata.cmd"), args)  # every value passes the safe-argument check

    def test_qwen4_unsloth_gguf_build(self):
        profile = Profile("UD-Q4_K_XL", 131072, True, QWEN4)
        self.assertEqual(profile.model, "qwen4-35b-a3b-ud-q4_k_xl")
        self.assertEqual(profile.preset, "qwen4-ud-q4kxl-dual12g-128k")
        args = profile.launch_args(Path(r"E:\Strata\models"))
        self.assertEqual(args[:7], ["launch", "--family", QWEN4, "--model", "ud-q4_k_xl", "--context", "128k"])
        self.assertEqual(args[args.index("--gpu-roles") + 1], "0=main,1=helper")
        self.assertEqual(args[args.index("--vision") + 1], "on")
        self.assertEqual(profile.preset_for(False), "qwen4-ud-q4kxl-single-128k")
        health = {"service": "strata", "model": "qwen4-35b-a3b-ud-q4_k_xl", "max_context": 131072, "loaded": True}
        self.assertEqual(running_profile(health).quant, "UD-Q4_K_XL")
        command_line(Path(r"E:\Strata\strata.cmd"), args)

    def test_qwen4_images_and_1m_context(self):
        args = Profile("Balanced", 1048576, True, QWEN4).launch_args(Path(r"E:\m"))
        self.assertEqual(args[args.index("--vision") + 1], "on")
        self.assertEqual(args[args.index("--context") + 1], "1m")
        self.assertEqual(Profile("Balanced", 1048576, True, QWEN4).preset, "qwen4-balanced-dual12g-1m")
        command_line(Path(r"E:\Strata\strata.cmd"), args)
        text = Profile("Balanced", 131072, False, QWEN4).launch_args(Path(r"E:\m"))
        self.assertEqual(text[text.index("--vision") + 1], "off")

    def test_images_are_never_requested_from_a_family_without_vision(self):
        user = self.root / "models.json"
        user.write_text(json.dumps({"families": [
            {"key": "text-only", "strata_family": "t", "model_prefix": "t-", "contexts": [8192],
             "builds": [{"name": "A"}], "vision": "none"}]}), encoding="utf-8")
        catalog.use_catalog(user)
        args = Profile("A", 8192, True, "text-only").launch_args(Path(r"E:\m"))
        self.assertEqual(args[args.index("--vision") + 1], "off")
        health = {"service": "strata", "model": "t-a", "max_context": 8192, "images": True, "loaded": True}
        self.assertEqual(external_model(health)["kind"], "config")

    def test_control_version_prefers_updated_control(self):
        cli = self.root / "terminal" / "0.1.57" / "bin" / "strata.cmd"
        self.assertEqual(control_version(self.root, cli), "0.1.57")
        active = self.root / "components" / "control" / "active.json"
        active.parent.mkdir(parents=True)
        active.write_text('{"version": "0.1.78", "folder": "0.1.78"}', encoding="utf-8")
        self.assertEqual(control_version(self.root, cli), "0.1.78")
        active.write_text('{"version": "../evil"}', encoding="utf-8")
        self.assertEqual(control_version(self.root, cli), "0.1.57")
        self.assertIsNone(control_version(self.root / "none", None))

    def test_single_gpu_mode_drops_roles_and_uses_own_preset(self):
        profile = Profile("Ultra", 524288, False, QWEN4)
        args = profile.launch_args(Path(r"E:\m"), dual=False)
        self.assertNotIn("--gpu-roles", args)
        self.assertEqual(profile.preset_for(False), "qwen4-ultra-single-512k")
        legacy = Profile("IQ2_XS", 262144)
        self.assertEqual(legacy.preset_for(True), "qwen-dual12g-256k")
        self.assertEqual(legacy.launch_args(Path(r"E:\m"), dual=False)[1], "--family")

    def test_running_profile_recognises_catalog_and_external_models(self):
        health = {"service": "strata", "model": "qwen4-35b-a3b-balanced", "max_context": 131072, "loaded": True}
        self.assertEqual(running_profile(health), Profile("Balanced", 131072, False, QWEN4))
        self.assertIsNone(external_model(health))
        other = dict(health, model="mystery-70b")
        self.assertIsNone(running_profile(other))
        self.assertEqual(external_model(other)["model"], "mystery-70b")
        self.assertEqual(external_model(other)["kind"], "model")
        self.assertIsNone(running_profile(dict(health, service="other")))
        self.assertIsNone(external_model(None))

    def test_external_model_is_never_stopped(self):
        c = Controller(self.root)
        foreign = {"service": "strata", "model": "mystery-70b", "max_context": 8192, "loaded": True}
        with patch.object(c, "health", return_value=foreign), patch.object(c, "run_cli") as cli:
            with self.assertRaises(ControlError):
                c.stop()
            cli.assert_not_called()

    def test_find_cli_prefers_newest_version_and_honours_override(self):
        for version in ("0.1.57", "0.2.29", "0.2.3", "notes"):
            folder = self.root / "terminal" / version / "bin"
            folder.mkdir(parents=True)
            (folder / "strata.cmd").write_text("@echo off\n", encoding="ascii")
        self.assertEqual(find_cli(self.root).parent.parent.name, "0.2.29")
        override = self.root / "terminal" / "0.1.57" / "bin" / "strata.cmd"
        self.assertEqual(find_cli(self.root, override), override)
        self.assertIsNone(find_cli(self.root, self.root / "missing.cmd"))
        self.assertIsNone(find_cli(self.root / "nowhere"))

    def test_user_catalog_adds_and_replaces_families(self):
        user = self.root / "models.json"
        user.write_text(json.dumps({"families": [
            {"key": "my-model", "title": "My Model", "strata_family": "custom", "model_prefix": "my-model-",
             "contexts": [16384, 32768], "builds": [{"name": "Q4", "arg": "q4"}]},
            {"key": QWEN4, "title": "Qwen4 tuned", "strata_family": QWEN4, "model_prefix": "qwen4-35b-a3b-",
             "contexts": [65536], "builds": [{"name": "Balanced", "arg": "balanced"}]},
        ]}), encoding="utf-8")
        loaded = catalog.use_catalog(user)
        self.assertEqual(loaded.get(QWEN4).title, "Qwen4 tuned")
        self.assertEqual(loaded.get(QWEN4).source, "user")
        self.assertEqual(loaded.get("my-model").default_context, 32768)
        self.assertEqual(Profile("Q4", 16384, False, "my-model").preset, "my-model-q4-dual12g-16k")

    def test_broken_user_catalog_falls_back_to_builtin(self):
        user = self.root / "models.json"
        user.write_text("{not json", encoding="utf-8")
        loaded = Catalog.load(user)
        self.assertEqual(loaded.first().key, QWEN4)
        self.assertTrue(loaded.problems)

    def test_unsafe_catalog_values_are_rejected(self):
        bad = {"families": [{"key": "x", "strata_family": "qwen & whoami", "model_prefix": "x-",
                             "contexts": [8192], "builds": [{"name": "A"}]}]}
        with self.assertRaises(CatalogError):
            parse(json.dumps(bad), "user")

    def test_open_code_v1_gets_qwen4_from_existing_template(self):
        config = self.root / "opencode.json"
        config.write_text(json.dumps({"provider": {"strata": {"models": {MODEL: {"limit": {"context": 1}}}}}}),
                          encoding="utf-8")
        profile = Profile("Balanced", 131072, False, QWEN4)
        self.assertTrue(sync_config(config, profile))
        data = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(data["model"], "strata/qwen4-35b-a3b-balanced")
        model = data["provider"]["strata"]["models"]["qwen4-35b-a3b-balanced"]
        self.assertEqual(model["name"], "Qwen4-35B-A3B Balanced via Strata")
        self.assertEqual(model["limit"]["context"], 131072)
        self.assertIn(MODEL, data["provider"]["strata"]["models"])


class LaunchGuardTests(unittest.TestCase):
    def setUp(self):
        workspace = Path(__file__).resolve().parent / "test-work"
        workspace.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=workspace)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.cli = root / "terminal" / "0.2.29" / "bin" / "strata.cmd"
        self.cli.parent.mkdir(parents=True)
        self.cli.touch()
        self.config = root / "agent" / "config" / "opencode" / "opencode.json"
        self.config.parent.mkdir(parents=True)
        self.config.write_text(json.dumps({"provider": {"strata": {"models": {MODEL: {"limit": {}}}}}}),
                               encoding="utf-8")
        (root / "agent" / "Start-Qwen-Desktop.cmd").touch()
        self.health = {"service": "strata", "model": MODEL, "max_context": DEFAULT_PROFILE.context, "loaded": True}
        with patch("controller.find_desktop", return_value=None):
            self.controller = Controller(root)
        self.desktop = Mock()
        self.controller.desktop_processes = Mock(return_value=[self.desktop])
        self.controller.health = Mock(return_value=self.health)
        self.controller.run_cli = Mock()

    def test_unrecognised_responses_and_changed_profiles_never_close_or_restart(self):
        c = self.controller
        for health, kind in (({}, "service"), (dict(self.health, service="other"), "service"),
                             (dict(self.health, max_context=8192), "config"), (dict(self.health, images=0), "config"),
                             (dict(self.health, loaded="false"), "config"), (dict(self.health, model="new"), "model")):
            with self.subTest(health=health):
                self.assertIsNone(running_profile(health))
                self.assertEqual(external_model(health)["kind"], kind)
                c.health.return_value = health
                with self.assertRaises(ControlError):
                    c.start(force=True)
                with self.assertRaises(ControlError):
                    c.stop()
                with self.assertRaises(ControlError):
                    c.close(force=True, stop_after=True)
        for health, expected in ((self.health, None), (None, DEFAULT_PROFILE),
                                 (dict(self.health, images=True), DEFAULT_PROFILE)):
            with self.subTest(health=health, expected=expected):
                c.health.return_value = health
                with self.assertRaises(ControlError):
                    c.start(force=True, expected=expected)
                with self.assertRaises(ControlError):
                    c.stop(expected=expected)
                with self.assertRaises(ControlError):
                    c.close(force=True, stop_after=True, expected=expected)
        c.health.return_value = None
        self.assertIn("未连接", c.stop(expected=None)["message"])
        self.desktop.kill.assert_not_called()
        c.run_cli.assert_not_called()

    def test_switch_rechecks_snapshot_after_plan(self):
        c = self.controller
        c.health.side_effect = [self.health, dict(self.health, max_context=65536)]
        with self.assertRaises(ControlError):
            c.start(Profile("Balanced", 131072, False, QWEN4), expected=DEFAULT_PROFILE, force=True)
        c.run_cli.assert_called_once()
        self.assertIn("--plan", c.run_cli.call_args.args[0])
        self.desktop.kill.assert_not_called()

    def test_model_that_appears_while_desktop_exits_is_left_alone(self):
        c = self.controller
        c.desktop_processes.side_effect = lambda: [] if self.desktop.kill.called else [self.desktop]
        for operation in ("start", "close"):
            with self.subTest(operation=operation):
                self.desktop.kill.reset_mock()
                c.health.side_effect = [None, self.health]
                with self.assertRaises(ControlError):
                    if operation == "start":
                        c.start(force=True, expected=None)
                    else:
                        c.close(force=True, stop_after=True, expected=None)
                self.desktop.kill.assert_called_once()
                c.run_cli.assert_not_called()

    def test_missing_cli_blocks_shutdown_but_not_reuse(self):
        c = self.controller
        self.cli.unlink()
        with self.assertRaises(ControlError):
            c.close(force=True, stop_after=True, expected=DEFAULT_PROFILE)
        for health in (None, dict(self.health, loaded=False)):
            c.health.return_value = health
            with self.assertRaises(ControlError):
                c.start(force=True)
        self.desktop.kill.assert_not_called()
        c.health.return_value = self.health
        sync_config(self.config)
        self.assertIn("已在运行", c.start(expected=DEFAULT_PROFILE)["message"])
        c.run_cli.assert_not_called()

    def test_wrong_loaded_model_fails_immediately_and_preserves_config(self):
        c = self.controller
        before = self.config.read_bytes()
        c.health.side_effect = [None, dict(self.health, model="other")]
        c.desktop_processes.return_value = []
        with patch("controller.time.sleep") as sleep, self.assertRaisesRegex(ControlError, "其他模型或上下文"):
            c.start(expected=None)
        sleep.assert_not_called()
        c.run_cli.assert_called_once()
        self.assertEqual(self.config.read_bytes(), before)

    def test_status_survives_unreadable_disk_and_reports_cli_separately(self):
        c = self.controller
        with patch("controller.shutil.disk_usage", side_effect=PermissionError):
            status = c.status()
        self.assertIsNone(status["free_bytes"])
        self.assertTrue(status["cli_available"])
        self.assertEqual(status["health"], self.health)
        c.cli_override = self.cli.with_name("missing.cmd")
        self.assertFalse(c.status()["cli_available"])

    def test_unreadable_service_preserves_desktop_status_without_reporting_offline(self):
        self.controller.health.side_effect = ControlError("unavailable")
        status = self.controller.status()
        self.assertEqual(status["error"], "unavailable")
        self.assertNotIn("health", status)
        self.assertEqual(status["desktop_count"], 1)
        self.assertTrue(status["cli_available"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
