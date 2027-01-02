# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Admission and fenced publication of requested branch updates."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_fenced_branch_request as F  # noqa: E402

REPO, BRANCH, MAIN = "ingolf-lohmann/qik-vrt", "pathb/x", "m" * 0 + "1" * 40
OLD, NEW, OTHER = "a" * 40, "b" * 40, "c" * 40
REQ_REF = "refs/qikvrt/requests/pathb/x/1"


class FakeAPI:
    def __init__(self):
        self.repository = REPO
        self.refs = {"refs/heads/main": MAIN, "refs/heads/" + BRANCH: OLD, REQ_REF: NEW}
        self.pulls = [{"number": 842, "head": {"ref": BRANCH, "sha": OLD, "repo": {"full_name": REPO}}}]
        self.compare = {"status": "ahead", "ahead_by": 1, "behind_by": 0}

    def ref(self, name):
        return {"ref": name, "object": {"sha": self.refs[name]}} if name in self.refs else None

    def call(self, method, path, payload=None):
        assert method == "GET", "admission must be read-only"
        if path.startswith("pulls?"):
            return self.pulls
        if path.startswith("compare/"):
            return self.compare
        raise AssertionError(path)


class FakeFence:
    def __init__(self, api, refuse=None):
        self.api, self.refuse, self.calls = api, refuse, []

    def acquire(self, api, plan, run_id):
        self.calls.append("acquire")
        if self.refuse == "acquire":
            raise RuntimeError("ACTIVE_EXCLUSIVE_WRITER_LEASE")
        return {"writer_claim": {"state": "CLAIMED"}, "control_sha": "d" * 40, "fencing_epoch": 77}

    def publish(self, api, plan, candidate, *, effect_ref):
        self.calls.append("publish")
        if self.refuse == "publish":
            raise RuntimeError("STALE_FENCING_TOKEN")
        assert effect_ref.startswith("refs/qikvrt/pr-continuation/effects/")
        self.api.refs["refs/heads/" + plan["selected"]["head_ref"]] = candidate
        return {"fencing_epoch": 77}


def request(**changes):
    value = {"target_branch": BRANCH, "expected_head": OLD, "candidate_head": NEW, "request_ref": REQ_REF}
    value.update(changes)
    return value


class FencedBranchRequestTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()
        self.fence = FakeFence(self.api)

    def blocked(self, reason, req=None):
        before = dict(self.api.refs)
        with self.assertRaisesRegex(F.RequestBlocked, reason):
            F.run(self.api, req or request(), 9001, fence=self.fence)
        self.assertEqual(self.api.refs, before)
        self.assertNotIn("publish", self.fence.calls if reason != "FENCED_PUBLICATION_REFUSED" else [])

    def test_admitted_request_is_published_through_the_fence(self):
        result = F.run(self.api, request(), 9001, fence=self.fence)
        self.assertEqual(self.fence.calls, ["acquire", "publish"])
        self.assertEqual((result["state"], result["head"], result["pull_request"]), ("FENCED_BRANCH_PUBLISHED", NEW, 842))

    def test_main_and_malformed_targets_are_refused(self):
        for branch in ("main", "../x", "a//b", "", "-x"):
            with self.subTest(branch):
                self.blocked("TARGET_BRANCH_INVALID", request(target_branch=branch))

    def test_stale_expected_head_is_refused(self):
        self.api.refs["refs/heads/" + BRANCH] = OTHER
        self.blocked("EXPECTED_HEAD_DRIFT")

    def test_candidate_must_match_the_request_ref(self):
        self.api.refs[REQ_REF] = OTHER
        self.blocked("REQUEST_REF_CANDIDATE_MISMATCH")

    def test_non_fast_forward_candidate_is_refused(self):
        for compare in ({"status": "diverged", "ahead_by": 1, "behind_by": 1},
                        {"status": "behind", "ahead_by": 0, "behind_by": 1},
                        {"status": "identical", "ahead_by": 0, "behind_by": 0}):
            self.api.compare = compare
            with self.subTest(compare["status"]):
                self.blocked("CANDIDATE_NOT_STRICT_FAST_FORWARD")

    def test_target_needs_exactly_one_open_same_repository_pr(self):
        for pulls in ([], [self.api.pulls[0], self.api.pulls[0]]):
            self.api.pulls = pulls
            with self.subTest(len(pulls)):
                self.blocked("TARGET_REQUIRES_EXACTLY_ONE_OPEN_PR")
        self.api.pulls = [{"number": 842, "head": {"ref": BRANCH, "sha": OLD, "repo": {"full_name": "fork/qik-vrt"}}}]
        self.blocked("TARGET_PR_IDENTITY_MISMATCH")

    def test_refused_lease_or_stale_fence_writes_nothing(self):
        for step, reason in (("acquire", "WRITER_ADMISSION_REFUSED"), ("publish", "FENCED_PUBLICATION_REFUSED")):
            self.fence = FakeFence(self.api, refuse=step)
            with self.subTest(step):
                self.blocked(reason)

    def test_refused_claim_names_the_cause_github_gave(self):
        """2026-12-24 20:01 MEZ: CLAIM_REJECTED alone did not say why."""
        refused = RuntimeError("CLAIM_REJECTED")
        refused.cause = "FORBIDDEN"
        self.fence.acquire = lambda api, plan, run_id: (_ for _ in ()).throw(refused)
        self.blocked(r"^WRITER_ADMISSION_REFUSED:CLAIM_REJECTED;cause=FORBIDDEN$")

    def test_noop_and_bad_shas_are_refused(self):
        self.blocked("NOOP_REQUEST", request(candidate_head=OLD))
        self.blocked("CANDIDATE_HEAD_INVALID", request(candidate_head="xyz"))
        self.blocked("REQUEST_REF_INVALID", request(request_ref="refs/heads/pathb/x"))

    def test_request_branch_channel_for_branch_only_proxies(self):
        ref = "refs/heads/qikvrt-request/pathb/x/1"
        self.api.refs[ref] = NEW
        self.assertEqual(F.run(self.api, request(request_ref=ref), 9002, fence=self.fence)["head"], NEW)

    def test_request_and_preserve_branches_are_never_targets(self):
        for branch in ("qikvrt-request/pathb/x/1", "preserve/x"):
            with self.subTest(branch):
                self.blocked("TARGET_BRANCH_INVALID", request(target_branch=branch))

    def test_hold_fails_the_workflow_run(self):
        text = (pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_fenced_branch_request.yml").read_text()
        step = text.split("- name: Admit and publish\n", 1)[1]
        self.assertLess(step.index("set -euo pipefail"), step.index("| tee"))

    def test_reuses_the_existing_fence_interface(self):
        import inspect
        fence = F._load("qikvrt_writer_fence")
        self.assertEqual(list(inspect.signature(fence.acquire).parameters), ["api", "plan", "run_id"])
        self.assertEqual(list(inspect.signature(fence.publish).parameters), ["api", "plan", "candidate", "effect_ref"])
        self.assertTrue(F.EFFECT_PREFIX.startswith("refs/qikvrt/pr-continuation/effects/"))

    def test_loads_every_helper_the_workflow_uses(self):
        # main() loads the REST helper; it defines dataclasses, which need the
        # module registered in sys.modules while it executes.
        rest = F._load("qikvrt_autonomous_self_heal")
        self.assertTrue(callable(rest.GitHubREST))
        self.assertTrue(callable(F._load("qikvrt_writer_fence").acquire))

    def test_workflow_runs_only_trusted_main_code_serially(self):
        text = (pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_fenced_branch_request.yml").read_text()
        for required in ("if: github.ref == 'refs/heads/main'", "cancel-in-progress: false",
                         "persist-credentials: false", "tools/qikvrt_fenced_branch_request.py",
                         "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"):
            self.assertIn(required, text)
        self.assertNotIn("${{ inputs.", text.split("run: |", 1)[1].split("env:", 1)[0])


if __name__ == "__main__":
    unittest.main()


class ResumeAPI(FakeAPI):
    """Adds the read-only endpoints the resumption consumer uses."""

    def __init__(self):
        super().__init__()
        self.request_refs = {"refs/heads/qikvrt-request/" + BRANCH + "/mirror-1": NEW}
        self.refs.update(self.request_refs)
        self.dates = {NEW: "2026-12-24T08:18:00Z"}
        self.comparisons = {}

    def call(self, method, path, payload=None):
        assert method == "GET", "resumption is read-only until the fence"
        if path == "git/matching-refs/heads/qikvrt-request/":
            return [{"ref": name, "object": {"sha": sha}} for name, sha in self.request_refs.items()]
        if path.startswith("git/commits/"):
            return {"committer": {"date": self.dates[path.rsplit("/", 1)[1]]}}
        if path.startswith("compare/") and path in self.comparisons:
            return self.comparisons[path]
        return super().call(method, path, payload)


class ResumeTests(unittest.TestCase):
    import datetime as _dt
    NOW = _dt.datetime(2026, 12, 24, 9, 0, tzinfo=_dt.timezone.utc)

    def setUp(self):
        self.api = ResumeAPI()
        self.fence = FakeFence(self.api)

    def test_pending_anchor_is_published_once_the_writer_works_again(self):
        result = F.resume(self.api, 9002, fence=self.fence, now=self.NOW)
        self.assertEqual(result["state"], "FENCED_BRANCH_PUBLISHED")
        self.assertEqual(result["head"], NEW)
        self.assertEqual(result["resumed_from"], "refs/heads/qikvrt-request/" + BRANCH + "/mirror-1")
        self.assertEqual(self.fence.calls, ["acquire", "publish"])

    def test_a_published_anchor_is_never_published_again(self):
        F.resume(self.api, 9002, fence=self.fence, now=self.NOW)
        again = F.resume(self.api, 9003, fence=self.fence, now=self.NOW)
        self.assertEqual(again["state"], "NO_PENDING_REQUEST")
        self.assertEqual(again["skipped"][0]["reason"], "ALREADY_PUBLISHED")
        self.assertEqual(self.fence.calls, ["acquire", "publish"])

    def test_expired_anchor_is_no_standing_permission(self):
        self.api.dates[NEW] = "2026-12-01T00:00:00Z"
        result = F.resume(self.api, 9002, fence=self.fence, now=self.NOW)
        self.assertEqual((result["state"], result["skipped"][0]["reason"]), ("NO_PENDING_REQUEST", "ANCHOR_EXPIRED"))
        self.assertEqual(self.fence.calls, [])

    def test_anchor_behind_a_moved_head_is_not_published(self):
        self.api.refs["refs/heads/" + BRANCH] = OTHER
        self.api.pulls[0]["head"]["sha"] = OTHER
        self.api.comparisons[f"compare/{OTHER}...{NEW}"] = {"status": "diverged", "ahead_by": 1, "behind_by": 1}
        result = F.resume(self.api, 9002, fence=self.fence, now=self.NOW)
        self.assertEqual(result["skipped"][0]["reason"], "NOT_A_FAST_FORWARD_OF_CURRENT_HEAD")
        self.assertEqual(self.fence.calls, [])

    def test_refused_anchor_does_not_block_newer_ones(self):
        self.api.pulls = []  # its PR was closed: admission refuses it
        result = F.resume(self.api, 9002, fence=self.fence, now=self.NOW)
        self.assertEqual(result["state"], "NO_PENDING_REQUEST")
        self.assertEqual(result["skipped"][0]["reason"], "TARGET_REQUIRES_EXACTLY_ONE_OPEN_PR")
        self.assertEqual(self.fence.calls, [])

    def test_lease_refusal_fails_closed_instead_of_skipping(self):
        fence = FakeFence(self.api, refuse="acquire")
        with self.assertRaisesRegex(F.RequestBlocked, "WRITER_ADMISSION_REFUSED"):
            F.resume(self.api, 9002, fence=fence, now=self.NOW)

    def test_workflow_resumes_on_every_push_to_main(self):
        text = (pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_fenced_branch_request.yml").read_text()
        self.assertIn("push:\n    branches: [main]", text)
        self.assertIn('qikvrt_fenced_branch_request.py "$GITHUB_REPOSITORY" --resume', text)
