"""Adapter tests use in-memory responses, fake processes and temporary configuration."""
from decimal import Decimal
from http.client import IncompleteRead
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from controller import Controller, ControlError, MODEL, sync_config
from gpu_power import set_power_limit
from services.opencode_process import matching_processes
from services.strata_cli import run_command
from services.strata_health import read_health


class HealthTests(unittest.TestCase):
    url = "http://127.0.0.1:8080/"

    def test_endpoint_timeout_and_offline(self):
        opener = Mock()
        opener.open.return_value = BytesIO(b'{"service":"strata"}')
        self.assertEqual(read_health(opener, self.url), {"service": "strata"})
        opener.open.assert_called_once_with(self.url + "health", timeout=4)
        for error in (ConnectionRefusedError(), URLError(ConnectionRefusedError())):
            opener.open.side_effect = error
            self.assertIsNone(read_health(opener, self.url))

    def test_unreadable_response_is_never_offline(self):
        for failure in (TimeoutError(), URLError(TimeoutError()), IncompleteRead(b"x"),
                        HTTPError(self.url, 503, "unavailable", {}, None)):
            with self.subTest(failure=failure), self.assertRaises(ControlError):
                opener = Mock()
                opener.open.side_effect = failure
                read_health(opener, self.url)
        for payload in (b"null", b"[]", b"not json", bytes([255])):
            with self.subTest(payload=payload), self.assertRaises(ControlError):
                opener = Mock()
                opener.open.return_value = BytesIO(payload)
                read_health(opener, self.url)

    def test_failed_probe_blocks_start_and_unload(self):
        with tempfile.TemporaryDirectory() as tmp, patch("controller.find_desktop", return_value=None):
            controller = Controller(Path(tmp))
            controller.opener = Mock()
            controller.opener.open.side_effect = URLError(TimeoutError())
            with patch.object(controller, "run_cli") as run, patch.object(controller, "desktop_processes", return_value=[]):
                self.assertIn("error", controller.status())
                with self.assertRaises(ControlError):
                    controller.start(open_desktop=False)
                with self.assertRaises(ControlError):
                    controller.stop()
                run.assert_not_called()


class ProcessTests(unittest.TestCase):
    def test_only_matching_installation_is_selected(self):
        exe = Path("selected") / "OpenCode.exe"
        selected = Mock(info={"name": exe.name, "exe": str(exe)})
        other = Mock(info={"name": exe.name, "exe": str(Path("other") / exe.name)})
        unknown = Mock(info={"name": exe.name, "exe": None})
        with patch("services.opencode_process.psutil.process_iter", return_value=[other, unknown, selected]):
            self.assertEqual(matching_processes(exe), [selected])

    @patch("services.strata_cli.subprocess.Popen")
    def test_timeout_terminates_cli_and_keeps_output(self, popen):
        process = popen.return_value.__enter__.return_value
        process.stdout = BytesIO(b"starting\n")
        process.wait.side_effect = [subprocess.TimeoutExpired("strata", 900), 1]
        output = []
        with self.assertRaises(ControlError):
            run_command(Path.cwd(), "strata", output.append)
        self.assertEqual(output, ["starting"])
        process.terminate.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)

    @patch("services.strata_cli.subprocess.Popen")
    def test_exit_code_and_unlimited_launch_timeout(self, popen):
        process = popen.return_value.__enter__.return_value
        process.stdout = BytesIO(b"")
        process.wait.return_value = 17
        with self.assertRaisesRegex(ControlError, "17"):
            run_command(Path.cwd(), "strata", Mock(), timeout=None)
        process.wait.assert_called_once_with(timeout=None)
        process.terminate.assert_not_called()


class ConfigTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "opencode.json"
        data = {"provider": {"strata": {"models": {MODEL: {}}}}}
        self.original = (json.dumps(data) + "\r\n").encode("utf-8-sig")
        self.path.write_bytes(self.original)

    def test_preview_does_not_write_and_backup_retains_original_bytes(self):
        self.assertTrue(sync_config(self.path, apply=False))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertTrue(sync_config(self.path))
        self.assertFalse(sync_config(self.path))
        backup, = self.path.parent.glob("*.bak")
        self.assertEqual(backup.read_bytes(), self.original)

    def test_failed_replace_keeps_original_and_cleans_temp(self):
        replace = Path.replace

        def fail_config(source, destination):
            if destination == self.path:
                raise PermissionError("locked")
            return replace(source, destination)

        with patch.object(Path, "replace", fail_config), self.assertRaises(PermissionError):
            sync_config(self.path)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_intervening_edit_is_preserved(self):
        read = Path.read_bytes

        def edit_after_read(path):
            result = read(path)
            if result == self.original:
                path.write_bytes(b"{}")
            return result

        with patch.object(Path, "read_bytes", edit_after_read), self.assertRaises(ControlError):
            sync_config(self.path)
        self.assertEqual(self.path.read_bytes(), b"{}")
        self.assertFalse(list(self.path.parent.glob("*.bak")))


@patch("gpu_power.nvidia.apply_limit")
@patch("gpu_power.nvidia.query_csv")
class PowerTests(unittest.TestCase):
    uuid = "GPU-01234567-0123-0123-0123-0123456789ab"
    row = f"0, Test GPU, {uuid}, 50, 250, 300, 100, 350"

    def test_missing_device_and_invalid_limits_never_write(self, query, apply):
        for data, value in (("", "200"), (self.row, "99"), (self.row, "351"), (self.row, "NaN")):
            query.return_value = data
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                set_power_limit(self.uuid, Decimal(value))
        apply.assert_not_called()

    def test_unchanged_limit_skips_elevation(self, query, apply):
        query.return_value = self.row
        cards = set_power_limit(self.uuid, Decimal("250"))
        self.assertEqual(cards[0].current, Decimal("250"))
        apply.assert_not_called()

    def test_wrong_readback_is_not_success(self, query, apply):
        query.return_value = self.row
        with self.assertRaises(RuntimeError):
            set_power_limit(self.uuid, Decimal("200"))
        apply.assert_called_once_with(self.uuid, Decimal("200"))

    def test_readback_tracks_uuid_across_index_change(self, query, apply):
        query.side_effect = [self.row, self.row.replace("0, Test", "1, Test").replace("250", "200")]
        cards = set_power_limit(self.uuid, Decimal("200"))
        self.assertEqual(cards[0].index, "1")
        apply.assert_called_once_with(self.uuid, Decimal("200"))
