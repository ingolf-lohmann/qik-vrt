"""TEMDD: control-ref fencing, atomic acquisition, stale-writer and restart."""
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import qikvrt_writer_fence as fence

MAIN = "a" * 40
SOURCE = "b" * 40
CANDIDATE = "c" * 40
TREE = "d" * 40


class FakeAPI:
    repository = "ingolf-lohmann/qik-vrt"

    def __init__(self):
        self.refs = {"refs/heads/main": MAIN, "refs/heads/repair": SOURCE}
        self.commits = {i: {"tree": {"sha": TREE}, "message": "", "parents": []}
                        for i in (MAIN, SOURCE, CANDIDATE)}
        self.atomic_calls = []
        self.fail_atomic = False

    def ref(self, name):
        oid = self.refs.get(name)
        return {"ref": name, "object": {"sha": oid}} if oid else None

    def call(self, method, path, payload=None):
        if method == "GET" and path.startswith("actions/runs/"):
            return {"id": int(path.split("/")[-1]), "status": "in_progress"}
        if method == "GET" and path.startswith("git/commits/"):
            return self.commits[path.removeprefix("git/commits/")]
        if method == "POST" and path == "git/commits":
            parent = payload["parents"][0]
            assert parent in self.commits
            data = json.dumps(payload, sort_keys=True)
            oid = hashlib.sha1(data.encode()).hexdigest()
            self.commits[oid] = {
                "tree": {"sha": payload["tree"]},
                "message": payload["message"],
                "parents": [{"sha": parent}],
            }
            return {"sha": oid}
        raise AssertionError((method, path))

    def atomic_refs(self, changes, *, operation_id, journal=None):
        self.atomic_calls.append((changes, operation_id))
        if self.fail_atomic:
            raise fence.FenceBlocked("GRAPHQL_REJECTED")
        if any(self.refs.get(c["name"], fence.ZERO) != c["beforeOid"] for c in changes):
            raise fence.FenceBlocked("CAS_CONFLICT")
        for c in changes:
            self.refs[c["name"]] = c["afterOid"]


class IsolatedConsumerImportTEMDD(unittest.TestCase):
    def test_effecting_loader_uses_colocated_repository_helper(self):
        """A package import and a trusted copied script resolve their own helper."""
        from tools import qikvrt_autonomous_self_heal as controller
        helper = controller._writer_fence()
        self.assertEqual(fence.CONTROL_REF, helper.CONTROL_REF)
        self.assertEqual(fence.SCHEMA, helper.SCHEMA)

    def test_read_only_bootstrap_does_not_require_fencing_helper(self):
        """Copied historical/repair-consume controller must start without a writer grant."""
        source = pathlib.Path(__file__).resolve().parents[1] / "tools/qikvrt_autonomous_self_heal.py"
        with tempfile.TemporaryDirectory() as directory:
            isolated = pathlib.Path(directory) / "qikvrt_autonomous_self_heal.py"
            shutil.copyfile(source, isolated)
            completed = subprocess.run([sys.executable, "-B", str(isolated), "--help"],
                capture_output=True, text=True, timeout=15)
        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertIn("repair-consume", completed.stdout)


class FenceTEMDD(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()
        self.plan = {
            "base_sha": MAIN, "turn_number": 500,
            "selected": {"head_ref": "repair", "head_sha": SOURCE, "pull_request": 756},
        }
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.env = patch.dict(os.environ, {
            "RUNNER_TEMP": temporary.name,
            "GITHUB_REPOSITORY": self.api.repository,
            "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_ACTOR": "github-actions[bot]",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def claim(self):
        return fence.acquire(self.api, self.plan, 123)

    def test_atomic_claim_and_publish_control_and_target(self):
        c = self.claim()
        self.assertEqual(c["fencing_epoch"], 1)
        self.assertEqual(len(self.api.atomic_calls), 1)
        self.assertEqual(len(self.api.atomic_calls[0][0]), 6)
        plan = dict(self.plan, **c)
        effect = "refs/qikvrt/pr-continuation/effects/756/" + SOURCE + "-" + MAIN + "/successor"
        res = fence.publish(self.api, plan, CANDIDATE, effect_ref=effect)
        self.assertEqual(res["state"], "FENCED_BRANCH_PUBLISHED")
        self.assertEqual(self.api.refs["refs/heads/repair"], CANDIDATE)
        self.assertEqual(self.api.refs[effect], CANDIDATE)
        self.assertFalse(res["effect_ack_done"])
        self.assertEqual(len(self.api.atomic_calls[1][0]), 3)
        # main is never part of an atomic write: the main ruleset refuses every update of main
        # outside a pull request, also a no-op one (claims UNPROCESSABLE since 24.12.2026)
        for changes, *_ in self.api.atomic_calls:
            self.assertNotIn("refs/heads/main", [c["name"] for c in changes])
        self.assertEqual(res["authority_binding"], "MAIN_UNCHANGED")

    def test_main_advancing_during_publication_is_recorded_for_requalification(self):
        c = self.claim()
        plan = dict(self.plan, **c)
        effect = "refs/qikvrt/pr-continuation/effects/756/x/successor"
        original = self.api.atomic_refs
        def advance_main(changes, **kw):
            result = original(changes, **kw)
            self.api.refs["refs/heads/main"] = "e" * 40              # another promotion meanwhile
            return result
        self.api.atomic_refs = advance_main
        res = fence.publish(self.api, plan, CANDIDATE, effect_ref=effect)
        self.assertEqual(res["authority_binding"], "MAIN_ADVANCED_REQUALIFICATION_REQUIRED_BY_STRICT_CHECKS")
        self.assertEqual(self.api.refs["refs/heads/repair"], CANDIDATE)

    def test_atomic_claim_failure_no_partial_ref(self):
        self.api.fail_atomic = True
        with self.assertRaises(fence.FenceBlocked): self.claim()
        self.assertEqual(self.api.refs, {"refs/heads/main": MAIN, "refs/heads/repair": SOURCE})

    def test_no_parallel_claim_even_while_main_unchanged(self):
        self.claim()
        with self.assertRaisesRegex(fence.FenceBlocked, "ACTIVE_EXCLUSIVE"):
            self.claim()

    def test_control_cas_rejects_renewed_writer(self):
        c = self.claim()
        plan = dict(self.plan, **c)
        self.api.refs[fence.CONTROL_REF] = "f" * 40
        self.api.commits["f" * 40] = self.api.commits[c["control_sha"]]
        with self.assertRaises(fence.FenceBlocked):
            fence.publish(self.api, plan, CANDIDATE, effect_ref="refs/qikvrt/pr-continuation/effects/x")
        self.assertEqual(self.api.refs["refs/heads/repair"], SOURCE)

    def test_recovery_monotonic_epoch_after_expiry(self):
        old = self.claim()
        # The immutable original receipt remains unchanged; advance the clock.
        with patch.object(fence, "_now", return_value=dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)):
            new = dict(self.plan, turn_number=501)
            with patch.dict(os.environ, {"GITHUB_RUN_ID": "124"}):
                res = fence.acquire(self.api, new, 124)
        self.assertEqual(res["fencing_epoch"], 2)

    def test_publication_atomic_conflict_no_partial_effect(self):
        claim = self.claim()
        plan = dict(self.plan, **claim)
        self.api.fail_atomic = True
        with self.assertRaises(fence.FenceBlocked):
            fence.publish(self.api, plan, CANDIDATE, effect_ref="refs/qikvrt/pr-continuation/effects/x")
        self.assertEqual(self.api.refs["refs/heads/repair"], SOURCE)

    def test_head_drift_claim_refused(self):
        self.api.refs["refs/heads/main"] = "e" * 40
        with self.assertRaisesRegex(fence.FenceBlocked, "EXACT_HEAD_DRIFT"):
            self.claim()

    def test_mismatched_run_identity_refused(self):
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "999"}):
            with self.assertRaisesRegex(fence.FenceBlocked, "WRITER_IDENTITY_REQUIRED"):
                self.claim()

    def test_deleted_control_cannot_reset_an_existing_fencing_epoch(self):
        self.claim()
        del self.api.refs[fence.CONTROL_REF]
        with self.assertRaisesRegex(fence.FenceBlocked, "CAS_CONFLICT"):
            self.claim()
        self.assertNotIn(fence.CONTROL_REF, self.api.refs)

    def test_another_run_cannot_publish_using_a_copied_valid_claim(self):
        claim = self.claim()
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "999"}):
            with self.assertRaisesRegex(fence.FenceBlocked, "WRITER_IDENTITY_REQUIRED"):
                fence.publish(self.api, dict(self.plan, **claim), CANDIDATE,
                              effect_ref="refs/qikvrt/pr-continuation/effects/x")
        self.assertEqual(SOURCE, self.api.refs["refs/heads/repair"])

    def test_completed_original_run_allows_monotonic_recovery_before_expiry(self):
        first = self.claim()
        original = self.api.call
        def observed(method, path, payload=None):
            if method == "GET" and path == "actions/runs/123":
                return {"id": 123, "status": "completed"}
            return original(method, path, payload)
        with patch.object(self.api, "call", side_effect=observed), patch.dict(os.environ, {"GITHUB_RUN_ID": "124"}):
            second = fence.acquire(self.api, dict(self.plan, turn_number=501), 124)
        self.assertEqual(first["fencing_epoch"] + 1, second["fencing_epoch"])


if __name__ == "__main__":
    unittest.main()


class AnsweringAPI(FakeAPI):
    """updateRefs refused; the transport journal keeps GitHub's answer."""

    def __init__(self, response):
        super().__init__()
        self.response = response

    @staticmethod
    def record_once(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(json.dumps(value))

    def atomic_refs(self, changes, *, operation_id, journal=None):
        self.atomic_calls.append((changes, operation_id))
        if self.response is not None:
            self.record_once(journal / "response.json", self.response)
        raise RuntimeError("ATOMIC_REF_CAS_REJECTED_OR_AMBIGUOUS; readback only")


class RefusalCauseTEMDD(unittest.TestCase):
    """A refused claim names what GitHub answered, in the log and the readback."""
    setUp = FenceTEMDD.setUp
    claim = FenceTEMDD.claim

    def refuse(self, response):
        self.api = AnsweringAPI(response)
        before = dict(self.api.refs)
        from io import StringIO
        err = StringIO()
        with patch("sys.stderr", err), self.assertRaises(fence.FenceBlocked) as raised:
            self.claim()
        self.assertEqual("CLAIM_REJECTED", str(raised.exception))  # contract unchanged
        self.assertEqual(before, self.api.refs)
        readback = json.loads((raised.exception.journal / "readback.json").read_text())
        return raised.exception, readback, err.getvalue()

    def test_forbidden_answer_is_named(self):
        stdout = json.dumps({"errors": [{"type": "FORBIDDEN",
            "message": "Resource not accessible by integration"}]})
        exc, readback, log = self.refuse({"returncode": 1, "stdout": stdout, "stderr": "gh: forbidden",
                                          "transport_error": None})
        self.assertEqual("FORBIDDEN", exc.cause)
        self.assertEqual(["FORBIDDEN"], readback["refusal"]["error_types"])
        self.assertIn("CLAIM_REJECTED; GitHub answered FORBIDDEN: Resource not accessible", log)

    def test_empty_quota_is_told_apart_from_a_conflict(self):
        exc, readback, log = self.refuse({"returncode": 1, "stdout": "",
            "stderr": "gh: API rate limit exceeded for installation", "transport_error": None})
        self.assertEqual("RATE_LIMITED", exc.cause)
        self.assertIn("rate limit exceeded", readback["refusal"]["message"])

    def test_missing_answer_keeps_the_old_behaviour(self):
        exc, readback, log = self.refuse(None)
        self.assertIsNone(exc.cause)
        self.assertIsNone(readback["refusal"])
        self.assertEqual("", log)
