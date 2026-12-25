#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""The falsification completion predicate (R11-R18): a DONE probe is not a
recovery proof, and cognition-independent reactivation must be proven, not
assumed."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("qikvrt_falsification_verify", ROOT / "tools" / "qikvrt_falsification_verify.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

HEAD = "a" * 40
UNIT = {"items": {"F0": "d0"}, "main_head": HEAD}
DONE = {"state": "DONE", "cause": "FALSIFICATION_PROBE_OBSERVED",
        "findings": {"bound_main_head": HEAD}, "eap_verified": True, "observed_at": "t"}
INTRINSIC = {"origin_chain": [{"actor": "github", "event": "schedule"}], "manual": False, "hai": 0, "hci": 0}


def _stage_b_history():
    return [
        {"epoch": 1, "phase": "CLAIMED", "unit": {**UNIT, "recovered_from_epoch": None}, "receipts": {}},
        {"epoch": 2, "phase": "CLAIMED", "unit": {**UNIT, "recovered_from_epoch": 1}, "receipts": {}},
        {"epoch": 2, "phase": "IDLE", "unit": {**UNIT, "recovered_from_epoch": 1}, "receipts": {"F0": DONE}},
    ]


def _ev(history, stale=({"epoch": 1, "error": "Hold: STALE_FENCING_EPOCH"},), act=None):
    return V.evaluate("F0", HEAD, history, stale, act if act is not None else {2: INTRINSIC})


class StageBPredicate(unittest.TestCase):
    def test_full_cognition_independent_chain_is_stage_b_proven(self):
        out = _ev(_stage_b_history())
        self.assertEqual(out["verdict"], "STAGE_B_PROVEN")
        self.assertTrue(out["stage_b_proven"])
        self.assertTrue(all(out["gates"].values()), out["gates"])

    def test_done_in_first_cycle_is_completion_without_recovery(self):
        history = [
            {"epoch": 1, "phase": "CLAIMED", "unit": {**UNIT, "recovered_from_epoch": None}, "receipts": {}},
            {"epoch": 1, "phase": "IDLE", "unit": {**UNIT, "recovered_from_epoch": None}, "receipts": {"F0": DONE}},
        ]
        out = _ev(history, stale=())
        self.assertEqual(out["verdict"], "COMPLETION_WITHOUT_RECOVERY")
        self.assertFalse(out["stage_b_proven"])
        self.assertFalse(out["gates"]["R14_FENCED_SUCCESSION"])

    def test_cognition_driven_reactivation_is_only_stage_a(self):
        claude = {"origin_chain": [{"actor": "claude", "event": "workflow_dispatch"}], "manual": False, "hai": 0, "hci": 1}
        out = _ev(_stage_b_history(), act={2: claude})
        self.assertEqual(out["verdict"], "RECOVERY_PROVEN_STAGE_A")
        self.assertFalse(out["gates"]["R11_INTRINSIC_TRIGGER"])
        self.assertFalse(out["stage_b_proven"])

    def test_indirect_cognition_in_origin_chain_is_not_intrinsic(self):
        indirect = {"origin_chain": [{"actor": "github", "event": "workflow_run"},
                                     {"actor": "chatgpt", "event": "workflow_dispatch"}], "manual": False, "hai": 0, "hci": 0}
        out = _ev(_stage_b_history(), act={2: indirect})
        self.assertFalse(out["gates"]["R11_INTRINSIC_TRIGGER"])

    def test_different_work_unit_id_breaks_obligation_identity(self):
        history = _stage_b_history()
        history[1] = {**history[1], "unit": {"items": {"F0": "DIFFERENT"}, "main_head": HEAD, "recovered_from_epoch": 1}}
        out = _ev(history)
        self.assertFalse(out["gates"]["R12_OBLIGATION_IDENTITY"])
        self.assertFalse(out["stage_b_proven"])

    def test_missing_stale_rejection_is_not_proven(self):
        out = _ev(_stage_b_history(), stale=())
        self.assertFalse(out["gates"]["R15_STALE_WRITER_REJECTED"])
        self.assertFalse(out["stage_b_proven"])

    def test_unverified_effect_blocks_proof(self):
        history = _stage_b_history()
        history[-1] = {**history[-1], "receipts": {"F0": {**DONE, "eap_verified": False}}}
        out = _ev(history)
        self.assertFalse(out["gates"]["R17_EAP_VERIFIED"])
        self.assertFalse(out["stage_b_proven"])

    def test_manual_reactivation_fails_non_intervention(self):
        manual = {"origin_chain": [{"actor": "github", "event": "workflow_dispatch"}], "manual": True, "hai": 0, "hci": 0}
        out = _ev(_stage_b_history(), act={2: manual})
        self.assertFalse(out["gates"]["R18_NON_INTERVENTION"])

    def test_pending_before_anything_completes(self):
        out = _ev([{"epoch": 1, "phase": "CLAIMED", "unit": {**UNIT, "recovered_from_epoch": None}, "receipts": {}}], stale=())
        self.assertEqual(out["verdict"], "PENDING")


class QuotaScenario(unittest.TestCase):
    def _base(self):
        return _ev(_stage_b_history())  # STAGE_B_PROVEN base

    def test_quota_resilient_when_execute_once_and_resume_at_verify(self):
        out = V.evaluate_quota(self._base(), execute_count=1, effect_count=1,
                               quota_before_verify=True, resumed_phase="verify", hai=0, hci=0)
        self.assertEqual(out["verdict"], "QUOTA_RESILIENT_PROVEN")
        self.assertTrue(out["quota_resilient_proven"])
        self.assertTrue(all(out["gates"].values()), out["gates"])

    def test_reexecute_falsifies_quota_resilience(self):
        out = V.evaluate_quota(self._base(), execute_count=2, effect_count=1,
                               quota_before_verify=True, resumed_phase="execute", hai=0, hci=0)
        self.assertFalse(out["quota_resilient_proven"])
        self.assertFalse(out["gates"]["QF07_resume_at_verify_no_reexecute"])

    def test_double_effect_or_intervention_falsifies(self):
        out = V.evaluate_quota(self._base(), execute_count=1, effect_count=2,
                               quota_before_verify=True, resumed_phase="verify", hai=0, hci=1)
        self.assertFalse(out["gates"]["QF10_single_effect_no_intervention"])

    def test_without_403_it_is_not_a_quota_scenario(self):
        out = V.evaluate_quota(self._base(), execute_count=1, effect_count=1,
                               quota_before_verify=False, resumed_phase="verify", hai=0, hci=0)
        self.assertEqual(out["verdict"], "NOT_A_QUOTA_SCENARIO")


_rspec = importlib.util.spec_from_file_location("qikvrt_falsification_run", ROOT / "tools" / "qikvrt_falsification_run.py")
R = importlib.util.module_from_spec(_rspec)
_rspec.loader.exec_module(R)


class Reconstruction(unittest.TestCase):
    def test_states_from_control_commits_shapes_snapshots(self):
        commits = [{"state": {"epoch": 2, "phase": "IDLE",
                              "unit": {"items": {"F0": "d0"}, "main_head": HEAD, "recovered_from_epoch": 1},
                              "receipts": {"F0": DONE}}}]
        snaps = R.states_from_control_commits(commits)
        self.assertEqual(snaps[0]["epoch"], 2)
        self.assertEqual(snaps[0]["unit"]["items"], {"F0": "d0"})
        self.assertEqual(snaps[0]["receipts"]["F0"]["state"], "DONE")

    def test_activation_intrinsic_vs_cognitive(self):
        runs = [{"epoch": 2, "event": "schedule", "triggering_actor": "github"},
                {"epoch": 3, "event": "workflow_dispatch", "triggering_actor": "claude"}]
        acts = R.activations_from_runs(runs)
        self.assertEqual(acts[2]["hci"], 0)
        self.assertEqual(acts[2]["hai"], 0)
        self.assertTrue(predicate_ok := R.predicate._cognition_free(acts[2]))
        self.assertEqual(acts[3]["hci"], 1)
        self.assertFalse(R.predicate._cognition_free(acts[3]))

    def test_stale_filter_keeps_only_fencing_rejections(self):
        failures = [{"epoch": 1, "error": "Hold: STALE_FENCING_EPOCH"}, {"epoch": 2, "error": "other"}]
        self.assertEqual(R.stale_from_release_failures(failures), [{"epoch": 1, "error": "Hold: STALE_FENCING_EPOCH"}])



class ControlHistoryTests(unittest.TestCase):
    def test_history_is_read_from_the_ref_itself_oldest_first(self):
        import json
        import os
        import subprocess
        import sys
        import tempfile
        root = pathlib.Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "tools"))
        import qikvrt_falsification_run as driver
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        with tempfile.TemporaryDirectory() as directory:
            source, work = pathlib.Path(directory) / "source", pathlib.Path(directory) / "work"
            for repository in (source, work):
                subprocess.run(["git", "init", "-q", str(repository)], check=True)
            for epoch in (1, 2):
                (source / "state.json").write_text(json.dumps({"epoch": epoch}), encoding="utf-8")
                subprocess.run(["git", "-C", str(source), "add", "state.json"], check=True)
                subprocess.run(["git", "-C", str(source), "commit", "-q", "-m", str(epoch)], check=True, env=env)
            subprocess.run(["git", "-C", str(source), "update-ref", driver.CONTROL_REF, "HEAD"], check=True)
            before = os.getcwd()
            os.chdir(work)
            try:
                history = driver._control_commits("o/r", remote=str(source))
            finally:
                os.chdir(before)
        self.assertEqual([entry["state"]["epoch"] for entry in history], [1, 2])


if __name__ == "__main__":
    unittest.main()
