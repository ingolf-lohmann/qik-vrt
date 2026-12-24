# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Resource boundedness next to liveness (docs/QIKVRT_STORM_NOOP_CREDENTIAL_HOLD_20261223.md).

observe(s) = s  =>  no checkpoint commit, no ref move, no follow-up run from a run that did nothing.
Missing model access  =>  no widening, one preflight-only probe per fixed interval, and the
ordinary chain resumes on its own once access exists."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tests import test_qikvrt_autonomy_cycle as base  # noqa: E402
from tests.test_qikvrt_watchdog_checkpoint_ref import FakeGitHub, checkpoint  # noqa: E402
from tools import qikvrt_autonomy_cycle as cyc  # noqa: E402
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402

WORKFLOWS = ROOT / ".github/workflows"
REPO, ISSUE = "ingolf-lohmann/qik-vrt", 765


def _load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _on(document):
    return document.get(True, document.get("on")) or {}


class JobAuthority(base.Authority):
    """Adds the jobs of a run attempt, as GitHub reports them, to the simulated Authority."""

    def __init__(self):
        super().__init__()
        self.jobs, self.jobs_unreadable = {}, False

    def call(self, method, path, body=None):
        match = re.fullmatch(r"actions/runs/(\d+)/attempts/(\d+)/jobs", path)
        if method == "GET" and match:
            if self.jobs_unreadable:
                raise store.ApiError(None, "transport")
            return {"jobs": self.jobs.get((int(match[1]), int(match[2])), [])}
        return super().call(method, path, body)


def _job(failed_step):
    steps = [{"name": "Check out trusted main", "conclusion": "success"},
             {"name": cyc.CREDENTIAL_STEP, "conclusion": "failure" if failed_step == cyc.CREDENTIAL_STEP else "success"}]
    if failed_step != cyc.CREDENTIAL_STEP:
        steps.append({"name": failed_step, "conclusion": "failure"})
    return {"name": "obligation-think", "conclusion": "failure", "steps": steps}


class CredentialHoldTests(base.AutonomyCycleTests):
    """Runs the cycle against the same simulated Authority as test_qikvrt_autonomy_cycle."""

    def setUp(self):
        super().setUp()
        self.api = JobAuthority()

    def failed_run(self, key, attempt, run_id, failed_step):
        self.run_record(run_id=run_id, conclusion="failure", title=cyc.run_title(key, attempt))
        self.api.runs[run_id, 1]["id"] = run_id
        self.api.jobs[run_id, 1] = [_job(failed_step)]

    # The generic AutonomyCycleTests cases run unchanged against JobAuthority as well.

    def test_missing_model_access_holds_at_a_fixed_probe_interval(self):
        ident = self.obligation()
        self.cycle()
        key, start = self.api.dispatches[0]["client_payload"]["key"], self.api.clock
        self.failed_run(key, 1, 77, cyc.CREDENTIAL_STEP)
        held = self.cycle()
        self.assertEqual(held["holds"][str(ident)], cyc.CREDENTIAL_HOLD)
        self.assertEqual(held["dispatched"], [])
        self.assertEqual(held["wake_at"], base.iso(start + cyc.CREDENTIAL_PROBE_AFTER))
        # The general failure path would retry after five minutes; missing access does not.
        self.assertEqual(self.cycle(at=start + cyc.FAILURE_RETRY_AFTER)["dispatched"], [])
        probe = self.cycle(at=start + cyc.CREDENTIAL_PROBE_AFTER)["dispatched"]
        self.assertEqual([p["attempt"] for p in probe], [2])
        # A second refused probe waits the same interval again: no widening into days.
        second = self.durable()["dispatched"][str(ident)]
        self.api.clock = start + cyc.CREDENTIAL_PROBE_AFTER     # the probe runs after its dispatch
        self.failed_run(key, 2, 78, cyc.CREDENTIAL_STEP)
        again = self.cycle()
        self.assertEqual(again["holds"][str(ident)], cyc.CREDENTIAL_HOLD)
        self.assertEqual(again["wake_at"], base.iso(cyc.rb._time(second["intended_at"], "t") + cyc.CREDENTIAL_PROBE_AFTER))
        self.assertEqual(len(self.api.dispatches), 2)

    def test_access_restored_resumes_the_ordinary_chain_without_a_principal(self):
        ident = self.obligation()
        self.cycle()
        key, start = self.api.dispatches[0]["client_payload"]["key"], self.api.clock
        self.failed_run(key, 1, 77, cyc.CREDENTIAL_STEP)
        self.cycle(at=start + cyc.CREDENTIAL_PROBE_AFTER)
        self.api.clock = start + cyc.CREDENTIAL_PROBE_AFTER
        self.native(self.api.dispatches[1], run_id=79)          # access now exists: the probe succeeds
        done = self.cycle()
        self.assertEqual([v["id"] for v in done["verified"]], [ident])
        self.assertIsNone(done["wake_at"])

    def test_other_failures_keep_the_widening_path(self):
        ident = self.obligation()
        self.cycle()
        key, start = self.api.dispatches[0]["client_payload"]["key"], self.api.clock
        self.failed_run(key, 1, 77, "Native cognitive call with a read-only token")
        held = self.cycle()
        self.assertEqual(held["holds"][str(ident)], "RUN_ENDED_WITHOUT_RECEIPT")
        self.assertEqual(held["wake_at"], base.iso(start + cyc.FAILURE_RETRY_AFTER))

    def test_unreadable_jobs_never_claim_missing_access(self):
        ident = self.obligation()
        self.cycle()
        key = self.api.dispatches[0]["client_payload"]["key"]
        self.failed_run(key, 1, 77, cyc.CREDENTIAL_STEP)
        self.api.jobs_unreadable = True
        self.assertEqual(self.cycle()["holds"][str(ident)], "RUN_ENDED_WITHOUT_RECEIPT")


class NoOpCheckpointTests(unittest.TestCase):
    def test_unchanged_checkpoint_writes_no_object_and_moves_no_ref(self):
        api = FakeGitHub()
        first = store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected=None, checkpoint=checkpoint())
        before = list(api.calls)
        same = store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected=first["commit"],
                                      checkpoint=checkpoint())
        writes = [c for c in api.calls[len(before):] if c[0] in ("POST", "PATCH", "updateRefs")]
        self.assertEqual(writes, [])
        self.assertEqual(same["state"], "CHECKPOINT_UNCHANGED")
        self.assertEqual(same["commit"], first["commit"])
        self.assertEqual(api.refs[store.ref_name(ISSUE)], first["commit"])

    def test_changed_checkpoint_is_still_written(self):
        api = FakeGitHub()
        first = store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected=None, checkpoint=checkpoint())
        changed = store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected=first["commit"],
                                         checkpoint=checkpoint(pending={"1": "a" * 64}))
        self.assertEqual(changed["state"], "CHECKPOINT_PERSISTED")
        self.assertNotEqual(changed["commit"], first["commit"])

    def test_unchanged_checkpoint_still_honours_the_cas_binding(self):
        api = FakeGitHub()
        store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected=None, checkpoint=checkpoint())
        with self.assertRaises(store.RefStoreHold):
            store.write_checkpoint(api, repository=REPO, issue=ISSUE, expected="f" * 40, checkpoint=checkpoint())


class TriggerGraphTests(unittest.TestCase):
    def test_pinned_read_only_watchdog_is_left_byte_identical(self):
        # Its bytes gate the automated re-run admission (tools/ai_handoff.py
        # historical_readonly_watchdog_retry). This change must not move them; idle completions
        # of upstream runs are neutralised at their consumers (#835) instead.
        import hashlib
        data = (WORKFLOWS / "qikvrt_reflexive_repository_watchdog.yml").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "e67dc7685ed7649e01d1db70452c349e2c209c4ac42b1778799cd7ba6583d10d")

    def test_model_credential_preflight_precedes_admission_and_the_model_call(self):
        steps = _load("claude.yml")["jobs"]["obligation-think"]["steps"]
        names = [s.get("name") for s in steps]
        preflight = names.index(cyc.CREDENTIAL_STEP)
        self.assertLess(preflight, names.index("Re-derive and admit the obligation from the Authority"))
        self.assertLess(preflight, names.index("Native cognitive call with a read-only token"))
        step = steps[preflight]
        self.assertEqual(step["env"], {"MODEL_CREDENTIAL_PRESENT":
                                       "${{ secrets.ANTHROPIC_API_KEY != '' || secrets.CLAUDE_CODE_OAUTH_TOKEN != '' }}"})
        self.assertNotIn("secrets.", step["run"])
        self.assertIn(cyc.CREDENTIAL_HOLD, step["run"])

    def test_no_workflow_run_cycle_among_workflows(self):
        edges: dict[str, set[str]] = {}
        for path in WORKFLOWS.glob("*.yml"):
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            trigger = _on(document) if isinstance(document, dict) else {}
            if isinstance(trigger, dict) and isinstance(trigger.get("workflow_run"), dict):
                for upstream in trigger["workflow_run"].get("workflows") or []:
                    edges.setdefault(upstream, set()).add(document.get("name", path.name))
        state: dict[str, int] = {}

        def visit(node, trail):
            state[node] = 1
            for nxt in sorted(edges.get(node, ())):
                if state.get(nxt) == 1:
                    self.fail("workflow_run cycle: " + " -> ".join(trail + [node, nxt]))
                if nxt not in state:
                    visit(nxt, trail + [node])
            state[node] = 2

        for node in sorted(edges):
            if node not in state:
                visit(node, [])


if __name__ == "__main__":
    unittest.main()
