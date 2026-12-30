"""Falsification regressions for the issue #928 review defects (1 receipt laundering,
2 cross-obligation EMP replay, 3 admission bypass). Each test tries to make the gate
admit an effect it must refuse, and asserts the refusal. If any fix regresses, the
corresponding attack succeeds and the test fails."""
import datetime
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_shared_reference_admission as A  # noqa: E402
import qikvrt_shared_reference_eap_binding as B  # noqa: E402
import qikvrt_shared_reference_walk as W  # noqa: E402

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
DIGEST = A.reference_rule_digest({"id": "R", "version": 1})


def ctx():
    return {"authority_head": "a" * 40, "authority_tree": "t" * 40, "expected_rule_digest": DIGEST,
            "min_rule_version": 1, "work_unit_id": "WU", "now": NOW, "max_age_seconds": 3600}


def eap(principal="node-a", request_id="req-a", seq=1):
    return {"principal": principal, "request_id": request_id, "ledger_id": "qikvrt-eap-ledger",
            "durable_persisted": True, "independent_sqlite_readback": True,
            "durable_readback": {"id": "qikvrt-eap-ledger:%d" % seq,
                                 "payload_digest": "sha256:" + "a" * 64, "ledger_digest": "sha256:" + "b" * 64}}


def good_receipt(participant="node-a"):
    emp = {"principal": participant, "request_id": "req-a", "work_unit_id": "WU", "effect_ack_done": True}
    return A.from_eap_receipt(eap(participant), emp, participant_id=participant, participant_kind="NODE",
                              rule_version=1, rule_digest=DIGEST, authority_head="a" * 40,
                              authority_tree="t" * 40, work_unit_id="WU", issued_at="2026-12-25T11:59:30Z",
                              source_refs=["AI"])


class ForgedIssuer(unittest.TestCase):
    """Defect 1: issuance/work-unit must come from authenticated EAP/EMP evidence,
    never caller fiat, and a participant can never be its own independent issuer."""

    def test_no_readback_event_cannot_be_laundered_into_a_receipt(self):
        # An EAP receipt without the independently-read-back event carries no
        # authenticated issuance; a caller cannot supply it to mint a receipt.
        with self.assertRaises(A.ReceiptLaunderingError):
            A.from_eap_receipt({"principal": "node-a", "request_id": "req-a", "durable_persisted": True,
                                "independent_sqlite_readback": True}, None,
                               participant_id="node-a", participant_kind="NODE", rule_version=1,
                               rule_digest=DIGEST, authority_head="a" * 40, authority_tree="t" * 40,
                               work_unit_id="WU", issued_at="2026-12-25T11:59:30Z", source_refs=["AI"])

    def test_issuer_equal_to_participant_is_self_certification(self):
        # Even a well-formed receipt is refused if the issuer is the participant.
        r = dict(good_receipt())
        r["issuer_id"] = r["participant_id"]
        admitted, verdict, _ = A.verify_reference_application(r, ctx())
        self.assertFalse(admitted)
        self.assertEqual(verdict, "SELF_CERTIFIED")

    def test_issuer_is_the_independent_ledger_not_the_participant(self):
        r = good_receipt("node-a")
        self.assertNotEqual(r["issuer_id"], r["participant_id"])
        self.assertEqual(r["issuer_id"], "qikvrt-eap-ledger")


class CrossObligationReplay(unittest.TestCase):
    """Defect 2: an EMP effect receipt for an unrelated obligation of the same
    participant must not satisfy application of THIS obligation."""

    def test_emp_for_rejects_principal_only_match(self):
        # Same principal, but a different request/work-unit: not a match.
        other = {"principal": "node-a", "request_id": "req-OTHER", "work_unit_id": "WU-OTHER",
                 "effect_ack_done": True}
        self.assertIsNone(B._emp_for("node-a", "req-a", "WU", [other]))
        # The exact causal identity does match.
        exact = {"principal": "node-a", "request_id": "req-a", "work_unit_id": "WU", "effect_ack_done": True}
        self.assertIs(B._emp_for("node-a", "req-a", "WU", [exact]), exact)

    def test_from_eap_receipt_rejects_mismatched_emp(self):
        # An EMP whose request_id does not bind the EAP delivery is laundering.
        mismatched = {"principal": "node-a", "request_id": "req-OTHER", "work_unit_id": "WU",
                      "effect_ack_done": True}
        with self.assertRaises(A.ReceiptLaunderingError):
            A.from_eap_receipt(eap("node-a", "req-a"), mismatched, participant_id="node-a",
                               participant_kind="NODE", rule_version=1, rule_digest=DIGEST,
                               authority_head="a" * 40, authority_tree="t" * 40, work_unit_id="WU",
                               issued_at="2026-12-25T11:59:30Z", source_refs=["AI"])

    def test_end_to_end_unrelated_effect_does_not_admit(self):
        # node-a delivered for req-a, but its only completed effect is for another
        # obligation -> not applied -> refused by the walk.
        EAP = [eap("node-a", "req-a", 1)]
        EMP = [{"principal": "node-a", "request_id": "req-OTHER", "work_unit_id": "WU-OTHER",
                "effect_ack_done": True}]
        binding = {"rule_version": 1, "rule_digest": DIGEST, "authority_head": "a" * 40,
                   "authority_tree": "t" * 40, "work_unit_id": "WU", "issued_at": "2026-12-25T11:59:30Z",
                   "participant_kind": "NODE", "source_refs": ["AI"]}
        res = B.record_applications(EAP, EMP, binding=binding, ctx=ctx())
        self.assertFalse(res[0]["admitted"])


class AdmissionBypass(unittest.TestCase):
    """Defect 3: the productive writer cannot apply an authoritative effect without a
    durable, intact, admitted traversal record for exactly that effect."""

    def _ledger_with(self, records):
        path = tempfile.mkstemp(suffix=".jsonl")[1]
        sink = W.file_record_sink(path)
        for rec in records:
            sink(rec)
        return path

    def test_no_record_refuses_the_effect(self):
        empty = tempfile.mkstemp(suffix=".jsonl")[1]
        with self.assertRaises(W.MandatoryTraversalError):
            W.require_participation(empty, "node-a", "MERGE", ctx())

    def test_admitted_traversal_satisfies_the_guard(self):
        store = []
        # a genuine admitted traversal, persisted
        rec = W.walk_admission({"id": "node-a", "kind": "NODE"}, "MERGE", good_receipt("node-a"),
                               ctx(), record_sink=store.append)
        self.assertTrue(rec["admitted"])
        path = self._ledger_with(store)
        ok = W.require_participation(path, "node-a", "MERGE", ctx())
        self.assertTrue(ok["required"])
        self.assertEqual(ok["satisfied_by"], rec["record_digest"])

    def test_tampered_record_is_rejected(self):
        # A genuinely REFUSED traversal (delivery-only receipt, never applied).
        delivery_only = A.from_eap_receipt(eap("node-a", "req-a"), None, participant_id="node-a",
                                           participant_kind="NODE", rule_version=1, rule_digest=DIGEST,
                                           authority_head="a" * 40, authority_tree="t" * 40, work_unit_id="WU",
                                           issued_at="2026-12-25T11:59:30Z", source_refs=["AI"])
        store = []
        rec = W.walk_admission({"id": "node-a", "kind": "NODE"}, "MERGE", delivery_only, ctx(),
                               record_sink=store.append)
        self.assertFalse(rec["admitted"])
        # forge the refusal into an admit after the fact, WITHOUT recomputing the digest
        tampered = dict(rec); tampered["admitted"] = True
        path = self._ledger_with([tampered])
        with self.assertRaises(W.MandatoryTraversalError):
            W.require_participation(path, "node-a", "MERGE", ctx())

    def test_wrong_work_unit_record_does_not_satisfy(self):
        store = []
        other_ctx = dict(ctx()); other_ctx["work_unit_id"] = "WU-OTHER"
        W.walk_admission({"id": "node-a", "kind": "NODE"}, "MERGE", good_receipt("node-a"),
                         other_ctx, record_sink=store.append)
        path = self._ledger_with(store)
        with self.assertRaises(W.MandatoryTraversalError):
            W.require_participation(path, "node-a", "MERGE", ctx())

    def test_read_only_effect_needs_no_record(self):
        empty = tempfile.mkstemp(suffix=".jsonl")[1]
        out = W.require_participation(empty, "node-a", "OBSERVE", ctx())
        self.assertFalse(out["required"])


if __name__ == "__main__":
    unittest.main()
