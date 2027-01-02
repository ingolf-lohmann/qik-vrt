# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "qikvrt_gate_observability", ROOT / "tools/qikvrt_gate_observability.py"
)
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)


class GateObservabilityTests(unittest.TestCase):
    def test_status_at_head_established_is_ok(self):
        self.assertEqual(M.classify(True, "success", False)["state"], M.OK)

    def test_the_1119_blind_spot_state_is_named(self):
        # Queue admits, required status at head is pending, nothing running -> deadlock.
        self.assertEqual(
            M.classify(True, "pending", False)["state"], M.GATE_OBSERVABILITY_DEADLOCK
        )
        self.assertEqual(
            M.classify(True, "", False)["state"], M.GATE_OBSERVABILITY_DEADLOCK
        )

    def test_active_run_at_head_is_progress_not_deadlock(self):
        self.assertEqual(M.classify(True, "pending", True)["state"], M.PROGRESSING)

    def test_queue_not_admitting_is_not_the_blind_spot(self):
        # Ordinary queue wait: no divergence between the two gates yet.
        self.assertEqual(M.classify(False, "pending", False)["state"], M.OK)

    def test_green_local_never_implies_acceptance(self):
        # The whole point: a non-success head status with admission is never OK.
        self.assertNotEqual(
            M.classify(True, "failure", False)["state"], M.OK
        )


if __name__ == "__main__":
    unittest.main()
