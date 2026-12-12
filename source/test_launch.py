"""Exercise launcher rules without constructing a Qt application."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

from controller import DEFAULT_PROFILE
from launch import Deployment, LaunchState, Operation, ServiceStatus


class ServiceStatusTests(unittest.TestCase):
    def setUp(self):
        self.health = dict(service="strata", model=DEFAULT_PROFILE.model,
                           max_context=DEFAULT_PROFILE.context, loaded=True)

    def selection(self, result):
        return ServiceStatus.from_result(result).for_selection(
            DEFAULT_PROFILE, linked=True, detecting=False)

    def test_offline_unloaded_and_ready_are_distinct(self):
        offline = self.selection({"health": None})
        self.assertFalse(offline.blocked)
        self.assertIsNone(offline.active)
        unloaded = self.selection({"health": dict(self.health, loaded=False)})
        self.assertEqual(unloaded.active, DEFAULT_PROFILE)
        self.assertFalse(unloaded.reuse)
        self.assertTrue(self.selection({"health": self.health}).reuse)

    def test_read_only_reasons_block_model_changes(self):
        for reason, health in (("model", dict(self.health, model="unknown-model")),
                               ("config", dict(self.health, max_context=-1)),
                               ("service", {"service": "other"})):
            with self.subTest(reason=reason):
                state = self.selection({"health": health, "desktop_count": 1})
                self.assertEqual(state.external["kind"], reason)
                self.assertIsNone(state.active)
                flags = state.actions(busy=False)
                self.assertFalse(flags.start or flags.unload or flags.close_all)

    def test_failed_or_pending_probe_never_reuses_cached_health(self):
        for extra in ({"error": "timeout"}, {"pending": True}):
            snapshot = ServiceStatus.from_result(dict(health=self.health, desktop_count=1,
                                                       free_bytes=1024, cli_available=False, **extra))
            state = snapshot.for_selection(DEFAULT_PROFILE, linked=True, detecting=False)
            self.assertFalse(state.ready or state.has_cli)
            self.assertIsNone(state.active)
            self.assertTrue(state.blocked and state.desktop)
            self.assertEqual(snapshot.free_bytes, 1024)
            self.assertTrue(state.actions(busy=False).close)


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.state = LaunchState(
            DEFAULT_PROFILE, active=DEFAULT_PROFILE, external=None, ready=True,
            linked=True, desktop=True, has_cli=True, detecting=False, pending=False, failed=False,
        )

    def test_busy_disables_all_commands(self):
        flags = self.state.actions(busy=True)
        self.assertFalse(any((flags.start, flags.plan, flags.close, flags.unload, flags.close_all, flags.match)))

    def test_unconfirmed_service_cannot_be_replaced_or_stopped(self):
        for changes in (dict(external={"kind": "service"}), dict(pending=True), dict(failed=True)):
            with self.subTest(changes=changes):
                flags = replace(self.state, **changes).actions(busy=False)
                self.assertFalse(flags.start or flags.unload or flags.close_all)
                self.assertTrue(flags.close)

    def test_missing_cli_allows_reuse_but_never_unload(self):
        state = replace(self.state, has_cli=False)
        flags = state.actions(busy=False)
        self.assertTrue(flags.start)
        self.assertFalse(flags.needs_setup or flags.unload or flags.close_all or flags.plan)
        self.assertFalse(replace(state, linked=False).actions(busy=False).start)
        setup = replace(state, ready=False).actions(busy=False)
        self.assertTrue(setup.needs_setup and setup.start)

    def test_switch_waits_for_gpu_detection(self):
        other = replace(DEFAULT_PROFILE, context=DEFAULT_PROFILE.context * 2)
        state = replace(self.state, active=other, detecting=True)
        flags = state.actions(busy=False)
        self.assertTrue(flags.match_visible)
        self.assertFalse(flags.start or flags.unload or flags.plan)
        self.assertTrue(replace(state, detecting=False).actions(busy=False).start)

    def test_invalid_request_cannot_fall_through_to_close(self):
        deployment = Mock(spec=Deployment)
        request = Operation("invalid", deployment, DEFAULT_PROFILE, None, False)
        with self.assertRaises(ValueError):
            request.execute(Mock())
        deployment.controller.return_value.close.assert_not_called()

    def test_close_preserves_confirmed_profile(self):
        for action in ("close", "all"):
            deployment = Mock(spec=Deployment)
            request = Operation(action, deployment, DEFAULT_PROFILE, DEFAULT_PROFILE, True)
            request.execute(Mock(), force=True)
            deployment.controller.return_value.close.assert_called_once_with(
                force=True, stop_after=action == "all", expected=DEFAULT_PROFILE)
