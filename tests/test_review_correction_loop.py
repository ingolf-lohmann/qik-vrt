"""Recursive correction (Owner, 30 December 2026).

"Die erfolgreiche Ausfuehrung einer Pruefung darf nicht mit der erfolgreichen Erfuellung der geprueften
Verpflichtung gleichgesetzt werden." Until that day a review order was done with its bound answer, whatever
it said. A loop of orders is now done only with a review without blocking findings at the head reported
last, round after round, without a number of rounds, and never with the author as the reviewer.

What these tests do not show: that anyone answers. The kernel keeps the obligation and names whose turn it
is; it starts no cognition.
"""
import copy
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qikvrt_backlog_executor as B      # noqa: E402
from tools import qikvrt_megast_executor as M       # noqa: E402

REPO = "ingolf-lohmann/qik-vrt"
head = lambda n: f"{n:040x}"
tree = lambda n: f"{n + 0x1000:040x}"


class Channel:
    """Issue 765 as a list of comments, and the pull request as GitHub would answer for it."""

    def __init__(self, items, registry):
        self.items, self.by, self.registry = items, {i["id"]: i for i in items}, registry
        self.comments, self.live, self.clock = [], None, 0

    def say(self, order, result, *, as_order=None, **changes):
        """A bound answer to `order`, written by the peer of `as_order` (the same order unless told otherwise)."""
        a, writer = self.by[order]["runner_args"], self.by[as_order or order]["runner_args"]["comment_channel"]
        self.clock += 1
        reply = {"schema": B.REPLY_SCHEMA, "binding": a["binding"], "peer": a["peer"], "query_sha256": a["query_sha256"], "holds": True,
                 "can_execute_in_place": True, "evidence": "e", **a["order"], "result": result, **changes}
        self.comments.append({"id": self.clock, "html_url": f"https://example.invalid/c{self.clock}",
                              "created_at": f"2026-12-31T00:{self.clock // 60:02d}:{self.clock % 60:02d}Z",
                              "user": {"id": writer["user_id"]}, "performed_via_github_app": {"slug": writer["app"], "id": writer["app_id"]},
                              "body": "text\n```json\n" + json.dumps(reply) + "\n```\n"})
        return self.comments[-1]["html_url"]

    def reports(self, order, n, corrects=None, push=True):
        if push:
            self.live = head(n)
        fields = self.by[order]["runner_args"]["fields"]
        result = {"pull_request": 1073, "head": head(n), "tree": tree(n), **({"corrects": corrects or "none"} if "corrects" in fields else {})}
        return self.say(order, result)

    def reviews(self, order, n, decision):
        url = f"https://example.invalid/review-{n}-{self.clock}"
        self.say(order, {"pull_request": 1073, "head": head(n), "tree": tree(n), "decision": decision, "review_url": url})
        return url

    def api(self, path):
        if path == f"repos/{REPO}/pulls/1073":
            return {"number": 1073, "head": {"sha": self.live}}
        if path.startswith(f"repos/{REPO}/git/commits/"):
            return {"tree": {"sha": tree(int(path.rsplit("/", 1)[1], 16))}}
        raise AssertionError(path)

    def read(self, name, items=None):
        return B.handle_peer_binding_readback((items and {i["id"]: i for i in items} or self.by)[name], {
            "repository": REPO, "api": self.api, "registry": self.registry, "items": items or self.items,
            "peer_comments": lambda issue: list(self.comments)})

    def state(self, name="GATE2.1"):
        out = self.read(name)
        return out["state"], out["cause"], (out["findings"].get("loop") or {}).get("round")


class Loop(unittest.TestCase):
    def setUp(self):
        self.items = B.selector.load(str(ROOT / "docs/QIKVRT_BACKLOG.json"))
        self.registry = json.loads((ROOT / "state/autonomy/EXECUTION_CAPABILITIES_V1.json").read_text(encoding="utf-8"))
        self.c = Channel(self.items, self.registry)
        self.members = ("GATE1.1", "GATE1.2", "GATE2.1")

    def test_as_many_rounds_as_it_takes_and_done_only_with_a_passing_review_of_the_last_head(self):
        c = self.c
        self.assertEqual(c.state(), ("ATTEMPTED", B.HEAD_UNREPORTED, 1))
        c.reports("GATE1", 1)
        self.assertEqual(c.state(), ("ATTEMPTED", B.REVIEW_OWED, 1))
        url = c.reviews("GATE2", 1, B.REVIEW_BLOCK)                      # the review was carried out: nothing is fulfilled
        self.assertEqual(c.state(), ("ATTEMPTED", B.CORRECTION_OWED, 2))
        c.reports("GATE1.1", 2)                                          # the round that #1076 bound by hand
        for n in range(2, 9):                                            # and six more, none of them written down anywhere
            self.assertEqual(c.state(), ("ATTEMPTED", B.REVIEW_OWED, n))
            url = c.reviews("GATE2.1", n, B.REVIEW_BLOCK)
            self.assertEqual({c.state(m) for m in self.members}, {("ATTEMPTED", B.CORRECTION_OWED, n + 1)})   # every member moves alike
            self.assertEqual(c.read("GATE1.2")["findings"]["loop"]["review"]["review_url"], url)
            c.reports("GATE1.2", n + 1, corrects=url)
        c.reviews("GATE2.1", 9, B.REVIEW_PASS)
        for member in self.members:
            done = c.read(member)
            self.assertEqual((done["state"], done["cause"]), ("DONE", "PEER_REPORTED_RESULT"), member)
            self.assertEqual((done["findings"]["result"]["head"], done["findings"]["result"]["decision"]), (head(9), B.REVIEW_PASS))
            self.assertEqual((done["findings"]["loop"]["blocking_reviews"], done["findings"]["holds"]), (8, True))

    def test_the_state_is_folded_from_the_channel_alone_so_no_interruption_loses_a_round(self):
        c = self.c
        c.reports("GATE1", 1)
        c.reviews("GATE2", 1, B.REVIEW_BLOCK)
        first = c.read("GATE2.1")
        again = Channel(B.selector.load(str(ROOT / "docs/QIKVRT_BACKLOG.json")), self.registry)   # another process, no memory
        again.comments, again.live = copy.deepcopy(c.comments), c.live
        self.assertEqual(again.read("GATE2.1"), first)
        self.assertEqual(first["findings"]["loop"]["turn"], "authors")

    def test_what_does_not_close_the_loop(self):
        c = self.c
        c.reports("GATE1", 1)
        url = c.reviews("GATE2", 1, B.REVIEW_BLOCK)
        c.reports("GATE1.2", 1, corrects=url)                            # the blocked head again is no correction
        self.assertEqual(c.state()[1], B.CORRECTION_OWED)
        c.reports("GATE1.2", 2, corrects="https://example.invalid/another-review", push=False)   # corrects a review that is not the open one
        self.assertEqual(c.state()[1], B.CORRECTION_OWED)
        c.reviews("GATE2.1", 1, B.REVIEW_PASS)                           # the reviewer may revise: the last word on a head counts
        self.assertEqual(c.state()[0], "DONE")
        c.reviews("GATE2.1", 1, B.REVIEW_BLOCK)
        self.assertEqual(c.state()[1], B.CORRECTION_OWED)
        c.reports("GATE1.2", 3, corrects=c.read("GATE2.1")["findings"]["loop"]["review"]["review_url"])
        c.reviews("GATE2.1", 2, B.REVIEW_PASS)                           # a passing review of a head that is not the reported one
        self.assertEqual(c.state()[1], B.REVIEW_OWED)
        self.assertEqual(c.read("GATE2.1")["findings"]["loop"]["reviews_of_another_head"], 1)
        c.say("GATE2.1", {"pull_request": 1073, "head": head(3), "tree": tree(3), "decision": "LOOKS_FINE", "review_url": "u"})
        self.assertEqual(c.state()[1], B.REVIEW_OWED)                    # no decision of the loop
        c.reviews("GATE2.1", 3, B.REVIEW_PASS)
        self.assertEqual(c.state()[0], "DONE")
        c.live = head(4)                                                 # pushed after the review and reported by nobody
        out = c.read("GATE2.1")
        self.assertEqual((out["state"], out["cause"], out["findings"]["loop"]["pull_request_head"]), ("ATTEMPTED", B.HEAD_UNREPORTED, head(4)))

    def test_nobody_reviews_for_the_reviewer_and_nobody_reports_for_the_author(self):
        c = self.c
        c.reports("GATE1", 1)
        c.say("GATE2.1", {"pull_request": 1073, "head": head(1), "tree": tree(1), "decision": B.REVIEW_PASS, "review_url": "u"},
              as_order="GATE1")                                          # the author's account writes the reviewer's answer
        self.assertEqual(c.state()[1], B.REVIEW_OWED)
        c.live = head(2)
        c.say("GATE1.2", {"pull_request": 1073, "head": head(2), "tree": tree(2), "corrects": "none"}, as_order="GATE2")
        self.assertEqual(c.state()[1], B.HEAD_UNREPORTED)                # the reviewer's account reports no head for the author

    def test_an_author_who_is_the_reviewer_decides_nothing(self):
        c = self.c
        c.reports("GATE1", 1)
        c.reviews("GATE2.1", 1, B.REVIEW_PASS)
        self.assertEqual(c.state()[0], "DONE")
        for change in ({"peer": "codex"}, {"comment_channel": self.c.by["GATE1"]["runner_args"]["comment_channel"]}):
            items = copy.deepcopy(self.items)
            for it in items:
                if it["id"] == "GATE2":                                  # a member of the review side becomes the author's
                    it["runner_args"].update(change)
            out = c.read("GATE2.1", items)
            self.assertEqual((out["state"], out["cause"]), ("ATTEMPTED", "REVIEW_LOOP_NOT_INDEPENDENT"), change)
        items = copy.deepcopy(self.items)
        next(i for i in items if i["id"] == "GATE1.2")["runner_args"]["query_sha256"] = "0" * 64   # another question than the bound one
        self.assertEqual(c.read("GATE2.1", items)["cause"], "REVIEW_LOOP_MEMBER_NOT_AS_BOUND")
        broken = copy.deepcopy(self.c.by["GATE2.1"])
        broken["runner_args"]["loop"]["authors"]["GATE2.1"] = broken["runner_args"]["query_sha256"]   # on both sides at once
        with self.assertRaises(ValueError):
            B.operation_requests([broken])
        self.assertEqual(B.handle_peer_binding_readback(broken, {"registry": self.registry, "items": self.items})["cause"], "REVIEW_LOOP_INVALID")

    def test_the_wake_probe_sees_another_round_behind_the_same_turn(self):
        c = self.c
        c.reports("GATE1", 1)
        receipt = dict(c.read("GATE2.1"), observed_at="2026-12-31T00:00:00Z")

        class Api:
            def call(_, method, path):
                if "/comments" in path:
                    return list(c.comments) if path.endswith("page=1") else []
                return c.api(f"repos/{REPO}/{path}")
        probe = lambda: M._peer_answered(M._Once(Api()), c.by["GATE2.1"], receipt)
        self.assertFalse(probe())                                        # nothing has happened
        url = c.reviews("GATE2.1", 1, B.REVIEW_BLOCK)
        c.reports("GATE1.2", 2, corrects=url)                            # two answers between two runs: the turn is the reviewer's again
        self.assertEqual(c.state()[1], receipt["cause"])
        self.assertTrue(probe())
        self.assertIn(B.CORRECTION_OWED, M.NO_REPLY_CAUSES)              # an owed turn is counted as awaited, by its cause


class Declared(unittest.TestCase):
    """What main declares: two loops, and what only their closure releases."""

    def setUp(self):
        self.items = B.selector.load(str(ROOT / "docs/QIKVRT_BACKLOG.json"))
        self.by = {i["id"]: i for i in self.items}
        self.registry = json.loads((ROOT / "state/autonomy/EXECUTION_CAPABILITIES_V1.json").read_text(encoding="utf-8"))

    def test_both_loops_are_bound_member_by_member_and_reviewed_by_another_peer(self):
        loops = {}
        for it in self.items:
            loop = (it.get("runner_args") or {}).get("loop")
            if loop:
                B._loop_shape(it)
                loops.setdefault(json.dumps(loop, sort_keys=True), []).append(it["id"])
                members, fault = B._loop_members(it, {"items": self.items})
                self.assertIsNone(fault, it["id"])
                self.assertFalse({a["peer"] for s, _, a in members if s == "authors"} & {a["peer"] for s, _, a in members if s == "reviews"})
                self.assertIsNone(B._order_refused(it["runner_args"], {"registry": self.registry}))
                self.assertNotIn("expected_result", it["runner_args"])   # a fixed answer would end the recursion after one round
                self.assertIn("nothing is to be merged", it["runner_args"]["operation"])
                self.assertIn("no limit of rounds", it["runner_args"]["operation"] if it["id"] not in ("GATE1.1", "WS1.1") else "no limit of rounds")
        self.assertEqual(sorted(loops.values()), [["GATE1.1", "GATE1.2", "GATE2.1"], ["WS1.1", "WS1.2", "WS2.1"]])
        published = {r["id"]: r for r in B.operation_requests(self.items)}
        self.assertTrue(all("loop" not in r for r in published.values()))                 # the question carries its rule in its text
        # Orders that were issued before keep their question: an answer under way still binds.
        self.assertEqual({n: published[n]["query_sha256"] for n in ("GATE1", "GATE2", "GATE1.1", "WS1", "WS1.1")}, {
            "GATE1": "d6b01a65737da41c0c953f26ea524be97a9259e16b6e5ba89337723844d767b2",
            "GATE2": "f7ce5a7516004cb32566c75fa0d85446ff0ab9ef1dbd3a593c709dd1a2fe0ed7",
            "GATE1.1": "f08bb2a656647926a4ff8b1f315cac18992e343809ebc9db79bff189f4c9ecd8",
            "WS1": "39e9d9da4813396d35dc2a9b93e482b2b7939f7632bd241a7b21b798344a90ab",
            "WS1.1": "217066ea5cbab2b42b4f3676a9c2a25c2708561096f5bec0875afce6e156005b"})

    def test_the_approval_and_the_measurement_wait_for_the_closed_loop_not_for_a_review_that_ran(self):
        self.assertEqual(self.by["GATE3"]["blocked_by"], ["GATE2.1", "GATE1.1", "GATE1.2"])
        self.assertEqual(self.by["WS2"]["blocked_by"], ["WS1", "WS1.1", "WS1.2", "WS2.1"])
        self.assertEqual((self.by["GATE3"]["capability"], self.by["WS2"]["capability"]), ("in_session", "in_session"))
        self.assertIn("no approval under the Owner's identity", self.by["GATE2.1"]["runner_args"]["operation"])


if __name__ == "__main__":
    unittest.main()
