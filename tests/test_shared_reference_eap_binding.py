"""Binding the shared-reference inventory/ledger to real EAP/EMP receipts (#924)."""
import datetime
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_shared_reference_eap_binding as B  # noqa: E402
import qikvrt_shared_reference_admission as A  # noqa: E402
import qikvrt_shared_reference_walk as W  # noqa: E402

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
DIGEST = A.reference_rule_digest({"id": "R", "version": 1})
MESH = {"nodes": [{"guid": "node-a", "effective_status": "ACTIVE"}]}
CODEOWNERS = "* @ingolf-lohmann\n"

# Real-shaped EAP delivery receipts (delivery + independent readback) and an EMP
# effect receipt (effect applied) -- cf. qikvrt_eap_mirror_client.verify_receipt.
EAP = [{"principal": "node-a", "request_id": "req-a", "ledger_id": "qikvrt-eap-ledger",
        "durable_persisted": True, "independent_sqlite_readback": True,
        "durable_readback": {"id": "qikvrt-eap-ledger:1",
                             "payload_digest": "sha256:" + "a" * 64, "ledger_digest": "sha256:" + "b" * 64}},
       {"principal": "ingolf-lohmann", "request_id": "req-i", "ledger_id": "qikvrt-eap-ledger",
        "durable_persisted": True, "independent_sqlite_readback": False,
        "durable_readback": {"id": "qikvrt-eap-ledger:2",
                             "payload_digest": "sha256:" + "c" * 64, "ledger_digest": "sha256:" + "d" * 64}}]
# The EMP effect receipt carries the COMPLETE causal identity (principal + request_id +
# work_unit_id) of the obligation, not just the principal, so it can only satisfy the
# application of its own obligation.
EMP = [{"principal": "node-a", "request_id": "req-a", "work_unit_id": "WU", "effect_ack_done": True}]


def binding():
    return {"rule_version": 1, "rule_digest": DIGEST, "authority_head": "a" * 40,
            "authority_tree": "t" * 40, "work_unit_id": "WU", "issued_at": "2026-12-25T11:59:30Z",
            "participant_kind": "NODE", "source_refs": ["AI"]}


def ctx():
    return {"authority_head": "a" * 40, "authority_tree": "t" * 40, "expected_rule_digest": DIGEST,
            "min_rule_version": 1, "work_unit_id": "WU", "now": NOW, "max_age_seconds": 3600}


class EapBinding(unittest.TestCase):
    def test_status_separates_delivery_receipt_application(self):
        st = B.participant_status_from_eap(EAP, EMP)
        self.assertEqual(st["node-a"], {"delivered": True, "received": True, "applied": True})
        # delivered but not independently read back, and no EMP -> not received, not applied
        self.assertEqual(st["ingolf-lohmann"], {"delivered": True, "received": False, "applied": False})

    def test_enriched_inventory_reports_real_applied_status(self):
        inv = {p["id"]: p for p in B.enrich_inventory(MESH, CODEOWNERS, EAP, EMP)["participants"]}
        self.assertEqual(inv["node-a"]["reference"]["state"], "APPLIED")      # EAP+EMP
        self.assertEqual(inv["ingolf-lohmann"]["reference"]["state"], "DELIVERED")  # EAP delivery only

    def test_record_applications_admits_only_eap_plus_emp(self):
        store = []
        results = B.record_applications(EAP, EMP, binding=binding(), ctx=ctx(), record_sink=store.append)
        by = {r["participant_id"]: r for r in results}
        self.assertTrue(by["node-a"]["admitted"])          # EAP delivery + EMP effect -> applied -> admitted
        self.assertFalse(by["ingolf-lohmann"]["admitted"])  # delivery without EMP -> not applied -> refused
        # every traversal is on the durable ledger, pass and refusal alike
        self.assertEqual(len(store), 2)
        self.assertTrue(all(W.verify_participation_record(r) for r in store))

    def test_issuer_is_ledger_not_participant_no_self_certification(self):
        results = B.record_applications(EAP, EMP, binding=binding(), ctx=ctx())
        # the admitted receipt's issuer is the ledger principal, independent of
        # the participant -- so this is not self-certification
        node = next(r for r in results if r["participant_id"] == "node-a")
        self.assertTrue(node["admitted"])
        self.assertTrue(node["gate_trace"]["NO_SELF_CERTIFICATION"])


if __name__ == "__main__":
    unittest.main()
