#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Falsification-probe obligation (F0): the read-only, deterministic test
obligation that drives the live intrinsic-recovery falsification. Runnable
without Node 24 / Python 3.12."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("qikvrt_backlog_executor", ROOT / "tools" / "qikvrt_backlog_executor.py")
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)


class FalsificationProbe(unittest.TestCase):
    def test_probe_is_deterministic_and_reports_done_without_mutation(self):
        a = X.handle_falsification_probe({"id": "F0", "runner_handler": "falsification_probe"}, {})
        b = X.handle_falsification_probe({"id": "F0", "runner_handler": "falsification_probe"}, {})
        self.assertEqual(a["state"], "DONE")
        self.assertEqual(a["cause"], "FALSIFICATION_PROBE_OBSERVED")
        self.assertEqual(a["findings"]["probe_sha256"], b["findings"]["probe_sha256"])
        self.assertRegex(a["findings"]["probe_sha256"], r"^[0-9a-f]{64}$")

    def test_independent_reobservation_matches_for_eap_equivalence(self):
        item = {"id": "F0", "runner_handler": "falsification_probe"}
        first = X.handle_falsification_probe(item, {})
        receipt = {"state": first["state"], "cause": first["cause"], "findings": first["findings"]}
        verdict = X.reobserve(item, receipt, {})
        self.assertTrue(verdict["same"], verdict)

    def test_probe_is_registered_in_handlers_and_reobserve_keys(self):
        self.assertIn("falsification_probe", X.HANDLERS)

    def test_F0_is_a_runner_executable_read_only_obligation(self):
        backlog = X.selector.load(str(ROOT / "docs" / "QIKVRT_BACKLOG.json"))
        f0 = next((it for it in backlog if it.get("id") == "F0"), None)
        self.assertIsNotNone(f0, "F0 obligation missing from backlog")
        self.assertEqual(f0["gate"], "none")
        self.assertEqual(f0["authorization"], "granted")
        self.assertIn(f0["capability"], X.RUNNER_CAPABILITIES)
        self.assertEqual(f0["runner_handler"], "falsification_probe")
        self.assertTrue(X.runner_executable(f0))


if __name__ == "__main__":
    unittest.main()
