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
        if path.startswith("git/commits/"):
            sha = path.rsplit("/", 1)[1]
            return {"sha": sha, "tree": {"sha": getattr(self, "trees", {}).get(sha, "t-" + sha)}}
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
        if effect_ref in self.api.refs:      # the real fence creates it with beforeOid=0
            raise RuntimeError("ATOMIC_REF_CONFLICT")
        self.api.refs["refs/heads/" + plan["selected"]["head_ref"]] = candidate
        self.api.refs[effect_ref] = candidate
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

    def test_a_redelivered_obligation_takes_effect_at_most_once(self):
        # Owner 26.12.2026 01:55: fencing and CAS alone do not dedupe; a new lease and a new
        # head must not let the same obligation take effect again
        first = F.run(self.api, request(obligation_id="Q:prov:codex"), 9001, fence=self.fence)
        self.assertEqual(first["effect_ref"], F.obligation_effect_ref("Q:prov:codex"))
        self.api.pulls[0]["head"]["sha"] = NEW
        self.api.refs["refs/qikvrt/requests/pathb/x/2"] = OTHER
        again = request(obligation_id="Q:prov:codex", expected_head=NEW, candidate_head=OTHER,
                        request_ref="refs/qikvrt/requests/pathb/x/2")
        fence = FakeFence(self.api)
        with self.assertRaisesRegex(F.RequestBlocked, "OBLIGATION_PAYLOAD_CONFLICT"):
            F.run(self.api, again, 9002, fence=fence)                 # other payload, same identity
        self.assertEqual(fence.calls, [])                            # refused before any lease
        self.assertEqual(self.api.refs["refs/heads/" + BRANCH], NEW)

    def test_same_payload_redelivered_reconstructs_the_existing_effect(self):
        # process abort after the atomic commit, or EAP not yet published: acknowledge, never mutate again
        F.run(self.api, request(obligation_id="O-2"), 9010, fence=self.fence)
        self.api.pulls[0]["head"]["sha"] = NEW
        self.api.refs["refs/qikvrt/requests/pathb/x/3"] = OTHER
        self.api.trees = {OTHER: "t-" + NEW}                          # same content, new commit
        fence = FakeFence(self.api)
        with self.assertRaisesRegex(F.RequestBlocked, "OBLIGATION_ALREADY_APPLIED:effect=" + NEW):
            F.run(self.api, request(obligation_id="O-2", expected_head=NEW, candidate_head=OTHER,
                                    request_ref="refs/qikvrt/requests/pathb/x/3"), 9011, fence=fence)
        self.assertEqual(fence.calls, [])

    def test_the_effect_survives_writer_succession_and_never_means_done(self):
        result = F.run(self.api, request(obligation_id="O-3"), 9020, fence=self.fence)
        self.assertIs(result["effect_ack_done"], False)
        successor = FakeFence(self.api)                               # another writer, later epoch
        self.api.pulls[0]["head"]["sha"] = NEW
        self.api.refs["refs/qikvrt/requests/pathb/x/4"] = OTHER
        with self.assertRaisesRegex(F.RequestBlocked, "OBLIGATION_"):
            F.run(self.api, request(obligation_id="O-3", expected_head=NEW, candidate_head=OTHER,
                                    request_ref="refs/qikvrt/requests/pathb/x/4"), 9021, fence=successor)
        self.assertEqual(successor.calls, [])

    def test_partial_effects_have_distinct_identities(self):
        self.assertNotEqual(F.obligation_effect_ref("O-4:part-a"), F.obligation_effect_ref("O-4:part-b"))
        F.validate_inputs(request(obligation_id="O-4:part-a"))

    def test_a_concurrent_duplicate_fails_atomically_at_publication(self):
        key = F.obligation_effect_ref("O-1")
        plan_api = self.api
        real_admit = F.admit
        def admit_then_race(api, req):
            plan = real_admit(api, req)
            plan_api.refs[key] = OTHER                               # the twin published meanwhile
            return plan
        F.admit = admit_then_race
        try:
            with self.assertRaisesRegex(F.RequestBlocked, "FENCED_PUBLICATION_REFUSED"):
                F.run(self.api, request(obligation_id="O-1"), 9003, fence=self.fence)
        finally:
            F.admit = real_admit
        self.assertEqual(self.api.refs["refs/heads/" + BRANCH], OLD)

    def test_obligation_identity_is_validated_and_the_effect_ref_is_create_only(self):
        with self.assertRaisesRegex(F.RequestBlocked, "OBLIGATION_ID_INVALID"):
            F.validate_inputs(request(obligation_id="../x"))
        source = (pathlib.Path(F.__file__).with_name("qikvrt_writer_fence.py")).read_text(encoding="utf-8")
        self.assertIn('{"name": effect_ref, "beforeOid": ZERO, "afterOid": candidate}', source)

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
