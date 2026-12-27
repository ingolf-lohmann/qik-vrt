#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Pre-deploy load & NFR gate (wraps tools/qikvrt_load_nfr_probe.py)."""
import importlib.util
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "qikvrt_load_nfr_probe",
    os.path.join(_HERE, "..", "tools", "qikvrt_load_nfr_probe.py"))
probe = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = probe
_spec.loader.exec_module(probe)


class LoadNfrGateTests(unittest.TestCase):
    def test_throughput_meets_budget(self):
        r = probe.nfr_throughput(cycles=500)
        self.assertTrue(r["ok"], r)
        self.assertGreaterEqual(r["cycles_per_sec"], probe.BUDGETS["throughput_min_cycles_per_sec"])

    def test_scale_holds_and_in_budget(self):
        r = probe.nfr_scale(k=4000)
        self.assertTrue(r["holds"], r)
        self.assertTrue(r["ok"], r)

    def test_concurrency_all_lossless(self):
        r = probe.nfr_concurrency(workers=8, cycles_each=20)
        self.assertTrue(r["all_lossless"], r)

    def test_resilience_never_silently_loses(self):
        r = probe.nfr_resilience(trials=300)
        self.assertEqual(r["silent_loss"], 0, r)
        self.assertTrue(r["ok"], r)
        # both outcomes must actually occur over a broad corpus
        self.assertGreater(r["tolerated"], 0, r)
        self.assertGreater(r["detected_violation"], 0, r)

    def test_lossless_under_repeated_reconfiguration(self):
        r = probe.nfr_lossless(k=2000, cycles=10)
        self.assertTrue(r["ok"], r)

    def test_overall_gate_passes_quick_profile(self):
        r = probe.run(quick=True)
        self.assertEqual(r["overall"], "PASS", r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
