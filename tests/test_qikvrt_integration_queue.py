# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Serialized integration queue (docs/QIKVRT_INTEGRATION_QUEUE.md)."""
from __future__ import annotations

import datetime as dt
import hashlib
import inspect
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_integration_queue as q  # noqa: E402

T0 = dt.datetime(2026, 12, 24, 15, 0, tzinfo=dt.timezone.utc)


def sha(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


class FakeGitHub:
    """Refs with fast-forward-only updates (real CAS), commits, PRs, compare and merge."""

    def __init__(self):
        self.commits = {sha("main0"): {"tree": sha("tree0"), "parents": [], "message": ""}}
        self.refs = {"heads/main": sha("main0")}
        self.prs = {n: {"state": "open", "merged": False} for n in (1, 2, 3)}
        self.contains = {}            # (base, head) -> bool
        self.calls, self.statuses, self.race = [], [], None

    def _ancestors(self, commit):
        seen, stack = set(), [commit]
        while stack:
            c = stack.pop()
            if c in seen:
                continue
            seen.add(c)
            stack.extend(self.commits[c]["parents"])
        return seen

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "GET" and path.startswith("git/ref/"):
            name = path[len("git/ref/"):]
            if name not in self.refs:
                raise q.ApiError(404, "missing")
            return {"object": {"sha": self.refs[name]}}
        if method == "GET" and path.startswith("git/commits/"):
            c = self.commits[path.rsplit("/", 1)[1]]
            return {"message": c["message"], "tree": {"sha": c["tree"]}}
        if method == "POST" and path == "git/commits":
            if self.race:                      # another writer publishes between read and write
                race, self.race = self.race, None
                race()
            new = sha(json.dumps(body, sort_keys=True) + str(len(self.commits)))
            self.commits[new] = {"tree": body["tree"], "parents": body["parents"], "message": body["message"]}
            return {"sha": new}
        if method == "POST" and path == "git/refs":
            name = body["ref"][len("refs/"):]
            if name in self.refs:
                raise q.ApiError(422, "exists")
            self.refs[name] = body["sha"]
            return {}
        if method == "PATCH" and path.startswith("git/refs/"):
            name = path[len("git/refs/"):]
            if self.refs[name] not in self._ancestors(body["sha"]):
                raise q.ApiError(422, "not a fast forward")
            self.refs[name] = body["sha"]
            return {}
        if method == "GET" and path.startswith("pulls/"):
            return self.prs[int(path.split("/")[1])]
        if method == "GET" and path.startswith("compare/"):
            base, head = path[len("compare/"):].split("...")
            ok = self.contains.get((base, head), False)
            return {"status": "ahead" if ok else "diverged", "behind_by": 0 if ok else 3}
        if method == "POST" and path.startswith("statuses/"):
            self.statuses.append((path.split("/")[1], body["state"], body["description"]))
            return {}
        if method == "PUT" and path.endswith("/merge"):
            pr = int(path.split("/")[1])
            head = body["sha"]
            merge = sha("merge" + head)
            tree = self.commits[head]["tree"] if self.refs["heads/main"] in self._ancestors(head) else sha("mixed")
            self.commits[merge] = {"tree": tree, "parents": [self.refs["heads/main"], head], "message": ""}
            self.refs["heads/main"] = merge
            self.prs[pr] = {"state": "closed", "merged": True, "merge_commit_sha": merge}
            return {"sha": merge, "merged": True}
        raise AssertionError((method, path))

    def head_on_main(self, name):
        """A PR head that contains current main."""
        head = sha(name)
        self.commits[head] = {"tree": sha("tree-" + name), "parents": [self.refs["heads/main"]], "message": ""}
        self.contains[(self.refs["heads/main"], head)] = True
        return head


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()
        self.clock = T0
        patcher = mock.patch.object(q, "_now", lambda: self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cmd(self, fn):
        return q.transact(self.api, fn)

    def enqueue(self, pr):
        return self.run_cmd(lambda s, now: q.enqueue(s, now, pr))

    def admit(self):
        main = q._main(self.api)
        return self.run_cmd(lambda s, now: q.admit(s, now, main, lambda n: q._pr_open(self.api, n)))

    def bind(self, pr, head):
        main = q._main(self.api)
        contains = q._contains(self.api, main, head)
        return self.run_cmd(lambda s, now: q.bind(s, now, pr, head, main, contains))

    def gate(self, pr, head):
        _, state = q.read(self.api)
        return q.gate(state, self.clock, pr, head, q._main(self.api))

    def test_fifo_single_admission_and_others_refused(self):
        for pr in (1, 2, 3):
            self.enqueue(pr)
        self.assertEqual(self.enqueue(2)["result"], "ALREADY_QUEUED")
        self.assertEqual(self.admit()["lease"]["pr"], 1)
        self.assertEqual(self.admit()["result"], "LEASE_HELD")
        head1, head2 = self.api.head_on_main("pr1"), self.api.head_on_main("pr2")
        self.bind(1, head1)
        self.assertTrue(self.gate(1, head1)["admitted"])
        self.assertEqual(self.gate(2, head2)["reason"], "LEASE_HELD_BY_PR_1")

    def test_a_turn_is_taken_only_by_the_one_whose_turn_it_is(self):
        self.enqueue(1)
        self.enqueue(2)
        main = q._main(self.api)
        self.assertEqual(q.take_turn(self.api, 2, main), "WAITS_BEHIND_PR_1")
        self.assertIsNone(q.read(self.api)[1]["lease"])          # asking grants nothing to somebody else
        self.api.prs[1]["mergeable"] = False                     # conflicts with main: passed, keeps its place
        self.assertEqual(q.take_turn(self.api, 2, main), "LEASE_HELD")
        self.assertEqual(q.take_turn(self.api, 2, main), "LEASE_HELD")
        self.assertEqual(q.take_turn(self.api, 1, main), "WAITS_FOR_LEASE_OF_PR_2")
        self.assertEqual((q.foreign_lease(self.api, 1), q.foreign_lease(self.api, 2)), (2, None))
        self.clock += dt.timedelta(seconds=q.LEASE_SECONDS + 1)  # an expired lease holds nobody up
        self.assertIsNone(q.foreign_lease(self.api, 1))
        self.api.prs[1]["mergeable"] = True
        self.assertEqual(q.take_turn(self.api, 2, main), "WAITS_BEHIND_PR_1")
        self.assertEqual(q.take_turn(self.api, 1, main), "LEASE_HELD")

    def test_one_that_waits_for_the_owner_keeps_its_place_and_holds_nobody(self):
        # 28 to 29 December 2026: #1034 (policy/) stood first for 8 h 39 min; nothing reached main.
        from tools.qikvrt_auto_merge import STATUS
        self.enqueue(1)
        self.enqueue(2)
        main = q._main(self.api)
        answers = {"pulls/1/files?per_page=100": [{"filename": "policy/RULE.json"}, {"filename": "docs/A.md"}],
                   "pulls/1": {"state": "open", "merged": False, "head": {"sha": "h1"}},
                   "commits/h1/statuses?per_page=100": []}
        real = self.api.call
        self.api.call = lambda method, path, body=None: (
            answers[path] if method == "GET" and path in answers else real(method, path, body))
        self.assertTrue(q._awaits_owner(self.api, 1))
        self.assertEqual(q.take_turn(self.api, 2, main), "LEASE_HELD")
        self.assertEqual([e["pr"] for e in q.read(self.api)[1]["queue"]], [1])   # its place is kept
        self.clock += dt.timedelta(seconds=q.LEASE_SECONDS + 1)
        self.assertEqual(q.take_turn(self.api, 1, main), "LEASE_HELD")           # it may take its own turn
        self.clock += dt.timedelta(seconds=q.LEASE_SECONDS + 1)
        answers["commits/h1/statuses?per_page=100"] = [{"context": STATUS, "state": "success"}]
        self.assertFalse(q._awaits_owner(self.api, 1))                           # approved: ordinary again
        answers["pulls/1/files?per_page=100"] = [{"filename": "docs/A.md"}]
        answers["commits/h1/statuses?per_page=100"] = []
        self.assertFalse(q._awaits_owner(self.api, 1))                           # nothing only the Owner decides
        answers["pulls/1/files?per_page=100"] = [{"filename": "policy/X.json"}] * 100
        self.assertFalse(q._awaits_owner(self.api, 1))                           # incomplete listing: not passed
        del answers["pulls/1/files?per_page=100"]
        self.assertFalse(q._awaits_owner(self.api, 1))                           # unreadable: not passed

    def test_an_unknown_conflict_state_is_asked_again(self):
        # 26 December 2026, 08:43 UTC: just after a merge #928 read null and held up #959 (run 51923317332).
        self.api.prs[1]["mergeable"] = None
        waited = []

        def wait(seconds):
            waited.append(seconds)
            self.api.prs[1]["mergeable"] = False
        self.assertTrue(q._pr_conflicted(self.api, 1, wait))
        self.assertEqual(len(waited), 1)
        self.api.prs[1]["mergeable"] = None
        self.assertFalse(q._pr_conflicted(self.api, 1, waited.append))      # still unknown: nobody is passed

    def test_no_self_grant_admission_ignores_the_caller(self):
        self.assertNotIn("caller", inspect.signature(q.admit).parameters)
        self.enqueue(2)
        self.enqueue(1)
        self.assertEqual(self.admit()["lease"]["pr"], 2)     # order, not who asks
        with self.assertRaises(q.QueueHold):
            self.bind(1, self.api.head_on_main("pr1"))       # a non-holder cannot bind

    def test_cas_lost_race_rederives_and_keeps_both_writes(self):
        self.enqueue(1)
        self.api.race = lambda: q.transact(self.api, lambda s, now: q.enqueue(s, now, 3))
        self.enqueue(2)
        _, state = q.read(self.api)
        self.assertEqual([e["pr"] for e in state["queue"]], [1, 3, 2])
        self.assertEqual(state["epoch"], 3)

    def test_unchanged_state_writes_nothing(self):
        self.enqueue(1)
        before = len([c for c in self.api.calls if c[0] in ("POST", "PATCH")])
        self.assertFalse(self.enqueue(1)["written"])
        self.assertEqual(before, len([c for c in self.api.calls if c[0] in ("POST", "PATCH")]))

    def test_expired_lease_passes_on_and_the_holder_requeues_at_the_back(self):
        for pr in (1, 2):
            self.enqueue(pr)
        self.admit()
        self.clock = T0 + dt.timedelta(seconds=q.LEASE_SECONDS + 1)
        self.assertEqual(self.admit()["lease"]["pr"], 2)
        _, state = q.read(self.api)
        self.assertEqual([e["pr"] for e in state["queue"]], [1])

    def test_closed_pull_requests_are_skipped_and_free_the_lease(self):
        for pr in (1, 2):
            self.enqueue(pr)
        self.api.prs[1] = {"state": "closed", "merged": False}
        self.assertEqual(self.admit()["lease"]["pr"], 2)
        self.api.prs[2] = {"state": "closed", "merged": True}
        self.assertEqual(self.admit()["result"], "QUEUE_EMPTY")

    def test_a_place_left_behind_by_a_merged_pull_request_holds_nobody_back(self):
        """A run that ends between its merge and the return of the place (timeout, lost runner, cancellation)."""
        for pr in (1, 2):
            self.enqueue(pr)
        self.assertEqual(self.admit()["lease"]["pr"], 1)
        self.assertEqual(q.foreign_lease(self.api, 2), 1)                 # open: the place is respected
        self.assertEqual(q.take_turn(self.api, 2, self.api.refs["heads/main"]), "WAITS_FOR_LEASE_OF_PR_1")
        self.api.prs[1] = {"state": "closed", "merged": True}             # merged, the place never returned
        self.assertIsNone(q.foreign_lease(self.api, 2))
        self.assertEqual(q.take_turn(self.api, 2, self.api.refs["heads/main"]), "LEASE_HELD")
        self.assertEqual(q.read(self.api)[1]["lease"]["pr"], 2)

    def test_a_place_of_an_interrupted_run_is_resumed_by_its_own_pull_request_only(self):
        """Ended after taking the place and before the merge: the same pull request goes on, nobody else."""
        for pr in (1, 2):
            self.enqueue(pr)
        self.admit()
        main = self.api.refs["heads/main"]
        self.assertEqual(q.take_turn(self.api, 1, main), "LEASE_HELD")
        self.assertEqual(q.take_turn(self.api, 2, main), "WAITS_FOR_LEASE_OF_PR_1")
        with self.assertRaisesRegex(q.QueueHold, "LEASE_HELD_BY_PR_1"):
            q.promote(self.api, 2, sha("head2"))

    def test_bind_requires_the_head_to_contain_main(self):
        self.enqueue(1)
        self.admit()
        stale = sha("stale")
        self.api.commits[stale] = {"tree": sha("t"), "parents": [], "message": ""}
        with self.assertRaises(q.QueueHold):
            self.bind(1, stale)

    def test_main_moving_after_binding_revokes_admission_until_rebound(self):
        self.enqueue(1)
        self.admit()
        head = self.api.head_on_main("pr1")
        self.bind(1, head)
        moved = sha("bypass")
        self.api.commits[moved] = {"tree": sha("t2"), "parents": [self.api.refs["heads/main"]], "message": ""}
        self.api.refs["heads/main"] = moved
        self.assertEqual(self.gate(1, head)["reason"], "MAIN_MOVED_SINCE_ADMISSION")
        rebased = self.api.head_on_main("pr1-rebased")
        self.bind(1, rebased)
        self.assertTrue(self.gate(1, rebased)["admitted"])

    def test_renew_once_for_a_running_qualification(self):
        self.enqueue(1)
        self.admit()
        self.run_cmd(lambda s, now: q.renew(s, now, 1))
        with self.assertRaises(q.QueueHold):
            self.run_cmd(lambda s, now: q.renew(s, now, 1))

    def test_promote_merges_exactly_the_head_and_proves_tree_equality(self):
        for pr in (1, 2):
            self.enqueue(pr)
        self.admit()
        head = self.api.head_on_main("pr1")
        self.bind(1, head)
        out = q.promote(self.api, 1, head)
        self.assertEqual(out["result"], "PROMOTED")
        self.assertEqual(out["tree"], self.api.commits[head]["tree"])
        self.assertEqual(out["release"], "RELEASED")
        self.assertEqual(self.admit()["lease"]["pr"], 2)        # the next PR is admitted

    def admitted(self, name="pr1"):
        for pr in (1, 2):
            self.enqueue(pr)
        self.admit()
        head = self.api.head_on_main(name)
        self.bind(1, head)
        return head

    def failing(self, when, error, applied=True):
        """The fake GitHub with one kind of request that gets no usable answer; a merge is applied or not first."""
        real = self.api.call

        def call(method, path, body=None):
            if when(method, path):
                if method == "PUT" and applied:
                    real(method, path, body)
                self.api.calls.append((method, path, "failed"))
                raise error
            return real(method, path, body)
        return mock.patch.object(self.api, "call", call)

    def test_a_merge_without_a_usable_answer_is_read_and_never_sent_again(self):
        for status in (None, 500, 502, 408, 200):       # 200: the request ended with an error after a success line
            with self.subTest(status=status):
                self.setUp()
                head = self.admitted()
                with self.failing(lambda m, p: (m, p) == ("PUT", "pulls/1/merge"), q.ApiError(status, "x")):
                    try:
                        out = q.promote(self.api, 1, head)
                    except q.QueueHold as exc:
                        self.fail(f"a merge that happened was reported as {exc}")
                self.assertEqual((out["result"], out["tree"], out["release"]), ("PROMOTED", self.api.commits[head]["tree"], "RELEASED"))
                self.assertEqual(out["merge_commit"], self.api.refs["heads/main"])
                sent = [c for c in self.api.calls if c[:2] == ("PUT", "pulls/1/merge")]
                self.assertEqual(len([c for c in sent if len(c) == 3]), 1)      # one request, without an answer
                self.assertEqual(len([v for v in self.api.commits.values() if head in v["parents"]]), 1)   # applied once

    def test_a_merge_that_is_not_shown_is_unobserved_and_the_place_stays_with_the_caller(self):
        head = self.admitted()
        with self.failing(lambda m, p: (m, p) == ("PUT", "pulls/1/merge"), q.ApiError(None, "x"), applied=False):
            with self.assertRaisesRegex(q.QueueHold, q.UNOBSERVED) as held:
                q.promote(self.api, 1, head)
        self.assertNotIsInstance(held.exception, q.PromotedHold)
        self.assertEqual(q.read(self.api)[1]["lease"]["pr"], 1)           # promote decides nothing it has not seen

    def test_only_a_pull_request_that_says_merged_and_names_the_commit_counts_as_merged(self):
        lost = lambda m, p: (m, p) == ("PUT", "pulls/1/merge")
        for shown in ({"state": "open", "merged": False, "merge_commit_sha": sha("githubs test merge")},   # every open one has it
                      {"state": "closed", "merged": True},                                                  # merged, commit not named
                      {"state": "closed", "merged": True, "merge_commit_sha": None},
                      {"state": "closed", "merged": "true", "merge_commit_sha": sha("x")}):
            with self.subTest(shown=shown):
                self.setUp()
                head = self.admitted()
                with self.failing(lost, q.ApiError(None, "x"), applied=False):
                    self.api.prs[1] = shown
                    with self.assertRaisesRegex(q.QueueHold, q.UNOBSERVED):
                        q.promote(self.api, 1, head)

    def test_an_answer_that_names_no_commit_is_read_from_the_pull_request(self):
        for answer in ({}, {"merged": True}, {"sha": "not a commit"}, None):
            with self.subTest(answer=answer):
                self.setUp()
                head = self.admitted()
                real = self.api.call

                def call(method, path, body=None, answer=answer):
                    result = real(method, path, body)
                    return answer if (method, path) == ("PUT", "pulls/1/merge") else result
                with mock.patch.object(self.api, "call", call):
                    out = q.promote(self.api, 1, head)
                self.assertEqual((out["result"], out["merge_commit"]), ("PROMOTED", self.api.refs["heads/main"]))
                self.assertEqual(sum(c == ("PUT", "pulls/1/merge") for c in self.api.calls), 1)

    def test_a_refusal_is_an_answer_and_nothing_is_read_after_it(self):
        for status in (403, 405, 409, 422):
            with self.subTest(status=status):
                self.setUp()
                head = self.admitted()
                with self.failing(lambda m, p: (m, p) == ("PUT", "pulls/1/merge"), q.ApiError(status, "refused"), applied=False):
                    with self.assertRaises(q.ApiError):
                        q.promote(self.api, 1, head)
                self.assertEqual(self.api.calls[-1][:2], ("PUT", "pulls/1/merge"))

    def test_a_merge_whose_tree_cannot_be_read_is_a_merge_with_a_hold_never_a_refusal(self):
        head = self.admitted()
        with self.failing(lambda m, p: m == "GET" and p.startswith("git/commits/") and p.endswith(sha("merge" + head)),
                          q.ApiError(502, "bad gateway")):
            with self.assertRaisesRegex(q.PromotedHold, "TREE_NOT_READ_AFTER_PROMOTION") as held:
                q.promote(self.api, 1, head)
        self.assertEqual(held.exception.merge_commit, self.api.refs["heads/main"])
        self.assertIsNone(q.read(self.api)[1]["lease"])                   # the place was returned all the same

    def test_a_tree_that_differs_is_a_merge_with_a_hold_as_well(self):
        head = self.admitted()
        self.api.commits[head]["parents"] = []                             # the fake then merges a mixed tree
        with self.assertRaisesRegex(q.QueueHold, "TREE_MISMATCH_AFTER_PROMOTION") as held:
            q.promote(self.api, 1, head)
        self.assertIsInstance(held.exception, q.PromotedHold)

    def test_a_place_that_cannot_be_returned_after_the_merge_holds_nobody_back(self):
        head = self.admitted()
        with self.failing(lambda m, p: m in ("POST", "PATCH") and "git/" in p, q.ApiError(502, "x")):
            out = q.promote(self.api, 1, head)
        self.assertEqual((out["result"], out["release"]), ("PROMOTED", "NOT_RELEASED"))
        self.assertEqual(q.read(self.api)[1]["lease"]["pr"], 1)            # left behind ...
        self.assertIsNone(q.foreign_lease(self.api, 2))                    # ... and holding nobody
        self.assertEqual(q.take_turn(self.api, 2, self.api.refs["heads/main"]), "LEASE_HELD")

    def test_a_holder_not_known_to_be_closed_keeps_the_place(self):
        self.admitted()
        with self.failing(lambda m, p: (m, p) == ("GET", "pulls/1"), q.ApiError(502, "x")):
            self.assertEqual(q.foreign_lease(self.api, 2), 1)

    def test_promote_refuses_without_admission(self):
        self.enqueue(1)
        self.enqueue(2)
        self.admit()
        with self.assertRaises(q.QueueHold):
            q.promote(self.api, 2, self.api.head_on_main("pr2"))
        self.assertFalse(any(c == ("PUT", "pulls/2/merge") for c in self.api.calls))

    def test_gate_status_is_pending_for_everyone_but_the_admitted_head(self):
        self.enqueue(1)
        self.admit()
        head = self.api.head_on_main("pr1")
        self.bind(1, head)
        q.post_status(self.api, head, self.gate(1, head))
        q.post_status(self.api, sha("other"), self.gate(2, sha("other")))
        self.assertEqual([s[1] for s in self.api.statuses], ["success", "pending"])


class PatienceTests(unittest.TestCase):
    """25 December 2026: both runs of the automatic merge gave up on an exhausted hourly allowance."""

    def test_waits_for_the_announced_reset_and_asks_again(self):
        answers, waited = [q.ApiError(403, "API rate limit exceeded for installation"), "ok"], []

        def request():
            value = answers.pop(0)
            if isinstance(value, Exception):
                raise value
            return value
        self.assertEqual(q.patient(request, reset=lambda: 7.0, wait=waited.append), "ok")
        self.assertEqual(waited, [7.0])

    def test_no_other_refusal_is_repeated_and_the_waiting_ends(self):
        for message, reset, asked in (("Resource not accessible by integration", lambda: 7.0, 1),
                                      ("You have exceeded a secondary rate limit", lambda: 7.0, 1),
                                      ("API rate limit exceeded", lambda: None, 1), ("API rate limit exceeded", lambda: 7.0, 3)):
            request = mock.Mock(side_effect=q.ApiError(403, message))
            with self.assertRaises(q.ApiError):
                q.patient(request, reset=reset, wait=lambda s: None)
            self.assertEqual(request.call_count, asked, message)


class GitTransportTests(unittest.TestCase):
    """Sessions publish by plain `git push`; a moved branch rejects the second writer (CAS)."""

    def git(self, cwd, *args):
        import subprocess
        return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()

    def test_plain_push_is_compare_and_swap_with_the_empty_tree(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            subprocess.run(["git", "init", "-q", "--bare", str(root / "origin.git")], check=True)
            for name in ("a", "b"):
                subprocess.run(["git", "init", "-q", str(root / name)], check=True)
                self.git(root / name, "remote", "add", "origin", str(root / "origin.git"))
                self.git(root / name, "config", "user.name", "t")
                self.git(root / name, "config", "user.email", "t@example.invalid")
            a, b = q.GhApi("o/r", str(root / "a")), q.GhApi("o/r", str(root / "b"))
            first = a.publish(None, '{"epoch":1}')
            self.assertEqual(self.git(root / "a", "rev-parse", first + "^{tree}"), q.EMPTY_TREE)
            second = a.publish(first, '{"epoch":2}')
            with self.assertRaises(q.ApiError) as lost:
                b.publish(first, '{"epoch":2,"other":true}')     # derived from the old state
            self.assertEqual(lost.exception.status, 422)
            tip = subprocess.run(["git", "--git-dir", str(root / "origin.git"), "rev-parse", "refs/" + q.REF],
                                 check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(tip, second)



    def test_publish_needs_no_git_identity_on_the_runner(self):
        """2026-12-25 11:27 UTC: commit-tree on a runner failed with "empty ident name"."""
        import os
        import subprocess
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            subprocess.run(["git", "init", "-q", "--bare", str(root / "origin.git")], check=True)
            subprocess.run(["git", "init", "-q", str(root / "a")], check=True)
            self.git(root / "a", "remote", "add", "origin", str(root / "origin.git"))
            bare = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_AUTHOR", "GIT_COMMITTER", "EMAIL"))}
            bare.update(HOME=str(root), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            with mock.patch.dict(os.environ, bare, clear=True):
                commit = q.GhApi("o/r", str(root / "a")).publish(None, '{"epoch":1}')
            self.assertEqual(self.git(root / "a", "log", "-1", "--format=%an <%ae>", commit),
                             "%s <%s>" % q.QUEUE_IDENTITY)

if __name__ == "__main__":
    unittest.main()
