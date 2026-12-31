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


class RequestCI(unittest.TestCase):
    """Only the bound, tested direct successor may reach the existing writer."""
    import datetime as dt
    NOW = dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc)
    TARGET = "megast/candidate/8220665638-045aadb9448c"
    ANCHOR = "qikvrt-request/" + TARGET + "/predecessor-3fd97139"
    UPSTREAM = 876

    def setUp(self):
        self.api = FakeAPI()
        self.fence = FakeFence(self.api)
        self.api.refs.update({"refs/heads/" + self.TARGET: OLD, "refs/heads/" + self.ANCHOR: NEW})
        self.api.pulls[0]["head"]["ref"] = self.TARGET
        repo = {"id": 1273784147, "full_name": REPO}
        self.ci = dict(id=self.UPSTREAM, status="completed", conclusion="success", run_attempt=1,
                       name="QIKVRT CI", path=".github/workflows/qikvrt_ci.yml", event="push",
                       head_branch=self.ANCHOR, head_sha=NEW, actor={"id": 371222110},
                       triggering_actor={"id": 371222110}, repository=repo, head_repository=repo)
        self.job = dict(name="test", run_id=self.UPSTREAM, head_sha=NEW, conclusion="success",
                        steps=[dict(name=s, conclusion="success") for s in (
                            "Full compile, launcher, protocol, handler, security and TCP/IP tests",
                            "Enforce terminal tested-fixpoint disposition",
                            "Bind the committed subject actually accepted by the complete test gate")])
        self.jobs = dict(total_count=1, jobs=[self.job])
        path = f"actions/runs/{self.UPSTREAM}"
        self.data = {path: self.ci, path + "/jobs?per_page=100": self.jobs}
        for sha, root in ((MAIN, "2" * 40), (OLD, "3" * 40), (NEW, "4" * 40)):
            self.data["git/commits/" + sha] = dict(sha=sha, tree=dict(sha=root), parents=[dict(sha=OLD)],
                                                   committer=dict(date="2026-12-30T00:00:00Z"))
            self.data["git/trees/" + root] = dict(sha=root, truncated=False,
                                                 tree=[dict(path=".github", type="tree", sha="5" * 40)])
        original = self.api.call

        def read(method, path):
            self.assertEqual(method, "GET")
            return self.data[path] if path in self.data else original(method, path)

        self.api.call = read

    def publish(self):
        req = F.ci_request(self.api, self.UPSTREAM, MAIN, now=self.NOW)
        return F.run(self.api, req, 9002, fence=self.fence, trusted_main=MAIN)

    def refuses(self, cause):
        with self.assertRaisesRegex(F.RequestBlocked, cause):
            self.publish()
        self.assertEqual(self.fence.calls, [])

    def test_exact_direct_successor_once(self):
        result = self.publish()
        self.assertEqual(result["head"], NEW)
        self.assertEqual(result["target_branch"], self.TARGET)
        self.assertFalse(result["effect_ack_done"])
        with self.assertRaisesRegex(F.RequestBlocked, "EXPECTED_HEAD_DRIFT"):
            self.publish()
        self.assertEqual(self.fence.calls, ["acquire", "publish"])

    def test_upstream_guard(self):
        cases = dict(id=910, event="workflow_run", run_attempt=2, status="in_progress",
                     name="Unrelated", path=".github/workflows/other.yml",
                     actor={"id": 41898282}, triggering_actor={"id": 294949349})
        for key, value in list(cases.items()) + [("conclusion", c) for c in
                                                ("cancelled", "skipped", "failure", "action_required", None)]:
            with self.subTest(key=key, value=value):
                old = self.ci[key]
                self.ci[key] = value
                self.refuses("CI_SOURCE_REFUSED")
                self.ci[key] = old

    def test_fork_and_renamed_repo_refused(self):
        self.ci["head_repository"] = dict(id=9999, full_name=REPO)
        self.refuses("CI_REPOSITORY_MISMATCH")
        self.ci["head_repository"] = dict(id=1273784147, full_name="elsewhere/qik-vrt")
        self.refuses("CI_REPOSITORY_MISMATCH")

    def test_never_scans_another_anchor(self):
        for branch in ("main", "qikvrt-request/main/x", self.ANCHOR + "/other", self.ANCHOR + ".."):
            with self.subTest(branch=branch):
                self.ci["head_branch"] = branch
                self.refuses("CI_ANCHOR_INVALID|REQUEST_REF_INVALID")

    def test_noop_or_wrong_subject_is_not_a_test(self):
        for step in self.job["steps"]:
            step["conclusion"] = "skipped"
            self.refuses("CI_SUBJECT_UNVERIFIED")
            step["conclusion"] = "success"
        self.jobs["total_count"] = 2
        self.refuses("CI_TEST_JOB_MISSING")
        self.jobs["total_count"] = 1
        self.job["head_sha"] = OTHER
        self.refuses("CI_TEST_JOB_MISSING")

    def test_expired_future_and_merge_commits(self):
        obj = self.data["git/commits/" + NEW]
        for date in ("2026-12-01T00:00:00Z", "2027-01-01T00:00:00Z"):
            obj["committer"]["date"] = date
            self.refuses("CI_ANCHOR_OUT_OF_DATE")
        obj["parents"].append(dict(sha=MAIN))
        self.refuses("CI_PARENT_INVALID")

    def test_workflow_drift_at_either_boundary(self):
        for root in ("3" * 40, "4" * 40):
            obj = self.data["git/trees/" + root]
            obj["tree"][0]["sha"] = OTHER
            self.refuses("CI_GITHUB_TREE_DRIFT")
            obj["tree"][0]["sha"] = "5" * 40
        obj["truncated"] = True
        self.refuses("CI_GITHUB_TREE_UNVERIFIED")

    def test_stale_ref_main_or_target_and_closed_pr(self):
        for ref, reason in ((self.ANCHOR, "REQUEST_REF_CANDIDATE_MISMATCH"),
                            ("main", "TRUSTED_MAIN_DRIFT"), (self.TARGET, "EXPECTED_HEAD_DRIFT")):
            key = "refs/heads/" + ref
            old = self.api.refs[key]
            self.api.refs[key] = OTHER
            self.refuses(reason)
            self.api.refs[key] = old
        self.api.pulls.clear()
        self.refuses("TARGET_REQUIRES_EXACTLY_ONE_OPEN_PR")

    def test_busy_writer_is_not_retried(self):
        self.fence.refuse = "acquire"
        with self.assertRaisesRegex(F.RequestBlocked, "WRITER_ADMISSION_REFUSED"):
            self.publish()
        self.assertEqual(self.fence.calls, ["acquire"])

    def test_only_the_same_ci_definition_survives_a_writer_upgrade(self):
        self.data["git/trees/" + "2" * 40]["tree"][0]["sha"] = OTHER
        for root in ("5" * 40, OTHER):
            self.data["git/trees/" + root + "?recursive=1"] = dict(
                sha=root, truncated=False,
                tree=[dict(path="workflows/qikvrt_ci.yml", type="blob", mode="100644", sha="6" * 40)])
        self.assertEqual(F.ci_request(self.api, self.UPSTREAM, MAIN, self.NOW)["candidate_head"], NEW)
        self.data["git/trees/" + OTHER + "?recursive=1"]["tree"][0]["sha"] = "7" * 40
        self.refuses("CI_WORKFLOW_DRIFT")

    def backlog(self):
        bot = {"id": 41898282}
        source = dict(self.ci, id=9000, name="QIK-VRT backlog executor", event="workflow_dispatch",
                      path=".github/workflows/qikvrt_backlog_executor.yml", head_branch="main",
                      head_sha=MAIN, actor=bot, triggering_actor=bot)
        self.data["actions/runs/9000"] = source
        self.data["git/matching-refs/heads/qikvrt-request/megast/candidate/"] = [
            self.api.ref("refs/heads/" + self.ANCHOR)]
        runs = dict(total_count=1, workflow_runs=[self.ci])
        self.data["actions/runs?event=push&head_sha=" + NEW + "&per_page=100"] = runs
        return source, runs

    def catch_up(self):
        return F.catch_up(self.api, 9000, MAIN, 9002, fence=self.fence, now=self.NOW)

    def test_merge_dispatch_recovers_an_already_tested_request_once(self):
        self.backlog()
        result = self.catch_up()
        self.assertEqual(result["head"], NEW)
        self.assertEqual(result["request_ci_run"], self.UPSTREAM)
        self.assertEqual(self.catch_up()["state"], "NO_TESTED_MEGAST_REQUEST")
        self.assertEqual(self.fence.calls, ["acquire", "publish"])

    def test_merge_signal_never_substitutes_for_the_request_test(self):
        source, runs = self.backlog()
        self.ci["conclusion"] = "failure"
        self.assertEqual(self.catch_up()["skipped"][0]["reason"], "CI_SOURCE_REFUSED")
        self.ci["conclusion"] = "success"
        runs.update(total_count=2, workflow_runs=[self.ci, self.ci])
        self.assertEqual(self.catch_up()["skipped"][0]["reason"], "REQUEST_CI_NOT_UNIQUE")
        source["head_sha"] = OTHER
        with self.assertRaisesRegex(F.RequestBlocked, "BACKLOG_SOURCE_REFUSED"):
            self.catch_up()
        self.assertEqual(self.fence.calls, [])

    def test_catch_up_never_swallows_a_publish_failure(self):
        self.backlog()
        self.fence.refuse = "publish"
        with self.assertRaisesRegex(F.RequestBlocked, "FENCED_PUBLICATION_REFUSED"):
            self.catch_up()
        self.assertEqual(self.fence.calls, ["acquire", "publish"])

    def test_wakeup_uses_only_trusted_main_and_existing_permissions(self):
        import yaml
        path = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/qikvrt_fenced_branch_request.yml"
        data = yaml.safe_load(path.read_text())
        self.assertEqual((data.get(True) or data["on"])["workflow_run"],
                         dict(workflows=["QIKVRT CI", "QIK-VRT backlog executor"], types=["completed"],
                              branches=["qikvrt-request/megast/candidate/**", "main"]))
        self.assertEqual(data["permissions"], {"actions": "read", "contents": "write", "pull-requests": "read"})
        job = data["jobs"]["resume"]
        self.assertEqual(job["concurrency"], data["jobs"]["publish"]["concurrency"])
        for guard in ("workflow_run.conclusion == 'success'", "workflow_run.event == 'push'",
                      "workflow_run.head_repository.id == github.event.repository.id"):
            self.assertIn(guard, job["if"])
        checkout, resume, tested = job["steps"]
        self.assertEqual(checkout["with"], {"ref": "${{ github.sha }}", "persist-credentials": False})
        self.assertEqual(resume["if"], "github.event_name == 'push'")
        self.assertEqual(tested["if"], "github.event_name == 'workflow_run'")
        self.assertIn("--from-ci", tested["run"])
        self.assertNotIn("--resume", tested["run"])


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


if __name__ == "__main__":
    unittest.main()
