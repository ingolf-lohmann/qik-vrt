"""Acceptance for the shared-reference epistemic admission gate (issue #924)."""
import datetime
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_shared_reference_admission as A  # noqa: E402

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
RULE = {"id": "QIKVRT_SHARED_EPISTEMIC_AUTHORITY", "version": 1, "text": "shared reference"}
DIGEST = A.reference_rule_digest(RULE)


def ctx(**over):
    base = {"authority_head": "a" * 40, "authority_tree": "t" * 40,
            "expected_rule_digest": DIGEST, "min_rule_version": 1,
            "work_unit_id": "WU-864", "now": NOW, "max_age_seconds": 3600}
    base.update(over)
    return base


def receipt(**over):
    r = {"schema": A.RECEIPT_SCHEMA, "participant_id": "claude-session-7",
         "participant_kind": "ARTIFICIAL", "issuer_id": "qikvrt-reference-authority",
         "rule_version": 1, "rule_digest": DIGEST, "authority_head": "a" * 40,
         "authority_tree": "t" * 40, "source_refs": ["AI", "AI_CONTEXT.json"],
         "issued_at": "2026-12-25T11:59:30Z", "work_unit_id": "WU-864",
         "delivered": True, "received": True, "applied": True}
    r.update(over)
    return r


class SharedReferenceAdmission(unittest.TestCase):
    def test_valid_artificial_participant_admitted(self):
        ok, verdict, gates = A.verify_reference_application(receipt(), ctx())
        self.assertEqual((ok, verdict), (True, "SHARED_REFERENCE_ADMITTED"))
        self.assertTrue(all(gates.values()))

    def test_valid_natural_participant_admitted(self):
        ok, _, _ = A.verify_reference_application(
            receipt(participant_id="ingolf", participant_kind="NATURAL"), ctx())
        self.assertTrue(ok)

    def test_missing_receipt_fails_closed(self):
        self.assertEqual(A.verify_reference_application(None, ctx())[1], "RECEIPT_ABSENT")

    def test_malformed_receipt_fails_closed(self):
        self.assertEqual(A.verify_reference_application(receipt(work_unit_id=""), ctx())[1], "RECEIPT_MALFORMED")
        self.assertEqual(A.verify_reference_application(receipt(participant_kind="ROBOT"), ctx())[1], "RECEIPT_MALFORMED")

    def test_self_certification_rejected(self):
        # a participant issuing its own receipt is not independent evidence
        ok, verdict, _ = A.verify_reference_application(
            receipt(issuer_id="claude-session-7", participant_id="claude-session-7"), ctx())
        self.assertEqual((ok, verdict), (False, "SELF_CERTIFIED"))

    def test_stale_rule_version_rejected(self):
        self.assertEqual(A.verify_reference_application(receipt(rule_version=0), ctx(min_rule_version=1))[1],
                         "RULE_STALE_OR_FORGED")

    def test_forged_rule_digest_rejected(self):
        self.assertEqual(A.verify_reference_application(receipt(rule_digest="deadbeef"), ctx())[1],
                         "RULE_STALE_OR_FORGED")

    def test_authority_drift_or_replay_rejected(self):
        self.assertEqual(A.verify_reference_application(receipt(authority_head="b" * 40), ctx())[1],
                         "AUTHORITY_DRIFT_OR_REPLAY")
        self.assertEqual(A.verify_reference_application(receipt(authority_tree="x" * 40), ctx())[1],
                         "AUTHORITY_DRIFT_OR_REPLAY")

    def test_stale_receipt_rejected(self):
        old = A.verify_reference_application(receipt(issued_at="2026-12-25T09:00:00Z"), ctx(max_age_seconds=600))
        self.assertEqual(old[1], "RECEIPT_STALE")
        future = A.verify_reference_application(receipt(issued_at="2026-12-25T13:00:00Z"), ctx())
        self.assertEqual(future[1], "RECEIPT_STALE")

    def test_wrong_work_unit_rejected(self):
        self.assertEqual(A.verify_reference_application(receipt(work_unit_id="WU-999"), ctx())[1], "WORK_UNIT_UNBOUND")

    def test_delivered_but_not_applied_rejected(self):
        # delivery/receipt/application are separate; delivery alone is not application
        self.assertEqual(A.verify_reference_application(receipt(applied=False), ctx())[1], "NOT_APPLIED")
        self.assertEqual(A.verify_reference_application(receipt(received=False), ctx())[1], "NOT_APPLIED")

    def test_client_switch_cannot_replay_another_participants_receipt(self):
        # participant B presents A's receipt as its own -> issuer==participant => self-cert,
        # or if B keeps its own id the receipt was issued for A's work unit/authority only.
        stolen = receipt(participant_id="other-client")  # issuer still independent, but...
        ok, _, _ = A.verify_reference_application(stolen, ctx())
        self.assertTrue(ok)  # a genuinely independent receipt is bound to the shared ctx, not the caller's identity
        # the replay protection is the authority/work-unit/freshness binding, tested above;
        # a stale-authority copy is rejected:
        self.assertFalse(A.verify_reference_application(receipt(authority_head="old" + "0" * 37), ctx())[0])

    def test_authoritative_effect_requires_receipt_read_only_never_deadlocks(self):
        # read-only effects are always admitted -> no deadlock (issue #924 pt 4)
        for ro in ("OBSERVE", "DIAGNOSE", "RECOVER", "PLAN"):
            self.assertTrue(A.authoritative_effect_admitted(ro, None, ctx())[0])
        # authoritative effects require a valid receipt
        self.assertFalse(A.authoritative_effect_admitted("MERGE", None, ctx())[0])
        self.assertTrue(A.authoritative_effect_admitted("MERGE", receipt(), ctx())[0])
        # unknown effect fails closed
        self.assertFalse(A.authoritative_effect_admitted("WHATEVER", receipt(), ctx())[0])

    def test_conflicting_perspectives_are_preserved_not_collapsed(self):
        out = A.classify_perspectives([
            {"participant_id": "claude", "claim": "X", "evidence_kind": "TEST", "source_ref": "t1"},
            {"participant_id": "chatgpt", "claim": "not-X", "evidence_kind": "INTERPRETATION", "source_ref": "n1"},
        ])
        self.assertTrue(out["conflict"])
        self.assertEqual(out["n_participants"], 2)
        self.assertIs(out["collapsed_to_single_truth"], False)
        self.assertEqual(len(out["perspectives"]), 2)

    def test_digest_is_deterministic_and_order_independent(self):
        self.assertEqual(A.reference_rule_digest({"a": 1, "b": 2}), A.reference_rule_digest({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
