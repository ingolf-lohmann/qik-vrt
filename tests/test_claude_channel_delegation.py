#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""CD2 (Owner, 28.12.2026, 17:49): a Claude session is an authorized channel for messages and evidence,
not a verified executor. The delegation proven with Codex is reused; what is new is bound here:
identity, order, evidence, replay, limits, independence, continuation."""
import datetime as dt
import json
import unittest
import unittest.mock

import yaml

from tools import qikvrt_megast_executor as M

B = M.backlog
CH = {"issue": 765, "user_id": 7, "app": "claude", "app_id": 99}
HEAD, TREE, MAIN = "a" * 40, "b" * 40, "c" * 40
NOW = dt.datetime(2026, 12, 28, 18, 0, tzinfo=dt.timezone.utc)


def registry(state="HOLDS", authorized=True, channel=CH):
    return {"nodes": [{"id": "claude", "authorized": authorized}],
            "bindings": [{"id": "b", "holders": [{"node": "claude", "state": state, "comment_channel": channel}]}]}


def order(nonce="1" * 32, request="R1", unit="W", channel=CH, **more):
    it = {"id": unit, "title": unit, "priority": 1, "status": "open", "authorization": "granted", "capability": "needs_megast",
          "gate": "none", "blocked_by": [], "runner_handler": "peer_binding_readback",
          "runner_args": {"binding": "b", "peer": "claude", "comment_channel": dict(channel), "operation": "op", "fields": ["x"],
                          "order": {"work_unit": unit, "request_id": request, "nonce": nonce}, "evidence": "head_tree", **more}}
    it["runner_args"]["query_sha256"] = B.operation_requests([it])[0]["query_sha256"]
    return it


def answer(it, **change):
    a = it["runner_args"]
    return {"schema": B.REPLY_SCHEMA, "binding": "b", "peer": "claude", "query_sha256": a["query_sha256"], "holds": True,
            "can_execute_in_place": True, "evidence": "e", "result": {"x": 1}, **a["order"], "head": HEAD, "tree": TREE, **change}


def comment(reply, user=7, app="claude", app_id=99, number=1):
    return {"id": number, "html_url": "u", "user": {"id": user}, "created_at": "2026-12-28T17:00:00Z",
            "performed_via_github_app": None if app is None else {"slug": app, "id": app_id},
            "body": "```json\n" + json.dumps(reply) + "\n```"}


def github(tree=TREE, status="ahead", fail=None):
    def api(path):
        if fail:
            raise RuntimeError(fail)
        if path == f"repos/o/r/git/commits/{HEAD}":
            return {"tree": {"sha": tree}}
        if path == "repos/o/r/git/ref/heads/main":
            return {"object": {"sha": MAIN}}
        if path == f"repos/o/r/compare/{HEAD}...{MAIN}":
            return {"status": status}
        raise AssertionError(path)
    return api


def read(it, comments, reg=None, api=None):
    def no_branch(_):
        raise AssertionError("an order is never answered on a branch")
    return B.handle_peer_binding_readback(it, {"repository": "o/r", "api": api or github(), "peer_comments": lambda _: comments,
                                               "peer_refs": no_branch, "registry": registry() if reg is None else reg})


class Conditions(unittest.TestCase):
    def test_a_bound_answer_is_read_with_its_order_and_its_evidence(self):
        it = order()
        out = read(it, [comment(answer(it))])
        self.assertEqual((out["state"], out["cause"]), ("DONE", "PEER_REPORTED_RESULT"))
        f = out["findings"]
        self.assertEqual((f["work_unit"], f["request_id"], f["nonce"], f["head"], f["tree"], f["comment_id"]),
                         ("W", "R1", "1" * 32, HEAD, TREE, 1))

    def test_identity_is_the_app_github_records_not_a_name_in_the_text(self):
        it = order()
        for wrong in ({"user": 8}, {"app": None}, {"app": "chatgpt-codex-connector"}, {"app_id": 100}):
            out = read(it, [comment(answer(it, peer="claude", evidence="written by Claude"), **wrong)])
            self.assertEqual(out["state"], "ATTEMPTED", wrong)
        self.assertEqual(read(order(channel={k: CH[k] for k in ("issue", "user_id", "app")}), [],
                              reg=registry(channel={k: CH[k] for k in ("issue", "user_id", "app")}))["cause"],
                         "ORDER_CHANNEL_WITHOUT_APP_IDENTITY")

    def test_order_work_unit_request_nonce_and_digest_must_all_be_those_of_this_order(self):
        it = order()
        for wrong in ({"nonce": "2" * 32}, {"request_id": "R2"}, {"work_unit": "V"}, {"query_sha256": "0" * 64}):
            self.assertEqual(read(it, [comment(answer(it, **wrong))])["state"], "ATTEMPTED", wrong)
        for missing in B.ORDER_FIELDS:
            reply = answer(it)
            del reply[missing]
            self.assertEqual(read(it, [comment(reply)])["state"], "ATTEMPTED", missing)
        with self.assertRaises(ValueError):
            order(nonce="short")
        with self.assertRaises(ValueError):
            B.operation_requests([{**it, "id": "OTHER"}])       # an order belongs to exactly its work unit

    def test_replay_an_answer_counts_for_one_request_only(self):
        first, again = order(), order(nonce="2" * 32, request="R2")
        old = comment(answer(first))
        self.assertEqual(read(first, [old])["state"], "DONE")
        self.assertNotEqual(first["runner_args"]["query_sha256"], again["runner_args"]["query_sha256"])
        self.assertEqual(read(again, [old])["state"], "ATTEMPTED")                              # the consumed one
        forged = comment(answer(first, query_sha256=again["runner_args"]["query_sha256"]))      # old nonce, new digest
        self.assertEqual(read(again, [forged])["state"], "ATTEMPTED")
        other = order(unit="V")
        self.assertEqual(read(other, [old])["state"], "ATTEMPTED")                              # another work unit

    def test_evidence_head_and_tree_are_read_back_not_believed(self):
        it = order()
        ok = [comment(answer(it))]
        for api in (github(tree="d" * 40), github(status="diverged"), github(status="behind"), github(fail="HTTP 404: Not Found")):
            out = read(it, ok, api=api)
            self.assertEqual(out["state"], "ATTEMPTED")
            self.assertEqual(out["findings"]["inspected"], [{"comment_id": 1, "invalid": "HEAD_TREE_NOT_ON_MAIN"}])
        for shape in ({"head": "main"}, {"tree": None}, {"head": HEAD.upper()}):
            self.assertEqual(read(it, [comment(answer(it, **shape))])["state"], "ATTEMPTED", shape)
        with self.assertRaises(RuntimeError):       # an unreadable repository is not a wrong answer
            read(it, ok, api=github(fail="HTTP 403: rate limit"))

    def test_time_bounds_count_only_a_late_enough_answer_with_a_later_instant(self):
        bound = "2026-12-28T17:00:00Z"
        it = order(not_before=bound, later_than={"x": bound})
        plain = order()
        self.assertNotEqual(it["runner_args"]["query_sha256"], plain["runner_args"]["query_sha256"])
        self.assertNotIn("not_before", B.operation_requests([plain])[0])        # older orders keep their digest
        good = answer(it, result={"x": "2026-12-28T17:00:01Z"})
        self.assertEqual(read(it, [comment(good)])["state"], "DONE")            # created_at is exactly the bound
        early = {**comment(good), "created_at": "2026-12-28T16:59:59Z"}
        self.assertEqual(read(it, [early])["findings"]["inspected"][0]["invalid"], "ANSWERED_BEFORE_NOT_BEFORE")
        self.assertEqual(read(it, [{**comment(good), "created_at": None}])["state"], "ATTEMPTED")
        for value in (bound, "2026-12-28 17:00:01 UTC", "9", 1):
            seen = read(it, [comment(answer(it, result={"x": value}))])
            self.assertEqual((seen["state"], seen["findings"]["inspected"][0]["invalid"]), ("ATTEMPTED", "NOT_LATER_THAN_BOUND:x"))
        for wrong in ({"not_before": "soon"}, {"later_than": {"x": bound}}, {"not_before": bound, "later_than": {"y": bound}}):
            with self.assertRaises(ValueError):
                order(**wrong)

    def test_limits_only_a_proven_binding_is_ordered(self):
        it = order()
        ok = [comment(answer(it))]
        self.assertEqual(read(it, ok, reg=registry(authorized=False))["cause"], "ORDER_PEER_NOT_AUTHORIZED")
        for state in ("UNQUERIED", "NOT_HELD"):
            self.assertEqual(read(it, ok, reg=registry(state=state))["cause"], "ORDER_BINDING_NOT_PROVEN_FOR_PEER")
        self.assertEqual(read(it, ok, reg=registry(channel={**CH, "user_id": 8}))["cause"], "ORDER_BINDING_NOT_PROVEN_FOR_PEER")
        self.assertEqual(read(it, ok, reg={"nodes": [{"id": "claude", "authorized": True}], "bindings": []})["cause"],
                         "ORDER_BINDING_NOT_PROVEN_FOR_PEER")

    def test_the_wake_probe_reads_the_same_way_and_no_branch(self):
        it = order()
        receipt = {"observed_at": "2026-12-28T17:30:00Z", "item_digest": B.item_digest(it), "state": "ATTEMPTED"}

        class Control:
            def __init__(self, comments):
                self.comments, self.paths = comments, []

            def call(self, method, path):
                self.paths.append(path)
                if path.startswith("issues/765/comments"):
                    return self.comments
                return github()("repos/o/r/" + path)
        import unittest.mock as mock
        with mock.patch.object(B, "REGISTRY_PATH", self.registry_file()):
            control = Control([comment(answer(it))])
            self.assertTrue(M._peer_answered(control, it, receipt))
            self.assertFalse(any(p.startswith("git/matching-refs") for p in control.paths))
            self.assertFalse(M._peer_answered(Control([comment(answer(it, nonce="2" * 32))]), it, receipt))

    def registry_file(self):
        import tempfile
        from pathlib import Path
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "registry.json"
        path.write_text(json.dumps(registry()), encoding="utf-8")
        return path


class OrderReceipt(unittest.TestCase):
    """30.12.2026: an order without its result did not show whether it had ever reached its peer."""

    def receipt(self, it, **change):
        a = it["runner_args"]
        return {"schema": B.ORDER_RECEIPT_SCHEMA, "binding": "b", "peer": "claude", "query_sha256": a["query_sha256"],
                **a["order"], "accepts": True, **change}

    def read(self, it, *comments):
        return B.handle_peer_binding_readback(it, {"repository": "o/r", "registry": registry(), "api": github(),
                                                   "peer_comments": lambda _: list(comments)})

    def test_a_receipt_shows_delivery_and_fulfils_nothing(self):
        it = order()
        out = self.read(it, comment(self.receipt(it), number=5))
        self.assertEqual((out["state"], out["cause"]), ("ATTEMPTED", "ORDER_RECEIVED_RESULT_OPEN"))
        self.assertEqual((out["findings"]["order_receipt"]["comment_id"], out["findings"]["order_receipt"]["accepts"]), (5, True))

    def test_a_refusal_is_delivery_and_no_acknowledgement(self):
        """30.12.2026, found while qualifying the path for WS1: a refusing receipt was kept as the same state as
        an accepting one, and the projection showed the holder's acknowledgement as verified."""
        it = order()
        refused = self.read(it, comment(self.receipt(it, accepts=False), number=2))
        self.assertEqual((refused["state"], refused["cause"]), ("ATTEMPTED", "ORDER_DECLINED_BY_HOLDER"))
        self.assertEqual((refused["findings"]["order_receipt"]["comment_id"], refused["findings"]["order_receipt"]["accepts"]), (2, False))
        self.assertIn("does not take it on", refused["findings"]["next"])
        self.assertIs(refused["findings"]["human_required"], False)

    def test_the_last_receipt_of_the_peer_counts_in_both_directions(self):
        it = order()
        yes, no = self.receipt(it), self.receipt(it, accepts=False)
        self.assertEqual(self.read(it, comment(yes), comment(no, number=2))["cause"], B.ORDER_DECLINED)
        self.assertEqual(self.read(it, comment(no), comment(yes, number=2))["cause"], B.ORDER_RECEIVED)
        self.assertEqual(self.read(it, comment(no), comment(answer(it), number=2))["state"], "DONE")      # the result still counts

    def test_the_result_counts_whether_or_not_a_receipt_came_first(self):
        it = order()
        for written in ([comment(answer(it))], [comment(self.receipt(it)), comment(answer(it), number=2)]):
            self.assertEqual(self.read(it, *written)["state"], "DONE")

    def test_a_foreign_stale_or_shapeless_receipt_shows_nothing(self):
        it = order()
        for change in ({"nonce": "2" * 32}, {"request_id": "R0"}, {"query_sha256": "0" * 64}, {"peer": "codex"},
                       {"accepts": "yes"}, {"schema": B.REPLY_SCHEMA}):
            self.assertEqual(self.read(it, comment(self.receipt(it, **change)))["cause"], "HOLDER_ACTIVE_NO_BOUND_REPLY", change)
        for wrong in ({"user": 8}, {"app": None}, {"app_id": 100}):
            self.assertEqual(self.read(it, comment(self.receipt(it), **wrong))["cause"], "NO_BOUND_REPLY_ON_CHANNEL", wrong)

    def test_it_wakes_the_executor_once_and_the_result_wakes_it_again(self):
        it = order()

        class Api:
            def __init__(self, *comments): self.comments = list(comments)

            def call(self, method, path, body=None):
                return self.comments if path.startswith("issues/") else github()("repos/o/r/" + path)
        held = lambda cause: {it["id"]: {"schema": B.RECEIPT_SCHEMA, "item_id": it["id"], "state": "ATTEMPTED", "cause": cause,
                                         "item_digest": B.item_digest(it), "attempts": 1, "observed_at": "2026-12-28T16:00:00Z", "findings": {}}}
        with unittest.mock.patch.object(B, "_order_refused", return_value=None):
            got, result = comment(self.receipt(it)), comment(answer(it), number=2)
            self.assertEqual(M.woken(Api(got), [it], held("HOLDER_ACTIVE_NO_BOUND_REPLY"), NOW), {"W"})
            self.assertEqual(M.woken(Api(got), [it], held(B.ORDER_RECEIVED), NOW), set())
            self.assertEqual(M.woken(Api(got, result), [it], held(B.ORDER_RECEIVED), NOW), {"W"})
            no = comment(self.receipt(it, accepts=False), number=3)
            self.assertEqual(M.woken(Api(no), [it], held("HOLDER_ACTIVE_NO_BOUND_REPLY"), NOW), {"W"})     # a refusal is news once
            self.assertEqual(M.woken(Api(no), [it], held(B.ORDER_DECLINED), NOW), set())
            self.assertEqual(M.woken(Api(got, no), [it], held(B.ORDER_RECEIVED), NOW), {"W"})              # taken on, then refused
            self.assertEqual(M.woken(Api(no, comment(self.receipt(it), number=4)), [it], held(B.ORDER_DECLINED), NOW), {"W"})
            self.assertEqual(M.woken(Api(no, result), [it], held(B.ORDER_DECLINED), NOW), {"W"})

    def states(self, items, receipts):
        counted = B.valid_done(items, list(receipts.values()))
        return {k: [n for n in M.ORDER_STATES if v["states"][n]["state"] == "VERIFIED"] for k, v in M.orders(items, receipts, counted).items()}

    def test_every_state_of_an_order_stands_on_its_own_evidence(self):
        it = order()
        check = {"id": "V", "blocked_by": ["W"], "runner_handler": "independent_github_readback", "runner_args": {}}
        kept = lambda i, **more: {"schema": B.RECEIPT_SCHEMA, "item_id": i["id"], "item_digest": B.item_digest(i), "run_id": 1, **more}
        waiting = kept(it, state="ATTEMPTED", cause="HOLDER_ACTIVE_NO_BOUND_REPLY", findings={})
        got = kept(it, state="ATTEMPTED", cause=B.ORDER_RECEIVED, findings={"order_receipt": {"comment_id": 5, "accepts": True}})
        done, verified = kept(it, state="DONE", cause="PEER_REPORTED_RESULT", findings={}), kept(check, state="DONE", cause="x", findings={})
        first = ["ORDER_PERSISTED"]
        self.assertEqual(self.states([it, check], {}), {"W": first})
        self.assertEqual(self.states([it, check], {"W": waiting}), {"W": first})
        self.assertEqual(self.states([it, check], {"W": got}), {"W": first + ["HOLDER_ACK_VERIFIED"]})
        self.assertEqual(self.states([it, check], {"W": {**got, "item_digest": "earlier"}}), {"W": first})
        self.assertEqual(self.states([it, check], {"W": done}), {"W": first + ["HOLDER_ACK_VERIFIED", "RESULT_RECEIVED"]})
        self.assertEqual(self.states([it, check], {"W": done, "V": verified}),
                         {"W": first + ["HOLDER_ACK_VERIFIED", "RESULT_RECEIVED", "INDEPENDENTLY_VERIFIED"]})
        no = kept(it, state="ATTEMPTED", cause=B.ORDER_DECLINED, findings={"order_receipt": {"comment_id": 6, "accepts": False}})
        self.assertEqual(self.states([it, check], {"W": no}), {"W": first})                             # read, and not acknowledged
        self.assertEqual(M.orders([it, check], {"W": no}, set())["W"]["states"]["HOLDER_ACK_VERIFIED"],
                         {"state": "NOT_VERIFIED", "basis": "DECLINED_BY_HOLDER: order receipt 6, accepts=false"})
        self.assertEqual(M.orders([it, check], {"W": waiting}, set())["W"]["states"]["HOLDER_ACK_VERIFIED"],
                         {"state": "NOT_VERIFIED", "basis": "NO_EVIDENCE_YET"})
        same = dict(check, runner_args={"peer": "claude"})              # the answering peer verifies nothing of its own
        self.assertNotIn("INDEPENDENTLY_VERIFIED", self.states([it, same], {"W": done, "V": kept(same, state="DONE")})["W"])

    def test_handing_over_starting_and_the_effect_are_never_inferred(self):
        it = order()
        states = M.orders([it], {}, {"W"})["W"]["states"]
        for name in ("DISPATCHED", "EXECUTION_STARTED", "EFFECT_VERIFIED"):
            self.assertEqual(states[name], {"state": "NOT_VERIFIED", "basis": "NO_EVIDENCE_SOURCE_IN_THIS_PROJECTION"})

    def test_a_received_order_still_counts_as_unanswered_and_its_form_is_published_beside_the_orders(self):
        self.assertIn(B.ORDER_RECEIVED, M.NO_REPLY_CAUSES)
        self.assertIn(B.ORDER_DECLINED, M.NO_REPLY_CAUSES)
        self.assertNotEqual(B.ORDER_DECLINED, B.ORDER_RECEIVED)
        published = json.loads((M.ROOT / "state/autonomy/CAPABILITY_QUERIES_V1.json").read_text(encoding="utf-8"))
        self.assertEqual(published["order_receipt"], B.order_receipt_form())
        self.assertEqual(set(self.receipt(order())), set(published["order_receipt"]["fields"]))
        self.assertTrue(all("order_receipt" not in o for o in published["operations"]))

    def test_the_owners_exception_is_narrow_and_claims_no_intrinsic_continuation(self):
        rule = json.loads((M.ROOT / "state/autonomy/AUTONOMOUS_SELF_HEALING_CONTRACT_V1.json").read_text(encoding="utf-8"))["repository_continuation"]
        exception = rule["chatgpt_bound_order_exception"]
        self.assertEqual((rule["chatgpt_role"], rule["repository_timers_allowed"]), ("READ_ONLY_STATUS_ONLY", False))
        self.assertIs(exception["proves_intrinsic_continuation"], False)
        self.assertTrue(exception["adoption_by_the_task"].startswith("NOT_VERIFIED"))
        self.assertIn("G7", exception["remaining_obligation"])
        self.assertIn("stays read-only", exception["exception"])
        self.assertTrue(any("no merge, no approval" in limit for limit in exception["limits"]))


class Repository(unittest.TestCase):
    """What the committed registry, backlog and workflow say."""

    def setUp(self):
        self.registry = json.loads(B.REGISTRY_PATH.read_text(encoding="utf-8"))
        self.items = M.all_items()
        self.orders = [i for i in self.items if "order" in (i.get("runner_args") or {})]

    def test_claude_is_a_channel_for_messages_and_evidence_and_holds_nothing_at_ionos(self):
        node = next(n for n in self.registry["nodes"] if n["id"] == "claude")
        self.assertEqual((node["authorized"], node["role"], node["not"], node["capabilities"]),
                         (True, "COMMUNICATION_AND_EVIDENCE_CHANNEL", "VERIFIED_EXECUTION_CARRIER", []))
        self.assertEqual(node["comment_channel"], {"issue": 765, "user_id": 294949349, "app": "claude", "app_id": 1236702})
        held = [b["id"] for b in self.registry["bindings"] for h in b["holders"] if h["node"] == "claude"]
        self.assertEqual(held, ["github-merge-via-integration-queue", "github-readback-report-on-765", "independent-review-report-on-765"])
        self.assertFalse([b for b in held if "ionos" in b or "linux" in b])
        self.assertFalse([q for q in B.capability_queries(self.registry) if q["peer"] == "claude"])   # nothing is assumed of it

    def test_every_order_is_published_as_awaited_and_refused_by_nothing(self):
        self.assertEqual([i["id"] for i in self.orders], ["CL1", "GATE1", "GATE2", "GATE1.1", "GATE2.1", "G5.1", "WS1", "WS1.1"])
        published = {r["id"]: r for r in B.operation_requests(self.items)}
        for it in self.orders:
            a = it["runner_args"]
            self.assertEqual(published[it["id"]]["query_sha256"], a["query_sha256"])
            self.assertEqual(published[it["id"]]["order"], a["order"])
            self.assertIsNone(B._order_refused(a, {}))
            self.assertNotIn("channel", a)      # no branch channel: only where GitHub names the app

    def test_the_first_order_asks_for_a_report_and_for_no_execution(self):
        # 29 December 2026: the first issue of CL1 ordered a merge "which the workflow token may not" do. The
        # repository merged #1037 itself (run 52442593018). An answer to it would have claimed someone else's work.
        a = next(i for i in self.items if i["id"] == "CL1")["runner_args"]
        self.assertEqual(a["binding"], "github-readback-report-on-765")
        self.assertIn("nothing is to be merged or changed", a["operation"])
        self.assertNotIn("workflow token", a["operation"])
        self.assertEqual(a["fields"], ["pull_request", "merge_commit", "head", "tree", "merged_by"])
        withdrawn = {"request_id": "CL1-20261228-01", "nonce": "75283838f3606041d3a24b31a0d2c7d3",
                     "query_sha256": "7ff51b6f0d961c2fec1f3ec86b44b54328fe399a2eb34368f4b841966120dcf5"}
        for key, value in withdrawn.items():
            self.assertNotEqual({**a, **a["order"]}[key], value, key)
        reply = {"schema": B.REPLY_SCHEMA, "binding": "github-merge-via-integration-queue", "peer": "claude", "holds": True,
                 "can_execute_in_place": True, "work_unit": "CL1", **withdrawn,
                 "result": {"pull_request": 1037, "merge_commit": "4" * 40, "head": "5" * 40, "tree": "0" * 40}}
        self.assertFalse(B._is_bound(reply, a))     # the withdrawn order is answered by nothing
        merge = next(b for b in self.registry["bindings"] if b["id"] == "github-merge-via-integration-queue")
        self.assertIn("EXPLICIT_APPROVAL_FOR", merge["why"])
        self.assertIn("#1037", merge["corrected"])
        self.assertIn("github-actions[bot]", merge["corrected"])

    def test_the_second_reading_of_the_expiry_is_bound_and_widens_no_mandate(self):
        it = next(i for i in self.items if i["id"] == "G5.1")
        a = it["runner_args"]
        self.assertEqual((a["binding"], a["not_before"]), ("github-readback-report-on-765", "2026-12-29T16:52:26Z"))
        self.assertEqual(a["later_than"], {"observed_at": a["not_before"], "token_expires_at": a["not_before"]})
        self.assertEqual({k: a["expected_result"][k] for k in ("activation", "principal_message", "credential_value_read")},
                         {"activation": "scheduled_task", "principal_message": False, "credential_value_read": False})
        for limit in ("at most one comment", "not by the Principal", "neither read, printed nor passed on", "merged or started"):
            self.assertIn(limit, a["operation"])
        self.assertIn("Der Auftrag erweitert kein Mandat", it["notes"])

    def test_independence_an_answer_is_never_the_verification_of_its_own_work(self):
        for it in self.orders:
            readers = [i for i in self.items if it["id"] in i.get("blocked_by", [])]
            self.assertTrue(readers, it["id"])
            for reader in readers:              # whoever reads an answer is never answered by the peer that gave it
                if reader.get("runner_handler") == "peer_binding_readback":
                    self.assertNotEqual(reader["runner_args"]["peer"], it["runner_args"]["peer"], reader["id"])
            if it["runner_args"].get("evidence") == B.EVIDENCE_HEAD_TREE:   # an effect on main is read back by another handler
                self.assertTrue(any(r.get("runner_handler") == "independent_github_readback" for r in readers), it["id"])

    def test_the_gate_correction_keeps_authorship_review_and_approval_apart(self):
        # Owner 29.12.2026: the exception of #1053 and #1030 must not become the regular procedure. Codex writes the
        # correction, a Claude session reviews it, the Owner approves; no step is answered by the peer of the step before.
        chain = [next(i for i in self.items if i["id"] == n) for n in ("GATE1", "GATE2", "GATE3")]
        self.assertEqual([i.get("blocked_by") for i in chain], [[], ["GATE1"], ["GATE2.1"]])   # since 30.12.: only a review without blocking findings
        self.assertEqual([(i.get("runner_args") or {}).get("peer") for i in chain], ["codex", "claude", None])
        self.assertEqual(chain[2]["capability"], "in_session")              # the approval is the Owner's; a session records it
        for order in chain[:2]:
            self.assertIn("nothing is to be merged", order["runner_args"]["operation"])
            self.assertIsNone(B._order_refused(order["runner_args"], {"registry": self.registry}))
        self.assertIn("no approval under the Owner's identity", chain[1]["runner_args"]["operation"])
        self.assertNotIn("claude", [h["node"] for b in self.registry["bindings"] if b["id"] == chain[0]["runner_args"]["binding"] for h in b["holders"]])
        before = [i["id"] for i in M.ready_items(self.items, {}, NOW, limit=None)]
        self.assertIn("GATE1", before)
        self.assertNotIn("GATE2", before)
        done = {"GATE1": {"schema": B.RECEIPT_SCHEMA, "item_id": "GATE1", "item_digest": B.item_digest(chain[0]), "state": "DONE",
                          "cause": "PEER_REPORTED_RESULT", "attempts": 1, "observed_at": M.iso(NOW), "findings": {}}}
        self.assertIn("GATE2", [i["id"] for i in M.ready_items(self.items, done, NOW, limit=None)])

    def test_a_review_with_blocking_findings_opens_a_correction_round_and_never_the_approval(self):
        """30.12.2026: GATE2 was answered with the decision CHANGES_REQUIRED and counted as done, which alone would have
        freed GATE3 (the Owner's approval) for a head nobody can approve. The round is bound as orders: the author
        corrects (GATE1.1), another cognition reviews again (GATE2.1), and only a review without blocking findings
        fulfils that order. The same for the workspace intake (WS1.1), whose review is a session's (WS2)."""
        by = {i["id"]: i for i in self.items}
        self.assertEqual([by[n]["blocked_by"] for n in ("GATE1.1", "GATE2.1", "GATE3")], [["GATE2"], ["GATE1.1"], ["GATE2.1"]])
        self.assertEqual([by[n]["runner_args"]["peer"] for n in ("GATE1", "GATE2", "GATE1.1", "GATE2.1")], ["codex", "claude", "codex", "claude"])
        self.assertEqual((by["WS1.1"]["runner_args"]["peer"], by["WS1.1"]["blocked_by"], by["WS2"]["blocked_by"]), ("codex", [], ["WS1", "WS1.1"]))
        self.assertEqual(by["WS2"]["capability"], "in_session")
        done = lambda n: {"schema": B.RECEIPT_SCHEMA, "item_id": n, "item_digest": B.item_digest(by[n]), "state": "DONE",
                          "cause": "PEER_REPORTED_RESULT", "attempts": 1, "observed_at": M.iso(NOW), "findings": {}}
        ready = lambda *names: [i["id"] for i in M.ready_items(self.items, {n: done(n) for n in names}, NOW, limit=None)]
        self.assertIn("GATE1.1", ready("GATE1", "GATE2"))                   # the answered review makes the correction executable
        self.assertNotIn("GATE2.1", ready("GATE1", "GATE2"))
        self.assertIn("GATE2.1", ready("GATE1", "GATE2", "GATE1.1"))
        review = by["GATE2.1"]["runner_args"]
        self.assertEqual(review["expected_result"], {"decision": "NO_BLOCKING_FINDINGS"})
        for order in (by["GATE1.1"], by["GATE2.1"], by["WS1.1"]):
            self.assertIn("nothing is to be merged", order["runner_args"]["operation"])
            self.assertIsNone(B._order_refused(order["runner_args"], {"registry": self.registry}))
        self.assertIn("no approval under the Owner's identity", review["operation"])
        for text in ("standing merge rule", "unless the Owner has explicitly decided otherwise", "owner_final_authority_retained"):
            self.assertIn(text, by["GATE1.1"]["runner_args"]["operation"])  # nothing the Owner did not order is taken from him
        for text in ("successor checkpoint", "ALREADY_CLAIMED", "pinned task version 2"):
            self.assertIn(text, by["WS1.1"]["runner_args"]["operation"])

        def answered(decision):
            reply = {"schema": B.REPLY_SCHEMA, "binding": review["binding"], "peer": "claude", "query_sha256": review["query_sha256"],
                     "holds": True, "can_execute_in_place": True, "evidence": "e", **review["order"],
                     "result": {"pull_request": 1073, "head": "a" * 40, "tree": "b" * 40, "decision": decision, "review_url": "u"}}
            comment = {"id": 9, "html_url": "u", "created_at": "2026-12-31T00:00:00Z", "user": {"id": review["comment_channel"]["user_id"]},
                       "performed_via_github_app": {"slug": "claude", "id": review["comment_channel"]["app_id"]},
                       "body": "```json\n" + json.dumps(reply) + "\n```"}
            return B.handle_peer_binding_readback(by["GATE2.1"], {"repository": "o/r", "peer_comments": lambda _: [comment],
                                                                  "api": lambda path: {"id": 9, "performed_via_github_app": {"slug": "claude", "id": 1236702}}})
        self.assertEqual(answered("NO_BLOCKING_FINDINGS")["state"], "DONE")
        self.assertNotEqual(answered("CHANGES_REQUIRED")["state"], "DONE")  # a finding is reported on the pull request and fulfils nothing

    def test_continuation_the_bound_answer_alone_makes_the_readback_executable(self):
        cl1 = next(i for i in self.items if i["id"] == "CL1")
        before = [i["id"] for i in M.ready_items(self.items, {}, NOW, limit=None)]
        self.assertIn("CL1", before)
        self.assertNotIn("CL2", before)
        done = {"CL1": {"schema": B.RECEIPT_SCHEMA, "item_id": "CL1", "item_digest": B.item_digest(cl1), "state": "DONE",
                        "cause": "PEER_REPORTED_RESULT", "attempts": 1, "observed_at": M.iso(NOW), "findings": {}}}
        self.assertIn("CL2", [i["id"] for i in M.ready_items(self.items, done, NOW, limit=None)])

    def test_the_answer_event_wakes_the_executor_for_each_declared_channel(self):
        text = (M.ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        claude = ("(github.event.comment.user.id == 294949349 && github.event.comment.performed_via_github_app.id == 1236702"
                  " && contains(github.event.comment.body, 'qikvrt_capability_reply_v1'))")
        self.assertEqual(text.count(claude), 2)     # the job, and the queue that other comments must not occupy
        self.assertEqual(text.count("github.event.comment.user.id == 371222110 || " + claude), 2)
        workflow = yaml.safe_load(text)
        self.assertEqual(workflow[True]["issue_comment"], {"types": ["created", "edited"]})
        self.assertNotIn("schedule", workflow[True])


if __name__ == "__main__":
    unittest.main()
