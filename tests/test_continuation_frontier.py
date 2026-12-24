"""Frontier reconciliation: fulfilled obligations are never re-offered, and a
capability gap is never mistaken for completion or lack of authorization."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_continuation_frontier as F  # noqa: E402

# The real catalogue (docs/QIKVRT_BACKLOG.json), order-preserving.
ITEMS = [
    {"id": "A1", "capability": "in_session", "gate": "none"},
    {"id": "A2", "capability": "in_session", "gate": "none"},
    {"id": "O1", "capability": "needs_unproxied_vantage", "gate": "none"},
    {"id": "O2", "capability": "needs_host", "gate": "none"},
    {"id": "O3", "capability": "needs_production_credential", "gate": "human_production"},
    {"id": "O4", "capability": "needs_cross_client_tool", "gate": "none"},
    {"id": "O5", "capability": "needs_host", "gate": "human_production"},
    {"id": "A3", "capability": "in_session", "gate": "none"},
    {"id": "E1", "capability": "needs_megast", "gate": "none"},
    {"id": "O6", "capability": "needs_host", "gate": "none"},
    {"id": "O7", "capability": "needs_unproxied_vantage", "gate": "none"},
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

    def test_native_pending_without_receipt_is_executable_frontier(self):
        # A1/A2 are in_session, gate none, no receipt -> genuinely pending and
        # intrinsically executable; the frontier is non-empty and excludes DONE.
        r = F.reconcile(ITEMS, RECEIPTS)
        self.assertIn("A1", r["intrinsically_executable_frontier"])
        self.assertTrue(set(r["intrinsically_executable_frontier"]).isdisjoint(r["done"]))

    def test_no_receipts_means_nothing_marked_done_from_receipts(self):
        r = F.reconcile(ITEMS, {})
        self.assertEqual(r["done"], [])
        self.assertEqual(len(r["pending"]), len(ITEMS))


if __name__ == "__main__":
    unittest.main()
