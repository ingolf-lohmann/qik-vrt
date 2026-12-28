"""Productive enforcement probe: the shared-reference gate, composed in front of
an existing authoritative admission, fail-closed-tightens it and never loosens it
(issue #924: 'produktive Enforcement-Probe', every authoritative path gated)."""
import datetime
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import qikvrt_shared_reference_walk as W  # noqa: E402
import qikvrt_shared_reference_admission as A  # noqa: E402

NOW = datetime.datetime(2026, 12, 25, 12, 0, tzinfo=datetime.timezone.utc)
DIGEST = A.reference_rule_digest({"id": "R", "version": 1})
PART = {"id": "claude-session-7", "kind": "ARTIFICIAL"}


def ctx(**over):
    base = {"authority_head": "a" * 40, "authority_tree": "t" * 40, "expected_rule_digest": DIGEST,
            "min_rule_version": 1, "work_unit_id": "WU", "now": NOW, "max_age_seconds": 3600}
    base.update(over)
    return base


def receipt(**over):
    r = {"schema": A.RECEIPT_SCHEMA, "participant_id": "claude-session-7", "participant_kind": "ARTIFICIAL",
         "issuer_id": "qikvrt-reference-authority", "rule_version": 1, "rule_digest": DIGEST,
         "authority_head": "a" * 40, "authority_tree": "t" * 40, "source_refs": ["AI"],
         "issued_at": "2026-12-25T11:59:30Z", "work_unit_id": "WU",
         "delivered": True, "received": True, "applied": True}
    r.update(over)
    return r


class EnforcementProbe(unittest.TestCase):
    def test_prior_admission_alone_is_not_enough_without_shared_reference(self):
        out = W.enforce_authoritative_effect("MERGE", (True, "DELEGATION_ADMITTED"), PART, None, ctx())
        self.assertTrue(out["prior_admission"]["admitted"])     # upstream would admit ...
        self.assertFalse(out["admitted"])                       # ... but shared-ref gate blocks
        self.assertEqual(out["verdict"], "SHARED_REFERENCE_RECEIPT_ABSENT")

    def test_both_admit_and_participation_is_persisted(self):
        store = []
        out = W.enforce_authoritative_effect("MERGE", (True, "DELEGATION_ADMITTED"), PART,
                                             receipt(), ctx(), record_sink=store.append)
        self.assertTrue(out["admitted"])
        self.assertEqual(out["verdict"], "AUTHORITATIVE_EFFECT_ADMITTED")
        self.assertTrue(W.verify_participation_record(store[0]))

    def test_can_only_tighten_never_loosen(self):
        # if the prior admission already refuses, the composed result still refuses
        out = W.enforce_authoritative_effect("MERGE", (False, "NO_SELF_GRANT_FAILED"), PART, receipt(), ctx())
        self.assertFalse(out["admitted"])
        self.assertEqual(out["verdict"], "NO_SELF_GRANT_FAILED")

    def test_self_certified_shared_reference_is_blocked(self):
        out = W.enforce_authoritative_effect("MERGE", (True, "DELEGATION_ADMITTED"), PART,
                                             receipt(issuer_id="claude-session-7"), ctx())
        self.assertFalse(out["admitted"])
        self.assertEqual(out["verdict"], "SHARED_REFERENCE_SELF_CERTIFIED")
