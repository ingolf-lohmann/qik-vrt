# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "qikvrt_delivery_liveness", ROOT / "tools/qikvrt_delivery_liveness.py"
)
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)
Obs = M.Observation


class DeliveryLivenessTests(unittest.TestCase):
    def test_accepted_latest_is_accepted(self):
        obs = [Obs("t1", False, "HTTP 404"), Obs("t2", True, "HTTP 200")]
        self.assertEqual(M.evaluate(obs)["state"], M.ACCEPTED)

    def test_green_local_never_counts_as_acceptance(self):
        # The exact blind spot: every observation has local_green=True, yet the
        # external acceptance signal never changes -> must be a violation.
        obs = [Obs(f"t{i}", False, "HTTP 404", local_green=True) for i in range(4)]
        result = M.evaluate(obs, min_stall=3)
        self.assertEqual(result["state"], M.LIVENESS_VIOLATION)
        self.assertEqual(result["stalled"], 4)
        self.assertEqual(result["local_green_while_stalled"], 4)

    def test_unchanged_signal_below_threshold_is_progressing(self):
        obs = [Obs("t1", False, "HTTP 404"), Obs("t2", False, "HTTP 404")]
        self.assertEqual(M.evaluate(obs, min_stall=3)["state"], M.PROGRESSING)

    def test_changing_signal_is_progress_not_violation(self):
        obs = [
            Obs("t1", False, "queue pos 4"),
            Obs("t2", False, "queue pos 3"),
            Obs("t3", False, "queue pos 2"),
        ]
        self.assertEqual(M.evaluate(obs, min_stall=3)["state"], M.PROGRESSING)

    def test_violation_even_without_local_green(self):
        obs = [Obs(f"t{i}", False, "HTTP 404") for i in range(3)]
        self.assertEqual(M.evaluate(obs, min_stall=3)["state"], M.LIVENESS_VIOLATION)

    def test_recovery_after_signal_change_resets_run(self):
        obs = [
            Obs("t1", False, "HTTP 404"),
            Obs("t2", False, "HTTP 404"),
            Obs("t3", False, "HTTP 500"),  # signal changed -> run resets to 1
        ]
        self.assertEqual(M.evaluate(obs, min_stall=3)["state"], M.PROGRESSING)

    def test_empty_history_is_progressing(self):
        self.assertEqual(M.evaluate([])["state"], M.PROGRESSING)

    def test_min_stall_must_be_at_least_two(self):
        with self.assertRaises(ValueError):
            M.evaluate([Obs("t1", False, "x")], min_stall=1)


if __name__ == "__main__":
    unittest.main()
