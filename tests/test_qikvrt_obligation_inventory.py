# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Isolated tests of the derived canonical obligation inventory (no network, no writes)."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_obligation_inventory as inv  # noqa: E402


def pr(n, title, state="closed", merged=False, body="", ref=None, created="2026-12-01T00:00:00Z"):
    return {"number": n, "title": title, "body": body, "created_at": created, "state": state,
            "merged_at": "2026-12-02T00:00:00Z" if merged else None, "head_ref": ref or f"b/{n}", "draft": False}


def snapshot():
    return {
        "schema": inv.SNAPSHOT_SCHEMA, "repository": "o/r", "main_head": "a" * 40, "collected_at": "x",
        "backlog": [
            {"id": "A1", "title": "done without evidence", "status": "done", "notes": "", "capability": "in_session",
             "gate": "none", "blocked_by": []},
            {"id": "A3", "title": "time dimension", "status": "open", "notes": "implemented in #10 and #11",
             "capability": "in_session", "gate": "none", "blocked_by": []},
            {"id": "E1", "title": "run programs", "status": "open", "notes": "", "capability": "needs_megast",
             "gate": "none", "blocked_by": []},
            {"id": "O1", "title": "locate TLS fault", "status": "open", "notes": "", "capability": "needs_host",
             "gate": "none", "blocked_by": []},
            {"id": "O2", "title": "fix TLS", "status": "open", "notes": "", "capability": "needs_host",
             "gate": "none", "blocked_by": ["O1"]},
        ],
        "issues": [{"number": 5, "title": "bug", "body": "", "created_at": "2026-11-01T00:00:00Z", "state": "open"}],
        "pulls": [
            pr(10, "feat: base clock", merged=True),
            pr(11, "feat: stamps", merged=True),
            pr(12, "recovery: qualified revert of #11", merged=True),
            pr(20, "fix(storm): guard", state="closed"),
            pr(21, "fix(storm): guard (v2)", state="open", body="successor of #20"),
            pr(22, "fix(storm): guard", state="open"),
            pr(30, "Evidence handoff #5", state="open", ref="issue-agent/5"),
            pr(40, "unrelated", state="open", body="see #22 for context"),
        ],
        "executor": {"phase": "CLAIMED", "holder": {"run_id": 1}, "unit": {"items": {"E1": "d"}},
                     "receipts": {"E1": {"state": "DONE"}}},
        "admitted_capabilities": ["in_session", "needs_megast"],
    }


def by_anchor(inventory, anchor):
    return next(o for o in inventory["obligations"] if o["anchor"] == anchor)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.inv = inv.derive(snapshot())

    def test_derivation_is_deterministic_and_digest_bound(self):
        again = inv.derive(copy.deepcopy(snapshot()))
        self.assertEqual(inv.canon(again), inv.canon(self.inv))
        changed = snapshot()
        changed["pulls"][-1]["title"] = "other"
        self.assertNotEqual(inv.derive(changed)["semantic_digest"], self.inv["semantic_digest"])

    def test_supersession_joins_but_title_equality_is_only_a_candidate(self):
        ob = by_anchor(self.inv, "pr:20")
        self.assertEqual(ob["carriers"], ["pr:20", "pr:21"])
        self.assertEqual({e[2] for e in ob["equivalence"]}, {"R3_SUPERSESSION"})
        self.assertEqual(ob["equivalence"][0][3], "DIRECTED_SUCCESSION")
        self.assertEqual(ob["equivalence_candidates"], [["pr:20", "pr:22", "R4_DUPLICATE_TITLE"]])
        self.assertEqual(by_anchor(self.inv, "pr:22")["carriers"], ["pr:22"])   # not merged

    def test_no_transitive_false_merge_through_equal_titles(self):
        snap = snapshot()
        snap["pulls"] += [pr(50, "fix(storm): guard", state="open", body="different root cause, other node")]
        out = inv.derive(snap)
        groups = [o["carriers"] for o in out["obligations"] if any(c in o["carriers"] for c in ("pr:22", "pr:50"))]
        self.assertEqual(sorted(groups), [["pr:22"], ["pr:50"]])

    def test_plain_mention_is_a_dependency_not_an_equivalence(self):
        ob = by_anchor(self.inv, "pr:40")
        self.assertEqual(ob["carriers"], ["pr:40"])
        self.assertEqual(ob["depends_on"], [by_anchor(self.inv, "pr:22")["identity"]])

    def test_issue_handoff_branch_joins_the_issue_and_issue_is_anchor(self):
        ob = by_anchor(self.inv, "issue:5")
        self.assertEqual(ob["carriers"], ["issue:5", "pr:30"])

    def test_backlog_anchor_precedence_and_stable_identity(self):
        ob = by_anchor(self.inv, "backlog:A3")
        self.assertEqual(ob["identity"], "obl:" + inv.hashlib.sha256(b"backlog:A3").hexdigest()[:16])
        self.assertIn("pr:10", ob["carriers"])

    def test_revert_removes_implementation_evidence(self):
        ob = by_anchor(self.inv, "backlog:A3")
        self.assertEqual(ob["reverted_carriers"], ["pr:11"])
        self.assertEqual(ob["derived_status"], "IMPLEMENTED_UNVERIFIED")      # pr:10 still stands
        only_reverted = snapshot()
        only_reverted["backlog"][1]["notes"] = "implemented in #11"
        ob2 = by_anchor(inv.derive(only_reverted), "backlog:A3")
        self.assertEqual(ob2["derived_status"], "OPEN")                       # revert is not implementation

    def test_status_is_derived_from_evidence_not_copied(self):
        self.assertEqual(by_anchor(self.inv, "backlog:E1")["derived_status"], "EXECUTOR_RECEIPT_DONE")
        self.assertFalse(by_anchor(self.inv, "backlog:E1")["status_consistent"])
        a1 = by_anchor(self.inv, "backlog:A1")
        self.assertEqual((a1["derived_status"], a1["status_consistent"]),
                         ("MAINTAINED_DONE_WITHOUT_EVIDENCE", False))
        self.assertEqual(self.inv["kpis"]["verified"], 0)                     # never derived here

    def test_merge_is_never_verification(self):
        for ob in self.inv["obligations"]:
            self.assertNotEqual(ob["derived_status"], "VERIFIED")
            self.assertIsNone(ob["independent_verification"])

    def test_claim_comes_only_from_the_executor_control_state(self):
        self.assertEqual(by_anchor(self.inv, "backlog:E1")["claim"]["holder"], {"run_id": 1})
        released = snapshot()
        released["executor"]["phase"] = "RELEASED"
        self.assertIsNone(by_anchor(inv.derive(released), "backlog:E1")["claim"])

    def test_backlog_dependencies_and_capability_coverage(self):
        o2 = by_anchor(self.inv, "backlog:O2")
        self.assertEqual(o2["depends_on"], [by_anchor(self.inv, "backlog:O1")["identity"]])
        self.assertEqual(self.inv["kpis"]["critical_capability_coverage"], 0.0)   # needs_host not admitted
        self.assertEqual(self.inv["kpis"]["activation_provenance_coverage"], 0.0)

    def test_wrong_snapshot_schema_holds(self):
        bad = snapshot()
        bad["schema"] = "x"
        with self.assertRaises(inv.InventoryError):
            inv.derive(bad)

    def test_unchanged_semantic_digest_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap, out, prev = (pathlib.Path(tmp) / n for n in ("s.json", "o.json", "p.json"))
            snap.write_text(json.dumps(snapshot()))
            prev.write_bytes(inv.canon(self.inv))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = inv.main(["derive", "--snapshot", str(snap), "--output", str(out), "--previous", str(prev)])
            self.assertEqual((code, json.loads(buf.getvalue())["changed"], out.exists()), (0, False, False))
            with contextlib.redirect_stdout(io.StringIO()):
                inv.main(["derive", "--snapshot", str(snap), "--output", str(out)])
            self.assertEqual(out.read_bytes(), inv.canon(self.inv))


class VerificationQueueTests(unittest.TestCase):
    """The most demanding class wins; unknown is never cheap; tests are shared evidence."""

    def test_class_rules(self):
        c = inv.verification_class
        self.assertEqual(c("EXECUTOR_RECEIPT_DONE", None, None)[0], "V1_QUALIFY_EXISTING_EVIDENCE")
        self.assertEqual(c("MAINTAINED_DONE_WITHOUT_EVIDENCE", [], None)[0], "V0_ACCEPTANCE_PREDICATE_MISSING")
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", None, None)[0], "VX_UNCLASSIFIED")
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", ["docs/a.md", "SHA256SUMS.txt"], None)[0],
                         "V2_DETERMINISTIC_READBACK")
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", ["tools/x.py", "tests/test_x.py"], None),
                         ("V3_REGRESSION_RERUN", ["tests/test_x.py"]))
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", ["tools/x.py", "docs/a.md"], None)[0], "V4_INTEGRATION_TEST")
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", [".github/workflows/w.yml", "tests/test_x.py"], None)[0],
                         "V5_PRODUCTIVE_EFFECT")
        self.assertEqual(c("IMPLEMENTED_UNVERIFIED", ["docs/a.md"], "needs_host")[0], "V5_PRODUCTIVE_EFFECT")

    def test_unknown_effort_is_never_a_low_prior(self):
        self.assertIsNone(inv.VCLASS_PRIOR["VX_UNCLASSIFIED"])
        self.assertIsNone(inv.VCLASS_PRIOR["V0_ACCEPTANCE_PREDICATE_MISSING"])

    def test_queue_shares_test_modules_and_ignores_reverted_changes(self):
        snap = snapshot()
        files = {10: ["tools/clock.py", "tests/test_clock.py"], 11: ["tools/stamps.py"],
                 12: ["tools/stamps.py"], 90: ["tools/other.py", "tests/test_clock.py"]}
        snap["pulls"].append(pr(90, "feat: other", merged=True))
        for p in snap["pulls"]:
            p["merged_files"] = files.get(p["number"]) if p["merged_at"] else None
        out = inv.derive(snap)
        a3 = by_anchor(out, "backlog:A3")["verification"]
        self.assertEqual(a3["class"], "V3_REGRESSION_RERUN")          # reverted pr:11 code does not count
        self.assertFalse(a3["calibrated"])
        q = out["kpis"]["verification_queue"]
        self.assertEqual(q["distinct_test_modules"], 1)
        self.assertEqual(q["test_modules_shared_by_2_or_more"], 1)
        self.assertEqual(by_anchor(out, "backlog:E1")["verification"]["class"], "V1_QUALIFY_EXISTING_EVIDENCE")
        self.assertNotIn("verification", by_anchor(out, "backlog:O1"))  # ACTIVE: not in the queue

    def test_reverted_code_does_not_raise_the_class(self):
        snap = snapshot()
        files = {10: ["docs/clock.md"], 11: ["tools/stamps.py"], 12: ["tools/stamps.py"]}
        for p in snap["pulls"]:
            p["merged_files"] = files.get(p["number"]) if p["merged_at"] else None
        self.assertEqual(by_anchor(inv.derive(snap), "backlog:A3")["verification"]["class"],
                         "V2_DETERMINISTIC_READBACK")

    def test_partial_change_knowledge_stays_unclassified(self):
        snap = snapshot()
        for p in snap["pulls"]:
            p["merged_files"] = ["docs/a.md"] if p["number"] == 10 else None
        snap["pulls"].append(dict(pr(91, "feat: base clock part 2", merged=True), merged_files=None))
        snap["backlog"][1]["notes"] = "implemented in #10 and #91"
        self.assertEqual(by_anchor(inv.derive(snap), "backlog:A3")["verification"]["class"], "VX_UNCLASSIFIED")

    def test_repeated_observation_never_sets_progress(self):
        first = inv.derive(snapshot())
        second = inv.derive(snapshot(), first)
        for ob in second["obligations"]:
            self.assertIsNone(ob["last_verified_progress_at"])


class IdentityPersistenceTests(unittest.TestCase):
    """Falsification of identity loss, false split and lossless succession."""

    def test_identity_survives_a_higher_precedence_carrier_joining(self):
        snap = snapshot()
        snap["pulls"].append(pr(60, "feat: new work", state="open", created="2026-12-10T00:00:00Z"))
        first = inv.derive(snap)
        old = by_anchor(first, "pr:60")["identity"]
        snap["issues"].append({"number": 61, "title": "tracking", "body": "", "state": "open",
                               "created_at": "2026-01-01T00:00:00Z"})
        snap["pulls"][-1]["body"] = "closes #61"
        second = inv.derive(snap, first)
        ob = next(o for o in second["obligations"] if "pr:60" in o["carriers"])
        self.assertEqual(ob["anchor"], "issue:61")                 # anchor moved ...
        self.assertEqual(ob["identity"], old)                      # ... identity did not
        without_memory = next(o for o in inv.derive(snap)["obligations"] if "pr:60" in o["carriers"])
        self.assertNotEqual(without_memory["identity"], old)       # the hazard the memory removes

    def test_merge_of_two_identities_is_recorded(self):
        snap = snapshot()
        first = inv.derive(snap)
        a, b = by_anchor(first, "pr:22")["identity"], by_anchor(first, "pr:40")["identity"]
        snap["pulls"][-1]["body"] = "successor of #22"
        second = inv.derive(snap, first)
        merged = next(o for o in second["obligations"] if "pr:40" in o["carriers"])
        self.assertEqual(merged["identity"], a)
        self.assertIn({"event": "MERGED", "into": a, "from": b}, second["identity_succession"])

    def test_split_keeps_identity_for_the_previous_anchor_part(self):
        snap = snapshot()
        snap["pulls"].append(pr(70, "feat: x", state="open", created="2026-12-01T00:00:00Z"))
        snap["pulls"].append(pr(71, "feat: y", state="open", body="successor of #70", created="2026-12-02T00:00:00Z"))
        first = inv.derive(snap)
        ident = by_anchor(first, "pr:70")["identity"]
        snap["pulls"][-1]["body"] = ""
        second = inv.derive(snap, first)
        self.assertEqual(by_anchor(second, "pr:70")["identity"], ident)
        part = by_anchor(second, "pr:71")
        self.assertNotEqual(part["identity"], ident)
        self.assertIn({"event": "SPLIT", "from": ident, "new": part["identity"]}, second["identity_succession"])

    def test_retired_identity_is_recorded_and_identities_stay_unique(self):
        snap = snapshot()
        first = inv.derive(snap)
        gone = by_anchor(first, "pr:40")["identity"]
        snap["pulls"] = [p for p in snap["pulls"] if p["number"] != 40]
        second = inv.derive(snap, first)
        self.assertIn({"event": "RETIRED", "identity": gone}, second["identity_succession"])
        ids = [o["identity"] for o in second["obligations"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(second["kpis"]["identity_unique"])

    def test_inconsistent_previous_inventory_holds(self):
        first = inv.derive(snapshot())
        broken = copy.deepcopy(first)
        broken["obligations"][1]["carriers"].append(broken["obligations"][0]["carriers"][0])
        with self.assertRaisesRegex(inv.InventoryError, "TWO_IDENTITIES"):
            inv.derive(snapshot(), broken)

    def test_lifecycle_separates_history_from_open_work(self):
        out = inv.derive(snapshot())
        self.assertEqual(by_anchor(out, "backlog:O1")["lifecycle"], "ACTIVE")
        self.assertEqual(by_anchor(out, "backlog:E1")["lifecycle"], "AWAITING_VERIFICATION")
        self.assertEqual(by_anchor(out, "backlog:A1")["lifecycle"], "AWAITING_VERIFICATION")
        self.assertEqual(sum(out["kpis"]["lifecycle_counts"].values()), out["kpis"]["obligations"])


if __name__ == "__main__":
    unittest.main()
