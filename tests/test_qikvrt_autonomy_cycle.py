# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE against a simulated Authority,
including the regressions of QIKVRT_GENERAL_REHEARSAL_PREMERGE_REVIEW_20261222_V1 and of
the review of PR #791 at e17b5b04 (test_pr791_*)."""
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
        self.comments, self.runs, self.dispatches, self.heads = [], {}, [], {"main": HEAD}
        self.compare = {}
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
        if method == "GET" and path.startswith("actions/workflows/claude.yml/runs?"):
            return {"workflow_runs": list(self.runs.values())}
        if method == "GET" and path.startswith("actions/runs/"):
            _, _, run_id, _, attempt = path.split("/")
            run = self.runs.get((int(run_id), int(attempt)))
            if run is None:
                raise store.ApiError(404)
            return run
        if method == "GET" and path.startswith("issues/comments/"):
            return next(c for c in self.comments if c["id"] == int(path.rsplit("/", 1)[1]))
        if method == "GET" and path.startswith("compare/"):
            return {"files": self.compare[path.rsplit("...", 1)[1]]}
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

    def run_record(self, run_id=77, attempt=1, conclusion="success", head=HEAD, actor="github-actions[bot]",
                   status="completed", title="claude"):
        self.api.runs[run_id, attempt] = {
            "path": ".github/workflows/claude.yml", "event": "repository_dispatch", "status": status,
            "conclusion": conclusion, "head_sha": head, "run_attempt": attempt,
            "triggering_actor": {"login": actor}, "created_at": iso(self.api.clock), "display_title": title}

    def receive(self, payload):
        return cyc.receive(self.api, repository=REPO, payload=payload["client_payload"], main_head=HEAD,
                           main_tree=TREE, work_item=ISSUE, now=self.api.clock)

    def publish(self, accepted, *, run_id=77, attempt=1, text="geprüft: X"):
        answer = pathlib.Path(self.tmp.name) / "answer.md"
        answer.write_text(text, encoding="utf-8")
        return cyc.publish(self.api, repository=REPO, issue=ISSUE, identifier=accepted["obligation"],
                           key=accepted["key"], attempt=accepted["attempt"], run_id=run_id, run_attempt=attempt,
                           answer_path=answer, patch_path=answer.with_name("none.patch"),
                           workdir=pathlib.Path(self.tmp.name), token="", reconcile=accepted["state"] == "RECONCILE")

    def native(self, payload, *, run_id=77, attempt=1, conclusion="success", head=HEAD, actor="github-actions[bot]",
               text="geprüft: X"):
        """A native claude.yml run: receive in the read-only job, then the deterministic publisher."""
        self.run_record(run_id, attempt, conclusion, head, actor)
        accepted = self.receive(payload)
        self.publish(accepted, run_id=run_id, attempt=attempt, text=text)
        return accepted

    def bound(self, key, run_id=77, dispatch_attempt=1):
        return f"{cyc.KEY_LINE}{key}\nrun_id: {run_id}\nrun_attempt: 1\ndispatch_attempt: {dispatch_attempt}\n"

    def document(self, marker, key, extra="", login="github-actions[bot]", **kwargs):
        return self.api.comment(login, f"{marker}\n{self.bound(key, **kwargs)}{extra}", "NONE")

    def answer_ref(self, identifier):
        body = next(c["body"] for c in self.api.comments if c["id"] == identifier)
        return f"answer_id: {identifier}\nanswer_sha256: {cyc.rb._sha256(body.encode())}\n"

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

    def test_r1_ambiguous_post_is_retried_with_widening_gaps_and_never_abandoned(self):
        ident = self.obligation()
        self.api.fail_dispatch = True
        self.assertEqual(self.cycle()["holds"], {str(ident): "DISPATCH_NOT_CONFIRMED_INTENT_DURABLE"})
        for attempt in range(1, 9):
            record = self.durable()["dispatched"][str(ident)]
            self.assertEqual(record["attempt"], attempt)
            intended = datetime.fromisoformat(record["intended_at"].replace("Z", "+00:00"))
            gap = cyc.RETRY_AFTER * 2 ** (attempt - 1)
            self.assertEqual(self.cycle(at=intended + gap - timedelta(seconds=1))["holds"][str(ident)], "AWAITING_RUN")
            self.cycle(at=intended + gap)
        self.assertIn(str(ident), self.durable()["pending"])

    def test_r1_failed_run_is_retried(self):
        ident = self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload, conclusion="failure")
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.cycle()
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)

    def test_r1_stale_head_gets_a_new_key(self):
        ident = self.obligation()
        self.cycle()
        old = self.durable()["dispatched"][str(ident)]["key"]
        self.native(self.api.dispatches[0], head="c" * 40)       # run on a different main
        self.api.clock += cyc.FAILURE_RETRY_AFTER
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

    def test_r3_forged_or_unbound_receipts_do_not_verify(self):
        ident = self.obligation()
        self.cycle()
        key = self.api.dispatches[0]["client_payload"]["key"]
        self.run_record()
        # a human forges both documents
        forged = self.document(cyc.ANSWER_MARKER, key, login="RaumzeitTerminal")
        self.document(cyc.RUN_MARKER, key, self.answer_ref(forged), login="RaumzeitTerminal")
        # a bot comment that only quotes the key is not an answer
        self.api.comment("github-actions[bot]", f"irgendwas\n{self.bound(key)}", "NONE")
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")
        # a bot run receipt that names the human's answer
        self.document(cyc.RUN_MARKER, key, self.answer_ref(forged))
        self.assertEqual(self.cycle()["holds"][str(ident)], "ANSWER_MISSING_OR_AMBIGUOUS")
        self.assertIn(str(ident), self.durable()["pending"])

    def test_r5_run_correlation_actor_attempt_and_time(self):
        ident = self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload, actor="ingolf-lohmann")              # manually triggered run
        result = self.cycle()
        self.assertEqual(result["verified"], [])
        self.assertIn(str(ident), self.durable()["pending"])

    def commit_effect(self, key, *, run_id=77, dispatch_attempt=1, parent=HEAD, files=("docs/a.md",), digest="5" * 64):
        run = {"run_id": run_id, "run_attempt": 1, "dispatch_attempt": dispatch_attempt}
        commit = self.api._put("commit", {"message": "x\n\n" + "\n".join(cyc.commit_lines(key, run, digest)) + "\n",
                                          "tree": self.api._put("tree", {"tree": []}), "parents": [parent]})
        branch = cyc.effect_branch(key, dispatch_attempt, run_id, 1)
        self.api.heads[branch] = commit
        self.api.compare[commit] = [{"filename": name} for name in files]
        self.run_record(run_id)
        answer = self.document(cyc.ANSWER_MARKER, key, run_id=run_id, dispatch_attempt=dispatch_attempt, extra=(
            f"effect_branch: {branch}\neffect_commit: {commit}\npatch_sha256: {'5' * 64}\n"))
        self.document(cyc.RUN_MARKER, key, self.answer_ref(answer), run_id=run_id, dispatch_attempt=dispatch_attempt)

    def test_commit_effect_requires_parent_paths_and_patch_digest(self):
        ident = self.obligation("QIKVRT_EXPECT: commit\nQIKVRT_ALLOW_PATH: docs/\n")
        self.cycle()
        payload = self.api.dispatches[0]
        accepted = self.receive(payload)
        self.assertEqual((accepted["state"], accepted["effect"]), ("ACCEPTED", "commit"))
        key = accepted["key"]
        self.commit_effect(key, parent="c" * 40)
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.assertEqual(self.cycle()["holds"][str(ident)], "EFFECT_COMMIT_NOT_BOUND")
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)   # retried, same key
        self.assertEqual(self.api.dispatches[-1]["client_payload"]["key"], key)
        self.api.clock += timedelta(seconds=5)
        self.commit_effect(key, run_id=78, dispatch_attempt=2, files=("docs/a.md", ".github/workflows/x.yml"))
        self.api.clock += 2 * cyc.FAILURE_RETRY_AFTER
        self.assertEqual(self.cycle()["holds"][str(ident)], "EFFECT_PATH_NOT_ALLOWED")
        self.api.clock += timedelta(seconds=5)
        self.commit_effect(key, run_id=79, dispatch_attempt=3)
        verified = self.cycle()
        self.assertEqual([v["id"] for v in verified["verified"]], [ident])
        evidence = self.durable()["evidence"][str(ident)]
        self.assertEqual([e["kind"] for e in evidence["effects"]], ["answer", "commit"])
        self.assertEqual(evidence["effects"][1]["paths"], ["docs/a.md"])

    def test_commit_patch_digest_mismatch_is_not_bound(self):
        ident = self.obligation("QIKVRT_EXPECT: commit\nQIKVRT_ALLOW_PATH: docs/\n")
        self.cycle()
        self.commit_effect(self.api.dispatches[0]["client_payload"]["key"], digest="6" * 64)
        self.assertEqual(self.cycle()["holds"][str(ident)], "EFFECT_COMMIT_NOT_BOUND")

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
        self.assertEqual(self.receive(payload)["state"], "ALREADY_ANSWERED")

    def documents(self, marker):
        return [c for c in self.api.comments if c["body"].startswith(marker)]

    def test_pr791_r1_run_failing_after_publication_converges_without_second_answer(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0], conclusion="failure")
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.assertEqual(self.cycle()["holds"][str(ident)], "RUN_NOT_BOUND_OR_NOT_SUCCESSFUL")
        self.api.clock += timedelta(seconds=5)
        self.assertEqual(self.native(self.api.dispatches[1], run_id=78)["state"], "RECONCILE")
        self.assertEqual([v["id"] for v in self.cycle()["verified"]], [ident])
        self.assertEqual(len(self.documents(cyc.ANSWER_MARKER)), 1)
        self.assertEqual(len(self.documents(cyc.RUN_MARKER)), 2)
        evidence = self.durable()["evidence"][str(ident)]
        self.assertEqual((evidence["run"]["id"], evidence["effects"][0]["run_id"]), (78, 77))

    def test_pr791_r1_crash_between_answer_and_receipt_is_reconciled(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0], conclusion="failure")
        self.api.comments.pop()                                          # the receipt was never written
        self.api.clock += cyc.RETRY_AFTER
        self.cycle()
        self.assertEqual(self.native(self.api.dispatches[1], run_id=78)["state"], "RECONCILE")
        self.assertEqual([v["id"] for v in self.cycle()["verified"]], [ident])
        self.assertEqual(len(self.documents(cyc.ANSWER_MARKER)), 1)

    def test_pr791_r1_completing_run_is_awaited_not_repeated(self):
        ident = self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        self.native(payload)
        self.api.runs[77, 1]["status"], self.api.runs[77, 1]["conclusion"] = "in_progress", None
        self.assertEqual(self.cycle()["holds"][str(ident)], "RUN_STILL_COMPLETING")
        self.assertEqual(len(self.api.dispatches), 1)
        with self.assertRaisesRegex(cyc.CycleHold, "PRIOR_RUN_UNDECIDED"):
            self.receive(payload)

    def test_old_failure_does_not_consume_the_current_attempt(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0], text="x", conclusion="failure")
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.cycle()
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)

    def test_failures_back_off_and_the_intent_is_rearmed_before_the_dispatch(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0], conclusion="failure")
        self.assertEqual(self.observe_only(), 1)
        self.assertEqual(self.cycle()["dispatched"], [])                 # not immediately
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.api.fail_dispatch = True                                    # dies while doing the work
        self.cycle()
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 2)

    def test_run_without_receipt_is_recognised_early_and_sets_the_alarm(self):
        ident = self.obligation()
        first = self.cycle()
        key, start = self.api.dispatches[0]["client_payload"]["key"], self.api.clock
        self.assertEqual(first["wake_at"], iso(start + cyc.FIRST_LOOK))
        self.run_record(conclusion="failure", title=cyc.run_title(key, 2))      # another attempt: not bound
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")
        self.run_record(status="in_progress", title=cyc.run_title(key, 1))
        self.assertEqual(self.cycle()["holds"][str(ident)], "AWAITING_RUN")
        self.run_record(conclusion="failure", title=cyc.run_title(key, 1))
        backoff = self.cycle()
        self.assertEqual(backoff["holds"][str(ident)], "RUN_ENDED_WITHOUT_RECEIPT")
        self.assertEqual(backoff["wake_at"], iso(start + cyc.FAILURE_RETRY_AFTER))
        self.assertEqual(self.cycle(at=start + cyc.FAILURE_RETRY_AFTER)["dispatched"][0]["attempt"], 2)

    def test_an_undecided_run_is_looked_at_with_widening_gaps_without_any_event(self):
        ident = self.obligation()
        look, looks = self.cycle()["wake_at"], []
        start = self.api.clock
        self.run_record(status="in_progress", title=cyc.run_title(self.api.dispatches[0]["client_payload"]["key"], 1))
        while len(looks) < 5:
            at = datetime.fromisoformat(look.replace("Z", "+00:00"))
            looks.append((at - start).total_seconds() / 60)
            look = self.cycle(at=at)["wake_at"]
        self.assertEqual(looks, [1, 2, 4, 8, 16])
        self.assertEqual(self.durable()["dispatched"][str(ident)]["attempt"], 1)
        self.assertEqual(look, iso(start + timedelta(minutes=32)))
        late = self.cycle(at=start + timedelta(minutes=32))["wake_at"]
        self.assertEqual(late, iso(start + cyc.RETRY_AFTER))              # never later than due

    def test_success_is_acknowledged_at_the_first_look(self):
        ident = self.obligation()
        look = self.cycle()["wake_at"]
        self.native(self.api.dispatches[0])
        done = self.cycle(at=datetime.fromisoformat(look.replace("Z", "+00:00")))
        self.assertEqual([v["id"] for v in done["verified"]], [ident])
        self.assertIsNone(done["wake_at"])

    def test_no_open_obligation_no_alarm_and_ready_work_continues_at_once(self):
        self.assertIsNone(self.cycle()["wake_at"])
        self.obligation(), self.obligation()
        self.assertEqual(self.cycle()["wake_at"], iso(self.api.clock))
        for payload, run in zip(list(self.api.dispatches), (77,)):
            self.native(payload, run_id=run)
        self.assertEqual(len(self.cycle()["dispatched"]), 1)
        self.native(self.api.dispatches[1], run_id=78)
        self.assertIsNone(self.cycle()["wake_at"])

    def test_run_name_matches_the_bound_title(self):
        text = (ROOT / ".github/workflows/claude.yml").read_text(encoding="utf-8")
        self.assertIn("format('claude obligation {0} d{1}', github.event.client_payload.key, "
                      "github.event.client_payload.attempt)", text)
        self.assertEqual(cyc.run_title("K", 3), "claude obligation K d3")

    def observe_only(self):
        self.observe()
        return len(self.api.dispatches)

    def test_pr791_r2_publisher_is_fenced_by_the_durable_attempt(self):
        self.obligation()
        self.cycle()
        stale = self.receive(self.api.dispatches[0])
        self.api.clock += cyc.RETRY_AFTER
        self.cycle()                                                      # attempt 2 supersedes attempt 1
        with self.assertRaisesRegex(cyc.CycleHold, "DISPATCH_ATTEMPT_SUPERSEDED"):
            self.publish(stale)
        self.assertEqual(self.documents(cyc.ANSWER_MARKER), [])

    def test_pr791_r2_commit_needs_current_main_and_allowed_paths(self):
        self.obligation("QIKVRT_EXPECT: commit\n")
        bad = self.obligation("QIKVRT_EXPECT: commit\nQIKVRT_ALLOW_PATH: ../x\n")
        good = self.obligation("QIKVRT_EXPECT: commit\nQIKVRT_ALLOW_PATH: docs/\n")
        result = self.cycle()
        self.assertEqual([d["id"] for d in result["dispatched"]], [good])
        self.assertEqual(result["holds"][str(bad)], "ALLOWED_PATH_INVALID")
        self.assertIn("COMMIT_OBLIGATION_WITHOUT_ALLOWED_PATHS", result["holds"].values())
        accepted = self.receive(self.api.dispatches[0])
        (pathlib.Path(self.tmp.name) / "none.patch").write_text("x")
        self.api.heads["main"] = "d" * 40
        with self.assertRaisesRegex(cyc.CycleHold, "PUBLISH_MAIN_MOVED"):
            self.publish(accepted)

    def test_protected_paths_are_never_permitted(self):
        for path in (".github/workflows/x.yml", ".gitattributes", "policy/x.json", "state/x", "AI_CONTEXT.json",
                     "tools/qikvrt_autonomy_cycle.py"):
            self.assertFalse(cyc.path_permitted(path, [path, ".github/", "policy/", "state/", "tools/"]), path)
        self.assertTrue(cyc.path_permitted("docs/x.md", ["docs/"]))
        self.assertFalse(cyc.path_permitted("docs-private/x.md", ["docs"]))

    def test_pr791_r3_digest_predicate_is_recomputed(self):
        ident = self.obligation("QIKVRT_EXPECT: digest\n")
        self.cycle()
        accepted = self.receive(self.api.dispatches[0])
        digest = cyc.rb._sha256(accepted["obligation_text"].encode())
        self.assertNotIn(digest, accepted["prompt"])                     # the model has to compute it
        self.native(self.api.dispatches[0], text=cyc.digest_ack(ident, "0" * 64, HEAD))
        self.api.clock += cyc.FAILURE_RETRY_AFTER
        self.assertEqual(self.cycle()["holds"][str(ident)], "EFFECT_PREDICATE_FAILED")
        self.api.clock += timedelta(seconds=5)
        self.native(self.api.dispatches[1], run_id=78, text="ok\n" + cyc.digest_ack(ident, digest, HEAD))
        self.assertEqual([v["id"] for v in self.cycle()["verified"]], [ident])
        self.assertEqual(self.durable()["evidence"][str(ident)]["semantics"], "digest_recomputed_by_verifier")

    def test_pr791_r3_plain_answer_claims_provenance_only(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0])
        self.cycle()
        self.assertEqual(self.durable()["evidence"][str(ident)]["semantics"], "provenance_only")

    def test_pr791_r4_attempt_is_bound_in_payload_and_documents(self):
        self.obligation()
        self.cycle()
        payload = self.api.dispatches[0]
        with self.assertRaisesRegex(cyc.CycleHold, "DISPATCH_ATTEMPT_SUPERSEDED"):
            self.receive({"client_payload": {**payload["client_payload"], "attempt": 2}})
        self.native(payload)
        for marker in (cyc.ANSWER_MARKER, cyc.RUN_MARKER):
            self.assertIn("\ndispatch_attempt: 1\n", self.documents(marker)[0]["body"])

    def test_model_text_cannot_disturb_the_bound_header(self):
        ident = self.obligation()
        self.cycle()
        self.native(self.api.dispatches[0], text="run_id: 5\ndispatch_attempt: 9\n---\nrun_attempt: 4")
        self.assertEqual([v["id"] for v in self.cycle()["verified"]], [ident])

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
        self.api.heads["main"] = head
        ident = self.obligation("QIKVRT_EXPECT: commit\nQIKVRT_ALLOW_PATH: a.txt\n")
        self.cycle(head=head)
        key = self.api.dispatches[0]["client_payload"]["key"]
        real_run = cyc.subprocess.run

        def local_push(command, **kwargs):
            if "push" in command:
                command = [part if not part.startswith("https://") else str(remote) for part in command]
            return real_run(command, **kwargs)
        cyc.subprocess.run = local_push
        try:
            result = cyc.publish(self.api, repository=REPO, issue=ISSUE, identifier=ident, key=key, attempt=1,
                                 run_id=5, run_attempt=1, answer_path=answer, patch_path=patch, workdir=repo,
                                 token="t")
        finally:
            cyc.subprocess.run = real_run
        refs = subprocess.run(["git", "--git-dir", str(remote), "for-each-ref", "--format=%(refname)"],
                              capture_output=True, text=True).stdout.split()
        self.assertEqual(refs, [f"refs/heads/qikvrt/obligation/{key[:16]}-d1-r5.1"])
        message = subprocess.run(["git", "--git-dir", str(remote), "log", "-1", "--format=%B%n%P", refs[0]],
                                 capture_output=True, text=True).stdout
        self.assertIn(f"{cyc.KEY_LINE}{key}", message)
        self.assertIn(head, message)
        bodies = [c["body"].split("\n", 1)[0] for c in self.api.comments]
        self.assertEqual(bodies[-2:], [cyc.ANSWER_MARKER, cyc.RUN_MARKER])     # receipt last
        self.assertEqual(result["state"], "PUBLISHED")


if __name__ == "__main__":
    unittest.main()
