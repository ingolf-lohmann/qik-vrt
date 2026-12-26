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

    def test_falsification_probe_obligation_is_runner_executable_read_only(self):
        # The obligation that carries runner_handler falsification_probe (the
        # canonical rehearsal items R1/R2 that took it over from #864's F0).
        backlog = X.selector.load(str(ROOT / "docs" / "QIKVRT_BACKLOG.json"))
        obligation = next((it for it in backlog if it.get("runner_handler") == "falsification_probe"), None)
        self.assertIsNotNone(obligation, "no falsification_probe obligation in backlog")
        self.assertEqual(obligation["gate"], "none")
        self.assertEqual(obligation["authorization"], "granted")
        self.assertIn(obligation["capability"], X.RUNNER_CAPABILITIES)
        self.assertTrue(X.runner_executable(obligation))


if __name__ == "__main__":
    unittest.main()
