# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Local qualification of the autonomous reviewer mediation.

Covers the six acceptance states the Owner requires shown separately, the
negative case of an unreachable independent reviewer (explicit regression),
the safety bar against self-approval, and the obligation-relativity of
independence. Runs offline: python3 -B -m unittest tests.test_qikvrt_reviewer_mediation
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.qikvrt_reviewer_mediation import (  # noqa: E402
    INDEPENDENT_OBLIGATIONS_CONTINUED, NO_INDEPENDENT_REVIEWER, RECOVERY_PENDING, RESOLVED,
    REVIEW_DELEGATED, REVIEW_RECEIPT_VERIFIED, REVIEWER_AUTHORIZED, REVIEWER_INDEPENDENCE_VERIFIED,
    REVIEWER_REACHABLE, authorised_reviewers, independent, mediate, receipt_bound,
    recovery_obligation, review_request,
)

OWNER = "ingolf-lohmann"
DELEGATE = {"state": "ACTIVE", "delegate_login": "Goldkelch"}
CODEOWNERS = ["@ingolf-lohmann", "@Goldkelch"]
# A Mirror-authored change (author is the generating/executor identity).
MIRROR_CHANGE = {"pull_request": 1024, "head_sha": "080ad873", "tree_sha": "ab0276fc", "author_login": "Claude Mirror"}


class Authorisation(unittest.TestCase):
    def test_authorised_set_is_codeowners_plus_active_delegate_without_bots(self):
        self.assertEqual(authorised_reviewers(CODEOWNERS, DELEGATE), ["ingolf-lohmann", "Goldkelch"])

    def test_bots_are_never_authorised_reviewers(self):
        self.assertEqual(authorised_reviewers(["@ingolf-lohmann", "@chatgpt-codex-connector[bot]"], None),
                         ["ingolf-lohmann"])

    def test_inactive_delegate_is_not_authorised(self):
        self.assertEqual(authorised_reviewers(["@ingolf-lohmann"], {"state": "REVOKED", "delegate_login": "x"}),
                         ["ingolf-lohmann"])


class IndependenceIsObligationRelative(unittest.TestCase):
    def test_owner_is_independent_of_a_mirror_authored_change(self):
        self.assertTrue(independent(OWNER, MIRROR_CHANGE))

    def test_author_is_never_independent_of_its_own_change(self):
        self.assertFalse(independent("Claude Mirror", MIRROR_CHANGE))

    def test_owner_is_not_independent_of_an_owner_authored_change(self):
        owner_change = dict(MIRROR_CHANGE, author_login=OWNER)
        self.assertFalse(independent(OWNER, owner_change))
        # ...but the delegate still is:
        self.assertTrue(independent("Goldkelch", owner_change))

    def test_a_bot_is_never_independent(self):
        self.assertFalse(independent("some-connector[bot]", MIRROR_CHANGE))


class SafetyNoSelfApproval(unittest.TestCase):
    def test_receipt_from_the_author_is_rejected(self):
        req = review_request(MIRROR_CHANGE, OWNER)
        forged = {"reviewer_login": "Claude Mirror", "pull_request": 1024, "head_sha": "080ad873",
                  "tree_sha": "ab0276fc", "query_sha256": req["query_sha256"], "decision": "APPROVE"}
        self.assertFalse(receipt_bound(forged, req))

    def test_receipt_for_a_different_head_is_rejected(self):
        req = review_request(MIRROR_CHANGE, OWNER)
        wrong = {"reviewer_login": OWNER, "pull_request": 1024, "head_sha": "deadbeef",
                 "tree_sha": "ab0276fc", "query_sha256": req["query_sha256"], "decision": "APPROVE"}
        self.assertFalse(receipt_bound(wrong, req))

    def test_receipt_with_wrong_digest_is_rejected(self):
        req = review_request(MIRROR_CHANGE, OWNER)
        wrong = {"reviewer_login": OWNER, "pull_request": 1024, "head_sha": "080ad873",
                 "tree_sha": "ab0276fc", "query_sha256": "0" * 64, "decision": "APPROVE"}
        self.assertFalse(receipt_bound(wrong, req))

    def test_a_correctly_bound_independent_receipt_is_accepted(self):
        req = review_request(MIRROR_CHANGE, OWNER)
        good = {"reviewer_login": OWNER, "pull_request": 1024, "head_sha": "080ad873",
                "tree_sha": "ab0276fc", "query_sha256": req["query_sha256"], "decision": "APPROVE"}
        self.assertTrue(receipt_bound(good, req))


class MediationStateMachine(unittest.TestCase):
    def test_full_resolution_reaches_all_acceptance_states(self):
        sent = {}

        def delegate(req):
            sent["req"] = req

        def read_receipt(req):
            return {"reviewer_login": OWNER, "pull_request": req["pull_request"], "head_sha": req["head_sha"],
                    "tree_sha": req["tree_sha"], "query_sha256": req["query_sha256"], "decision": "APPROVE"}

        res = mediate(MIRROR_CHANGE, codeowners_accounts=CODEOWNERS, delegation=DELEGATE,
                      reachable_probe=lambda r: r == OWNER, delegate=delegate, read_receipt=read_receipt)
        self.assertEqual(res["local_state"], RESOLVED)
        for state in (REVIEWER_AUTHORIZED, REVIEWER_INDEPENDENCE_VERIFIED, REVIEWER_REACHABLE,
                      REVIEW_DELEGATED, REVIEW_RECEIPT_VERIFIED):
            self.assertIn(state, res["reached_states"])
        self.assertTrue(res[INDEPENDENT_OBLIGATIONS_CONTINUED])
        self.assertFalse(res["global_halt"])
        self.assertEqual(res["delegated_to"], OWNER)
        self.assertEqual(sent["req"]["head_sha"], "080ad873")

    def test_negative_case_no_reachable_reviewer_is_local_not_global(self):
        """Regression: an unreachable independent reviewer blocks only this
        integration, never the whole repository evolution."""
        res = mediate(MIRROR_CHANGE, codeowners_accounts=CODEOWNERS, delegation=DELEGATE,
                      reachable_probe=lambda r: False,
                      recovery_inputs={
                          "last_checkpoint": {"codeowners_reviewer": "Goldkelch"},
                          "support_case": {"ref": "O7", "state": "account suspended, support unanswered"},
                          "resumption_event": "next kernel event on reviewer reachability change"})
        self.assertEqual(res["local_state"], RECOVERY_PENDING)
        self.assertFalse(res["global_halt"])
        self.assertTrue(res[INDEPENDENT_OBLIGATIONS_CONTINUED])
        self.assertIn(REVIEWER_AUTHORIZED, res["reached_states"])
        self.assertIn(REVIEWER_INDEPENDENCE_VERIFIED, res["reached_states"])
        self.assertNotIn(REVIEWER_REACHABLE, res["reached_states"])
        self.assertEqual(res["recovery"]["schema"], "qikvrt_reviewer_reachability_recovery_v1")
        self.assertEqual(res["recovery"]["support_case"]["ref"], "O7")
        self.assertTrue(res["recovery"]["resumption_event"])
        self.assertEqual(len(res["recovery"]["obligation_sha256"]), 64)

    def test_delegated_but_no_receipt_is_recovery_pending_not_halt(self):
        res = mediate(MIRROR_CHANGE, codeowners_accounts=CODEOWNERS, delegation=DELEGATE,
                      reachable_probe=lambda r: r == OWNER, delegate=lambda req: None,
                      read_receipt=lambda req: None)
        self.assertEqual(res["local_state"], RECOVERY_PENDING)
        self.assertIn(REVIEW_DELEGATED, res["reached_states"])
        self.assertNotIn(REVIEW_RECEIPT_VERIFIED, res["reached_states"])
        self.assertFalse(res["global_halt"])

    def test_no_independent_reviewer_when_only_the_author_is_authorised(self):
        change = dict(MIRROR_CHANGE, author_login=OWNER)
        res = mediate(change, codeowners_accounts=["@ingolf-lohmann"], delegation=None,
                      reachable_probe=lambda r: True)
        self.assertEqual(res["local_state"], NO_INDEPENDENT_REVIEWER)
        self.assertFalse(res["global_halt"])
        self.assertTrue(res[INDEPENDENT_OBLIGATIONS_CONTINUED])


class RecoveryObligationRecord(unittest.TestCase):
    def test_recovery_record_carries_checkpoint_support_and_resumption(self):
        rec = recovery_obligation("Goldkelch",
                                  last_checkpoint={"node": "Goldkelch", "observed_at": "2026-12-26"},
                                  support_case={"ref": "O7"},
                                  resumption_event="reviewer reachability change")
        self.assertTrue(rec["authorised"])
        self.assertFalse(rec["reachable"])
        self.assertEqual(rec["resumption_event"], "reviewer reachability change")
        self.assertIn("only the dependent integration gate", rec["blocks"])


class ExecutorBindingInstanceIndependentChain(unittest.TestCase):
    """The acceptance object: the instance-independently closed effect chain,
    not the state machine alone. Uses the real backlog executor run_loop so that
    persistence (a backlog item + its receipts), event-driven resumption (every
    run re-reads open items) and instance independence (a fresh ctx = a different
    instance) are exercised end to end, offline.

    Regression target: not A_origin and P_review and E_reachable => eventually R_verified.
    """

    def setUp(self):
        from tools import qikvrt_backlog_executor as X
        from tools.qikvrt_reviewer_mediation import review_obligation_item
        self.X = X
        self.item = review_obligation_item(MIRROR_CHANGE, codeowners_accounts=CODEOWNERS, delegation=DELEGATE)

    def _approved_ctx(self):
        def reviews(pr):
            return [{"user": {"login": OWNER, "type": "User"}, "state": "APPROVED", "commit_id": "080ad873"}]
        return {"reviews": reviews, "run_id": "instance-2", "main_sha": "x"}

    def test_item_is_auto_selectable_by_the_executor(self):
        # authorization granted, gate none, runner capability, registered handler
        self.assertIn(self.item["capability"], self.X.RUNNER_CAPABILITIES)
        self.assertIn(self.item["runner_handler"], self.X.HANDLERS)

    def test_origin_session_lost_then_reachable_reviewer_closes_the_chain(self):
        X = self.X
        # Instance 1 (the "origin") runs, no review yet -> ATTEMPTED, obligation stays open.
        r1 = X.run_loop([self.item], [], {"reviews": lambda pr: [], "reachable_probe": lambda r: False})
        self.assertEqual(r1[0]["state"], "ATTEMPTED")
        self.assertFalse(X.valid_done([self.item], r1))  # not completed

        # Origin session is gone. A DIFFERENT instance, carrying only the persisted
        # item + receipts (no origin memory), now sees a reachable, responding
        # independent reviewer. The chain closes without the origin's return.
        r2 = X.run_loop([self.item], list(r1), self._approved_ctx())
        done = [r for r in r2 if r["state"] == "DONE"]
        self.assertTrue(done, "a different instance must close the obligation")
        self.assertEqual(done[0]["cause"], "REVIEW_RECEIPT_VERIFIED")
        self.assertIn(self.item["id"], X.valid_done([self.item], r1 + r2))

    def test_gap_B_only_the_authenticated_reviewer_counts(self):
        X = self.X
        # A receipt that merely CLAIMS the owner but is authenticated as the author
        # (two identities, one controller) must not resolve the obligation.
        def forged(pr):
            return [{"user": {"login": "Claude Mirror", "type": "User"}, "login": OWNER,
                     "state": "APPROVED", "commit_id": "080ad873"}]
        r = X.run_loop([self.item], [], {"reviews": forged})
        self.assertEqual(r[0]["state"], "ATTEMPTED")
        # A bot approval is likewise rejected.
        def bot(pr):
            return [{"user": {"login": "x[bot]", "type": "Bot"}, "state": "APPROVED", "commit_id": "080ad873"}]
        self.assertEqual(X.run_loop([self.item], [], {"reviews": bot})[0]["state"], "ATTEMPTED")

    def test_blocked_review_does_not_stop_other_obligations(self):
        X = self.X
        from tools.qikvrt_reviewer_mediation import review_obligation_item
        resolved_item = review_obligation_item(
            dict(MIRROR_CHANGE, pull_request=2000, head_sha="feedface"),
            codeowners_accounts=CODEOWNERS, delegation=DELEGATE)
        def reviews(pr):
            if pr == 2000:
                return [{"user": {"login": OWNER, "type": "User"}, "state": "APPROVED", "commit_id": "feedface"}]
            return []  # PR 1024 reviewer unreachable
        out = X.run_loop([self.item, resolved_item], [], {"reviews": reviews})
        by_id = {r["item_id"]: r["state"] for r in out}
        self.assertEqual(by_id[self.item["id"]], "ATTEMPTED")       # blocked
        self.assertEqual(by_id[resolved_item["id"]], "DONE")         # continued independently


if __name__ == "__main__":
    unittest.main()
