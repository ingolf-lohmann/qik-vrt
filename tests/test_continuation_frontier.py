"""Frontier reconciliation: fulfilled obligations are never re-offered, and a
capability gap is never mistaken for completion or lack of authorization."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_continuation_frontier as F  # noqa: E402

# The real catalogue (docs/QIKVRT_BACKLOG.json), order-preserving, incl. the
# authored status/authorization axes.
ITEMS = [
    {"id": "A1", "status": "done", "authorization": "granted", "capability": "in_session", "gate": "none"},
    {"id": "A2", "status": "done", "authorization": "granted", "capability": "in_session", "gate": "none"},
    {"id": "O1", "status": "open", "authorization": "granted", "capability": "needs_unproxied_vantage", "gate": "none"},
    {"id": "O2", "status": "open", "authorization": "granted", "capability": "needs_host", "gate": "none"},
    {"id": "O3", "status": "open", "authorization": "granted", "capability": "needs_production_credential", "gate": "human_production"},
    {"id": "O4", "status": "open", "authorization": "granted", "capability": "needs_cross_client_tool", "gate": "none"},
    {"id": "O5", "status": "open", "authorization": "granted", "capability": "needs_host", "gate": "human_production"},
    {"id": "A3", "status": "open", "authorization": "granted", "capability": "in_session", "gate": "none"},
    {"id": "E1", "status": "open", "authorization": "granted", "capability": "needs_megast", "gate": "none"},
    {"id": "O6", "status": "open", "authorization": "granted", "capability": "needs_host", "gate": "none"},
    {"id": "O7", "status": "open", "authorization": "granted", "capability": "needs_unproxied_vantage", "gate": "none"},
]
# The durable receipts actually read back from the fenced control ref (epoch 5).
RECEIPTS = {"E1": "DONE", "O1": "DONE", "O4": "DONE", "O7": "ATTEMPTED"}


class FrontierReconciliation(unittest.TestCase):
    def test_receipts_from_state_parses_megast_schema(self):
        state = {"schema": "qikvrt_megast_executor_state_v1",
                 "receipts": {"E1": {"state": "DONE", "main_head": "x"}, "O7": {"state": "ATTEMPTED"}}}
        self.assertEqual(F.receipts_from_state(state), {"E1": "DONE", "O7": "ATTEMPTED"})

    def test_done_receipts_are_not_offered_for_execution(self):
        r = F.reconcile(ITEMS, RECEIPTS)
        for done in ("E1", "O1", "O4"):
            self.assertIn(done, r["done"])
            self.assertNotIn(done, r["pending"])
            self.assertNotIn(done, r["intrinsically_executable_frontier"])

    def test_attempted_is_pending_not_done(self):
        r = F.reconcile(ITEMS, RECEIPTS)
        self.assertIn("O7", r["pending"])
        self.assertNotIn("O7", r["done"])

    def test_merged_pr_effect_marks_obligation_done(self):
        r = F.reconcile(ITEMS, RECEIPTS, merged_obligations=["A3"])
        self.assertIn("A3", r["done"])
        self.assertNotIn("A3", r["pending"])

    def test_capability_gap_is_billed_separately_not_as_done_or_unauthorized(self):
        r = F.reconcile(ITEMS, RECEIPTS)
        o7 = next(d for d in r["detail"] if d["id"] == "O7")
        self.assertTrue(o7["billing"]["authorized"])        # authorized ...
        self.assertTrue(o7["billing"]["gates_passed"])      # ... gate open ...
        self.assertFalse(o7["billing"]["capable_in_session"])  # ... but not capable here
        self.assertTrue(o7["billing"]["pending"])
        self.assertIn({"id": "O7", "reason": "CAPABILITY_GAP_NEEDS_UNPROXIED_VANTAGE"}, r["blocked_pending"])
        self.assertNotIn("O7", r["intrinsically_executable_frontier"])

    def test_human_production_gate_blocks_without_misclassifying(self):
        r = F.reconcile(ITEMS, RECEIPTS)
        for gated in ("O3", "O5"):
            self.assertIn({"id": gated, "reason": "HUMAN_PRODUCTION_GATE"}, r["blocked_pending"])
            detail = next(d for d in r["detail"] if d["id"] == gated)
            self.assertTrue(detail["billing"]["authorized"])
            self.assertFalse(detail["billing"]["gates_passed"])

    def test_catalog_status_done_is_honoured_not_re_offered(self):
        # A1/A2 are status=done in the catalogue (no receipt): a receipt-only view
        # would wrongly re-offer them. They must be DONE and never executable.
        r = F.reconcile(ITEMS, RECEIPTS)
        for d in ("A1", "A2"):
            self.assertIn(d, r["done"])
            self.assertNotIn(d, r["intrinsically_executable_frontier"])

    def test_real_catalogue_leaves_no_in_session_executable_frontier(self):
        # Union of catalog status + receipts + merged: everything still open needs
        # a host, an unproxied vantage, or human production -> executable is empty.
        r = F.reconcile(ITEMS, RECEIPTS, merged_obligations=["A3"])
        self.assertEqual(sorted(r["done"]), ["A1", "A2", "A3", "E1", "O1", "O4"])
        self.assertEqual(r["intrinsically_executable_frontier"], [])
        self.assertEqual(sorted(r["pending"]), ["O2", "O3", "O5", "O6", "O7"])

    def test_open_in_session_item_is_executable(self):
        synthetic = ITEMS + [{"id": "AX", "status": "open", "authorization": "granted",
                              "capability": "in_session", "gate": "none"}]
        r = F.reconcile(synthetic, RECEIPTS)
        self.assertIn("AX", r["intrinsically_executable_frontier"])
        self.assertTrue(set(r["intrinsically_executable_frontier"]).isdisjoint(r["done"]))

    def test_owner_decision_required_billed_separately(self):
        items = [{"id": "Z1", "status": "open", "authorization": "owner_decision_required",
                  "capability": "in_session", "gate": "none"}]
        r = F.reconcile(items, {})
        self.assertEqual(r["intrinsically_executable_frontier"], [])
        self.assertIn({"id": "Z1", "reason": "OWNER_DECISION_REQUIRED"}, r["blocked_pending"])

    def test_no_receipts_still_honours_catalog_status(self):
        r = F.reconcile(ITEMS, {})
        self.assertEqual(sorted(r["done"]), ["A1", "A2"])  # catalog-done only
        self.assertEqual(len(r["pending"]), len(ITEMS) - 2)


if __name__ == "__main__":
    unittest.main()
