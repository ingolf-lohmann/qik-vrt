# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""C01-C07 for the durable watchdog checkpoint ref (C08 needs the live schedule)."""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

REPO = "ingolf-lohmann/qik-vrt"
ISSUE = 765
REF = "refs/qikvrt/watchdog-readback/765/checkpoint"


class FakeGitHub:
    """Git data API with GitHub's ref semantics: create-only POST, fast-forward-only PATCH."""

    def __init__(self):
        self.objects, self.refs, self.calls = {}, {}, []
        self.fail_after_ref_update = False

    def update_ref_exact(self, name, before, after, operation_id):
        """GraphQL updateRefs semantics: exact beforeOid, zeros = must not exist."""
        self.calls.append(("updateRefs", name))
        assert name.startswith("refs/qikvrt/watchdog-readback/")
        current = self.refs.get(name, store.ZERO)
        if current != before:
            raise store.ApiError(None, "ATOMIC_REF_CAS_REJECTED_OR_AMBIGUOUS")
        self.refs[name] = after
        if self.fail_after_ref_update:
            raise store.ApiError(None, "transport")

    def _put(self, kind, value):
        sha = hashlib.sha1(json.dumps([kind, value], sort_keys=True).encode()).hexdigest()
        self.objects[sha] = (kind, value)
        return sha

    def _ancestor(self, old, new):
        seen, todo = set(), [new]
        while todo:
            sha = todo.pop()
            if sha == old:
                return True
            if sha in seen:
                continue
            seen.add(sha)
            todo += self.objects[sha][1]["parents"]
        return False

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "GET" and path.startswith("git/ref/"):
            name = "refs/" + path[len("git/ref/"):]
            if name not in self.refs:
                raise store.ApiError(404)
            return {"ref": name, "object": {"type": "commit", "sha": self.refs[name]}}
        if method == "GET":
            kind, sha = path.split("/")[1], path.split("/")[2]
            value = self.objects[sha][1]
            if kind == "commits":
                return {"sha": sha, "tree": {"sha": value["tree"]}, "message": value["message"],
                        "parents": [{"sha": p} for p in value["parents"]]}
            if kind == "trees":
                return {"sha": sha, "tree": value["tree"], "truncated": False}
            if kind == "blobs":
                return {"sha": sha, "content": value["content"], "encoding": "base64"}
        if method == "POST" and path == "git/blobs":
            return {"sha": self._put("blob", dict(body))}
        if method == "POST" and path == "git/trees":
            return {"sha": self._put("tree", {"tree": [dict(e, type="blob") for e in body["tree"]]})}
        if method == "POST" and path == "git/commits":
            return {"sha": self._put("commit", dict(body))}
        raise AssertionError((method, path))


def checkpoint(pending=None, acked=None, comments=("1",), digest="a" * 64, updated="2026-12-22T10:00:00Z"):
    value = rb._empty_checkpoint(REPO, ISSUE)
    for key in comments:
        value["comments"][key] = {"body_sha256": digest, "updated_at": updated, "markers": [],
                                  "declared_marker": None}
    value["pending"] = dict(pending or {})
    value["acked"] = dict(acked or {})
    value["high_water"] = "2026-12-22T10:00:00Z"
    return value


class CheckpointRefTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()
        self.tmp = tempfile.TemporaryDirectory()
        self.local = pathlib.Path(self.tmp.name) / "cp.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, value, expected):
        return store.write_checkpoint(self.api, repository=REPO, issue=ISSUE, expected=expected, checkpoint=value)

    def test_c01_c02_roundtrip_on_a_new_runner(self):
        first = self.write(checkpoint({"1": "a" * 64}), None)
        self.assertEqual(first["state"], "CHECKPOINT_PERSISTED")
        self.assertEqual(self.api.refs[REF], first["commit"])
        # A new runner has nothing local; pull restores the durable state.
        pulled = store.pull(self.api, repository=REPO, issue=ISSUE, local=self.local)
        self.assertEqual(pulled["commit"], first["commit"])
        self.assertEqual(rb.load_checkpoint(self.local, REPO, ISSUE)["pending"], {"1": "a" * 64})

    def test_c01_foreign_subject_is_refused(self):
        self.write(checkpoint(), None)
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_BINDING_MISMATCH|COMMIT_BINDING"):
            store.read_checkpoint(self.api, repository="other/repo", issue=ISSUE)

    def test_c03_create_only_and_cas_against_exact_predecessor(self):
        first = self.write(checkpoint(), None)
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_CAS_CONFLICT"):
            self.write(checkpoint(), None)
        second = self.write(checkpoint(comments=("1", "2")), first["commit"])
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_CAS_CONFLICT"):
            self.write(checkpoint(comments=("1", "2", "3")), first["commit"])  # stale predecessor
        self.assertEqual(self.api.refs[REF], second["commit"])

    def test_c03_concurrent_writer_between_check_and_update_loses(self):
        first = self.write(checkpoint(), None)
        real = self.api.call

        def racing(method, path, body=None):
            if method == "POST" and path == "git/commits":
                # Another runner wins the CAS while this one builds its commit.
                self.api.call = real
                self.write(checkpoint(comments=("1", "9")), first["commit"])
                self.api.call = racing
            return real(method, path, body)
        self.api.call = racing
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_CAS_CONFLICT"):
            self.write(checkpoint(comments=("1", "2")), first["commit"])
        self.api.call = real
        _, value = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertIn("9", value["comments"])

    def test_c03_reset_to_ancestor_is_rejected_by_exact_cas(self):
        first = self.write(checkpoint(), None)
        second = self.write(checkpoint(comments=("1", "2")), first["commit"])
        self.api.refs[REF] = first["commit"]  # another path resets the ref to an ancestor
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_CAS_CONFLICT"):
            self.write(checkpoint(comments=("1", "2", "3")), second["commit"])
        self.assertEqual(self.api.refs[REF], first["commit"])

    def test_c05_pending_digest_must_match_comment_and_revision(self):
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_PENDING_DIGEST_UNBOUND"):
            self.write(checkpoint({"1": "b" * 64}), None)
        first = self.write(checkpoint({"1": "a" * 64}), None)
        with self.assertRaisesRegex(store.RefStoreHold, "WITHOUT_REVISION"):
            self.write(checkpoint({"1": "b" * 64}, digest="b" * 64), first["commit"])
        revised = self.write(checkpoint({"1": "b" * 64}, digest="b" * 64, updated="2026-12-22T11:00:00Z"),
                             first["commit"])
        self.assertEqual(revised["state"], "CHECKPOINT_PERSISTED")

    def test_c04_other_refs_are_refused_before_any_request(self):
        for bad in (0, -1, "765"):
            with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_REF_REFUSED"):
                store.ref_name(bad)
        for name in ("refs/heads/main", "refs/qikvrt/pr-continuation/control",
                     "refs/qikvrt/watchdog-readback/765/checkpoint/../../heads/main"):
            with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_REF_REFUSED"):
                store._ref_path(name)
        self.assertEqual(self.api.calls, [])

    def test_c05_pending_cannot_disappear_without_ack(self):
        first = self.write(checkpoint({"1": "a" * 64}), None)
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_PENDING_LOST"):
            self.write(checkpoint(), first["commit"])
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_PENDING_LOST"):
            self.write(checkpoint(acked={"1": {"body_sha256": "b" * 64, "evidence_sha256": "e" * 64}}),
                       first["commit"])  # wrong digest
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_COMMENT_LOST"):
            self.write(checkpoint(comments=()), first["commit"])
        done = self.write(checkpoint(acked={"1": {"body_sha256": "a" * 64, "evidence_sha256": "e" * 64}}),
                          first["commit"])
        self.assertEqual(done["state"], "CHECKPOINT_PERSISTED")

    def test_c06_ambiguous_update_is_decided_by_readback(self):
        first = self.write(checkpoint(), None)
        self.api.fail_after_ref_update = True
        result = self.write(checkpoint(comments=("1", "2")), first["commit"])
        self.assertEqual(result["state"], "CHECKPOINT_PERSISTED")
        self.assertEqual(self.api.refs[REF], result["commit"])

    def test_c07_ack_flows_through_pull_and_push(self):
        server_comment = {"id": 1, "body": "QIKVRT_A_V1", "user": {"login": "x"},
                          "issue_url": f"https://api.github.com/repos/{REPO}/issues/{ISSUE}",
                          "created_at": "2026-12-22T10:00:00Z", "updated_at": "2026-12-22T10:00:00Z"}

        def fetch(endpoint, destination):
            return [server_comment] if endpoint.endswith("page=1") else []
        pulled = store.pull(self.api, repository=REPO, issue=ISSUE, local=self.local)
        received = rb.readback_comments(repository=REPO, issue=ISSUE, checkpoint_path=self.local,
                                        directory=self.local.parent / "pages", now=rb.datetime.now(rb.timezone.utc),
                                        fetch=fetch)
        first = store.push(self.api, repository=REPO, issue=ISSUE, local=self.local, expected=pulled["commit"])
        digest = received["pending"][0]["body_sha256"]
        # New runner: pull, process, ack, push.
        self.local.unlink()
        again = store.pull(self.api, repository=REPO, issue=ISSUE, local=self.local)
        self.assertEqual(again["commit"], first["commit"])
        rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.local, identifier=1, body_sha256=digest,
                       evidence_sha256="e" * 64)
        second = store.push(self.api, repository=REPO, issue=ISSUE, local=self.local, expected=again["commit"])
        _, value = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertEqual((value["pending"], value["acked"]),
                         ({}, {"1": {"body_sha256": digest, "evidence_sha256": "e" * 64}}))
        self.assertNotEqual(second["commit"], first["commit"])

    def test_crash_safe_phases(self):
        body = {"id": 7, "body": "QIKVRT_TASK_V1", "user": {"login": "x"},
                "issue_url": f"https://api.github.com/repos/{REPO}/issues/{ISSUE}",
                "created_at": "2026-12-22T10:00:00Z", "updated_at": "2026-12-22T10:00:00Z"}

        def fetch(endpoint, destination):
            return [body] if endpoint.endswith("page=1") else []
        now = rb.datetime.now(rb.timezone.utc)
        phase1 = store.observe(self.api, repository=REPO, issue=ISSUE, local=self.local,
                               directory=self.local.parent / "p", now=now, fetch=fetch)
        self.assertEqual([p["id"] for p in phase1["pending"]], [7])
        self.assertEqual(phase1["declared"], {"QIKVRT_TASK_V1": [{"id": 7, "body_sha256": phase1["pending"][0]["body_sha256"]}]})
        # Crash before processing: a fresh runner still sees the obligation durably.
        self.local.unlink()
        _, durable = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertEqual(list(durable["pending"]), ["7"])
        again = store.observe(self.api, repository=REPO, issue=ISSUE, local=self.local,
                              directory=self.local.parent / "p2", now=now, fetch=fetch)
        self.assertEqual([p["id"] for p in again["pending"]], [7])
        done = store.acknowledge_durably(self.api, repository=REPO, issue=ISSUE, local=self.local, identifier=7,
                                         body_sha256=again["pending"][0]["body_sha256"], evidence_sha256="e" * 64)
        self.assertEqual(done["state"], "ACK_PERSISTED")
        _, durable = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertEqual((durable["pending"], list(durable["acked"])), ({}, ["7"]))

    def test_tree_with_extra_files_is_refused(self):
        first = self.write(checkpoint(), None)
        commit = self.api.objects[first["commit"]][1]
        tree = self.api.objects[commit["tree"]][1]
        tree["tree"].append({"path": "other", "mode": "100644", "type": "blob", "sha": "0" * 40})
        with self.assertRaisesRegex(store.RefStoreHold, "CHECKPOINT_TREE_INVALID"):
            store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)


if __name__ == "__main__":
    unittest.main()
