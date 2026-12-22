# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE against a simulated Authority,
including the regressions of QIKVRT_GENERAL_REHEARSAL_PREMERGE_REVIEW_20261222_V1."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tests.test_qikvrt_watchdog_checkpoint_ref import FakeGitHub  # noqa: E402
from tools import qikvrt_autonomy_cycle as cyc  # noqa: E402
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402

REPO = "ingolf-lohmann/qik-vrt"
ISSUE = 765
HEAD, TREE = "a" * 40, "b" * 40
T0 = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class Authority(FakeGitHub):
    def __init__(self):
        super().__init__()
        self.comments, self.runs, self.dispatches, self.heads = [], {}, [], {}
        self.next_id, self.clock = 1000, T0
        self.fail_dispatch = False
        self.dispatch_log = []  # (checkpoint commit at POST time, payload)

    def comment(self, login, body, association="COLLABORATOR"):
        self.next_id += 1
        self.comments.append({"id": self.next_id, "body": body, "user": {"login": login},
                              "author_association": association,
                              "issue_url": f"https://api.github.com/repos/{REPO}/issues/{ISSUE}",
                              "created_at": iso(self.clock), "updated_at": iso(self.clock)})
        self.clock += timedelta(seconds=1)
        return self.next_id

    def call(self, method, path, body=None):
        if method == "GET" and path.startswith(f"issues/{ISSUE}/comments?"):
            page = int(path.rsplit("page=", 1)[1])
            return self.comments[(page - 1) * 100:page * 100]
        if method == "POST" and path == f"issues/{ISSUE}/comments":
            return {"id": self.comment("github-actions[bot]", body["body"], "NONE")}
        if method == "POST" and path == "dispatches":
            self.dispatch_log.append((self.refs.get("refs/qikvrt/watchdog-readback/765/checkpoint"), body))
            if self.fail_dispatch:
                raise store.ApiError(None, "transport")
            self.dispatches.append(body)
            return None
        if method == "GET" and path.startswith("actions/runs/"):
            run = self.runs.get(int(path.rsplit("/", 1)[1]))
            if run is None:
                raise store.ApiError(404)
            return run
        if method == "GET" and path.startswith("git/ref/heads/"):
            name = path[len("git/ref/heads/"):]
            if name not in self.heads:
                raise store.ApiError(404)
            return {"ref": "refs/heads/" + name, "object": {"type": "commit", "sha": self.heads[name]}}
        return super().call(method, path, body)


class AutonomyCycleTests(unittest.TestCase):
    def setUp(self):
        self.api = Authority()
        self.tmp = tempfile.TemporaryDirectory()
        self.local = pathlib.Path(self.tmp.name) / "cp.json"

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, endpoint, destination):
        page = int(endpoint.rsplit("page=", 1)[1])
        since = endpoint.split("since=", 1)[1].split("&", 1)[0].replace("%3A", ":") if "since=" in endpoint else ""
        items = [c for c in self.api.comments if c["updated_at"] >= since]
        return items[(page - 1) * 100:page * 100]

    def observe(self):
        return store.observe(self.api, repository=REPO, issue=ISSUE, local=self.local,
                             directory=self.local.parent / f"p{len(self.api.calls)}", now=self.api.clock, fetch=self.fetch)

    def cycle(self, head=HEAD, tree=TREE, at=None):
        self.observe()
        return cyc.cycle(self.api, repository=REPO, issue=ISSUE, local=self.local, head=head, tree=tree,
                         now=at or self.api.clock)

    def native(self, payload, *, run_id=77, attempt=1, conclusion="success", head=HEAD, actor="github-actions[bot]",
               answer=True, publish_answer=True):
        """A native claude.yml run: receive in the read-only job, then the deterministic publisher."""
        self.api.runs[run_id] = {"path": ".github/workflows/claude.yml", "event": "repository_dispatch",
                                 "status": "completed", "conclusion": conclusion, "head_sha": head,
                                 "run_attempt": attempt, "triggering_actor": {"login": actor},
                                 "created_at": iso(self.api.clock)}
        accepted = cyc.receive(self.api, repository=REPO, payload=payload["client_payload"], main_head=HEAD,
                               main_tree=TREE, work_item=ISSUE)
        if not publish_answer:
            return accepted
        answer = pathlib.Path(self.tmp.name) / "answer.md"
        answer.write_text("geprüft: X" if answer else "", encoding="utf-8")
        cyc.publish(self.api, repository=REPO, issue=ISSUE, key=accepted["key"], run_id=run_id, run_attempt=attempt,
                    head=HEAD, effect="answer", answer_path=answer, patch_path=answer.with_name("none.patch"),
                    workdir=pathlib.Path(self.tmp.name), token="")
        return accepted

    def obligation(self, extra=""):
        return self.api.comment("RaumzeitTerminal", f"QIKVRT_REHEARSAL_OBLIGATION_V1\nQIKVRT_DISPATCH: claude\n{extra}prüfe X")

    def durable(self):
        return store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)[1]

    def test_full_chain_and_evidence_record_is_durable(self):
        ident = self.obligation()
        first = self.cycle()
        self.assertEqual([d["id"] for d in first["dispatched"]], [ident])
        self.native(self.api.dispatches[0])
        second = self.cycle()
        self.assertEqual([v["id"] for v in second["verified"]], [ident])
        durable = self.durable()
        self.assertNotIn(str(ident), durable["pending"])
        record = durable["evidence"][str(ident)]
        self.assertEqual((record["obligation"], record["run"]["id"], record["effects"][0]["kind"]), (ident, 77, "answer"))
        self.assertEqual(cyc.rb._sha256(cyc.rb._canonical(record)), durable["acked"][str(ident)]["evidence_sha256"])
        self.assertEqual(len(self.api.dispatches), 1)

    def test_r1_intent_is_durable_before_the_post(self):
        self.obligation()
        self.cycle()
        commit_at_post, payload = self.api.dispatch_log[0]
        self.assertIsNotNone(commit_at_post)
        _, value = store.read_checkpoint(self.api, repository=REPO, issue=ISSUE)
        self.assertEqual(value["dispatched"][str(payload["client_payload"]["obligation"])]["key"],
                         payload["client_payload"]["key"])

    def test_r1_ambiguous_post_is_retried_after_timeout_with_bounded_attempts(self):
        ident = self.obligation()
        self.api.fail_dispatch = True
        result = self.cycle()
        self.assertEqual(result["holds"], {str(ident): "DISPATCH_NOT_CONFIRMED_INTENT_DURABLE"})
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 1)
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")  # no blind duplicate
        later = self.api.clock + cyc.RETRY_AFTER
        self.api.clock = later
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 1)
        self.cycle(at=later)
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)
        self.api.clock = later + cyc.RETRY_AFTER
        self.cycle(at=self.api.clock)
        self.api.clock += cyc.RETRY_AFTER
        final = self.cycle(at=self.api.clock)
        self.assertTrue(final["holds"][str(ident)].startswith("DISPATCH_ATTEMPTS_EXHAUSTED"))
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], cyc.MAX_ATTEMPTS)

    def test_r1_failed_run_is_retried(self):
        ident = self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload, conclusion="failure")
        self.cycle()
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)

    def test_r1_stale_head_gets_a_new_key(self):
        ident = self.obligation()
        self.cycle()
        old = self.durable()["dispatched"][str(ident)]["key"]
        self.native(self.api.dispatches[0], head="c" * 40)       # run on a different main
        self.cycle(head="d" * 40, tree="e" * 40)
        new = self.durable()["dispatched"][str(ident)]
        self.assertNotEqual(new["key"], old)
        self.assertEqual((new["head"], new["attempt"]), ("d" * 40, 2))

    def test_r2_receive_binds_tree_intent_and_work_item(self):
        self.obligation()
        self.cycle()
        payload = dict(self.api.dispatches[0]["client_payload"])
        with self.assertRaisesRegex(cyc.CycleHold, "NOT_CURRENT_MAIN_HEAD_AND_TREE"):
            cyc.receive(self.api, repository=REPO, payload=payload, main_head=HEAD, main_tree="f" * 40, work_item=ISSUE)
        with self.assertRaisesRegex(cyc.CycleHold, "PAYLOAD_NOT_TRUSTED_WORK_ITEM"):
            cyc.receive(self.api, repository=REPO, payload={**payload, "issue": 1}, main_head=HEAD, main_tree=TREE,
                        work_item=ISSUE)
        forged_tree = "9" * 40
        forged = {**payload, "tree": forged_tree, "key": cyc.idempotency_key(ISSUE, payload["obligation"],
                                                                             payload["body_sha256"], HEAD, forged_tree)}
        with self.assertRaisesRegex(cyc.CycleHold, "NO_DURABLE_INTENT_FOR_KEY"):
            cyc.receive(self.api, repository=REPO, payload=forged, main_head=HEAD, main_tree=forged_tree, work_item=ISSUE)

    def test_r3_forged_or_duplicate_receipts_do_not_verify(self):
        ident = self.obligation()
        self.cycle()
        key = self.api.dispatches[0]["client_payload"]["key"]
        bound = f"{cyc.KEY_LINE}{key}\nrun_id: 77\nrun_attempt: 1\n"
        # a human forges both documents
        self.api.comment("RaumzeitTerminal", f"{cyc.ANSWER_MARKER}\n{bound}")
        self.api.comment("RaumzeitTerminal", f"{cyc.RUN_MARKER}\n{bound}")
        # a bot comment that only quotes the key is not an answer
        self.api.comment("github-actions[bot]", f"irgendwas\n{bound}", "NONE")
        self.api.runs[77] = {"path": ".github/workflows/claude.yml", "event": "repository_dispatch",
                             "status": "completed", "conclusion": "success", "head_sha": HEAD, "run_attempt": 1,
                             "triggering_actor": {"login": "github-actions[bot]"}, "created_at": iso(self.api.clock)}
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")
        # a bot run receipt without an answer of the same run
        self.api.comment("github-actions[bot]", f"{cyc.RUN_MARKER}\n{bound}", "NONE")
        self.assertEqual(self.cycle()["holds"][str(ident)], "ANSWER_MISSING_OR_AMBIGUOUS")
        # two answers for the same run are ambiguous
        self.api.comment("github-actions[bot]", f"{cyc.ANSWER_MARKER}\n{bound}", "NONE")
        self.api.comment("github-actions[bot]", f"{cyc.ANSWER_MARKER}\n{bound}", "NONE")
        self.assertIn(str(ident), self.cycle()["holds"])
        self.assertIn(str(ident), self.durable()["pending"])

    def test_r5_run_correlation_actor_attempt_and_time(self):
        ident = self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload, actor="ingolf-lohmann")              # manually triggered run
        result = self.cycle()
        self.assertEqual(result["verified"], [])
        self.assertIn(str(ident), self.durable()["pending"])

    def test_commit_effect_requires_parent_key_and_run(self):
        ident = self.obligation("QIKVRT_EXPECT: commit\n")
        self.cycle()
        payload = self.api.dispatches[0]
        accepted = self.native(payload, publish_answer=False)
        self.assertEqual(accepted["effect"], "commit")
        key = accepted["key"]
        tree = self.api._put("tree", {"tree": []})
        commit = self.api._put("commit", {"message": f"x\n\n{cyc.KEY_LINE}{key}\nrun_id: 77\n", "tree": tree,
                                          "parents": ["c" * 40]})               # wrong parent
        self.api.heads[f"qikvrt/obligation/{key[:16]}"] = commit
        bound = f"{cyc.KEY_LINE}{key}\nrun_id: 77\nrun_attempt: 1\n"
        self.api.comment("github-actions[bot]", f"{cyc.ANSWER_MARKER}\n{bound}", "NONE")
        self.api.comment("github-actions[bot]", f"{cyc.RUN_MARKER}\n{bound}", "NONE")
        self.assertEqual(self.cycle()["holds"][str(ident)], "EFFECT_COMMIT_NOT_BOUND")
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)   # retried, same key
        retry = self.api.dispatches[-1]
        self.assertEqual(retry["client_payload"]["key"], key)
        self.api.clock += timedelta(seconds=5)
        good = self.api._put("commit", {"message": f"x\n\n{cyc.KEY_LINE}{key}\nrun_id: 78\n", "tree": tree,
                                        "parents": [HEAD]})
        self.api.heads[f"qikvrt/obligation/{key[:16]}"] = good
        self.api.runs[78] = {"path": ".github/workflows/claude.yml", "event": "repository_dispatch",
                             "status": "completed", "conclusion": "success", "head_sha": HEAD, "run_attempt": 1,
                             "triggering_actor": {"login": "github-actions[bot]"}, "created_at": iso(self.api.clock)}
        bound = f"{cyc.KEY_LINE}{key}\nrun_id: 78\nrun_attempt: 1\n"
        self.api.comment("github-actions[bot]", f"{cyc.ANSWER_MARKER}\n{bound}", "NONE")
        self.api.comment("github-actions[bot]", f"{cyc.RUN_MARKER}\n{bound}", "NONE")
        verified = self.cycle()
        self.assertEqual([v["id"] for v in verified["verified"]], [ident])
        kinds = [e["kind"] for e in self.durable()["evidence"][str(ident)]["effects"]]
        self.assertEqual(kinds, ["answer", "commit"])

    def test_unauthorised_and_bot_authors_are_never_dispatched(self):
        self.api.comment("stranger", "QIKVRT_X_V1\nQIKVRT_DISPATCH: claude", "NONE")
        self.api.comment("contributor", "QIKVRT_X_V1\nQIKVRT_DISPATCH: claude", "CONTRIBUTOR")
        self.api.comment("github-actions[bot]", "QIKVRT_Y_V1\nQIKVRT_DISPATCH: claude", "NONE")
        self.api.comment("RaumzeitTerminal", "QIKVRT_RECEIPT_V1\nnur ein Beleg")
        self.assertEqual(self.cycle()["dispatched"], [])

    def test_successor_is_deterministic(self):
        ids = [self.obligation() for _ in range(3)]
        result = self.cycle()
        self.assertEqual(([d["id"] for d in result["dispatched"]], result["successor"]), ([ids[0]], ids[1]))

    def test_receiver_is_idempotent_per_key(self):
        self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload)
        again = cyc.receive(self.api, repository=REPO, payload=payload["client_payload"], main_head=HEAD,
                            main_tree=TREE, work_item=ISSUE)
        self.assertEqual(again["state"], "ALREADY_ANSWERED")

    def test_publisher_pushes_only_the_obligation_branch(self):
        repo = pathlib.Path(self.tmp.name) / "repo"
        remote = pathlib.Path(self.tmp.name) / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "a.txt").write_text("1\n")
        env = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "-C", str(repo), *env, "add", "a.txt"], check=True)
        subprocess.run(["git", "-C", str(repo), *env, "commit", "-q", "-m", "base"], check=True)
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        (repo / "a.txt").write_text("2\n")
        patch = pathlib.Path(self.tmp.name) / "effect.patch"
        patch.write_bytes(subprocess.run(["git", "-C", str(repo), "diff", "--binary"], capture_output=True).stdout)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "--", "a.txt"], check=True)
        answer = pathlib.Path(self.tmp.name) / "answer.md"
        answer.write_text("geändert", encoding="utf-8")
        key = "1" * 64
        real_run = cyc.subprocess.run

        def local_push(command, **kwargs):
            if "push" in command:
                command = [part if not part.startswith("https://") else str(remote) for part in command]
            return real_run(command, **kwargs)
        cyc.subprocess.run = local_push
        try:
            result = cyc.publish(self.api, repository=REPO, issue=ISSUE, key=key, run_id=5, run_attempt=1, head=head,
                                 effect="commit", answer_path=answer, patch_path=patch, workdir=repo, token="t")
        finally:
            cyc.subprocess.run = real_run
        refs = subprocess.run(["git", "--git-dir", str(remote), "for-each-ref", "--format=%(refname)"],
                              capture_output=True, text=True).stdout.split()
        self.assertEqual(refs, [f"refs/heads/qikvrt/obligation/{key[:16]}"])
        message = subprocess.run(["git", "--git-dir", str(remote), "log", "-1", "--format=%B%n%P", refs[0]],
                                 capture_output=True, text=True).stdout
        self.assertIn(f"{cyc.KEY_LINE}{key}", message)
        self.assertIn(head, message)
        bodies = [c["body"].split("\n", 1)[0] for c in self.api.comments]
        self.assertEqual(bodies[-2:], [cyc.ANSWER_MARKER, cyc.RUN_MARKER])     # receipt last
        self.assertEqual(result["state"], "PUBLISHED")


if __name__ == "__main__":
    unittest.main()
