#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only Generalprobe qualification summary."""
import importlib.util
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_generalprobe_qualification.py")
_spec = importlib.util.spec_from_file_location("qikvrt_generalprobe_qualification", _TOOL)
q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q)


class TestQualification(unittest.TestCase):
    def test_mapping_covers_all_declared_steps(self):
        declared, mapped = q.cross_check_step_count()
        self.assertEqual(declared, mapped, "mapping must cover exactly the declared acceptance steps")
        self.assertEqual(declared, 12)

    def test_spec_layer_verified(self):
        self.assertEqual(q.rollup()["spec_layer"], "VERIFIED_REPO")

    def test_no_step_is_assistant_auto_executable(self):
        # Honest core: the operational gap is not autonomously closable by the assistant.
        self.assertEqual(q.rollup()["assistant_auto_executable"], 0)

    def test_every_step_has_axes_and_status(self):
        data = q.load()
        for s in data["steps"]:
            self.assertIn(s["authorization"], ("granted", "owner_decision_required"))
            self.assertIn(s["capability"],
                          ("in_session", "needs_unproxied_vantage", "needs_host",
                           "needs_production_credential", "needs_cross_client_tool"))
            self.assertIn(s["gate"], ("none", "human_production"))
            self.assertTrue(s["status"].startswith("BLOCKED") or s["status"] == "VERIFIED_REPO")

    def test_cli_runs(self):
        self.assertEqual(q.main(["x", "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
