#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""The falsification completion predicate: a DONE probe is not a recovery proof."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("qikvrt_falsification_verify", ROOT / "tools" / "qikvrt_falsification_verify.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

HEAD = "a" * 40
DONE = {"state": "DONE", "cause": "FALSIFICATION_PROBE_OBSERVED",
        "findings": {"bound_main_head": HEAD}, "observed_at": "t2"}


def _full_recovery_history():
    return [
        {"epoch": 1, "phase": "CLAIMED", "unit_items": ["F0"], "recovered_from_epoch": None, "receipts": {}},
        # owner at epoch 1 crashes before release -> no DONE at epoch 1
        {"epoch": 2, "phase": "CLAIMED", "unit_items": ["F0"], "recovered_from_epoch": 1, "receipts": {}},
        {"epoch": 2, "phase": "IDLE", "unit_items": [], "recovered_from_epoch": 1, "receipts": {"F0": DONE}},
    ]


class CompletionPredicate(unittest.TestCase):
    def test_full_chain_is_recovery_proven(self):
        out = V.evaluate("F0", HEAD, _full_recovery_history(),
                         stale_rejections=[{"epoch": 1, "error": "Hold: STALE_FENCING_EPOCH"}],
                         reactivation={"source": "schedule", "actor": "github"})
        self.assertEqual(out["verdict"], "RECOVERY_PROVEN")
        self.assertTrue(out["recovery_proven"])
        self.assertEqual(out["stage"], "B")

    def test_done_without_interruption_is_not_recovery(self):
        # The central anti-conflation case: F0 completes in the first regular cycle.
        history = [
            {"epoch": 1, "phase": "CLAIMED", "unit_items": ["F0"], "recovered_from_epoch": None, "receipts": {}},
            {"epoch": 1, "phase": "IDLE", "unit_items": [], "recovered_from_epoch": None, "receipts": {"F0": DONE}},
        ]
        out = V.evaluate("F0", HEAD, history)
        self.assertEqual(out["verdict"], "COMPLETION_WITHOUT_RECOVERY")
        self.assertFalse(out["recovery_proven"])
        self.assertFalse(out["criteria"]["F03_interrupted"])

    def test_succession_without_stale_rejection_is_not_proven(self):
        out = V.evaluate("F0", HEAD, _full_recovery_history(), stale_rejections=[])
        self.assertFalse(out["recovery_proven"])
        self.assertFalse(out["criteria"]["F07_stale_writer_rejected"])

    def test_continuation_must_bind_the_original_head(self):
        drifted = {"state": "DONE", "cause": "x", "findings": {"bound_main_head": "b" * 40}, "observed_at": "t2"}
        history = _full_recovery_history()
        history[-1] = {**history[-1], "receipts": {"F0": drifted}}
        out = V.evaluate("F0", HEAD, history,
                         stale_rejections=[{"epoch": 1, "error": "STALE_FENCING_EPOCH"}])
        self.assertFalse(out["criteria"]["F08_continuation_same_subject"])
        self.assertFalse(out["recovery_proven"])

    def test_claude_reactivation_is_stage_a_not_cognition_independent(self):
        out = V.evaluate("F0", HEAD, _full_recovery_history(),
                         stale_rejections=[{"epoch": 1, "error": "STALE_FENCING_EPOCH"}],
                         reactivation={"source": "workflow_dispatch", "actor": "claude"})
        self.assertTrue(out["recovery_proven"])
        self.assertFalse(out["criteria"]["F11_cognition_independent"])
        self.assertEqual(out["stage"], "A")

    def test_pending_when_nothing_done_yet(self):
        history = [{"epoch": 1, "phase": "CLAIMED", "unit_items": ["F0"], "recovered_from_epoch": None, "receipts": {}}]
        out = V.evaluate("F0", HEAD, history)
        self.assertEqual(out["verdict"], "PENDING")
        self.assertFalse(out["recovery_proven"])


if __name__ == "__main__":
    unittest.main()
