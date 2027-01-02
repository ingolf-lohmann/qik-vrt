#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the repository-native read-only backlog executor."""
import importlib.util
import json
import pathlib
import re
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("qikvrt_backlog_executor", ROOT / "tools" / "qikvrt_backlog_executor.py")
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)


def I(id, capability="needs_cross_client_tool", handler="independent_github_readback", gate="none",
      authorization="granted", status="open", prio=1, blocked_by=None, args=None):
    item = {"id": id, "title": id, "priority": prio, "status": status, "authorization": authorization,
            "capability": capability, "gate": gate, "blocked_by": blocked_by or []}
    if handler:
        item["runner_handler"] = handler
    item["runner_args"] = args if args is not None else {"pull_requests": [1]}
    return item


class FakeAPI:
    def __init__(self, ok=True):
        self.ok, self.calls = ok, []

    def __call__(self, path):
        self.calls.append(path)
        if "/pulls/" in path:
            return {"merged": True, "merge_commit_sha": "m" * 40, "head": {"sha": "h" * 40}}
        if path.endswith("m" * 40):
            return {"tree": {"sha": "t" * 40}, "parents": [{"sha": "b" * 40}, {"sha": "h" * 40}]}
        return {"tree": {"sha": ("t" if self.ok else "x") * 40}}


def ctx(api=None, probe=None):
    c = {"repository": "o/r", "run_id": "1", "main_sha": "s" * 40, "api": api or FakeAPI(),
         "dig": lambda name, rtype: [], "http_probe": lambda host: {"host": host, "http80_status": 200},
         "origin_direct": lambda host: {"host": host, "addresses": [], "results": [], "all_valid": False}}
    if probe:
        c["probe"] = probe
    return c


class Loop(unittest.TestCase):
    def test_after_one_item_the_next_is_fetched_by_itself(self):
        items = [I("B", prio=2), I("A", prio=1), I("C", prio=3, blocked_by=["A"])]
        new = X.run_loop(items, [], ctx())
        self.assertEqual([r["item_id"] for r in new], ["A", "B", "C"])
        self.assertTrue(all(r["state"] == "DONE" for r in new))

    def test_carried_receipt_completes_item_and_unblocks_dependents(self):
        items = [I("A"), I("C", blocked_by=["A"])]
        first = X.run_loop(items[:1], [], ctx())
        new = X.run_loop(items, first, ctx())
        self.assertEqual([r["item_id"] for r in new], ["C"])

    def test_edited_item_voids_its_receipt(self):
        a = I("A"); first = X.run_loop([a], [], ctx())
        edited = dict(a, runner_args={"pull_requests": [2]})
        self.assertEqual(X.valid_done([edited], first), set())
        self.assertEqual([r["item_id"] for r in X.run_loop([edited], first, ctx())], ["A"])

    def test_attempted_never_completes_and_loop_moves_on(self):
        items = [I("A", prio=1), I("B", prio=2), I("C", blocked_by=["A"])]
        new = X.run_loop(items, [], ctx(api=FakeAPI(ok=False)))
        self.assertEqual([(r["item_id"], r["state"]) for r in new], [("A", "ATTEMPTED"), ("B", "ATTEMPTED")])

    # Progress invariant (Owner 27.12.2026): Blocked(o) never implies Blocked(Mega ST).
    def test_attempted_item_goes_behind_untried_ones_and_is_still_retried(self):
        items = [I("A", prio=1), I("B", prio=2)]
        first = X.run_loop(items[:1], [], ctx(api=FakeAPI(ok=False)))
        self.assertEqual(first[0]["state"], "ATTEMPTED")
        new = X.run_loop(items, first, ctx())
        self.assertEqual([r["item_id"] for r in new], ["B", "A"])

    def test_many_blocked_items_cannot_starve_a_ready_one(self):
        blocked = [I(f"A{i:02d}", prio=i) for i in range(X.MAX_ITEMS_PER_RUN + 2)]
        carried = X.run_loop(blocked, [], ctx(api=FakeAPI(ok=False)), limit=len(blocked))
        fresh = I("Z", prio=999)
        new = X.run_loop(blocked + [fresh], carried, ctx(api=FakeAPI(ok=False)))
        self.assertEqual(new[0]["item_id"], "Z")
        self.assertEqual(len(new), X.MAX_ITEMS_PER_RUN)

    def test_edited_attempted_item_counts_as_untried(self):
        a = I("A", prio=1); first = X.run_loop([a], [], ctx(api=FakeAPI(ok=False)))
        edited = dict(a, runner_args={"pull_requests": [2]})
        new = X.run_loop([edited, I("B", prio=2)], first, ctx())
        self.assertEqual([r["item_id"] for r in new], ["A", "B"])

    def test_dependents_of_a_blocked_item_stay_blocked(self):
        items = [I("A", prio=1), I("C", prio=0, blocked_by=["A"]), I("B", prio=2)]
        new = X.run_loop(items, [], ctx(api=FakeAPI(ok=False)))
        self.assertNotIn("C", [r["item_id"] for r in new])

    def test_capability_becoming_available_resumes_the_item(self):
        held = I("H", capability="needs_host")
        self.assertEqual(X.run_loop([held], [], ctx()), [])
        resumed = dict(held, capability="needs_megast")
        self.assertEqual([r["item_id"] for r in X.run_loop([resumed], [], ctx())], ["H"])

    def test_handler_fault_is_attempted_not_done(self):
        def boom(path): raise RuntimeError("network")
        new = X.run_loop([I("A")], [], ctx(api=boom))
        self.assertEqual((new[0]["state"], new[0]["cause"]), ("ATTEMPTED", "HANDLER_FAULT"))

    def test_gates_owner_decisions_session_items_and_unknown_handlers_are_never_run(self):
        items = [I("G", gate="human_production"), I("D", authorization="owner_decision_required"),
                 I("S", capability="in_session"), I("H", capability="needs_host"),
                 I("U", handler="rm_rf"), I("N", handler=None)]
        api = FakeAPI()
        self.assertEqual(X.run_loop(items, [], ctx(api=api)), [])
        self.assertEqual(api.calls, [])

    def test_loop_is_bounded(self):
        items = [I(f"A{i:02d}", prio=i) for i in range(30)]
        self.assertEqual(len(X.run_loop(items, [], ctx())), X.MAX_ITEMS_PER_RUN)

    def test_foreign_or_malformed_receipts_do_not_complete(self):
        a = I("A")
        forged = [{"schema": "other", "item_id": "A", "item_digest": X.item_digest(a), "state": "DONE"},
                  {"schema": X.RECEIPT_SCHEMA, "item_id": "A", "item_digest": "0" * 64, "state": "DONE"}]
        self.assertEqual(X.valid_done([a], forged), set())


class Origin(unittest.TestCase):
    def test_classification(self):
        cf = {"server": "cloudflare"}
        self.assertEqual(X.classify_origin([dict(cf, http_status=525)]),
                         ("DONE", "CLOUDFLARE_EDGE_TO_ORIGIN_TLS_HANDSHAKE_FAILED"))
        self.assertEqual(X.classify_origin([dict(cf, http_status=200)]), ("DONE", "NO_FAULT_ORIGIN_SERVES"))
        self.assertEqual(X.classify_origin([dict(cf, http_status=530)])[1], "CLOUDFLARE_ORIGIN_DNS_ERROR")
        self.assertEqual(X.classify_origin([{"http_error": "timeout"}]), ("ATTEMPTED", "NOT_LOCALIZED"))
        self.assertEqual(X.classify_origin([{"server": "nginx", "http_status": 525}]), ("ATTEMPTED", "NOT_LOCALIZED"))
        # Observed in run 51248618215 from the un-proxied runner (IONOS host, no CDN).
        alert = {"addresses": ["217.160.0.52"], "edge_tls_error":
                 "SSLError: [SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error (_ssl.c:1000)"}
        self.assertEqual(X.classify_origin([alert, dict(alert)]), ("DONE", "ORIGIN_HOST_REJECTS_TLS_FOR_HOSTNAME"))
        self.assertEqual(X.classify_origin([alert, {"addresses": ["x"], "edge_tls_error": "timeout"}]),
                         ("ATTEMPTED", "NOT_LOCALIZED"))
        self.assertEqual(X.classify_origin([{"edge_tls_error": alert["edge_tls_error"]}]), ("ATTEMPTED", "NOT_LOCALIZED"))

    def test_handler_uses_declared_hosts_only(self):
        seen = []
        def probe(host):
            seen.append(host); return {"host": host, "http_status": 525, "server": "cloudflare"}
        item = I("O1", capability="needs_unproxied_vantage", handler="origin_tls_diagnosis",
                 args={"hosts": ["example.test"]})
        new = X.run_loop([item], [], ctx(probe=probe))
        self.assertEqual(seen, ["example.test"])
        self.assertEqual(new[0]["cause"], "CLOUDFLARE_EDGE_TO_ORIGIN_TLS_HANDSHAKE_FAILED")

    def test_endpoint_cert_valid_but_origin_unbound_is_not_done(self):
        item = I("O1", capability="needs_unproxied_vantage", handler="origin_tls_diagnosis",
                 args={"hosts": ["example.test"]})
        c = ctx(probe=lambda h: {"host": h, "edge_tls_error": "TLSV1_UNRECOGNIZED_NAME", "addresses": ["203.0.113.9"]})
        c["origin_direct"] = lambda h: {"host": h, "addresses": ["203.0.113.9"],
                                        "results": [{"address": "203.0.113.9", "valid": True, "not_after": "Jan 1 2027"}],
                                        "all_valid": True}
        new = X.run_loop([item], [], c)  # valid cert, no provider binding attestation
        self.assertEqual((new[0]["state"], new[0]["cause"]),
                         ("ATTEMPTED", "ENDPOINT_HOSTNAME_CERT_VALID_ORIGIN_UNBOUND"))
        self.assertFalse(new[0]["findings"]["origin_identity_bound"])

    @classmethod
    def setUpClass(cls):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
        cls._sk = Ed25519PrivateKey.generate()
        cls.PUB = cls._sk.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

    def _attest(self, **overrides):
        att = {"verified": True, "issuer": "ionos", "key_id": "k1", "resource": "vps-42",
               "addresses": ["203.0.113.9"], "host": "example.test", "obligation": "O1",
               "not_before": "2026-01-01T00:00:00Z", "not_after": "2027-01-01T00:00:00Z"}
        att.update(overrides)
        att["signature"] = self._sk.sign(X.attest_signing_payload(att)).hex()  # Ed25519 by the issuer's private key
        return att

    def _run_with_binding(self, binding):
        item = I("O1", capability="needs_unproxied_vantage", handler="origin_tls_diagnosis",
                 args={"hosts": ["example.test"]})
        c = ctx(probe=lambda h: {"host": h, "edge_tls_error": "TLSV1_UNRECOGNIZED_NAME", "addresses": ["203.0.113.9"]})
        c["origin_direct"] = lambda h: {"host": h, "addresses": ["203.0.113.9"],
                                        "results": [{"address": "203.0.113.9", "valid": True}], "all_valid": True}
        c["origin_binding"] = binding
        c["origin_trust"] = {"k1": self.PUB}
        c["now"] = __import__("datetime").datetime(2026, 6, 1, tzinfo=__import__("datetime").timezone.utc)
        return X.run_loop([item], [], c)[0]

    def test_fully_verified_attestation_promotes_to_done(self):
        new = self._run_with_binding(self._attest())
        self.assertEqual((new["state"], new["cause"]), ("DONE", "ORIGIN_DIRECT_TLS_VALID_AND_BOUND"))
        self.assertTrue(new["findings"]["origin_identity_bound"])
        self.assertEqual(new["findings"]["origin_binding_reason"], "ORIGIN_BINDING_VERIFIED")

    def test_attestation_fails_closed_per_defect(self):
        import datetime as _dt
        cases = {
            "ATTEST_SIGNATURE_INVALID": {**self._attest(), "signature": "deadbeef"},
            "ATTEST_CAUSAL_BINDING_MISMATCH": self._attest(obligation="O9"),
            "ATTEST_EXPIRED_OR_NOT_YET_VALID": self._attest(not_after="2026-02-01T00:00:00Z"),
            "ATTEST_FIELDS_MISSING": {k: v for k, v in self._attest().items() if k != "resource"},
            "ATTEST_NOT_ASSERTED_VERIFIED": self._attest(verified=False),
        }
        for expected, binding in cases.items():
            new = self._run_with_binding(binding)
            self.assertEqual((new["state"], new["cause"]),
                             ("ATTEMPTED", "ENDPOINT_HOSTNAME_CERT_VALID_ORIGIN_UNBOUND"), expected)
            self.assertEqual(new["findings"]["origin_binding_reason"], expected)

    def test_no_trust_root_fails_closed(self):
        # a valid attest but no reachable trust root (producer) -> not a closed chain
        item = I("O1", capability="needs_unproxied_vantage", handler="origin_tls_diagnosis",
                 args={"hosts": ["example.test"]})
        c = ctx(probe=lambda h: {"host": h, "edge_tls_error": "TLSV1_UNRECOGNIZED_NAME", "addresses": ["203.0.113.9"]})
        c["origin_direct"] = lambda h: {"host": h, "addresses": ["203.0.113.9"],
                                        "results": [{"address": "203.0.113.9", "valid": True}], "all_valid": True}
        c["origin_binding"] = self._attest()  # no origin_trust in ctx
        # The attest of the fixture is valid during 2026. Without a fixed time this test read the clock of
        # the run and answered "expired" from 1 January 2027 on: every suite went red with the year.
        c["now"] = __import__("datetime").datetime(2026, 6, 1, tzinfo=__import__("datetime").timezone.utc)
        new = X.run_loop([item], [], c)[0]
        self.assertEqual(new["findings"]["origin_binding_reason"], "ATTEST_ISSUER_UNTRUSTED_OR_NO_TRUST_ROOT")
        self.assertEqual(new["state"], "ATTEMPTED")

    def test_no_test_of_the_origin_binding_reads_the_clock_of_the_run(self):
        # Every verdict on an attest has to be the same on any day: its time is handed over, never taken from
        # the run. Without an attest no window is judged.
        verify, handed = X.verify_origin_binding, []

        def watched(binding, origin_direct, host, obligation, trust, now=None):
            if isinstance(binding, dict):
                handed.append(now)
            return verify(binding, origin_direct, host, obligation, trust, now)
        X.verify_origin_binding = watched
        try:
            for name in [n for n in dir(self) if n.startswith("test_") and n != self._testMethodName]:
                getattr(self, name)()
        finally:
            X.verify_origin_binding = verify
        self.assertTrue(handed)
        self.assertNotIn(None, handed)

    def test_address_coverage_incomplete_fails_closed(self):
        ok, reason = X.verify_origin_binding(self._attest(), [{"addresses": ["203.0.113.9", "203.0.113.10"]}],
                                             "example.test", "O1", {"k1": self.PUB},
                                             __import__("datetime").datetime(2026, 6, 1, tzinfo=__import__("datetime").timezone.utc))
        self.assertEqual((ok, reason), (False, "ATTEST_ADDRESS_COVERAGE_INCOMPLETE"))


class NodeReadback(unittest.TestCase):
    NODES = {"AUTHORITY": "a/qik-vrt", "MIRROR": "b/qik-vrt"}

    def http(self, table):
        def get(path, token):
            repo = "/".join(path.split("/")[1:3])
            mode = table[repo][1 if token else 0]
            if mode != 200:
                return mode, None
            rid = 1 if repo.startswith("a/") else 2
            if path == f"repos/{repo}":
                return 200, {"id": rid, "private": False, "default_branch": "main"}
            if "/git/ref/" in path:
                return 200, {"object": {"sha": f"{rid}" * 40}}
            return 200, {"tree": {"sha": f"{rid}" * 40}}
        return get

    def run_with(self, table):
        item = I("O7", capability="needs_unproxied_vantage", handler="node_readback", args={})
        return X.run_loop([item], [], dict(ctx(), nodes=self.NODES, http=self.http(table)))[0]

    def test_equally_named_nodes_are_bound_by_owner_and_id(self):
        r = self.run_with({"a/qik-vrt": (200, 200), "b/qik-vrt": (200, 200)})
        self.assertEqual((r["state"], r["cause"]), ("DONE", "ALL_REGISTERED_NODES_OBSERVED"))
        self.assertEqual(r["findings"]["identities"], [["github.com", "a/qik-vrt", 1], ["github.com", "b/qik-vrt", 2]])

    def test_unreadable_mirror_is_attempted_with_both_client_statuses(self):
        r = self.run_with({"a/qik-vrt": (200, 200), "b/qik-vrt": (404, 404)})
        self.assertEqual(r["state"], "ATTEMPTED")
        self.assertEqual(r["cause"], "NODE_UNREADABLE MIRROR:anonymous=404,vantage_token=404")

    def test_private_node_readable_only_with_token_counts(self):
        r = self.run_with({"a/qik-vrt": (200, 200), "b/qik-vrt": (404, 200)})
        self.assertEqual(r["state"], "DONE")

    def test_real_registry_is_discovered(self):
        # Owner 26.12.2026: Goldkelch/qik-vrt is recorded as failed (rule of 16.10.2026); its role stays as history.
        self.assertEqual(set(X.registered_nodes(ROOT)), {"AUTHORITY"})
        failed = X.failed_nodes(ROOT)
        self.assertEqual(set(failed), {"MIRROR"})
        self.assertEqual(failed["MIRROR"]["repository"], "Goldkelch/qik-vrt")
        self.assertTrue(failed["MIRROR"]["evidence"])

    def test_a_failed_node_is_reported_not_read(self):
        table = {"a/qik-vrt": (200, 200)}
        item = I("O7", capability="needs_unproxied_vantage", handler="node_readback", args={})
        failed = {"MIRROR": {"repository": "b/qik-vrt", "since": "2026-10-15", "evidence": ["404 everywhere"]}}
        r = X.run_loop([item], [], dict(ctx(), nodes={"AUTHORITY": "a/qik-vrt"}, failed_nodes=failed, http=self.http(table)))[0]
        self.assertEqual((r["state"], r["cause"]), ("DONE", "ALL_REGISTERED_NODES_OBSERVED"))
        self.assertEqual(r["findings"]["failed_nodes"], failed)

    def test_a_failure_mark_without_evidence_does_not_retire_a_node(self):
        import json as _json, tempfile, shutil
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for rel in ("tools/qikvrt_workflow_executor.py", "policy/CANONICAL_UPSTREAM_REMOTE_V1.json"):
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy(ROOT / rel, tmp / rel)
        policy = _json.loads((tmp / "policy/CANONICAL_UPSTREAM_REMOTE_V1.json").read_text())
        policy["mirror"]["failure_evidence"] = []
        (tmp / "policy/CANONICAL_UPSTREAM_REMOTE_V1.json").write_text(_json.dumps(policy))
        self.assertEqual(X.failed_nodes(tmp), {})
        self.assertIn("MIRROR", X.registered_nodes(tmp))


class Wiring(unittest.TestCase):
    def test_real_backlog_binds_runner_items(self):
        items = X.selector.load(str(ROOT / "docs" / "QIKVRT_BACKLOG.json"))
        ix = {it["id"]: it for it in items}
        self.assertTrue(X.runner_executable(ix["O1"]))
        self.assertTrue(X.runner_executable(ix["O4"]))
        self.assertFalse(X.runner_executable(ix["O3"]))

    def test_handlers_have_no_write_right_and_events_wake_the_workflow(self):
        wf = (ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text()
        perms = wf.split("permissions:", 1)[1].split("\n\n", 1)[0]
        self.assertNotIn("write", perms)
        jobs = dict(re.findall(r"(?ms)^  ([a-z]+):\n(.*?)(?=^  [a-z]+:\n|\Z)", wf.split("\njobs:\n", 1)[1]))
        self.assertEqual(list(jobs), ["claim", "execute", "verify", "release", "manage"])
        # The no-op group is exactly the complement of the job condition.
        peer = ("(github.event.issue.number == 765 && (github.event.comment.user.id == 371222110 || "
                "(github.event.comment.user.id == 294949349 && github.event.comment.performed_via_github_app.id == 1236702 "
                "&& contains(github.event.comment.body, 'qikvrt_capability_reply_v1'))))")
        self.assertIn("${{ (github.event_name == 'issue_comment' && !" + peer + ") && format('-noop-{0}', github.run_id) || '' }}", wf)
        self.assertIn("      github.event_name != 'issue_comment'\n      || " + peer + "\n", jobs["claim"])
        successor = jobs["release"].split("- name: Start the successor", 1)[1]
        self.assertIn("if: ${{ !cancelled() && steps.release.outputs.successor == 'true' }}", successor)
        # The copy for readers is written after the decision and after the release, and never stops admitted work.
        self.assertIn("continue-on-error: true", jobs["claim"].split("- name: Publish the decision", 1)[1])
        self.assertLess(jobs["claim"].index("executor.py claim"), jobs["claim"].index("executor.py publish"))
        self.assertIn("executor.py publish", jobs["manage"])
        self.assertEqual(wf.count("executor.py publish"), 2)
        self.assertEqual(wf.count("/dispatches"), 2)  # the sentinel and the successor
        for name in ("execute", "verify"):  # the only jobs that run handlers
            self.assertNotIn("write", jobs[name].split("permissions:", 1)[1].split("outputs:", 1)[0])
        self.assertNotRegex(wf, r"(?m)^\s*(?:-\s*)?(?:schedule|cron):")
        # Owner, 28.12.2026: events, no clock -- neither its own nor that of another workflow.
        self.assertNotIn("workflow_run", wf)
        self.assertIn("  push:\n    branches: [main]\n\n", wf)
        self.assertIn("persist-credentials: false", wf)
        for use in re.findall(r"uses: (\S+)", wf):
            self.assertRegex(use, r"@[0-9a-f]{40}$")

    def test_cli_writes_carry_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / "b.json").write_text(json.dumps({"schema": "qikvrt_backlog_v1", "items": [I("A", handler=None)]}))
            self.assertEqual(X.main(["--backlog", str(p / "b.json"), "--output", str(p / "out")]), 0)
            carry = json.loads((p / "out/receipts.json").read_text())
            self.assertEqual(carry, {"schema": X.CARRY_SCHEMA, "receipts": []})
            self.assertEqual(X.load_carry(p / "out/receipts.json"), [])

class OriginObservation(unittest.TestCase):
    """Owner 25.12.2026: in observe mode a finished diagnosis is not a reachable origin."""

    def run_handler(self, args, valid):
        from tools import qikvrt_backlog_executor as X
        ctx = {"probe": lambda h: {"host": h, "status": 525}, "dig": lambda h, t: ["217.160.0.52"] if t == "A" else [],
               "origin_direct": lambda h: {"host": h, "all_valid": valid},
               "http_probe": lambda h: {"host": h, "status": 200}, "origin_binding": None}
        return X.handle_origin_tls_diagnosis({"id": "N1", "runner_args": args}, ctx)

    def test_observation_stays_open_while_the_origin_is_not_bound(self):
        self.assertEqual(self.run_handler({"hosts": ["raumzeitterminal.de"], "observe": True}, False)["state"],
                         "ATTEMPTED")
        self.assertEqual(self.run_handler({"hosts": ["raumzeitterminal.de"], "observe": True}, True)["state"],
                         "ATTEMPTED")                       # valid TLS but unbound is still not done


from tools import qikvrt_backlog_executor as EX  # noqa: E402


class ReleaseReadback(unittest.TestCase):
    ITEM = {"id": "REL", "runner_handler": "release_readback",
            "runner_args": {"tag": "v1", "commit": "c" * 40, "tree": "d" * 40}}

    def run_with(self, *, release=True, draft=False, commit="c" * 40, tree="d" * 40, annotated=False, ref=True, fail=None):
        calls = []

        def api(path):
            calls.append(path)
            if fail:
                raise RuntimeError(f"gh api: HTTP {fail}")
            if "/releases/tags/" in path and release:
                return {"id": 5, "draft": draft, "html_url": "u"}
            if "/git/ref/tags/" in path and ref:
                return {"object": {"type": "tag" if annotated else "commit", "sha": "a" * 40 if annotated else commit}}
            if "/git/tags/" in path:
                return {"object": {"type": "commit", "sha": commit}}
            if "/git/commits/" in path:
                return {"tree": {"sha": tree}}
            raise RuntimeError("gh api: HTTP 404")
        ctx = {"repository": "o/r", "api": api}
        return EX.handle_release_readback(self.ITEM, ctx), ctx

    def test_only_a_public_release_at_the_exact_commit_and_tree_is_done(self):
        for annotated in (False, True):
            result, ctx = self.run_with(annotated=annotated)
            self.assertEqual((result["state"], result["cause"]), ("DONE", "RELEASE_PUBLISHED_AT_QUALIFIED_COMMIT"))
            self.assertTrue(EX.reobserve(self.ITEM, result, ctx)["same"])
        for case in ({"release": False}, {"draft": True}, {"release": False, "ref": False}):
            self.assertEqual(self.run_with(**case)[0]["cause"], "RELEASE_NOT_PUBLISHED")
        for case in ({"commit": "e" * 40}, {"tree": "e" * 40}):
            self.assertEqual(self.run_with(**case)[0]["cause"], "RELEASE_SUBJECT_MISMATCH")

    def test_a_wrong_description_is_named_and_does_not_touch_the_plain_obligation(self):
        item = dict(self.ITEM, runner_args=dict(self.ITEM["runner_args"], description_names="notes.md"))
        for body, cause in ((None, "RELEASE_DESCRIPTION_MISMATCH"), ("chat", "RELEASE_DESCRIPTION_MISMATCH"),
                            ("see notes.md", "RELEASE_PUBLISHED_AT_QUALIFIED_COMMIT")):
            def api(path):
                if "/releases/tags/" in path:
                    return {"id": 5, "draft": False, "body": body}
                return {"object": {"type": "commit", "sha": "c" * 40}} if "/ref/" in path else {"tree": {"sha": "d" * 40}}
            ctx = {"repository": "o/r", "api": api}
            self.assertEqual(EX.handle_release_readback(item, ctx)["cause"], cause)
            self.assertEqual(EX.handle_release_readback(self.ITEM, ctx)["state"], "DONE")

    def test_quota_is_not_absence(self):
        with self.assertRaises(RuntimeError):
            self.run_with(fail=403)


class ExecutorAfterBotMerge(unittest.TestCase):
    """Owner 26.12.2026 06:48: a merge by the repository itself wakes the existing executor."""

    def test_only_a_real_merge_wakes_the_executor_and_names_no_step(self):
        text = (ROOT / ".github/workflows/qikvrt_auto_merge.yml").read_text(encoding="utf-8")
        steps = [s for s in text.split("      - name: ") if "qikvrt_backlog_executor.yml/dispatches" in s]
        self.assertEqual(len(steps), 1)
        # Besides its own merge, only a merge of the repository whose wake an ended run took along (28.12.2026):
        # read from the repository by the merge step, once per main (tests.test_qikvrt_auto_merge.Debt).
        # Third: only the test of main is owed. The step then reads main again and wakes only a main that replaced
        # the one the merge step had read; the same main is never woken twice.
        self.assertIn("if: ${{ !cancelled() && (steps.merge.outputs.merged == 'true' || steps.merge.outputs.owed_executor == 'true' "
                      "|| steps.merge.outputs.owed_ci == 'true') }}", steps[0])
        self.assertIn('if [ "$now" = "$OWED_MAIN" ]; then echo "main is still $now: it was woken before, only its test is owed"; exit 0; fi',
                      steps[0])
        self.assertEqual(steps[0].count("/dispatches"), 1)
        tool = (ROOT / "tools/qikvrt_auto_merge.py").read_text(encoding="utf-8")
        self.assertEqual((tool.count("/dispatches"), tool.count('"POST"')), (1, 1))   # the tool sends one request, to its gate
        self.assertIn('call("POST", "actions/workflows/qikvrt_required_review_gate.yml/dispatches"', tool)
        self.assertIn("-f ref=main", steps[0])
        self.assertEqual(re.findall(r"inputs\[(\w+)\]", steps[0]), ["origin"])
        self.assertGreater(text.index("qikvrt_backlog_executor.yml/dispatches"), text.index("qikvrt_auto_merge.py execute"))
        self.assertNotIn("schedule:", text)
        executor = (ROOT / ".github/workflows/qikvrt_backlog_executor.yml").read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:\n    inputs:\n      origin:", executor)
        self.assertIn("cancel-in-progress: false", executor)   # a running owner is never displaced


class AddressProbe(unittest.TestCase):
    """Owner 26.12.2026 13:03: measure the presumed VPS address directly; reachability is not identity."""

    def run_probe(self, p80, p443):
        item = {"id": "N2", "runner_args": {"host": "raumzeitterminal.de", "addresses": ["217.160.163.62"]}}
        return EX.handle_address_probe(item, {"http80_probe": lambda a, h: p80,
                                                    "sni_probe": lambda a, h: dict(p443, address=a)})

    def test_valid_tls_is_measured_not_identity(self):
        out = self.run_probe({"http_status_line": "HTTP/1.1 308"}, {"tls": {"valid_for_host": True}})
        self.assertEqual((out["state"], out["cause"]), ("DONE", "ADDRESS_SERVES_VALID_TLS_FOR_HOST"))
        self.assertIs(out["findings"]["identity_proof"], False)

    def test_reachable_without_tls_and_unreachable_are_distinct(self):
        self.assertEqual(self.run_probe({"http_status_line": "HTTP/1.1 200"}, {"tls_error": "SSLError"})["cause"],
                         "ADDRESS_REACHABLE_WITHOUT_VALID_TLS_FOR_HOST")
        self.assertEqual(self.run_probe({"error": "TimeoutError"}, {"tls_error": "TimeoutError"})["cause"],
                         "ADDRESS_UNREACHABLE")

    def test_the_obligation_is_declared_for_the_runner(self):
        item = next(i for i in EX.selector.load(str(EX.ROOT / "docs/QIKVRT_BACKLOG.json")) if i["id"] == "N2")
        self.assertTrue(EX.runner_executable(item))
        self.assertEqual(item["runner_args"]["addresses"], ["217.160.163.62"])


if __name__ == "__main__":
    unittest.main()
