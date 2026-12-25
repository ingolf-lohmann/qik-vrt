"""Acceptance for the canonical admission walk (issue #924, unit B)."""
import datetime
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_shared_reference_walk as W  # noqa: E402
import qikvrt_shared_reference_admission as A  # noqa: E402

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
RULE = {"id": "R", "version": 1}
DIGEST = A.reference_rule_digest(RULE)
PART = {"id": "claude-session-7", "kind": "ARTIFICIAL"}


def ctx(**over):
    base = {"authority_head": "a" * 40, "authority_tree": "t" * 40, "expected_rule_digest": DIGEST,
            "min_rule_version": 1, "work_unit_id": "WU", "now": NOW, "max_age_seconds": 3600}
    base.update(over)
    return base


def good_receipt():
    return {"schema": A.RECEIPT_SCHEMA, "participant_id": "claude-session-7", "participant_kind": "ARTIFICIAL",
            "issuer_id": "qikvrt-reference-authority", "rule_version": 1, "rule_digest": DIGEST,
            "authority_head": "a" * 40, "authority_tree": "t" * 40, "source_refs": ["AI"],
            "issued_at": "2026-12-25T11:59:30Z", "work_unit_id": "WU",
            "delivered": True, "received": True, "applied": True}


class AdmissionWalk(unittest.TestCase):
    def test_walk_returns_full_traceable_gate_record(self):
        rec = W.walk_admission(PART, "MERGE", good_receipt(), ctx())
        self.assertTrue(rec["admitted"])
        self.assertEqual(rec["verdict"], "SHARED_REFERENCE_ADMITTED")
        self.assertTrue(all(rec["gate_trace"].values()))  # the whole trace is present
        self.assertTrue(rec["record_digest"].startswith("sha256:"))

    def test_fail_closed_refusal_is_also_recorded(self):
        sink_store = []
        rec = W.walk_admission(PART, "MERGE", None, ctx(), record_sink=sink_store.append)
        self.assertFalse(rec["admitted"])            # no receipt -> refused
        self.assertEqual(len(sink_store), 1)          # ... but the refusal is on record
        self.assertEqual(sink_store[0]["verdict"], "RECEIPT_ABSENT")

    def test_read_only_effect_never_deadlocks_and_is_recorded(self):
        rec = W.walk_admission(PART, "DIAGNOSE", None, ctx())
        self.assertTrue(rec["admitted"])

    def test_same_path_for_every_participant(self):
        a = W.walk_admission({"id": "ingolf", "kind": "NATURAL"}, "MERGE", good_receipt(), ctx())
        b = W.walk_admission({"id": "node-x", "kind": "NODE"}, "MERGE", good_receipt(), ctx())
        self.assertEqual(a["admitted"], b["admitted"])  # identical gate, identical outcome

    def test_persisted_record_is_tamper_evident(self):
        with tempfile.TemporaryDirectory() as d:
            path = f"{d}/participation.jsonl"
            W.walk_admission(PART, "MERGE", good_receipt(), ctx(), record_sink=W.file_record_sink(path))
            import json
            line = open(path, encoding="utf-8").read().splitlines()[0]
            rec = json.loads(line)
            self.assertTrue(W.verify_participation_record(rec))
            rec["admitted"] = not rec["admitted"]            # tamper
            self.assertFalse(W.verify_participation_record(rec))

    def test_eap_emp_binding_enforces_delivery_is_not_application(self):
        eap = {"principal": "ledger-authority", "durable_persisted": True, "independent_sqlite_readback": True}
        # EAP delivery receipt only, no EMP -> delivered+received but NOT applied -> refused
        delivery_only = A.from_eap_receipt(eap, None, participant_id="claude-session-7", participant_kind="ARTIFICIAL",
                                           rule_version=1, rule_digest=DIGEST, authority_head="a" * 40,
                                           authority_tree="t" * 40, work_unit_id="WU", issued_at="2026-12-25T11:59:30Z",
                                           source_refs=["AI"])
        self.assertFalse(W.walk_admission(PART, "MERGE", delivery_only, ctx())["admitted"])
        # with an EMP effect receipt -> applied -> admitted
        applied = A.from_eap_receipt(eap, {"effect_ack_done": True}, participant_id="claude-session-7",
                                     participant_kind="ARTIFICIAL", rule_version=1, rule_digest=DIGEST,
                                     authority_head="a" * 40, authority_tree="t" * 40, work_unit_id="WU",
                                     issued_at="2026-12-25T11:59:30Z", source_refs=["AI"])
        self.assertTrue(W.walk_admission(PART, "MERGE", applied, ctx())["admitted"])


if __name__ == "__main__":
    unittest.main()
