"""Verify the one-way preview data without a GUI or running deployment."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from controller import DEFAULT_PROFILE
from probe_core import scenarios, snapshot


class ProbeTests(unittest.TestCase):
    def test_uses_launch_rules_without_controller_or_model_access(self):
        with patch("launch.Controller", side_effect=AssertionError("no real service")):
            cases = scenarios(DEFAULT_PROFILE)
        self.assertTrue(cases["ready"]["reuse"])
        self.assertTrue(cases["ready"]["linked"])
        self.assertFalse(cases["ready"]["start"])
        self.assertTrue(cases["unloaded"]["start"])
        for key in ("external", "pending", "error"):
            self.assertTrue(cases[key]["blocked"])
            for action in ("start", "linked", "unload"):
                self.assertFalse(cases[key][action])

    def test_catalog_budgets_and_defaults(self):
        data = snapshot()
        self.assertTrue(data["simulated"])
        for family in data["families"]:
            self.assertIn(family["default"], [b["name"] for b in family["builds"]])
            for build in family["builds"]:
                self.assertIn(build["default"], [c["tokens"] for c in build["contexts"]])
                for ctx in build["contexts"]:
                    self.assertEqual(ctx["tokens"], ctx["usable"] + ctx["reserved"] + ctx["output"])

    def test_standalone_json_output(self):
        raw = subprocess.check_output([sys.executable, str(Path(__file__).with_name("probe_core.py")), "--snapshot"])
        self.assertEqual(json.loads(raw)["schema"], 1)
